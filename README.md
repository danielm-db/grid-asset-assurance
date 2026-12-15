# Storm Readiness: Grid Asset Assurance & Risk Evaluator

**Industry:** electric utilities (transmission and distribution).
**Customer problem:** freezing rain, derecho winds, wildfire and flooding knock out hundreds of thousands of customers at once. Crews and outside (mutual-aid) help are mobilised *after* the damage, and regulators now penalise slow preparation: Eversource paid US$28.4M plus a 90 bp ROE cut; Hydro One had C$69.4M of storm-cost recovery denied.

**Outcome:** a storm desk that knows **which assets will fail, when the hazard reaches them, and what to do before it arrives**. Value is **~C$21M per major ice storm (conservative), C$56M base case** ([value model](docs/02_early_warning_value.md)).

| Result from the real run | |
|---|---|
| April 2023 Québec ice storm, replayed with the observed weather | Tool's top-10% list contained **44%** of failed assets vs **12%** for condition-only ranking |
| 2022 derecho / 2025 Ontario ice storm / 2013 Toronto ice storm | **63% vs 11% · 47% vs 14% · 51% vs 13%** |
| Model on unseen 2023+ data | ROC-AUC **0.86** vs 0.59 baseline |
| Lead time | 60 h before the 2023 storm: *"Request 96 outside line crews by Mon 07:00 (13 h left)"* |
| Live today | Real ECCC forecast; freezing rain around Québec City and Charlevoix. 41 at-risk assets, 38k customers, refreshed every 6 h |

> **Laurentian Grid Co. (LGC) is fictional.** Its assets (1,782), customers (1.4M), crews (153) and outage history are synthetic, anchored to real NRCan grid geometry and calibrated to realistic reliability (SAIFI 1.1–2.0, SAIDI 8–23 h/yr). All weather, wildfire, river and alert data is real open data (OGL-Canada). No customer data is used.

**Evaluators: start with [`evidence/`](evidence/README.md)**. It holds text output from every stage of the real run. **Deck:** [`deck/deck.pdf`](deck/deck.pdf).

## The app (Databricks App on Lakebase)
Built for three personas: the **storm desk coordinator**, the **depot supervisor** and the **operations director**.
- **Event bar:** hazard, first asset affected (countdown), peak, last asset clear, assets and customers at risk.
- **Map with time slider:** play the storm hour by hour, using the forecast for live events and the observed record for past storms. Assets show as under hazard now, upcoming or passed, with the hazard footprint drawn for each hour.
- **Outside-crew decision:** crews needed vs available, the request deadline, and arrival time. When outside crews would arrive too late, it says so and points to spare local crews.
- **Depot readiness** with shortfall and drive times. Click a depot to filter the map and list.
- **Prioritised asset list:** outage chance, hazard start, drive time, customers and overdue trims. Create work orders in bulk, written to Lakebase.
- **Work orders:** forward-only status changes, crew assignment, and time from creation to assignment, with an audit trail in Lakebase.
- **Shift briefing:** AI-written plan per region with deadlines, grounded only on scored facts and labelled as AI-generated.
- **Ask:** Genie over governed gold tables. **Model check:** backtest on real storms.

## End-to-end journey (one connected chain)
```
REAL PUBLIC DATA                                          SYNTHETIC "LGC SYSTEMS"
ECCC hourly obs (freezing rain), daily gusts,             asset registry on NRCan CanVec lines/stations,
city forecasts + alerts, NRCan fire hotspots,             depots and crews, outage history simulated
Water Survey river gauges, NRCan CanVec grid              from the real hazard record
        │  Lakeflow Job (serverless), every 6 h                │
        ▼                                                      ▼
  UC Volume raw/ ──► Lakeflow Declarative Pipeline (Auto Loader; expectations; H3 joins)
                     bronze_* → silver_* → gold_asset_hazard_daily / gold_asset_forecast_features / gold_outage_training
        ▼
  Unity Catalog: governed tags (Domain, classification), column comments and sensitivity, least-privilege grants, lineage
        ▼
  ML: HistGradientBoosting P(outage) → UC model @champion · time split · real-storm backtests · hazard timing
  GenAI: ai_query extracts ice/gust/rain amounts from ECCC text · grounded regional briefs
        ▼
  Lakebase Postgres: synced lb_asset_risk, lb_region_risk, lb_ai_briefs, lb_crews, lb_hazard_timeline
                     + native ops.work_orders, ops.work_order_events (app writes)
        ▼
  Genie space (8 gold tables)          Databricks App (FastAPI + HTML/JS, Leaflet map with time slider)
```

| Stage | Code |
|---|---|
| Lakeflow ingest + pipeline | `src/00_ingest_public.py`, `src/pipeline/grid_assurance_pipeline.py`, `resources/job.yml`, `resources/pipeline.yml` |
| Synthetic utility systems | `src/01_synthetic_assets.py`, `src/02_simulate_oms_history.py` |
| Unity Catalog governance | `src/06_governance.py` |
| ML (train, backtest, score, timing) | `src/03_train_score.py` |
| GenAI | `src/04a_ai_forecast_extraction.py`, `src/04b_ai_briefs.py` |
| Lakebase | `src/05_lakebase_publish.py` |
| Genie | `scripts/genie_setup.py`, `scripts/genie_benchmark.py` |
| App | `app/main.py`, `app/static/`, `resources/app.yml` |
| Evidence | `scripts/collect_evidence.py`, `scripts/app_smoke_test.sh` → `evidence/` |

## Docs
- [Value case and sources](docs/01_value_case.md) · [Early-warning evidence chain and value model](docs/02_early_warning_value.md) · [Sources](docs/sources.md)
- [Decisions and trade-offs](docs/03_decisions_tradeoffs.md) · [AI as a force multiplier](docs/04_ai_force_multiplier.md) · [Demo script and objection handling](docs/05_demo_script.md)

## Run it
```bash
databricks bundle deploy -t dev                   # workspace profile in databricks.yml
databricks bundle run grid_assurance_backfill     # 2013 → today public history (~6 min)
databricks bundle run grid_assurance_setup        # synthetic LGC registry + simulated outage history + pipeline
databricks bundle run grid_assurance_refresh      # live ingest → pipeline → GenAI → ML → briefs → Lakebase → governance (scheduled every 6 h)
python3 scripts/genie_setup.py && python3 scripts/genie_benchmark.py
databricks bundle run grid_assurance_app
python3 scripts/collect_evidence.py && ./scripts/app_smoke_test.sh
```
