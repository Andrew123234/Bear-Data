# Optimizing Tempe Bus Stops — EDA & Data Integration

Data4Good project. The notebook covers:
* exploratory analysis of Valley Metro GTFS schedules, MAG travel-time reliability, stop-level ridership, Tempe's city boundary, traffic counts and Census (ACS) commute data;
* joining those sources into two analysis-ready tables.

## Key takeaway
**Within Tempe, the opportunity is improving existing stops and bus reliability rather than adding coverage.**

* Inside Tempe's city limits, only ~12% of road segments lack a bus stop within 400 m (¼ mile).
* 9 of the 15 most-delayed road segments already have a stop within ~110 m. There, buses are stuck in arterial traffic; stops aren't missing.
* Only **3 segments** in Tempe combine top-quartile delay with no stop of *any* city within 400 m: two on W Warner Rd and one on E Guadalupe Rd.
* Ridership points to **consolidation**:
  * 27% of stops average under 1 boarding/day;
  * the top 10% of stops carry 53% of boardings;
  * 138 single-route stops see under 1 boarding/day, half of them in south Tempe.

Full findings, join match rates and data limitations are in Part 3 of the notebook.

## What's in this repo

| Path | Contents |
|---|---|
| `tempe_bus_stops_eda.ipynb` | The analysis, already executed with all outputs, charts and maps. Each chart has a short "why it matters / what we found" note. |
| `outputs/stop_master.csv` / `.parquet` | One row per Tempe stop (907 × 40): location, routes, weekday/Saturday/peak trips, ridership, boardings per trip, nearest MAG segment and its congestion. |
| `outputs/segment_master.csv` / `.parquet` | One row per MAG road segment (909 × 39): congestion metrics, distance to the nearest stop (Tempe and any city), stops/trips/boardings within 400 m, traffic counts, inside-Tempe flag, and the "high congestion + poor access" flags. |
| `outputs/join_report.csv` / `.parquet` | Every join in the notebook with row counts and match rates. |
| `scripts/build_notebook.py` | Generates the notebook from scratch. Edit this rather than the `.ipynb` if you're making structural changes. |

**The raw data is not included.** The 23 source CSVs (~75 MB) are kept out of the repo by `.gitignore`.

## Running it yourself

1. Put the raw CSVs in the repo root, next to the notebook:
   * GTFS: `stops.csv`, `stop_times.csv`, `trips.csv`, `routes.csv`, `shapes.csv`, `calendar_dates.csv`, `agency.csv`, `feed_info.csv`, `directions.csv`, `frequencies.csv`, `transfers.csv`, `areas.csv`, `stop_areas.csv`.
   * Tempe and MAG: `tempe_valley_metro_stops.csv`, `mag_travel_time_reliability*.csv` (3 files), `tempe_bus_ridership.csv`, `tempe_city_boundary.csv`, `Tempe_Traffic_Counts.csv`.
   * Metadata and ACS: `dataset_explanations.csv`, `tempe_acs_commute_mode_2024.csv`, `ACSDT5Y2024.B08201-*.csv`.
2. Install the dependencies (Python 3.12):
   ```
   pip install pandas numpy matplotlib seaborn geopandas shapely pyproj folium scipy pyarrow nbformat nbconvert ipykernel
   ```
3. Run from the repo root:
   ```
   jupyter nbconvert --to notebook --execute --inplace tempe_bus_stops_eda.ipynb
   ```
   A full run takes a few minutes. The notebook reads `stop_times.csv` (920k rows) in chunks.

## Main caveats

* **Schedule vs. ridership dates.** The schedule is a planned 2026–27 GTFS feed, while the ridership data ends in 2024 Q1, so boardings per trip is indicative only.
* **Ridership units.** The unit is undocumented; it is assumed to be average daily boardings. Quarters 2019 Q4–2020 Q3 contain anomalies and are not used.
* **Traffic counts.** They have no coordinates and date from 2016–2022. They are matched to MAG by street name only.
* **ACS.** The Census data is a single city-wide figure and cannot be joined to individual stops.
* **Amenities.** The `equipment` field carries no usable information, so stop amenities (shelters, benches) can't be assessed.
