# Weight selection report

## Status

**Final policy-weight configuration.** The documented AHP comparisons are consistent (CR <= 0.10) and policy bounds are applied. This is a policy-informed selection, not empirically validated ground truth; sensitivity metrics establish stability, not correctness.

## Experiment record

- Random seed: 20261217
- Candidate draws per level: 10000; staged candidates evaluated: 100
- Perturbations per magnitude: 10; magnitudes: [0.02, 0.05]
- AHP pending: False

## Outputs

Candidate metrics include feasibility and stability for evaluated candidates. Equal and manual reference models are exported separately. Combined sensitivity measures simultaneous feature- and objective-level perturbations. Scores retain the original normalization, directions, median imputation, join, and intersection mapping.

## Limitations requiring review

Congestion is oriented to intervention need, but placement still rewards low boardings per trip; alternative-stop fields and intersection categories are proxies/assumptions. Low ridership is a review signal, not a removal rule. Independent outcome validation remains unavailable, so these final policy weights are not proof of causal benefit.
