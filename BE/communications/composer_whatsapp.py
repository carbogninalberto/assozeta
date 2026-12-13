"""Approved translations available to the primary association's composer."""
import json
import re

from django.core.exceptions import ImproperlyConfigured
from rest_framework.exceptions import ValidationError

from instance.models import InstanceConfiguration

from .models import OutgoingMessage, WhatsAppDelivery
from .whatsapp_provider import CloudAPI, ProviderError, template_info, valid_parameter

DISABLED = 'WhatsApp Business non è attivo per questa associazione. Puoi usare WhatsApp manualmente.'
UNAVAILABLE = 'Impossibile aggiornare i modelli Meta. Verifica la connessione e i permessi o usa WhatsApp manualmente.'
MISSING = 'Traduzione non disponibile. Aggiorna i modelli Meta o scegli l’apertura manuale.'
MISMATCH = 'Il testo fisso deve coincidere con il modello approvato da Meta.'
PARAMETERS = 'Controlla i parametri. Usa testo su una riga, senza tabulazioni o più di quattro spazi consecutivi.'
PENDING = 'Hai già inviato questo messaggio. Attendi la conferma di WhatsApp prima di ripetere l’invio.'
POSITION = re.compile(r'\{\{([1-9][0-9]?)\}\}')
VARIABLE = re.compile(r'\{\{[ \t]*([a-z_]+)[ \t]*\}\}')


def invalid(detail):
    raise ValidationError({'whatsapp_template': detail})


def catalog(association):
    """Return sanitized translations and an internal sender key. Never expose the latter."""
    unavailable = {'templates': [], 'reason': DISABLED}
    if not InstanceConfiguration.objects.filter(primary_association=association, self_hosted=True).exists():
        return unavailable, ''
    try:
        provider = CloudAPI()
        cfg = provider.config
        if not (cfg['enabled'] and cfg['access_token'] and cfg['phone_number_id'] and cfg['business_account_id']):
            return unavailable, ''
        items = []
        for raw in provider.list_templates():
            info = template_info(raw)
            if info['status'] != 'APPROVED' or not info['supported']:
                continue
            item = {key: info[key] for key in ('name', 'language', 'body', 'parameter_count')}
            if any(cfg[key] and cfg[key] in item[field]
                   for key in ('access_token', 'app_secret', 'webhook_verify_token')
                   for field in ('name', 'language', 'body')):
                continue
            items.append(item)
        return {'templates': items, 'reason': '' if items else MISSING}, f"{cfg['phone_number_id']}:{cfg['business_account_id']}"
    except (ImproperlyConfigured, ProviderError):
        return {'templates': [], 'reason': UNAVAILABLE}, ''


def selected(association, key):
    options, sender = catalog(association)
    for item in options['templates']:
        if f"{item['name']}/{item['language']}" == key:
            return item, sender
    invalid(options['reason'] or MISSING)


def compose(translation, parameters):
    if (not isinstance(parameters, list) or len(parameters) != translation['parameter_count'] or
            not all(valid_parameter(p) for p in parameters)):
        invalid(PARAMETERS)
    body = POSITION.sub(lambda match: parameters[int(match[1]) - 1], translation['body'])
    if len(body) > 1024:
        invalid('Il testo completo del modello Meta supera i 1024 caratteri.')
    return body


def render_translation(translation, local_body, variables, rendered):
    """A single slot wraps local copy. Multiple slots map one named variable to each position."""
    count = translation['parameter_count']
    if count == 1:
        parameters = [rendered]
    else:
        matches = list(VARIABLE.finditer(local_body))
        positions = iter(range(1, count + 1))
        shape = VARIABLE.sub(lambda _: '{{' + str(next(positions, 0)) + '}}', local_body)
        if shape != translation['body'] or len(matches) != count:
            invalid(MISMATCH)
        parameters = [variables[match[1]] for match in matches]
    return compose(translation, parameters), {**translation, 'parameters': parameters}


def checked_parameters(data, translation, body):
    parameters = data.get('parameters')
    if compose(translation, parameters) != body:
        invalid(MISMATCH)
    return parameters


def latest_delivery(association, actor_id, recipient_id, phone, pending_body=''):
    """Keep the last private outcome visible after a refresh, including an uncertain send."""
    from django.db.models import OuterRef, Subquery, Value
    from django.db.models.functions import Coalesce

    if not phone:
        return None
    status = WhatsAppDelivery.objects.filter(pk=OuterRef('pk')).values('status')
    attempts = OutgoingMessage.objects.filter(
        sport_association=association, actor_id=actor_id, recipient_id=recipient_id,
        channel='whatsapp', recipient=phone, action='send', status='queued',
    ).annotate(outcome=Coalesce(Subquery(status), Value('unknown')))
    if pending_body:
        attempts = attempts.filter(body=pending_body, outcome__in=('queued', 'unknown'))
    latest = attempts.order_by('-updated_at', '-pk').values('body', 'outcome').first()
    if latest:
        return {'body': latest['body'], 'status': latest['outcome']}
    return None


def enqueue(attempt, parameters):
    snapshot = attempt.delivery_snapshot
    translation = snapshot['whatsapp']
    translation['parameters'] = parameters
    multi = len(parameters) > 1
    WhatsAppDelivery.objects.create(
        pk=attempt.pk, event_type='composer:' + snapshot['sender'] + (':multi' if multi else ''),
        recipient=attempt.recipient, template_name=translation['name'], template_language=translation['language'],
        body=json.dumps(parameters, ensure_ascii=False, separators=(',', ':')) if multi else (parameters[0] if parameters else ''),
    )
