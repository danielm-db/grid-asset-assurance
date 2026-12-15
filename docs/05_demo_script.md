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
| 1 | Opens on **Live**: event strip, readiness strip at 0%, assistant greeting with today's hazard | "This is today's real Environment Canada forecast. The assistant has already summarised it: what, where, when, and how ready we are, which is 0%." |
| 2 | **Map, then Play** | "The ice footprint moves hour by hour. Solid rings are under hazard now; dashed are upcoming." |
| 3 | Switch to **Training: past storms, Québec ice storm (2023-04-05)**. Point at **Outside crews** | "The real April 2023 storm, 60 hours ahead. The tool says request 96 outside crews by Monday 01:00, with 7 hours left including a safety buffer, and it shows the depot gaps behind the number." |
| 4 | Type or click: *"Position crews now at the 10 feeders with the most customers at risk"* | "I tell it what I want in plain language. It looks up the assets and crews and comes back with a plan: 10 orders, 10 crews, all arriving before the ice, one borrowed from another depot. Nothing has happened yet." |
| 5 | **Confirm** on the card | "One click. Watch the strip: crew coverage 0 to 13%, 87,000 customers readied, about 90,000 customer-hours of outage avoided. That's the value, measured as I act." |
| 6 | *"Clear vegetation on the 6 overdue very-high feeders at DEP-16"* | "It warns me DEP-16 has one free vegetation crew for six jobs and suggests borrowing. Capacity is checked before I commit." |
| 7 | **Work orders** tab: crew picker with drive times, Unassign, Cancel (reason required), Export handover | "Status only moves forward, a crew can't be double-booked, and every change is time-stamped. That's the record a regulator asks for." |
| 8 | *"How did the model do on past storms?"* | "Analytical questions go to Genie: governed SQL over Unity Catalog, shown inline." |
| 9 | **Reset this exercise** | "Training mode is a safe drill on real storms, kept apart from live, and resettable." |
| 10 (tech) | Workspace: job DAG → pipeline → UC lineage → model `@champion` → Lakebase tables (`ops.ai_proposals`) | "One governed chain from raw public data to an assistant that acts, with a human in the loop." |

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
