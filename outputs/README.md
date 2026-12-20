# Tempe analysis guide

**[Start with the final results](optimization/README.md)** for the recommended service package, maps and population estimates. For the full analysis, open [optimization_evaluation.ipynb](optimization/optimization_evaluation.ipynb) and search for **Wider impact**. The [wider_impact folder](optimization/wider_impact/) contains the final tables and figures.

The similarly named [optimization_results.ipynb](priority_thirds/optimization_results.ipynb) answers an earlier question about how the 907 existing stops rank. Use it for the priority thirds, ANOVA and MANOVA.

## Which folder does what?

Folders hold saved data or code. The middle column identifies the script or notebook to run. Scripts are in [src](src/) unless otherwise indicated.

| Folder | Run or open | What it produces or explains |
| --- | --- | --- |
| [Repository root](../) and [scripts](../scripts/) | [EDA notebook](../tempe_bus_stops_eda.ipynb), then [demographic join](../scripts/build_demographic_join.py) | Shared stop, segment and Census tables in outputs. See [data setup](../README.md) for raw inputs. |
| [scoring](scoring/) | [score_bus_stops.py](src/score_bus_stops.py), then [overall_scores.py](src/overall_scores.py) | Original objective scores and combined priorities |
| [weight_revision](weight_revision/) | [sensitivity_analysis.py](src/sensitivity_analysis.py) with `--revision` | Alternative weighting methods and stability checks. The models use [v2](weight_revision/v2/) and its [provisional weights](weight_revision/v2/weight_selection_report.md). |
| [priority_thirds](priority_thirds/) | [Priority notebook](priority_thirds/optimization_results.ipynb) | Reads the saved [thirds table](priority_thirds/bus_stop_priority_thirds.csv), displays charts and runs statistical tests in R |
| [optimization](optimization/) | [Evaluation notebook](optimization/optimization_evaluation.ipynb) | Runs the service studies below and compares the results |
| [src](src/) | Python entry points below | Model logic, data processing and map renderers |
| [config](config/) | Edit settings before rerunning | [Weights](config/weight_selection_config.json), [optimization constraints](config/optimization_config.json) and [service thresholds](config/wider_config.json) |
| [tests](tests/) | Unit test command below | Checks scoring, optimization, equity and service accounting |

## Which service study should I open?

| Results folder inside optimization | Entry point | Purpose |
| --- | --- | --- |
| [wider_impact](optimization/wider_impact/) | Evaluation notebook → **Wider impact** | Final combined stop and frequency study. [Compare the two plans](optimization/wider_impact/portfolios.csv). |
| [expanded_50](optimization/expanded_50/) | [expanded_equity.py](src/expanded_equity.py), then [map_expanded.py](src/map_expanded.py) | Screen 50 directional sites and compare [stop-only scenarios](optimization/expanded_50/scenarios.csv). |
| [model_comparison](optimization/model_comparison/) | Evaluation notebook → **Before and after • which intervention is viable?** | Compare earlier pilot and access scenarios. For the final five models use [wider_impact/models.csv](optimization/wider_impact/models.csv). |
| [mapped_equity](optimization/mapped_equity/) | [optimization.py](src/optimization.py) with `mapped` | Evaluate the first set of stop pairs using walking access and time limits. |
| [access_map](optimization/access_map/) | [access_map.py](src/access_map.py), then [render_access_map.py](src/render_access_map.py) | Build the pedestrian network and screen locations. [Source files and rebuild instructions](optimization/access_map/README.md). |
| [legacy_demo](optimization/legacy_demo/) | Saved archive | Original demonstration used for historical comparison. No rerun needed. |

## How to rerun

**To view results**, open the saved notebooks or CSVs directly. **To refresh the complete report**, open the evaluation notebook in Jupyter and run all cells in order. This refreshes tables and figures on disk. Use a working copy to preserve the published run.

Use a Python environment with Jupyter, NumPy, pandas, Matplotlib, SciPy, Shapely, Folium and licensed gurobipy. The priority notebook also calls Rscript. The saved geographic inputs and schedule extract are sufficient for the final study. See the [service data notes](optimization/wider_impact/README.md) before replacing them.

### Run only the final numerical model

From the repository root, run these commands. The second command prints both portfolios and refreshes the model tables.

```sh
cd outputs
python3 src/wider_impact.py
```

[Wider service](src/wider_service.py) prepares schedule and walking comparisons. [Wider impact](src/wider_impact.py) selects projects. The notebook calls [wider_map.py](src/wider_map.py) and also writes the waiting comparison and target chart. Use the notebook to refresh those outputs together.

### Run individual checks or earlier studies

Run these commands individually from `outputs/`. Each study writes to its own results folder. The revision command uses a fresh destination to preserve the v2 weights.

```sh
# Check the project
PYTHONPATH=src python3 -m unittest discover -s tests

# Review the original weight selection under revised assumptions
python3 src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/replay

# Compare baseline, boarding pilot and mapped access
python3 src/optimization.py baseline
python3 src/optimization.py demo
python3 src/optimization.py mapped

# Evaluate the 50 locations and draw their map
python3 src/expanded_equity.py
python3 src/map_expanded.py
```
