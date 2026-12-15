"""LGC Storm Readiness: backend (FastAPI) for the Databricks App.

Personas and jobs:
  * Storm desk coordinator: see what is coming, where and when; prioritise assets; create and assign work.
  * Depot supervisor: see own depot's at-risk assets, crews, drive times and work orders.
  * Operations director: decide on outside (mutual-aid) crews before the deadline.

Data: Lakebase (Postgres) synced tables from Unity Catalog gold (risk scores, briefs, crews) plus native
ops.work_orders / ops.work_order_events (writes). Genie for natural-language questions. SQL warehouse for model checks.
"""
import json
import math
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
import psycopg
from databricks.sdk import WorkspaceClient
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

SCHEMA = os.getenv("UC_SCHEMA", "grid_assurance")
CATALOG = os.getenv("UC_CATALOG", "serverless_stable_bm48c2_catalog")
INSTANCE = os.getenv("LAKEBASE_INSTANCE", "grid-assurance-lb")
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID", "")
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
TZ = "America/Toronto"
MUTUAL_AID_LEAD_H = 48       # outside crews: engaged 2-3 days ahead, 2+ days on the road
OUTAGES_PER_CREW_DAY = 1.5   # planning rate for line crews needed in the first 24 h
STATUS_FLOW = ["PROPOSED", "APPROVED", "ASSIGNED", "IN_PROGRESS", "COMPLETED"]
ACTIONS = {"PRE_STAGE_CREW": "Position crew", "PATROL": "Patrol", "VEGETATION_CLEAR": "Clear vegetation",
           "INSPECT": "Inspect", "PROTECT_ASSET": "Protect asset", "MUTUAL_AID_REQUEST": "Outside crew request"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")

w = WorkspaceClient()
app = FastAPI(title="LGC Storm Readiness")
HERE = os.path.dirname(__file__)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")


# ───────────────────────────── Lakebase ─────────────────────────────
@lru_cache(maxsize=1)
def _pg_host():
    return os.getenv("PGHOST") or w.database.get_database_instance(INSTANCE).read_write_dns


def pg():
    cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[INSTANCE])
    user = os.getenv("PGUSER") or w.current_user.me().user_name
    return psycopg.connect(host=_pg_host(), dbname=os.getenv("PGDATABASE", "grid_ops"), user=user,
                           password=cred.token, port=int(os.getenv("PGPORT", "5432")), sslmode="require", autocommit=True)


def q(sql, params=None):
    with pg() as c, c.cursor() as cur:
        cur.execute(sql, params or ())
        cols = [d.name for d in cur.description] if cur.description else []
        return pd.DataFrame(cur.fetchall(), columns=cols)


def ex(sql, params=None):
    with pg() as c, c.cursor() as cur:
        cur.execute(sql, params or ())
        return cur.rowcount


def user_of(req: Request):
    return req.headers.get("X-Forwarded-Email") or req.headers.get("X-Forwarded-Preferred-Username") or "planner"


def iso(ts):
    if ts is None or (isinstance(ts, float) and math.isnan(ts)) or pd.isna(ts):
        return None
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(TZ).isoformat()


def num(x, nd=None):
    if x is None or pd.isna(x):
        return None
    return round(float(x), nd) if nd is not None else float(x)


def display_name(name, asset_type, asset_id):
    n = str(name or asset_id)
    if asset_type == "FEEDER":
        m = re.match(r"(.+) F(\d+)$", n)
        return f"{m.group(1)} feeder {int(m.group(2))}" if m else n
    if asset_type == "DISTRIBUTION_SUBSTATION":
        return n.replace(" DS", " substation")
    if asset_type == "TRANSMISSION_SUBSTATION":
        return n.replace("Poste", "Transmission station")
    return n.replace("Line seg", "Transmission line segment")


TIER = {"CRITICAL": "very_high", "HIGH": "high", "ELEVATED": "watch", "LOW": "low"}
HAZARD = {"ICE": "Freezing rain", "WIND": "Wind", "FIRE": "Wildfire", "FLOOD": "Flooding", "BACKGROUND": "None"}
TYPE = {"FEEDER": "Feeder", "DISTRIBUTION_SUBSTATION": "Distribution substation", "TRANSMISSION_SUBSTATION": "Transmission station",
        "TRANSMISSION_LINE_SEGMENT": "Transmission line"}


def risk_df(scenario):
    df = q(f'SELECT * FROM "{SCHEMA}".lb_asset_risk WHERE scenario = %s', (scenario,))
    if df.empty:
        raise HTTPException(404, "scenario not found")
    for c in ["hazard_onset_ts", "hazard_peak_ts", "hazard_end_ts", "as_of_ts", "mutual_aid_decision_by_ts", "scored_at"]:
        if c in df:
            df[c] = pd.to_datetime(df[c], utc=True)
    return df


def depot_names():
    d = q(f'SELECT depot_id, min(town) AS town FROM "{SCHEMA}".lb_crews GROUP BY 1')
    return dict(zip(d.depot_id, d.town))


# ───────────────────────────── API ─────────────────────────────
@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))


@app.get("/api/scenarios")
def scenarios():
    d = q(f'SELECT DISTINCT scenario, scenario_label FROM "{SCHEMA}".lb_region_risk ORDER BY scenario')
    out = []
    for _, r in d.iterrows():
        if r.scenario == "LIVE":
            out.insert(0, {"id": "LIVE", "label": "Live forecast", "kind": "live"})
        else:
            lbl = re.sub(r"^Replay: ", "", r.scenario_label)
            out.append({"id": r.scenario, "label": lbl, "kind": "past"})
    return out


@app.get("/api/overview")
def overview(scenario: str = "LIVE"):
    df = risk_df(scenario)
    names = depot_names()
    act = df[df.risk_tier.isin(["CRITICAL", "HIGH"])]
    feeders = act[act.asset_type == "FEEDER"]
    as_of = df.as_of_ts.dropna().min() if df.as_of_ts.notna().any() else pd.Timestamp.now(tz="UTC")
    onset = act.hazard_onset_ts.min() if act.hazard_onset_ts.notna().any() else pd.NaT
    end = act.hazard_end_ts.max() if act.hazard_end_ts.notna().any() else pd.NaT
    pk = act.dropna(subset=["hazard_peak_ts"])
    peak = pk.loc[pk.risk_probability.idxmax(), "hazard_peak_ts"] if not pk.empty else pd.NaT
    haz = act.dominant_hazard.map(HAZARD).value_counts()

    cr = q(f'SELECT depot_id, crew_type, count(*) AS n FROM "{SCHEMA}".lb_crews GROUP BY 1,2')
    piv = cr.pivot_table(index="depot_id", columns="crew_type", values="n", aggfunc="sum").fillna(0)
    wo = q("SELECT depot_id, status, count(*) n FROM ops.work_orders WHERE scenario=%s GROUP BY 1,2", (scenario,))
    depots = []
    for dep_id, g in act.groupby("depot_id"):
        exp_fail = float(g.risk_probability.sum())
        need = int(math.ceil(exp_fail / OUTAGES_PER_CREW_DAY))
        have = int(piv.loc[dep_id, "LINE"]) if dep_id in piv.index and "LINE" in piv else 0
        assigned = int(wo[(wo.depot_id == dep_id) & wo.status.isin(["ASSIGNED", "IN_PROGRESS", "COMPLETED"])].n.sum()) if not wo.empty else 0
        open_wo = int(wo[(wo.depot_id == dep_id) & ~wo.status.isin(["COMPLETED", "CANCELLED"])].n.sum()) if not wo.empty else 0
        depots.append({"depot_id": dep_id, "town": names.get(dep_id, dep_id), "assets": int(len(g)),
                       "very_high": int((g.risk_tier == "CRITICAL").sum()),
                       "customers": int(g[g.asset_type == "FEEDER"].customers_served.sum()),
                       "line_crews_needed": need, "line_crews_available": have, "shortfall": max(0, need - have),
                       "vegetation_crews": int(piv.loc[dep_id, "VEGETATION"]) if dep_id in piv.index and "VEGETATION" in piv else 0,
                       "first_onset": iso(g.hazard_onset_ts.min()), "max_drive_h": num(g.crew_travel_h.max(), 1),
                       "work_orders_assigned": assigned, "work_orders_open": open_wo})
    depots.sort(key=lambda d: (-d["shortfall"], -d["assets"]))
    need_total = sum(d["line_crews_needed"] for d in depots)
    have_total = sum(d["line_crews_available"] for d in depots)
    short = sum(d["shortfall"] for d in depots)
    surplus_affected = sum(max(0, d["line_crews_available"] - d["line_crews_needed"]) for d in depots)
    affected_ids = {d["depot_id"] for d in depots}
    spare = [{"depot_id": dep_id, "town": names.get(dep_id, dep_id), "line_crews": int(piv.loc[dep_id, "LINE"])}
             for dep_id in piv.index if dep_id not in affected_ids and "LINE" in piv and piv.loc[dep_id, "LINE"] > 0]
    spare.sort(key=lambda x: -x["line_crews"])
    decide_by = onset - timedelta(hours=MUTUAL_AID_LEAD_H) if pd.notna(onset) else pd.NaT
    arrival = as_of + timedelta(hours=MUTUAL_AID_LEAD_H)
    if not len(act):
        state = "none"
    elif short == 0:
        state = "covered"
    elif pd.notna(decide_by) and decide_by > as_of:
        state = "request"            # still time for outside crews to arrive before onset
    else:
        state = "too_late"           # outside crews cannot arrive before onset: cover with internal moves now, outside crews for restoration
    stale_h = (pd.Timestamp.now(tz="UTC") - as_of).total_seconds() / 3600 if scenario == "LIVE" else None
    return {
        "scenario": scenario, "kind": "live" if scenario == "LIVE" else "past", "as_of": iso(as_of),
        "scored_at": iso(df.scored_at.max()), "hours_since_scored": round(stale_h, 1) if stale_h is not None else None,
        "event": {"hazard": haz.index[0] if len(haz) else None, "hazards": haz.to_dict(), "onset": iso(onset), "peak": iso(peak), "end": iso(end),
                  "assets_at_risk": int(len(act)), "very_high": int((act.risk_tier == "CRITICAL").sum()), "high": int((act.risk_tier == "HIGH").sum()),
                  "watch": int((df.risk_tier == "ELEVATED").sum()),
                  "customers_on_at_risk_feeders": int(feeders.customers_served.sum()),
                  "customers_expected_out": int(df[df.asset_type == "FEEDER"].expected_customers_out.sum())},
        "outside_crews": {"state": state, "line_crews_needed_24h": need_total, "line_crews_available": have_total,
                          "shortfall": short, "surplus_at_affected_depots": surplus_affected,
                          "depot_gaps": [{"depot_id": d["depot_id"], "town": d["town"], "short": d["shortfall"]} for d in depots if d["shortfall"]],
                          "spare_at_unaffected_depots": spare[:5], "spare_total": int(sum(x["line_crews"] for x in spare)),
                          "decide_by": iso(decide_by), "arrival_if_requested_now": iso(arrival),
                          "arrives_before_onset": bool(pd.notna(onset) and arrival <= onset),
                          "lead_time_h": MUTUAL_AID_LEAD_H, "planning_rate": OUTAGES_PER_CREW_DAY},
        "depots": depots,
    }


@app.get("/api/assets")
def assets(scenario: str = "LIVE"):
    df = risk_df(scenario)
    df = df[df.risk_tier != "LOW"].copy()
    wo = q("""SELECT DISTINCT ON (asset_id) asset_id, work_order_id, status, action_type FROM ops.work_orders
              WHERE scenario=%s AND status NOT IN ('CANCELLED') ORDER BY asset_id, created_at DESC""", (scenario,))
    wom = wo.set_index("asset_id").to_dict(orient="index") if not wo.empty else {}
    df["prio"] = df.expected_customer_hours.rank(ascending=False, method="first")
    out = []
    for _, r in df.sort_values("expected_customer_hours", ascending=False).iterrows():
        w_ = wom.get(r.asset_id)
        out.append({"asset_id": r.asset_id, "name": display_name(r["name"], r.asset_type, r.asset_id), "type": TYPE.get(r.asset_type, r.asset_type),
                    "is_feeder": r.asset_type == "FEEDER", "region": r.region, "depot_id": r.depot_id, "lat": num(r.lat, 5), "lon": num(r.lon, 5),
                    "tier": TIER[r.risk_tier], "p": num(r.risk_probability, 3), "hazard": HAZARD.get(r.dominant_hazard, r.dominant_hazard),
                    "onset": iso(r.hazard_onset_ts), "end": iso(r.hazard_end_ts), "hours_to_onset": num(r.hours_to_onset, 1), "drive_h": num(r.crew_travel_h, 1),
                    "customers": int(r.customers_served or 0), "critical_facilities": int(r.critical_facilities or 0),
                    "days_since_trim": int(r.days_since_trim) if pd.notna(r.days_since_trim) else None,
                    "expected_customer_hours": num(r.expected_customer_hours, 0),
                    "work_order": {"id": w_["work_order_id"], "status": w_["status"], "action": ACTIONS.get(w_["action_type"], w_["action_type"])} if w_ else None})
    return out


@app.get("/api/asset")
def asset(scenario: str, asset_id: str):
    df = risk_df(scenario)
    r = df[df.asset_id == asset_id]
    if r.empty:
        raise HTTPException(404, "asset not found")
    r = r.iloc[0]
    wos = q("SELECT work_order_id, action_type, status, crew_id, created_at, assigned_at, completed_at, created_by FROM ops.work_orders "
            "WHERE scenario=%s AND asset_id=%s ORDER BY created_at DESC", (scenario, asset_id))
    drivers = [{"hazard": HAZARD[h], "contribution": num(r.get(f"contrib_{h.lower()}"), 3)} for h in ["ICE", "WIND", "FIRE", "FLOOD"]]
    return {"asset_id": r.asset_id, "name": display_name(r["name"], r.asset_type, r.asset_id), "type": TYPE.get(r.asset_type),
            "region": r.region, "depot_id": r.depot_id, "depot_town": depot_names().get(r.depot_id), "tier": TIER[r.risk_tier],
            "p": num(r.risk_probability, 3), "hazard": HAZARD.get(r.dominant_hazard), "drivers": drivers,
            "onset": iso(r.hazard_onset_ts), "peak": iso(r.hazard_peak_ts), "end": iso(r.hazard_end_ts), "as_of": iso(r.as_of_ts),
            "hours_to_onset": num(r.hours_to_onset, 1), "drive_h": num(r.crew_travel_h, 1),
            "freezing_rain_h": num(r.hz_zr_hours, 1), "gust_kmh": num(r.hz_max_gust_kmh, 0), "fire_hotspots_10km": int(r.hz_fire_hotspots_10km or 0),
            "river_percentile": num(r.hz_river_pctile, 3), "customers": int(r.customers_served or 0),
            "critical_facilities": int(r.critical_facilities or 0), "voltage_kv": int(r.voltage_kv) if pd.notna(r.voltage_kv) else None,
            "days_since_trim": int(r.days_since_trim) if pd.notna(r.days_since_trim) else None,
            "expected_restoration_h": num(r.expected_duration_h, 1), "lat": num(r.lat, 5), "lon": num(r.lon, 5),
            "work_orders": [{"id": x.work_order_id, "action": ACTIONS.get(x.action_type, x.action_type), "status": x.status, "crew": x.crew_id,
                             "created_at": iso(x.created_at), "assigned_at": iso(x.assigned_at), "completed_at": iso(x.completed_at),
                             "created_by": x.created_by} for x in wos.itertuples()]}


@app.get("/api/timeline")
def timeline(scenario: str = "LIVE"):
    """Hourly hazard footprint for the map time slider: observed (past storms) or forecast (live)."""
    try:
        d = q(f'SELECT place_id, place_name, lat, lon, ts, hazard, condition, gust_kmh, kind FROM "{SCHEMA}".lb_hazard_timeline '
              f'WHERE scenario=%s ORDER BY ts', (scenario,))
    except Exception:
        d = pd.DataFrame()
    df = risk_df(scenario)
    as_of = df.as_of_ts.dropna().min() if df.as_of_ts.notna().any() else pd.Timestamp.now(tz="UTC")
    act = df[df.risk_tier != "LOW"]
    t_end = act.hazard_end_ts.max() if act.hazard_end_ts.notna().any() else as_of + timedelta(hours=24)
    start = as_of.floor("h")
    end = max(t_end, pd.to_datetime(d.ts, utc=True).max() if not d.empty else t_end) + timedelta(hours=3)
    pts = [] if d.empty else [{"place": x.place_name, "lat": num(x.lat, 4), "lon": num(x.lon, 4), "ts": iso(x.ts), "hazard": x.hazard,
                               "condition": x.condition, "gust_kmh": num(x.gust_kmh, 0), "kind": x.kind} for x in d.itertuples()]
    return {"start": iso(start), "end": iso(end.ceil("h")), "step_h": 1, "kind": "forecast" if scenario == "LIVE" else "observed", "points": pts}


@app.get("/api/crews")
def crews(depot_id: str):
    d = q(f'SELECT crew_id, crew_type, crew_size FROM "{SCHEMA}".lb_crews WHERE depot_id=%s ORDER BY crew_type, crew_id', (depot_id,))
    busy = q("SELECT crew_id FROM ops.work_orders WHERE crew_id IS NOT NULL AND status IN ('ASSIGNED','IN_PROGRESS')")
    b = set(busy.crew_id) if not busy.empty else set()
    return [{"crew_id": x.crew_id, "type": x.crew_type.title(), "size": int(x.crew_size), "busy": x.crew_id in b} for x in d.itertuples()]


@app.get("/api/workorders")
def workorders(scenario: str = "LIVE"):
    d = q("SELECT * FROM ops.work_orders WHERE scenario=%s ORDER BY created_at DESC", (scenario,))
    if d.empty:
        return {"summary": {"open": 0, "assigned": 0, "completed": 0, "median_create_to_assign_h": None}, "items": []}
    risk = risk_df(scenario).set_index("asset_id")
    for c in ["created_at", "assigned_at", "completed_at"]:
        d[c] = pd.to_datetime(d[c], utc=True)
    a = d.dropna(subset=["assigned_at"])
    med = float(((a.assigned_at - a.created_at).dt.total_seconds() / 3600).median()) if not a.empty else None
    items = []
    for x in d.itertuples():
        nm = display_name(risk.loc[x.asset_id, "name"], risk.loc[x.asset_id, "asset_type"], x.asset_id) if x.asset_id in risk.index else x.asset_id
        nxt = STATUS_FLOW[STATUS_FLOW.index(x.status) + 1:] + ["CANCELLED"] if x.status in STATUS_FLOW[:-1] else []
        items.append({"id": x.work_order_id, "asset_id": x.asset_id, "asset": nm, "depot_id": x.depot_id, "action": ACTIONS.get(x.action_type, x.action_type),
                      "status": x.status, "next_statuses": nxt, "crew": x.crew_id, "tier": TIER.get(x.risk_tier, "low"),
                      "created_at": iso(x.created_at), "assigned_at": iso(x.assigned_at), "completed_at": iso(x.completed_at),
                      "created_by": x.created_by, "notes": x.notes})
    return {"summary": {"open": int((~d.status.isin(["COMPLETED", "CANCELLED"])).sum()), "assigned": int(len(a)),
                        "completed": int((d.status == "COMPLETED").sum()),
                        "median_create_to_assign_h": round(med, 2) if med is not None else None}, "items": items}


class NewWO(BaseModel):
    scenario: str
    asset_ids: list[str]
    action: str
    note: str = ""


@app.post("/api/workorders")
def create_wo(body: NewWO, req: Request):
    if body.action not in ACTIONS:
        raise HTTPException(400, "unknown action")
    df = risk_df(body.scenario).set_index("asset_id")
    user, made, skipped = user_of(req), [], []
    for aid in body.asset_ids:
        if aid not in df.index:
            continue
        r = df.loc[aid]
        dup = q("SELECT work_order_id FROM ops.work_orders WHERE scenario=%s AND asset_id=%s AND action_type=%s "
                "AND status NOT IN ('COMPLETED','CANCELLED')", (body.scenario, aid, body.action))
        if not dup.empty:
            skipped.append(aid)
            continue
        wo = f"WO-{uuid.uuid4().hex[:8].upper()}"
        ex("""INSERT INTO ops.work_orders (work_order_id, scenario, asset_id, region, action_type, hazard, risk_tier, risk_probability,
               customers_served, depot_id, status, created_by, notes) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'APPROVED',%s,%s)""",
           (wo, body.scenario, aid, r.region, body.action, r.dominant_hazard, r.risk_tier, float(r.risk_probability),
            int(r.customers_served or 0), r.depot_id, user, body.note))
        ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,'CREATED',%s,%s)",
           (wo, user, json.dumps({"action": body.action, "source": "app", "hours_to_onset": num(r.hours_to_onset, 1)})))
        made.append(wo)
    return {"created": made, "skipped_existing": skipped}


class Transition(BaseModel):
    status: str
    crew_id: str | None = None


@app.post("/api/workorders/{wo_id}/status")
def transition(wo_id: str, body: Transition, req: Request):
    cur = q("SELECT status FROM ops.work_orders WHERE work_order_id=%s", (wo_id,))
    if cur.empty:
        raise HTTPException(404, "work order not found")
    s0 = cur.status.iloc[0]
    allowed = STATUS_FLOW[STATUS_FLOW.index(s0) + 1:] + ["CANCELLED"] if s0 in STATUS_FLOW[:-1] else []
    if body.status not in allowed:
        raise HTTPException(409, f"cannot move from {s0} to {body.status}")
    if body.status == "ASSIGNED" and not body.crew_id:
        raise HTTPException(400, "assigning requires a crew")
    ex("""UPDATE ops.work_orders SET status=%s, crew_id=COALESCE(%s, crew_id),
          assigned_at = CASE WHEN %s IN ('ASSIGNED','IN_PROGRESS','COMPLETED') THEN COALESCE(assigned_at, now()) ELSE assigned_at END,
          completed_at = CASE WHEN %s='COMPLETED' THEN COALESCE(completed_at, now()) ELSE completed_at END
          WHERE work_order_id=%s""", (body.status, body.crew_id, body.status, body.status, wo_id))
    ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,%s,%s,%s)",
       (wo_id, f"STATUS_{body.status}", user_of(req), json.dumps({"from": s0, "crew_id": body.crew_id})))
    return {"ok": True}


@app.get("/api/briefs")
def briefs(scenario: str = "LIVE"):
    d = q(f'SELECT region, brief_md, generated_at FROM "{SCHEMA}".lb_ai_briefs WHERE scenario=%s', (scenario,))
    r = q(f'SELECT region, sum(CASE WHEN risk_tier IN (\'CRITICAL\',\'HIGH\') THEN 1 ELSE 0 END) AS at_risk '
          f'FROM "{SCHEMA}".lb_asset_risk WHERE scenario=%s GROUP BY 1', (scenario,))
    d = d.merge(r, on="region", how="left").fillna({"at_risk": 0}).sort_values("at_risk", ascending=False)
    return [{"region": x.region, "at_risk": int(x.at_risk), "brief_md": EMOJI.sub("", x.brief_md or ""), "generated_at": iso(x.generated_at)}
            for x in d.itertuples() if (x.brief_md or "").strip() and x.at_risk > 0]


class Ask(BaseModel):
    question: str


@app.post("/api/ask")
def ask(body: Ask):
    if not GENIE_SPACE_ID:
        raise HTTPException(503, "Questions are not available right now. Ask your administrator to connect the Genie space.")
    msg = w.genie.start_conversation_and_wait(GENIE_SPACE_ID, body.question)
    out = {"text": None, "description": None, "sql": None, "columns": [], "rows": []}
    for a in msg.attachments or []:
        if a.text:
            out["text"] = EMOJI.sub("", a.text.content or "")
        if a.query:
            out["description"], out["sql"] = a.query.description, a.query.query
            res = w.genie.get_message_attachment_query_result(GENIE_SPACE_ID, msg.conversation_id, msg.id, a.attachment_id)
            sr = res.statement_response
            if sr and sr.manifest:
                out["columns"] = [c.name for c in sr.manifest.schema.columns]
                out["rows"] = (sr.result.data_array or [])[:200] if sr.result else []
    return out


@app.get("/api/model")
def model():
    r = w.statement_execution.execute_statement(
        statement=f"SELECT event, event_date, assets_failed, model_top10pct_recall, baseline_top10pct_recall, "
                  f"model_top10pct_customer_hours_share FROM {CATALOG}.{SCHEMA}.gold_model_backtest ORDER BY event_date",
        warehouse_id=WAREHOUSE_ID, wait_timeout="30s")
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in (r.result.data_array or [])]


@app.get("/api/health")
def health():
    return {"ok": True, "time": datetime.now(timezone.utc).isoformat()}
