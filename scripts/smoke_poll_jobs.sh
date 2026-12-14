#!/usr/bin/env bash
# Smoke-test poll jobs and the per-namespace ingest runners of the
# running demo stack (`task demo`).
#
# Usage: scripts/smoke_poll_jobs.sh   (or `task demo:poll`)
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
#   DEMO_COMPOSE   the compose command with its project flags (default:
#                  "${COMPOSE:-docker compose} -p adriano-demo")
#   COMPOSE        the compose program, e.g. "podman compose"
#   ADRIANO_PORT   host port of the web service (default 8180)
#   BASE_URL       overrides the URL built from ADRIANO_PORT
#
# Needs curl and python3. The demo stack has dev auth enabled; the
# script signs in as an admin through POST /auth/dev/login.
set -euo pipefail

base_url="${BASE_URL:-http://localhost:${ADRIANO_PORT:-8180}}"
compose_cmd="${DEMO_COMPOSE:-${COMPOSE:-docker compose} -p adriano-demo}"
read -r -a compose <<<"$compose_cmd"
workdir="$(mktemp -d)"
cookie=""
runner_stopped=0

fail() {
  echo "SMOKE FAIL: $*" >&2
  exit 1
}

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

# json_get FILE KEY... -> the value at that path, "" when absent.
json_get() {
  python3 -c '
import json, sys

value = json.load(open(sys.argv[1]))
for key in sys.argv[2:]:
    if isinstance(value, list):
        value = next((v for v in value if v.get("namespace") == key), None)
    elif isinstance(value, dict):
        value = value.get(key)
    else:
        value = None
    if value is None:
        break
print("" if value is None else value)
' "$@"
}

# api METHOD PATH [BODY] -> sets $status and $body_file, $location.
api() {
  local method="$1" path="$2" body="${3:-}"
  local args=(-sS -D "$workdir/headers" -o "$workdir/body"
    -w '%{http_code}' -X "$method"
    -H "Cookie: $cookie" -H 'X-Adriano-CSRF: 1' -H "Origin: $base_url")
  if [ -n "$body" ]; then
    args+=(-H 'Content-Type: application/json' -d "$body")
  fi
  body_file="$workdir/body"
  status="$(curl "${args[@]}" "$base_url$path")"
  location="$(grep -i '^location:' "$workdir/headers" | head -n 1 |
    cut -d: -f2- | tr -d '\r' | sed -E 's/^ +//' || true)"
}

# sign_in: the __Host- session cookie is not kept by curl's cookie jar
# over plain http, so it is read from the response and passed by hand.
sign_in() {
  cookie="$(curl -sS -D - -o /dev/null -X POST \
    -H 'X-Adriano-CSRF: 1' -H "Origin: $base_url" \
    -H 'Content-Type: application/json' \
    -d '{"sub": "smoke", "name": "Smoke test", "roles": ["admin"]}' \
    "$base_url/auth/dev/login" | tr -d '\r' |
    sed -n 's/^[Ss]et-[Cc]ookie: \(__Host-adriano-session=[^;]*\).*/\1/p' |
    head -n 1)"
  [ -n "$cookie" ] || fail "dev login returned no session cookie"
}

# healthz_runners -> the `runners` value of /healthz.
healthz_runners() {
  curl -fsS -o "$workdir/healthz" "$base_url/healthz" || return 1
  json_get "$workdir/healthz" runners
}

# wait_until SECONDS DESCRIPTION COMMAND... -> fail after the deadline.
wait_until() {
  local seconds="$1" description="$2"
  shift 2
  local deadline=$((SECONDS + seconds))
  until "$@"; do
    [ "$SECONDS" -lt "$deadline" ] ||
      fail "$description did not happen within ${seconds}s"
    sleep 1
  done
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

runners_ok() {
  [ "$(healthz_runners)" = ok ]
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
wait_until 60 "the web service answering /healthz" \
  curl -fsS -o /dev/null "$base_url/healthz"
sign_in

echo "== a platform job runs on its runner"
wait_until 60 "both runners being live" runners_ok
enqueue platform
wait_until 60 "the platform job finishing" job_is_done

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
wait_until 30 "the runners route showing the runner stopped" runner_not_live
[ "$(healthz_runners)" = stale ] ||
  fail "/healthz runners is '$(healthz_runners)', want stale"

echo "== the job finishes once the runner is back"
"${compose[@]}" start runner-payments >/dev/null
runner_stopped=0
wait_until 90 "the payments job finishing" job_is_done
wait_until 60 "both runners being live" runners_ok

echo "SMOKE OK: poll jobs"
