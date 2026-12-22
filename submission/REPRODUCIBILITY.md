# Reproduction and verification guide

## Environment

Create a Python 3.12 environment and install `requirements.txt`. Optimization reruns require a valid Gurobi license. The executed final notebook can be opened without rerunning the optimizer.

## Inputs intentionally excluded

The verification package must not contain supplied competition data. Full reruns additionally require the raw source files listed in the repository README: Valley Metro GTFS and permissioned route/arrival inputs, Tempe stop/ridership/traffic files, MAG reliability files, Census/TIGER files, and OpenStreetMap extracts. Place them at the paths described in the root README before rerunning the source pipeline.

## Run order

1. Run `tempe_bus_stops_eda.ipynb` to rebuild stop and segment masters.
2. Run `scripts/build_demographic_join.py` after supplying Census/TIGER inputs.
3. From `outputs`, run the scoring/revision tools and `src/expanded_equity.py`. The 50-stop script also writes consolidation and congestion-aware outputs.
4. Run `src/final_intervention_plan.py`.
5. Run `scripts/build_final_summary_notebook.py`, then execute `outputs/optimization/final_plan/final_implementation_summary.ipynb`.

## Verification limits

The submitted Kaggle prediction CSV is not present in this repository. It must be passed as the exact previously submitted file to `scripts/build_verification_package.py`. The builder records its SHA-256 hash in the generated README and fails if the file is missing or the ZIP exceeds 50 MB.

The final analysis estimates access, walking, scheduled waits, and candidate operating time. It does not estimate actual rider shifts, roadway congestion reduction, or carbon emissions.
