# Bear Data | Run the Tempe bus project

This project uses bus schedules, walking distances and neighborhood data to evaluate changes to bus service in Tempe, Arizona. The recommended plan adds nine boarding positions and nine weekday trips. No closures are approved.

**Start here.** To see the finished work, open [the HTML report](finalized%20files%20and%20output/final_implementation/final_implementation_summary.html) in a browser. To regenerate it from the included model results, follow the next section. To recompute scores, solve the models or start with raw data, go to [Full analysis](#full-analysis).

## Run the report

Install [Python 3.12](https://www.python.org/downloads/). Extract the Git download before opening a terminal. On Windows use PowerShell. On macOS or Linux use Terminal. Type `cd ` followed by the path to the folder, then press Enter.

- **Full repository or extracted verification ZIP** — start in the folder containing `scripts`, `outputs` and `submission`. Run the block for your system below.
- **Only the Git submission folder** — start beside `restore_project.py`. Run `python3.12 restore_project.py` on macOS or Linux, or `py -3.12 restore_project.py` on Windows. Then run `cd report-workspace`. This restores the report inputs and code. Use the full repository for the original analysis.

Use a fresh copy. The report command updates generated files under `outputs/`. Run one line at a time and stop if a command fails. The first creates an isolated Python environment, the second installs packages and the third rebuilds the report. No solver license or API key is needed for this section.

**macOS or Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r submission/report-requirements.txt
.venv/bin/python scripts/run_report.py
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r submission/report-requirements.txt
.\.venv\Scripts\python.exe scripts\run_report.py
```

## Check the result

Wait for **Report ready**. The script recalculates scenario comparisons and stop benefits, executes the final notebook, exports HTML and creates `review-copy/`. It reuses saved maps, model results and earlier notebooks. Nothing is uploaded.

| File inside review-copy | Expected result for the included data |
|---|---|
| `final_implementation/final_implementation_summary.html` | Three interactive maps and seven figures. Internet access is needed for map tiles and scripts. PNGs work offline. |
| `notebooks/final_implementation_summary.ipynb` | Executed notebook with calculations and embedded visuals. |
| `data/bus_stop_decisions_enriched.csv` | 906 KEEP, 9 ADD and 1 REVIEW. Filter by action to see each stop’s benefit. |
| `data/before_after_summary.csv` | Residents within 400 m of service rise from 90,738 to 91,222. |

Count paired directions once per group. First access and walk improvements can overlap. The 14,201 residents with any modeled benefit are potential beneficiaries, not predicted riders.

If Python is missing, reopen the terminal after installation. For missing modules, repeat the install line with the same Python. For missing files, check that `scripts`, `outputs` and `submission` are in your current directory. To rerun, rename the old `review-copy` first and repeat the last command.

**Stop here if you only need the report.**

## Full analysis

Use the complete Git repository on macOS or Linux, or a Linux shell on Windows. Start at the repository root. To reuse the saved cleaned tables and network screens, complete step 1 and jump to step 4. For a raw rebuild, complete every step and read the optional network section before starting step 4.

## 1. Create the environment

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r submission/requirements.txt
.venv/bin/python -m pip check
```

For optimization, install an eligible Gurobi license outside the repository and point the process to it:

```sh
export GRB_LICENSE_FILE="/path/to/your/gurobi.lic"
```

Do not copy a license file, token, password, or API key into the project or ZIP.

Replace the example path with the actual license path. Check that the solver starts with `.venv/bin/python -c "import gurobipy as gp; gp.Model()"`. A restricted license can still fail on large models. If that happens, use a full license or the saved report workflow.

## 2. Supply external inputs

The verification ZIP intentionally excludes these inputs. A full raw-data rebuild requires the files and permissions described in the root `README.md`:

- Valley Metro GTFS schedule tables and permissioned route/arrival inputs;
- Tempe stop, ridership, boundary, and traffic-count data;
- MAG travel-time reliability data;
- 2020 Census blocks, 2024 TIGER/Line Arizona block groups, and an ACS API key;
- OpenStreetMap pedestrian-network inputs.

Get the original supplied files from the project organizer. Use these original filenames.

- GTFS schedule tables — `stops.csv`, `stop_times.csv`, `trips.csv`, `routes.csv`, `shapes.csv`, `calendar_dates.csv`, `agency.csv`, `feed_info.csv`, `directions.csv`, `frequencies.csv`, `transfers.csv`, `areas.csv`, `stop_areas.csv`.
- Local data — `tempe_valley_metro_stops.csv`, three `mag_travel_time_reliability*.csv` files, `tempe_bus_ridership.csv`, `tempe_city_boundary.csv`, `Tempe_Traffic_Counts.csv`.
- Metadata and demographics — `dataset_explanations.csv`, `tempe_acs_commute_mode_2024.csv`, `ACSDT5Y2024.B08201-*.csv`.

 Put CSVs alongside the root README. Create `data/census/` and put the [Arizona block group ZIP](https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_04_bg.zip) there as `tl_2024_04_bg.zip` without extracting it. Request a [Census API key](https://api.census.gov/data/key_signup.html). Replace the placeholder below and keep the same terminal open:

```sh
export CENSUS_API_KEY="your-key"
```

## 3. Rebuild the base tables and demographics

```sh
.venv/bin/python scripts/build_notebook.py
.venv/bin/python -m nbconvert --execute --inplace --ExecutePreprocessor.timeout=1800 tempe_bus_stops_eda.ipynb
.venv/bin/python scripts/build_demographic_join.py
```

These steps produce the analysis-ready stop and road-segment masters and their demographic joins.

## 4. Score and optimize

The following commands reuse saved pedestrian links, candidate sites and timetable extracts. Run from the repository root. The first command enters `outputs/` and the last returns to the root.

```sh
cd outputs
../.venv/bin/python src/score_bus_stops.py
../.venv/bin/python src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/v2
../.venv/bin/python src/optimization.py baseline
../.venv/bin/python src/optimization.py demo
../.venv/bin/python src/optimization.py mapped
../.venv/bin/python src/expanded_equity.py
../.venv/bin/python src/map_expanded.py
cd ..
.venv/bin/python -m nbconvert --execute --inplace --ExecutePreprocessor.timeout=3600 outputs/optimization/optimization_evaluation.ipynb
```

`expanded_equity.py` refreshes congestion and consolidation screens. The evaluation notebook runs the wider service model and refreshes its map, reach and target figures. Wait for the notebook write to finish before continuing.

### Optional network rebuild

Only use this section if replacing the saved network inputs. After scoring and before optimization, obtain the Valley Metro GTFS feed GTFS_v4.5_20260914, [Arizona Census blocks](https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_04_tabblock20.zip), [Arizona places](https://www2.census.gov/geo/tiger/TIGER2024/PLACE/tl_2024_04_place.zip) and the December 18, 2026 [Arizona OpenStreetMap extract](https://download.geofabrik.de/north-america/us/arizona.html). Place `gtfs.zip`, `blocks.zip`, `place.zip` and `az.osm.pbf` in a fresh `data/network/` folder to avoid stale cached links. The expanded screen also requires the original `named.json` road labels from the project team. Without that file, keep the supplied screens together. Run these commands from the repository root.

```sh
cd outputs
../.venv/bin/python src/access_map.py ../data/network
../.venv/bin/python src/render_access_map.py
../.venv/bin/python src/access_map.py ../data/network --equity-links
../.venv/bin/python src/access_map.py ../data/network --expanded
../.venv/bin/python src/expanded_equity.py ../data/network
../.venv/bin/python src/wider_service.py ../data/network/gtfs.zip
cd ..
```

Resume step 4 at `cd outputs` and skip the two scoring commands. A different source date can change the sites, counts and field checks. Review those changes before publishing.

## 5. Build final decisions and validate

Run the report and checks below. Rename a previous `review-copy` first. Each test suite should finish with `OK`.

```sh
.venv/bin/python scripts/run_report.py
cd outputs
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_optimization.py'
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_equity.py'
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_wider_impact.py'
cd ..
```

Key planning outputs are in `outputs/optimization/final_plan/`. The two plan-specific stop-action files are `maximum_access_stop_predictions.csv` (12 additions) and `combined_service_stop_predictions.csv` (9 additions plus separate added trips). `stop_removal_prediction.csv` correctly records no approved removals.

## 6. Stage the human-review folder

Back up edits in `submission/finalized files and output/` first. This deletes and rebuilds that folder. Check the HTML report and CSV counts against the table above. For a normal project review, stop here.

```sh
.venv/bin/python scripts/stage_final_artifacts.py --replace
```

This recreates `submission/finalized files and output/` with editable code, configuration, tests, canonical result tables, maps, the executed final notebook, and documentation. It excludes raw data, licenses, tokens, and virtual environments.

## 7. Build the Kaggle verification ZIP

Only use the example disclosure if it is accurate for your team. First submit the exact competition prediction CSV on Kaggle. Then pass that same unchanged file and the required metadata to the builder:

```sh
.venv/bin/python scripts/build_verification_package.py \
  --team-name "Your Team Name" \
  --email "team@example.edu" \
  --prediction "/absolute/path/to/exact_kaggle_submission.csv" \
  --submission-reference "Kaggle submission ID or timestamp" \
  --submission-time "YYYY-MM-DD HH:MM ET" \
  --withheld-disclosure "No team member viewed or used withheld Kaggle test answers."
```

The output is `submission_packages/Your_Team_Name_Code.zip`. The builder copies the supplied prediction CSV byte-for-byte, records its SHA-256 hash in the ZIP README, and rejects a ZIP larger than 50 MB. Review the generated README, save the ZIP, and use the matching team details in Qualtrics.

## Reproduction limits

The executed notebook and final tables can be inspected without raw inputs. A full raw-data rerun cannot be completed from the ZIP alone because permissioned/supplied data are deliberately excluded. The planning model estimates access and scheduled-service effects; it does not establish actual ridership, road-congestion, or carbon changes.
