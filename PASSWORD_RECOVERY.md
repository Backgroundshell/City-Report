# Email password recovery

Choose **Recover password** on `/login`, enter the registered email and request a token. Paste the token from the email into the recovery form with a new password. Sign in normally afterwards. Tokens never appear in URLs, local storage or API responses.

Only verified accounts with a local password qualify. External-only Google accounts recover through Google; recovery cannot create a new local sign-in method or bypass verification. Request responses are identical for unknown, unverified, external-only, cooling-down and eligible accounts, including mail configuration/queue errors. A minimum 200 ms response floor reduces timing differences. Requests and reset attempts share database-backed IP and normalized-account limits: `CITYREPORT_RATE_RECOVERY=5` per default 60-second window. Requests have a 60-second issuance cooldown.

Tokens contain 256 random bits, expire after 900 seconds, and are stored only as SHA-256 digests. The snapshot of the account password hash invalidates pending recovery after another password change. Replacement invalidates earlier tokens and expires their queued payloads. Recovery locks account state and consumes the proof atomically with the password update, session revocation and audit event. It does not create a session or change verification, identity, preferences or role. Existing password policy applies. A concurrent reset has one winner.

Mail uses the existing stable `CITYREPORT_MAIL_KEY`, encrypted persistent security outbox, Brevo SMTP worker, expiry and retry semantics. No new provider secret is required. SMTP acceptance alone does not establish mailbox receipt. Do not copy tokens into logs, issues or screenshots. Changing encryption keys is unnecessary.

Migration 14 adds `password_recovery`; existing records remain intact. Private backups precede local application of the migration. Automated tests use isolated temporary accounts, databases and synthetic SMTP configuration; no provider delivery occurs. Run `python -B -m unittest discover -s tests -p test_password_recovery.py` and `python -B tests/browser_checks.py InterfaceChecks.test_password_recovery_form_and_single_use_reset`.

The registration retry correction queues verification for an existing unverified account after its cooldown without changing that account's name or password. The request response stays neutral. The real local resend returned 202, produced a verification outbox record, and delivered in one worker attempt. The owner confirmed mailbox receipt on 15 December 2026.
