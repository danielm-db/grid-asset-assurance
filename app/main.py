"""LGC Storm Readiness: backend (FastAPI) for the Databricks App.

Personas and jobs:
  * Storm desk coordinator: see what is coming, where and when; prioritise; create and assign work fast (with the assistant).
  * Depot supervisor: own depot's at-risk assets, crews, drive times, orders.
  * Operations director: decide outside (mutual-aid) crews before the deadline; track readiness.

Data: Lakebase (Postgres) synced tables from Unity Catalog gold (risk, briefs, crews, hourly hazard timeline) plus native
ops.work_orders / ops.work_order_events / ops.ai_proposals. Genie for analytical questions; Claude (Foundation Model API)
as a tool-using assistant that can only PROPOSE changes. A named user confirms every change.

Safety: every create or assign goes through a proposal with an impact preview; transitions are adjacent-only; crews are
checked for type and busy status server-side; past-storm scenarios are a training mode (records tagged TRAINING, kept apart from live).
"""
import json
import math
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import psycopg
from databricks.sdk import WorkspaceClient
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from assistant import ACTION_LABEL, CREW_FOR, EFFECT, PROPOSAL_TTL_MIN, VOLL_CAD_PER_KWH, Assistant, _km

SCHEMA = os.getenv("UC_SCHEMA", "grid_assurance")
CATALOG = os.getenv("UC_CATALOG", "serverless_stable_bm48c2_catalog")
INSTANCE = os.getenv("LAKEBASE_INSTANCE", "grid-assurance-lb")
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID", "")
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
TZ = "America/Toronto"
MUTUAL_AID_LEAD_H = 48
DECISION_BUFFER_H = 6        # request outside crews this many hours before the latest workable time
FIRST_WINDOW_H = 24          # crew need is sized on assets whose hazard starts in the first 24 h of the event
OUTAGES_PER_CREW_DAY = 1.5
STATUS_FLOW = ["PROPOSED", "APPROVED", "ASSIGNED", "IN_PROGRESS", "COMPLETED"]
ACTIONS = {**ACTION_LABEL, "MUTUAL_AID_REQUEST": "Outside crew request"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")

w = WorkspaceClient()
app = FastAPI(title="LGC Storm Readiness")
HERE = os.path.dirname(__file__)
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")

# ───────────────────────────── Lakebase (credential cached ~45 min) ─────────────────────────────
_cred = {"token": None, "exp": 0.0}
_lock = threading.Lock()
_host = {"v": None}


def pg():
    with _lock:
        if not _cred["token"] or time.time() > _cred["exp"]:
            _cred["token"] = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[INSTANCE]).token
            _cred["exp"] = time.time() + 45 * 60
        if _host["v"] is None:
            _host["v"] = os.getenv("PGHOST") or w.database.get_database_instance(INSTANCE).read_write_dns
    user = os.getenv("PGUSER") or w.current_user.me().user_name
    return psycopg.connect(host=_host["v"], dbname=os.getenv("PGDATABASE", "grid_ops"), user=user, password=_cred["token"],
                           port=int(os.getenv("PGPORT", "5432")), sslmode="require", autocommit=True)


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
    u = req.headers.get("X-Forwarded-Email") or req.headers.get("X-Forwarded-Preferred-Username")
    if not u:
        raise HTTPException(401, "A signed-in user is required to make changes.")
    return u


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
_risk_cache = {}


def risk_df(scenario):
    hit = _risk_cache.get(scenario)
    if hit and time.time() - hit[0] < 120:
        return hit[1].copy()
    df = q(f'SELECT * FROM "{SCHEMA}".lb_asset_risk WHERE scenario = %s', (scenario,))
    if df.empty:
        raise HTTPException(404, "scenario not found")
    for c in ["hazard_onset_ts", "hazard_peak_ts", "hazard_end_ts", "as_of_ts", "mutual_aid_decision_by_ts", "scored_at"]:
        if c in df:
            df[c] = pd.to_datetime(df[c], utc=True)
    _risk_cache[scenario] = (time.time(), df)
    return df.copy()


def crews_df(scenario):
    c = q(f'SELECT crew_id, depot_id, crew_type, crew_size, home_lat, home_lon, town FROM "{SCHEMA}".lb_crews')
    busy = q("SELECT crew_id, depot_id AS wo_depot FROM ops.work_orders WHERE scenario=%s AND crew_id IS NOT NULL AND status IN ('ASSIGNED','IN_PROGRESS')", (scenario,))
    c["busy"] = c.crew_id.isin(set(busy.crew_id) if not busy.empty else set())
    return c, busy


def depot_names():
    d = q(f'SELECT depot_id, min(town) AS town FROM "{SCHEMA}".lb_crews GROUP BY 1')
    return dict(zip(d.depot_id, d.town))


def is_training(scenario):
    return scenario != "LIVE"


def crews_needed(g):
    return int(math.ceil(float(g.risk_probability.sum()) / OUTAGES_PER_CREW_DAY))


# ───────────────────────────── overview ─────────────────────────────
def overview_data(scenario):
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
    cr, busy = crews_df(scenario)
    line = cr[cr.crew_type == "LINE"]
    home = line.groupby("depot_id").size().to_dict()
    lent, borrowed = {}, {}
    if not busy.empty:
        b = busy.merge(line[["crew_id", "depot_id"]], on="crew_id", how="inner")
        for r in b.itertuples():
            if r.depot_id != r.wo_depot:
                lent[r.depot_id] = lent.get(r.depot_id, 0) + 1
                borrowed[r.wo_depot] = borrowed.get(r.wo_depot, 0) + 1
    wo = q("SELECT depot_id, status, count(*) n FROM ops.work_orders WHERE scenario=%s GROUP BY 1,2", (scenario,))
    first24 = act[act.hazard_onset_ts.isna() | (act.hazard_onset_ts <= (onset + timedelta(hours=FIRST_WINDOW_H) if pd.notna(onset) else act.hazard_onset_ts))]
    depots = []
    for dep_id, g in act.groupby("depot_id"):
        need = crews_needed(first24[first24.depot_id == dep_id]) if (first24.depot_id == dep_id).any() else 0
        supply = home.get(dep_id, 0) + borrowed.get(dep_id, 0) - lent.get(dep_id, 0)
        open_wo = int(wo[(wo.depot_id == dep_id) & ~wo.status.isin(["COMPLETED", "CANCELLED"])].n.sum()) if not wo.empty else 0
        depots.append({"depot_id": dep_id, "town": names.get(dep_id, dep_id), "assets": int(len(g)), "very_high": int((g.risk_tier == "CRITICAL").sum()),
                       "customers": int(g[g.asset_type == "FEEDER"].customers_served.sum()), "line_crews_needed": need,
                       "line_crews_home": int(home.get(dep_id, 0)), "line_crews_borrowed": int(borrowed.get(dep_id, 0)),
                       "line_crews_lent": int(lent.get(dep_id, 0)), "line_crews_available": int(supply), "shortfall": max(0, need - supply),
                       "first_onset": iso(g.hazard_onset_ts.min()), "max_drive_h": num(g.crew_travel_h.max(), 1), "work_orders_open": open_wo})
    depots.sort(key=lambda d: (-d["shortfall"], -d["assets"]))
    need_total = sum(d["line_crews_needed"] for d in depots)
    have_total = sum(d["line_crews_available"] for d in depots)
    short = sum(d["shortfall"] for d in depots)
    surplus = sum(max(0, d["line_crews_available"] - d["line_crews_needed"]) for d in depots)
    net_short = max(0, short - surplus)
    affected = {d["depot_id"] for d in depots}
    dep_xy = cr.groupby("depot_id").agg(lat=("home_lat", "first"), lon=("home_lon", "first")).to_dict(orient="index")
    spare = []
    for dep_id, g in line[~line.busy].groupby("depot_id"):
        if dep_id in affected:
            continue
        dist = min((_km(dep_xy[dep_id]["lat"], dep_xy[dep_id]["lon"], dep_xy[a]["lat"], dep_xy[a]["lon"]) for a in affected if a in dep_xy), default=None)
        spare.append({"depot_id": dep_id, "town": names.get(dep_id, dep_id), "line_crews": int(len(g)),
                      "km_to_affected": round(dist) if dist is not None else None, "drive_h": round(0.5 + dist * 1.3 / 60, 1) if dist is not None else None})
    spare.sort(key=lambda x: (x["km_to_affected"] is None, x["km_to_affected"] or 0))
    decide_by = onset - timedelta(hours=MUTUAL_AID_LEAD_H + DECISION_BUFFER_H) if pd.notna(onset) else pd.NaT
    arrival = as_of + timedelta(hours=MUTUAL_AID_LEAD_H)
    state = ("none" if not len(act) else "covered" if short == 0 else "request" if pd.notna(decide_by) and decide_by > as_of else "too_late")
    stale_h = (pd.Timestamp.now(tz="UTC") - as_of).total_seconds() / 3600 if scenario == "LIVE" else None
    return {
        "scenario": scenario, "kind": "live" if scenario == "LIVE" else "past", "training": is_training(scenario), "as_of": iso(as_of),
        "scored_at": iso(df.scored_at.max()), "hours_since_data": round(stale_h, 1) if stale_h is not None else None,
        "event": {"hazard": haz.index[0] if len(haz) else None, "hazards": haz.to_dict(), "onset": iso(onset), "peak": iso(peak), "end": iso(end),
                  "assets_at_risk": int(len(act)), "very_high": int((act.risk_tier == "CRITICAL").sum()), "high": int((act.risk_tier == "HIGH").sum()),
                  "watch": int((df.risk_tier == "ELEVATED").sum()), "customers_on_at_risk_feeders": int(feeders.customers_served.sum()),
                  "customers_expected_out": int(df[df.asset_type == "FEEDER"].expected_customers_out.sum())},
        "outside_crews": {"state": state, "line_crews_needed_24h": need_total, "line_crews_available": have_total, "shortfall": short,
                          "surplus_at_covered_depots": surplus, "net_shortfall_if_surplus_moved": net_short,
                          "buffer_h": DECISION_BUFFER_H, "window_h": FIRST_WINDOW_H,
                          "depot_gaps": [{"depot_id": d["depot_id"], "town": d["town"], "short": d["shortfall"]} for d in depots if d["shortfall"]],
                          "spare_at_unaffected_depots": spare[:6], "spare_total": int(sum(x["line_crews"] for x in spare)),
                          "decide_by": iso(decide_by), "arrival_if_requested_now": iso(arrival),
                          "arrives_before_onset": bool(pd.notna(onset) and arrival <= onset), "lead_time_h": MUTUAL_AID_LEAD_H,
                          "planning_rate": OUTAGES_PER_CREW_DAY},
        "depots": depots,
    }


# ───────────────────────────── readiness & value ─────────────────────────────
def readiness_data(scenario):
    """A = High/Very-high assets. EH = expected customer outage hours, O = hazard onset, d = crew drive time.
    Ready_i: a non-cancelled order is ASSIGNED/IN_PROGRESS/COMPLETED and (decision time + d_i) <= O_i. Decision time = assigned_at (LIVE)
    or the replay's as-of time (training; the replay clock is frozen at the decision point).
    Coverage = sum EH(Ready) / sum EH(A). Estimated outage hours avoided = sum EH(Ready) x planning factor of the action."""
    df = risk_df(scenario)
    A = df[df.risk_tier.isin(["CRITICAL", "HIGH"])].copy()
    as_of = df.as_of_ts.dropna().min() if df.as_of_ts.notna().any() else pd.Timestamp.now(tz="UTC")
    wo = q("SELECT * FROM ops.work_orders WHERE scenario=%s AND status <> 'CANCELLED'", (scenario,))
    tot_eh = float(A.expected_customer_hours.sum()) or 1.0
    need = int(overview_data(scenario)["outside_crews"]["line_crews_needed_24h"])
    base = {"scenario": scenario, "assets_at_risk": int(len(A)), "exposure_total_customer_hours": round(tot_eh),
            "customers_at_risk": int(A[A.asset_type == "FEEDER"].customers_served.sum()), "planning_factors": EFFECT,
            "voll_cad_per_kwh": VOLL_CAD_PER_KWH, "crews_needed": need}
    empty = {"coverage_pct": 0.0, "planned_pct": 0.0, "assets_ready": 0, "assets_planned": 0, "customers_ready": 0,
             "exposure_addressed_customer_hours": 0, "est_outage_hours_avoided": 0, "est_cost_avoided_cad": 0, "crews_staged_before_onset": 0,
             "margin_h_median": None, "margin_h_min": None, "late_assignments": 0, "assign_h_median": None, "assign_h_p90": None,
             "unassigned_open": 0, "oldest_unassigned_h": None, "orders_open": 0}
    if wo.empty:
        return {**base, **empty}
    for c in ["created_at", "assigned_at", "completed_at"]:
        wo[c] = pd.to_datetime(wo[c], utc=True)
    m = wo.drop(columns=["customers_served"], errors="ignore").merge(
        A[["asset_id", "expected_customer_hours", "customers_served", "hazard_onset_ts", "crew_travel_h", "asset_type"]], on="asset_id", how="inner")
    assigned = m[m.status.isin(["ASSIGNED", "IN_PROGRESS", "COMPLETED"])].copy()
    if not assigned.empty:
        decision = assigned.assigned_at if scenario == "LIVE" else pd.Series([as_of] * len(assigned), index=assigned.index)
        assigned["margin_h"] = (assigned.hazard_onset_ts - (decision + pd.to_timedelta(assigned.crew_travel_h.fillna(0), unit="h"))).dt.total_seconds() / 3600
    else:
        assigned["margin_h"] = pd.Series(dtype=float)
    ready = assigned[(assigned.margin_h >= 0) | assigned.hazard_onset_ts.isna()]
    ready_assets = ready.drop_duplicates("asset_id")
    planned = m[m.status == "APPROVED"].drop_duplicates("asset_id")
    planned = planned[~planned.asset_id.isin(ready_assets.asset_id)]
    avoided = float(sum(r.expected_customer_hours * EFFECT.get(r.action_type, 0) for r in ready_assets.itertuples()))
    a_h = ((wo.assigned_at - wo.created_at).dt.total_seconds() / 3600).dropna()
    open_un = wo[wo.status.isin(["PROPOSED", "APPROVED"])]
    now = pd.Timestamp.now(tz="UTC")
    return {**base,
            "coverage_pct": round(100 * float(ready_assets.expected_customer_hours.sum()) / tot_eh, 1),
            "planned_pct": round(100 * float(planned.expected_customer_hours.sum()) / tot_eh, 1),
            "assets_ready": int(len(ready_assets)), "assets_planned": int(len(planned)),
            "customers_ready": int(ready_assets[ready_assets.asset_type == "FEEDER"].customers_served.sum()),
            "exposure_addressed_customer_hours": round(float(ready_assets.expected_customer_hours.sum())),
            "est_outage_hours_avoided": round(avoided), "est_cost_avoided_cad": round(avoided * VOLL_CAD_PER_KWH),
            "crews_staged_before_onset": int(ready[ready.action_type == "PRE_STAGE_CREW"].crew_id.nunique()),
            "margin_h_median": num(assigned.margin_h.median(), 1) if not assigned.empty else None,
            "margin_h_min": num(assigned.margin_h.min(), 1) if not assigned.empty else None,
            "late_assignments": int((assigned.margin_h < 0).sum()) if not assigned.empty else 0,
            "assign_h_median": (num(a_h.median(), 2) if len(a_h) else None) if not is_training(scenario) else None,
            "assign_h_p90": (num(a_h.quantile(0.9), 2) if len(a_h) else None) if not is_training(scenario) else None,
            "training": is_training(scenario),
            "unassigned_open": int(len(open_un)),
            "oldest_unassigned_h": num(((now - open_un.created_at).dt.total_seconds() / 3600).max(), 1) if len(open_un) else None,
            "orders_open": int((~wo.status.isin(["COMPLETED"])).sum())}


assistant = Assistant(w, q, ex, risk_df, overview_data, depot_names, iso, display_name, GENIE_SPACE_ID)


# ───────────────────────────── API ─────────────────────────────
@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))


@app.get("/api/me")
def me(req: Request):
    return {"user": req.headers.get("X-Forwarded-Email")}


@app.get("/api/scenarios")
def scenarios():
    d = q(f'SELECT DISTINCT scenario, scenario_label FROM "{SCHEMA}".lb_region_risk ORDER BY scenario')
    out = []
    for _, r in d.iterrows():
        if r.scenario == "LIVE":
            out.insert(0, {"id": "LIVE", "label": "Live forecast", "kind": "live"})
        else:
            out.append({"id": r.scenario, "label": re.sub(r"^Replay: ", "", r.scenario_label), "kind": "past"})
    return out


@app.get("/api/overview")
def overview(scenario: str = "LIVE"):
    return overview_data(scenario)


@app.get("/api/readiness")
def readiness(scenario: str = "LIVE"):
    return readiness_data(scenario)


@app.get("/api/assets")
def assets(scenario: str = "LIVE"):
    df = risk_df(scenario)
    df = df[df.risk_tier != "LOW"].copy()
    wo = q("""SELECT DISTINCT ON (asset_id) asset_id, work_order_id, status, action_type, crew_id FROM ops.work_orders
              WHERE scenario=%s AND status NOT IN ('CANCELLED') ORDER BY asset_id, created_at DESC""", (scenario,))
    wom = wo.set_index("asset_id").to_dict(orient="index") if not wo.empty else {}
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
                    "work_order": {"id": w_["work_order_id"], "status": w_["status"], "action": ACTIONS.get(w_["action_type"], w_["action_type"]), "crew": w_["crew_id"]} if w_ else None})
    return out


@app.get("/api/asset")
def asset(scenario: str, asset_id: str):
    df = risk_df(scenario)
    r = df[df.asset_id == asset_id]
    if r.empty:
        raise HTTPException(404, "asset not found")
    r = r.iloc[0]
    wos = q("SELECT work_order_id, action_type, status, crew_id, created_at, assigned_at, completed_at, created_by, source FROM ops.work_orders "
            "WHERE scenario=%s AND asset_id=%s ORDER BY created_at DESC", (scenario, asset_id))
    ev = q("SELECT e.work_order_id, e.event_type, e.actor, e.event_ts FROM ops.work_order_events e JOIN ops.work_orders w USING (work_order_id) "
           "WHERE w.scenario=%s AND w.asset_id=%s ORDER BY e.event_ts DESC LIMIT 30", (scenario, asset_id))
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
            "expected_restoration_h": num(r.expected_duration_h, 1), "expected_customer_hours": num(r.expected_customer_hours, 0),
            "protects_by_action": {k: round(float(r.expected_customer_hours or 0) * v) for k, v in EFFECT.items() if v},
            "lat": num(r.lat, 5), "lon": num(r.lon, 5),
            "work_orders": [{"id": x.work_order_id, "action": ACTIONS.get(x.action_type, x.action_type), "status": x.status, "crew": x.crew_id,
                             "created_at": iso(x.created_at), "assigned_at": iso(x.assigned_at), "completed_at": iso(x.completed_at),
                             "created_by": x.created_by, "source": x.source} for x in wos.itertuples()],
            "history": [{"work_order_id": x.work_order_id, "event": x.event_type, "actor": x.actor, "at": iso(x.event_ts)} for x in ev.itertuples()]}


@app.get("/api/crews/for_order")
def crews_for_order(scenario: str, work_order_id: str):
    w0 = q("SELECT asset_id, action_type, depot_id FROM ops.work_orders WHERE work_order_id=%s", (work_order_id,))
    if w0.empty:
        raise HTTPException(404, "work order not found")
    a = risk_df(scenario).set_index("asset_id").loc[w0.asset_id.iloc[0]]
    cr, _ = crews_df(scenario)
    cr = cr[cr.crew_type == CREW_FOR.get(w0.action_type.iloc[0], "LINE")].copy()
    cr["drive_h"] = cr.apply(lambda c: round(0.5 + _km(a.lat, a.lon, c.home_lat, c.home_lon) * 1.3 / 60, 1), axis=1)
    cr = cr.sort_values(["busy", "drive_h"])
    onset = a.hazard_onset_ts
    return [{"crew_id": x.crew_id, "depot_id": x.depot_id, "town": x.town, "busy": bool(x.busy), "drive_h": float(x.drive_h),
             "own_depot": x.depot_id == w0.depot_id.iloc[0]} for x in cr.head(25).itertuples()]


@app.get("/api/crews")
def crews(scenario: str, depot_id: str):
    c, _ = crews_df(scenario)
    c = c[c.depot_id == depot_id].sort_values(["crew_type", "crew_id"])
    return [{"crew_id": x.crew_id, "type": x.crew_type.title(), "size": int(x.crew_size), "busy": bool(x.busy)} for x in c.itertuples()]


@app.get("/api/workorders")
def workorders(scenario: str = "LIVE"):
    d = q("SELECT * FROM ops.work_orders WHERE scenario=%s ORDER BY created_at DESC", (scenario,))
    if d.empty:
        return {"items": []}
    risk = risk_df(scenario).set_index("asset_id")
    for c in ["created_at", "assigned_at", "completed_at"]:
        d[c] = pd.to_datetime(d[c], utc=True)
    items = []
    for x in d.itertuples():
        inr = x.asset_id in risk.index
        nm = display_name(risk.loc[x.asset_id, "name"], risk.loc[x.asset_id, "asset_type"], x.asset_id) if inr else x.asset_id
        nxt = STATUS_FLOW[STATUS_FLOW.index(x.status) + 1] if x.status in STATUS_FLOW[:-1] else None
        items.append({"id": x.work_order_id, "asset_id": x.asset_id, "asset": nm, "depot_id": x.depot_id, "action": ACTIONS.get(x.action_type, x.action_type),
                      "action_code": x.action_type, "crew_type": CREW_FOR.get(x.action_type, "LINE"), "status": x.status, "next_status": nxt, "crew": x.crew_id,
                      "tier": TIER.get(x.risk_tier, "low"), "onset": iso(risk.loc[x.asset_id, "hazard_onset_ts"]) if inr else None,
                      "drive_h": num(risk.loc[x.asset_id, "crew_travel_h"], 1) if inr else None,
                      "protects_ch": round(float(risk.loc[x.asset_id, "expected_customer_hours"] or 0) * EFFECT.get(x.action_type, 0)) if inr else None,
                      "created_at": iso(x.created_at), "assigned_at": iso(x.assigned_at), "completed_at": iso(x.completed_at),
                      "created_by": x.created_by, "source": (getattr(x, "source", None) or "manual"), "proposal_id": getattr(x, "proposal_id", None), "notes": x.notes})
    return {"items": items}


@app.get("/api/workorders/handover.csv", response_class=PlainTextResponse)
def handover(scenario: str = "LIVE"):
    rows = ["work_order,asset,depot,action,status,crew,hazard_starts,created,assigned,created_by,source,notes"]
    for x in workorders(scenario)["items"]:
        if x["status"] in ("COMPLETED", "CANCELLED"):
            continue
        rows.append(",".join('"' + str(v or "").replace('"', "'") + '"' for v in [x["id"], x["asset"], x["depot_id"], x["action"], x["status"], x["crew"],
                                                                                     x["onset"], x["created_at"], x["assigned_at"], x["created_by"], x["source"], x["notes"]]))
    return "\n".join(rows)


class NewProposal(BaseModel):
    scenario: str
    asset_ids: list[str]
    action: str
    note: str = ""
    assign_crews: bool = False


@app.post("/api/proposals")
def create_proposal(body: NewProposal, req: Request):
    if body.action not in ACTION_LABEL:
        raise HTTPException(400, "unknown action")
    out = assistant.t_propose_work_orders(body.scenario, user_of(req), "Created from the asset list", body.asset_ids, body.action, body.note, body.assign_crews)
    if "error" in out:
        raise HTTPException(409, out["error"])
    return out


class AssignProposal(BaseModel):
    scenario: str
    work_order_ids: list[str] | None = None
    depot_id: str | None = None


@app.post("/api/proposals/assign")
def create_assign_proposal(body: AssignProposal, req: Request):
    out = assistant.t_propose_crew_assignments(body.scenario, user_of(req), "Auto-assign crews", body.depot_id, body.work_order_ids)
    if "error" in out:
        raise HTTPException(409, out["error"])
    return out


@app.post("/api/proposals/{pid}/confirm")
def confirm_proposal(pid: str, req: Request):
    user = user_of(req)
    p = q("SELECT * FROM ops.ai_proposals WHERE proposal_id=%s", (pid,))
    if p.empty:
        raise HTTPException(404, "proposal not found")
    p = p.iloc[0]
    if p.status != "PENDING":
        raise HTTPException(409, f"proposal is {p.status.lower()}")
    created = pd.Timestamp(p.created_at)
    created = created.tz_localize("UTC") if created.tzinfo is None else created.tz_convert("UTC")
    if created < pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=PROPOSAL_TTL_MIN):
        ex("UPDATE ops.ai_proposals SET status='EXPIRED', decided_at=now() WHERE proposal_id=%s", (pid,))
        raise HTTPException(409, "proposal expired: ask again so the preview uses current data")
    claimed = ex("UPDATE ops.ai_proposals SET status='CONFIRMED', decided_at=now(), decided_by=%s WHERE proposal_id=%s AND status='PENDING'", (user, pid))
    if not claimed:
        raise HTTPException(409, "proposal was already decided")
    before = readiness_data(p.scenario)
    payload = p.payload if isinstance(p.payload, dict) else json.loads(p.payload)
    result = {"created": [], "assigned": [], "skipped": []}
    src = "app" if str(p.prompt or "").startswith(("Created from", "Auto-assign")) else "assistant"
    if is_training(p.scenario):
        src += ":training"
    if p.kind == "CREATE_WORK_ORDERS":
        df = risk_df(p.scenario).set_index("asset_id")
        for it in payload["items"]:
            aid = it["asset_id"]
            dup = q("SELECT 1 FROM ops.work_orders WHERE scenario=%s AND asset_id=%s AND action_type=%s AND status NOT IN ('COMPLETED','CANCELLED')",
                    (p.scenario, aid, payload["action"]))
            if not dup.empty or aid not in df.index:
                result["skipped"].append(aid)
                continue
            r = df.loc[aid]
            wo = f"WO-{uuid.uuid4().hex[:8].upper()}"
            ex("""INSERT INTO ops.work_orders (work_order_id, scenario, asset_id, region, action_type, hazard, risk_tier, risk_probability, customers_served,
                   depot_id, status, created_by, notes, source, proposal_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'APPROVED',%s,%s,%s,%s)""",
               (wo, p.scenario, aid, r.region, payload["action"], r.dominant_hazard, r.risk_tier, float(r.risk_probability), int(r.customers_served or 0),
                r.depot_id, user, payload.get("note") or "", src, pid))
            ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,'CREATED',%s,%s)",
               (wo, user, json.dumps({"proposal_id": pid, "source": src, "protected_ch": it.get("protected_ch")})))
            result["created"].append(wo)
            plan = (payload.get("crew_plan") or {}).get(aid)
            if plan:
                try:
                    n = ex("UPDATE ops.work_orders SET status='ASSIGNED', crew_id=%s, assigned_at=now() WHERE work_order_id=%s AND status='APPROVED'", (plan["crew_id"], wo))
                    if n:
                        ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,'STATUS_ASSIGNED',%s,%s)",
                           (wo, user, json.dumps({"proposal_id": pid, "crew_id": plan["crew_id"], "from_other_depot": plan.get("from_other_depot")})))
                        result["assigned"].append(wo)
                except psycopg.errors.UniqueViolation:
                    result.setdefault("crew_conflicts", []).append(wo)
    else:
        cr, _ = crews_df(p.scenario)
        busy = set(cr[cr.busy].crew_id)
        ctype_of = cr.set_index("crew_id").crew_type.to_dict()
        for pr in payload["pairs"]:
            st = q("SELECT status, action_type FROM ops.work_orders WHERE work_order_id=%s", (pr["work_order_id"],))
            if (st.empty or st.status.iloc[0] != "APPROVED" or pr["crew_id"] in busy
                    or ctype_of.get(pr["crew_id"]) != CREW_FOR.get(st.action_type.iloc[0], "LINE")):
                result["skipped"].append(pr["work_order_id"])
                continue
            try:
                ex("UPDATE ops.work_orders SET status='ASSIGNED', crew_id=%s, assigned_at=COALESCE(assigned_at, now()) WHERE work_order_id=%s AND status='APPROVED'",
                   (pr["crew_id"], pr["work_order_id"]))
            except psycopg.errors.UniqueViolation:
                result["skipped"].append(pr["work_order_id"])
                continue
            ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,'STATUS_ASSIGNED',%s,%s)",
               (pr["work_order_id"], user, json.dumps({"proposal_id": pid, "crew_id": pr["crew_id"], "from_other_depot": pr["from_other_depot"]})))
            busy.add(pr["crew_id"])
            result["assigned"].append(pr["work_order_id"])
    ex("UPDATE ops.ai_proposals SET result=%s WHERE proposal_id=%s", (json.dumps(result), pid))
    return {"result": result, "readiness_before": before, "readiness_after": readiness_data(p.scenario)}


@app.post("/api/proposals/{pid}/discard")
def discard_proposal(pid: str, req: Request):
    n = ex("UPDATE ops.ai_proposals SET status='DISCARDED', decided_at=now(), decided_by=%s WHERE proposal_id=%s AND status='PENDING'", (user_of(req), pid))
    if not n:
        raise HTTPException(409, "proposal was already decided")
    return {"ok": True}


class Transition(BaseModel):
    status: str
    crew_id: str | None = None
    reason: str | None = None


@app.post("/api/workorders/{wo_id}/status")
def transition(wo_id: str, body: Transition, req: Request):
    user = user_of(req)
    cur = q("SELECT status, scenario, action_type FROM ops.work_orders WHERE work_order_id=%s", (wo_id,))
    if cur.empty:
        raise HTTPException(404, "work order not found")
    s0, scen, act = cur.status.iloc[0], cur.scenario.iloc[0], cur.action_type.iloc[0]
    nxt = STATUS_FLOW[STATUS_FLOW.index(s0) + 1] if s0 in STATUS_FLOW[:-1] else None
    if body.status == "UNASSIGN":
        if s0 != "ASSIGNED":
            raise HTTPException(409, "only assigned orders can be unassigned")
        ex("UPDATE ops.work_orders SET status='APPROVED', crew_id=NULL, assigned_at=NULL WHERE work_order_id=%s AND status='ASSIGNED'", (wo_id,))
        ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,'UNASSIGNED',%s,%s)",
           (wo_id, user, json.dumps({"reason": body.reason})))
        return {"ok": True, "readiness": readiness_data(scen)}
    if body.status == "CANCELLED":
        if s0 in ("COMPLETED", "CANCELLED"):
            raise HTTPException(409, f"cannot cancel a {s0.lower()} order")
        if not (body.reason or "").strip():
            raise HTTPException(400, "a reason is required to cancel")
    elif body.status != nxt:
        raise HTTPException(409, f"cannot move from {s0} to {body.status}; next step is {nxt}")
    if body.status == "ASSIGNED":
        if not body.crew_id:
            raise HTTPException(400, "assigning requires a crew")
        cr, _ = crews_df(scen)
        c = cr[cr.crew_id == body.crew_id]
        if c.empty:
            raise HTTPException(400, "unknown crew")
        if bool(c.busy.iloc[0]):
            raise HTTPException(409, f"{body.crew_id} is already on another open order")
        if c.crew_type.iloc[0] != CREW_FOR.get(act, "LINE"):
            raise HTTPException(409, f"{ACTIONS.get(act, act)} needs a {CREW_FOR.get(act, 'LINE').lower()} crew")
    try:
        n = ex("""UPDATE ops.work_orders SET status=%s, crew_id=CASE WHEN %s='CANCELLED' THEN NULL ELSE COALESCE(%s, crew_id) END,
              assigned_at = CASE WHEN %s IN ('ASSIGNED','IN_PROGRESS','COMPLETED') THEN COALESCE(assigned_at, now()) ELSE assigned_at END,
              completed_at = CASE WHEN %s='COMPLETED' THEN COALESCE(completed_at, now()) ELSE completed_at END,
              notes = CASE WHEN %s='CANCELLED' THEN concat_ws(' | ', notes, 'Cancelled: ' || %s) ELSE notes END
              WHERE work_order_id=%s AND status=%s""", (body.status, body.status, body.crew_id, body.status, body.status, body.status, body.reason or "", wo_id, s0))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, f"{body.crew_id} was just assigned to another order")
    if not n:
        raise HTTPException(409, "the order changed while you were editing; refresh and try again")
    ex("INSERT INTO ops.work_order_events (work_order_id, event_type, actor, details) VALUES (%s,%s,%s,%s)",
       (wo_id, f"STATUS_{body.status}", user, json.dumps({"from": s0, "crew_id": body.crew_id, "reason": body.reason})))
    return {"ok": True, "readiness": readiness_data(scen)}


@app.post("/api/training/reset")
def training_reset(scenario: str, req: Request):
    """Clear a training exercise (past-storm replay only). Live operations can never be reset."""
    user = user_of(req)
    if not is_training(scenario):
        raise HTTPException(403, "live operations cannot be reset")
    n = int(q("SELECT ops.reset_training(%s) AS n", (scenario,)).n.iloc[0])  # SECURITY DEFINER function; refuses LIVE
    return {"ok": True, "work_orders_removed": n, "reset_by": user}


class Chat(BaseModel):
    scenario: str
    message: str
    history: list[dict] = []
    selected_asset_ids: list[str] = []


@app.post("/api/assistant")
def chat(body: Chat, req: Request):
    user = user_of(req)
    label = "Live forecast" if body.scenario == "LIVE" else f"Past storm training replay ({body.scenario.replace('REPLAY_', '')})"
    msg = body.message
    if body.selected_asset_ids:
        msg += f"\n\n[Context: the user has selected these assets in the list: {', '.join(body.selected_asset_ids[:50])}]"
    out = assistant.chat(body.scenario, label, user, body.history, msg)
    out["reply"] = EMOJI.sub("", out.get("reply") or "")
    return out


@app.get("/api/briefs")
def briefs(scenario: str = "LIVE"):
    d = q(f'SELECT region, brief_md, generated_at FROM "{SCHEMA}".lb_ai_briefs WHERE scenario=%s', (scenario,))
    df = risk_df(scenario)
    act = df[df.risk_tier.isin(["CRITICAL", "HIGH"])]
    if act.empty or d.empty:
        return []
    facts = act.groupby("region").agg(at_risk=("asset_id", "count"), onset=("hazard_onset_ts", "min"), end=("hazard_end_ts", "max")).reset_index()
    cust = act[act.asset_type == "FEEDER"].groupby("region").customers_served.sum().rename("customers").reset_index()
    d = d.merge(facts, on="region", how="inner").merge(cust, on="region", how="left").fillna({"customers": 0}).sort_values("at_risk", ascending=False)
    out = []
    for x in d.itertuples():
        md = EMOJI.sub("", x.brief_md or "")
        if md.strip():
            out.append({"region": x.region, "at_risk": int(x.at_risk), "customers": int(x.customers), "onset": iso(x.onset), "end": iso(x.end),
                        "decide_by": iso(x.onset - timedelta(hours=MUTUAL_AID_LEAD_H + DECISION_BUFFER_H)) if pd.notna(x.onset) else None,
                        "brief_md": md, "generated_at": iso(x.generated_at)})
    return out


@app.get("/api/timeline")
def timeline(scenario: str = "LIVE"):
    try:
        d = q(f'SELECT place_id, place_name, lat, lon, ts, hazard, condition, gust_kmh, kind FROM "{SCHEMA}".lb_hazard_timeline WHERE scenario=%s ORDER BY ts', (scenario,))
    except Exception:
        d = pd.DataFrame()
    df = risk_df(scenario)
    as_of = df.as_of_ts.dropna().min() if df.as_of_ts.notna().any() else pd.Timestamp.now(tz="UTC")
    act = df[df.risk_tier != "LOW"]
    t_end = act.hazard_end_ts.max() if act.hazard_end_ts.notna().any() else as_of + timedelta(hours=24)
    end = max(t_end, pd.to_datetime(d.ts, utc=True).max() if not d.empty else t_end) + timedelta(hours=3)
    pts = [] if d.empty else [{"place": x.place_name, "lat": num(x.lat, 4), "lon": num(x.lon, 4), "ts": iso(x.ts), "hazard": x.hazard,
                               "condition": x.condition, "gust_kmh": num(x.gust_kmh, 0), "kind": x.kind} for x in d.itertuples()]
    return {"start": iso(as_of.floor("h")), "end": iso(end.ceil("h")), "step_h": 1, "kind": "forecast" if scenario == "LIVE" else "observed", "points": pts}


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
