# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Simulate LGC outage history (synthetic OMS) from REAL hazard observations
# MAGIC Real utilities have years of outage management system (OMS) records. LGC is fictional, so we **simulate** them. Every asset-day draws
# MAGIC an outage with probability from a *hidden* damage function driven by the **real** ECCC/NRCan hazards on that day
# MAGIC (freezing-rain hours, gusts, nearby fire hotspots, river percentile), modulated by asset vulnerability
# MAGIC (vegetation, condition, overhead exposure).
# MAGIC
# MAGIC Restoration **duration grows with same-day outage concurrency** relative to crew capacity. This captures the
# MAGIC crew-bottleneck mechanism documented in the ORU 2023 Resilience Plan, which is the lever that early pre-staging relieves.
# MAGIC
# MAGIC The ML model in `03` never sees this function. It must learn hazard → outage from features only.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("seed", "7")
CATALOG, SCHEMA, SEED = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema"), int(dbutils.widgets.get("seed"))
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
import os, json, glob, datetime as dt
from pyspark.sql import functions as F, Window as W

# COMMAND ----------

h = spark.table(f"{CATALOG}.{SCHEMA}.gold_asset_hazard_daily")
crew_capacity = spark.table(f"{CATALOG}.{SCHEMA}.gold_crews").where("crew_type='LINE'").count() * 1.5  # outages/day the internal fleet clears
print("asset-days:", h.count(), "| line-crew daily capacity (outages):", crew_capacity)

type_mult = F.create_map(*[F.lit(x) for kv in {"FEEDER": 1.0, "TRANSMISSION_LINE_SEGMENT": 0.55,
                                               "DISTRIBUTION_SUBSTATION": 0.15, "TRANSMISSION_SUBSTATION": 0.08}.items() for x in kv])
exposure = F.when(F.col("asset_type") == "FEEDER", F.col("overhead_pct")).when(F.col("asset_type") == "TRANSMISSION_LINE_SEGMENT", 1.0).otherwise(0.3)
vuln = (0.4 + F.col("veg_density")) * (1 + 0.25 * (3 - F.col("condition_score")))

p = (h.withColumn("tm", type_mult[F.col("asset_type")])
     .withColumn("p_ice", 1 - F.exp(-0.02 * F.pow(F.greatest(F.lit(0.0), F.col("ice_load_index") - 3.0), 1.5) * vuln * exposure))
     .withColumn("p_wind", 1 - F.exp(-0.6 * F.pow(F.greatest(F.lit(0.0), (F.coalesce("max_gust_kmh", F.lit(0)) - 60) / 45), 2.5)
                                     * (0.3 + F.col("veg_density")) * exposure))
     .withColumn("p_fire", F.least(F.lit(0.6), 1 - F.exp(-(0.08 * F.col("fire_hotspots_10km") + 0.01 * F.col("fire_hotspots_25km"))
                                                          * F.when(F.col("asset_type") == "TRANSMISSION_LINE_SEGMENT", 1.0)
                                                          .when(F.col("asset_type") == "FEEDER", 0.6).otherwise(0.3))))
     .withColumn("p_flood", F.when(F.col("river_exposed") & (F.col("river_pctile") > 0.97), 0.15 * (F.col("river_pctile") - 0.97) / 0.03)
                 .when(F.col("in_floodplain") & (F.col("precip_mm") > 40), 0.03).otherwise(0.0))
     .withColumn("p_other", F.lit(0.0012) * F.col("tm"))
     .withColumn("p_ice", F.col("p_ice") * F.col("tm")).withColumn("p_wind", F.col("p_wind") * F.col("tm"))
     .withColumn("p_any", 1 - (1 - F.col("p_ice")) * (1 - F.col("p_wind")) * (1 - F.col("p_fire")) * (1 - F.col("p_flood")) * (1 - F.col("p_other")))
     .withColumn("u", F.rand(SEED)))

ev = (p.where(F.col("u") < F.col("p_any"))
      .withColumn("cause", F.expr("""CASE greatest(p_ice, p_wind, p_fire, p_flood, p_other)
                                       WHEN p_ice THEN 'ICE' WHEN p_wind THEN 'WIND' WHEN p_fire THEN 'FIRE'
                                       WHEN p_flood THEN 'FLOOD' ELSE 'OTHER' END"""))
      .withColumn("r1", F.rand(SEED + 1)).withColumn("r2", F.randn(SEED + 2)).withColumn("r3", F.randn(SEED + 3)))

day_load = ev.groupBy("obs_date").agg(F.count("*").alias("concurrent_outages"))
ev = ev.join(day_load, "obs_date").withColumn("congestion", 1 + F.pow(F.col("concurrent_outages") / F.lit(crew_capacity), 0.6))

base_h = F.create_map(*[F.lit(x) for kv in {"ICE": 6.0, "WIND": 4.0, "FIRE": 12.0, "FLOOD": 24.0, "OTHER": 2.0}.items() for x in kv])
repair_h = F.create_map(*[F.lit(x) for kv in {"ICE": 8.0, "WIND": 6.0, "FIRE": 12.0, "FLOOD": 16.0, "OTHER": 3.0}.items() for x in kv])
materials = F.create_map(*[F.lit(x) for kv in {"ICE": 6000.0, "WIND": 5000.0, "FIRE": 15000.0, "FLOOD": 25000.0, "OTHER": 800.0}.items() for x in kv])
frac = (F.when(F.col("asset_type") == "FEEDER", 0.3 + 0.7 * F.col("r1"))
        .when(F.col("asset_type") == "DISTRIBUTION_SUBSTATION", 1.0)
        .when(F.col("asset_type") == "TRANSMISSION_SUBSTATION", 0.25).otherwise(0.04))  # transmission is largely redundant (N-1)

oms = (ev.withColumn("customers_interrupted", F.greatest(F.lit(1), F.round(F.col("customers_served") * frac)).cast("int"))
       .withColumn("duration_hours", F.round(base_h[F.col("cause")] * F.exp(0.5 * F.col("r2")) * F.col("congestion"), 2))
       .withColumn("customer_hours", F.round(F.col("customers_interrupted") * F.col("duration_hours"), 1))
       .withColumn("crew_hours", F.round(repair_h[F.col("cause")] * F.exp(0.4 * F.col("r3")), 2))
       .withColumn("restoration_cost_cad", F.round((F.col("crew_hours") * 450 + materials[F.col("cause")])
                                                   * F.when(F.col("congestion") > 2, 1.6).otherwise(1.0), 0))
       .withColumn("start_ts", F.concat_ws(" ", F.col("obs_date").cast("string"),
                                           F.format_string("%02d:%02d:00", (F.col("r1") * 24).cast("int"), (F.col("r1") * 3600 % 60).cast("int"))))
       .withColumn("outage_id", F.concat(F.lit("OMS-"), F.date_format("obs_date", "yyyyMMdd"), F.lit("-"), F.col("asset_id")))
       .select("outage_id", "asset_id", F.col("obs_date").cast("string").alias("event_date"), "start_ts", "cause",
               "customers_interrupted", "duration_hours", "customer_hours", "crew_hours", "restoration_cost_cad"))

pdf = oms.toPandas()
RUN_TS = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
out_dir = f"{RAW}/synthetic/oms_outages"
os.makedirs(out_dir, exist_ok=True)
for f in glob.glob(f"{out_dir}/*.csv"):  # idempotent: one simulated history at a time
    os.remove(f)
pdf.to_csv(f"{out_dir}/oms_outages_{RUN_TS}.csv", index=False)
print("simulated outages:", len(pdf))

# COMMAND ----------

# MAGIC %md ### Sanity check: the largest simulated event days should line up with real, known Canadian storms

# COMMAND ----------

top = (pdf.groupby("event_date").agg(outages=("outage_id", "count"), customers=("customers_interrupted", "sum"),
                                     customer_hours=("customer_hours", "sum"), avg_duration_h=("duration_hours", "mean"),
                                     cost_cad=("restoration_cost_cad", "sum"),
                                     main_cause=("cause", lambda s: s.value_counts().index[0]))
       .sort_values("customers", ascending=False).head(15))
print(top.to_string())
summary = {"outages": int(len(pdf)), "by_cause": pdf.cause.value_counts().to_dict(),
           "top_days": top.reset_index().head(10).to_dict(orient="records")}
dbutils.notebook.exit(json.dumps(summary, default=str))
