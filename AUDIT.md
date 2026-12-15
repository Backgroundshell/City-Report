# CityReport audit — 14 December 2026

This audit changed local files and isolated test services only. GitHub inspection was read-only and explicitly authorized. No Git commands, index/history changes, branch operations, pull-request changes, registry publication, production deployment, AWS changes, or contributor/co-author attribution were performed. Existing application databases were fingerprinted before and after the audit. No production credentials were requested or used.

## Findings and disposition

| Severity | Finding | Disposition |
| --- | --- | --- |
| Critical, scanner rating | The database image's bundled Go-based `gosu` binary included a critical advisory and other high advisories. This is a dependency finding, not evidence that the site was exploited. | Removed the binary and changed the single PostgreSQL entrypoint privilege-drop call to Alpine `su-exec`. Fresh initialization, health checks and PostgreSQL backup/restore passed. The final database scan reports no vulnerabilities. |
| High | Category colors were interpolated directly into HTML style attributes and accepted arbitrary strings at the category endpoint. | Validate new colors as `#RRGGBB` and sanitize legacy values when rendering, without rewriting stored data. Literal report markup and invalid colors have browser regression coverage. |
| High | Uploads accepted unverified content/MIME declarations and had no decoded image or pixel bounds. | Pillow verifies raster content, MIME agreement, decoding, an 8 MiB byte limit and a 25-megapixel limit before storage or AI forwarding. SVG, external image URLs and malformed files are rejected. Existing photos are unchanged. |
| High, remaining | Backend OS packages still have 11 distinct high advisories affecting 47 package entries after available vendor updates. | No fixed version is listed in the scan database and no upgrade remains available from the configured stable repositories. Do not interpret the audit as a clean security bill of health. Review upstream fixes and exposure before approving a release. No advisories were suppressed. |
| Medium, remaining | The public `main` tree includes `cityreport.db` and `projektflow.db`. Database snapshots can contain sensitive application data. | Added ignore rules for future SQLite snapshots and sidecar files. Existing local databases were preserved. No public database contents were downloaded. The owner must review those files and manage any removal from GitHub/current tracking/history; ignore rules cannot remove already tracked files. |
| High/medium, scanner ratings | Backend build-tool/vendor dependencies and frontend OS packages had published fixes. | Install OS security updates during builds and remove unused pip/build tools from the backend runtime after dependency installation. Final Python requirements and Leaflet advisory queries return no known advisories; final frontend scan is clean. |
| Medium | SHA tags could be overwritten by a rerun with different image contents; an older successful run could move `main` convenience tags backwards. | Preflight every existing SHA image against tested image IDs before any push. Reuse identical SHA tags, fail on conflicts or registry permission errors, and update convenience tags only while the release SHA is the current `main` head. Mocked publication tests exercise all three services, ordering, conflicts, permissions and stale runs. |
| Medium | The deployment helper skipped backups for stopped databases and did not verify archive readability. | Stop before container replacement for stopped/missing existing databases, failed/empty/unreadable backups. Validate `pg_dump -Fc` output with `pg_restore --list`. Preserve the previous release marker when health checks fail. |
| Medium | Production session cookies lacked `Secure`. | Enable Secure cookies explicitly in production Compose, retaining HttpOnly and SameSite=Strict. Local HTTP remains usable. Login, expiry, logout and revocation tests pass. |
| Medium | Request framing, body size, report field types/limits, category existence and status values were insufficiently validated. Invalid requests could interrupt handling or persist invalid records. Database exception text was returned to clients. | Bound JSON bodies at 12 MiB; validate framing, types, lengths, IDs and allowed statuses; return controlled errors without database internals. Invalid submissions leave records unchanged. |
| Medium | A large report-detail ID was passed as text to PostgreSQL, causing integer-cast failure and HTTP 502 instead of 404. This was reproduced in the isolated PostgreSQL stack. | Convert route IDs to bounded integers before the parameterized query. SQLite and PostgreSQL boundary regressions require 404 for zero, nonexistent large and out-of-range IDs. |
| Medium | A deferred heading-focus callback could steal focus from a report link before keyboard Enter after browser back navigation. The failure reproduced locally with CI's Playwright 1.60.0. | Set heading focus synchronously during route changes. Mouse, touch, keyboard, history, refresh and independent card controls pass in Windows and Linux browser regressions. |
| Low | Static responses lacked consistent security/MIME headers and direct serving allowed sensitive extensions/dotfiles if accidentally placed under the public directory. | Add CSP, framing, MIME and referrer headers; restrict static files in both Python and Nginx. Preserve the forwarded Host port so same-origin POST validation works behind Caddy and with local mapped ports. |
| Medium | The Docker context whitelist could include SQLite snapshots or dumps inside otherwise permitted static/docker directories. | Explicitly exclude databases, sidecars, dumps and nested repository metadata. A synthetic context export runs locally and in CI to verify that these files cannot enter an image. |
| Low | Browser tests could check image dimensions before decoding; failure diagnostics were not retained. | Use readiness assertions compatible with CSP and await image completion. Record fixture screenshots/traces and upload them when CI browser checks fail. No CSP bypass or weakened assertions were added. |
| Low | Some database connections relied on garbage collection; cancelled static downloads produced server tracebacks. | Close request connections explicitly and handle client disconnects. Add disconnect regression coverage and correct static MIME types. |

Explicit Origin checks were added as defense in depth alongside the existing JSON-only POST and SameSite protections. No successful SQL-injection path was identified in the reviewed parameterized queries. Isolated tests verify quoted text as literal data, report ownership, rejected role escalation, session expiry/revocation, unsupported uploads, authorization failures and safe text rendering. These tests are not a claim of exhaustive penetration testing.

## GitHub evidence

- [PR #6](https://github.com/Backgroundshell/City-Report/pull/6) is open from `prod` into `main`. The repository default branch is `main`.
- [PR CI run 49201062863](https://github.com/Backgroundshell/City-Report/actions/runs/49201062863) failed in the browser-regression step. Its Docker job was skipped because the prerequisite job failed. The exact remote traceback remains unavailable: unauthenticated log download returns HTTP 403, and no traceback was supplied. The matching local keyboard failure is fixed, but a fresh GitHub run must confirm the remote result.
- [Successful prod push run 49200987520](https://github.com/Backgroundshell/City-Report/actions/runs/49200987520) intentionally skipped release-image export/upload. Non-main pushes and PRs must not publish releases.
- [Historical CD run 49194589015](https://github.com/Backgroundshell/City-Report/actions/runs/49194589015) failed because `docker-images-9f2db8711cfb59da657ede4d53137aac9a07ecc7` was absent from its source `prod` CI run. Current branch/event guards prevent this mismatch; the latest main release succeeded. This historical failure was not treated as a new failure of the current main-only configuration.
- [Main CI 49195149909](https://github.com/Backgroundshell/City-Report/actions/runs/49195149909) produced the correct SHA-named image artifact, and [CD 49195329254](https://github.com/Backgroundshell/City-Report/actions/runs/49195329254) published it successfully.

Read-only GHCR manifest checks confirmed all three public images for `sha-a4f88932874253cfafff2c1631e9a96b608a3a7c`. At audit time each `main` tag matched its corresponding SHA digest:

| Image suffix | Published manifest digest |
| --- | --- |
| frontend | `sha256:c2f7d9d2c19b1dda865aa9bd7acdad73f8a788ea71631bca03e2327aaccf50a5` |
| backend | `sha256:719e7d3cc798d18a16224074fd042d0dd3a0969ed90591340d5eb44d82a24112` |
| database | `sha256:7ebab0afee14d43d42203dd79e3afa8f02bfff80b7c288056fc285f5019fbc8b` |

This does not establish which release is currently running on AWS. No remote reruns, settings changes, pushes or publication were performed.

## Validation

- 105 Python regression tests pass in Linux with Python 3.13, including all shell-based deployment/publication cases. No Linux tests are skipped.
- 10 Chromium browser regressions pass on Windows and Linux using Playwright 1.60.0, including 320/390/1440 px administrator layouts, dedicated views, browser history, refresh, deep links, permissions, card interactions, registration and photo success/failure.
- All three Docker images build; isolated PostgreSQL/Nginx integration checks pass for authentication, registration, report CRUD, priorities, city messages, rollback, logout, forwarded Host ports and sensitive-path denial.
- PostgreSQL custom-format backup, archive validation and restore are verified in a separate disposable database. Complete rows, including a real photo fixture, users, categories and audit records are compared with the source.
- Workflow actionlint, application JavaScript syntax, Bash deployment syntax and local/CI/production Compose validation pass.
- Release condition scenarios reject failed CI, PR events, non-main branches, foreign repositories and manual runs. Existing successful-main push gates and SHA-based artifacts remain in place.
- Production backend/database ports remain unpublished; the frontend binds to loopback. Gemini credentials remain backend-only. Production cookie flags and persistent volume identity are checked from resolved Compose configuration without displaying credentials.
- `deploy/Caddyfile.example` passes Caddy validation. The active AWS Caddy configuration, live HTTPS and AWS firewall were not changed or independently inspected.
- Local credential-pattern checks find no supported key/token/private-key patterns in project source. Environment/private-key exclusion rules and a synthetic Docker build-context export are checked. The Git index, tracked-file status and repository history were not inspected.
- pip-audit reports no known advisories for the resolved Python requirements. OSV reports none for bundled Leaflet 1.9.4. Trivy results are retained without suppressions; backend OS findings remain as described above. Alpine 3.25 lifecycle metadata is not yet present in the scanner's EOL list, so no complete lifecycle claim is made for that base.

Screenshots, browser traces, source/database fingerprints, GitHub metadata, dependency reports, synthetic backup and full image-vulnerability JSON are in `.artifacts/audit/`. These are local review artifacts, excluded by existing ignore rules. Docker Scout was unavailable without login; free Trivy was used instead. No paid service or real Gemini request was introduced.

## Modified project files

| File | Change |
| --- | --- |
| `.github/workflows/ci.yml` | Dependency advisory gate and browser failure artifacts |
| `.dockerignore` | Exclude database snapshots, sidecars, dumps and nested repository metadata |
| `.github/workflows/cd.yml` | Immutable SHA checks, registry-error handling, stale-main protection |
| `.gitignore` | Include the new security regression file; exclude future SQLite snapshots and sidecars |
| `Dockerfile.backend` | OS updates, image validation module, remove runtime build tools |
| `Dockerfile.frontend` | OS package updates |
| `Dockerfile.database` | OS updates and replace vulnerable privilege-drop helper |
| `compose.production.yaml` | Enable Secure cookies; preserve storage and private ports |
| `app.py` | Validation, Origin checks, session flags, headers, connection cleanup, static serving |
| `validation.py` | Verified and bounded photo/text/color/identifier validation |
| `requirements.txt` | Pin Pillow 13.0.0 for image decoding/verification |
| `static/app.js` | Safe category colors, navigation focus, upload checks and AI-button state |
| `deploy/deploy.sh` | Fail closed on unavailable databases and invalid backups |
| `deploy/Caddyfile.example` | Reviewable configuration compatible with host Caddy |
| `docker/nginx.conf` | Security headers, body limits, Host port forwarding, sensitive-path denial |
| `docker/verify.py` | Proxy-origin and security-header integration coverage |
| `docker/verify_context.py` | Synthetic context-export regression for sensitive-file exclusions |
| `tests/test_auth.py` | Use valid photo fixtures while retaining existing assertions |
| `tests/test_deployment.py` | Backup guards and immutable publication scenarios |
| `tests/test_security.py` | Isolated defensive boundary/session/upload/validation tests |
| `tests/browser_checks.py` | Focus/readiness regressions, registration, safe rendering, upload/missing-key cases and traces |
| `README.md` | English configuration, deployment, security and verification instructions |
| `README.pl.md` | Matching Polish documentation |
| `AUDIT.md` | This report and complete finding/file inventory |

No database schema migration was added. Existing `cityreport.db` and `projektflow.db` contents are unchanged. Production Compose retains project `cityreport-production`, volume `cityreport-production_postgres_data`, PostgreSQL major version 17 and mount `/var/lib/postgresql/data`. Existing local services were not restarted; temporary audit services use their own project and disposable storage.

## Remaining blockers and owner actions

1. Review the 11 remaining high backend OS advisories and upstream package fixes before release approval. Source fixes and zero Python package advisories do not eliminate these OS findings.
2. Review the two publicly published SQLite snapshots. If they contain real user information or credentials, preserve private copies and manage GitHub removal/history cleanup yourself; rotate any credentials actually exposed. No local or remote database was deleted during this audit.
3. Review and push the changes yourself, without attribution/co-author metadata. Confirm PR #6's exact traceback if available, then require a fresh CI run before merging. Only a successful push to `main` may publish release images. Do not rerun an old `prod` publication workflow to create a release.
4. Before any approved deployment, verify the live project/volume identity, current SHA, database backup and restore plan, AWS firewall and active Caddy configuration. Do not replace a live volume or copy this example Caddyfile over an existing configuration blindly.
5. Enter the Gemini key privately on the server after approval using the documented helper. Recreate only the approved backend release, then run the documented text and photo checks. Live key validity, provider quota, model access and network availability were not tested.
6. After an approved deployment, verify the four administrator routes, resident photo flow, Secure cookies over HTTPS and health checks on the actual site. No live credentials are needed in GitHub or the frontend.

No deployment was performed and no production data was deleted. Git/GitHub writes and all deployment decisions remain with the owner.

## Container scan details

Trivy 0.77.0 scanned local images. These are package/advisory matches, not a count of demonstrated exploitable paths. No findings were ignored.

| Image | Before | Final | Final critical/high/medium/low/unknown |
| --- | ---: | ---: | --- |
| backend | 256 | 190 | 0/47/59/68/16 |
| frontend | 4 | 0 | 0/0/0/0/0 |
| database | 66 | 0 | 0/0/0/0/0 |

All remaining package findings are in the backend OS. None lists a fixed vendor version. The 11 distinct high advisories are:

| Advisory | Affected packages |
| --- | --- |
| [CVE-2025-69720](https://avd.aquasec.com/nvd/cve-2025-69720) | libncursesw6, libtinfo6, ncurses-base, ncurses-bin |
| [CVE-2026-119373](https://avd.aquasec.com/nvd/cve-2026-119373) | libsqlite3-0 |
| [CVE-2026-119374](https://avd.aquasec.com/nvd/cve-2026-119374) | libsqlite3-0 |
| [CVE-2026-119379](https://avd.aquasec.com/nvd/cve-2026-119379) | libsqlite3-0 |
| [CVE-2026-16742](https://avd.aquasec.com/nvd/cve-2026-16742) | libsystemd0, libudev1 |
| [CVE-2026-54369](https://avd.aquasec.com/nvd/cve-2026-54369) | libacl1 |
| [CVE-2026-76642](https://avd.aquasec.com/nvd/cve-2026-76642) | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
| [CVE-2026-78408](https://avd.aquasec.com/nvd/cve-2026-78408) | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
| [CVE-2026-78409](https://avd.aquasec.com/nvd/cve-2026-78409) | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
| [CVE-2026-78410](https://avd.aquasec.com/nvd/cve-2026-78410) | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux |
| [CVE-2026-9538](https://avd.aquasec.com/nvd/cve-2026-9538) | perl-base |

The full remaining findings, including lower and unknown severities, are in the local [backend scan JSON](.artifacts/audit/backend-final-vulnerabilities.json). The frontend and database scan JSON files are in the same directory. Re-scan after upstream updates; a clean requirements audit cannot resolve OS advisories.

## Issue #15: database source safeguards

Published current/history versions of the two known database paths were inventoried read-only in a restricted private directory outside the repository. Only aggregate schema/data-class information is recorded in the private summary; no raw rows, hashes, tokens, photographs or sensitive assessment evidence are copied into public source documentation. Manual content classification and any credential-reuse decision remain owner work. The inventory covers reachable `main`/`prod` path histories, not every deleted ref, rename, fork or cached copy.

The new clean-checkout source guard rejects database artifacts, recognizable renamed/compressed exports and local `codex.md` coordination state. It runs in CI before dependency installation and in sanitized local validation. Expanded ignore/build-context rules protect backups, sidecars and coordination files. An optional owner-enabled pre-commit hook reuses the same guard; it is not installed into Git metadata by the assistant. Synthetic guard tests and database-free application fixtures validate these controls.

Both database paths are removed from tracked source in this change, while the existing working database files remain unchanged. The issue-only branch and worktree isolate these changes from other work; the owner authorized review, selective staging and a local commit. No shared-checkout switch, production data change, push or history rewrite is included. Manual data classification and any historical cleanup remain separate owner actions. See [SECURITY_DATA.md](SECURITY_DATA.md) for owner guidance and coverage limits. Earlier audit sections describe their original review and predate this source cleanup.

## Issue #16: fresh candidate image assessment

Fresh pulled/uncached builds and a freshly downloaded Trivy 0.77.0 vulnerability database reproduce the Debian backend baseline: 190 OS package findings, including the same 47 high matches across 11 advisories. Python requirements have no known findings in the separate pip-audit check. The backend candidate uses official Python 3.13 on Alpine 3.25 with available package updates; application dependency pins, PostgreSQL major version, production configuration and data volumes are unchanged.

All three freshly built candidates currently have zero known OS/Python scanner findings at every reported severity. No advisory, severity or unfixed finding is ignored. [IMAGE_SECURITY.md](IMAGE_SECURITY.md) records immutable image identities, scanner/database versions and fingerprint, upstream status, runtime relevance, evidence locations and reassessment limits. This current candidate review supersedes the earlier backend residual counts for these exact image identities; earlier audit sections remain historical evidence. It does not establish which image is running in production.

Hosted and sanitized local CI now scan the exact tested local image IDs before release export. The pinned scanner archive is checksum-verified. Full JSON evidence retains all findings; high/critical matches, stale databases, missing package inventories, identity mismatches and scan errors block release. Existing dependency auditing and tests are retained. The candidate passed 169 Linux Python tests, 13 native Alpine security tests and isolated PostgreSQL/Nginx integration; no production data, local application database or volume was changed. No registry publication or deployment was performed.

Trivy 0.77.0 predates the Alpine 3.25 EOL catalog entry. Current vendor support and the populated release advisory feed were checked separately, and the fresh vulnerability database contains the release namespace. The release gate now enforces independently verified Alpine support deadlines and rejects new unreviewed branches; scanner warnings remain in the evidence. Reassess the catalog gap by 21 December 2026 or before release, whichever comes first; see the linked current assessment.
