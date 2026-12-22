# End-to-end pipeline

This guide reproduces the project without putting credentials, raw source data, or a Gurobi license into the submission. Run commands from the repository root unless a step says otherwise.

## 1. Create the environment

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r submission/requirements.txt
```

For optimization, install an eligible Gurobi license outside the repository and point the process to it:

```sh
export GRB_LICENSE_FILE="/path/to/your/gurobi.lic"
```

Do not copy a license file, token, password, or API key into the project or ZIP.

## 2. Supply external inputs

The verification ZIP intentionally excludes these inputs. A full raw-data rebuild requires the files and permissions described in the root `README.md`:

- Valley Metro GTFS schedule tables and permissioned route/arrival inputs;
- Tempe stop, ridership, boundary, and traffic-count data;
- MAG travel-time reliability data;
- 2020 Census blocks, 2024 TIGER/Line Arizona block groups, and an ACS API key;
- OpenStreetMap pedestrian-network inputs.

Place the raw CSVs in the repository root as named in `README.md`. Place `tl_2024_04_bg.zip` in `data/census/`. Set the ACS key only in your shell session:

```sh
export CENSUS_API_KEY="your-key"
```

## 3. Rebuild the base tables and demographics

```sh
.venv/bin/python scripts/build_notebook.py
.venv/bin/python -m jupyter nbconvert --to notebook --execute --inplace tempe_bus_stops_eda.ipynb
.venv/bin/python scripts/build_demographic_join.py
```

These steps produce the analysis-ready stop and road-segment masters and their demographic joins.

## 4. Score and optimize

Run from `outputs/`:

```sh
cd outputs
../.venv/bin/python src/score_bus_stops.py
../.venv/bin/python src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/v2
../.venv/bin/python src/optimization.py baseline
../.venv/bin/python src/optimization.py demo
../.venv/bin/python src/optimization.py mapped
../.venv/bin/python src/expanded_equity.py
../.venv/bin/python src/map_expanded.py
../.venv/bin/python src/wider_impact.py
cd ..
```

`expanded_equity.py` also refreshes the congestion-aware and consolidation field-review screens. Rebuilding the original pedestrian access screen itself requires the supplied geographic/GTFS source folder; see `outputs/optimization/access_map/README.md` before running `src/access_map.py`.

## 5. Build final decisions and validate

```sh
.venv/bin/python outputs/src/compare_final_scenarios.py
.venv/bin/python outputs/src/final_intervention_plan.py
.venv/bin/python scripts/build_final_summary_notebook.py
.venv/bin/python -m jupyter nbconvert --to notebook --execute \
  outputs/optimization/final_plan/final_implementation_summary.ipynb --inplace
.venv/bin/python -m jupyter nbconvert --to html \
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
