# Run evidence (text only)

All files are real outputs from runs on the Databricks workspace (FEVM serverless, AWS us-west-2), collected by
`scripts/collect_evidence.py`, `scripts/genie_benchmark.py` and `scripts/app_smoke_test.sh` and `scripts/run_cost.py`. Nothing here is hand-written except this index and the build narrative in `00_build_process/ai_build_log.md`.

| Folder | Stage | Key files | What it proves |
|---|---|---|---|
| `00_build_process/` | **How it was built** (AI tools and workflow) | `ai_build_log.md`, `session_stats.json` | Claude Code as pair-builder: tools used, a timeline, where AI was a force multiplier, where I changed course on its output, what I decided myself. Stats are generated from the session transcript |
| `01_ingestion/` | **Lakeflow ingest** (Job task `00_ingest_public`) | `ingest_backfill_log.json`, `job_run_*backfill*.json` | 2.42M hourly ECCC observations (336 station-years), 1.64M river-gauge days, 10.3k fire hotspots, live forecasts/alerts, CanVec grid layers pulled from public APIs |
| `02_pipeline_and_synthetic/` | **Lakeflow Declarative Pipeline**, synthetic LGC systems | `row_counts.txt`, `pipeline_flow_metrics_and_expectations.json`, `real_freezing_rain_storm_footprints.txt`, `synthetic_asset_registry_summary.txt`, `oms_calibration_saidi_saifi_by_year.txt`, `concurrency_vs_duration.txt` | bronze → silver → gold with expectations, the real storm footprints, the synthetic registry, and OMS calibration to realistic SAIDI/SAIFI |
| `03_ml_genai_lakebase/` | **ML**, **Lakebase** | `job_run_*refresh*.json` (metrics, UC model version, backtests, Postgres checks), `model_backtest_real_storms.txt`, `scenario_risk_summary.txt`, `top20_*` | Model vs calendar baseline on real storms, UC-registered model `@champion`, scores synced to Lakebase, seeded work orders |
| `04_genai/` | **GenAI** (`ai_query`) | `ai_forecast_extraction_samples.txt`, `ai_briefs.md`, `brief_groundedness_eval_run1_before_fix.txt`, `brief_groundedness_eval_run2_after_fix.txt` | Structured hazard extraction from ECCC prose; grounded crew pre-staging briefs; an **LLM-judge groundedness eval** that caught invented deadlines (106 → 13 briefs flagged after the fix) |
| `05_genie/` | **Genie** | `genie_benchmark.md` / `.json` | Natural-language questions → Genie SQL → results |
| `06_governance/` | **Unity Catalog** | `table_tags.txt`, `column_comments_*.txt`, `grants.txt`, `lineage_edges.txt` | Tags, comments, least-privilege grants, end-to-end lineage (raw → served) |
| `07_app/` | **Databricks App**: assistant, Lakebase writes, guard rails | `app_smoke_test.log` | Natural-language request → assistant tool calls → proposal (nothing written) → confirm → orders created and crews assigned in one step → crew coverage, customers readied and customer-hours avoided before/after. Guard rails: double confirm, skipped step, cancel without reason, busy crew, unknown asset. Genie via the assistant. Audit trail and handover export |
| `08_cost/` | **Run cost** (`scripts/run_cost.py`) | `run_cost.txt` | Measured DBUs per day for this build from `system.billing.usage`: about 300 DBU/day, of which ~85% is LLM forecast extraction every 6 h |
