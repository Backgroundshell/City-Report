# Presentation readiness ? 15 December 2026

The local three-container application is healthy. Existing users (5), reports (2), and attachment records (0) retain their counts. No database or volume reset was performed. A private coordinated database/environment/attachment backup already exists under `.private/preflight-20261215-092014/` and must remain private.

## Verified in this stabilization pass

- Existing mail key validates and matches the private environment backup; no rotation.
- Real encrypted application outbox message to the configured sender: delivered in one attempt; encrypted payload cleared. This establishes SMTP acceptance, not human inbox receipt.
- SMTP readiness true. Trusted notification origin configured privately as `https://cityreport.duckdns.org`.
- PostgreSQL duplicate-BEGIN warning eliminated in post-rebuild observation. The driver opens the transaction and the subsequent mail-state UPDATE still acquires the serialization lock.
- Photo validation, analysis and submission errors persist in the report form with alert semantics. Drafts remain available after rejection.
- Production Compose validates with the configured environment and a supplied image tag. Migration 13 is current with no pending migrations.
- Approximate idle memory: frontend 12 MiB, backend 41 MiB, database 28 MiB.

## Release blockers and owner checks

- Email password recovery is absent; current-password changes are implemented. Do not present recovery as complete.
- Gemini key and Google client credentials are absent. Google additionally requires a stable independent OAuth key and exact registered callback URL; see GOOGLE_AUTH.md.
- Public HTTP and HTTPS `/api/ready` return 401 from this workstation. Investigate the existing proxy/access layer on the AWS host before release acceptance.
- AWS deployment is not authorized and was not performed. Caddy example targets cityreport.duckdns.org and loopback port 8000. Validate the active host configuration, DNS, firewall, TLS renewal, outbound SMTP, disk space and off-host backup/restore before rollout.
- SHA images, hosted CI/security scan, target-host rollback and coordinated restore require release-specific evidence. Local Compose validation does not establish these results.
- Confirm real mailbox receipt; exercise Android Chrome/iOS Safari camera and screen-reader behavior on actual devices.

Automated validation: 277 Python tests in 358 seconds, OK with 29 skips; 45 complete browser tests in 321 seconds, OK; one additional submission-error browser regression, OK. Focused mail (8), verification (5), and report-notification (5) suites also passed. Skipped platform/provider-dependent checks are not claimed verified. Private logs are in `.private/readiness-*.log` and are excluded from Git.
