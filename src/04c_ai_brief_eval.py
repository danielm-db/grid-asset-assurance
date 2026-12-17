# Databricks notebook source
# MAGIC %md
# MAGIC # 04c · GenAI evaluation: groundedness check of the shift briefings
# MAGIC Briefs are generated from a stored `facts_json` (04b). This step checks every brief against its own facts, so they are measured rather than trusted.
# MAGIC 1. **LLM judge** (`ai_query`, structured JSON): every claim in the brief is labelled *supported*, *derived* (correct arithmetic or a recommendation that follows from the facts) or *unsupported*, with a 1–5 groundedness score.
# MAGIC 2. **Deterministic number check:** every number in the brief is looked up in `facts_json`. This catches invented figures without relying on a second LLM.
# MAGIC
# MAGIC Results go to `gold_ai_brief_eval`. Briefs below the bar are flagged (`needs_review`), and the job fails if more than 20% are flagged.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("llm_endpoint", "databricks-claude-sonnet-5-5")
CATALOG, SCHEMA, LLM = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema"), dbutils.widgets.get("llm_endpoint")
FQ = f"{CATALOG}.{SCHEMA}"
import json, re
from pyspark.sql import functions as F, types as T

JUDGE = """You are auditing an AI-written operations briefing for an electric utility. Compare the BRIEF with the FACTS it was written from.
List every factual claim in the brief (numbers, assets, depots, times, hazards, crew counts). Label each one:
- "supported": stated in the facts;
- "derived": follows correctly from the facts (arithmetic, time differences, or a recommendation such as patrol, stage or clear that is consistent with the facts and names no new numbers or times);
- "unsupported": not in the facts, contradicts them, or is invented.
Return ONLY JSON: {"claims":[{"claim":"short text","label":"supported|derived|unsupported","why":"<=15 words"}],
"groundedness_1_to_5": integer (5 = every claim supported or correctly derived), "summary": "<=25 words"}
"""
schema = "STRUCT<claims: ARRAY<STRUCT<claim: STRING, label: STRING, why: STRING>>, groundedness_1_to_5: INT, summary: STRING>"

judged = spark.sql(f"""
SELECT brief_id, scenario, scenario_label, region, facts_json, brief_md,
       ai_query('{LLM}', concat(:p, '\\nFACTS:\\n', facts_json, '\\nBRIEF:\\n', brief_md),
                modelParameters => named_struct('max_tokens', 3000)) AS judge_raw
FROM {FQ}.gold_ai_briefs WHERE brief_md IS NOT NULL""", args={"p": JUDGE})
judged = judged.withColumn("judge", F.from_json(F.regexp_extract("judge_raw", r"(?s)(\{.*\})", 1), schema))

# Deterministic check: numbers in the brief that never appear in the facts (thousands separators normalised; list numbers and 1-digit values ignored).
@F.udf(T.StructType([T.StructField("numbers_checked", T.IntegerType()), T.StructField("numbers_not_in_facts", T.ArrayType(T.StringType()))]))
def number_check(brief, facts):
    text = re.sub(r"(?m)^\s*\d+\.\s", " ", brief or "")              # drop "1. " list markers
    nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text)}
    nums = {n.rstrip(".") for n in nums if len(n.rstrip(".")) >= 2}
    f = (facts or "").replace(",", "")
    missing = sorted(n for n in nums if n not in f and n.lstrip("0") not in f)
    return (len(nums), missing)

ev = (judged.withColumn("nc", number_check("brief_md", "facts_json"))
      .select("brief_id", "scenario", "scenario_label", "region",
              F.col("judge.groundedness_1_to_5").alias("groundedness_1_to_5"), F.col("judge.summary").alias("judge_summary"),
              F.size(F.filter("judge.claims", lambda c: c.label == "supported")).alias("claims_supported"),
              F.size(F.filter("judge.claims", lambda c: c.label == "derived")).alias("claims_derived"),
              F.size(F.filter("judge.claims", lambda c: c.label == "unsupported")).alias("claims_unsupported"),
              F.filter("judge.claims", lambda c: c.label == "unsupported").alias("unsupported_claims"),
              F.col("nc.numbers_checked").alias("numbers_checked"), F.col("nc.numbers_not_in_facts").alias("numbers_not_in_facts"),
              F.lit(LLM).alias("judge_endpoint"), F.current_timestamp().alias("evaluated_at"))
      .withColumn("needs_review", (F.coalesce("groundedness_1_to_5", F.lit(0)) < 4) | (F.col("claims_unsupported") > 0)))
ev.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.gold_ai_brief_eval")
spark.sql(f"COMMENT ON TABLE {FQ}.gold_ai_brief_eval IS 'Groundedness evaluation of each AI shift briefing against its stored facts_json: LLM-judge claim labels plus a deterministic number check. needs_review = score < 4 or any unsupported claim.'")

s = spark.sql(f"""SELECT count(*) briefs, round(avg(groundedness_1_to_5),2) avg_groundedness, count_if(needs_review) needs_review,
  sum(claims_supported) supported, sum(claims_derived) derived, sum(claims_unsupported) unsupported,
  sum(numbers_checked) numbers_checked, sum(size(numbers_not_in_facts)) numbers_not_in_facts,
  count_if(groundedness_1_to_5 IS NULL) judge_parse_failures FROM {FQ}.gold_ai_brief_eval""").first().asDict()
flagged = [r.asDict() for r in spark.table(f"{FQ}.gold_ai_brief_eval").where("needs_review")
           .select("scenario_label", "region", "groundedness_1_to_5", "unsupported_claims", "numbers_not_in_facts").limit(10).collect()]
print(json.dumps(s, indent=2, default=str)); [print(f) for f in flagged]
assert s["needs_review"] <= 0.2 * max(1, s["briefs"]), f"{s['needs_review']} of {s['briefs']} briefs flagged as not grounded"
dbutils.notebook.exit(json.dumps({"summary": s, "flagged": flagged}, default=str, ensure_ascii=False))
