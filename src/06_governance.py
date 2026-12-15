# Databricks notebook source
# MAGIC %md
# MAGIC # 06 · Unity Catalog governance
# MAGIC * **Tags**: every table is tagged `source_type` (public / synthetic / public+synthetic / ai_generated), `licence`, `contains_pii=false`,
# MAGIC   `domain=grid_resilience` and `layer`. Business-sensitive columns get a column tag.
# MAGIC * **Comments**: column-level documentation on gold tables. Genie uses these as semantic context.
# MAGIC * **Grants**: least privilege. The app service principal gets `SELECT` on gold only. Analysts get `SELECT` on gold.
# MAGIC * **Model governance**: the UC-registered model carries an alias and tags.
# MAGIC * **Lineage**: queried from `system.access.table_lineage` as evidence that the chain is connected from raw files to served tables.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("app_principal", "")     # app service principal application id (optional)
dbutils.widgets.text("analyst_group", "account users")
CATALOG, SCHEMA = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
APP_SP, ANALYSTS = dbutils.widgets.get("app_principal"), dbutils.widgets.get("analyst_group")
FQ = f"{CATALOG}.{SCHEMA}"
import json
EVID = {"tagged": [], "grants": [], "errors": []}


def run(sql):
    try:
        spark.sql(sql)
        return True
    except Exception as e:
        EVID["errors"].append(f"{sql[:90]} → {str(e)[:160]}")
        return False

# COMMAND ----------

tables = {r.tableName: r for r in spark.sql(f"SHOW TABLES IN {FQ}").collect()}
def classify(t):
    if t.startswith("gold_ai_"): return ("ai_generated", "gold")
    if t.startswith("lb_"): return ("public+synthetic", "gold")  # Lakebase synced copy of a gold table
    if t in ("bronze_assets", "bronze_depots", "bronze_crews", "bronze_oms_outages", "gold_assets", "gold_crews", "gold_event_day_summary", "silver_assets"):
        return ("synthetic", t.split("_")[0])
    if t.startswith("gold_"): return ("public+synthetic", "gold")
    return ("public", t.split("_")[0])

for t in tables:
    src, layer = classify(t)
    lic = {"public": "OGL-Canada", "synthetic": "internal-synthetic"}.get(src, "mixed")
    kind = "TABLE"
    # governed tag policies in this workspace: Domain ∈ {Operations,…}, classification ∈ {public, internal, confidential, restricted}
    cls = "public" if src == "public" else "internal"
    ok = run(f"ALTER TABLE {FQ}.{t} SET TAGS ('Domain'='Operations','classification'='{cls}','medallion_layer'='{layer}',"
             f"'data_source_type'='{src}','data_licence'='{lic}','contains_pii'='false','grid_use_case'='asset_assurance')")
    if ok:
        EVID["tagged"].append(t)
    if t.startswith("lb_"):
        run(f"ALTER TABLE {FQ}.{t} SET TAGS ('serving_store'='lakebase_postgres')")

# business-sensitive columns
for t, c in [("gold_asset_risk_scored", "customers_served"), ("gold_asset_risk_scored", "critical_facilities"),
             ("gold_asset_risk_scored", "value_at_risk_cad_conservative"), ("gold_asset_risk_scored", "value_at_risk_cad_base")]:
    run(f"ALTER TABLE {FQ}.{t} ALTER COLUMN {c} SET TAGS ('Sensitivity'='confidential')")

# COMMAND ----------

COMMENTS = {
    "gold_asset_risk_scored": {
        "scenario": "LIVE = scored from today's ECCC forecasts/alerts, CWFIS hotspots, river gauges. REPLAY_<date> = historical storm day scored as if its observed hazard had been forecast.",
        "risk_probability": "Model probability that the asset suffers at least one outage in the scenario window (calibrated; 0–1).",
        "risk_tier": "CRITICAL ≥ 0.30, HIGH ≥ 0.12, ELEVATED ≥ 0.04, else LOW.",
        "dominant_hazard": "Hazard group (ICE, WIND, FIRE, FLOOD) contributing most to risk, by feature-neutralisation attribution; BACKGROUND if none > 1 pt.",
        "expected_customers_out": "risk_probability × typical share of customers interrupted for the asset type × customers_served.",
        "expected_customer_hours": "expected_customers_out × expected restoration duration for the dominant hazard (from OMS history).",
        "value_at_risk_cad_conservative": "expected_customer_hours × 1 kWh/h × C$4.20/kWh (LBNL ICE 2.2 residential 8 h floor, converted).",
        "value_at_risk_cad_base": "expected_customer_hours × 1 kWh/h × C$11.64/kWh (AESO/Brattle 2024 Alberta residential VoLL).",
        "hz_zr_hours": "Freezing-rain hours (observed for REPLAY; forecast-derived for LIVE).",
        "hz_max_gust_kmh": "Max wind gust km/h (observed for REPLAY; forecast-derived for LIVE).",
        "hz_fire_hotspots_10km": "Satellite fire hotspots within ~10 km (CWFIS).",
        "hz_river_pctile": "River discharge/level percentile vs the nearest gauge's own 2013+ history.",
        "risk_rank": "Rank of the asset within the scenario (1 = highest risk).",
    },
    "gold_model_backtest": {
        "model_top10pct_recall": "Share of assets that actually failed that were in the model's top-10% risk list that day.",
        "baseline_top10pct_recall": "Same, for the calendar/static vegetation-condition ranking (no hazard forecast).",
    },
}
for t, cols in COMMENTS.items():
    for c, txt in cols.items():
        run(f"ALTER TABLE {FQ}.{t} ALTER COLUMN {c} COMMENT '{txt.replace(chr(39), chr(39)*2)}'")
run(f"COMMENT ON TABLE {FQ}.gold_asset_risk_scored IS 'Asset outage-risk scores per scenario (LIVE + REPLAY of real storms). Laurentian Grid Co. is fictional; hazards are real ECCC/NRCan data.'")
run(f"COMMENT ON TABLE {FQ}.gold_ai_briefs IS 'LLM-generated crew pre-staging briefs, grounded only on gold-table facts (facts_json column retained for audit).'")

# COMMAND ----------

gold = [t for t in tables if t.startswith("gold_") or t.startswith("lb_")]
for principal in [p for p in [APP_SP, ANALYSTS] if p]:
    run(f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{principal}`")
    run(f"GRANT USE SCHEMA ON SCHEMA {FQ} TO `{principal}`")
    for t in gold:
        if run(f"GRANT SELECT ON TABLE {FQ}.{t} TO `{principal}`"):
            EVID["grants"].append(f"SELECT {t} → {principal}")
from mlflow import MlflowClient
_mc = MlflowClient(registry_uri="databricks-uc")
for k, v in {"training_data": f"{FQ}.gold_outage_training", "label_source": "synthetic_oms",
             "validation": "time_split_2023+_and_real_storm_backtests"}.items():
    try:
        _mc.set_registered_model_tag(f"{FQ}.outage_risk_model", k, v)
    except Exception as e:
        EVID["errors"].append(f"model tag {k}: {str(e)[:120]}")
EVID["model_tags"] = _mc.get_registered_model(f"{FQ}.outage_risk_model").tags

# COMMAND ----------

lineage = spark.sql(f"""
  SELECT DISTINCT source_table_full_name AS source, target_table_full_name AS target, entity_type
  FROM system.access.table_lineage
  WHERE (target_table_full_name LIKE '{FQ}.%' OR source_table_full_name LIKE '{FQ}.%')
    AND event_date >= current_date() - INTERVAL 7 DAYS AND source_table_full_name IS NOT NULL AND target_table_full_name IS NOT NULL
  ORDER BY target, source""")
EVID["lineage_edges"] = [r.asDict() for r in lineage.collect()]
tags = spark.sql(f"""SELECT table_name, tag_name, tag_value FROM {CATALOG}.information_schema.table_tags
                     WHERE schema_name = '{SCHEMA}' AND tag_name IN ('Domain','classification','medallion_layer','data_source_type') ORDER BY table_name, tag_name""")
EVID["table_tags"] = [r.asDict() for r in tags.collect()]
print(json.dumps({k: (v if k != "lineage_edges" else v[:60]) for k, v in EVID.items()}, indent=1, default=str))
dbutils.notebook.exit(json.dumps(EVID, default=str))
