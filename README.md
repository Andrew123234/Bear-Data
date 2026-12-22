# Improving bus access in Tempe, Arizona

**Data4Good · Transit planning, optimization and simulation**

With eight additional bus-hours per weekday, where could Tempe make the biggest difference for residents? We compared adding stops, changing timetables and combining both. **We recommend piloting nine new boarding locations and nine extra weekday trips.** The model estimates that **14,201 residents (7.86% of the study population) across 35 Census block groups** could gain nearby service, walk less or spend less time waiting for a scheduled bus.

[Review the submission](submission/consolidated/) · [Final findings](submission/FINAL_RESULTS.md) · [End-to-end pipeline](submission/PIPELINE.md)

[View the proposed service map](outputs/optimization/wider_impact/reach.png) · [Explore the evaluation notebook](outputs/optimization/optimization_evaluation.ipynb) · [Check the results](outputs/optimization/wider_impact/portfolios.csv) · [Reproduce the analysis](#reproduce-the-analysis)

## Step 1. Collect and integrate transportation data

We started by collecting data from several sources.

| Data source | Information obtained |
|---|---|
| Valley Metro GTFS | Bus routes, schedules, stops and trip frequency |
| MAG travel-time data | Congestion, delays and roadway reliability |
| Ridership data | Number of passengers boarding buses |
| Traffic counts | Traffic volume along road segments |
| Census and ACS | Population, income, vehicle ownership and commuting patterns |
| OpenStreetMap | Pedestrian walking networks and distances |

We combined these datasets into two main tables.

- **907 bus stops** in `stop_master.csv`.
- **909 road segments** in `segment_master.csv`.

The purpose was to understand both the transportation network and the populations that depend on it.

We observed four patterns in the baseline data.

- Approximately 12% of road segments lacked a bus stop within 400 meters.
- Nine of the 15 most-delayed road segments already had a bus stop within approximately 110 meters.
- The top 10% of stops accounted for 53% of boardings.
- Approximately 27% of stops averaged fewer than one boarding per day.

This suggested that simply adding more bus stops everywhere would be an incomplete solution. Existing service reliability was also an important issue.

[Source — Exploratory analysis](tempe_bus_stops_eda.ipynb)

## Step 2. Score all 907 existing bus stops

We evaluated every existing bus stop according to four objectives.

| Objective | Weight | What it evaluates |
|---|---:|---|
| Demographic equity and accessibility | 30% | How dependent the surrounding population is on accessible transportation |
| Congestion and reliability | 30% | Traffic delays and reliability concerns |
| Ridership impact | 25% | Passenger demand and potential impact |
| Placement and operational efficiency | 15% | Stop positioning and operational characteristics |

We calculated each stop’s priority score as follows.

$$
\boxed{
S_i=0.30E_i+0.30C_i+0.25R_i+0.15P_i
}
$$

- Higher scores indicate greater priority for investigation or improvement.
- Lower scores indicate lower immediate priority.

The following hypothetical scores illustrate the ranking.

| Bus stop | Equity | Congestion | Ridership | Placement | Overall |
|---|---:|---:|---:|---:|---:|
| A | 0.90 | 0.80 | 0.70 | 0.60 | 0.775 |
| B | 0.50 | 0.40 | 0.60 | 0.30 | 0.465 |
| C | 0.20 | 0.30 | 0.10 | 0.40 | 0.235 |

Stop A would receive the highest priority.

We also performed sensitivity analysis on the scoring weights to evaluate how dependent the rankings were on the chosen weights.

[Source — Revised scoring weights](outputs/weight_revision/v2/final_weights.json)

## Step 3. Divide the stops into priority groups

We divided the 907 stops into three groups.

| Priority group | Number of stops |
|---|---:|
| Top third | 303 |
| Middle third | 302 |
| Bottom third | 302 |
| **Total** | **907** |

We used the following descriptive and statistical comparisons.

- Mean and median comparisons.
- Distribution analysis.
- ANOVA.
- MANOVA.
- Welch's ANOVA.
- Pairwise statistical comparisons with Holm corrections.

The purpose was to understand which objective scores most strongly differentiated the three groups.

### Statistical findings

| Objective | Effect size ($\eta^2$) |
|---|---:|
| Congestion and reliability | **52.5%** |
| Equity and accessibility | **36.3%** |
| Ridership impact | 15.7% |
| Placement and efficiency | 1.0% |

Our analysis identified congestion and equity as having the greatest separation across priority groups.

However, we retained ridership and placement in the final optimization.

Also, an effect size of 52.5% does not mean congestion was responsible for 52.5% of the transportation problems. It means 52.5% of the observed variation in congestion scores occurred between the three priority groups.

[Source — Priority analysis notebook](outputs/priority_thirds/optimization_results.ipynb)

## Step 4. Screen 50 potential boarding locations

We shifted from evaluating existing bus stops to identifying locations where transportation service could potentially be improved.

We constructed a pedestrian walking network using OpenStreetMap and evaluated candidate locations along existing bus routes.

We screened candidate sites using the following criteria.

- Distance from existing bus stops.
- Proximity to existing bus routes.
- Pedestrian walking distances.
- Availability of service in the opposite direction.
- Surrounding residential population.
- Potential accessibility improvements.

This produced **50 candidate directional bus stop locations**.

The word *directional* is important because a northbound and southbound stop on opposite sides of the road are separate boarding locations.

The 50 locations form 40 groups.

- 10 groups contained two proposed stops each.
- 30 groups contained one proposed stop with an existing return stop.

$$
10(2)+30(1)=50
$$

### Why this matters

Suppose we identify a neighborhood where residents have difficulty accessing transportation.

The highest-scoring existing bus stop might be located 700 meters away. Improving that particular stop might do very little to reduce walking distance.

Instead, adding a new stop closer to that neighborhood could substantially improve accessibility.

That is why we needed to generate potential new locations.

These locations passed a geographic and network screening process. Physical construction feasibility still requires verification.

[Source — 50 candidate locations](outputs/optimization/expanded_50/README.md)

## Step 5. Measure the operating cost of adding stops

We initially investigated how much accessibility could improve by adding new bus stops.

However, adding stops creates a trade-off.

| Benefit | Drawback |
|---|---|
| Shorter walking distances | More stopping events |
| Increased transportation coverage | Additional operating time |
| Improved accessibility | Potentially longer bus journeys |
| More convenient boarding locations | Additional operational resources |

Our model assumed that each additional stopping event requires **10 seconds of additional operating time**.

For example, suppose a proposed stop is served by 60 bus trips every weekday.

$$
60\times10=600\text{ seconds}
$$

$$
=10\text{ additional bus-minutes per weekday}
$$

Therefore, we needed to consider operating resources when selecting which stops to add.

We also recognized that adding a nearby bus stop does not necessarily solve the problem of waiting 20–30 minutes for a bus.

This led us to investigate changes to bus schedules and service frequency.

In the [stop-only study](submission/FINAL_RESULTS.md), ten new stops provided first-time two-way access for 558 residents. Twelve reached the maximum of 561 within the candidate set. Additional sites could still shorten walks, but the small remaining gain in first access made timetable improvements worth testing.

## Step 6. Develop five different optimization models

We developed five different models to determine which type of transportation intervention would produce the greatest benefit.

| Model | Policy | What it does |
|---|---|---|
| M1 | Stop additions | Adds bus stops to improve walking accessibility |
| M2 | Protected siting | Adds stops with additional siting protections |
| M3 | Longer service | Extends existing service and introduces additional circulator trips |
| M4 | Increased frequency | Adds departures to reduce scheduled waiting times |
| M5 | Combined intervention | Allows a combination of the preceding service options |

Instead of assuming that one transportation policy would be optimal, we evaluated multiple alternatives.

### Model 1 — Add bus stops

Suppose someone currently walks 600 meters to reach a bus stop.

Adding a new stop could reduce their walking distance to 250 meters.

In this example, the walk shortens by 350 meters.

$$
600-250=350\text{ meters}
$$

The model conservatively caps previous walking distances at 400 meters when calculating walking gains, so it would credit 150 meters of improvement in this example.

### Model 2 — Protected siting

This scenario examines how protecting priority access projects affects stop selection.

In the final comparison, M1 and M2 use the same candidate set and preserve the same three access projects at the 480-minute allowance. Their identical results reflect that shared implementation.

### Model 3 — Extend transportation service

This model investigates extending existing service and adding circulator departures.

For example, residents might already live close to a bus stop but have limited transportation availability when they need to travel.

Extending service could improve their access without constructing additional stops.

### Model 4 — Increase bus frequency

Suppose buses currently arrive every 30 minutes.

For uniformly distributed arrivals and evenly spaced buses, the average wait is half the interval.

$$
E[W]=\frac{30}{2}=15\text{ minutes}
$$

Doubling frequency reduces the interval to 15 minutes.

$$
E[W]=\frac{15}{2}=7.5\text{ minutes}
$$

The expected saving per passenger is 7.5 minutes.

$$
15-7.5=7.5\text{ minutes}
$$

Our model uses scheduled departure times to calculate expected waiting times, allowing it to account for uneven gaps between departures.

### Model 5 — Combined intervention

Gurobi can combine the following options.

- Additional stops.
- Additional departures.
- Extended service.
- Circulator service improvements.

This allows the optimization to address multiple transportation problems simultaneously.

[Source — Final optimization code](outputs/src/wider_impact.py)

## Step 7. Use Gurobi to determine the optimal combination

We now needed to determine which interventions to implement given limited operating resources.

The final optimization takes a slightly different approach from the original bus stop scoring system.

### Original scoring system

Higher scores indicate that an existing stop needs more attention.

### Final optimization system

Higher benefit scores indicate that a proposed intervention provides more potential value.

We retained the original four objective weights but adapted the components to measure proposed service improvements.

| Objective | Weight | Final model interpretation |
|---|---:|---|
| Equity | 30% | Accessibility improvements weighted by community need |
| Congestion and reliability | 30% | Population-weighted scheduled waiting-time improvements |
| Ridership impact | 25% | Share of residents potentially benefiting |
| Placement | 15% | Population-weighted walking-distance improvements |

The reliability component became a measure of scheduled waiting-time improvement. This distinction is important because the final model does not directly establish a reduction in roadway congestion.

### Decision variables

$$
x_j=
\begin{cases}
1 & \text{if project }j\text{ is selected}\\
0 & \text{otherwise}
\end{cases}
$$

A project could represent a new bus stop, a group of additional departures or another service intervention.

Our model also uses variables to associate residential Census blocks with selected improvements.

### Objective function

Gurobi maximizes the weighted benefit across residential blocks.

$$
\boxed{
\max Z=0.30E+0.30C+0.25R+0.15P
}
$$

Each component represents a normalized measure of potential improvement.

### Operating-time constraint

One of our most important constraints was an illustrative allowance of 480 additional bus-minutes per weekday.

$$
\boxed{
\sum_j t_jx_j\leq480
}
$$

Here $t_j$ represents the additional operating time required for project $j$.

$$
480\text{ minutes}=8\text{ bus-hours}
$$

Think of this as giving Gurobi eight additional hours of transportation service to allocate throughout the network.

It could spend those hours on additional stops, additional trips or a combination of both.

<details>
<summary><strong>Optimization formulation and constraints</strong></summary>

For each project $j$, binary $x_j$ indicates selection. For each eligible Census block and project pair $(b,j)$, $z_{bj}$ assigns credit for the benefit. The solver maximizes the sum of weighted, normalized opportunities across blocks.

$
\max \sum_{(b,j)} z_{bj}\left(0.30 E_{bj}+0.30 C_{bj}+0.25 R_{bj}+0.15 P_{bj}\right)
$

- **No double counting.** Credit requires a selected action, $z_{bj} \le x_j$, and each block receives at most one credit, $\sum_j z_{bj} \le 1$. Continuous assignments between zero and one admit an integral optimum here.
- **Operating time.** Total added weekday bus-minutes must fit the scenario allowance. Among equal-benefit plans the solver prefers fewer minutes.
- **Project limits.** The model permits at most 50 project units overall and eight per route. A timetable project can include several trips.
- **Compatibility.** A route can receive at most one timetable package. A timetable change cannot be combined with new stops on the same route because its operating time assumes the original stopping pattern.
- **Access protection.** The stop and combined models retain three specified access projects at the allowances shown above.

</details>

## Step 8. Compare the performance of all five models

We compared all five modeled plans under the 480-minute operating allowance.

| Model | Added stops | Added trips | Potential residents benefiting | Population reached |
|---|---:|---:|---:|---:|
| M1 — Additions | 35 | 0 | 5,493 | 3.04% |
| M2 — Protected siting | 35 | 0 | 5,493 | 3.04% |
| M3 — Longer service | 0 | 8 | 8,859 | 4.91% |
| M4 — Frequency | 0 | 4 | 12,142 | 6.72% |
| **M5 — Combined** | **23** | **9** | **16,240** | **8.99%** |

[Source — Model comparison results](outputs/optimization/wider_impact/models.csv)

Increasing bus frequency alone potentially benefited more than twice as many residents as adding bus stops alone.

$$
\frac{12,142}{5,493}\approx2.21
$$

However, combining both policies produced the greatest potential reach.

We calculated the relative gain over stop additions alone.

$$
\frac{16,240-5,493}{5,493}\times100
=195.65\%
$$

The combined model potentially reached approximately **196% more residents**.

This supports our original finding that accessibility problems involve both physical proximity and the availability of transportation service.

## Step 9. Perform a simulation to account for uncertainty

> If the combined model could reach 8.99% of the population, why did we ultimately report 7.86%?

We compared two operating limits to test how much potential reach we would give up for more operating flexibility.

The full plan nearly exhausts the operating allowance.

$$
479.6\text{ out of }480\text{ minutes}
$$

The remaining margin is less than one minute.

$$
480-479.6=0.4\text{ minutes}
$$

There is practically no flexibility if buses take longer than expected.

We therefore conducted **1,000 simulation stress tests** to investigate the consequences of uncertainty in operating times.

We divided the 480-minute allowance by 1.20 and reran the combined model with a 400-minute planning limit. This leaves room for a 20% increase in operating time.

| Metric | Full allowance | With operating reserve |
|---|---:|---:|
| Added stops | 23 | 9 |
| Added trips | 9 | 9 |
| Additional bus-minutes | 479.6 | 399.4 |
| Remaining operating time | 0.4 min | 80.6 min |
| Potential residents benefiting | 16,240 | 14,201 |
| Population reached | 8.99% | 7.86% |
| Simulations exceeding allowance | 52% | 0% |

The full solution exceeded the operating allowance in approximately 520 of the 1,000 modeled trials.

The reserve solution exceeded it in none of the 1,000 trials.

That does not guarantee the reserve solution will never exceed its allowance in real life, but it performed substantially better under the modeled uncertainty.

### The trade-off between reach and operating flexibility

The reserve plan reduces estimated reach by the following amount.

$$
16,240-14,201=2,039
$$

potential beneficiaries in exchange for substantially greater operating flexibility.

The reserve plan retained approximately **87.4% of the potential population reach** of the full solution.

The result depends on the timing assumptions and does not guarantee future performance.

[Source — Final recommendation and stress tests](outputs/optimization/README.md)

## Step 10. Recommend nine additional stops and nine additional trips

We recommend piloting the following service package.

- **Nine additional bus stops.**
- **Nine additional weekday bus trips.**
- **399.4 additional bus-minutes per weekday.**
- **80.6 minutes of operating reserve.**

The additional departures were concentrated on two services.

| Route | Added trips | Average expected wait before | Average expected wait after | Reduction |
|---|---:|---:|---:|---:|
| Orbit Saturn | 8 | 15.00 min | 7.88 min | 7.12 min |
| Route 56 — Priest Drive | 1 | 11.57 min | 9.43 min | 2.13 min |

These are modeled scheduled waiting times for the affected residential populations.

[Source — Waiting-time comparisons](outputs/optimization/wider_impact/wait_comparison.csv)

![Map of proposed boarding locations, added service and residential areas in Tempe](outputs/optimization/wider_impact/reach.png)

## Step 11. Calculate how many residents could benefit

We assigned each populated 2020 Census block to a representative point and used block populations to estimate how many people could benefit from the recommended improvements.

The study population provides the denominator.

$$
180,587
$$

A resident could qualify through one of three improvements.

| Type of improvement | Qualification | Unique residents |
|---|---|---:|
| New transportation accessibility | Newly within 400 meters walking distance of service | 484 |
| Shorter walking distance | At least 100 meters shorter walk, excluding new-access beneficiaries | 2,456 |
| Shorter expected waiting time | At least two minutes less scheduled waiting | 11,261 |
| **Total** | | **14,201** |

The [portfolio results](outputs/optimization/wider_impact/portfolios.csv) list 2,859 people with shorter walks. Of these, 403 also gained first access, leaving 2,456 additional residents in the walking category. We counted each [Census block](outputs/optimization/wider_impact/blocks.csv) once.

Dividing the unique count by the study population gives the estimated reach.

$$
\boxed{
\frac{14,201}{180,587}\times100=7.86\%
}
$$

### Breakdown of the 14,201 beneficiaries

| Benefit | Percentage of beneficiaries |
|---|---:|
| New accessibility | 3.41% |
| Shorter walking distance | 17.29% |
| Shorter waiting time | 79.30% |

**Approximately 79% of our estimated beneficiaries qualified through shorter waiting times.**

[Source — Final population estimates](outputs/optimization/wider_impact/README.md)

## Limits and next steps

Before a pilot, verify boarding space, accessible paths, crossings, staffing, fleet availability, recovery time and funding. Compare predicted waits with observed passenger waits and check who uses the new service.

The model measures scheduled waiting and walking opportunities. It cannot establish reductions in road congestion, emissions or actual journey times. Census block points approximate household locations. Ridership records end in early 2024, while the modeled schedule covers a weekday in 2026.

**Route and arrival data provided by permission of Valley Metro.** Walking paths derive from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See the [data and assumptions guide](outputs/optimization/wider_impact/README.md) for geographic sources and interpretation.

## Reproduce the analysis

| Run order | File or command | What to verify |
|---|---|---|
| 1 | `submission/requirements.txt` | Install the dependencies in Python 3.12 and configure Gurobi |
| 2 | `outputs/src/wider_impact.py` | Five model runs and both operating plans |
| 3 | `outputs/optimization/optimization_evaluation.ipynb` | Maps, waiting times and scenario figures |
| 4 | `outputs/src/compare_final_scenarios.py` | Cross-model comparison table |
| 5 | `outputs/src/final_intervention_plan.py` | Stop decisions and before-and-after results |
| 6 | `scripts/build_final_summary_notebook.py` | Generate the final report notebook |
| 7 | `outputs/optimization/final_plan/final_implementation_summary.ipynb` | Execute and export the HTML report |
| 8 | `outputs/tests/` | Run the three validation suites listed below |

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

### 4–7. Build the final tables and report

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

### 8. Check the results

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
