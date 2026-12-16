# HANDOVER: temporary cleanup-run files

**Everything under `cleanup/` is temporary working material of the `/cleanup` run.
Remove it before this branch is merged:**

    git rm -r cleanup && git commit -m "chore: Remove temporary cleanup run files"

Do this as the last commit on the branch, and check `git ls-files cleanup` prints nothing before opening or merging a PR.
Do not add other files here that the project needs. Keep `.claude/` and `assets/` out of commits.

## Where things stand
Branch `cleanup/run-1`, based on `fa07ea9` (the head of `feat/namespace-runners`, not master). 34 commits, head `234af66` at handover.
The approved work is done and green: backend 2565 tests, frontend 1030 tests, lint, typecheck and `task docs` pass.
Totals and the list of merged, dropped and blocked items are in `report.md`. Item state is in `plan.yaml`.

## What is left (nothing here is approved yet)
1. `findings/closeout.yaml`: 14 new findings (F1-F14) from the close-out survey, mostly UI consistency across views
   (empty/loading/error states, alert spacing, "Never" casing, absolute vs relative time, repeated error-title logic).
   Turn them into items, present them to the user in batches with a recommendation, and execute only what the user approves.
   Consistency fixes change what users see, so each needs approval. The user values UI consistency explicitly.
2. Skipped earlier: FE-7 (Vuetify-first CSS audit), which needs someone to look at the running UI.
3. Optional leftovers: the `pollStatusLabel` `default:` arm in `frontend/src/utils/labels/sources.ts`, `SourceProblemItem` in `utils/sourceErrors.ts`, `DiffLineKind` in `utils/diff.ts`.
4. Rejected by the user, do not re-propose: D1 (merge service dataclasses with schemas `*Out`), D6 (store forwarding layer), D7 (drop errata from seed corpus).
5. Pinned existing bugs are listed in `report.md`. They are not fixed and need a user decision.
6. Finish: remove `cleanup/` (see top), then open the PR.

## Rules of the run (see charter.md, behaviours.md)
- User-visible behaviour and public interfaces change only with user approval. The golden suite (`backend/tests/_golden`, `frontend/tests/_golden`) is the gate. Never weaken a test to make it pass.
- One work item = one commit. Disjoint file ownership. Ask the user in batches of up to 4 decisions, each with a recommendation.
- `CLAUDE.md` rules apply: call quartermaster `resolve_kits` before planning or changing; Vuetify first, custom CSS only as a last resort with theme variables and a comment (ADR 0017).
- Commit trailers: `Co-Authored-By: <model> <noreply@anthropic.com>` and the session link.

## How to run the gates (serial; never several full suites at once)
- Backend: `cd backend && ADRIANO_TEST_DATABASE_URL=postgresql://adriano:adriano@localhost:55432/adriano_test uv run pytest -q -p no:cacheprovider`, then `uv run ruff check .` and `uv run ruff format --check .`.
  Needs the Postgres container `adriano-db` on port 55432. If a test database has a stale alembic revision, drop and recreate it.
- Frontend: `cd frontend && npx vitest run --maxWorkers=2`, then `npm run lint` and `npm run typecheck`.
- Docs: `task docs`. It fails if a local `.env` enables dev auth without `ADRIANO_SESSION_KEY` (existing hook `_write_openapi`); export a Fernet key to work around it.
- Memory: parallel full suites and many parallel agents caused an OOM kill once. Run at most two frontend agents and one backend suite at a time.

## Working with agents
- `implementer-brief.md` and `surveyor-brief.md` are the briefs used. Their absolute paths (`/home/exhuma/work/adriano/...`) belong to the original machine: use the relative `cleanup/` paths instead.
- Agent worktrees start from an old commit: the brief's first step is `git reset --hard <run-branch head>`. Update that sha in the brief after each integration.
- Integrate approved commits by cherry-pick, one at a time. On conflict, abort and re-implement on the new head; never hand-merge.
- Review routing: haiku for mechanical items, sonnet for local items with a sonnet reviewer, opus reviewer for structural items. Reviewers do not see the implementer's explanation.
- A test that is the only coverage of a behaviour is kept or converted to a golden test, never deleted.

## Files
`report.md` final report | `plan.yaml` state | `charter.md` scope and gates | `behaviours.md` confirmed features |
`findings/*.yaml` surveyor output (`closeout.yaml` is the newest) | `tools/` vulture, jscpd and knip output | `*-brief.md` agent briefs.
