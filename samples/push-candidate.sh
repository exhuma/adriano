#!/usr/bin/env bash
# Push one ADR Markdown file to adriano as a candidate, the way a CI job
# pushes a candidate from a feature branch (see
# docs/operator/ci-push.rst).
#
# Usage:
#   samples/push-candidate.sh <file.md> <project> <ref> \
#     [delivery_id] [path]
#
# `path` is the file's path inside the project (used for title/date
# fallbacks and provenance). Pass an explicit `errata/<file>.md` path to
# keep an erratum candidate where it would land once published.
#
# A push token belongs to one source, so the candidate lands in that
# source's space (the push body names neither). The project must belong to
# the source. In the demo, a source reads one project of the same name.
#
# Example (the "use Redis" candidate demo, against the demo stack; the
# tokens are in .demo-tokens.env):
#   source .demo-tokens.env
#   ADRIANO_PUSH_TOKEN=$ADRIANO_PUSH_TOKEN_PLATFORM \
#     samples/push-candidate.sh \
#     samples/candidates/2026-01-05-use-redis-for-caching.md \
#     platform feature/redis-cache
#
# Example (an erratum candidate, which corrects a payments ADR):
#   ADRIANO_PUSH_TOKEN=$ADRIANO_PUSH_TOKEN_PAYMENTS \
#     samples/push-candidate.sh \
#     samples/candidates/2026-02-01-erratum-ledger-snapshot-cadence.md \
#     payments feature/erratum-ledger-snapshot-cadence "" \
#     doc/decisions/errata/2026-02-01-erratum-ledger-snapshot-cadence.md
#
# Env vars:
#   ADRIANO_PUSH_TOKEN    The push token of the source. Required.
#   ADRIANO_API_BASE_URL  Base URL of the running API (default:
#                         http://localhost:8180, the demo container's
#                         published port).
set -euo pipefail

usage="usage: push-candidate.sh <file.md> <project> <ref> [delivery_id] [path]"
file="${1:?$usage}"
project="${2:?$usage}"
ref="${3:?$usage}"
delivery_id="${4:-}"
path="${5:-}"
token="${ADRIANO_PUSH_TOKEN:?set it to the push token of the source}"

api_base="${ADRIANO_API_BASE_URL:-http://localhost:8180}"

if [ ! -f "$file" ]; then
  echo "error: no such file: $file" >&2
  exit 1
fi

# Extract the record's uuid from its YAML frontmatter (first `uuid:` line
# inside the leading --- ... --- block). jq is deliberately not required;
# JSON is built with python3's json.dumps so content escaping (quotes,
# newlines, unicode) is always correct.
adr_uuid="$(python3 - "$file" <<'PY'
import sys

path = sys.argv[1]
with open(path, "r", encoding="utf-8") as fh:
    lines = fh.readlines()

if not lines or lines[0].strip() != "---":
    sys.exit("no YAML frontmatter found")

uuid_value = ""
for line in lines[1:]:
    if line.strip() == "---":
        break
    stripped = line.strip()
    if stripped.startswith("uuid:"):
        uuid_value = stripped.split(":", 1)[1].strip()
        break

if not uuid_value:
    sys.exit("no `uuid:` field found in frontmatter")
print(uuid_value)
PY
)"

body="$(python3 - "$file" "$project" "$adr_uuid" "$ref" \
    "$delivery_id" "$path" <<'PY'
import json
import sys

file_path, project, adr_uuid, ref, delivery_id, path = sys.argv[1:7]

with open(file_path, "r", encoding="utf-8") as fh:
    content = fh.read()

payload = {
    "project": project,
    "adr_uuid": adr_uuid,
    "ref": ref,
    "content": content,
}
if delivery_id:
    payload["delivery_id"] = delivery_id
if path:
    payload["path"] = path

print(json.dumps(payload))
PY
)"

echo "PUT $api_base/api/v1/candidates" \
  "(project=$project ref=$ref uuid=$adr_uuid)" >&2

curl -fsS -X PUT "$api_base/api/v1/candidates" \
  -H "Authorization: Bearer $token" \
  -H "Content-Type: application/json" \
  --data-binary "$body"
echo
