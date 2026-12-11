# Initial scoring weights

These weights are starting judgments, not learned or validated estimates. The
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

Recent boardings and utilization carry most ridership weight; 2018 data has a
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
