# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · Train, backtest and score the asset outage-risk model
# MAGIC * **Model:** gradient-boosted trees, P(asset outage | hazard exposure, asset vulnerability), per asset-day.
# MAGIC * **Train/test split:** time-based. Train on 2013–2022, test on 2023 → today. The test set contains the real Apr-2023 ice storm,
# MAGIC   the Jun-2023 Québec wildfires and the Mar-2025 Ontario ice storm.
# MAGIC * **Baseline:** what a utility does without hazard forecasts, i.e. rank assets by static vegetation/condition ("calendar" programme).
# MAGIC * **Registry:** MLflow → Unity Catalog `<catalog>.<schema>.outage_risk_model`, aliases `challenger` (every run) and `champion` (promoted only through the backtest gate).
# MAGIC * **Scoring:** (a) **LIVE**, from today's ECCC forecasts/alerts + CWFIS hotspots + river gauges; (b) **REPLAY**, historical storm days
# MAGIC   scored as if the observed hazard had been forecast. Replay shows what the tool would have flagged 24–48 h ahead.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
CATALOG, SCHEMA = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
FQ = f"{CATALOG}.{SCHEMA}"

import json, datetime as dt
import numpy as np, pandas as pd, mlflow
from mlflow.models import infer_signature
from pyspark.sql import functions as F
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss

mlflow.set_registry_uri("databricks-uc")
EVIDENCE = {}

NUM = ["zr_hours", "ip_hours", "ice_load_index", "max_gust_kmh", "precip_mm", "min_temp_c", "fire_hotspots_10km",
       "fire_hotspots_25km", "fire_max_frp", "river_pctile", "veg_density", "condition_score", "asset_age_years",
       "overhead_pct", "length_km", "month"]
BOOL = ["in_floodplain", "river_exposed"]
TYPES = ["FEEDER", "TRANSMISSION_LINE_SEGMENT", "DISTRIBUTION_SUBSTATION", "TRANSMISSION_SUBSTATION"]
FEATURES = NUM + BOOL + [f"type_{t}" for t in TYPES]
HAZARD_GROUPS = {"ICE": ["zr_hours", "ip_hours", "ice_load_index"], "WIND": ["max_gust_kmh"],
                 "FIRE": ["fire_hotspots_10km", "fire_hotspots_25km", "fire_max_frp"], "FLOOD": ["river_pctile", "precip_mm"]}
NEUTRAL = {"zr_hours": 0, "ip_hours": 0, "ice_load_index": 0, "max_gust_kmh": 30, "fire_hotspots_10km": 0,
           "fire_hotspots_25km": 0, "fire_max_frp": 0, "river_pctile": 0.5, "precip_mm": 0}


def prep(pdf):
    X = pdf.copy()
    for t in TYPES:
        X[f"type_{t}"] = (X["asset_type"] == t).astype(int)
    for b in BOOL:
        X[b] = X[b].fillna(False).astype(int)
    X["min_temp_c"] = X["min_temp_c"].fillna(0.0)
    X["max_gust_kmh"] = X["max_gust_kmh"].fillna(30.0)
    return X[FEATURES].astype(float)

# COMMAND ----------

# MAGIC %md ## Training set: all outage days + a 4% negative sample (re-weighted so probabilities stay calibrated)

# COMMAND ----------

NEG_RATE = 0.04
t = spark.table(f"{FQ}.gold_outage_training")
sample = t.where((F.col("label_outage") == 1) | (F.rand(11) < NEG_RATE))
pdf = sample.toPandas()
pdf["obs_date"] = pd.to_datetime(pdf["obs_date"])
pdf["w"] = np.where(pdf.label_outage == 1, 1.0, 1.0 / NEG_RATE)
train, test = pdf[pdf.obs_date < "2023-01-01"], pdf[pdf.obs_date >= "2023-01-01"]
print("train rows", len(train), "pos", int(train.label_outage.sum()), "| test rows", len(test), "pos", int(test.label_outage.sum()))
EVIDENCE["training_rows"] = {"train": len(train), "train_pos": int(train.label_outage.sum()), "test": len(test),
                             "test_pos": int(test.label_outage.sum()), "neg_sample_rate": NEG_RATE}

# COMMAND ----------

params = dict(max_iter=400, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=80, l2_regularization=1.0, random_state=42)
mlflow.set_experiment(f"/Users/{spark.sql('select current_user()').first()[0]}/grid_assurance_outage_risk")
with mlflow.start_run(run_name="hgb_outage_risk") as run:
    model = HistGradientBoostingClassifier(**params)
    Xtr, Xte = prep(train), prep(test)
    model.fit(Xtr, train.label_outage, sample_weight=train.w)
    p_te = model.predict_proba(Xte)[:, 1]
    # baseline: static "calendar" vegetation/condition ranking, no hazard information
    base_te = (test.veg_density.fillna(0.5) * test.overhead_pct.fillna(0.5) * (6 - test.condition_score)).values
    m = {"test_roc_auc": roc_auc_score(test.label_outage, p_te, sample_weight=test.w),
         "test_pr_auc": average_precision_score(test.label_outage, p_te, sample_weight=test.w),
         "test_brier": brier_score_loss(test.label_outage, p_te, sample_weight=test.w),
         "baseline_roc_auc": roc_auc_score(test.label_outage, base_te, sample_weight=test.w),
         "baseline_pr_auc": average_precision_score(test.label_outage, base_te, sample_weight=test.w)}
    mlflow.log_params(params)
    mlflow.log_metrics(m)
    sig = infer_signature(Xte.head(100), model.predict_proba(Xte.head(100))[:, 1])
    mlflow.sklearn.log_model(model, "model", signature=sig, input_example=Xte.head(5),
                             registered_model_name=f"{FQ}.outage_risk_model")
    run_id = run.info.run_id
print(json.dumps(m, indent=2))
EVIDENCE["metrics"] = {k: round(v, 4) for k, v in m.items()}

from mlflow import MlflowClient
client = MlflowClient()
MODEL_NAME = f"{FQ}.outage_risk_model"
challenger_version = max(int(v.version) for v in client.search_model_versions(f"name='{MODEL_NAME}'"))
client.set_registered_model_alias(MODEL_NAME, "challenger", challenger_version)

# COMMAND ----------

# MAGIC %md ## Event backtests on REAL storm days, and the champion/challenger promotion gate
# MAGIC Of the assets that failed on each real storm day, how many were in the top 10% of the risk list, compared with the calendar baseline?
# MAGIC Every run trains a **challenger**. It replaces `@champion` only if it is materially better on these storms
# MAGIC (mean top-10% recall at least +0.02) and no worse on unseen 2023+ data (ROC-AUC within 0.005). Otherwise the champion keeps scoring.
# MAGIC Retraining noise therefore cannot change the scores operations rely on, and a genuine drift improvement is promoted automatically. Every decision is logged.

# COMMAND ----------

EVENTS = {"2022-05-21": "Derecho (ON/QC)", "2023-04-05": "Québec ice storm", "2023-06-03": "Québec wildfires (peak hotspot day near assets)",
          "2025-03-30": "Ontario ice storm (Orillia/Peterborough)", "2025-03-31": "Ontario ice storm day 2", "2013-12-22": "Toronto ice storm"}
EVENT_DATA = {day: t.where(F.col("obs_date") == day).toPandas() for day in EVENTS}


def backtest(mdl):
    rows = []
    for day, label in EVENTS.items():
        d = EVENT_DATA[day].copy()
        if d.empty:
            continue
        d["p"] = mdl.predict_proba(prep(d))[:, 1]
        d["base"] = d.veg_density.fillna(0.5) * d.overhead_pct.fillna(0.5) * (6 - d.condition_score)
        k = max(1, int(0.10 * len(d)))
        top_m, top_b = d.nlargest(k, "p"), d.nlargest(k, "base")
        pos, ch = d.label_outage.sum(), d.customer_hours.sum()
        rows.append({"event_date": day, "event": label, "assets": len(d), "assets_failed": int(pos),
                     "customer_hours": round(float(ch)),
                     "model_top10pct_recall": round(top_m.label_outage.sum() / pos, 3) if pos else None,
                     "baseline_top10pct_recall": round(top_b.label_outage.sum() / pos, 3) if pos else None,
                     "model_top10pct_customer_hours_share": round(top_m.customer_hours.sum() / ch, 3) if ch else None,
                     "baseline_top10pct_customer_hours_share": round(top_b.customer_hours.sum() / ch, 3) if ch else None,
                     "max_zr_hours_observed": float(d.zr_hours.max()), "max_gust_kmh_observed": float(d.max_gust_kmh.max()),
                     "max_fire_hotspots_10km": int(d.fire_hotspots_10km.max())})
    return rows


def mean_recall(rows):
    v = [r["model_top10pct_recall"] for r in rows if r["model_top10pct_recall"] is not None]
    return float(np.mean(v)) if v else 0.0


challenger = model
ch_rows, ch_auc = backtest(challenger), m["test_roc_auc"]
try:
    champion_version = int(client.get_model_version_by_alias(MODEL_NAME, "champion").version)
    champion = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@champion")
    cp_rows = backtest(champion)
    cp_auc = roc_auc_score(test.label_outage, champion.predict_proba(Xte)[:, 1], sample_weight=test.w)
except Exception as e:  # first run: no champion yet
    print("no champion yet:", e)
    champion_version, champion, cp_rows, cp_auc = None, None, [], -1.0

RECALL_MARGIN, AUC_TOLERANCE = 0.02, 0.005
promote = champion is None or (mean_recall(ch_rows) >= mean_recall(cp_rows) + RECALL_MARGIN and ch_auc >= cp_auc - AUC_TOLERANCE)
if promote:
    client.set_registered_model_alias(MODEL_NAME, "champion", challenger_version)
    model, bt_rows, serving_version = challenger, ch_rows, challenger_version
else:
    model, bt_rows, serving_version = champion, cp_rows, champion_version
decision = {"evaluated_at": pd.Timestamp.utcnow().isoformat(), "champion_version_before": champion_version,
            "challenger_version": challenger_version, "promoted": bool(promote), "serving_version": serving_version,
            "champion_mean_top10_recall": round(mean_recall(cp_rows), 4), "challenger_mean_top10_recall": round(mean_recall(ch_rows), 4),
            "champion_test_roc_auc": round(float(cp_auc), 4), "challenger_test_roc_auc": round(float(ch_auc), 4),
            "rule": f"promote if mean recall >= champion + {RECALL_MARGIN} and ROC-AUC >= champion - {AUC_TOLERANCE}"}
print(json.dumps(decision, indent=2))
spark.createDataFrame(pd.DataFrame([decision]).astype(str)).write.mode("append").option("mergeSchema", "true").saveAsTable(f"{FQ}.gold_model_promotion_log")
EVIDENCE["promotion_decision"] = decision
EVIDENCE["registered_model"] = {"name": MODEL_NAME, "version": serving_version, "alias": "champion", "challenger_version": challenger_version, "run_id": run_id}
if not promote:  # report the serving model's metrics, not the rejected challenger's
    EVIDENCE["challenger_metrics"] = {k: round(v, 4) for k, v in m.items()}
    EVIDENCE["metrics"] = {**EVIDENCE["metrics"], "test_roc_auc": round(float(cp_auc), 4)}

bt = pd.DataFrame(bt_rows)
print(bt.to_string(index=False))
spark.createDataFrame(bt).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_model_backtest")
EVIDENCE["backtest"] = bt_rows

# COMMAND ----------

# MAGIC %md ## Score: LIVE forecast + REPLAY scenarios → `gold_asset_risk_scored`

# COMMAND ----------

assets = spark.table(f"{FQ}.gold_assets").select("asset_id", "name", "asset_type", "lat", "lon", "province", "region", "city_name",
                                                 "depot_id", "customers_served", "critical_facilities", "voltage_kv",
                                                 "last_veg_trim_date", "days_since_trim", "structure_type").toPandas()
oms = spark.table(f"{FQ}.silver_oms_outages").groupBy("cause").agg(F.avg("duration_hours").alias("d")).toPandas()
DUR = dict(zip(oms.cause, oms.d))
FRAC = {"FEEDER": 0.65, "DISTRIBUTION_SUBSTATION": 1.0, "TRANSMISSION_SUBSTATION": 0.25, "TRANSMISSION_LINE_SEGMENT": 0.04}

# optional GenAI-extracted forecast hazards (from 04a), if present
try:
    ai = spark.table(f"{FQ}.gold_ai_forecast_hazards").select("city_id", "ai_ice_accretion_mm", "ai_gust_kmh", "ai_rain_mm").toPandas()
except Exception:
    ai = pd.DataFrame(columns=["city_id", "ai_ice_accretion_mm", "ai_gust_kmh", "ai_rain_mm"])


def score(df, scenario, label):
    X = prep(df)
    p = model.predict_proba(X)[:, 1]
    out = df[["asset_id"]].copy()
    out["risk_probability"] = p
    contrib = {}
    for hz, cols in HAZARD_GROUPS.items():
        Xn = X.copy()
        for c in cols:
            Xn[c] = NEUTRAL[c]
        contrib[hz] = np.clip(p - model.predict_proba(Xn)[:, 1], 0, None)
    C = pd.DataFrame(contrib)
    out["dominant_hazard"] = np.where(C.max(axis=1) > 0.01, C.idxmax(axis=1), "BACKGROUND")
    for hz in HAZARD_GROUPS:
        out[f"contrib_{hz.lower()}"] = C[hz].round(4).values
    out["scenario"], out["scenario_label"] = scenario, label
    for c in ["zr_hours", "ip_hours", "max_gust_kmh", "fire_hotspots_10km", "river_pctile", "precip_mm"]:
        out[f"hz_{c}"] = df[c].values
    return out


live = spark.table(f"{FQ}.gold_asset_forecast_features").toPandas()
if not ai.empty:
    live = live.merge(ai, on="city_id", how="left")
    live["zr_hours"] = np.maximum(live.zr_hours, live.ai_ice_accretion_mm.fillna(0) * 1.2)  # ~1 h of ZR per mm accretion
    live["ice_load_index"] = live.zr_hours + 0.5 * live.ip_hours
    live["max_gust_kmh"] = np.maximum(live.max_gust_kmh.fillna(0), live.ai_gust_kmh.fillna(0))
    live["precip_mm"] = np.maximum(live.precip_mm.fillna(0), live.ai_rain_mm.fillna(0))
frames = [score(live, "LIVE", f"Live forecast {dt.date.today()}")]
for day, label in EVENTS.items():
    d = spark.table(f"{FQ}.gold_asset_hazard_daily").where(F.col("obs_date") == day).toPandas()
    if not d.empty:
        frames.append(score(d, f"REPLAY_{day}", f"Replay: {label} ({day})"))
S = pd.concat(frames).merge(assets, on="asset_id", how="left")

# ── time dimension: when does the hazard hit each asset, and how much lead time is left? ──────────────
MUTUAL_AID_LEAD_H = 48   # out-of-region crews: engaged 2-3 days ahead, 2+ days to drive in (ORU 2023)
PRE_DECISION_H = 60      # REPLAY scenarios are shown "as at" 60 h before the territory's first hazard hour
geo = spark.table(f"{FQ}.gold_assets").select("asset_id", "wx_site", "city_id").toPandas()
dep = spark.table(f"{FQ}.bronze_depots").select("depot_id", F.col("lat").alias("d_lat"), F.col("lon").alias("d_lon")).dropDuplicates(["depot_id"]).toPandas()
HAZ_OBS = "(is_freezing_rain OR is_ice_pellets OR is_freezing_drizzle OR wind_kmh >= 50)"
timing = []
for day in EVENTS:
    t = spark.sql(f"""
        SELECT s.site_name AS wx_site, min(h.obs_ts_utc) AS hazard_onset_ts, max(h.obs_ts_utc) AS hazard_end_ts,
               max_by(h.obs_ts_utc, CAST(h.is_freezing_rain AS INT) * 100 + coalesce(h.wind_kmh, 0)) AS hazard_peak_ts
        FROM {FQ}.silver_wx_hourly h JOIN {FQ}.silver_wx_sites s USING (climate_id)
        WHERE h.obs_ts_utc BETWEEN timestamp'{day} 00:00:00' - INTERVAL 12 HOURS AND timestamp'{day} 00:00:00' + INTERVAL 36 HOURS
          AND {HAZ_OBS}
        GROUP BY s.site_name""").toPandas()
    t["scenario"] = f"REPLAY_{day}"
    timing.append(geo.merge(t, on="wx_site", how="inner")[["scenario", "asset_id", "hazard_onset_ts", "hazard_peak_ts", "hazard_end_ts"]])
lt = spark.sql(f"""
    SELECT city_id, min(forecast_ts) AS hazard_onset_ts, max(forecast_ts) AS hazard_end_ts,
           max_by(forecast_ts, CAST(is_freezing_rain AS INT) * 100 + coalesce(gust_kmh, wind_kmh * 1.45, 0)) AS hazard_peak_ts
    FROM {FQ}.silver_forecast_hourly
    WHERE is_freezing_rain OR is_ice_pellets OR is_freezing_drizzle OR coalesce(gust_kmh, wind_kmh * 1.45) >= 60
    GROUP BY city_id""").toPandas()
lt = geo.merge(lt, on="city_id", how="inner"); lt["scenario"] = "LIVE"
timing.append(lt[["scenario", "asset_id", "hazard_onset_ts", "hazard_peak_ts", "hazard_end_ts"]])
T = pd.concat(timing)
for c in ["hazard_onset_ts", "hazard_peak_ts", "hazard_end_ts"]:
    T[c] = pd.to_datetime(T[c], utc=True).dt.tz_localize(None)
S = S.merge(T, on=["scenario", "asset_id"], how="left")
# wildfire hotspots are daily: if fire is the driver and no hourly weather hazard, onset = midday of the detection day
fire = S.hazard_onset_ts.isna() & (S.hz_fire_hotspots_10km > 0) & S.scenario.str.startswith("REPLAY_")
day0 = pd.to_datetime(S.scenario.str.replace("REPLAY_", "", regex=False), errors="coerce")
S.loc[fire, "hazard_onset_ts"] = day0[fire] + pd.Timedelta(hours=12)
S.loc[fire, "hazard_peak_ts"] = day0[fire] + pd.Timedelta(hours=16)
S.loc[fire, "hazard_end_ts"] = day0[fire] + pd.Timedelta(hours=23)
# LIVE "as of" = time of the ECCC forecast snapshot actually used (not the scoring time), so stale inputs are visible
snap = spark.table(f"{FQ}.gold_asset_forecast_features").agg(F.max("forecast_snapshot")).first()[0]
now_utc = (pd.to_datetime(snap, format="%Y%m%dT%H%M%SZ") if snap else pd.Timestamp.utcnow().tz_localize(None)).floor("h")
first_onset = S.groupby("scenario").hazard_onset_ts.transform("min")
S["as_of_ts"] = np.where(S.scenario == "LIVE", now_utc, first_onset - pd.Timedelta(hours=PRE_DECISION_H))
S["as_of_ts"] = pd.to_datetime(S["as_of_ts"])
S["hours_to_onset"] = ((S.hazard_onset_ts - S.as_of_ts).dt.total_seconds() / 3600).round(1)
S["hazard_duration_h"] = ((S.hazard_end_ts - S.hazard_onset_ts).dt.total_seconds() / 3600 + 1).round(1)
S["mutual_aid_decision_by_ts"] = S.hazard_onset_ts - pd.Timedelta(hours=MUTUAL_AID_LEAD_H)
S["hours_to_mutual_aid_decision"] = ((S.mutual_aid_decision_by_ts - S.as_of_ts).dt.total_seconds() / 3600).round(1)
S = S.merge(dep, on="depot_id", how="left")
d_km = 6371 * 2 * np.arcsin(np.sqrt(np.sin(np.radians(S.lat - S.d_lat) / 2) ** 2 + np.cos(np.radians(S.lat)) * np.cos(np.radians(S.d_lat)) * np.sin(np.radians(S.lon - S.d_lon) / 2) ** 2))
S["crew_travel_h"] = (0.5 + d_km * 1.3 / 60).round(1)   # 30 min mobilisation + road distance (1.3× straight line) at 60 km/h
S["crew_can_stage_before_onset"] = S.hours_to_onset > S.crew_travel_h
S = S.drop(columns=["d_lat", "d_lon"])

S["risk_tier"] = pd.cut(S.risk_probability, [-1, 0.04, 0.12, 0.30, 2], labels=["LOW", "ELEVATED", "HIGH", "CRITICAL"]).astype(str)
S["expected_customers_out"] = (S.risk_probability * S.asset_type.map(FRAC) * S.customers_served).round(1)
S["expected_duration_h"] = S.dominant_hazard.map(DUR).fillna(DUR.get("OTHER", 3.0)).round(2)
S["expected_customer_hours"] = (S.expected_customers_out * S.expected_duration_h).round(1)
S["value_at_risk_cad_conservative"] = (S.expected_customer_hours * 4.20).round(0)  # ICE floor C$/kWh × 1 kWh/h
S["value_at_risk_cad_base"] = (S.expected_customer_hours * 11.64).round(0)          # Alberta residential VoLL
S["risk_rank"] = S.groupby("scenario").risk_probability.rank(ascending=False, method="first").astype(int)
S["model_version"] = serving_version
S["scored_at"] = pd.Timestamp.utcnow().tz_localize(None)
# ── hourly hazard timeline for the map time-slider (observed for REPLAY, forecast for LIVE) ─────────────
win = S.groupby("scenario").agg(t0=("as_of_ts", "min"), t1=("hazard_end_ts", "max")).reset_index()
tl_parts = []
for _, w in win.iterrows():
    if pd.isna(w.t0):
        continue
    t1 = (w.t1 if pd.notna(w.t1) else w.t0 + pd.Timedelta(hours=24)) + pd.Timedelta(hours=6)
    if w.scenario == "LIVE":
        q = f"""
          SELECT 'LIVE' AS scenario, f.city_id AS place_id, f.city_name AS place_name, c.lat, c.lon, f.forecast_ts AS ts,
                 f.condition, f.is_freezing_rain AS freezing_rain, f.is_ice_pellets AS ice_pellets, f.is_freezing_drizzle AS freezing_drizzle,
                 coalesce(f.gust_kmh, f.wind_kmh * 1.45) AS gust_kmh, 'forecast' AS kind
          FROM {FQ}.silver_forecast_hourly f
          JOIN (SELECT city_id, first(lat) lat, first(lon) lon FROM {FQ}.bronze_forecast_hourly GROUP BY city_id) c USING (city_id)"""
    else:
        q = f"""
          SELECT '{w.scenario}' AS scenario, s.site_name AS place_id, s.site_name AS place_name, s.site_lat AS lat, s.site_lon AS lon,
                 h.obs_ts_utc AS ts, h.weather_desc AS condition, h.is_freezing_rain AS freezing_rain, h.is_ice_pellets AS ice_pellets,
                 h.is_freezing_drizzle AS freezing_drizzle, h.wind_kmh * 1.45 AS gust_kmh, 'observed' AS kind
          FROM {FQ}.silver_wx_hourly h JOIN {FQ}.silver_wx_sites s USING (climate_id)
          WHERE h.obs_ts_utc BETWEEN timestamp'{w.t0:%Y-%m-%d %H:%M:%S}' AND timestamp'{t1:%Y-%m-%d %H:%M:%S}'"""
    part = spark.sql(q).where("freezing_rain OR ice_pellets OR freezing_drizzle OR gust_kmh >= 60")
    tl_parts.append(part)
if tl_parts:
    from functools import reduce
    tl = reduce(lambda a, b: a.unionByName(b), tl_parts).dropDuplicates(["scenario", "place_id", "ts"])
    tl = tl.withColumn("hazard", F.when(F.col("freezing_rain"), "Freezing rain").when(F.col("ice_pellets"), "Ice pellets")
                       .when(F.col("freezing_drizzle"), "Freezing drizzle").otherwise("Damaging wind"))
    tl.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_hazard_timeline")
    spark.sql(f"ALTER TABLE {FQ}.gold_hazard_timeline SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
    EVIDENCE["hazard_timeline_rows"] = {r.scenario: r["count"] for r in spark.table(f"{FQ}.gold_hazard_timeline").groupBy("scenario").count().collect()}

sdf = spark.createDataFrame(S)
sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_asset_risk_scored")
spark.sql(f"ALTER TABLE {FQ}.gold_asset_risk_scored SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")

summary = (S.groupby(["scenario", "scenario_label", "region"]).agg(
    assets=("asset_id", "count"), critical=("risk_tier", lambda s: (s == "CRITICAL").sum()), high=("risk_tier", lambda s: (s == "HIGH").sum()),
    customers_exposed=("customers_served", lambda s: int(s[S.loc[s.index, "risk_tier"].isin(["CRITICAL", "HIGH"]) & (S.loc[s.index, "asset_type"] == "FEEDER")].sum())),  # feeder-level: no double counting
    expected_customers_out=("expected_customers_out", "sum"), expected_customer_hours=("expected_customer_hours", "sum"),
    value_at_risk_cad_conservative=("value_at_risk_cad_conservative", "sum"),
    top_hazard=("dominant_hazard", lambda s: s[s != "BACKGROUND"].value_counts().index[0] if (s != "BACKGROUND").any() else "BACKGROUND"),
    first_hazard_onset_ts=("hazard_onset_ts", "min"), last_hazard_end_ts=("hazard_end_ts", "max"),
    min_hours_to_onset=("hours_to_onset", "min"), as_of_ts=("as_of_ts", "first"))
    .reset_index())
spark.createDataFrame(summary).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_region_risk_summary")

scen = (S.groupby("scenario_label").agg(critical=("risk_tier", lambda s: int((s == "CRITICAL").sum())),
                                        high=("risk_tier", lambda s: int((s == "HIGH").sum())),
                                        expected_customers_out=("expected_customers_out", lambda s: round(float(s.sum()))),
                                        expected_customer_hours=("expected_customer_hours", lambda s: round(float(s.sum()))))
        .reset_index())
print(scen.to_string(index=False))
EVIDENCE["scenario_summary"] = scen.to_dict(orient="records")
EVIDENCE["timing"] = (S.groupby("scenario_label").agg(as_of=("as_of_ts", "first"), first_onset=("hazard_onset_ts", "min"),
                                                       last_end=("hazard_end_ts", "max"), assets_with_timing=("hazard_onset_ts", "count"))
                      .reset_index().astype(str).to_dict(orient="records"))
EVIDENCE["top10_live"] = S[S.scenario == "LIVE"].nsmallest(10, "risk_rank")[
    ["risk_rank", "asset_id", "name", "asset_type", "region", "risk_probability", "risk_tier", "dominant_hazard", "customers_served"]
].round(4).to_dict(orient="records")
dbutils.notebook.exit(json.dumps(EVIDENCE, default=str))
