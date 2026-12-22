"""Calculate four normalized objective scores for each bus stop."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


# All weights sum to one within an objective.  These are policy choices, not
# learned parameters; change them after stakeholder review.
WEIGHTS = {
    "equity_access": {
        # Importance / unmet-access need, not a stop-removal criterion.
        "zero_vehicle": 0.18, "low_income": 0.14, "population": 0.10,
        "alternative_distance": 0.10, "transit_commuters": 0.12,
        "low_alternative_density": 0.10, "weekday_trips": 0.10,
        "routes": 0.08, "saturday_trips": 0.08,
    },
    "congestion_reliability": {"tti": 0.35, "lottr": 0.30, "delay": 0.20, "exposure": 0.15},
    "ridership_impact": {"weekday_recent": 0.40, "weekend_recent": 0.10,
                           "boardings_per_trip": 0.25, "weekday_trips": 0.15,
                           "weekday_2018": 0.10},
    "placement_efficiency": {"intersection": 0.25, "low_redundancy": 0.25,
                               "low_boardings_per_trip": 0.20, "weekday_trips": 0.15,
                               "routes": 0.10, "traffic_volume": 0.05},
}
# Proposed weights for the stated equity/access goal.  Kept separate so the
# original manual baseline in WEIGHTS remains reproducible.
GOAL_FEATURE_WEIGHTS = {**WEIGHTS, "equity_access": {
    "zero_vehicle": 0.25, "low_income": 0.20, "population": 0.12,
    "alternative_distance": 0.10, "transit_commuters": 0.15,
    "low_alternative_density": 0.08, "weekday_trips": 0.04,
    "routes": 0.03, "saturday_trips": 0.03,
}}
INTERSECTION_SCORE = {"FS": 1.0, "NS": 0.70, "AT": 0.40, "unspecified": 0.50}


def _assert_weights(weights: dict[str, float], expected_keys: set[str] | None = None) -> None:
    """Validate a complete, finite, non-negative weight vector."""
    if expected_keys is not None and set(weights) != expected_keys:
        raise ValueError(f"Weight keys must be {sorted(expected_keys)}; found {sorted(weights)}")
    values = np.asarray(list(weights.values()), dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Weights must be finite and non-negative")
    if not np.isclose(values.sum(), 1):
        raise ValueError(f"Weights must sum to 1; found {values.sum()}")


def normalize(series: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Min-max normalize a numeric series to [0, 1], median-imputing nulls.

    A constant or fully missing variable carries no discriminatory information
    and receives 0.5 for every stop.
    """
    values = pd.to_numeric(series, errors="coerce")
    if values.notna().sum() == 0 or values.dropna().nunique() <= 1:
        scaled = pd.Series(0.5, index=series.index, dtype=float)
    else:
        filled = values.fillna(values.median())
        scaled = (filled - filled.min()) / (filled.max() - filled.min())
    return scaled if higher_is_better else 1 - scaled


def weighted_score(parts: dict[str, pd.Series], weights: dict[str, float]) -> pd.Series:
    _assert_weights(weights, set(parts))
    return sum(weights[key] * parts[key] for key in weights)


def prepare_stop_data(stops: pd.DataFrame, segments: pd.DataFrame) -> pd.DataFrame:
    """Attach segment-only redundancy and traffic fields to each stop."""
    segment_columns = ["xd_segment_id", "nearest_any_stop_m", "any_stops_within_400m", "road_count_median_24h"]
    seg = segments.reindex(columns=segment_columns).drop_duplicates("xd_segment_id").copy()
    # CSV readers may infer either ID column differently (integer vs string).
    seg["_segment_key"] = seg["xd_segment_id"].astype("string")
    left = stops.copy()
    left["_segment_key"] = left["seg_xd_segment_id"].astype("string")
    result = left.merge(seg.drop(columns="xd_segment_id"), how="left", on="_segment_key")
    # The nearby-stop count includes the stop itself on many matched segments.
    result["alternative_stops_within_400m"] = (
        pd.to_numeric(result["any_stops_within_400m"], errors="coerce").sub(1).clip(lower=0)
    )
    result["nearest_alternative_stop_m"] = result["nearest_any_stop_m"]
    return result


def prepare_scoring_features(stops: pd.DataFrame, segments: pd.DataFrame,
                             intervention_need: bool = False) -> tuple[pd.DataFrame, dict[str, dict[str, pd.Series]]]:
    """Prepare normalized score inputs once.

    ``intervention_need=False`` preserves the original reliability baseline;
    ``True`` makes worse congestion score as greater improvement need.
    """
    df = prepare_stop_data(stops, segments).copy()

    equity = {
        "zero_vehicle": normalize(df.acs_zero_vehicle_household_pct),
        "low_income": normalize(df.acs_median_household_income, False),
        "population": normalize(df.acs_population),
        "alternative_distance": normalize(df.nearest_alternative_stop_m),
        "transit_commuters": normalize(df.acs_transit_commuter_pct),
        "low_alternative_density": normalize(df.alternative_stops_within_400m, False),
        "weekday_trips": normalize(df.weekday_trips), "routes": normalize(df.n_routes),
        "saturday_trips": normalize(df.saturday_trips),
    }
    exposure = pd.to_numeric(df.weekday_peak_trips, errors="coerce") * np.maximum(
        0, pd.to_numeric(df.seg_peak_tti, errors="coerce") - 1)
    congestion = {"tti": normalize(df.seg_peak_tti, intervention_need),
                  "lottr": normalize(df.seg_peak_lottr, intervention_need),
                  "delay": normalize(df.seg_daily_delay, intervention_need),
                  "exposure": normalize(exposure, intervention_need)}
    ridership = {"weekday_recent": normalize(df.weekday_boardings_recent),
                 "weekend_recent": normalize(df.weekend_boardings_recent),
                 "boardings_per_trip": normalize(df.weekday_boardings_per_trip),
                 "weekday_trips": normalize(df.weekday_trips),
                 "weekday_2018": normalize(df.weekday_boardings_2018)}
    intersection = df.intersection_position.astype(str).str.strip().map(INTERSECTION_SCORE).fillna(0.50)
    placement = {"intersection": intersection,
                 "low_redundancy": normalize(df.alternative_stops_within_400m, False),
                 "low_boardings_per_trip": normalize(df.weekday_boardings_per_trip, False),
                 "weekday_trips": normalize(df.weekday_trips), "routes": normalize(df.n_routes),
                 "traffic_volume": normalize(df.road_count_median_24h)}

    return df[["stop_id", "stop_name"]], {
        "equity_access": equity, "congestion_reliability": congestion,
        "ridership_impact": ridership, "placement_efficiency": placement,
    }


def score_stops(stops: pd.DataFrame, segments: pd.DataFrame,
                weights: dict[str, dict[str, float]] | None = None,
                intervention_need: bool = False) -> pd.DataFrame:
    """Return four objective scores, optionally using validated feature weights."""
    active_weights = WEIGHTS if weights is None else weights
    if set(active_weights) != set(WEIGHTS):
        raise ValueError(f"Objective keys must be {sorted(WEIGHTS)}")
    result, features = prepare_scoring_features(stops, segments, intervention_need=intervention_need)
    for label, parts in features.items():
        _assert_weights(active_weights[label], set(WEIGHTS[label]))
        result[f"score_{label}"] = weighted_score(parts, active_weights[label])

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Score bus stops with four transparent objectives.")
    parser.add_argument("--stops", default="stop_master_demographics.csv")
    parser.add_argument("--segments", default="segment_master.csv")
    parser.add_argument("--output", default="scoring/bus_stop_scores.csv")
    args = parser.parse_args()
    scored = score_stops(pd.read_csv(args.stops), pd.read_csv(args.segments))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    scored.to_csv(args.output, index=False)
    print(f"Wrote {len(scored)} stop scores to {args.output}")


if __name__ == "__main__":
    main()
