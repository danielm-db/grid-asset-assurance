"""Collect text-readable run evidence into evidence/.

* Latest run of each bundle job: run metadata + every task's notebook exit value (the JSON each notebook returns).
* Pipeline: latest update status + per-table row counts and expectation (data-quality) metrics from the event log.
* Verification SQL over Unity Catalog (row counts, calibration, backtest, scenarios, AI outputs, lineage).
Usage: python3 scripts/collect_evidence.py [--profile ct-demo]
"""
import argparse, json, pathlib, time
import sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import dbcli

ROOT = pathlib.Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"
CAT, SCH, WH = "serverless_stable_bm48c2_catalog", "grid_assurance", "6559fbb705a9d2a9"
FQ = f"{CAT}.{SCH}"
JOBS = {"grid-assurance-01-backfill-public-data": "01_ingestion",
        "grid-assurance-02-setup-synthetic-utility": "02_pipeline_and_synthetic",
        "grid-assurance-03-refresh-score-brief": "03_ml_genai_lakebase"}

QUERIES = {
    "02_pipeline_and_synthetic/table_row_counts.txt": f"""
        SELECT table_name, table_type, comment FROM {CAT}.information_schema.tables WHERE table_schema = '{SCH}' ORDER BY table_name""",
    "02_pipeline_and_synthetic/row_counts.txt": " UNION ALL ".join(
        f"SELECT '{t}' AS table_name, count(*) AS rows FROM {FQ}.{t}" for t in
        ["bronze_wx_hourly", "bronze_wx_daily", "bronze_hydro_daily", "bronze_hydro_realtime", "bronze_forecast_hourly",
         "bronze_forecast_text", "bronze_weather_alerts", "bronze_fire_hotspots", "bronze_assets", "bronze_oms_outages",
         "silver_wx_hourly", "silver_wx_site_day", "silver_hydro_day", "silver_fire_hotspots", "silver_assets",
         "silver_forecast_hourly", "silver_alerts_active", "silver_oms_outages", "gold_asset_hazard_daily",
         "gold_asset_forecast_features", "gold_outage_training", "gold_event_day_summary", "gold_asset_risk_scored",
         "gold_region_risk_summary", "gold_model_backtest", "gold_ai_forecast_hazards", "gold_ai_briefs"]),
    "02_pipeline_and_synthetic/real_freezing_rain_storm_footprints.txt": f"""
        SELECT obs_date, site_name, zr_hours, ip_hours, ice_load_index, max_gust_kmh, precip_mm
        FROM {FQ}.silver_wx_site_day
        WHERE obs_date IN ('2013-12-22','2023-04-05','2025-03-30','2025-03-31') AND (zr_hours + ip_hours) > 0
        ORDER BY obs_date, zr_hours DESC""",
    "02_pipeline_and_synthetic/synthetic_asset_registry_summary.txt": f"""
        SELECT asset_type, count(*) assets, sum(customers_served) customers, round(avg(condition_score),2) avg_condition,
               round(avg(veg_density),2) avg_veg, count(DISTINCT wx_site) wx_sites, round(avg(wx_site_km),1) avg_km_to_wx_site
        FROM {FQ}.gold_assets GROUP BY asset_type ORDER BY assets DESC""",
    "02_pipeline_and_synthetic/oms_calibration_saidi_saifi_by_year.txt": f"""
        SELECT year(obs_date) AS year, sum(outages) AS outages, round(sum(customers_interrupted)/1.4e6, 2) AS saifi,
               round(sum(customer_hours)/1.4e6, 2) AS saidi_hours, round(sum(restoration_cost_cad)/1e6, 2) AS restoration_cost_cad_m
        FROM {FQ}.gold_event_day_summary GROUP BY 1 ORDER BY 1""",
    "02_pipeline_and_synthetic/oms_top_event_days.txt": f"""
        SELECT obs_date, outages, customers_interrupted, round(customer_hours) customer_hours, round(avg_duration_hours,1) avg_duration_h,
               round(max_duration_hours,1) max_duration_h, causes
        FROM {FQ}.gold_event_day_summary ORDER BY customer_hours DESC LIMIT 15""",
    "02_pipeline_and_synthetic/concurrency_vs_duration.txt": f"""
        SELECT CASE WHEN outages < 10 THEN '01: <10' WHEN outages < 50 THEN '02: 10-49' WHEN outages < 150 THEN '03: 50-149'
                    ELSE '04: 150+' END AS outages_same_day, count(*) days, round(avg(avg_duration_hours),1) avg_duration_h,
               round(sum(customer_hours)/sum(customers_interrupted),1) customer_weighted_duration_h
        FROM {FQ}.gold_event_day_summary GROUP BY 1 ORDER BY 1""",
    "03_ml_genai_lakebase/model_backtest_real_storms.txt": f"SELECT * FROM {FQ}.gold_model_backtest ORDER BY event_date",
    "03_ml_genai_lakebase/scenario_risk_summary.txt": f"""
        SELECT scenario_label, count_if(risk_tier='CRITICAL') critical, count_if(risk_tier='HIGH') high, count_if(risk_tier='ELEVATED') elevated,
               sum(CASE WHEN risk_tier IN ('CRITICAL','HIGH') AND asset_type='FEEDER' THEN customers_served END) customers_on_critical_high_feeders,
               round(sum(expected_customers_out)) expected_customers_out, round(sum(expected_customer_hours)) expected_customer_hours,
               round(sum(value_at_risk_cad_conservative)/1e6, 2) var_cad_m_conservative, round(sum(value_at_risk_cad_base)/1e6, 2) var_cad_m_base
        FROM {FQ}.gold_asset_risk_scored GROUP BY 1 ORDER BY 1""",
    "03_ml_genai_lakebase/top20_assets_apr2023_replay.txt": f"""
        SELECT risk_rank, asset_id, name, asset_type, region, round(risk_probability,3) p, risk_tier, dominant_hazard,
               hz_zr_hours, round(hz_max_gust_kmh) gust, customers_served
        FROM {FQ}.gold_asset_risk_scored WHERE scenario='REPLAY_2023-04-05' ORDER BY risk_rank LIMIT 20""",
    "03_ml_genai_lakebase/top20_assets_live.txt": f"""
        SELECT risk_rank, asset_id, name, asset_type, region, round(risk_probability,3) p, risk_tier, dominant_hazard,
               hz_zr_hours, round(hz_max_gust_kmh) gust, hz_fire_hotspots_10km, round(hz_river_pctile,3) river_pct, customers_served
        FROM {FQ}.gold_asset_risk_scored WHERE scenario='LIVE' ORDER BY risk_rank LIMIT 20""",
    "03_ml_genai_lakebase/hazard_timeline_rows_by_scenario.txt": f"""
        SELECT scenario, kind, hazard, count(*) hours, count(DISTINCT place_id) places, min(ts) first_ts, max(ts) last_ts
        FROM {FQ}.gold_hazard_timeline GROUP BY 1,2,3 ORDER BY 1,3""",
    "04_genai/ai_forecast_extraction_samples.txt": f"""
        SELECT city_name, region, has_alert, ai_freezing_rain_expected, ai_ice_accretion_mm, ai_gust_kmh, ai_rain_mm, ai_snow_cm, timing, evidence
        FROM {FQ}.gold_ai_forecast_hazards
        ORDER BY has_alert DESC, coalesce(ai_rain_mm,0) + coalesce(ai_gust_kmh,0) + 10*coalesce(ai_ice_accretion_mm,0) DESC LIMIT 25""",
    "06_governance/table_tags.txt": f"""
        SELECT table_name, tag_name, tag_value FROM {CAT}.information_schema.table_tags WHERE schema_name='{SCH}' ORDER BY 1,2""",
    "06_governance/column_comments_gold_asset_risk_scored.txt": f"""
        SELECT column_name, data_type, comment FROM {CAT}.information_schema.columns
        WHERE table_schema='{SCH}' AND table_name='gold_asset_risk_scored' ORDER BY ordinal_position""",
    "06_governance/grants.txt": f"""
        SELECT grantee, table_name, privilege_type FROM {CAT}.information_schema.table_privileges WHERE table_schema='{SCH}' ORDER BY 2,1""",
    "06_governance/lineage_edges.txt": f"""
        SELECT DISTINCT source_table_full_name source, target_table_full_name target, entity_type
        FROM system.access.table_lineage
        WHERE (target_table_full_name LIKE '{FQ}.%' OR source_table_full_name LIKE '{FQ}.%')
          AND source_table_full_name IS NOT NULL AND target_table_full_name IS NOT NULL ORDER BY target, source""",
}


def table_text(cols, rows):
    widths = [min(60, max([len(str(c))] + [len(str(r[i] if r[i] is not None else "")) for r in rows])) for i, c in enumerate(cols)]
    def line(vals):
        return " | ".join(str(v if v is not None else "").replace("\n", " ⏎ ").ljust(wd) for v, wd in zip(vals, widths))
    return "\n".join([line(cols), "-+-".join("-" * wd for wd in widths)] + [line(r) for r in rows])


def run_sql(sql):
    try:
        cols, rows = dbcli.sql(sql)
    except Exception as e:
        return f"FAILED: {e}"
    return f"-- {sql.strip()}\n-- rows: {len(rows)}\n\n" + table_text(cols, rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--profile", default="ct-demo"); a = ap.parse_args()
    dbcli.PROFILE = a.profile
    # 1) latest run of each job + every notebook task's exit value
    jobs = dbcli.api("get", "/api/2.2/jobs/list?limit=100").get("jobs", [])
    for job in jobs:
        name = job["settings"]["name"]
        if name not in JOBS:
            continue
        runs = dbcli.api("get", f"/api/2.2/jobs/runs/list?job_id={job['job_id']}&limit=5").get("runs", [])
        runs = [r for r in runs if r.get("state", {}).get("result_state") == "SUCCESS"] or runs
        if not runs:
            continue
        run = dbcli.api("get", f"/api/2.2/jobs/runs/get?run_id={runs[0]['run_id']}")
        d = EV / JOBS[name]; d.mkdir(parents=True, exist_ok=True)
        meta = {"job": name, "run_id": run["run_id"], "state": run["state"].get("result_state"),
                "start_ms": run.get("start_time"), "end_ms": run.get("end_time"),
                "duration_s": round(((run.get("end_time") or 0) - (run.get("start_time") or 0)) / 1000), "tasks": []}
        for t in run.get("tasks", []):
            rec = {"task_key": t["task_key"], "result": t["state"].get("result_state"),
                   "duration_s": round(((t.get("end_time") or 0) - (t.get("start_time") or 0)) / 1000)}
            if "notebook_task" in t and t["state"].get("result_state") not in (None, "EXCLUDED"):
                out = dbcli.api("get", f"/api/2.2/jobs/runs/get-output?run_id={t['run_id']}")
                res = (out.get("notebook_output") or {}).get("result")
                try:
                    rec["notebook_exit_value"] = json.loads(res) if res else None
                except Exception:
                    rec["notebook_exit_value"] = res
                if out.get("error"):
                    rec["error"] = out["error"]
            meta["tasks"].append(rec)
        (d / f"job_run_{name}.json").write_text(json.dumps(meta, indent=1, default=str, ensure_ascii=False))
        print("job evidence:", name, meta["state"])
    # 2) pipeline event log: flow metrics + expectations
    pls = dbcli.api("get", "/api/2.0/pipelines?max_results=100").get("statuses", [])
    pid = next(p["pipeline_id"] for p in pls if p["name"] == "grid-assurance-lakeflow-pipeline")
    ev = dbcli.api("get", f"/api/2.0/pipelines/{pid}/events?max_results=250").get("events", [])
    dq, upd = [], []
    for e in ev:
        det = e.get("details") or {}
        if e.get("event_type") == "flow_progress" and det.get("flow_progress", {}).get("status") == "COMPLETED":
            fp = det["flow_progress"]
            dq.append({"ts": e.get("timestamp"), "flow": (e.get("origin") or {}).get("flow_name"),
                       "num_output_rows": (fp.get("metrics") or {}).get("num_output_rows"),
                       "expectations": (fp.get("data_quality") or {}).get("expectations"),
                       "dropped_records": (fp.get("data_quality") or {}).get("dropped_records")})
        if e.get("event_type") == "update_progress":
            upd.append({"ts": e.get("timestamp"), "message": e.get("message")})
    d = EV / "02_pipeline_and_synthetic"; d.mkdir(parents=True, exist_ok=True)
    (d / "pipeline_flow_metrics_and_expectations.json").write_text(json.dumps(dq, indent=1, default=str))
    (d / "pipeline_update_log.json").write_text(json.dumps(upd[:40], indent=1, default=str))
    # 3) verification SQL
    for rel, q in QUERIES.items():
        f = EV / rel; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(run_sql(q)); print("sql evidence:", rel)
    # 4) AI briefs as readable markdown
    cols, rows = dbcli.sql(f"SELECT scenario_label, region, llm_endpoint, generated_at, brief_md, facts_json FROM {FQ}.gold_ai_briefs "
                           "WHERE scenario IN ('REPLAY_2023-04-05','REPLAY_2025-03-30','LIVE') ORDER BY scenario, region")
    md = ["# GenAI crew pre-staging briefs (gold_ai_briefs)\n", "Generated by `ai_query` in `src/04b_ai_briefs.py`. Each brief is followed by the exact facts JSON the LLM was given.\n"]
    for r in rows[:14]:
        md += [f"## {r[0]} · {r[1]}", f"_model: {r[2]} · generated: {r[3]}_\n", r[4] or "", "\n<details><summary>facts given to the LLM</summary>\n\n```json", r[5][:3000], "```\n</details>\n"]
    (EV / "04_genai" / "ai_briefs.md").write_text("\n".join(md))
    print("briefs:", len(rows))
