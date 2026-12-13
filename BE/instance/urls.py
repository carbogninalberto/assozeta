"""
URL configuration for instance configuration endpoints.
"""
from django.urls import path
from .sso.views import PairingAdminView
from .administration import (InstanceAccessView, InstanceAdminView, OwnerLogoView, InstanceReleasesView,
                             InstanceUpdatesView, InstanceRestartsView, InstanceStorageSwitchesView)
from .runtime import InstanceRuntimeView
from .backups import (BackupDownloadTokenView, BackupDownloadView, BackupItemView, BackupOverviewView, BackupRestoreView,
                      BackupReclaimSpaceView, BackupScheduleView, BackupUploadView)
from .remote_backups import (RemoteBackupFetchView, RemoteBackupKeyConfirmView, RemoteBackupKeyView,
                             RemoteBackupSettingsView, RemoteBackupTestView)
from .diagnostics import DiagnosticsView
from .operations import EmailSettingsView, EmailTestView
from .integrations import IntegrationSettingsView, IntegrationTestView
from .whatsapp import WhatsAppOperationsView

from .views import (
    InstanceStatusView,
    InstanceSetupTokenValidateView,
    InstanceConfigView,
    InstanceSetupView,
    InstanceLogoUploadView,
    InstanceLogoServeView,
    InstanceManifestView,
    InstanceReconfigureView,
)

from .restore.views import DataRestoreView, DataRestoreActionView, DataRestoreBackupsView, DataRestoreDownloadView

urlpatterns = [
    path('admin/bakney-pairing', PairingAdminView.as_view(), name='bakney-pairing-admin'),
    path('admin/data-restore', DataRestoreView.as_view(), name='instance-data-restore'),
    path('admin/data-restore/backups', DataRestoreBackupsView.as_view(), name='instance-data-restore-backups'),
    path('admin/data-restore/<uuid:operation_id>/download', DataRestoreDownloadView.as_view(), name='instance-data-restore-download'),
    path('admin/data-restore/<uuid:operation_id>/<str:action>', DataRestoreActionView.as_view(), name='instance-data-restore-action'),
    path('admin/integrations/<str:provider>/test', IntegrationTestView.as_view(), name='instance-integration-test'),
    path('admin/integrations/<str:provider>', IntegrationSettingsView.as_view(), name='instance-integration-settings'),
    path('admin/whatsapp', WhatsAppOperationsView.as_view(), name='instance-whatsapp'),
    path('admin/backups', BackupOverviewView.as_view(), name='instance-backups'),
    path('admin/backups/download-token', BackupDownloadTokenView.as_view(), name='instance-backup-download-token'),
    path('admin/backups/<str:name>/download', BackupDownloadView.as_view(), name='instance-backup-download'),
    path('admin/backups/reclaim-space', BackupReclaimSpaceView.as_view(), name='instance-backup-reclaim-space'),
    path('admin/backups/schedule', BackupScheduleView.as_view(), name='instance-backup-schedule'),
    path('admin/backups/upload', BackupUploadView.as_view(), name='instance-backup-upload'),
    path('admin/backups/<str:name>/restore', BackupRestoreView.as_view(), name='instance-backup-restore'),
    path('admin/backups/remote', RemoteBackupSettingsView.as_view(), name='instance-backup-remote'),
    path('admin/backups/remote/test', RemoteBackupTestView.as_view(), name='instance-backup-remote-test'),
    path('admin/backups/remote/key', RemoteBackupKeyView.as_view(), name='instance-backup-remote-key'),
    path('admin/backups/remote/key/confirm', RemoteBackupKeyConfirmView.as_view(), name='instance-backup-remote-key-confirm'),
    path('admin/backups/remote/fetch', RemoteBackupFetchView.as_view(), name='instance-backup-remote-fetch'),
    path('admin/backups/<str:name>', BackupItemView.as_view(), name='instance-backup-item'),
    path('admin/diagnostics', DiagnosticsView.as_view(), name='instance-diagnostics'),
    path('admin/email', EmailSettingsView.as_view(), name='instance-email-settings'),
    path('admin/email/test', EmailTestView.as_view(), name='instance-email-test'),
    path('access', InstanceAccessView.as_view(), name='instance-access'),
    path('admin', InstanceAdminView.as_view(), name='instance-admin'),
    path('admin/logo', OwnerLogoView.as_view(), name='instance-owner-logo'),
    path('admin/releases', InstanceReleasesView.as_view(), name='instance-releases'),
    path('admin/updates', InstanceUpdatesView.as_view(), name='instance-updates'),
    path('admin/restarts', InstanceRestartsView.as_view(), name='instance-restarts'),
    path('admin/storage-switches', InstanceStorageSwitchesView.as_view(), name='instance-storage-switches'),
    path('status', InstanceStatusView.as_view(), name='instance-status'),
    path('setup-token/validate', InstanceSetupTokenValidateView.as_view(), name='instance-setup-token-validate'),
    path('config', InstanceConfigView.as_view(), name='instance-config'),
    path('configure', InstanceSetupView.as_view(), name='instance-configure'),
    path('logo', InstanceLogoUploadView.as_view(), name='instance-logo-upload'),
    path('logo.png', InstanceLogoServeView.as_view(), name='instance-logo'),
    path('manifest.json', InstanceManifestView.as_view(), name='instance-manifest'),
    path('reconfigure', InstanceReconfigureView.as_view(), name='instance-reconfigure'),
    path('admin/runtime', InstanceRuntimeView.as_view(), name='instance-runtime'),
]
