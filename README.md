# CityReport

New-report photos and administrator/resident evidence composers offer separate
camera and gallery actions. The camera requests rear-facing video only after
an explicit click, supports review/retake/confirm/cancel, and falls back to gallery
selection when unavailable or denied. Nothing uploads before confirmation and
the normal submission flow. Confirmed photos are orientation-aware JPEGs without
EXIF metadata, bounded to 8 MiB/25 megapixels so both initial and message paths
accept them. Camera tracks and object URLs are released on review, cancellation,
dialog closure and navigation. Camera access needs HTTPS or localhost.
Automated checks use synthetic streams; real Android Chrome/iOS Safari camera,
rotation and permission acceptance still requires physical-device verification.

**Moje zgłoszenia** shows the total number of unread administrator messages
(not the number of reports). Its **Unread** checkbox uses shareable
`#/my-reports?unread=1` state. A visible, online resident tab polls the small
`/api/resident/unread` aggregate once per 60 seconds, with one request at a time
and a ten-second request timeout. Changed summaries refresh the current cards
or dashboard without downloading conversations. Read acknowledgements refresh
immediately; background/offline tabs pause and resume on visibility/connectivity.
Failures back off up to five minutes. Logout/page exit clears timers and requests.
Polling never marks messages read. Each active visible tab has its own budget.

The resident **Pulpit** is an independent dashboard at `#/home`. Five linked
statistics open the corresponding **Moje zgłoszenia** filter: all, new, in
progress, resolved and rejected. The dashboard shows at most six recent reports,
eight recent conversation/status activities and six unread-response summaries,
with links into the authorized report history. `GET /api/resident/dashboard`
returns only the authenticated resident's counts and bounded summaries, without
message bodies, photographs, administrator priorities or global audit data.
Refresh, direct links and browser history keep the dashboard and report list
separate. Loading/error feedback and manual refresh are provided in pl/en/uk.

Resident report cards show persisted unread administrator-message counts and an
attachment indicator. Their history links open the conversation directly.
Only administrator messages actually intersecting the visible viewport after
successful loading are acknowledged; list loads, hidden tabs, failed requests
and aborted navigation do not acknowledge unseen messages. Receipts store exact
displayed IDs, so concurrent new replies and later pages remain unread. Self
replies do not increment counts. `POST /api/reports/{id}/read` accepts up to 100
distinct `event_ids` and always uses the authenticated owner. Refreshing another
device loads the same persisted state. Migration 7 adds indexed receipts without
changing report/message content; older reader 6 remains compatible.

Administrator responses and resident replies share a multiple-file picker with
size/count checks, filenames, progress, cancel, remove and retry controls.
Sending stages files sequentially before the atomic message request. Failed
uploads or sends preserve text, selected Files and confirmed staging IDs in
memory while the page remains open; refresh/sign-out requires reselection.
Images and supported videos have explicit, lazy previews; documents and missing
codecs have authorized download fallbacks. Videos use `preload=none`. Local
object URLs/media are released when previews are replaced or navigation ends.
Removing confirmed staging requests cancellation; interrupted or abandoned
uploads remain subject to the existing staging cleanup. All controls use the
shared pl/en/uk catalogs. A caption is required before sending evidence.

Message attachments use staged binary uploads: `POST /api/reports/{id}/attachments`
with a matching `Content-Type`, percent-encoded `X-Filename` and exact
`Content-Length`; include returned IDs in the message's `attachments` array.
Only the uploader can link staging to their own message, atomically with its
status/history/audit. Linked files are available to the report owner and admins
at `GET`/`HEAD /api/attachments/{id}`, with single byte ranges and private caching.
`POST /api/attachments/{id}/cancel` cancels owned staging. Unlinked files cannot
be downloaded. Expired staging is reclaimed by the existing bounded cleanup.

Limits use decimal bytes: 10,000,000/image, 20,000,000/document,
100,000,000/video, 150,000,000/message, at most ten files. Override backend
`CITYREPORT_ATTACHMENT_IMAGE_BYTES`, `DOCUMENT_BYTES`, `VIDEO_BYTES`, or
`MESSAGE_BYTES` (same prefix) with positive values up to 150,000,000; the proxy
upload ceiling remains 100,000,000 bytes. General JSON requests retain 12 MiB.
JPEG/PNG/WebP are verified still images up to 25 megapixels; documents are
PDF, UTF-8 TXT or bounded nonmacro DOCX; videos are MP4, MOV or WebM, validated
with FFmpeg/ffprobe. Docker includes it; native installations need it on PATH.
Linux video probing runs with memory/CPU/file-descriptor limits, no network
protocols and a ten-second timeout. Downloads use attachment disposition and
nosniff; validation is not an antivirus service. Existing initial-report photos
retain their original limits and bytes. Multi-file controls follow separately.

**Language / Język:** [English](README.md) | [Polski](README.pl.md)

Issue #13 adds persistent request limits and bounded resource use. Defaults per 60-second fixed window are 30 logins, 10 registrations, 40 AI requests, 20 photo uploads, 120 other writes and 300 API reads. Authentication is limited by both client address and normalized account; authenticated writes/AI/uploads also have per-user limits across sessions/devices. Automatic photo descriptions share the AI quota. HTTP 429 includes `Retry-After`; throttled work does not call Gemini or hash another login password.

Configure positive integer limits with `CITYREPORT_RATE_LOGIN`, `CITYREPORT_RATE_REGISTER`, `CITYREPORT_RATE_AI`, `CITYREPORT_RATE_UPLOAD`, `CITYREPORT_RATE_WRITE`, `CITYREPORT_RATE_READ` and `CITYREPORT_RATE_WINDOW` (seconds, default 60). Local and production Compose forward these settings from their environment file; `.env.production.example` lists the defaults. Counters persist in PostgreSQL/SQLite, have a 10,000-key admission cap and bounded expired-entry cleanup. Database-backed leases allow two concurrent Gemini calls and two image validations; `CITYREPORT_AI_CONCURRENCY` changes the Gemini limit. Provider leases expire after 240 seconds if a process crashes; provider requests retain their 180-second timeout and responses are capped at 2 MiB. `CITYREPORT_HTTP_THREADS` bounds request threads (default 16, range 2–64); excess connections receive HTTP 503 with `Retry-After: 1`. Request sockets have a 30-second idle timeout.

Forwarded client addresses are ignored unless the socket peer belongs to an explicitly configured `CITYREPORT_TRUSTED_PROXIES` CIDR list. Configure only verified reverse-proxy networks. The first untrusted address from the right of `X-Forwarded-For` is used, preventing arbitrary leftmost-header spoofing. Without trusted-proxy configuration, clients behind one proxy share its address budget; per-user/account limits still apply. Existing sessions, reports and photographs are preserved. Run focused synthetic checks with `python -m unittest discover -s tests -p test_rate_limits.py -v`, and run the complete suite with `python -m unittest discover -s tests -v`. Existing shared test fixtures clear counters between independent cases; rate-limit tests exercise the real configured controls.

CityReport is a web application for reporting urban infrastructure problems, including potholes, broken streetlights, damaged pavements, overflowing bins, and maintenance issues. Residents submit reports with locations and optional photos; administrators manage repairs, priorities, city-service correspondence, and a Gemini-powered AI assistant. Resident, administrator and authentication screens support Polish, English and Ukrainian.

The administrator's **Gemini AI** panel separates key configuration from verified availability: unconfigured, configured/unchecked, available or unavailable. **Sprawdź dostępność** sends one minimal test prompt, uses a 10-second network timeout and shows the UTC check time in local display. Safe feedback distinguishes rejected credentials, inaccessible model, quota limits, timeout, network/provider errors and malformed replies. Checks can consume provider quota; no reports, photos or conversation are included. Missing configuration makes no provider request.

`GET /api/ai/status` only reads the last result; `POST /api/ai/check` initiates a diagnostic. Both are administrator-only. Navigation never polls Google. Diagnostics use the shared Gemini concurrency budget, allow one diagnostic at a time across processes, and have a separate fixed-window limit of 10 per minute per client/user (`CITYREPORT_RATE_VERIFY`, read from the backend environment). Rejected/busy requests return 429 with `Retry-After` and keep the last verified result. Results describe the latest explicit check, remain in server-process memory, and reset to unchecked after a backend restart or key/model configuration change. Ordinary photo/chat requests keep their existing behavior and do not update this explicit-check result. Credentials and raw provider bodies never appear in status responses.

## Rejection and status explanations

Administrators can select `new`, `in_progress`, `resolved` or `rejected` (localized labels in the editor). Rejection requires a reason of 1–2000 characters after trimming; other transitions may include an optional explanation. Status, explanation, authenticated author, UTC time, history and audit commit together. Residents see explanations as literal text only in their own report history. Global audit records contain identifiers without reason text.

All transitions between these four statuses are allowed for administrators. `POST /api/reports/{id}/status` accepts `status`, optional `reason` and `expected_status_version`; overview/detail responses expose `status_version`. Editors send that version and receive 409 after a concurrent change. Writes without it serialize on the report. An unchanged status is a no-op retaining the original explanation; rejection still requires a valid reason. Additional explanations belong in messages. Combined message/status requests use the same validation and preserve UUID retry semantics.

Rejecting a report preserves linked city-case status and correspondence. Department changes and correspondence remain available, but changing the city-case stage or creating a new city case requires reopening the report first. Migration 5 preserves existing data and requires schema reader 5 so older writers cannot bypass this policy. Focused checks: `python -B -m unittest discover -s tests -p test_report_status.py -v`.

## Language preferences

The language selector is available on sign-in and application pages. A new browser starts in Polish, regardless of its browser language. An explicit guest choice survives refresh and sign-out in local storage. After sign-in, an explicitly saved account preference wins across devices; a guest choice can configure an account that has no explicit preference yet. Failed saves show retryable feedback and preserve the previous selection; optional sign-in synchronization cannot block authentication. Switching language preserves unsent report drafts.

Shared catalogs cover resident navigation, dashboard, report search/submission/details/history, authentication, validation, attachments and camera controls in Polish, English and Ukrainian. The account preferences bar includes a language selector without logout. Switching language also preserves registration passwords and their visibility. Status/category labels, plural forms and dates/numbers use the same language; Gemini photo suggestions receive the selected-language prompt. Resident provider failures give safe, localized feedback without configuration details. Original report/message text, custom category names, stored account roles and legacy API fields remain unchanged. Administrator navigation, reports, priority review, audit, city correspondence and Gemini controls also use these catalogs. Runtime switching preserves priority selections, AI answers and unsent city drafts. Chat receives a selected-language output instruction; Ukrainian map commands are handled locally. The broader account settings page remains separate work. Migration 4 adds account preferences and stable domain identifiers; generated report status codes also follow compatible older writers. See [localization contracts and verification](LOCALIZATION.md).

The focused checks include catalog parity and missing frontend/API keys, localized validation and private provider failures, and a browser matrix at 320, 390, 768 and 1440 px for all three languages. Use `python -B -m unittest discover -s tests -p test_localization.py -v` and `python -B tests/browser_checks.py InterfaceChecks.test_resident_and_auth_locale_matrix` with the documented browser-test dependencies. These checks use synthetic data and mocked providers.

## Resident report management

Residents have separate **Pulpit** (`#/home`) and **Moje zgłoszenia** (`#/my-reports`) pages. The report list supports search, stable status filters and sorting by creation time, latest activity or status. Search/filter/sort/page choices stay in the URL through refresh, login and browser back/forward. Cards retain mouse, touch and keyboard activation, with report history inside report details. Loading failures offer a retry; empty results keep the filters available.

Authenticated `GET /api/reports?q=...&status=all&sort=created&page=1` returns only the current account's reports, 50 per page. Sort identifiers are `created`, `activity` and `status`; latest activity includes report creation, messages and status events, excluding migration snapshots. Responses include no full photo data. Authorized `/api/reports/{id}/thumbnail` provides a JPEG preview bounded to 320 × 240 with metadata removed, without changing the original. Other residents receive 404; expired sessions cannot preview images. Focused API checks: `python -B -m unittest discover -s tests -p test_resident_reports.py -v`. Browser routing/card regressions cover 320, 390, 768 and 1440 px.

## Run locally

Private attachment storage uses a separate `attachments_data` named volume mounted at `/var/lib/cityreport/attachments`; the PostgreSQL volume retains its identity. Defaults are 256 MiB per uploader, 4 GiB application-wide, 10 GiB of physical disk reserve and a one-hour staging lifetime. Quota reservations include pending, staged and linked files across concurrent uploads. Files use generated opaque names, private permissions and streaming I/O. Existing base64 report photos remain unchanged. Set `CITYREPORT_ATTACHMENT_USER_QUOTA_BYTES`, `CITYREPORT_ATTACHMENT_APP_QUOTA_BYTES`, `CITYREPORT_ATTACHMENT_MIN_FREE_BYTES` and `CITYREPORT_ATTACHMENT_STAGING_TTL` as needed. Native development defaults to `.private/attachments` beside its database; `CITYREPORT_ATTACHMENTS_DIR` may point outside source/public directories.

`python dev.py attachments-cleanup --limit 100` reclaims expired staging and orphaned references with bounded work, retaining linked files. Deployment now stops application writers and validates a coordinated database dump, attachment manifest and file archive before replacing containers; backup failures restart the previous backend. Retention and restore use complete matched sets. See [attachment capacity, backups and recovery](ATTACHMENTS.md). Migration 6 requires schema reader 6 and preserves existing reports, photos and history.

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000/). Restart the Python process after backend updates, then refresh the browser. Startup adds missing database tables and columns without deleting existing reports or accounts. On Windows, startup logs use UTF-8, including when redirected to a file.

## Run with Docker

Database startup now uses ordered, checksummed migrations with a persistent `schema_migrations` ledger. All pending schema/data upgrades and startup initialization share one transaction and database lock; failed upgrades roll back without replacing accounts, reports, photos or city correspondence. Existing legacy repair and default-category initialization remain repeatable. `python dev.py db-status` performs read-only compatibility preflight, and `python dev.py db-migrate` applies the normal startup upgrade explicitly. Future feature migrations declare their oldest compatible schema reader; incompatible older releases refuse startup. The [migration and restore runbook](MIGRATIONS.md) covers authoring, preflight, full backups, verified restore drills and image rollback limits. The production PostgreSQL volume identity is unchanged. Regression checks use synthetic SQLite/PostgreSQL data, including concurrent startup and controlled failure; no live migration or deployment is part of development verification.

Docker Compose starts three services, each with its own Dockerfile.

| Service | Dockerfile | Purpose |
| --- | --- | --- |
| frontend | Dockerfile.frontend | Nginx serves static files and forwards API requests |
| backend | Dockerfile.backend | Python 3.13 application with PostgreSQL support |
| database | Dockerfile.database | PostgreSQL 17 with persistent storage |

Install Docker with Compose support (Docker Desktop with Linux containers on Windows), then run from the project directory.

```powershell
docker compose up --build --wait --remove-orphans
docker compose ps
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000/). Only the frontend port is published, bound to localhost. Backend and database communicate over the Compose network. Stop any other server using port 8000 first. Startup waits for database and backend health checks.

PostgreSQL starts with a fresh database in the `cityreport_postgres_data` volume. Existing SQLite databases, including the previous Docker `cityreport_data` volume, remain separate and are not automatically imported. Data survives container recreation and `docker compose down`. The command `docker compose down -v` deletes the PostgreSQL volume.

Optional settings belong in a local `.env` file, excluded from Git and Docker images.

```dotenv
POSTGRES_PASSWORD=cityreport-local
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
CITYREPORT_RESIDENT_PASSWORD=CityReport123!
CITYREPORT_ADMIN_PASSWORD=CityReportAdmin123!
CITYREPORT_PHOTON_URL=https://photon.komoot.io
```

Omit settings to use application defaults. Use a URL-safe PostgreSQL password because Compose includes it in `DATABASE_URL`. Set it before the first database startup. Changing it later also requires updating the database user's password. Demo account passwords are set only when their password hashes are missing. Gemini needs a valid API key and internet access. Maps and address lookup also use external services.

```powershell
docker compose logs --tail 50 backend
docker compose exec backend python dev.py --help
docker compose down
```

Rebuild after source or configuration changes using the startup command above. To run the existing SQLite regression suite inside the backend image from PowerShell, disable the PostgreSQL connection and frontend delegation for that test process.

```powershell
docker compose run --rm --no-deps -e DATABASE_URL= -e CITYREPORT_FRONTEND= -e GEMINI_API_KEY= -v "${PWD}:/workspace:ro" -w /workspace backend python -B -m unittest discover -s tests
```

Run the complete SQLite regression suite with Python 3.13, matching CI; Python 3.9 is not supported by the image-validation dependency. Check PostgreSQL integration separately through the running frontend. This check creates a temporary report and city case, verifies transactions and logout, then removes its report and case.

```powershell
Get-Content -Raw docker/verify.py | docker compose exec -T backend python -
```

Direct `python app.py` startup continues to use SQLite by default. `CITYREPORT_HOST` defaults to `127.0.0.1`, and `CITYREPORT_DATA_DIR` defaults to the project directory. A custom data directory must exist and be writable. For PostgreSQL outside Docker, install `requirements.txt` and set `DATABASE_URL`. `CITYREPORT_FRONTEND=1` delegates HTML delivery to Nginx and is enabled only in the backend image.

## CI and CD

GitHub Actions workflows are in `.github/workflows/ci.yml` and `.github/workflows/cd.yml`.

**CI** runs on pushes, pull requests, and manual dispatch. It uses Python 3.13 for the SQLite regression suite and Node.js 24 to check application JavaScript syntax. A pinned pip-audit check rejects known vulnerabilities in the Python requirements. The first job also runs the Playwright browser regression suite against a temporary database and mocked Gemini, including desktop/mobile routing, report cards, and photo submission. A second job builds all three Docker images, starts an isolated PostgreSQL stack, waits for health checks, and runs `docker/verify.py` through Nginx. Integration covers authentication, registration, resident permissions, report creation, priority changes, city correspondence, transaction rollback, and logout. It uses test credentials and does not require a Gemini key. Container logs are retained as workflow artifacts for seven days, and the test stack and volume are removed after the job.

`compose.ci.yaml` replaces the frontend port with a random localhost port. The CI project is `cityreport-ci`, separate from the local application and its database. It requires a Compose version supporting `!override`. To reproduce the container checks in PowerShell, run these commands from the repository directory.

```powershell
docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml up --build --wait --wait-timeout 180
Get-Content -Raw docker/verify.py | docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml exec -T backend python -
docker compose -p cityreport-ci -f compose.yaml -f compose.ci.yaml down --volumes --remove-orphans
```

**CD delivery** runs automatically after successful CI for a push to `main`, including a merged `prod` pull request. CI saves the three tested images as an artifact; CD publishes those exact images to GHCR, then deploys the same SHA to the existing AWS Lightsail server over SSH. Pull requests, failed CI, non-main pushes and manually dispatched CI runs cannot publish or deploy. CD uses the repository's `GITHUB_TOKEN` with `packages: write` for publication; no Docker Hub account is needed. Deployment starts after tests and publication finish, so a merge takes several minutes to reach the site.

For this repository the published images are `ghcr.io/backgroundshell/city-report-frontend`, `ghcr.io/backgroundshell/city-report-backend`, and `ghcr.io/backgroundshell/city-report-database`. Each receives `sha-<full-commit-SHA>` and `main` tags. The commit tag identifies the source revision, and `main` tracks the latest delivered images. Only Linux AMD64 images are built. The image references are listed in the CD job summary.

Both workflows must be available on `main`, which must also be the GitHub default branch. GitHub requires the CD `workflow_run` workflow to exist on the default branch. Actions and package publishing must be allowed in the repository or organization settings. Existing packages may also need to grant this repository Actions access. The workflow files pin third-party actions to commit hashes.

The `deploy` job requires successful publication, checks out the tested main SHA and checks that it is still the current main revision before contacting AWS. An older successful run cannot deploy over a newer main release. The shared `cityreport-delivery` concurrency group serializes publication and deployment without cancelling an active server update. Production secrets are provided only to the deployment step; hosting credentials are not committed to the repository.

References are available in the [GitHub image publishing guide](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images), [workflow_run documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run), and [Compose merge documentation](https://docs.docker.com/reference/compose-file/merge/).

## Automatic AWS Lightsail deployment

The deployment target is the existing Linux AMD64 Lightsail instance `CityReport` in `eu-north-1`, with SSH user `ubuntu`, application directory `/home/ubuntu/cityreport` and Compose project `cityreport-production`. The production URL is https://cityreport.duckdns.org. Automation updates this existing server and creates no AWS resources. `deploy/Caddyfile.example` describes the host Caddy proxy to `127.0.0.1:8000`.

One-time GitHub configuration uses the `production` environment, restricted to `main`. For automatic deployment, that environment must not require manual reviewers or a wait timer. Configure these repository variables and production-environment secrets:

| Kind | Name | Value |
| --- | --- | --- |
| Variable | `AWS_HOST` | Lightsail public/static IP or SSH hostname |
| Variable | `AWS_USER` | `ubuntu` |
| Variable | `AWS_DEPLOY_PATH` | `/home/ubuntu/cityreport` |
| Optional variable | `AWS_SSH_PORT` | `22` by default |
| Environment secret | `AWS_SSH_PRIVATE_KEY` | Dedicated unencrypted deployment SSH private key |
| Environment secret | `AWS_SSH_KNOWN_HOSTS` | Verified OpenSSH host-key entry for the exact host/port |

Install only the deployment public key in the server user's `~/.ssh/authorized_keys`. Obtain the host public key from the authenticated Lightsail terminal, for example `sudo cat /etc/ssh/ssh_host_ed25519_key.pub`, and prefix it with the SSH hostname/IP in the known-hosts secret. For a nondefault port, use `[host]:port`. The workflow uses strict host-key checking; it does not trust an unverified network key scan. The server must permit SSH from the GitHub runner, and the login user must have noninteractive sudo access. No AWS API access key is required. If the Lightsail public IP changes, update the host variable and its verified host-key entry.

After merging `prod` into `main`, monitor **CityReport CI**, then **CityReport CD → Deploy tested release to AWS Lightsail**. Both workflow files and `deploy/deploy-from-ci.sh` must be included in the merge. Missing deployment settings, an SSH failure, an invalid database backup or failed container health checks make CD fail visibly. The existing site is not updated merely by pushing to `prod`.

`compose.production.yaml` runs the commit-tagged images published by CD, with automatic container restarts, bounded container logs, and a persistent PostgreSQL volume. Backend and database ports are private. The frontend defaults to `127.0.0.1:8000` for a host HTTPS reverse proxy. `APP_BIND_ADDRESS` and `APP_PORT` can change this binding. Public DNS, HTTPS, and firewall rules are managed in the existing AWS/Caddy environment and were not changed during the local audit. The Compose file itself does not provide TLS.

On the server, copy `.env.production.example` to `.env.production`, set unique database and demo-account passwords, and set the release tag. The database password must be URL-safe because it is included in `DATABASE_URL`. Keep the file private, for example with `chmod 600 .env.production`. Real `.env` and `.env.*` files, `.aws/`, private `.pem` and `.key` files, the backup directory, and the deployed-tag marker are excluded from Git. Example environment templates remain trackable. Secret environment and key files are also excluded from Docker build contexts, including inside the whitelisted source directories. Gemini is optional and needs its own API key. Existing database passwords cannot be changed by simply editing the environment file.

Docker Engine and Compose must be installed on the Linux host. The server must be able to pull the published GHCR images. For private packages, authenticate Docker with an identity that has package read access. The [Docker Ubuntu installation guide](https://docs.docker.com/engine/install/ubuntu/) describes the Docker setup.

After the images have been published and the environment file is configured, run this command on the host.

```bash
bash deploy/deploy.sh sha-<full-commit-SHA>
```

Replace the example tag with the exact `sha-` tag from CD. An optional second argument selects another environment file. The script locks deployment, pulls the three images, stops application writers and backs up the running database and file volume into `backups/`. It validates the custom dump, file manifest and archive before starting the release, waiting for health checks and recording `.deployed-image-tag`. Backup failures restart the previous backend and stop replacement. A stopped database, or a missing database container for an existing release, blocks deployment. Backups require separate off-host protection and complete-set retention.

Automatic deployment transfers only `compose.production.yaml` and `deploy/deploy.sh` into `.releases/sha-<SHA>/` on the server. It uses that tested manifest while `CITYREPORT_DEPLOY_ROOT` keeps the environment file, backups, lock and successful-release marker in the existing application directory. Automatic updates set `CITYREPORT_REQUIRE_EXISTING=1`: if the production database container is missing, they stop instead of creating a fresh empty deployment. The existing `cityreport-production_postgres_data` volume and server-side Gemini configuration are preserved. No environment file, database or application secrets are uploaded from the runner. Versioned deployment bundles are retained for review; a failed health check retains the previous successful marker but does not restore database contents automatically.

A first deployment uses a new `cityreport-production_postgres_data` volume and demo records, plus the separate `cityreport-production_attachments_data` file volume. Existing local databases are not uploaded or migrated automatically. Changing release images preserves both volumes. An earlier image can run only when its schema reader is compatible; an incompatible rollback requires the matching pre-upgrade database and attachment backup set. Image tags do not reverse data changes.

The production manifest, application integration and coordinated PostgreSQL/file restore were checked locally with disposable data. CI also checks deployment syntax and Compose configuration. Target-host access, registry permissions, public HTTPS and hosted CD require verification in their environment; local implementation does not deploy to AWS. Scripts retain Linux line endings through `.gitattributes`. Local `cityreport.db` and `projektflow.db` files remain unchanged ignored runtime data, excluded from tracked source and images. Published historical versions require separate coordinated review.

## Dashboard appearance and navigation

The page structure follows the [Themesberg Figma Admin Dashboard template](https://themesberg.com/product/figma/admin-dashboard-template). The exact linked Figma node could not be inspected, so the author's published preview and dashboard examples guide the layout. The application retains its original blue and dark navy palette. Inter is hosted locally with its license in `static/fonts/LICENSE.txt`. Shared visual rules are in `static/dashboard.css`, and dashboard interactions are in `static/workspace.js`.

The desktop shell has a fixed sidebar with section icons, a report count, and links to the dashboard, reports, map, city correspondence, assistant, and audit history. The sticky header contains the 32 × 32 px **CR** logo, report search, account profile, and logout. Search covers only reports visible to the signed-in user and opens report details. It is hidden on phones. Administrator report search and status filtering remain available in the report workspace on phones.

Administrator navigation opens four independent views. **Pulpit** uses `#/admin` and shows the 14-day activity chart, recent reports, status summaries, and an administrator-only Gemini configuration indicator. **Zgłoszenia** uses `#/admin/reports` and contains the report table, filters, sorting, status and priority editors, and categories. **Mapa miasta** uses `#/admin/map` and contains the map and its controls. **Dziennik operacji** uses `#/admin/audit` and displays the latest 50 audit records returned by the backend. Only the selected view is visible. These links change routes and never navigate by scrolling.

The operations log identifies the authenticated actor by name and stable account number, or explicitly labels system actions and historical records with unknown authors. Deleted accounts retain their numeric attribution. Events store stable codes, UTC timestamps and bounded context such as report/case IDs, status, priority, department and message direction; the view translates labels, displays local time with the UTC value available, and links to related reports. New entries omit message bodies, report titles, email addresses, credentials and AI prompts. Historical details remain unchanged. Residents receive no global audit entries and cannot choose an audit author. Report/status/priority/category and city-message mutations commit together with their audit entries; an audit failure rolls back the mutation.

Audit migration 2 preserves existing rows and adds actor references and indexes. It requires schema reader 2: stop older writers before upgrading, and do not roll back to reader 1 against the upgraded database. Use the [migration runbook](MIGRATIONS.md) and a verified pre-upgrade backup if that older release is required. Regression checks cover two administrators, spoofed fields, resident denial, system/legacy attribution, deleted accounts, failed audit inserts, PostgreSQL persistence and the audit route at 320, 390 and 1440 px.

The resident page puts status summaries and the report list first, with a guide and submission button alongside. Each entire report card is a native link to its details, supporting mouse, touchscreen, keyboard Enter, and normal link behavior. Independent buttons, inputs, and other links inside a card retain their own actions. Report details separate the description and photo documentation from a case information sidebar. Submission forms group problem details, location, and photo upload with a separate action footer. City correspondence uses a combined inbox and conversation panel. The assistant has a prompt sidebar and a conversation area with its own composer. Sign-in uses a centered card.

At widths up to 1050 px, **Menu** expands section links and account controls. Enter and Space activate it. Escape closes it and restores focus. Choosing a section or opening the report form also closes it. Routes support refresh, browser back/forward, direct links, and return after login. The selected sidebar item and main heading update together. Residents cannot open administrator views.

## Responsive layout

Content is limited to 1800 px on wide monitors. Smaller screens stack the dashboard panels, inbox, assistant, and case details. At widths up to 650 px, summary cards form two columns and administrator report rows become labeled cards with visible status and priority controls. Forms use one column, inputs use 16 px text, and principal mobile actions are at least 44 px tall. Categories scroll within their panel. Long dialogs scroll internally and lock background scrolling.

Verify at 320, 390, 768, 1024, and 1440 px. Check both account roles, each administrator section, report details, resident submission, city compose, and sign-in. Confirm there is no horizontal page overflow. Check report search, empty search results, status filtering, sorting, status save, and summary updates. Check each independent administrator route, direct links, refresh, browser back/forward, keyboard navigation, Escape, and focus restoration. Reduced-motion preferences disable transitions.

## Categories

The administrator's **Kategorie** panel is read-only: it shows category names and report counts, with no category editing controls. Default names and colors are defined in `DEFAULT_CATEGORIES` in `app.py`. Every startup adds missing names to both new and existing databases, preserving existing category IDs, colors, custom categories, and report assignments. Restart the backend after adding a default, then refresh the page. Editing or removing a definition does not rename or remove an existing category or change its color.

The former **Droga i chodnik** category is migrated into separate **Droga** and **Chodnik** categories. Reports whose titles clearly mention a pavement or sidewalk move to **Chodnik**; the description is checked when the title identifies neither a road nor a sidewalk. Reports mentioning both or neither remain under **Droga**. Existing reports already assigned to either separate category are kept there. Report IDs and other report data are preserved.

| Category | Examples |
| --- | --- |
| Droga | Potholes, damaged road surfaces |
| Chodnik | Uneven paving slabs, damaged pavements |
| Oświetlenie | Broken streetlights |
| Czystość | Litter, overflowing bins, illegal dumping |
| Zieleń | Damaged trees, neglected green areas |
| Oznakowanie i sygnalizacja | Damaged signs, faulty traffic lights |
| Parkowanie | Blocked pavements, damaged parking facilities |
| Transport publiczny | Damaged stops, shelters, timetable boards |
| Infrastruktura rowerowa | Damaged cycle paths and bicycle racks |
| Mała architektura | Broken benches, bollards, public fixtures |
| Place zabaw i rekreacja | Damaged playground and outdoor exercise equipment |
| Inne | Problems outside the listed categories |

The administrator-only `POST /api/categories` endpoint remains available with a `name` and optional `color`; its permissions and behavior are unchanged.

## Administrator report sorting

In **Panel obsługi**, use **Sortuj według** above **Wszystkie zgłoszenia** to sort by date (newest or oldest first), priority (highest or lowest first), status (New to Resolved or the reverse), title, or category (A–Z or Z–A, using Polish alphabetical order). Reports with equal sort values are ordered by descending report ID. The default is newest first.

The selected order stays active when navigating within the app or saving status and priority changes; changed reports move to their new position. Refreshing the page resets sorting to newest first.

## Report locations and maps

The **Nowe zgłoszenie** (New report) dialog is up to 800 px wide and fits smaller screens with space around its edges.

In the report form, enter a street and city, click **Szukaj** (Search), and choose an address if several matches appear. You can also click the map or use **Użyj mojej lokalizacji (GPS)**. GPS requires browser permission and HTTPS or localhost. A selected point can be saved even if no nearby address is available. The form shows the nearest address in the address field and at the pin while preserving the exact coordinates you selected.

In report details, **Otwórz lokalizację na mapie** opens an interactive map inside CityReport. Close it with the close button or Esc to return to the report.

When a resident selects a photo in **Zgłoś problem w mieście**, the form shows a thumbnail preview. After submission, the uploaded photo is displayed under **Zdjęcie problemu** on the report details page. Reports without a photo show a clear empty-state message.

The administrator map includes reports from all residents. Individual pins show report status; a numbered pin groups reports at identical coordinates. Nearby points with different coordinates remain separate pins. Click a pin to open its report list, or **Pokaż wszystkie** to fit all reports. Reports without coordinates are listed below the map. Saved priorities appear in report popups.

The dashboard map is 300 px tall and sits next to category summaries on desktop. On phones these panels stack. Resize the window to check the map, controls, and markers after resizing or opening navigation.

Map tiles come from OpenStreetMap. The backend sends address searches and selected points to Photon. Set `CITYREPORT_PHOTON_URL` to use your own Photon instance.

## Saved report priorities

Every new and existing report has a saved priority: **Krytyczny** (Critical), **Wysoki** (High), **Średni** (Medium), or **Niski** (Low). API values are `critical`, `high`, `medium`, and `low`; the default is Medium.

Priorities are visible only to administrators, who can change them in the administration table or report details. Administrator report cards, map popups, and city cases also show priorities. Resident report cards and details show repair status without priority information; resident API responses omit priority fields.

To use AI, open **Asystent AI**, select **Zaproponuj priorytety**, and review the proposed levels and reasons. Each suggestion has an approval checkbox. Leave checked only the reports you agree with, then click **Zapisz wybrane** (Save selected). For example, approve reports 1 and 3 while leaving report 2 unchanged. **Zapisz wszystkie** (Save all) applies all remaining suggestions regardless of the checkboxes. Select-all and clear-all controls make longer analyses easier to review; all suggestions are initially selected.

Analysis covers all unresolved reports by default. To analyse one report, use **Zaproponuj priorytet przez AI** in its details, or type a request such as “Suggest a priority for report #17”. Explicitly selected reports may also be resolved. Questions such as “What priority does report #17 have?” read the current state without saving changes.

Analysis alone does not modify reports. Each save applies only the selected suggestions, in one transaction; unchecked reports are not changed or validated as part of that save. Saved suggestions are marked and locked. You can approve the remaining suggestions later, within the proposal's original 30-minute lifetime. Only the administrator who generated the proposal can approve it. If a selected report changed after analysis, that save is rejected as a whole without partial updates; previously approved suggestions stay saved. Changes to unchecked reports do not block approval of other reports. Retrying an approved suggestion never overwrites later manual changes. Invalid, incomplete, or unavailable AI responses never change priorities.

Saved priorities survive refreshes and application restarts. Administrators can see whether a priority is default, manual, or saved from AI, including the AI reason. Manual changes replace the previous AI reason. All changes are audited. Saving a priority does not change repair status.

## City communication: local demo

Administrators have a **Kontakt z miastem** view. Select **Nowa sprawa**, choose a resident report and city service, and write the first message. The **Kontakt ze służbami miejskimi** button in report details opens the same workflow. Each report has one city case; opening the shortcut again returns to its history.

Save follow-up messages or manually record an **Odpowiedź służb (demo)**. Cases can be reassigned to another service and moved between **Otwarta**, **W realizacji**, and **Zakończona**. These stages synchronize in both directions with report statuses **Nowe**, **W toku**, and **Rozwiązane**. The list supports search and stage filters, and correspondence survives refreshes.

This is a local demonstration: messages are not delivered to a city office, and replies do not come from an external service. Only administrators can access the view or `/api/city/` endpoints. Message authors, service history, and repair-stage changes are recorded. Deleting a report also removes its city case and messages.

## Report conversation and status history

Residents can reply from their own report details reached through **Moje zgłoszenia**. The reply form uses the shared private history and UUID retry contract; it exposes no administrative status/type controls. Drafts survive in-page navigation and failed sends, and the list return link retains its filters. Administrators see resident replies in the same chronological history with distinct author roles. Communication stays inside reports. The composer provides a private attachment/camera integration point for the attachment features; it currently sends written replies.

Administrators can respond from report details using a translated composer for messages, progress, planned/performed work, repair confirmations, problem explanations and explicit information requests. Sending text alone preserves status; an optional status change uses the same atomic history/audit and rejection-reason policy. Drafts remain in page memory when navigating between reports or retrying a failed send. Retries reuse the exact UUID and payload, including after a lost response, so a saved message is not duplicated. No draft text is stored in browser local storage. All four administrator pages remain independent.

Report details include a separate, authorized timeline of resident/administrator messages and status events. It uses chronological UTC time/ID ordering, local date display, escaped text, 50-entry pages and retryable loading feedback. Municipal-service demo correspondence remains separate and private to administrators. Existing reports receive an explicit snapshot of their state when history is enabled; it does not invent an original author or an earlier status change. Unknown legacy status text is retained. Roles are captured when writing each event and numeric authors remain attributable after account deletion. Clearing the global operations log does not erase report history.

`GET /api/reports/{id}/history?limit=50&after={event_id}` returns `events` and `next_cursor`. The default limit is 50, maximum 100; use the last returned cursor until it is null. Each read, cursor and write is scoped to the report owner or an administrator; other residents receive 404. Responses include an `attachments` metadata list, currently empty, and never embed videos/base64 evidence in this conversation API.

`POST /api/reports/{id}/messages` accepts `body` (1–4000 trimmed characters), UUID `request_id`, optional `type` and administrator-only `status` (`new`, `in_progress`, `resolved`). Retain the same request ID when retrying: the same effective payload returns the original event with `replayed: true`; a changed payload conflicts with 409. Concurrent retries are serialized per report. Residents can send only ordinary `message` entries and cannot choose an author, role, time or administrative status. Administrator types are `message`, `progress`, `work_planned`, `work_completed`, `repair_confirmed`, `rejection_explanation` and `information_request`. Types describe the written statement; they never change status implicitly. Formal rejected status/reason rules and the message composer interfaces are separate follow-up features. Nonempty attachment payloads require the later authorized-upload API.

Messages update report activity. A combined message/status operation, city-case synchronization, history and actor-aware audit commit atomically; failures roll back all changes. The global audit stores IDs and event metadata without message bodies. Existing status editors and city settings also append report history. Migration 3 preserves existing report/photo/account data and requires schema reader 3; stop older writers before upgrading and use a verified pre-upgrade backup for an incompatible older release. Tests use synthetic SQLite/PostgreSQL data for permissions, spoofed fields, pagination, simultaneous retries, rollback, migration/restart preservation and the timeline at 320, 390, 768 and 1440 px.

## AI chatbot test reports

To add a repeatable set of 150 fictional reports to the existing database:

```powershell
python dev.py seed-chat-reports
```

The set covers all 12 configured default categories, with 70 New, 40 In progress, and 40 Resolved reports. It contains 30 groups of four related reports plus 30 distinct issues in the same categories, so similarity checks cannot rely on category alone. Descriptions include urgent hazards, routine maintenance, and minor cosmetic issues. Dates span roughly three months; Kraków addresses and map positions are illustrative, not claims about real incidents. Reports have no photos and start with the default Medium priority so you can review the AI's own suggestions.

Titles carry markers **[TEST AI 001]** through **[TEST AI 150]**. The first existing resident account owns the reports. Existing reports, accounts, categories, and city correspondence are preserved. Running the command again adds only missing markers and keeps edits to existing test entries, including saved AI priorities. Dataset definitions are in `chat_report_fixtures.py`; creation is recorded in the audit log.

Refresh the application and open **Asystent AI**. Try **Zaproponuj priorytety**, or questions such as “Podsumuj zgłoszenia według kategorii i statusu”, “Które nierozwiązane zgłoszenia stwarzają zagrożenie dla dzieci?” and “Pokaż podobne nierozwiązane zgłoszenia i zaproponuj priorytety”.

## Development cleanup commands

Run these commands from the project directory:

| Action | Command |
| --- | --- |
| Delete report 7 and its photo | `python dev.py delete-report 7` |
| Delete all reports and their photos | `python dev.py delete-all-reports` |
| Delete audit entry 12 | `python dev.py delete-log-entry 12` |
| Clear the audit log | `python dev.py clear-log` |

Replace the example ID with the report number from the dashboard or the entry number from the audit log. Report deletion is audited and preserves accounts and categories. Audit cleanup permanently removes the selected log entries. Refresh the page after running a command.

## Sign-in

On the sign-in page, choose **Utwórz konto** (Create account) to register with a name, email address, password, and repeated password. New passwords must contain 8–128 characters, an uppercase letter, a lowercase letter, a decimal digit, and a punctuation character or symbol such as `%`, `@`, or `!`. Spaces alone do not satisfy the special-character requirement. A live checklist shows the requirements, and the backend enforces them even when the form is bypassed. Existing accounts can continue signing in with their saved passwords.

Names must contain 1–100 characters and email addresses at most 254 characters. After submitting registration, both new and existing addresses receive the same neutral confirmation and return to the sign-in form with the entered email. Enter your password to sign in; if you already have an account, use its existing password. New accounts always receive the resident role and initially have no reports. The form clears password fields after an accepted request and preserves report deep links through explicit sign-in.

Both registration password fields have independent **Pokaż** / **Ukryj** (Show / Hide) buttons, usable by mouse, touch or keyboard. Passwords start hidden; switching between sign-in and registration clears and hides them again. Showing a password preserves its value, validation and password-manager autocomplete.

The public `POST /api/register` endpoint accepts `name`, `email`, and `password`. Names are trimmed and repeated whitespace is collapsed; emails are trimmed and converted to lowercase. Valid requests for a new or existing email both return HTTP 202 with the same `message` body, content length and cache policy, without an identity, redirect or session cookie. Invalid fields return HTTP 400 independently of whether the address exists. Registration neither replaces existing credentials/roles nor switches an active session. Submitted role fields cannot grant administrator access.

Every valid registration performs the same PBKDF2 hashing work before the database decision. The normalized existence check and insert share the database admission lock introduced in #13, preventing concurrent case-variant duplicates while preserving legacy mixed-case account records. Only a genuinely new account is created/audited. These controls protect the public registration response; normal sign-in still succeeds for valid credentials and returns a generic error for invalid credentials. Email ownership verification and its verification/resend flow remain tracked separately in #35. That verification gate is also needed to close indirect signup-then-login probing: this intermediate version still creates usable password accounts. No email delivery is claimed by this registration confirmation.

Verify registration on desktop and at 320–390 px. Check password visibility with touch, mouse and Tab/Enter/Space, password requirements and confirmation, identical new/duplicate-email feedback, cleared passwords after acceptance, explicit sign-in, an empty personal report list, logout and subsequent sign-in. Check report deep-link preservation and that submission errors retain the draft for retry. API tests compare response bodies/headers and hashing work, preserve existing credentials/sessions, and exercise normalized duplicate races; `docker/verify.py` repeats the registration contract and race checks through Nginx against PostgreSQL. The verification/resend routes remain unavailable and return the same anonymous denial for known and unknown addresses until #35 implements that flow.

Local development seeds these demo accounts. Public login HTML and JavaScript do not display or prefill their email addresses or passwords. The email field uses a generic example. Removing these hints does not remove or disable the accounts.

| Role | Email | Password |
| --- | --- | --- |
| Resident | [jan@cityreport.local](mailto:jan@cityreport.local) | CityReport123! |
| Administrator | [anna@cityreport.local](mailto:anna@cityreport.local) | CityReportAdmin123! |

Enter credentials manually on the login page. Residents see their own reports, and administrators can access all reports, city communication, and AI. **Wyloguj się** ends the session. Sessions expire after 12 hours.

Passwords use PBKDF2 hashes and sessions use HttpOnly cookies. Startup adds passwords to existing demo accounts and preserves their reports. Before the first initialization of demo passwords, you can set `CITYREPORT_RESIDENT_PASSWORD` and `CITYREPORT_ADMIN_PASSWORD`. Changing those variables later does not overwrite saved passwords. Use unique production passwords before first initialization. Default credentials remain documented here for local development only.

## Gemini chat and photo analysis

The production key must remain server-side in the ignored `.env.production` file. After review and approval, enter it privately in an interactive SSH terminal on the server using the helper below. It preserves database passwords and release settings, atomically writes the environment file with permissions `0600`, and does not restart or deploy containers. Never pass the key as a command argument or put it in frontend files or GitHub.

```bash
python3 deploy/configure_gemini.py
```

An optional `--env-file` selects another private environment file, and `--model` changes the model. Updating the file alone does not update the running container. After the approved release is deployed, apply it using that deployed SHA tag, preserving the database service and volume.

```bash
export IMAGE_TAG="$(cat .deployed-image-tag)"
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml up --detach --no-deps --force-recreate --no-build --pull never --wait backend
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml exec -T backend python dev.py check-gemini
docker compose --project-name cityreport-production --env-file .env.production -f compose.production.yaml exec -T backend python dev.py check-gemini-photo
```

The text and photo checks make live Gemini requests but create no reports. The photo check uses a built-in valid test PNG by default. For meaningful image-content verification, pass `--image /path/to/photo.jpg` with a photo available inside the backend container. This sends that image to Gemini. A configured key indicator confirms presence only and cannot establish that the key, model permissions, quota, and outbound network are working.

Administrators can check `GET /api/ai/status`, which returns only a configuration flag and the model. It never returns the key, and residents receive HTTP 403. The dashboard displays this status. Photo-analysis failures remain visible inside the submission form while preserving the draft and selected photograph.

Production activation and live provider verification remain pending until the key is entered privately after approval. Automated photo regressions mock the provider and verify image forwarding, generated descriptions, stored photographs, and failure handling without contacting Google.

Administrator chat, priority suggestions, similarity analysis and photo descriptions use one Google Gemini model. The default model is `gemini-3.5-flash-lite`. To select another Gemini model that supports image input and structured output, set `GEMINI_MODEL` before starting CityReport. The backend calls Google's [OpenAI-compatible Gemini API](https://ai.google.dev/gemini-api/docs/openai).

Create a key in [Google AI Studio](https://aistudio.google.com/apikey). Stop any running CityReport server. In PowerShell, enter the key at the hidden prompt and start the backend in the same terminal:

```powershell
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'GEMINI_API_KEY' -AsSecureString)).Password
python app.py
```

Open **Asystent AI** and ask about an existing report number. The reply shows the configured model and links to reports it mentions. The backend sends the current report snapshot, the question and recent conversation history to Google. A missing key produces a setup message in chat.

When a resident selects **Zaproponuj opis ze zdjęcia** or submits a photo with an empty description, the backend sends the photo to Google Gemini. Submitting a photo with a written description skips automatic analysis. Photo requests use the same `GEMINI_API_KEY` and `GEMINI_MODEL` as chat.

## Administrator AI assistant

Open **Asystent AI** while signed in as an administrator. The chat is hidden from residents. Requests to `/api/ai/chat` return 401 without a session and 403 for resident accounts.

Ask “Czego dotyczy zgłoszenie #1?” using an existing report number. When a reply mentions that number, a link below the answer shows the report title and status. Select it to open the report, then use **← Asystent AI** to return to the conversation.

The browser sends `"ui": "a2ui"` to `POST /api/ai/chat`. Each successful response contains an `a2ui` array with one complete surface from the CityReport catalog (`urn:cityreport:chat:v1`). The backend builds Markdown replies, report links, report maps and interactive priority reviews from the model answer and the current report snapshot. API clients can omit `ui` to receive the original text or analysis response. [A2UI v0.9.1 protocol](https://a2ui.org/specification/v0.9.1-a2ui/)

Select **Pokaż mapę zgłoszeń**, type “Pokaż mapę zgłoszeń” / “Show reports on the map”, or request specific reports, for example “Pokaż zgłoszenie #1 na mapie”. The assistant returns a `ReportMap` A2UI component with the interactive map and report list displayed immediately inside the conversation. The map and conversation panel have additional vertical space. Report cards below the map show titles, addresses, statuses and priorities, with links to details; reports without valid coordinates appear in their own visible list. Markers at the same coordinates are grouped, with links to report details in their popups. **Dopasuj widok** fits all selected locations, and **Mapa miasta** opens the full city map. Empty selections and tile-loading failures have explicit messages. Maps use only saved coordinates; the assistant does not infer locations from addresses. Map requests use a fresh database snapshot without calling Gemini, so they also work without its API key. They still require an administrator session and internet access for OpenStreetMap tiles.

The assistant map adapts to the available height inside the scrollable conversation, including when the mobile heading or composer wraps. It keeps a minimum height of 340 px and a maximum of 420 px. At 320 px width, the map fits within the conversation without clipping its controls; the report lists remain scrollable below it. The existing 320/390/1440 px containment, marker, popup-link, navigation and cleanup regressions remain unchanged.

API clients can explicitly send `mode: "map"` with `message` and an optional `report_ids` list of 1–100 unique existing positive IDs. Without an explicit selection, map requests include all reports, including resolved ones. Unknown or invalid IDs return HTTP 400. Without `ui: "a2ui"`, map responses contain `answer` and a `map_reports` array with only map display fields. Map responses return `mode: "map"` and `model: null`; resetting the conversation disposes its maps.

Each question receives a fresh SQLite snapshot containing report IDs, titles, descriptions, addresses, coordinates, categories, saved priorities, statuses, and dates. Photos, password hashes, and sessions are excluded. The model receives the last six conversation exchanges; the current snapshot takes precedence over older discussion. Single-report priority analysis receives only the selected report.

Use a suggested question or type your own, such as “Czego dotyczą nowe zgłoszenia?”, “Co opisano w zgłoszeniu #1?” or “Które problemy warto obsłużyć najpierw?”. Approve suggested priorities with **Zapisz wybrane** or **Zapisz wszystkie**. **Nowa rozmowa** resets browser conversation history. Refreshing clears the history and keeps saved priorities. If Gemini is unavailable, the chat shows an error and lets you retry. All report descriptions must fit the model’s context window. The application does not silently omit reports.

### Structured priority and similarity analysis

**Zaproponuj priorytety** uses `/api/ai/chat` with `mode: "prioritize"` and requests [JSON Schema structured output](https://ai.google.dev/gemini-api/docs/structured-output) through `response_format`. By default it analyses unresolved reports. An explicit selection can include resolved reports. The analysis contains a `summary` and a `reports` array with `id`, `priority` (`critical`, `high`, `medium`, `low`), and a short Polish `reason`. The backend checks the structure and text lengths, requires one valid result per selected report and rejects incomplete responses, duplicates, unknown IDs, or invalid levels as a whole (HTTP 502).

Results are enriched with the title, category, address and status from the database and shown as colour-coded cards from Critical to Low. Missing metadata has fallback labels, and the cards insert AI text using `textContent`. Approve a subset with **Zapisz wybrane**, or all remaining suggestions with **Zapisz wszystkie**. The server accepts only report IDs belonging to its validated proposal; selected saves use `/api/ai/priorities/apply-selected`, which requires an explicit, nonempty selection. The older `/api/ai/priorities/apply` endpoint still supports applying all remaining suggestions. If there are no reports to analyse, the model is not called. An analysis without suggestions has no save controls; unchecking every result disables Save selected while Save all remains available.

Typed requests such as “Pokaż podobne zgłoszenia i dodaj im priorytety” or “give me only simular reports and add priorityes for them” automatically select `similar` mode on the same endpoint. Other assignment requests select `prioritize`. Ordinary explanations and questions remain conversational. The browser chooses the cards using the mode returned by the backend.

Similarity analysis uses unresolved reports and must be supported by their descriptions. Category alone is insufficient. Descriptions without at least two words of three letters are excluded. Each result includes a priority, mutual `similar_to` references, and `evidence` copied from its own description. The backend verifies IDs, mutual relationships, and quoted evidence. The cards show the related report IDs and the quoted evidence. If there are no supported matches, the assistant returns an empty list with an explanation. These checks validate evidence origin; administrators still review the model's judgement. Priorities for the returned matching reports can be saved with the same approval button.

Ordinary questions and prompts return text without a required JSON Schema. The backend unwraps JSON-wrapped text before rendering. The local DOM renderer supports Markdown tables, emphasis, headings, lists, quotes, code, and links without extra dependencies. Wide tables and code scroll horizontally. Raw HTML appears as text, images are not loaded, and links are restricted to HTTP, HTTPS, and email. User messages stay plain text. Analysis results stay in conversation history as readable text for follow-up questions. Gemini connection, quota, and authentication failures return Polish messages (HTTP 503) without exposing upstream error bodies or API keys. An expired app session (HTTP 401) returns the user to sign-in.

## Verification

The complete regression suite covers Python API/unit tests and browser checks. The browser cases run the application against a temporary database with synthetic photos, mocked Gemini responses, and mocked map tiles. They do not use production accounts, production data, or a real API key. Browser checks cover independent administrator routes at 320, 390, and 1440 px, history and refresh, login deep links, role restrictions, mouse/touch/keyboard card activation, independent card buttons, photo description success/failure, and assistant maps with grouped markers, missing locations, tile failures and cleanup.

In a Python 3.13 environment, install and run the browser checks separately.

```powershell
python -m pip install -r requirements.txt playwright==1.60.0
python -m playwright install chromium
python tests/browser_checks.py
```

CI installs Chromium system dependencies as well. Optional `CITYREPORT_SCREENSHOT_DIR` saves administrator-view screenshots from the synthetic browser fixtures for review. `CITYREPORT_BROWSER_ARTIFACTS` records fixture screenshots and Playwright traces; CI uploads them when browser checks fail. Assertions wait for actual UI and image readiness without disabling Content Security Policy.

Run the tests for permissions, context freshness and error handling without a live model. They cover malformed JSON, missing results, unknown report IDs, all priority levels, empty results and authorization failures.

```powershell
python -m unittest discover -s tests -v
```

Browser checks:

1. Submit a resident report with a location and optional photo. Verify that it opens on the in-app map.
2. Change its priority manually as an administrator and refresh to confirm persistence. Sign in as the resident and verify that report cards and details still show repair status without priority information, and that report API responses omit priority fields.
3. Set the Gemini key, start `python app.py`, sign in as an administrator and open **Asystent AI**. Select **Zaproponuj priorytety** and check the order and reasons. Generate three AI suggestions, approve only the first and third, and verify the second report remains unchanged. Then approve the remaining suggestion or use Save all, and check persistence.
4. Change a selected report after analysis and verify that its save is rejected without partial updates. Change only an unchecked report and verify it does not block saving other suggestions.
5. Ask an ordinary question such as “Co opisano w zgłoszeniu #1?” and then ask about the previous analysis. Both replies should be conversational.
6. Check report cards, map popups, AI cards, and the city conversation view at a narrow viewport such as 390 px.
7. In the report form, add a photo and select **Zaproponuj opis ze zdjęcia**. Check the photo suggestion from Gemini, then ask a chat question and check the Gemini model name beside the answer.
8. In **Asystent AI**, select **Pokaż mapę zgłoszeń** and verify that the taller map and report lists appear automatically without expanding anything. Check mouse, touch and keyboard controls, grouped markers, report-detail links and return navigation at 320, 390 and 1440 px. Request one existing report by number. Check missing coordinates, unavailable tiles, an empty database and map cleanup after **Nowa rozmowa**. Map requests should also work without a Gemini key.
8. Start the backend without a Gemini key and verify the chat setup message. Restart with the key and retry the analysis.
9. Type “give me only simular reports and add priorityes for them”. Check that each matched report shows its priority, related IDs and quoted evidence. When the descriptions provide insufficient evidence, expect an explanation and an empty list.
10. In **Wszystkie zgłoszenia**, check both directions for each sort field. Change a status or priority while sorting by that field and confirm the correct report is updated and moves to its new position. Check the sorting control at 390 px and verify that report links still open the correct details.
11. Open **Zgłoś problem** and check that the category selector includes the configured default categories, with separate **Droga** and **Chodnik** options. Submit a report in each and verify its label in report details and the administrator's read-only category list. Restart the backend and check that categories are not duplicated, the old **Droga i chodnik** option is absent, and migrated reports keep their IDs and content.

Static assets have versioned URLs and require cache revalidation. Restart the backend and refresh the browser after updates.

## Demonstration walkthrough

1. Sign in as a resident and select **Zgłoś problem**.
2. Add a photo and location. To review a Gemini suggestion before submitting, select **Zaproponuj opis ze zdjęcia** and edit the result if needed. You can also write your own description or submit the photo with an empty description for automatic generation.
3. Open the submitted report in your list and check its repair status.
4. Sign in as an administrator, update the repair status and inspect the entry in `audit_log`.
5. Change a priority manually, then open **Asystent AI**, review its proposals and save the selected priorities. Refresh to confirm the saved values.
6. Create a local city case and record a demo reply or repair update.
7. Sign back in as the resident. Confirm that report cards and details show the repair status and that resident API responses omit priority fields.

## Implemented features

Residents submit reports and track their repair status. Administrators have access to all reports, statuses, saved priorities, categories, maps, the audit log and local city-service correspondence. The backend uses REST endpoints and a relational SQLite database. Gemini suggests editable photo descriptions and handles administrator chat and report analysis.

## Local audit and security controls

The audit findings and complete changed-file inventory are in [AUDIT.md](AUDIT.md). Only local files and isolated test services were changed. Git and GitHub writes, production deployment, and live AWS changes remain under the user's control.

Published versions of `cityreport.db` and `projektflow.db` were inventoried privately for issue #15. Both database files are removed from tracked source; existing local working copies remain intact. Historical cleanup remains a separate owner action. Application startup and synthetic source fixtures replace the need to ship these runtime files. See [database source safeguards and owner steps](SECURITY_DATA.md). The clean-checkout CI guard (`python scripts/check_source_tree.py`) rejects database/backup filenames, recognized database content hidden under another extension, common compressed exports and local `codex.md` coordination files. It does not read Git metadata or change inspected files. Ignoring a file does not remove existing tracking or old published copies.

For a development checkout containing legitimate ignored databases, use the owner-exported NUL-separated path manifest described in that guide instead of scanning the whole working directory. `python -m unittest discover -s tests -p test_source_guard.py -v` checks the guard with synthetic fixtures. An optional owner-enabled `.githooks/pre-commit` blocks local commits of these paths; CI independently checks clean committed source before installing dependencies. `codex.md` stays local and is excluded from Docker and validation snapshots. Private review files and snapshots must stay outside committed/published artifacts.

Docker contexts explicitly exclude database snapshots, sidecars, compressed backups and local coordination files even inside permitted source directories. Run `python docker/verify_context.py` with Docker available to test those exclusions using synthetic files; CI runs the same check. Local validation snapshots omit these runtime filenames and `codex.md`, then run the same source guard. Signature inspection is bounded and is not a complete detector for arbitrary encodings, encrypted archives or personal data written into ordinary source text.

New photographs must be valid JPEG, PNG, WebP or GIF images, at most 8 MiB and 25 megapixels. Pillow verifies actual content and declared MIME type before storage or Gemini forwarding. Existing photographs and database rows are preserved. The frontend rejects unsupported or oversized files while keeping the description draft. Reports require a title of 1–160 characters, a description of 1–6000 characters (or a photo for Gemini generation), an address of 1–250 characters, and an existing category. Category names are limited to 80 characters and colors to `#RRGGBB`. Status updates require an existing report and a supported status.

JSON bodies are limited to 12 MiB. Browser POST requests with a different Origin are rejected, and cookie-authenticated requests still require JSON. Production cookies use Secure, HttpOnly and SameSite=Strict; local HTTP remains available. Nginx preserves the forwarded Host port for same-origin validation behind Caddy. CSP, framing and MIME headers and static-file restrictions apply without exposing keys. Database connections close after requests.

CD accepts only successful, same-repository push runs on main. Existing SHA tags are compared to the tested image IDs before any publication: matching tags are reused and conflicting tags stop the job. A successful old run cannot move the main convenience tags backwards after main changes. Non-main/PR image-export skips are intentional. Historical missing-artifact failures must be distinguished from the current main-only configuration.

Container builds install available OS security updates. The backend uses Python 3.13 on Alpine 3.25 and removes pip and unused build tools after installing requirements. PostgreSQL stays on major version 17 with the same production project, storage path and volume identity. The fresh 14 December 2026 review found no known OS or Python findings in all three candidate images; the Debian backend baseline still had 47 high package findings across 11 advisories. This local result does not establish that production is patched. See [current image assessment and verification](IMAGE_SECURITY.md).

Hosted and local CI scan the exact tested image IDs before exporting release images. The checksum-verified Trivy 0.77.0 scanner checks OS and Python packages without ignoring unfixed findings. High/critical findings, missing inventories, stale databases, unreviewed/expired Alpine branches and scan errors block release. Full reports and a digest-linked summary retain all severities; hosted artifacts are retained for 14 days. The separate pip-audit check remains enabled.

The custom-format PostgreSQL archive was restored into a separate disposable database and compared with its source. A rollback to a previous SHA changes application images only and cannot undo schema or data changes. Keep verified backups outside the server using existing storage and retain the previous SHA. The active AWS volume, Caddy configuration, firewall, live Gemini credentials and backup retention still require owner review. Never use volume-removal commands against the production project.

## Reproduce the complete CI pipeline locally

From the project directory in PowerShell, with Docker Desktop running Linux containers:

```powershell
powershell -NoProfile -File .\scripts\validate-local-ci.ps1
```

The default validation runs two fresh Ubuntu 24.04 environments. It uses Python 3.13.18 and Node.js 24.24.0 pinned in `.python-version` and `.node-version`, Playwright 1.60.0 with headless Chromium and Linux dependencies, and actionlint 1.7.12. CI reads the same SDK version files. The toolchain image may reuse its build layers; project packages and browsers are installed without a shared package cache in each new runner, and all three application images are rebuilt with `--no-cache --pull` in separate disposable Docker engines.

The launcher copies an allowlisted snapshot without `.git`, private environments, keys, existing databases, Python caches, virtual environments or other local artifacts. It checks source credential patterns and fingerprints any existing local SQLite databases. The test engines use unique isolated networks, mount no host Docker socket or application volumes, and publish no host ports. Docker must support privileged Linux containers for these temporary engines. The command downloads public tooling/dependencies and stores sizeable image archives and browser traces locally; it does not deploy, publish images or perform Git/GitHub operations.

Each pipeline checks dependency advisories, all Python tests, JavaScript and Bash syntax, the complete browser suite, workflow linting, Compose configurations, build-context exclusions, fresh image builds, health checks and PostgreSQL/Nginx integration. It exports and imports the exact three-image release archive, checks 48 release-condition combinations, validates both legacy and OCI image identity, and creates only local SHA-format test tags. The test SHA comes from the snapshot manifest; it is not represented as a real commit or published release.

Clean run 1 additionally executes ten consecutive complete browser suites as separate Python processes, with no automatic retries. Each test has its own temporary database, server and provider state. Browser requests permit only the fixture server and mocked map tiles; Gemini/location responses are mocked. Unexpected external traffic, JavaScript errors, unhandled rejections, server exceptions and leaked database connections fail the tests. Report-card interactions wait for fonts and use normal locator actionability for scrolling, mouse and touch; no forced clicks or CSP bypass are used.

Browser diagnostics contain screenshots, Playwright traces, console/error JSON and test logs from synthetic fixtures only. A separate diagnostic self-test intentionally fails one synthetic case, then requires its artifacts and complete cleanup; this is separate from the required application suites. A real failure still fails validation. Artifacts, installed dependency versions, the source manifest and PASS markers are under `.artifacts/local-ci/<run-id>/`. Review per-stage logs when a run fails; failed or interrupted runs do not count toward acceptance.

`-CleanRuns` and `-BrowserRuns` can change the number of repeated environments/suites; their defaults are 2 and 10. `-SnapshotOnly` creates just the sanitized source snapshot. These options do not skip any cases inside the normal full browser suite. The current CI repair report is [CI_VALIDATION.md](CI_VALIDATION.md).

Verified on 14 December 2026: both clean pipelines passed (109 Python tests and 12 browser tests each), plus ten consecutive additional 12-test browser suites. The exact results, preservation checks and remaining verification limits are in [CI_VALIDATION.md](CI_VALIDATION.md).

## Email delivery

An encrypted, persistent outbox supports bounded asynchronous SMTP delivery, TLS, retries, event deduplication and restart recovery. Delivery stays disabled until an approved existing/free sender and private credentials are configured; no paid service is assumed. The operator must supply the SMTP host, authorized sender and encryption key. See [email configuration and queue semantics](EMAIL.md). `python dev.py mail-status` reports safe configuration/counts; `python dev.py mail-drain --limit 10` processes a bounded configured batch. Migration 8 preserves existing data. Automated tests use synthetic recipients and mocked transports only.

New resident accounts require email confirmation before login. Existing accounts and sessions are explicitly grandfathered by migration 9. Six-digit single-use codes expire after 600 seconds, allow five failed attempts and have a 60-second resend cooldown (`CITYREPORT_VERIFY_TTL`, `CITYREPORT_VERIFY_ATTEMPTS`, `CITYREPORT_VERIFY_COOLDOWN`). Challenges store account-bound HMAC digests; queued emails are encrypted and cleared after delivery/expiry. Login and registration provide a pl/en/uk code form. Delivery remains unavailable until SMTP and the encryption key are configured as documented in [EMAIL.md](EMAIL.md).

Administrator responses, status changes, resolutions, rejections and information requests queue one localized owner email. Combined message/status changes share one event key. Emails contain the report title/number, status and an authenticated history link from `CITYREPORT_PUBLIC_URL`; they never grant access or contain session tokens. HTML titles are escaped; private message bodies remain in the application. Notifications honor the owner language, verification state and report-email preference when configured. Delivery uses the encrypted outbox; an action rollback queues nothing. Set a trusted HTTPS public origin before enabling SMTP.

Operator recovery reconstructs a committed notification with `python dev.py mail-requeue-event --event 123 --key recovery-1`; repeating the same key is idempotent. See [EMAIL.md](EMAIL.md).

Releases now require the trusted HTTPS `CITYREPORT_PUBLIC_URL`: login HTML, backend `/api/ready` and the anonymous session boundary must pass before the success marker advances. `/health` remains Nginx liveness only. All three SHA images and coordinated database/attachment backups are checked before replacement. Failure freezes writers and attempts only a compatible previous application release using its saved Compose manifest; it never restores database contents or removes volumes. Failure and rollback outcomes are recorded in `.deploy-audit.log`. See [recovery procedures](RECOVERY.md).

Deployment now keeps a private atomic stage/outcome ledger, quarantines failed SHAs and provides an optional bounded boot-recovery oneshot. Recovery uses the previous exact compatible application release under the same server lock. Explicit operator retries, retention and installation are described in [RECOVERY.md](RECOVERY.md); no boot service is installed automatically.

Current validation policy batches local checks after feature groups: `powershell -NoProfile -File scripts/validate-local-ci.ps1` defaults to one clean pipeline and one complete browser suite. Add `-BrowserRuns 1` for the two complete runs required in hosted CI. CI also requires pinned workflow lint, FFmpeg media coverage, fresh images/PostgreSQL and exact archive import/identity gates. Historical test counts describe their dated snapshots, not the current backlog. See [CI_VALIDATION.md](CI_VALIDATION.md).

Appearance supports light, dark and system modes on login and authenticated routes. Migration 10 stores the validated account preference; a local enum mirror is applied by a blocking CSP-compatible head script before styles. The signed-in account wins over the guest mirror; system mode follows OS changes. Semantic tokens cover app controls, previews and map controls while preserving uploaded media. Preferences use the own-account `/api/preferences` and `/api/preferences/theme` endpoints. Theme/browser contrast verification is part of the final interface group.

Password changes require the verified signed-in account and its current local password. `/api/account/password` validates the existing 8-128 character policy, rejects target IDs, atomically updates the hash, revokes every old session and rotates the current session cookie. Incorrect proof leaves credentials/sessions unchanged. Dedicated IP/account security limits default to five requests/minute (`CITYREPORT_RATE_SECURITY`). Localized password controls are available from the account toolbar and settings. External-only accounts cannot create a password using an email address as proof; password reset by email is outside this feature.

Five independent report-email switches default on: responses, status changes, resolutions, rejections and information requests. Migration 11 requires reader 11 so old writers cannot ignore opt-outs. Partial Boolean updates use `/api/preferences/report-emails` and affect only the authenticated account. Combined-event precedence is information request, resolution, rejection, status, response; exactly one class is evaluated at enqueue time. Preference changes affect future events; existing queued emails retain their eligibility. Verification/security mail bypasses optional switches. Localized controls preserve changes after save errors.

A dedicated `#/settings` destination is available in both role-aware navigations and supports direct links, refresh and browser history. The own-account `/api/account` endpoint exposes only existing name/email/role, verification and local-password availability. Settings compose the persisted password, five email switches, appearance and language APIs, plus server-side logout. Report conversations and list query state remain under My reports. No address, date of birth or phone number is collected.

Google sign-in and explicit linking use server-side authorization code, state/nonce, PKCE and signature/issuer/audience/time checks. A separate five-minute Lax browser-binding cookie handles the callback; normal sessions remain Strict. Existing email collisions require password sign-in and deliberate reauthenticated linking. No identity/password/role is overwritten from an email match. Backend-only client credentials and an independent OAuth encryption key are required; live provider configuration remains pending. See [GOOGLE_AUTH.md](GOOGLE_AUTH.md). The original issue 3 passkey request remains tracked in [FOLLOW_UPS.md](FOLLOW_UPS.md) and is not claimed complete.

[ACCESSIBILITY.md](ACCESSIBILITY.md) records the automated language/theme/viewport matrix and the remaining screen-reader and physical-device acceptance checks. Legacy surfaces and status colors follow the active palette; mobile buttons have a 44-pixel minimum height.
Release authorization expectations and required regression suites are recorded in [RELEASE_SECURITY.md](RELEASE_SECURITY.md). Operational checks remain pending until supported by release-specific evidence.
[PERFORMANCE.md](PERFORMANCE.md) documents bounded report pages, revision-aware pagination, global dashboard/search queries, AI context limits, Docker memory budgets and synthetic PostgreSQL measurements. Stored report content remains unchanged.

Photo validation, analysis and submission errors remain visible inside the report form and are announced as alerts. PostgreSQL mail-worker polling uses the driver transaction boundary without a duplicate BEGIN. Keep CITYREPORT_MAIL_KEY stable and set CITYREPORT_PUBLIC_URL to the trusted origin before enabling report mail. Email password recovery is available from the login screen. See PASSWORD_RECOVERY.md.

Password recovery uses 256-bit single-use tokens, a 15-minute expiry, encrypted security mail, neutral request responses, IP/account limits (CITYREPORT_RATE_RECOVERY, default 5 per minute), and session revocation. Migration 14 adds a recovery table without changing existing accounts. Repeated registration now queues verification for existing unverified accounts after the resend cooldown, preserving their passwords. Successful prod CI pushes retain tested image archives; CD remains unchanged and does not deploy prod pushes.

Google callbacks use a token-free completion document to establish same-origin navigation before using the Strict session cookie. Exact configured callback origins are checked before sign-in/linking; localhost and 127.0.0.1 are distinct cookie scopes. Safe diagnostics log only allowlisted failure stages/results. Issued-at/not-before checks allow two seconds of clock skew; expiration remains strict. New verified Google identities create verified residents without local passwords or email codes; existing email matches require explicit password-authenticated linking. See [GOOGLE_AUTH.md](GOOGLE_AUTH.md).
