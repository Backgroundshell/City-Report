# Localization contracts

`localization.py`, `static/localization.js` and `static/locales/{pl,en,uk}.json`
share flat translation keys. Catalog validation runs at application startup and
in tests: keys, value types, placeholders and `one/few/many/other` plural forms
must match. Missing selected-language keys fall back to Polish; unknown keys
remain visible. Translation values and interpolated arguments are plain text.
Use `textContent` or the existing escaping function when rendering them.

The browser uses `Intl.PluralRules`, `Intl.NumberFormat` and
`Intl.DateTimeFormat` for `pl-PL`, `en-GB` and `uk-UA`. Backend plural rules cover
integer and fractional Polish/English/Ukrainian counts. Dates remain UTC in
storage and use the viewer's time zone for display. Do not translate report
bodies, titles, addresses, user names, custom category labels or persisted roles.

The default language is `pl`; browser language detection is deliberately absent.
Local storage key `cityreport.language` stores `{locale, explicit}`. An explicit
account preference overrides a guest choice. An explicit guest choice may set
an account's initial preference; automatic synchronization is attempted once per
account per page, with visible failure feedback. Manual selection can retry.
Unavailable storage does not prevent runtime selection or authentication.

Authenticated `POST /api/preferences/language` accepts `{locale: "pl"|"en"|"uk"}`
and changes only the authenticated account, in the same transaction as the
`account.language_changed` audit event. Invalid codes return 400, unauthenticated
writes 401. Session, login and overview user data include `locale` and
`locale_explicit`. A supported `X-CityReport-Language` explicitly selects labels
for a request; otherwise the account preference applies. Unsupported header
values fall back to Polish. This header never changes permissions or stored data.

Overview/detail responses retain raw `status` and category names and add
`status_code`, `status_label`, `category_key` and `category_label`. Category lists
add `label`. Canonical status codes are `new`, `in_progress`, `resolved` and
`rejected`; availability of a transition is controlled separately. Unknown old
statuses keep their text and have a null code. Known built-in categories receive
translation keys only when their original name and default color match; renamed
or custom labels remain literal. Existing numeric IDs remain stable.

Migration 4 adds account preference columns, category keys and a generated report
status code (SQLite virtual, PostgreSQL stored). It preserves all original text,
password hashes, photos, authors and IDs. Generated codes follow changes made by
compatible older writers; migration 4 alone allows schema reader 3. Migration 5
requires reader 5 to enforce rejection reasons and status-version checks. Earlier migration
callbacks and checksums stay unchanged. Follow [MIGRATIONS.md](MIGRATIONS.md)
before upgrading persistent data.

Only the three exact `/locales/{pl,en,uk}.json` catalog URLs are public JSON files.
The backend image copies those catalogs into `/app/locales`; the frontend image
serves the same source files. Gemini photo requests use the explicitly selected
language without asking the model to infer personal details or a location.

Run the focused checks with Python 3.13 and Node.js available:

```powershell
python -B -m unittest discover -s tests -p test_localization.py -v
python -B -m unittest discover -s tests -v
python -B tests/browser_checks.py
Get-Content -Raw docker/verify.py | docker compose exec -T backend python -
```

Use an isolated synthetic Docker stack for integration checks. Tests cover catalog
parity, plurals, safe interpolation, migration preservation, compatible writers,
authorization, rollback, two sessions/devices, login/logout/refresh, browser
language independence, visible save failures and unsent drafts. Full screen
resident/authentication translations are covered by the three-language browser
matrix. Administrator navigation, reports, priorities, audit, municipal-service
demo correspondence and Gemini controls use the same catalogs. Runtime switching
preserves AI analysis text, selected priority proposals and unsent city drafts;
application labels and map accessibility text update without rewriting evidence.
Administrator chat requests include a trusted selected-language instruction;
locally rendered map replies and Ukrainian map commands need no provider request.

Controlled API errors include a stable `error_code` and optional `error_params`;
the existing `error` field contains localized plain text. Registration retains
its neutral `{message}` response in the selected language. Legacy exceptions are
mapped at the response boundary, so stored report bodies and messages are never
searched or translated. Resident photo-provider failures omit configuration
details. Browser bindings use `textContent` and plain attributes, including
labels, placeholders and image alternatives; dynamically inserted forms call
`CityReportI18n.render(root)`. Translation text is never trusted HTML.
