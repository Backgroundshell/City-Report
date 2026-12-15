# Private attachment storage and recovery

The storage foundation does not replace existing report photographs. Their
original PostgreSQL/SQLite data URLs remain readable and unchanged. New files
use the separate `attachments_data` Compose volume. The existing `postgres_data`
volume name/mount is unchanged; never reset either production volume.

The backend runs as UID/GID 10001, owns `/var/lib/cityreport/attachments`, and uses
0700 directories and 0600 blob files. Objects have generated 32-character opaque
names, with no user filename in a path. Filenames exist only in private database
metadata. Root/parent links, file symlinks, archive links and traversal paths are
rejected. Files are outside the frontend and source tree. Native development uses
`.private/attachments` beside its database, ignored by Git and build contexts.

## Capacity and lifecycle

| Setting | Default | Meaning |
| --- | ---: | --- |
| `CITYREPORT_ATTACHMENT_USER_QUOTA_BYTES` | 268435456 | 256 MiB per uploader |
| `CITYREPORT_ATTACHMENT_APP_QUOTA_BYTES` | 4294967296 | 4 GiB across all uploads |
| `CITYREPORT_ATTACHMENT_MIN_FREE_BYTES` | 10737418240 | 10 GiB physical free-space reserve |
| `CITYREPORT_ATTACHMENT_STAGING_TTL` | 3600 | Seconds until staging expires |
| `CITYREPORT_ATTACHMENT_MAX_BYTES` | 100000000 | Storage ceiling per file; format/API limits may be lower |

MiB/GiB mean powers of 1024; the storage file ceiling above is exactly 100,000,000
bytes. Admission reserves the declared byte count before filesystem writes, with
one database lock across users/processes. Pending reservations also count against
physical headroom. There are maximums of 1,000 metadata entries per uploader and
20,000 overall. Cleanup releases quota only after removing files. Failed or
unconfirmed writes retain safe reservation/recovery state instead of deleting a
possibly committed blob. Published files are immutable.

An upload moves through `reserved`, `staged`, `linked`, then `deleting`. Linking
requires the uploader, report and authored message to match, and participates in
the message's database transaction. A failed message leaves staging private for
retry or expiry. Deleting a report/message nulls its file references; bounded
cleanup can reclaim those objects without deleting live linked files. Cleanup
claims work under the same lock used by linking and publication, so it cannot
reclaim a file while another transaction links it.

```powershell
docker compose exec backend python -B dev.py attachments-cleanup --limit 100
```

Run a bounded cleanup periodically (for example hourly) and before sustained
upload activity; use further batches if 100 records were removed. The HTTP upload
feature also uses this lifecycle. The storage layer alone provides no public
download or upload URL. Every API access must enforce report ownership separately.

For the roughly 60 GB server, a conservative planning budget is 4 GiB active
attachments, 8 GiB for two file backups, 8 GiB PostgreSQL, 16 GiB for two database
backups, 7 GiB OS/images/rollback artifacts, 2 GiB logs and 10 GiB safety headroom
(55 GiB total). These are operating budgets, not predictions of actual usage.
Monitor PostgreSQL, logs, images and backup sizes separately: the attachment quota
does not cap their growth. Do not spend the physical reserve on new uploads or
unbounded backup retention. No external paid storage is required.

## Coordinated backups

`deploy/deploy.sh` stops the previous backend before a backup and checks disk
headroom before writing it. A custom PostgreSQL dump, JSON attachment manifest and
uncompressed TAR archive share the same timestamp/random prefix in the private
`backups/` directory. The manifest contains the metadata inventory plus every
file's exact size and SHA-256. Database archive listing and a bounded streaming
archive validator must succeed before container replacement. Backup errors restart
the same previous backend container; they do not update the deployed release tag.
No application writer may remain active during a coordinated backup or restore.

All three files are private report data. The deployment shell uses umask 077.
Keep the latest two **verified complete sets**, plus any pre-migration recovery set
still needed for rollback. Remove complete older sets only after verifying a newer
restore and checking rollback needs. This release does not automatically delete
recovery evidence. Transfer a verified encrypted copy off the server as part of
the operator's existing backup process; local backups do not survive host loss.

The helper commands are deliberately offline:

```text
python -B attachment_store.py preflight --offline
python -B attachment_store.py manifest --offline
python -B attachment_store.py verify-archive --offline --manifest /backup/manifest.json
python -B attachment_store.py restore-files --offline --manifest /backup/manifest.json
```

The archive commands read an uncompressed TAR from standard input. They accept
only short opaque USTAR object/staging paths, regular files and the expected
directories. They reject unknown/duplicate members, symlinks, traversal, extension
headers, truncation and checksum/size mismatches, without archive extraction APIs.
Transfer the complete set together; do not combine unrelated dumps and archives.

## Restore drill and production recovery

1. Select one verified complete backup set and record its release/schema version.
   Keep the original three files unchanged. Stop all application writers.
2. Create a **new disposable database and empty attachment volume**, using a
   distinct Compose project or explicit temporary volume names. Keep production
   volumes mounted nowhere in the drill. Restore the full custom dump with
   `pg_restore --exit-on-error` into the empty database.
3. Run the matching backend image as a one-off helper against that restored DB
   and empty file volume. Mount the manifest read-only at `/backup/manifest.json`
   and pipe the file archive to `restore-files --offline`. The helper requires
   exact restored attachment metadata before writing any file, refuses nonempty
   object/staging directories, and verifies all file checksums.
   If a root helper is needed to read the private backup manifest, change only
   the newly restored file volume back to UID/GID 10001 before normal startup;
   application directories must be 0700 and files 0600. Never run this ownership
   adjustment against an existing production volume during a drill.
4. Verify the resulting manifest, ownership/message links, existing photographs,
   authorized downloads once enabled, accounts/history and named-volume identity.
   Recreate containers and verify again. Start serving only after those checks.
5. A failed restore leaves its fresh target offline for investigation; discard
   only that disposable target and retry into another empty volume. Never retry
   by overwriting a running production volume. A production recovery requires an
   operator-controlled volume handoff after the same review.

Returning to a schema-incompatible older image requires its matching pre-upgrade
database **and** file backup set. Merely changing an image tag cannot undo data
migrations. Attachment migration 6 blocks older writers. Tests use synthetic
small quotas, simulated free space, disposable databases/files and owned test
volumes; no production data is read, restored or deleted during development.
