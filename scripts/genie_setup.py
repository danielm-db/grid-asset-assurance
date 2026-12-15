"""Create (or show) the Genie space for the Grid Asset Assurance prototype.

Usage: python3 scripts/genie_setup.py [--profile ct-demo]
Writes the space id to scripts/.genie_space_id (gitignored is not required: the id is not a secret).
"""
import argparse, json, subprocess, uuid, pathlib

CAT, SCH, WH = "serverless_stable_bm48c2_catalog", "grid_assurance", "6559fbb705a9d2a9"
FQ = f"{CAT}.{SCH}"
HERE = pathlib.Path(__file__).parent
TABLES = ["gold_asset_risk_scored", "gold_region_risk_summary", "gold_model_backtest", "gold_event_day_summary",
          "gold_ai_briefs", "gold_ai_forecast_hazards", "gold_assets", "gold_crews"]

INSTRUCTIONS = f"""This space supports storm-readiness planning at Laurentian Grid Co. (LGC), a FICTIONAL electric utility in southern Québec and Ontario.
Hazard data (freezing rain, gusts, wildfire hotspots, river levels, ECCC alerts) is REAL public data. Assets, customers, crews and outage history are SYNTHETIC.

Key concepts:
- gold_asset_risk_scored has one row per (scenario, asset_id). scenario = 'LIVE' is today's forecast. scenario LIKE 'REPLAY_%' replays a real storm day, e.g. REPLAY_2023-04-05 (Québec ice storm), REPLAY_2025-03-30 (Ontario ice storm), REPLAY_2022-05-21 (derecho), REPLAY_2023-06-03 (Québec wildfires). Always filter on one scenario unless the user asks to compare.
- If the user mentions the "April 2023 ice storm", use scenario = 'REPLAY_2023-04-05'. "Ontario ice storm" or "March 2025" means 'REPLAY_2025-03-30'. "Derecho" means 'REPLAY_2022-05-21'. "Wildfire" means 'REPLAY_2023-06-03'. "Today", "now" or "live" means 'LIVE'.
- risk_tier ordering: CRITICAL > HIGH > ELEVATED > LOW. "At-risk" means CRITICAL or HIGH.
- dominant_hazard is ICE, WIND, FIRE, FLOOD or BACKGROUND.
- Value at risk: prefer value_at_risk_cad_conservative unless the user asks for the base case. Report amounts in CAD.
- gold_event_day_summary holds SYNTHETIC OMS outage history per day (outages, customers_interrupted, customer_hours, avg_duration_hours).
- gold_model_backtest compares the model's top-10% risk list with a calendar/vegetation-only baseline on real storm days.
- Customers: count customers at FEEDER level (asset_type = 'FEEDER') to avoid double counting up the hierarchy (substations and transmission lines serve the same customers).
- Join assets to crews on depot_id. Join briefs to region summaries on (scenario, region).
When answering, state the scenario used and remind the user that LGC assets and outages are synthetic when relevant."""

EXAMPLES = [
    ("Top 10 riskiest assets in the April 2023 ice storm replay",
     f"""SELECT risk_rank, asset_id, name, asset_type, region, risk_tier, ROUND(risk_probability, 3) AS risk_probability,
       dominant_hazard, customers_served, hz_zr_hours
FROM {FQ}.gold_asset_risk_scored
WHERE scenario = 'REPLAY_2023-04-05'
ORDER BY risk_rank
LIMIT 10"""),
    ("Customers on critical or high risk assets by region for the live forecast",
     f"""SELECT region, COUNT(*) AS at_risk_assets, SUM(CASE WHEN asset_type = 'FEEDER' THEN customers_served END) AS customers_on_at_risk_feeders,
       ROUND(SUM(expected_customers_out)) AS expected_customers_out,
       ROUND(SUM(value_at_risk_cad_conservative)) AS value_at_risk_cad_conservative
FROM {FQ}.gold_asset_risk_scored
WHERE scenario = 'LIVE' AND risk_tier IN ('CRITICAL', 'HIGH')
GROUP BY region
ORDER BY customers_on_at_risk_feeders DESC"""),
    ("How does the model compare with the baseline in the backtest?",
     f"""SELECT event_date, event, assets_failed, model_top10pct_recall, baseline_top10pct_recall,
       model_top10pct_customer_hours_share, baseline_top10pct_customer_hours_share
FROM {FQ}.gold_model_backtest
ORDER BY event_date"""),
    ("Do we have enough line crews at each depot for the critical assets in the Ontario ice storm replay?",
     f"""WITH need AS (
  SELECT depot_id, COUNT(*) AS critical_high_assets
  FROM {FQ}.gold_asset_risk_scored
  WHERE scenario = 'REPLAY_2025-03-30' AND risk_tier IN ('CRITICAL', 'HIGH')
  GROUP BY depot_id),
have AS (
  SELECT depot_id, first(town) AS town, COUNT(*) AS line_crews
  FROM {FQ}.gold_crews WHERE crew_type = 'LINE' GROUP BY depot_id)
SELECT h.depot_id, h.town, h.line_crews, COALESCE(n.critical_high_assets, 0) AS critical_high_assets,
       COALESCE(n.critical_high_assets, 0) - h.line_crews AS shortfall
FROM have h LEFT JOIN need n USING (depot_id)
ORDER BY shortfall DESC"""),
]
SAMPLES = ["Which 10 assets have the highest risk in the April 2023 ice storm replay?",
           "Which regions have the most customers on critical or high-risk assets right now?",
           "How did the model compare with the calendar baseline on each storm?",
           "What were the 10 worst simulated outage days, and what caused them?",
           "Which depots would need mutual aid in the March 2025 Ontario ice storm replay?"]


def hexid():
    return uuid.uuid4().hex


def lines(s):
    parts = s.split("\n")
    return [p + "\n" for p in parts[:-1]] + [parts[-1]]


def build():
    return {
        "version": 2,
        "config": {"sample_questions": sorted([{"id": hexid(), "question": [q]} for q in SAMPLES], key=lambda x: x["id"])},
        "data_sources": {"tables": sorted([{"identifier": f"{FQ}.{t}"} for t in TABLES], key=lambda x: x["identifier"])},
        "instructions": {
            "text_instructions": [{"id": hexid(), "content": [INSTRUCTIONS]}],
            "example_question_sqls": sorted([{"id": hexid(), "question": [q], "sql": lines(s)} for q, s in EXAMPLES], key=lambda x: x["id"]),
            "join_specs": sorted([
                {"id": hexid(), "left": {"identifier": f"{FQ}.gold_asset_risk_scored", "alias": "risk"},
                 "right": {"identifier": f"{FQ}.gold_crews", "alias": "crews"},
                 "sql": ["`risk`.`depot_id` = `crews`.`depot_id`", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_MANY--"]},
                {"id": hexid(), "left": {"identifier": f"{FQ}.gold_asset_risk_scored", "alias": "risk"},
                 "right": {"identifier": f"{FQ}.gold_assets", "alias": "assets"},
                 "sql": ["`risk`.`asset_id` = `assets`.`asset_id`", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"]},
            ], key=lambda x: x["id"]),
        },
    }


def api(method, path, profile, body=None):
    cmd = ["databricks", "api", method, path, "--profile", profile]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr or out.stdout)
    return json.loads(out.stdout or "{}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="ct-demo")
    ap.add_argument("--update", action="store_true", help="patch instructions/examples/questions (keeps bound tables)")
    a = ap.parse_args()
    idf = HERE / ".genie_space_id"
    if idf.exists():
        sid = idf.read_text().strip()
        print("Genie space already created:", sid)
        if a.update:
            cur = json.loads(api("get", f"/api/2.0/genie/spaces/{sid}?include_serialized_space=true", a.profile)["serialized_space"])
            new = build()
            cur["config"]["sample_questions"] = new["config"]["sample_questions"]
            old_ti = cur.get("instructions", {}).get("text_instructions", [])
            new["instructions"]["text_instructions"][0]["id"] = old_ti[0]["id"] if old_ti else new["instructions"]["text_instructions"][0]["id"]
            cur["instructions"] = {**cur.get("instructions", {}), **new["instructions"]}  # data_sources untouched
            api("patch", f"/api/2.0/genie/spaces/{sid}", a.profile, {"serialized_space": json.dumps(cur)})
            print("patched instructions / example SQL / sample questions")
    else:
        me = api("get", "/api/2.0/preview/scim/v2/Me", a.profile)["userName"]
        body = {"title": "LGC Grid Asset Assurance (storm readiness)",
                "description": "Ask about asset outage risk (LIVE forecast and real storm replays), crews, value at risk, backtests and AI briefs. "
                               "Laurentian Grid Co. is fictional; hazards are real ECCC/NRCan data.",
                "parent_path": f"/Workspace/Users/{me}", "warehouse_id": WH, "serialized_space": json.dumps(build())}
        r = api("post", "/api/2.0/genie/spaces", a.profile, body)
        sid = r["space_id"]
        idf.write_text(sid)
        print("created Genie space", sid)
    r = api("get", f"/api/2.0/genie/spaces/{sid}?include_serialized_space=true", a.profile)
    ss = json.loads(r["serialized_space"])
    print(json.dumps({"space_id": sid, "title": r.get("title"), "tables": [t["identifier"] for t in ss["data_sources"]["tables"]],
                      "example_sqls": len(ss["instructions"].get("example_question_sqls", [])),
                      "sample_questions": len(ss["config"].get("sample_questions", []))}, indent=1))
