---
title: "Storm Readiness: act on the storm before it hits"
subtitle: "Grid Asset Assurance & Risk Evaluator · Laurentian Grid Co. (illustrative utility) · built on Databricks"
---

# 1 · The outcome

**Know which grid assets will fail, and when, before the storm arrives. Then get crews there first.**

- **~C$21M avoided per major ice storm, conservatively** (C$56M base case), through three levers: crews arriving earlier, clearing the riskiest lines first, and lower regulatory exposure.
- **Proven on real Canadian storms.** Replaying the actual weather of the April 2023 Québec ice storm, the tool's top-10% risk list contained **44% of the assets that failed**, against **12%** for today's condition-based ranking. For the 2022 derecho the figures were **63% vs 11%**, and for the 2025 Ontario ice storm **47% vs 14%**.
- **Ahead of the deadline.** 60 h before the April 2023 storm, the tool said: *"Request 96 outside line crews by Mon 07:00, 13 h left."*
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

# 3 · What the storm desk gets

**Opening screen: what is coming, where, when, and what to do now.**
1. **Event bar:** hazard, first asset affected (and how soon), peak, last asset clear, assets and customers at risk.
2. **Map with time slider:** play the storm hour by hour, using the hourly forecast for live events and the observed record for past storms. Each asset shows as under hazard now, upcoming or passed.
3. **Outside-crew decision** for the operations director: crews needed vs available, the request deadline, and when crews would arrive. If it is too late for outside crews, it says so and points to spare local crews.
4. **Depot readiness** for depot supervisors: crews needed vs available, the shortfall, drive times and open work orders.
5. **Prioritised asset list** for the storm desk coordinator: outage chance, hazard start, drive time, customers and overdue trims. Select assets and create work orders in Lakebase.
6. **Shift briefing:** an AI-written action plan per region, with a deadline on every action. It uses only the scored facts.
7. **Ask:** plain-language questions answered by Genie over governed data.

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

# 6 · For the executive sponsor (CEO / CFO / VP Operations)

- **Protect the P&L from unrecoverable storm costs.** Regulators now ask whether you were *prepared*, not just whether costs were *incurred*.
- **Lower SAIDI on major-event days:** about 3M customer-hours avoided per 2023-scale storm in the conservative case.
- **Defensible record.** Every score, brief and work order traces back to its source data through Unity Catalog lineage, which is the evidence a prudence review asks for.

# 7 · For the domain owner (Director, Distribution Operations / Vegetation / Asset Management)

- **A ranked list of what to do in the next 24 h**, with a deadline on each action, not a weather map.
- **An outside-crew call in seconds:** request by when, how many, or "too late, move these local crews".
- **Vegetation budget aimed at risk:** overdue trims on high-risk feeders surface first.
- **Self-serve answers** with Genie, for example *"Which depots are short of line crews tonight?"*

---

# 8 · Pilot (12 weeks, one winter in shadow mode)

| KPI | Measured from | Target |
|---|---|---|
| Hours from risk alert to crew assigned | Lakebase work-order events | < 6 h |
| Share of very-high-risk assets patrolled or cleared before the hazard | Work-order completion time vs hazard start | > 60% |
| Top-10% capture on the next real storm | Model check | > 2× condition ranking |
| Customer-hours vs comparable past storms | LGC outage system | −5% |

**Next steps:**
- Connect LGC's outage system, asset registry and GIS in place of the synthetic sources. The bronze contracts stay the same.
- Calibrate on 5 years of real outages.
- Add Environment Canada's high-resolution forecast grids (HRDPS) for denser freezing-rain coverage.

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
