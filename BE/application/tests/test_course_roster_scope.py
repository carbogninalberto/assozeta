"""The course roster returns member and payment fields only to callers holding those permissions."""
from application.models import User
from application.tests.base import BaseAPITestCase
from application.tests.fixtures.factories import (
    create_test_associate, create_test_course, create_test_course_subscription, create_test_subscription, create_test_user,
)

COURSE_ONLY = ['association.courses.read', 'association.courses.attendance.read', 'association.courses.attendance.update']
PEOPLE = {'tax_code', 'email', 'phone', 'address', 'address_cap', 'address_city', 'born_date', 'born_city', 'sex', 'is_minor', 'user'}
PAYMENTS = {'paid', 'multi_payments', 'multiple_quote', 'one_fee_payment', 'installments', 'membership_fee', 'membership_payments'}


class CourseRosterScopeTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        associate = create_test_associate(sport_association=self.sport_association, first_name='Ada', last_name='Neri')
        subscription = create_test_subscription(sport_association=self.sport_association, associate=associate)
        self.course = create_test_course(self.sport_association)
        self.enrollment = create_test_course_subscription(course=self.course, subscription=subscription)

    def collaborator(self, role, permissions):
        user = create_test_user(role=User.COLLABORATOR, connected_user=self.user, collaborator_role=role,
                                collaborator_permissions=permissions)
        self.client.force_authenticate(user=user)

    def roster(self):
        response = self.client.get(f'/course-subscriptions/list?course_id={self.course.course_id}')
        self.assertEqual(response.status_code, 200)
        [item] = response.json()['data']
        return item

    def test_owner_and_full_collaborator_see_every_field(self):
        for setup in (lambda: None, lambda: self.collaborator(User.FULL, [])):
            setup()
            item = self.roster()
            self.assertTrue(PEOPLE <= set(item['subscription']['associate']))
            self.assertTrue(PAYMENTS | {'medical_label'} <= set(item))

    def test_course_only_collaborator_sees_names_and_enrollment(self):
        self.collaborator(User.CUSTOM_COLLABORATOR_ROLE, COURSE_ONLY)
        item = self.roster()
        self.assertEqual(item['subscription']['associate'],
                         {'associate_id': str(self.enrollment.subscription.associate_id), 'first_name': 'Ada', 'last_name': 'Neri'})
        self.assertEqual(item['subscription']['subscription_id'], str(self.enrollment.subscription_id))
        self.assertIn('current_year', item['subscription'])
        self.assertFalse((PAYMENTS | {'medical_label'}) & set(item))
        for kept in ('course_subscription_id', 'course', 'type', 'creation_date', 'membership_active', 'carnets'):
            self.assertIn(kept, item)

    def test_accounting_collaborator_sees_payments_but_not_member_details(self):
        self.collaborator(User.ONLY_ACCOUNTING, ['association.courses.read', 'bookeeping.payments.read'])
        item = self.roster()
        self.assertEqual(set(item['subscription']['associate']), {'associate_id', 'first_name', 'last_name'})
        self.assertTrue(PAYMENTS <= set(item))
        self.assertNotIn('medical_label', item)

    def test_export_requires_the_members_permission(self):
        self.collaborator(User.CUSTOM_COLLABORATOR_ROLE, COURSE_ONLY)
        response = self.client.post(f'/course-subscriptions/list?course_id={self.course.course_id}', {'format': 'excel'},
                                    format='json')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {'detail': 'Missing permission: association.members.read'})
