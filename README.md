# Improving bus access in Tempe, Arizona

**Data4Good · Transit planning, optimization and simulation**

With eight additional bus-hours per weekday, where could Tempe make the biggest difference for residents? We compared adding stops, changing timetables and combining both. **We recommend piloting nine new boarding locations and nine extra weekday trips.** The model estimates that **14,201 residents (7.86% of the study population) across 35 Census block groups** could gain nearby service, walk less or spend less time waiting for a scheduled bus.

[Review the submission](submission/consolidated/) · [Final findings](submission/FINAL_RESULTS.md) · [End-to-end pipeline](submission/PIPELINE.md)

[View the proposed service map](outputs/optimization/wider_impact/reach.png) · [Explore the evaluation notebook](outputs/optimization/optimization_evaluation.ipynb) · [Check the results](outputs/optimization/wider_impact/portfolios.csv) · [Reproduce the analysis](#reproduce-the-analysis)

## Why we recommend keeping time in reserve

The plan with the widest modeled reach used almost every available minute. When we varied operating times in 1,000 simulations, it exceeded the illustrative 480-minute weekday allowance in 52% of trials. We reran the combined model with a 400-minute planning limit, leaving room for a 20% increase in operating time.

| Weekday plan | New stops | Extra trips | Bus-minutes used | Residents potentially reached | Trials over 480 minutes |
|---|---:|---:|---:|---:|---:|
| Full allowance | 23 | 9 | 479.6 | 16,240 (8.99%) | 52% |
| **Recommended reserve plan** | **9** | **9** | **399.4** | **14,201 (7.86%)** | **0%** |

The reserve plan gives up 2,039 potential beneficiaries and retains **87.4% of the full plan’s reach**. It leaves 80.6 bus-minutes available for delays. Both plans stayed within their planning limits before simulation. The stress test describes performance under the assumed timing variation. Actual operations will require field validation.

## Who could benefit?

We represented each populated 2020 Census block by one point and counted its population at most once across all qualifying improvements. The denominator is **180,587 residents**. These are estimates of potential access to service. No service change or increase in ridership has been observed.

| Qualifying improvement | Residents counted once |
|---|---:|
| Newly within a 400 m walk of service | 484 |
| At least 100 m less walking to a route and direction, excluding those gaining first access | 2,456 |
| At least two minutes less expected scheduled waiting | 11,261 |
| **Any qualifying improvement** | **14,201** |

The [portfolio table](outputs/optimization/wider_impact/portfolios.csv) records 2,859 residents with shorter walks. Of these, 403 also gained first access, so the table above excludes them from the walking row. [Check individual Census blocks](outputs/optimization/wider_impact/blocks.csv).

**Shorter scheduled waits account for 79% of potential beneficiaries.** Eight proposed morning trips on Orbit Saturn and one on Route 56 explain those gains.

| Service | Extra weekday trips | Mean scheduled wait before | Modeled wait after | Residents with qualifying wait savings |
|---|---:|---:|---:|---:|
| Orbit Saturn | 8 | 15.00 min | 7.88 min | 8,272 |
| Route 56 (Priest Drive) | 1 | 11.57 min | 9.43 min | 2,989 |

[Proposed stop coordinates](outputs/optimization/wider_impact/stops.csv) · [Trip schedule](outputs/optimization/wider_impact/trips.csv) · [Waiting-time calculations](outputs/optimization/wider_impact/wait_comparison.csv)

![Map of proposed boarding locations, added service and residential areas in Tempe](outputs/optimization/wider_impact/reach.png)

## How we reached the decision

### 1. Identify where service needs attention

We joined Valley Metro schedules and ridership, MAG travel-time reliability, traffic counts, Tempe boundaries and Census demographics into tables covering **907 stops and 909 road segments**. Nine of the 15 most delayed segments already had a stop within about 110 m. That finding led us to compare changes in service frequency with improvements in walking access.

We ranked existing stops using four weighted components. A higher priority score calls for investigation. Low ridership alone does not justify closing a stop.

| Component | Weight | Share of component variation between priority thirds (η²) | What the final model rewards |
|---|---:|---:|---|
| Equity and accessibility | 30% | 36.3% | Access improvements weighted by community need |
| Congestion and reliability | 30% | 52.5% | Shorter scheduled waits weighted by population |
| Ridership impact | 25% | 15.7% | Residents with a qualifying opportunity |
| Placement and efficiency | 15% | 1.0% | Shorter walks weighted by population |

We compared the top 303, middle 302 and bottom 302 stops using descriptive statistics, MANOVA, Welch’s ANOVA and Holm-adjusted pairwise tests. Congestion and equity showed the largest separation. Because the same components defined the groups, those differences cannot establish causation or predict an intervention’s impact. The weights remain provisional policy choices.

[Exploratory analysis](tempe_bus_stops_eda.ipynb) · [Weight sensitivity](outputs/weight_revision/v2/weight_selection_report.md) · [Priority analysis](outputs/priority_thirds/optimization_results.ipynb) · [Statistical results](outputs/priority_thirds/thirds_anova.csv)

### 2. Screen new locations and timetable changes

We used pedestrian paths and existing route geometry to screen **50 potential new boarding locations**. These were separate from the ranking of existing stops. Ten groups proposed new sites in both directions. Thirty paired one new site with an existing return stop.

We also tested timetable changes against the December 16, 2026 weekday schedule. For each residential point, we compared walking paths and expected waits before and after the proposed change. We assumed ten additional seconds per new stopping event and capped prior walking distances at 400 m when calculating walking gains.

[Site screening](outputs/optimization/expanded_50/README.md) · [Service assumptions](outputs/config/wider_config.json) · [Schedule calculations](outputs/src/wider_service.py)

In the [stop-only study](submission/FINAL_RESULTS.md), ten new stops provided first-time two-way access for 558 residents. Twelve reached the maximum of 561 within the candidate set. Additional sites could still shorten walks, but the small remaining gain in first access made timetable improvements worth testing.

### 3. Compare five service strategies under the same time allowance

We used Gurobi to choose projects that maximize weighted benefits. The table compares the saved solutions at the same **480 additional bus-minutes per weekday**. A bus-minute is one minute of operation by one bus, summed across vehicles.

| Model | Strategy | New stops | Added trips | Bus-minutes used | Potential reach |
|---|---|---:|---:|---:|---:|
| M1 | Add stops | 35 | 0 | 191.2 | 5,493 (3.04%) |
| M2 | Protected siting | 35 | 0 | 191.2 | 5,493 (3.04%) |
| M3 | Extend service and add circulator trips | 0 | 8 | 430.1 | 8,859 (4.91%) |
| M4 | Increase frequency | 0 | 4 | 478.4 | 12,142 (6.72%) |
| M5 | Combine stop and timetable options | 23 | 9 | 479.6 | **16,240 (8.99%)** |

Frequency alone reached **2.21 times** as many potential beneficiaries as stop additions alone. The stop-only models used fewer minutes under the available site and route constraints. M1 and M2 use the same stop options and access protections in this final comparison and return identical results. The combined model had the highest reach and was the basis for the reserve test.

[All model runs](outputs/optimization/wider_impact/models.csv) · [Gurobi implementation](outputs/src/wider_impact.py) · [Stress-test settings](outputs/config/optimization_config.json)

<details>
<summary><strong>Optimization formulation and constraints</strong></summary>

For each project $j$, binary $x_j$ indicates selection. For each eligible Census block and project pair $(b,j)$, $z_{bj}$ assigns credit for the benefit. The solver maximizes the sum of weighted, normalized opportunities across blocks.

$$
\max \sum_{(b,j)} z_{bj}\left(0.30 E_{bj}+0.30 C_{bj}+0.25 R_{bj}+0.15 P_{bj}\right)
$$

- **No double counting.** Credit requires a selected action, $z_{bj} \le x_j$, and each block receives at most one credit, $\sum_j z_{bj} \le 1$. Continuous assignments between zero and one admit an integral optimum here.
- **Operating time.** Total added weekday bus-minutes must fit the scenario allowance. Among equal-benefit plans the solver prefers fewer minutes.
- **Project limits.** The model permits at most 50 project units overall and eight per route. A timetable project can include several trips.
- **Compatibility.** A route can receive at most one timetable package. A timetable change cannot be combined with new stops on the same route because its operating time assumes the original stopping pattern.
- **Access protection.** The stop and combined models retain three specified access projects at the allowances shown above.

</details>

## Limits and next steps

Before a pilot, verify boarding space, accessible paths, crossings, staffing, fleet availability, recovery time and funding. Compare predicted waits with observed passenger waits and check who uses the new service.

The model measures scheduled waiting and walking opportunities. It cannot establish reductions in road congestion, emissions or actual journey times. Census block points approximate household locations. Ridership records end in early 2024, while the modeled schedule covers a weekday in 2026.

**Route and arrival data provided by permission of Valley Metro.** Walking paths derive from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See the [data and assumptions guide](outputs/optimization/wider_impact/README.md) for geographic sources and interpretation.

## Reproduce the analysis

**To review the results without installing anything**, open the [executed final notebook](outputs/optimization/final_plan/final_implementation_summary.ipynb), then compare the [before-and-after table](outputs/optimization/final_plan/before_after_summary.csv) and [scenario comparison](outputs/optimization/final_comparison/scenario_comparison.csv). The [consolidated submission](submission/consolidated/) groups the files for review.

**To rerun the analysis**, use a fresh copy of the full repository. The commands below use a macOS or Linux shell and start in the repository root, the folder containing `outputs/`, `scripts/` and `submission/`. Work in the same terminal throughout. A rerun replaces generated tables and notebooks, so keep the original copy for comparison.

### 1. Prepare the environment

Use Python 3.12 and the [project dependencies](submission/requirements.txt). The optimizer requires a valid Gurobi license. If Gurobi cannot discover your license, set `GRB_LICENSE_FILE` to its location outside the repository.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r submission/requirements.txt
python -m ipykernel install --prefix "$VIRTUAL_ENV" --name tempe --display-name "Python (Tempe)"
```

### 2. Recompute the five models and the reserve plan

This is the shortest route to the headline results. Use the saved walking network, candidate locations, revision 2 weights and weekday timetable. Skip the raw-data rebuild unless you need to regenerate those inputs.

```sh
(cd outputs && python src/wider_impact.py)
```

[The optimizer](outputs/src/wider_impact.py) calls the service calculations and runs the stress tests. Check [models.csv](outputs/optimization/wider_impact/models.csv) at `cap = 480` and [portfolios.csv](outputs/optimization/wider_impact/portfolios.csv) at `plan = with reserve`. **Stop here if you only need to verify the service recommendation.**

### 3. Refresh the maps and waiting-time comparison

The final report reads `wait_comparison.csv`. The repository includes this table for the published scenario. To regenerate it and the figures, open [optimization_evaluation.ipynb](outputs/optimization/optimization_evaluation.ipynb) in Jupyter or VS Code, select **Python (Tempe)** and run the notebook from top to bottom in its original folder. The **Wider impact** section reruns the service study and generates the [wait comparison](outputs/optimization/wider_impact/wait_comparison.csv) and [map](outputs/optimization/wider_impact/reach.png). If you changed any service inputs, complete this step before building the report.

### 4. Build the final tables and report

Run these files in order from the repository root. The first two scripts assemble the scenario comparison and detailed recommendations. The third creates the notebook. The last two commands execute it and export a readable HTML report.

```sh
python outputs/src/compare_final_scenarios.py
python outputs/src/final_intervention_plan.py
python scripts/build_final_summary_notebook.py
REPORT=outputs/optimization/final_plan/final_implementation_summary.ipynb
python -m jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=tempe --ExecutePreprocessor.timeout=600 "$REPORT"
python -m jupyter nbconvert --to html "$REPORT"
```

Open `outputs/optimization/final_plan/final_implementation_summary.html`. The **12-stop maximum-access** file describes a separate stop-only scenario. The **nine-stop combined-service** file belongs to the recommended plan, with the nine extra trips listed separately in [trips.csv](outputs/optimization/wider_impact/trips.csv). Do not add the two plans together.

### 5. Check the results

```sh
(
  cd outputs || exit 1
  export PYTHONPATH=src
  python -m unittest discover -s tests -p 'test_optimization.py'
  python -m unittest discover -s tests -p 'test_equity.py'
  python -m unittest discover -s tests -p 'test_wider_impact.py'
)
```

| Check | Expected result with the published inputs |
|---|---|
| Full allowance | 23 stops, 9 trips, 479.6 bus-minutes, 16,240 potential beneficiaries |
| With reserve | 9 stops, 9 trips, 399.4 bus-minutes, 14,201 potential beneficiaries |
| Unique reach | 484 + 2,456 + 11,261 = 14,201 residents, or 7.86% of 180,587 |
| Stress tests | 52% over budget for the full plan and 0% for the reserve plan across 1,000 trials |

If results differ, check the December 16, 2026 service date, the [service thresholds](outputs/config/wider_config.json), the [simulation seed and limits](outputs/config/optimization_config.json) and the saved revision 2 weights. Newer transit feeds or street networks may produce different results.

<details>
<summary><strong>Optional full rebuild from source data · Run after step 1 and before step 2</strong></summary>

The repository excludes raw competition inputs. Use the file list below and the [geographic input guide](outputs/optimization/access_map/README.md). Set `CENSUS_API_KEY` in your shell, put the Arizona block-group ZIP in `data/census/`, and set `INPUT_DIRECTORY` to the absolute path of a fresh folder containing `gtfs.zip`, `blocks.zip`, `place.zip` and `az.osm.pbf`. Match the original source versions. The workflow below intentionally retains the published revision 2 weights for the final comparison.

| Order | Files to run | Outputs |
|---|---|---|
| A | EDA notebook → demographic join | Stop and segment masters with Census attributes |
| B | Stop scores → overall scores → weight sensitivity | Baseline scores and a separate weight replay |
| C | Access map → map renderer → timetable extract | Pedestrian access, service schedules and route shapes |
| D | Baseline → demo → mapped → expanded equity → expanded map | Earlier comparisons, 50 candidate sites, consolidation and congestion screens |

```sh
# A. Use the existing EDA notebook. To regenerate its source first, run scripts/build_notebook.py.
python -m jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.kernel_name=tempe --ExecutePreprocessor.timeout=1200 tempe_bus_stops_eda.ipynb
python scripts/build_demographic_join.py

# B–D. Run in a subshell so the next step starts back at the repository root.
(
  set -e
  cd outputs
  python src/score_bus_stops.py
  python src/overall_scores.py
  python src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/replay
  python src/access_map.py "${INPUT_DIRECTORY:?Set INPUT_DIRECTORY first}"
  python src/render_access_map.py
  python src/wider_service.py "$INPUT_DIRECTORY/gtfs.zip"
  python src/optimization.py baseline
  python src/optimization.py demo
  python src/optimization.py mapped
  python src/expanded_equity.py "$INPUT_DIRECTORY"
  python src/map_expanded.py
)
```

Use a fresh replay directory each time. The sensitivity script refuses to overwrite an existing `final_weights.json`. Compare the replay with `outputs/weight_revision/v2/`, which the optimizer reads. For the separate descriptive statistics, install base R with `Rscript` on PATH and run [optimization_results.ipynb](outputs/priority_thirds/optimization_results.ipynb) from its own folder using the saved thirds table. This notebook does not select the service plan.

**Return to step 2** to optimize, build the report and validate. See the [pipeline](submission/PIPELINE.md) for optional submission packaging and the [reproduction notes](submission/REPRODUCIBILITY.md) for excluded inputs.

</details>


<details>
<summary><strong>Rebuild the original data tables from raw sources</strong></summary>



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

### Raw CSV inputs

Put the raw CSVs in the repo root, next to the notebook.
   * **GTFS** `stops.csv`, `stop_times.csv`, `trips.csv`, `routes.csv`, `shapes.csv`, `calendar_dates.csv`, `agency.csv`, `feed_info.csv`, `directions.csv`, `frequencies.csv`, `transfers.csv`, `areas.csv`, `stop_areas.csv`.
   * **Tempe and MAG** `tempe_valley_metro_stops.csv`, `mag_travel_time_reliability*.csv` (3 files), `tempe_bus_ridership.csv`, `tempe_city_boundary.csv`, `Tempe_Traffic_Counts.csv`.
   * **Metadata and ACS** `dataset_explanations.csv`, `tempe_acs_commute_mode_2024.csv`, `ACSDT5Y2024.B08201-*.csv`.
### Source limitations

* **Schedule vs. ridership dates.** The schedule is a planned 2026–27 GTFS feed, while the ridership data ends in 2024 Q1, so boardings per trip is indicative only.
* **Ridership units.** The unit is undocumented; it is assumed to be average daily boardings. Quarters 2019 Q4–2020 Q3 contain anomalies and are not used.
* **Traffic counts.** They have no coordinates and date from 2016–2022. They are matched to MAG by street name only.
* **ACS.** The original ACS inputs are city-wide and cannot be joined to individual stops. The demographic-build script instead uses the 2024 ACS 5-year block-group API data for Maricopa County, matched to 2024 TIGER/Line block-group geography using `GEOID`.

### Block-group demographics and spatial joins

The project now supports neighborhood-level population, median household income, zero-vehicle households, and transit commuters.

1. For an isolated demographic-only run, install the geospatial environment: `python -m venv .venv && .venv/bin/pip install 'numpy<2' pandas geopandas 'pyarrow<20'`.
2. Download [`tl_2024_04_bg.zip`](https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_04_bg.zip) (Arizona 2024 TIGER/Line block groups) to `data/census/`.
3. Request a free [Census API key](https://api.census.gov/data/key_signup.html), then run `CENSUS_API_KEY='your-key' .venv/bin/python scripts/build_demographic_join.py`. The script downloads the ACS 2024 5-year block-group values itself and caches them locally.

The script creates a block-group demographic dataset by merging ACS to TIGER/Line on the 12-character `GEOID`, then uses GeoPandas to assign each stop to its containing block group. Road segments use their representative point so each segment retains one row rather than being duplicated when it crosses a boundary. See `outputs/demographic_join_report.csv` for row counts and match rates.

Zero-vehicle household counts use ACS table B25044: owner-occupied plus renter-occupied units with no vehicle available, divided by total occupied units. Percentages remain missing when estimates are unavailable or the denominator is zero. Negative Census special-value codes are treated as missing, including suppressed income estimates. A geographic match does not guarantee that every ACS estimate is available.

* **Amenities.** The `equipment` field carries no usable information, so stop amenities (shelters, benches) can't be assessed.

</details>
