"""Private, explicitly requested WhatsApp operations for the instance administrator."""
import json
import re
from uuid import NAMESPACE_URL, UUID, uuid5

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Max
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from communications.message_templates import international_phone
from communications.models import WhatsAppDelivery, WhatsAppReceipt
from communications.whatsapp_provider import CloudAPI, ProviderError, template_info, valid_parameter

from .integration_configuration import effective_integration
from .models import InstanceConfiguration
from .operation_limits import claim_operation
from .operations import OwnerOperationsView

STALE = 'Configurazione cambiata. Ricarica e riprova.'
TEMPLATE_CHANGED = 'Modello cambiato o non approvato. Aggiorna i modelli e ripeti l’anteprima.'
BAD_VALUES = 'Compila ogni variabile con un testo su una riga, senza tabulazioni o spazi ripetuti.'
TOO_LONG = 'Il messaggio completo supera 1024 caratteri.'


def problem(message, status=400):
    return Response({'error': message}, status=status)


def provider_error(exc):
    if exc.code in ('190', '401'):
        return problem('Token non valido o scaduto. Generane uno nuovo in Meta e salvalo.', 502)
    if exc.code in ('10', '200', '403', '131005'):
        return problem('Verifica i permessi di gestione WhatsApp e l’accesso al WABA.', 502)
    if exc.code == 'not_found':
        return problem(TEMPLATE_CHANGED, 409)
    if exc.code in ('100', '404'):
        return problem('Verifica ID account, nome, lingua e contenuto del modello in Meta.', 502)
    if exc.code == '429':
        return problem('Meta limita le richieste. Attendi prima di riprovare.', 429)
    return problem('Risposta Meta non confermata. Controlla lo stato in Meta prima di riprovare.', 502)


def projected(provider, item):
    info = template_info(item)
    # A provider may echo credentials. Never forward a raw response or
    # substitute text in the displayed preview of a sendable translation.
    if any(secret and secret in field for secret in (provider.config['access_token'], provider.config['app_secret'],
                                                      provider.config['webhook_verify_token'])
           for field in (info['name'], info['language'], info['status'], info['body'])):
        raise ProviderError('invalid_response', 'Risposta non valida.')
    return info


def validate_parameters(info, values):
    if (not isinstance(values, list) or len(values) != info['parameter_count']
            or not all(map(valid_parameter, values))):
        return BAD_VALUES
    size = len(info['body']) + sum(len(v) - len('{{%d}}' % i) for i, v in enumerate(values, 1))
    if size > 1024:
        return TOO_LONG
    return ''


def register(provider, data):
    component = {'type': 'BODY', 'text': data.get('body')}
    info = template_info({'name': data.get('name'), 'language': data.get('language'),
                          'components': [component], 'status': 'APPROVED'})
    if not info['supported']:
        return problem(info['reason'])
    examples = data.get('examples', [])
    if error := validate_parameters(info, examples):
        return problem(error)
    if examples:
        component['example'] = {'body_text': [examples]}
    if not claim_operation('whatsapp_register', 20):
        return problem('Operazione già richiesta. Attendi 20 secondi prima di riprovare.', 429)
    result = provider.register_template({'name': info['name'], 'language': info['language'],
                                         'category': 'UTILITY', 'components': [component]})
    status = result.get('status')
    if status not in ('APPROVED', 'PENDING', 'REJECTED'):
        raise ProviderError('invalid_response', 'Risposta non valida.')
    return Response({'status': status})


def queue_test(provider, data):
    config = provider.config
    if not config['enabled']:
        return problem('Abilita e salva WhatsApp per inviare una prova. Puoi lasciare gli eventi disattivati.')
    recipient = data.get('recipient')
    if not isinstance(recipient, str) or not (recipient := international_phone(recipient)):
        return problem('Inserisci un numero di prova con prefisso internazionale, ad esempio +39.')
    try:
        request_id = str(UUID(str(data.get('request_id'))))
    except ValueError:
        return problem('Identificativo della prova non valido.')
    tag = f"test:{config['phone_number_id']}:{config['business_account_id']}"
    delivery_id = uuid5(NAMESPACE_URL, f'assozeta-whatsapp-{tag}:{request_id}')
    if not isinstance(data.get('name'), str) or not isinstance(data.get('language'), str):
        return problem(TEMPLATE_CHANGED, 409)
    info = projected(provider, provider.get_template(data['name'], data['language']))
    if not info['supported'] or data.get('body') != info['body']:
        return problem(TEMPLATE_CHANGED, 409)
    params = data.get('parameters', [])
    if error := validate_parameters(info, params):
        return problem(error)
    body = ''
    if len(params) == 1:
        body = params[0]
    elif params:
        tag += ':multi'
        body = json.dumps(params, separators=(',', ':'))
    with transaction.atomic():
        locked = InstanceConfiguration.objects.select_for_update().first()
        if effective_integration('whatsapp', locked, decrypt=False)['revision'] != config['revision']:
            return problem(STALE, 409)
        existing = WhatsAppDelivery.objects.filter(pk=delivery_id).first()
        if existing:
            same = (existing.event_type == tag and existing.recipient == recipient and existing.template_name == info['name']
                    and existing.template_language == info['language'] and existing.body == body)
            if not same:
                return problem('Identificativo della prova già utilizzato.', 409)
            return Response({'id': str(existing.id), 'status': existing.status})
        if not claim_operation('whatsapp_send', 20):
            return problem('Operazione già richiesta. Attendi 20 secondi prima di riprovare.', 429)
        delivery = WhatsAppDelivery.objects.create(id=delivery_id, event_type=tag, recipient=recipient, body=body,
                                                   template_name=info['name'], template_language=info['language'])
    return Response({'id': str(delivery.id), 'status': delivery.status})


class WhatsAppOperationsView(OwnerOperationsView):
    parser_classes = [JSONParser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        config = effective_integration('whatsapp', decrypt=False)
        tag = f"test:{config['phone_number_id']}:{config['business_account_id']}"
        tests = (tag, tag + ':multi')
        # Legacy event rows are installation-wide. Never expose their contacts,
        # provider payloads, template, identifiers or message contents.
        recent = WhatsAppDelivery.objects.filter(event_type__in=(*tests, 'payment', 'subscription'))
        deliveries = []
        for row in recent.order_by('-created_at', '-id')[:20]:
            test = row.event_type in tests
            uncertain = row.error_code in ('network', 'invalid_response') and not row.provider_message_id
            deliveries.append({'event': 'test' if test else row.event_type, 'id': str(row.id) if test else '',
                               'recipient': '•••' + row.recipient[-3:] if test else '',
                               'status': 'unknown' if uncertain else row.status, 'attempts': row.attempts,
                               'code': row.error_code if re.fullmatch(r'[a-z0-9_]{1,32}', row.error_code) else '',
                               'created_at': row.created_at.isoformat()})
        receipt = WhatsAppReceipt.objects.filter(delivery__event_type__in=tests).aggregate(at=Max('occurred_at'))['at']
        return Response({'deliveries': deliveries, 'last_receipt_at': receipt.isoformat() if receipt else None})

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        data = request.data
        if not isinstance(data, dict):
            return problem('Richiesta non valida.')
        revision = serializers.IntegerField(min_value=0).run_validation(data.get('revision'))
        try:
            provider = CloudAPI()
            config = provider.config
            if config['revision'] != revision:
                return problem(STALE, 409)
            if not config['business_account_id'] or not config['access_token']:
                return problem('Salva ID account WhatsApp Business e token di accesso.')
            action = data.get('action')
            if action == 'list':
                templates = [projected(provider, item) for item in provider.list_templates(approved_only=False)]
                return Response({'templates': templates})
            if data.get('confirmed') is not True:
                return problem('Conferma esplicitamente l’operazione.')
            if action == 'register':
                return register(provider, data)
            if action == 'send':
                return queue_test(provider, data)
            return problem('Operazione non valida.')
        except ImproperlyConfigured:
            return problem('Una credenziale salvata non è leggibile. Inseriscila di nuovo.')
        except ProviderError as exc:
            return provider_error(exc)
