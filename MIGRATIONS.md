# Migration and restore contract

Migration 6 adds private attachment ownership/quota metadata and requires reader
6. Blob files live in a separate persistent volume. From this release onward,
database-only backups cannot represent a complete application restore; preserve
the matching attachment manifest and file archive described in [ATTACHMENTS.md](ATTACHMENTS.md).

Migration 5 adds `reports.status_version` without rewriting report/history/photo
data. It requires schema reader 5: older applications do not enforce rejection
reasons or optimistic status versions and must not run as writers after this
upgrade. Rejection explanations use the existing report-history body field;
earlier migration callbacks/checksums are unchanged. Restore a verified full
pre-upgrade backup before attempting an incompatible older release.

CityReport applies ordered, append-only feature migrations through `database.migrate()`
before serving HTTP requests. `schema_migrations` records version, unique name,
SHA-256 definition checksum, minimum compatible reader version and UTC application
time. `app.migration_registry()` is the release manifest. Version 1 adopts the
existing users, reports, photos, priorities, sessions, city correspondence and
resource-control tables without replacing their data.

SQLite obtains `BEGIN IMMEDIATE`; PostgreSQL obtains a transaction-scoped advisory
lock before creating any table. PostgreSQL lock acquisition is bounded to 30 seconds.
All pending DDL/data migrations, ledger inserts and startup initialization commit
together. A failure rolls back the batch and stops startup. A second startup waits
for the first and then sees its committed ledger. Existing configured categories,
legacy column reconciliation and missing demo password initialization retain their
idempotent behavior inside that same transaction; an empty report list is not reseeded
when users already exist.

## Authoring a feature migration

Append a contiguous `database.Migration(version, name, apply, minimum_reader)` to
the manifest. Keep schema/data changes in that feature's migration function.
Callbacks receive `execute`/`executemany` access and cannot commit, roll back or use
`executescript`, which can implicitly commit SQLite transactions. Use ordinary
transactional statements and bound data parameters. Do not edit an applied function
or its declared dependencies: checksum drift stops startup. For generated/packaged
callbacks without inspectable source, supply a reviewed explicit SHA-256 checksum.
The framework hashes the migration function and explicitly declared dependency
functions; it does not discover mutable global/helper dependencies automatically.

Use expand/contract changes. Add optional columns/tables first and choose the oldest
reader version actually tested against them. A release can start against a newer
contiguous schema only when every applied migration permits its reader version.
A contract migration must raise `minimum_reader`; older versioned releases then
refuse startup before initialization changes data. Missing, reordered or redefined
history also fails closed. Never mark a breaking change compatible just to make a
rollback pass. Store future messages, attachments, receipts, verification, outbox
and preferences through their own appended migrations rather than modifying the
legacy baseline.

The historical application predating this ledger cannot enforce compatibility.
It was compatible with the baseline-only schema; after later feature upgrades,
prefer a versioned compatible release. Validate the exact candidate rollback image
against a restored clone. This is a startup/schema contract, not a way to undo data.

## Preflight and upgrade

Run these commands with the same database configuration as the intended application.
`db-status` is read-only and reports pending versions/compatibility; `db-migrate`
applies the same transaction as normal startup. Neither command resets a database.

```powershell
python dev.py db-status
python dev.py db-migrate
```

An existing unversioned SQLite database reports version 0. A missing SQLite file is
not created by these developer commands; normal application startup creates a fresh
local database. PostgreSQL uses the existing `DATABASE_URL`; keep credentials in
private environment configuration, never in commands or public logs.

Before a production update, record the successful image tag, back up the running
database, and test that backup on a separate PostgreSQL 17 instance. Use the existing
deployment script's checked custom-format `pg_dump` archive; it includes every
current/future application table, migration history and sequence. Do not select only
today's known tables. Keep an off-host private backup under the owner's retention
policy. Do not rename, recreate, delete or change the identity of the production
`cityreport-production_postgres_data` volume. The production Compose manifest and
volume configuration are unchanged by this feature.

## Restore drill and recovery

On a **separate disposable PostgreSQL 17 instance**, create an empty check database
from `template0`, inspect the archive and restore it with errors treated as failures:

```bash
createdb -T template0 cityreport_restore_check
pg_restore --list backup.dump
pg_restore --exit-on-error --no-owner --dbname=cityreport_restore_check backup.dump
```

Use the target instance's existing private authentication, without putting a password
on the command line. Do not point these commands at the live application database.
Check every restored application table, foreign keys, IDs, password hashes, sessions,
photo bytes, correspondence, ledger and feature tables, then run the compatible
candidate's `db-status`/startup and isolated regression checks against the clone.
For SQLite, use `sqlite3.Connection.backup()` while the application can be active;
copying only a live main file can omit WAL contents. Keep snapshots out of source
control and image build contexts.

If startup migration fails, retain the database and backup, stop retrying an
unchanged failing release, inspect the safe error/version, and use a corrected
release. Transactional DDL/data from the failed batch did not commit. Do not delete
ledger rows or manually mark a migration applied. If compatibility blocks an older
image, select a compatible image or perform an owner-controlled restore of the
verified full backup during maintenance; account for writes made since that backup.
Image rollback alone does not reverse schema or data changes.

## Verification

`python -m unittest discover -s tests -v` covers fresh, populated legacy, repeated,
concurrent, failed and restored SQLite upgrades, immutable history, callback
transaction control and compatible/incompatible older readers. The unchanged
category/priority/photo legacy regressions still apply.

`docker/verify.py` additionally uses a separate synthetic PostgreSQL schema to check
concurrent adoption, full row preservation including photos/correspondence, DDL/data
rollback and expand/contract reader compatibility, then removes only that fixture
schema. A complete custom-format PostgreSQL restore drill belongs to the isolated
container validation; no production rows, credentials or provider requests are
needed. See PostgreSQL's [advisory-lock documentation](https://www.postgresql.org/docs/17/explicit-locking.html#ADVISORY-LOCKS)
and [backup/restore documentation](https://www.postgresql.org/docs/17/backup-dump.html).

Migration 9 requires reader 9, adds email verification challenges and preserves
existing users as verified. Older readers cannot create unverified accounts safely.

Migration 14 adds a per-account password recovery digest, password-version digest
and issuance/expiry timestamps. Existing users, sessions, reports and attachments
are unchanged by the migration. Recovery itself revokes sessions only when a
valid single-use proof successfully changes that account's password. The schema
expansion retains minimum reader 12; old writers' password changes invalidate
proof through its password-version digest. See [PASSWORD_RECOVERY.md](PASSWORD_RECOVERY.md).
