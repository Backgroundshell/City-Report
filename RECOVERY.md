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
