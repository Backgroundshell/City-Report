# Runtime data and source safeguards

Runtime databases are private application data. CityReport does not need a database binary in its source tree: `app.init_db()` builds a fresh schema and demo records, `chat_report_fixtures.py` defines optional fictional reports, and tests create disposable synthetic databases. Existing production data remains in its PostgreSQL volume; existing local SQLite files must be kept intact.

## Source cleanup and local data

`cityreport.db` and `projektflow.db` were published in the repository. Their published versions were inventoried privately; raw databases, row values, hashes, tokens, photographs and detailed exposure evidence are not included in this document. The owner must classify the private report and decide any historical remediation.

This change removes both database files from tracked source while preserving their local working copies. For any other checkout where these paths are still tracked, the owner can remove only their index entries:

```bash
git rm --cached -- cityreport.db projektflow.db
```

`--cached` keeps the working files. Do not remove/reset local databases, alter production volumes, or use a force option to bypass unresolved staged changes. If a path is already untracked, leave its working copy in place. Review/stage only the issue's source changes; another Codex session may have unrelated edits in the shared directory.

The CI check rejects clean source checkouts containing database snapshots before dependencies are installed. Ignore rules alone cannot remove database files that are still tracked in another branch.

## Local checks and commit protection

`scripts/check_source_tree.py` is a standard-library checker. Its default filesystem mode is for a **clean source checkout**, including CI immediately after checkout. A normal development directory can contain legitimate ignored runtime data; do not treat that directory as a clean checkout.

For a local check of the owner's indexed path list, run this in **Git Bash**, which preserves raw NUL-delimited bytes:

```bash
mkdir -p .artifacts
git ls-files --cached -z > .artifacts/tracked-paths.bin
python scripts/check_source_tree.py --paths-file .artifacts/tracked-paths.bin
```

The checker itself never invokes Git or reads its index. The manifest mode inspects the supplied paths and their current working content; CI checks the actual committed checkout. Do not use a PowerShell text redirection that converts the binary manifest to UTF-16.

The owner can enable `.githooks/pre-commit` to reject database artifacts and `codex.md` before a local commit. The hook is stored executable with LF line endings. If custom hooks already exist, integrate this guard with them rather than overwriting their configuration. The owner can enable this hook directory:

```bash
git config core.hooksPath .githooks
```

The hook obtains the indexed path list when the **owner** invokes a commit and runs the same checker. It has not been enabled or executed by the assistant. CI independently runs the clean-checkout guard, so it does not depend on every developer installing a hook.

`codex.md`/`CODEX.md` is local coordination state. Read it before choosing/editing work, respect the other session's reservations, and update only your own claim. Case-insensitive ignore patterns, the source guard, Docker exclusions and validation-snapshot exclusions keep this file out of normal source delivery. Never force-add it. `.artifacts`, `.private`, `private-reviews` and `backups` contain local/private output and must not be source paths.

## What is checked

- Database, dump, backup and SQLite sidecar names, including database filenames with extra suffixes and common compressed SQL exports.
- SQLite database/WAL, PostgreSQL custom-dump and recognizable SQL-export headers even when files are renamed.
- Bounded gzip/bzip2/xz prefixes and small ZIP archives; uninspectable/nested ZIP archives require separate source review. No archive is extracted.
- Unsafe paths, unavailable files and source symlinks fail closed. Reports contain source paths and fixed reasons, never file contents.
- Handwritten schema migrations and synthetic fixtures remain normal source files. This is not a complete personal-data or secret scanner; arbitrary encodings/encrypted archives and sensitive values copied into ordinary text still require review.

## Private review and historical remediation

The read-only inventory covers the two known paths in reachable `main`/`prod` histories at the recorded review tips. It does not establish that renamed paths, deleted refs, old clones, forks or cached pull-request views are clean. Photographs, free-text reports and project/task data require the owner's private classification. Demo-domain email addresses do not prove that all associated data is fictional, and a published hash matching a documented demo password does not establish whether that credential was reused in production.

If the private assessment confirms a real exposed credential, revoke/rotate that credential. Any history rewrite, force push, clone coordination or GitHub cache-removal request is a separate owner-controlled operation. Follow [GitHub's sensitive-data removal guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository); removing a path from future commits is not historical erasure. No production login attempt, rotation or history rewrite was performed for this issue.

## Verification

```powershell
python -m unittest discover -s tests -p test_source_guard.py -v
python docker/verify_context.py
powershell -NoProfile -File .\scripts\validate-local-ci.ps1 -SnapshotOnly
```

The context test uses only generated synthetic files. The snapshot command excludes runtime/private files and coordination state. A complete isolated Python run on that database-free snapshot verifies that tests do not depend on the published databases. Existing working database fingerprints are compared before/after this issue; application code, production services and volumes are not changed by these safeguards.
