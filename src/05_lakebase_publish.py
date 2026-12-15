# Databricks notebook source
# MAGIC %md
# MAGIC # 05 · Lakebase: operational serving
# MAGIC * **Synced tables** (Unity Catalog Delta → Lakebase Postgres, triggered sync): asset risk scores, regional summary, AI briefs, crews.
# MAGIC   The app reads these with low-latency Postgres queries.
# MAGIC * **Native OLTP tables** (`ops` schema): `work_orders`, `work_order_events` (append-only audit trail). The app writes these when
# MAGIC   a planner accepts a recommendation, assigns a crew or closes a pre-event patrol. The timestamps are what a pilot uses
# MAGIC   to measure lever L1 (alert → crew assigned) and L2 (critical assets patrolled before the event).

# COMMAND ----------

# MAGIC %pip install "psycopg[binary]>=3.1" --quiet
# MAGIC %restart_python

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("instance", "grid-assurance-lb")
dbutils.widgets.text("database", "grid_ops")
dbutils.widgets.text("app_principal", "")
CATALOG, SCHEMA = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
INSTANCE, DB = dbutils.widgets.get("instance"), dbutils.widgets.get("database")
FQ = f"{CATALOG}.{SCHEMA}"

import json, time, uuid
import psycopg
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.database import (SyncedDatabaseTable, SyncedTableSpec, SyncedTableSchedulingPolicy)

w = WorkspaceClient()
inst = w.database.get_database_instance(INSTANCE)
print(inst.name, inst.state, inst.read_write_dns)
EVID = {"instance": inst.name, "state": str(inst.state), "pg_version": inst.pg_version}

# COMMAND ----------

def pg_conn():
    cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[INSTANCE])
    user = w.current_user.me().user_name
    return psycopg.connect(host=inst.read_write_dns, dbname=DB, user=user, password=cred.token, sslmode="require", autocommit=True)


SYNCED = {  # uc_target_name: (source_table, primary_key)
    "lb_asset_risk": ("gold_asset_risk_scored", ["scenario", "asset_id"]),
    "lb_region_risk": ("gold_region_risk_summary", ["scenario", "region"]),
    "lb_ai_briefs": ("gold_ai_briefs", ["brief_id"]),
    "lb_crews": ("gold_crews", ["crew_id"]),
    "lb_hazard_timeline": ("gold_hazard_timeline", ["scenario", "place_id", "ts"]),
}
for tgt, (src, pk) in SYNCED.items():
    name = f"{FQ}.{tgt}"
    if src != "gold_crews":  # notebook-written tables: make sure CDF is on for triggered sync
        spark.sql(f"ALTER TABLE {FQ}.{src} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
    try:
        st = w.database.get_synced_database_table(name)
        src_cols = set(spark.table(f"{FQ}.{src}").columns)
        dst_cols = {c.name for c in spark.table(name).schema} if spark.catalog.tableExists(name) else set()
        if dst_cols and not src_cols.issubset(dst_cols):   # source schema evolved → recreate the synced table
            print("schema changed, recreating", name, sorted(src_cols - dst_cols))
            w.database.delete_synced_database_table(name)
            time.sleep(30)
            try:
                with pg_conn() as c0, c0.cursor() as cur0:
                    cur0.execute(f'DROP TABLE IF EXISTS "{SCHEMA}"."{tgt}" CASCADE')
            except Exception as e:
                print("drop pg table:", str(e)[:120])
            raise ValueError("does not exist")
        pid = st.data_synchronization_status.pipeline_id
        w.pipelines.start_update(pid, full_refresh=(src != "gold_crews"))
        print("triggered sync", name, pid)
    except Exception as e:
        if "does not exist" not in str(e).lower() and "not found" not in str(e).lower():
            raise
        policy = SyncedTableSchedulingPolicy.SNAPSHOT if src == "gold_crews" else SyncedTableSchedulingPolicy.TRIGGERED
        st = w.database.create_synced_database_table(SyncedDatabaseTable(
            name=name, database_instance_name=INSTANCE, logical_database_name=DB,
            spec=SyncedTableSpec(source_table_full_name=f"{FQ}.{src}", primary_key_columns=pk,
                                 scheduling_policy=policy, create_database_objects_if_missing=True)))
        print("created synced table", name)

# COMMAND ----------


for i in range(30):  # database is created by the first synced table
    try:
        conn = pg_conn(); break
    except Exception as e:
        print("waiting for database", DB, str(e)[:120]); time.sleep(20)

DDL = """
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.work_orders (
  work_order_id   TEXT PRIMARY KEY,
  scenario        TEXT NOT NULL,
  asset_id        TEXT NOT NULL,
  region          TEXT,
  action_type     TEXT NOT NULL CHECK (action_type IN ('PRE_STAGE_CREW','PATROL','VEGETATION_CLEAR','INSPECT','MUTUAL_AID_REQUEST','PROTECT_ASSET')),
  hazard          TEXT,
  risk_tier       TEXT,
  risk_probability DOUBLE PRECISION,
  customers_served INTEGER,
  status          TEXT NOT NULL DEFAULT 'PROPOSED' CHECK (status IN ('PROPOSED','APPROVED','ASSIGNED','IN_PROGRESS','COMPLETED','CANCELLED')),
  crew_id         TEXT,
  depot_id        TEXT,
  created_by      TEXT NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  assigned_at     TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  notes           TEXT
);
CREATE INDEX IF NOT EXISTS wo_scenario_status ON ops.work_orders (scenario, status);
ALTER TABLE ops.work_orders ADD COLUMN IF NOT EXISTS source TEXT DEFAULT 'manual';
ALTER TABLE ops.work_orders ADD COLUMN IF NOT EXISTS proposal_id TEXT;
CREATE TABLE IF NOT EXISTS ops.ai_proposals (
  proposal_id   TEXT PRIMARY KEY,
  scenario      TEXT NOT NULL,
  kind          TEXT NOT NULL CHECK (kind IN ('CREATE_WORK_ORDERS','ASSIGN_CREWS')),
  requested_by  TEXT NOT NULL,
  prompt        TEXT,
  payload       JSONB NOT NULL,
  impact        JSONB,
  status        TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','CONFIRMED','DISCARDED','EXPIRED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at    TIMESTAMPTZ,
  decided_by    TEXT,
  result        JSONB
);
CREATE UNIQUE INDEX IF NOT EXISTS wo_one_open_order_per_crew ON ops.work_orders (scenario, crew_id)
  WHERE crew_id IS NOT NULL AND status IN ('ASSIGNED','IN_PROGRESS');
CREATE OR REPLACE FUNCTION ops.reset_training(p_scenario TEXT) RETURNS INTEGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ops, pg_temp AS $$
DECLARE n INTEGER;
BEGIN
  IF p_scenario = 'LIVE' OR p_scenario NOT LIKE 'REPLAY_%' THEN
    RAISE EXCEPTION 'only training (replay) scenarios can be reset';
  END IF;
  DELETE FROM ops.work_order_events e USING ops.work_orders w WHERE e.work_order_id = w.work_order_id AND w.scenario = p_scenario;
  DELETE FROM ops.work_orders WHERE scenario = p_scenario;
  GET DIAGNOSTICS n = ROW_COUNT;
  UPDATE ops.ai_proposals SET status = 'EXPIRED', decided_at = now() WHERE scenario = p_scenario AND status = 'PENDING';
  RETURN n;
END $$;
CREATE TABLE IF NOT EXISTS ops.work_order_events (
  event_id      BIGSERIAL PRIMARY KEY,
  work_order_id TEXT REFERENCES ops.work_orders(work_order_id),
  event_type    TEXT NOT NULL,
  actor         TEXT NOT NULL,
  event_ts      TIMESTAMPTZ NOT NULL DEFAULT now(),
  details       JSONB
);
"""
with conn.cursor() as cur:
    cur.execute(DDL)
print("ops schema ready")

# COMMAND ----------

# MAGIC %md ### Work orders now come from planners via the in-app assistant (human-confirmed proposals).
# MAGIC Remove legacy auto-seeded "PROPOSED" orders that nobody acted on, so readiness reflects real decisions.

# COMMAND ----------

with conn.cursor() as cur:
    cur.execute("""DELETE FROM ops.work_order_events e USING ops.work_orders w
                   WHERE e.work_order_id = w.work_order_id AND w.created_by = 'risk-engine' AND w.status = 'PROPOSED'""")
    cur.execute("DELETE FROM ops.work_orders WHERE created_by = 'risk-engine' AND status = 'PROPOSED'")
    print("removed untouched auto-seeded proposals:", cur.rowcount)

# least-privilege Postgres grants for the app's service principal (role created by the app's database resource)
APP_SP = dbutils.widgets.get("app_principal")
if APP_SP:
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_SP,))
        if cur.fetchone():
            for sql in [f'GRANT USAGE ON SCHEMA "{SCHEMA}" TO "{APP_SP}"',
                        f'GRANT SELECT ON ALL TABLES IN SCHEMA "{SCHEMA}" TO "{APP_SP}"',
                        f'ALTER DEFAULT PRIVILEGES IN SCHEMA "{SCHEMA}" GRANT SELECT ON TABLES TO "{APP_SP}"',
                        f'GRANT USAGE ON SCHEMA ops TO "{APP_SP}"',
                        f'GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ops TO "{APP_SP}"',
                        f'GRANT USAGE ON ALL SEQUENCES IN SCHEMA ops TO "{APP_SP}"',
                        f'GRANT SELECT, INSERT, UPDATE ON ops.ai_proposals TO "{APP_SP}"',
                        f'REVOKE ALL ON FUNCTION ops.reset_training(TEXT) FROM PUBLIC',
                        f'GRANT EXECUTE ON FUNCTION ops.reset_training(TEXT) TO "{APP_SP}"']:
                cur.execute(sql)
            EVID["postgres_app_grants"] = f"granted read on {SCHEMA}.*, read/write on ops.* to app principal"
        else:
            EVID["postgres_app_grants"] = "app role not found yet (start the app once, then re-run)"

# COMMAND ----------

for i in range(40):  # wait for first sync to land in Postgres
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema=%s AND table_name LIKE 'lb_%%'", (SCHEMA,))
        n = cur.fetchone()[0]
    if n >= len(SYNCED):
        break
    time.sleep(15)

checks = {}
with conn.cursor() as cur:
    for tgt in SYNCED:
        try:
            cur.execute(f'SELECT count(*) FROM "{SCHEMA}"."{tgt}"'); checks[tgt] = cur.fetchone()[0]
        except Exception as e:
            checks[tgt] = f"not yet available: {str(e)[:80]}"
    cur.execute("""SELECT e.event_ts::text, e.work_order_id, e.event_type, e.actor, e.details::text, w.status, w.crew_id, w.assigned_at::text
                   FROM ops.work_order_events e JOIN ops.work_orders w USING (work_order_id)
                   WHERE e.actor <> 'risk-engine' ORDER BY e.event_ts DESC LIMIT 20""")
    checks["app_user_events_latest"] = [list(r) for r in cur.fetchall()]
    cur.execute("SELECT status, action_type, count(*) FROM ops.work_orders GROUP BY 1,2 ORDER BY 1,2")
    checks["work_orders_by_status_action"] = [list(r) for r in cur.fetchall()]
    try:
        cur.execute(f'''SELECT scenario, risk_tier, count(*) FROM "{SCHEMA}"."lb_asset_risk" GROUP BY 1,2 ORDER BY 1,2''')
        checks["lb_asset_risk_by_scenario_tier"] = [list(r) for r in cur.fetchall()]
    except Exception as e:
        conn.rollback() if not conn.autocommit else None
EVID["postgres_checks"] = checks
print(json.dumps(EVID, indent=1, default=str))
dbutils.notebook.exit(json.dumps(EVID, default=str))
