# CityReport — CI repair and validation

Status: the evidence below records the 14 December 2026 baseline only. Backlog changes on 15 December require fresh grouped verification; historical counts are not current coverage.

Current policy: hosted CI runs two complete browser processes without retry masking; local development defaults to one clean pipeline and one browser process (`-CleanRuns 1 -BrowserRuns 0`). Use `-BrowserRuns 1` for the hosted-equivalent two-process acceptance gate. Larger repetitions are opt-in. Feature-group checks are batched at the owner request. Both paths retain strict assertions, failure diagnostics and isolated synthetic storage.

Hosted gates now include pinned actionlint, FFmpeg-backed media checks, fresh three-image builds, PostgreSQL/Nginx integration, exact archive/identity and publication guard checks on every event. Only successful current-main push releases can publish. SMTP remains disabled; provider tests inject fakes. The two jobs are bounded at 25 minutes each. No hosted run, publication or deployment has been triggered by this implementation.

## Reproduced causes and corrections

1. The supplied CI #10 traceback fails in the report-card keyboard case after browser back navigation, with the detail paragraph remaining hidden. Restoring the historical deferred heading-focus callback in an isolated Ubuntu snapshot reproducibly moved focus to `#title` before Enter activated the link. The existing local synchronous-focus correction passes the deterministic new regression. This was a controlled recreation of the historical callback, not a checkout of commit 9863239; Git access is prohibited.
2. The supplied warnings describe unclosed SQLite connections. The earlier local application cleanup already addresses request connections. Ten remaining test-fixture transaction contexts now close their connections explicitly. The CI warning-ignore option has been removed. Browser regressions capture resource warnings and fail on leaks.
3. Absolute viewport coordinates in the card test did not ensure that the description was on screen or that fonts had finished moving the layout. Card-body actions now wait for fonts and use normal locator scrolling/actionability. An additional regression starts the card below a 300-pixel viewport, exercising both mouse and touchscreen activation without forced clicks.
4. Browser tests shared a database and mutable provider state, and their cleanup/diagnostics could stop after the first capture exception. Each case now owns its database, HTTP server and provider state. Cleanup is registered immediately, request threads finish before patches disappear, and screenshot/trace/error collection runs on failures. Console, JS exceptions, unhandled rejections, unexpected external requests, server errors and resource leaks are retained and checked. Unexpected external traffic is blocked rather than silently used.
5. A preliminary Windows launcher attempt treated Docker stderr as a terminating PowerShell error. Native process handling now checks real exit codes, drains both output streams and completes fixture cleanup. That attempt is not an acceptance pass.
6. A preliminary artifact verifier compared a Docker 29 OCI image/index ID to a configuration ID. A local export/inspect probe reproduced that incorrect assertion. Strict format-specific checks now support both legacy configuration IDs and OCI descriptors, including blob hash verification. Four synthetic archive regressions pass. The affected preliminary pipeline was stopped and does not count as a clean pass.
7. An interrupted outer launcher left the earlier second private Docker engine running after its inner pipeline finished. The continuation verified that it had no test containers or host application mounts, saved its logs, and removed only that engine and its unique network. Because the earlier snapshot predated final launcher/safeguard changes, it repeated both complete pipelines and ten browser suites against the current source. The final launcher writes root PASS only after cleanup and protected-database checks; its complete lifecycle now passes.

## Validation environment and command

```powershell
powershell -NoProfile -File .\scripts\validate-local-ci.ps1
```

Ubuntu 24.04, Python 3.13.18, Node.js 24.24.0, Playwright 1.60.0, Chromium 148.0.7778.96 (revision 1223), actionlint 1.7.12 and isolated Docker 29.8.2 engines. SDK versions are pinned in `.python-version` and `.node-version`, which CI also reads. Clean source snapshots exclude metadata, environments, keys, databases and machine caches. Each runner installs project/browser dependencies afresh and builds all application images with `--no-cache --pull` in its own empty Docker daemon.

Current acceptance artifacts: `.artifacts/local-ci/20261214-052506-c5e45604/`. Raw outer log: `.artifacts/local-ci-final-acceptance.log`.

The earlier `20261214-045709-8f307949` sequence completed both inner pipelines and ten browser suites, but its outer process stopped before final engine cleanup. The continuation inspected and removed that empty validation engine and its network. Its source snapshot also predates the final launcher PASS-marker placement and VCS-metadata safeguards. The current sequence repeats the full acceptance criteria against the final source; the earlier sequence is retained as supporting evidence only.

## Acceptance results

The launcher exited with code 0. Root `result.txt` and both `clean-N/result.txt` contain PASS. Executable sources were checked against the 78-file sanitized snapshot at validation time; subsequent cleanup changed documentation only. Retained results are in [acceptance-summary.json](.artifacts/local-ci/20261214-052506-c5e45604/acceptance-summary.json).

| Clean environment | Python suite | Normal browser suite | Completed stages | Result |
| --- | --- | --- | ---: | --- |
| 1 | 109/109 in 35.336 s | 12/12 in 38.046 s | 33 | PASS |
| 2 | 109/109 in 63.047 s | 12/12 in 93.740 s | 23 | PASS |

There were no skipped Linux Python cases, resource warnings, failed required suites or automatic retries. The first pipeline's stage count includes ten additional browser-suite processes; the second runs the same complete base pipeline in a fresh private Docker engine.

| Validation stage | Clean 1 | Clean 2 |
| --- | --- | --- |
| Fresh requirements, pip-audit and Playwright/Chromium installation | PASS | PASS |
| Python dependency advisory audit | PASS: no known advisories | PASS: no known advisories |
| JavaScript, Bash deployment syntax and actionlint on both workflows | PASS | PASS |
| Local/CI and production Compose configuration | PASS | PASS |
| Synthetic secret/database build-context exclusions | PASS | PASS |
| Three fresh application-image builds with `--no-cache --pull` | PASS | PASS |
| Three-container startup and health checks | PASS | PASS |
| PostgreSQL/Nginx integration | PASS | PASS |
| Exact three-image archive export, removal, import and identity | PASS | PASS |
| All 48 release-condition combinations and local SHA-tag identity | PASS | PASS |
| Diagnostic failure-artifact/fixture-cleanup self-test | PASS | PASS |
| Fixture stack, private Docker engine and network cleanup | PASS | PASS |

Integration verifies frontend access, authentication, report creation/readback, coordinates, priorities, city messages, rollback, logout, resident registration, duplicate-email handling, forwarded Host ports, same-origin login, response headers, report-ID boundaries and sensitive-resource denial.

The ten consecutive full browser suites ran as separate Python processes in clean environment 1:

| Repetition | Cases passed | Seconds | Result |
| --- | --- | ---: | --- |
| 1 | 12/12 | 39.478 | PASS |
| 2 | 12/12 | 38.595 | PASS |
| 3 | 12/12 | 37.630 | PASS |
| 4 | 12/12 | 39.928 | PASS |
| 5 | 12/12 | 37.877 | PASS |
| 6 | 12/12 | 36.637 | PASS |
| 7 | 12/12 | 67.403 | PASS |
| 8 | 12/12 | 85.593 | PASS |
| 9 | 12/12 | 73.020 | PASS |
| 10 | 12/12 | 78.690 | PASS |

Together with both normal browser suites, this is 144 successful application-browser test executions. The 146 per-case error JSON files (including two separate diagnostic probes) contain no page exceptions, unhandled rejections, unexpected external requests, server exceptions, resource leaks or diagnostic-capture errors. Console output is retained, including expected synthetic HTTP error responses.

Each diagnostic probe intentionally fails exactly one synthetic assertion, then requires its screenshot, readable trace, error JSON and complete HTTP-server/temporary-database cleanup. These two expected probe failures are separate from the required application suites, and both probe commands exit successfully only after checking those conditions. No real test failure is suppressed.

Both image archives were rechecked locally for exactly the expected three service tags and valid OCI descriptor hashes. Synthetic unit tests also cover legacy configuration identities, OCI identities distinct from configuration IDs, corrupt descriptor blobs and missing service images. Archive SHA-256 fingerprints are:

- Clean 1: `52c2bbfec1dc3a6702567da3b93097379078906fc3c8efa5e860aeba6e77b329` (219,119,104 bytes).
- Clean 2: `e7d5f409c81ca9029537cf6870e12894c29f690be53a4fdd3374b06aa9df4afd` (219,119,104 bytes).

The same archive is used for export/import checks in each environment; imported images and local SHA-format tags retain their tested identities. No registry is contacted by the release verifier. Raw evidence includes per-stage logs, installed requirements, screenshots, traces, error JSON, Docker logs, archives and the result summary under `.artifacts/local-ci/20261214-052506-c5e45604/`. The full outer log is `.artifacts/local-ci-final-acceptance.log`.

## Modified files for this CI repair

- `.python-version`, `.node-version`
- `.github/workflows/ci.yml`, `.gitignore`
- `tests/browser_checks.py`, `tests/test_auth.py`, `tests/test_ci_validation.py`
- `docker/ci/Dockerfile`, `docker/ci/run.sh`, `docker/ci/verify_release.py`, `docker/ci/probe_diagnostics.py`
- `scripts/validate-local-ci.ps1`
- `README.md`, `README.pl.md`, `CI_VALIDATION.md`

## Continuation review and evidence checks

The continuation reviewed the handoff and original supplied request, application request/authentication handling, SQLite/PostgreSQL adapter, validation, priorities, city correspondence, location lookup, Gemini/A2UI responses, frontend navigation/report/photo/map/chat flows, responsive layout rules, test fixtures, CI/CD workflows, Dockerfiles/Compose/Nginx, deployment helpers and the local validation launcher. Existing audit changes remain in place; this continuation has not changed application behavior or weakened assertions.

The validation snapshot contained 78 files. Python test discovery comprises 52 authentication/AI tests, 16 priority tests, 6 city-correspondence tests, 18 deployment/publication tests, 13 security-boundary tests and 4 archive-identity tests (109 total). Linux runs all of them, including Bash-dependent cases that intentionally require Linux. Both HTML pages have unique element IDs and existing local script/stylesheet references: 115 IDs/17 references in the application and 18 IDs/3 references in the login page. Root Python files parse, and the PowerShell launcher passes the PowerShell parser.

The final evidence check verified saved source hashes, executable-source equality, exact stage order, individual test counts/results, all browser error JSON, preserved database hashes, original healthy application-container IDs and absence of temporary validation engines/networks. Saved `acceptance-summary.json` retains the test results, archive identities and preservation checks. Temporary documentation copies and one-off documentation/evidence helpers were subsequently removed, along with their manifest entries; executable snapshots, test logs, traces and archives remain.

Historical reproduction evidence is `.artifacts/ci-reproduction.log`: the historical callback fails with `Route callback stole link focus: title`, and restoring synchronous focus passes. The supplied failure was `test_report_card_mouse_touch_keyboard_and_independent_button`, width 1440, waiting for visible `#detail-description` after keyboard Enter. The supplied log also contained unclosed SQLite `ResourceWarning` messages. No linked GitHub page was accessed to obtain that evidence.

## Preservation, restrictions and remaining limits

Both existing SQLite databases match the original audit baseline byte for byte:

| File | SHA-256 |
| --- | --- |
| `cityreport.db` | `e726b1226179ade8fd87687447ac53d33f0f4ed17050a8777cd2175365240fe2` |
| `projektflow.db` | `034a933eacfdd1ffc1c4cecf96a62b67560abd60f860acb00c01aa2edfcceda9` |

The three existing application containers retain their original IDs and start times and remain healthy. PostgreSQL still mounts `cityreport_postgres_data` at `/var/lib/postgresql/data`. No application container was stopped/recreated and no existing data volume was mounted in the validation environments. All validation runners, private engines and unique networks are removed; the three existing application containers are the only remaining containers. Evidence artifacts and the reusable tool image are intentionally retained locally.

The existing application focus fix, production Compose and preceding audit changes are preserved. The continuation changed documentation and used local evidence-verification helpers; it required no further application/test implementation change. The file inventory above covers the complete CI repair; [AUDIT.md](AUDIT.md) separately inventories the earlier application/security changes.

Before discovering the handoff's absolute restriction, the continuation agent ran one read-only `git status --short`. No subsequent Git command, GitHub access, repository mutation, remote modification, push, deployment or contributor/co-author attribution was performed during continuation. The user retains control of all Git/GitHub operations.

No reproducible local CI failure remains in the required acceptance sequence. This is local Linux evidence, not execution on a GitHub-hosted runner. Actual Actions/service integration, registry publication/pull behavior, live AWS/Caddy/firewall/HTTPS configuration and real Gemini key/model/quota remain unverified; remote publication and deployment were prohibited. A fresh hosted CI run remains an owner action after local review.

The previous audit's 11 distinct high backend OS advisories (47 high package findings) and publicly published SQLite snapshots remain owner-review items documented in [AUDIT.md](AUDIT.md). This continuation did not repeat the OS-image scanner or repository/public-data inspection. Passing the Python requirements audit does not resolve those separate OS findings or establish production readiness.

## Subsequent automatic deployment update

After the baseline validation above, CD was extended to deploy successful current-main releases to the existing AWS Lightsail instance over pinned SSH. Publication remains main-only, and deployment requires successful publication. The environment is restricted to main with no manual reviewer or wait timer. Production SSH secrets were encrypted and configured in GitHub; no private key was committed.

Ten additional deployment regressions bring the current Python suite to 119 cases. All 119 passed in Ubuntu/Python 3.13 in 71.823 seconds; actionlint, Bash syntax and all 48 release-condition combinations also passed. The conditions now validate both publication and deployment guards. New cases cover SSH input validation, strict host-key options, failed transfer/deployment propagation, temporary key cleanup, existing-database enforcement, stable backup/marker paths, concurrent-deployment exclusion and stale-main suppression. Browser/application behavior was unchanged; the earlier two full pipelines and browser repetitions remain baseline evidence rather than a claim that those long runs were repeated for this follow-up.

A subsequent focused run passed all 28 deployment tests after strengthening the rejected-host-key regression. Read-only checks on the actual Lightsail host confirmed SSH identity, AMD64, Docker Compose, GHCR read access for all three images, public HTTPS health, three healthy containers and the original `cityreport-production_postgres_data:/var/lib/postgresql/data` mount. The server still runs its previous successful SHA. The first hosted automatic deployment will occur after the workflow is merged into main and its CI succeeds; it has not been executed during setup.
