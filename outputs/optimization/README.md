# Final results for Tempe bus service

**Open [optimization_evaluation.ipynb](optimization_evaluation.ipynb) and search for “Wider impact”.** In that last study, read **The service package with operating reserve** for the proposed stops and trips, then **Recommendation** for the decision. The earlier sections evaluate different proposals.

For the numbers alone, open [portfolios.csv](wider_impact/portfolios.csv) and read the **with reserve** row. All results below are saved and can be viewed without running Python.

| Scenario | Added stops | Added trips | Extra bus-minutes per weekday | Potential residents reached |
| --- | ---: | ---: | ---: | ---: |
| **With reserve** | **9** | **9** | **399.4** | **14,201 (7.86%)** |
| Full allowance | 23 | 9 | 479.6 | 16,240 (8.99%) |

The reserve plan leaves 80.6 minutes of the illustrative 480-minute allowance available for delays. In 1,000 modeled stress tests, the full plan exceeded that allowance in 52% of trials and the reserve plan in none. These estimates depend on the assumed timing variation. Actual fleet, staffing and funding requirements still need review.

## How to read the population estimates

The model assigns the population of each 2020 Census block to one representative point. It estimates who could benefit among 180,587 residents. Actual ridership and travel times were not observed.

| Benefit in the reserve plan | Unique residents | How to check it in [blocks.csv](wider_impact/blocks.csv) |
| --- | ---: | --- |
| Newly within a 400 m walk of service | 484 | Sum population where first_access is true |
| At least 100 m less walking to a route and direction, excluding new access | 2,456 | Sum population where walk_gain is true and first_access is false |
| At least two minutes less expected scheduled waiting | 11,261 | Sum population where wait_gain is true |
| **Any qualifying benefit** | **14,201** | **Sum population where qualifies is true** |

The walking column in the portfolio summary reports 2,859 residents. Of those, 403 also gained first access. The table above counts them once. Added departures explain the waiting gains. The model does not establish that adding stops makes buses faster.

## Find the supporting evidence

| Question | Saved results |
| --- | --- |
| Where would service change? | [Preview the map](wider_impact/reach.png) or [download the ZIP](wider_impact.zip), extract it and open map.html in a browser. |
| Which stops and trips were selected? | [Stop coordinates](wider_impact/stops.csv), [trip list](wider_impact/trips.csv), [stop-by-stop timetable](wider_impact/pilot_runs.csv) |
| How did scheduled waits change? | [Before and after by route](wider_impact/wait_comparison.csv) |
| Which areas benefit? | [Block groups](wider_impact/areas.csv) and [individual Census blocks](wider_impact/blocks.csv) |
| How do the five models compare? | [Models by time allowance](wider_impact/models.csv). Filter cap to 480 for the full allowance comparison. |
| How sensitive are the estimates? | [Benefit thresholds](wider_impact/thresholds.csv), [reach targets](wider_impact/targets.png) and [model assumptions](wider_impact/README.md) |

[Folder guide and rerun instructions](../README.md)
