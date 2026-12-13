import logging
import re
from datetime import timedelta, timezone as datetime_timezone
from urllib.parse import quote
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from application.models import Associate, SportAssociation, User
from application.permissions import IsAssociationUser
from core.middleware import IsAuthenticated

from . import composer_whatsapp
from .message_templates import (
    VARIABLES, archive_template, association_templates, channel_code, choose_template, international_phone, invalid, locale_code,
    message_context, message_text, rendered_message, sample_template, save_template, template_data, text, validate_template,
)
from .models import CommunicationConfiguration, MessageTemplate, OutgoingMessage, WhatsAppDelivery

logger = logging.getLogger(__name__)

SEND_CONFIRMATION_WINDOW = timedelta(minutes=10)
STALE_PREVIEW = 'Il modello o il mittente è cambiato. Crea una nuova anteprima.'
WARNINGS = {
    'discarded': 'Anteprima scartata. L’invio automatico è stato annullato.',
    'manual': 'Invio automatico saltato. Completa l’invio in WhatsApp.',
    'skipped': 'Invio automatico saltato. Nessuna integrazione è disponibile per questo canale.',
    'failed': 'Il servizio di invio non ha confermato la richiesta.',
    'unknown': 'Non è stato possibile confermare l’invio. Verifica la consegna prima di inviare un altro messaggio.',
}


def association_for(request):
    scope = request.user
    association = SportAssociation.objects.filter(user=scope, deleted=False).first()
    scoped = getattr(request, 'impersonation_association', None)
    if scope.role != User.ASSOCIATION or not scope.is_active or scope.deleted or not association or (
        scoped and scoped.pk != association.pk
    ):
        raise PermissionDenied('Accesso negato.')
    return association


def outgoing_association(request):
    association = association_for(request)
    if getattr(request, 'collaborator', False):
        collaborator = request.effective_user
        permission = 'association.personas.read'
        if collaborator.collaborator_role != User.FULL and permission not in (collaborator.collaborator_permissions or []):
            raise PermissionDenied(f'Missing permission: {permission}')
    return association


def identifier(value):
    try:
        if not isinstance(value, str):
            raise ValueError
        result = UUID(value)
        if str(result) != value.lower():
            raise ValueError
        return result
    except ValueError:
        raise NotFound() from None


def request_data(request):
    if not isinstance(request.data, dict):
        raise ValidationError({'detail': 'Invia un oggetto JSON.'})
    return request.data


@extend_schema(methods=['GET'], responses=OpenApiTypes.OBJECT)
@extend_schema(methods=['POST'], request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@parser_classes([JSONParser])
def message_template_list(request):
    association = association_for(request)
    if request.method == 'GET':
        if request.query_params.get('whatsapp') == '1':
            return Response({'whatsapp': composer_whatsapp.catalog(association)[0]})
        templates = association_templates(association).order_by('channel', 'locale', 'id')
        return Response({'data': [template_data(row) for row in templates], 'variables': VARIABLES})
    template = save_template(association, request.original_user, request_data(request))
    return Response({'data': template_data(template)}, status=201)


@extend_schema(methods=['PATCH'], request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@parser_classes([JSONParser])
def message_template_detail(request, template_id):
    association = association_for(request)
    template_id = identifier(template_id)
    if request.method == 'PATCH':
        template = save_template(association, request.original_user, request_data(request), template_id)
        if not template:
            raise NotFound()
        return Response({'data': template_data(template)})

    if not archive_template(association, request.original_user, template_id):
        raise NotFound()
    return Response(status=204)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@parser_classes([JSONParser])
def message_template_sample(request):
    association = association_for(request)
    template = validate_template(request_data(request))
    key = template['whatsapp_template']
    translation = composer_whatsapp.selected(association, key)[0] if key else None
    return Response({'data': sample_template(template, translation)})


def recipient_for(association, associate_id):
    return Associate.objects.filter(sport_association=association, pk=associate_id, deleted=False).first()


def recipient_name(recipient):
    return ' '.join((recipient.first_name or '', recipient.last_name or '')).strip()


def address_for(recipient, channel):
    if channel == 'email':
        email = (recipient.email or '').strip()
        try:
            validate_email(email)
            if len(email) <= 254 and not re.search(r'[,\s]', email):
                return email
        except DjangoValidationError:
            pass
        return ''
    return international_phone(recipient.phone)


def deliver_email(attempt, association):
    configuration = CommunicationConfiguration.objects.filter(sport_association=association).first()
    if configuration is None:
        configuration = CommunicationConfiguration(sport_association=association)
    accepted, _ = configuration.send_email(attempt.subject, attempt.body, [attempt.recipient])
    return accepted


# Adapters accept the persisted attempt, including its stable ID for provider deduplication.
DELIVERY = {'email': deliver_email}


def outgoing_data(attempt):
    translation = attempt.delivery_snapshot.get('whatsapp')
    direct = attempt.channel in DELIVERY or bool(translation)
    result = {
        'id': str(attempt.pk), 'channel': attempt.channel, 'locale': attempt.locale,
        'template_id': str(attempt.template_id), 'recipient': attempt.recipient,
        'subject': attempt.subject, 'body': attempt.body, 'status': attempt.status,
        'can_send': direct, 'can_open_whatsapp': attempt.channel == 'whatsapp' and not direct,
        'warning': WARNINGS.get(attempt.status, ''),
    }
    if attempt.status == 'manual':
        result['whatsapp_url'] = f'https://wa.me/{attempt.recipient[1:]}?text={quote(attempt.body, safe="")}'
    if translation:
        result['whatsapp'] = translation
        if attempt.status == 'queued':
            result['status'] = WhatsAppDelivery.objects.filter(pk=attempt.pk).values_list('status', flat=True).first() or 'unknown'
            result['warning'] = WARNINGS.get(result['status'], '')
    return result


def template_version(template):
    return template.updated_at.astimezone(datetime_timezone.utc).isoformat(timespec='microseconds')


@extend_schema(methods=['GET'], responses=OpenApiTypes.OBJECT)
@extend_schema(methods=['POST'], request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@parser_classes([JSONParser])
def outgoing_message_recipient(request, associate_id):
    association = outgoing_association(request)
    recipient = recipient_for(association, identifier(associate_id))
    if recipient is None:
        raise NotFound()
    if request.method == 'GET' and request.query_params.get('whatsapp') == '1':
        return Response({'whatsapp': composer_whatsapp.catalog(association)[0]})
    templates = association_templates(association).filter(enabled=True)
    name = recipient_name(recipient)
    if request.method == 'GET':
        options = {
            'recipient_name': name,
            'templates': [template_data(row) for row in templates.order_by('channel', 'locale', 'id')],
        }
        latest = composer_whatsapp.latest_delivery(association, request.original_user.pk, recipient.pk,
                                                   address_for(recipient, 'whatsapp'))
        if latest:
            options['latest_whatsapp'] = latest
        return Response({'data': options})

    data = request_data(request)
    channel = channel_code(data)
    locale = locale_code(data)
    raw_id = data.get('template_id')
    template_id = identifier(raw_id) if raw_id not in (None, '') else None
    template = choose_template(templates, channel, locale, template_id)
    if template is None:
        invalid('template_id', 'Nessun modello attivo per il canale e la lingua.')
    address = address_for(recipient, channel)
    if not address:
        invalid('recipient', 'Il destinatario non ha un recapito valido per questo canale.')
    variables = {**message_context(data), 'customer_name': name, 'association_name': association.denomination}
    rendered = rendered_message(template_data(template), variables)
    snapshot = {'version': template_version(template)}
    key = text(data, 'whatsapp_template', 600)
    if key:
        if channel != 'whatsapp' or template.whatsapp_template != key:
            composer_whatsapp.invalid(composer_whatsapp.MISSING)
        translation, snapshot['sender'] = composer_whatsapp.selected(association, key)
        rendered['body'], snapshot['whatsapp'] = composer_whatsapp.render_translation(
            translation, template.body, variables, rendered['body'])
    attempt = OutgoingMessage.objects.create(
        sport_association=association, actor_id=request.original_user.pk, recipient_id=recipient.pk,
        template_id=template.pk, channel=channel, locale=template.locale, recipient=address,
        rendered_subject=rendered['subject'], rendered_body=rendered['body'], delivery_snapshot=snapshot, **rendered,
    )
    return Response({'data': outgoing_data(attempt)}, status=201)


@extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT})
@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAssociationUser])
@parser_classes([JSONParser])
def outgoing_message_action(request, preview_id):
    association = outgoing_association(request)
    attempts = OutgoingMessage.objects.filter(sport_association=association, actor_id=request.original_user.pk)
    preview_id = identifier(preview_id)
    data = request_data(request)
    action = data.get('action')
    current, sender = None, ''
    if action == 'send' and 'parameters' in data:
        snapshot = attempts.filter(pk=preview_id, status='preview').values_list('delivery_snapshot', flat=True).first()
        if snapshot and (translation := snapshot.get('whatsapp')):
            try:
                current, sender = composer_whatsapp.selected(association, f"{translation['name']}/{translation['language']}")
            except ValidationError:
                return Response({'detail': STALE_PREVIEW}, status=409)
    with transaction.atomic():
        attempt = attempts.select_for_update().filter(pk=preview_id).first()
        if attempt is None:
            raise NotFound()

        snapshot = attempt.delivery_snapshot
        translation = snapshot.get('whatsapp')
        delivery = DELIVERY.get(attempt.channel)
        if action not in ('send', 'discard', 'open_whatsapp'):
            invalid('action', 'Azione non valida.')
        edited = message_text(data, attempt.channel, required=action != 'discard')
        if action == 'discard':
            edited = {field: value for field, value in edited.items() if field in data}

        now = timezone.now()
        if action != 'discard':
            # Serialize confirmations for the same recipient across distinct previews and runtimes.
            recipient = Associate.objects.select_for_update().filter(
                sport_association=association, pk=attempt.recipient_id, deleted=False).first()
            if recipient is None or address_for(recipient, attempt.channel) != attempt.recipient:
                return Response({'detail': 'Il recapito è cambiato. Crea una nuova anteprima.'}, status=409)
        if attempt.status != 'preview':
            if (attempt.action != action or any(getattr(attempt, field) != value for field, value in edited.items())
                    or translation and action == 'send' and data.get('parameters') != translation['parameters']):
                return Response({'detail': 'Questa anteprima è già stata utilizzata.'}, status=409)
            if attempt.status == 'sending' and attempt.updated_at <= now - SEND_CONFIRMATION_WINDOW:
                # Keep the claim when the provider may already have accepted the message.
                attempt.status = 'unknown'
                attempt.updated_at = now
                attempt.save(update_fields=['status', 'updated_at'])
            return Response({'data': outgoing_data(attempt)})

        if action == 'discard':
            attempt.status = 'discarded'
        else:
            if attempt.channel == 'whatsapp' and composer_whatsapp.latest_delivery(
                    association, attempt.actor_id, attempt.recipient_id, attempt.recipient, edited['body']):
                return Response({'detail': composer_whatsapp.PENDING}, status=409)
            template = MessageTemplate.objects.select_for_update().filter(
                pk=attempt.template_id, sport_association=association, channel=attempt.channel,
                enabled=True, archived=False).first()
            if not template or snapshot.get('version') and template_version(template) != snapshot['version']:
                return Response({'detail': STALE_PREVIEW}, status=409)
            if action == 'open_whatsapp':
                if attempt.channel != 'whatsapp' or delivery or translation:
                    invalid('action', 'Apertura manuale di WhatsApp non disponibile.')
                attempt.status = 'manual'
            elif translation:
                if (sender != snapshot['sender'] or current != {k: v for k, v in translation.items() if k != 'parameters'}
                        or template.whatsapp_template != f"{translation['name']}/{translation['language']}"):
                    return Response({'detail': STALE_PREVIEW}, status=409)
                parameters = composer_whatsapp.checked_parameters(data, translation, edited['body'])
                composer_whatsapp.enqueue(attempt, parameters)
                attempt.status = 'queued'
            else:
                attempt.status = 'sending' if delivery else 'skipped'
        for field, value in edited.items():
            setattr(attempt, field, value)
        attempt.action = action
        attempt.updated_at = now
        attempt.save(update_fields=['action', 'status', 'updated_at', 'delivery_snapshot', *edited])

    if attempt.status == 'sending':
        try:
            accepted = delivery(attempt, association)
        except Exception:
            logger.error('Unable to submit outgoing message %s', attempt.pk)
            accepted = False
        attempts.filter(pk=attempt.pk, status__in=('sending', 'unknown')).update(
            status='submitted' if accepted else 'failed', updated_at=timezone.now(),
        )
        attempt.refresh_from_db()
    return Response({'data': outgoing_data(attempt)})
