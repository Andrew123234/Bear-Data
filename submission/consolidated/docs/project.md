# Optimizing Tempe Bus Stops — EDA & Data Integration

**New here?** Follow the [first-run guide](submission/Bear%20Data%20README.md) to open the report or rebuild it on Windows, macOS or Linux. The [full pipeline](submission/PIPELINE.md) covers the original data, optimization and competition submission.

**[View final results](outputs/optimization/README.md)** · [Open the evaluation notebook](outputs/optimization/optimization_evaluation.ipynb) · [Find a folder or rerun a study](outputs/README.md)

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
| `outputs/*_demographics.csv` / `.parquet` | `stop_master` and `segment_master` enriched with 2024 ACS block-group demographics. |
| `scripts/build_demographic_join.py` | Downloads are separated from the repo; this script performs the GEOID merge and GeoPandas spatial joins. |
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
* **ACS.** The original ACS inputs are city-wide and cannot be joined to individual stops. The demographic-build script instead uses the 2024 ACS 5-year block-group API data for Maricopa County, matched to 2024 TIGER/Line block-group geography using `GEOID`.

## Block-group demographics and spatial joins

The project now supports neighborhood-level population, median household income, zero-vehicle households, and transit commuters.

1. Install the isolated geospatial environment: `python -m venv .venv && .venv/bin/pip install 'numpy<2' pandas geopandas 'pyarrow<20'`.
2. Download [`tl_2024_04_bg.zip`](https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_04_bg.zip) (Arizona 2024 TIGER/Line block groups) to `data/census/`.
3. Request a free [Census API key](https://api.census.gov/data/key_signup.html), then run `CENSUS_API_KEY='your-key' .venv/bin/python scripts/build_demographic_join.py`. The script downloads the ACS 2024 5-year block-group values itself and caches them locally.

The script creates a block-group demographic dataset by merging ACS to TIGER/Line on the 12-character `GEOID`, then uses GeoPandas to assign each stop to its containing block group. Road segments use their representative point so each segment retains one row rather than being duplicated when it crosses a boundary. See `outputs/demographic_join_report.csv` for row counts and match rates.

Zero-vehicle household counts use ACS table B25044: owner-occupied plus renter-occupied units with no vehicle available, divided by total occupied units. Percentages remain missing when estimates are unavailable or the denominator is zero. Negative Census special-value codes are treated as missing, including suppressed income estimates. A geographic match does not guarantee that every ACS estimate is available.
* **Amenities.** The `equipment` field carries no usable information, so stop amenities (shelters, benches) can't be assessed.
