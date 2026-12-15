"""Storm desk assistant: a tool-using LLM agent over the app's own data plus Genie.

Safety model (human in the loop):
  * The agent can READ (situation, asset search, crew availability, Genie) and PROPOSE changes.
  * Every change is a *proposal* stored in ops.ai_proposals with an impact preview. Nothing is written
    to ops.work_orders until a named user clicks Confirm. Proposals expire after 30 minutes.
  * Guard rails, enforced server-side whatever the model says: unknown assets are dropped; LOW-risk assets are dropped
    unless explicitly allowed; duplicates of open orders are skipped; at most 50 assets per proposal; crew
    assignment respects crew type and busy status.
"""
import json
import math
import os
import uuid
from datetime import timedelta

import pandas as pd

LLM = os.getenv("LLM_ENDPOINT", "databricks-claude-sonnet-5-5")
MAX_STEPS = 6
MAX_ASSETS = 50
PROPOSAL_TTL_MIN = 30

# Planning factors: share of an asset's expected customer outage hours avoided when the action is in place before onset.
# Tied to the value evidence (docs/02_early_warning_value.md) and deliberately conservative. Shown in the UI as assumptions.
EFFECT = {"PRE_STAGE_CREW": 0.30,    # crew on site before onset removes travel and queue time from restoration
          "VEGETATION_CLEAR": 0.30,  # targeted trimming: 16-48% fewer storm outages (UConn/Eversource); low end used
          "PROTECT_ASSET": 0.25,     # sandbagging, switching, de-energising ahead of flood or fire
          "PATROL": 0.10,            # early detection shortens fault location
          "INSPECT": 0.10,
          "MUTUAL_AID_REQUEST": 0.0}
CREW_FOR = {"PRE_STAGE_CREW": "LINE", "PROTECT_ASSET": "LINE", "VEGETATION_CLEAR": "VEGETATION", "PATROL": "INSPECTION", "INSPECT": "INSPECTION"}
VOLL_CAD_PER_KWH = 4.20  # conservative (LBNL ICE 2.2 residential, 8 h), 1 kWh per customer-hour
ACTION_LABEL = {"PRE_STAGE_CREW": "Position crew", "PATROL": "Patrol", "VEGETATION_CLEAR": "Clear vegetation",
                "INSPECT": "Inspect", "PROTECT_ASSET": "Protect asset"}

SYSTEM = """You are the storm desk assistant inside "Storm Readiness", the operations app of Laurentian Grid Co. (LGC), an electric
utility in Quebec and Ontario. Users are storm desk coordinators, depot supervisors and the operations director.
Current scenario: {scenario_label}. Data as of {as_of} (Eastern time). {situation_line}

How to work:
- Be brief and operational. Plain language, Eastern times, no emojis, no marketing. Use short markdown (bullets, bold for numbers).
- For questions about the current situation, assets, depots or crews, use the tools get_situation, find_assets, crew_availability.
- For history, trends, past storms, model performance or anything else analytical, use ask_genie.
- To create work orders, ALWAYS call propose_work_orders; set assign_crews=true when the user wants crews positioned or work started, so creation
  and crew assignment are confirmed together. To assign crews to existing approved orders, call propose_crew_assignments.
  You cannot write anything yourself: proposals are shown to the user with an impact preview and a Confirm button.
  Never say an order was created or a crew assigned. Say it is proposed and awaiting confirmation.
- Prefer actions on the highest expected-customer-hours assets that the hazard reaches soonest. Respect crew types:
  line crews position or protect, vegetation crews clear, inspection crews patrol or inspect.
- If outside crews would arrive after the hazard starts, say so, and suggest moving local crews from depots that are not affected.
- When you propose, explain in one or two sentences why these assets, and quote the preview's impact numbers.
"""

TOOLS = [
    {"type": "function", "function": {"name": "get_situation", "description": "Current event, outside-crew decision and depot readiness for the active scenario.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "find_assets", "description": "Search at-risk assets in the active scenario. Returns rows sorted by expected customer outage hours unless sort is given.",
        "parameters": {"type": "object", "properties": {
            "depot_id": {"type": "string", "description": "e.g. DEP-19"},
            "region_contains": {"type": "string"},
            "tiers": {"type": "array", "items": {"type": "string", "enum": ["very_high", "high", "watch"]}},
            "asset_class": {"type": "string", "enum": ["feeder", "backbone", "all"]},
            "trim_overdue": {"type": "boolean"},
            "without_open_work_order": {"type": "boolean"},
            "onset_within_hours": {"type": "number"},
            "sort": {"type": "string", "enum": ["impact", "onset", "probability", "customers"]},
            "limit": {"type": "integer"}}}}},
    {"type": "function", "function": {"name": "crew_availability", "description": "Crews at a depot (or all affected depots) with free/busy status, by type.",
        "parameters": {"type": "object", "properties": {"depot_id": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "ask_genie", "description": "Ask the Genie data analyst a natural-language question over the governed gold tables (history, backtests, past storms, aggregates).",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
    {"type": "function", "function": {"name": "propose_work_orders", "description": "Prepare (not create) work orders for user confirmation, with impact preview.",
        "parameters": {"type": "object", "properties": {
            "asset_ids": {"type": "array", "items": {"type": "string"}},
            "action": {"type": "string", "enum": ["PRE_STAGE_CREW", "VEGETATION_CLEAR", "PATROL", "INSPECT", "PROTECT_ASSET"]},
            "note": {"type": "string"},
            "assign_crews": {"type": "boolean", "description": "Also plan crews for these new orders in the same proposal (one confirmation). Default true when the user wants crews in place."}},
            "required": ["asset_ids", "action"]}}},
    {"type": "function", "function": {"name": "propose_crew_assignments", "description": "Prepare (not apply) crew assignments for open approved work orders, matching crew type, preferring the asset's own depot then the nearest depot with free crews.",
        "parameters": {"type": "object", "properties": {"depot_id": {"type": "string"}, "work_order_ids": {"type": "array", "items": {"type": "string"}}}}}},
]


class Assistant:
    def __init__(self, w, q, ex, risk_df, overview_fn, depot_names, iso, display_name, genie_space_id):
        self.w, self.q, self.ex, self.risk_df, self.overview_fn = w, q, ex, risk_df, overview_fn
        self.depot_names, self.iso, self.display_name, self.genie = depot_names, iso, display_name, genie_space_id

    # ───────────── tools ─────────────
    def _assets(self, scenario):
        df = self.risk_df(scenario)
        wo = self.q("SELECT asset_id, status, action_type FROM ops.work_orders WHERE scenario=%s AND status NOT IN ('COMPLETED','CANCELLED')", (scenario,))
        open_assets = set(wo.asset_id) if not wo.empty else set()
        df["has_open_wo"] = df.asset_id.isin(open_assets)
        return df

    def t_get_situation(self, scenario):
        o = self.overview_fn(scenario)
        return {"as_of": o["as_of"], "event": o["event"], "outside_crews": {k: v for k, v in o["outside_crews"].items() if k != "spare_at_unaffected_depots"}
                | {"spare_at_unaffected_depots": o["outside_crews"]["spare_at_unaffected_depots"][:5]},
                "depots": [{k: d[k] for k in ["depot_id", "town", "assets", "very_high", "customers", "line_crews_needed", "line_crews_available",
                                              "shortfall", "first_onset", "max_drive_h", "work_orders_open"]} for d in o["depots"][:12]]}

    def t_find_assets(self, scenario, depot_id=None, region_contains=None, tiers=None, asset_class="feeder", trim_overdue=None,
                      without_open_work_order=None, onset_within_hours=None, sort="impact", limit=15):
        df = self._assets(scenario)
        tiers = tiers or ["very_high", "high"]
        tmap = {"very_high": "CRITICAL", "high": "HIGH", "watch": "ELEVATED"}
        df = df[df.risk_tier.isin([tmap[t] for t in tiers if t in tmap])]
        if depot_id:
            df = df[df.depot_id == depot_id]
        if region_contains:
            df = df[df.region.fillna("").str.contains(region_contains, case=False)]
        if asset_class == "feeder":
            df = df[df.asset_type == "FEEDER"]
        elif asset_class == "backbone":
            df = df[df.asset_type != "FEEDER"]
        if trim_overdue:
            df = df[df.days_since_trim > 1095]
        if without_open_work_order:
            df = df[~df.has_open_wo]
        if onset_within_hours is not None:
            df = df[df.hours_to_onset <= onset_within_hours]
        key = {"impact": "expected_customer_hours", "onset": "hazard_onset_ts", "probability": "risk_probability", "customers": "customers_served"}.get(sort, "expected_customer_hours")
        df = df.sort_values(key, ascending=(sort == "onset")).head(max(1, min(int(limit or 15), MAX_ASSETS)))
        return {"count": int(len(df)), "assets": [{"asset_id": r.asset_id, "name": self.display_name(r["name"], r.asset_type, r.asset_id), "depot_id": r.depot_id,
                 "tier": r.risk_tier, "outage_chance": round(float(r.risk_probability), 2), "hazard": r.dominant_hazard, "onset": self.iso(r.hazard_onset_ts),
                 "customers": int(r.customers_served or 0), "expected_customer_hours": round(float(r.expected_customer_hours or 0)),
                 "drive_h": float(r.crew_travel_h) if pd.notna(r.crew_travel_h) else None,
                 "days_since_trim": int(r.days_since_trim) if pd.notna(r.days_since_trim) else None, "has_open_work_order": bool(r.has_open_wo)}
                for _, r in df.iterrows()]}

    def _crews(self, scenario):
        c = self.q(f'SELECT crew_id, depot_id, crew_type, home_lat, home_lon FROM "{os.getenv("UC_SCHEMA", "grid_assurance")}".lb_crews')
        busy = self.q("SELECT crew_id FROM ops.work_orders WHERE scenario=%s AND crew_id IS NOT NULL AND status IN ('ASSIGNED','IN_PROGRESS')", (scenario,))
        c["busy"] = c.crew_id.isin(set(busy.crew_id) if not busy.empty else set())
        return c

    def t_crew_availability(self, scenario, depot_id=None):
        c = self._crews(scenario)
        if depot_id:
            c = c[c.depot_id == depot_id]
        else:
            deps = {d["depot_id"] for d in self.overview_fn(scenario)["depots"]}
            c = c[c.depot_id.isin(deps)]
        g = c.groupby(["depot_id", "crew_type"]).agg(total=("crew_id", "count"), free=("busy", lambda s: int((~s).sum()))).reset_index()
        names = self.depot_names()
        return [{"depot_id": r.depot_id, "town": names.get(r.depot_id, r.depot_id), "crew_type": r.crew_type, "total": int(r.total), "free": int(r.free)} for r in g.itertuples()]

    def t_ask_genie(self, question):
        if not self.genie:
            return {"error": "Genie not configured"}
        msg = self.w.genie.start_conversation_and_wait(self.genie, question)
        out = {"answer": None, "columns": [], "rows": [], "sql": None}
        for a in msg.attachments or []:
            if a.text:
                out["answer"] = a.text.content
            if a.query:
                out["answer"] = out["answer"] or a.query.description
                out["sql"] = a.query.query
                res = self.w.genie.get_message_attachment_query_result(self.genie, msg.conversation_id, msg.id, a.attachment_id)
                sr = res.statement_response
                if sr and sr.manifest:
                    out["columns"] = [c.name for c in sr.manifest.schema.columns]
                    out["rows"] = (sr.result.data_array or [])[:25] if sr.result else []
        return out

    # ───────────── impact model (shared with the readiness panel) ─────────────
    @staticmethod
    def protected_ch(row, action):
        return float(row.expected_customer_hours or 0) * EFFECT.get(action, 0)

    def _plan_crews(self, scenario, rows, action):
        """Virtual crew plan for new orders: right crew type, free, own depot first then nearest."""
        crews = self._crews(scenario)
        free = crews[(crews.crew_type == CREW_FOR.get(action, "LINE")) & ~crews.busy].copy()
        used, plan = set(), {}
        for aid in rows.sort_values("expected_customer_hours", ascending=False).index:
            a = rows.loc[aid]
            cand = free[~free.crew_id.isin(used)].copy()
            if cand.empty:
                continue
            cand["km"] = cand.apply(lambda c: _km(a.lat, a.lon, c.home_lat, c.home_lon), axis=1)
            cand["own"] = cand.depot_id == a.depot_id
            b = cand.sort_values(["own", "km"], ascending=[False, True]).iloc[0]
            used.add(b.crew_id)
            dh = round(0.5 + b.km * 1.3 / 60, 1)
            plan[aid] = {"crew_id": b.crew_id, "crew_depot": b.depot_id, "from_other_depot": bool(b.depot_id != a.depot_id), "drive_h": dh,
                         "arrives_before_onset": bool(pd.notna(a.hours_to_onset) and dh < a.hours_to_onset)}
        return plan

    def t_propose_work_orders(self, scenario, user, prompt, asset_ids, action, note="", assign_crews=False):
        df = self._assets(scenario).set_index("asset_id")
        ids = [a for a in dict.fromkeys(asset_ids or []) if a in df.index][:MAX_ASSETS]
        dropped = [a for a in (asset_ids or []) if a not in df.index]
        low = [a for a in ids if df.loc[a, "risk_tier"] == "LOW"]
        ids = [a for a in ids if a not in low]
        dup = self.q("SELECT asset_id FROM ops.work_orders WHERE scenario=%s AND action_type=%s AND status NOT IN ('COMPLETED','CANCELLED')", (scenario, action))
        dups = [a for a in ids if not dup.empty and a in set(dup.asset_id)]
        ids = [a for a in ids if a not in dups]
        if not ids:
            return {"error": "No eligible assets", "dropped_unknown": dropped, "dropped_low_risk": low, "skipped_existing": dups}
        rows = df.loc[ids]
        crew_type = CREW_FOR.get(action, "LINE")
        crews = self._crews(scenario)
        need = rows.groupby("depot_id").size().to_dict()
        free = crews[(crews.crew_type == crew_type) & ~crews.busy].groupby("depot_id").size().to_dict()
        cap = [{"depot_id": d, "town": self.depot_names().get(d, d), "orders": int(n), f"free_{crew_type.lower()}_crews": int(free.get(d, 0)),
                "short": int(max(0, n - free.get(d, 0)))} for d, n in need.items()]
        late = [a for a in ids if pd.notna(rows.loc[a, "hours_to_onset"]) and pd.notna(rows.loc[a, "crew_travel_h"]) and rows.loc[a, "crew_travel_h"] >= rows.loc[a, "hours_to_onset"]]
        prot = sum(self.protected_ch(rows.loc[a], action) for a in ids)
        impact = {"assets": len(ids), "customers": int(rows.customers_served.sum()), "expected_customer_hours": round(float(rows.expected_customer_hours.sum())),
                  "customer_hours_protected": round(prot), "cost_avoided_cad": round(prot * VOLL_CAD_PER_KWH),
                  "effectiveness_assumed": EFFECT.get(action, 0), "crew_type": crew_type, "capacity": cap,
                  "cannot_reach_before_onset": late, "earliest_onset": self.iso(rows.hazard_onset_ts.min())}
        items = [{"asset_id": a, "name": self.display_name(rows.loc[a, "name"], rows.loc[a, "asset_type"], a), "depot_id": rows.loc[a, "depot_id"],
                  "tier": rows.loc[a, "risk_tier"], "outage_chance": round(float(rows.loc[a, "risk_probability"]), 2), "onset": self.iso(rows.loc[a, "hazard_onset_ts"]),
                  "customers": int(rows.loc[a, "customers_served"] or 0), "eh": round(float(rows.loc[a, "expected_customer_hours"] or 0)),
                  "protected_ch": round(self.protected_ch(rows.loc[a], action))} for a in ids]
        plan = self._plan_crews(scenario, rows, action) if assign_crews else {}
        for it in items:
            if it["asset_id"] in plan:
                it["crew"] = plan[it["asset_id"]]
        if assign_crews:
            impact["crews_planned"] = len(plan)
            impact["crews_borrowed"] = sum(p["from_other_depot"] for p in plan.values())
            impact["crews_arrive_before_onset"] = sum(p["arrives_before_onset"] for p in plan.values())
            impact["without_free_crew"] = len(ids) - len(plan)
        pid = f"P-{uuid.uuid4().hex[:8].upper()}"
        payload = {"action": action, "action_label": ACTION_LABEL.get(action, action), "note": note or "", "items": items, "crew_plan": plan,
                   "skipped_existing": dups, "dropped_unknown": dropped, "dropped_low_risk": low}
        self.ex("INSERT INTO ops.ai_proposals (proposal_id, scenario, kind, requested_by, prompt, payload, impact) VALUES (%s,%s,'CREATE_WORK_ORDERS',%s,%s,%s,%s)",
                (pid, scenario, user, prompt, json.dumps(payload), json.dumps(impact)))
        return {"proposal_id": pid, "kind": "CREATE_WORK_ORDERS", **payload, "impact": impact}

    def t_propose_crew_assignments(self, scenario, user, prompt, depot_id=None, work_order_ids=None):
        wo = self.q("SELECT work_order_id, asset_id, depot_id, action_type FROM ops.work_orders WHERE scenario=%s AND status='APPROVED' AND crew_id IS NULL", (scenario,))
        if depot_id:
            wo = wo[wo.depot_id == depot_id]
        if work_order_ids:
            wo = wo[wo.work_order_id.isin(work_order_ids)]
        if wo.empty:
            return {"error": "No approved, unassigned work orders match"}
        df = self._assets(scenario).set_index("asset_id")
        wo = wo[wo.asset_id.isin(df.index)].copy()
        wo["prio"] = wo.asset_id.map(df.expected_customer_hours)
        wo = wo.sort_values("prio", ascending=False).head(MAX_ASSETS)
        crews = self._crews(scenario)
        free = crews[~crews.busy].copy()
        used, pairs, unassigned = set(), [], []
        for r in wo.itertuples():
            ctype = CREW_FOR.get(r.action_type, "LINE")
            a = df.loc[r.asset_id]
            cand = free[(free.crew_type == ctype) & ~free.crew_id.isin(used)].copy()
            if cand.empty:
                unassigned.append(r.work_order_id)
                continue
            cand["km"] = cand.apply(lambda c: _km(a.lat, a.lon, c.home_lat, c.home_lon), axis=1)
            cand["own"] = cand.depot_id == r.depot_id
            best = cand.sort_values(["own", "km"], ascending=[False, True]).iloc[0]
            drive_h = round(0.5 + best.km * 1.3 / 60, 1)
            used.add(best.crew_id)
            pairs.append({"work_order_id": r.work_order_id, "asset_id": r.asset_id, "asset": self.display_name(a["name"], a.asset_type, r.asset_id),
                          "crew_id": best.crew_id, "crew_depot": best.depot_id, "from_other_depot": bool(best.depot_id != r.depot_id),
                          "drive_h": drive_h, "onset": self.iso(a.hazard_onset_ts),
                          "arrives_before_onset": bool(pd.notna(a.hours_to_onset) and drive_h < a.hours_to_onset),
                          "protected_ch": round(self.protected_ch(a, r.action_type))})
        prot = sum(p["protected_ch"] for p in pairs)
        impact = {"assignments": len(pairs), "unassigned_no_free_crew": unassigned, "borrowed_from_other_depots": sum(p["from_other_depot"] for p in pairs),
                  "arrive_before_onset": sum(p["arrives_before_onset"] for p in pairs), "customer_hours_protected": round(prot),
                  "cost_avoided_cad": round(prot * VOLL_CAD_PER_KWH)}
        pid = f"P-{uuid.uuid4().hex[:8].upper()}"
        payload = {"pairs": pairs}
        self.ex("INSERT INTO ops.ai_proposals (proposal_id, scenario, kind, requested_by, prompt, payload, impact) VALUES (%s,%s,'ASSIGN_CREWS',%s,%s,%s,%s)",
                (pid, scenario, user, prompt, json.dumps(payload), json.dumps(impact)))
        return {"proposal_id": pid, "kind": "ASSIGN_CREWS", **payload, "impact": impact}

    # ───────────── agent loop ─────────────
    def chat(self, scenario, scenario_label, user, history, message):
        o = self.overview_fn(scenario)
        e = o["event"]
        sit = (f"Hazard: {e['hazard'] or 'none'}; first asset affected {e['onset']}; {e['assets_at_risk']} assets at risk "
               f"({e['very_high']} very high); outside-crew state: {o['outside_crews']['state']}, shortfall {o['outside_crews']['shortfall']}.")
        msgs = [{"role": "system", "content": SYSTEM.format(scenario_label=scenario_label, as_of=o["as_of"], situation_line=sit)}]
        for h in (history or [])[-8:]:
            if h.get("role") in ("user", "assistant") and h.get("content"):
                msgs.append({"role": h["role"], "content": str(h["content"])[:4000]})
        msgs.append({"role": "user", "content": message})
        trace, proposal, tables = [], None, []
        for _ in range(MAX_STEPS):
            r = self.w.api_client.do("POST", f"/serving-endpoints/{LLM}/invocations",
                                     body={"messages": msgs, "tools": TOOLS, "max_tokens": 2500})
            m = r["choices"][0]["message"]
            calls = m.get("tool_calls") or []
            if not calls:
                return {"reply": _text(m.get("content")), "trace": trace, "proposal": proposal, "tables": tables}
            msgs.append({"role": "assistant", "content": _text(m.get("content")), "tool_calls": calls})
            for c in calls:
                name, args = c["function"]["name"], json.loads(c["function"].get("arguments") or "{}")
                try:
                    if name == "get_situation":
                        out = self.t_get_situation(scenario); label = "Read the situation"
                    elif name == "find_assets":
                        out = self.t_find_assets(scenario, **args); label = f"Found {out['count']} assets"
                        tables.append({"title": "Assets found", "kind": "assets", "rows": out["assets"]})
                    elif name == "crew_availability":
                        out = self.t_crew_availability(scenario, **args); label = "Checked crew availability"
                    elif name == "ask_genie":
                        out = self.t_ask_genie(args.get("question", message)); label = "Asked Genie"
                        if out.get("columns"):
                            tables.append({"title": "Genie result", "kind": "genie", "columns": out["columns"], "rows": out["rows"], "sql": out.get("sql")})
                    elif name == "propose_work_orders":
                        out = self.t_propose_work_orders(scenario, user, message, **args)
                        label = "Prepared work orders" + (" and crews" if args.get("assign_crews") else "") + " for your confirmation"
                        if "proposal_id" in out:
                            proposal = out
                    elif name == "propose_crew_assignments":
                        out = self.t_propose_crew_assignments(scenario, user, message, **args); label = "Prepared crew assignments for your confirmation"
                        if "proposal_id" in out:
                            proposal = out
                    else:
                        out, label = {"error": "unknown tool"}, name
                except Exception as ex_:  # tool errors go back to the model, not to the user as a crash
                    out, label = {"error": str(ex_)[:300]}, f"{name} failed"
                trace.append(label)
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out, default=str)[:12000]})
        return {"reply": "I could not finish that in the allowed steps. Try a narrower request.", "trace": trace, "proposal": proposal, "tables": tables}


def _text(content):
    """Model content may be a string or a list of content blocks; return plain text."""
    if content is None:
        return ""
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def _km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))
