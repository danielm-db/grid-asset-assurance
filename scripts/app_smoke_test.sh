#!/usr/bin/env bash
# Smoke-test the deployed Databricks App end to end (reads from and writes to Lakebase). Output: evidence/07_app/app_smoke_test.log
# Uses a past-storm replay scenario so live work orders are not affected. The OAuth token is never written to the log.
set -euo pipefail
PROFILE="${1:-ct-demo}"
U="https://lgc-grid-assurance-7474654842944208.aws.databricksapps.com"
OUT="$(dirname "$0")/../evidence/07_app"; mkdir -p "$OUT"; LOG="$OUT/app_smoke_test.log"
TOKEN=$(databricks -p "$PROFILE" auth token | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])")
H=(-s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")
SC="REPLAY_2023-04-05"
{
echo "# LGC Storm Readiness app smoke test  $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "## GET /api/health"; curl "${H[@]}" "$U/api/health"; echo
echo "## GET /api/scenarios"; curl "${H[@]}" "$U/api/scenarios"; echo
echo "## GET /api/overview?scenario=LIVE (event + outside-crew decision)"
curl "${H[@]}" "$U/api/overview?scenario=LIVE" | python3 -c "import json,sys;d=json.load(sys.stdin);print(json.dumps({k:d[k] for k in ['as_of','event','outside_crews']},indent=1,ensure_ascii=False));print('depots:',[(x['depot_id'],x['town'],x['line_crews_needed'],x['line_crews_available'],x['shortfall']) for x in d['depots']])"
echo "## GET /api/assets?scenario=$SC (top 5 by expected customer outage hours)"
ASSETS=$(curl "${H[@]}" "$U/api/assets?scenario=$SC")
echo "$ASSETS" | python3 -c "import json,sys;d=json.load(sys.stdin);print('assets returned:',len(d));[print(a['asset_id'],a['name'],a['tier'],a['p'],a['onset'],a['drive_h'],a['customers']) for a in d[:5]]"
AID=$(echo "$ASSETS" | python3 -c "import json,sys;d=json.load(sys.stdin);print([a for a in d if a['is_feeder'] and not a['work_order']][0]['asset_id'])")
echo "## POST /api/workorders  (create INSPECT for $AID)"
R=$(curl "${H[@]}" -X POST "$U/api/workorders" -d "{\"scenario\":\"$SC\",\"asset_ids\":[\"$AID\"],\"action\":\"INSPECT\",\"note\":\"smoke test\"}"); echo "$R"
WO=$(echo "$R" | python3 -c "import json,sys;print(json.load(sys.stdin)['created'][0])")
echo "## POST again (duplicate guard: must skip)"; curl "${H[@]}" -X POST "$U/api/workorders" -d "{\"scenario\":\"$SC\",\"asset_ids\":[\"$AID\"],\"action\":\"INSPECT\"}"; echo
DEP=$(curl "${H[@]}" "$U/api/asset?scenario=$SC&asset_id=$AID" | python3 -c "import json,sys;print(json.load(sys.stdin)['depot_id'])")
CREW=$(curl "${H[@]}" "$U/api/crews?depot_id=$DEP" | python3 -c "import json,sys;print([c for c in json.load(sys.stdin) if not c['busy'] and c['type']=='Line'][0]['crew_id'])")
echo "## POST /api/workorders/$WO/status -> ASSIGNED (crew $CREW)"; curl "${H[@]}" -X POST "$U/api/workorders/$WO/status" -d "{\"status\":\"ASSIGNED\",\"crew_id\":\"$CREW\"}"; echo
echo "## POST backward transition ASSIGNED -> APPROVED (must be rejected: 409)"
curl "${H[@]}" -o /dev/stderr -w "HTTP %{http_code}\n" -X POST "$U/api/workorders/$WO/status" -d '{"status":"APPROVED"}' 2>&1
echo "## POST -> COMPLETED"; curl "${H[@]}" -X POST "$U/api/workorders/$WO/status" -d '{"status":"COMPLETED"}'; echo
echo "## GET /api/asset (work order history read back from Lakebase)"
curl "${H[@]}" "$U/api/asset?scenario=$SC&asset_id=$AID" | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['name'],d['tier'],d['p'],'onset',d['onset'],'drive_h',d['drive_h']);print(json.dumps(d['work_orders'],indent=1))"
echo "## GET /api/workorders summary ($SC)"; curl "${H[@]}" "$U/api/workorders?scenario=$SC" | python3 -c "import json,sys;print(json.load(sys.stdin)['summary'])"
echo "## GET /api/briefs?scenario=LIVE (first brief)"; curl "${H[@]}" "$U/api/briefs?scenario=LIVE" | python3 -c "import json,sys;d=json.load(sys.stdin);print(len(d),'briefs');print(d[0]['region']);print(d[0]['brief_md'])"
echo "## POST /api/ask (Genie)"; curl "${H[@]}" -X POST "$U/api/ask" -d '{"question":"Which depots have a line-crew shortfall in the live forecast?"}' | python3 -c "import json,sys;d=json.load(sys.stdin);print(d.get('description') or d.get('text'));print(d['columns']);[print(r) for r in d['rows'][:10]]"
echo "## GET /api/model"; curl "${H[@]}" "$U/api/model"; echo
} > "$LOG" 2>&1
echo "wrote $LOG"
