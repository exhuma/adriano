#!/usr/bin/env bash
# Smoke-test poll jobs and the per-namespace ingest runners of the
# running demo stack (`task demo`).
#
# Usage: task demo:poll
#
# Checks, in order:
#   1. a poll job of the `platform` namespace is picked up by its
#      runner and ends `done`;
#   2. the web container holds no GitLab access token variable;
#   3. with the `payments` runner stopped, a payments job stays
#      pending, the runners route shows the runner as stopped or
#      stale and /healthz reports `runners: stale`;
#   4. once the runner starts again, the job finishes and /healthz
#      reports `runners: ok`.
#
# Environment:
#   DEMO_COMPOSE   the compose command with its project flags (set by
#                  `task demo:poll`)
#   ADRIANO_PORT   host port of the web service (default 8180)
#   BASE_URL       overrides the URL built from ADRIANO_PORT
#
# Needs curl and python3. The script signs in as the test user
# `operator` of the demo's identity provider.
set -euo pipefail

base_url="${BASE_URL:-http://localhost:${ADRIANO_PORT:-8180}}"
compose_cmd="${DEMO_COMPOSE:?run this through \`task demo:poll\`}"
read -r -a compose <<<"$compose_cmd"
workdir="$(mktemp -d)"
cookie=""
runner_stopped=0

# shellcheck source=smoke_lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/smoke_lib.sh"

cleanup() {
  status=$?
  # Never leave the demo without its payments runner.
  if [ "$runner_stopped" = 1 ]; then
    "${compose[@]}" start runner-payments >/dev/null 2>&1 || true
  fi
  rm -rf "$workdir"
  exit "$status"
}
trap cleanup EXIT

# api METHOD PATH [BODY] -> sets $status and $body_file, $location.
api() {
  local method="$1" path="$2" body="${3:-}"
  local args=(-sS -D "$workdir/headers" -o "$workdir/body"
    -w '%{http_code}' -X "$method"
    -H "Cookie: $cookie" -H 'X-CSRF-Protection: 1')
  if [ -n "$body" ]; then
    args+=(-H 'Content-Type: application/json' -d "$body")
  fi
  headers_file="$workdir/headers"
  body_file="$workdir/body"
  status="$(curl "${args[@]}" "$base_url$path")"
  location="$(header location || true)"
}

sign_in() {
  cookie="__Host-adriano-session=$("$(dirname "${BASH_SOURCE[0]}")/demo_sign_in.py" \
    "$base_url" operator)" || fail "could not sign in"
}

# enqueue NAMESPACE -> sets $job_path (the job's address).
enqueue() {
  api POST "/api/v1/ns/$1/sources/jobs" '{"source_id": null}'
  [ "$status" = 202 ] ||
    fail "POST jobs of $1 returned $status, want 202: $(cat "$body_file")"
  job_path="$location"
  [ -n "$job_path" ] || fail "POST jobs of $1 sent no Location header"
}

# fetch_job -> sets $job_state from the job at $job_path.
fetch_job() {
  api GET "$job_path"
  [ "$status" = 200 ] || fail "GET $job_path returned $status, want 200"
  job_state="$(json_get "$body_file" state)"
}

job_is_done() {
  fetch_job
  [ "$job_state" != failed ] ||
    fail "the job failed: $(json_get "$body_file" error message)"
  [ "$job_state" = done ]
}

runner_not_live() {
  api GET /api/v1/sources/runners
  [ "$status" = 200 ] || fail "GET runners returned $status, want 200"
  case "$(json_get "$body_file" payments state)" in
    stopped | stale) return 0 ;;
    *) return 1 ;;
  esac
}

echo "== sign in"
wait_until 60 "the web service did not answer /healthz" \
  curl -fsS -o /dev/null "$base_url/healthz"
sign_in

echo "== a platform job runs on its runner"
wait_until 60 "the runners did not both become live" runners_ok
enqueue platform
wait_until 60 "the platform job did not finish" job_is_done

echo "== the web holds no GitLab token"
count="$("${compose[@]}" exec -T adriano sh -c 'env | grep -c GITLAB || true')"
[ "$count" = 0 ] || fail "the web container has $count GITLAB variables"

echo "== a payments job waits while its runner is stopped"
runner_stopped=1
"${compose[@]}" stop runner-payments >/dev/null
enqueue payments
hold=$((SECONDS + 5))
while [ "$SECONDS" -lt "$hold" ]; do
  fetch_job
  [ "$job_state" = pending ] ||
    fail "the payments job left pending without a runner"
  sleep 1
done
wait_until 30 "the runners route did not show the runner stopped" \
  runner_not_live
[ "$(healthz_runners)" = stale ] ||
  fail "/healthz runners is '$(healthz_runners)', want stale"

echo "== the job finishes once the runner is back"
"${compose[@]}" start runner-payments >/dev/null
runner_stopped=0
wait_until 90 "the payments job did not finish" job_is_done
wait_until 60 "the runners did not both become live" runners_ok

echo "SMOKE OK: poll jobs"
