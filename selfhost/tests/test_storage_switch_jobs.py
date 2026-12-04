"""Owner storage-switch queue, leases and interruption contracts without Docker."""
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'selfhost/updater'), str(ROOT / 'BE/instance')]

from common import update_env
from journal import Journal
from server import runner_status
import proxy_readiness
import storage_switch

SECRET = 'fixture-private-credential'


class StorageSwitchJobTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = self.root / '.env'
        self.env.write_text(
            'ASSOZETA_VERSION=v1.1.0\n'
            'ASSOZETA_STORAGE_BACKEND=minio\n'
            'AWS_S3_ENDPOINT_URL=http://minio:9000\n'
            'AWS_S3_REGION_NAME=us-east-1\n'
            f'AWS_SECRET_ACCESS_KEY={SECRET}\n'
            'STORE_ON_DISK=False\n'
        )
        (self.root / 'config').mkdir()
        (self.root / 'config/compose.garage.yml').write_text('services: {}\n')
        self.cli = self.root / 'bin/assozeta'
        self.cli.parent.mkdir()
        self.cli.write_text('''#!/bin/sh
case "$command" in
    storage-switch) storage_switch_prod "$@" ;;
esac
storage_switch_prod() { return 1; }
''')
        self.cli.chmod(0o755)
        self.journal = Journal(self.root / '.updater/operations.sqlite3')

    def body(self, target='garage', *, request_id=None):
        return {'request_id': request_id or str(uuid4()), 'actor_id': str(uuid4()), 'target': target}

    def queue(self, target='garage'):
        body = self.body(target)
        code, payload = storage_switch.submit(self.root, self.env, self.journal, body)
        self.assertEqual(code, 202, payload)
        return body, payload['operation']

    def fake_cli(self, *, wait_for_shared_lease=False, fail=False):
        blocking = '' if wait_for_shared_lease else ' | fcntl.LOCK_NB'
        exit_code = 7 if fail else 0
        self.cli.write_text(f'''#!{sys.executable}
# Installed command marker: storage-switch) storage_switch_prod
from contextlib import ExitStack
import fcntl
import os
from pathlib import Path
import sys

assert sys.argv[1:] == ['storage-switch', os.environ['TEST_TARGET']], sys.argv
assert os.environ['ASSOZETA_STORAGE_SWITCH_FROM_UPDATER'] == '1'
root = Path(os.environ['ASSOZETA_INSTALL_ROOT'])
(root / '.events').write_text('called\\n')
with ExitStack() as stack:
    for name in ('.lifecycle.flock', '.operations/lifecycle.lock'):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = stack.enter_context(path.open('a'))
        fcntl.flock(handle, fcntl.LOCK_EX{blocking})
    if os.environ['TEST_FAIL'] == '1':
        print('{SECRET}', flush=True)
        print('{SECRET}', file=sys.stderr, flush=True)
        raise SystemExit({exit_code})
    path = root / '.env'
    lines = []
    for line in path.read_text().splitlines():
        if line.startswith('ASSOZETA_STORAGE_BACKEND='):
            line = 'ASSOZETA_STORAGE_BACKEND=garage'
        elif line.startswith('AWS_S3_ENDPOINT_URL='):
            line = 'AWS_S3_ENDPOINT_URL=http://garage:3900'
        elif line.startswith('AWS_S3_REGION_NAME='):
            line = 'AWS_S3_REGION_NAME=garage'
        lines.append(line)
    path.write_text('\\n'.join(lines) + '\\n')
''')
        self.cli.chmod(0o755)

    def test_status_uses_the_installed_cli_and_current_journal(self):
        self.assertEqual(storage_switch.status(self.root, self.env, self.journal),
                         {'backend': 'minio', 'can_switch': True, 'reason': None})
        operation = self.journal.create(self.body('garage'))
        active = storage_switch.status(self.root, self.env, self.journal)
        self.assertEqual((active['backend'], active['can_switch']), ('minio', False))
        self.assertTrue(active['reason'])
        runner = runner_status(self.root, self.env, self.journal)
        self.assertEqual(runner['storage'], active)
        self.journal.update(operation['id'], status='failed', stage='failed')
        self.cli.unlink()
        unavailable = storage_switch.status(self.root, self.env, self.journal)
        self.assertEqual(unavailable['backend'], 'minio')
        self.assertFalse(unavailable['can_switch'])
        self.assertIn('non supporta', unavailable['reason'])

    def test_status_never_guesses_an_invalid_backend(self):
        update_env(self.env, {'ASSOZETA_STORAGE_BACKEND': 'filesystem'})
        self.assertEqual(storage_switch.status(self.root, self.env, self.journal),
                         {'backend': None, 'can_switch': False,
                          'reason': 'ASSOZETA_STORAGE_BACKEND deve essere minio o garage.'})

    def test_submission_is_exact_idempotent_and_serialized(self):
        body, operation = self.queue()
        self.assertEqual((operation['kind'], operation['target'], operation['status']),
                         ('storage_switch', 'garage', 'queued'))
        replayed_code, replayed = storage_switch.submit(self.root, self.env, self.journal, body)
        self.assertEqual(replayed_code, 202)
        self.assertEqual(replayed['operation']['id'], operation['id'])
        self.assertEqual(len(self.journal.records()), 1)
        conflict, payload = storage_switch.submit(
            self.root, self.env, self.journal, {**body, 'target': 'minio'})
        self.assertEqual(conflict, 409)
        self.assertEqual(payload['code'], 'idempotency_conflict')
        conflict, payload = storage_switch.submit(self.root, self.env, self.journal, self.body())
        self.assertEqual((conflict, payload['code']), (409, 'operation_in_progress'))
        for invalid in ({**body, 'extra': True}, {**body, 'target': 'filesystem'},
                        {**body, 'request_id': 'not-a-uuid'}, []):
            with self.subTest(body=invalid):
                code, payload = storage_switch.submit(self.root, self.env, self.journal, invalid)
                self.assertEqual((code, payload['code']), (400, 'invalid_request'))

    def test_same_target_is_rejected_but_a_stale_queued_target_becomes_a_noop(self):
        code, payload = storage_switch.submit(self.root, self.env, self.journal, self.body('minio'))
        self.assertEqual((code, payload['code']), (409, 'already_selected'))
        _, operation = self.queue('garage')
        update_env(self.env, {'ASSOZETA_STORAGE_BACKEND': 'garage',
                              'AWS_S3_ENDPOINT_URL': 'http://garage:3900',
                              'AWS_S3_REGION_NAME': 'garage'})
        record = self.journal.records()[0]
        final = storage_switch.run(self.root, self.env, self.journal, record)
        self.assertEqual((final['status'], final['outcome'], final['stage']),
                         ('succeeded', 'noop', 'completed'))
        self.assertFalse((self.root / '.events').exists())
        self.assertEqual(self.journal.records()[0]['id'], operation['id'])

    def test_runner_readiness_checks_the_web_container_on_a_local_installation(self):
        update_env(self.env, {'APP_URL': 'http://localhost:5801', 'SITE_ADDRESS': 'http://localhost:5801'})
        with patch('proxy_readiness.subprocess.run') as run:
            run.return_value.returncode = 0
            self.assertEqual(proxy_readiness.check_url(self.root, self.env, 'http://localhost:5801/api/readyz'), 0)
        command = run.call_args.args[0]
        self.assertIn('web', command)
        self.assertEqual(command[command.index('exec'):], [
            'exec', '-T', 'web', 'wget', '-T', '10', '-q', '-O', '/dev/null',
            '--header', 'Host: localhost:5801', 'http://127.0.0.1:5801/api/readyz',
        ])

    def test_installed_cli_runs_under_its_own_leases_and_output_is_not_published(self):
        _, operation = self.queue('garage')
        self.fake_cli()
        with patch.dict(os.environ, {'TEST_TARGET': 'garage', 'TEST_FAIL': '0'}):
            final = storage_switch.run(self.root, self.env, self.journal, self.journal.records()[0])
        self.assertEqual((final['status'], final['outcome'], final['stage']),
                         ('succeeded', 'committed', 'completed'))
        self.assertEqual((self.root / '.events').read_text(), 'called\n')
        self.assertEqual((self.root / '.lifecycle.flock').stat().st_mode & 0o777, 0o644)
        self.assertEqual(storage_switch.status(self.root, self.env, self.journal)['backend'], 'garage')
        self.assertEqual(operation['id'], final['id'])
        log = self.root / f'.updater/logs/{operation["id"]}.log'
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        published = json.dumps(self.journal.records()) + log.read_text()
        self.assertNotIn(SECRET, published)
        update_env(self.env, {'AWS_SECRET_ACCESS_KEY': SECRET})

    def test_owner_request_shared_lease_is_waited_for_without_runner_side_deadlock(self):
        self.fake_cli(wait_for_shared_lease=True)
        _, operation = self.queue('garage')
        lease = (self.root / '.operations/lifecycle.lock')
        lease.parent.mkdir()
        handle = lease.open('a')
        fcntl.flock(handle, fcntl.LOCK_SH)
        release = threading.Timer(0.4, handle.close)
        release.start()
        try:
            with patch.dict(os.environ, {'TEST_TARGET': 'garage', 'TEST_FAIL': '0'}):
                final = storage_switch.run(self.root, self.env, self.journal, self.journal.records()[0])
        finally:
            release.join()
        self.assertEqual((final['status'], final['outcome']), ('succeeded', 'committed'))
        self.assertEqual(self.journal.records()[0]['id'], operation['id'])

    def test_command_failure_keeps_source_and_never_leaks_subprocess_output(self):
        self.fake_cli(fail=True)
        _, operation = self.queue('garage')
        before = self.env.read_bytes()
        with patch.dict(os.environ, {'TEST_TARGET': 'garage', 'TEST_FAIL': '1'}):
            final = storage_switch.run(self.root, self.env, self.journal, self.journal.records()[0])
        self.assertEqual((final['status'], final['error_code'], final['outcome']),
                         ('failed', 'command_failed', 'failed'))
        self.assertEqual(self.env.read_bytes(), before)
        log = self.root / f'.updater/logs/{operation["id"]}.log'
        published = json.dumps(self.journal.records()) + log.read_text()
        self.assertNotIn(SECRET, published)

    def test_interrupted_selection_is_never_blindly_retried(self):
        for backend, expected in (('garage', 'resume_required'), ('minio', 'interrupted')):
            with self.subTest(backend=backend):
                _, operation = self.queue('garage')
                self.journal.update(operation['id'], status='running', stage='storage-switch')
                update_env(self.env, {
                    'ASSOZETA_STORAGE_BACKEND': backend,
                    'AWS_S3_ENDPOINT_URL': f'http://{backend}:{3900 if backend == "garage" else 9000}',
                    'AWS_S3_REGION_NAME': 'garage' if backend == 'garage' else 'us-east-1',
                })
                changed = storage_switch.recover_interrupted(self.root, self.env, self.journal)
                self.assertEqual((changed[0]['status'], changed[0]['error_code']), ('failed', expected))
                self.assertEqual(changed[0]['outcome'], 'interrupted')
                update_env(self.env, {
                    'ASSOZETA_STORAGE_BACKEND': 'minio',
                    'AWS_S3_ENDPOINT_URL': 'http://minio:9000',
                    'AWS_S3_REGION_NAME': 'us-east-1',
                })


if __name__ == '__main__':
    unittest.main()
