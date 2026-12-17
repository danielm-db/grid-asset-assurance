# Submission form answers (paste-ready)

## Customer name
Laurentian Grid Co. (LGC). This is an illustrative electric utility serving 1.4M customers across Québec and Ontario. Its assets, crews and outage history are synthetic; all weather, wildfire, river, alert and grid-geography data is real Canadian open data.

## Industry / vertical
Energy & Utilities: electric transmission and distribution (grid reliability and storm operations).

## What is the business challenge you are solving?
**Utilities know a damaging storm is coming days in advance, but they still prepare too late, so customers stay in the dark longer and the utility pays for it.**

- **The cost is large and rising.** The April 2023 Québec ice storm cut power to 1.125M customers at once, and 23% were still out two days later. Hydro One's 2025 ice storm cost C$223M.
- **Regulators now punish late preparation.** The Ontario Energy Board refused to let Hydro One recover C$69.4M of storm costs. Connecticut fined Eversource US$28.4M and cut its allowed ROE by 90 bp for not securing crews in time.
- **Restoration time depends on decisions made before the storm.** Outside crews take about two days to arrive, so they must be requested before the damage, not after.
- **What is missing is not the forecast, it is the link from forecast to action.** The storm desk has no view of which specific lines and feeders will fail, when the ice or wind reaches each one, or whether nearby crews can cover it. The call is made from weather maps, spreadsheets and phone calls, and afterwards there is little record of what was known and done, which is exactly what regulators ask for.

**The question we answer:** *"A storm is coming. Which assets will fail, when, what should we do now, and do we have the crews?"*

## How does your Databricks solution address this challenge?
<!-- Plain text: the form does not render markdown. Paste as is. -->
Storm Readiness turns the weather forecast into a ranked, timed action plan for the storm desk, and lets the desk act on it in a couple of clicks, all on one governed Databricks platform. It works in four steps.

1. Sense (Lakeflow). Every 6 hours, serverless Lakeflow Jobs pull real data from Environment Canada and Natural Resources Canada: forecasts, freezing-rain observations, weather alerts, wildfire hotspots and river levels. A Lakeflow Declarative Pipeline with Auto Loader, data-quality expectations and H3 spatial joins matches every hazard to every grid asset, building bronze, silver and gold tables.

2. Predict (ML and GenAI). A gradient-boosted model, tracked in MLflow and registered in Unity Catalog, scores every line, feeder and substation. It estimates the chance of failure, when the hazard arrives, and how many customers and customer-hours are at stake. ai_query with Claude reads ice and gust amounts out of the forecast text and writes short regional briefs, grounded only in facts from the gold tables.

3. Act (Databricks App, Lakebase and Genie). In the Databricks App, the coordinator asks the assistant in plain language, for example "Position crews at the 10 feeders with the most customers at risk". The assistant returns one plan: the work orders, the crews, their drive times and whether they arrive before the hazard. The person confirms it with one click. The app also shows when outside crews must be requested and how many. Lakebase serves the risk scores in under a second and stores the work orders and the audit trail. Genie answers analytical questions from inside the assistant.

4. Prove (Unity Catalog). Readiness and value update after every action: crew coverage before the hazard, customers readied, and customer-hours avoided. Every proposal, confirmation and change is time-stamped. Unity Catalog governs every table with tags, column comments and least-privilege grants, and its lineage traces every number from the raw data to the app's database.

Architecture: public data APIs feed a Unity Catalog Volume, then the Lakeflow pipeline (bronze, silver, gold), then the ML model and ai_query, then Lakebase, which serves the Databricks App and Genie. Everything is deployed as one Asset Bundle, runs serverless, refreshes every 6 hours and costs about 300 DBU per day. One platform covers ingestion, governance, ML, GenAI, the operational database, self-serve analytics and the app, so there is no separate ETL tool, database or BI stack to integrate and secure.

Safety by design: the AI can read and propose but only a named person can confirm a change. The database blocks double-booking a crew and the app cannot delete records. A training mode replays real past storms for drills, kept separate from live operations.

## What AI tools did you use, and what was your workflow? What decisions and trade-offs did you have to make for your build?
<!-- Plain text: paste as is. -->
I built this alone in about three days with Claude Code, Anthropic's command-line coding agent, as my pair-builder. My workflow: I set the direction and made the judgement calls. The agent researched, probed the data APIs, wrote and deployed every stage through Databricks Asset Bundles and the CLI, drove the deployed app in a browser with Chrome DevTools MCP to check it, and ran sub-agents to review my work. Over the session that came to 55 prompts from me, 8 sub-agents, 237 shell commands, 42 bundle deployments and 23 app deployments. The full log, with session stats generated from the transcript, is in evidence/00_build_process/.

Where it was a genuine force multiplier:
1. Research. Three sub-agents ran in parallel on Canadian outage costs, on checking that each open-data API actually responds, and on evidence linking advance warning to avoided damage. When I pushed ("there is a connection between knowing an event is coming and mitigating cost, find it"), that became the three-lever value model. The agent then reopened the primary PDFs to verify the key quotes, and used SEC filings to resolve a conflict between sources on the Eversource penalty.
2. API probing before building. The agent found that freezing rain is only reported at 21 staffed airport stations, that one API filter silently returned nothing, and that the wildfire map service was down. I changed the design to station-based hazard footprints and archive files before writing any pipeline code.

Where I changed course because of what it produced:
3. My first outage simulation gave SAIDI of 67 to 226 hours per customer per year, which is impossible (Canada is about 8). The agent flagged it, traced it to customers counted twice and drizzle weighted like freezing rain, and recalibrated it to 8 to 23 hours. Without that, every backtest and deck number would have rested on bad data.
4. I asked independent persona agents and two judge agents to rate the app as a real storm-desk tool. The first judge said it was not pilot-ready. That is why the app became an assistant that proposes work orders and a person who confirms them. The second judge's findings became database-level guard rails: an atomic confirm, no double-booking of crews, a safety buffer on the crew-request deadline, and a reset that refuses live data.

5. I also used AI to check the AI. I added an LLM-judge groundedness check that compares every AI briefing with the facts it was written from, and fails the job if more than 20% are flagged. Its first run failed with 106 of 161 briefs flagged: my prompt demanded a deadline for every action, so the model invented clock times when the forecast had none. I moved deadline calculation into code and passed the results in as facts. Flagged briefs fell to 13, and numbers not found in the facts fell to zero.

6. When the scheduled retrain shifted the storm backtests from run to run, I added a champion/challenger gate. A new model is promoted only if it is materially better on the real-storm backtests, so the scores operations rely on stay stable.

What I decided myself: the use case, the fictional utility on real geography, the conservative value haircuts, human confirmation for every write, and no sales content or emojis in the operator app.

Key decisions and trade-offs (22 are documented in docs/03_decisions_tradeoffs.md):

- Real public hazard data with synthetic utility data. Customer data was not allowed, and the real storm footprints keep the case credible. Trade-off: accuracy reflects a simulated damage function, until real outage history is swapped in through the fixed bronze schemas.
- Time-split training and replays of real storms, compared with today's condition-based ranking. This measures lift against what utilities actually do. Trade-off: fewer test storms.
- LLM extraction layered on a deterministic regex baseline. The LLM can only raise hazard values, so a hallucinated number cannot lower risk. Trade-off: some LLM-only signal is ignored when the LLM reports a lower value than the regex.
- Grounded briefs written from a stored facts JSON. They are auditable. Trade-off: less flexible than free-form chat.
- Lakebase for serving and transactional writes. Sub-second reads and real work-order transactions. Trade-off: the triggered sync takes minutes, not seconds.
- An assistant that can read and propose but never write. People control every change and see its impact first. Trade-off: one extra click per change.
- Airport stations for freezing-rain observations. Direct, auditable observations. Trade-off: sparse coverage, which production would fill with HRDPS forecast grids.
- A conservative value model with explicit haircuts. Defensible, sourced figures. Trade-off: a lower headline number.

Measured run cost: about 300 DBU/day, roughly US$15k a year at list price. About 85% of that is LLM extraction every 6 hours, which a re-read-only-changed-forecasts gate would cut.

## What are the business outcomes and impact?
- **About C$21M avoided per major ice storm, conservatively (C$56M base case),** from three sourced levers:
  - **Crews arriving earlier:** outside crews requested 24–48 h sooner, worth C$12.8M.
  - **Clearing the riskiest lines first:** 5% fewer damage locations, worth C$2.5–11.2M.
  - **Lower regulatory exposure:** a timestamped record of what was known and done, worth C$6–14M.
  
  A C$5M/yr programme breaks even on one conservative event every four years, against roughly US$15k/yr in platform run cost.
- **Proven on real Canadian storms.** Replaying the observed weather, the top 10% of the risk list captured:

  - April 2023 Québec ice storm: 44% of failed assets, against 12% for the condition-based ranking.
  - 2022 derecho: 63% against 11%.
  - 2025 Ontario ice storm: 47% against 14%.
  - 2013 Toronto ice storm: 51% against 13%.

  ROC-AUC on unseen 2023+ data is 0.86, against 0.59 for the baseline.
- **Earlier decisions.** 60 hours before the April 2023 storm, the app showed: "Request 96 outside line crews by Monday 01:00, 7 h left".
- **Value measured from actions, not claimed.** In the April 2023 training replay, one plain-language request and one confirmation created 10 work orders with 10 crews, all arriving before the ice:
  - crew coverage before the hazard: 0% → 13.4%;
  - 87,485 customers readied;
  - about 90,766 customer-hours of outage avoided (C$381k).
- **For each stakeholder:**
  - **Executive:** protection against unrecoverable storm costs, lower SAIDI on major-event days, and a prudence record for regulators.
  - **Operations leaders:** a ranked 24-hour action list with deadlines, an outside-crew call in seconds, and vegetation budget aimed at risk.
  - **IT:** one governed platform with nothing new to operate.
- **Next step:** a 12-week, one-winter pilot in shadow mode, with a go/no-go at week 6 on the utility's own past storms. It measures alert-to-crew time, the share of very-high-risk assets patrolled before the hazard, top-10% capture, and customer-hours compared with past storms.
