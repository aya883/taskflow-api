#!/usr/bin/env bash
# Generates traffic (incl. some 404/422 errors) so the Grafana dashboard and Jaeger have data.
# Usage: scripts/load.sh [base_url] [iterations]
BASE="${1:-http://localhost:8000}"; N="${2:-200}"
for i in $(seq 1 "$N"); do
  ID=$(curl -s -X POST "$BASE/tasks" -H 'Content-Type: application/json' -d "{\"title\":\"task $i\"}" \
        | python3 -c 'import sys,json;print(json.load(sys.stdin).get("id",""))' 2>/dev/null)
  curl -s "$BASE/tasks" > /dev/null
  [ $((i % 3)) -eq 0 ] && curl -s -X PATCH "$BASE/tasks/$ID" -H 'Content-Type: application/json' -d '{"done":true}' > /dev/null
  [ $((i % 10)) -eq 0 ] && curl -s "$BASE/tasks/does-not-exist" > /dev/null                      # 404
  [ $((i % 15)) -eq 0 ] && curl -s -X POST "$BASE/tasks" -H 'Content-Type: application/json' -d '{}' > /dev/null  # 422
  [ $((i % 5)) -eq 0 ] && curl -s -X DELETE "$BASE/tasks/$ID" > /dev/null
done
echo "Sent ~$((N * 2)) requests to $BASE"
