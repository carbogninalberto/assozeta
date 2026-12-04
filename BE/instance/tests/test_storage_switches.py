from unittest.mock import patch
from uuid import uuid4

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from application.models import SportAssociation, User
from instance.models import InstanceConfiguration

PASSWORD = 'Storage-owner-placeholder-1'
PATH = '/instance/admin/storage-switches'


@override_settings(
    ASSOZETA_DEPLOYMENT_MODE='production',
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}},
)
class InstanceStorageSwitchTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(username='storage-owner', password=PASSWORD, role=User.ASSOCIATION)
        association = SportAssociation.objects.create(user=self.owner, denomination='Storage ASD')
        InstanceConfiguration.objects.create(
            domain='storage.example.test', name='Storage ASD', primary_association=association,
        )
        self.client.force_authenticate(user=self.owner)

    def body(self, **changes):
        return {
            'request_id': str(uuid4()),
            'target': 'garage',
            'password': PASSWORD,
            **changes,
        }

    @patch('instance.administration.runner_response')
    def test_owner_switch_relays_the_private_runner_contract(self, runner):
        request_id = str(uuid4()).upper()
        accepted = {
            'operation': {'id': 'storage-job', 'kind': 'storage_switch', 'status': 'queued'},
            'storage': {'effective': 'garage', 'target': 'garage'},
        }
        runner.return_value = (202, accepted)

        response = self.client.post(PATH, self.body(request_id=request_id, target='garage'), format='json')

        self.assertEqual((response.status_code, response.json()), (202, accepted))
        self.assertEqual(response['Cache-Control'], 'no-store')
        runner.assert_called_once_with('POST', '/storage-switches', {
            'request_id': request_id.lower(),
            'actor_id': str(self.owner.pk),
            'target': 'garage',
        }, timeout=30)

    @patch('instance.administration.runner_response')
    def test_owner_check_uses_the_authenticated_actor_not_a_requested_user(self, runner):
        outsider = User.objects.create_user(username='storage-outsider', role=User.ASSOCIATION)
        self.client.force_authenticate(user=outsider)
        self.assertEqual(
            self.client.post(PATH, self.body(), format='json', HTTP_USER_ID=str(self.owner.pk)).status_code,
            403,
        )
        runner.assert_not_called()

        self.client.force_authenticate(user=self.owner)
        runner.return_value = (202, {'operation': {'id': 'storage-job', 'status': 'queued'}})
        response = self.client.post(
            PATH,
            self.body(),
            format='json',
            HTTP_USER_ID=str(outsider.pk),
            HTTP_X_IMPERSONATION_ID='ignored-for-instance-administration',
        )
        self.assertEqual(response.status_code, 202)
        runner.assert_called_once()

    @patch('instance.administration.runner_response')
    def test_invalid_body_is_refused_before_password_and_runner(self, runner):
        valid = self.body()
        cases = [
            {},
            {**valid, 'extra': True},
            {key: value for key, value in valid.items() if key != 'request_id'},
            {key: value for key, value in valid.items() if key != 'target'},
            {key: value for key, value in valid.items() if key != 'password'},
            {**valid, 'request_id': 'not-a-uuid'},
            {**valid, 'target': 'minIO'},
            {**valid, 'target': 'other'},
            [valid],
        ]
        for body in cases:
            with self.subTest(body=body):
                response = self.client.post(PATH, body, format='json')
                self.assertEqual((response.status_code, response.json()), (400, {'error': 'Richiesta non valida.'}))
        runner.assert_not_called()

    @patch('instance.administration.runner_response')
    def test_password_confirmation_precedes_the_runner(self, runner):
        response = self.client.post(PATH, self.body(password='wrong'), format='json')
        self.assertEqual((response.status_code, response.json()), (400, {'error': 'Password non corretta.'}))
        runner.assert_not_called()

        response = self.client.post(PATH, self.body(password=''), format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.json())
        runner.assert_not_called()

    @patch('instance.administration.runner_response')
    def test_runner_status_and_body_are_returned_unchanged(self, runner):
        rejected = {
            'error': 'Trasferimento non completato.',
            'code': 'storage_copy_failed',
            'storage': {'effective': 'minio', 'target': 'garage'},
            'active': {'id': 'storage-job', 'storage': {'target': 'garage', 'status': 'failed'}},
        }
        runner.return_value = (409, rejected)
        response = self.client.post(PATH, self.body(target='minio'), format='json')
        self.assertEqual((response.status_code, response.json()), (409, rejected))
        self.assertEqual(response['Cache-Control'], 'no-store')

    def test_route_has_no_separate_get(self):
        response = self.client.get(PATH)
        self.assertEqual(response.status_code, 405)
        self.assertEqual(set(response['Allow'].replace(' ', '').split(',')), {'POST', 'OPTIONS'})

    @patch('instance.administration.call_runner')
    def test_updates_status_keeps_storage_in_runner_active_and_history(self, runner):
        status = {
            'available': True,
            'protocol': 1,
            'storage': {'effective': 'minio', 'target': None, 'status': 'idle'},
            'active': {'id': 'active-job', 'storage': {'effective': 'minio', 'target': 'garage'}},
            'history': [
                {'id': 'old-job', 'storage': {'effective': 'garage', 'target': 'minio'}},
            ],
        }
        runner.return_value = status

        response = self.client.get('/instance/admin/updates')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), status)
        runner.assert_called_once_with('GET', '/status')
