"""Generates ../tempe_bus_stops_eda.ipynb from scratch.

Usage (from the repo root, with the raw CSVs present):
    python scripts/build_notebook.py
    jupyter nbconvert --to notebook --execute --inplace tempe_bus_stops_eda.ipynb
"""
import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []
def md(s): cells.append(nbf.v4.new_markdown_cell(s.strip("\n")))
def code(s): cells.append(nbf.v4.new_code_cell(s.strip("\n")))

md(r"""
# Optimizing Tempe Bus Stops — EDA & Data Integration
**Data4Good** · Valley Metro GTFS (feed 2026-10-26 → 2027-01-24) + MAG travel-time reliability + stop ridership, city boundary, traffic counts and ACS (added later)

> ### Key takeaway
> **Within Tempe, the opportunity is improving existing stops and bus reliability rather than adding coverage.**
>
> * Inside Tempe's official city limits, only ~12% of road segments lack a stop within 400 m (¼ mile).
> * 9 of the 15 most-delayed segments already have a stop within ~110 m. The problem there is buses stuck in arterial traffic, not missing stops.
> * Only **3 segments** in Tempe combine top-quartile delay with no stop of *any* city within 400 m: two on W Warner Rd and one on E Guadalupe Rd. The earlier Guadalupe/Avenida del Yaqui flags turned out to be just outside the city.
> * Ridership points to **consolidation** more than expansion. 27% of stops average under 1 boarding/day, and the top 10% of stops carry 53% of boardings. The busy stops are where upgrades will reach the most riders.
>
> *Details: Part 2.4–2.5 (`stop_master`, `segment_master`) and the Part 3 wrap-up.*

**Notebook outline**
1. **Part 1 — EDA**: one section per file (shape, dtypes, missing values, duplicates, distributions, plots). Sections 1.10–1.13 cover the newer files.
2. **Part 2 — Integration**:
   * key-based GTFS joins with match rates;
   * spatial joins (EPSG:26912): MAG ↔ stops, ridership ↔ stops, the city boundary;
   * a name-based join of traffic counts to MAG roads;
   * two master tables saved to `outputs/`.
3. **Part 3 — Wrap-up**: findings, join quality, limitations.

Conventions: every `stop_id` / `trip_id` is read as a string (some are like `SKTR1`). GTFS times are converted to *seconds past midnight* because they can exceed 24:00:00.
""")

code(r"""
import json, re, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import geopandas as gpd
import folium
from shapely.geometry import shape, Point, Polygon

warnings.filterwarnings("ignore")
pd.set_option("display.max_columns", 30)
pd.set_option("display.width", 160)
pd.set_option("display.max_colwidth", 60)

DATA = Path.cwd()             # run from the folder holding the raw CSVs (see README)
OUT = DATA / "outputs"
OUT.mkdir(exist_ok=True)

UTM = "EPSG:26912"            # NAD83 / UTM 12N, meters
WALK_M = 400                  # ~1/4 mile walk shed
WEEKDAY = "20261104"          # Wed, avoids Thanksgiving week (Nov 23-27)
SATURDAY = "20261107"
PEAKS = [(7*3600, 9*3600), (16*3600, 18*3600)]

# Validated categorical palette (fixed order) + text inks
PAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
INK, INK2 = "#0b0b0b", "#52514e"
sns.set_theme(style="whitegrid", rc={
    "axes.edgecolor": "#d9d8d4", "grid.color": "#ecebe8", "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK,
    "axes.titlesize": 11, "axes.titleweight": "bold", "figure.facecolor": "#fcfcfb",
    "axes.facecolor": "#fcfcfb", "lines.linewidth": 2})
sns.set_palette(PAL)
BLUE = PAL[0]

ID_DTYPES = {"stop_id": str, "trip_id": str, "route_id": str, "service_id": str,
             "shape_id": str, "area_id": str, "parent_station": str,
             "from_stop_id": str, "to_stop_id": str, "agency_id": str, "block_id": str}

def load(name, **kw):
    return pd.read_csv(DATA / name, dtype=ID_DTYPES, **kw)

def profile(df, name):
    # Compact profile: shape, dtypes, missing, duplicates
    print(f"{name}: {df.shape[0]:,} rows x {df.shape[1]} cols | full-row duplicates: {df.duplicated().sum():,}")
    p = pd.DataFrame({"dtype": df.dtypes.astype(str), "missing": df.isna().sum(),
                      "missing_%": (df.isna().mean()*100).round(1), "n_unique": df.nunique()})
    return p

def to_seconds(s):
    # 'HH:MM:SS' (HH may exceed 24) -> seconds past service-day midnight
    parts = s.str.split(":", expand=True).astype("int64")
    return parts[0]*3600 + parts[1]*60 + parts[2]

join_log = []   # collect join match rates for the wrap-up
def log_join(left, right, key, n_left, n_matched, note=""):
    join_log.append({"left": left, "right": right, "key": key, "left_rows": n_left,
                     "matched": n_matched, "match_rate_%": round(100*n_matched/max(n_left,1), 2), "note": note})
""")

md(r"""
## 0. Dataset guide (`dataset_explanations.csv`)
This file is metadata about the other 17 files. Its `records` column is compared with the actual row counts below. Some counts are stale; for example, `stop_times.csv` actually has about 2× the stated rows.
""")
code(r"""
expl = load("dataset_explanations.csv")
def nrows(f):
    with open(DATA / f, "rb") as fh:
        return sum(1 for _ in fh) - 1
expl["actual_lines"] = expl["file_name"].map(nrows)
expl["matches_stated"] = expl["records"] == expl["actual_lines"]
expl[["file_name", "records", "actual_lines", "matches_stated", "caution"]]
""")
code(r"""
# Files in the folder that the guide does not describe (added later)
new_files = sorted(set(p.name for p in DATA.glob("*.csv")) - set(expl.file_name) - {"dataset_explanations.csv"})
pd.DataFrame({"file_name": new_files, "actual_lines": [nrows(f) for f in new_files],
              "covered_in": ["1.10" if "boundary" in f else "1.11" if "ridership" in f else "1.12" if "Traffic" in f else "1.13" for f in new_files]})
""")
md(r"""
> Physical line counts can exceed record counts slightly when quoted fields contain newlines. The large gaps (stop_times, trips, calendar_dates, shapes, areas, stop_areas, directions) suggest the guide was written for an older or filtered extract. **This notebook uses the actual files.**

---
# PART 1 — Exploratory Data Analysis
## 1.1 Tempe stops (`tempe_valley_metro_stops.csv`)
""")
code(r"""
tstops = load("tempe_valley_metro_stops.csv")
profile(tstops, "tempe_stops")
""")
code(r"""
tstops[["stop_id", "stop_name", "stop_desc", "stop_lat", "stop_lon", "jurisdiction", "equipment"]].head()
""")
md(r"""
**`stop_desc` parsing.** The text follows the pattern `<travel direction> <street> & <position> <cross street>`, e.g. `EB Baseline Rd & FS Terry Ln`.
* Direction: NB/SB/EB/WB.
* Position: **FS** = far side of the intersection, **NS** = near side, **AT** = at a location or station, **MB** = mid-block.
""")
code(r"""
tstops["dir"] = tstops["stop_desc"].str.extract(r"^(NB|SB|EB|WB)\b", expand=False).fillna("other")
tstops["position"] = tstops["stop_desc"].str.extract(r"&\s*(FS|NS|AT|MB)\b", expand=False).fillna("unspecified")
tstops["flag_zone"] = tstops["stop_desc"].str.contains("Flag Zone", case=False, na=False)
tstops["has_equipment_value"] = tstops["equipment"].notna()

print("Travel direction:", tstops["dir"].value_counts().to_dict())
print("Position       :", tstops["position"].value_counts().to_dict())
print("Flag zones     :", int(tstops["flag_zone"].sum()))
print("Equipment field:", tstops["equipment"].value_counts(dropna=False).to_dict())
print("stop_ids non-numeric:", tstops.loc[~tstops.stop_id.str.isdigit(), "stop_id"].tolist()[:10])
print("Lat range", tstops.stop_lat.min().round(4), "-", tstops.stop_lat.max().round(4),
      "| Lon range", tstops.stop_lon.min().round(4), "-", tstops.stop_lon.max().round(4))
""")
code(r"""
fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
vc = tstops["dir"].value_counts()
axes[0].barh(vc.index[::-1], vc.values[::-1], color=BLUE, height=0.6)
axes[0].set_title("Tempe stops by travel direction"); axes[0].set_xlabel("stops")
vc = tstops["position"].value_counts()
axes[1].barh(vc.index[::-1], vc.values[::-1], color=BLUE, height=0.6)
axes[1].set_title("Tempe stops by position relative to intersection"); axes[1].set_xlabel("stops")
for ax in axes:
    for c in ax.containers: ax.bar_label(c, padding=3, color=INK2, fontsize=9)
plt.tight_layout(); plt.show()
""")
md(r"""
**Equipment coverage.** The `equipment` column is populated for only ~12% of stops, and every populated value is `0`. It cannot be used to tell which stops have shelters or benches. A separate amenity inventory would be needed.

**Map of all 907 Tempe stops.** Blue = far side, orange = near side, green = at/station, grey = unspecified.
""")
code(r"""
pos_color = {"FS": PAL[0], "NS": PAL[1], "AT": PAL[2], "MB": PAL[6], "unspecified": "#8a8984"}
m = folium.Map(location=[tstops.stop_lat.mean(), tstops.stop_lon.mean()], zoom_start=12, tiles="CartoDB positron")
for r in tstops.itertuples():
    folium.CircleMarker([r.stop_lat, r.stop_lon], radius=3, weight=0, fill=True, fill_opacity=0.85,
                        fill_color=pos_color.get(r.position, "#8a8984"),
                        tooltip=f"{r.stop_id} · {r.stop_desc}").add_to(m)
m
""")

md(r"""
## 1.2 All Valley Metro stops (`stops.csv`)
""")
code(r"""
stops = load("stops.csv")
profile(stops, "stops")
""")
code(r"""
print("location_type:", stops.location_type.value_counts().to_dict())
print("Top jurisdictions:", stops.jurisdiction.value_counts().head(8).to_dict())
print("Duplicate stop_id:", stops.stop_id.duplicated().sum())
fig, ax = plt.subplots(figsize=(6, 5.5))
other = stops[stops.jurisdiction != "Tempe"]
ax.scatter(other.stop_lon, other.stop_lat, s=1, color="#bdbcb6", label="Other jurisdictions")
ax.scatter(tstops.stop_lon, tstops.stop_lat, s=2, color=BLUE, label="Tempe")
ax.set_title("Valley Metro stops: Tempe vs. the rest of the region"); ax.legend(frameon=False, markerscale=6)
ax.set_xlabel("lon"); ax.set_ylabel("lat"); plt.tight_layout(); plt.show()
""")
code(r"""
# Verify: Tempe file is a subset of stops.csv
chk = tstops[["stop_id", "stop_lat", "stop_lon", "stop_name"]].merge(
    stops[["stop_id", "stop_lat", "stop_lon", "stop_name"]], on="stop_id", how="left", suffixes=("_t", "_s"), indicator=True)
in_stops = (chk["_merge"] == "both").sum()
same_xy = np.isclose(chk.stop_lat_t, chk.stop_lat_s).sum()
print(f"Tempe stop_ids found in stops.csv: {in_stops}/{len(tstops)} | identical coordinates: {same_xy}")
print("stops.csv rows tagged jurisdiction=='Tempe':", (stops.jurisdiction == "Tempe").sum())
log_join("tempe_valley_metro_stops", "stops", "stop_id", len(tstops), in_stops, "subset verified")
""")

md(r"""
## 1.3 MAG travel-time reliability, Tempe area (`mag_travel_time_reliability_tempe_area.csv`)
Key metrics:
* `daily_delay`: delay per day; units are not documented, likely vehicle-hours.
* `peak_tti`: travel-time index, peak travel time ÷ free-flow travel time.
* `peak_pti`: planning-time index, 95th-percentile travel time ÷ free-flow.
* `peak_lottr`: level of travel-time reliability.
* `average_speed` and `free_flow_speed` (mph).

Geometry is stored as GeoJSON text.
""")
code(r"""
mag_raw = pd.read_csv(DATA / "mag_travel_time_reliability_tempe_area.csv", dtype={"xd_segment_id": str})
mag_raw["route_id"] = mag_raw["route_id"].str.split().str.join(" ")   # collapse internal padding
# 7 metric-less rows share the placeholder id 'no_source' -> give each its own id so they are not dissolved together
ns = mag_raw.xd_segment_id.eq("no_source")
print("rows with xd_segment_id == 'no_source':", int(ns.sum()))
mag_raw.loc[ns, "xd_segment_id"] = "no_source_" + mag_raw.loc[ns, "objectid"].astype(str)
profile(mag_raw.drop(columns="geometry_geojson"), "mag_tempe")
""")
code(r"""
METRICS = ["daily_delay", "peak_tti", "peak_pti", "peak_lottr", "average_speed", "free_flow_speed", "miles"]
missing = mag_raw[mag_raw[METRICS].isna().any(axis=1)]
print(f"Rows missing metrics: {len(missing)} ->", missing[["objectid", "xd_segment_id", "functional_classification"]].to_dict("records")[:7])
print("objectid unique:", mag_raw.objectid.is_unique, "| xd_segment_id duplicated rows:", mag_raw.xd_segment_id.duplicated().sum())
nondup_cols = [c for c in mag_raw.columns if c not in ("objectid", "geometry_geojson", "SHAPE__Length")]
print("Rows that are exact duplicates once geometry/objectid are ignored:", mag_raw[nondup_cols].duplicated().sum())
mag_raw[METRICS].describe().T.round(2)
""")
md(r"""
**Grain:** each row (`objectid`) is a *geometry piece*. Long XD segments are split into several pieces, and every piece repeats the same metrics. Counting rows would double-count delay, so all segment-level analysis below dissolves the pieces to **one row per `xd_segment_id`**.
""")
code(r"""
mag_raw["geometry"] = mag_raw["geometry_geojson"].map(lambda s: shape(json.loads(s)))
mag_pieces = gpd.GeoDataFrame(mag_raw.drop(columns="geometry_geojson"), geometry="geometry", crs="EPSG:4326")

first_cols = ["road_name", "route_id", "functional_classification", "functional_classification_code"] + METRICS
mag = (mag_pieces.dissolve(by="xd_segment_id", aggfunc={**{c: "first" for c in first_cols},
                                                       "objectid": "count", "SHAPE__Length": "sum"})
                 .rename(columns={"objectid": "n_pieces"}).reset_index())
mag["speed_ratio"] = mag["average_speed"] / mag["free_flow_speed"]
print(f"{len(mag_pieces):,} pieces -> {len(mag):,} unique XD segments; {mag.daily_delay.isna().sum()} segments without metrics")
mag["functional_classification"].value_counts()
""")
code(r"""
FC_ORDER = ["Interstate", "Other Freeways and Expressways", "Other Principal Arterial", "Minor Arterial", "Major Collector"]
FC_COLOR = dict(zip(FC_ORDER, PAL))
mv = mag.dropna(subset=["daily_delay"])
fig, axes = plt.subplots(1, 3, figsize=(14, 4))
for ax, col in zip(axes, ["daily_delay", "peak_tti", "peak_pti"]):
    sns.boxplot(data=mv, y="functional_classification", x=col, order=FC_ORDER, palette=FC_COLOR,
                ax=ax, fliersize=2, width=0.55, linewidth=1)
    ax.set_title(col); ax.set_ylabel("")
    if ax is not axes[0]: ax.set_yticklabels([])
plt.suptitle("Congestion metrics by functional classification (one row per XD segment)", x=0.01, ha="left", fontsize=12)
plt.tight_layout(); plt.show()
mv.groupby("functional_classification")[["daily_delay", "peak_tti", "peak_pti", "speed_ratio"]].median().round(2).reindex(FC_ORDER)
""")
code(r"""
fig, ax = plt.subplots(figsize=(6.5, 5.5))
for fc in FC_ORDER:
    d = mv[mv.functional_classification == fc]
    ax.scatter(d.free_flow_speed, d.average_speed, s=10, alpha=0.7, color=FC_COLOR[fc], label=f"{fc} ({len(d)})")
lim = [mv[["free_flow_speed", "average_speed"]].min().min() - 2, mv[["free_flow_speed", "average_speed"]].max().max() + 2]
ax.plot(lim, lim, color="#8a8984", lw=1, ls="--"); ax.text(lim[1]-1, lim[1]-4, "avg = free flow", ha="right", color=INK2, fontsize=8)
ax.set_xlabel("free-flow speed (mph)"); ax.set_ylabel("average speed (mph)")
ax.set_title("Average vs. free-flow speed"); ax.legend(frameon=False, fontsize=8)
plt.tight_layout(); plt.show()
""")
code(r"""
top15 = mv.nlargest(15, "daily_delay")[["xd_segment_id", "road_name", "functional_classification",
                                         "daily_delay", "peak_tti", "peak_pti", "average_speed", "free_flow_speed", "miles"]]
top15.round(2).reset_index(drop=True)
""")
code(r"""
fig, ax = plt.subplots(figsize=(8, 5))
lbl = top15.road_name + " · " + top15.xd_segment_id.str[-5:]
ax.barh(lbl[::-1], top15.daily_delay[::-1], color=[FC_COLOR[f] for f in top15.functional_classification[::-1]], height=0.65)
ax.set_title("Top 15 most-delayed XD segments (Tempe area)"); ax.set_xlabel("daily_delay")
handles = [plt.Rectangle((0, 0), 1, 1, color=FC_COLOR[f]) for f in FC_ORDER if f in set(top15.functional_classification)]
ax.legend(handles, [f for f in FC_ORDER if f in set(top15.functional_classification)], frameon=False, fontsize=8, loc="lower right")
plt.tight_layout(); plt.show()
""")
md("**Map of MAG segments colored by `daily_delay`** (single-hue ramp, light = low, dark = high; grey = no data).")
code(r"""
import branca.colormap as cm
q = mv.daily_delay.quantile([0, .25, .5, .75, .9, 1]).values
cmap = cm.StepColormap(["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"], index=list(q), vmin=q[0], vmax=q[-1],
                       caption="daily_delay (quantile bins)")
m = folium.Map(location=[33.40, -111.93], zoom_start=12, tiles="CartoDB positron")
geo = mag[["xd_segment_id", "road_name", "functional_classification", "daily_delay", "peak_tti", "geometry"]].copy()
geo["geometry"] = geo.geometry.simplify(0.00005)
folium.GeoJson(geo.to_json(), style_function=lambda f: {
        "color": cmap(f["properties"]["daily_delay"]) if f["properties"]["daily_delay"] is not None else "#bdbcb6",
        "weight": 3, "opacity": 0.9},
    tooltip=folium.GeoJsonTooltip(["road_name", "functional_classification", "daily_delay", "peak_tti"])).add_to(m)
cmap.add_to(m)
m
""")

md(r"""
## 1.4 MAG — full region (`mag_travel_time_reliability_full.csv`) and the superseded sample
The full file (~21 MB) covers the whole MAG region. It is profiled here without the geometry column. `mag_travel_time_reliability.csv` is a **superseded 2,000-row sample**: it is only checked against the full file and **not used** in the analysis.
""")
code(r"""
full_cols = ["objectid", "xd_segment_id", "functional_classification", "daily_delay", "peak_tti", "peak_pti", "average_speed", "free_flow_speed"]
mag_full = pd.read_csv(DATA / "mag_travel_time_reliability_full.csv", usecols=full_cols, dtype={"xd_segment_id": str})
print(f"full: {len(mag_full):,} pieces, {mag_full.xd_segment_id.nunique():,} XD segments, missing daily_delay: {mag_full.daily_delay.isna().sum()}")
print(f"Tempe-area pieces present in full file: {mag_raw.objectid.isin(mag_full.objectid).mean():.1%}")
sample = pd.read_csv(DATA / "mag_travel_time_reliability.csv", usecols=["objectid"])
print(f"Sample file: {len(sample):,} rows, {sample.objectid.isin(mag_full.objectid).mean():.1%} contained in full -> superseded, ignored")

seg_full = mag_full.drop_duplicates("xd_segment_id")
comp = pd.concat([seg_full.assign(area="Region"),
                  mv[["daily_delay", "peak_tti", "functional_classification"]].assign(area="Tempe area")])
fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
for ax, col, clip in [(axes[0], "daily_delay", 300), (axes[1], "peak_tti", 2.5)]:
    for i, (a, d) in enumerate(comp.groupby("area")):
        ax.hist(d[col].clip(upper=clip).dropna(), bins=40, density=True, alpha=0.55, color=PAL[i], label=a)
    ax.set_title(f"{col} (clipped at {clip})"); ax.legend(frameon=False)
plt.tight_layout(); plt.show()
comp.groupby("area")[["daily_delay", "peak_tti"]].median().round(2)
""")

md("## 1.5 Routes (`routes.csv`) and agency (`agency.csv`)")
code(r"""
routes = load("routes.csv")
agency = load("agency.csv")
display(profile(routes, "routes"))
print("route_type:", routes.route_type.value_counts().to_dict(), "(3 = bus, 0 = rail/streetcar/Sky Train)")
print("Rail-type routes:", routes.loc[routes.route_type == 0, ["route_id", "route_long_name"]].values.tolist())
print("route_division:", routes.route_division.value_counts().head(10).to_dict())
agency
""")
md("`agency.csv` has two operators: **Valley Metro** (`agency_id` 1, all bus and rail) and **Phoenix Sky Harbor Airport** (`agency_id` 10, the Sky Train). Both use the America/Phoenix timezone, which has no DST. The table is the root of the GTFS model (`routes.agency_id`).")
code(r"""
routes.merge(agency[["agency_id", "agency_name"]], on="agency_id").groupby("agency_name").route_id.count()
""")

md("## 1.6 Trips (`trips.csv`) and calendar dates (`calendar_dates.csv`)")
code(r"""
trips = load("trips.csv")
display(profile(trips, "trips"))
trips["day_type"] = trips.service_id.str.split("_").str[1]
print("day_type:", trips.day_type.value_counts().to_dict())
print("trip_id unique:", trips.trip_id.is_unique, "| direction_id:", trips.direction_id.value_counts().to_dict())
""")
code(r"""
cal = load("calendar_dates.csv", parse_dates=False)
cal["date"] = cal["date"].astype(str)
cal["dt"] = pd.to_datetime(cal["date"], format="%Y%m%d")
display(profile(cal, "calendar_dates"))
print("exception_type:", cal.exception_type.value_counts().to_dict(), "(1 = service added; no calendar.txt exists)")
print("date range:", cal.dt.min().date(), "->", cal.dt.max().date())
svc_per_day = cal.groupby("dt").service_id.nunique()
trips_per_day = cal.merge(trips[["service_id", "trip_id"]], on="service_id").groupby("dt").trip_id.nunique()
fig, ax = plt.subplots(figsize=(12, 3.4))
ax.plot(trips_per_day.index, trips_per_day.values, color=BLUE, lw=1.5, marker="o", ms=3)
for d, lab in [(WEEKDAY, "rep. weekday"), (SATURDAY, "rep. Saturday")]:
    ax.axvline(pd.Timestamp(d), color=PAL[1], lw=1, ls="--"); ax.text(pd.Timestamp(d), ax.get_ylim()[1]*0.98, " " + lab, color=INK2, fontsize=8, va="top")
ax.set_title("Scheduled trips per service day (system-wide)"); ax.set_ylabel("trips")
plt.tight_layout(); plt.show()
low = trips_per_day[trips_per_day.index.dayofweek < 5].nsmallest(6)
print("Lowest-service weekdays (holidays/reduced service):", {d.date().isoformat(): int(v) for d, v in low.items()})
""")
code(r"""
# service_id pattern: <group>_<daytype>_<n>_<version>_<7-char day mask Mon..Sun>
sid = trips.service_id.str.extract(r"^(?P<group>[^_]+)_(?P<day_type>[^_]+)_\d+_(?P<version>.+)_(?P<mask>[01]{7})$")
print("Unparsed service_ids:", sid.group.isna().sum())
print("Service groups:", sid.group.value_counts().head(10).to_dict())
print("Day masks (MTWTFSS):", sid["mask"].value_counts().head(8).to_dict())
tpr = trips.merge(routes[["route_id", "route_short_name"]], on="route_id").groupby(["route_short_name", "day_type"]).size().unstack(fill_value=0)
tpr = tpr.loc[tpr.sum(axis=1).sort_values(ascending=False).index]
fig, ax = plt.subplots(figsize=(12, 3.8))
top = tpr.head(25)
bottom = np.zeros(len(top))
for i, c in enumerate([c for c in ["Weekday", "Saturday", "Sunday", "7-days"] if c in top]):
    ax.bar(top.index.astype(str), top[c], bottom=bottom, color=PAL[i], label=c, width=0.7, edgecolor="#fcfcfb", linewidth=1)
    bottom += top[c].values
ax.set_title("Trips per route (top 25), by service day type (whole feed)"); ax.set_ylabel("trips in trips.csv"); ax.legend(frameon=False)
plt.xticks(rotation=90); plt.tight_layout(); plt.show()
""")

md(r"""
## 1.7 Stop times (`stop_times.csv`, ~921k rows)
The file is read in chunks. The notebook keeps every row at a Tempe stop, plus the first stop of every trip (the trip's start time) for the system-wide trips-per-hour profile. It also collects column-level missing counts.
""")
code(r"""
tempe_ids = set(tstops.stop_id)
st_cols = ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "pickup_type", "drop_off_type", "timepoint", "early_allowed"]
n_rows, nulls, tempe_parts, first_parts, all_stop_ids, dup_keys = 0, None, [], [], set(), 0
for ch in pd.read_csv(DATA / "stop_times.csv", dtype={"trip_id": str, "stop_id": str}, chunksize=200_000):
    n_rows += len(ch)
    nulls = ch.isna().sum() if nulls is None else nulls + ch.isna().sum()
    all_stop_ids.update(ch.stop_id.unique())
    dup_keys += ch.duplicated(["trip_id", "stop_sequence"]).sum()
    tempe_parts.append(ch[ch.stop_id.isin(tempe_ids)])
    first_parts.append(ch.loc[ch.groupby("trip_id").stop_sequence.idxmin(), ["trip_id", "stop_sequence", "departure_time"]])
st_tempe = pd.concat(tempe_parts, ignore_index=True)
trip_start = (pd.concat(first_parts).sort_values("stop_sequence").drop_duplicates("trip_id"))
print(f"stop_times rows: {n_rows:,} | Tempe rows kept: {len(st_tempe):,} ({len(st_tempe)/n_rows:.1%})")
print("Duplicate (trip_id, stop_sequence) within chunks:", dup_keys)
print("Null counts:", nulls[nulls > 0].to_dict(), "| distinct stop_ids:", len(all_stop_ids))
st_tempe.head()
""")
code(r"""
st_tempe["dep_s"] = to_seconds(st_tempe.departure_time)
st_tempe["arr_s"] = to_seconds(st_tempe.arrival_time)
st_tempe["hour"] = st_tempe.dep_s // 3600
trip_start["start_s"] = to_seconds(trip_start.departure_time)
print("Tempe departures after 24:00:", (st_tempe.dep_s >= 86400).sum(), "| max time:", st_tempe.departure_time.max())
print("timepoint:", st_tempe.timepoint.value_counts().to_dict(), "| pickup_type:", st_tempe.pickup_type.value_counts().to_dict())
print("Dwell time > 0 s at Tempe stops:", (st_tempe.dep_s > st_tempe.arr_s).sum())
""")
code(r"""
# Trips per hour (by trip start) on the representative weekday, system vs Tempe
active_wd = set(cal.loc[cal.date == WEEKDAY, "service_id"])
active_sa = set(cal.loc[cal.date == SATURDAY, "service_id"])
wd_trips = set(trips.loc[trips.service_id.isin(active_wd), "trip_id"])
sa_trips = set(trips.loc[trips.service_id.isin(active_sa), "trip_id"])
print(f"Active trips: weekday {WEEKDAY} = {len(wd_trips):,}, Saturday {SATURDAY} = {len(sa_trips):,}")

sys_hr = (trip_start[trip_start.trip_id.isin(wd_trips)].start_s // 3600).value_counts().sort_index()
tmp_hr = st_tempe[st_tempe.trip_id.isin(wd_trips)].groupby("hour").size()
tmp_hr_sa = st_tempe[st_tempe.trip_id.isin(sa_trips)].groupby("hour").size()
fig, axes = plt.subplots(1, 2, figsize=(13, 3.6))
axes[0].bar(sys_hr.index, sys_hr.values, color=BLUE, width=0.75)
axes[0].set_title(f"System-wide trips starting per hour (weekday {WEEKDAY})"); axes[0].set_xlabel("hour (GTFS, can exceed 24)")
axes[1].plot(tmp_hr.index, tmp_hr.values, color=PAL[0], marker="o", ms=4, label="Weekday")
axes[1].plot(tmp_hr_sa.index, tmp_hr_sa.values, color=PAL[1], marker="o", ms=4, label="Saturday")
for a, b in PEAKS: axes[1].axvspan(a/3600, b/3600, color="#ecebe8", zorder=0)
axes[1].set_title("Bus/rail departures at Tempe stops per hour (shaded = peaks)"); axes[1].set_xlabel("hour"); axes[1].legend(frameon=False)
plt.tight_layout(); plt.show()
""")

md("## 1.8 Shapes (`shapes.csv`) — routes that serve Tempe")
code(r"""
shapes = load("shapes.csv")
display(profile(shapes, "shapes"))
print("distinct shape_ids:", shapes.shape_id.nunique(), "| points per shape (median):", int(shapes.groupby("shape_id").size().median()))
tempe_trip_ids = set(st_tempe.trip_id.unique())
tempe_routes = trips.loc[trips.trip_id.isin(tempe_trip_ids), "route_id"].unique()
tempe_shape_ids = set(trips.loc[trips.trip_id.isin(tempe_trip_ids), "shape_id"])
print(f"Routes serving Tempe: {len(tempe_routes)} | shapes used by Tempe trips: {len(tempe_shape_ids)}")

shp = shapes[shapes.shape_id.isin(tempe_shape_ids)].sort_values(["shape_id", "shape_pt_sequence"])
shape_route = trips.drop_duplicates("shape_id").set_index("shape_id").route_id
rtype = routes.set_index("route_id").route_type
fig, ax = plt.subplots(figsize=(8, 8))
for sid_, g in shp.groupby("shape_id"):
    is_rail = rtype.get(shape_route.get(sid_)) == 0
    ax.plot(g.shape_pt_lon, g.shape_pt_lat, lw=2.2 if is_rail else 0.8, alpha=0.9 if is_rail else 0.45,
            color=PAL[1] if is_rail else BLUE, zorder=3 if is_rail else 2)
ax.scatter(tstops.stop_lon, tstops.stop_lat, s=3, color=INK, zorder=4)
ax.plot([], [], color=BLUE, label="Bus shapes"); ax.plot([], [], color=PAL[1], lw=2.2, label="Rail / streetcar")
ax.scatter([], [], s=6, color=INK, label="Tempe stops")
ax.set_title(f"Full extent of the {len(tempe_routes)} routes that serve Tempe"); ax.legend(frameon=False, loc="upper left")
ax.set_xlabel("lon"); ax.set_ylabel("lat"); ax.set_aspect(1/np.cos(np.radians(33.4)))
plt.tight_layout(); plt.show()
""")

md("## 1.9 Small reference files")
code(r"""
feed_info = load("feed_info.csv"); directions = load("directions.csv"); freqs = load("frequencies.csv")
transfers = load("transfers.csv"); areas = load("areas.csv"); stop_areas = load("stop_areas.csv")
small = {"feed_info": feed_info, "directions": directions, "frequencies": freqs,
         "transfers": transfers, "areas": areas, "stop_areas": stop_areas}
pd.DataFrame({k: {"rows": len(v), "cols": len(v.columns), "missing_cells": int(v.isna().sum().sum()),
                  "dup_rows": int(v.duplicated().sum()), "columns": ", ".join(v.columns)} for k, v in small.items()}).T
""")
code(r"""
print("feed_info:", feed_info.iloc[0][["feed_publisher_name", "feed_start_date", "feed_end_date", "feed_version"]].to_dict())
print("\ndirections Direction values:", directions.Direction.value_counts().to_dict())
print("\nfrequencies (trip -> route):", trips.loc[trips.trip_id.isin(freqs.trip_id), "route_id"].unique().tolist())
print(freqs.head(3).to_string(index=False))
print("\ntransfers:\n", transfers.to_string(index=False))
print("\nareas example:", areas.head(3).values.tolist(), "| stops per area (median):", stop_areas.groupby("area_id").size().median())
""")
md(r"""
| File | Purpose |
|---|---|
| `agency` | Two operators (Valley Metro; Sky Harbor for the Sky Train). Root of the GTFS model. |
| `feed_info` | Feed validity window (2026-10-26 → 2027-01-24). The schedule is a *future/planned* service. |
| `directions` | Human-readable direction label (North/South/East/West…) per `(route_id, direction_id)`. |
| `frequencies` | Headway-based service, **PHX Sky Train only**. Bus/rail frequency must be derived from `stop_times`. |
| `transfers` | Timed transfer rules, **Sky Train only**. |
| `areas` / `stop_areas` | Transit-center / intersection groupings of stops, e.g. the platforms at one transit center. |
""")

# ======================================================================= NEW FILES (EDA)
md(r"""
## 1.10 Tempe city boundary (`tempe_city_boundary.csv`) — *new*
One polygon with the official city limits, stored as GeoJSON text. It replaces the earlier stand-in for "inside Tempe", which was the convex hull of Tempe stops.
""")
code(r"""
bnd_raw = pd.read_csv(DATA / "tempe_city_boundary.csv")
display(profile(bnd_raw.drop(columns="geometry_geojson"), "tempe_city_boundary"))
tempe_poly = shape(json.loads(bnd_raw.geometry_geojson.iloc[0]))
boundary = gpd.GeoDataFrame({"name": ["Tempe"]}, geometry=[tempe_poly], crs="EPSG:4326")
area_km2 = boundary.to_crs(UTM).area.iloc[0] / 1e6
holes = [Polygon(h) for h in tempe_poly.interiors]
print(f"{tempe_poly.geom_type}; area {area_km2:.1f} km2 ({area_km2/2.58999:.1f} sq mi); "
      f"Shape__Area field = {bnd_raw.Shape__Area.iloc[0]/10.7639/1e6:.1f} km2 if read as sq ft; holes: {len(holes)} "
      f"(areas km2: {[round(a, 3) for a in gpd.GeoSeries(holes, crs='EPSG:4326').to_crs(UTM).area.div(1e6)]})")

# Which stops / segments are inside the city?
tstops["in_tempe_boundary"] = gpd.points_from_xy(tstops.stop_lon, tstops.stop_lat).within(tempe_poly)
mag["in_tempe_boundary"] = mag.geometry.intersects(tempe_poly)   # any part of the segment touches the city (incl. border roads)
print(f"Tempe stops inside boundary: {tstops.in_tempe_boundary.sum()}/{len(tstops)}  | outside:",
      tstops.loc[~tstops.in_tempe_boundary, "stop_desc"].tolist()[:8])
print(f"MAG XD segments touching the boundary: {mag.in_tempe_boundary.sum()}/{len(mag)}")
reg = stops[stops.location_type == 0]
reg_in = gpd.points_from_xy(reg.stop_lon, reg.stop_lat).within(tempe_poly)
print("Non-Tempe-jurisdiction stops that fall inside the boundary:", reg.loc[reg_in & (reg.jurisdiction != "Tempe"), "jurisdiction"].value_counts().to_dict())
""")
code(r"""
fig, ax = plt.subplots(figsize=(8, 8))
boundary.plot(ax=ax, facecolor="#eef4fc", edgecolor=INK, linewidth=1.2, zorder=1)
mag[~mag.in_tempe_boundary].plot(ax=ax, color="#bdbcb6", linewidth=1, zorder=2)
mag[mag.in_tempe_boundary].plot(ax=ax, color=BLUE, linewidth=1.3, zorder=3)
xmin, ymin, xmax, ymax = mag.total_bounds
near_reg = reg[reg.stop_lon.between(xmin, xmax) & reg.stop_lat.between(ymin, ymax) & (reg.jurisdiction != "Tempe")]
ax.scatter(near_reg.stop_lon, near_reg.stop_lat, s=4, color=PAL[1], zorder=4)
ax.scatter(tstops.stop_lon, tstops.stop_lat, s=4, color=INK, zorder=5)
ax.plot([], [], color=BLUE, label="MAG segment touching Tempe"); ax.plot([], [], color="#bdbcb6", label="MAG segment outside Tempe")
ax.scatter([], [], s=10, color=INK, label="Tempe stops"); ax.scatter([], [], s=10, color=PAL[1], label="Other cities' stops (in MAG box)")
ax.set_title("Tempe city limits vs. the MAG bounding box"); ax.legend(frameon=False, loc="upper left", fontsize=8)
ax.set_aspect(1/np.cos(np.radians(33.4))); ax.set_xlabel("lon"); ax.set_ylabel("lat")
plt.tight_layout(); plt.show()
""")

md(r"""
## 1.11 Bus-stop ridership (`tempe_bus_ridership.csv`) — *new*
Quarterly ridership per Tempe stop location, split into **Weekday** and **Weekend** rows, from `Q2016_2` to `Q2024_1`. The unit is not documented. The values look like **average daily boardings** at the stop in that quarter. Each row also has a point geometry, routes, and two IDs: `NextRide`, which looks like `stop_code`, and `StopID`.
""")
code(r"""
rid = pd.read_csv(DATA / "tempe_bus_ridership.csv", dtype={"NextRide": str, "StopID": str})
QCOLS = [c for c in rid.columns if re.fullmatch(r"Q\d{4}_\d", c)]
display(profile(rid.drop(columns=QCOLS + ["geometry_geojson", "Photo"]), "tempe_bus_ridership"))
print(f"Quarters: {QCOLS[0]} -> {QCOLS[-1]} ({len(QCOLS)}) | Day_Category: {rid.Day_Category.value_counts().to_dict()} | Juris: {rid.Juris.unique().tolist()}")
qmiss = rid[QCOLS].isna().mean().mul(100).round(0)
print(f"Missing per quarter: {qmiss.min():.0f}-{qmiss.max():.0f}% | rows with no values at all: {rid[QCOLS].isna().all(axis=1).sum()}")
print("NextRide placeholder '0':", (rid.NextRide == "0").sum(), "| NextRide missing:", rid.NextRide.isna().sum(),
      "| duplicate (NextRide, Day_Category):", rid.dropna(subset=["NextRide"]).query("NextRide != '0'").duplicated(["NextRide", "Day_Category"]).sum())
print("Negative values:", int((rid[QCOLS] < 0).sum().sum()))
""")
code(r"""
long = rid.melt(id_vars=["Day_Category"], value_vars=QCOLS, var_name="quarter", value_name="boardings").dropna()
trend = long.groupby(["quarter", "Day_Category"]).boardings.agg(["mean", "count", "sum"]).reset_index()
trend["q_idx"] = trend.quarter.map({q: i for i, q in enumerate(QCOLS)})
fig, axes = plt.subplots(1, 2, figsize=(13, 3.8))
for i, (d, g) in enumerate(trend.groupby("Day_Category")):
    axes[0].plot(g.q_idx, g["mean"], color=PAL[i], marker="o", ms=3, label=d)
    axes[1].plot(g.q_idx, g["count"], color=PAL[i], marker="o", ms=3, label=d)
for ax, t in [(axes[0], "Average boardings per reporting stop, by quarter"), (axes[1], "Number of stops reporting, by quarter")]:
    ax.set_xticks(range(0, len(QCOLS), 4)); ax.set_xticklabels(QCOLS[::4], rotation=45, ha="right")
    ax.set_title(t); ax.legend(frameon=False)
plt.tight_layout(); plt.show()
print(trend.pivot(index="quarter", columns="Day_Category", values="sum").reindex(QCOLS).round(0).T.iloc[:, ::2].to_string())
""")
code(r"""
BASE_Q = [q for q in QCOLS if q.startswith("Q2018")]   # clearly pre-pandemic baseline year
RECENT_Q = QCOLS[-4:]                                   # latest 4 quarters
rid["boardings_recent"] = rid[RECENT_Q].mean(axis=1)
rid["boardings_2018"] = rid[BASE_Q].mean(axis=1)
print("Baseline:", BASE_Q, "| Recent:", RECENT_Q)
wk = rid[rid.Day_Category == "Weekday"]
fig, axes = plt.subplots(1, 2, figsize=(13, 4))
v = wk.boardings_recent.dropna()
axes[0].hist(np.log10(v + 0.1), bins=40, color=BLUE)
ticks = [0.1, 1, 10, 100]
axes[0].set_xticks(np.log10(np.array(ticks) + 0.1)); axes[0].set_xticklabels(ticks)
axes[0].set_title("Weekday boardings per stop (recent 4-quarter avg, log scale)"); axes[0].set_xlabel("boardings / day"); axes[0].set_ylabel("stop records")
top = wk.nlargest(15, "boardings_recent")
axes[1].barh(top.Location.str.title()[::-1], top.boardings_recent[::-1], color=BLUE, height=0.65)
axes[1].set_title("Top 15 stops by recent weekday boardings"); axes[1].set_xlabel("boardings / day")
plt.tight_layout(); plt.show()
print(f"Weekday recent boardings: median {v.median():.1f}, mean {v.mean():.1f}; <1/day: {(v < 1).mean():.0%}; "
      f"top 10% of stops carry {v.nlargest(int(len(v)*0.1)).sum()/v.sum():.0%} of boardings")
""")

md(r"""
## 1.12 Traffic counts (`Tempe_Traffic_Counts.csv`) — *new*
24-hour vehicle counts on street links, each defined as `street` between `from_street` and `to_street`. There are **no coordinates**, so they can only be linked to MAG segments by street name (Part 2).
""")
code(r"""
tc = pd.read_csv(DATA / "Tempe_Traffic_Counts.csv", parse_dates=["count_date"])
display(profile(tc, "traffic_counts"))
print("Date range:", tc.count_date.min().date(), "->", tc.count_date.max().date(), "| counts per year:", tc.count_date.dt.year.value_counts().sort_index().to_dict())
print("Streets:", tc.street.nunique(), "| directional prefixes (NB/SB):", tc.street.str.match(r"^(NB|SB|EB|WB) ").sum())
tc.vehicles_in_24_hours.describe().round(0).to_frame().T
""")
code(r"""
SUFFIX = {"road": "", "rd": "", "drive": "", "dr": "", "avenue": "", "ave": "", "av": "", "street": "", "st": "",
          "boulevard": "", "blvd": "", "parkway": "", "pkwy": "", "lane": "", "ln": "", "way": ""}
def street_key(s):
    # normalize a street name to a join key: drop direction prefixes and type suffixes
    if not isinstance(s, str): return None
    w = re.sub(r"[^a-z0-9 ]", " ", s.lower()).split()
    while w and w[0] in {"nb", "sb", "eb", "wb", "north", "south", "east", "west", "n", "s", "e", "w"}: w = w[1:]
    while len(w) > 1 and w[-1] in SUFFIX: w = w[:-1]
    return " ".join(w) or None
tc["street_key"] = tc.street.map(street_key)
by_street = tc.groupby("street_key").vehicles_in_24_hours.agg(["median", "max", "count"]).sort_values("median", ascending=False)
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), gridspec_kw={"width_ratios": [1.4, 1]})
top = by_street.head(20)
axes[0].barh(top.index.str.title()[::-1], top["median"][::-1], color=BLUE, height=0.65)
axes[0].set_title("Median 24-h vehicle count by street (top 20)"); axes[0].set_xlabel("vehicles / 24 h")
yr = tc.count_date.dt.year.value_counts().sort_index()
axes[1].bar(yr.index.astype(str), yr.values, color=BLUE, width=0.6)
axes[1].set_title("When the counts were taken"); axes[1].set_ylabel("counts")
plt.tight_layout(); plt.show()
""")

md(r"""
## 1.13 Census commute & vehicle availability (ACS 2024 5-year) — *new*
* `tempe_acs_commute_mode_2024.csv`: how Tempe workers get to work.
* `ACSDT5Y2024.B08201-…csv`: households by number of vehicles available (table B08201).

Both describe **Tempe as a whole**, a single geography. They cannot be joined to stops or segments, but they give demand-side context.
""")
code(r"""
acs = pd.read_csv(DATA / "tempe_acs_commute_mode_2024.csv")
display(profile(acs, "acs_commute_mode"))
total = acs.loc[acs.category == "Total", "estimate"].iloc[0]
top_modes = acs[acs.parent_category == "Total"].assign(share=lambda d: d.estimate / total, moe_share=lambda d: d.margin_of_error / total)
veh_raw = pd.read_csv(DATA / "ACSDT5Y2024.B08201-2026-11-11T233710.csv", encoding="utf-8-sig")
veh_raw.columns = ["label", "estimate", "moe"]
veh = veh_raw.assign(label=veh_raw.label.str.strip(),
                     estimate=veh_raw.estimate.str.replace(",", "").astype(int),
                     moe=veh_raw.moe.str.replace(r"[±,]", "", regex=True).astype(int))
veh["group"] = veh.label.where(veh.label.str.endswith(":")).ffill().str.rstrip(":")
veh = veh[~veh.label.str.endswith(":")]
print("Vehicle table rows:", len(veh_raw), "| missing:", int(veh_raw.isna().sum().sum()), "| groups:", veh.group.unique().tolist())

fig, axes = plt.subplots(1, 2, figsize=(13, 4))
tm = top_modes.sort_values("share")
axes[0].barh(tm.category, tm.share * 100, xerr=tm.moe_share * 100, color=BLUE, height=0.6, error_kw={"ecolor": INK2, "lw": 1})
axes[0].set_title("How Tempe workers commute (share of workers, ±MOE)"); axes[0].set_xlabel("%")
tot = veh[veh.group == "Total"]
axes[1].bar(tot.label.str.replace(" available", "").str.replace(" vehicles", "").str.replace(" vehicle", ""),
            tot.estimate / tot.estimate.sum() * 100, color=BLUE, width=0.6)
axes[1].set_title("Tempe households by vehicles available"); axes[1].set_ylabel("% of households")
plt.tight_layout(); plt.show()

nonhome = total - acs.loc[acs.category == "Worked from home", "estimate"].iloc[0]
pt = acs.loc[acs.category == "Public transportation", "estimate"].iloc[0]
bus = acs.loc[acs.category == "Bus", "estimate"].iloc[0]
zero = veh[(veh.group != "Total") & (veh.label == "No vehicle available")].set_index("group").estimate
size = veh[veh.group != "Total"].groupby("group").estimate.sum()
print(f"Transit share: {pt/total:.1%} of all workers ({pt/nonhome:.1%} of those not working from home); bus alone {bus/total:.1%} (MOE ±{acs.loc[acs.category == 'Bus', 'margin_of_error'].iloc[0]/total:.1%})")
print(f"Zero-vehicle households: {tot.estimate.iloc[0]/tot.estimate.sum():.1%} ({tot.estimate.iloc[0]:,})")
print("Zero-vehicle share by household size:", (zero / size).round(3).to_dict())
""")

md(r"""
---
# PART 2 — Data Integration
## 2.1 Key-based joins (GTFS relational model)
```
agency ← routes ← trips → calendar_dates (service_id)
                    │   → shapes (shape_id)
                    │   → directions (route_id, direction_id)
                    ↓
               stop_times → stops ⊇ tempe_stops        stop_areas → areas
```
""")
code(r"""
# stop_times (Tempe) -> trips -> routes -> agency
st = st_tempe.merge(trips[["trip_id", "route_id", "service_id", "direction_id", "shape_id", "day_type"]], on="trip_id", how="left", indicator=True)
log_join("stop_times[Tempe]", "trips", "trip_id", len(st), (st._merge == "both").sum()); st = st.drop(columns="_merge")
st = st.merge(routes[["route_id", "agency_id", "route_short_name", "route_long_name", "route_type"]], on="route_id", how="left", indicator=True)
log_join("stop_times[Tempe]+trips", "routes", "route_id", len(st), (st._merge == "both").sum()); st = st.drop(columns="_merge")
log_join("routes", "agency", "agency_id", len(routes), routes.agency_id.isin(agency.agency_id).sum())

# stop_times (Tempe) -> tempe stops ; all stop_times stop_ids -> stops.csv
log_join("stop_times[Tempe]", "tempe_stops", "stop_id", len(st), st.stop_id.isin(tempe_ids).sum())
log_join("stop_times (distinct stop_ids)", "stops", "stop_id", len(all_stop_ids), len(all_stop_ids & set(stops.stop_id)))
log_join("tempe_stops", "stop_times[Tempe]", "stop_id", len(tstops), tstops.stop_id.isin(st.stop_id).sum(), "stops with any scheduled service")

# trips -> calendar_dates / shapes / directions
log_join("trips", "calendar_dates", "service_id", len(trips), trips.service_id.isin(cal.service_id).sum())
log_join("trips", "shapes", "shape_id", len(trips), trips.shape_id.isin(shapes.shape_id).sum())
dir_keys = directions.assign(direction_id=directions.direction_id.astype(int))
trips_dir = trips.merge(dir_keys, on=["route_id", "direction_id"], how="left")
log_join("trips", "directions", "(route_id, direction_id)", len(trips), trips_dir.Direction.notna().sum())
log_join("trips", "stop_times", "trip_id", len(trips), trips.trip_id.isin(trip_start.trip_id).sum())

# stop_areas -> stops / areas
log_join("stop_areas", "stops", "stop_id", len(stop_areas), stop_areas.stop_id.isin(stops.stop_id).sum())
log_join("stop_areas", "areas", "area_id", len(stop_areas), stop_areas.area_id.isin(areas.area_id).sum())
log_join("tempe_stops", "stop_areas", "stop_id", len(tstops), tstops.stop_id.isin(stop_areas.stop_id).sum(), "Tempe stops in a transit-center grouping")

join_df = pd.DataFrame(join_log)
join_df
""")
code(r"""
missing_dir = trips_dir.loc[trips_dir.Direction.isna(), "route_id"].value_counts()
print("Trips lacking a direction label, by route (top 10):", missing_dir.head(10).to_dict())
print("Direction pairs per route:", trips_dir.groupby("route_id").Direction.agg(lambda s: "/".join(sorted(s.dropna().unique()))).value_counts().to_dict())
""")

md(r"""
## 2.2 Stop-level service metrics
The representative weekday is **Wed 2026-11-04** and the representative Saturday is **Sat 2026-11-07**. Both avoid Thanksgiving week. A *trip* at a stop is one scheduled vehicle departure; vehicles that visit a stop twice on a loop count twice.
""")
code(r"""
st["is_wd"] = st.trip_id.isin(wd_trips)
st["is_sa"] = st.trip_id.isin(sa_trips)
st["is_peak"] = np.zeros(len(st), dtype=bool)
for a, b in PEAKS:
    st["is_peak"] |= st.dep_s.between(a, b - 1)
st["is_am_peak"] = st.dep_s.between(PEAKS[0][0], PEAKS[0][1] - 1)
st["is_pm_peak"] = st.dep_s.between(PEAKS[1][0], PEAKS[1][1] - 1)

svc = st.groupby("stop_id").agg(
    weekday_trips=("is_wd", "sum"),
    saturday_trips=("is_sa", "sum"),
    weekday_peak_trips=("is_peak", lambda s: (s & st.loc[s.index, "is_wd"]).sum()),
    weekday_am_peak_trips=("is_am_peak", lambda s: (s & st.loc[s.index, "is_wd"]).sum()),
    weekday_pm_peak_trips=("is_pm_peak", lambda s: (s & st.loc[s.index, "is_wd"]).sum()),
)
rt = (st.drop_duplicates(["stop_id", "route_short_name"]).sort_values("route_short_name")
        .groupby("stop_id").agg(routes=("route_short_name", lambda s: ", ".join(s.astype(str))),
                                n_routes=("route_short_name", "nunique"),
                                has_rail=("route_type", lambda s: bool((s == 0).any()))))
rt_wd = st[st.is_wd].groupby("stop_id").route_short_name.nunique().rename("n_routes_weekday")
svc = svc.join(rt).join(rt_wd)
svc["n_routes_weekday"] = svc["n_routes_weekday"].fillna(0).astype(int)
svc.describe().T.round(1)
""")
code(r"""
fig, axes = plt.subplots(1, 2, figsize=(12, 3.6))
axes[0].hist(svc.weekday_trips, bins=40, color=BLUE)
axes[0].set_title("Weekday scheduled departures per Tempe stop"); axes[0].set_xlabel("trips / day"); axes[0].set_ylabel("stops")
vc = svc.n_routes.value_counts().sort_index()
axes[1].bar(vc.index.astype(str), vc.values, color=BLUE, width=0.6)
axes[1].set_title("Routes serving each Tempe stop"); axes[1].set_xlabel("# routes"); axes[1].set_ylabel("stops")
plt.tight_layout(); plt.show()
print("Stops with zero weekday service:", (svc.weekday_trips == 0).sum(), "| zero Saturday service:", (svc.saturday_trips == 0).sum())
""")

md(r"""
## 2.3 Spatial join: MAG segments ↔ Tempe stops (EPSG:26912)
MAG and GTFS share no key, so they are linked by geometry. Both layers are projected to UTM 12N (meters). For each segment the notebook computes:
* the distance to the nearest Tempe stop;
* the stops within 400 m;
* the unique weekday trips at those stops.

For each stop it records the nearest MAG segment.
""")
code(r"""
stops_g = gpd.GeoDataFrame(tstops[["stop_id", "stop_name", "stop_desc", "stop_lat", "stop_lon", "dir", "position"]],
                           geometry=gpd.points_from_xy(tstops.stop_lon, tstops.stop_lat), crs="EPSG:4326").to_crs(UTM)
seg_g = mag.to_crs(UTM)

# (a) nearest stop for each segment
near = gpd.sjoin_nearest(seg_g[["xd_segment_id", "geometry"]], stops_g[["stop_id", "geometry"]], how="left", distance_col="nearest_stop_m")
near = near.sort_values("nearest_stop_m").drop_duplicates("xd_segment_id")[["xd_segment_id", "stop_id", "nearest_stop_m"]]
near = near.rename(columns={"stop_id": "nearest_stop_id"})

# (b) stops within 400 m of each segment
buf = seg_g[["xd_segment_id", "geometry"]].copy(); buf["geometry"] = buf.buffer(WALK_M)
pairs = gpd.sjoin(buf, stops_g[["stop_id", "geometry"]], how="inner", predicate="intersects")[["xd_segment_id", "stop_id"]]
n_stops = pairs.groupby("xd_segment_id").stop_id.nunique().rename("stops_within_400m")

# (c) unique weekday trips (and peak trips) serving stops within 400 m
wd_pairs = st.loc[st.is_wd, ["stop_id", "trip_id", "is_peak"]].drop_duplicates(["stop_id", "trip_id"])
seg_trips = pairs.merge(wd_pairs, on="stop_id")
n_trips = seg_trips.groupby("xd_segment_id").trip_id.nunique().rename("weekday_trips_within_400m")
n_peak = seg_trips[seg_trips.is_peak].groupby("xd_segment_id").trip_id.nunique().rename("weekday_peak_trips_within_400m")
n_routes = (pairs.merge(st[["stop_id", "route_short_name"]].drop_duplicates(), on="stop_id")
                 .groupby("xd_segment_id").route_short_name.nunique().rename("routes_within_400m"))

print(f"segment-stop pairs within {WALK_M} m: {len(pairs):,}; segments with >=1 stop: {n_stops.size}/{len(seg_g)}")
log_join("mag_segments", "tempe_stops (nearest)", "spatial nearest", len(seg_g), near.nearest_stop_id.notna().sum())
log_join("mag_segments", "tempe_stops (<=400 m)", "spatial buffer", len(seg_g), n_stops.size)
""")
code(r"""
# (e) nearest Valley Metro stop of ANY city (Tempe-only distances overstate gaps at the city edge)
all_stops_g = gpd.GeoDataFrame(reg[["stop_id", "jurisdiction"]], geometry=gpd.points_from_xy(reg.stop_lon, reg.stop_lat),
                               crs="EPSG:4326").to_crs(UTM)
near_any = gpd.sjoin_nearest(seg_g[["xd_segment_id", "geometry"]], all_stops_g, how="left", distance_col="nearest_any_stop_m")
near_any = (near_any.sort_values("nearest_any_stop_m").drop_duplicates("xd_segment_id")
            [["xd_segment_id", "nearest_any_stop_m", "jurisdiction"]].rename(columns={"jurisdiction": "nearest_any_stop_juris"}))
n_any = (gpd.sjoin(buf, all_stops_g[["stop_id", "geometry"]], how="inner", predicate="intersects")
         .groupby("xd_segment_id").stop_id.nunique().rename("any_stops_within_400m"))
print("Segments touching Tempe (official boundary):", int(seg_g.in_tempe_boundary.sum()), "/", len(seg_g))
print(f"Segments >400 m from a Tempe stop: {(near.nearest_stop_m > WALK_M).sum()} | >400 m from ANY Valley Metro stop: {(near_any.nearest_any_stop_m > WALK_M).sum()}")
log_join("mag_segments", "all Valley Metro stops (<=400 m)", "spatial buffer", len(seg_g), n_any.size)

# (d) nearest segment for each stop
seg_cols = ["xd_segment_id", "road_name", "functional_classification", "daily_delay", "peak_tti", "peak_pti", "peak_lottr",
            "average_speed", "free_flow_speed", "geometry"]
stop_near = gpd.sjoin_nearest(stops_g[["stop_id", "geometry"]], seg_g[seg_cols], how="left", distance_col="nearest_seg_m")
stop_near = stop_near.sort_values("nearest_seg_m").drop_duplicates("stop_id").drop(columns=["geometry", "index_right"])
stop_near = stop_near.rename(columns={c: f"seg_{c}" for c in seg_cols if c != "geometry"})
print(f"Stops matched to a segment: {stop_near.seg_xd_segment_id.notna().sum()}/{len(stops_g)};"
      f" median distance {stop_near.nearest_seg_m.median():.0f} m; >100 m away: {(stop_near.nearest_seg_m > 100).sum()}")
log_join("tempe_stops", "mag_segments (nearest)", "spatial nearest", len(stops_g), stop_near.seg_xd_segment_id.notna().sum())
log_join("tempe_stops", "mag_segments (<=50 m)", "spatial nearest", len(stops_g), (stop_near.nearest_seg_m <= 50).sum(), "stop sits on a MAG-monitored road")
""")

md(r"""
## 2.3b New-data joins: ridership → stops, traffic counts → MAG roads
**Ridership → Tempe stops.** This join uses **location**, not an ID:
* `stop_code` is not unique (several stop pairs share one).
* `NextRide` has `0` placeholders and missing values.
* `StopID` is not the GTFS `stop_id`.

Each ridership point is matched to the nearest Tempe stop within **30 m**. The ID agreement is then reported as a sanity check.

**Traffic counts → MAG.** The counts have no geometry, so they are matched by a normalized **street name**, at road level: `Rural Rd` ↔ `South Rural Road`.
""")
code(r"""
MATCH_M = 30
rg = gpd.GeoDataFrame(rid, geometry=rid.geometry_geojson.map(lambda s: shape(json.loads(s))), crs="EPSG:4326").to_crs(UTM)
rj = gpd.sjoin_nearest(rg[["OBJECTID", "Day_Category", "NextRide", "Location", "boardings_recent", "boardings_2018", "Q2024_1", "geometry"]],
                       stops_g[["stop_id", "geometry"]].merge(tstops[["stop_id", "stop_code"]], on="stop_id"),
                       how="left", distance_col="match_m")
rj = rj.sort_values("match_m").drop_duplicates("OBJECTID")
rj["matched"] = rj.match_m <= MATCH_M
print(f"Ridership records matched within {MATCH_M} m: {rj.matched.sum()}/{len(rj)} ({rj.matched.mean():.1%}); "
      f"median distance {rj.match_m.median():.1f} m")
ok = rj[rj.matched]
print(f"ID check - NextRide == stop_code on matched records: {(ok.NextRide == ok.stop_code.astype(str)).mean():.1%}")
print("Unmatched records (likely removed/relocated stops):", rj.loc[~rj.matched, "Location"].str.title().head(6).tolist())
dup = ok.groupby(["stop_id", "Day_Category"]).size()
print("Stops receiving >1 ridership record (same day type):", int((dup > 1).sum()), "-> kept the larger value")
log_join("tempe_bus_ridership (records)", "tempe_stops", f"spatial nearest <= {MATCH_M} m", len(rj), int(rj.matched.sum()))

per_stop = (ok.groupby(["stop_id", "Day_Category"])[["boardings_recent", "boardings_2018", "Q2024_1"]].max()
              .unstack("Day_Category"))
per_stop.columns = [f"{d.lower()}_{m.replace('Q2024_1', 'boardings_q2024_1')}" for m, d in per_stop.columns]
per_stop = per_stop.reset_index()
log_join("tempe_stops", "tempe_bus_ridership", f"spatial nearest <= {MATCH_M} m", len(tstops),
         int(per_stop.weekday_boardings_recent.notna().sum()), "stops with recent weekday ridership")
per_stop.describe().T.round(1)
""")
code(r"""
# Traffic counts -> MAG road names
mag["street_key"] = mag.road_name.map(street_key)
seg_g["street_key"] = mag["street_key"].values
road_counts = (tc.groupby("street_key").agg(road_count_median_24h=("vehicles_in_24_hours", "median"),
                                             road_count_max_24h=("vehicles_in_24_hours", "max"),
                                             road_n_counts=("vehicles_in_24_hours", "size"),
                                             road_count_latest=("count_date", "max")).reset_index())
mag_keys = set(mag.street_key.dropna())
tc_hit = tc.street_key.isin(mag_keys)
print(f"Traffic counts whose street is on a MAG road: {tc_hit.sum()}/{len(tc)} ({tc_hit.mean():.0%}); "
      f"streets matched: {road_counts.street_key.isin(mag_keys).sum()}/{len(road_counts)}")
print("Unmatched streets:", sorted(tc.loc[~tc_hit, "street"].unique()))
seg_hit = mag.street_key.isin(road_counts.street_key)
print(f"MAG segments on a counted road: {seg_hit.sum()}/{len(mag)}")
log_join("traffic_counts", "mag_segments", "normalized street name", len(tc), int(tc_hit.sum()), "road-level, no geometry")

road_cmp = (mag.dropna(subset=["daily_delay"]).loc[lambda d: d.in_tempe_boundary]
              .groupby("street_key").agg(median_delay=("daily_delay", "median"), median_tti=("peak_tti", "median"),
                                         fc=("functional_classification", lambda s: s.mode().iat[0]))
              .merge(road_counts, on="street_key"))
fig, ax = plt.subplots(figsize=(7.5, 5))
for fc in FC_ORDER:
    d = road_cmp[road_cmp.fc == fc]
    if len(d): ax.scatter(d.road_count_median_24h, d.median_delay, s=40, color=FC_COLOR[fc], label=fc)
for r in road_cmp.nlargest(6, "median_delay").itertuples():
    ax.annotate(r.street_key.title(), (r.road_count_median_24h, r.median_delay), fontsize=8, color=INK2, xytext=(4, 2), textcoords="offset points")
ax.set_xlabel("median 24-h vehicle count (Tempe counts)"); ax.set_ylabel("median MAG daily_delay (segments in Tempe)")
ax.set_title("Traffic volume vs. congestion, by road"); ax.legend(frameon=False, fontsize=8)
plt.tight_layout(); plt.show()
print(f"Roads compared: {len(road_cmp)} | Spearman rho (volume vs delay): {road_cmp[['road_count_median_24h','median_delay']].corr('spearman').iloc[0,1]:.2f}")
""")

md("## 2.4 Master table 1: `stop_master` (one row per Tempe stop)")
code(r"""
sa_map = stop_areas.merge(areas, on="area_id", how="left").groupby("stop_id").agg(
    area_id=("area_id", lambda s: ";".join(s)), area_name=("area_name", lambda s: ";".join(s.dropna())))
stop_master = (tstops[["stop_id", "stop_code", "stop_name", "stop_desc", "stop_lat", "stop_lon", "dir", "position", "flag_zone",
                        "equipment", "in_tempe_boundary"]]
               .merge(svc.reset_index(), on="stop_id", how="left")
               .merge(per_stop, on="stop_id", how="left")
               .merge(sa_map.reset_index(), on="stop_id", how="left")
               .merge(stop_near, on="stop_id", how="left"))
for c in ["weekday_trips", "saturday_trips", "weekday_peak_trips", "weekday_am_peak_trips", "weekday_pm_peak_trips", "n_routes"]:
    stop_master[c] = stop_master[c].fillna(0).astype(int)
stop_master = stop_master.rename(columns={"dir": "travel_dir", "position": "intersection_position"})
# Productivity: boardings per scheduled weekday departure (ridership 2023-24 vs schedule 2026 - indicative only)
stop_master["weekday_boardings_per_trip"] = stop_master.weekday_boardings_recent / stop_master.weekday_trips.replace(0, np.nan)
stop_master["ridership_recovery_vs_2018"] = stop_master.weekday_boardings_recent / stop_master.weekday_boardings_2018.replace(0, np.nan)
assert stop_master.stop_id.is_unique and len(stop_master) == len(tstops)
print(stop_master.shape, "| stops with ridership:", stop_master.weekday_boardings_recent.notna().sum())
stop_master.head()
""")
code(r"""
sm_r = stop_master.dropna(subset=["weekday_boardings_recent"])
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
axes[0].scatter(sm_r.weekday_trips, sm_r.weekday_boardings_recent + 0.1, s=10, color=BLUE, alpha=0.6)
axes[0].set_xscale("log"); axes[0].set_yscale("log")
axes[0].set_xlabel("scheduled weekday departures (2026 feed)"); axes[0].set_ylabel("weekday boardings (2023-24 avg, +0.1)")
axes[0].set_title("Ridership vs. scheduled service per stop")
low = sm_r[(sm_r.weekday_boardings_recent < 1) & (sm_r.n_routes == 1)]
axes[0].scatter(low.weekday_trips, low.weekday_boardings_recent + 0.1, s=14, color=PAL[1], label=f"<1 boarding/day, single route ({len(low)})")
axes[0].legend(frameon=False, fontsize=8)
rec = sm_r.ridership_recovery_vs_2018.replace([np.inf], np.nan).dropna().clip(upper=3)
axes[1].hist(rec, bins=30, color=BLUE)
axes[1].axvline(1, color=INK2, ls="--", lw=1); axes[1].set_title("Ridership recovery per stop: recent ÷ 2018 (clipped at 3)")
axes[1].set_xlabel("ratio"); axes[1].set_ylabel("stops")
plt.tight_layout(); plt.show()
print(f"Spearman rho (trips vs boardings): {sm_r[['weekday_trips','weekday_boardings_recent']].corr('spearman').iloc[0,1]:.2f} | "
      f"median boardings/trip: {sm_r.weekday_boardings_per_trip.median():.3f} | median recovery: {rec.median():.2f} | "
      f"stops <1 boarding/day: {(sm_r.weekday_boardings_recent < 1).sum()} ({(sm_r.weekday_boardings_recent < 1).mean():.0%})")
""")
code(r"""
m = folium.Map(location=[33.40, -111.93], zoom_start=12, tiles="CartoDB positron")
folium.GeoJson(boundary.to_json(), style_function=lambda f: {"color": INK, "weight": 1.5, "fill": False, "dashArray": "5,4"}).add_to(m)
for r in stop_master.itertuples():
    b = r.weekday_boardings_recent
    if pd.isna(b):
        folium.CircleMarker([r.stop_lat, r.stop_lon], radius=2, color="#8a8984", weight=0, fill=True, fill_opacity=0.6,
                            tooltip=f"{r.stop_name} - no ridership record").add_to(m)
    else:
        folium.CircleMarker([r.stop_lat, r.stop_lon], radius=float(2 + 2.2 * np.sqrt(b)), color=BLUE, weight=0.5, fill=True, fill_opacity=0.45,
                            tooltip=f"{r.stop_name}: {b:.1f} weekday boardings, {r.weekday_trips} trips").add_to(m)
m
""")

md("## 2.5 Master table 2: `segment_master` (one row per MAG XD segment)")
code(r"""
segment_master = (seg_g.drop(columns="geometry")
                  .merge(near, on="xd_segment_id", how="left")
                  .merge(n_stops.reset_index(), on="xd_segment_id", how="left")
                  .merge(n_trips.reset_index(), on="xd_segment_id", how="left")
                  .merge(n_peak.reset_index(), on="xd_segment_id", how="left")
                  .merge(n_routes.reset_index(), on="xd_segment_id", how="left")
                  .merge(near_any, on="xd_segment_id", how="left")
                  .merge(n_any.reset_index(), on="xd_segment_id", how="left")
                  .merge(pairs.merge(stop_master[["stop_id", "weekday_boardings_recent"]], on="stop_id")
                              .groupby("xd_segment_id").weekday_boardings_recent.sum(min_count=1)
                              .rename("weekday_boardings_within_400m").reset_index(), on="xd_segment_id", how="left")
                  .merge(road_counts, on="street_key", how="left"))
for c in ["stops_within_400m", "weekday_trips_within_400m", "weekday_peak_trips_within_400m", "routes_within_400m", "any_stops_within_400m"]:
    segment_master[c] = segment_master[c].fillna(0).astype(int)

q75 = segment_master.daily_delay.quantile(0.75)
segment_master["top_quartile_delay"] = segment_master.daily_delay >= q75
segment_master["poor_transit_access"] = segment_master.nearest_stop_m > WALK_M
segment_master["flag_congested_poor_access"] = segment_master.top_quartile_delay & segment_master.poor_transit_access
# Freeways are not bus-stop candidates; keep a surface-street version of the flag
segment_master["is_surface_street"] = ~segment_master.functional_classification.isin(["Interstate", "Other Freeways and Expressways"])
segment_master["flag_surface_congested_poor_access"] = segment_master.flag_congested_poor_access & segment_master.is_surface_street
# Strictest version: inside Tempe's official boundary AND no Valley Metro stop of any city within 400 m
segment_master["poor_access_any_stop"] = segment_master.nearest_any_stop_m > WALK_M
segment_master["flag_priority_in_tempe"] = (segment_master.flag_surface_congested_poor_access
                                            & segment_master.in_tempe_boundary & segment_master.poor_access_any_stop)
assert (segment_master.xd_segment_id.values == mag.xd_segment_id.values).all()
segment_master["geometry_wkt"] = mag.geometry.to_wkt().values
assert segment_master.xd_segment_id.is_unique

print(f"daily_delay 75th percentile: {q75:.1f}")
print(segment_master[["top_quartile_delay", "poor_transit_access", "flag_congested_poor_access",
                      "flag_surface_congested_poor_access", "flag_priority_in_tempe"]].sum().to_dict())
print("Share of segments with no Tempe stop within 400 m — inside Tempe boundary: "
      f"{segment_master[segment_master.in_tempe_boundary].poor_transit_access.mean():.0%}, "
      f"outside: {segment_master[~segment_master.in_tempe_boundary].poor_transit_access.mean():.0%}")
print(f"Surface flags inside Tempe boundary: {(segment_master.flag_surface_congested_poor_access & segment_master.in_tempe_boundary).sum()} "
      f"-> of those, also >400 m from ANY Valley Metro stop: {segment_master.flag_priority_in_tempe.sum()}")
pd.crosstab(segment_master.functional_classification, segment_master.flag_congested_poor_access).reindex(FC_ORDER)
""")
code(r"""
cand = segment_master[segment_master.flag_surface_congested_poor_access].sort_values("daily_delay", ascending=False)
print(f"Surface-street segments with top-quartile delay and no stop within {WALK_M} m: {len(cand)} "
      f"({cand.in_tempe_boundary.sum()} touch the Tempe boundary)")
cand[["xd_segment_id", "road_name", "functional_classification", "daily_delay", "peak_tti", "nearest_stop_m",
      "nearest_any_stop_m", "nearest_any_stop_juris", "in_tempe_boundary"]].head(12).round(1)
""")
code(r"""
fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharey=True)
sm = segment_master.dropna(subset=["daily_delay"])
for ax, xcol, xl in [(axes[0], "nearest_stop_m", "nearest TEMPE stop"), (axes[1], "nearest_any_stop_m", "nearest Valley Metro stop (any city)")]:
    out_ = sm[~sm.in_tempe_boundary]; in_ = sm[sm.in_tempe_boundary]
    ax.scatter(out_[xcol], out_.daily_delay, s=8, color="#d9d8d4", label=f"outside Tempe ({len(out_)})")
    ax.scatter(in_[xcol], in_.daily_delay, s=8, color=BLUE, alpha=0.6, label=f"touches Tempe ({len(in_)})")
    f = in_[in_.is_surface_street & in_.top_quartile_delay & (in_[xcol] > WALK_M)]
    ax.scatter(f[xcol], f.daily_delay, s=22, color=PAL[1], label=f"in Tempe, surface, top-quartile delay, >{WALK_M} m ({len(f)})")
    ax.axvline(WALK_M, color=INK2, lw=1, ls="--"); ax.axhline(q75, color=INK2, lw=1, ls=":")
    ax.set_xscale("symlog", linthresh=50); ax.set_xlim(left=0); ax.set_xlabel(f"distance to {xl} (m, symlog)")
    ax.legend(frameon=False, fontsize=8)
axes[0].set_ylabel("daily_delay"); axes[0].set_title("Congestion vs. transit access (Tempe stops only)")
axes[1].set_title("Congestion vs. transit access (all Valley Metro stops)")
plt.tight_layout(); plt.show()
""")
code(r"""
m = folium.Map(location=[33.40, -111.93], zoom_start=12, tiles="CartoDB positron")
base = mag[["xd_segment_id", "geometry"]].copy(); base["geometry"] = base.geometry.simplify(0.00005)
folium.GeoJson(base.to_json(), style_function=lambda f: {"color": "#bdbcb6", "weight": 2}).add_to(m)
folium.GeoJson(boundary.to_json(), style_function=lambda f: {"color": INK, "weight": 1.5, "fill": False, "dashArray": "5,4"}).add_to(m)
fl = mag[["xd_segment_id", "road_name", "daily_delay", "geometry"]].merge(
        segment_master.loc[segment_master.flag_surface_congested_poor_access,
                           ["xd_segment_id", "nearest_stop_m", "nearest_any_stop_m", "nearest_any_stop_juris", "in_tempe_boundary", "flag_priority_in_tempe"]],
        on="xd_segment_id")
fl = gpd.GeoDataFrame(fl, geometry="geometry", crs="EPSG:4326").round(1)
def flag_style(f):
    p = f["properties"]
    if p["flag_priority_in_tempe"]: return {"color": "#d03b3b", "weight": 7}
    return {"color": PAL[1] if p["in_tempe_boundary"] else PAL[6], "weight": 5}
folium.GeoJson(fl.drop(columns="xd_segment_id").to_json(), style_function=flag_style,
               tooltip=folium.GeoJsonTooltip(["road_name", "daily_delay", "nearest_stop_m", "nearest_any_stop_m", "nearest_any_stop_juris"])).add_to(m)
for r in reg[reg.stop_lon.between(*mag.total_bounds[[0, 2]]) & reg.stop_lat.between(*mag.total_bounds[[1, 3]])].itertuples():
    folium.CircleMarker([r.stop_lat, r.stop_lon], radius=2, color=INK if r.jurisdiction == "Tempe" else PAL[1],
                        weight=0, fill=True, fill_opacity=0.6).add_to(m)
m
""")
md("Map key: **red** = priority (inside Tempe, no Valley Metro stop of any city within 400 m); **orange** = flagged surface street touching Tempe (a non-Tempe stop is nearby); **violet** = flagged surface street outside Tempe; grey = other MAG segments; dashed line = city limits; dark dots = Tempe stops; orange dots = other cities' stops.")

md("## 2.6 Save outputs")
code(r"""
def save(df, name):
    df.to_csv(OUT / f"{name}.csv", index=False)
    df.to_parquet(OUT / f"{name}.parquet", index=False)
    print(f"saved {name}: {df.shape}")
save(stop_master, "stop_master")
save(segment_master, "segment_master")
join_df = pd.DataFrame(join_log); save(join_df, "join_report")
sorted(p.name for p in OUT.iterdir())
""")

md("## 2.7 Grouping the files that do not join")
code(r"""
groups = pd.DataFrame([
    ("Transit supply", "tempe_valley_metro_stops, stops, routes, trips, stop_times, shapes, calendar_dates",
     "GTFS keys (stop_id, trip_id, route_id, service_id, shape_id)", "stop_master"),
    ("Transit demand (new)", "tempe_bus_ridership",
     "spatial: ridership point -> nearest Tempe stop (<=30 m)", "stop_master; segment_master (boardings within 400 m)"),
    ("Road congestion", "mag_travel_time_reliability_tempe_area, _full (region context), [sample: superseded], Tempe_Traffic_Counts (new)",
     "xd_segment_id; spatial to GTFS; traffic counts by street name", "segment_master"),
    ("Geography (new)", "tempe_city_boundary",
     "spatial: point/line within polygon", "in_tempe_boundary flags in both masters"),
    ("City-wide context (new)", "tempe_acs_commute_mode_2024, ACSDT5Y2024.B08201 (vehicles available)",
     "single geography (Tempe city) - no join possible", "narrative only"),
    ("Reference / metadata", "agency, feed_info, directions, areas, stop_areas, transfers, frequencies, dataset_explanations",
     "lookup keys; feed_info/dataset_explanations do not join", "labels & QA only"),
], columns=["group", "files", "linkage", "feeds"])
groups
""")

md("---\n# PART 3 — Wrap-up")
code(r"""
wd = stop_master.weekday_trips
print("=== KEY NUMBERS ===")
print(f"Tempe stops: {len(stop_master)} | with weekday service: {(wd>0).sum()} | median weekday departures/stop: {wd.median():.0f}")
print(f"Busiest stops (weekday):", stop_master.nlargest(3, "weekday_trips")[["stop_name", "weekday_trips"]].values.tolist())
print(f"Stops served by 1 route: {(stop_master.n_routes==1).mean():.0%} | Saturday/weekday trip ratio: {stop_master.saturday_trips.sum()/wd.sum():.2f}")
print(f"MAG XD segments: {len(segment_master)} (from {len(mag_raw)} geometry pieces) | median nearest-stop distance: {segment_master.nearest_stop_m.median():.0f} m")
print(f"Segments with no stop within 400 m: {segment_master.poor_transit_access.sum()} | flagged (top-quartile delay & >400 m): "
      f"{segment_master.flag_congested_poor_access.sum()} | surface-street only: {segment_master.flag_surface_congested_poor_access.sum()}")
print(f"Priority segments (in Tempe, surface, top-quartile delay, no stop of ANY city within 400 m): {segment_master.flag_priority_in_tempe.sum()}")
rb = stop_master.weekday_boardings_recent
print(f"Stops with ridership: {rb.notna().sum()}/{len(stop_master)} | median weekday boardings {rb.median():.1f} | "
      f"<1/day: {(rb < 1).sum()} | median recovery vs 2018: {stop_master.ridership_recovery_vs_2018.median():.2f}")
print()
join_df[["left", "right", "key", "left_rows", "matched", "match_rate_%"]]
""")
md(r"""
### Key EDA findings
* **Stops.** 907 Tempe stops, all present in `stops.csv` with identical coordinates. Directions are evenly split across NB/SB/EB/WB. Far-side placement dominates (~70%), with ~17% near-side. The `equipment` field is effectively empty (only `0`s, ~12% populated), so amenity coverage **cannot** be assessed from this data.
* **Service.** All 907 Tempe stops have weekday service on the representative Wednesday; 12 have none on Saturday.
  * The median stop gets ~49 weekday departures. Frequency is very skewed: hubs such as 5th St & Myrtle Av (the Tempe Transportation Center) and the rail stations get 250–390.
  * About 75% of stops are served by a single route. Saturday has ~82% of weekday stop-level departures.
  * Departures peak in the AM and PM. Some trips run past midnight (times up to 26:17).
  * Holidays (Thanksgiving, Christmas, New Year's) run Sunday-level service; Veterans Day and the day after Thanksgiving run reduced service.
* **Congestion.** Delay is an **arterial** problem, not a freeway one.
  * Median `daily_delay` is about 66 on Principal Arterials and 52 on Minor Arterials, versus about 9–13 on freeways and interstates.
  * TTI follows the same order. Arterials run at about 85–87% of free-flow speed; freeways at about 95%.
  * The single worst segment is a short piece of E Guadalupe Rd (delay 512, TTI 2.2). Rural Rd, University Dr and McDowell Rd segments follow.
  * The Tempe box is more congested than the region overall: median delay ~45 vs ~25.
* **Integration.** Every GTFS key join matches at 100%, including `directions`.
  * 28% of Tempe stops belong to a `stop_areas` grouping.
  * About 71% of Tempe stops sit within 50 m of a MAG-monitored road, so stop-level congestion metrics are meaningful for most stops.
* **Access gaps.** The headline flag (top-quartile delay and no Tempe stop within 400 m) catches 93 segments, 84 of them on surface streets. Using the **official boundary**, **only 5 of those 84 touch Tempe**; the rest are in neighboring cities. 404 of the 909 MAG segments touch Tempe.
  * Inside Tempe, ~12% of segments lack a Tempe stop within 400 m. Outside, ~92% do.
  * Counting **every city's stops** removes 2 more of the 5. The final `flag_priority_in_tempe` list has **3 segments**: W Warner Rd ×2 (400 m and 626 m from a stop) and E Guadalupe Rd (738 m).
  * The previous Guadalupe Rd / Avenida del Yaqui candidates lie just **outside** Tempe. Avenida del Yaqui has Guadalupe town stops within 12 m.
* **Ridership (new).** Data covers 638 of 907 stops (bus only), matched by location (91% of records within 30 m; IDs agree 96% of the time).
  * Demand is highly concentrated. The top 10% of stops carry 53% of weekday boardings; the median stop sees 2.5/day and **27% see <1/day**.
  * The busiest stops are Tempe Marketplace, Rural/Tyler (ASU), Priest/Washington, the Tempe Transit Center, Rural/Southern and McClintock/Apache.
  * Ridership is only loosely tied to scheduled service (ρ ≈ 0.32). **138 single-route stops average under 1 boarding/day**, a clear consolidation shortlist, concentrated in south Tempe.
  * Ridership is still ~35–45% of 2018 levels.
* **Traffic volume (new).** Counted volume and MAG delay agree well by road (ρ ≈ 0.71). Scottsdale, Baseline, Broadway and University are both busy and slow, making them bus-priority candidates.
* **Context (new, ACS).** 3.4% of Tempe workers commute by transit, and 7.7% of households (12.7% of 1-person households) have no vehicle. This is city-wide only.

### Data limitations
* **Ridership caveats.** The unit is undocumented (assumed average daily boardings). The latest quarter is 2024 Q1, about 2.5 years before the 2026 schedule, so boardings per trip is indicative only. Q2019_4–Q2020_3 contain anomalies (near-zero values, then a rebound) and are not used. Rail platforms, most Orbit flag zones and transit-center bays have no ridership record.
* **Traffic counts.** They have no coordinates, are 2016–2022 vintage, and are matched to MAG by street name at road level only. 34% of counts (local and campus streets) have no MAG equivalent.
* **ACS.** A single city-wide geography; it cannot be joined to stops. Tract or block-group data would be needed for spatial equity analysis.
* **Schedule ≠ actual service.** This is a planned GTFS feed (2026-10-26 → 2027-01-24). Real-time delays, detours and cancellations are not reflected. Results use one representative weekday and one Saturday only. Wednesday also includes some Wednesday-only school trips (mask `0010000`).
* **Geography (resolved).** The MAG file is a bounding box well beyond the city. The official boundary (`in_tempe_boundary`) and distances to every city's stops (`nearest_any_stop_m`) now handle this. One remaining subtlety: a segment counts as "in Tempe" if any part of it touches the city, so border roads are included.
* **The 400 m cutoff is sharp.** One priority segment (W Warner Rd) is 400.3 m from a stop. Treat the threshold as a screening rule, not a bright line.
* **MAG grain and gaps.** Rows are geometry pieces with repeated metrics, dissolved here to 909 XD segments. 7 rows have placeholder id `no_source` and no metrics; each is kept as its own segment with NaN values. `daily_delay` units are undocumented. The 2,000-row MAG sample file is superseded and was not used.
* **Metadata drift.** The record counts in `dataset_explanations.csv` do not match several files.
* **Coverage gaps.** `frequencies` and `transfers` describe only the PHX Sky Train. The `equipment` field carries no usable amenity information, which matters more now that ridership identifies the stops most worth upgrading.
""")

# ---------------------------------------------------------------- final sample rows
md(r"""
## Final datasets — sample rows
Five random rows of each master table, showing every column. These are the tables saved to `outputs/` (the WKT geometry column is hidden here for readability).
""")
code(r"""
with pd.option_context("display.max_columns", None, "display.max_colwidth", 40):
    print(f"stop_master: {stop_master.shape[0]} rows x {stop_master.shape[1]} columns")
    display(stop_master.sample(5, random_state=42).round(2))
""")
code(r"""
with pd.option_context("display.max_columns", None, "display.max_colwidth", 40):
    print(f"segment_master: {segment_master.shape[0]} rows x {segment_master.shape[1]} columns")
    display(segment_master.drop(columns="geometry_wkt").sample(5, random_state=42).round(2))
    pr = segment_master.loc[segment_master.flag_priority_in_tempe,
            ["xd_segment_id", "road_name", "functional_classification", "daily_delay", "peak_tti",
             "nearest_stop_m", "nearest_any_stop_m", "nearest_any_stop_juris", "road_count_median_24h"]].round(1)
    print(f"\nPriority segments (flag_priority_in_tempe): {len(pr)}")
    display(pr)
""")

# ---------------------------------------------------------------- per-chart notes
NOTES = {
"Tempe stops by travel direction": r"""
> **Why it matters:** Where a stop sits relative to the intersection (far side vs near side) affects bus delay at signals, safety and transfers. These counts are the baseline for any stop-relocation recommendation.
>
> **What we found:**
> * Far-side stops dominate at **640 of 907 (71%)**. The **157 near-side stops** are the natural candidates to review if the city follows the usual far-side guideline for signalized intersections.
> * The 57 "unspecified" stops are mostly **Tempe Transit Center bays** (median 95 weekday departures, about 2× a typical stop). They should be treated as a hub, not as street stops.
> * NB/SB and EB/WB counts are nearly balanced, which is consistent with stops being paired on both sides of each corridor.
""",
"pos_color = {": r"""
> **Why it matters:** This is the base layer for every later question about where stops are missing or redundant.
>
> **What we found:**
> * Stops follow the arterial grid; the gaps between corridors are visible.
> * **110 stops are "Flag Zones"** (hail-anywhere segments), mostly on the free Orbit circulators: Venus 22, Saturn 18, Jupiter 17. Physical stop improvements there mean something different from fixed stops.
""",
"Tempe vs. the rest of the region": r"""
> **Why it matters:** This shows Tempe's place in the regional network and checks that the Tempe subset matches the full stop list.
>
> **What we found:**
> * Tempe has **907 of 8,101 regional stops (11%)**, with coordinates identical to `stops.csv`.
> * Tempe sits in the middle of the network, surrounded by Phoenix, Mesa, Scottsdale and Chandler stops. A road segment at the city edge can therefore be well served by a neighbor's stop that a Tempe-only analysis cannot see (see Part 3).
""",
"Congestion metrics by functional classification": r"""
> **Why it matters:** Buses can only stop on surface streets, so we need to know which road classes actually carry the congestion.
>
> **What we found:** Congestion is an **arterial** problem.
> * Principal Arterials have a median `daily_delay` of **~66** and Minor Arterials **~52**. Interstates (~13) and freeways (~9) are far lower, and freeways also have the tightest TTI.
> * Minor Arterials have the longest tail, including the single worst segment (delay 512, TTI 2.2).
> * Arterials are exactly where Tempe's bus stops are: 97% of stops are nearest to an arterial segment. Arterial delay is therefore directly bus delay.
""",
"Average vs. free-flow speed": r"""
> **Why it matters:** The gap between average and free-flow speed is a simple, intuitive congestion measure that can be used as a scoring feature.
>
> **What we found:**
> * Nearly every segment sits below the diagonal. Freeways cluster near their 65–72 mph free-flow speed, while arterials bunch at 30–45 mph and run at ~85–87% of free flow.
> * Only **5 segments run below 70% of free flow**; those are the true chokepoints.
> * One segment reports an average speed above free flow, a minor data artifact.
""",
"Top 15 most-delayed XD segments": r"""
> **Why it matters:** This is the shortlist of corridors where buses lose the most time, the first places to consider stop consolidation, queue jumps or signal priority.
>
> **What we found:**
> * The list is entirely arterials: Guadalupe, Rural, McDowell, University and others.
> * **9 of the 15 already have a stop within ~110 m**. For those, the issue is bus *reliability* (buses stuck in traffic) rather than missing stops.
> * 5 of the 15 (McDowell, University and Dobson segments) are **~3 km from any Tempe stop**. The official boundary (1.10) confirms they are outside Tempe, and Phoenix or Chandler stops sit 20–220 m away.
> * The worst segment, Guadalupe Rd (delay 512), lies **just outside the city limits**. It is ~800 m from the nearest stop of *any* city, a real gap but not Tempe's.
""",
"cmap = cm.StepColormap": r"""
> **Why it matters:** The map turns segment metrics into corridors that planners recognize, and shows whether high delay is clustered or scattered.
>
> **What we found:**
> * The darkest segments run along the main north–south and east–west arterials (e.g. Rural Rd, University Dr, Guadalupe Rd).
> * Freeway ribbons are light, which confirms the boxplot.
> * Many dark segments lie at the edges of the bounding box, beyond Tempe's stop coverage.
""",
"seg_full = mag_full.drop_duplicates": r"""
> **Why it matters:** This shows whether Tempe's congestion is typical or above the regional norm, which helps justify prioritizing it.
>
> **What we found:**
> * The Tempe area is **more congested than the region**: median `daily_delay` ~45 vs ~25, and median peak TTI 1.20 vs 1.13.
> * Part of that gap is because the regional file includes many low-volume rural and suburban segments. Treat it as context, not proof.
> * The 2,000-row sample file is confirmed to be a strict subset of the full file and is ignored.
""",
"Scheduled trips per service day": r"""
> **Why it matters:** No `calendar.txt` exists, so this chart is how we check that the chosen "representative" days are normal service days.
>
> **What we found:**
> * The chosen days (Wed 11/04, Sat 11/07) sit on the normal plateau of ~7,900 weekday and ~5,500 Saturday trips.
> * **Thanksgiving, Christmas and New Year's Day run Sunday-level service (4,815 trips)**. Veterans Day, the day after Thanksgiving and MLK Day run a reduced weekday (7,448).
> * Picking any of those holidays would have understated service by 6–40%.
""",
"Trips per route (top 25)": r"""
> **Why it matters:** This shows which routes carry the most service across the whole feed, and how much each route cuts back on weekends.
>
> **What we found:**
> * Rail dominates trip counts: the **Streetcar (S, 754 trips), A Line (533) and B Line (486)**. Among buses, the busiest are route 29 and the Tempe Orbit circulators Mars and Mercury (MARS, MERC).
> * Most routes keep substantial Saturday and Sunday service.
> * These are *feed-wide* counts. Tempe-specific service is measured per stop in Part 2.
""",
"System-wide trips starting per hour": r"""
> **Why it matters:** Peak-hour service is when buses and congestion overlap, so peak trips are a key feature of `stop_master`.
>
> **What we found:**
> * Weekday departures at Tempe stops reach **~3,500/hour at 7 AM and 4–5 PM**, against a midday plateau of ~3,100. The peaks are only ~15% above midday, so the network is mostly an all-day, frequency-based service rather than a commuter network.
> * Saturday is flat at ~2,750/hour from 9 AM to 8 PM and converges with weekday service after 8 PM.
> * Some trips run past midnight (GTFS hours 24–26), which is why times were parsed as seconds.
""",
"Full extent of the": r"""
> **Why it matters:** These are the routes a Tempe stop change would affect. Their full extent shows how far a local change can ripple across the region.
>
> **What we found:**
> * **31 routes (144 shape variants)** serve Tempe, and many continue well beyond the city into Phoenix, Mesa, Chandler and Scottsdale.
> * Rail and streetcar lines (orange) cross north Tempe; 37 Tempe stops have rail service.
> * Optimizing stops on these trunk routes affects riders far outside Tempe.
""",
"Weekday scheduled departures per Tempe stop": r"""
> **Why it matters:** Scheduled frequency is a proxy for each stop's importance and separates hubs from lightly used stops. Ridership (Part 2.4) now covers 638 stops; for the other 269, mostly rail platforms, flag zones and transit-center bays, frequency is still the only measure.
>
> **What we found:**
> * The distribution is heavily right-skewed. The median stop gets **49 weekday departures** (about 2–3 per hour per direction), **16 stops get fewer than 30**, and **100 stops get 100 or more**. The busiest are the Tempe Transportation Center at 5th St & Myrtle Av (392) and Rural & Southern (271).
> * **75% of stops are served by just one route**, so removing or moving those stops is lower-risk. Multi-route stops are transfer points and should be protected.
> * **12 stops have no Saturday service**: 9 on the ASU Flash circulator (FLSH), 2 on route 62s and 1 on MARz.
""",
"Congestion vs. transit access (Tempe stops only)": r"""
> **Why it matters:** This is the core screening chart. It looks for segments with high delay and far from any stop (top-right of each panel): congested corridors with poor transit access. The two panels show how much the answer depends on counting other cities' stops.
>
> **What we found:**
> * The relationship is weak and slightly *negative* (Spearman ρ ≈ −0.18). Congested segments tend to be *closer* to stops, because buses run on the busy arterials.
> * **Left (Tempe stops only):** the grey cloud at 1–5 km is segments outside Tempe. Inside Tempe, **5 surface segments** pass the flag.
> * **Right (all Valley Metro stops):** most of the outside-Tempe "gaps" disappear, because Phoenix, Chandler, Mesa and Scottsdale stops serve them. Inside Tempe only **3 segments remain**: two on W Warner Rd and one on E Guadalupe Rd.
""",
"Map key: **red** = priority": r"""
> **Why it matters:** This is the visual check that the flags fall inside the study area. With the official boundary it is now exact rather than approximate.
>
> **What we found:**
> * Most flagged segments (violet) lie **outside Tempe's limits**: McDowell Rd to the north, Dobson Rd to the east, Ray Rd to the south. The orange dots show that other cities' stops serve most of them.
> * **Only 3 priority segments (red) remain**, all inside Tempe:
>   * two on **W Warner Rd**, 400–626 m from the nearest stop, with ~26k vehicles/day;
>   * one on **E Guadalupe Rd**, ~740 m from the nearest stop, with ~21k vehicles/day.
> * One Warner segment is 400.3 m from a stop, essentially at the cutoff. The worst Guadalupe Rd segments and the Avenida del Yaqui segments lie just outside Tempe; Avenida del Yaqui has Guadalupe town stops within 12 m.
> * Within Tempe, nearly every congested arterial already has a stop. The opportunity is about **improving existing stops and bus reliability**, not adding coverage.
""",
"Tempe city limits vs. the MAG bounding box": r"""
> **Why it matters:** Every "inside vs. outside Tempe" decision in this notebook now uses the official limits instead of a rough stand-in. This makes the access-gap flags defensible.
>
> **What we found:**
> * The city is **40.0 sq mi (103.7 km²)**. The polygon has 5 small holes (≤0.25 km² each), which are too small to be the Town of Guadalupe and are probably county islands.
> * The MAG "Tempe area" box is much bigger than the city: **only 404 of 909 segments (44%) touch Tempe**. Everything grey in the map was previously muddying the gap analysis.
> * 899 of 907 "Tempe" stops are inside the limits. The other 8 sit on border streets (Kyrene/Elliot, Ray Rd, 48th St), just across the line.
> * Other cities' stops (orange) ring Tempe on all sides, so a segment just outside the line is usually well served.
""",
"long = rid.melt": r"""
> **Why it matters:** Ridership is the demand measure the project was missing. The trend tells us which quarters can be trusted as a "current" baseline.
>
> **What we found:**
> * **Weekday boardings in 2023–24 are roughly 40–45% of pre-2020 levels** (Tempe total ~4,800/day vs ~10–12k), and the average per reporting stop fell from ~15 to ~7. Weekend ridership held up somewhat better (~43% of 2018 at matched stops vs ~35% on weekdays).
> * **Q2019_4 and Q2020_1 are near zero and Q2020_2–3 rebound.** That does not match the COVID timeline (March 2020), so those quarters look like a data-collection or labelling problem and are excluded. The baseline uses 2018; "recent" uses the last 4 quarters (Q2023_2–Q2024_1).
> * The set of reporting stops shifts over time (640–710). Weekday and weekend rows cover the same stops from 2020 onward.
""",
"BASE_Q = [q for q": r"""
> **Why it matters:** This identifies the stops that matter most to riders (protect and upgrade) and the many that are barely used (candidates for consolidation).
>
> **What we found:**
> * Ridership is **extremely concentrated**: the top 10% of stops carry **53%** of weekday boardings. The median stop sees only **2.5 boardings/day**, and **27% see fewer than 1**.
> * The busiest stops are **Tempe Marketplace, Rural Rd & Tyler St (ASU), Priest Dr & Washington St**, the Tempe Transit Center and the Rural/Southern and McClintock/Apache intersections, at ~50–115 boardings/day.
> * These high-ridership stops are the natural first candidates for shelters and amenities. Note that `equipment` can't show what they already have.
""",
"SUFFIX = {": r"""
> **Why it matters:** Counted traffic volume shows how busy each road is. It adds the volume side that MAG's delay metrics lack, and it can help rank corridors for bus priority.
>
> **What we found:**
> * The busiest counted streets are **Baseline, Elliot, Scottsdale and Rural (30–33k vehicles/day)**, followed by Broadway, McClintock and Warner (~26–28k).
> * The data is **old and patchy**: counts run from 2016 to 2022, mostly 2019 and 2022, with **no coordinates**. Each street has 1–12 counts, so only road-level comparisons are reliable.
> * Some streets are split by direction (`NB/SB Price Rd`), and `Priest Dr` / `Priest Drive` are spelled two ways. The join normalizes these.
""",
"acs = pd.read_csv(DATA": r"""
> **Why it matters:** This is city-wide context on who depends on transit. It can't be mapped to individual stops, so it's mainly for framing.
>
> **What we found:**
> * **Only 3.4% of Tempe workers commute by transit** (2.7% by bus), 4.3% of those who don't work from home. 21% work from home, 3.7% walk and 2.4% bike.
> * **7.7% of households (6,032) have no vehicle.** Among 1-person households it is **12.7%**. These residents depend on transit for every trip, not just commuting.
> * **Limitation:** one number for the whole city. Block-group or tract ACS data would be needed to find *where* zero-vehicle households cluster relative to stops. This data is useful context but **cannot drive stop-level decisions**.
""",
"road_counts = (tc.groupby": r"""
> **Why it matters:** This checks whether two independent sources agree on which roads are congested: MAG travel-time data and the city's traffic counts.
>
> **What we found:**
> * They agree well: **Spearman ρ ≈ 0.71** across the 19 roads that appear in both. **Scottsdale Rd, Baseline Rd, Broadway Rd and University Dr** are both high-volume and high-delay, so they are strong candidates for bus priority treatments.
> * Elliot Rd carries ~32k vehicles/day but has moderate delay, which is a sign of good capacity.
> * Only **66% of counts (19 of 36 streets)** match a MAG road. The rest are local and campus streets (Apache Blvd, College Ave, 5th St) that MAG doesn't monitor.
""",
"sm_r = stop_master.dropna": r"""
> **Why it matters:** Comparing ridership with scheduled service shows stop **productivity**. Stops with many buses but almost no boardings are the clearest consolidation candidates. Stops with high ridership deserve investment.
>
> **What we found:**
> * Service and ridership are only loosely related (**Spearman ρ ≈ 0.32**). Most stops get 36–50 buses/day regardless of use, which is why the points form vertical stripes.
> * **138 single-route stops average under 1 boarding/day** (orange). Removing them would barely affect riders and would speed up buses.
> * **Recovery is weak almost everywhere**: the median stop is at **35%** of its 2018 ridership, and very few stops exceed 2018 levels.
> * **Caution:** ridership is from 2023–24 and the schedule is from 2026, so treat boardings per trip as indicative.
""",
"radius=float(2 + 2.2": r"""
> **Why it matters:** The map shows *where* demand is, so stop decisions can be checked against geography. For example, a low-use stop next to a high-use one is a consolidation candidate.
>
> **What we found:**
> * Demand concentrates around **ASU and downtown (Rural Rd, University Dr, Mill Ave)**, **Tempe Marketplace**, and the **Rural/Southern and McClintock/Apache** intersections.
> * South Tempe stops are mostly small circles. South of about Elliot Rd the median stop sees **0.9 boardings/day**, versus 2.7–3.7 farther north: low ridership spread over many stops, the strongest consolidation territory.
> * Grey dots have no ridership record (269 stops, mostly rail platforms, Orbit flag zones and transit-center bays). The ridership file appears to cover fixed bus stops only.
""",
}
def _src(c):
    return c.source if isinstance(c.source, str) else "".join(c.source)
hits = {k: 0 for k in NOTES}
new_cells = []
for c in cells:
    new_cells.append(c)
    for k, note in NOTES.items():
        if k in _src(c):
            new_cells.append(nbf.v4.new_markdown_cell(note.strip("\n")))
            hits[k] += 1
missing_hits = [k for k, v in hits.items() if v != 1]
assert not missing_hits, f"note markers not matched exactly once: {missing_hits}"
cells = new_cells

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
from pathlib import Path
out = str(Path(__file__).resolve().parent.parent / "tempe_bus_stops_eda.ipynb")
nbf.write(nb, out)
print("wrote", out, len(cells), "cells")
