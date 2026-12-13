"""Authenticated account email changes and recovery across a verified change."""
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

import pyotp
from auditlog.models import LogEntry
from django.core import mail
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from application.impersonation import begin, end
from application.models import AccountEmailChange, User
from application.tests.base import BaseAPITestCase
from application.tests.fixtures.factories import create_test_user
from application.views.profile_email import _digest


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class EmailChangeTests(BaseAPITestCase):
    endpoint = '/profile/email'
    address = 'new+login@example.test'

    def issue(self, address=None, password='testpass123', **extra):
        return self.client.post(self.endpoint, {
            'action': 'request', 'email': address or self.address, 'current_password': password, **extra,
        }, format='json')

    def confirm(self, code):
        return self.client.post(self.endpoint, {'action': 'confirm', 'code': code}, format='json')

    def code(self):
        return re.search(r'\b[0-9]{8}\b', mail.outbox[-1].body).group()

    @override_settings(SECRET_KEY='test-key')
    def test_digest_matches_go_for_runtime_switch(self):
        actor = User(user_id='00000000-0000-4000-8000-000000000001', email='Old@example.test',
                     password='testhash', two_fa=True, two_fa_secret='secret')
        self.assertEqual(_digest(actor, 'new@example.test', '00000123'),
                         'c873e3a536a9a0b37589ed35f1ca29c3c49918a21f39c5f676ce6290962feed5')

    def test_impersonated_change_and_status_are_denied(self):
        admin = create_test_user(is_superuser=True)
        session, _ = begin(admin, self.user.pk)
        self.addCleanup(end, admin, session)
        self.client.force_authenticate(admin)
        self.client.credentials(HTTP_USER_ID=str(self.user.pk), HTTP_X_IMPERSONATION_ID=session)
        self.assertEqual(self.client.get(self.endpoint).status_code, 403)
        self.assertEqual(self.issue().status_code, 403)
        self.assertFalse(mail.outbox)

    @patch('application.views.auth_views.SocialAuthService.verify_google_token')
    @patch('application.views.auth_views.JWTTokenService.build_login_response', return_value={})
    @patch('application.views.auth_views.JWTTokenService.generate_tokens_for_user',
           return_value={'access_token': 'token'})
    def test_old_email_username_and_social_login_do_not_bypass_change(self, tokens, _response, google):
        client = APIClient()
        old = 'same-as-username@example.test'
        self.user.email = old
        self.user.username = old.upper()
        self.user.save()
        google.return_value = True, {'email': old, 'email_verified': True}

        def login(identifier, social=False):
            payload = {'token': 'test', 'backend': 'google'} if social else {'password': 'testpass123'}
            return client.post('/oauth2/login', {'username': identifier, **payload}, format='json').status_code

        self.assertEqual(self.issue().status_code, 200)
        self.assertEqual(login(old), 200)
        self.assertEqual(login(old, social=True), 200)
        self.assertEqual(login(self.address), 401)
        self.assertEqual(self.confirm(self.code()).status_code, 200)
        self.assertEqual(login(old), 401)
        self.assertEqual(login(old, social=True), 401)
        self.assertEqual(login(self.address, social=True), 401)
        self.assertEqual(login(self.address), 200)
        self.assertEqual(tokens.call_args.args[0].pk, self.user.pk)
        result = client.get('/oauth2/check/email', {'email': old, 'get_user': '1'})
        self.assertEqual(result.status_code, 200)
        self.assertNotIn('user', result.data)

    def test_generic_profile_update_cannot_change_email(self):
        old = self.user.email
        response = self.client.patch('/profile/update', {'user_data': {
            'first_name': 'Updated', 'last_name': 'Name', 'username': self.user.username,
            'avatar_image': None, 'sport_association': None, 'email': self.address,
        }}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, old)

    def test_old_address_notification_failure_is_reported_after_commit(self):
        self.assertEqual(self.issue().status_code, 200)
        with patch('application.views.profile_email.send_mail', return_value=0):
            result = self.confirm(self.code())
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.data['notice_sent'])
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, self.address)

    def test_confirm_changes_only_current_user_and_notifies_previous_address(self):
        old = 'same@example.test'
        self.user.email = old
        self.user.username = old.upper()
        self.user.save()
        other = create_test_user(email=old, role=User.ATHLETE)
        response = self.issue('  New+Login@EXAMPLE.TEST ')
        self.assertEqual(response.status_code, 200)
        code = self.code()
        self.assertEqual(mail.outbox[-1].to, [self.address])
        self.assertNotIn(code, str(response.data))
        self.assertNotIn('digest', response.data)
        self.assertEqual(response.data['email'], old)
        self.assertEqual(self.client.get(self.endpoint).data['pending_email'], self.address)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, old)
        result = self.confirm(code)
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.data['notice_sent'])
        self.assertEqual(result.data['pending_email'], '')
        self.assertEqual(mail.outbox[-1].to, [old])
        self.assertEqual(self.confirm(code).status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, self.address)
        self.assertEqual(self.user.username, old.upper())
        other.refresh_from_db()
        self.assertEqual(other.email, old)
        change = AccountEmailChange.objects.get(user=self.user)
        self.assertEqual(change.digest, '')
        self.assertIsNotNone(change.recovery_generation)
        entry = LogEntry.objects.filter(content_type__model='user', object_pk=str(self.user.pk)).latest('timestamp')
        self.assertEqual(entry.changes, {'email': [old, self.address]})
        self.assertNotIn(code, str(entry.changes))

    def test_authentication_scope_and_conflict(self):
        self.assertIn(APIClient().get(self.endpoint).status_code, (401, 403))
        self.assertEqual(self.client.get(self.endpoint, {'user_id': str(self.user.pk)}).status_code, 400)
        self.assertEqual(self.client.post(self.endpoint, {'action': 'cancel'}, format='multipart').status_code, 415)
        self.assertEqual(self.issue(user_id=str(self.user.pk)).status_code, 400)
        self.assertEqual(self.issue('bad address').status_code, 400)
        self.assertEqual(self.issue(self.user.email.upper()).status_code, 400)
        self.assertEqual(self.issue(password='incorrect').status_code, 400)
        self.assertEqual(self.issue().status_code, 200)
        code = self.code()
        create_test_user(email=self.address.upper())
        self.assertEqual(self.confirm(code).status_code, 409)
        self.assertEqual(self.client.get(self.endpoint).data['pending_email'], '')

    def test_limited_collaborator_updates_own_email(self):
        actor = create_test_user(role=User.COLLABORATOR, connected_user=self.user,
                                 collaborator_role=User.CUSTOM_COLLABORATOR_ROLE, collaborator_permissions=[])
        self.client.force_authenticate(actor)
        self.assertEqual(self.issue().status_code, 200)
        self.assertEqual(self.confirm(self.code()).status_code, 200)
        actor.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(actor.email, self.address)
        self.assertNotEqual(self.user.email, self.address)

    def test_administrator_and_athlete_can_change_their_own_address(self):
        for i, actor in enumerate([create_test_user(role=User.ATHLETE), create_test_user(is_superuser=True)]):
            self.client.force_authenticate(actor)
            self.assertEqual(self.issue(f'person{i}@example.test').status_code, 200)
            self.assertEqual(self.confirm(self.code()).status_code, 200)
            actor.refresh_from_db()
            self.assertEqual(actor.email, f'person{i}@example.test')

    def test_password_otp_and_attempt_limits(self):
        self.user.two_fa = True
        self.user.two_fa_secret = pyotp.random_base32()
        self.user.save()
        self.assertEqual(self.issue().status_code, 400)
        self.assertEqual(self.issue(otp=pyotp.TOTP(self.user.two_fa_secret).now()).status_code, 200)
        code = self.code()
        for _ in range(5):
            self.assertEqual(self.confirm('00000000' if code != '00000000' else '11111111').status_code, 400)
        self.assertEqual(self.confirm(code).status_code, 400)
        self.assertEqual(self.client.get(self.endpoint).data['pending_email'], '')

    def test_social_only_requires_a_local_password_before_changing(self):
        self.user.set_unusable_password()
        self.user.save()
        self.assertFalse(self.client.get(self.endpoint).data['has_password'])
        for _ in range(5):
            self.assertEqual(self.issue().status_code, 400)
        self.assertEqual(self.issue().status_code, 429)
        self.assertFalse(mail.outbox)

    def test_cancel_resend_expiry_and_stale_credentials(self):
        with patch('application.views.profile_email.secrets.randbelow', side_effect=[12345678, 123, 12345679]):
            self.assertEqual(self.issue().status_code, 200)
            resend = {'action': 'resend', 'current_password': 'testpass123'}
            self.assertEqual(self.client.post(self.endpoint, resend, format='json').status_code, 429)
            change = AccountEmailChange.objects.filter(user=self.user)
            change.update(last_sent_at=timezone.now() - timedelta(minutes=2))
            self.assertEqual(self.client.post(self.endpoint, resend, format='json').status_code, 200)
            self.assertEqual(self.code(), '00000123')
            self.assertEqual(self.confirm('12345678').status_code, 400)
            self.assertEqual(self.client.post(self.endpoint, {'action': 'cancel'}, format='json').status_code, 200)
            self.assertEqual(self.confirm('00000123').status_code, 400)
            change.update(last_sent_at=timezone.now() - timedelta(minutes=2))
            self.assertEqual(self.issue().status_code, 200)
            code = self.code()
            self.user.set_password('new-password')
            self.user.save()
            self.assertEqual(self.confirm(code).status_code, 400)
            change.update(expires_at=timezone.now() - timedelta(seconds=1))
            self.assertTrue(self.client.get(self.endpoint).data['expired'])
            self.assertEqual(self.confirm(code).status_code, 400)

    def test_mail_failure_does_not_change_address(self):
        with patch('application.views.profile_email.send_mail', side_effect=OSError('private transport data')):
            response = self.issue()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['pending_email'], '')
        self.assertNotIn('private transport data', str(response.data))

    @patch('application.views.auth_views.AuthUtils.send_confirm_reset_email')
    @patch('application.views.auth_views.AuthUtils.send_reset_email')
    @patch('application.views.auth_views.redis.Redis')
    def test_reset_links_issued_before_confirmation_are_invalid(self, redis_class, send_reset, _notify):
        client = APIClient()
        redis = redis_class.return_value
        old = self.user.email
        self.assertEqual(self.issue().status_code, 200)
        self.assertEqual(self.confirm(self.code()).status_code, 200)
        reset = {'token': 'a' * 32, 'password': 'Changed_1!xx'}
        redis.get.return_value = str(self.user.pk).encode()
        self.assertEqual(client.post('/oauth2/reset', reset, format='json').status_code, 400)
        client.post('/oauth2/reset', {'email': old}, format='json')
        send_reset.assert_not_called()
        client.post('/oauth2/reset', {'email': self.address}, format='json')
        stored = redis.set.call_args.kwargs['value']
        self.assertEqual(stored, f'{self.user.pk}|{AccountEmailChange.objects.get(user=self.user).recovery_generation}')
        redis.get.return_value = stored.encode()
        self.assertEqual(client.post('/oauth2/reset', reset, format='json').status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(reset['password']))


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class EmailChangeRaceTests(TransactionTestCase):
    def test_only_one_account_can_confirm_the_same_address(self):
        if connection.vendor != 'postgresql':
            self.skipTest('PostgreSQL advisory locks required')
        address = 'winner@example.test'
        actors = [create_test_user(role=User.ATHLETE) for _ in range(2)]
        barrier = Barrier(2, timeout=10)
        for actor in actors:
            AccountEmailChange.objects.create(
                user=actor, pending_email=address, digest=_digest(actor, address, '12345678'),
                expires_at=timezone.now() + timedelta(minutes=5),
            )

        def confirm(actor):
            try:
                client = APIClient()
                client.force_authenticate(actor)
                barrier.wait()
                response = client.post('/profile/email', {'action': 'confirm', 'code': '12345678'}, format='json')
                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(confirm, actors), [200, 409])
        self.assertEqual(User.objects.filter(email=address).count(), 1)
