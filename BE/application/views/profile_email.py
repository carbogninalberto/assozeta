"""A verified change of the authenticated person's login and recovery address."""
import hashlib
import hmac
import math
import re
import secrets
from datetime import timedelta
from uuid import uuid4

import pyotp
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.mail import send_mail
from django.db import connection
from django.db.models.functions import Trim
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from application.audit_context import atomic_audit_mutation
from application.models import AccountEmailChange, User
from core.middleware import IsAuthenticated


# Shared with BE_GO/internal/service/profile_email.go. Use an ASCII mailbox
# supported by both SMTP transports and by email-based login.
_ADDRESS = re.compile(
    r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*@"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?"
)
_FIELDS = {
    'request': {'action', 'email', 'current_password', 'otp'},
    'resend': {'action', 'current_password', 'otp'},
    'cancel': {'action'},
    'confirm': {'action', 'code'},
}
_EXPIRED = 'Codice scaduto o non più valido. Richiedi un nuovo codice.'
_CONFLICT = 'Non puoi usare questo indirizzo. Scegline un altro.'
_MAIL_ERROR = 'Invio del codice non riuscito. Controlla la configurazione email o riprova più tardi.'


def _digest(user, address, code):
    # A password, 2FA or email change invalidates every pending code. No code
    # or secret is stored in the audit trail or the challenge table.
    values = ('profile-email:v1', str(user.pk), user.email, address, user.password,
              '1' if user.two_fa else '0', user.two_fa_secret or '', code)
    return hmac.new(settings.SECRET_KEY.encode(), '\0'.join(values).encode(), hashlib.sha256).hexdigest()


def _available(user, email, *, lock=False):
    if user.email.strip().lower() == email:
        return False
    if lock and connection.vendor == 'postgresql':
        # The legacy email column permits duplicates. Both runtimes serialize
        # competing confirmations for this normalized address before rechecking.
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 2741))', [email])
    return not User.objects.exclude(pk=user.pk).annotate(address=Trim('email')).filter(address__iexact=email).exists()


def _clear(change):
    change.pending_email = change.digest = ''
    change.expires_at = None
    change.attempts = 0


def _status(user, change, now):
    active = change.expires_at and change.expires_at > now
    return {
        'email': user.email, 'two_fa': user.two_fa,
        'has_password': user.has_usable_password() and bool(user.password),
        'pending_email': change.pending_email if active else '',
        'expires_at': int(change.expires_at.timestamp()) if active else None,
        'expired': bool(change.expires_at and not active),
        'can_resend_at': math.ceil(change.last_sent_at.timestamp()) + 60 if change.last_sent_at else None,
    }


def _mail(to, subject, body):
    # Use the system SMTP backend directly. Never enqueue verification codes
    # in a task payload or store them as an association communication.
    try:
        return send_mail(subject, body, None, [to], fail_silently=False) == 1
    except Exception:
        return False


def _issue(user, change, data, now):
    if data['action'] == 'resend':
        if not change.expires_at or change.expires_at <= now:
            return 400, _EXPIRED, None
        address = change.pending_email
    else:
        raw = data.get('email', '').strip()
        address = raw.lower()
        if (not raw.isascii() or len(raw) > 254 or len(raw.partition('@')[0]) > 64
                or not _ADDRESS.fullmatch(address)):
            return 400, 'Inserisci un indirizzo email valido.', None
        if address == user.email.strip().lower():
            return 400, 'Inserisci un indirizzo diverso da quello attuale.', None
    if change.last_sent_at and now < change.last_sent_at + timedelta(seconds=60):
        return 429, 'Attendi un minuto prima di richiedere un altro codice.', None
    if not change.window_started_at or now >= change.window_started_at + timedelta(minutes=15):
        change.window_started_at, change.request_count = now, 0
    if change.request_count >= 5:
        return 429, 'Troppi tentativi. Riprova tra 15 minuti.', None
    change.request_count += 1
    password = data.get('current_password', '')
    if not password or len(password) > 1024 or not check_password(password, user.password):
        return 400, 'Password attuale non corretta.', None
    if user.two_fa:
        otp = data.get('otp', '')
        try:
            valid = user.two_fa_secret and re.fullmatch('[0-9]{6}', otp) and pyotp.TOTP(user.two_fa_secret).verify(otp)
        except (ValueError, TypeError):
            valid = False
        if not valid:
            return 400, 'Codice di autenticazione non valido.', None
    if not _available(user, address):
        return 409, _CONFLICT, None
    code = f'{secrets.randbelow(100_000_000):08d}'
    change.pending_email = address
    change.digest = _digest(user, address, code)
    change.expires_at = now + timedelta(minutes=15)
    change.last_sent_at = now
    change.attempts = 0
    return 200, '', code


def _confirm(user, change, code, now):
    if not change.expires_at or change.expires_at <= now or not change.digest:
        return 400, _EXPIRED
    if not re.fullmatch('[0-9]{8}', code) or not hmac.compare_digest(
        change.digest, _digest(user, change.pending_email, code)
    ):
        change.attempts += 1
        if change.attempts >= 5:
            _clear(change)
            return 400, _EXPIRED
        return 400, 'Codice di verifica non valido.'
    if not _available(user, change.pending_email, lock=True):
        _clear(change)
        return 409, _CONFLICT
    user.email = change.pending_email
    user.save(update_fields=['email'])
    change.recovery_generation = uuid4()
    _clear(change)
    return 200, ''


@extend_schema(methods=['GET'], responses=OpenApiTypes.OBJECT)
@extend_schema(methods=['POST'], request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
@parser_classes([JSONParser])
def profile_email(request):
    actor = request.authenticated_user
    if (request.impersonating or request.effective_user.pk != actor.pk or not actor.is_active or actor.deleted):
        raise PermissionDenied('Accedi con il tuo account per modificare l’email.')
    if any(field in request.query_params for field in ('user_id', 'user', 'actor_id', 'target_id')):
        return Response({'detail': 'Richiesta non valida.'}, status=400)
    if request.method == 'GET':
        change = AccountEmailChange.objects.filter(user=actor).first() or AccountEmailChange()
        return Response(_status(actor, change, timezone.now()), headers={'Cache-Control': 'no-store'})

    data = request.data
    if (not isinstance(data, dict) or not all(isinstance(value, str) for value in data.values())
            or data.get('action') not in _FIELDS or not data.keys() <= _FIELDS[data['action']]):
        return Response({'detail': 'Richiesta non valida.'}, status=400)
    action = data['action']
    code = None
    status, detail = 200, ''
    with atomic_audit_mutation():
        user = User.objects.select_for_update().filter(pk=actor.pk, is_active=True).first()
        if not user:
            raise PermissionDenied()
        old_email = user.email
        change = AccountEmailChange.objects.filter(user=user).first() or AccountEmailChange(user=user)
        now = timezone.now()
        if action == 'cancel':
            _clear(change)
        elif action == 'confirm':
            status, detail = _confirm(user, change, data.get('code', ''), now)
        else:
            status, detail, code = _issue(user, change, data, now)
        change.save()

    # Release the account lock before contacting the mail server. A failed
    # attempt must never cancel a newer challenge from another session.
    if code and not _mail(change.pending_email, 'Conferma il nuovo indirizzo email',
                          f'Il codice per cambiare la tua email è {code}. Scade tra 15 minuti. '
                          'Se non hai richiesto la modifica, ignora questo messaggio.'):
        with atomic_audit_mutation():
            User.objects.select_for_update().filter(pk=user.pk).first()
            AccountEmailChange.objects.filter(user=user, digest=change.digest).update(
                pending_email='', digest='', expires_at=None, attempts=0,
            )
        _clear(change)
        status, detail = 503, _MAIL_ERROR
    result = _status(user, change, timezone.now())
    if action == 'confirm' and status == 200:
        result['notice_sent'] = bool(old_email) and _mail(
            old_email, 'Indirizzo email modificato',
            'La tua email di accesso è stata modificata. Se non hai richiesto la modifica, contatta subito l’assistenza.',
        )
    if detail:
        result['detail'] = detail
    return Response(result, status=status, headers={'Cache-Control': 'no-store'})
