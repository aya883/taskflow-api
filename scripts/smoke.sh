#!/usr/bin/env bash
# Smoke test against a running instance. Usage: scripts/smoke.sh [base_url]
set -euo pipefail
BASE="${1:-http://localhost:8000}"
echo "Smoke testing $BASE"
curl -fsS "$BASE/health" | grep -q '"ok"'
ID=$(curl -fsS -X POST "$BASE/tasks" -H 'Content-Type: application/json' \
      -d '{"title":"smoke test","description":"created by CI"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -fsS "$BASE/tasks/$ID" | grep -q 'smoke test'
curl -fsS -X PATCH "$BASE/tasks/$ID" -H 'Content-Type: application/json' -d '{"done":true}' | grep -q '"done":true'
curl -fsS "$BASE/metrics" | grep -q 'http_requests_total'
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE "$BASE/tasks/$ID")" = "204"
echo "Smoke test passed"
