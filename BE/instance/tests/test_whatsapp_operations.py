from unittest.mock import patch
from uuid import uuid4

from application.tests.base import BaseAPITestCase
from application.tests.fixtures.factories import create_test_user
from communications.models import WhatsAppDelivery, WhatsAppReceipt
from communications.whatsapp import deliver_one, record_status
from communications.whatsapp_provider import CloudAPI, ProviderError, template_info
from django.utils import timezone
from instance.integration_probe import verify_integration


class WhatsAppOperationsTests(BaseAPITestCase):
    endpoint = '/instance/admin/whatsapp'
    settings_url = '/instance/admin/integrations/whatsapp'
    template = {'name': 'reminder', 'language': 'it', 'status': 'APPROVED',
                'components': [{'type': 'BODY', 'text': 'Ciao {{1}}, ci vediamo alle {{2}}.'}]}

    def configure(self, enabled=True, revision=0, **changes):
        result = self.client.put(self.settings_url, {
            'enabled': enabled, 'revision': revision, 'notification_routes': '{}',
            'phone_number_id': '1234567', 'business_account_id': '7654321',
            'access_token': 'fixture-access', 'webhook_verify_token': 'fixture-verify',
            'app_secret': 'fixture-secret', **changes,
        }, format='json')
        self.assertEqual(result.status_code, 200)

    def post(self, action, **data):
        return self.client.post(self.endpoint, {'revision': 1, 'action': action, **data}, format='json')

    def test_isolated_sender_probe_uses_only_saved_sender_and_encrypted_token(self):
        from instance.diagnostic_probe import probe

        self.configure(enabled=False)
        with patch('instance.probe_runner.run_probe', side_effect=probe) as run, patch(
            'instance.integration_probe.get_json', return_value=({'id': '1234567'}, None),
        ) as fetch, patch('instance.integration_probe.effective_integration') as reload_config:
            response = self.client.post(self.settings_url + '/test', {'revision': 1}, format='json')
        self.assertEqual(response.data['status'], 'passed')
        name, payload = run.call_args.args
        self.assertEqual(name, 'integration_whatsapp')
        self.assertEqual(set(payload), {'revision', 'phone_number_id', 'encrypted_token'})
        self.assertNotIn('fixture-', str(payload))
        self.assertEqual(fetch.call_args.args[1], {'Authorization': 'Bearer fixture-access'})
        reload_config.assert_not_called()

    def test_denied_for_unrelated_users(self):
        client = self.create_authenticated_client(create_test_user())
        self.assertEqual(client.get(self.endpoint).status_code, 403)
        self.assertEqual(client.post(self.endpoint, {'action': 'list'}, format='json').status_code, 403)

    def test_probe_and_template_review_while_disabled_never_send(self):
        self.configure(enabled=False)
        with patch('instance.integration_probe.get_json', return_value=({'id': '1234567'}, None)):
            self.assertEqual(verify_integration('whatsapp', 1)['status'], 'passed')
        with patch.object(CloudAPI, 'list_templates', return_value=[
            self.template, {**self.template, 'status': 'PENDING'},
            {**self.template, 'components': [{'type': 'HEADER'}, *self.template['components']]},
        ]) as listing:
            self.assertEqual(self.post('list', revision=0).status_code, 409)
            result = self.post('list')
            listing.assert_called_once_with(approved_only=False)
            choices = result.json()['templates']
            self.assertEqual([t['supported'] for t in choices], [True, False, False])
            self.assertEqual(choices[0]['parameter_count'], 2)
            self.assertNotIn('fixture-', str(result.json()))
            self.assertEqual(self.post('send', confirmed=True).status_code, 400)
        self.assertFalse(WhatsAppDelivery.objects.exists())

    def test_registration_confirmed_and_validated(self):
        self.configure(enabled=False)
        data = dict(name='reminder', language='it', body=self.template['components'][0]['text'])
        with patch.object(CloudAPI, 'register_template', return_value={'status': 'PENDING', 'id': 'fixture-access'}) as register:
            self.assertEqual(self.post('register', **data).status_code, 400)
            self.assertEqual(self.post('register', **data, confirmed=True).status_code, 400)
            register.assert_not_called()
            result = self.post('register', **data, examples=['Giulia', '18.30'], confirmed=True)
            self.assertEqual(result.json(), {'status': 'PENDING'})
            definition = register.call_args.args[0]
            self.assertEqual(definition['components'][0]['example']['body_text'], [['Giulia', '18.30']])
            self.assertEqual(definition['category'], 'UTILITY')
            self.assertEqual(self.post('register', **data, examples=['Giulia', '18.30'], confirmed=True).status_code, 429)

    def test_invalid_values_and_no_provider_leak(self):
        self.configure()
        for text in ('Ciao {{2}}', 'Ciao {{name}}', 'A {{1}} {{1}}', 'A {{{1}}}', 'A {{1}} {{3}}'):
            info = template_info({**self.template, 'components': [{'type': 'BODY', 'text': text}]})
            self.assertFalse(info['supported'])
        with patch.object(CloudAPI, 'list_templates', side_effect=ProviderError('190', 'fixture-access')):
            result = self.post('list')
            self.assertEqual(result.status_code, 502)
            self.assertNotIn('fixture-', str(result.json()))
        with patch.object(CloudAPI, 'list_templates', return_value=[{**self.template, 'name': 'fixture-secret'}]):
            self.assertEqual(self.post('list').status_code, 502)

    def queue(self):
        fields = dict(request_id=str(uuid4()), recipient='0039 333 1234567', name='reminder', language='it',
                      body=self.template['components'][0]['text'], parameters=['Giulia', '18.30'])
        with patch.object(CloudAPI, 'get_template', return_value=self.template):
            self.assertEqual(self.post('send', **fields).status_code, 400)
            fields['confirmed'] = True
            self.assertEqual(self.post('send', **{**fields, 'body': 'changed'}).status_code, 409)
            self.assertEqual(self.post('send', **{**fields, 'parameters': ['X', 'Y\nZ']}).status_code, 400)
            first = self.post('send', **fields)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json()['status'], 'queued')
            self.assertEqual(first.json(), self.post('send', **fields).json())
            self.assertEqual(self.post('send', **{**fields, 'recipient': '+393338765432'}).status_code, 409)
        return WhatsAppDelivery.objects.get()

    @patch('communications.whatsapp.outbox.installed', return_value=False)
    def test_confirmed_test_uses_outbox_and_receipts(self, _):
        self.configure()
        delivery = self.queue()
        with patch.object(CloudAPI, '_send', return_value='wamid.test') as send:
            self.assertTrue(deliver_one(CloudAPI()))
            content = send.call_args.args[2]
            self.assertEqual(content['components'][0]['parameters'], [{'type': 'text', 'text': 'Giulia'}, {'type': 'text', 'text': '18.30'}])
        record_status({'provider_message_id': 'wamid.test', 'status': 'delivered', 'reference': str(delivery.pk),
                       'occurred_at': timezone.now(), 'error_code': '', 'error_message': ''})
        self.assertTrue(WhatsAppReceipt.objects.exists())
        history = self.client.get(self.endpoint).json()
        self.assertIsNotNone(history['last_receipt_at'])
        self.assertEqual(history['deliveries'][0]['status'], 'delivered')
        self.assertNotIn('Giulia', str(history))
        self.assertNotIn('3331234567', str(history))

    @patch('communications.whatsapp.outbox.installed', return_value=False)
    def test_sender_switch_cancels_the_wrong_send(self, _):
        self.configure()
        delivery = self.queue()
        self.configure(revision=1, phone_number_id='7654321')
        with patch.object(CloudAPI, '_send') as send:
            self.assertTrue(deliver_one(CloudAPI()))
            send.assert_not_called()
        delivery.refresh_from_db()
        self.assertEqual(delivery.error_code, 'sender_changed')
        self.assertEqual(self.client.get(self.endpoint).json()['deliveries'], [])

    def test_activity_hides_composer_and_legacy_event_contacts(self):
        self.configure()
        for kind in ('composer:123:456', 'test:789:000', 'payment'):
            WhatsAppDelivery.objects.create(event_type=kind, recipient='+393331234567', body='Giulia',
                                             template_name='private', error_message='private failure')
        history = self.client.get(self.endpoint).json()
        [item] = history['deliveries']
        self.assertEqual((item['event'], item['recipient'], item['id']), ('payment', '', ''))
        for private in ('Giulia', '3331234567', 'private'):
            self.assertNotIn(private, str(history))

    @patch('communications.whatsapp.outbox.installed', return_value=False)
    def test_uncertain_test_send_never_blindly_retried(self, _):
        self.configure()
        delivery = self.queue()
        with patch.object(CloudAPI, '_send', side_effect=ProviderError('network', 'fixture', True)) as send:
            self.assertTrue(deliver_one(CloudAPI()))
            self.assertFalse(deliver_one(CloudAPI()))
            send.assert_called_once()
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, 'unknown')
        record_status({'provider_message_id': 'wamid.late', 'status': 'delivered', 'reference': str(delivery.pk),
                       'occurred_at': timezone.now(), 'error_code': '', 'error_message': ''})
        delivery.refresh_from_db()
        self.assertEqual((delivery.status, delivery.provider_message_id, delivery.error_code), ('delivered', 'wamid.late', ''))
