# Assozeta self-hosting

This directory is the complete single-server Docker Compose distribution for
Assozeta. Application images are built by GitHub Actions; the server only pulls
images, creates its local configuration, and starts them.

## Requirements

- Linux server with Docker Engine and Docker Compose v2.20.0 or newer
- A public DNS record pointing to the server for automatic HTTPS
- Ports 80 and 443 reachable from the internet
- `openssl`, `curl`, `tar`, and `flock` (from util-linux)
- At least 4 GB RAM; 8 GB is recommended when rendering PDFs

Fresh installations run Django. The selected runtime serves the API and runs the
workers, scheduler and realtime relay. Both runtimes share PostgreSQL, Redis,
the selected object store, the PDF renderer and the Svelte/Caddy web image. Only Caddy publishes
production ports.

For runtime selection, upgrades from a mixed installation and recovery, see
[Choosing the application runtime](RUNTIME.md).

The Go API prepares S3 logo responses in a private, disk-backed anonymous Docker
volume at `/var/cache/assozeta-logo`. Compose supplies `GO_LOGO_SPOOL_DIR`; no
operator setting or additional service is required. The image directory belongs
to UID 10001 with mode 0700. Its root filesystem remains read-only and other
temporary work retains the 64 MiB `/tmp` tmpfs. Historical logo reads have no
upload-size cap, so this preparation space uses available Docker-host disk rather
than the upload limit or the smaller tmpfs. Four responses can hold prepared
files concurrently; disk capacity remains an operational resource requirement.

Each S3 spool is unlinked before payload bytes are written and stays open only
for its response. Closing or terminating the process releases its storage, with
no private payload filename left for the next process. These transient files are
not included in full-server backups and do not need restoration. The
`migrate-go` tool does not mount this space. Normal `compose down` can leave an
empty anonymous volume object; this does not contain retained logo payloads.
The existing destructive `uninstall --volumes` option removes attached volumes
along with application data, so it must not be used merely to clean spool space.

## Install

From a tagged source checkout or a self-host release bundle:

```bash
./selfhost/bin/assozeta install \
  --domain assozeta.example.org \
  --email admin@example.org \
  --version 1.2.3
```

The command generates `selfhost/.env` with mode `0600`, generates an Ed25519
JWT key pair and first-run `INSTANCE_SETUP_TOKEN`, pulls the requested images,
initializes PostgreSQL and the selected object store, runs committed Django migrations, seeds
required reference data, and waits for both public web and API readiness checks.

Open the printed URL and complete the first-run wizard with the printed setup
token. The token can be retrieved later from `selfhost/.env` as
`INSTANCE_SETUP_TOKEN`. The wizard creates the instance owner and association
and can only complete once.

For a local production-shaped installation without public TLS:

```bash
./selfhost/bin/assozeta install --domain localhost --version latest
```

To bind Caddy to a non-default HTTP or HTTPS port, include the port in the
domain, for example `--domain localhost:58080` or
`--domain https://assozeta.example.org:8443`. The generated `HTTP_PORT` or
`HTTPS_PORT` follows that URL port so Docker maps the same host/container port.

Public installations should use an exact release version. `latest` is intended
only for evaluation.

## Configuration

`selfhost/.env.example` documents every supported setting. The generated
`selfhost/.env` is the active configuration and is ignored by git.

Common optional integrations are disabled by leaving their credentials empty:

- SMTP email
- Google and Apple sign-in
- Stripe
- OpenAI-compatible AI agent

Restart the affected services after editing configuration. This recreates the
containers so edited environment values are loaded:

```bash
./selfhost/bin/assozeta restart
```

The bundled database, Redis, and object storage services are intentionally not exposed
on host ports. Change Compose only if an external managed service is required.
The lifecycle wrapper runs Docker Compose with the selected env file isolated
from conflicting exported shell variables such as `COMPOSE_PROJECT_NAME`, port
values, passwords, or image names.

### Document storage

MinIO is the default for new installations and for existing configurations
without `ASSOZETA_STORAGE_BACKEND`. To choose single-node Garage on a new
installation, add `--storage garage` to `configure` or `install`. Garage
requires Docker Compose 2.24.0 or newer. Both stores use private buckets.
Application endpoints serve documents and signatures. The renderer can retrieve
signed URLs on the selected store's private Docker network.

On an existing installation, the instance owner can open **Impostazioni istanza**
and select **Impostazioni → Archiviazione documenti**. Choose Garage or MinIO
and confirm with the owner's password. The maintenance service performs the
same verified migration as the CLI. Allow space for a second copy of the
bucket, and pause external programs that write directly to it until the
switch completes. To start the switch from the installation host instead, run

```sh
./selfhost/bin/assozeta storage-switch garage
./selfhost/bin/assozeta status
```

The command copies the whole live bucket while the application runs, then
stops the API and background services. During maintenance it copies new or
changed objects, removes destination-only keys, and reads both buckets to
compare keys, SHA-256 hashes, HTTP headers and user metadata. Once verified,
it stops the old store, publishes the new endpoint and credentials together,
and resumes the application if it was running. The final comparison reads
every object, so downtime depends on bucket size and disk throughput.

After a copy or verification failure the source configuration remains active.
Correct the reported problem and retry the same command. If application startup
fails after the CLI reports that the destination is selected and verified, run
`./selfhost/bin/assozeta start` to resume on that store. The source volume
remains available. To switch back, run
`./selfhost/bin/assozeta storage-switch minio` so writes and deletions made
on Garage also reach MinIO. Use this command for existing data each time you
change stores. Editing the backend selector alone bypasses synchronization.

`upgrade VERSION` keeps the selected store and includes its documents in
the pre-upgrade backup. The first signed Garage upgrade is rehearsed from the
release that introduces Garage to the following release.
`backup` and `restore ARCHIVE` also operate on that store. An
archive from either backend can be restored to the other with the same
`AWS_LOCATION`. For a disposable end-to-end rehearsal using release images,
run `selfhost/tests/storage-roundtrip.sh VERSION` on a Docker host. It starts
with a fresh Garage installation, exercises a MinIO → Garage → MinIO round
trip, and retries a switch after MinIO rejects the application credentials.
It uses ports 58152 and 58153 by default and removes its test project afterward.

The application runtime still
supports public-ACL providers outside this bundled lifecycle: for example,
`AWS_S3_USE_OBJECT_ACL` defaults to enabled when `AWS_S3_ENDPOINT_URL` has a
`*.digitaloceanspaces.com` hostname, or you may set it explicitly.
`AWS_S3_PUBLIC_BASE_URL` can override the derived public bucket origin with a
DigitalOcean CDN or custom domain.

### Behind a front proxy

Use this when a shared reverse proxy on the same host, for example another
Caddy, terminates TLS and forwards to this installation. Keep `APP_URL` as the
public `https://` URL, point the web server at plain http, and name the external
Docker network shared with that proxy:

```bash
SITE_ADDRESS=http://example.org
ASSOZETA_EDGE_NETWORK=edge
ASSOZETA_EDGE_ALIAS=assozeta-web
ASSOZETA_TRUSTED_PROXIES=private_ranges
```

The alias defaults to `assozeta-web`; `ASSOZETA_TRUSTED_PROXIES` accepts
`private_ranges` or space-separated CIDRs so the forwarded client IP and https
scheme reach the backends. Create the network once if needed
(`docker network create edge`), then point the front proxy here:

```
example.org {
    reverse_proxy assozeta-web:80
}
```

Run `./selfhost/bin/assozeta restart`. The overlay
`selfhost/config/compose.edge.yml` drops the `web` host ports and joins the
network; upgrades keep it, and Docker Compose v2.24.0 or newer is required.
Leaving `ASSOZETA_EDGE_NETWORK` empty keeps the default host ports and
automatic HTTPS.

## Release quality

See [release quality automation](QUALITY.md) for the Linux/browser publication
gates, real published-artifact rehearsal, evidence, and remaining rollout checks.

## Operations

```bash
./selfhost/bin/assozeta status
./selfhost/bin/assozeta logs api
./selfhost/bin/assozeta stop
./selfhost/bin/assozeta start
./selfhost/bin/assozeta migrate
```

For an installation already carrying the Self Instance updater, upgrade to an
exact release:

```bash
./selfhost/bin/assozeta upgrade 1.3.0
```

**Installing Self Instance on an older installation:** first run the
[one-time bootstrap update](UPDATES.md#one-time-update-for-existing-installations)
from inside `selfhost/`. It fetches the release's update script and automatically
installs the updater as part of the upgrade. No manual environment or Compose
configuration is required. Do not run `git pull` over the live installation
before this step: the updater must back up the existing deployment files before
replacing them. Subsequent updates are available in **Profile → Self Instance**
for the instance owner, or through the CLI above.

The upgrade command creates a backup before changing the configured image
version. Retain that backup: restoring older application images alone does not
roll back database migrations. See [instance updates](UPDATES.md) for the owner
interface, runner privileges, distribution handling, recovery commands, and
rollout requirements and verification limits.

Mutating production lifecycle commands are serialized with
`selfhost/.lifecycle.lock/` so concurrent install, start, stop, backup, restore,
upgrade, or uninstall operations do not overlap. If an unclean shutdown leaves a
stale lock, verify that no lifecycle command is running before removing
`selfhost/.lifecycle.lock/` manually.

During backup, migration, restore, and upgrade, Caddy stays up and serves a
standalone maintenance page with HTTP 503 while both APIs, worker, and scheduler
are stopped. The lifecycle command creates
`selfhost/.operations/maintenance.flag` before stopping them and removes it
after the application services and public readiness checks pass. If startup or readiness fails,
the flag remains in place; resolve the failure and start the application before
removing it. Caddy keeps `/healthz`, `/api/readyz`, the versioned API readiness paths, and the independent update
status endpoint available for checks. An explicit `stop` shuts down Caddy too.

The Self Instance restart keeps Caddy up while backend services restart, then
restarts Caddy last. A browser that previously installed the service worker can
show the offline page during that brief interruption. Maintenance remains active
until public readiness checks pass.

To verify these flows against the production frontend and Caddy, run
`npm run build:vite:production --prefix UI` followed by
`node selfhost/tests/browser/unavailable.mjs`. The browser check uses disposable
Caddy and API fixtures and requires Docker and the browser test dependencies.

## Backups

Create a logical PostgreSQL dump, objects and their HTTP and user metadata,
configuration snapshot, and manifest:

```bash
./selfhost/bin/assozeta backup
```

Backups are written to `selfhost/backups/` by default. They contain secrets and
must be encrypted or stored with restrictive permissions. A backup on the same
server does not protect against disk or host loss; copy it to independent
storage.

Before stopping anything, backup checks the free space in the destination. The
object mirror is staged uncompressed next to the archive, so it requires the
database plus object-storage size twice (once with GNU tar, which deletes staged
files as they are archived) plus `ASSOZETA_BACKUP_SPACE_MARGIN_MB` (default
1024). An upgrade also reserves `ASSOZETA_UPGRADE_IMAGE_SPACE_MB` (default 2048)
for the new images. When space is short in `selfhost/backups/`, the command
first makes room, oldest first: local copies already uploaded off-site, then
automatic archives (scheduled and pre-upgrade). It never removes the newest
archive or the protected ones listed below. If that is still not enough, it
stops without touching the services, and the owner page shows the required and
available space.

Each archive in `selfhost/backups/` has a small `<archive>.meta` file that
records its origin: `manual` (`assozeta backup`), `pre-upgrade`, `scheduled`
or `pre-restore`. Rotation runs only after a backup or an upgrade succeeds and
counts only automatic archives (scheduled and pre-upgrade): the newest
`ASSOZETA_BACKUP_KEEP` of them are kept (default 3, set in `.env`; `0`
disables rotation). It never removes:

- manual or pre-restore archives, or archives created before origins were
  recorded (they have no `.meta` file);
- archives marked `keep=true` in their `.meta` file;
- the archive taken before the last successful upgrade, until the next upgrade
  succeeds;
- the archive of a pending upgrade.

Other destinations are not rotated. Copy archives off-host before they are
rotated out, and remove manual archives yourself when no longer needed.

The instance owner manages these archives in **Istanza → Backup**:

- the disk that holds `selfhost/backups/` (data, backups, other use and free
  space), with a marker for the estimated size of the next backup and a warning
  when it will not fit;
- each archive's date, size, version and origin;
- **Crea backup** runs `assozeta backup` through the update runner, with
  progress on the page; the app is offline for the few minutes it takes;
- **Conserva** keeps an archive out of rotation, **Elimina** deletes it (kept
  archives and the last successful upgrade's ask for confirmation; a pending
  upgrade's cannot be deleted);
- **Backup automatici**: off by default, daily or weekly at a chosen time, and
  how many automatic archives to keep (written to `ASSOZETA_BACKUP_KEEP`).
  Times use `ASSOZETA_TIMEZONE` (default `Europe/Rome`). A run missed while the
  server was down happens once when it is back. A scheduled run waits for any
  other operation to finish.

Every action is recorded in the audit log, and the owner gets an email when a
backup fails. Downloading an archive asks for the owner's password again. The
download is the unencrypted server archive, including its secrets, so store it
as safely as the server itself. From the command line, `assozeta backup
--scheduled` takes an automatic (rotated) archive instead of a manual one.

### Remote copy (S3-compatible, encrypted)

**Copia remota** in **Istanza → Backup** sends an encrypted copy of every
backup to any S3-compatible bucket (AWS S3, Backblaze B2, Wasabi, MinIO, …).
It is off by default.

- Settings: endpoint (empty for AWS), region, bucket, prefix, access key,
  secret key, path-style addressing and how many remote copies to keep
  (default 3). They are stored in `selfhost/.updater/remote-backup.json`
  (mode 0600, like `.env`); the secret key is never shown again.
  **Prova connessione** writes, reads and deletes a small test object.
- Encryption is mandatory and uses [age](https://age-encryption.org). The
  server generates a key pair and shows the **recovery key** once, as text and
  as a file; the owner confirms it by typing its last 6 characters. The server
  keeps only the public key. **Without the recovery key the remote copies
  cannot be restored.** "Genera nuova chiave" rotates it: new copies use the
  new key, older copies still need the key they were made with (each row
  shows the key id).
- After every successful backup (manual, scheduled, pre-upgrade or
  pre-restore) the runner streams the archive through `age` into a multipart
  upload in the background; upgrades never wait for it. Next to each copy
  `<prefix>/<archive>.age` it writes `<prefix>/<archive>.json` with the date,
  version, size, origin and key id (no data). A failed upload is retried, then
  the page shows the error and the owner gets an email. Successfully uploaded
  local archives are marked `remote=uploaded` and are the first removed when
  disk space runs short.
- Remote retention keeps the newest N copies; copies of archives marked
  **Conserva** are never deleted remotely.
- The backup list shows where each backup is (local, both, remote only).
  **Recupera sul server** downloads and decrypts a remote-only copy into
  `selfhost/backups/` after asking for the recovery key, which is kept in
  memory only.

On a fresh server (installed and configured with `assozeta install`), restore
a remote copy from the command line. S3 settings come from flags or
environment variables (`ASSOZETA_S3_ENDPOINT`, `ASSOZETA_S3_REGION`,
`ASSOZETA_S3_BUCKET`, `ASSOZETA_S3_PREFIX`, `ASSOZETA_S3_PATH_STYLE=1`), the
access keys only from `ASSOZETA_S3_ACCESS_KEY` and `ASSOZETA_S3_SECRET_KEY`;
saved settings are used when present. The recovery key is read from standard
input (hidden prompt on a terminal, or the key file piped in):

```bash
export ASSOZETA_S3_ACCESS_KEY=… ASSOZETA_S3_SECRET_KEY=…
# List the remote copies:
./selfhost/bin/assozeta restore --from-s3 --bucket my-bucket --endpoint https://s3.example.com
# Download, decrypt and restore one (asks for the recovery key):
./selfhost/bin/assozeta restore --from-s3 assozeta-20260101T120000Z.tar.gz \
  --bucket my-bucket --endpoint https://s3.example.com
# Non-interactive:
./selfhost/bin/assozeta restore --from-s3 assozeta-20260101T120000Z.tar.gz \
  --bucket my-bucket --yes < assozeta-recovery-key.txt
```

The download runs in the updater image (`ASSOZETA_UPDATER_REF`, or the
updater of the configured version), which includes `age` and `boto3`. The
decrypted archive lands in `selfhost/backups/` and is then restored exactly
like `assozeta restore ARCHIVE`.

### How backup runs

Backup stops both APIs, worker, and scheduler services while PostgreSQL and the selected bucket
are snapshotted, then restarts them only if any were running beforehand. Caddy
serves the maintenance page during this interval. Expect brief write downtime
for the duration of the dump and object mirror.

The manifest records the source `AWS_LOCATION`. Archives created before that field are
read from their archived configuration when available and otherwise treated as
the legacy self-host default `storage` prefix. Restore stops before the live swap
if the source and target prefixes differ.

To replace association data from a **Bakney ZIP** while retaining the installation
configuration and owner access, use [Istanza → Backup → Trasferisci dati](DATA_RESTORE.md).

The following full-server restore replaces the current database and object-storage contents:

```bash
./selfhost/bin/assozeta restore \
  selfhost/backups/assozeta-20260101T120000Z.tar.gz
```

Before anything changes, the current data are backed up to a new archive with
origin `pre-restore`, and the services stay stopped until the restore ends. Pass
`--no-backup` only on a fresh server with nothing to keep. The owner page runs
the same command ("Ripristina") and can add an archive from another machine
("Carica backup"); uploaded archives are checked and stored under a new name.

Always test restores on a separate host before relying on a backup policy.
Restore uses the current `selfhost/.env` only; it does not restore or trust the
archive's `config.env` snapshot. Before live data is changed, the PostgreSQL
dump is restored into a staging database and the object tree is mirrored into a
staging bucket. After the app services are stopped, the current database and
object bucket are kept as rollback copies until migrations and public web/API
readiness checks succeed. Redis is flushed before the restored stack starts to
avoid stale sessions, cache entries, or queued jobs.

For backups created before the private signature-storage change, restore still
brings back the database and full object tree first. Current Django migrations
then migrate legacy `Subscription.signature` URL/base64 values, preserve
`signature_url` fallbacks, and conservatively recover existing
`subscriptions/<subscription UUID>/signature_*.png` objects when no DB pointer
exists. URL-only signature records remain supported as fallbacks.

## Development

From the repository root:

```bash
make dev
```

This builds and starts the entire development stack in Docker. Vite runs at
`http://localhost:5001` with HMR. Django runs at `http://localhost:8000` under
Gunicorn/Uvicorn with source reload. PostgreSQL, Redis, MinIO, the renderer,
Celery worker, and Celery Beat are included. Stateful dependencies stay on the
private Docker network; the MinIO console is available at
`http://localhost:59001`.

Development uses the same private-object behavior as production: MinIO API
traffic stays inside Docker, the console is bound to localhost for operators,
and generated env files set `AWS_S3_USE_OBJECT_ACL=False` with no public base
URL.

### First development setup

1. Generate the local configuration before starting Docker:

   ```bash
   make dev-config
   ```

   This creates `selfhost/.env.dev` with generated secrets and explanatory
   comments. Do not copy `.env.dev.example` over it and do not replace generated
   secrets with arbitrary values. Optional integration credentials may remain
   blank; the usual developer customizations are the `DEV_*` ports and
   `VITE_USE_POLLING`.
2. Run `make dev` and wait until the UI and API are reported healthy. Keep this
   terminal open while developing. Use `make dev-up` instead if you want the
   stack to run in the background. Both commands also create `.env.dev`
   automatically if you skipped step 1.
3. Copy the **first-run setup token** printed by the command. This is a generated
   secret, not a value you choose. A random string will be rejected with HTTP
   `401` by `POST /api/instance/configure`.
4. Open `http://localhost:5001`. In the first wizard step, leave the detected
   domain as `localhost` and paste the exact generated token into **Token di
   Setup**.
5. Choose **Crea una nuova istanza**, enter the association and owner account
   details, configure the branding, and complete the wizard. You can then sign
   in with the owner email and password entered in the wizard.

The token is stored only in `selfhost/.env.dev`. To retrieve it after the
startup message has scrolled away, run this from the repository root:

```bash
awk -F= '$1 == "INSTANCE_SETUP_TOKEN" { print substr($0, index($0, "=") + 1) }' selfhost/.env.dev
```

Paste only the value printed by that command, without
`INSTANCE_SETUP_TOKEN=`. The token remains the same across `make dev-down` and
`make dev-reset`; a new token is generated only if `selfhost/.env.dev` is
removed and recreated. If you previously submitted a wrong token, no reset is
needed: return to the first wizard step and enter the correct value.

Useful commands:

```bash
make dev-up
make dev-logs SERVICE=api
make dev-shell
make dev-db-shell
make dev-migrate
make dev-test
make dev-down
make dev-reset CONFIRM=1
```

Run the backend test suite directly from the repository root with coverage:

```bash
./run_tests.sh                                   # serial, with coverage
./run_tests.sh --parallel                        # parallel via pytest-xdist
./run_tests.sh -k test_login
./run_tests.sh --no-coverage -v                  # serial without coverage
./run_tests.sh --open                            # open HTML coverage report (macOS)
./run_tests.sh application/tests/test_auth_login.py  # specific test file
```

Tests run inside the development container against a real PostgreSQL database.
Django creates and tears down the test database automatically; no manual setup or
cleanup is required. The development image must be built once (`make dev` or
`make dev-rebuild`) to include pytest and test dependencies.

`make dev-down` keeps development data. `make dev-reset CONFIRM=1` permanently
deletes the development database, Redis, MinIO, static, and Node dependency
volumes. It does not delete `selfhost/.env.dev`.

On Docker Desktop, set `VITE_USE_POLLING=true` in `selfhost/.env.dev` if native
filesystem notifications do not trigger Vite HMR.

## Images

`.github/workflows/publish-images.yml` publishes:

- `ghcr.io/<repository-owner>/assozeta-backend`
- `ghcr.io/<repository-owner>/assozeta-backend-go`
- `ghcr.io/<repository-owner>/assozeta-web`
- `ghcr.io/<repository-owner>/assozeta-renderer`
- `ghcr.io/<repository-owner>/assozeta-updater`

Pull requests run checks selected by changed paths and never publish images.
See [PR checks](../docs/ci.md) for the selection matrix and required check.
Main publishes `edge` and commit tags.
GitHub releases publish semantic-version and `latest` tags and attach this
self-host distribution as a release archive after all required gates pass.
Push and release publication builds `linux/amd64` images only. To publish
`linux/arm64` as well, run the workflow manually from a release tag that already
contains this workflow change, set `release_tag` to that same selected release tag,
and set `include_arm64=true`; both architectures are then built as one
multi-platform image. An empty `release_tag` publishes commit images only.
Republishing an existing release keeps its normal tag semantics: `latest` and the
version aliases are updated together, so it is not a safe way to backfill ARM
images for an old release.
The Go compatibility inventory gate currently prevents installable releases.
Managed manifests retain the four original core images and carry the immutable
Go reference in `extensions.go_backend`, so older controllers can reach the new
updater. It validates and pulls all five images before changing the installation.
`ASSOZETA_BACKEND_GO_REF` records the managed digest; absent or blank
`ASSOZETA_BACKEND_GO_IMAGE` uses the official repository. An explicit custom Go
image disables managed automatic updates.

## Security

- Do not commit `.env`, `.env.dev`, or backup archives.
- Use exact image release versions in production.
- Keep PostgreSQL, Redis, object storage, and the renderer private.
- Protect and copy backups off-host.
- Treat `INSTANCE_SETUP_TOKEN` as a secret until first-run setup is complete.
- Keep Docker and the host operating system patched.
- Configure SMTP before depending on password-reset email.

## Owner diagnostics and configuration

See [OPERATIONS.md](OPERATIONS.md) for Self Instance sections, persisted system email settings, diagnostic evidence levels, upgrade adoption, and troubleshooting.

### Pinned MinIO images

Storage images are published from the maintained build workflows in our forks:

- [Server source and local build](https://github.com/carbogninalberto/minio/tree/master/.assozeta): original commit `0d7408fc9969caf07de6a8c3a84f9fbb10a6739e` (`RELEASE.2025-04-22T22-12-26Z`).
- [Client source and local build](https://github.com/carbogninalberto/mc/tree/master/.assozeta): original commit `b00526b153a31b36767991a4f5ce2cced435ee8e` (`RELEASE.2025-04-16T18-13-26Z`).

The fork workflows publish AMD64 and ARM64 images to `ghcr.io/carbogninalberto/minio`
and `ghcr.io/carbogninalberto/mc`. The `assozeta.1` suffix identifies our packaging;
the MinIO release and storage format are unchanged. Forking preserves the source
and build pipeline; it does not provide new upstream security maintenance.

Fresh installations download the pinned images without compiling Go. Existing
installations using the exact retired Quay defaults are transparently mapped by
the CLI to the new images, without rewriting `.env` or modifying stored data.
Custom `MINIO_IMAGE` and `MINIO_CLIENT_IMAGE` references are preserved. Run Compose
through `bin/assozeta` so that existing configurations receive this translation.

CI downloads and tests the same published images. Historical-release rehearsals
add local aliases for the old image names and allow old installers to reuse the
cache; this compatibility adapter does not alter historical release files.
Application CI no longer rebuilds MinIO. To rebuild locally, use the Dockerfile
and instructions in each fork's `.assozeta` directory. Publish a new packaging
tag and update the verified image pins here when changing those builds.
