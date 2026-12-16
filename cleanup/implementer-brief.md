# Implementer brief
FIRST STEP, before reading anything: your worktree may start from an OLD commit. Run `git reset --hard 7370a77` in your worktree, then verify `ls backend/tests/_golden frontend/tests/_golden` exist; if not, return `failed wrong base`. You are in your own git worktree. Make ONLY the change described in your item, in the files it owns. Add nothing unasked.
Findings with evidence: /home/exhuma/work/adriano/cleanup/findings/<area>.yaml (absolute path; the worktree lacks cleanup/). Frozen: nothing is frozen (no users yet) except what the item says; keep user-visible behaviour otherwise.
Never weaken or delete a test to make it pass, unless the item says that test guards the removed code. Golden tests live in backend/tests/_golden and frontend/tests/_golden.
Gate (run what is relevant; backend tests need YOUR database, set it for every pytest call):
  export ADRIANO_TEST_DATABASE_URL=postgresql://adriano:adriano@localhost:55432/adriano_test_N   (N given in your item; if none, avoid DB tests)
  cd backend && uv run pytest -q -p no:cacheprovider && uv run ruff check . && uv run ruff format --check .
  cd frontend && (npm ci if node_modules missing) && env -u VITE_DEV_AUTH npm run test && npm run lint && npm run typecheck
Commit once (50/72 message, imperative subject, wrapped body, why not what) ending with exactly:
Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_0133S7Zi7FYnTn2NQCqFXPtj
Return in <=10 lines: `done <sha>`, `blocked: api|scope <reason>` or `failed <reason>`, plus lines removed/added.
