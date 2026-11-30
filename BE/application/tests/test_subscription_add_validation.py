"""subscription/add answers a missing or unreadable birth date and a minor without a tutor with field errors."""
import copy
import uuid

from application.models import Associate
from application.models.subscriptions_models import Subscription
from application.tests.base import BaseAPITestCase


def new_tax_code():
    return f'VLDVLD10A01{uuid.uuid4().hex[:4].upper()}G'


def body(born_date='10/02/1990', is_minor=False, tutor=None):
    return {
        'new_user_account': {'new_member': False},
        'associate_data': {'type': 1, 'is_minor': is_minor, 'first_name': 'Vale', 'last_name': 'Valida', 'sex': 'F',
                           'tax_code': new_tax_code(), 'born_date': born_date},
        'associate_tutor_data': tutor,
        'signature': {'there_is_signature': False, 'data': ''},
        'medical_certificate': {'medical_id': None},
    }


class SubscriptionAddValidationTests(BaseAPITestCase):
    def post(self, data):
        return self.client.post('/subscription/add', copy.deepcopy(data), format='json', HTTP_ACCEPT_LANGUAGE='en')

    def assert_nothing_created(self):
        self.assertFalse(Associate.objects.filter(last_name='Valida').exists())
        self.assertFalse(Subscription.objects.filter(associate__last_name='Valida').exists())

    def test_missing_or_blank_birth_date_is_required(self):
        missing = body()
        del missing['associate_data']['born_date']
        for data in (missing, body(born_date=''), body(born_date='  '), body(born_date=None)):
            response = self.post(data)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(), {'born_date': ['This field is required.']})
        self.assert_nothing_created()

    def test_unreadable_birth_date_is_a_format_error(self):
        for value in ('non una data', '1 2 3 4 5', False, ['01/01/2000']):
            response = self.post(body(born_date=value))
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(),
                             {'born_date': ['Date has wrong format. Use one of these formats instead: DD/MM/YYYY.']})
        self.assert_nothing_created()

    def test_minor_needs_a_named_tutor(self):
        for tutor in (None, {'first_name': ' ', 'last_name': 'Tutore', 'sex': 'M'}, {'first_name': 'Tito', 'sex': 'M'}):
            response = self.post(body(born_date='01/01/2015', is_minor=True, tutor=tutor))
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json(),
                             {'associate_tutor_data': ['Per un minorenne inserisci nome e cognome del tutore.']})
        self.assert_nothing_created()

    def test_minor_with_a_named_tutor_is_created(self):
        tutor = {'first_name': 'Tito', 'last_name': 'Tutore', 'sex': 'M', 'tax_code': new_tax_code(), 'born_date': '01/01/1980'}
        response = self.post(body(born_date='01/01/2015', is_minor=True, tutor=tutor))
        self.assertEqual(response.status_code, 200, response.content)
        minor = Associate.objects.get(last_name='Valida')
        self.assertEqual(minor.get_main_tutor().last_name, 'Tutore')
