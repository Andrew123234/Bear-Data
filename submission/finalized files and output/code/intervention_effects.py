"""Reconstruct final priorities and screen hypothetical, in-place pilots."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from score_bus_stops import (
    prepare_stop_data,
    prepare_scoring_features,
    weighted_score,
    INTERSECTION_SCORE,
)
from overall_scores import calculate_overall_scores

ROOT = Path(__file__).resolve().parents[1]


def config():
    return json.loads((ROOT / "config" / "optimization_config.json").read_text())


REVISION = ROOT / "weight_revision" / "v2"


def load(name, source=ROOT):
    return pd.read_csv(
        source / (name + ".csv"),
        dtype={
            k: str
            for k in [
                "stop_id",
                "seg_xd_segment_id",
                "xd_segment_id",
                "GEOID",
                "routes",
            ]
        },
    )


def baseline():
    raw, seg = load("stop_master_demographics"), load("segment_master")
    weights = json.loads((REVISION / "final_weights.json").read_text())
    if weights["status"] not in {"final", "provisional_pending_team_review"}:
        raise ValueError("Final weights required")
    for table, key in [(raw, "stop_id"), (seg, "xd_segment_id")]:
        if table[key].isna().any() or not table[key].is_unique:
            raise ValueError(key)
    d = prepare_stop_data(raw, seg)
    d["matched"] = d.seg_xd_segment_id.isin(seg.xd_segment_id)
    for file in ["bus_stop_overall_scores_final", "stop_sensitivity_metrics"]:
        other = load(file, REVISION).drop(columns="stop_name")
        if set(d.stop_id) != set(other.stop_id):
            raise ValueError(file)
        d = d.merge(other, on="stop_id", validate="1:1")
    ids, parts = prepare_scoring_features(raw, seg, intervention_need=True)
    assert ids.stop_id.equals(d.stop_id)
    scores = ids.copy()
    contributions, normalized = {}, {}
    for obj, features in parts.items():
        w = weights["feature_weights"][obj]
        scores["score_" + obj] = weighted_score(features, w)
        for name, values in features.items():
            key = obj[0].upper() + ":" + name
            normalized[key] = values
            contributions[key] = values * w[name] * weights["objective_weights"][obj]
        np.testing.assert_allclose(
            sum(w[k] * v for k, v in features.items()),
            d["score_" + obj],
            atol=1e-10,
            rtol=0,
        )
    scores = calculate_overall_scores(scores, weights["objective_weights"])
    np.testing.assert_allclose(
        scores.overall_score, d.overall_score, atol=1e-10, rtol=0
    )
    assert (d.overall_score.rank(method="min", ascending=False) == d.overall_rank).all()
    order = d.sort_values("overall_rank", kind="stable").index
    d.loc[order, "third"] = np.array(["Top", "Middle", "Bottom"])[
        3 * np.arange(len(d)) // len(d)
    ]
    d["in_scope"] = d.in_tempe_boundary & ~d.flag_zone & ~d.has_rail
    d["protected"] = d.low_ridership_review | (
        d.score_equity_access >= d.score_equity_access.quantile(2 / 3)
    )
    return d, pd.DataFrame(normalized), pd.DataFrame(contributions)


def raw_features(d):
    """Original units before normalization. Intersection uses the scoring lookup."""
    return pd.DataFrame(
        dict(
            zero_vehicle=d.acs_zero_vehicle_household_pct,
            low_income=d.acs_median_household_income,
            population=d.acs_population,
            alternative_distance=d.nearest_alternative_stop_m,
            transit_commuters=d.acs_transit_commuter_pct,
            low_alternative_density=d.alternative_stops_within_400m,
            weekday_trips=d.weekday_trips,
            routes=d.n_routes,
            saturday_trips=d.saturday_trips,
            tti=d.seg_peak_tti,
            lottr=d.seg_peak_lottr,
            delay=d.seg_daily_delay,
            exposure=d.weekday_peak_trips * (d.seg_peak_tti - 1).clip(lower=0),
            weekday_recent=d.weekday_boardings_recent,
            weekend_recent=d.weekend_boardings_recent,
            boardings_per_trip=d.weekday_boardings_per_trip,
            weekday_2018=d.weekday_boardings_2018,
            intersection=d.intersection_position.str.strip().map(INTERSECTION_SCORE),
            low_redundancy=d.alternative_stops_within_400m,
            low_boardings_per_trip=d.weekday_boardings_per_trip,
            traffic_volume=d.road_count_median_24h,
        )
    )


def actions(d, cfg):
    """Only action 4 is simulated. No site, route, demand or demographic changes."""
    retain = d[
        [
            "stop_id",
            "stop_name",
            "routes",
            "travel_dir",
            "seg_road_name",
            "seg_xd_segment_id",
            "rank_std",
            "protected",
            "stop_lat",
            "stop_lon",
            "weekday_peak_trips",
        ]
    ].copy()
    retain["action"] = 0
    retain["eligible"] = True
    retain["site_id"] = d.stop_id
    retain["merge_into"] = ""
    retain["baseline_open"] = retain["after_open"] = 1
    retain["baseline_boardings"] = retain["after_boardings"] = (
        d.weekday_boardings_recent
    )
    retain["additional_walk_m"] = retain["displaced"] = retain["exposed"] = 0.0
    retain["cost"] = np.nan
    retain["source"] = "unchanged"
    retain["scenario"] = "baseline"
    for k in "ECRP":
        retain[k] = 0.0
    pilot = retain.copy()
    pilot["eligible"] = (
        d.in_scope
        & d.matched
        & d.weekday_boardings_recent.gt(0)
        & d.weekday_peak_trips.gt(0)
        & d.seg_road_name.notna()
        & d.travel_dir.notna()
        & d.routes.notna()
    )
    pilot["action"] = 4
    pilot["source"] = "hypothetical seconds per scheduled peak trip"
    pilot["exposed"] = d.weekday_boardings_recent
    scenarios = [retain]
    for label, seconds in zip(
        ["low", "nominal", "high"], cfg["seconds_per_peak_trip"], strict=True
    ):
        scenarios.append(
            pilot.assign(scenario=label, C=pilot.weekday_peak_trips * seconds)
        )
    return pd.concat(scenarios, ignore_index=True)
