"""Stripe payments marked paid at the same time get distinct receipt numbers."""
from concurrent.futures import ThreadPoolExecutor
import time
from unittest.mock import patch
from uuid import uuid4

from django.db import connections
from django.test import TransactionTestCase, modify_settings

from application.models import Associate, Payment, SportAssociation, User
from application.models.invoices_models import Invoice
from application.utils import payments_utils
from application.views.stripe_views import mark_payment_as_paid


@modify_settings(MIDDLEWARE={'remove': ['silk.middleware.SilkyMiddleware']})
class ReceiptNumberingConcurrencyTests(TransactionTestCase):
    payments = 4

    def setUp(self):
        self.owner = User.objects.create(username='owner-' + uuid4().hex, role=User.ASSOCIATION,
                                         starting_number_invoices=89)
        self.association = SportAssociation.objects.create(user=self.owner, denomination='Association')
        self.athlete = User.objects.create(username='athlete-' + uuid4().hex, role=User.ATHLETE,
                                           first_name='Athlete', last_name='Payer')
        self.associate = Associate.objects.create(user=self.athlete, sport_association=self.association,
                                                  first_name='Athlete', last_name='Payer')
        self.cart = [
            Payment.objects.create(user=self.athlete, associate=self.associate, sport_association=self.association,
                                   amount='10.00', payment_intent_id='pi_cart')
            for _ in range(self.payments)
        ]

    def test_cart_payments_marked_concurrently_get_distinct_numbers(self):
        description = payments_utils.generate_invoice_description

        def slow_description(*args, **kwargs):
            # Hold the transaction between reading the last number and creating
            # the invoice, as a slow request would.
            time.sleep(0.2)
            return description(*args, **kwargs)

        def mark(payment):
            try:
                mark_payment_as_paid(None, payment, response=False)
            finally:
                connections.close_all()

        # The webhook, the payment page and the paid check mark a cart's
        # payments in separate transactions at the same time.
        with patch('application.views.stripe_views.generate_invoice_description', side_effect=slow_description), \
                patch('application.views.stripe_views.print_document_invoice.delay'), \
                patch('application.views.stripe_views.NotificationService.send_notification'), \
                ThreadPoolExecutor(max_workers=self.payments) as pool:
            list(pool.map(mark, self.cart))

        numbers = sorted(Invoice.objects.filter(sport_association=self.association).values_list('number', flat=True))
        self.assertEqual(numbers, list(range(90, 90 + self.payments)))
        self.assertEqual(Payment.objects.filter(pk__in=[p.pk for p in self.cart], paid=True,
                                                invoice__isnull=False).count(), self.payments)
