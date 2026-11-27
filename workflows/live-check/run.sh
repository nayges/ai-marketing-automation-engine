#!/usr/bin/env bash
# Live check of the three workflows against a real n8n and the running marketing API (demo mode). RESETS the demo database.
# Needs: n8n CLI (N8N_BIN), backend on $MARKETING_API_URL (default http://127.0.0.1:8130), jq, curl.
# Uses a throw-away n8n user folder. Nothing is published or sent.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$HERE/../.."
N8N_BIN="${N8N_BIN:-n8n}"; export N8N_PORT="${N8N_PORT:-5292}"
export N8N_USER_FOLDER="${N8N_USER_FOLDER:-/tmp/n8n-marketing-live}" N8N_DIAGNOSTICS_ENABLED=false N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=false
export MARKETING_API_URL="${MARKETING_API_URL:-http://127.0.0.1:8130}" N8N_BLOCK_ENV_ACCESS_IN_NODE=false N8N_RUNNERS_ENABLED=false
API=$MARKETING_API_URL; N="http://localhost:$N8N_PORT/webhook"; CSV="$ROOT/sample-data/metrics"
rm -rf "$N8N_USER_FOLDER"
"$N8N_BIN" --version
"$N8N_BIN" import:credentials --input="$HERE/test-credentials.json" 2>&1 | tail -1
"$N8N_BIN" import:workflow --separate --input="$ROOT/workflows/" 2>&1 | tail -1
"$N8N_BIN" update:workflow --all --active=true >/dev/null 2>&1
"$N8N_BIN" start > /tmp/n8n-marketing-live.log 2>&1 & N8N_PID=$!
trap 'kill $N8N_PID 2>/dev/null' EXIT
for _ in $(seq 1 120); do grep -q "Editor is now accessible" /tmp/n8n-marketing-live.log && break; sleep 1; done
echo "activated: $(grep -c 'Activated workflow' /tmp/n8n-marketing-live.log)/3"
pass=0; fail=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1 (got '$2', want '$3')"; fail=$((fail+1)); fi; }
send() { curl -s -w '\n%{http_code}' -XPOST "$N/mkt-metrics" -H 'Content-Type: text/csv' --data-binary "@$1"; }

curl -s -XPOST "$API/api/demo/reset" >/dev/null
curl -s -XPOST "$API/api/demo/load" -H 'Content-Type: application/json' -d '{"include_metrics": false}' >/dev/null
R=$(send "$CSV/01-q4-launch-daily.csv"); check "1 daily CSV imported (created=true)" "$(head -1 <<<"$R" | jq .created)" true
check "1 all 285 rows inserted" "$(head -1 <<<"$R" | jq .inserted)" 285
check "1 empty cells kept as missing" "$(head -1 <<<"$R" | jq .missing)" 8
R=$(send "$CSV/01-q4-launch-daily.csv"); check "1 same file again is idempotent (created=false)" "$(head -1 <<<"$R" | jq .created)" false
R=$(send "$CSV/03-invalid-rows-example.csv"); check "1 invalid rows rejected with reasons" "$(head -1 <<<"$R" | jq .rejected)" 6
check "1 valid rows of a mixed file still imported" "$(head -1 <<<"$R" | jq .inserted)" 2
printf 'not,a,metrics\nfile,at,all\n' > /tmp/mkt-not-metrics.csv
check "1 unknown layout refused -> 422" "$(send /tmp/mkt-not-metrics.csv | tail -1)" 422

WANT=$(curl -s "$API/api/assets?status=in_review" | jq length)
R=$(curl -s "$N/mkt-approval-digest"); check "2 digest counts drafts in review" "$(jq .awaiting_review <<<"$R")" "$WANT"
check "2 digest lists oldest first" "$(jq '[.items[].hours_waiting] == ([.items[].hours_waiting] | sort | reverse)' <<<"$R")" true

BEFORE=$(curl -s "$API/api/schedules" | jq '[.[] | select(.state=="published_manually")] | length')
WANT=$(curl -s "$API/api/schedules" | python3 -c 'import json,sys,datetime as d; h=d.datetime.now(d.timezone.utc)+d.timedelta(hours=72); print(sum(1 for s in json.load(sys.stdin) if s["state"] in ("ready","awaiting_approval","at_risk") and d.datetime.fromisoformat(s["publish_at"])<=h))')
R=$(curl -s "$N/mkt-publication-reminder"); check "3 reminder lists slots due in 72h" "$(jq .next_72h <<<"$R")" "$WANT"
check "3 reminder published nothing" "$(curl -s "$API/api/schedules" | jq '[.[] | select(.state=="published_manually")] | length')" "$BEFORE"
echo "RESULT: $pass passed, $fail failed"
[[ $fail -eq 0 ]]
