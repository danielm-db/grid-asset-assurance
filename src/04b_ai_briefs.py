# Databricks notebook source
# MAGIC %md
# MAGIC # 04b · GenAI: grounded crew pre-staging briefs per region and scenario
# MAGIC For each region with HIGH/CRITICAL assets, we pass the LLM **only facts from the gold tables**: risk counts, top assets,
# MAGIC hazards, customers exposed, and depot crews available. It writes the brief a distribution-operations director would act on in the
# MAGIC 24–72 h before an event. The output is stored in `gold_ai_briefs`, served to the app via Lakebase, and is queryable in Genie.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("llm_endpoint", "databricks-claude-sonnet-5-5")
CATALOG, SCHEMA, LLM = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema"), dbutils.widgets.get("llm_endpoint")
FQ = f"{CATALOG}.{SCHEMA}"
import json
import pandas as pd
from pyspark.sql import functions as F

S = spark.table(f"{FQ}.gold_asset_risk_scored").where("scenario = 'LIVE' OR scenario IN ('REPLAY_2023-04-05','REPLAY_2025-03-30','REPLAY_2022-05-21','REPLAY_2023-06-03')").toPandas()
crews = spark.table(f"{FQ}.gold_crews").groupBy("depot_id", "town", "crew_type").count().toPandas()
crew_map = {d: g.set_index("crew_type")["count"].to_dict() | {"town": g.town.iloc[0]} for d, g in crews.groupby("depot_id")}

def et(ts):
    """Format a UTC timestamp as Eastern local time for the brief."""
    if ts is None or pd.isna(ts):
        return None
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert("America/Toronto").strftime("%a %d %b %H:%M ET")


facts = []
for (scen, label, region), g in S.groupby(["scenario", "scenario_label", "region"]):
    hc = g[g.risk_tier.isin(["CRITICAL", "HIGH"])]
    if hc.empty and scen != "LIVE":
        continue
    if hc.empty:  # LIVE quiet regions get one short "watch" brief only if ELEVATED exists
        hc = g[g.risk_tier == "ELEVATED"]
        if hc.empty:
            continue
    top = hc.nsmallest(8, "risk_rank")
    depots = sorted(set(hc.depot_id.dropna()))
    facts.append({
        "scenario": scen, "scenario_label": label, "region": region,
        "assets_critical": int((g.risk_tier == "CRITICAL").sum()), "assets_high": int((g.risk_tier == "HIGH").sum()),
        "assets_elevated": int((g.risk_tier == "ELEVATED").sum()),
        "customers_on_high_or_critical_feeders": int(hc[hc.asset_type == "FEEDER"].customers_served.sum()),
        "expected_customers_out": round(float(g.expected_customers_out.sum())),
        "expected_customer_hours": round(float(g.expected_customer_hours.sum())),
        "hazard_mix": hc.dominant_hazard.value_counts().to_dict(),
        "as_of_eastern": et(g.as_of_ts.iloc[0]),
        "hazard_onset_eastern_earliest": et(hc.hazard_onset_ts.min()), "hazard_end_eastern_latest": et(hc.hazard_end_ts.max()),
        "hours_from_as_of_to_onset": None if pd.isna(hc.hours_to_onset.min()) else float(hc.hours_to_onset.min()),
        "outside_crew_request_deadline_eastern": et(hc.mutual_aid_decision_by_ts.min()),
        "hours_left_to_decide_mutual_aid": None if pd.isna(hc.hours_to_mutual_aid_decision.min()) else float(hc.hours_to_mutual_aid_decision.min()),
        "max_crew_travel_h_from_depot": float(hc.crew_travel_h.max()),
        # Deadlines are computed here, never by the LLM (04c groundedness eval caught invented clock times when onset was missing)
        "action_deadline_eastern": None if pd.isna(hc.hazard_onset_ts.min()) else et(pd.Timestamp(hc.hazard_onset_ts.min()) - pd.Timedelta(hours=float(hc.crew_travel_h.max()) + 2)),
        "action_deadline_rule": "earliest hazard onset minus the longest crew drive time minus a 2 h safety buffer",
        "vegetation_overdue_threshold_days": 1095,
        "overdue_trim_assets": [a for a in top.asset_id.astype(str)[top.days_since_trim.fillna(0) > 1095]],
        "observed_or_forecast_hazards": {"max_freezing_rain_h": float(g.hz_zr_hours.max()), "max_gust_kmh": float(g.hz_max_gust_kmh.max()),
                                         "max_fire_hotspots_10km": int(g.hz_fire_hotspots_10km.max()), "max_river_pctile": round(float(g.hz_river_pctile.max()), 3)},
        "top_assets": top[["asset_id", "name", "asset_type", "risk_tier", "dominant_hazard", "customers_served",
                           "critical_facilities", "days_since_trim", "depot_id", "hazard_onset_ts", "crew_travel_h"]].astype(str).to_dict(orient="records"),
        "depots_and_crews": {d: crew_map.get(d, {}) for d in depots},
    })
print("briefs to generate:", len(facts))

PROMPT = """You are the storm-readiness analyst for Laurentian Grid Co. (LGC), an electric utility in Quebec and Ontario.
Write the shift briefing for one region's distribution operations supervisor for the next 24-72 h.
Rules: use ONLY the facts in the JSON; do not invent assets, numbers or weather. Times must be Eastern (as given). No emojis. No headings above level 3.
Use exactly this structure in markdown, max 200 words:
### Situation
One sentence: hazard, when it starts and ends, customers on high-risk feeders.
### Actions
3-5 numbered actions. Each names assets or depots and the crew type and count, using only crews listed in depots_and_crews.
Deadlines: use only action_deadline_eastern or outside_crew_request_deadline_eastern, quoted exactly. If both are null, write "as soon as possible (no onset time in the forecast)". Never write any other clock time.
### Outside crews
One line: request or not, how many, and why. If the request deadline has passed, say so and recommend moving crews from other depots instead.
### Watch
1-2 bullets (critical facilities; overdue vegetation trims, using overdue_trim_assets and vegetation_overdue_threshold_days).
FACTS:
"""
pdf = pd.DataFrame({"scenario": [f["scenario"] for f in facts], "scenario_label": [f["scenario_label"] for f in facts],
                    "region": [f["region"] for f in facts], "facts_json": [json.dumps(f, default=str) for f in facts]})
sdf = spark.createDataFrame(pdf)
sdf.createOrReplaceTempView("brief_facts")
briefs = spark.sql(f"""
SELECT scenario, scenario_label, region, facts_json,
       ai_query('{LLM}', concat(:prompt, facts_json), modelParameters => named_struct('max_tokens', 2500)) AS brief_md,
       '{LLM}' AS llm_endpoint, current_timestamp() AS generated_at
FROM brief_facts""", args={"prompt": PROMPT})
briefs = briefs.withColumn("brief_id", F.concat_ws("|", "scenario", "region"))

briefs.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_ai_briefs")
spark.sql(f"ALTER TABLE {FQ}.gold_ai_briefs SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
_chk = spark.sql(f"SELECT count(*) n, count_if(brief_md IS NULL OR length(brief_md) < 40) empty FROM {FQ}.gold_ai_briefs").first()
assert _chk.empty <= 0.1 * max(1, _chk.n), f"{_chk.empty} of {_chk.n} briefs empty: check max_tokens / endpoint"

out = spark.table(f"{FQ}.gold_ai_briefs").orderBy(F.length("facts_json").desc()).limit(3).select("scenario_label", "region", "brief_md").collect()
for r in out:
    print("=" * 100, f"\n{r.scenario_label} | {r.region}\n", r.brief_md)
dbutils.notebook.exit(json.dumps({"briefs": spark.table(f"{FQ}.gold_ai_briefs").count(),
                                  "samples": [r.asDict() for r in out]}, default=str, ensure_ascii=False))
