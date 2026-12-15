# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Synthetic LGC asset registry, anchored to real geography
# MAGIC **Laurentian Grid Co. is fictional.** Everything this notebook writes is synthetic and simulates exports from an
# MAGIC EAM/GIS system (e.g. SAP PM + ArcGIS). Locations are anchored to real public geometry:
# MAGIC * **Transmission substations** = real NRCan CanVec *transformer stations* (QC + ON, 250K).
# MAGIC * **Transmission line segments** = real CanVec *power lines*, cut into about 20 km segments.
# MAGIC * **Distribution substations** = one per real town covered by an ECCC city-page forecast.
# MAGIC * **Feeders, depots, crews** = synthetic, placed around those.
# MAGIC
# MAGIC Output: CSV files in `/Volumes/<cat>/<schema>/raw/synthetic/<table>/`. The pipeline ingests them like any other source.

# COMMAND ----------

# MAGIC %pip install pyshp==2.3.1 shapely==2.0.6 pyproj --quiet

# COMMAND ----------

dbutils.widgets.text("catalog", "serverless_stable_bm48c2_catalog")
dbutils.widgets.text("schema", "grid_assurance")
dbutils.widgets.text("seed", "42")
CATALOG, SCHEMA = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
SEED = int(dbutils.widgets.get("seed"))
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
BBOX = (-80.0, 43.5, -70.0, 48.5)

import glob, io, json, math, os, zipfile, datetime as dt
import numpy as np, pandas as pd, shapefile
from shapely.geometry import shape, LineString
from shapely.ops import substring

rng = np.random.default_rng(SEED)
RUN_TS = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def in_bbox(lon, lat):
    return BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))

# COMMAND ----------

# MAGIC %md ## Read CanVec layers straight from the zip in the Volume

# COMMAND ----------

def read_layer(pv, layer):
    zf = zipfile.ZipFile(f"{RAW}/canvec/canvec_250K_{pv}_Res_MGT_shp.zip")
    base = [n for n in zf.namelist() if n.endswith(f"/{layer}.shp")][0][:-4]
    prj = zf.read(base + ".prj").decode() if base + ".prj" in zf.namelist() else ""
    r = shapefile.Reader(shp=io.BytesIO(zf.read(base + ".shp")), dbf=io.BytesIO(zf.read(base + ".dbf")),
                         shx=io.BytesIO(zf.read(base + ".shx")))
    fields = [f[0] for f in r.fields[1:]]
    recs = [(dict(zip(fields, sr.record)), shape(sr.shape.__geo_interface__)) for sr in r.iterShapeRecords()]
    if prj.startswith("PROJCS"):  # projected CRS → reproject to lon/lat
        from pyproj import CRS, Transformer
        from shapely.ops import transform
        tf = Transformer.from_crs(CRS.from_wkt(prj), "EPSG:4326", always_xy=True).transform
        recs = [(a, transform(tf, g)) for a, g in recs]
    return recs, prj

ts_recs, lines = [], []
for pv in ["QC", "ON"]:
    recs, prj = read_layer(pv, "transformer_station_0")
    print(pv, "transformer stations:", len(recs), "| CRS:", prj[:60])
    for attrs, geom in recs:
        c = geom.centroid
        if in_bbox(c.x, c.y):
            ts_recs.append({"prov": pv, "lon": c.x, "lat": c.y, **{k: str(v) for k, v in attrs.items()}})
    recs, _ = read_layer(pv, "power_line_1")
    print(pv, "power lines:", len(recs))
    for attrs, geom in recs:
        if geom.is_empty:
            continue
        mid = geom.interpolate(0.5, normalized=True)
        if in_bbox(mid.x, mid.y):
            lines.append((pv, attrs, geom))

print("in territory → transmission stations:", len(ts_recs), "power lines:", len(lines))
print("CanVec station attribute names:", list(ts_recs[0].keys()) if ts_recs else None)

# COMMAND ----------

# MAGIC %md ## Towns (ECCC city-page locations) → distribution substations

# COMMAND ----------

city_files = sorted(glob.glob(f"{RAW}/citypage/*.json"))
towns = {}
for line in open(city_files[-1]):
    c = json.loads(line)
    nm = (c.get("name") or {}).get("en") if isinstance(c.get("name"), dict) else c.get("name")
    reg = (c.get("region") or {}).get("en") if isinstance(c.get("region"), dict) else c.get("region")
    if c.get("lon") is not None and in_bbox(c["lon"], c["lat"]):
        towns[c["identifier"]] = {"city_id": c["identifier"], "town": nm, "region": reg, "lon": c["lon"], "lat": c["lat"]}
towns = pd.DataFrame(towns.values()).sort_values("city_id").reset_index(drop=True)  # deterministic IDs across runs
print("towns:", len(towns))

BIG = {"Montréal": 9, "Toronto": 9, "Ottawa (Kanata - Orléans)": 6, "Québec": 6, "Laval": 5, "Gatineau": 4,
       "Longueuil": 4, "Mississauga": 6, "Brampton": 5, "Markham": 4, "Vaughan": 4, "Oshawa": 3, "Sherbrooke": 3,
       "Trois-Rivières": 3, "Kingston": 3, "Peterborough": 3, "Barrie": 3, "Saguenay": 3, "Lévis": 3}
w = np.array([BIG.get(t, 1.0) for t in towns.town]) * rng.lognormal(0, 0.6, len(towns))
TOTAL_CUSTOMERS = 1_400_000
towns["customers"] = np.maximum(800, np.round(TOTAL_CUSTOMERS * w / w.sum())).astype(int)

# COMMAND ----------

# MAGIC %md ## Build the registry

# COMMAND ----------

ts = pd.DataFrame(ts_recs).reset_index(drop=True)
ts["asset_id"] = [f"LGC-TS-{i+1:04d}" for i in range(len(ts))]
d_ts = haversine_km(towns.lat.values[:, None], towns.lon.values[:, None], ts.lat.values[None, :], ts.lon.values[None, :])
towns["parent_ts"] = ts.asset_id.values[d_ts.argmin(axis=1)]

ds = towns.copy()
ds["asset_id"] = [f"LGC-DS-{i+1:04d}" for i in range(len(ds))]
ds["lat"] = ds.lat + rng.normal(0, 0.01, len(ds))  # ~1 km jitter from town centre
ds["lon"] = ds.lon + rng.normal(0, 0.014, len(ds))

# depots: one per significant town, spread so most assets are within ~1-2 h drive
# greedy coverage: largest towns first, skip a town if a depot already sits within 45 km
cand = towns.sort_values("customers", ascending=False).reset_index(drop=True)
picked = []
for i, r in cand.iterrows():
    if all(haversine_km(r.lat, r.lon, cand.lat[j], cand.lon[j]) > 45 for j in picked):
        picked.append(i)
    if len(picked) >= 36:
        break
depots = cand.loc[picked].reset_index(drop=True)
depots["depot_id"] = [f"DEP-{i+1:02d}" for i in range(len(depots))]
depots["line_crews"] = np.clip(np.round(depots.customers / 15000), 2, 30).astype(int)
depots["veg_crews"] = np.clip(np.round(depots.line_crews * 0.5), 1, 15).astype(int)
depots["inspection_crews"] = np.clip(np.round(depots.line_crews * 0.3), 1, 9).astype(int)


def nearest_depot(lat, lon):
    d = haversine_km(np.asarray(lat)[:, None], np.asarray(lon)[:, None], depots.lat.values[None, :], depots.lon.values[None, :])
    return depots.depot_id.values[d.argmin(axis=1)]


assets = []
REG = dict(zip(towns.city_id, towns.region))
today = dt.date(2026, 12, 1)

def common(n, kind):
    """Synthetic condition/age/vegetation attributes with realistic correlations."""
    install = rng.integers(1955, 2022, n)
    age = 2026 - install
    cond = np.clip(np.round(5 - age / 22 + rng.normal(0, 0.8, n)), 1, 5).astype(int)  # 1=poor … 5=excellent
    veg = np.clip(rng.beta(2, 3, n) + (0.15 if kind in ("FEEDER", "TRANSMISSION_LINE_SEGMENT") else -0.2), 0, 1)
    trim_days = rng.integers(30, 365 * 6, n)
    return install, cond, veg, [str(today - dt.timedelta(days=int(x))) for x in trim_days]

# transmission substations
n = len(ts); inst, cond, veg, trim = common(n, "TS")
ts_cust = towns.groupby("parent_ts").customers.sum()
for i, r in ts.iterrows():
    assets.append(dict(asset_id=r.asset_id, asset_type="TRANSMISSION_SUBSTATION", name=f"Poste {r.asset_id[-4:]}",
                       lat=r.lat, lon=r.lon, province=r.prov, voltage_kv=int(rng.choice([120, 230, 315, 735], p=[.45, .3, .2, .05])),
                       install_year=int(inst[i]), condition_score=int(cond[i]), overhead_pct=0.0, veg_density=float(veg[i] * 0.3),
                       last_veg_trim_date=trim[i], in_floodplain=bool(rng.random() < 0.08), length_km=0.0,
                       customers_served=int(ts_cust.get(r.asset_id, 0)), critical_facilities=int(rng.poisson(2)),
                       parent_asset_id=None, source_ref="NRCan CanVec transformer_station_0"))

# distribution substations
n = len(ds); inst, cond, veg, trim = common(n, "DS")
for i, r in ds.reset_index(drop=True).iterrows():
    assets.append(dict(asset_id=r.asset_id, asset_type="DISTRIBUTION_SUBSTATION", name=f"{r.town} DS",
                       lat=r.lat, lon=r.lon, province="QC" if r.city_id.startswith("qc") else "ON", voltage_kv=25,
                       install_year=int(inst[i]), condition_score=int(cond[i]), overhead_pct=0.0, veg_density=float(veg[i] * 0.3),
                       last_veg_trim_date=trim[i], in_floodplain=bool(rng.random() < 0.12), length_km=0.0,
                       customers_served=int(r.customers), critical_facilities=int(rng.poisson(1)),
                       parent_asset_id=r.parent_ts, source_ref=f"ECCC city page {r.city_id}"))

    # feeders radiating from each DS
    nf = int(np.clip(np.round(r.customers / 4000), 3, 14))
    split = rng.dirichlet(np.ones(nf)) * r.customers
    for k in range(nf):
        dist_km, bearing = rng.uniform(2, 18), rng.uniform(0, 2 * math.pi)
        flat = r.lat + dist_km / 111 * math.cos(bearing)
        flon = r.lon + dist_km / (111 * math.cos(math.radians(r.lat))) * math.sin(bearing)
        fi, fc, fv, ft = common(1, "FEEDER")
        rural = dist_km > 9
        assets.append(dict(asset_id=f"{r.asset_id.replace('DS', 'FD')}-{k+1:02d}", asset_type="FEEDER",
                           name=f"{r.town} F{k+1:02d}", lat=flat, lon=flon,
                           province="QC" if r.city_id.startswith("qc") else "ON", voltage_kv=25,
                           install_year=int(fi[0]), condition_score=int(fc[0]),
                           overhead_pct=float(np.clip(rng.normal(0.9 if rural else 0.6, 0.1), 0.1, 1.0)),
                           veg_density=float(np.clip(fv[0] + (0.2 if rural else 0), 0, 1)), last_veg_trim_date=ft[0],
                           in_floodplain=bool(rng.random() < 0.06), length_km=float(round(dist_km * rng.uniform(1.5, 3), 1)),
                           customers_served=int(max(50, split[k])), critical_facilities=int(rng.poisson(0.3)),
                           parent_asset_id=r.asset_id, source_ref="synthetic"))

# transmission line segments (~20 km) along real CanVec lines
seg_rows = []
for pv, attrs, geom in lines:
    geoms = list(geom.geoms) if geom.geom_type.startswith("Multi") else [geom]
    for g in geoms:
        L_km = g.length * 111 * math.cos(math.radians(g.centroid.y)) * 0.85  # rough deg→km
        nseg = max(1, int(round(L_km / 20)))
        for s in range(nseg):
            piece = substring(g, s / nseg, (s + 1) / nseg, normalized=True)
            mid = piece.interpolate(0.5, normalized=True)
            if in_bbox(mid.x, mid.y):
                seg_rows.append((pv, mid.x, mid.y, L_km / nseg))
n = len(seg_rows); inst, cond, veg, trim = common(n, "TRANSMISSION_LINE_SEGMENT")
seg = pd.DataFrame(seg_rows, columns=["prov", "lon", "lat", "len_km"])
d_seg = haversine_km(seg.lat.values[:, None], seg.lon.values[:, None], ts.lat.values[None, :], ts.lon.values[None, :])
seg["parent_ts"] = ts.asset_id.values[d_seg.argmin(axis=1)]
for i, r in seg.iterrows():
    assets.append(dict(asset_id=f"LGC-TL-{i+1:05d}", asset_type="TRANSMISSION_LINE_SEGMENT", name=f"Line seg {i+1:05d}",
                       lat=r.lat, lon=r.lon, province=r.prov, voltage_kv=int(rng.choice([120, 230, 315, 735], p=[.4, .3, .2, .1])),
                       install_year=int(inst[i]), condition_score=int(cond[i]), overhead_pct=1.0, veg_density=float(veg[i]),
                       last_veg_trim_date=trim[i], in_floodplain=bool(rng.random() < 0.04), length_km=float(round(r.len_km, 1)),
                       customers_served=int(0.35 * ts_cust.get(r.parent_ts, 0)), critical_facilities=0,
                       parent_asset_id=r.parent_ts, source_ref="NRCan CanVec power_line_1 (segmented)"))

A = pd.DataFrame(assets)
A["depot_id"] = nearest_depot(A.lat.values, A.lon.values)
A["structure_type"] = np.where(A.asset_type.isin(["FEEDER"]), "wood_pole",
                       np.where(A.asset_type == "TRANSMISSION_LINE_SEGMENT",
                                rng.choice(["steel_lattice", "wood_h_frame"], len(A), p=[.7, .3]), "station"))
print(A.asset_type.value_counts().to_string())
print("total customers on DS:", int(A[A.asset_type == "DISTRIBUTION_SUBSTATION"].customers_served.sum()))

# COMMAND ----------

# crews table (one row per crew)
crews = []
for _, d in depots.iterrows():
    for kind, cnt in [("LINE", d.line_crews), ("VEGETATION", d.veg_crews), ("INSPECTION", d.inspection_crews)]:
        for j in range(int(cnt)):
            crews.append(dict(crew_id=f"{d.depot_id}-{kind[0]}{j+1:02d}", depot_id=d.depot_id, crew_type=kind,
                              crew_size=2 if kind != "LINE" else 3, home_lat=d.lat, home_lon=d.lon))
crews = pd.DataFrame(crews)
depots_out = depots[["depot_id", "town", "region", "lat", "lon", "line_crews", "veg_crews", "inspection_crews"]]


def save(df, table):
    os.makedirs(f"{RAW}/synthetic/{table}", exist_ok=True)
    p = f"{RAW}/synthetic/{table}/{table}_{RUN_TS}.csv"
    df.to_csv(p, index=False)
    print("wrote", len(df), "→", p)

save(A, "assets"); save(depots_out, "depots"); save(crews, "crews")
os.makedirs(f"{RAW}/synthetic/oms_outages", exist_ok=True)  # populated by 02; must exist for Auto Loader
for _old in glob.glob(f"{RAW}/synthetic/assets/*.csv") + glob.glob(f"{RAW}/synthetic/depots/*.csv") + glob.glob(f"{RAW}/synthetic/crews/*.csv"):
    if RUN_TS not in _old:
        os.remove(_old)  # keep exactly one registry snapshot
summary = {"assets": A.asset_type.value_counts().to_dict(), "depots": len(depots_out), "crews": len(crews),
           "customers_total": int(A[A.asset_type == "DISTRIBUTION_SUBSTATION"].customers_served.sum())}
print(json.dumps(summary, indent=2))
dbutils.notebook.exit(json.dumps(summary))
