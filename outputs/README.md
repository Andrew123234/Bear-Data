# Tempe bus stop analysis

Start with the [optimization evaluation](optimization/optimization_evaluation.ipynb) for proposed changes to service. Open the [priority analysis](priority_thirds/optimization_results.ipynb) for the original ranking of 907 stops and the statistical comparisons.

## Analysis sequence

| Folder | Contents |
| --- | --- |
| [scoring](scoring/) | Original objective scores, weights and rationale |
| [weight_revision/v2](weight_revision/v2/) | Revised weights, sensitivity tests and [selection report](weight_revision/v2/weight_selection_report.md). Earlier versions remain in the parent folder. |
| [priority_thirds](priority_thirds/) | Top, middle and bottom thirds, summary statistics, charts, ANOVA and MANOVA |
| [optimization](optimization/) | Evaluation notebook, baseline, pilot scenarios and stress tests |

## Service studies

| Folder | Question |
| --- | --- |
| [access_map](optimization/access_map/) | Where are the walking access gaps and potential stop locations? |
| [mapped_equity](optimization/mapped_equity/) | Which areas gain access under the initial stop plan? |
| [model_comparison](optimization/model_comparison/) | How do the early scenarios compare with existing service? |
| [expanded_50](optimization/expanded_50/) | How much coverage could 50 screened stops add? |
| [wider_impact](optimization/wider_impact/) | How do new stops and additional trips affect walking and scheduled waiting? See [block estimates](optimization/wider_impact/blocks.csv) and [wait comparisons](optimization/wider_impact/wait_comparison.csv). |
| [legacy_demo](optimization/legacy_demo/) | Original placement demonstration retained for comparison |

The wider-impact study estimates potential beneficiaries using Census block populations. The additional departures account for the scheduled waiting improvements. Download the ZIP packages in [optimization](optimization/) and open the HTML maps locally.

## Running the analysis

The shared data tables stay here because the [data preparation pipeline](../README.md) writes them here. Python modules live in [src](src/), model settings in [config](config/) and checks in [tests](tests/). Run these commands from the repository root in the project Python environment.

```sh
cd outputs
PYTHONPATH=src python3 -m unittest discover -s tests
python3 src/optimization.py --help
```

Both notebooks can run from their own directories. The statistical analysis uses Rscript. Optimization requires a licensed Gurobi installation. See the [mapping instructions](optimization/access_map/README.md) and [service model instructions](optimization/wider_impact/README.md) for data sources and dependencies.
