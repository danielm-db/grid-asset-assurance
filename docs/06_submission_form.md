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
**AI tools and workflow.** I built the prototype with Claude Code (a CLI agent) as a pair-builder. I set direction and made the judgement calls; the agent did research, API probing, coding, deployment and debugging.

- **Parallel research agents.** These agents gathered:
  - outage costs from Canadian news and regulator filings;
  - checks that each open-data endpoint actually responds;
  - the evidence chain linking advance warning, mitigation and avoided cost.

  The agent then reopened the primary PDFs to verify key quotes; unverified items are labelled.
- **Probe before building.** Live API probes found that freezing rain is only reported at staffed airport stations, that one filter silently returned nothing, and that the wildfire WFS endpoint was down. Each finding changed the design before code was written.
- **Validate against the real world.** The first outage simulation produced unrealistic reliability numbers (SAIDI of 67–226 h/yr). The agent diagnosed the causes, which were customer double counting and drizzle weighted like rain, and recalibrated to SAIFI 1.1–2.0 and SAIDI 8–23 h.
- **Independent persona reviews.** Separate agents reviewed the app as a storm-desk coordinator, depot supervisor, operations director and product designer, and a judge agent rated pilot readiness. That led to two rebuilds, from Streamlit to a custom web front end, and finally to an assistant-centric design.
- **Infrastructure as code.** Everything is deployed with a Databricks Asset Bundle and CLI, and every run's output is captured as text evidence.

**Key decisions and trade-offs** (20 are documented in `docs/03_decisions_tradeoffs.md`):

- Real public hazard data with synthetic utility data. Customer data was not allowed, and the real storm footprints keep the case credible. Trade-off: accuracy reflects a simulated damage function, until real outage history is swapped in through the fixed bronze schemas.
- Time-split training and replays of real storms, compared with today's condition-based ranking. This measures lift against what utilities actually do. Trade-off: fewer test storms.
- LLM extraction layered on a deterministic regex baseline. The LLM can only raise hazard values, so a hallucinated number cannot lower risk. Trade-off: some LLM-only signal is ignored when the LLM reports a lower value than the regex.
- Grounded briefs written from a stored facts JSON. They are auditable. Trade-off: less flexible than free-form chat.
- Lakebase for serving and transactional writes. Sub-second reads and real work-order transactions. Trade-off: the triggered sync takes minutes, not seconds.
- An assistant that can read and propose but never write. People control every change and see its impact first. Trade-off: one extra click per change.
- Airport stations for freezing-rain observations. Direct, auditable observations. Trade-off: sparse coverage, which production would fill with HRDPS forecast grids.
- A conservative value model with explicit haircuts. Defensible, sourced figures. Trade-off: a lower headline number.

**Measured run cost:** about 300 DBU/day, roughly US$15k a year at list price. About 85% of that is LLM extraction every 6 hours, which a re-read-only-changed-forecasts gate would cut.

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
