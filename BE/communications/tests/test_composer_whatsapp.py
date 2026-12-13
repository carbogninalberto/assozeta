import json
from unittest.mock import patch

from django.test import override_settings

from application.models import Associate
from application.tests.base import BaseAPITestCase
from application.tests.fixtures.factories import create_test_sport_association
from communications.models import MessageTemplate, OutgoingMessage, WhatsAppDelivery
from communications.whatsapp import deliver_one
from communications.whatsapp_provider import CloudAPI


@override_settings(WHATSAPP_PHONE_NUMBER_ID='12345', WHATSAPP_BUSINESS_ACCOUNT_ID='67890',
                   WHATSAPP_ACCESS_TOKEN='access-fixture', WHATSAPP_APP_SECRET='secret-fixture',
                   WHATSAPP_WEBHOOK_VERIFY_TOKEN='token-fixture')
class ComposerWhatsAppTests(BaseAPITestCase):
    templates = '/communications/settings/message-templates'

    def setUp(self):
        super().setUp()
        recipient = Associate.objects.create(sport_association=self.sport_association, first_name='Giulia',
                                             last_name='Rossi', phone='0039 333 1234567')
        self.url = f'/communications/outgoing/recipients/{recipient.pk}'
        self.raw = {'name': 'invito', 'language': 'it', 'status': 'APPROVED',
                    'components': [{'type': 'BODY', 'text': 'Ciao {{1}}, alle {{2}}.'}]}
        fake = patch.object(CloudAPI, 'list_templates', return_value=[
            self.raw, {**self.raw, 'status': 'PENDING'},
            {**self.raw, 'components': [{'type': 'BODY', 'text': 'echo access-fixture'}]},
        ])
        self.lookup = fake.start()
        self.addCleanup(fake.stop)
        self.fields = {'name': 'Invito', 'locale': 'it', 'channel': 'whatsapp', 'whatsapp_template': 'invito/it',
                       'body': 'Ciao {{customer_name}}, alle {{time}}.', 'is_default': True}

    def post(self, url, data, status=200):
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status, response.content)
        return response.json().get('data')

    def make_preview(self):
        self.post(self.templates, self.fields, 201)
        return self.post(self.url, {'channel': 'whatsapp', 'locale': 'it', 'time': '17:00',
                                    'whatsapp_template': 'invito/it'}, 201)

    def test_exact_edits_one_outbox_row_and_delivery_status(self):
        for url in (self.templates, self.url):
            catalog = self.client.get(url + '?whatsapp=1').json()['whatsapp']
            self.assertEqual(len(catalog['templates']), 1)
            self.assertNotIn('fixture', str(catalog))
        preview = self.make_preview()
        self.assertEqual(preview['whatsapp']['parameters'], ['Giulia Rossi', '17:00'])
        self.assertTrue(preview['can_send'])
        self.assertNotIn('12345:67890', str(preview))
        url = f"/communications/outgoing/previews/{preview['id']}"
        action = {'action': 'send', 'parameters': ['Giulia Rossi', '18:30'], 'body': 'Ciao Giulia Rossi, alle 18:30.'}
        self.post(url, {**action, 'body': 'Testo alterato'}, 400)
        self.post(url, {**action, 'parameters': ['wrong\nvalue', '18:30']}, 400)
        self.assertFalse(WhatsAppDelivery.objects.exists())
        self.assertEqual(self.post(url, action)['status'], 'queued')
        self.lookup.reset_mock()
        self.assertEqual(self.post(url, action)['status'], 'queued')
        self.lookup.assert_not_called()
        self.post(url, {**action, 'parameters': ['Different', '18:30']}, 409)
        outgoing, queued = OutgoingMessage.objects.get(), WhatsAppDelivery.objects.get()
        self.assertEqual(outgoing.rendered_body, 'Ciao Giulia Rossi, alle 17:00.')
        self.assertEqual(outgoing.body, action['body'])
        self.assertEqual(outgoing.id, queued.id)
        self.assertEqual(queued.event_type, 'composer:12345:67890:multi')
        self.assertEqual(json.loads(queued.body), action['parameters'])
        self.assertEqual(queued.recipient, '+393331234567')
        with patch('communications.whatsapp.outbox.installed', return_value=False), patch.object(
            CloudAPI, '_send', return_value='wamid.test'
        ) as send:
            self.assertTrue(deliver_one(CloudAPI()))
            payload = send.call_args.args[2]
            self.assertEqual([p['text'] for p in payload['components'][0]['parameters']], action['parameters'])
        self.assertEqual(self.post(url, action)['status'], 'sent')

    def test_stale_translation_sender_or_local_template(self):
        preview = self.make_preview()
        url = f"/communications/outgoing/previews/{preview['id']}"
        data = {'action': 'send', 'body': preview['body'], 'parameters': preview['whatsapp']['parameters']}
        with self.settings(WHATSAPP_PHONE_NUMBER_ID='99999'):
            self.post(url, data, 409)
        with self.settings(WHATSAPP_ACCESS_TOKEN=''):
            self.post(url, data, 409)
        self.raw['components'][0]['text'] = 'Ciao {{1}}, alle {{2}}!'
        self.post(url, data, 409)
        self.raw['components'][0]['text'] = 'Ciao {{1}}, alle {{2}}.'
        self.client.patch(self.templates + '/' + preview['template_id'], {'enabled': False}, format='json')
        self.post(url, data, 409)
        self.assertEqual(self.post(url, {'action': 'discard'})['status'], 'discarded')
        self.assertFalse(WhatsAppDelivery.objects.exists())

    def test_reopening_shows_unsettled_outcome_and_blocks_a_second_submission(self):
        first = self.make_preview()
        second = self.post(self.url, {'channel': 'whatsapp', 'locale': 'it', 'time': '17:00',
                                      'whatsapp_template': 'invito/it'}, 201)
        url = '/communications/outgoing/previews/'
        data = {'action': 'send', 'body': first['body'], 'parameters': first['whatsapp']['parameters']}
        self.post(url + first['id'], data)
        for status in ('queued', 'unknown'):
            WhatsAppDelivery.objects.update(status=status)
            self.assertEqual(self.client.get(self.url).json()['data']['latest_whatsapp'],
                             {'body': first['body'], 'status': status})
            self.post(url + second['id'], data, 409)
        self.assertEqual(WhatsAppDelivery.objects.count(), 1)
        WhatsAppDelivery.objects.update(status='delivered')
        self.assertEqual(self.post(url + second['id'], data)['status'], 'queued')
        Associate.objects.filter(pk=OutgoingMessage.objects.get(pk=first['id']).recipient_id).update(phone='+393335555555')
        self.post(url + first['id'], data, 409)
        self.assertNotIn('latest_whatsapp', self.client.get(self.url).json()['data'])

    def test_wrapper_static_manual_and_foreign_association(self):
        self.raw['components'][0]['text'] = 'Avviso. {{1}} A presto!'
        sample = self.post(self.templates + '/sample', self.fields)
        self.assertEqual(sample['body'], 'Avviso. Ciao Giulia Rossi, alle 18:30. A presto!')
        preview = self.make_preview()
        self.assertEqual(preview['body'], 'Avviso. Ciao Giulia Rossi, alle 17:00. A presto!')
        manual = self.post(self.url, {'channel': 'whatsapp', 'locale': 'it', 'time': '17:00'}, 201)
        self.assertTrue(manual['can_open_whatsapp'])
        self.raw['components'][0]['text'] = 'Testo fisso'
        self.post(self.templates, self.fields, 400)
        self.fields['body'] = 'Testo fisso'
        self.assertEqual(self.make_preview()['whatsapp']['parameters'], [])
        self.lookup.reset_mock()
        self.client.force_authenticate(user=create_test_sport_association().user)
        self.assertEqual(self.client.get(self.templates + '?whatsapp=1').json()['whatsapp']['templates'], [])
        self.post(self.templates, self.fields, 400)
        self.lookup.assert_not_called()
