"""Author the subscription list, list/all, list/archived, info and calendar HTTP sequence (subscription-reads.md).

All five views are function views behind IsAuthenticated (subscription_calendar
also IsAssociationUser | IsAthleteUser, which every authenticated role passes).
Registry: ``association.members.read`` (GET and POST ``subscription/list``,
``subscription/list/all``, ``subscription/*/info``, ``subscription/*/calendar``)
and ``association.members.archive.read`` (``subscription/list/archived``).
subscription_list, subscription_list_all, subscription_info and
subscription_calendar are athlete views for association-scoped sessions;
subscription_list_archived is not. ``Subscription.objects`` is group-aware
(``X-Group-Id``) and does not hide soft-deleted rows.

subscription_list (GET, POST):
- ``field`` (truthy): the association's (``sport_association__user``)
  unarchived subscriptions, excluding the ones whose associate has no tutor
  with email and phone (four separate EXISTS) while its own email or phone is
  empty or null; ``values_list('associate__<field>').distinct()`` (unordered);
  an unknown field is a FieldError (500).
- athletes: get_optimized_subscriptions (SubscriptionSerializerAthleteOptimizedList) of their own subscriptions and those
  whose associate has one of their filled-in tax codes (family_tax_codes), by ``-creation_date``, ``meta`` {}; an
  association-scoped athlete session keeps to scoped_queryset's subscriptions (the association's rows of the athlete
  and of its live, group-aware members that are the athlete's or share a filled-in tax code).
- the scoped live association (500 without one); ``m`` absent: the
  unarchived subscriptions by ``-creation_date`` with the tag, age, hide,
  status, current-year, search, type-of-associate, certificate, payment and
  type filters and the sorting; POST then reads request.data (a parse error is
  DRF's 400) and prints the whole queryset (``current_view_subscriptions``: a
  missing or unknown ``format`` is a 500; ``excel`` is get_excel_base64 of
  Tesserato, Email, Stato, Anno fiscale, Certificato, Data creazione, Utente,
  Tag with ``{'file', 'filename': '[<today>] <title> - <denomination>.xlsx'}``;
  a row without associate is a 500; the pdf file is not ported); GET paginates (KTDatatable) with
  SubscriptionFastOptimizedSerializer. ``m`` present: the basic filters, then
  ``filter`` (absent: accepted only; ``all``: any; else the status), as
  SubscriptionFastBasicSerializer rows keyed by index, ``meta`` {}.

subscription_list_all (GET): ``preregistration=1`` lists the newest
non-renewed subscription per associate (name and tax code), keyed by the
row's index in the ordered queryset; otherwise the athlete's subscriptions of
``sport_association`` (403 without it) or the association's unarchived ones
(unordered), with ``current_year``, ``type`` and ``course_id`` filters; a row
without associate is a 500.

subscription_list_archived (GET): athletes get an empty 401; the scoped live
association; archived subscriptions by ``-creation_date``, smart search,
sorting, KTDatatable pages and SubscriptionSerializer plus the balance-year
``current_year``/``next_years``, ``renewal_available`` and
``medical_document``.

subscription_info (GET): is_valid_uuid (400); athletes: their own and same
tax code subscriptions (403 ``Subscription not found.``), the subscription's
live association; others the scoped live association; the group-aware
subscription (404 ``{'msg': 'Subscription not found.'}``, another
association 403 ``User not allowed.``); the live course subscriptions
(CourseDetailSerializer plus CourseSubscriptionOverviewSerializer and, for
multi-payment ones, the installments) sorted by course creation date
(descending, as strings); SubscriptionInfoSerializer. A subscription without
document_pdf dispatches print_document_subscription.delay(id, the
Authorization header).

subscription_calendar (GET): is_valid_uuid; the athlete's or the
association's group-aware subscription (none: no events); the registries of
its live course subscriptions' courses; each event as ``{title: "<title>
(<course title>)", start, end, allDay, extendedProps}`` (a missing key is a
500), extendedProps being the course title, the lesson description, the
instructors' labels and the course locations ({title, address} by title).

Expected bodies come from a model of those semantics over the authored rows.
Day counts, ages and medical labels are tokens the contract resolves on the
run date; the authored dates keep every other value stable through 2029.
Personal data is synthetic. Run with ``python3 -I``.
"""
import copy
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

OUTPUT = Path(__file__).with_name('subscription_reads_http.json')
IDS = json.loads(Path(__file__).with_name('message_mutations.json').read_text())['ids']
OWN, FOREIGN, OWNER, FOREIGN_OWNER, ATHLETE = (IDS['own_association'], IDS['foreign_association'], IDS['owner'],
                                               IDS['foreign_owner'], IDS['athlete'])
OWN_GROUP, FOREIGN_GROUP = IDS['own_group'], IDS['foreign_group']
# An athlete linked to both associations (a member row here, a subscription abroad).
MULTI = IDS['multi_athlete'] = 'a1000000-0000-4000-8000-0000005ab599'
EXTRA_USERS = {'multi_athlete': {'id': MULTI, 'username': 'subscription-reads-multi-athlete',
                                 'email': 'subscription-reads-multi-athlete@example.test'}}
SERVER = '<stable-server-error-page>'
# Letters only after the fixed version and variant digits: numeric search words never match a seeded id.
_letters = iter(f'{a}{b}{c}' for a in 'abcdef' for b in 'abcdef' for c in 'abcdef')


def uid(kind):
    return f'{kind}-eeee-4eee-8eee-eeeeeeeee{next(_letters)}'


USERS = {
    OWNER: {'first_name': 'Message', 'last_name': 'Fixture', 'email': 'message-reads-700001@example.test', 'phone': None,
            'username': 'message-reads-700001', 'role': 1},
    FOREIGN_OWNER: {'first_name': 'Message', 'last_name': 'Fixture', 'email': 'message-reads-700007@example.test', 'phone': None,
                    'username': 'message-reads-700007', 'role': 1},
    ATHLETE: {'first_name': 'Message', 'last_name': 'Fixture', 'email': 'message-reads-700004@example.test', 'phone': None,
              'username': 'message-reads-700004', 'role': 2},
    MULTI: {'first_name': '', 'last_name': '', 'email': EXTRA_USERS['multi_athlete']['email'], 'phone': None,
            'username': EXTRA_USERS['multi_athlete']['username'], 'role': 2},
}

DOCUMENTS = {label: {'id': uid('d0c0d0c0'), 'token': uid('70ce70ce'), 'filename': f'{label}.pdf', 'filepath': f'docs/{label}.pdf',
                     'size': 1024, 'created': '2025-09-01T08:00:00Z'}
             for label in ('pdf_mario', 'pdf_old', 'pdf_giulia', 'pdf_athlete', 'pdf_foreign', 'pdf_arch', 'medical', 'medical_undated',
                           'file')}
DOCUMENTS['file']['filename'] = 'modulo privacy è.pdf'
DOCUMENTS['file']['created'] = '2025-09-20T08:00:00.500000Z'
MEDICALS = {'valid': {'id': uid('3ed1ca1e'), 'expiration': '2031-06-30', 'competitive': True, 'document': 'medical'},
            'expired': {'id': uid('3ed1ca1e'), 'expiration': '2024-01-31', 'competitive': False, 'document': None},
            'undated': {'id': uid('3ed1ca1e'), 'expiration': None, 'competitive': False, 'document': 'medical_undated'}}
TAGS = {'agonisti': {'id': uid('7a6b7a6b'), 'name': 'Agonisti', 'association': OWN},
        'master': {'id': uid('7a6b7a6b'), 'name': 'Master', 'association': OWN},
        'estero': {'id': uid('7a6b7a6b'), 'name': 'Estero', 'association': FOREIGN}}

ASSOCIATE_DEFAULTS = {'picture_path': None, 'first_name': None, 'last_name': None, 'sex': 'A', 'tax_code': None, 'born_date': None,
                      'born_city': None, 'address_city': None, 'address': None, 'address_cap': None, 'nationality': 'Italiana',
                      'nationality_residence': 'Italia', 'email': None, 'phone': None, 'phone_2': None, 'phone_3': None, 'phone_4': None,
                      'phone_label': None, 'phone_2_label': None, 'phone_3_label': None, 'phone_4_label': None, 'is_minor': False,
                      'disabled': False, 'draft': False, 'deleted': False, 'family_role': None, 'id_number': None, 'migrated': False,
                      'notes': None, 'user': None, 'association': OWN, 'group': None, 'family': None}


def person(created, **values):
    return {**ASSOCIATE_DEFAULTS, **values, 'id': uid('decafbad'), 'created': created}


ASSOCIATES = {
    'mario': person('2023-08-01T08:00:00Z', first_name='Mario', last_name='Rossi', sex='M', tax_code='RSSMRA90E10H501Z',
                    born_date='1990-05-10', born_city='Verona', address_city='Verona', address='Via Mazzini 3', address_cap='37121',
                    email='mario@example.test', phone='3331112222', phone_label='casa', notes='nuoto libero',
                    picture_path='https://cdn.example.test/mario.jpg'),
    # Another association's associate with mario's tax code in lower case: renewals match it case-insensitively.
    'twin': person('2023-08-02T08:00:00Z', first_name='Marco', last_name='Russo', sex='M', tax_code='rssmra90e10h501z',
                   born_date='1991-07-21', email='marco@example.test', phone='3330000001', association=FOREIGN),
    'giulia': person('2023-08-03T08:00:00Z', first_name='Giulia', last_name='Verdi', sex='F', tax_code='VRDGLI16C55L781X',
                     born_date='2016-03-15', is_minor=True, email='', phone=None, address_city='Padova'),
    'lucia': person('2023-08-04T08:00:00Z', first_name='Lucia', last_name='Bianchi', sex='F', born_date='1965-02-14',
                    email='lucia@example.test', phone='3405556666', id_number='CA12345'),
    # No tax code (the archived renewal lookup), a last name of its own: last-name orderings have no ties.
    'nadia': person('2023-08-10T08:00:00Z', first_name='Nadia', last_name='Conti', sex='F', born_date='1975-04-04'),
    'baby': person('2023-08-05T08:00:00Z', first_name='Bimbo', last_name='Neri', sex='M', tax_code='NREBMB23H01L781Y',
                   born_date='2023-06-01', is_minor=True),
    'nobirth': person('2023-08-06T08:00:00Z', first_name='Senza', last_name='Data', tax_code='SNZDTA00A01L781Z',
                      email='senza@example.test', phone='3471234567'),
    'paolo': person('2023-08-07T08:00:00Z', first_name='Paolo', last_name='Gallo', sex='M', tax_code='GLLPLA63P30L781Q',
                    born_date='1963-09-30', group=OWN_GROUP),
    'atleta': person('2023-08-08T08:00:00Z', first_name='Anna', last_name='Atleta', sex='F', tax_code='TLTNNA80A41L781A',
                     born_date='1980-01-01', email='anna@example.test', phone='3470000000', user=ATHLETE),
    'abroad': person('2023-08-09T08:00:00Z', first_name='Hugo', last_name='Esterno', sex='M', tax_code='STRHGU80A01Z404X',
                     born_date='1980-01-01', association=FOREIGN),
    'multi_home': person('2023-08-11T08:00:00Z', first_name='Doppio', last_name='Socio', sex='M', born_date='1985-05-05', user=MULTI),
}
# associate -> [(tutor, is_primary)]
TUTORS = {'giulia': [('lucia', True)]}
A = {label: row['id'] for label, row in ASSOCIATES.items()}

PAYMENT_DEFAULTS = {'amount': '0.00', 'paid': False, 'archived': False, 'deleted': False, 'group': None, 'associate': None,
                    'association': OWN, 'paid_on': None}


def payment(created, **values):
    return {**PAYMENT_DEFAULTS, **values, 'id': uid('ba1dface'), 'created': created}


PAYMENTS = {
    'sub': payment('2025-09-02T09:00:00Z', amount='50.00', paid=True, associate='mario', paid_on='2025-09-02T10:00:00.250000Z'),
    'course': payment('2025-09-03T09:00:00Z', amount='120.00', associate='mario'),
    'archived': payment('2025-09-04T09:00:00Z', amount='5.00', associate='mario', archived=True),
    'removed': payment('2025-09-05T09:00:00Z', amount='7.00', associate='mario', deleted=True),
    'grouped': payment('2025-09-06T09:00:00Z', amount='10.00', associate='mario', group=OWN_GROUP),
    'twin': payment('2025-09-07T09:00:00Z', amount='15.50', paid=True, associate='twin', association=FOREIGN),
    'installment': payment('2025-10-01T09:00:00Z', amount='40.00', paid=True, paid_on='2025-10-01T09:00:00Z'),
}

SUB_DEFAULTS = {'association': OWN, 'user': OWNER, 'associate': None, 'start': '2025-09-01', 'end': '2030-08-31', 'status': 4, 'type': 2,
                'role': 1, 'payment': None, 'medical': None, 'document': None, 'tags': [], 'custom_data': None, 'additional_fields': None,
                'meta': None, 'signature_url': None, 'signature_storage_key': None, 'number': '0', 'subscription_type': None,
                'competitive': False, 'notes': None, 'acceptance_date': None, 'resignation_date': None, 'draft': True, 'trial': False,
                'archived': False, 'deleted': False, 'group': None}


def sub(created, **values):
    return {**SUB_DEFAULTS, **values, 'id': uid('5ab5c0de'), 'created': created}


SUBSCRIPTIONS = {
    'cur_mario': sub('2025-09-01T08:00:00Z', associate='mario', payment='sub', medical='valid', document='pdf_mario',
                     tags=['agonisti', 'master'], custom_data={'tipo': 'agonista'}, additional_fields={'taglia': 'M'},
                     meta={'origine': 'sportello'}, signature_url='https://cdn.example.test/firma.png', number='12',
                     subscription_type='annuale', competitive=True, notes='iscrizione completa', acceptance_date='2025-09-02',
                     draft=False),
    'old_mario': sub('2023-09-01T08:00:00Z', associate='mario', start='2023-09-01', end='2024-08-31', document='pdf_old'),
    'next_twin': sub('2025-10-01T08:00:00Z', associate='twin', start='2031-09-01', end='2032-08-31', status=2, type=3,
                     signature_storage_key='private/firma.png', resignation_date='2032-01-01'),
    'giulia': sub('2025-09-05T08:00:00Z', associate='giulia', status=1, type=1, document='pdf_giulia', tags=['agonisti'],
                  custom_data={'tipo': 'promozionale'}, role=2),
    'baby': sub('2025-09-06T08:00:00Z', associate='baby', medical='undated'),
    'nobirth': sub('2025-09-07T08:00:00Z', associate='nobirth', start=None, end=None, status=5, medical='expired', signature_url=''),
    'deleted': sub('2025-09-08T08:00:00Z', associate='lucia', deleted=True, type=3),
    'grouped': sub('2025-09-09T08:00:00Z', associate='paolo', group=OWN_GROUP),
    'athlete': sub('2025-09-10T08:00:00Z', associate='atleta', user=ATHLETE, document='pdf_athlete'),
    'arch_mario': sub('2022-09-01T08:00:00Z', associate='mario', start='2022-09-01', end='2023-08-31', archived=True, document='pdf_arch',
                      medical='valid', tags=['master']),
    'arch_lucia': sub('2021-01-10T08:00:00Z', associate='lucia', start='2021-01-01', end='2021-12-31', archived=True, medical='expired'),
    'arch_late': sub('2024-12-31T15:00:00Z', associate='twin', start='2024-01-01', end='2024-12-31', archived=True, status=5),
    'arch_none': sub('2020-03-01T08:00:00Z', start='2020-01-01', end='2020-12-31', archived=True),
    'arch_group': sub('2021-02-01T08:00:00Z', associate='nadia', start='2021-02-01', end='2021-06-30', archived=True, group=OWN_GROUP),
    'abroad': sub('2025-09-11T08:00:00Z', association=FOREIGN, user=FOREIGN_OWNER, associate='abroad', document='pdf_foreign',
                  tags=['estero']),
    'foreign_none': sub('2025-09-12T08:00:00Z', association=FOREIGN, user=FOREIGN_OWNER),
    'athlete_foreign': sub('2025-09-13T08:00:00Z', association=FOREIGN, user=MULTI, associate='abroad', status=2,
                           document='pdf_foreign'),
}
S = {label: row['id'] for label, row in SUBSCRIPTIONS.items()}

COURSES = {
    'swim': {'id': uid('c0a5ec0a'), 'title': 'Corso nuoto', 'created': '2024-01-10T09:00:00Z', 'multi': False, 'fee': '50.00',
             'deleted': False, 'events': None, 'locations': ['pool']},
    'gym': {'id': uid('c0a5ec0a'), 'title': 'Corso palestra', 'created': '2024-02-10T09:00:00.500000Z', 'multi': True, 'fee': '80.00',
            'deleted': True, 'events': [{'title': 'Lunedi'}]},
    'broken': {'id': uid('c0a5ec0a'), 'title': None, 'created': '2024-03-10T09:00:00Z', 'multi': False, 'fee': '10.00', 'deleted': False,
               'events': None},
    'other': {'id': uid('c0a5ec0a'), 'title': 'Corso altro', 'created': '2024-04-10T09:00:00Z', 'multi': False, 'fee': '10.00',
              'deleted': False, 'events': None},
}
# The swim course's venue: the athlete calendar lists it with each lesson.
LOCATIONS = {'pool': {'id': '10c4710c-ffff-4fff-8fff-ffffffffffbb', 'title': 'Piscina comunale', 'address': 'Via del Porto 3',
                      'association': OWN}}
COURSE_SUBS = {
    'swim': {'id': uid('c5c5c5c5'), 'course': 'swim', 'subscription': 'cur_mario', 'paid': True, 'multi': False,
             'created': '2025-09-03T08:00:00Z', 'deleted': False},
    'gym': {'id': uid('c5c5c5c5'), 'course': 'gym', 'subscription': 'cur_mario', 'paid': False, 'multi': True,
            'created': '2025-09-04T08:00:00Z', 'deleted': False},
    'gone': {'id': uid('c5c5c5c5'), 'course': 'other', 'subscription': 'cur_mario', 'paid': False, 'multi': False,
             'created': '2025-09-05T08:00:00Z', 'deleted': True},
    'broken': {'id': uid('c5c5c5c5'), 'course': 'broken', 'subscription': 'nobirth', 'paid': False, 'multi': False,
               'created': '2025-09-06T08:00:00Z', 'deleted': False},
    'giulia': {'id': uid('c5c5c5c5'), 'course': 'swim', 'subscription': 'giulia', 'paid': False, 'multi': False,
               'created': '2025-09-07T08:00:00Z', 'deleted': False},
    # Without subscription: NOT IN (... NULL ...) excludes every row of list/all?course_id=<broken>.
    'orphan': {'id': uid('c5c5c5c5'), 'course': 'broken', 'subscription': None, 'paid': False, 'multi': False,
               'created': '2025-09-08T08:00:00Z', 'deleted': False},
}
INSTALLMENTS = {
    'first': {'id': uid('11a5aaaa'), 'cs': 'gym', 'number': 0, 'amount': '40.00', 'paid': False, 'payment': 'installment',
              'when': '2025-10-01T08:00:00Z', 'deleted': False, 'group': None},
    'second': {'id': uid('11a5aaaa'), 'cs': 'gym', 'number': 1, 'amount': '40.00', 'paid': True, 'payment': None,
               'when': '2025-11-01T08:00:00.250000Z', 'deleted': False, 'group': None},
    'removed': {'id': uid('11a5aaaa'), 'cs': 'gym', 'number': 2, 'amount': '40.00', 'paid': False, 'payment': None,
                'when': '2025-12-01T08:00:00Z', 'deleted': True, 'group': None},
}
REGISTRIES = {
    'swim': {'id': uid('7e617e61'), 'course': 'swim', 'events': [
        {'event_id': uid('e0e0e0e0'), 'title': 'Lezione', 'start': '2025-10-01T18:00:00', 'end': '2025-10-01T19:00:00', 'allDay': False,
         'extendedProps': {'description': 'Vasca grande', 'instructor': [{'value': 'x', 'label': ' Ida Istruttrice '}, {'label': ' '}, 7]}},
        {'event_id': uid('e0e0e0e0'), 'title': 'Recupero', 'start': '2025-10-08', 'end': None, 'allDay': True}]},
    'gym': {'id': uid('7e617e61'), 'course': 'gym', 'events': None},
    'gym_more': {'id': uid('7e617e61'), 'course': 'gym', 'events': [{'title': 7, 'start': '2025-11-01T10:00:00Z', 'end': 3, 'allDay': 'si'}]},
    'other': {'id': uid('7e617e61'), 'course': 'other', 'events': [{'title': 'Nascosto', 'start': 'x', 'end': 'y', 'allDay': False}]},
    'broken': {'id': uid('7e617e61'), 'course': 'broken', 'events': [{'title': 'Senza giorno', 'start': 'x', 'end': 'y'}]},
}
FILES = {'privacy': {'id': uid('f11ef11e'), 'subscription': 'cur_mario', 'document': 'file', 'created': '2025-09-20T08:00:00Z'}}
CARD = {'id': uid('ca2dca2d'), 'association': OWN, 'emit_only_on_approval': True, 'customized_template': {'colore': 'blu', 'n': 2}}

# get_optimized_subscriptions (the athlete list): an athlete with own subscriptions in the foreign association, a member
# without user (AssociateSerializer.user is the association owner's), a member without tax code (the renewal lookup
# with IS NULL) and a grouped row. Subscriptions of other users with a tax code of the athlete's subscriptions are listed.
LISTER = IDS['list_athlete'] = 'a1000000-0000-4000-8000-0000005ab598'
EXTRA_USERS['list_athlete'] = {'id': LISTER, 'username': 'subscription-reads-list-athlete',
                               'email': 'subscription-reads-list-athlete@example.test'}
USERS[LISTER] = {'first_name': '', 'last_name': '', 'email': EXTRA_USERS['list_athlete']['email'], 'phone': None,
                 'username': EXTRA_USERS['list_athlete']['username'], 'role': 2}
ASSOCIATES['l_self'] = person('2023-08-12T08:00:00Z', first_name='Lara', last_name='Listata', sex='F', tax_code='LSTLRA85A41Z404K',
                              born_date='1985-01-01', born_city='Bolzano', address='Via Roma 1', address_cap='39100', address_city='Bolzano',
                              email='lara@example.test', phone='3401112233', user=LISTER, association=FOREIGN, family_role='madre')
ASSOCIATES['l_kid'] = person('2023-08-13T08:00:00Z', first_name='Lino', last_name='Listino', sex='M', tax_code='LSTLNI15A01Z404M',
                             born_date='2015-01-01', is_minor=True, association=FOREIGN)
ASSOCIATES['l_notax'] = person('2023-08-14T08:00:00Z', first_name='Nina', last_name='Nontassata', sex='F', born_date='1990-02-02',
                               user=LISTER, association=FOREIGN)
SUBSCRIPTIONS['l_current'] = sub('2025-09-14T08:00:00Z', association=FOREIGN, user=LISTER, associate='l_self', medical='valid',
                                 tags=['estero'], custom_data={'tipo': 'socio'}, number='7', notes='prima iscrizione')
SUBSCRIPTIONS['l_past'] = sub('2025-09-15T08:00:00Z', association=FOREIGN, user=LISTER, associate='l_self', start='2023-09-01',
                              end='2024-08-31', status=3, signature_storage_key='private/lara.png')
SUBSCRIPTIONS['l_kid_own'] = sub('2025-09-16T08:00:00Z', association=FOREIGN, user=LISTER, associate='l_kid', start='2022-09-01',
                                 end='2023-08-31', medical='expired', deleted=True)
SUBSCRIPTIONS['l_kid_owner'] = sub('2025-09-17T08:00:00Z', association=FOREIGN, user=FOREIGN_OWNER, associate='l_kid', start='2021-01-01',
                                   end='2021-12-31', group=FOREIGN_GROUP, medical='undated')
SUBSCRIPTIONS['l_notax'] = sub('2025-09-18T08:00:00Z', association=FOREIGN, user=LISTER, associate='l_notax', start='2023-01-01',
                               end='2023-12-31', group=FOREIGN_GROUP)
COURSE_SUBS['l_swim'] = {'id': uid('c5c5c5c5'), 'course': 'swim', 'subscription': 'l_current', 'paid': True, 'multi': False,
                         'created': '2025-09-14T09:00:00.125000Z', 'deleted': False}
COURSE_SUBS['l_gone'] = {'id': uid('c5c5c5c5'), 'course': 'other', 'subscription': 'l_current', 'paid': False, 'multi': False,
                         'created': '2025-09-14T10:00:00Z', 'deleted': True}
COURSE_SUBS['l_untitled'] = {'id': uid('c5c5c5c5'), 'course': 'broken', 'subscription': 'l_past', 'paid': False, 'multi': False,
                             'created': '2025-09-15T09:00:00Z', 'deleted': False}
# CarnetSubscription rows (carnet, user and payment left empty): the athlete list's `carnets` Exists.
CARNETS = {'l_current': {'id': uid('ca1eca1e'), 'subscription': 'l_current'}}
# A membership payment generated with an invoice and an instructor (CourseSubscriptionOverviewSerializer.membership_payments
# renders PaymentSerializer with both nested); subject COURSE without installments: subscription_id None.
MEMBERSHIP_INSTRUCTOR = {'id': uid('1a5e1a5e'), 'first_name': 'Anna è', 'last_name': 'Bianchi', 'email': 'anna@example.test',
                         'tax_code': 'BNCNNA80A41H501X', 'default_hourly_billing': '12.50'}
MEMBERSHIP_INVOICE = {'id': uid('1a5ef00d'), 'created': '2026-02-02T09:00:00Z', 'membership_fee': '25.00', 'activity_fee': '0.00',
                      'description': 'Fattura è', 'number': 7, 'meta': {'numero': 7}}
PAYMENTS['membership'] = payment('2025-09-08T09:00:00Z', amount='25.00', paid=True, paid_on='2025-09-08T10:00:00Z', subject=2,
                                 description='Abbonamento: Corso nuoto', invoice=True, instructor=True)
MEMBERSHIPS = {'giulia': ['membership']}
# Members stored with a blank tax code (fixed ids: the generated sequence above stays as it was). A blank tax code
# is not a family link: the athlete's list and info keep to the athlete's own subscription.
BLANK = IDS['blank_athlete'] = 'a1000000-0000-4000-8000-0000005ab597'
EXTRA_USERS['blank_athlete'] = {'id': BLANK, 'username': 'subscription-reads-blank-athlete',
                                'email': 'subscription-reads-blank-athlete@example.test'}
USERS[BLANK] = {'first_name': '', 'last_name': '', 'email': EXTRA_USERS['blank_athlete']['email'], 'phone': None,
                'username': EXTRA_USERS['blank_athlete']['username'], 'role': 2}
ASSOCIATES['e_self'] = {**ASSOCIATE_DEFAULTS, 'first_name': 'Elsa', 'last_name': 'Vuota', 'sex': 'F', 'tax_code': '', 'born_date': '1988-08-08',
                        'user': BLANK, 'association': FOREIGN, 'id': 'decafbad-ffff-4fff-8fff-ffffffffffaa', 'created': '2023-08-15T08:00:00Z'}
ASSOCIATES['e_other'] = {**ASSOCIATE_DEFAULTS, 'first_name': 'Enea', 'last_name': 'Zeri', 'sex': 'M', 'tax_code': '', 'born_date': '1977-07-07',
                         'id': 'decafbad-ffff-4fff-8fff-ffffffffffab', 'created': '2023-08-16T08:00:00Z'}
SUBSCRIPTIONS['e_own'] = {**SUB_DEFAULTS, 'association': FOREIGN, 'user': BLANK, 'associate': 'e_self',
                          'id': '5ab5c0de-ffff-4fff-8fff-ffffffffffaa', 'created': '2025-09-19T08:00:00Z'}
SUBSCRIPTIONS['e_other'] = {**SUB_DEFAULTS, 'associate': 'e_other', 'id': '5ab5c0de-ffff-4fff-8fff-ffffffffffab',
                            'created': '2025-09-20T08:00:00Z'}
# An association-scoped session of the foreign owner for the list athlete (scoped_queryset): the session keeps to the
# association's subscriptions of the athlete and of the association's live, group-aware members that are the athlete's
# or carry a filled-in tax code of the athlete's subscriptions there. Fixed ids, as above.
SESSIONS = {'foreign_lister': {'actor': 'foreign_owner', 'target': 'list_athlete', 'association': FOREIGN}}
KID_TAX, SELF_TAX = ASSOCIATES['l_kid']['tax_code'], ASSOCIATES['l_self']['tax_code']


def session_person(suffix, created, **values):
    return {**ASSOCIATE_DEFAULTS, 'association': FOREIGN, **values, 'id': f'decafbad-ffff-4fff-8fff-ffffffffff{suffix}', 'created': created}


def session_sub(suffix, created, year, **values):
    return {**SUB_DEFAULTS, 'association': FOREIGN, 'user': FOREIGN_OWNER, 'start': f'{year}-01-01', 'end': f'{year}-12-31', **values,
            'id': f'5ab5c0de-ffff-4fff-8fff-ffffffffff{suffix}', 'created': created}


# A soft-deleted member with the kid's tax code and a member row of the other association with the athlete's (live
# members of one association have distinct tax codes); the grouped subscriptions are of the athlete's ungrouped member.
ASSOCIATES['v_gone'] = session_person('ac', '2023-08-17T08:00:00Z', first_name='Livio', last_name='Rimosso', sex='M', tax_code=KID_TAX,
                                      born_date='1970-03-03', deleted=True)
ASSOCIATES['v_away'] = session_person('ad', '2023-08-18T08:00:00Z', first_name='Lia', last_name='Altrove', sex='F', tax_code=SELF_TAX,
                                      born_date='1971-04-04', association=OWN)
SUBSCRIPTIONS['v_gone'] = session_sub('ac', '2025-09-21T08:00:00Z', 2019, associate='v_gone')
SUBSCRIPTIONS['v_away'] = session_sub('ad', '2025-09-22T08:00:00Z', 2018, associate='v_away')
SUBSCRIPTIONS['v_group_own'] = session_sub('ae', '2025-09-23T08:00:00Z', 2017, user=LISTER, associate='l_self', group=FOREIGN_GROUP)
SUBSCRIPTIONS['v_group_kin'] = session_sub('af', '2025-09-24T08:00:00Z', 2016, associate='l_self', group=FOREIGN_GROUP)
# The athlete's own member row (no tax code) subscribed by the owner: a member of the session, not a row of the athlete's lists.
SUBSCRIPTIONS['v_member'] = session_sub('ba', '2025-09-25T08:00:00Z', 2015, associate='l_notax')
# A course of the foreign association with a registry: the session's courses and calendar keep to it.
COURSES['f_yoga'] = {'id': 'c0a5ec0a-ffff-4fff-8fff-ffffffffffaa', 'title': 'Corso yoga', 'created': '2024-05-10T09:00:00Z', 'multi': False,
                     'fee': '30.00', 'deleted': False, 'events': None, 'association': FOREIGN}
COURSE_SUBS['v_yoga'] = {'id': 'c5c5c5c5-ffff-4fff-8fff-ffffffffffaa', 'course': 'f_yoga', 'subscription': 'l_current', 'paid': False,
                         'multi': False, 'created': '2025-09-14T11:00:00Z', 'deleted': False}
REGISTRIES['f_yoga'] = {'id': '7e617e61-ffff-4fff-8fff-ffffffffffaa', 'course': 'f_yoga', 'events': [
    {'event_id': 'e0e0e0e0-ffff-4fff-8fff-ffffffffffaa', 'title': 'Pratica', 'start': '2025-10-02T18:00:00', 'end': '2025-10-02T19:00:00',
     'allDay': False}]}
S = {label: row['id'] for label, row in SUBSCRIPTIONS.items()}
A = {label: row['id'] for label, row in ASSOCIATES.items()}

# --- clock-independent helpers (the authored dates are far from the run date) --------------------------------------------
def is_current(row):
    return row['start'] is None or row['end'] is None or row['start'] <= '2026-11-01' <= row['end']


def is_next_year(row):
    return row['start'] is not None and row['end'] is not None and row['start'] > '2029-12-31'


def drf_time(text):
    if text is None:
        return None
    value = datetime.fromisoformat(text.replace('Z', '+00:00')).astimezone(timezone.utc)
    return value.strftime('%Y-%m-%dT%H:%M:%S') + ('.%06d' % value.microsecond if value.microsecond else '') + 'Z'


def age_token(label):
    born = ASSOCIATES[label]['born_date']
    return 0 if born is None else f'{{age:{born}}}'


def plain_label(sublabel):
    """Subscription.get_plain_medical_label(); the contract fills the day counts."""
    row = SUBSCRIPTIONS[sublabel]
    born = ASSOCIATES[row['associate']]['born_date']
    medical = MEDICALS[row['medical']] if row['medical'] else None
    if born is None:
        return 'Esente per 0 giorni'
    if born > '2021-01-01':
        return f'Esente per {{toage:{born}}}'
    if medical is None or medical['expiration'] is None:
        return f'Mancante da {{missing:{row["created"]}}}'
    if medical['expiration'] < '2026-01-01':
        return f'Scaduto da {{since:{medical["expiration"]}}}'
    return f'{{until:{medical["expiration"]}}} rimanenti'


def html_label(sublabel):
    """Subscription.get_medical_label()."""
    row = SUBSCRIPTIONS[sublabel]
    medical = MEDICALS[row['medical']] if row['medical'] else None
    ag = '<span class="badge badge-info ml-1" title="Certificato Medico Agonistico">AG</span>' if medical and medical['competitive'] else ''
    plain = plain_label(sublabel)
    if plain.startswith('Esente'):
        return f'<span class="text-success font-weight-boldest">{plain}</span>{ag}'
    if plain.startswith('Mancante'):
        return f'<span class="text-warning font-weight-boldest">{plain}</span>{ag}'
    icon = '<i class="ph-bold ph-first-aid-kit"></i>'
    if plain.startswith('Scaduto'):
        return f'<span class="text-danger font-weight-boldest">{icon}{plain}</span>{ag}'
    return f'<span class="text-success font-weight-boldest">{icon}{plain}</span>{ag}'


def live_payments(associate, group):
    """Payment.objects (live, group-aware) of the associate, archived=False."""
    return [p for p in PAYMENTS.values() if p['associate'] == associate and not p['deleted'] and not p['archived']
            and (group is None or p['group'] == group)]


def visible(row, group):
    return group is None or row['group'] == group


def future_renewal(sublabel, group):
    """future_renewal_exists(): same association, start >= end, unarchived, UPPER(tax) equal (group-aware candidates)."""
    row = SUBSCRIPTIONS[sublabel]
    tax = ASSOCIATES[row['associate']]['tax_code'] if row['associate'] else None
    if tax is None or row['end'] is None:
        return False
    return any(other['association'] == row['association'] and other['start'] is not None and other['start'] >= row['end']
               and not other['archived'] and other['associate'] and ASSOCIATES[other['associate']]['tax_code'] is not None
               and ASSOCIATES[other['associate']]['tax_code'].upper() == tax.upper() and visible(other, group)
               for other in SUBSCRIPTIONS.values())


def renewal_lookup(sublabel, group):
    """has_future_renewal() without a usable annotation: associate__tax_code__iexact=None is IS NULL."""
    row = SUBSCRIPTIONS[sublabel]
    if row['associate'] is None:
        return False
    tax = ASSOCIATES[row['associate']]['tax_code']
    if tax is not None:
        return future_renewal(sublabel, group)
    assert row['end'] is not None
    return any(other['association'] == row['association'] and other['start'] is not None and other['start'] >= row['end']
               and not other['archived'] and (other['associate'] is None or ASSOCIATES[other['associate']]['tax_code'] is None)
               and visible(other, group) for other in SUBSCRIPTIONS.values())


def tags_of(sublabel):
    return [{'tag_id': TAGS[t]['id'], 'tag_name': TAGS[t]['name']} for t in SUBSCRIPTIONS[sublabel]['tags']]


def info_associate(label):
    row = ASSOCIATES[label]
    keys = ('address', 'address_cap', 'address_city', 'born_city', 'born_date', 'email', 'first_name', 'last_name', 'is_minor', 'sex',
            'tax_code', 'phone', 'phone_2', 'phone_3', 'phone_4', 'phone_label', 'phone_2_label', 'phone_3_label', 'phone_4_label',
            'picture_path')
    return {'associate_id': row['id'], **{key: row[key] for key in keys}}


def medical_fields(row):
    medical = MEDICALS[row['medical']] if row['medical'] else None
    document = DOCUMENTS[medical['document']] if medical and medical['document'] else None
    return medical, document


# --- SubscriptionFastOptimizedSerializer --------------------------------------------------------------------------------
def fast(label, group=None):
    row = SUBSCRIPTIONS[label]
    medical, medical_document = medical_fields(row)
    document = DOCUMENTS[row['document']] if row['document'] else None
    payments = live_payments(row['associate'], group) if row['associate'] else []
    total = sum((Decimal(p['amount']) for p in payments), Decimal('0'))
    unpaid = sum((Decimal(p['amount']) for p in payments if not p['paid']), Decimal('0'))
    user = USERS[row['user']]
    linked = PAYMENTS[row['payment']] if row['payment'] else None
    return {
        'subscription_id': row['id'], 'sport_association': row['association'], 'creation_date': drf_time(row['created']),
        'start_date': row['start'], 'end_date': row['end'], 'status_flag': row['status'], 'type': row['type'], 'role': row['role'],
        'acceptance_date': row['acceptance_date'], 'resignation_date': row['resignation_date'], 'signature_url': row['signature_url'],
        'deleted': row['deleted'], 'archived': row['archived'], 'draft': row['draft'], 'trial': row['trial'], 'meta': row['meta'],
        'custom_data': row['custom_data'], 'additional_fields': row['additional_fields'], 'subscription_number': row['number'],
        'subscription_type': row['subscription_type'], 'competitive': row['competitive'], 'notes': row['notes'],
        'user': {'user_id': row['user'], 'username': user['username'], 'email': user['email'], 'first_name': user['first_name'],
                 'last_name': user['last_name'], 'role': user['role']},
        'associate': info_associate(row['associate']) if row['associate'] else None,
        'payment': {'payment_id': linked['id'], 'amount': float(linked['amount']), 'paid': linked['paid'],
                    'payment_date': drf_time(linked['paid_on'])} if linked else None,
        'tags': tags_of(label), 'all_payments_paid': not any(not p['paid'] for p in payments),
        'payments_info': {'total': float(total), 'to_be_paid': float(unpaid)},
        'age': age_token(row['associate']) if row['associate'] else None, 'current_year': is_current(row), 'next_years': is_next_year(row),
        'renewal_available': not is_current(row) and not future_renewal(label, group),
        'medical': medical['id'] if medical else None, 'medical_document': medical_document['id'] if medical_document else None,
        'medical_token': medical_document['token'] if medical_document else None,
        'medical_expiration_date': medical['expiration'] if medical else None,
        'document': document['id'] if document else None, 'document_token': document['token'] if document else None,
        'plain_medical_label': plain_label(label) if row['associate'] else None,
        'signature_present': bool(row['signature_storage_key'] or row['signature_url']),
    }


def by_created(labels):
    return sorted(labels, key=lambda k: SUBSCRIPTIONS[k]['created'], reverse=True)


def page(labels, *, group=None, number=1, size=10, ordered=None, render=fast):
    rows = ordered if ordered is not None else by_created(labels)
    total = len(rows)
    pages = max(1, -(-total // size))
    chunk = rows[(number - 1) * size:number * size]
    return {'data': {str(i): render(k, group) for i, k in enumerate(chunk)},
            'meta': {'total': total, 'page': number, 'pages': pages, 'perpage': size, 'rowIds': [S[k] for k in chunk]}}


def own_listed(group=None, association=OWN):
    return [k for k, r in SUBSCRIPTIONS.items() if r['association'] == association and not r['archived'] and visible(r, group)]


# --- search model (sqlite_search over Subscription: one row per tutor relation) -------------------------------------------
PERSON_FIELDS = ('first_name', 'last_name', 'tax_code', 'email', 'phone', 'phone_2', 'phone_3', 'phone_4', 'born_city', 'born_date',
                 'address_city', 'address', 'notes', 'nationality', 'id_number')


def jsonb_text(value):
    """jsonb output: keys by length then bytes, ': ' and ', ' separators."""
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return '[' + ', '.join(jsonb_text(item) for item in value) + ']'
    keys = sorted(value, key=lambda key: (len(key.encode()), key.encode()))
    return '{' + ', '.join(json.dumps(key, ensure_ascii=False) + ': ' + jsonb_text(value[key]) for key in keys) + '}'


def ts_text(text):
    value = datetime.fromisoformat(text.replace('Z', '+00:00')).astimezone(timezone.utc)
    rendered = value.strftime('%Y-%m-%d %H:%M:%S')
    if value.microsecond:
        rendered += ('.%06d' % value.microsecond).rstrip('0')
    return rendered + '+00'


def bool_text(value):
    return 'true' if value else 'false'


def sub_texts(row):
    """The concrete non-relation Subscription fields as field::text (name -> text)."""
    return {'subscription_id': row['id'], 'custom_data': None if row['custom_data'] is None else jsonb_text(row['custom_data']),
            'additional_fields': None if row['additional_fields'] is None else jsonb_text(row['additional_fields']),
            'type': str(row['type']), 'role': str(row['role']), 'acceptance_date': row['acceptance_date'],
            'resignation_date': row['resignation_date'], 'status_flag': str(row['status']), 'creation_date': ts_text(row['created']),
            'start_date': row['start'], 'end_date': row['end'], 'signature_url': row['signature_url'],
            'signature_storage_key': row['signature_storage_key'], 'archived': bool_text(row['archived']), 'draft': bool_text(row['draft']),
            'trial': bool_text(row['trial']), 'meta': None if row['meta'] is None else jsonb_text(row['meta']),
            'subscription_number': row['number'], 'subscription_type': row['subscription_type'], 'deleted': bool_text(row['deleted']),
            'competitive': bool_text(row['competitive']), 'notes': row['notes']}


def join_rows(row):
    base = dict(sub_texts(row))
    associate = row['associate']
    for key in PERSON_FIELDS:
        base[f'associate__{key}'] = ASSOCIATES[associate][key] if associate else None
    tutors = TUTORS.get(associate, []) if associate else []
    if not tutors:
        return [{**base, **{f'associate__tutors__{k}': None for k in PERSON_FIELDS}}]
    return [{**base, **{f'associate__tutors__{k}': ASSOCIATES[t][k] for k in PERSON_FIELDS}} for t, _ in tutors]


def icontains(value, needle):
    return value is not None and needle.upper() in value.upper()


def date_variations(term):
    for pattern in (r'(\d{1,2})[.](\d{1,2})[.](\d{2,4})', r'(\d{1,2})[/](\d{1,2})[/](\d{2,4})', r'(\d{1,2})[-](\d{1,2})[-](\d{2,4})'):
        match = re.search(pattern, term)
        if match:
            day, month, year = match.groups()
            full = (('20' if int(year) <= 26 else '19') + year) if len(year) == 2 else year
            return [f'{day}.{month}.{year}', f'{day}.{month}.{full}', f'{day}/{month}/{year}', f'{day}/{month}/{full}',
                    f'{day}-{month}-{year}', f'{day}-{month}-{full}', f'{full}-{month.zfill(2)}-{day.zfill(2)}',
                    f'{month}.{day}.{year}', f'{month}/{day}/{year}', f'{month}-{day}-{year}']
    return []


def smart_match(joined, raw):
    term = raw.strip().lower()
    words = re.findall(r'\w+', term)
    variations = date_variations(term)
    keys = list(joined)

    def word_ok(word):
        if any(icontains(joined[k], word) for k in keys):
            return True
        if re.match(r'^\d+$', word) or re.match(r'^\d{1,2}[./-]\d{1,2}[./-]\d{2,4}$', word):
            dated = [k for k in keys if 'date' in k or 'created' in k]
            return any(icontains(joined[k], v) for v in variations for k in dated)
        return False

    result = all(word_ok(word) for word in words)
    if len(words) > 1:
        perms = [' '.join(reversed(words)), ' '.join(words)]
        fields = [k for k in keys if any(t in k for t in ('name', 'address', 'city', 'notes'))]
        result = result or any(icontains(joined[k], perm) for perm in perms for k in fields)
    return result


def dmy(term):
    try:
        return datetime.strptime(term, '%d/%m/%Y').strftime('%Y-%m-%d')
    except ValueError:
        return term


def searched(labels, raw):
    term = dmy(raw)
    if not term:
        return list(labels)
    return [k for k in labels if any(smart_match(joined, term) for joined in join_rows(SUBSCRIPTIONS[k]))]


# --- SubscriptionSerializer (archived list) ------------------------------------------------------------------------------
def balance_year_end(created):
    """BalanceSheetData.get_range_from_year_and_starting_date with the owner's 1 January start: the end at 00:00 UTC."""
    moment = datetime.fromisoformat(created.replace('Z', '+00:00'))
    return datetime(moment.year, 12, 31, tzinfo=timezone.utc)


def archived_row(label, group=None):
    """Without an associate, _active_payments(None) is Payment.objects.filter(associate=None, archived=False)."""
    row = SUBSCRIPTIONS[label]
    medical, medical_document = medical_fields(row)
    document = DOCUMENTS[row['document']] if row['document'] else None
    payments = live_payments(row['associate'], group)
    end = balance_year_end(row['created'])
    created = datetime.fromisoformat(row['created'].replace('Z', '+00:00'))
    item = {
        'subscription_id': row['id'], 'user': USERS[row['user']], 'associate': info_associate(row['associate']) if row['associate'] else None,
        'tags': tags_of(label), 'all_payments_paid': not any(not p['paid'] for p in payments),
        'payments_info': {'total': float(sum((Decimal(p['amount']) for p in payments), Decimal('0'))),
                          'to_be_paid': float(sum((Decimal(p['amount']) for p in payments if not p['paid']), Decimal('0')))},
        'age': age_token(row['associate']) if row['associate'] else None,
        'medical': medical_document['id'] if medical_document else None, 'medical_token': medical_document['token'] if medical_document else None,
        'medical_expiration_date': medical['expiration'] if medical else None,
        'document': document['id'] if document else None, 'document_token': document['token'] if document else None,
        'signature_present': bool(row['signature_storage_key'] or row['signature_url']),
        'custom_data': row['custom_data'], 'additional_fields': row['additional_fields'], 'type': row['type'], 'role': row['role'],
        'acceptance_date': row['acceptance_date'], 'resignation_date': row['resignation_date'], 'status_flag': row['status'],
        'creation_date': drf_time(row['created']), 'start_date': row['start'], 'end_date': row['end'], 'signature_url': row['signature_url'],
        'archived': row['archived'], 'draft': row['draft'], 'trial': row['trial'], 'meta': row['meta'], 'subscription_number': row['number'],
        'subscription_type': row['subscription_type'], 'deleted': row['deleted'], 'competitive': row['competitive'], 'notes': row['notes'],
        'sport_association': row['association'], 'supplier': None, 'instructor': None,
        'document_pdf': document['id'] if document else None, 'payment': PAYMENTS[row['payment']]['id'] if row['payment'] else None,
        'group': row['group'],
        # view additions
        'current_year': False, 'next_years': created > end,
    }
    item['renewal_available'] = not renewal_lookup(label, group)
    if medical_document:
        item['medical_document'] = medical_document['id']
    return item


def archived_listed(group=None):
    return [k for k, r in SUBSCRIPTIONS.items() if r['association'] == OWN and r['archived'] and visible(r, group)]


def archived_page(labels, *, group=None, number=1, size=10, ordered=None):
    return page(labels, group=group, number=number, size=size, ordered=ordered, render=archived_row)


# --- list/all ------------------------------------------------------------------------------------------------------------
def all_item(label, season=True):
    row = SUBSCRIPTIONS[label]
    associate = ASSOCIATES[row['associate']]
    item = {'associate': {'first_name': associate['first_name'], 'last_name': associate['last_name'], 'associate_id': associate['id']},
            'subscription_id': row['id'], 'current_year': is_current(row)}
    if season:
        item['season'] = (None if row['start'] is None or row['end'] is None else
                          row['start'][:4] if row['start'][:4] == row['end'][:4] else f"{row['start'][:4]}/{row['end'][:4]}")
    return item


def all_body(labels):
    return {'data': {str(i): all_item(k) for i, k in enumerate(labels)}, 'meta': {}}


def full_name_key(label):
    row = SUBSCRIPTIONS[label]
    associate = ASSOCIATES[row['associate']]
    return f"{('%s %s' % (associate['first_name'], associate['last_name'])).strip().lower()}__{associate['tax_code']}"


def preregistration(labels):
    """The newest non-renewed subscription per name and tax code, keyed by its index in the ordered rows."""
    def key(k):
        associate = ASSOCIATES[SUBSCRIPTIONS[k]['associate']]
        # ORDER BY first_name, last_name, tax_code (NULLS LAST), -creation_date
        return (associate['first_name'], associate['last_name'], (associate['tax_code'] is None, associate['tax_code'] or ''),
                [-ord(c) for c in SUBSCRIPTIONS[k]['created']])
    ordered = sorted(labels, key=key)
    renewed = {full_name_key(k) for k in ordered if is_next_year(SUBSCRIPTIONS[k])}
    data, added = {}, set()
    for index, k in enumerate(ordered):
        name = full_name_key(k)
        if name in renewed or name in added:
            continue
        data[str(index)] = all_item(k, season=False)
        added.add(name)
    return {'data': data}


# --- subscription_info ---------------------------------------------------------------------------------------------------
def persona_model(label):
    row = ASSOCIATES[label]
    keys = ('picture_path', 'first_name', 'last_name', 'sex', 'tax_code', 'born_date', 'born_city', 'address_city', 'address', 'address_cap',
            'nationality', 'nationality_residence', 'email', 'phone', 'phone_2', 'phone_3', 'phone_4', 'phone_label', 'phone_2_label',
            'phone_3_label', 'phone_4_label', 'is_minor', 'disabled', 'draft', 'deleted', 'family_role', 'id_number')
    return {**{key: row[key] for key in keys}, 'creation_date': drf_time(row['created']), 'migrated': row['migrated'], 'notes': row['notes'],
            'user': row['user'], 'sport_association': row['association'], 'group': row['group'], 'family': row['family']}


def full_name(label):
    row = ASSOCIATES[label]
    return ('%s %s' % (row['first_name'], row['last_name'])).strip()


def basic_associate(label):
    """BasicAssociateSerializer: tutors through the M2M manager (BasicTutorsSerializer with their own tutors' keys)."""
    tutors = [{'associate_id': A[t], 'full_name': full_name(t), **persona_model(t), 'tutors': [A[x] for x, _ in TUTORS.get(t, [])]}
              for t, _ in TUTORS.get(label, [])]
    return {'associate_id': A[label], 'full_name': full_name(label), 'tutors': tutors, **persona_model(label)}


def persona(label):
    """personas AssociateSerializer on a plain instance: is_tutor is the relation lookup."""
    tutors = [{'tutor': basic_associate(t), 'is_primary': primary} for t, primary in TUTORS.get(label, [])]
    is_tutor = any(label == t for pairs in TUTORS.values() for t, _ in pairs)
    born = ASSOCIATES[label]['born_date']
    return {'associate_id': A[label], 'full_name': full_name(label), 'is_minor_now': True if born is None else f'{{minor:{born}}}',
            'is_tutor': is_tutor, 'age': age_token(label), 'family_members': [], 'tutors': tutors, **persona_model(label)}


def course_detail(label):
    row = COURSES[label]
    return {'course_id': row['id'], 'status_flag': 2, 'course_type': 1, 'creation_date': drf_time(row['created']), 'title': row['title'],
            'description': None, 'multi_payments': row['multi'], 'fee': row['fee'], 'events': row['events'], 'one_fee_payment': False,
            'one_fee': '0.00', 'google_calendar_id': None, 'google_background_color': '#3a87ad', 'multiple_quotes': None,
            'start_date': None, 'end_date': None, 'pinned': False, 'billed_duration_is_sport_season': False, 'billed_frequency': 1,
            'billed_from_subscription_date': False, 'billed_from_day_of_month': 1, 'auto_renewal': False, 'deleted': row['deleted'],
            'sport_association': row.get('association', OWN), 'group': None, 'tags': [],
            'locations': [LOCATIONS[location]['id'] for location in row.get('locations', [])]}


def simplify_associate(label):
    """user_serializers.AssociateSerializer (the Overview's subscription.associate)."""
    row = ASSOCIATES[label]
    return {'associate_id': row['id'], 'address': row['address'], 'address_cap': row['address_cap'], 'address_city': row['address_city'],
            'born_city': row['born_city'], 'born_date': row['born_date'], 'email': row['email'], 'sex': row['sex'],
            'first_name': row['first_name'], 'last_name': row['last_name'], 'is_minor': row['is_minor'],
            'sport_association': row['association'], 'tax_code': row['tax_code'],
            'user': row['user'] or (OWNER if row['association'] == OWN else FOREIGN_OWNER), 'phone': row['phone'], 'family': row['family'],
            'family_role': row['family_role']}


def current_year_text(row):
    if row['start'] is None or row['end'] is None or is_current(row):
        return 'corrente'
    return 'precedente' if row['end'] < '2026-01-01' else 'successivo'


def overview(cs_label, group=None):
    row = COURSE_SUBS[cs_label]
    sub_row = SUBSCRIPTIONS[row['subscription']]
    installments = [{'course_subscription_installment_id': i['id'], 'id': i['number'], 'amount': i['amount'], 'payment_date': i['when'][:10],
                     'paid': bool(i['payment']) and PAYMENTS[i['payment']]['paid']}
                    for i in INSTALLMENTS.values() if i['cs'] == cs_label and not i['deleted'] and (group is None or i['group'] == group)]
    return {'course_subscription_id': row['id'], 'creation_date': drf_time(row['created']), 'paid': row['paid'],
            'subscription': {'subscription_id': sub_row['id'], 'associate': simplify_associate(sub_row['associate']),
                             'current_year': current_year_text(sub_row)},
            'multi_payments': row['multi'], 'multiple_quote': None, 'one_fee_payment': False, 'installments': installments,
            'course': COURSES[row['course']]['id'], 'type': 1, 'billed_frequency': 1, 'billed_from': None, 'billed_until': None,
            'billed_from_day_of_month': 1, 'membership_active': True, 'membership_fee': '0.00', 'auto_renewal': False,
            'membership_payments': [membership_payment(p) for p in MEMBERSHIPS.get(cs_label, [])],
            'medical_label': html_label(row['subscription']), 'carnets': []}


def membership_payment(label):
    """PaymentSerializer of a membership payment with its nested instructor (InstructorSerializer) and invoice (InvoiceSerializer)."""
    row, teacher, bill = PAYMENTS[label], MEMBERSHIP_INSTRUCTOR, MEMBERSHIP_INVOICE
    instructor = {'instructor_id': teacher['id'], 'user': OWNER, 'first_name': teacher['first_name'], 'last_name': teacher['last_name'],
                  'email': teacher['email'], 'born_date': None, 'born_city': None, 'born_province': None, 'tax_code': teacher['tax_code'],
                  'address_city': None, 'address': None, 'address_province': None, 'civic_number': None, 'study_title': None,
                  'role': 'Istruttore', 'phone': None, 'phone_2': None, 'phone_3': None, 'phone_4': None, 'draft': False,
                  'associated_user_id': None, 'is_volunteer': False, 'stipulated_contract_in': None,
                  'default_hourly_billing': teacher['default_hourly_billing'], 'default_percentage_billing': '0.00', 'documents': []}
    invoice = {'invoice_id': bill['id'], 'document_token': None, 'creation_date': bill['created'], 'membership_fee': bill['membership_fee'],
               'activity_fee': bill['activity_fee'], 'meta_payment_categories': None, 'description': bill['description'],
               'number': bill['number'], 'archived': False, 'cancelled': False, 'meta': bill['meta'], 'imported_from_associami': False,
               'deleted': False, 'document_pdf': None, 'sport_association': OWN, 'selected_tutor': None, 'group': None,
               'attached_documents': []}
    return {'payment_id': row['id'], 'user': None, 'associate': None, 'subscription_id': None,
            'instructor_id': teacher['id'] if row.get('instructor') else None, 'instructor': instructor if row.get('instructor') else None,
            'supplier': None, 'supplier_id': None, 'custom_account_type': None, 'custom_account_name': None,
            'invoice': invoice if row.get('invoice') else None, 'attachments': [], 'payment_category_name': None, 'type': 'default',
            'subject': row['subject'], 'amount': row['amount'], 'creation_date': drf_time(row['created']),
            'payment_date': drf_time(row['paid_on']) if row['paid_on'] else None, 'paid': row['paid'], 'expense': False,
            'description': row['description'], 'meta_payment_categories': None, 'payment_intent_id': None, 'archived': row['archived'],
            'invoice_fiscal_code': None, 'meta': None, 'notes': None, 'deleted': row['deleted'], 'course': None, 'payment_category': None,
            'sport_association': row['association'], 'custom_accounts': None, 'signature': None, 'group': row['group']}


def info_courses(sublabel, group=None, scope=None):
    """scope: the session's association (the course subscriptions of its subscriptions and courses)."""
    courses = []
    for k, cs in COURSE_SUBS.items():
        if cs['subscription'] != sublabel or cs['deleted']:
            continue
        if scope is not None and COURSES[cs['course']].get('association', OWN) != scope:
            continue
        item = course_detail(cs['course'])
        item['course_subscription'] = overview(k, group)
        if cs['multi']:
            item['installments'] = [{'course_subscription_installment_id': i['id'], 'payment_id': PAYMENTS[i['payment']]['id'] if i['payment'] else None,
                                     'amount': float(i['amount']), 'payment_date': drf_time(i['when']),
                                     'paid': PAYMENTS[i['payment']]['paid'] if i['payment'] else i['paid']}
                                    for i in INSTALLMENTS.values() if i['cs'] == k and not i['deleted'] and (group is None or i['group'] == group)]
        courses.append(item)
    return sorted(courses, key=lambda c: c['creation_date'], reverse=True)


def info_body(sublabel, group=None, scope=None):
    row = SUBSCRIPTIONS[sublabel]
    medical, medical_document = medical_fields(row)
    document = DOCUMENTS[row['document']] if row['document'] else None
    card = ({'emit_only_on_approval': CARD['emit_only_on_approval'], 'customized_template': CARD['customized_template']}
            if row['association'] == CARD['association'] else {'emit_only_on_approval': False, 'customized_template': {}})
    files = [{'subscription_file_id': f['id'], 'document_id': DOCUMENTS[f['document']]['id'], 'filename': DOCUMENTS[f['document']]['filename'],
              'document_token': DOCUMENTS[f['document']]['token'], 'creation_date': drf_time(f['created'])}
             for f in FILES.values() if f['subscription'] == sublabel]
    user = USERS[row['user']]
    info = {
        'membership_card_configuration': card, 'user': {k: user[k] for k in ('first_name', 'last_name', 'email', 'phone', 'username', 'role')},
        'associate': persona(row['associate']) if row['associate'] else None,
        'medical_expiration_date': medical['expiration'] if medical else None,
        'medical_document': medical_document['id'] if medical_document else None,
        'medical_token': medical_document['token'] if medical_document else None,
        'subscription_files': files, 'is_current': is_current(row), 'is_next_year': is_next_year(row),
        'plain_medical_label': plain_label(sublabel), 'signature_present': bool(row['signature_storage_key'] or row['signature_url']),
        'subscription_id': row['id'], 'custom_data': row['custom_data'], 'additional_fields': row['additional_fields'], 'type': row['type'],
        'role': row['role'], 'acceptance_date': row['acceptance_date'], 'resignation_date': row['resignation_date'],
        'status_flag': row['status'], 'creation_date': drf_time(row['created']), 'start_date': row['start'], 'end_date': row['end'],
        'signature_url': row['signature_url'], 'archived': row['archived'], 'draft': row['draft'], 'trial': row['trial'], 'meta': row['meta'],
        'subscription_number': row['number'], 'subscription_type': row['subscription_type'], 'deleted': row['deleted'],
        'competitive': row['competitive'], 'notes': row['notes'], 'sport_association': row['association'], 'supplier': None,
        'instructor': None, 'medical': medical['id'] if medical else None, 'document_pdf': document['id'] if document else None,
        'payment': PAYMENTS[row['payment']]['id'] if row['payment'] else None, 'group': row['group'],
        'tags': [TAGS[t]['id'] for t in row['tags']],
    }
    if medical:
        info['competitive_medical_certificate'] = medical['competitive']
    return {'data': {'info': info, 'courses': info_courses(sublabel, group, scope), 'payments': []}}


# --- subscription_calendar -----------------------------------------------------------------------------------------------
def lesson_details(event, course_title, locations):
    extended = event.get('extendedProps')
    extended = extended if isinstance(extended, dict) else {}
    description = extended.get('description')
    instructor = extended.get('instructor')
    instructor = [instructor] if isinstance(instructor, dict) else instructor
    labels = [item.get('label') for item in (instructor if isinstance(instructor, list) else []) if isinstance(item, dict)]
    return {'course': course_title,
            'description': description if isinstance(description, str) and description.strip() else None,
            'instructors': [label.strip() for label in labels if isinstance(label, str) and label.strip()],
            'locations': locations}


def calendar(sublabel, scope=None):
    events = []
    if sublabel is not None:
        courses = {cs['course'] for cs in COURSE_SUBS.values() if cs['subscription'] == sublabel and not cs['deleted']
                   and (scope is None or COURSES[cs['course']].get('association', OWN) == scope)}
        for registry in REGISTRIES.values():
            if registry['course'] in courses and registry['events']:
                title = COURSES[registry['course']]['title']
                locations = sorted(({'title': LOCATIONS[location]['title'], 'address': LOCATIONS[location]['address']}
                                    for location in COURSES[registry['course']].get('locations', [])),
                                   key=lambda location: (location['title'] is None, location['title'] or ''))
                for event in registry['events']:
                    events.append({'title': f"{event['title']} ({title})", 'start': event['start'], 'end': event['end'],
                                   'allDay': event['allDay'], 'extendedProps': lesson_details(event, title, locations)})
    return {'data': {'events': events}}


# --- cases ---------------------------------------------------------------------------------------------------------------
cases = []


def add(name, actor, path, status, response, *, method='GET', body=None, headers=None, unordered=False, challenge=None,
        raw_body=None, content_type=None):
    """unordered: the data rows are compared as a multiset (an ordering Django leaves to the database)."""
    case = {'name': f'subscription-reads-{name}', 'actor': actor, 'method': method, 'path': path, 'headers': headers or {},
            'status': status, 'response': response, 'unordered': unordered}
    if body is not None:
        case['body'] = body
    if challenge is not None:
        case['challenge'] = challenge
    if raw_body is not None:
        case['raw_body'], case['content_type'] = raw_body, content_type
    cases.append(case)


LIST, ALL, ARCHIVED = '/subscription/list', '/subscription/list/all', '/subscription/list/archived'
info_path = lambda label: f'/subscription/{S[label]}/info'
calendar_path = lambda label: f'/subscription/{S[label]}/calendar'
UNKNOWN = uid('5ab5c0de')
missing = lambda key: {'detail': f'Missing permission: {key}'}
ADMIN_OWNER = {'X-Impersonation-Id': '$session:admin_owner', 'User-Id': OWNER}
OWNER_FULL = {'X-Impersonation-Id': '$session:owner_full', 'User-Id': IDS['full_collaborator']}
SCOPED_ATHLETE = {'X-Impersonation-Id': '$session:owner_athlete', 'User-Id': ATHLETE}
GROUP = {'X-Group-Id': OWN_GROUP}
NOT_AVAILABLE = {'detail': 'Operazione non disponibile nel contesto dell’associazione.'}
INVALID_PAGE = {'detail': 'Invalid page.'}
BAD_UUID = ['badly formed hexadecimal UUID string']


def options(name, description=''):
    return {'name': name, 'description': description, 'renders': ['application/json'],
            'parses': ['application/json', 'application/x-www-form-urlencoded', 'multipart/form-data']}


CALENDAR_DOC = 'API endpoint to get the attendance registry for the current course'
ROUTES = (('list', LIST, 'association.members.read', 'Subscription List', '', ('PUT', 'DELETE')),
          ('all', ALL, 'association.members.read', 'Subscription List All', '', ('POST', 'DELETE')),
          ('archived', ARCHIVED, 'association.members.archive.read', 'Subscription List Archived', '', ('POST', 'DELETE')),
          ('info', info_path('cur_mario'), 'association.members.read', 'Subscription Info', '', ('POST', 'PATCH')),
          ('calendar', calendar_path('cur_mario'), 'association.members.read', 'Subscription Calendar', CALENDAR_DOC, ('POST', 'DELETE')))
for kind, path, permission, name, description, refused in ROUTES:
    add(f'{kind}-anonymous', 'anonymous', path, 401, {'detail': 'Authentication credentials were not provided.'})
    add(f'{kind}-admin-without-session', 'admin', path, 403, {'detail': 'Seleziona un utente da impersonificare per accedere a questa sezione.'})
    add(f'{kind}-restricted-collaborator', 'restricted_collaborator', path, 403, missing(permission))
    for method in refused:
        add(f'{kind}-{method.lower()}', 'owner', path, 405, {'detail': f'Method "{method}" not allowed.'}, method=method)
    add(f'{kind}-options', 'owner', path, 200, options(name, description), method='OPTIONS')
    add(f'{kind}-format-unknown', 'owner', path + '?format=xml', 404, {'detail': 'Not found.'})
for kind, path in (('list', LIST), ('all', ALL), ('archived', ARCHIVED), ('info', info_path('cur_mario')),
                   ('calendar', calendar_path('cur_mario'))):
    add(f'{kind}-owner-without-association', 'owner_without_association', path, 500, SERVER)
    add(f'{kind}-deleted-association-owner', 'deleted_association_owner', path, 500, SERVER)
add('list-restricted-collaborator-post', 'restricted_collaborator', LIST, 403, missing('association.members.read'), method='POST', body={})
add('archived-scoped-athlete', 'owner', ARCHIVED, 403, NOT_AVAILABLE, headers=SCOPED_ATHLETE)

# --- subscription/list: identities and the default listing ---
OWN_LIST = page(own_listed())
add('list-owner', 'owner', LIST, 200, OWN_LIST)
add('list-full-collaborator', 'full_collaborator', LIST, 200, OWN_LIST)
add('list-admin-impersonating-owner', 'admin', LIST, 200, OWN_LIST, headers=ADMIN_OWNER)
add('list-owner-scoped-full-collaborator', 'owner', LIST, 200, OWN_LIST, headers=OWNER_FULL)
add('list-foreign-owner', 'foreign_owner', LIST, 200, page(own_listed(association=FOREIGN)))
add('list-group', 'owner', LIST, 200, page(own_listed(GROUP['X-Group-Id']), group=OWN_GROUP), headers=GROUP)
add('list-group-foreign', 'owner', LIST, 200, page([]), headers={'X-Group-Id': FOREIGN_GROUP})
add('list-group-malformed-ignored', 'owner', LIST, 200, OWN_LIST, headers={'X-Group-Id': 'not-a-group'})
add('list-perpage', 'owner', LIST + '?pagination[perpage]=3&pagination[page]=2', 200, page(own_listed(), number=2, size=3))
add('list-page-last', 'owner', LIST + '?pagination[perpage]=4&pagination[page]=last', 200, page(own_listed(), number=3, size=4))
add('list-perpage-invalid-default', 'owner', LIST + '?pagination[perpage]=zero', 200, OWN_LIST)
add('list-page-out-of-range', 'owner', LIST + '?pagination[page]=5', 404, INVALID_PAGE)
add('list-page-text', 'owner', LIST + '?pagination[page]=uno', 404, INVALID_PAGE)


def where(predicate, labels=None):
    return [k for k in (own_listed() if labels is None else labels) if predicate(SUBSCRIPTIONS[k])]


def associate_of(row):
    return ASSOCIATES[row['associate']] if row['associate'] else None


# --- subscription/list: filters ---
T = TAGS
add('list-tag', 'owner', LIST + f"?query[tags]={T['master']['id']}", 200, page(where(lambda r: 'master' in r['tags'])))
add('list-tags-any', 'owner', LIST + f"?query[tags]={T['master']['id']},{T['agonisti']['id']}", 200,
    page(where(lambda r: bool(r['tags']))))
add('list-tags-all', 'owner', LIST + f"?query[tags]={T['master']['id']},{T['agonisti']['id']}&query[tags_and]=1", 200,
    page(where(lambda r: {'master', 'agonisti'} <= set(r['tags']))))
add('list-tags-all-repeated', 'owner', LIST + f"?query[tags]={T['agonisti']['id']},{T['agonisti']['id']}&query[tags_and]=1", 200,
    page(where(lambda r: 'agonisti' in r['tags'])))
add('list-tag-foreign', 'owner', LIST + f"?query[tags]={T['estero']['id']}", 200, page([]))
add('list-tag-malformed', 'owner', LIST + '?query[tags]=nope', 500, SERVER)
add('list-tag-trailing-comma', 'owner', LIST + f"?query[tags]={T['master']['id']},&query[tags_and]=1", 500, SERVER)
add('list-from-age', 'owner', LIST + '?query[from_age]=30', 200,
    page(where(lambda r: associate_of(r) is not None and associate_of(r)['born_date'] is not None and associate_of(r)['born_date'] < '1996-01-01')))
add('list-to-age', 'owner', LIST + '?query[to_age]=%2012%20', 200,
    page(where(lambda r: associate_of(r) is not None and associate_of(r)['born_date'] is not None and associate_of(r)['born_date'] > '2015-01-01')))
add('list-age-text', 'owner', LIST + '?query[from_age]=trenta', 500, SERVER)
add('list-age-out-of-range', 'owner', LIST + '?query[to_age]=5000', 500, SERVER)
add('list-hide-associate-and-members', 'owner', LIST + '?query[hide_associate_and_members]=1', 200, page(where(lambda r: r['type'] != 2)))
add('list-hide-members', 'owner', LIST + '?query[hide_members]=1', 200, page(where(lambda r: r['type'] != 3)))
add('list-hide-flag-other-value', 'owner', LIST + '?query[hide_members]=true', 200, OWN_LIST)
add('list-status', 'owner', LIST + '?query[status_flag]=%204', 200, page(where(lambda r: r['status'] == 4)))
add('list-status-several', 'owner', LIST + '?query[status_flag]=1,5', 200, page(where(lambda r: r['status'] in (1, 5))))
add('list-status-out-of-range', 'owner', LIST + '?query[status_flag]=70000', 200, page([]))
add('list-status-several-out-of-range', 'owner', LIST + '?query[status_flag]=2,70000', 200, page(where(lambda r: r['status'] == 2)))
add('list-status-text', 'owner', LIST + '?query[status_flag]=accettata', 500, SERVER)
add('list-status-several-empty', 'owner', LIST + '?query[status_flag]=4,', 500, SERVER)
add('list-current-year', 'owner', LIST + '?query[current_year]=1', 200,
    page(where(lambda r: r['start'] is not None and r['end'] is not None and is_current(r))))
add('list-current-year-future', 'owner', LIST + '?query[current_year]=2', 200, page(where(lambda r: r['start'] is not None and r['start'] > '2027-01-01')))
add('list-current-year-past', 'owner', LIST + '?query[current_year]=0', 200, page(where(lambda r: r['end'] is not None and r['end'] < '2026-01-01')))
add('list-current-year-unknown', 'owner', LIST + '?query[current_year]=9', 200, OWN_LIST)
add('list-period', 'owner', LIST + '?query[current_year]=3&query[period_start]=01/01/2024&query[period_end]=31/12/2024', 200,
    page(where(lambda r: r['start'] is not None and r['end'] is not None and r['start'] <= '2024-12-31' and r['end'] >= '2024-01-01')))
add('list-period-reversed', 'owner', LIST + '?query[current_year]=3&query[period_start]=01/01/2025&query[period_end]=31/12/2024', 200, page([]))
add('list-period-invalid-ignored', 'owner', LIST + '?query[current_year]=3&query[period_start]=2024-01-01&query[period_end]=31/12/2024', 200,
    OWN_LIST)
add('list-period-incomplete-ignored', 'owner', LIST + '?query[current_year]=3&query[period_start]=01/01/2024', 200, OWN_LIST)
add('list-type-of-associate', 'owner', LIST + '?query[type_of_associate]=PROMO', 200,
    page(where(lambda r: r['custom_data'] is not None and 'PROMO' in jsonb_text(r['custom_data']).upper())))
add('list-certificate-missing', 'owner', LIST + '?query[certificate_missing_flag]=1', 200, page(where(lambda r: r['medical'] is None)))
add('list-certificate-expired', 'owner', LIST + '?query[certificate_expired_flag]=1', 200, page(where(lambda r: r['medical'] == 'expired')))
add('list-not-paid', 'owner', LIST + '?query[subscription_not_paid_flag]=1', 200,
    page(where(lambda r: r['payment'] is not None and not PAYMENTS[r['payment']]['paid'])))
add('list-type-athletes', 'owner', LIST + '?type=athletes', 200, page(where(lambda r: r['type'] in (2, 3))))
add('list-type-associates', 'owner', LIST + '?type=associates', 200, page(where(lambda r: r['type'] in (1, 2))))
add('list-filters-combined', 'owner', LIST + f"?query[tags]={T['agonisti']['id']}&query[status_flag]=4&type=athletes", 200,
    page(where(lambda r: 'agonisti' in r['tags'] and r['status'] == 4 and r['type'] in (2, 3))))

# --- subscription/list: search ---
SEARCH = LIST + '?query[generalSearch]='
for name, raw, query in (
        ('last-name', 'rossi', 'rossi'), ('upper', 'GIULIA', 'GIULIA'), ('tutor-name', 'bianchi', 'bianchi'),
        ('words', 'Mario Rossi', 'Mario%20Rossi'), ('words-reversed', 'rossi mario', 'rossi%20mario'),
        ('custom-data', 'agonista', 'agonista'), ('meta', 'sportello', 'sportello'), ('notes', 'completa', 'completa'),
        ('tax-code', 'vrdgli', 'vrdgli'), ('subscription-id', S['baby'], S['baby']), ('boolean-text', 'true', 'true'),
        ('date-dmy', '01/09/2025', '01/09/2025'), ('date-words', '2031 09', '2031%2009'), ('tutor-id-number', 'ca123', 'ca123'),
        ('blank', '   ', '%20%20%20'), ('percent', '%', '%25'), ('nothing', 'zzzz', 'zzzz'), ('number', '12', '12')):
    add(f'list-search-{name}', 'owner', SEARCH + query, 200, page(searched(own_listed(), raw)))
add('list-search-prefix', 'owner', SEARCH + 'ossi&query[prefix]=r', 200, page(searched(own_listed(), 'rossi')))
add('list-search-prefix-without-term', 'owner', LIST + '?query[prefix]=gall', 200, page(searched(own_listed(), 'gallNone')))
add('list-search-expiry', 'owner', SEARCH + 'scade=31/08/2030', 200, page(where(lambda r: r['end'] == '2030-08-31')))
add('list-search-expiry-invalid-falls-back', 'owner', SEARCH + 'Scade=agosto', 200, page(searched(own_listed(), 'Scade=agosto')))
add('list-search-username', 'owner', SEARCH + '@=700004', 200, page(where(lambda r: r['user'] == ATHLETE)))
add('list-search-group', 'owner', SEARCH + 'gallo', 200, page(searched(own_listed(OWN_GROUP), 'gallo'), group=OWN_GROUP), headers=GROUP)
add('list-search-paginated', 'owner', SEARCH + 'mario&pagination[perpage]=1&pagination[page]=2', 200,
    page(searched(own_listed(), 'mario'), number=2, size=1))
add('list-search-and-filter', 'owner', SEARCH + 'rossi&query[current_year]=1', 200, page(['cur_mario']))

# --- subscription/list: sorting ---
CURRENT = where(lambda r: r['start'] is not None and r['end'] is not None and is_current(r))


def ordered_by(labels, key, reverse=False):
    return sorted(labels, key=key, reverse=reverse)


last = lambda k: ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['last_name']
first = lambda k: ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['first_name']
add('list-sort-lastname-asc', 'owner', LIST + '?query[current_year]=1&query[sort_lastname_asc_flag]=1', 200,
    page(CURRENT, ordered=ordered_by(CURRENT, last)))
add('list-sort-lastname-desc', 'owner', LIST + '?query[current_year]=1&query[sort_lastname_desc_flag]=1', 200,
    page(CURRENT, ordered=ordered_by(CURRENT, last, True)))
add('list-sort-lastname-flags-zero', 'owner', LIST + '?query[sort_lastname_asc_flag]=0&query[sort_lastname_desc_flag]=0', 200, OWN_LIST)
add('list-sort-associate', 'owner', LIST + '?query[current_year]=1&sort[field]=associate&sort[sort]=asc', 200,
    page(CURRENT, ordered=ordered_by(CURRENT, first)))
add('list-sort-associate-desc', 'owner', LIST + '?query[current_year]=1&sort[field]=associate&sort[sort]=desc', 200,
    page(CURRENT, ordered=ordered_by(CURRENT, first, True)))
add('list-sort-field-overrides-lastname', 'owner',
    LIST + '?query[current_year]=1&query[sort_lastname_asc_flag]=1&sort[field]=associate&sort[sort]=desc', 200,
    page(CURRENT, ordered=ordered_by(CURRENT, first, True)))
born_year = lambda k: ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['born_date'][:4]
add('list-sort-age', 'owner', LIST + '?query[current_year]=1&query[hide_members]=1&sort[field]=age&sort[sort]=desc', 200,
    page(where(lambda r: r['type'] != 3, CURRENT), ordered=ordered_by(where(lambda r: r['type'] != 3, CURRENT), born_year, True)))
add('list-sort-creation', 'owner', LIST + '?sort[field]=creation_date', 200, page(own_listed(), ordered=list(reversed(by_created(own_listed())))))
add('list-sort-status-desc-pk', 'owner', LIST + '?query[status_flag]=4&sort[field]=pk&sort[sort]=desc', 200,
    page(where(lambda r: r['status'] == 4), ordered=sorted(where(lambda r: r['status'] == 4), key=lambda k: S[k], reverse=True)))
add('list-sort-unknown', 'owner', LIST + '?sort[field]=nope', 500, SERVER)
# checked_ordering keeps '?': order_by('?') is RANDOM(), compiled when the page's rows are read (the count and the page
# checks are unaffected), so exactly one row leaves the order unambiguous. A '-' before it is not '?' (a FieldError).
RANDOM_ROW = where(lambda r: r['status'] == 2)
assert len(RANDOM_ROW) == 1
add('list-sort-random-one-row', 'owner', LIST + '?query[status_flag]=2&sort[field]=?&sort[sort]=asc', 200, page(RANDOM_ROW))
add('list-sort-random-desc', 'owner', LIST + '?sort[field]=?&sort[sort]=desc', 500, SERVER)
add('list-sort-double-dash', 'owner', LIST + '?sort[field]=-creation_date&sort[sort]=desc', 500, SERVER)
add('list-sort-invalid-page-first', 'owner', LIST + '?sort[field]=nope&pagination[page]=9', 500, SERVER)
# Only the member's own columns order the list; paths through a relation or the owner account, transforms and the stored
# signature or document answer as an unknown ordering, before the page is checked.
add('list-sort-relation-invalid-page', 'owner', LIST + '?sort[field]=user__username&pagination[page]=9', 500, SERVER)
for _name, _field in (('user-password', 'user__password'), ('owner-account-path', 'sport_association__user__password'),
                      ('owner-account-email', 'sport_association__user__email'), ('associate-path', 'associate__tax_code'),
                      ('payment-path', 'payment__payment_intent_id'), ('signature-key', 'signature_storage_key'),
                      ('signature-url', 'signature_url'), ('document', 'document_pdf'), ('transform', 'creation_date__year'),
                      ('reverse-relation', 'tags')):
    add('list-sort-' + _name + '-server-error', 'owner', LIST + '?sort[field]=' + _field + '&sort[sort]=desc', 500, SERVER)
# A relation's own column orders by its key (the related models have no Meta.ordering).
add('list-sort-own-relation-invalid-page', 'owner', LIST + '?sort[field]=user&pagination[page]=9', 404, INVALID_PAGE)
add('list-sort-annotation-invalid-page', 'owner', LIST + '?sort[field]=_has_future_renewal&pagination[page]=9', 404, INVALID_PAGE)
# The annotation orders by its expression (false before true); two tagged rows, one with a later subscription to renew into.
tagged = where(lambda r: bool(r['tags']))
by_renewal = lambda desc: sorted(tagged, key=lambda k: future_renewal(k, None), reverse=desc)
add('list-sort-future-renewal', 'owner', LIST + f"?query[tags]={T['master']['id']},{T['agonisti']['id']}&sort[field]=_has_future_renewal", 200,
    page(tagged, ordered=by_renewal(False)))
add('list-sort-future-renewal-desc', 'owner', LIST + f"?query[tags]={T['master']['id']},{T['agonisti']['id']}&sort[field]=_has_future_renewal&sort[sort]=desc", 200,
    page(tagged, ordered=by_renewal(True)))
# Search terms with characters beyond U+0250 and the Turkish dotted capital I go through str.lower() (nothing matches).
add('list-search-greek-and-dotted-i', 'owner', LIST + '?query[generalSearch]=%CE%A3%CE%AF%CF%83%CF%85%CF%86%CE%BF%CF%82%20%C4%B0', 200, page([]))

# --- subscription/list: alternate mode ---
def basic(label, group=None):
    row = SUBSCRIPTIONS[label]
    associate = ASSOCIATES[row['associate']] if row['associate'] else None
    return {'subscription_id': row['id'], 'associate': {'associate_id': associate['id'], 'first_name': associate['first_name'],
                                                        'last_name': associate['last_name'], 'tax_code': associate['tax_code'],
                                                        'family': associate['family'], 'family_role': associate['family_role']}
            if associate else None, 'current_year': is_current(row)}


def mode_body(labels, group=None):
    return {'data': {str(i): basic(k, group) for i, k in enumerate(by_created(labels))}, 'meta': {}}


add('list-mode', 'owner', LIST + '?m=1', 200, mode_body(where(lambda r: r['status'] == 4)))
add('list-mode-empty-value', 'owner', LIST + '?m=', 200, mode_body(where(lambda r: r['status'] == 4)))
add('list-mode-all', 'owner', LIST + '?m=1&filter=all', 200, mode_body(own_listed()))
add('list-mode-status', 'owner', LIST + '?m=1&filter=2', 200, mode_body(where(lambda r: r['status'] == 2)))
add('list-mode-status-text', 'owner', LIST + '?m=1&filter=tutte', 500, SERVER)
add('list-mode-ignores-search', 'owner', LIST + '?m=1&filter=all&query[generalSearch]=rossi&query[current_year]=1&sort[field]=nope', 200,
    mode_body(own_listed()))
add('list-mode-basic-filters', 'owner', LIST + f"?m=1&filter=all&query[tags]={T['agonisti']['id']}", 200,
    mode_body(where(lambda r: 'agonisti' in r['tags'])))
add('list-mode-group', 'owner', LIST + '?m=1&filter=all', 200, mode_body(own_listed(OWN_GROUP)), headers=GROUP)
add('list-mode-foreign-without-associate', 'foreign_owner', LIST + '?m=1&filter=all', 200, mode_body(own_listed(association=FOREIGN)))
add('list-mode-post', 'owner', LIST + '?m=1', 200, mode_body(where(lambda r: r['status'] == 4)), method='POST', body={'format': 'pdf'})
add('list-post-without-format', 'owner', LIST, 500, SERVER, method='POST', body={})
add('list-post-unknown-format', 'owner', LIST, 500, SERVER, method='POST', body={'format': 'csv'})
add('list-post-filter-error-first', 'owner', LIST + '?query[from_age]=x', 500, SERVER, method='POST', body={'format': 'pdf'})

# --- subscription/list: POST excel (current_view_subscriptions over the whole queryset) ---
# The prefetch of the tags has no ORDER BY: tags are seeded in id order and each
# subscription lists them in that order (subscription-reads.md, "Excel export").
assert [TAGS[k]['id'] for k in TAGS] == sorted(TAGS[k]['id'] for k in TAGS)
for _row in SUBSCRIPTIONS.values():
    assert _row['tags'] == sorted(_row['tags'], key=lambda k: TAGS[k]['id'])
STATUS_LANG = {1: 'non firmato', 2: 'in attesa', 3: 'rifiutato', 4: 'accettato', 5: 'archiviato'}  # get_status_lang
DENOMINATION = {OWN: 'Message reads own', FOREIGN: 'Message reads foreign'}
EXCEL = {'format': 'excel'}


def export(labels, title='Iscrizioni filtrate', association=OWN, ordered=None, fmt='excel'):
    """{'file': get_excel_base64(*rows, columns=columns), 'filename': ...}; the view's rows put the creation date under
    'Certificato' and the certificate under 'Data creazione'."""
    rows = [SUBSCRIPTIONS[k] for k in (ordered if ordered is not None else by_created(labels))]
    people = [ASSOCIATES[row['associate']] for row in rows]
    data = [[f"{person['first_name']} {person['last_name']}".strip() for person in people],
            [person['email'] for person in people],
            [STATUS_LANG[row['status']] for row in rows],
            [current_year_text(row) for row in rows],
            [f"{row['created'][8:10]}/{row['created'][5:7]}/{row['created'][:4]}" for row in rows],
            ['presente' if row['medical'] else '-' for row in rows],
            [USERS[row['user']]['username'] for row in rows],
            [', '.join(TAGS[t]['name'] for t in row['tags']) for row in rows]]
    columns = ['Tesserato', 'Email', 'Stato', 'Anno fiscale', 'Certificato', 'Data creazione', 'Utente', 'Tag']
    if fmt == 'pdf':
        # generate_pdf_from_data(zip(*rows), columns, title=...): the filename keeps the default title.
        return {'file': {'$pdf': {'engine': 'data_table', 'columns': columns, 'rows': [list(row) for row in zip(*data)],
                                  'title': f'{title} (giorno stampa $today)'}},
                'filename': f'[$today] Iscrizioni filtrate - {DENOMINATION[association]}.pdf'}
    return {'file': {'$xlsx': {'engine': 'excel_utils', 'columns': columns, 'data': data}},
            'filename': f'[$today] {title} - {DENOMINATION[association]}.xlsx'}


def excel(name, actor, query, status, response, **options):
    if 'raw_body' not in options:
        options.setdefault('body', EXCEL)
    add(f'list-excel-{name}', actor, LIST + query, status, response, method='POST', **options)


excel('owner', 'owner', '', 200, export(own_listed()))
excel('full-collaborator', 'full_collaborator', '', 200, export(own_listed()))
excel('admin-impersonating-owner', 'admin', '', 200, export(own_listed()), headers=ADMIN_OWNER)
excel('owner-scoped-full-collaborator', 'owner', '', 200, export(own_listed()), headers=OWNER_FULL)
excel('form-body', 'owner', '', 200, export(own_listed()), raw_body='format=excel', content_type='application/x-www-form-urlencoded')
excel('form-last-format', 'owner', '', 200, export(own_listed()), raw_body='format=pdf&format=excel',
      content_type='application/x-www-form-urlencoded')
excel('extra-fields-ignored', 'owner', '', 200, export(own_listed()), body={'format': 'excel', 'title': 'x', 'm': '1'})
excel('ignores-pagination', 'owner', '?pagination[perpage]=1&pagination[page]=9', 200, export(own_listed()))
excel('group', 'owner', '', 200, export(own_listed(OWN_GROUP)), headers=GROUP)
excel('group-foreign-empty', 'owner', '', 200, export([]), headers={'X-Group-Id': FOREIGN_GROUP})
excel('type-athletes-title', 'owner', '?type=athletes', 200, export(where(lambda r: r['type'] in (2, 3)), 'Tesserati'))
excel('type-associates-title', 'owner', '?type=associates', 200, export(where(lambda r: r['type'] in (1, 2)), 'Libro Soci'))
excel('search', 'owner', '?query[generalSearch]=rossi', 200, export(searched(own_listed(), 'rossi')))
excel('search-empty', 'owner', '?query[generalSearch]=zzzz', 200, export([]))
excel('tags-any', 'owner', f"?query[tags]={T['master']['id']},{T['agonisti']['id']}", 200, export(where(lambda r: bool(r['tags']))))
excel('status-several', 'owner', '?query[status_flag]=1,5', 200, export(where(lambda r: r['status'] in (1, 5))))
excel('certificate-missing', 'owner', '?query[certificate_missing_flag]=1', 200, export(where(lambda r: r['medical'] is None)))
excel('sort-lastname-asc', 'owner', '?query[current_year]=1&query[sort_lastname_asc_flag]=1', 200,
      export(CURRENT, ordered=ordered_by(CURRENT, last)))
excel('sort-associate-desc', 'owner', '?query[current_year]=1&sort[field]=associate&sort[sort]=desc', 200,
      export(CURRENT, ordered=ordered_by(CURRENT, first, True)))
excel('sort-creation-asc', 'owner', '?sort[field]=creation_date', 200, export(own_listed(), ordered=list(reversed(by_created(own_listed())))))
excel('sort-unknown', 'owner', '?sort[field]=nope', 500, SERVER)
# A relation path is compiled when the rows are read: an invalid one raises there.
excel('sort-relation-unknown', 'owner', '?sort[field]=user__nope', 500, SERVER)
excel('foreign-owner-row-without-associate', 'foreign_owner', '', 500, SERVER)
excel('foreign-owner-status', 'foreign_owner', '?query[status_flag]=2', 200,
      export(where(lambda r: r['status'] == 2, own_listed(association=FOREIGN)), association=FOREIGN))
excel('foreign-owner-tag', 'foreign_owner', f"?query[tags]={T['estero']['id']}", 200,
      export(where(lambda r: 'estero' in r['tags'], own_listed(association=FOREIGN)), association=FOREIGN))
excel('format-case-sensitive', 'owner', '', 500, SERVER, body={'format': 'EXCEL'})
excel('format-list', 'owner', '', 500, SERVER, body={'format': ['excel']})
excel('string-body', 'owner', '', 500, SERVER, raw_body='"excel"', content_type='application/json')
excel('malformed-json', 'owner', '', 400, {'detail': 'JSON parse error - Expecting value: line 1 column 1 (char 0)'}, raw_body='nope',
      content_type='application/json')
excel('filter-error-before-body', 'owner', '?query[from_age]=x', 500, SERVER, raw_body='nope', content_type='application/json')
excel('mode-lists', 'owner', '?m=1', 200, mode_body(where(lambda r: r['status'] == 4)))
excel('owner-without-association', 'owner_without_association', '', 500, SERVER)


# --- subscription/list: POST pdf (the same rows as a reportlab table document, TESTS/contracts/pdf.py) ---
PDF = {'format': 'pdf'}


def pdf(name, actor, query, status, response, **options):
    if 'raw_body' not in options:
        options.setdefault('body', PDF)
    add(f'list-pdf-{name}', actor, LIST + query, status, response, method='POST', **options)


pdf('owner', 'owner', '', 200, export(own_listed(), fmt='pdf'))
pdf('full-collaborator', 'full_collaborator', '', 200, export(own_listed(), fmt='pdf'))
pdf('admin-impersonating-owner', 'admin', '', 200, export(own_listed(), fmt='pdf'), headers=ADMIN_OWNER)
pdf('form-body', 'owner', '', 200, export(own_listed(), fmt='pdf'), raw_body='format=pdf', content_type='application/x-www-form-urlencoded')
pdf('form-last-format', 'owner', '', 200, export(own_listed(), fmt='pdf'), raw_body='format=excel&format=pdf',
    content_type='application/x-www-form-urlencoded')
pdf('ignores-pagination', 'owner', '?pagination[perpage]=1&pagination[page]=9', 200, export(own_listed(), fmt='pdf'))
pdf('group', 'owner', '', 200, export(own_listed(OWN_GROUP), fmt='pdf'), headers=GROUP)
pdf('group-foreign-empty', 'owner', '', 200, export([], fmt='pdf'), headers={'X-Group-Id': FOREIGN_GROUP})
pdf('type-athletes-title', 'owner', '?type=athletes', 200, export(where(lambda r: r['type'] in (2, 3)), 'Tesserati', fmt='pdf'))
pdf('type-associates-title', 'owner', '?type=associates', 200, export(where(lambda r: r['type'] in (1, 2)), 'Libro Soci', fmt='pdf'))
pdf('search', 'owner', '?query[generalSearch]=rossi', 200, export(searched(own_listed(), 'rossi'), fmt='pdf'))
pdf('tags-any', 'owner', f"?query[tags]={T['master']['id']},{T['agonisti']['id']}", 200,
    export(where(lambda r: bool(r['tags'])), fmt='pdf'))
pdf('sort-lastname-asc', 'owner', '?query[current_year]=1&query[sort_lastname_asc_flag]=1', 200,
    export(CURRENT, ordered=ordered_by(CURRENT, last), fmt='pdf'))
pdf('sort-unknown', 'owner', '?sort[field]=nope', 500, SERVER)
pdf('sort-relation-unknown', 'owner', '?sort[field]=user__nope', 500, SERVER)
pdf('foreign-owner-row-without-associate', 'foreign_owner', '', 500, SERVER)
pdf('foreign-owner-tag', 'foreign_owner', f"?query[tags]={T['estero']['id']}", 200,
    export(where(lambda r: 'estero' in r['tags'], own_listed(association=FOREIGN)), association=FOREIGN, fmt='pdf'))
pdf('format-case-sensitive', 'owner', '', 500, SERVER, body={'format': 'PDF'})
pdf('owner-without-association', 'owner_without_association', '', 500, SERVER)


# --- subscription/list: field extraction ---
def tutor_contact(label):
    tutors = [ASSOCIATES[t] for t, _ in TUTORS.get(label, [])] if label else []
    return (any(t['email'] not in (None, '') for t in tutors) and any(t['email'] is not None for t in tutors)
            and any(t['phone'] not in (None, '') for t in tutors) and any(t['phone'] is not None for t in tutors))


def field_values(field, group=None, association=OWN):
    values = []
    for k, r in SUBSCRIPTIONS.items():
        if r['association'] != association or r['archived'] or not visible(r, group):
            continue
        associate = ASSOCIATES[r['associate']] if r['associate'] else None
        email = associate['email'] if associate else None
        phone = associate['phone'] if associate else None
        incomplete = email in ('', None) or phone in ('', None)
        if incomplete and not tutor_contact(r['associate']):
            continue
        value = None if associate is None else (associate['id'] if field == 'pk' else drf_time(associate['created']) if field == 'creation_date'
                                                else associate['association'] if field == 'sport_association_id' else associate[field])
        if value not in values:
            values.append(value)
    return {'data': values}


for field in ('email', 'born_date', 'is_minor', 'creation_date', 'pk', 'tax_code', 'user', 'sport_association_id'):
    add(f'list-field-{field.replace("_", "-")}', 'owner', LIST + f'?field={field}', 200, field_values(field), unordered=True)
add('list-field-group', 'owner', LIST + '?field=email', 200, field_values('email', OWN_GROUP), headers=GROUP, unordered=True)
add('list-field-foreign', 'foreign_owner', LIST + '?field=email', 200, field_values('email', association=FOREIGN), unordered=True)
add('list-field-athlete', 'athlete', LIST + '?field=email', 200, {'data': []}, unordered=True)
add('list-field-unknown', 'owner', LIST + '?field=nope', 500, SERVER)
add('list-field-empty-is-listing', 'owner', LIST + '?field=', 200, OWN_LIST)
add('list-field-before-filters', 'owner', LIST + '?field=email&query[from_age]=x&m=1', 200, field_values('email'), unordered=True)

# --- subscription/list/all ---
OWN_ALL = own_listed()
add('all-owner', 'owner', ALL, 200, all_body(OWN_ALL), unordered=True)
add('all-full-collaborator', 'full_collaborator', ALL, 200, all_body(OWN_ALL), unordered=True)
add('all-admin-impersonating-owner', 'admin', ALL, 200, all_body(OWN_ALL), headers=ADMIN_OWNER, unordered=True)
add('all-owner-scoped-full-collaborator', 'owner', ALL, 200, all_body(OWN_ALL), headers=OWNER_FULL, unordered=True)
add('all-group', 'owner', ALL, 200, all_body(own_listed(OWN_GROUP)), headers=GROUP, unordered=True)
add('all-foreign-owner-without-associate', 'foreign_owner', ALL, 500, SERVER)
add('all-current-year', 'owner', ALL + '?current_year=1', 200, all_body(where(lambda r: r['start'] is not None and is_current(r))),
    unordered=True)
add('all-current-year-true', 'owner', ALL + '?current_year=true', 200, all_body(where(lambda r: r['start'] is not None and is_current(r))),
    unordered=True)
add('all-current-year-other', 'owner', ALL + '?current_year=yes', 200, all_body(OWN_ALL), unordered=True)
add('all-type-athletes', 'owner', ALL + '?type=athletes', 200, all_body(where(lambda r: r['type'] in (2, 3))), unordered=True)
add('all-type-associates', 'owner', ALL + '?type=associates', 200, all_body(where(lambda r: r['type'] in (1, 2))), unordered=True)
add('all-type-unknown', 'owner', ALL + '?type=altro', 200, all_body(OWN_ALL), unordered=True)
add('all-course', 'owner', ALL + f"?course_id={COURSES['swim']['id']}", 200,
    all_body(where(lambda r: r['id'] not in (S['cur_mario'], S['giulia']))), unordered=True)
add('all-course-deleted-subscription-kept', 'owner', ALL + f"?course_id={COURSES['other']['id']}", 200, all_body(OWN_ALL), unordered=True)
add('all-course-malformed', 'owner', ALL + '?course_id=nope', 500, SERVER)
add('all-course-null-subscription-excludes-all', 'owner', ALL + f"?course_id={COURSES['broken']['id']}", 200, all_body([]))
add('all-athlete-without-association', 'athlete', ALL, 403, {'msg': 'not allowed'})
add('all-athlete', 'athlete', ALL + f'?sport_association={OWN}', 200, all_body(['athlete']))
add('all-athlete-foreign', 'multi_athlete', ALL + f'?sport_association={FOREIGN}&type=athletes', 200, all_body(['athlete_foreign']))
add('all-athlete-malformed-association', 'athlete', ALL + '?sport_association=nope', 500, SERVER)
add('all-athlete-empty-association', 'athlete', ALL + '?sport_association=', 500, SERVER)
add('all-athlete-current-year', 'athlete', ALL + f'?sport_association={OWN}&current_year=1', 200, all_body(['athlete']))
PREREG = ALL + '?preregistration=1'
add('all-preregistration', 'owner', PREREG, 200, preregistration(OWN_ALL))
add('all-preregistration-group', 'owner', PREREG, 200, preregistration(own_listed(OWN_GROUP)), headers=GROUP)
add('all-preregistration-other-value', 'owner', ALL + '?preregistration=2', 200, all_body(OWN_ALL), unordered=True)
add('all-preregistration-ignores-filters', 'owner', PREREG + '&type=athletes&course_id=nope', 200, preregistration(OWN_ALL))
add('all-preregistration-athlete', 'athlete', PREREG + f'&sport_association={OWN}', 200, preregistration(['athlete']))
add('all-preregistration-athlete-status', 'multi_athlete', PREREG + f'&sport_association={FOREIGN}', 200, preregistration(['athlete_foreign']))
add('all-preregistration-athlete-without-association', 'athlete', PREREG, 200, {'data': {}})
add('all-preregistration-foreign-without-associate', 'foreign_owner', PREREG, 500, SERVER)

# --- subscription/list/archived ---
OWN_ARCHIVED = archived_listed()
add('archived-owner', 'owner', ARCHIVED, 200, archived_page(OWN_ARCHIVED))
add('archived-full-collaborator', 'full_collaborator', ARCHIVED, 200, archived_page(OWN_ARCHIVED))
add('archived-admin-impersonating-owner', 'admin', ARCHIVED, 200, archived_page(OWN_ARCHIVED), headers=ADMIN_OWNER)
add('archived-owner-scoped-full-collaborator', 'owner', ARCHIVED, 200, archived_page(OWN_ARCHIVED), headers=OWNER_FULL)
add('archived-foreign-owner', 'foreign_owner', ARCHIVED, 200, archived_page([]))
add('archived-athlete', 'athlete', ARCHIVED, 401, '<empty>', challenge=False)
add('archived-group', 'owner', ARCHIVED, 200, archived_page(archived_listed(OWN_GROUP), group=OWN_GROUP), headers=GROUP)
add('archived-group-renewal-lookup', 'owner', ARCHIVED + '?query[generalSearch]=bianchi', 200,
    archived_page(searched(archived_listed(OWN_GROUP), 'bianchi'), group=OWN_GROUP), headers={'X-Group-Id': OWN_GROUP})
add('archived-paginated', 'owner', ARCHIVED + '?pagination[perpage]=2&pagination[page]=2', 200, archived_page(OWN_ARCHIVED, number=2, size=2))
add('archived-invalid-page', 'owner', ARCHIVED + '?pagination[page]=3', 404, INVALID_PAGE)
for name, raw, query in (('name', 'rossi', 'rossi'), ('date', '01/09/2022', '01/09/2022'), ('words', 'lucia bianchi', 'lucia%20bianchi'),
                         ('status', '5', '5'), ('nothing', 'zzzz', 'zzzz')):
    add(f'archived-search-{name}', 'owner', ARCHIVED + '?query[generalSearch]=' + query, 200, archived_page(searched(OWN_ARCHIVED, raw)))
add('archived-search-not-expiry', 'owner', ARCHIVED + '?query[generalSearch]=scade=31/12/2021', 200,
    archived_page(searched(OWN_ARCHIVED, 'scade=31/12/2021')))
WITH_ASSOCIATE = [k for k in OWN_ARCHIVED if SUBSCRIPTIONS[k]['associate']]
add('archived-sort-associate', 'owner', ARCHIVED + '?query[generalSearch]=a&sort[field]=associate', 200,
    archived_page(searched(OWN_ARCHIVED, 'a'), ordered=ordered_by(searched(OWN_ARCHIVED, 'a'),
                  lambda k: (first(k) if SUBSCRIPTIONS[k]['associate'] else '￿'))))
add('archived-sort-start-date', 'owner', ARCHIVED + '?sort[field]=start_date&sort[sort]=desc', 200,
    archived_page(OWN_ARCHIVED, ordered=ordered_by(OWN_ARCHIVED, lambda k: SUBSCRIPTIONS[k]['start'], True)))
add('archived-sort-lastname-flag-zero', 'owner', ARCHIVED + '?query[generalSearch]=a&query[sort_lastname_asc_flag]=0', 200,
    archived_page(WITH_ASSOCIATE, ordered=ordered_by([k for k in searched(OWN_ARCHIVED, 'a')], lambda k: last(k) if SUBSCRIPTIONS[k]['associate'] else '￿')))
add('archived-sort-lastname-desc', 'owner', ARCHIVED + '?query[sort_lastname_desc_flag]=1&sort[field]=start_date', 200,
    archived_page(OWN_ARCHIVED, ordered=ordered_by(OWN_ARCHIVED, lambda k: last(k) if SUBSCRIPTIONS[k]['associate'] else '\uffff', True)))
add('archived-sort-unknown', 'owner', ARCHIVED + '?sort[field]=nope', 500, SERVER)
# order_by('?') is RANDOM() compiled with the page; the archived view has no field filters, and one subscription id leaves
# the order unambiguous. '-?' is a FieldError.
RANDOM_ARCHIVED = searched(OWN_ARCHIVED, S['arch_late'])
assert len(RANDOM_ARCHIVED) == 1
add('archived-sort-random-one-row', 'owner', ARCHIVED + f"?query[generalSearch]={S['arch_late']}&sort[field]=?&sort[sort]=asc", 200,
    archived_page(RANDOM_ARCHIVED))
add('archived-sort-random-desc', 'owner', ARCHIVED + '?sort[field]=?&sort[sort]=desc', 500, SERVER)
add('archived-sort-own-relation-invalid-page', 'owner', ARCHIVED + '?sort[field]=payment&pagination[page]=4', 404, INVALID_PAGE)
add('archived-sort-age-unknown', 'owner', ARCHIVED + '?sort[field]=age', 500, SERVER)
add('archived-sort-relation-replaced-by-lastname', 'owner', ARCHIVED + '?sort[field]=medical&query[sort_lastname_desc_flag]=1', 200,
    archived_page(OWN_ARCHIVED, ordered=ordered_by(OWN_ARCHIVED, lambda k: last(k) if SUBSCRIPTIONS[k]['associate'] else '\uffff', True)))

# --- subscription/<uid>/info ---
add('info-owner', 'owner', info_path('cur_mario'), 200, info_body('cur_mario'))
add('info-full-collaborator', 'full_collaborator', info_path('cur_mario'), 200, info_body('cur_mario'))
add('info-admin-impersonating-owner', 'admin', info_path('cur_mario'), 200, info_body('cur_mario'), headers=ADMIN_OWNER)
add('info-owner-scoped-full-collaborator', 'owner', info_path('cur_mario'), 200, info_body('cur_mario'), headers=OWNER_FULL)
add('info-uppercase-uuid', 'owner', f"/subscription/{S['cur_mario'].upper()}/info", 200, info_body('cur_mario'))
add('info-hyphenless-uuid', 'owner', f"/subscription/{S['giulia'].replace('-', '')}/info", 200, info_body('giulia'))
add('info-minor-with-tutor', 'owner', info_path('giulia'), 200, info_body('giulia'))
add('info-archived', 'owner', info_path('arch_mario'), 200, info_body('arch_mario'))
add('info-old', 'owner', info_path('old_mario'), 200, info_body('old_mario'))
add('info-group', 'owner', info_path('cur_mario'), 404, {'msg': 'Subscription not found.'}, headers=GROUP)
add('info-group-malformed-ignored', 'owner', info_path('cur_mario'), 200, info_body('cur_mario'), headers={'X-Group-Id': 'x'})
add('info-malformed', 'owner', '/subscription/nope/info', 400, BAD_UUID)
add('info-athlete-malformed', 'athlete', '/subscription/nope/info', 400, BAD_UUID)
add('info-unknown', 'owner', f'/subscription/{UNKNOWN}/info', 404, {'msg': 'Subscription not found.'})
add('info-foreign', 'owner', info_path('abroad'), 403, {'detail': 'User not allowed.'})
add('info-foreign-owner', 'foreign_owner', info_path('abroad'), 200, info_body('abroad'))
add('info-athlete-own', 'athlete', info_path('athlete'), 200, info_body('athlete'))
add('info-athlete-other-association', 'multi_athlete', info_path('athlete_foreign'), 200, info_body('athlete_foreign'))
add('info-athlete-same-tax-code', 'multi_athlete', info_path('abroad'), 200, info_body('abroad'))
add('info-athlete-blank-tax-code-other-user', 'blank_athlete', info_path('e_other'), 403, {'detail': 'Subscription not found.'})
add('info-athlete-not-own', 'athlete', info_path('cur_mario'), 403, {'detail': 'Subscription not found.'})
add('info-athlete-uppercase', 'athlete', f"/subscription/{S['athlete'].upper()}/info", 403, {'detail': 'Subscription not found.'})
add('info-athlete-unknown', 'athlete', f'/subscription/{UNKNOWN}/info', 403, {'detail': 'Subscription not found.'})

# --- subscription/<uid>/calendar ---
add('calendar-owner', 'owner', calendar_path('cur_mario'), 200, calendar('cur_mario'), unordered=True)
add('calendar-full-collaborator', 'full_collaborator', calendar_path('cur_mario'), 200, calendar('cur_mario'), unordered=True)
add('calendar-admin-impersonating-owner', 'admin', calendar_path('cur_mario'), 200, calendar('cur_mario'), headers=ADMIN_OWNER, unordered=True)
add('calendar-owner-scoped-full-collaborator', 'owner', calendar_path('cur_mario'), 200, calendar('cur_mario'), headers=OWNER_FULL,
    unordered=True)
add('calendar-giulia', 'owner', calendar_path('giulia'), 200, calendar('giulia'), unordered=True)
add('calendar-without-courses', 'owner', calendar_path('baby'), 200, calendar('baby'))
add('calendar-missing-all-day', 'owner', calendar_path('nobirth'), 500, SERVER)
add('calendar-foreign', 'owner', calendar_path('abroad'), 200, calendar(None))
add('calendar-unknown', 'owner', f'/subscription/{UNKNOWN}/calendar', 200, calendar(None))
add('calendar-group-hidden', 'owner', calendar_path('cur_mario'), 200, calendar(None), headers=GROUP)
add('calendar-malformed', 'owner', '/subscription/nope/calendar', 400, BAD_UUID)
add('calendar-uppercase', 'owner', f"/subscription/{S['cur_mario'].upper()}/calendar", 200, calendar('cur_mario'), unordered=True)
add('calendar-athlete-own', 'athlete', calendar_path('athlete'), 200, calendar('athlete'))
add('calendar-athlete-not-own', 'athlete', calendar_path('cur_mario'), 200, calendar(None))
add('calendar-athlete-malformed', 'athlete', '/subscription/nope/calendar', 400, BAD_UUID)

# --- subscription_list for athletes: get_optimized_subscriptions ------------------------------------------------------------
ASSOCIATION_SEARCH = {
    OWN: {'denomination': 'Message reads own', 'tax_code': '70000000001', 'owner': OWNER,
          'card': {'emit_only_on_approval': CARD['emit_only_on_approval'], 'customized_template': CARD['customized_template']}},
    FOREIGN: {'denomination': 'Message reads foreign', 'tax_code': '70000000002', 'owner': FOREIGN_OWNER,
              'card': {'emit_only_on_approval': False, 'customized_template': {}}},
}


def search_association(association):
    """SportAssociationSearchSerializer: the seeded associations have no address; their owners no avatar, online
    payments enabled without Stripe credentials (False); registration_features() lists the family registration."""
    spec = ASSOCIATION_SEARCH[association]
    user = USERS[spec['owner']]
    return {'denomination': spec['denomination'], 'tax_code': spec['tax_code'], 'address': None, 'address_cap': None,
            'address_city': None, 'sport_association_id': association, 'membership_card_configuration': spec['card'],
            'user': {'first_name': user['first_name'], 'last_name': user['last_name'], 'username': user['username'], 'avatar_image': None,
                     'preview_and_custom_features': ['Iscrizione per famiglia'], 'disable_account_creation': False,
                     'force_account_creation': False, 'online_payments': False}}


def athlete_associate(label):
    """user_serializers.AssociateSerializer; get_user falls back to the association owner."""
    row = ASSOCIATES[label]
    owner = OWNER if row['association'] == OWN else FOREIGN_OWNER
    keys = ('address', 'address_cap', 'address_city', 'born_city', 'born_date', 'email', 'sex', 'first_name', 'last_name', 'is_minor',
            'tax_code', 'phone', 'family_role')
    return {'associate_id': row['id'], **{key: row[key] for key in keys}, 'sport_association': row['association'],
            'user': row['user'] or owner, 'family': row['family']}


def athlete_item(label, group=None):
    row = SUBSCRIPTIONS[label]
    medical, medical_document = medical_fields(row)
    document = DOCUMENTS[row['document']] if row['document'] else None
    courses = [cs for cs in COURSE_SUBS.values() if cs['subscription'] == label and not cs['deleted']]
    return {
        'subscription_id': row['id'], 'creation_date': drf_time(row['created']), 'start_date': row['start'], 'end_date': row['end'],
        'status_flag': row['status'], 'type': row['type'], 'role': row['role'], 'acceptance_date': row['acceptance_date'],
        'resignation_date': row['resignation_date'], 'signature_url': row['signature_url'], 'deleted': row['deleted'],
        'archived': row['archived'], 'draft': row['draft'], 'trial': row['trial'], 'meta': row['meta'], 'custom_data': row['custom_data'],
        'additional_fields': row['additional_fields'], 'subscription_number': row['number'], 'subscription_type': row['subscription_type'],
        'competitive': row['competitive'], 'notes': row['notes'], 'user': row['user'], 'supplier': None, 'instructor': None,
        'document_pdf': document['id'] if document else None, 'payment': PAYMENTS[row['payment']]['id'] if row['payment'] else None,
        'group': row['group'], 'tags': [TAGS[t]['id'] for t in row['tags']],
        'associate': athlete_associate(row['associate']) if row['associate'] else None,
        'sport_association': search_association(row['association']), 'is_current': is_current(row),
        'carnets': any(c['subscription'] == label for c in CARNETS.values()),
        'medical': medical['id'] if medical else None, 'medical_token': medical_document['token'] if medical_document else None,
        'medical_expiration_date': medical['expiration'] if medical else None,
        'medical_document': medical_document['id'] if medical_document else None,
        'courses': [{'course_subscription_id': cs['id'], 'paid': cs['paid'], 'creation_date': drf_time(cs['created']),
                     'course__title': COURSES[cs['course']]['title'], 'course__course_id': COURSES[cs['course']]['id'],
                     'course__one_fee_payment': False, 'course__one_fee': 0.0, 'one_fee_payment': False} for cs in courses],
        'renewal_available': not is_current(row) and not renewal_lookup(label, group),
        'signature_present': bool(row['signature_storage_key'] or row['signature_url']),
    }


def athlete_list(user, group=None):
    """Own subscriptions and those whose associate has a tax code of them (group-aware), by -creation_date."""
    own = [k for k, r in SUBSCRIPTIONS.items() if r['user'] == user and visible(r, group)]
    taxes = {ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['tax_code'] for k in own if SUBSCRIPTIONS[k]['associate']} - {None, ''}
    labels = [k for k, r in SUBSCRIPTIONS.items() if visible(r, group) and (
        r['user'] == user or (r['associate'] and ASSOCIATES[r['associate']]['tax_code'] in taxes))]
    return {'data': {str(i): athlete_item(k, group) for i, k in enumerate(by_created(labels))}, 'meta': {}}


add('list-athlete', 'list_athlete', LIST, 200, athlete_list(LISTER))
add('list-athlete-post', 'list_athlete', LIST, 200, athlete_list(LISTER), method='POST', body={'format': 'pdf'})
add('list-excel-athlete-lists', 'list_athlete', LIST, 200, athlete_list(LISTER), method='POST', body=EXCEL)
add('list-athlete-ignores-filters', 'list_athlete', LIST + '?query[status_flag]=4&pagination[perpage]=1', 200, athlete_list(LISTER))
add('list-athlete-group', 'list_athlete', LIST, 200, athlete_list(LISTER, FOREIGN_GROUP), headers={'X-Group-Id': FOREIGN_GROUP})
add('list-athlete-own-association', 'athlete', LIST, 200, athlete_list(ATHLETE))
add('list-athlete-tax-code-other-user', 'multi_athlete', LIST, 200, athlete_list(MULTI))
add('list-athlete-blank-tax-code', 'blank_athlete', LIST, 200, athlete_list(BLANK))

# --- subscription_info without document_pdf: print_document_subscription.delay(id, request.headers.get('authorization')) ---
for name, actor, label in (('info-print-dispatch-owner', 'owner', 'baby'), ('info-print-dispatch-athlete', 'list_athlete', 'l_current')):
    add(name, actor, info_path(label), 200, info_body(label))
    cases[-1]['celery'] = [{'task': 'print_document_subscription', 'args': [S[label], '$authorization'], 'kwargs': []}]

# --- association-scoped athlete sessions: scoped_queryset's boundary on every read ------------------------------------------
FOREIGN_LISTER = {'X-Impersonation-Id': '$session:foreign_lister', 'User-Id': LISTER}
NOT_AVAILABLE_RESOURCE = {'detail': 'Risorsa non disponibile per questo utente e associazione.'}


def session_visible(user, association, group=None):
    """scoped_queryset(Subscription.objects) of an athlete's session, with the tax codes of the athlete's subscriptions there."""
    own = [k for k, r in SUBSCRIPTIONS.items() if r['user'] == user and r['association'] == association and visible(r, group)]
    taxes = {ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['tax_code'] for k in own if SUBSCRIPTIONS[k]['associate']} - {None, ''}
    members = {k for k, row in ASSOCIATES.items() if row['association'] == association and not row['deleted'] and visible(row, group)
               and (row['user'] == user or row['tax_code'] in taxes)}
    return [k for k, r in SUBSCRIPTIONS.items() if r['association'] == association and visible(r, group)
            and (r['user'] == user or r['associate'] in members)], taxes


def session_listed(user, association, group=None):
    """get_optimized_subscriptions inside the session: own or same tax code, among the session's subscriptions."""
    labels, taxes = session_visible(user, association, group)
    return [k for k in labels if SUBSCRIPTIONS[k]['user'] == user
            or (SUBSCRIPTIONS[k]['associate'] and ASSOCIATES[SUBSCRIPTIONS[k]['associate']]['tax_code'] in taxes)]


def session_list(user, association, group=None):
    return {'data': {str(i): athlete_item(k, group) for i, k in enumerate(by_created(session_listed(user, association, group)))},
            'meta': {}}


def dispatch(label):
    cases[-1]['celery'] = [{'task': 'print_document_subscription', 'args': [S[label], '$authorization'], 'kwargs': []}]


LISTED = by_created(session_listed(LISTER, FOREIGN))
assert LISTED == ['v_group_kin', 'v_group_own', 'l_notax', 'l_kid_owner', 'l_kid_own', 'l_past', 'l_current']
VISIBLE = set(session_visible(LISTER, FOREIGN)[0])
assert VISIBLE == set(LISTED) | {'v_member'} and not VISIBLE & {'v_gone', 'v_away'}
# Outside a session the same athlete also lists the deleted member's, the other association's member's and the kin's rows.
UNSCOPED = set(athlete_list(LISTER)['data'][i]['subscription_id'] for i in athlete_list(LISTER)['data'])
assert UNSCOPED == {S[k] for k in (VISIBLE - {'v_member'}) | {'v_gone', 'v_away'}}
add('list-session-athlete', 'foreign_owner', LIST, 200, session_list(LISTER, FOREIGN), headers=FOREIGN_LISTER)
add('list-session-athlete-post', 'foreign_owner', LIST, 200, session_list(LISTER, FOREIGN), method='POST', body=EXCEL,
    headers=FOREIGN_LISTER)
add('list-session-athlete-ignores-filters', 'foreign_owner', LIST + '?query[status_flag]=3&pagination[perpage]=1', 200,
    session_list(LISTER, FOREIGN), headers=FOREIGN_LISTER)
# Group-aware members: the athlete's member row is outside the group.
assert by_created(session_listed(LISTER, FOREIGN, FOREIGN_GROUP)) == ['v_group_own', 'l_notax']
assert S['v_group_kin'] in {row['subscription_id'] for row in athlete_list(LISTER, FOREIGN_GROUP)['data'].values()}
add('list-session-athlete-group', 'foreign_owner', LIST, 200, session_list(LISTER, FOREIGN, FOREIGN_GROUP),
    headers={**FOREIGN_LISTER, 'X-Group-Id': FOREIGN_GROUP})
add('list-session-athlete-own-association', 'owner', LIST, 200, session_list(ATHLETE, OWN), headers=SCOPED_ATHLETE)
assert session_listed(ATHLETE, OWN) == ['athlete']
# The field mode keeps to the associations of the user: the session's association is the owner's.
add('list-session-athlete-field', 'foreign_owner', LIST + '?field=email', 200, {'data': []}, headers=FOREIGN_LISTER)

SESSION_ALL = by_created([k for k in VISIBLE if SUBSCRIPTIONS[k]['user'] == LISTER])
assert SESSION_ALL == ['v_group_own', 'l_notax', 'l_kid_own', 'l_past', 'l_current']
add('all-session-athlete', 'foreign_owner', ALL + f'?sport_association={FOREIGN}', 200, all_body(SESSION_ALL), headers=FOREIGN_LISTER)
add('all-session-athlete-without-association', 'foreign_owner', ALL, 403, {'msg': 'not allowed'}, headers=FOREIGN_LISTER)
add('all-session-athlete-other-association', 'foreign_owner', ALL + f'?sport_association={OWN}', 403, NOT_AVAILABLE_RESOURCE,
    headers=FOREIGN_LISTER)
add('all-session-athlete-malformed-association', 'foreign_owner', ALL + '?sport_association=nope', 403, NOT_AVAILABLE_RESOURCE,
    headers=FOREIGN_LISTER)
# The owner's username passes the session's reference check; the view then compares it with the association key.
add('all-session-athlete-association-username', 'foreign_owner', ALL + f"?sport_association={USERS[FOREIGN_OWNER]['username']}", 500, SERVER,
    headers=FOREIGN_LISTER)
add('all-session-athlete-current-year', 'foreign_owner', ALL + f'?sport_association={FOREIGN}&current_year=1', 200,
    all_body([k for k in SESSION_ALL if is_current(SUBSCRIPTIONS[k])]), headers=FOREIGN_LISTER)
add('all-session-athlete-course', 'foreign_owner', ALL + f"?sport_association={FOREIGN}&course_id={COURSES['f_yoga']['id']}", 200,
    all_body([k for k in SESSION_ALL if k != 'l_current']), headers=FOREIGN_LISTER)
add('all-session-athlete-course-other-association', 'foreign_owner',
    ALL + f"?sport_association={FOREIGN}&course_id={COURSES['swim']['id']}", 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('all-session-athlete-preregistration', 'foreign_owner', PREREG + f'&sport_association={FOREIGN}', 200,
    preregistration([k for k in SESSION_ALL if SUBSCRIPTIONS[k]['status'] in (1, 2, 4, 5)]), headers=FOREIGN_LISTER)
add('all-session-athlete-own-association', 'owner', ALL + f'?sport_association={OWN}', 200, all_body(['athlete']), headers=SCOPED_ATHLETE)

add('info-session-athlete-own', 'foreign_owner', info_path('l_current'), 200, info_body('l_current', scope=FOREIGN), headers=FOREIGN_LISTER)
dispatch('l_current')
assert len(info_body('l_current', scope=FOREIGN)['data']['courses']) == 1 and len(info_body('l_current')['data']['courses']) == 2
add('info-session-athlete-family', 'foreign_owner', info_path('l_kid_owner'), 200, info_body('l_kid_owner', scope=FOREIGN),
    headers=FOREIGN_LISTER)
dispatch('l_kid_owner')
add('info-session-athlete-group', 'foreign_owner', info_path('v_group_own'), 200, info_body('v_group_own', FOREIGN_GROUP, scope=FOREIGN),
    headers={**FOREIGN_LISTER, 'X-Group-Id': FOREIGN_GROUP})
dispatch('v_group_own')
add('info-session-athlete-kin', 'foreign_owner', info_path('v_group_kin'), 200, info_body('v_group_kin', scope=FOREIGN),
    headers=FOREIGN_LISTER)
dispatch('v_group_kin')
add('info-session-athlete-kin-outside-group', 'foreign_owner', info_path('v_group_kin'), 403, NOT_AVAILABLE_RESOURCE,
    headers={**FOREIGN_LISTER, 'X-Group-Id': FOREIGN_GROUP})
add('info-session-athlete-deleted-member', 'foreign_owner', info_path('v_gone'), 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('info-session-athlete-member-elsewhere', 'foreign_owner', info_path('v_away'), 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
# A member of the session that the athlete's own lookup does not list.
add('info-session-athlete-member-row', 'foreign_owner', info_path('v_member'), 403, {'detail': 'Subscription not found.'},
    headers=FOREIGN_LISTER)
add('info-session-athlete-uppercase', 'foreign_owner', f"/subscription/{S['l_current'].upper()}/info", 403,
    {'detail': 'Subscription not found.'}, headers=FOREIGN_LISTER)
add('info-session-athlete-other-association', 'foreign_owner', info_path('cur_mario'), 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('info-session-athlete-unknown', 'foreign_owner', f'/subscription/{UNKNOWN}/info', 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('info-session-athlete-malformed', 'foreign_owner', '/subscription/nope/info', 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('info-session-athlete-own-association', 'owner', info_path('athlete'), 200, info_body('athlete', scope=OWN), headers=SCOPED_ATHLETE)

assert calendar('l_current', FOREIGN) != calendar('l_current') and len(calendar('l_current', FOREIGN)['data']['events']) == 1
add('calendar-session-athlete-own', 'foreign_owner', calendar_path('l_current'), 200, calendar('l_current', FOREIGN), headers=FOREIGN_LISTER)
add('calendar-athlete-courses-of-two-associations', 'list_athlete', calendar_path('l_current'), 200, calendar('l_current'), unordered=True)
add('calendar-session-athlete-family', 'foreign_owner', calendar_path('l_kid_owner'), 200, calendar(None), headers=FOREIGN_LISTER)
add('calendar-session-athlete-deleted-member', 'foreign_owner', calendar_path('v_gone'), 403, NOT_AVAILABLE_RESOURCE, headers=FOREIGN_LISTER)
add('calendar-session-athlete-malformed', 'foreign_owner', '/subscription/nope/calendar', 403, NOT_AVAILABLE_RESOURCE,
    headers=FOREIGN_LISTER)
add('calendar-session-athlete-own-association', 'owner', calendar_path('athlete'), 200, calendar('athlete', OWN), headers=SCOPED_ATHLETE)

assert len({c['name'] for c in cases}) == len(cases)
SOURCE = {'matrix_version': 1, 'scope': 'subscription list, list/all, list/archived, info and calendar reads', 'ids': IDS,
          'extra_users': EXTRA_USERS, 'users': USERS, 'documents': DOCUMENTS, 'medicals': MEDICALS, 'tags': TAGS, 'associates': ASSOCIATES, 'tutors': TUTORS,
          'payments': PAYMENTS, 'subscriptions': SUBSCRIPTIONS, 'courses': COURSES, 'course_subscriptions': COURSE_SUBS,
          'installments': INSTALLMENTS, 'registries': REGISTRIES, 'locations': LOCATIONS, 'files': FILES, 'card': CARD, 'carnets': CARNETS,
          'sessions': SESSIONS, 'membership_instructor': MEMBERSHIP_INSTRUCTOR, 'membership_invoice': MEMBERSHIP_INVOICE, 'membership_payments': MEMBERSHIPS,
          'cases': cases}
OUTPUT.write_text(json.dumps(SOURCE, ensure_ascii=False, indent=1) + '\n')
print(len(cases), 'cases')
