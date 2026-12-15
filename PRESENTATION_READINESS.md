# Presentation readiness - 15 December 2026

The local three-container application is healthy. Existing users (5), reports (2), and attachment records (0) retain their counts. No database or volume reset was performed. A private coordinated database/environment/attachment backup already exists under `.private/preflight-20261215-092014/` and must remain private.

## Verified in this stabilization pass

- Existing mail key validates and matches the private environment backup; no rotation.
- Real encrypted application outbox message to the configured sender: delivered in one attempt; encrypted payload cleared. This establishes SMTP acceptance, not human inbox receipt.
- SMTP readiness true. Trusted notification origin configured privately as `https://cityreport.duckdns.org`.
- PostgreSQL duplicate-BEGIN warning eliminated in post-rebuild observation. The driver opens the transaction and the subsequent mail-state UPDATE still acquires the serialization lock.
- Photo validation, analysis and submission errors persist in the report form with alert semantics. Drafts remain available after rejection.
- Production Compose validates with the configured environment and a supplied image tag. Migration 14 adds password recovery without changing existing account records.
- Email recovery is implemented with expiring single-use tokens, encrypted mail, neutral responses, throttling and session revocation. See PASSWORD_RECOVERY.md.
- Local verification resend reached the original recipient mailbox, confirmed by the owner. Registration retries now recover existing unverified accounts without changing passwords.
- PostgreSQL integration exposed an unquoted day alias in administrator summaries; the corrected query passes the isolated PostgreSQL application suite, including recovery.
- An isolated coordinated database/attachment restore drill passed every table, sequence, password/session, photo, history, migration and attachment hash comparison.
- Approximate idle memory: frontend 12 MiB, backend 41 MiB, database 28 MiB.

## Release blockers and owner checks

- Gemini live-provider checks remain pending its API key. Google credentials are configured privately for local use. Real new-account creation, explicit existing-account linking and subsequent sign-in were verified with the owner and account/audit records. New Google residents are verified and have no local password or email-code requirement. See GOOGLE_AUTH.md.
- Public `/api/ready` and verification endpoints return 401 because the running AWS image is the older e7709e1 release and has neither endpoint. Login and liveness return 200. Caddy forwards to loopback port 8000 and validates. No authentication protection was changed.
- AWS deployment is not authorized and was not performed. Caddy example targets cityreport.duckdns.org and loopback port 8000. Validate the active host configuration, DNS, firewall, TLS renewal, outbound SMTP, disk space and off-host backup/restore before rollout.
- SHA images, hosted CI/security scan, target-host rollback and coordinated restore require release-specific evidence. Local Compose validation does not establish these results.
- Exercise email password recovery and report notifications with real mailboxes. Physical Android Chrome/iOS Safari checks remain; screen-reader acceptance was removed from this task by the owner. See PHYSICAL_DEVICE_CHECKS.md.
- The live host has about 53 GB free disk and 1.2 GB available RAM, no swap, and a persistent PostgreSQL volume. Its old backend has no attachment volume yet; the new production manifest adds one. Retain the existing database volume during rollout.
- Successful prod CI runs now retain the tested three-image archive. CD is unchanged; prod pushes do not deploy automatically. The preceding hosted run a1a0686 failed two browser cases: a dashboard refresh replaced a focused link, and a text-rendering fixture mocked only the overview API. Corrections and deterministic delayed-response coverage are included.

Automated validation: 277 Python tests in 358 seconds, OK with 29 skips; 45 complete browser tests in 321 seconds, OK; one additional submission-error browser regression, OK. Focused mail (8), verification (5), and report-notification (5) suites also passed. Skipped platform/provider-dependent checks are not claimed verified. Private logs are in `.private/readiness-*.log` and are excluded from Git.
