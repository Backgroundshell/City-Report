# Google sign-in and account linking

Google sign-in is disabled until the owner configures a Web application client,
consent screen and exact authorized redirect URI. No client credentials have
been supplied and no live provider smoke test has been performed. No paid
service is required or enabled by the code.

Set these backend-only values in the private environment:

- `CITYREPORT_GOOGLE_CLIENT_ID`
- `CITYREPORT_GOOGLE_CLIENT_SECRET`
- `CITYREPORT_GOOGLE_REDIRECT_URI`, normally the trusted HTTPS application origin
  followed by `/api/auth/google/callback`
- `CITYREPORT_OAUTH_KEY`, an independently generated Fernet key; keep it stable
  across backend instances. Generate it privately with
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

Only explicitly configured loopback development redirects may use HTTP. Do not
put secrets in frontend files, build arguments, URLs, logs or source control.
Configure every upstream proxy to omit/redact callback query strings from logs.
The repository Nginx callback location disables access/error request logging and
uses `no-referrer`; backend request logging is disabled. Normal session cookies
keep `HttpOnly`, `SameSite=Strict`, and production `Secure`.

The server uses the authorization-code flow, fixed Google HTTPS endpoints,
nonce, S256 PKCE and a five-minute single-use state. A separate random HttpOnly
Lax cookie, scoped to the Google API path, binds the top-level cross-site callback
to the initiating browser. Only this cookie uses Lax. State payloads are encrypted;
code verifiers, authorization codes and tokens never enter logs or UI. Used state
payloads are cleared. Pending/terminal state is capped at 1,000 rows and expired
rows are pruned on new starts. Requests and provider concurrency are bounded.

PyJWT 2.15.1 with the existing cryptography backend verifies RS256 signatures
against Google keys. Issuer, exact audience/authorized party, expiry, issued-at,
nonce, stable subject and verified email are required. Keys are cached for at
most five minutes; a key rotation may require retrying after cache refresh.
External identity is unique by provider/subject and by provider/account.

A new verified Google identity creates a verified resident account with no local
password. An email collision never links an existing account automatically and
never overwrites its password, role or verification state. Sign into that account
with its existing password, then explicitly link Google from settings using the
current password again. Callback completion checks that initiating session is
still valid; a password change/logout during consent blocks linking. Linking and
unlinking rotate the current session and revoke old sessions. Unlinking requires
the local password; external-only accounts cannot remove their only sign-in
method or set a local password using email alone. Existing local sign-in stays
available for linked accounts.

Migration 12 preserves existing data and requires reader 12. Automated tests use
synthetic signed JWTs, mocked key/token responses and temporary databases. Live
client setup, authorized redirect registration and a real provider smoke check
remain owner actions.

The original GitHub #3 also requested passkeys. This implementation covers its
roadmap Google scope. Passkeys remain explicitly tracked as `PASSKEY-1` in
[FOLLOW_UPS.md](FOLLOW_UPS.md); do not mark the original full request complete.

Sources: [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect),
[web server OAuth](https://developers.google.com/identity/protocols/oauth2/web-server),
[pinned PyJWT release](https://pypi.org/project/PyJWT/2.15.1/).
