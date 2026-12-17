# AI as a force multiplier: how this was built

## 1. Building with an AI teammate (Claude Code)
The whole prototype was built in one working session with **Claude Code** (CLI agent) as pair-builder. The human set direction and made the judgement calls, and the agent did research, probing, coding, deploying and debugging.

| Pattern | What we did | Why it mattered |
|---|---|---|
| **Parallel research sub-agents** | Three background agents ran at once: (1) outage costs from Canadian news and regulator filings, (2) verifying that open-data endpoints actually respond, (3) evidence linking *advance warning → mitigation → avoided cost* | Hours of desk research done in minutes. Each agent tagged every figure [V] verified or [S] snippet |
| **Trust but verify** | The agent then re-opened primary PDFs itself (`curl` + `pdftotext`) to confirm the key quotes: Adapt Now 30%/24 h, ORU "two or more days", FERC–NERC, CCI $13–15. It also resolved a conflict on the Eversource penalty (US$28.4M + 90 bp) via SEC filings | Agent output was not trusted on its own word. Unverified items are labelled in `docs/sources.md` |
| **Probe before you build** | Live API probes showed that freezing rain only appears at staffed airport stations, that the CQL filter silently returns nothing, that the CWFIS WFS was down (502) so dated CSVs were needed, and that historical hotspots sit in `/archive/` | Avoided building on broken assumptions |
| **Validate against the real world** | The first simulation run produced SAIDI of 67–226 h/yr. The agent flagged it as unrealistic (Canada ≈ 8 h incl. major events), found the causes (downstream customer double-counting, drizzle weighted like rain), estimated the fix in SQL, then re-ran | Calibration caught a credibility-killing error before it reached the deck |
| **Persona-agent UX reviews** | After the user rejected the first UI, independent agents reviewed screenshots as a storm desk coordinator, a depot supervisor, an operations director and a product designer. They caught real defects: customer double counting, a "request 8 crews" banner contradicting a passed deadline, empty AI briefs caused by the token budget, and a blank work-order view. The app was rebuilt as a custom web front end and re-reviewed | The builder checked the design against personas and their jobs, not just "does it run" |
| **Infrastructure as code** | Databricks Asset Bundle: jobs, pipeline and app are deployed and run from the CLI. Every run's output is committed to `evidence/` | Reproducible, reviewable, text-readable proof |

### Representative prompts used with the agent
- *"Suggest ideas that bring real value using real data from open.canada.ca … for this mission."*
- *"Start by understanding the value of mitigating or faster return to operation. There should be many news articles."*
- *"Be thorough. There's no study on predictive tools shortening restoration, but there is a connection between knowing an event is coming and mitigating damage and cost. Find it."*

## 2. AI inside the product

| Where | Model / tool | Pattern | Guardrails |
|---|---|---|---|
| Hazard extraction from ECCC prose (`04a`) | `ai_query` → `databricks-claude-sonnet-5-5` (Foundation Model API) | Batch SQL LLM over ~173 city forecasts + alert text → typed JSON (`ice_accretion_mm`, `gust_kmh`, `rain_mm`, timing, evidence quote) | fixed JSON schema (the Sonnet 5.5 endpoint rejects `temperature`, so determinism comes from the schema) parsed with `from_json`, evidence quote kept, LLM can only *raise* features over the regex baseline |
| Crew pre-staging briefs (`04b`) | `ai_query` batch, one brief per scenario × region | **Grounded generation**: the prompt contains only a facts JSON from gold tables (counts, top assets, depots, crews) | "Use ONLY the facts", ≤ 220 words, facts_json stored beside the output for audit |
| **Brief groundedness eval** (`04c`) | `ai_query` LLM judge + deterministic number check | Labels every claim in each brief as supported, derived or unsupported against its `facts_json`; scores 1–5 | Job gate fails if > 20% of briefs are flagged. First run caught invented deadlines (106/161 flagged); after the fix, 13/161 flagged and 0 numbers outside the facts |
| On-demand brief (app) | Serving endpoint via SDK | Same grounding on the planner's current selection | Same rules |
| **Storm desk assistant** (`app/assistant.py`) | Claude via serving endpoint, OpenAI-style tool calling | Agent loop (≤6 steps) over tools `get_situation`, `find_assets`, `crew_availability`, `ask_genie`, `propose_work_orders` (optionally with a crew plan), `propose_crew_assignments` | Read and propose only. The server validates and computes the impact preview, the user confirms, and `ops.ai_proposals` holds the audit. Model output is sanitized (DOMPurify) and stripped of emojis |
| Natural-language analytics | **Genie space** over 8 gold tables | Text instructions (scenario synonyms, tiers, value columns), 4 example SQLs, join specs, sample questions | Curated gold tables only. Benchmark transcript in `evidence/05_genie/` |
| Outage-risk ML (`03`) | sklearn HGB, MLflow → UC registry alias `champion` | Calibrated probabilities → expected customers out → value at risk | Time split, event backtests vs calendar baseline |

### Production prompts (verbatim)
**Hazard extraction:**
```
You extract weather hazard quantities for an electric utility from Environment and Climate Change Canada (ECCC) forecast and warning text.
Return ONLY a JSON object with these keys (use null when the text gives no value; use the UPPER end of any range):
{"freezing_rain_expected": true|false, "ice_accretion_mm": number|null, "freezing_rain_hours": number|null,
 "gust_kmh": number|null, "rain_mm": number|null, "snow_cm": number|null, "timing": "short phrase", "evidence": "≤20 word quote"}
```
**Pre-staging brief:**
```
You are the storm-readiness analyst for Laurentian Grid Co. (LGC) … Write a crew PRE-STAGING BRIEF for the regional
distribution-operations director, for the next 24–72 h. Rules: use ONLY the facts in the JSON. Do not invent assets, numbers or weather …
Decide whether to REQUEST MUTUAL AID EARLY: say yes if critical+high assets clearly exceed local line crews, and give the reason.
```
