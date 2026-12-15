#!/usr/bin/env bash
# End-to-end test of the deployed Databricks App: assistant -> proposal -> confirm -> assign -> guard rails -> readiness.
# Runs in a past-storm TRAINING scenario so live operations are untouched. Output: evidence/07_app/app_smoke_test.log
# The OAuth token is never written to the log.
set -euo pipefail
PROFILE="${1:-ct-demo}"
U="https://lgc-grid-assurance-7474654842944208.aws.databricksapps.com"
OUT="$(dirname "$0")/../evidence/07_app"; mkdir -p "$OUT"; LOG="$OUT/app_smoke_test.log"
TOKEN=$(databricks -p "$PROFILE" auth token | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])")
H=(-s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json")
SC="REPLAY_2025-03-30"
J() { python3 -c "import json,sys;d=json.load(sys.stdin);$1"; }
{
echo "# LGC Storm Readiness: end-to-end app test  $(date -u +%Y-%m-%dT%H:%M:%SZ)   scenario=$SC (training)"
echo; echo "## 1. Readiness before any action"
curl "${H[@]}" "$U/api/readiness?scenario=$SC" | J "print({k:d[k] for k in ['assets_at_risk','coverage_pct','planned_pct','customers_ready','est_outage_hours_avoided','est_cost_avoided_cad','crews_staged_before_onset','crews_needed']})"

echo; echo "## 2. Assistant: one request -> one proposal to create orders AND assign crews (nothing written yet)"
Q="Position crews now at the 6 feeders with the most customers at risk that have no work order yet"
echo "USER: $Q"
R=$(curl "${H[@]}" -X POST "$U/api/assistant" -d "{\"scenario\":\"$SC\",\"message\":\"$Q\",\"history\":[]}")
echo "$R" | J "print('TOOLS:', ' -> '.join(d['trace']));print('ASSISTANT:', d['reply'][:900]);p=d.get('proposal') or {};print('PROPOSAL:', p.get('proposal_id'), p.get('kind'), len(p.get('items',[])), 'items');print('IMPACT:', json.dumps(p.get('impact',{}))[:700])"
PID=$(echo "$R" | J "print(d['proposal']['proposal_id'])")
echo; echo "## 3. Work orders before confirm (must be unchanged)"
curl "${H[@]}" "$U/api/workorders?scenario=$SC" | J "print('open orders:', sum(1 for w in d['items'] if w['status'] not in ('COMPLETED','CANCELLED')))"

echo; echo "## 4. User confirms proposal $PID"
C=$(curl "${H[@]}" -X POST "$U/api/proposals/$PID/confirm")
echo "$C" | J "r=d['result'];b=d['readiness_before'];a=d['readiness_after'];print('created:',len(r['created']),'assigned:',len(r['assigned']),'skipped:',len(r['skipped']));print('CREW COVERAGE %:',b['coverage_pct'],'->',a['coverage_pct'],'| customers readied:',b['customers_ready'],'->',a['customers_ready'],'| customer-hours avoided (est):',b['est_outage_hours_avoided'],'->',a['est_outage_hours_avoided'],'| value C$',b['est_cost_avoided_cad'],'->',a['est_cost_avoided_cad'])"
echo "## 4b. Confirming the same proposal twice is rejected"
curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/proposals/$PID/confirm" 2>&1

echo; echo "## 5. Two-step variant: create vegetation orders without crews, then ask the assistant to assign crews"
R1b=$(curl "${H[@]}" -X POST "$U/api/assistant" -d "{\"scenario\":\"$SC\",\"message\":\"Create vegetation clearing orders for the 3 overdue high-risk feeders with the most customers and no work order. Do not assign crews yet.\",\"history\":[]}")
echo "$R1b" | J "print('TOOLS:', ' -> '.join(d['trace']));p=d.get('proposal') or {};print('PROPOSAL:', p.get('proposal_id'), p.get('kind'), len(p.get('items',[])), 'items; crews planned:', (p.get('impact') or {}).get('crews_planned'))"
curl "${H[@]}" -X POST "$U/api/proposals/$(echo "$R1b" | J "print(d['proposal']['proposal_id'])")/confirm" | J "print('created:', len(d['result']['created']), 'assigned:', len(d['result']['assigned']))"
Q2="Assign crews to the approved work orders, borrowing from the nearest depot if one is short"
echo "USER: $Q2"
R2=$(curl "${H[@]}" -X POST "$U/api/assistant" -d "{\"scenario\":\"$SC\",\"message\":\"$Q2\",\"history\":[]}")
echo "$R2" | J "print('TOOLS:', ' -> '.join(d['trace']));print('ASSISTANT:', d['reply'][:600]);p=d.get('proposal') or {};print('PROPOSAL:', p.get('proposal_id'), p.get('kind'));print('IMPACT:', json.dumps(p.get('impact',{})))"
PID2=$(echo "$R2" | J "print(d['proposal']['proposal_id'])")
C2=$(curl "${H[@]}" -X POST "$U/api/proposals/$PID2/confirm")
echo "$C2" | J "r=d['result'];b=d['readiness_before'];a=d['readiness_after'];print('assigned:',len(r['assigned']),'skipped:',len(r['skipped']));print('READINESS %:',b['coverage_pct'],'->',a['coverage_pct'],'| customers readied:',b['customers_ready'],'->',a['customers_ready'],'| outage hours avoided (est):',b['est_outage_hours_avoided'],'->',a['est_outage_hours_avoided'],'| C$',b['est_cost_avoided_cad'],'->',a['est_cost_avoided_cad'],'| crews staged:',a['crews_staged_before_onset'],'/',a['crews_needed'])"

echo; echo "## 6. Guard rails"
WO=$(curl "${H[@]}" "$U/api/workorders?scenario=$SC" | J "print([w['id'] for w in d['items'] if w['status']=='ASSIGNED'][0])")
BUSY=$(curl "${H[@]}" "$U/api/workorders?scenario=$SC" | J "print([w['crew'] for w in d['items'] if w['status']=='ASSIGNED'][0])")
echo "skip a step ASSIGNED -> COMPLETED (expect 409):"; curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/workorders/$WO/status" -d '{"status":"COMPLETED"}' 2>&1
echo "cancel without a reason (expect 400):"; curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/workorders/$WO/status" -d '{"status":"CANCELLED"}' 2>&1
NEWP=$(curl "${H[@]}" -X POST "$U/api/proposals" -d "{\"scenario\":\"$SC\",\"asset_ids\":[\"$(curl "${H[@]}" "$U/api/assets?scenario=$SC" | J "print([a['asset_id'] for a in d if a['is_feeder'] and not a['work_order']][0])")\"],\"action\":\"PRE_STAGE_CREW\"}" | J "print(d['proposal_id'])")
curl "${H[@]}" -X POST "$U/api/proposals/$NEWP/confirm" > /dev/null
WO2=$(curl "${H[@]}" "$U/api/workorders?scenario=$SC" | J "print([w['id'] for w in d['items'] if w['status']=='APPROVED'][0])")
echo "assign a crew that is already busy ($BUSY) (expect 409):"; curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/workorders/$WO2/status" -d "{\"status\":\"ASSIGNED\",\"crew_id\":\"$BUSY\"}" 2>&1
echo "low-risk / unknown asset in a proposal is dropped (expect 409 No eligible assets):"; curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/proposals" -d "{\"scenario\":\"$SC\",\"asset_ids\":[\"NOT-AN-ASSET\"],\"action\":\"PATROL\"}" 2>&1
echo "cancel with a reason (expect 200):"; curl "${H[@]}" -o /dev/stderr -w " HTTP %{http_code}\n" -X POST "$U/api/workorders/$WO2/status" -d '{"status":"CANCELLED","reason":"smoke test cleanup"}' 2>&1

echo; echo "## 7. Assistant answers an analytical question through Genie"
R3=$(curl "${H[@]}" -X POST "$U/api/assistant" -d "{\"scenario\":\"$SC\",\"message\":\"How did the risk list compare with the condition-only ranking on each past storm?\",\"history\":[]}")
echo "$R3" | J "print('TOOLS:', ' -> '.join(d['trace']));print('ASSISTANT:', d['reply'][:900])"

echo; echo "## 8. Audit trail: proposals and work-order events"
curl "${H[@]}" "$U/api/workorders?scenario=$SC" | J "[print(w['id'], w['status'], w['crew'], w['source'], w['proposal_id'], w['created_by']) for w in d['items'][:12]]"
echo; echo "## 9. Handover export (first lines)"; curl "${H[@]}" "$U/api/workorders/handover.csv?scenario=$SC" | head -5
} > "$LOG" 2>&1
sed -i '' 's/[A-Za-z0-9._%+-]*@databricks\.com/builder@example.com/g' "$LOG"
echo "wrote $LOG"
