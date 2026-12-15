# Resource and query budgets

Report listings and administrator overview pages return at most 50 rows, with
320-character description previews and no inline photographs. Detail responses
retain the original description. Global dashboard totals, category counts,
14-day UTC activity buckets and five recent reports use independent aggregate
queries. Global search queries all authorized reports and returns eight matches.

Clients retain `until` and `revision` when paging. New insertions are excluded
from an existing page sequence. Relevant edits, deletions, messages or receipts
invalidate the revision with HTTP 409; clients restart or offer refresh rather
than silently skipping results. Filters and searches start a fresh sequence.

Interactive AI requests include at most 100 detailed reports. Responses expose
`context_limited` and `available_report_count`; the UI explains partial context.
Ordinary chat prioritizes explicitly mentioned report numbers within that bound.
Stored report content is unchanged.

Compose service memory limits are frontend 96 MiB, backend 1024 MiB and database
512 MiB: 1632 MiB combined. Host/engine overhead needs additional headroom.
Existing limits retain two simultaneous uploads, four streamed downloads, one
leased mail worker, sequential browser staging and visible-tab polling/backoff.

## Synthetic measurements

An isolated PostgreSQL dataset of 1002 reports returned 50 rows in seven queries.
Payload size was 40,172 bytes without photos and 41,375 bytes with 500 KB photo
fields. A combined workload completed 48 polls, two validated text uploads and
10 mocked mail deliveries in approximately 0.53 seconds, with process peak RSS
62,416 KiB. A forced low-disk condition rejected the next upload while preserving
both staged files. The runner was capped at 768 MiB and one CPU; PostgreSQL was
capped at 512 MiB. These are local fixture measurements, not production SLAs.

Migration 13 adds query indexes without rewriting records. Legacy-ledger adoption
also preserves existing preference and identity tables without changing applied
migration callback definitions. Full production sizing, backups and hosted release
verification remain required before deployment.
