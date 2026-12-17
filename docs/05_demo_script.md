# Roleplay playbook: demo script, value case and objection handling

**In the room (one session):**
- **Business stakeholder:** the executive who funds the decision, for example the COO or VP Distribution Operations. Cares about the P&L, SAIDI, regulatory exposure, cost, risk and time to value.
- **Technical stakeholder:** the enterprise architect or data lead who has to live with what we built. Cares about architecture, data quality, security, integration and operability.

**Scored on:** demo setup · tell-show-tell · value at executive altitude · reading the room · professionalism under pushback.

**Shape (about 15 min plus Q&A):**

| Part | Time | Deck / screen | Purpose |
|---|---|---|---|
| 0. Setup | 1 min | Cover | Who the customer is, the problem, what they are about to see and why it matters to each of them |
| 1. Tell | 2 min | Slides 1–2 | Lead with the outcome and the buyer's numbers |
| 2. Show | 7 min | App (slide 3 as the bridge) | Four short segments, each one tell → show → land |
| 3. Tell | 3 min | Slides 4–8 | Proof, value, what each of them gets, the pilot and the ask |
| 4. Q&A | open | Slide 7 + appendix | Objections at the right altitude |

---

## 0. Setup (60 seconds, before touching the app)

> "Thank you both for the time. Laurentian Grid Co. serves 1.4 million customers across Québec and Ontario. In the last three winters, ice storms and a derecho in this region each put hundreds of thousands of customers in the dark, and the regulator has started refusing to let utilities recover storm costs when preparation was weak: Hydro One was denied C$69.4M in 2025.
>
> The forecast was available days ahead every time. What was missing was turning that forecast into action on specific assets, with crews in place before the damage.
>
> In the next 15 minutes I'll show you three things: **which assets will fail and when**, **how the storm desk acts on it in a couple of clicks**, and **what that is worth**, measured as we go. [To the exec] For you, the question is whether this is worth about C$21M per major storm. [To the architect] For you, it's whether this is something your team can run, secure and connect to your systems. I'll keep the demo tight and leave room for both."

**Say once, early:** LGC is an illustrative utility. The weather, wildfire, river and grid geography are real public data. The assets, crews and outage history are synthetic, because no customer data is allowed. *Saying it up front avoids a credibility hit later.*

---

## 1. TELL: the outcome (slides 1–2, 2 min)

- **Slide 1 headline:** "Know which grid assets will fail, and when, before the storm arrives. Then get crews there first. Conservatively that's worth about C$21M per major ice storm."
- **Proof in one line:** "Replaying the real April 2023 ice storm, our top-10% risk list contained 44% of the assets that failed. Today's condition-based ranking caught 12%."
- **Slide 2, the buyer's numbers:** 1.125M customers out at once, 23% still out after 48 h, Hydro One spent C$223M with C$69.4M denied, Eversource paid a US$28.4M penalty plus a 90 bp ROE cut.
- **Transition:** "Let me show you what that looks like on a storm desk, 60 hours before the April 2023 storm."

---

## 2. SHOW: four segments, each tell → show → land

Rule: **one sentence before** (what you are about to show), **show with few words**, **one sentence after** (what it means in their KPI). Never narrate the UI ("here is a button").

### Segment A: the situation in ten seconds (1 min)
- **Tell:** "First, what the coordinator sees when the shift starts."
- **Show:** the app opens on Live, with today's real ECCC forecast. Point at the event strip (hazard, where, starts in N h) and the readiness strip at 0%. Press **Play** on the map: the ice footprint moves hour by hour.
- **Land (exec):** "In ten seconds they know what's coming, where, and how much time is left. They're not reading a weather map and guessing."
- *(If live shows no hazard, say so. "Quiet day today, which is the point: it only asks for attention when it matters." Then go straight to B.)*

### Segment B: would it have worked? The real April 2023 storm (1.5 min)
- **Tell:** "Now the real April 2023 storm, replayed as if it had been forecast, 60 hours out."
- **Show:** Training: past storms, then Québec ice storm (2023-04-05). Point at **Outside crews**: "Request 96 outside line crews by Mon 01:00, 7 h left (including a 6 h safety buffer)", with the depot gaps behind the number. Briefly open **Model check**: 44% vs 12%.
- **Land (exec):** "Outside crews take two days to arrive. This is the decision that cost utilities the second and third day of outages, and here it comes with a deadline and the arithmetic behind it."

### Segment C: act on it and watch the value move (3 min, the centrepiece)
- **Tell:** "Now I'll ask for what a coordinator actually wants, in plain language."
- **Show:** type *"Position crews now at the 10 feeders with the most customers at risk."* While it runs (about 10 s): "It's looking up the risk scores, crew availability and drive times." The proposal card shows 10 orders and 10 crews, all arriving before the ice, plus depot warnings. "Nothing has been written yet."
- **Show:** click **Confirm**. The strip moves: crew coverage **0% → 13.4%**, **87,485 customers readied**, **~90,766 customer-hours avoided (C$381k)**, 10 of 134 crews staged.
- **Land (exec):** "That's one request and one click, and the value is measured from the actual work orders, not a slide. A coordinator does this in minutes instead of the hours it takes on spreadsheets and phone calls."
- **Optional, if time allows:** *"Clear vegetation on the 6 overdue very-high feeders at DEP-16."* It warns that DEP-16 has one free vegetation crew for six jobs and suggests borrowing. "Capacity is checked before you commit, not discovered at 3 a.m."

### Segment D: trust, control and the regulator's record (1.5 min)
- **Tell:** "You'll want to know what stops this from doing something wrong."
- **Show:** the Work orders tab: status only moves forward, the crew picker shows drive times, cancel needs a reason, export handover CSV. Mention that a crew cannot be double-booked; the database enforces it.
- **Land (exec):** "Every proposal, confirmation and change is time-stamped with who did it. That's the exact record the OEB and PURA asked for: what you knew, when, and what you did."
- **Tech aside (one line, look at the architect):** "The AI can only read and propose. Writes happen server-side after a named user confirms, with guard rails and a database constraint behind them."

### (Hold in reserve) Segment E: under the hood, if the architect asks or when you land the technical value (1–2 min)
Workspace tabs pre-opened: job DAG (ingest → pipeline → GenAI → ML → briefs → Lakebase → governance), pipeline expectations, UC lineage graph from raw to Lakebase, model `outage_risk_model@champion`, the Lakebase `ops.ai_proposals` table, and a Genie question (*"Which depots are short of line crews in the first 24 h?"*).
- **Land:** "One governed chain on one platform: no separate ETL tool, operational database or BI stack to integrate and secure."

**Bridge back to the deck:** "So: we know early, we act in a click, and every action is measured and recorded. Here's what that's worth."

---

## 3. TELL: land the value and the ask (slides 4–8, 3 min)

- **Slide 4, proof:** five real storms, with 44–80% captured against 11–20% for the baseline. "Honest caveat: the failures are simulated from real weather. The pilot replaces them with your outage history."
- **Slide 5, value:** three levers, each with a source and a haircut. **C$21M conservative, C$56M base, per 2023-scale storm.** "A C$5M/yr programme breaks even on one conservative event every four years. We don't claim a magic restoration percentage; the pilot measures it."
- **Slide 6:** what each of them gets. Exec: protect unrecoverable storm costs, SAIDI on major-event days, a prudence record. Domain owner: a ranked 24 h action list with deadlines.
- **Slide 7 (architect):** architecture, data quality, security, integration and **measured run cost: about 300 DBU/day**.
- **Slide 8, the ask:** "A 12-week pilot through one winter in shadow mode. In weeks 1–2 we connect your OMS, asset registry and crew roster exports. In weeks 3–6 we replay your own 2023 and 2025 storms. In weeks 7–12 it runs live alongside the desk. We'll measure four KPIs. Can we agree on the two storms to replay and a data owner on your side?"

**Close with one sentence for each person:**
- Exec: "If it doesn't beat your current ranking on your own storms by week 6, you stop, having spent very little."
- Architect: "Nothing new to operate: it's a bundle on the platform you already govern."

---

## 4. Reading the room: the altitude switch

**Pattern for every answer:** *Headline at the asker's altitude → the detail they need → a one-line bridge to the other person.*

- **Exec asks, then bridge to the architect:**
  "It costs about US$40 a day to run at list price, roughly US$15k a year, against C$21M at stake in one storm." *(bridge)* "[To the architect] Most of that is the LLM reading forecast text every six hours, and we can cut it by re-reading only forecasts that changed."
- **Architect asks, then bridge to the exec:**
  "Labels are synthetic, so absolute accuracy here reflects our damage function. The method is real: time split, event replay and a calendar baseline." *(bridge)* "[To the exec] Which is why week 6 of the pilot is a go/no-go on your own storms, before any real spend."

**Switching mid-answer:** when an exec question has a technical root (for example "is it safe?"), give the business answer first ("a person confirms every change, and it's recorded"), then offer the depth: "I can show [architect] exactly how that's enforced." Let the architect pull you down; don't push the exec there.

**Read the signals:** if the exec checks their phone during a technical answer, wrap up in one sentence and return to the KPI. If the architect leans in, offer Segment E.

---

## 5. Objection bank

Each answer has a **10-second version**, then **detail if pushed**. Acknowledge first ("Fair challenge"), answer, check ("Does that address it?").

### Business stakeholder: cost, risk, time to value

| Objection | 10-second answer | If pushed |
|---|---|---|
| **"What does this cost?"** | "Measured, not estimated: about 300 DBU a day, roughly US$40 a day or US$15k a year at list price, against C$21M at risk in one storm." | The figure comes from `system.billing.usage` for this build's jobs, pipeline and app (Dec 14–16, 2026), plus Lakebase at one capacity unit (estimated). About 85% is LLM extraction; hash-gating unchanged forecasts cuts it. The pilot cost is mostly people time: 2 of ours and 1–2 of yours for 12 weeks. |
| **"C$21M sounds made up."** | "Each lever cites a source and takes a deliberate haircut. The total is the conservative case, and the pilot replaces our assumptions with your data." | 0.5 day saved vs Con Edison/O&R's "2+ days" for crews to arrive; 5% fewer damage locations vs 16–48% in trimming studies; one adverse regulatory finding avoided in five events. Detail: `docs/02_early_warning_value.md`. |
| **"How long until we see value?"** | "Six weeks to a go/no-go on your own past storms; one winter to measure it live." | Weeks 1–2 data exports (no system integration needed), weeks 3–6 replay, weeks 7–12 shadow mode. This prototype went from nothing to end to end in under a week. |
| **"What's the risk if it's wrong?"** | "Low by design. A person confirms every action, and in the pilot it runs in shadow mode next to today's process." | A false alarm costs crew standby time. A miss costs the 2-day tail. The model is ranked against today's ranking on every storm, so you see where it's weaker. |
| **"Pre-staging for storms that don't come wastes money."** | "Agreed, which is why it's risk-ranked: it stages crews only where risk exceeds capacity, not for every forecast." | Standby for 10 crews for a day is a small fraction of 0.5 day of outage for the customers still out at 48 h. |
| **"Our meteorologists already do this."** | "Keep them. This turns their forecast into which assets, which depots and which crews, and records when you acted." | FERC–NERC found Texas operators "all knew from weather forecasts" in 2021. The gap was acting, not knowing. |
| **"Will the regulator accept it?"** | "It produces exactly what PURA and the OEB examined: a timestamped record of what you knew, when, and what you did." | Every order links to its proposal, the user who confirmed it and the risk score at the time, all exportable. |
| **"Why not buy this from our OMS/ADMS vendor?"** | "Your OMS is great after the outage. This is about the 48 hours before, and it uses your data on a platform you already govern." | No new silo: the same lakehouse serves Genie for analysts, ML, and the app. Work orders can flow back to your EAM. |
| **"No budget this year."** | "The pilot runs on the existing platform with public weather data. The first deliverable is a replay of your own storms, which is cheap to prove." | |
| **"Will the storm desk use it?"** | "It was designed with the coordinator persona: plain-language requests, one click to confirm, and a training mode on real storms." | Training mode lets you run drills before winter, kept apart from live and resettable. |

### Technical stakeholder: architecture, data quality, security, integration

| Objection | 10-second answer | If pushed |
|---|---|---|
| **"Walk me through the architecture."** | "One Asset Bundle: serverless Lakeflow jobs and a declarative pipeline feed Unity Catalog gold tables, then ML and GenAI, then Lakebase for the app, with Genie on top." | Bronze → silver → gold with Auto Loader and expectations; H3 spatial joins; an HGB model in UC `@champion`; `ai_query` for extraction and briefs; Lakebase synced tables plus native `ops.*` tables for writes; FastAPI app on Databricks Apps. Show Segment E. |
| **"Synthetic labels make accuracy meaningless."** | "For absolute accuracy, yes, and we say so. The method and the pipeline are real, and the same code retrains on your outage history." | Time split (train before 2023, test 2023+), event replays, calendar/condition baseline. The damage function is hidden from the model. Bronze schemas are the contract. |
| **"How do you handle data quality?"** | "Expectations on every pipeline hop, schema rescue for unexpected fields, and hard checks before anything is served." | Pipeline expectations (metrics in `evidence/02_*`); Auto Loader `rescue` mode; brief generation fails the job if a brief is empty; synthetic counts are deterministic. Station sparsity is the known weak spot (21 stations); production adds HRDPS grids. |
| **"Security: what can the AI actually do?"** | "Read and propose. It can't write. A named user confirms, and the server and the database enforce the rules." | The app runs as its own service principal: SELECT on gold; SELECT/INSERT/UPDATE but **no DELETE** in Lakebase; training reset is a narrow SECURITY DEFINER function that refuses LIVE. A unique index prevents double-booking crews. Proposals expire after 30 min. The user identity comes from Databricks Apps SSO. No secrets in code. The LLM is a workspace serving endpoint, so data stays in the platform boundary. |
| **"LLMs hallucinate."** | "They only see facts from gold tables, and the facts are stored next to the output." | Extraction uses a fixed JSON schema with an evidence quote and can only *raise* features over a deterministic regex baseline. The assistant's numbers come from tool calls; the system prompt forbids claiming writes. |
| **"How does it integrate with our OMS, EAM and GIS?"** | "Through file contracts first, APIs later: drop your exports in the bronze format and nothing downstream changes." | Bronze contracts for asset registry, crews and OMS outages. Work orders export to CSV now; next steps are a Maximo or SAP PM API push, or Lakeflow Connect for source pulls. GIS: CanVec today, your GIS layers next. |
| **"Governance and lineage?"** | "Governed tags, column comments, least-privilege grants and end-to-end lineage, all evidenced." | Tags for Domain, classification, medallion layer and Sensitivity; lineage from `system.access.table_lineage`, raw → Lakebase; model tags and alias. See `evidence/06_governance/`. |
| **"Why Lakebase and not the warehouse or our own Postgres?"** | "The app needs sub-second reads and transactional writes. Lakebase gives OLTP Postgres governed in UC, with no separate database to run." | Synced tables from gold (triggered, fine for a 6-hour cadence), and native tables for orders and audit. Trade-off: sync takes minutes, not seconds. |
| **"Does it scale to 4M customers and 100k assets?"** | "Yes. Compute is serverless and scales linearly; the limit is forecast resolution, not compute." | About 9M asset-day rows today. H3 joins and batch scoring are linear. |
| **"Drift, retraining, MLOps?"** | "It's built in: every run trains a challenger, both are backtested on the same real storms, and `@champion` only moves on a material improvement. Every decision is logged." | Gate: mean top-10% recall at least +0.02 and ROC-AUC within 0.005. In the logged runs, challengers scored 0.607 against the champion's 0.609 and were rejected, so scores stayed stable for operations. AI briefs also pass an LLM-judge groundedness gate (fails above 20% flagged). Next step: Lakehouse Monitoring on the scored table. |
| **"Data residency? We're Canadian."** | "Production deploys in a Canadian region; this prototype ran in a US sandbox with public data only." | Databricks is available in AWS ca-central-1 and Azure Canada Central. We'll confirm model-serving availability for the chosen region in week 1. |
| **"Availability during the storm itself?"** | "It's a pre-storm tool, so the critical window is 48 h before. The handover CSV is the offline fallback." | Serverless jobs retry; the app is stateless over Lakebase. Production adds an availability SLO and a runbook. |
| **"Lock-in?"** | "Open formats: Delta tables, Postgres, MLflow, Python and SQL. Everything is in the repo as code." | |

**If you don't know:** "I don't want to guess. I'll confirm that and come back to you today." Then note it.

---

## 6. Delivery and rehearsal

**Numbers card (memorise):**
- 1.125M out at once; 23% still out at 48 h.
- C$223M, with C$69.4M denied; US$28.4M penalty plus 90 bp.
- 44% vs 12% (Apr 2023); 63/11 (derecho); 47/14 (2025).
- AUC 0.86 vs 0.59.
- 96 crews by Mon 01:00, 7 h left.
- 0 → 13.4%, 87,485 customers, ~90,766 customer-hours, C$381k.
- C$21M conservative / C$56M base.
- ~300 DBU/day, ~US$15k/yr.
- 12 weeks, go/no-go at week 6.

**Do:**
- Lead every section with the outcome.
- Name the KPI after every show.
- Look at the person who asked.
- Pause after the confirm click and let the numbers land.
- Say the caveat (synthetic labels) yourself, before they do.

**Don't:**
- Tour the features.
- Read the screen.
- Say "basically", "just", or "simply".
- Argue with an objection. Acknowledge, answer, check.
- Overclaim: no "X% faster restoration".

**Pre-session checklist (15 min before):**
1. On VPN or an allowed network: the workspace has an IP access list. Check that `databricks -p ct-demo current-user me` works.
2. Open the app, then switch to the April 2023 training storm and confirm it's **reset to 0%**. If not, click "Reset this exercise".
3. Warm up: send one throwaway assistant question in another training storm (the first LLM call is slower), then reset that storm too.
4. Check today's Live state so the Segment A line is accurate.
5. Pre-open workspace tabs for Segment E: job run, pipeline graph, lineage, model, Lakebase, Genie.
6. Deck PDF open on slide 1. Backup: `evidence/07_app/app_smoke_test.log` and screenshots, in case the app is slow.

**Rehearsal plan:**
- Run 1: time the whole flow (target ≤ 15 min).
- Run 2: have someone fire three business and three technical objections from the bank mid-demo, and practise the altitude switch.
- Run 3: rehearse a failure (the assistant takes 20 s), and fill with the tell line: "it's checking crews and drive times; in production this streams."
