# Release authorization review

This gate uses synthetic accounts and loopback services. A local implementation
commit is not evidence that a production release has passed this gate.

| Surface | Anonymous | Resident owner | Other resident | Administrator | Regression evidence |
| --- | --- | --- | --- | --- | --- |
| Report list, dashboard, unread | 401 | Own rows only | No other resident rows | Role-specific overview | `test_resident_reports.py`, `test_read_receipts.py` |
| Report detail, history, photo | 401 | Read own | 404 | Read | `test_security.py`, `test_auth.py` |
| Conversation message | 401 | Reply as self | Denied | Reply as self, authorized status change | `test_conversation_controls.py` |
| Staging, linking, cancellation | 401 | Own staging only | Denied | Own staging only | `test_attachment_api.py`, `test_attachment_storage.py` |
| Download, preview, HEAD, ranges | 401 | Linked own report only | 404 | Linked reports | `test_attachment_api.py` |
| Read receipts | 401 | Exact own received message IDs | Denied | Cannot impersonate a resident | `test_read_receipts.py` |
| Status, priority, city, AI management | 401 | 403 | 403 | Validated writes | `test_report_status.py`, `test_priorities.py`, `test_city.py` |
| Account, theme, language, email preferences | 401 | Current account only | Cannot select another account | Current account only | `test_auth.py` account/preference classes, `test_localization.py` |
| Verification | Neutral public response | Bounded, expiring code | No account enumeration | No privilege escalation | `test_verification.py` |
| Google start/callback/link/unlink | Valid bounded public sign-in | Explicit account linking and reauthentication | No implicit email-based merge | Same identity rules | `test_google_auth.py` |

The grouped gate must include the upload/content-validation, same-origin,
session-cookie, escaping, rate-limit and audit tests already in these suites.
It must also run the PostgreSQL/proxy integration checks; UI visibility is not
an authorization boundary. Test artifacts and old database snapshots stay local.

## Release blockers

Record the exact source revision and grouped test result before signing off.
Hosted CI, actual reverse-proxy cookie/header behavior, live OAuth configuration,
and historical exposure assessment need their own operational evidence. No
production endpoint is probed by this review. A failed or unexecuted check is
pending, not passed. Confirmed independent defects require a scoped issue with
minimal non-sensitive evidence; never publish credentials or reproduction payloads.
