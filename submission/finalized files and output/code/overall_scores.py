"""Calculate an overall score from each stop's four objective scores."""
from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np
import pandas as pd

OBJECTIVE_WEIGHTS = {
    "equity_access": 0.30, "congestion_reliability": 0.25,
    "ridership_impact": 0.25, "placement_efficiency": 0.20,
}


def _assert_weights(weights: dict[str, float]) -> None:
    if set(weights) != set(OBJECTIVE_WEIGHTS):
        raise ValueError(f"Objective keys must be {sorted(OBJECTIVE_WEIGHTS)}")
    values = np.asarray(list(weights.values()), dtype=float)
    if not np.isfinite(values).all() or (values < 0).any() or not np.isclose(values.sum(), 1):
        raise ValueError("Weights must be finite, non-negative, and sum to one")


def calculate_overall_scores(scores: pd.DataFrame,
                             weights: dict[str, float] | None = None) -> pd.DataFrame:
    """Return a copy with the weighted overall score (never mutate ``scores``)."""
    active = OBJECTIVE_WEIGHTS if weights is None else weights
    _assert_weights(active)
    result = scores.copy()
    columns = {key: f"score_{key}" for key in OBJECTIVE_WEIGHTS}
    missing = set(columns.values()) - set(result.columns)
    if missing:
        raise ValueError(f"Missing score columns: {sorted(missing)}")
    result["overall_score"] = sum(active[key] * pd.to_numeric(result[col], errors="coerce")
                                  for key, col in columns.items())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate weighted bus-stop overall scores.")
    parser.add_argument("--input", default="scoring/bus_stop_scores.csv")
    parser.add_argument("--output", default="scoring/bus_stop_overall_scores.csv")
    args = parser.parse_args()
    output = calculate_overall_scores(pd.read_csv(args.input, dtype={"stop_id": str}))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(args.output, index=False)
