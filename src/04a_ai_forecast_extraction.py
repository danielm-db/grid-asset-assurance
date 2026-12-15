# Databricks notebook source
# MAGIC %md
# MAGIC # 04a · GenAI: extract structured hazard amounts from ECCC text forecasts and warnings
# MAGIC ECCC puts the numbers that matter for grid damage, such as *"ice accretion of 10 to 15 mm"*, *"gusts up to 90 km/h"* and
# MAGIC *"rainfall amounts of 30 to 50 mm"*, in **free text**. `ai_query` on a Foundation Model API endpoint turns that text into typed
# MAGIC features. The scoring step (03) then blends them into the forecast feature vector.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("llm_endpoint", "databricks-claude-sonnet-5-5")
CATALOG, SCHEMA, LLM = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema"), dbutils.widgets.get("llm_endpoint")
FQ = f"{CATALOG}.{SCHEMA}"
import json

# COMMAND ----------

PROMPT = """You extract weather hazard quantities for an electric utility from Environment and Climate Change Canada (ECCC) forecast and warning text.
Return ONLY a JSON object with these keys (use null when the text gives no value; use the UPPER end of any range):
{"freezing_rain_expected": true|false, "ice_accretion_mm": number|null, "freezing_rain_hours": number|null,
 "gust_kmh": number|null, "rain_mm": number|null, "snow_cm": number|null, "timing": "short phrase", "evidence": "≤20 word quote"}
TEXT:
"""

spark.sql(f"""
CREATE OR REPLACE TEMP VIEW city_text AS
WITH fc AS (
  SELECT city_id, first(city_name) city_name, first(region) region,
         concat_ws(' | ', collect_list(concat(period_name, ': ', text_summary))) AS fcst_text
  FROM {FQ}.silver_forecast_text WHERE period_index BETWEEN 0 AND 5 GROUP BY city_id),
city_cells AS (
  SELECT DISTINCT city_id, h3_longlatash3(lon, lat, 6) h3_r6 FROM {FQ}.bronze_forecast_hourly),
al AS (
  SELECT c.city_id, concat_ws(' || ', collect_set(concat(upper(a.alert_name_en), ': ', substr(a.alert_text_en, 1, 900)))) AS alert_text
  FROM city_cells c JOIN {FQ}.silver_alerts_active a ON a.h3_r6 = c.h3_r6 GROUP BY c.city_id)
SELECT fc.*, al.alert_text,
       concat('FORECAST: ', fcst_text, CASE WHEN alert_text IS NOT NULL THEN concat('\\nACTIVE WARNINGS: ', alert_text) ELSE '' END) AS full_text
FROM fc LEFT JOIN al USING (city_id)
""")
n = spark.table("city_text").count()
print("cities to process:", n)

# COMMAND ----------

schema = ("STRUCT<freezing_rain_expected:BOOLEAN, ice_accretion_mm:DOUBLE, freezing_rain_hours:DOUBLE, gust_kmh:DOUBLE, "
          "rain_mm:DOUBLE, snow_cm:DOUBLE, timing:STRING, evidence:STRING>")
res = spark.sql(f"""
SELECT city_id, city_name, region, full_text, alert_text IS NOT NULL AS has_alert, raw_response,
       from_json(regexp_extract(raw_response, '(\\\\{{[\\\\s\\\\S]*\\\\}})', 1), '{schema}') AS j
FROM (SELECT *, ai_query('{LLM}', concat(:prompt, full_text),
                         modelParameters => named_struct('max_tokens', 1500)) AS raw_response
      FROM city_text)
""", args={"prompt": PROMPT})
out = res.select("city_id", "city_name", "region", "has_alert", "full_text", "raw_response",
                 "j.freezing_rain_expected", "j.ice_accretion_mm", "j.freezing_rain_hours", "j.gust_kmh", "j.rain_mm",
                 "j.snow_cm", "j.timing", "j.evidence")
out = (out.withColumnRenamed("ice_accretion_mm", "ai_ice_accretion_mm").withColumnRenamed("gust_kmh", "ai_gust_kmh")
          .withColumnRenamed("rain_mm", "ai_rain_mm").withColumnRenamed("freezing_rain_hours", "ai_freezing_rain_hours")
          .withColumnRenamed("snow_cm", "ai_snow_cm").withColumnRenamed("freezing_rain_expected", "ai_freezing_rain_expected"))
from pyspark.sql import functions as F
out = out.withColumn("llm_endpoint", F.lit(LLM)).withColumn("extracted_at", F.current_timestamp())
out.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_ai_forecast_hazards")

# COMMAND ----------

t = spark.table(f"{FQ}.gold_ai_forecast_hazards")
stats = t.agg(F.count("*").alias("cities"), F.sum(F.col("ai_freezing_rain_expected").cast("int")).alias("zr_expected"),
              F.max("ai_ice_accretion_mm").alias("max_ice_mm"), F.max("ai_gust_kmh").alias("max_gust"),
              F.max("ai_rain_mm").alias("max_rain_mm"), F.sum(F.col("ai_ice_accretion_mm").isNull().cast("int")).alias("no_ice_value"),
              F.sum(F.col("has_alert").cast("int")).alias("cities_with_alerts")).first().asDict()
examples = [r.asDict() for r in t.where("has_alert OR ai_gust_kmh IS NOT NULL OR ai_rain_mm IS NOT NULL")
            .orderBy(F.desc_nulls_last("ai_rain_mm")).limit(6)
            .select("city_name", "region", "ai_freezing_rain_expected", "ai_ice_accretion_mm", "ai_gust_kmh", "ai_rain_mm",
                    "timing", "evidence").collect()]
print(json.dumps(stats, default=str, indent=1)); print(json.dumps(examples, default=str, indent=1, ensure_ascii=False))
dbutils.notebook.exit(json.dumps({"stats": stats, "examples": examples}, default=str, ensure_ascii=False))
