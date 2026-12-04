"""Authenticated, owner-only instance administration, separate from public bootstrap."""
from uuid import uuid4

from auditlog.models import LogEntry
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .backups import actor_of, password_confirmation
from .models import InstanceConfiguration
from .permissions import IsInstanceOwner, is_instance_owner, is_instance_administrator
from .remote_backups import SLOW, relay
from .serializers import InstanceAdminSerializer, InstanceConfigSerializer
from .views import InstanceLogoUploadView
from .release_catalog import ReleaseError, fetch_releases, fetch_release, release_summary, version_tuple
from .updater_client import call_runner, deployment_mode, runner_response, UpdaterUnavailable, UpdaterRejected

CATALOG_KEY = 'instance:stable-releases:v1'


class InstanceAccessView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        actor = getattr(request, 'authenticated_user', getattr(request, 'original_user', request.user))
        config = InstanceConfiguration.get_config()
        association = config.primary_association if config and config.primary_association_id else None
        allowed = is_instance_administrator(actor, config)
        return Response({
            'is_owner': is_instance_owner(actor, config),
            'is_administrator': allowed,
            'data_association': {'id': str(association.pk), 'name': association.denomination} if allowed and association else None,
        })


class OwnerLogoView(InstanceLogoUploadView):
    permission_classes = [IsInstanceOwner]


class InstanceAdminView(APIView):
    permission_classes = [IsInstanceOwner]

    def get(self, request):
        config = InstanceConfiguration.get_config()
        return Response({
            'config': InstanceConfigSerializer(config).data,
            'running_version': settings.RUNNING_VERSION,
            'configured_version': getattr(settings, 'ASSOZETA_CONFIGURED_VERSION', ''),
            'mode': deployment_mode(),
            'go_tasks_enabled': config.go_tasks_enabled,
            'audit_log_retention_months': config.audit_log_retention_months,
        })

    EDITABLE = {'oem', 'uiApiVersion'}

    def put(self, request):
        keys = set(request.data)
        if keys & {'goTasksEnabled', 'password'}:
            return self.put_go_tasks(request, keys)
        if keys == {'audit_log_retention_months'}:
            return self.put_audit_retention(request)
        if not keys or not keys <= self.EDITABLE:
            raise serializers.ValidationError('Only instance branding can be edited here.')
        config = InstanceConfiguration.get_config()
        previous = config.ui_api_version
        serializer = InstanceAdminSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        if config.ui_api_version != previous:
            actor = getattr(request, 'authenticated_user', getattr(request, 'original_user', request.user))
            LogEntry.objects.log_create(
                config, action=LogEntry.Action.UPDATE, actor=actor,
                changes={'ui_api_version': [previous, config.ui_api_version]},
                additional_data={'actor_id': str(actor.pk)}, force_log=True)
        return Response({'config': InstanceConfigSerializer(config).data})

    @transaction.atomic
    def put_audit_retention(self, request):
        months = request.data.get('audit_log_retention_months') if isinstance(request.data, dict) else None
        if type(months) is not int or months not in InstanceConfiguration.AUDIT_RETENTION_MONTHS:
            raise serializers.ValidationError({
                'audit_log_retention_months': ['Scegli un periodo di conservazione di 3, 6, 12, 18 o 24 mesi.'],
            })
        config = InstanceConfiguration.objects.select_for_update().get()
        previous = config.audit_log_retention_months
        if previous != months:
            config.audit_log_retention_months = months
            config.save(update_fields=['audit_log_retention_months', 'updated_at'])
            actor = actor_of(request)
            LogEntry.objects.log_create(
                config, action=LogEntry.Action.UPDATE, actor=actor,
                changes={'audit_log_retention_months': [previous, months]},
                additional_data={'actor_id': str(actor.pk)}, force_log=True)
        return Response({'config': InstanceConfigSerializer(config).data, 'audit_log_retention_months': months})

    def put_go_tasks(self, request, keys):
        """The owner switch for the Go background tasks: password, then the runner.

        The runner owns the fixed task list, so only the switch and the
        password travel; task names are never accepted or forwarded.
        """
        if keys != {'goTasksEnabled', 'password'}:
            raise serializers.ValidationError('Per le attività in background su Go invia soltanto goTasksEnabled e password.')
        wanted = request.data.get('goTasksEnabled')
        if type(wanted) is not bool:
            return Response({'error': 'Richiesta non valida.'}, status=400)
        refusal = password_confirmation(request)
        if refusal:
            return refusal
        actor = actor_of(request)
        response = relay('POST', '/go-tasks', {
            'request_id': str(uuid4()), 'actor_id': str(actor.pk), 'enabled': wanted,
        }, success=202, timeout=SLOW)
        if response.status_code == 202:
            config = InstanceConfiguration.get_config()
            previous = config.go_tasks_enabled
            InstanceConfiguration.objects.filter(pk=config.pk).update(go_tasks_enabled=wanted, updated_at=timezone.now())
            if previous != wanted:
                LogEntry.objects.log_create(
                    config, action=LogEntry.Action.UPDATE, actor=actor,
                    changes={'go_tasks_enabled': [str(previous), str(wanted)]},
                    additional_data={'actor_id': str(actor.pk)}, force_log=True)
        return response


class InstanceReleasesView(APIView):
    permission_classes = [IsInstanceOwner]

    def get(self, request):
        try:
            page = int(request.query_params.get('page', '1'))
            if page < 1:
                raise ValueError
        except ValueError:
            raise serializers.ValidationError('Invalid release history page.')
        releases = cache.get(CATALOG_KEY)
        refresh = request.query_params.get('refresh') == '1'
        try:
            # Bound manual refreshes without withholding pagination or cached notes.
            if releases is None or (refresh and cache.add(f'{CATALOG_KEY}:refresh', True, timeout=30)):
                releases = fetch_releases()
                cache.set(CATALOG_KEY, releases, timeout=600)
        except ReleaseError as exc:
            return Response({'error': str(exc)}, status=503)
        return Response(release_summary(releases, settings.RUNNING_VERSION, page))


class UpdateRequestSerializer(serializers.Serializer):
    release_id = serializers.IntegerField(min_value=1)
    tag = serializers.CharField(max_length=64)
    request_id = serializers.UUIDField()


class RestartRequestSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()


class StorageSwitchRequestSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    target = serializers.ChoiceField(choices=('garage', 'minio'))


class InstanceRestartsView(APIView):
    permission_classes = [IsInstanceOwner]

    def post(self, request):
        if set(request.data) != {'request_id'}:
            raise serializers.ValidationError('È richiesto soltanto l’identificativo della richiesta.')
        serializer = RestartRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if deployment_mode() != 'production':
            return Response({'error': 'Il riavvio dei container è disabilitato in sviluppo.'}, status=409)
        try:
            result = call_runner('POST', '/restarts', {
                'request_id': str(serializer.validated_data['request_id']),
                'actor_id': str(getattr(request, 'original_user', request.user).pk),
            })
            return Response(result, status=status.HTTP_202_ACCEPTED)
        except UpdaterUnavailable as exc:
            return Response({'error': str(exc)}, status=503)
        except UpdaterRejected as exc:
            return Response({'error': str(exc)}, status=exc.status)


class InstanceStorageSwitchesView(APIView):
    permission_classes = [IsInstanceOwner]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'no-store'
        return response

    def post(self, request):
        data = request.data
        invalid = Response({'error': 'Richiesta non valida.'}, status=400)
        if not isinstance(data, dict) or set(data) != {'request_id', 'target', 'password'}:
            return invalid
        serializer = StorageSwitchRequestSerializer(data=data)
        if not serializer.is_valid():
            return invalid
        refusal = password_confirmation(request)
        if refusal:
            return refusal
        actor = actor_of(request)
        try:
            code, payload = runner_response('POST', '/storage-switches', {
                'request_id': str(serializer.validated_data['request_id']),
                'actor_id': str(actor.pk),
                'target': serializer.validated_data['target'],
            }, timeout=SLOW)
            return Response(payload, status=code)
        except UpdaterUnavailable as exc:
            return Response({'error': str(exc)}, status=503)


class InstanceUpdatesView(APIView):
    permission_classes = [IsInstanceOwner]

    def get(self, request):
        try:
            result = call_runner('GET', '/status')
            if result.get('protocol') != 1:
                result = {'available': False, 'reason': 'Il servizio di aggiornamento richiede una versione compatibile.', 'active': None, 'history': []}
            return Response(result)
        except UpdaterUnavailable as exc:
            return Response({'available': False, 'reason': str(exc), 'active': None, 'history': []})
        except UpdaterRejected as exc:
            return Response({'error': str(exc)}, status=exc.status)

    def post(self, request):
        serializer = UpdateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if deployment_mode() != 'production':
            return Response({'error': 'Gli aggiornamenti reali sono disabilitati in sviluppo.'}, status=409)
        try:
            actor_id = str(getattr(request, 'original_user', request.user).pk)
            # A response may be lost immediately before the API is replaced.
            # Resolve retries before checking the now-changed installed version
            # or upstream release availability.
            runner_status = call_runner('GET', '/status')
            if runner_status.get('protocol') != 1:
                raise UpdaterUnavailable('Il servizio di aggiornamento richiede una versione compatibile.')
            records = ([runner_status['active']] if runner_status.get('active') else []) + runner_status.get('history', [])
            for operation in records:
                if operation.get('request_id') == str(data['request_id']):
                    if (operation.get('actor_id') != actor_id or operation.get('release_id') != data['release_id'] or
                            operation.get('tag') != data['tag']):
                        raise UpdaterRejected('Questo identificativo è già stato usato per un altro aggiornamento.')
                    return Response({'operation': operation}, status=status.HTTP_202_ACCEPTED)
            if not runner_status.get('available'):
                raise UpdaterUnavailable(runner_status.get('reason') or 'Il servizio di aggiornamento non è disponibile.')
            if runner_status.get('can_update') is False:
                raise UpdaterRejected(runner_status.get('reason') or 'La transazione precedente richiede un ripristino.')
            release = fetch_release(data['release_id'])
            current = version_tuple(settings.RUNNING_VERSION)
            if release['tag'] != data['tag'] or not release['artifacts_ready']:
                raise UpdaterRejected('La release selezionata non è pronta per l’aggiornamento.')
            if current is None or version_tuple(release['tag']) <= current:
                raise UpdaterRejected('La versione installata non consente questo aggiornamento.')
            result = call_runner('POST', '/updates', {
                'release_id': release['id'], 'tag': release['tag'],
                'request_id': str(data['request_id']),
                'actor_id': actor_id,
                'source_version': settings.RUNNING_VERSION,
            })
            return Response(result, status=status.HTTP_202_ACCEPTED)
        except ReleaseError as exc:
            return Response({'error': str(exc)}, status=503)
        except UpdaterUnavailable as exc:
            return Response({'error': str(exc)}, status=503)
        except UpdaterRejected as exc:
            return Response({'error': str(exc)}, status=exc.status)
