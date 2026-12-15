# Build plan: Grid Asset Assurance & Risk Evaluator (Laurentian Grid Co.)

Workspace: `ct-demo` (FEVM serverless). Everything lives in one Unity Catalog schema, `grid_assurance`.

## Data sources
These are real public sources; each endpoint was checked on 2026-12-14.

| Source | Endpoint | Hazard |
|---|---|---|
| ECCC climate-hourly | `api.weather.gc.ca/collections/climate-hourly` | **Freezing rain and ice pellets** (`WEATHER_ENG_DESC`), temperature, precipitation. Verified on the Apr 2023 storm at YUL and YMX |
| ECCC climate-daily | `api.weather.gc.ca/collections/climate-daily` | Max wind gust (`SPEED_MAX_GUST`) |
| ECCC weather alerts | `api.weather.gc.ca/collections/weather-alerts` | Live freezing rain, wind and rain warnings |
| CWFIS (NRCan) | `cwfis.cfs.nrcan.gc.ca/downloads/hotspots/YYYYMMDD.csv`, `fwi_obs/current/...csv` | Wildfire hotspots and fire weather index |
| ECCC hydrometric | `api.weather.gc.ca/collections/hydrometric-daily-mean` | River level percentile (flood) |
| NRCan CanVec Res_MGT (QC 250K) | `ftp.maps.canada.ca/.../canvec_250K_QC_Res_MGT_shp.zip` | **Real** substations (70), power lines (949), plants (320), used to anchor geography |
| Canadian Disaster Database | open.canada.ca XLSX | Historical event and cost labels |

Synthetic data, anchored to real geography: the LGC asset registry (substations at CanVec stations, line segments on CanVec lines, synthetic feeders), customers served, asset condition and age, vegetation trim dates, outage history, crews and work orders.

## Pipeline
```
Lakeflow Job
 ├─ task 1 ingest_public (Python): APIs/files -> UC Volume /raw (JSON/CSV/SHP)
 ├─ task 2 Lakeflow Declarative Pipeline: bronze (Auto Loader) -> silver (typed, station-asset join) -> gold
 │     gold.asset_hazard_daily, gold.asset_risk_current, gold.region_risk_summary, gold.value_at_risk
 ├─ task 3 train/score (MLflow, UC model registry): outage probability per asset-day (GBM) -> gold.asset_risk_scored
 └─ task 4 genai_briefs: ai_query (Foundation Model API) -> crew pre-staging brief per region + per-asset rationale
Unity Catalog: tags (PII-free / public-OGL / synthetic), column comments, lineage, grants to an app service principal
Lakebase (Postgres): synced table from asset_risk_current (read-optimized) + native tables work_orders, crew_assignments (written by app)
Genie space: gold tables + instructions + sample questions ("Which substations face >6h freezing rain in the next 48h?")
Databricks App (FastAPI + HTML/JS): map with time slider, outside-crew decision, depot readiness, prioritised asset list, work orders -> Lakebase, shift briefing, Ask (Genie). (Initial plan was Streamlit; replaced after persona UX reviews. See docs/03.)
```

## Evidence (text) in `evidence/`
- Job run output logs and pipeline event summary
- Model metrics, including a backtest on the Apr 2023 and Mar 2025 ice storms
- Sample GenAI briefs as JSON
- Genie question/SQL/answer transcripts
- Lakebase query results showing work orders created from the app
- App API smoke-test log

## Deliverables
`deck/` (markdown, exported to PDF) and a README with the architecture and how to run it.
