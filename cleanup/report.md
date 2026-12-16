# Cleanup report (final) - run 1

> TEMPORARY: part of the cleanup run. Remove `cleanup/` before merging (see `HANDOVER.md`).

Branch `cleanup/run-1` (34 commits on `fa07ea9`, not merged, no PR). Gates on the final head `234af66`:
backend 2565 passed, ruff clean; frontend 1030 passed (82 files), eslint and vue-tsc clean; `task docs` builds (-W).
Note: `task docs` fails on a machine whose local `.env` enables dev auth without `ADRIANO_SESSION_KEY` (existing `_write_openapi` hook, untouched).

## Totals
| | Lines removed | Lines added | Net |
|---|---|---|---|
| Production code, docs, Taskfile, bench | 2686 | 541 | -2145 |
| Pre-existing tests | 1223 | 435 | -788 |
| New golden suite (135 tests) | 0 | 7351 | +7351 |
Estimate at survey time: ~900 prod, ~1300 docs, ~1100 tests. Actual docs+prod is larger than estimated.

## Items
- Merged: golden suite, D2, D3, D5, seed move, W2-A..E, W3-A/B/C/D, W4-A/B/C, D4, BT-1..7, FT-01, 02, 04..09.
- Dropped / rejected by user: D1 (merge service dataclasses with schemas), D6 (store forwarding, a design decision), D7 (errata in seed corpus).
- Blocked (kept on purpose, sole coverage): FT-03 (devAuth wiring), BT-9 (web startup has no openers), parts of FT-06/07/08 and BT-5. FT-10 skipped (optional). FT-7/FE-7 Vuetify-first audit skipped (needs visual check).
- Small accepted losses: SourcesView "no redundant scroll div" markup pin; RecordView to RecordHeader title wiring; filter-parity tests now run under two policies instead of six.

## Open decisions: new findings (cleanup/findings/closeout.yaml, 14)
UI consistency (not covered by the original survey): F1/F2 hand-rolled empty states instead of EmptyState; F3 EmptyState vs NotFoundState spacing/heading level;
F4 LoadingState wrapper; F5 error-title logic copied across five views; F6 alert spacing mb-3/mb-4; F7/F8 "Never" casing and absolute vs relative time;
F9..F11 custom CSS/inline style; F12 history comment; F14 stale .pyc files. F13 (bench import) checked: works as a script, no action.

## Existing bugs pinned by golden tests (not fixed)
- `reader-a` decision on a public namespace gets 404 `record_not_found`.
- A candidate push with an unknown `source_id` gets 401.
- The error for a non-dict namespace entry exposes the internal class name `_NamespaceEntry`.
- Not-indexed list reads `?source=`, entry view reads `source_id`.
- NotIndexedView keeps its list title on a 403.
- `adr_viewer` OIDC audience default still exists in code, config and docs.
