# End-to-end pipeline

For a first run, use the [beginner guide](Bear%20Data%20README.md). Its report command needs only the full repository and Python. The steps below are for rebuilding the analysis on macOS or Linux. On Windows use a Linux shell such as WSL for these steps. Start in a fresh copy to protect previous outputs.

The project proceeds from raw schedules, ridership and road data to cleaned tables, priority scores, optimized stop and service options, then reports. To reuse the included cleaned tables and network screens, complete step 1 and skip to step 4. To regenerate the final report from saved model runs, skip the solver entirely and use the beginner guide.

This guide reproduces the project without putting credentials, raw source data, or a Gurobi license into the submission. Run commands from the repository root unless a step says otherwise.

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

Get the original supplied files from the project organizer. Match the [root README file list](../README.md) exactly. Put CSVs alongside the root README. Create `data/census/` and put the [Arizona block group ZIP](https://www2.census.gov/geo/tiger/TIGER2024/BG/tl_2024_04_bg.zip) there as `tl_2024_04_bg.zip` without extracting it. Request a [Census API key](https://api.census.gov/data/key_signup.html). Replace the placeholder below and keep the same terminal open:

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

Only use this section if replacing the saved network inputs. After scoring and before optimization, follow the [map source list](../outputs/optimization/access_map/README.md). Place `gtfs.zip`, `blocks.zip`, `place.zip` and `az.osm.pbf` in a fresh `data/network/` folder to avoid stale cached links. The expanded screen also requires the original `named.json` road labels from the project team. Without that file, keep the supplied screens together. Run these commands from the repository root.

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

For the automated route run `.venv/bin/python scripts/run_report.py`, then run the test commands below starting at `cd outputs`. The report command also creates a separate review folder. Skip step 6 unless you want to replace the official copy. For manual execution use the entire block below instead.

```sh
.venv/bin/python outputs/src/compare_final_scenarios.py
.venv/bin/python outputs/src/final_intervention_plan.py
.venv/bin/python scripts/generate_stop_decisions.py --output outputs/bus_stop_decisions.csv
.venv/bin/python scripts/enrich_stop_decisions.py
.venv/bin/python scripts/build_final_summary_notebook.py
.venv/bin/python -m nbconvert --to notebook --execute \
  outputs/optimization/final_plan/final_implementation_summary.ipynb --inplace
.venv/bin/python -m nbconvert --to html \
  outputs/optimization/final_plan/final_implementation_summary.ipynb \
  --output final_implementation_summary.html \
  --output-dir outputs/optimization/final_plan

cd outputs
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_optimization.py'
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_equity.py'
PYTHONPATH=src ../.venv/bin/python -m unittest discover -s tests -p 'test_wider_impact.py'
cd ..
```

Key planning outputs are in `outputs/optimization/final_plan/`. The two plan-specific stop-action files are `maximum_access_stop_predictions.csv` (12 additions) and `combined_service_stop_predictions.csv` (9 additions plus separate added trips). `stop_removal_prediction.csv` correctly records no approved removals.

## 6. Stage the human-review folder

Back up edits in `submission/consolidated/` first. This deletes and rebuilds that folder. Check the HTML report and CSV counts using the beginner guide. For a normal project review, stop here.

```sh
.venv/bin/python scripts/stage_final_artifacts.py --replace
```

This recreates `submission/consolidated/` with editable code, configuration, tests, canonical result tables, maps, the executed final notebook, and documentation. It excludes raw data, licenses, tokens, and virtual environments.

## 7. Build the Kaggle verification ZIP

First submit the exact competition prediction CSV on Kaggle. Then pass that same unchanged file and the required metadata to the builder:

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
