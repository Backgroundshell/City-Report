# Release recovery

Public readiness requires a trusted HTTPS `CITYREPORT_PUBLIC_URL`, a real login
page, backend `/api/ready` and an anonymous `/api/session` returning 401. Nginx
`/health` alone is not application readiness. Probes verify system TLS trust,
refuse redirects, use five-second per-request timeouts and at most four attempts.

The deploy lock serializes changes. Pull and inspect all three exact SHA images
before stopping writers. A coordinated PostgreSQL custom archive, attachment
manifest and validated file archive precede container replacement. Existing
production project/volume identities remain unchanged. Backups and audit logs
are private; copy verified backups to owner-approved existing off-host storage.

Successful releases save their raw Compose manifest, image references and SHA.
The SHA marker advances only after container and public readiness. A failed
release stops the backend, checks previous cached images and runs the previous
image's read-only `dev.py db-status` against the live migration ledger. Only a
compatible previous reader can be started, followed by public readiness again.
The attempted release still exits nonzero after a successful rollback.

If compatibility fails, the previous manifest is missing, or rollback readiness
fails, preserve every volume/backup and inspect `.deploy-audit.log`. Keep writers
stopped and select a corrected compatible release. Never edit migration ledger
rows, delete volumes, or automatically restore an older database over newer
writes. A first deployment from a release without a saved manifest requires
manual recovery; do not infer compatibility from a tag alone.

Before a manual data restore, obtain the owner's approval for the maintenance
window and accepted write-loss boundary. Verify a complete database plus file
backup in isolated storage first, compare IDs/rows/photo bytes/conversations,
check migrations and attachment hashes, then validate the candidate application.
No production deployment or restore is performed by repository tests.

## Durable interruption recovery

`.deploy-state.json` records only selected/previous SHA, validated bundle path,
stage, timestamps, terminal outcome and bounded history. Atomic replacement,
fsync and the shared `.deploy.lock` serialize CI/manual/boot recovery. A process
killed between stages leaves `running`; a normal failure is terminal and
quarantines its SHA. Transport failure before the server starts leaves no server
release failure. Transport failure after activation must be resolved from the
server ledger, never by blindly rerunning the candidate.

Inspect state with `python3 deploy/state.py --root /existing/project status`.
Run `CITYREPORT_DEPLOY_ROOT=/existing/project bash deploy/recover.sh` using a
reviewed installed copy. Recovery stops writers, checks the previous image reader
and starts only the previous frontend/backend; it never replaces the database,
restores data or retries the failed candidate. Missing material/incompatible
schema leaves a clear operator outcome. The candidate stays quarantined even
after successful recovery. Before retrying, fix the cause and review the exact
SHA; explicitly invoke `CITYREPORT_DEPLOY_RETRY=1 bash deploy/deploy.sh sha-...`.
A different tested SHA is allowed after terminal recovery. At 100 quarantined
SHAs, an operator must review/retry one rather than silently forget a failure.

Raw successful Compose manifests are immutable per SHA under `.release-manifests`.
The successful tag is updated last, so a crash cannot pair an old SHA with a new
manifest. Root or the existing project owner must own release bundle paths;
group/world-writable bundles and symlink escapes are rejected.

The optional `deploy/cityreport-recovery.service.example` is an owner-reviewed
systemd oneshot after Docker/network availability, with no restart loop. Install
reviewed `deploy/recover.sh` and `deploy/state.py` at the stable existing project
path, adjust the unit path, then install/enable the unit during an authorized
maintenance window. CI transfers these helpers only inside the exact SHA bundle;
it does not install a boot service or change the host automatically.

After success, retain seven verified coordinated backup sets and five recent
release bundles, plus selected/previous material. Only generated verified backup
sets and exact SHA directories are pruned. Older unverified/legacy backups need
operator review. The private audit log rotates at 1 MiB; ledger history retains
40 outcomes. Off-host backup retention remains owner-controlled. Do not copy
secret environment files into logs, bundles or state.

Repository fault-injection fixtures cover interruption stages, quarantine,
explicit retry, atomic write failure, compatible/incompatible rollback and the
server lock. Grouped Linux validation is required before deployment; repository
implementation does not constitute a real host reboot or production drill.
