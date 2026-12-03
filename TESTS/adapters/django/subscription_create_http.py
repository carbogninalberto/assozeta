"""Parent-only subscription/add HTTP runner; imports are inert.

service_context points Django's channel layer (GoMirroredRedisChannelLayer)
at the run's private Redis database 0, where production keeps it and where
the Go server writes. seed_rows applies the association/owner settings and
inserts (audit disabled) associates, certificates, subscriptions, a payment,
the default bank account and, when the database has none, the default
payment category. A case's `setup` updates the settings before the case.

Every case is checked against the complete model state:
- new and changed associates, tutor relations, payments, subscriptions,
  memberships, certificates and notification broadcasts are exact (new rows
  are the model's field defaults overlaid with the authored columns; keys are
  uuid4 and creation dates fall in the request window);
- the auditlog entries are exactly the authored ones in order, creates being
  every stored field against None with the authored in-memory renderings;
- the Celery messages on the broker (check_workflows_trigger with UUIDs,
  print_document_subscription with the Authorization header);
- the notification store (Redis DB 0 broadcast_<owner>: Python json.dumps
  of the previous list plus the new item with a uuid1 id and expires within
  the window plus 30 days), the user_broadcasts cache entry, the
  notification_push message a Channels consumer of notifications_user_<owner>
  receives, and the mirrored envelope on assozeta:realtime:v1.
Failures leave all of it unchanged.
"""
from contextlib import contextmanager
from datetime import date, datetime, time as day_time, timedelta, timezone
import json
import os
import pickle
import re
import threading
import time
import uuid

from TESTS.contracts import test_subscription_create_http as contract
from TESTS.adapters.django import family_harness as harness
from TESTS.adapters.django import message_read_scopes as scopes
from TESTS.adapters.django import message_reads as shared
from TESTS.adapters.django.workflow_writes_http import keyed
from TESTS.adapters.django import default_payment_category
from TESTS.adapters.django import public_flow_throttle as throttle

SOURCES = ('TESTS/fixtures/subscription_create_http.json', 'TESTS/contracts/test_subscription_create_http.py',
           'TESTS/adapters/django/subscription_create_http.py', 'BE/application/views/subscriptions_views.py',
           'BE/application/utils/subscriptions_utils.py', 'BE/application/models/subscriptions_models.py',
           'BE/application/models/user_models.py', 'BE/application/models/payment_models.py',
           'BE/application/serializers/user_serializers.py', 'BE/application/serializers/auth_serializers.py',
           'BE/application/serializers/subscriptions_serializers.py', 'BE/application/exceptions.py',
           'BE/application/signals.py', 'BE/application/tasks.py', 'BE/application/utils/api_utils.py',
           'BE/application/utils/notification_utils.py', 'BE/notifications/services.py', 'BE/notifications/utils.py',
           'BE/notifications/models.py', 'BE/notifications/realtime_layer.py', 'BE/application/audit_resolvers.py',
           'BE/application/mixin.py', 'BE/application/permissions_registry.py', 'BE/application/impersonation_scope.py',
           'BE/core/celery.py', 'BE/core/settings.py', 'BE/application/services/subscription_service.py',
           'BE/application/views/auth_views.py', 'BE/templates/email/account/email_welcome_password_message.html',
           'TESTS/adapters/django/instance_logo.py', 'TESTS/adapters/django/s3_objects.py',
           'TESTS/adapters/django/public_flow_throttle.py', 'BE/application/public_limits.py') + harness.SOURCES + default_payment_category.SOURCES
BUCKET = 'subscription-create-fixture'
LOCATION = 'subscription-create'
PUBLIC_BASE = 'https://cdn.example.test/firme'
SENTINEL = ('subscription-create/sentinel/keep.txt', b'sentinel')
STORAGE = {}
TTL = 60 * 60 * 24 * 30
REALTIME = 'assozeta:realtime:v1'
CATEGORY_NAME = 'entrate e proventi da attività tipiche'
LABELS = {
    'associate': 'application.Associate', 'relation': 'application.AssociateTutorRelation', 'payment': 'application.Payment',
    'subscription': 'application.Subscription', 'membership': 'application.SubscriptionMembership',
    'medical': 'application.MedicalCertificate', 'broadcast': 'notifications.NotificationsBroadcast',
    'user_broadcast': 'notifications.UserNotificationsBroadcast', 'signature': 'application.Signature',
}
USER = 'application.User'
DOCUMENT = 'docmanager.Document'
MANAGED = (*LABELS.values(), USER, DOCUMENT, harness.AUDIT, harness.INDEX)
KEYS = {'application.Associate': 'associate_id', 'application.AssociateTutorRelation': 'id', 'application.Payment': 'payment_id',
        'application.Subscription': 'subscription_id', 'application.SubscriptionMembership': 'subscription_membership_id',
        'application.MedicalCertificate': 'medical_id', 'notifications.NotificationsBroadcast': 'broadcast_id',
        'notifications.UserNotificationsBroadcast': 'user_broadcast_id', 'application.Signature': 'signature_id', 'application.User': 'user_id', 'docmanager.Document': 'document_id'}
STATE = {}


def models():
    from application.models import Associate, Payment, Subscription
    from application.models.subscriptions_models import MedicalCertificate, SubscriptionMembership
    from application.models.user_models import AssociateTutorRelation
    from notifications.models import NotificationsBroadcast, UserNotificationsBroadcast
    from application.models.subscriptions_models import Signature
    from docmanager.models import Document
    return {DOCUMENT: Document, 'application.Signature': Signature,'application.Associate': Associate, 'application.AssociateTutorRelation': AssociateTutorRelation,
            'application.Payment': Payment, 'application.Subscription': Subscription,
            'application.SubscriptionMembership': SubscriptionMembership, 'application.MedicalCertificate': MedicalCertificate,
            'notifications.NotificationsBroadcast': NotificationsBroadcast,
            'notifications.UserNotificationsBroadcast': UserNotificationsBroadcast}


@contextmanager
def service_context(report, log):
    """The channel layer on DB 0 and a private MinIO as the default storage for both servers (no object ACL,
    AWS_S3_PUBLIC_BASE_URL set); the bucket keeps only the sentinel at the end."""
    import boto3
    from botocore.config import Config
    from django.test.utils import override_settings
    from TESTS.adapters.django.instance_logo import minio
    layers = {'default': {'BACKEND': 'notifications.realtime_layer.GoMirroredRedisChannelLayer', 'CONFIG': {'hosts': [{
        'address': f'redis://127.0.0.1:{os.environ["REDIS_PORT"]}/0', 'password': os.environ['REDIS_PASSWORD']}]}}}
    with minio(log, dict(os.environ), report) as (endpoint, access, secret):
        client = boto3.client('s3', endpoint_url=endpoint, aws_access_key_id=access, aws_secret_access_key=secret, region_name='us-east-1',
                              config=Config(signature_version='s3v4', retries={'max_attempts': 0}, s3={'addressing_style': 'path'}))
        client.create_bucket(Bucket=BUCKET)
        client.put_object(Bucket=BUCKET, Key=SENTINEL[0], Body=SENTINEL[1], ContentType='text/plain')
        storages = {'default': {'BACKEND': 'storages.backends.s3boto3.S3Boto3Storage'},
                    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
        STORAGE.update(client=client)
        saved = os.environ.get('GO_FIXTURE_ENVIRONMENT')
        # The zlib this interpreter's Pillow compresses PNGs with (the placeholder certificate image).
        from PIL import features
        zlib = 'zlib-ng' if (features.version('zlib') or '').endswith('zlib-ng') else 'zlib'
        environment = {**json.loads(saved or '{}'), 'AWS_S3_USE_OBJECT_ACL': 'False', 'AWS_S3_PUBLIC_BASE_URL': PUBLIC_BASE,
                       'PIL_PLACEHOLDER_ZLIB': zlib}
        os.environ['GO_FIXTURE_ENVIRONMENT'] = json.dumps(environment)
        try:
            with override_settings(CHANNEL_LAYERS=layers, STORAGES=storages, AWS_ACCESS_KEY_ID=access, AWS_SECRET_ACCESS_KEY=secret,
                                   AWS_STORAGE_BUCKET_NAME=BUCKET, AWS_S3_REGION_NAME='us-east-1', AWS_S3_ENDPOINT_URL=endpoint,
                                   AWS_LOCATION=LOCATION, AWS_S3_ADDRESSING_STYLE='path', AWS_S3_USE_OBJECT_ACL=False,
                                   AWS_S3_PUBLIC_BASE_URL=PUBLIC_BASE), \
                    throttle.upload_limit(contract.load_source()['public_upload_limit']):
                yield
            contract.require(listing() == {SENTINEL[0]}, 'storage.objects-restored')
        finally:
            if saved is None:
                os.environ.pop('GO_FIXTURE_ENVIRONMENT', None)
            else:
                os.environ['GO_FIXTURE_ENVIRONMENT'] = saved
            STORAGE.clear()


def listing():
    pages = STORAGE['client'].get_paginator('list_objects_v2').paginate(Bucket=BUCKET)
    return {item['Key'] for page in pages for item in page.get('Contents', [])}


def today():
    return datetime.now(timezone.utc).date()


def season():
    year = today().year
    return date(year, 1, 1), date(year, 12, 31)


def resolve_date(text):
    if not isinstance(text, str) or not text.startswith('$'):
        return date.fromisoformat(text) if isinstance(text, str) else text
    start, end = season()
    values = {'$today': today(), '$season_start': start, '$season_end': end,
              '$today_next_year': today().replace(year=today().year + 1) if (today().month, today().day) != (2, 29)
              else date(today().year + 1, 2, 28),
              '$season_start_next_year_eve': start.replace(year=start.year + 1) - timedelta(days=1),
              '$next_season_start': start.replace(year=start.year + 1), '$next_season_end': end.replace(year=end.year + 1)}
    return values[text]


def apply_settings(ids, settings):
    from auditlog.context import disable_auditlog
    from application.models import SportAssociation, User
    with disable_auditlog():
        if settings.get('association'):
            SportAssociation._base_manager.filter(pk=ids['own_association']).update(**settings['association'])
        if settings.get('owner'):
            User._base_manager.filter(pk=ids['owner']).update(**settings['owner'])


def seed_rows(source, created):
    from application.models import Associate, Payment, PaymentCategory, Subscription
    from application.models.balance_sheet_models import CustomAccounts
    from application.models.subscriptions_models import MedicalCertificate
    ids = source['ids']

    def insert(model, row):
        model._base_manager.bulk_create([row])
        created.append((model, row.pk))
        return row

    apply_settings(ids, source['settings'])
    category = default_payment_category.default_category(ids['own_association'])
    if category is None:
        category = insert(PaymentCategory, PaymentCategory(name=CATEGORY_NAME))
    STATE['category'] = str(category.pk)
    # A same-named category of the other association, keyed below every uuid4 key.
    default_payment_category.seed_other_association_category(ids['foreign_association'], created)
    insert(CustomAccounts, CustomAccounts(custom_account_id=source['account'], name='Banca fixture', initial_balance=0,
                                          account_type=CustomAccounts.BANK, account_code='IT00X', editable=False, enabled=True,
                                          sport_association_id=ids['own_association']))
    for row in source['associates'].values():
        insert(Associate, Associate(associate_id=row['id'], sport_association_id=row['association'], first_name=row['first'],
                                    last_name=row['last'], tax_code=row['tax_code'], born_date=date.fromisoformat(row['born']),
                                    user_id=ids[row['user']] if row['user'] else None, email=row['email'],
                                    is_minor=row.get('is_minor', False), deleted=row.get('deleted', False)))
    from application.models.user_models import AssociateTutorRelation
    STATE['relations'] = {}
    for label, row in source.get('relations', {}).items():
        relation = insert(AssociateTutorRelation, AssociateTutorRelation(associate_id=source['associates'][row['associate']]['id'],
                                                                        tutor_id=source['associates'][row['tutor']]['id'],
                                                                        is_primary=row['primary']))
        STATE['relations'][label] = relation.pk
    for row in source['certificates'].values():
        insert(MedicalCertificate, MedicalCertificate(medical_id=row['id'], user_id=ids[row['user']] if row['user'] else None,
                                                      expiration_date=date.fromisoformat(row['expiration']) if row.get('expiration') else None))
    for row in source['subscriptions'].values():
        association = row.get('association', ids['own_association'])
        owner = ids['owner'] if association == ids['own_association'] else ids['foreign_owner']
        # Optional authored columns: the account, the role, the JSON fields, the creation date and the group.
        extra = {name: row[name] for name in ('role', 'custom_data', 'additional_fields') if name in row}
        if 'group' in row:
            extra['group_id'] = ids[row['group']] if row['group'] else None
        if 'created' in row:
            extra['creation_date'] = datetime.fromisoformat(row['created'].replace('Z', '+00:00'))
        insert(Subscription, Subscription(
            subscription_id=row['id'], sport_association_id=association, user_id=ids[row['user']] if 'user' in row else owner,
            associate_id=source['associates'][row['associate']]['id'] if row.get('associate') else None,
            start_date=resolve_date(row['start']),
            end_date=resolve_date(row['end']), archived=row['archived'], subscription_number=row['number'], status_flag=4,
            medical_id=source['certificates'][row['medical']]['id'] if row.get('medical') else None, **extra))
    for row in source['payments'].values():
        # An optional authored creation date breaks the newest-first ties the way PostgreSQL does.
        extra = {}
        if 'created' in row:
            extra['creation_date'] = datetime.fromisoformat(row['created'].replace('Z', '+00:00'))
        insert(Payment, Payment(payment_id=row['id'], associate_id=source['associates'][row['associate']]['id'],
                                sport_association_id=ids['own_association'], user_id=ids['owner'], subject=Payment.SUBSCRIPTION,
                                amount=row['amount'], paid=row['paid'], description='Iscrizione', payment_category_id=STATE['category'],
                                payment_date=datetime.combine(resolve_date(row['date']), day_time(), tzinfo=timezone.utc), **extra))


def redis_db(raw, db):
    import redis
    options = raw.connection_pool.connection_kwargs
    return redis.Redis(host=options['host'], port=options['port'], db=db, password=options.get('password'),
                       decode_responses=False, socket_timeout=5, socket_connect_timeout=5)


def store_key(ids, user=None):
    return f"broadcast_{user or ids['owner']}"


def cache_key(ids, user=None):
    return f":1:user_broadcasts:{user or ids['owner']}".encode()


def group_name(ids, user=None):
    return f"notifications_user_{user or ids['owner']}"


class Mirror:
    """Collects the envelopes published on the realtime pub/sub channel."""

    def __init__(self, client):
        self.pubsub = client.pubsub(ignore_subscribe_messages=True)
        self.pubsub.subscribe(REALTIME)
        self.received, self.lock = [], threading.Lock()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.running = True
        self.thread.start()

    def run(self):
        while self.running:
            message = self.pubsub.get_message(timeout=0.2)
            if message and message['type'] == 'message':
                with self.lock:
                    self.received.append(message['data'])

    def drain(self):
        with self.lock:
            items, self.received = self.received, []
        return items

    def close(self):
        self.running = False
        self.thread.join(5)
        self.pubsub.close()


def channel_receive(layer, channel, timeout):
    from asgiref.sync import async_to_sync
    import asyncio

    async def receive():
        try:
            return await asyncio.wait_for(layer.receive(channel), timeout)
        except asyncio.TimeoutError:
            return None
    return async_to_sync(receive)()


def user_model():
    from application.models import User
    return User


def family_model():
    from application.models.user_models import Family
    return Family


# Tutor relations (integer keys) go with their associates.
_identity_context = harness.with_celery_broker(harness.fixture_context_for(contract, seed_rows, purge=tuple(
    (lambda label=label: models()[label]) for label in LABELS.values() if label != LABELS['relation']) + (user_model, family_model, lambda: models()[DOCUMENT])))



@contextmanager
def fixture_context(apps, private_work, raw, *, cleanup_receipt=None):
    from asgiref.sync import async_to_sync
    from channels.layers import get_channel_layer
    from notifications.services import NotificationService
    source = contract.load_source()
    ids = source['ids']
    store = redis_db(raw, 0)
    key = store_key(ids)
    original = (store.dump(key), store.pttl(key))
    athlete_key = store_key(ids, ids['athlete'])
    athlete_original = (store.dump(athlete_key), store.pttl(athlete_key))
    raw.delete(cache_key(ids))
    raw.delete(cache_key(ids, ids['athlete']))
    STATE['new_users'] = []
    mirror = None
    try:
        with _identity_context(apps, private_work, raw, cleanup_receipt=cleanup_receipt) as fixture:
            # The process-wide manager bootstraps its default broadcast once; do it before any endpoint.
            NotificationService.get_manager()
            store.delete(key)
            layer = get_channel_layer()
            # A plain (not process-specific) channel: received without the layer's per-loop queues.
            channel = 'subscription-create-probe'
            store.delete(athlete_key)
            async_to_sync(layer.group_add)(group_name(ids), channel)
            async_to_sync(layer.group_add)(group_name(ids, ids['athlete']), channel)
            mirror = Mirror(store)
            time.sleep(0.2)
            fixture.update(store=store, layer=layer, channel=channel, mirror=mirror)
            yield fixture
            async_to_sync(layer.group_discard)(group_name(ids), channel)
            async_to_sync(layer.group_discard)(group_name(ids, ids['athlete']), channel)
    finally:
        if mirror is not None:
            mirror.close()
        for name, saved in ((key, original), (athlete_key, athlete_original)):
            store.delete(name)
            if saved[0] is not None:
                store.restore(name, max(saved[1], 0), saved[0], replace=True)
        raw.delete(cache_key(ids))
        raw.delete(cache_key(ids, ids['athlete']))
        for user in STATE.get('new_users', []):
            store.delete(store_key(ids, user))
            raw.delete(cache_key(ids, user))
        store.close()
        # The workload's uploads go with it.
        for item in listing() - {SENTINEL[0]}:
            STORAGE['client'].delete_object(Bucket=BUCKET, Key=item)


def plain(value):
    if isinstance(value, dict) and set(value) == {'type', 'value'}:
        return value['value']
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def rows(state, label):
    return {str(plain(row[KEYS[label]])): plain(row) for row in state[label]}


def field_defaults(model):
    """The model's own field defaults (an unsaved instance), as snapshot values."""
    instance = model()
    values = {}
    for field in model._meta.concrete_fields:
        values[field.attname] = plain(shared._stable(getattr(instance, field.attname)))
    return values


def in_window(text, since, until):
    moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    return since - 1 <= moment.timestamp() <= until + 1


def uuid4_text(text):
    try:
        return uuid.UUID(text).version == 4 and str(uuid.UUID(text)) == text
    except (TypeError, ValueError):
        return False


def created_changes(instance, overrides):
    """auditlog's create diff of a stored row: every field against None (None kept only
    for foreign keys, DateTimeFields and JSON fields), DateTimeFields naive UTC,
    JSON with sort_keys; overrides are the in-memory renderings that differ."""
    from django.db.models import DateTimeField, JSONField
    changes = {}
    for field in instance._meta.concrete_fields:
        value = getattr(instance, field.attname)
        if value is None:
            if field.is_relation or isinstance(field, DateTimeField):
                changes[field.name] = ['None', 'None']
            elif isinstance(field, JSONField):
                changes[field.name] = ['None', 'null']
            continue
        if isinstance(field, DateTimeField):
            text = str(value.astimezone(timezone.utc).replace(tzinfo=None))
        elif isinstance(field, JSONField):
            text = json.dumps(value, sort_keys=True)
        else:
            text = str(value)
        changes[field.name] = ['None', text]
    if instance._meta.label == USER:
        # auditlog.register(User, exclude_fields=['last_login', 'password']); reverse accessors with a related_name.
        changes.pop('password', None)
        changes.pop('last_login', None)
        for name, manager in (('requester', 'application.SubscriptionTransfer.None'), ('recipient', 'application.SubscriptionTransfer.None'),
                              ('saved_reports', 'application.SavedReport.None'), ('social_auth', 'social_django.UserSocialAuth.None')):
            changes[name] = ['None', manager]
    if instance._meta.label == 'application.Associate':
        # auditlog renders the reverse tutor relation accessors of a new associate.
        changes['tutor_relations'] = ['None', 'application.AssociateTutorRelation.None']
        changes['tutored_relations'] = ['None', 'application.AssociateTutorRelation.None']
    for name, pair in overrides.items():
        if pair is None:
            # A field set after the create entry (the signature's later save).
            changes.pop(name, None)
        else:
            changes[name] = pair
    return changes


def resolve(value, binding):
    if isinstance(value, str) and value.startswith('$'):
        if value in binding:
            return binding[value]
        return resolve_date(value).isoformat()
    if isinstance(value, dict):
        if set(value) == {'uuid'}:
            return value
        return {k: resolve(v, binding) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, binding) for v in value]
    return value


def membership_type_default(offset=0):
    start, end = season()
    return f'Tesseramento {start.year + offset}/{end.year + offset}'


def check_rows(case, effect, before, after, ids, since, until, binding):
    """New and changed rows of the managed models; returns the new rows by label."""
    new, bound = {}, {}
    for label in LABELS.values():
        old, current = rows(before, label), rows(after, label)
        contract.require(set(old) <= set(current), 'state.deleted:' + label)
        new[label] = [current[k] for k in current if k not in old]
    associates_old, associates = rows(before, LABELS['associate']), rows(after, LABELS['associate'])
    defaults = {label: field_defaults(model) for label, model in models().items()}
    owner = ids['owner']
    check_new_user(effect, before, after, since, until, binding)
    member = resolve(effect.get('member', owner), binding)
    if member in ids:
        member = ids[member]
    binding['$member'] = member
    # A preregistration is created on the next season's first day.
    binding['$next_season_created'] = datetime.combine(resolve_date('$next_season_start'), day_time()).isoformat() + 'Z'
    for name in ('start', 'end'):
        binding[f'$next_season_{name}_text'] = resolve_date(f'$next_season_{name}').isoformat() + ' 00:00:00+00:00'

    def expect_new(label, columns, row):
        expected = {**defaults[label], **resolve(columns, binding)}
        key = KEYS[label]
        contract.require(uuid4_text(row[key]) or label == LABELS['relation'], 'state.key:' + label)
        expected[key] = row[key]
        if 'creation_date' in expected and 'creation_date' not in columns:
            contract.require(in_window(row['creation_date'], since, until), 'state.created:' + label)
            expected['creation_date'] = row['creation_date']
        if label == LABELS['subscription'] and columns.get('creation_date') == '$next_season_created':
            contract.require(in_window(row['preregistered_at'], since, until), 'state.preregistered_at')
            expected['preregistered_at'] = row['preregistered_at']
        contract.require(row == expected, 'state.row:' + label + json.dumps(
            {k: [expected.get(k), row.get(k)] for k in set(row) | set(expected) if expected.get(k) != row.get(k)}, default=str))

    # Associates: the authored new ones, matched by name; the rest unchanged except the authored updates.
    new_associates = {(row['first_name'], row['last_name']): row for row in new[LABELS['associate']]}
    expected_new = [label for label in ('associate', 'tutor') if effect.get(label) and effect[label]['match'] == 'new']
    contract.require(len(new_associates) == len(expected_new) == len(new[LABELS['associate']]), 'state.associate-count')
    changed = {}
    for label in ('associate', 'tutor'):
        spec = effect.get(label)
        if not spec:
            continue
        if spec['match'] == 'new':
            row = new_associates.get((spec['columns']['first_name'], spec['columns']['last_name']))
            contract.require(row is not None, 'state.associate-missing:' + label)
            bound['$' + label] = row['associate_id']
            binding['$' + label] = row['associate_id']
            expect_new(LABELS['associate'], spec['columns'], row)
        else:
            identifier = STATE['source']['associates'][spec['match']]['id']
            bound['$' + label] = identifier
            binding['$' + label] = identifier
            changed[identifier] = spec['columns']
    for identifier, row in associates_old.items():
        expected = {**row, **resolve(changed.get(identifier, {}), binding)}
        contract.require(associates[identifier] == expected, 'state.associate-changed')
    # Tutor relations: the seeded rows stay, except the one get_main_tutor made primary.
    primary = effect.get('relation_primary')
    for identifier, row in rows(before, LABELS['relation']).items():
        expected = {**row, 'is_primary': True} if primary and identifier == str(STATE['relations'][primary]) else row
        contract.require(rows(after, LABELS['relation']).get(identifier) == expected, 'state.relation-changed:' + str(identifier))
    if primary:
        binding['$relation'] = str(STATE['relations'][primary])
    # Tutor relation.
    relations = new[LABELS['relation']]
    contract.require(len(relations) == (1 if effect.get('relation') else 0), 'state.relation-count')
    if relations:
        row = relations[0]
        # relation='self': the tutor is the associate itself (the tutor's tax code matched its row).
        tutor = bound['$associate'] if effect.get('relation') == 'self' else bound['$tutor']
        contract.require(row == {'id': row['id'], 'associate_id': bound['$associate'], 'tutor_id': tutor, 'is_primary': True},
                         'state.relation')
        binding['$relation'] = str(row['id'])
    # Certificates.
    certificates_old, certificates = rows(before, LABELS['medical']), rows(after, LABELS['medical'])
    medical = effect.get('medical') or {}
    for identifier, row in certificates_old.items():
        updates = medical.get('columns', {}) if medical and STATE['source']['certificates'][medical['label']]['id'] == identifier else {}
        contract.require(certificates[identifier] == {**row, **resolve(updates, binding)}, 'state.certificate')
    check_placeholder(effect, before, after, new[LABELS['medical']], expect_new, owner, since, until, binding)
    # Payment.
    payment = effect.get('payment')
    payments_old, payments = rows(before, LABELS['payment']), rows(after, LABELS['payment'])
    contract.require(all(payments[k] == v for k, v in payments_old.items()), 'state.payment-changed')
    if payment and payment['match'] == 'new':
        contract.require(len(new[LABELS['payment']]) == 1, 'state.payment-count')
        row = new[LABELS['payment']][0]
        binding['$payment'] = row['payment_id']
        columns = {'subject': 1, 'description': 'Iscrizione', 'payment_category_id': STATE['category'], 'user_id': member,
                   'associate_id': bound['$associate'], 'sport_association_id': ids['own_association'],
                   'custom_accounts_id': STATE['source']['account'],
                   'payment_date': datetime.combine(today(), day_time()).isoformat() + 'Z', **payment['columns']}
        if columns['meta_payment_categories']:
            columns['meta_payment_categories'] = [{**item, 'payment_category_id': STATE['category']}
                                                  for item in columns['meta_payment_categories']]
        expect_new(LABELS['payment'], columns, row)
    else:
        contract.require(not new[LABELS['payment']], 'state.payment-created')
        binding['$payment'] = STATE['source']['payments'][payment['match']]['id'] if payment else None
    # Subscription and membership.
    contract.require(len(new[LABELS['subscription']]) == 1, 'state.subscription-count')
    contract.require(all(rows(after, LABELS['subscription'])[k] == v for k, v in rows(before, LABELS['subscription']).items()),
                     'state.subscription-changed')
    row = new[LABELS['subscription']][0]
    binding['$subscription'] = row['subscription_id']
    check_storage(effect, row['subscription_id'], since, until, binding)
    check_signature(effect, before, after, ids, binding)
    expect_new(LABELS['subscription'], {'sport_association_id': ids['own_association'], 'associate_id': bound['$associate'],
                                        'user_id': owner, 'payment_id': binding['$payment'], **effect['subscription']}, row)
    memberships = new[LABELS['membership']]
    contract.require(len(memberships) == (1 if effect.get('membership') else 0), 'state.membership-count')
    if memberships:
        row = memberships[0]
        binding['$membership'] = row['subscription_membership_id']
        columns = {'subscription_id': binding['$subscription'], 'sport_association_id': ids['own_association'],
                   'associate_id': bound['$associate'], 'payment_id': binding['$payment'], **effect['membership']}
        if columns.get('membership_type') == '$default_membership_type':
            columns['membership_type'] = membership_type_default()
        if columns.get('membership_type') == '$next_membership_type':
            columns['membership_type'] = membership_type_default(1)
        expect_new(LABELS['membership'], columns, row)
    # Notification broadcast rows.
    broadcasts, subscriptions = new[LABELS['broadcast']], new[LABELS['user_broadcast']]
    target = notification_user(effect, ids, binding)
    if effect['broadcast_created']:
        contract.require(len(broadcasts) == 1 and broadcasts[0]['broadcast_name'] == store_key(ids, target)
                         and uuid4_text(broadcasts[0]['broadcast_id']), 'state.broadcast')
        contract.require(len(subscriptions) == 1 and subscriptions[0]['user_id'] == target
                         and subscriptions[0]['broadcast_id'] == broadcasts[0]['broadcast_id']
                         and uuid4_text(subscriptions[0]['user_broadcast_id']), 'state.user-broadcast')
        binding['$notificationsbroadcast'] = broadcasts[0]['broadcast_id']
        binding['$usernotificationsbroadcast'] = subscriptions[0]['user_broadcast_id']
    else:
        contract.require(not broadcasts and not subscriptions, 'state.broadcast-created')
    return binding


def notification_user(effect, ids, binding):
    label = (effect.get('notification') or {}).get('user', 'owner')
    return binding[label] if label.startswith('$') else ids[label]


def check_new_user(effect, before, after, since, until, binding):
    """No user changes, except the new member's account (its fields; the password is checked with the welcome e-mail)."""
    import re
    from application.models import User
    old, current = rows(before, USER), rows(after, USER)
    contract.require(set(old) <= set(current) and all(current[k] == v for k, v in old.items()), 'state.users-changed')
    new = [k for k in current if k not in old]
    spec = effect.get('new_user')
    contract.require(len(new) == (1 if spec else 0), 'state.user-count')
    if not spec:
        return
    key = new[0]
    STATE['new_users'].append(key)
    user = User._base_manager.get(pk=key)
    binding.update({'$new_user': key, '$username': user.username})
    contract.require(uuid4_text(key) and re.fullmatch(re.escape(spec['prefix']) + r'[A-Z0-9]{8}', user.username) is not None
                     and user.email == spec['email'] and user.first_name == spec['first_name'] and user.last_name == spec['last_name']
                     and user.phone == spec['phone'] and user.role == spec.get('role', User.ATHLETE), 'state.user-fields')
    contract.require(user.is_active is True and user.is_staff is False and user.is_superuser is False and user.last_login is None
                     and since - 1 <= user.date_joined.timestamp() <= until + 1, 'state.user-flags')
    for field in User._meta.concrete_fields:
        if field.attname in {'user_id', 'password', 'date_joined', 'is_active', 'is_staff', 'is_superuser', 'last_login', 'username', 'email',
                             'first_name', 'last_name', 'role', 'phone'}:
            continue
        contract.require(getattr(user, field.attname) == field.get_default(), 'state.user-default:' + field.attname)


def check_signature(effect, before, after, ids, binding):
    old, current = rows(before, LABELS['signature']), rows(after, LABELS['signature'])
    added = [v for k, v in current.items() if k not in old]
    spec = effect.get('signature')
    contract.require(len(added) == (1 if spec else 0), 'state.signature-count')
    if spec:
        row = added[0]
        user = binding[spec['user']] if spec['user'].startswith('$') else ids[spec['user']]
        contract.require(uuid4_text(row['signature_id']) and row == {'signature_id': row['signature_id'], 'user_id': user,
                                                                       'signature': spec['data']}, 'state.signature-row')
        binding['$signature'] = row['signature_id']


def placeholder_png(text):
    """image.save(BytesIO(), format='PNG') of generate_image_with_text(text), as the view stores it."""
    from io import BytesIO
    from application.utils.api_utils import generate_image_with_text
    buffer = BytesIO()
    generate_image_with_text(text).save(buffer, format='PNG')
    return buffer.getvalue()


def check_placeholder(effect, before, after, certificates, expect_new, owner, since, until, binding):
    """The placeholder certificate of a typed date: one Document, its stored PNG and one MedicalCertificate; else none."""
    old, current = rows(before, DOCUMENT), rows(after, DOCUMENT)
    contract.require(all(current.get(k) == v for k, v in old.items()), 'state.document-changed')
    documents = [v for k, v in current.items() if k not in old]
    spec = effect.get('placeholder')
    if not spec:
        contract.require(not documents and not certificates, 'state.certificate-created')
        return
    contract.require(len(documents) == 1 and len(certificates) == 1, f'state.placeholder-count:{len(documents)}:{len(certificates)}')
    document = documents[0]
    contract.require(uuid4_text(document['document_id']) and uuid4_text(document['token']) and document['token'] != document['document_id']
                     and in_window(document['creation_date'], since, until), 'state.placeholder-document-identity')
    contract.require(document == {'document_id': document['document_id'], 'token': document['token'],
                                  'creation_date': document['creation_date'], 'filepath': None, 'filename': spec['filename'],
                                  'file_size_bytes': None}, 'state.placeholder-document' + json.dumps(document, default=str))
    binding['$placeholder_document'] = document['document_id']
    binding['$placeholder_medical'] = certificates[0]['medical_id']
    expect_new(LABELS['medical'], {'expiration_date': spec['expiration'], 'user_id': owner, 'document_id': document['document_id']},
               certificates[0])
    from docmanager.models import Document
    created = Document._base_manager.get(pk=document['document_id']).creation_date
    key = f"{LOCATION}/{created.timestamp()}/{document['document_id']}/{spec['filename']}"
    added = listing() - set(STATE['objects'])
    contract.require(key in added, 'storage.placeholder-key' + json.dumps(sorted(added)))
    stored = STORAGE['client'].get_object(Bucket=BUCKET, Key=key)
    body = stored['Body'].read()
    contract.require(body[:8] == b'\x89PNG\r\n\x1a\n' and body == placeholder_png(spec['text']), f'storage.placeholder-bytes:{len(body)}')
    contract.require(stored['ContentType'] == 'image/png' and stored.get('ContentEncoding') is None, 'storage.placeholder-metadata')
    STATE['objects'] = set(STATE['objects']) | {key}


def check_storage(effect, subscription, since, until, binding):
    """The bucket: the case's upload at <AWS_LOCATION>/subscriptions/<id>/signature_<repr(timestamp)>.png, nothing else."""
    import base64
    import re
    objects = listing()
    expected = set(STATE['objects'])
    if effect and effect.get('stored'):
        added = objects - expected
        contract.require(len(added) == 1, 'storage.new-count')
        key = added.pop()
        match = re.fullmatch(re.escape(f'{LOCATION}/subscriptions/{subscription}/signature_') + r'(\d+\.\d+)\.png', key)
        contract.require(match is not None and repr(float(match.group(1))) == match.group(1)
                         and since - 1 <= float(match.group(1)) <= until + 1, 'storage.key')
        stored = STORAGE['client'].get_object(Bucket=BUCKET, Key=key)
        contract.require(stored['Body'].read() == base64.b64decode(effect['stored']), 'storage.bytes')
        contract.require(stored['ContentType'] == 'image/png' and stored.get('ContentEncoding') is None, 'storage.metadata')
        binding.update({'$signature_key': key[len(LOCATION) + 1:], '$signature_url': PUBLIC_BASE + '/' + key})
        expected.add(key)
    contract.require(objects == expected, 'storage.objects')
    STATE['objects'] = expected


def check_audit(case, effect, before, after, fixture, ids, context, binding):
    added, indexes = harness.audit_delta(contract, before, after)
    added = sorted(added, key=lambda event: int(event['id']))
    authored = effect['audit']
    contract.require(len(added) == len(authored), f'audit.count:{len(added)}')
    types = {(ct['app_label'], ct['model']): ct['id'] for ct in before['contenttypes.ContentType']}
    users = keyed(before['application.User'], 'user_id')
    # The public form has no actor.
    actor = None if effect['actor'] == 'anonymous' else ids[effect['actor']]
    session = case['headers'].get('X-Impersonation-Id', '')
    additional = None
    if session.startswith('$session:'):
        label = session[9:]
        additional = {'impersonation_session': fixture['sessions'][label], 'actor_id': actor, 'target_user_id': case['headers']['User-Id'],
                      'association_id': None if label.startswith('admin_') else ids['own_association']}
    classes = {'associate': 'application.Associate', 'associatetutorrelation': 'application.AssociateTutorRelation',
               'payment': 'application.Payment', 'subscription': 'application.Subscription',
               'subscriptionmembership': 'application.SubscriptionMembership', 'medicalcertificate': 'application.MedicalCertificate',
               'notificationsbroadcast': 'notifications.NotificationsBroadcast',
               'usernotificationsbroadcast': 'notifications.UserNotificationsBroadcast', 'signature': 'application.Signature',
               'user': USER, 'document': DOCUMENT}
    for position, (event, spec) in enumerate(zip(added, authored)):
        where = f':{position}:{spec["model"]}'
        app = spec.get('app', 'application')
        ref = spec['ref']
        if ref in STATE['source']['certificates']:
            pk = STATE['source']['certificates'][ref]['id']
        elif '$' + ref in binding:
            pk = binding['$' + ref]
        else:
            # A row this request created and deleted (the abandoned placeholder
            # Document): only its audit entries carry its id.
            contract.require(spec['model'] == 'document', 'audit.unbound-ref' + where)
            pk = event['object_pk']
            binding['$' + ref] = pk
            contract.require(pk not in rows(after, DOCUMENT), 'audit.unbound-live-row' + where)
        model = user_model() if spec['model'] == 'user' else models()[classes[spec['model']]]
        instance = model._base_manager.filter(pk=pk).first()
        if spec['model'] == 'user' and spec['action'] == 0:
            # create_user saved the token_hex(10) username first.
            token = (event['changes'].get('username') or [None, ''])[1]
            contract.require(re.fullmatch(r'[0-9a-f]{20}', token) is not None, 'audit.token-username')
            binding['$token_username'] = token
        # A Document created and deleted in this request has no row left; its
        # representation is the model's str() either way.
        representation = str(instance) if instance is not None else f'Document object ({pk})'
        # auditlog writes the instance's in-memory key: a create whose associate_id was sent in another
        # spelling keeps that text as object_pk (and in the model's default str()) while the row holds the
        # canonical uuid, which is what the entry's fields are read from.
        expected_pk = str(spec['object_pk']) if 'object_pk' in spec else str(pk)
        if 'object_repr' in spec:
            representation = spec['object_repr']
        contract.require(event['content_type_id'] == types[(app, spec['model'])] and event['action'] == spec['action']
                         and event['object_pk'] == expected_pk and event['object_repr'] == representation, 'audit.identity' + where + json.dumps(
                             [event['content_type_id'], types[(app, spec['model'])], event['action'], event['object_pk'], expected_pk,
                              event['object_repr'], representation]))
        if instance is None:
            # The two entries of a row that is gone record the stored values, so
            # each is the other's inverse; the filename is the authored one.
            paired = [item for item in added if item['object_pk'] == str(pk) and item['action'] != spec['action']]
            contract.require(len(paired) == 1, 'audit.deleted-document-pair' + where)
            expected = {name: [pair[1], pair[0]] for name, pair in paired[0]['changes'].items()}
            contract.require(set(expected) == {'document_id', 'token', 'filename', 'creation_date', 'customer_invoice_pdf'},
                             'audit.deleted-document-columns' + where)
            created_entry = spec['action'] == 0
            contract.require(expected['document_id'] == (['None', str(pk)] if created_entry else [str(pk), 'None'])
                             and expected['filename'] == (['None', spec['filename']] if created_entry
                                                          else [spec['filename'], 'None'])
                             and expected['customer_invoice_pdf'] == (
                                 ['None', 'application.CustomerInvoice.None'] if created_entry
                                 else ['application.CustomerInvoice.None', 'None']),
                             'audit.deleted-document-values' + where + json.dumps(expected))
            token = expected['token'][1] if created_entry else expected['token'][0]
            contract.require(re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}', token) is not None,
                             'audit.deleted-document-token' + where)
        elif spec['action'] == 0:
            overrides = resolve(spec['changes'], binding)
            if spec['model'] == 'user':
                overrides = {**overrides, 'username': ['None', binding['$token_username']]}
            expected = created_changes(instance, overrides)
        elif spec.get('created_diff'):
            # A save whose old row the group-aware manager did not find: auditlog
            # renders every stored field against None, like a create.
            expected = created_changes(instance, resolve(spec['changes'], binding))
        else:
            expected = resolve(spec['changes'], binding)
        contract.require(event['changes'] == expected, 'audit.changes' + where + json.dumps(
            {k: [expected.get(k), event['changes'].get(k)] for k in set(expected) | set(event['changes'])
             if expected.get(k) != event['changes'].get(k)}))
        contract.require(event['actor_id'] == actor and event['actor_email'] == (users[actor]['email'] if actor else None), 'audit.actor' + where + json.dumps([event['actor_id'], event['actor_email'], actor]))
        contract.require(event['cid'] == case['name'] and event['additional_data'] == additional and event['changes_text'] == '',
                         'audit.context' + where)
        contract.require(context['remote'].setdefault('addr', event['remote_addr']) == event['remote_addr'], 'audit.remote' + where)
        index = indexes.get(str(event['id']))
        if spec['index'] is None:
            contract.require(index is None, 'index.absent' + where)
        else:
            contract.require(index is not None and index['sport_association_id'] == spec['index'][0]
                             and index['resolution_path'] == spec['index'][1], 'index.fields' + where)


def check_notification(effect, fixture, ids, since, until, prepared, binding=None):
    store, layer = fixture['store'], fixture['layer']
    target = notification_user(effect, ids, binding or {}) if effect else ids['owner']
    before = prepared['targets'].get(target, {'store': None, 'cache': None})
    prepared = {**prepared, 'store': before['store'], 'cache': before['cache']}
    raw_value = store.get(store_key(ids, target))
    received = []
    while True:
        message = channel_receive(layer, fixture['channel'], 3 if effect and not received else 0.3)
        if message is None:
            break
        received.append(message)
    time.sleep(0.3)
    envelopes = fixture['mirror'].drain()
    if effect is None:
        contract.require(raw_value == prepared['store'], 'notification.store-unchanged')
        contract.require(not received and not envelopes, 'notification.no-push')
        contract.require(fixture['raw'].get(cache_key(ids)) == prepared['cache'], 'notification.cache-unchanged')
        return
    probed = target in (ids['owner'], ids['athlete'])
    previous = [] if effect['broadcast_created'] or prepared['store'] is None else json.loads(prepared['store'])['messages']
    stored = json.loads(raw_value)
    contract.require(isinstance(stored, dict) and list(stored) == ['messages'] and isinstance(stored['messages'], list)
                     and len(stored['messages']) == len(previous) + 1, 'notification.store-shape')
    item = stored['messages'][-1]
    identifier = item.get('id')
    contract.require(isinstance(identifier, str) and uuid.UUID(identifier).version == 1 and str(uuid.UUID(identifier)) == identifier,
                     'notification.id')
    expires = item.get('expires')
    contract.require(type(expires) is int and int(since) - 1 + TTL <= expires <= int(until) + 1 + TTL, 'notification.expires')
    notification = effect['notification']
    expected_item = {'id': identifier, 'type': 'subscription', 'msg': notification['msg'], 'association_id': notification['association'],
                     'users': [], 'expires': expires}
    contract.require(raw_value == json.dumps({'messages': previous + [expected_item]}).encode(), 'notification.store-bytes')
    cached = fixture['raw'].get(cache_key(ids, target))
    contract.require(cached is not None and pickle.loads(cached) == [store_key(ids, target), 'all_notifications']
                     and 0 < fixture['raw'].ttl(cache_key(ids, target)) <= 300, 'notification.cache')
    if prepared['cache'] is not None:
        contract.require(cached == prepared['cache'], 'notification.cache-kept')
    issued = expires - TTL
    pushed = {'id': identifier, 'type': 'subscription', 'read': False, 'msg': notification['msg'],
              'association_id': notification['association'], 'issued': issued, 'date': time.ctime(issued)}
    # A new account has no consumer in its group: only the mirrored envelope.
    contract.require(len(received) == (1 if probed else 0), f'notification.push-count:{len(received)}')
    if probed:
        message = received[0]
        contract.require(message == {'type': 'notification_push', 'notification': pushed, '__asgi_channel__': message.get('__asgi_channel__')}
                         or message == {'type': 'notification_push', 'notification': pushed}, 'notification.push')
    contract.require(len(envelopes) == 1, f'notification.mirror-count:{len(envelopes)}')
    contract.require(envelopes[0] == json.dumps({'version': 1, 'group': group_name(ids, target),
                                                 'message': {'type': 'notification_push', 'notification': pushed}}).encode(),
                     'notification.mirror')


def assert_family_effect(case, before, after, source, context):
    """A family wizard case: one Family and several subscriptions, checked with the renewal runner's row, audit
    and notification checks (rows by label, bound in order); the response's payments are PaymentSerializer of the
    stored rows (None: the answer is not the success body)."""
    from TESTS.adapters.django import subscription_renew_http as renew
    fixture, ids = context['fixture'], source['ids']
    prepared = context['prepared']
    since, until = prepared['started'], time.time()
    effect = case['effect']
    renew.STATE.update(source={'tags': {}, 'drafts': {}, 'statuses': {}, **source}, category=STATE['category'])
    harness.require_unmanaged_unchanged(contract, before, after, tuple(dict.fromkeys((*MANAGED, *renew.MANAGED))))
    contract.require(all(before[k] == after[k] for k in (USER, LABELS['signature'], LABELS['relation'])), 'state.family-other-rows')
    contract.require(listing() == STATE['objects'], 'storage.no-effect')
    token = fixture['tokens'].get(case['actor'])
    binding = {'$authorization': f'Bearer {token}' if token else None, '$category': STATE['category'], '$owner': ids['owner']}
    try:
        renew.check_rows(effect, before, after, ids, since, until, binding)
        check_family_response(effect, binding)
        celery = [{**task, 'args': renew.resolve(task['args'], binding),
                   'kwargs': [[k, {'uuid': renew.resolve(v['uuid'], binding)} if isinstance(v, dict) else renew.resolve(v, binding)]
                              for k, v in task['kwargs']]} for task in effect['celery']]
        harness.celery_published(contract, fixture, celery, since=since, until=until)
        renew.check_audit(case, effect, before, after, fixture, ids, {**context, 'deletes': {}}, binding)
    finally:
        renew.check_notifications(effect, fixture, ids, since, until, prepared)


def check_family_response(effect, binding):
    from rest_framework.renderers import JSONRenderer
    from application.models import Payment
    from application.serializers.payment_serializers import PaymentSerializer
    if effect['payments'] is None:
        return
    body = contract.LAST.get('body')
    contract.require(isinstance(body, dict) and set(body) == {'status', 'subs', 'payments'} and isinstance(body['payments'], list),
                     'response.family-shape')
    contract.require(len(body['payments']) == len(effect['payments']), f"response.family-payments:{len(body['payments'])}")
    for position, (item, ref) in enumerate(zip(body['payments'], effect['payments'])):
        key = binding[ref] if ref.startswith('$') else STATE['source']['payments'][ref]['id']
        expected = json.loads(JSONRenderer().render(PaymentSerializer(Payment._base_manager.get(pk=key)).data))
        contract.require(isinstance(item, dict) and item == expected, f'response.family-payment:{position}' + json.dumps(
            {k: [expected.get(k), item.get(k)] for k in set(expected) | set(item if isinstance(item, dict) else {})
             if not isinstance(item, dict) or expected.get(k) != item.get(k)}, default=str)[:1500])


def assert_effect(case, before, after, source, context):
    if case['effect'] is not None and 'new' in case['effect']:
        return assert_family_effect(case, before, after, source, context)
    harness.require_unmanaged_unchanged(contract, before, after, MANAGED)
    fixture, ids = context['fixture'], source['ids']
    prepared = context['prepared']
    since, until = prepared['started'], time.time()
    effect = case['effect']
    token = fixture['tokens'].get(case['actor'])
    binding = {'$authorization': f'Bearer {token}' if token else None, '$category': STATE['category']}
    try:
        if effect is None:
            harness.celery_published(contract, fixture, [], since=since, until=until)
            contract.require(all(before[k] == after[k] for k in MANAGED), 'state.no-effect')
            contract.require(listing() == STATE['objects'], 'storage.no-effect')
        else:
            check_rows(case, effect, before, after, ids, since, until, binding)
            body = contract.LAST.get('body')
            contract.require(isinstance(body, dict) and body.get('payment_id') == binding['$payment'], 'response.payment-bound')
            binding['$subscription_uuid'] = {'uuid': binding['$subscription']}
            harness.celery_published(contract, fixture, celery_specs(effect, fixture, binding), since=since, until=until)
            check_audit(case, effect, before, after, fixture, ids, context, binding)
    finally:
        check_notification(effect, fixture, ids, since, until, prepared, binding)


def celery_specs(effect, fixture, binding):
    """The authored tasks with the settings' values; '$welcome' is the welcome e-mail rendered for the new account with the
    password the queued message carries (checked against the stored hash)."""
    import base64
    import re
    from django.conf import settings
    from django.contrib.auth.hashers import check_password
    from django.template.loader import render_to_string
    from django.utils import translation
    from kombu.utils.json import loads
    from application.models import SportAssociation, User
    association = SportAssociation._base_manager.get(pk=STATE['source']['ids']['own_association'])
    texts = {'$denomination': str(association.denomination), '$app_url': settings.APP_URL, '$whitelabel_name': settings.WHITELABEL_NAME}

    def fill(value):
        if value == '$is_whitelabel':
            return settings.IS_WHITELABEL
        if isinstance(value, str):
            for name, text in texts.items():
                value = value.replace(name, text)
            return value
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()} if set(value) != {'uuid'} else value
        if isinstance(value, list):
            return [fill(v) for v in value]
        return value
    specs = []
    placeholders = {name: name for name in ('$welcome', '$app_url', '$whitelabel_name', '$is_whitelabel', '$denomination')}
    for spec in resolve(effect['celery'], {**binding, **placeholders}):
        if spec != '$welcome':
            specs.append(fill(spec))
            continue
        queued = (fixture['celery_broker'].lrange(harness.CELERY_QUEUE, -1, -1)
                  or fixture['celery_broker'].lrange(harness.GO_QUEUE, -1, -1))
        contract.require(len(queued) == 1, 'celery.welcome-queued')
        message = loads(base64.b64decode(json.loads(queued[0])['body']))[1].get('message') or ''
        match = re.search(r'password: <b>([A-Za-z0-9]{8})</b>', message)
        user = User._base_manager.get(pk=binding['$new_user'])
        contract.require(match is not None and check_password(match.group(1), user.password), 'state.user-password')
        data = {'first_name': user.first_name, 'last_name': user.last_name, 'username': user.username, 'email': user.email,
                'password': match.group(1), 'sport_association': association, 'app_host': settings.APP_URL,
                'settings': {'WHITELABEL_NAME': settings.WHITELABEL_NAME, 'IS_WHITELABEL': settings.IS_WHITELABEL}}
        with translation.override('en'):
            rendered = render_to_string('email/account/email_welcome_password_message.html', data)
        specs.append({'task': 'core.tasks.send_mail_async', 'args': [], 'kwargs': [
            ['subject', f'{settings.WHITELABEL_NAME} | Benvenuto'], ['message', rendered], ['from_email', settings.DEFAULT_FROM_EMAIL],
            ['recipient_list', [user.email]], ['html_message', rendered], ['fail_silently', False]]})
    return specs


def run_workload(label, backend, base_url, fixture, apps, raw, observer):
    """run_workload_for with the case's settings applied before its state snapshot."""
    from TESTS.adapters.django.historical_read_cache import snapshot_historical_read_cache
    source = contract.load_source()
    STATE['source'] = source
    ids = source['ids']
    fixture['raw'] = raw
    STATE['objects'] = listing()
    results, context = [], {'remote': {}, 'fixture': fixture}
    ident = throttle.client_ident(base_url, contract.require)
    for case in source['cases']:
        if case.get('setup'):
            apply_settings(ids, case['setup'])
        throttle.prepare(case, ident, contract.require)
        before = scopes.snapshot_state(apps)
        context['prepared'] = {'started': time.time(), 'store': fixture['store'].get(store_key(ids)), 'cache': raw.get(cache_key(ids)),
                               'targets': {user: {'store': fixture['store'].get(store_key(ids, user)), 'cache': raw.get(cache_key(ids, user))}
                                           for user in (ids['owner'], ids['athlete'])}}
        cursor = observer.cursor()
        token = None if case['actor'] == 'anonymous' else fixture['tokens'][case['actor']]
        try:
            status = contract.assert_case(case, base_url, token=token, sessions=fixture['sessions'])
            throttle.finish(case, status, ident, contract.require)
            after = scopes.snapshot_state(apps)
            shared.assert_attribution(backend, case['method'], case['path'].split('?')[0], status, observer.delta(cursor), case['name'])
            assert_effect(case, before, after, source, context)
        except BaseException as error:
            error.case = f'{label}:{case["name"]}'
            raise
        results.append({'case': case['name'], 'status': status})
    # The notifications' user_broadcasts entries were checked after every case; the rest of the cache must be untouched.
    raw.delete(cache_key(ids))
    raw.delete(cache_key(ids, ids['athlete']))
    for user in STATE.get('new_users', []):
        raw.delete(cache_key(ids, user))

    shared.assert_cache_unchanged(fixture['baseline_cache'], snapshot_historical_read_cache(raw), fixture['contrasts'])
    return {'label': label, 'backend': backend, 'success': True, 'cases': results, 'authored_cases': len(source['cases'])}
