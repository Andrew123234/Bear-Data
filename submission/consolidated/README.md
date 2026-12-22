# Consolidated final project

Start with the [beginner guide](docs/Bear%20Data%20README.md). You can read this copy directly. Running the scripts requires the full repository.

Open the [HTML summary](final_implementation/final_implementation_summary.html) in a browser or the [notebook](notebooks/final_implementation_summary.ipynb) in Jupyter. Maps need internet access. PNGs work offline.

Filter [stop benefits](data/bus_stop_decisions_enriched.csv) by action. Count paired directions once per group. Follow the [pipeline](docs/pipeline.md) from the full repository root to rebuild and validate the plan.

`code/` contains editable Python; `data/` contains canonical final CSVs; `final_implementation/` contains the browser summary, maps, figures and GIS layers; `notebooks/`, `tests/`, `config/`, and `docs/` support reproduction. Raw/supplied data, historical duplicate revisions, legacy demos, archives, credentials and local environments are excluded.

The Kaggle prediction CSV is not in this repository. Add the exact submitted file only when building the verification ZIP with `code/scripts/build_verification_package.py`.
