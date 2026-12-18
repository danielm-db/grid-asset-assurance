# Demo script: run sheet, answers to objections, checklist

**Who is in the room:**
- **Executive (business):** funds the decision. Cares about cost, risk, time to value, SAIDI and regulatory exposure.
- **Architect or data lead (technical):** has to run what you built. Cares about architecture, data quality, security and integration.

**How to use this:** follow the steps in order, top to bottom. Each step tells you which screen to show, what to click (**Do**), and what to say (**Say**). Words in quotes are meant to be said close to as written. Total time is about 15 minutes, then questions.

---

## Part A · Run sheet

### Opening: deck

**Step 1 · Cover slide (1 min)**
- **Screen:** deck, cover.
- **Say:** "Thank you both for the time. Laurentian Grid Co. serves 1.4 million customers in Québec and Ontario. Every recent winter, ice storms have put hundreds of thousands of them in the dark, and regulators have started refusing to let utilities recover storm costs when preparation was weak. Hydro One was denied C$69.4M in 2025.
  The forecast was there days ahead every time. What was missing was turning it into action on specific assets, with crews in place before the damage.
  In the next 15 minutes I'll show you three things: which assets will fail and when, how the storm desk acts on it in a couple of clicks, and what that is worth.
  [Look at the executive] For you, the question is whether this is worth about C$21M per major storm. [Look at the architect] For you, it's whether your team can run it, secure it and connect it to your systems.
  One note: LGC is an illustrative utility. The weather, wildfire and grid data are real public data; the assets, crews and outage history are synthetic, because no customer data was allowed."

**Step 2 · Slide 1, the outcome (1 min)**
- **Screen:** slide 1.
- **Say:** "Here's the outcome in one line: know which grid assets will fail, and when, before the storm arrives, then get crews there first. Conservatively that's worth about C$21M per major ice storm.
  We tested it on real storms. Replaying the April 2023 ice storm, our top-10% risk list contained 44% of the assets that failed. Today's condition-based ranking caught 12%."

**Step 3 · Slide 2, the problem (1 min)**
- **Screen:** slide 2.
- **Say:** "These are your numbers. April 2023: 1.1 million customers out at once, and 23% still out after two days. Hydro One's 2025 ice storm cost C$223M, and C$69.4M of it was denied. Eversource paid a US$28.4M penalty for not securing crews in time.
  The pattern is the same each time: the warning existed, but nobody acted on it at asset level."

**Step 4 · Slide 3, then switch to the app (15 s)**
- **Screen:** slide 3.
- **Say:** "Let me show you what that looks like on a storm desk."
- **Do:** switch to the app window.

### Demo: app (about 7 minutes, four short parts)

In each part you say what you're about to show, show it with few words, then say what it means for the business.

**Step 5 · Demo 1: today's situation (1 min)**
- **Screen:** the app opens on **Live** (today's real Environment Canada forecast).
- **Say before:** "First, what the coordinator sees when the shift starts."
- **Do:** point at the top strip (what hazard, where, when it starts) and the readiness strip at 0%. Click **Play** under the map; the hazard moves hour by hour.
- **Say after:** "In ten seconds they know what's coming, where, and how much time is left. No reading weather maps and guessing."
- *If Live shows no hazard today:* "Quiet day today, which is the point: it only asks for attention when it matters." Then go straight to Step 6.

**Step 6 · Demo 2: would it have worked? (1.5 min)**
- **Say before:** "Now the real April 2023 storm, replayed as if it had been forecast, 60 hours out."
- **Do:** top bar → **Training: past storms** → **Québec ice storm (2023-04-05)**. Point at the **Outside crews** panel on the right: *"Request 96 outside line crews by Mon 01:00, 7 h left."* Then click the **Model check** tab: 44% vs 12%.
- **Say after:** "Outside crews take two days to arrive. This is the call that decides whether customers get their power back on day two or day four, and here it comes with a deadline and the arithmetic behind it."

**Step 7 · Demo 3: act on it (3 min, the centrepiece)**
- **Say before:** "Now I'll ask for what a coordinator actually wants, in plain language."
- **Do:** in the Assistant panel on the left, type: *"Position crews now at the 10 feeders with the most customers at risk"* and press Send.
- **Say while it runs (about 10 s):** "It's checking the risk scores, which crews are free, and drive times."
- **Do:** point at the proposal card: 10 work orders and 10 crews, all arriving before the ice. **Say:** "Nothing has been written yet."
- **Do:** click **Confirm**. Pause and let the numbers change: crew coverage **0% → 13.4%**, **87,485 customers readied**, **about 90,766 customer-hours of outage avoided (C$381k)**.
- **Say after:** "One request, one click, and the value is measured from the actual work orders, not a slide. That's minutes instead of hours of spreadsheets and phone calls."

**Step 8 · Demo 4: control and the record (1.5 min)**
- **Say before:** "You'll want to know what stops this from doing something wrong."
- **Do:** open the **Work orders** tab. Show the crew picker with drive times, then **Cancel** (it asks for a reason), then **Export handover (CSV)**.
- **Say after:** "Every proposal, confirmation and change is time-stamped with who did it. That's the record a regulator asks for: what you knew, when, and what you did."
- **Say to the architect (one line):** "The AI can only read and propose. A named person confirms, and the database blocks double-booking a crew."
- **Do:** click **Reset this exercise** in the training banner, then switch back to the deck.

### Close: deck (about 3 minutes)

**Step 9 · Slide 4, proof (30 s)**
- **Say:** "Here's the same test on five real storms: 44 to 80% of failures caught, against 11 to 20% for today's ranking. To be clear, the failures are simulated from real weather. The pilot replaces them with your outage history."

**Step 10 · Slide 5, value (45 s)**
- **Say:** "Where the C$21M comes from: crews arriving earlier, clearing the riskiest lines first, and lower regulatory exposure. Each lever cites a source and takes a deliberate haircut. A C$5M-a-year programme pays for itself with one storm every four years. We don't claim a magic restoration percentage; the pilot measures it."

**Step 11 · Slide 6, what each leader gets (30 s)**
- **Say to the executive:** "For you: protection from unrecoverable storm costs, better SAIDI on the worst days, and a defensible record."
- **Say for the operations owner:** "For your storm desk: a ranked list of what to do in the next 24 hours, each item with a deadline."

**Step 12 · Slide 7, for the architect (30 s)**
- **Say to the architect:** "One bundle on the platform you already govern: governed tags, lineage, no DELETE rights for the app, a gate before any new model goes live, and about 300 DBU a day to run."

**Step 13 · Slide 8, pilot and the ask (45 s)**
- **Say:** "We propose 12 weeks through one winter. Weeks 1 and 2: connect your outage, asset and crew exports. Weeks 3 to 6: replay your own 2023 and 2025 storms; that's the go/no-go. Weeks 7 to 12: run it live next to the desk.
  Can we agree today on the two storms to replay, and a data owner on your side?"
- **Final line to the executive:** "If it doesn't beat your current ranking on your own storms by week 6, you stop, having spent very little."
- **Final line to the architect:** "And there's nothing new to operate."

*Slide 9 (how it was built) and the appendix (architecture) are for questions. Use them if asked "how did you build this?" or "show me the architecture".*

---

## Part B · Answering questions

**Every answer, three moves:**
1. Answer **at the level of the person who asked**: business outcome for the executive, technical detail for the architect.
2. Add the detail they need.
3. Finish with **one sentence for the other person**, so nobody is lost.

**Example, the executive asks about cost:** "About US$40 a day to run, roughly US$15k a year, against C$21M at stake in one storm." *(then to the architect)* "Most of that is the AI reading forecast text every six hours, and we can cut it by re-reading only forecasts that changed."

**Example, the architect asks about synthetic data:** "Right, absolute accuracy here reflects our simulated failures. But the method is real: time split, real-storm replays and a baseline." *(then to the executive)* "That's why week 6 is a go/no-go on your own storms, before any real spend."

If you don't know: "I don't want to guess. I'll confirm and come back to you today."

### Questions from the executive

| They ask | You say |
|---|---|
| "What does it cost?" | "About 300 DBU a day, roughly US$15k a year at list price, measured from billing, against C$21M at risk per storm. The pilot cost is mostly people: two of ours and one or two of yours for 12 weeks." |
| "C$21M sounds made up." | "Each lever cites a source and takes a haircut: half a day saved where the industry says two-plus, 5% less damage where studies show 16 to 48%. The pilot replaces our assumptions with your numbers." |
| "How long to value?" | "Six weeks to a go/no-go on your own storms, one winter to measure it live. This prototype took under a week." |
| "What if it's wrong?" | "A person confirms every action, and in the pilot it runs in shadow mode next to today's process. A false alarm costs crew standby; a miss costs the two-day tail." |
| "Pre-staging for storms that don't come wastes money." | "That's why it's risk-ranked: it stages crews only where risk exceeds capacity, not for every forecast." |
| "Our meteorologists already do this." | "Keep them. This turns their forecast into which assets, which depots and which crews, and records when you acted." |
| "Will the regulator accept it?" | "It produces exactly what the regulators examined: a timestamped record of what you knew, when, and what you did." |
| "Why not buy it from our OMS vendor?" | "Your OMS shines after the outage. This is the 48 hours before, using your data on a platform you already govern." |
| "No budget this year." | "The pilot runs on the existing platform with public weather data; the first result is a replay of your own storms." |
| "Will the desk actually use it?" | "It was designed around the coordinator: plain-language requests, one click to confirm, and a training mode on real storms." |

### Questions from the architect

| They ask | You say |
|---|---|
| "Walk me through the architecture." | "One Asset Bundle. Serverless Lakeflow jobs and a declarative pipeline build bronze, silver and gold tables in Unity Catalog. Then the ML model and ai_query, then Lakebase for the app, with Genie on top." *(Show the appendix slide, or the workspace tabs.)* |
| "Synthetic labels make the accuracy meaningless." | "For absolute accuracy, yes. The method is real: train before 2023, test after, replay real storms, compare with a baseline. The same code retrains on your outage history." |
| "Data quality?" | "Expectations on every pipeline step, schema rescue for unexpected fields, and the job fails if an AI brief is empty or ungrounded. The weak spot is sparse freezing-rain stations; production adds forecast grids." |
| "What can the AI actually do?" | "Read and propose, never write. A named person confirms. The app's account has no DELETE; the database blocks double-booking a crew; proposals expire after 30 minutes." |
| "LLMs hallucinate." | "The briefs only see facts from gold tables, and a second AI check grades every brief against those facts. Its first run caught invented deadlines; we fixed the cause, and flagged briefs dropped from 106 to 13." |
| "Integration with OMS, EAM, GIS?" | "File contracts first: drop your exports in the bronze format and nothing downstream changes. Work orders export to CSV today; an EAM API push (Maximo, SAP PM) is next." |
| "Governance?" | "Governed tags, column comments, least-privilege grants, and lineage from raw data to the app's database. It's all in the evidence folder." |
| "Why Lakebase?" | "The app needs sub-second reads and real transactional writes. Lakebase is Postgres governed in Unity Catalog, with no separate database to run." |
| "Does it scale?" | "Yes. It's serverless and scales linearly; the limit is forecast resolution, not compute." |
| "Drift and retraining?" | "Every run trains a challenger. It only replaces the live model if it beats it on the real storms, and every decision is logged. So far the challengers lost narrowly, so the scores stayed stable." |
| "Data residency?" | "Production deploys in a Canadian region; this prototype used public data in a US sandbox." |
| "Lock-in?" | "Open formats: Delta, Postgres, MLflow, Python and SQL, all in the repo as code." |

---

## Part C · Before you start (15 minutes before)

1. Be on VPN or an allowed network (the workspace has an IP allow list).
2. Open the app → **Training: past storms** → **Québec ice storm (2023-04-05)**. Crew coverage must read **0%**. If not, click **Reset this exercise**.
3. Send one throwaway question in a *different* training storm to warm up the AI, then reset that storm.
4. Look at **Live**, so you know what Step 5 will show today.
5. Have the deck open on the cover, and the app in a second window.
6. Backup if the app is slow: `evidence/07_app/app_smoke_test.log`.

**Numbers to know by heart:**
- 1.1M out at once, 23% still out at 48 h.
- C$223M cost, C$69.4M denied; US$28.4M penalty.
- 44% vs 12% (April 2023).
- 96 crews by Mon 01:00, 7 h left.
- Coverage 0 → 13.4%, 87,485 customers, about 90,766 customer-hours, C$381k.
- C$21M conservative, C$56M base.
- About 300 DBU a day, about US$15k a year.
- 12 weeks, go/no-go at week 6.

**Avoid:**
- Reading the screen aloud.
- Touring features.
- Arguing with an objection. Acknowledge it, answer, then ask "does that address it?".
