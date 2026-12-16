# Cleanup charter (draft, detected)

- scope: backend/app, backend/tests, frontend/src, frontend/tests, scripts, samples, deploy, docs
- out of scope: generated files (frontend/src/types/openapi.ts, frontend/openapi.json, lockfiles, docs/_generated, docs/_build)
- frozen interfaces: HTTP routes/payloads (openapi), catalog.yaml config keys, DB schema (alembic), push-token API, CLI flags of `poll`/`runner`
- gate:
  - cd backend && uv run pytest
  - cd backend && uv run ruff check . && uv run ruff format --check .
  - cd frontend && env -u VITE_DEV_AUTH npm run test && npm run lint && npm run typecheck
  - db: `task db:up` (postgres container adriano-db, already running)
- golden path: backend/tests/_golden, frontend/tests/_golden
- wave_size: 5, max_parallel: 3, open_prs: false, test_prune: true
- commit cleanup/: no
- commit style: 50/72 (quartermaster module-version-control), one item per commit
