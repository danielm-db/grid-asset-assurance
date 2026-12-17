---
title: "Storm Readiness: act on the storm before it hits"
subtitle: "Grid Asset Assurance & Risk Evaluator · Laurentian Grid Co. (illustrative utility) · built on Databricks"
---

# 1 · The outcome

**Know which grid assets will fail, and when, before the storm arrives. Then get crews there first.**

- **~C$21M avoided per major ice storm, conservatively** (C$56M base case), through three levers: crews arriving earlier, clearing the riskiest lines first, and lower regulatory exposure.
- **Proven on real Canadian storms.** Replaying the actual weather of the April 2023 Québec ice storm, the tool's top-10% risk list contained **44% of the assets that failed**, against **12%** for today's condition-based ranking. For the 2022 derecho the figures were **63% vs 11%**, and for the 2025 Ontario ice storm **47% vs 14%**.
- **Ahead of the deadline.** 60 h before the April 2023 storm, the tool said: *"Request 96 outside line crews by Mon 01:00, 7 h left"* (including a 6 h safety buffer).
- **One governed platform** from raw Environment Canada data to a crew work order, built on Lakeflow, Unity Catalog, ML/GenAI, Lakebase, Genie and Databricks Apps.

> Laurentian Grid Co. (LGC) is fictional. Its 1,782 assets, 1.4M customers, 153 crews and outage history are synthetic, placed on real NRCan grid geography. All weather, wildfire, river and alert data, and all industry figures, are real and cited.

---

# 2 · The problem, in the buyer's numbers

| Event | Customers out | Restoration | Cost |
|---|---|---|---|
| Apr 2023 Québec ice storm | **1.125M at once** | 23% still out after 48 h | ~115,000 line-worker hours |
| Mar 2025 Ontario ice storm (Hydro One) | >600k cumulative | Last outage closed May 8 | **C$223M**; **C$69.4M of recovery denied** by the OEB |
| May 2022 derecho (Hydro One) | ~780k | ~10 days to 90% | C$92.7M, **2× the storm budget** |
| Hurricane Fiona (NS Power) | ~415k (80%) | 16 days to the last customer | C$115M utility cost; C$846M insured |

**Why it keeps happening: the warning exists, but nobody acts on it at asset level.**
- FERC–NERC on the 2021 Texas freeze: grid operators *"all knew from weather forecasts … that an arctic cold front was expected."*
- Con Edison / O&R (2023): outside crews *"take two or more days to drive … with some crews arriving days after the event."*
- Connecticut PURA on Eversource (Isaias) found a failure *"to secure adequate resources in a timely manner"*. The result was a **US$28.4M penalty plus a 90 bp ROE cut**.

---

# 3 · What the storm desk gets: an assistant that acts, with value you can see

**Tell it what you need. It plans the work. You confirm. Readiness goes up.**
1. *"Position crews now at the 10 feeders with the most customers at risk."* The assistant finds the assets, checks crews and drive times, and returns **one plan**: 10 work orders and 10 crews, all arriving before the ice, with depot capacity warnings.
2. **One click to confirm.** Nothing is written before that, and every proposal and decision is audited.
3. **Value updates on screen** after every action. In the April 2023 storm drill: crew coverage before the hazard **0% → 13.4%**, **87,485 customers readied**, **~90,766 customer-hours of outage avoided (C$381k)**, 10 of 134 crews staged.
4. **Around the assistant:**
   - a map with a time slider that plays the storm hour by hour;
   - the outside-crew decision (request by when, how many, why);
   - depot readiness;
   - a prioritised asset list and work orders with crew assignment, unassign and handover export.
5. **Training mode:** practise on real past storms, kept apart from live and resettable.

---

# 4 · Proof: replaying real Canadian storms

Each replay treats the weather that was observed as if it had been forecast. The baseline is today's approach: ranking assets by vegetation and condition, with no weather.

| Real storm (date) | Assets failed | In the tool's top 10% | In the baseline's top 10% | Outage hours covered by the tool's top 10% |
|---|---|---|---|---|
| Toronto ice storm (2013-12-22) | 77 | **51%** | 13% | 59% |
| Derecho, ON/QC (2022-05-21) | 114 | **63%** | 11% | 74% |
| Québec ice storm (2023-04-05) | 131 | **44%** | 12% | 42% |
| Québec wildfires (2023-06-03) | 10 | **80%** | 20% | 88% |
| Ontario ice storm (2025-03-30) | 161 | **47%** | 14% | 52% |

Model on unseen 2023–2026 data: ROC-AUC **0.86**, against 0.59 for the baseline. Failures here come from a simulated outage history driven by real weather, calibrated to SAIFI 1.1–2.0 and SAIDI 8–23 h/yr. **The pilot replaces this with LGC's real outage history.**

---

# 5 · Value: why knowing early is worth money

| Lever | What changes | Conservative assumption (evidence) | Per 2023-scale storm |
|---|---|---|---|
| **Crews arriving earlier** | Outside crews requested and staged 24–48 h sooner | 0.5 day saved for the 23% of customers still out at 48 h (industry estimate: "2+ days") | **C$12.8M** |
| **Clearing the riskiest lines first** | Patrol and clear the top-ranked corridors before the storm | 5% fewer damage locations (trimming studies: 16–48%) | **C$2.5–11.2M** |
| **Lower regulatory exposure** | Timestamped record of what was known and done in the first 48 h | Avoid one adverse finding in five events (US$28.4M; C$69.4M) | **C$6–14M** |
| **Total** | | | **~C$21M conservative · ~C$56M base** |

- **Payback:** a C$5M/yr programme breaks even on one conservative event every four years. Published infrastructure-mitigation benefit-cost ratios are around **4:1** (NIBS 2019; Global Commission on Adaptation 2019).
- **What we don't claim:** no study isolates "tool → X% faster restoration." The pilot measures it directly (slide 8).

---

# 6 · What each leader gets

**Executive sponsor (COO / CFO / VP Operations)**
- **Protect the P&L from unrecoverable storm costs.** Regulators now ask whether you were *prepared*, not just whether costs were *incurred*.
- **Lower SAIDI on major-event days:** about 3M customer-hours avoided per 2023-scale storm in the conservative case.
- **Defensible record.** Every score, brief and work order traces back to its source data and to the person who confirmed it.

**Domain owner (Director, Distribution Operations / Vegetation / Asset Management)**
- **A ranked list of what to do in the next 24 h**, with a deadline on each action, not a weather map.
- **An outside-crew call in seconds:** request by when, how many, or "too late, move these local crews".
- **Vegetation budget aimed at risk**, and self-serve answers with Genie (*"Which depots are short of line crews tonight?"*).

---

# 7 · For the architect and data lead: what you would run

| Concern | How it is built |
|---|---|
| **Architecture** | One Asset Bundle: serverless Lakeflow jobs and a declarative pipeline → Unity Catalog gold → ML + `ai_query` → Lakebase → Databricks App and Genie. No clusters or separate databases to run; one command redeploys. |
| **Data quality** | Expectations on every pipeline hop, Auto Loader schema rescue, the job fails if a brief is empty, deterministic synthetic loads, and a backtest gate before promoting `@champion`. |
| **Security** | The AI reads and proposes only; writes need a named user's confirmation. The app's service principal has no DELETE; the training reset is a narrow function that refuses LIVE; a database constraint blocks double-booking crews. No secrets in code. |
| **Governance** | Governed tags (Domain, classification, medallion layer, Sensitivity), column comments, least-privilege grants, lineage from raw data to Lakebase, and a UC-registered model with an alias. |
| **Integration** | Bronze file contracts for the OMS, asset registry, GIS and crew roster: swap the source and nothing downstream changes. Work orders export to CSV today, with an EAM API (Maximo / SAP PM) next. |
| **Run cost (measured)** | **about 300 DBU/day: roughly US$40/day, or US$15k/yr, at list price**: jobs, pipeline, app and LLM measured in `system.billing.usage`, plus Lakebase at 1 capacity unit (estimated). 85% of the DBUs are LLM forecast extraction every 6 h; re-reading only changed forecasts cuts that. |

---

# 8 · Pilot: 12 weeks, one winter, go/no-go at week 6

| Weeks | What happens | What you see |
|---|---|---|
| 1–2 | Connect OMS, asset registry and crew roster **exports** to the bronze contracts. Deploy in a Canadian region | Your grid in the app |
| 3–6 | Retrain on 5 years of real outages and replay your own 2023 and 2025 storms | **Go/no-go:** beats your condition ranking on your storms |
| 7–12 | Shadow mode next to the storm desk, with training drills before winter | The four KPIs below, measured live |

| KPI | Measured from | Target |
|---|---|---|
| Hours from risk alert to crew assigned | Lakebase work-order events | < 6 h |
| Very-high-risk assets patrolled or cleared before the hazard | Work-order time vs hazard start | > 60% |
| Top-10% capture on the next real storm | Model check | > 2× condition ranking |
| Customer-hours vs comparable past storms | LGC outage system | −5% |

**The ask:** agree on the two storms to replay and name a data owner on your side.

---

# 9 · How I built it: AI as a force multiplier

**One builder, about three days, with Claude Code (CLI coding agent) as pair-builder.** I set direction and made the calls; the agent researched, coded, deployed, tested in a browser, and reviewed.

| Moment | What the AI did | What changed |
|---|---|---|
| Value research | 3 sub-agents in parallel on outage costs, open-data checks and early-warning evidence, then re-verified the primary PDFs | The lever model behind C$21M, in minutes instead of days |
| API probing | Found freezing rain only at 21 staffed stations, a filter that silently returned nothing, and a wildfire service down (502) | Station-based hazard footprints and archive files, decided before writing code |
| Calibration | Flagged my first simulation as impossible (SAIDI 67–226 h/yr vs about 8 in Canada) | Fixed the double counting; recalibrated to SAIDI 8–23 h |
| Independent review | Persona agents plus 2 judge agents: "not pilot-ready" | Rebuilt as an assistant that proposes and a person who confirms; database guard rails |
| AI checks AI | LLM-judge groundedness gate on 161 briefs failed: the model invented deadlines | Deadlines computed in code; flagged briefs 106 → 13, invented numbers → 0 |

**Mine, not the AI's:** the use case, the conservative haircuts, human confirmation for every write, and no sales content or emojis in the operator app.
55 prompts · 8 sub-agents · 237 shell commands · 42 bundle deploys. Full log: `evidence/00_build_process/`.

---

# Appendix · Architecture

```
Public data (real): ECCC hourly obs, forecasts, alerts · NRCan wildfire hotspots · Water Survey gauges · NRCan grid geometry
Synthetic LGC systems: asset registry, depots/crews, outage history (simulated from real hazards)
   → Lakeflow Job + Declarative Pipeline (Auto Loader; bronze → silver → gold; expectations; H3 spatial joins)
   → Unity Catalog (governed tags, column comments, least-privilege grants, lineage, model registry @champion)
   → ML (gradient-boosted outage model, time split, real-storm backtests) + GenAI (ai_query hazard extraction, grounded briefs)
   → Lakebase Postgres (synced risk, briefs, crews and hourly hazard timeline; native work orders and audit trail)
   → Genie space (8 gold tables) · Databricks App (FastAPI + web UI: map with time slider, crew decision, depots, work orders)
Refreshed every 6 h (05/11/17/23 ET) by one scheduled job.
```

**Sources:** ECCC MSC GeoMet · NRCan CWFIS, CanVec · LBNL ICE 2.2 · AESO/Brattle 2024 · Con Edison/O&R 2023 Climate Change Resilience Plan · FERC–NERC 2021 · PURA Docket 20-08-03 · OEB EB-2025-0030 · Global Commission on Adaptation 2019 · Canadian Climate Institute 2022 · public releases from Hydro-Québec, Hydro One, NS Power and Toronto Hydro. Full list: `docs/sources.md`.
