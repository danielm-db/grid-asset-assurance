# Demo script (tell → show → tell) and objection handling

**Audience:** VP Distribution Operations (business sponsor) + Director of Data & Analytics / Enterprise Architect (technical).
**Length:** 12 min (3 tell, 7 show, 2 tell) + Q&A.

## TELL: the outcome (3 min)
1. *"On April 5, 2023, 1.1 million Québec customers lost power at once, and 48 hours later 23% were still out. In 2025 Hydro One spent C$223M on an ice storm and the OEB refused to let it recover C$69.4M. The forecast was there days ahead. What was missing was turning it into action on specific assets."*
2. *"Today I'll show how Laurentian Grid Co. (an illustrative utility built on real Environment Canada and NRCan data) sees which assets will fail before the storm arrives, how much time is left to act, and gets crews there first. Conservatively that's worth about C$21M per major storm."*
3. Agenda: today's live forecast → a past storm test → act on it → ask questions in plain language → value.

## SHOW (7 min)
| Step | Screen | Say |
|---|---|---|
| 1 | App opens on **Live**. Read the event bar left to right | "Today's real Environment Canada forecast: freezing rain reaches our first asset at [time], peaks [time], clears [time]. N assets, M customers at risk." |
| 2 | **Map → press Play** on the time slider | "Watch the ice footprint move hour by hour. Solid rings are assets under hazard right now; dashed are upcoming." |
| 3 | **Outside crews** panel | "The director's call in one line. Here it's too late for outside crews before the ice, so it tells us to move spare local crews now and use outside crews for restoration." |
| 4 | Switch to **Past storm replay → Québec ice storm (2023-04-05)** | "This is the real April 2023 storm, shown as it would have looked 60 hours ahead. The tool says: request 96 outside line crews by Monday 07:00, 13 hours left." Drag the slider to Wed 09:00: "165 assets under freezing rain, exactly where it hit." |
| 5 | **Depots** → click DEP-02 Montréal (34 short) | "Depot supervisors see their own shortfall, drive times and open orders. The list filters to their assets." |
| 6 | **At-risk assets** → *Select top 10* → *Clear vegetation* → *Create* | "Ranked by customers likely affected. One click writes work orders to Lakebase, our operational Postgres." |
| 7 | Click an asset → **drawer** | "When the ice hits this feeder, how far the crew drives, what drives the risk, and its work-order history." |
| 8 | **Work orders** → move one to *Assigned* with a crew | "Status only moves forward, and every change is time-stamped. Time from alert to crew assigned is the pilot KPI and the record a regulator asks for." |
| 9 | **Shift briefing** | "AI-written, labelled as such, grounded only on these facts, with a deadline on every action." |
| 10 | **Ask**: *"Which depots have a line-crew shortfall in the live forecast?"* | "Genie answers with governed SQL." |
| 11 | **Model check** | "On real storm days, the risk list found 3–5× more of the failing assets than condition-only ranking." |
| 12 (tech) | Workspace: job DAG → pipeline graph → UC lineage → model `@champion` → Lakebase synced tables | "One governed chain from raw public data to the app and Genie, refreshed every 6 hours." |

## TELL: recap (2 min)
- **Executive:** C$21M conservative per event, regulatory prudence evidence, SAIDI on major-event days.
- **Domain owner:** a ranked 24 h action list, a mutual-aid trigger, vegetation aimed at risk.
- **Ask:** a 12-week pilot through one winter in shadow mode, using your OMS/EAM exports in place of the synthetic sources, measuring the four KPIs on slide 8.

## Objection handling

### Business stakeholder
| Objection | Response |
|---|---|
| "Our meteorologists already watch the weather." | "Keep them. This turns their forecast into *which 50 assets, which depots, which crews*, and records when we acted. FERC found operators knew about the 2021 Texas freeze days ahead. The gap is acting on it." |
| "C$21M sounds made up." | "Every lever cites a source and takes a haircut: 0.5 day saved versus ORU's '2+ days', 5% damage avoided versus 16–48% from trimming studies, one regulatory outcome avoided in five events. The pilot replaces our assumptions with your numbers." |
| "Pre-staging crews for storms that don't come costs money." | "Agreed, and that's why it's risk-ranked. Staging is triggered when critical/high assets exceed capacity, not for every forecast. The cost of a false alarm (crew standby) is far smaller than 2 days of tail outage for 250k customers." |
| "Will the regulator accept this?" | "It produces exactly what PURA and the OEB examined: a timestamped record of what you knew, when, and what you did in the first 48 h." |
| "We have no budget this year." | "The pilot runs on your existing Databricks platform, serverless, using public data. The first deliverable is a replay of your own 2023/2025 events." |

### Technical stakeholder
| Objection | Response |
|---|---|
| "The labels are synthetic, so the accuracy is meaningless." | "Correct for absolute accuracy, and we say so. What's real is the pipeline, the hazard features, the backtest method (time split, event replay, calendar baseline) and the integration. With your OMS history the same code retrains. Bronze schemas are the contract." |
| "Airport stations are too sparse for freezing rain." | "Yes: 21 stations. Production adds ECCC HRDPS precipitation-type grids and ice-accretion modelling. The feature contract (`zr_hours`, `ice_load_index`) stays the same." |
| "LLMs hallucinate. Why trust the brief?" | "It only sees a facts JSON from gold tables, and the facts are stored next to the output. Extraction is constrained to a schema and can only raise hazard features over a deterministic regex baseline." |
| "Why Lakebase, not just query the warehouse?" | "The app needs sub-second reads and real transactional writes (work orders, audit trail). Lakebase gives OLTP Postgres governed in UC, with synced tables from gold and no separate database to run." |
| "How does this scale to 4M customers / 100k assets?" | "Asset × day is about 9M rows today on serverless. H3 joins and clustered tables scale linearly, and scoring is a batch predict. The bottleneck is the forecast grid resolution, not compute." |
| "Security and governance?" | "UC tags on every table (source, licence, PII=false), column comments, least-privilege grants to the app service principal, a UC-registered model with alias, and lineage from `system.access.table_lineage`, all in `evidence/`." |
| "What about model drift and retraining?" | "The refresh job retrains each run in this prototype. In production we'd retrain weekly, promote via the `champion` alias after a backtest gate, and monitor with Lakehouse Monitoring on the scored table." |
