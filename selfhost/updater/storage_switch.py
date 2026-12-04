"""Owner-triggered document storage migration through the installed lifecycle CLI."""
import json
from pathlib import Path
import os
import sqlite3
import subprocess
from uuid import UUID

from common import read_env
from journal import Conflict, now

BACKENDS = ('minio', 'garage')
LOG_DIRECTORY = Path('.updater/logs')

ERRORS = {
    'already_selected': 'Lo storage richiesto è già selezionato.',
    'storage_unavailable': 'Il cambio di storage non è disponibile su questa installazione.',
    'operation_in_progress': 'Un’altra operazione è in corso.',
    'idempotency_conflict': 'Identificativo già usato.',
    'recovery_required': 'Un’altra operazione richiede un ripristino.',
    'command_failed': 'Il cambio di storage non è riuscito.',
    'verification_failed': 'Il cambio di storage non è stato verificato.',
    'resume_required': 'Lo storage è stato selezionato, ma l’applicazione non è stata riavviata.',
    'interrupted': 'Il cambio di storage è stato interrotto.',
}


def operation_view(record):
    if record is None:
        return None
    keys = ('id', 'request_id', 'actor_id', 'kind', 'target', 'status', 'stage', 'outcome',
            'error', 'error_code', 'recovery', 'failed_stage', 'interrupted_at', 'created_at', 'updated_at')
    return {key: record.get(key) for key in keys}


def current_state(root, env_file):
    """Return the configured backend and a public reason when it cannot be used."""
    try:
        values = read_env(env_file)
    except (OSError, UnicodeError):
        return None, 'La configurazione dell’installazione non è leggibile.'
    configured = values.get('ASSOZETA_STORAGE_BACKEND')
    backend = configured or 'minio'
    if backend not in BACKENDS:
        return None, 'ASSOZETA_STORAGE_BACKEND deve essere minio o garage.'
    endpoint = values.get('AWS_S3_ENDPOINT_URL')
    expected = 'http://minio:9000' if backend == 'minio' else 'http://garage:3900'
    if endpoint != expected:
        return None, 'Il cambio è disponibile solo con lo storage locale Assozeta.'
    if str(values.get('STORE_ON_DISK')).lower() in ('true', '1'):
        return None, 'Il cambio è disponibile solo con documenti su S3.'
    if not os.access(Path(root) / 'bin/assozeta', os.X_OK) or not (Path(root) / 'config/compose.garage.yml').is_file():
        return backend, 'Questa versione dell’installazione non supporta il cambio di archivio.'
    return backend, None


def status(root, env_file, journal=None):
    backend, reason = current_state(root, env_file)
    if reason is None and (Path(root) / '.updater/pending-distribution').exists():
        reason = ERRORS['recovery_required']
    if journal is not None and reason is None:
        try:
            records = journal.records()
        except (OSError, sqlite3.Error):
            return {'backend': backend, 'can_switch': False,
                    'reason': 'Lo stato delle operazioni non è leggibile.'}
        if any(record['status'] == 'recovery_required' for record in records):
            reason = ERRORS['recovery_required']
        elif any(record['status'] in ('queued', 'running') for record in records):
            reason = ERRORS['operation_in_progress']
    return {'backend': backend, 'can_switch': reason is None, 'reason': reason}


def submit(root, env_file, journal, body):
    invalid = (400, {'error': 'Richiesta non valida.', 'code': 'invalid_request'})
    if not isinstance(body, dict) or set(body) != {'request_id', 'actor_id', 'target'}:
        return invalid
    target = body['target']
    if not isinstance(target, str) or target not in BACKENDS:
        return invalid
    try:
        request = {**body, 'request_id': str(UUID(body['request_id'])), 'actor_id': str(UUID(body['actor_id']))}
    except (AttributeError, TypeError, ValueError):
        return invalid
    request = {**request, 'kind': 'storage_switch'}
    try:
        existing = journal.find_request(request['request_id'])
        if existing is None:
            backend, reason = current_state(root, env_file)
            if reason:
                return 409, {'error': reason, 'code': 'storage_unavailable'}
            if backend == target:
                return 409, {'error': ERRORS['already_selected'], 'code': 'already_selected'}
            blocked_reason = ('La transazione precedente richiede un ripristino.'
                              if (Path(root) / '.updater/pending-distribution').exists() else None)
        else:
            blocked_reason = None
        record = journal.create(request, blocked_reason=blocked_reason)
    except Conflict as exc:
        messages = {
            'idempotency_conflict': ERRORS['idempotency_conflict'],
            'operation_in_progress': ERRORS['operation_in_progress'],
            'recovery_required': ERRORS['recovery_required'],
        }
        payload = {'error': messages.get(exc.code, str(exc)), 'code': exc.code}
        if exc.code == 'idempotency_conflict':
            payload['operation'] = operation_view(exc.record)
        else:
            active = next((item for item in journal.records('queued', 'running', 'recovery_required')), None)
            payload['active'] = operation_view(active)
        return 409, payload
    except OSError:
        return 503, {'error': 'Stato dello storage non disponibile.', 'code': 'storage_unavailable'}
    return 202, {'operation': operation_view(record)}


def write_log(root, record):
    path = Path(root) / LOG_DIRECTORY / f'{UUID(record["id"])}.log'
    entry = {
        'at': now(), 'operation_id': record['id'], 'kind': 'storage_switch',
        'actor_id': record.get('actor_id'), 'target': record.get('target'),
        'stage': record.get('stage'), 'status': record.get('status'),
        'outcome': record.get('outcome'), 'error_code': record.get('error_code'),
    }
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600), 'a') as output:
            output.write(json.dumps(entry) + '\n')
    except OSError:
        pass


def fail(root, journal, record, code, *, stage='storage-switch', recovery=None):
    failed = journal.update(
        record['id'], if_status='running', status='failed', stage='failed', outcome='failed',
        failed_stage=stage, error=ERRORS[code], error_code=code, recovery=recovery,
    )
    if failed:
        write_log(root, failed)
    return failed


def succeed(root, journal, record, outcome):
    succeeded = journal.update(
        record['id'], if_status='running', status='succeeded', stage='completed',
        outcome=outcome, failed_stage=None, error=None, error_code=None, recovery=None,
    )
    if succeeded:
        write_log(root, succeeded)
    return succeeded


def run(root, env_file, journal, operation):
    record = journal.update(operation['id'], if_status='queued', status='running',
                            stage='storage-switch', outcome=None, failed_stage=None,
                            error=None, error_code=None, recovery=None)
    if record is None:
        return next(item for item in journal.records() if item['id'] == operation['id'])
    write_log(root, record)
    root = Path(root)
    try:
        if ((root / '.updater/pending-distribution').exists()
                or any(item['id'] != record['id'] for item in journal.requiring_recovery())):
            return fail(root, journal, record, 'recovery_required') or record
        source, reason = current_state(root, env_file)
        if reason:
            return fail(root, journal, record, 'storage_unavailable') or record
        if source == record['target']:
            return succeed(root, journal, record, 'noop') or record
        # The installed CLI owns both lifecycle leases and waits for the owner
        # request's shared lease to finish. The runner must not hold either.
        environment = {**os.environ, 'ASSOZETA_INSTALL_ROOT': str(root), 'ASSOZETA_ENV_FILE': str(env_file),
                       'ASSOZETA_STORAGE_SWITCH_FROM_UPDATER': '1'}
        result = subprocess.run(
            [str(root / 'bin/assozeta'), 'storage-switch', record['target']],
            env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, check=False,
        )
    except (OSError, sqlite3.Error, subprocess.SubprocessError):
        return fail(root, journal, record, 'command_failed') or record

    destination, state_reason = current_state(root, env_file)
    if result.returncode == 0:
        if destination == record['target'] and state_reason is None:
            return succeed(root, journal, record, 'committed') or record
        return fail(root, journal, record, 'verification_failed') or record
    if destination == record['target'] and state_reason is None:
        recovery = 'Lo storage è selezionato e verificato. Avvia l’installazione con ./bin/assozeta start.'
        return fail(root, journal, record, 'resume_required', recovery=recovery) or record
    return fail(root, journal, record, 'command_failed') or record


def recover_interrupted(root, env_file, journal):
    """Resolve a storage job after an unclean runner restart from the installed state."""
    changed = []
    for record in journal.records('running'):
        if record.get('kind') != 'storage_switch':
            continue
        backend, reason = current_state(root, env_file)
        if backend == record.get('target') and reason is None:
            recovery = 'Lo storage è selezionato. Verifica che l’applicazione sia avviata con ./bin/assozeta start.'
            error = 'Il cambio di storage è stato interrotto dopo la selezione della destinazione.'
            code = 'resume_required'
        else:
            recovery = 'Lo storage attivo è stato conservato. Riprova il cambio di storage.'
            error = ERRORS['interrupted']
            code = 'interrupted'
        failed = journal.update(
            record['id'], if_status='running', status='failed', stage='failed', outcome='interrupted',
            interrupted_at=now(), failed_stage=record.get('stage'), error=error,
            error_code=code, recovery=recovery,
        )
        if failed:
            write_log(root, failed)
            changed.append(failed)
    return changed
