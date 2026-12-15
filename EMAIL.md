# Email delivery and operational setup

Delivery is disabled by default. The private local environment now has a working
Brevo SMTP configuration; neither credentials nor encryption material belong in
this document. Other environments require their own explicit configuration.
An existing account may provide submission without additional cost only if its
terms, sender policy and quota permit it. No paid provider is selected, and this
implementation makes no claim that SES or another service is free. The operator
must provide an approved existing/free sender before enabling production mail.

Email password recovery uses the same encrypted security outbox; see
[PASSWORD_RECOVERY.md](PASSWORD_RECOVERY.md). Local verification resend was traced
from HTTP 202 through the outbox and worker to SMTP acceptance, followed by owner
confirmation of actual mailbox receipt on 15 December 2026. Registration retries
also issue a code for existing unverified accounts after the issuance cooldown.

The application queues mail in PostgreSQL/SQLite and sends it from one leased
background worker. HTTP requests never perform SMTP delivery. Every message body,
subject and recipient is encrypted at rest using authenticated Fernet encryption
from [PyCA cryptography](https://cryptography.io/en/stable/fernet/), pinned to
[51.0.1](https://pypi.org/project/cryptography/51.0.1/). Delivered, expired and
terminally failed payloads are discarded. Logs/status contain controlled error
codes and counts, never recipients, codes, provider responses or credentials.

## Configuration

| Variable | Default / purpose |
| --- | --- |
| `CITYREPORT_MAIL_TRANSPORT` | `disabled`; set `smtp` after configuration |
| `CITYREPORT_MAIL_KEY` | Required private Fernet key; keep stable across restarts |
| `CITYREPORT_MAIL_FROM` | Approved sender address |
| `CITYREPORT_SMTP_HOST` | Existing submission server |
| `CITYREPORT_SMTP_PORT` | `587` |
| `CITYREPORT_SMTP_SECURITY` | `starttls`, or `ssl` for implicit TLS |
| `CITYREPORT_SMTP_USERNAME` / `CITYREPORT_SMTP_PASSWORD` | Private credentials, if required |
| `CITYREPORT_MAIL_TIMEOUT` | `10` seconds per provider operation, maximum 30 |
| `CITYREPORT_MAIL_MAX_ATTEMPTS` | `5`, maximum 10 |
| `CITYREPORT_MAIL_HOURLY_LIMIT` | `100` attempts across workers; lower to the provider quota |
| `CITYREPORT_MAIL_MAX_PENDING` | `2000`, maximum 10000 |

Generate a key privately in the deployment terminal with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
Store it in the ignored backend environment file, never in source, screenshots or
shared logs. Preserve it securely with deployment secrets so pending messages can
be recovered. Changing it makes existing ciphertext unreadable; it is not a
password. Sender authentication/DNS and outbound submission connectivity must be
verified by the owner in the target environment. No live setup or email is sent
by automated tests.

TLS uses certificate verification and a system trust context; plaintext submission
is rejected. Common submission ports are 587 with STARTTLS or 465 with implicit
TLS, as required by the chosen account. Credentials are only passed after TLS.
Do not use a provider plan whose limits or costs have not been checked.

## Queue and recovery semantics

Enqueue participates in the caller's transaction and deduplicates a stable event
key. One worker holds a 120-second database lease while delivering, with batches
of at most 20. A crash leaves recoverable queued/leased state. An accepted SMTP
message followed by a crash before database confirmation may be delivered again;
stable Message-ID and logical event deduplication are best effort, **not an
exactly-once external delivery guarantee**.

Retryable failures back off for 60, 120, 240, 480 seconds and then stop at the
default fifth attempt; the delay is capped at an hour for higher configured
attempt counts. Permanent authentication/recipient/content failures stop sooner.
Expired payloads are cleared even when delivery is disabled. Up to 200 old
terminal metadata rows are pruned per maintenance pass after seven days; the
queue has a hard 10,000-row cap. Bodies are bounded to 64 KiB before encryption.

```powershell
python -B dev.py mail-status
python -B dev.py mail-drain --limit 10
python -B -m unittest discover -s tests -p test_mail_delivery.py -v
```

`mail-drain` uses the explicitly configured provider; leave transport disabled
for offline work. Tests inject in-memory transports and mock SMTP/TLS failures,
covering encryption, rollback, concurrent workers, deduplication, expiry,
retry limits, restart leases and header validation. Migration 8 requires reader 8
and preserves existing accounts, sessions, reports and conversations.

## Registration verification

Migration 9 preserves existing accounts as verified. New registrations require
a six-digit cryptographically random code before password login. Codes expire
after 10 minutes, allow five guesses, and can be replaced after 60 seconds.
Only an HMAC digest is stored with the account; the delivery payload is encrypted
in the outbox. Replacement, successful use and expiry clear pending secrets.
Verification never creates a session. Requests use neutral account responses and
IP/account limits; an operator-wide configuration warning does not reveal accounts.

Set `CITYREPORT_VERIFY_TTL`, `CITYREPORT_VERIFY_ATTEMPTS` and
`CITYREPORT_VERIFY_COOLDOWN` only when changing these defaults intentionally.
Keep `CITYREPORT_MAIL_KEY` stable: rotating it invalidates pending codes and mail.
Configure the SMTP sender before enabling public registration; without it new
accounts remain unverified and the interface explains that delivery is unavailable.
Security messages are independent of report notification preferences.

## Report notifications and operator recovery

Configure `CITYREPORT_PUBLIC_URL` as the trusted HTTPS application origin.
Administrator responses, status changes, resolutions, rejections and information
requests enqueue one owner email in the business transaction. Combined changes
use the message event key; retried HTTP requests cannot enqueue a second message.
The owner language and report-email preference apply at enqueue time. Unverified
accounts are skipped. Mail contains escaped title/status and a history link that
requires normal sign-in/ownership checks, without private body text or tokens.

After fixing a terminal delivery failure, explicitly rebuild a notification from
its committed event: `python dev.py mail-requeue-event --event 123 --key recovery-1`.
Reusing the same key is idempotent; use a different key only for an intentional
new attempt. Combined status events resolve to their message event. Current
verification/preferences still apply. Delivery must be configured first. No
operator command grants report access or restores database contents.

Migration 11 stores five independent optional report-email flags (all default on).
Combined events choose information, resolved, rejected, status, response in that
order and consult just that flag at enqueue time. Already queued delivery is not
retroactively cancelled; security/verification messages bypass optional flags.
