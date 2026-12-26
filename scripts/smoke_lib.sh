# Shared helpers of the smoke scripts (smoke_test_image.sh,
# smoke_poll_jobs.sh) and of `task demo:wait-runners`. Source it; it
# runs nothing by itself and sets no shell options: the caller sets
# `set -euo pipefail`.
#
# Variables a caller provides before using a helper:
#   headers_file   response headers file, read by header
#   base_url       web address, read by healthz_runners / runners_ok

fail() {
  echo "SMOKE FAIL: $*" >&2
  exit 1
}

# header NAME -> value of the response header in $headers_file
# (case-insensitive); fails when the header is absent.
header() {
  grep -i "^$1:" "$headers_file" | head -n 1 | cut -d: -f2- |
    tr -d '\r' | sed -E 's/^ +//'
}

# json_get FILE KEY... -> the value at that path, "" when absent. A
# list on the way is searched for the item whose `namespace` is KEY.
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

# wait_until SECONDS MESSAGE COMMAND... -> runs COMMAND once a second
# until it succeeds; fails with "MESSAGE within SECONDSs" otherwise.
wait_until() {
  local seconds="$1" message="$2"
  shift 2
  local deadline=$((SECONDS + seconds))
  until "$@"; do
    [ "$SECONDS" -lt "$deadline" ] || fail "$message within ${seconds}s"
    sleep 1
  done
}

# healthz_runners -> the `runners` value of $base_url/healthz.
healthz_runners() {
  local body
  body="$(curl -fsS "$base_url/healthz" 2>/dev/null)" || return 1
  json_get /dev/stdin runners <<<"$body"
}

# runners_ok -> succeeds while /healthz reports every runner live.
runners_ok() {
  [ "$(healthz_runners)" = ok ]
}
