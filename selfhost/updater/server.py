"""Private Unix-socket update service; independent from application containers."""
import fcntl
from http.server import BaseHTTPRequestHandler
import hmac
import json
import os
from pathlib import Path
import signal
from socketserver import ThreadingMixIn, UnixStreamServer
import subprocess
import sys
import threading
import time
import traceback
from uuid import UUID

from backups import BackupNotFound, inventory, open_archive
from diagnostics import backup_readiness
from backup_jobs import (BackupRejected, create_backup, delete_archive, interrupt_reclaim, load_schedule, reclaim_state,
                         run_backup, schedule_payload, schedule_tick, set_keep, set_reclaim, update_schedule)
from restore_jobs import ArchiveInvalid, UploadIncomplete, receive_upload, run_restore, start_restore
from engine import Engine
from go_tasks import RETIRED, retired, CHECK_FAILED, MISSING_WORKER, apply_go_tasks, release_has_go_worker, validate_go_tasks_request
from journal import Journal, Conflict
from release_catalog import version_tuple
import notices
import remote_backups
import runtime_switch
import storage_switch
from remote_backups import RemoteError, Uploader
from common import read_env, update_eligibility_reason
from status_access import AccessDenied, OwnershipUnavailable, authenticate_access_token, require_current_owner
from restart import launch_restart, reconcile_restarts

PROTOCOL = 1


def update_blocked_reason(root, env_file, journal):
    if (Path(root) / '.updater/pending-distribution').exists():
        return 'La transazione precedente richiede un ripristino prima di un nuovo aggiornamento.'
    if journal.requiring_recovery():
        return 'Un aggiornamento richiede una verifica di ripristino prima di un nuovo tentativo.'
    try:
        return update_eligibility_reason(read_env(env_file))
    except OSError:
        return 'La configurazione dell’installazione non è leggibile. Verifica il server prima di aggiornare.'


class Server(ThreadingMixIn, UnixStreamServer):
    daemon_threads = True


def validate_request(value):
    required = {'release_id', 'tag', 'request_id', 'actor_id', 'source_version'}
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError('Invalid update request fields.')
    if isinstance(value['release_id'], bool) or not isinstance(value['release_id'], int) or value['release_id'] < 1:
        raise ValueError('Invalid release identifier.')
    if not version_tuple(value['tag']) or not version_tuple(value['source_version']):
        raise ValueError('A stable source and target release is required.')
    UUID(value['request_id'])
    UUID(value['actor_id'])
    return value


def validate_restart_request(value, env_file):
    if not isinstance(value, dict) or set(value) != {'request_id', 'actor_id'}:
        raise ValueError('Invalid restart request fields.')
    UUID(value['request_id'])
    UUID(value['actor_id'])
    version = read_env(env_file).get('ASSOZETA_VERSION', 'unstable')
    return {**value, 'kind': 'restart', 'release_id': None, 'tag': version, 'source_version': version}


def runner_status(root, env_file, journal, *, stopped=False):
    records = journal.records()
    active = next((item for item in records if item['status'] in ('queued', 'running')), None)
    recovery_reason = update_blocked_reason(root, env_file, journal)
    directory = Path(root) / '.updater'
    return {
        'available': not stopped, 'protocol': PROTOCOL,
        'can_restart': not stopped and not journal.requiring_recovery() and not (directory / 'pending-distribution').exists(),
        'can_update': not recovery_reason and not stopped,
        'reason': recovery_reason if not active else None,
        'runner_version': os.environ.get('RUNNER_VERSION', 'development'),
        'active': active, 'history': [item for item in records if item != active],
        'storage': storage_switch.status(root, env_file, journal),
    }


def serve(root, env_file, engine_class=Engine):
    root = Path(root).resolve()
    directory = root / '.updater'
    directory.mkdir(mode=0o700, exist_ok=True)
    # A second runner must never mark a live operation as interrupted.
    lock = (directory / 'runner.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    api_directory = Path('/run/assozeta-updater')
    token = (api_directory / 'token').read_text().strip()
    if len(token) < 32:
        raise RuntimeError('Runner credentials are not provisioned')
    notices_token = (notices.DIRECTORY / 'token').read_text().strip()
    if len(notices_token) < 32 or notices_token == token:
        raise RuntimeError('Independent notices credentials are required')
    journal = Journal(directory / 'operations.sqlite3')
    storage_switch.recover_interrupted(root, env_file, journal)
    journal.interrupt_running()
    interrupt_reclaim(root)
    runtime_switch.recover(root, env_file, journal, None)
    reconcile_restarts(journal)
    engine = engine_class(root, env_file, journal)
    uploader = Uploader(root, env_file)
    stop = threading.Event()
    wake = threading.Event()

    def blocked_reason():
        return update_blocked_reason(root, env_file, journal)

    def go_worker_available():
        """None when Docker cannot be queried: the caller reports it, never assumes."""
        try:
            return release_has_go_worker(root, env_file)
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def status_payload():
        return runner_status(root, env_file, journal, stopped=stop.is_set())

    def backup_inventory():
        value = remote_backups.merge_inventory(root, inventory(root, env_file))
        return {**value, 'schedule': schedule_payload(root, env_file),
                'reclaim_space': reclaim_state(load_schedule(root)),
                'actions': {'reclaim_space': True, 'create': True, 'keep': True, 'delete': True, 'restore': True,
                            'upload': True, 'remote': True}}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(10)
            super().setup()

        def log_message(self, *args):
            pass

        def respond(self, code, value):
            payload = json.dumps(value).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(payload)

        def send_archive(self, name):
            try:
                stream, size = open_archive(root, name)
            except BackupNotFound:
                self.respond(404, {'error': 'Backup non trovato.'})
                return
            with stream:
                self.send_response(200)
                self.send_header('Content-Type', 'application/gzip')
                self.send_header('Content-Length', str(size))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                # The API forwards at the browser's pace; allow slow clients.
                self.request.settimeout(300)
                remaining = size
                while remaining > 0:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def authorized(self):
            if not hmac.compare_digest(self.headers.get('Authorization', ''), f'Bearer {token}'):
                self.respond(403, {'error': 'Access denied.'})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if self.path == '/runtime':
                self.respond(200, runtime_switch.status(root, env_file, journal, None))
                return
            if self.path == '/diagnostics':
                self.respond(200, backup_readiness(root))
                return
            if self.path == '/backups':
                try:
                    self.respond(200, backup_inventory())
                except OSError:
                    self.respond(503, {'error': 'La cartella dei backup non è leggibile. Verifica i permessi sul server.'})
                return
            if self.path == '/backups/remote':
                self.respond(200, remote_backups.public_config(root))
                return
            if self.path.startswith('/backups/'):
                self.send_archive(self.path[len('/backups/'):])
                return
            if self.path != '/status':
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            self.respond(200, status_payload())

        def read_body(self, limit=4096):
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length < limit or stop.is_set():
                raise ValueError('Request cannot be accepted.')
            return json.loads(self.rfile.read(length))

        def backup_action(self, action):
            """Owner backup actions; the API has already checked the owner."""
            if not self.authorized():
                return
            try:
                status, value = action(self.read_body())
                self.respond(status, value)
                wake.set()
            except (BackupRejected, RemoteError) as exc:
                self.respond(exc.status, {'error': str(exc)})
            except Conflict as exc:
                self.respond(409, {'error': str(exc)})
            except (ValueError, TypeError, KeyError):
                self.respond(400, {'error': 'Richiesta non valida.'})
            except OSError:
                self.respond(503, {'error': 'La cartella dei backup non è accessibile. Verifica i permessi sul server.'})

        def upload(self):
            """Stream an uploaded archive into the backup directory."""
            if not self.authorized():
                return
            # An early refusal must not leave the unread body on a reused connection.
            self.close_connection = True
            try:
                length = int(self.headers.get('Content-Length', ''))
                if length <= 0 or stop.is_set():
                    raise ValueError('Request cannot be accepted.')
                # The API forwards at the browser's pace; allow slow clients.
                self.request.settimeout(300)
                self.respond(201, {'archive': receive_upload(root, env_file, journal, self.rfile, length)})
            except BackupRejected as exc:
                self.respond(exc.status, {'error': str(exc)})
            except ArchiveInvalid as exc:
                self.respond(400, {'error': str(exc)})
            except UploadIncomplete:
                self.respond(400, {'error': 'Caricamento interrotto. Riprova.'})
            except (ValueError, TypeError):
                self.respond(400, {'error': 'Richiesta non valida.'})
            except OSError:
                try:
                    self.respond(503, {'error': 'Caricamento non riuscito. Verifica lo spazio e i permessi sul server.'})
                except OSError:
                    pass

        def archive_name(self):
            reserved = self.path in ('/backups/schedule', '/backups/reclaim-space') or self.path.startswith('/backups/remote')
            return self.path[len('/backups/'):] if self.path.startswith('/backups/') and not reserved else None

        def do_PATCH(self):
            name = self.archive_name()
            if name is None:
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            self.backup_action(lambda body: (200, set_keep(root, env_file, journal, name, body)))

        def do_DELETE(self):
            if self.path == '/backups/reclaim-space':
                self.backup_action(lambda body: (200, set_reclaim(root, body, pending=False)))
                return
            name = self.archive_name()
            if name is None:
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            self.backup_action(lambda body: (200, delete_archive(root, env_file, journal, name, body)))

        def do_PUT(self):
            if self.path == '/backups/remote':
                self.backup_action(lambda body: (200, remote_backups.update_config(root, body)))
                return
            if self.path != '/backups/schedule':
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            self.backup_action(lambda body: (200, {'schedule': update_schedule(root, env_file, body),
                                                    'retention': inventory(root, env_file)['retention']}))

        def do_POST(self):
            if self.path == '/backups/reclaim-space':
                self.backup_action(lambda body: (202, set_reclaim(root, body, pending=True)))
                return
            if self.path == '/backups':
                self.backup_action(lambda body: (202, {'operation': create_backup(root, env_file, journal, body)}))
                return
            if self.path == '/backups/upload':
                self.upload()
                return
            if self.path.startswith('/backups/') and self.path.endswith('/restore'):
                name = self.path[len('/backups/'):-len('/restore')]
                self.backup_action(lambda body: (202, {'operation': start_restore(root, env_file, journal, name, body)}))
                return
            remote_actions = {
                '/backups/remote/test': lambda body: (200, remote_backups.test_connection(root, body)),
                '/backups/remote/key': lambda body: (201, remote_backups.create_key(root, body)),
                '/backups/remote/key/confirm': lambda body: (200, remote_backups.confirm_key(root, body)),
                '/backups/remote/fetch': lambda body: (202, {'operation': remote_backups.start_fetch(root, env_file, journal, body)}),
            }
            if self.path in remote_actions:
                self.backup_action(remote_actions[self.path])
                return
            if not self.authorized():
                return
            if self.path == '/runtime-switches':
                try:
                    body = self.read_body()
                except (ValueError, TypeError):
                    body = None
                code, payload = runtime_switch.submit(root, env_file, journal, None, body)
                self.respond(code, payload)
                if code == 202:
                    wake.set()
                return
            if self.path == '/storage-switches':
                try:
                    body = self.read_body()
                except (ValueError, TypeError):
                    body = None
                code, payload = storage_switch.submit(root, env_file, journal, body)
                self.respond(code, payload)
                if code == 202:
                    wake.set()
                return
            if self.path not in ('/updates', '/restarts', '/go-tasks'):
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length < 4096 or stop.is_set():
                    raise ValueError('Request cannot be accepted.')
                body = json.loads(self.rfile.read(length))
                reason = 'La transazione precedente richiede un ripristino.' if (directory / 'pending-distribution').exists() else None
                if self.path == '/restarts':
                    request = validate_restart_request(body, env_file)
                elif self.path == '/go-tasks':
                    if retired(root, env_file):
                        self.respond(410, {'code': 'retired', 'error': RETIRED})
                        return
                    request = validate_go_tasks_request(body, env_file)
                    # The web UI shows this refusal before anything is recorded.
                    if request['enabled']:
                        available = go_worker_available()
                        if available is None:
                            self.respond(503, {'error': CHECK_FAILED})
                            return
                        if not available:
                            self.respond(409, {'error': MISSING_WORKER})
                            return
                else:
                    request, reason = validate_request(body), blocked_reason()
                operation = journal.create(request, blocked_reason=reason)
                self.respond(202, {'operation': operation})
                wake.set()
            except (ValueError, TypeError, KeyError):
                self.respond(400, {'error': 'Invalid update request.'})
            except Conflict as exc:
                self.respond(409, {'error': str(exc)})

    class StatusHandler(Handler):
        def do_GET(self):
            self.respond(405, {'error': 'Method not allowed.'})

        # The status socket is world-writable: it serves only the owner status.
        do_PUT = do_PATCH = do_DELETE = do_GET

        def do_POST(self):
            if self.path != '/instance-update-status':
                self.respond(404, {'error': 'Unknown endpoint.'})
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length < 8192:
                    raise AccessDenied()
                body = json.loads(self.rfile.read(length))
                if body != {}:
                    raise AccessDenied()
                authorization = self.headers.get('Authorization', '')
                if not authorization.startswith('Bearer '):
                    raise AccessDenied()
                actor = authenticate_access_token(authorization[7:], read_env(env_file))
                require_current_owner(root, env_file, actor)
                self.respond(200, {'is_owner': True, **status_payload(),
                                   'runtime': runtime_switch.status(root, env_file, journal, None)})
            except (AccessDenied, ValueError, TypeError, KeyError):
                self.respond(403, {'error': 'Access denied.'})
            except OwnershipUnavailable:
                self.respond(503, {'error': 'La verifica del proprietario non è momentaneamente disponibile.'})

    def work():
        last_schedule_check = 0.0
        while not stop.is_set():
            runtime_switch.recover(root, env_file, journal, None)
            reconcile_restarts(journal)
            if time.monotonic() - last_schedule_check >= 30:
                last_schedule_check = time.monotonic()
                try:
                    schedule_tick(root, env_file, journal)
                except Exception:
                    # A broken schedule file must never stop updates or restarts.
                    traceback.print_exc()
                try:
                    # Uploads run in their own thread: nothing here waits for them.
                    uploader.kick()
                except Exception:
                    traceback.print_exc()
            pending = next((item for item in journal.records() if item['status'] == 'queued'), None)
            if pending:
                if pending.get('kind') == 'restart':
                    launch_restart(root, env_file, journal, pending)
                elif pending.get('kind') == 'backup':
                    run_backup(root, env_file, journal, pending)
                    uploader.kick()
                elif pending.get('kind') == 'restore':
                    run_restore(root, env_file, journal, pending)
                    # The restore takes a pre-restore backup: copy it off-site too.
                    uploader.kick()
                elif pending.get('kind') == 'fetch':
                    remote_backups.run_fetch(root, env_file, journal, pending)
                elif pending.get('kind') == 'runtime_switch':
                    runtime_switch.run(root, env_file, journal, None, pending)
                elif pending.get('kind') == 'storage_switch':
                    storage_switch.run(root, env_file, journal, pending)
                elif pending.get('kind') == 'go_tasks':
                    apply_go_tasks(root, env_file, journal, pending)
                else:
                    engine.execute(pending)
            else:
                wake.wait(2)
                wake.clear()

    socket_path = api_directory / 'runner.sock'
    socket_path.unlink(missing_ok=True)
    server = Server(str(socket_path), Handler)
    os.chown(socket_path, 10001, 10001)
    os.chmod(socket_path, 0o660)
    status_directory = Path('/run/assozeta-update-status')
    status_directory.mkdir(mode=0o755, exist_ok=True)
    status_path = status_directory / 'status.sock'
    status_path.unlink(missing_ok=True)
    status_server = Server(str(status_path), StatusHandler)
    os.chmod(status_path, 0o666)
    status_thread = threading.Thread(target=status_server.serve_forever, kwargs={'poll_interval': 0.5})
    notices_server = notices.start(notices.DIRECTORY, notices_token,
                                   lambda: notices.backup_failures(status_payload(), backup_inventory()))
    notices_path = notices.DIRECTORY / notices.SOCKET
    os.chown(notices_path, 10001, 10001)
    status_thread.start()
    worker = threading.Thread(target=work)
    worker.start()

    def shutdown(signum, frame):
        stop.set()
        wake.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        stop.set()
        wake.set()
        worker.join()
        notices_server.shutdown()
        notices_server.server_close()
        notices_path.unlink(missing_ok=True)
        status_server.shutdown()
        status_thread.join()
        status_server.server_close()
        status_path.unlink(missing_ok=True)
        server.server_close()
        socket_path.unlink(missing_ok=True)
        lock.close()


if __name__ == '__main__':
    serve(sys.argv[1], sys.argv[2])
