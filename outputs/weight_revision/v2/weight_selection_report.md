# Tempe priority weights • revision 2

## Decision for downstream analysis

Retain the prior policy reference provisionally (α = 1). No independent outcomes, survey validation or documented team approval of the hybrid fraction were available. Team review is needed before adopting a blend. High priority means investigate or protect, never permission to remove a stop. Use [the vectors](final_weights.json) and [combined uncertainty](stop_sensitivity_metrics.csv) together.

The original manual scores reproduce for 907 records with maximum absolute error 1.11e-16. Against the previous final model, 0 ranks changed and the maximum score difference was 5.55e-17. The original manual model has Spearman correlation -0.051 with the selected ranking. This includes a change in direction. The original rewards good congestion conditions. The revision preserves the previous intervention-priority definition in which higher delay raises priority. Neither measures the access benefit of opening or closing a site.

## Policy rationale and alternatives

| Component | Overall weight | Reason for the provisional reference |
|---|---:|---|
| Equity | 30% | Keep zero-vehicle share and low income prominent. CRITIC can emphasize population variability even where population is duplicated across stops. |
| Congestion | 30% | Keep TTI and reliability central. Higher statistical emphasis on segment delay does not establish recoverable bus time. |
| Ridership | 25% | Favor recent weekday demand over service supply, while flagging sparse observations. |
| Placement | 15% | Give less influence to ambiguous redundancy and usage proxies. The CRITIC traffic weight is sensitive to road-name matching. |

The existing reciprocal matrices encode policy ratios. They do not establish who elicited the judgments. We use the existing normalized row geometric mean and estimate lambda by averaging (Aw)/w. [Matrix records](ahp_comparisons.json) give each random index and consistency ratio. All five pass the 0.10 guideline. Only nonnegative unit-sum feature weights were specified. Overall policy bands are 25–35% each for equity and congestion, 20–30% for ridership and 10–20% for placement. Equal overall weights exceed the placement cap. Keep them as a stress reference only. The original weights meet these bounds but reduce the emphasis on congestion.

| Policy fraction | Rank correlation with prior final | Mean absolute rank change | Top fifth retained |
|---:|---:|---:|---:|
| 0 | 0.9574 | 58.71 | 86.3% |
| 0.25 | 0.9756 | 44.38 | 89.6% |
| 0.5 | 0.9889 | 29.89 | 92.9% |
| 0.75 | 0.9971 | 15.15 | 96.2% |
| 1 | 1.0000 | 0.00 | 100.0% |

A 75% policy blend offers a smaller departure than 50%. CRITIC alone uses variation and correlation, with no measure of social value. Review the 75% and 100% options with planners and riders before changing priorities. No hybrid was adopted on stability alone.

## Simulation and diagnostics

Seed 20261217, Dirichlet concentration 80, 10,000 accepted draws per reference. Sampling fixes structural zeros. Local tests hold other levels fixed. Overall tests use the selected four subscores. The combined experiment accepted 10,000 of 30,767 overall proposals inside the policy bounds and independently varied all four feature vectors. Separate clipped Gaussian stress tests at [0.02, 0.05] use 10 draws each, without policy filtering. The comparison rows marked vs_original use aligned inputs, while vs_original_full uses the historical scoring direction.

Combined Spearman was 0.99191, versus 0.99191 at half the draws. Mean absolute rank change was 23.23 positions. Top and bottom fifth overlap averaged 93.31% and 93.23%. Use average ranks for variability, minimum ranks for published ordering and include all cutoff ties for review frequencies. Overlap is the fraction of reference members retained. These are sensitivity frequencies, not probabilities of a correct decision.

- 9545 Fifth St/Ash — SD 106.8 positions, top-fifth frequency 0.00%
- 9742 Sixth St/Mill — SD 106.8 positions, top-fifth frequency 0.00%
- 9345 Centennial Cir & River Pkwy — SD 100.5 positions, top-fifth frequency 0.01%
- 8911 Rio Salado Pkwy & 2050 West — SD 99.8 positions, top-fifth frequency 0.14%
- 30371 Tempe TC — SD 97.7 positions, top-fifth frequency 0.00%

9545 and 9742 are rail records with missing recent boarding counts and identical sensitivity. Keep them outside the bus pilot. At 9345 check current passenger counts and service before using its volatile rank to target work. Review the [stop table](stop_sensitivity_metrics.csv) alongside operational evidence.

## Data quality

[Input audit](input_audit.csv) records global median fills, missing counts, constants and observations outside 1.5 IQR fences. There are 269 missing recent weekday counts, 124 missing incomes and 136 missing traffic matches. No constant input was observed. Counts through 2024 Q1 predate scheduled trips for 2026–27. Traffic from 2016–22 uses street names only. Alternative counts and distance refer to segments. ACS population is shared across stops. Clipping each normalized input at its first and 99th percentiles separately from weight sampling changed ranks by 4.23 places on average. Baseline scaling stayed fixed for all weight draws.

[Effective weights](effective_weights.csv) count weekday trips across three objectives (7.2% combined) and routes twice (2.4%). The two alternative density terms repeat one signal. Boardings per trip appears with opposite signs in ridership and placement. Negative correlations raise CRITIC information without establishing independent evidence. Inspect the [Pearson and Spearman matrix](feature_correlations.csv), [CRITIC diagnostics](critic_weights.csv), [candidate vectors](candidate_weights.csv) and [full comparisons](candidate_weight_metrics.csv).

Reproduce from outputs with `python3 src/sensitivity_analysis.py --revision --config weight_revision/v2/run_config.json --output-dir weight_revision/replay` using a fresh destination. Previous results remain in the parent directory.
