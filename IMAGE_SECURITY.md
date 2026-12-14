# Candidate image security assessment

## Review of 14 December 2026

Fresh pulled, uncached builds were assessed with Trivy 0.77.0. No advisory, severity, package class or unfixed finding was excluded. The Debian backend baseline still reports 190 package findings, including 47 high findings across the 11 advisories documented in `AUDIT.md`. Python requirements have no known findings in the separate pip-audit check.

The candidate backend changes from `python:3.13-slim` to the official `python:3.13-alpine3.25` image and applies available Alpine updates. Application requirements and Python major/minor remain unchanged. The frontend and PostgreSQL Dockerfiles are unchanged and were freshly rebuilt with their existing update steps. The candidate results are:

| Candidate | Immutable local manifest digest | Critical/high/medium/low/unknown |
| --- | --- | --- |
| Backend | `sha256:c9f541aec53194ddeefca64b29b94852be0edd490608253a57c55af3d1d20b85` | 0/0/0/0/0 |
| Frontend | `sha256:01a664badeffc5fb6b2ddc5ee4645d8ac6d3e05cfd053e116f6f1fd5421e977e` | 0/0/0/0/0 |
| PostgreSQL | `sha256:20a88229f84381c0567c96dc6cac750125153e35742c96f42ad421a92c45b6b2` | 0/0/0/0/0 |

These are local candidate identities, not registry publication or deployment claims. The scan summary records the Docker image ID, manifest digest when supplied by Docker, repository digests, architecture and report SHA-256 separately. On Docker engines where the image ID is a configuration digest, it is not presented as a registry manifest digest. Hosted CI also records the full source SHA. This uncommitted local candidate has no new source commit SHA yet.

The freshly downloaded vulnerability database has schema version 2, `UpdatedAt` `2026-12-14T13:06:27.776142387Z`, and SHA-256 `7f6115ba2997f213338e22ba445d7b6bb5e205c0035ab5c6ece230b8d8c28050`. Detailed build metadata, raw reports, database metadata/fingerprint and logs are retained locally under `.artifacts/issue16` in the original development checkout. CI retains each revision's image-security artifact for 14 days. Never include runtime databases or private review evidence in these artifacts.

## Upstream status and runtime relevance

The current [Debian SQLite advisory](https://security-tracker.debian.org/tracker/CVE-2026-119373) still lists stable trixie as vulnerable, with fixes in newer releases. The [systemd advisory](https://security-tracker.debian.org/tracker/CVE-2026-16742) similarly lists trixie as vulnerable and identifies the homed privilege boundary. Mixing unstable Debian packages into a stable runtime was avoided. These sources explain vendor status; the current scans establish which package matches occur in each candidate.

The old findings involve ncurses, SQLite, systemd/udev libraries, ACL, util-linux/login/mount and Perl. The new image uses Alpine's package inventory and patched SQLite 3.54.1. The application uses parameterized SQL and does not expose arbitrary SQL or FTS5 search. Production uses PostgreSQL, and the backend runs a single unprivileged Python process as UID 10001, not a homed service. These observations inform reachability assessment; they were not used to suppress scanner results or accept unresolved high findings.

Trivy 0.77.0 warns that Alpine 3.25 is missing from its bundled EOL catalog. The current [Alpine lifecycle table](https://alpinelinux.org/releases/) confirms main-branch support through 1 November 2028; the [3.25 security feed](https://secdb.alpinelinux.org/v3.25/main.json) is populated, and the fresh scanner database contains that release namespace. This warning is retained in the logs. The gate supplements the catalog with verified support deadlines for Alpine 3.24/3.25 and rejects unreviewed future branches or expired support. Recheck this catalog gap by 21 December 2026 or before release, whichever comes first.

Zero known matches is limited to this scanner, database, platform and image contents. It does not prove absence of exploitable defects or establish the state of a running production release. Rescan before every release and at least weekly while a candidate awaits release. New high/critical findings block export until remediated and rescanned; none remains in these candidates, and no risk exception or ignore list was added.

## Repeatable checks

On Linux x86_64 with Docker, Python 3.11+ and network access to the official scanner release/database:

```bash
docker compose -p cityreport-security -f compose.yaml -f compose.ci.yaml build --pull --no-cache
bash scripts/install-trivy.sh .artifacts/tools
python scripts/scan_images.py --trivy .artifacts/tools/trivy \
  --output-dir .artifacts/image-security-review \
  --image backend=cityreport-security-backend:latest \
  --image frontend=cityreport-security-frontend:latest \
  --image database=cityreport-security-database:latest
```

Use a new/empty output directory for each assessment; earlier reports are preserved. Windows can use the official Trivy 0.77.0 executable through `--trivy`; the bundled installer explicitly supports Linux x86_64 only. It verifies the official release archive against a pinned SHA-256 before installation. It is not installed into production images.

The checker resolves tags to immutable local image IDs, refreshes the database once, then scans every image with the same database. It records the database fingerprint and retains all severities, including unknown and unfixed findings. Caller `TRIVY_*` settings and project ignore/config files cannot filter these scans. Missing inventories, expired databases or scanner failures return failure; high/critical matches return failure after preserving every completed image report. Neither this checker nor its installer calls Git.

Hosted CI runs these checks on the tested images before saving the exact release archive. A failed check prevents normal successful-CI publication/deployment gates; evidence upload still runs on failure. The sanitized local CI pipeline uses the same installer/checker. Existing pip-audit, unit, browser, context, integration and release-policy checks remain enabled.

## Compatibility and data preservation

The candidate runs Python 3.13.18, Pillow 13.0.0, psycopg 3.2.13 and SQLite 3.54.1, with OpenSSL 3.5.10 and a populated CA trust store. The native Alpine security suite passed all 13 cases, including image decoding and upload limits. All 169 Linux Python tests and isolated PostgreSQL/Nginx integration passed. The checksum-verified Linux scanner installer was exercised successfully.

No application schema, PostgreSQL major version 17, production Compose project, named volume or mount path changes are included. Integration used a newly created issue-specific test volume and removed only that disposable stack. Existing application databases, production services and volumes were not opened or modified. Build-context and image checks exclude secrets, runtime snapshots and local coordination files.

The independent #17 assistant-map browser failure remains tracked separately. This issue does not change browser assertions or claim a successful hosted/full browser pipeline before that fix is integrated. No image was pushed or deployed.
