"""Measured platform cost of this build from system.billing.usage -> evidence/08_cost/run_cost.txt"""
import os
from dbcli import sql

Q = """select usage_date, billing_origin_product, coalesce(usage_metadata.job_name, usage_metadata.app_name, 'lakeflow pipeline') as resource,
 round(sum(usage_quantity),2) as dbu
from system.billing.usage
where usage_date >= date_sub(current_date(), 7)
 and (usage_metadata.job_id in (select job_id from system.lakeflow.jobs where name like 'grid-assurance%')
  or usage_metadata.dlt_pipeline_id in (select pipeline_id from system.lakeflow.pipelines where name like 'grid-assurance%')
  or usage_metadata.app_name = 'lgc-grid-assurance')
group by all order by 1, 2"""
cols, rows = sql(Q)
out = os.path.join(os.path.dirname(__file__), "..", "evidence", "08_cost", "run_cost.txt")
with open(out, "w") as f:
    f.write("# Measured DBUs for this build (system.billing.usage), last 7 days\n")
    f.write("# MODEL_SERVING under the refresh job = ai_query forecast extraction + briefs (4 runs/day)\n")
    f.write("# Not included: Lakebase instance grid-assurance-lb (CU_1, always on; not attributable by instance in billing metadata)\n\n")
    f.write(" | ".join(cols) + "\n")
    for r in rows:
        f.write(" | ".join(str(x) for x in r) + "\n")
print(open(out).read())
