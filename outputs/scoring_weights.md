# Initial scoring weights and proposed equity/access revision

`WEIGHTS` in the code retains these original manual reference weights so the
baseline remains reproducible. The `GOAL_FEATURE_WEIGHTS` configuration uses
the revised equity/access values below, based on the stated goal. These are
starting judgments, not learned or validated estimates. The
project PDF specifies the congestion and placement weights below; the other
weights are initial choices based on its goals of equity, passenger impact,
congestion and accessible transit. Each group sums to 1.

| Equity and accessibility component | Weight |
| --- | ---: |
| Zero-vehicle households | 0.18 |
| Lower household income | 0.14 |
| Population | 0.10 |
| Distance to alternative | 0.10 |
| Transit commuters | 0.12 |
| Fewer alternative stops | 0.10 |
| Weekday trips | 0.10 |
| Routes | 0.08 |
| Saturday trips | 0.08 |

| Congestion and reliability component | Weight |
| --- | ---: |
| Peak TTI | 0.35 |
| Peak LOTTR | 0.30 |
| Daily delay | 0.20 |
| Peak trip exposure | 0.15 |

| Ridership component | Weight |
| --- | ---: |
| Recent weekday boardings | 0.40 |
| Recent weekend boardings | 0.10 |
| Boardings per trip | 0.25 |
| Weekday trips | 0.15 |
| 2018 weekday boardings | 0.10 |

| Placement component | Weight |
| --- | ---: |
| Intersection position | 0.25 |
| Low redundancy | 0.25 |
| Low boardings per trip | 0.20 |
| Weekday trips | 0.15 |
| Routes | 0.10 |
| Traffic volume | 0.05 |

The proposed revised equity/access weights are: zero-vehicle 0.25, low income
0.20, population 0.12, alternative distance 0.10, transit commuters 0.15,
low alternative density 0.08, weekday trips 0.04, routes 0.03, and Saturday
trips 0.03. The equity/access score is an **importance and unmet-access-need** score, not a
stop-removal rule. Zero-vehicle households, lower-income households, and
transit commuters receive the most weight because these conditions best
represent dependence on public transit. Population and distance/redundancy
measure the size of the affected community and its available alternatives.
Existing service supply (trips, routes, and Saturday trips) has limited weight:
a lightly served stop should not be treated as unimportant merely because it
has less service. Recent boardings and utilization carry most ridership weight; 2018 data has a
smaller weight because it is historical. Congestion and placement follow the
PDF's proposed values. The PDF does not specify equity or ridership weights.

Interpretation limitations: the current segment nearest-stop distance is not a
true stop-to-alternative distance; segment stop counts are not stop-centered
redundancy counts. Intersection position scores are unvalidated assumptions.
Congestion measures current quality rather than improvement need, while low
boardings per trip may indicate consolidation potential rather than importance.
These scores are exploratory; do not use them alone to decide closures or
spending. Traffic counts are matched by road name. Run sensitivity analysis
before setting a decision threshold or allocating a budget.
