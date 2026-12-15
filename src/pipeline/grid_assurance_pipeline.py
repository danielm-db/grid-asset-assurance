# Lakeflow Declarative Pipeline: Grid Asset Assurance & Risk Evaluator (Laurentian Grid Co., fictional)
# bronze  = Auto Loader over the raw UC Volume (public ECCC/NRCan data + synthetic LGC system exports)
# silver  = typed, de-duplicated, spatially indexed (H3) data
# gold    = asset × day hazard history (training) and asset × now forecast features (scoring)
import dlt
from pyspark.sql import functions as F, Window as W
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, IntegerType, BooleanType

RAW = spark.conf.get("grid.raw_path")
HISTORY_START = spark.conf.get("grid.history_start", "2013-01-01")


def autoload(sub, fmt="json", schema=None, **opts):
    r = (spark.readStream.format("cloudFiles")
         .option("cloudFiles.format", fmt)
         .option("cloudFiles.inferColumnTypes", "true")
         .option("cloudFiles.schemaEvolutionMode", "rescue"))
    if fmt == "csv":
        r = r.option("header", "true")
    for k, v in opts.items():
        r = r.option(k, v)
    if schema is not None:
        r = r.schema(schema)
    return (r.load(f"{RAW}/{sub}")
            .withColumn("_source_file", F.col("_metadata.file_path"))
            .withColumn("_ingested_at", F.current_timestamp()))


def haversine_km(lat1, lon1, lat2, lon2):
    return F.lit(6371.0) * 2 * F.asin(F.sqrt(
        F.pow(F.sin(F.radians(lat2 - lat1) / 2), 2) +
        F.cos(F.radians(lat1)) * F.cos(F.radians(lat2)) * F.pow(F.sin(F.radians(lon2 - lon1) / 2), 2)))


PUBLIC = {"source_type": "public", "licence": "OGL-Canada", "contains_pii": "false"}
SYNTH = {"source_type": "synthetic", "licence": "internal-synthetic", "contains_pii": "false"}

def latest_snapshot(df):
    """Synthetic exports are full snapshots; keep only the newest file (file names carry the run timestamp)."""
    return df.join(df.agg(F.max("_source_file").alias("_source_file")), "_source_file")

# ───────────────────────────── BRONZE ─────────────────────────────

@dlt.table(comment="ECCC climate-hourly observations (weather-type stations). Source: api.weather.gc.ca", table_properties={"quality": "bronze", **PUBLIC})
def bronze_wx_hourly():
    return autoload("eccc_hourly")


@dlt.table(comment="ECCC climate-daily observations (max gust, precip). Source: api.weather.gc.ca", table_properties={"quality": "bronze", **PUBLIC})
def bronze_wx_daily():
    return autoload("eccc_daily")


@dlt.table(comment="ECCC climate station metadata", table_properties={"quality": "bronze", **PUBLIC})
def bronze_wx_stations():
    return autoload("climate_stations")


@dlt.table(comment="Water Survey of Canada hydrometric stations (active, real-time)", table_properties={"quality": "bronze", **PUBLIC})
def bronze_hydro_stations():
    return autoload("hydro_stations")


@dlt.table(comment="Hydrometric daily mean level/discharge (HYDAT)", table_properties={"quality": "bronze", **PUBLIC})
def bronze_hydro_daily():
    return autoload("hydro_daily")


@dlt.table(comment="Hydrometric real-time (5-min) level/discharge, last 3 days per snapshot", table_properties={"quality": "bronze", **PUBLIC})
def bronze_hydro_realtime():
    return autoload("hydro_realtime")


@dlt.table(comment="ECCC city-page 24 h hourly forecasts (flattened)", table_properties={"quality": "bronze", **PUBLIC})
def bronze_forecast_hourly():
    return autoload("forecast_hourly")


@dlt.table(comment="ECCC city-page multi-day text forecasts (flattened)", table_properties={"quality": "bronze", **PUBLIC})
def bronze_forecast_text():
    return autoload("forecast_text")


@dlt.table(comment="ECCC active weather alerts (polygons + text)", table_properties={"quality": "bronze", **PUBLIC})
def bronze_weather_alerts():
    return autoload("alerts")


HOT_SCHEMA = StructType([StructField(c, StringType()) for c in
                         ["rep_date", "lat", "lon", "source", "sensor", "frp", "fwi", "fuel", "ros", "hfi"]])


@dlt.table(comment="NRCan CWFIS satellite fire hotspots (archive + recent), territory bbox", table_properties={"quality": "bronze", **PUBLIC})
def bronze_fire_hotspots():
    return autoload("cwfis_hotspots", fmt="csv", schema=HOT_SCHEMA)


ASSET_COLS = [("asset_id", StringType()), ("asset_type", StringType()), ("name", StringType()), ("lat", DoubleType()),
              ("lon", DoubleType()), ("province", StringType()), ("voltage_kv", IntegerType()), ("install_year", IntegerType()),
              ("condition_score", IntegerType()), ("overhead_pct", DoubleType()), ("veg_density", DoubleType()),
              ("last_veg_trim_date", StringType()), ("in_floodplain", BooleanType()), ("length_km", DoubleType()),
              ("customers_served", IntegerType()), ("critical_facilities", IntegerType()), ("parent_asset_id", StringType()),
              ("source_ref", StringType()), ("depot_id", StringType()), ("structure_type", StringType())]


@dlt.table(comment="SYNTHETIC LGC asset registry export (EAM/GIS), anchored to NRCan CanVec geometry", table_properties={"quality": "bronze", **SYNTH})
def bronze_assets():
    return autoload("synthetic/assets", fmt="csv", schema=StructType([StructField(n, t) for n, t in ASSET_COLS]))


@dlt.table(comment="SYNTHETIC LGC service depots", table_properties={"quality": "bronze", **SYNTH})
def bronze_depots():
    return autoload("synthetic/depots", fmt="csv", schema=StructType([StructField(n, t) for n, t in [
        ("depot_id", StringType()), ("town", StringType()), ("region", StringType()), ("lat", DoubleType()), ("lon", DoubleType()),
        ("line_crews", IntegerType()), ("veg_crews", IntegerType()), ("inspection_crews", IntegerType())]]))


@dlt.table(comment="SYNTHETIC LGC crews", table_properties={"quality": "bronze", **SYNTH})
def bronze_crews():
    return autoload("synthetic/crews", fmt="csv", schema=StructType([StructField(n, t) for n, t in [
        ("crew_id", StringType()), ("depot_id", StringType()), ("crew_type", StringType()), ("crew_size", IntegerType()),
        ("home_lat", DoubleType()), ("home_lon", DoubleType())]]))


OMS_COLS = [("outage_id", StringType()), ("asset_id", StringType()), ("event_date", StringType()), ("start_ts", StringType()),
            ("cause", StringType()), ("customers_interrupted", IntegerType()), ("duration_hours", DoubleType()),
            ("customer_hours", DoubleType()), ("crew_hours", DoubleType()), ("restoration_cost_cad", DoubleType())]


@dlt.table(comment="SYNTHETIC LGC outage management system (OMS) history, simulated from REAL hazard observations", table_properties={"quality": "bronze", **SYNTH})
def bronze_oms_outages():
    return autoload("synthetic/oms_outages", fmt="csv", schema=StructType([StructField(n, t) for n, t in OMS_COLS]))

# ───────────────────────────── SILVER ─────────────────────────────

@dlt.table(comment="Weather-observing stations grouped into sites (legacy + current climate IDs)", table_properties={"quality": "silver", **PUBLIC})
def silver_wx_sites():
    s = dlt.read("bronze_wx_stations")
    w = W.partitionBy("SITE_NAME").orderBy(F.col("HLY_LAST_DATE").desc_nulls_last())
    return (s.select("CLIMATE_IDENTIFIER", "SITE_NAME", "PROV_STATE_TERR_CODE", "HLY_LAST_DATE",
                     F.col("LATITUDE_DD").cast("double").alias("lat"), F.col("LONGITUDE_DD").cast("double").alias("lon"))
            .dropDuplicates(["CLIMATE_IDENTIFIER"])
            .withColumn("_rn", F.row_number().over(w))
            .withColumn("site_lat", F.first("lat").over(w)).withColumn("site_lon", F.first("lon").over(w))
            .select(F.col("CLIMATE_IDENTIFIER").alias("climate_id"), F.col("SITE_NAME").alias("site_name"),
                    F.col("PROV_STATE_TERR_CODE").alias("province"), "site_lat", "site_lon"))


@dlt.table(comment="Hourly observations, typed and de-duplicated, with freezing-rain / ice-pellet flags", table_properties={"quality": "silver", **PUBLIC})
@dlt.expect_or_drop("valid_ts", "obs_ts_utc IS NOT NULL")
def silver_wx_hourly():
    h = dlt.read("bronze_wx_hourly")
    desc = F.coalesce(F.col("WEATHER_ENG_DESC").cast("string"), F.lit("NA"))
    out = (h.select(F.col("CLIMATE_IDENTIFIER").cast("string").alias("climate_id"),
                    F.to_timestamp("UTC_DATE").alias("obs_ts_utc"),
                    F.to_date(F.substring(F.col("LOCAL_DATE").cast("string"), 1, 10)).alias("obs_date"),
                    F.col("TEMP").cast("double").alias("temp_c"),
                    F.col("PRECIP_AMOUNT").cast("double").alias("precip_mm"),
                    F.col("WIND_SPEED").cast("double").alias("wind_kmh"),
                    desc.alias("weather_desc"))
           .withColumn("is_freezing_rain", F.col("weather_desc").rlike("(?i)freezing rain"))
           .withColumn("is_freezing_drizzle", F.col("weather_desc").rlike("(?i)freezing drizzle"))
           .withColumn("is_ice_pellets", F.col("weather_desc").rlike("(?i)ice pellets")))
    return out.dropDuplicates(["climate_id", "obs_ts_utc"])


@dlt.table(comment="Site × day weather hazards: freezing-rain hours, ice-pellet hours, gust, precip, temperature", table_properties={"quality": "silver", **PUBLIC})
def silver_wx_site_day():
    sites = dlt.read("silver_wx_sites")
    h = (dlt.read("silver_wx_hourly").join(sites.select("climate_id", "site_name"), "climate_id")
         .groupBy("site_name", "obs_date")
         .agg(F.sum(F.col("is_freezing_rain").cast("int")).alias("zr_hours"),
              F.sum(F.col("is_ice_pellets").cast("int")).alias("ip_hours"),
              F.sum(F.col("is_freezing_drizzle").cast("int")).alias("fzdz_hours"),
              F.max("wind_kmh").alias("max_wind_kmh"), F.min("temp_c").alias("min_temp_c"),
              F.count("*").alias("obs_hours")))
    d = (dlt.read("bronze_wx_daily")
         .select(F.col("CLIMATE_IDENTIFIER").cast("string").alias("climate_id"),
                 F.to_date(F.substring(F.col("LOCAL_DATE").cast("string"), 1, 10)).alias("obs_date"),
                 F.col("SPEED_MAX_GUST").cast("double").alias("max_gust_kmh"),
                 F.col("TOTAL_PRECIPITATION").cast("double").alias("precip_mm"))
         .join(sites.select("climate_id", "site_name"), "climate_id")
         .groupBy("site_name", "obs_date").agg(F.max("max_gust_kmh").alias("max_gust_kmh"), F.max("precip_mm").alias("precip_mm")))
    s = sites.groupBy("site_name").agg(F.first("site_lat").alias("site_lat"), F.first("site_lon").alias("site_lon"))
    return (h.join(d, ["site_name", "obs_date"], "full").join(s, "site_name", "left")
            .withColumn("max_gust_kmh", F.coalesce("max_gust_kmh", F.col("max_wind_kmh") * 1.45))
            .fillna({"zr_hours": 0, "ip_hours": 0, "fzdz_hours": 0, "precip_mm": 0.0})
            .withColumn("ice_load_index", F.col("zr_hours") + 0.3 * F.col("fzdz_hours") + 0.5 * F.col("ip_hours")))


@dlt.table(comment="River daily value (discharge, else level) and its percentile vs. the station's own 2013+ history", table_properties={"quality": "silver", **PUBLIC})
def silver_hydro_day():
    daily = dlt.read("bronze_hydro_daily").select(
        F.col("STATION_NUMBER").alias("station"), F.to_date("DATE").alias("obs_date"),
        F.coalesce(F.col("DISCHARGE").cast("double"), F.col("LEVEL").cast("double")).alias("value"),
        F.lit("daily_mean").alias("src"))
    rt = (dlt.read("bronze_hydro_realtime")
          .select(F.col("STATION_NUMBER").alias("station"), F.to_date(F.to_timestamp("DATETIME")).alias("obs_date"),
                  F.coalesce(F.col("DISCHARGE").cast("double"), F.col("LEVEL").cast("double")).alias("value"))
          .groupBy("station", "obs_date").agg(F.avg("value").alias("value")).withColumn("src", F.lit("realtime")))
    u = daily.unionByName(rt).where("value IS NOT NULL")
    u = (u.withColumn("_p", F.when(F.col("src") == "daily_mean", 0).otherwise(1))
         .withColumn("_rn", F.row_number().over(W.partitionBy("station", "obs_date").orderBy("_p")))
         .where("_rn = 1").drop("_p", "_rn"))
    return u.withColumn("value_pctile", F.percent_rank().over(W.partitionBy("station").orderBy("value")))


@dlt.table(comment="Fire hotspots with H3 cells (res 6 ≈ 3.2 km edge)", table_properties={"quality": "silver", **PUBLIC})
@dlt.expect_or_drop("valid_point", "lat IS NOT NULL AND lon IS NOT NULL")
def silver_fire_hotspots():
    h = dlt.read("bronze_fire_hotspots")
    return (h.select(F.to_date(F.substring("rep_date", 1, 10)).alias("obs_date"),
                     F.col("lat").cast("double").alias("lat"), F.col("lon").cast("double").alias("lon"),
                     F.col("frp").cast("double").alias("frp"), F.col("fwi").cast("double").alias("fwi"))
            .dropDuplicates(["obs_date", "lat", "lon"])
            .withColumn("h3_r6", F.expr("h3_longlatash3(lon, lat, 6)")))


@dlt.table(comment="SYNTHETIC LGC asset registry, typed, joined to nearest weather site, river gauge and forecast city", table_properties={"quality": "silver", **SYNTH})
@dlt.expect_or_fail("unique_asset_ids", "asset_id IS NOT NULL")
@dlt.expect("has_customers", "customers_served >= 0")
def silver_assets():
    a = latest_snapshot(dlt.read("bronze_assets")).dropDuplicates(["asset_id"]).drop("_rescued_data", "_source_file", "_ingested_at")
    sites = dlt.read("silver_wx_sites").groupBy("site_name").agg(F.first("site_lat").alias("s_lat"), F.first("site_lon").alias("s_lon"))
    hyd = dlt.read("bronze_hydro_stations").select(F.col("STATION_NUMBER").alias("hydro_station"),
                                                   F.col("lat").alias("h_lat"), F.col("lon").alias("h_lon")).dropDuplicates(["hydro_station"])
    cities = (dlt.read("bronze_forecast_hourly").select("city_id", "city_name", "region", F.col("lat").alias("c_lat"), F.col("lon").alias("c_lon"))
              .dropDuplicates(["city_id"]))

    def nearest(df, other, lat, lon, key, dist_name):
        j = df.select("asset_id", "lat", "lon").crossJoin(F.broadcast(other)).withColumn(dist_name, haversine_km(F.col("lat"), F.col("lon"), F.col(lat), F.col(lon)))
        w = W.partitionBy("asset_id").orderBy(dist_name)
        return j.withColumn("_rn", F.row_number().over(w)).where("_rn=1").drop("_rn", "lat", "lon", lat, lon)

    out = (a.join(nearest(a, sites, "s_lat", "s_lon", "site_name", "wx_site_km"), "asset_id")
           .join(nearest(a, hyd, "h_lat", "h_lon", "hydro_station", "hydro_km"), "asset_id")
           .join(nearest(a, cities, "c_lat", "c_lon", "city_id", "city_km"), "asset_id")
           .withColumnRenamed("site_name", "wx_site")
           .withColumn("asset_age_years", F.lit(2026) - F.col("install_year"))
           .withColumn("days_since_trim", F.datediff(F.current_date(), F.to_date("last_veg_trim_date")))
           .withColumn("h3_r6", F.expr("h3_longlatash3(lon, lat, 6)"))
           .withColumn("river_exposed", F.col("in_floodplain") & (F.col("hydro_km") < 15)))
    return out


@dlt.table(comment="Latest ECCC hourly forecast per city (most recent snapshot)", table_properties={"quality": "silver", **PUBLIC})
def silver_forecast_hourly():
    f = dlt.read("bronze_forecast_hourly")
    latest = f.agg(F.max("snapshot_ts").alias("snapshot_ts"))
    cond = F.lower(F.coalesce(F.col("condition"), F.lit("")))
    return (f.join(latest, "snapshot_ts")
            .select("city_id", "city_name", "region", "snapshot_ts", F.to_timestamp("forecast_ts").alias("forecast_ts"), "condition",
                    F.col("pop_pct").cast("double").alias("pop_pct"), F.col("temp_c").cast("double").alias("temp_c"),
                    F.col("wind_kmh").cast("double").alias("wind_kmh"), F.col("gust_kmh").cast("double").alias("gust_kmh"))
            .withColumn("is_freezing_rain", cond.rlike("freezing rain"))
            .withColumn("is_freezing_drizzle", cond.rlike("freezing drizzle"))
            .withColumn("is_ice_pellets", cond.rlike("ice pellets"))
            .dropDuplicates(["city_id", "forecast_ts"]))


@dlt.table(comment="Latest ECCC multi-day text forecast per city with regex-extracted hazard cues (GenAI extraction lives in gold_ai_forecast_hazards)", table_properties={"quality": "silver", **PUBLIC})
def silver_forecast_text():
    f = dlt.read("bronze_forecast_text")
    latest = f.agg(F.max("snapshot_ts").alias("snapshot_ts"))
    t = F.lower(F.coalesce(F.col("text_summary"), F.lit("")))
    return (f.join(latest, "snapshot_ts").select("city_id", "city_name", "region", "snapshot_ts", "issued_ts", "period_index", "period_name", "text_summary")
            .dropDuplicates(["city_id", "period_index"])
            .withColumn("mentions_freezing_rain", t.rlike("freezing rain|freezing drizzle|ice accretion"))
            .withColumn("mentions_ice_pellets", t.rlike("ice pellets"))
            .withColumn("gust_kmh_text", F.regexp_extract(t, r"gusting to (\d+)", 1).cast("double")))


@dlt.table(comment="Active ECCC alerts (latest snapshot) exploded to H3 res-6 cells", table_properties={"quality": "silver", **PUBLIC})
def silver_alerts_active():
    a = dlt.read("bronze_weather_alerts")
    latest = a.agg(F.max("snapshot_ts").alias("snapshot_ts"))
    a = (a.join(latest, "snapshot_ts")
         .where(F.to_timestamp("expiration_datetime") > F.current_timestamp())
         .where(F.col("status_en") != "ended")
         .select(F.col("feature_id"), "alert_code", "alert_type", "alert_name_en", "province", "feature_name_en",
                 F.to_timestamp("publication_datetime").alias("published_ts"), F.to_timestamp("expiration_datetime").alias("expires_ts"),
                 F.to_timestamp("event_end_datetime").alias("event_end_ts"), "alert_text_en", "geometry_geojson", "snapshot_ts"))
    return (a.withColumn("h3_r6", F.explode(F.expr("h3_polyfillash3(geometry_geojson, 6)")))
            .withColumn("hazard", F.when(F.lower("alert_name_en").rlike("freezing|ice"), "ICE")
                                   .when(F.lower("alert_name_en").rlike("wind|squall|thunderstorm|tornado|hurricane|storm"), "WIND")
                                   .when(F.lower("alert_name_en").rlike("rain|flood"), "FLOOD")
                                   .when(F.lower("alert_name_en").rlike("smoke|fire|heat"), "FIRE")
                                   .otherwise("OTHER")))

@dlt.table(comment="SYNTHETIC OMS outages: latest simulation snapshot only (re-simulation replaces history)", table_properties={"quality": "silver", **SYNTH})
@dlt.expect_or_drop("valid_outage", "outage_id IS NOT NULL AND asset_id IS NOT NULL")
def silver_oms_outages():
    return latest_snapshot(dlt.read("bronze_oms_outages")).drop("_rescued_data").dropDuplicates(["outage_id"])

# ───────────────────────────── GOLD ─────────────────────────────

@dlt.table(comment="Asset × day hazard exposure 2013→today (REAL hazards × SYNTHETIC assets). Training base for the outage-risk model.",
           table_properties={"quality": "gold", "source_type": "public+synthetic", "contains_pii": "false"},
           cluster_by=["obs_date"])
def gold_asset_hazard_daily():
    a = dlt.read("silver_assets").select("asset_id", "asset_type", "wx_site", "hydro_station", "h3_r6", "veg_density",
                                          "condition_score", "asset_age_years", "overhead_pct", "in_floodplain", "river_exposed",
                                          "customers_served", "length_km", "structure_type", "province")
    wx = dlt.read("silver_wx_site_day").where(F.col("obs_date") >= F.lit(HISTORY_START)).withColumnRenamed("site_name", "wx_site") \
        .select("wx_site", "obs_date", "zr_hours", "ip_hours", "ice_load_index", "max_gust_kmh", "precip_mm", "min_temp_c")
    base = a.join(wx, "wx_site")
    # fire: hotspots within ~10 km (H3 res-6 k-ring 2) and ~25 km (k-ring 5) of the asset on that day
    ring = (a.select("asset_id", F.explode(F.expr("h3_kring(h3_r6, 5)")).alias("h3_r6_n"), "h3_r6")
            .withColumn("ring_dist", F.expr("h3_distance(h3_r6, h3_r6_n)")))
    fire = (ring.join(dlt.read("silver_fire_hotspots").withColumnRenamed("h3_r6", "h3_r6_n"), "h3_r6_n")
            .groupBy("asset_id", "obs_date")
            .agg(F.sum(F.when(F.col("ring_dist") <= 2, 1).otherwise(0)).alias("fire_hotspots_10km"),
                 F.count("*").alias("fire_hotspots_25km"), F.max("frp").alias("fire_max_frp")))
    hyd = dlt.read("silver_hydro_day").select(F.col("station").alias("hydro_station"), "obs_date", F.col("value_pctile").alias("river_pctile"))
    return (base.join(fire, ["asset_id", "obs_date"], "left").join(hyd, ["hydro_station", "obs_date"], "left")
            .fillna({"fire_hotspots_10km": 0, "fire_hotspots_25km": 0, "fire_max_frp": 0.0, "river_pctile": 0.5})
            .withColumn("month", F.month("obs_date")))


@dlt.table(comment="Asset × NOW forecast hazard features (next 24–72 h) from ECCC forecasts, alerts, CWFIS hotspots, river gauges. Same feature names as training.",
           table_properties={"quality": "gold", "source_type": "public+synthetic", "contains_pii": "false"})
def gold_asset_forecast_features():
    a = dlt.read("silver_assets")
    fh = (dlt.read("silver_forecast_hourly").groupBy("city_id")
          .agg(F.sum(F.col("is_freezing_rain").cast("int")).alias("fcst_zr_hours_24h"),
               F.sum(F.col("is_ice_pellets").cast("int")).alias("fcst_ip_hours_24h"),
               F.sum(F.col("is_freezing_drizzle").cast("int")).alias("fcst_fzdz_hours_24h"),
               F.max(F.coalesce("gust_kmh", F.col("wind_kmh") * 1.45)).alias("fcst_gust_kmh_24h"),
               F.min("temp_c").alias("fcst_min_temp_c"),
               F.sum(F.when(F.col("pop_pct") >= 60, 1).otherwise(0)).alias("fcst_wet_hours_24h"),
               F.max("snapshot_ts").alias("forecast_snapshot")))
    ft = (dlt.read("silver_forecast_text").where("period_index BETWEEN 0 AND 5").groupBy("city_id")
          .agg(F.sum(F.col("mentions_freezing_rain").cast("int")).alias("fcst_zr_periods_72h"),
               F.sum(F.col("mentions_ice_pellets").cast("int")).alias("fcst_ip_periods_72h"),
               F.max("gust_kmh_text").alias("fcst_gust_kmh_text"),
               F.concat_ws(" | ", F.collect_list(F.concat_ws(": ", "period_name", "text_summary"))).alias("forecast_text_72h")))
    al = (dlt.read("silver_alerts_active").groupBy("h3_r6")
          .agg(F.collect_set("alert_name_en").alias("active_alerts"),
               F.max(F.when(F.col("hazard") == "ICE", 1).otherwise(0)).alias("alert_ice"),
               F.max(F.when(F.col("hazard") == "WIND", 1).otherwise(0)).alias("alert_wind"),
               F.max(F.when(F.col("hazard") == "FLOOD", 1).otherwise(0)).alias("alert_flood"),
               F.max(F.when(F.col("hazard") == "FIRE", 1).otherwise(0)).alias("alert_fire")))
    ring = (a.select("asset_id", "h3_r6", F.explode(F.expr("h3_kring(h3_r6, 5)")).alias("h3_r6_n"))
            .withColumn("ring_dist", F.expr("h3_distance(h3_r6, h3_r6_n)")))
    recent_fire = dlt.read("silver_fire_hotspots").where(F.col("obs_date") >= F.date_sub(F.current_date(), 3)).withColumnRenamed("h3_r6", "h3_r6_n")
    fire = (ring.join(recent_fire, "h3_r6_n").groupBy("asset_id")
            .agg(F.sum(F.when(F.col("ring_dist") <= 2, 1).otherwise(0)).alias("fire_hotspots_10km"),
                 F.count("*").alias("fire_hotspots_25km"), F.max("frp").alias("fire_max_frp")))
    hyd = (dlt.read("silver_hydro_day").withColumn("_rn", F.row_number().over(W.partitionBy("station").orderBy(F.col("obs_date").desc())))
           .where("_rn = 1").select(F.col("station").alias("hydro_station"), F.col("value_pctile").alias("river_pctile"),
                                     F.col("obs_date").alias("river_obs_date")))
    out = (a.join(fh, "city_id", "left").join(ft, "city_id", "left").join(al, "h3_r6", "left")
           .join(fire, "asset_id", "left").join(hyd, "hydro_station", "left")
           .fillna({"fcst_zr_hours_24h": 0, "fcst_ip_hours_24h": 0, "fcst_zr_periods_72h": 0, "fcst_ip_periods_72h": 0,
                    "alert_ice": 0, "alert_wind": 0, "alert_flood": 0, "alert_fire": 0,
                    "fire_hotspots_10km": 0, "fire_hotspots_25km": 0, "fire_max_frp": 0.0, "river_pctile": 0.5, "fcst_wet_hours_24h": 0, "fcst_fzdz_hours_24h": 0}))
    # map forecast signals onto the training feature space (zr_hours, ip_hours, max_gust_kmh, precip_mm)
    return (out
            .withColumn("zr_hours", F.col("fcst_zr_hours_24h") + 4 * F.col("fcst_zr_periods_72h") + 6 * F.col("alert_ice"))
            .withColumn("ip_hours", F.col("fcst_ip_hours_24h") + 3 * F.col("fcst_ip_periods_72h"))
            .withColumn("ice_load_index", F.col("zr_hours") + 0.3 * F.col("fcst_fzdz_hours_24h") + 0.5 * F.col("ip_hours"))
            .withColumn("max_gust_kmh", F.greatest(F.coalesce("fcst_gust_kmh_24h", F.lit(0)), F.coalesce("fcst_gust_kmh_text", F.lit(0)),
                                                   F.when(F.col("alert_wind") == 1, F.lit(80)).otherwise(F.lit(0))))
            .withColumn("precip_mm", F.col("fcst_wet_hours_24h") * 1.5 + F.when(F.col("alert_flood") == 1, 35).otherwise(0))
            .withColumn("min_temp_c", F.col("fcst_min_temp_c"))
            .withColumn("month", F.month(F.current_date()))
            .withColumn("scored_for_date", F.current_date()))


@dlt.table(comment="Asset × day training set: hazard features + SYNTHETIC OMS outage label",
           table_properties={"quality": "gold", "source_type": "public+synthetic", "contains_pii": "false"})
def gold_outage_training():
    h = dlt.read("gold_asset_hazard_daily")
    o = (dlt.read("silver_oms_outages").select("asset_id", F.to_date("event_date").alias("obs_date"), "cause",
                                               "customers_interrupted", "duration_hours", "customer_hours")
         .groupBy("asset_id", "obs_date").agg(F.count("*").alias("n_outages"), F.first("cause").alias("cause"),
                                              F.sum("customer_hours").alias("customer_hours")))
    return (h.join(o, ["asset_id", "obs_date"], "left")
            .withColumn("label_outage", (F.coalesce("n_outages", F.lit(0)) > 0).cast("int"))
            .fillna({"customer_hours": 0.0}))


@dlt.table(comment="Daily territory event summary from SYNTHETIC OMS (concurrency vs. restoration duration)",
           table_properties={"quality": "gold", **SYNTH})
def gold_event_day_summary():
    o = dlt.read("silver_oms_outages").withColumn("obs_date", F.to_date("event_date"))
    return (o.groupBy("obs_date").agg(F.count("*").alias("outages"), F.sum("customers_interrupted").alias("customers_interrupted"),
                                      F.sum("customer_hours").alias("customer_hours"), F.avg("duration_hours").alias("avg_duration_hours"),
                                      F.max("duration_hours").alias("max_duration_hours"), F.sum("crew_hours").alias("crew_hours"),
                                      F.sum("restoration_cost_cad").alias("restoration_cost_cad"),
                                      F.collect_set("cause").alias("causes")))


@dlt.table(comment="Asset registry for analytics / Genie (SYNTHETIC)", table_properties={"quality": "gold", **SYNTH})
def gold_assets():
    return dlt.read("silver_assets").drop("h3_r6")


@dlt.table(comment="Depots and crews (SYNTHETIC)", table_properties={"quality": "gold", **SYNTH})
def gold_crews():
    return latest_snapshot(dlt.read("bronze_crews")).drop("_rescued_data", "_source_file", "_ingested_at").dropDuplicates(["crew_id"]).join(
        latest_snapshot(dlt.read("bronze_depots")).select("depot_id", "town", "region"), "depot_id", "left")
