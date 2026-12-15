# Databricks notebook source
# MAGIC %md
# MAGIC # 00 · Ingest public data → UC Volume (raw landing)
# MAGIC Pulls real, open Canadian hazard data for the Laurentian Grid Co. service territory
# MAGIC (southern Québec + eastern/central Ontario, bbox -80,43.5,-70,48.5) into
# MAGIC `/Volumes/<catalog>/<schema>/raw/...` as NDJSON/CSV. The Lakeflow Declarative Pipeline picks the files
# MAGIC up with Auto Loader.
# MAGIC
# MAGIC | Source | Publisher | Licence | Hazard |
# MAGIC |---|---|---|---|
# MAGIC | climate-hourly (weather type: *Freezing Rain*, *Ice Pellets*) | ECCC MSC GeoMet OGC API | OGL-Canada | Ice storm |
# MAGIC | climate-daily (max gust, precip) | ECCC | OGL-Canada | Wind / rain |
# MAGIC | hydrometric-daily-mean + realtime | ECCC Water Survey of Canada | OGL-Canada | Flood |
# MAGIC | citypageweather-realtime (24 h hourly + 6-day text forecasts) | ECCC | OGL-Canada | Forecast: all |
# MAGIC | weather-alerts (polygons + text) | ECCC | OGL-Canada | Forecast: all |
# MAGIC | CWFIS hotspots archive + daily, FWI daily | NRCan | OGL-Canada | Wildfire |
# MAGIC | CanVec Res_MGT 250K (power lines, transformer stations) | NRCan | OGL-Canada | Asset anchoring |
# MAGIC
# MAGIC `mode=backfill` loads 2013 → today. `mode=incremental` refreshes current-year observations and live forecast and alert snapshots.

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.dropdown("mode", "incremental", ["backfill", "incremental"])
dbutils.widgets.text("start_year", "2013")
dbutils.widgets.text("fire_start_year", "2019")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
MODE = dbutils.widgets.get("mode")
START_YEAR = int(dbutils.widgets.get("start_year"))
FIRE_START_YEAR = int(dbutils.widgets.get("fire_start_year"))
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
BBOX = (-80.0, 43.5, -70.0, 48.5)  # lon_min, lat_min, lon_max, lat_max
print(MODE, RAW)

# COMMAND ----------

import csv, io, json, os, time, zipfile, datetime as dt
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

API = "https://api.weather.gc.ca/collections"
CWFIS = "https://cwfis.cfs.nrcan.gc.ca/downloads"
NOW = dt.datetime.now(dt.timezone.utc)
RUN_TS = NOW.strftime("%Y%m%dT%H%M%SZ")
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "grid-asset-assurance-prototype/1.0"
LOG = {"run_ts": RUN_TS, "mode": MODE, "sources": {}}


def get(url, params=None, as_json=True, tries=5, timeout=120):
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r.json() if as_json else r.content
            if r.status_code == 404:
                return None
        except Exception as e:  # network hiccup → retry
            err = e
        time.sleep(2 ** i)
    raise RuntimeError(f"GET failed {url} {params}")


def ogc_items(collection, params, page=10000):
    """Page through an OGC API Features collection (offset paging; numberMatched is unreliable)."""
    out, offset = [], 0
    while True:
        p = dict(params, f="json", limit=page, offset=offset)
        d = get(f"{API}/{collection}/items", p)
        feats = (d or {}).get("features", [])
        for ft in feats:
            rec = dict(ft.get("properties") or {})
            g = ft.get("geometry") or {}
            if g.get("type") == "Point":
                rec["lon"], rec["lat"] = g["coordinates"][:2]
            elif g:
                rec["geometry_geojson"] = json.dumps(g)
            out.append(rec)
        if len(feats) < page:
            return out
        offset += page


def write_ndjson(subdir, name, records):
    if not records:
        return 0
    path = f"{RAW}/{subdir}"
    os.makedirs(path, exist_ok=True)
    with open(f"{path}/{name}.json", "w") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(records)


def log(source, **kw):
    LOG["sources"].setdefault(source, {}).update(kw)
    print(source, kw)

# COMMAND ----------

# MAGIC %md ## 1 · Weather stations that report *weather type* (needed to detect freezing rain)
# MAGIC Only staffed/NAV CANADA airport stations report `WEATHER_ENG_DESC`. These 21 stations were identified by querying
# MAGIC every hourly station in the bbox during the 29–31 Mar 2025 ice storm. Legacy IDs cover the same airports before station-ID changes.

# COMMAND ----------

WX_STATIONS = {
    # climate_id: site name (site groups legacy + current IDs)
    "7025251": "MONTREAL INTL A", "7034900": "MONTREAL MIRABEL INTL A", "7027329": "MONTREAL/ST-HUBERT",
    "7016293": "QUEBEC INTL A", "7016294": "QUEBEC INTL A", "7018561": "TROIS RIVIERES A", "7028123": "SHERBROOKE",
    "7032682": "OTTAWA GATINEAU A", "6106001": "OTTAWA INTL A", "6106000": "OTTAWA INTL A",
    "6158731": "TORONTO INTL A", "6158733": "TORONTO INTL A", "6158359": "TORONTO CITY CENTRE", "6155875": "OSHAWA",
    "6166415": "PETERBOROUGH A", "6158875": "TRENTON A", "6104149": "KINGSTON A", "6115529": "MUSKOKA",
    "6085701": "NORTH BAY A", "6085680": "NORTH BAY A", "6072223": "EARLTON A",
    "7086719": "ROUYN-NORANDA A", "7098605": "VAL D'OR A", "7060400": "BAGOTVILLE A",
}
HOURLY_PROPS = "CLIMATE_IDENTIFIER,STATION_NAME,UTC_DATE,LOCAL_DATE,TEMP,DEW_POINT_TEMP,PRECIP_AMOUNT,WIND_SPEED,WIND_DIRECTION,VISIBILITY,WEATHER_ENG_DESC,RELATIVE_HUMIDITY"
DAILY_PROPS = "CLIMATE_IDENTIFIER,STATION_NAME,LOCAL_DATE,MAX_TEMPERATURE,MIN_TEMPERATURE,MEAN_TEMPERATURE,TOTAL_PRECIPITATION,TOTAL_RAIN,TOTAL_SNOW,SNOW_ON_GROUND,SPEED_MAX_GUST,DIRECTION_MAX_GUST"

stations = ogc_items("climate-stations", {"bbox": ",".join(map(str, BBOX))})
stations = [s for s in stations if s.get("CLIMATE_IDENTIFIER") in WX_STATIONS]
for s in stations:
    s["SITE_NAME"] = WX_STATIONS[s["CLIMATE_IDENTIFIER"]]
    s["LATITUDE_DD"] = s["LATITUDE"] / 1e7 if s.get("LATITUDE") else s.get("lat")
    s["LONGITUDE_DD"] = s["LONGITUDE"] / 1e7 if s.get("LONGITUDE") else s.get("lon")
log("climate_stations", records=write_ndjson("climate_stations", f"stations_{RUN_TS}", stations))

# COMMAND ----------

# MAGIC %md ## 2 · Hourly + daily observations (per station, per year)

# COMMAND ----------

years = list(range(START_YEAR if MODE == "backfill" else NOW.year, NOW.year + 1))
if MODE == "incremental" and NOW.month == 1:
    years = [NOW.year - 1, NOW.year]


def pull_obs(kind, cid, year):
    end = min(dt.datetime(year + 1, 1, 1, tzinfo=dt.timezone.utc), NOW)
    if kind == "hourly":
        recs = ogc_items("climate-hourly", {"CLIMATE_IDENTIFIER": cid, "properties": HOURLY_PROPS,
                                             "datetime": f"{year}-01-01T00:00:00Z/{end:%Y-%m-%dT%H:%M:%SZ}"})
    else:
        recs = ogc_items("climate-daily", {"CLIMATE_IDENTIFIER": cid, "properties": DAILY_PROPS,
                                            "datetime": f"{year}-01-01/{end:%Y-%m-%d}"})
    return write_ndjson(f"eccc_{kind}", f"{cid}_{year}_{RUN_TS}", recs)


for kind in ["hourly", "daily"]:
    total, t0 = 0, time.time()
    with ThreadPoolExecutor(8) as ex:
        futs = [ex.submit(pull_obs, kind, cid, y) for cid in WX_STATIONS for y in years]
        for f in as_completed(futs):
            total += f.result()
    log(f"eccc_{kind}", records=total, station_years=len(futs), seconds=round(time.time() - t0))

# COMMAND ----------

# MAGIC %md ## 3 · Hydrometric (river discharge / level): active real-time stations in the territory

# COMMAND ----------

hstations = [s for s in ogc_items("hydrometric-stations", {"bbox": ",".join(map(str, BBOX))})
             if s.get("STATUS_EN") == "Active" and s.get("REAL_TIME") == 1]
log("hydro_stations", records=write_ndjson("hydro_stations", f"hydro_stations_{RUN_TS}", hstations))


def pull_hydro_daily(stn):
    recs = ogc_items("hydrometric-daily-mean", {"STATION_NUMBER": stn,
                                                 "properties": "STATION_NUMBER,DATE,LEVEL,DISCHARGE",
                                                 "datetime": f"{START_YEAR}-01-01/{NOW:%Y-%m-%d}"})
    return write_ndjson("hydro_daily", f"{stn}_{RUN_TS}", recs)


if MODE == "backfill":
    total, t0 = 0, time.time()
    with ThreadPoolExecutor(8) as ex:
        for f in as_completed([ex.submit(pull_hydro_daily, s["STATION_NUMBER"]) for s in hstations]):
            total += f.result()
    log("hydro_daily", records=total, stations=len(hstations), seconds=round(time.time() - t0))

# Real-time (5-min) last 3 days, bbox query → aggregated to daily in the pipeline
rt = ogc_items("hydrometric-realtime", {"bbox": ",".join(map(str, BBOX)),
                                         "properties": "STATION_NUMBER,DATETIME,LEVEL,DISCHARGE",
                                         "datetime": f"{(NOW - dt.timedelta(days=3)):%Y-%m-%dT%H:%M:%SZ}/{NOW:%Y-%m-%dT%H:%M:%SZ}"})
log("hydro_realtime", records=write_ndjson("hydro_realtime", f"realtime_{RUN_TS}", rt))

# COMMAND ----------

# MAGIC %md ## 4 · Forecasts and alerts (live snapshots)

# COMMAND ----------

def en(x):
    """ECCC city-page values are {'en':…, 'fr':…} dicts; return the English value."""
    if isinstance(x, dict):
        return x.get("en", x.get("value"))
    return x


def val(x):
    """Unwrap ECCC nested value structures like {'value': {'en': 20}}."""
    if isinstance(x, dict) and "value" in x:
        return en(x["value"])
    return en(x)


city = ogc_items("citypageweather-realtime", {"bbox": ",".join(map(str, BBOX))}, page=500)
for c in city:
    c["snapshot_ts"] = RUN_TS
log("citypage_forecast", records=write_ndjson("citypage", f"citypage_{RUN_TS}", city))

# Flatten to tidy records: hourly 24 h forecast, multi-day text periods, active city warnings
f_hourly, f_text, f_warn = [], [], []
for c in city:
    base = {"city_id": c.get("identifier"), "city_name": en(c.get("name")), "region": en(c.get("region")),
            "lon": c.get("lon"), "lat": c.get("lat"), "snapshot_ts": RUN_TS, "last_updated": c.get("lastUpdated")}
    for h in ((c.get("hourlyForecastGroup") or {}).get("hourlyForecasts") or []):
        wind = h.get("wind") or {}
        f_hourly.append({**base, "forecast_ts": h.get("timestamp"), "condition": en(h.get("condition")),
                         "pop_pct": val(h.get("lop")), "temp_c": val(h.get("temperature")),
                         "wind_kmh": val(wind.get("speed")), "gust_kmh": val(wind.get("gust")),
                         "wind_dir": val(wind.get("direction"))})
    fg = c.get("forecastGroup") or {}
    for i, p in enumerate(fg.get("forecasts") or []):
        f_text.append({**base, "period_index": i, "issued_ts": en(fg.get("timestamp")),
                       "period_name": en((p.get("period") or {}).get("textForecastName")),
                       "text_summary": en(p.get("textSummary"))})
    for wv in (c.get("warnings") or []) if isinstance(c.get("warnings"), list) else [c.get("warnings")]:
        if wv:
            f_warn.append({**base, "warning_json": json.dumps(wv, ensure_ascii=False)})
log("forecast_hourly", records=write_ndjson("forecast_hourly", f"fh_{RUN_TS}", f_hourly))
log("forecast_text", records=write_ndjson("forecast_text", f"ft_{RUN_TS}", f_text))

alerts = ogc_items("weather-alerts", {"bbox": ",".join(map(str, BBOX))}, page=1000)
for a in alerts:
    a["snapshot_ts"] = RUN_TS
log("weather_alerts", records=write_ndjson("alerts", f"alerts_{RUN_TS}", alerts))

# COMMAND ----------

# MAGIC %md ## 5 · Wildfire: CWFIS hotspots (annual archive in backfill, daily files for the last 14 days) and FWI

# COMMAND ----------

def in_bbox(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return BBOX[1] <= lat <= BBOX[3] and BBOX[0] <= lon <= BBOX[2]


def write_csv(subdir, name, header, rows):
    if not rows:
        return 0
    os.makedirs(f"{RAW}/{subdir}", exist_ok=True)
    with open(f"{RAW}/{subdir}/{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


HOT_COLS = ["rep_date", "lat", "lon", "source", "sensor", "frp", "fwi", "fuel", "ros", "hfi"]
if MODE == "backfill":
    for y in range(FIRE_START_YEAR, NOW.year):
        blob = get(f"{CWFIS}/hotspots/archive/{y}_hotspots.zip", as_json=False, timeout=600)
        if not blob:
            log(f"cwfis_hotspots_{y}", records=0, note="archive missing")
            continue
        zf = zipfile.ZipFile(io.BytesIO(blob))
        name = [n for n in zf.namelist() if n.endswith(".csv")][0]
        rows = []
        with zf.open(name) as fh:
            rdr = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"))
            for r in rdr:
                if in_bbox(r.get("lat"), r.get("lon")):
                    rows.append([r.get(c) for c in HOT_COLS])
        log(f"cwfis_hotspots_{y}", records=write_csv("cwfis_hotspots", f"archive_{y}_{RUN_TS}", HOT_COLS, rows),
            archive_mb=round(len(blob) / 1e6))
        del blob, zf

daily_rows = []
for d in range(14):
    day = (NOW - dt.timedelta(days=d)).strftime("%Y%m%d")
    content = get(f"{CWFIS}/hotspots/{day}.csv", as_json=False)
    if not content:
        continue
    for r in csv.DictReader(io.StringIO(content.decode("utf-8", "replace"))):
        if in_bbox(r.get("lat"), r.get("lon")):
            daily_rows.append([r.get(c) for c in HOT_COLS])
log("cwfis_hotspots_recent", records=write_csv("cwfis_hotspots", f"recent_{RUN_TS}", HOT_COLS, daily_rows))

fwi_rows, fwi_header = [], None
for d in range(1, 4):
    day = (NOW - dt.timedelta(days=d)).strftime("%Y%m%d")
    content = get(f"{CWFIS}/fwi_obs/current/cwfis_fwi_{day}.csv", as_json=False)
    if content:
        rdr = csv.reader(io.StringIO(content.decode("utf-8", "replace")))
        fwi_header = next(rdr)
        fwi_rows += list(rdr)
        break
log("cwfis_fwi", records=write_csv("cwfis_fwi", f"fwi_{RUN_TS}", fwi_header or [], fwi_rows))

# COMMAND ----------

# MAGIC %md ## 6 · Static reference data: CanVec power infrastructure (QC + ON) and Canadian Disaster Database

# COMMAND ----------

if MODE == "backfill":
    for pv in ["QC", "ON"]:
        blob = get(f"https://ftp.maps.canada.ca/pub/nrcan_rncan/vector/canvec/shp/Res_MGT/canvec_250K_{pv}_Res_MGT_shp.zip",
                   as_json=False, timeout=600)
        os.makedirs(f"{RAW}/canvec", exist_ok=True)
        with open(f"{RAW}/canvec/canvec_250K_{pv}_Res_MGT_shp.zip", "wb") as fh:
            fh.write(blob)
        log(f"canvec_{pv}", bytes=len(blob))
    cdd = get("https://open.canada.ca/data/dataset/1c3d15f9-9cfa-4010-8462-0d67e493d9b9/resource/"
              "c701e05e-4554-4c96-b7c9-0ec4a845fe91/download/cdd-extract-1.xlsx", as_json=False)
    if cdd:
        os.makedirs(f"{RAW}/cdd", exist_ok=True)
        with open(f"{RAW}/cdd/cdd-extract-1.xlsx", "wb") as fh:
            fh.write(cdd)
        log("canadian_disaster_database", bytes=len(cdd))

# COMMAND ----------

os.makedirs(f"{RAW}/_logs", exist_ok=True)
with open(f"{RAW}/_logs/ingest_{MODE}_{RUN_TS}.json", "w") as fh:
    json.dump(LOG, fh, indent=2)
print(json.dumps(LOG, indent=2))
dbutils.notebook.exit(json.dumps(LOG))
