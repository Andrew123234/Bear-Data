# Bus Stop Scoring Weight Rationale

## Purpose of the score

The score is a **priority-for-improvement or potential new-stop-location review** score. It is not a rule for closing bus stops.

- A higher score means the stop or surrounding area should receive earlier review for service, accessibility, reliability, placement, or related improvements.
- The top 20% of stops (182 of 907) are labeled `high_priority_review`.
- Low current ridership is a `low_ridership_review` signal for possible service improvement or relocation. It is **not** an automatic removal recommendation.

## Final overall weights

| Objective | Weight | Why it matters |
|---|---:|---|
| Equity and access need | 30% | Prioritizes communities likely to depend on transit and have fewer alternatives. |
| Congestion and reliability improvement need | 30% | Prioritizes areas with worse delay, travel-time unreliability, and peak exposure. |
| Ridership and service demand | 25% | Represents current passenger use and service demand. |
| Placement and operational efficiency | 15% | Helps identify stop-location and operational review opportunities without dominating the investment-priority score. |

The 30/30/25/15 split reflects the project's stated priorities: equitable access and congestion improvement have the greatest emphasis; ridership remains substantial; placement informs decisions but is given less influence because low boardings can indicate either a problem needing improvement or a potential relocation/consolidation issue.

## Final feature weights

### Equity and access need

| Feature | Weight | Rationale |
|---|---:|---|
| Zero-vehicle households | 25% | Strongest indicator that nearby households may depend on transit. |
| Lower household income | 20% | Represents households for whom reliable transit access may be particularly important. |
| Transit commuters | 15% | Captures existing transit dependence. |
| Population | 12% | Represents the number of people potentially affected. |
| Distance to alternative stop | 10% | Greater distance can indicate less practical access to alternatives. |
| Low alternative-stop density | 8% | Fewer nearby alternatives increases access need. |
| Weekday trips | 4% | Existing service availability is informative but should not determine whether a lightly served area is important. |
| Routes | 3% | Existing route supply has limited influence for the same reason. |
| Saturday trips | 3% | Weekend service supply has limited influence. |

### Congestion and reliability improvement need

| Feature | Weight |
|---|---:|
| Peak travel-time index (TTI) | 35% |
| Peak travel-time reliability (LOTTR) | 30% |
| Daily delay | 20% |
| Peak trip exposure | 15% |

For this intervention-priority model, higher congestion, unreliability, delay, and exposure receive higher scores. This differs from the original reliability baseline, which rewarded better current conditions.

### Ridership and service demand

| Feature | Weight |
|---|---:|
| Recent weekday boardings | 40% |
| Boardings per trip | 25% |
| Weekday trips | 15% |
| Recent weekend boardings | 10% |
| 2018 weekday boardings | 10% |

### Placement and operational efficiency

| Feature | Weight |
|---|---:|
| Intersection position | 25% |
| Low redundancy | 25% |
| Low boardings per trip | 20% |
| Weekday trips | 15% |
| Routes | 10% |
| Traffic volume | 5% |

Low boardings per trip is retained here only as a placement/operations review indicator. It must be interpreted alongside the equity and access score.

## How the weights were developed and checked

1. **Baseline reproduction**: the original score pipeline was rerun and reproduced the original 907-stop scores exactly. Original reference files were not overwritten.
2. **Normalization**: all feature values are min-max normalized to a common 0–1 scale using the existing pipeline. Missing numeric values use median imputation; constant variables receive 0.5.
3. **AHP policy weights**: reciprocal pairwise comparison matrices encode the approved priority ordering. Derived AHP vectors sum to one. The AHP consistency ratios are effectively 0.00 for all four feature objectives and the overall objective comparison, satisfying the conventional CR <= 0.10 check.
4. **Equal-weight and original-weight references**: both remain available for comparison.
5. **Monte Carlo sensitivity analysis**: 10,000 candidate feature-weight draws per objective were generated with a fixed random seed. A reproducible screened subset received local perturbation tests.
6. **Ranking-stability checks**: score change, rank change, Spearman rank correlation, top/bottom group overlap, and per-stop score/rank variability were calculated.
7. **Combined sensitivity analysis**: feature and overall objective weights were perturbed together to evaluate ranking variability.
8. **CRITIC and hybrid comparison**: CRITIC statistical weights, feature correlations, and AHP/CRITIC blends at alpha values 0, 0.25, 0.50, 0.75, and 1.00 were calculated in a separate revision directory. They are comparison scenarios, not replacements for policy priorities.

## Why AHP remains the active weight set

CRITIC weights reward statistical variability and low correlation among variables; they do not measure equity, community need, or project value. No independent validation dataset or approved hybrid alpha was supplied. Therefore, the active weights remain the transparent AHP policy configuration rather than automatically selecting a CRITIC or hybrid vector.

## Files supporting this decision

- `final_weights.json`: active AHP weights and rationale.
- `ahp_comparisons.json`: pairwise AHP comparisons and consistency ratios.
- `candidate_weight_metrics.csv`: Monte Carlo and perturbation stability metrics.
- `stop_sensitivity_metrics.csv`: per-stop score and rank uncertainty.
- `bus_stop_scores_final.csv`: four objective subscores.
- `bus_stop_overall_scores_final.csv`: overall scores, ranks, and review flags.
- [weight revision](../weight_revision/): CRITIC diagnostics, correlations, hybrid candidates, revised sensitivity outputs, and an archive of the earlier outputs.

## Important limitations

- The model is a policy-informed prioritization tool, not proof that a proposed intervention will cause a benefit.
- Segment-level alternative-stop distance and nearby-stop counts are proxies, not true stop-centered accessibility measures.
- Intersection scores, traffic matching, service schedules, and ridership periods have data-quality and timing limitations.
- Repeated variables such as weekday trips and routes can increase their effective influence across objectives.
- The model does not determine stop closure eligibility. Operational feasibility, ADA access, safety, rider input, budget, and site-specific field review are required before action.
