"""Screen—not authorize—existing stops for consolidation field review."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "optimization" / "consolidation_screen"


def run() -> pd.DataFrame:
    screen = pd.read_csv(ROOT / "optimization" / "equity_screen.csv", dtype={"stop_id": str, "alternative": str})
    stops = pd.read_csv(ROOT / "stop_master_demographics.csv", dtype={"stop_id": str})
    scores = pd.read_csv(ROOT / "weight_revision" / "v2" / "bus_stop_overall_scores_final.csv", dtype={"stop_id": str})
    fields = ["stop_id", "weekday_boardings_recent", "weekday_peak_trips", "seg_daily_delay", "seg_peak_tti", "acs_zero_vehicle_household_pct", "acs_median_household_income"]
    frame = screen.merge(stops[fields], on="stop_id", how="left", validate="1:1").merge(
        scores[["stop_id", "score_congestion_reliability", "high_priority_review", "low_ridership_review"]],
        on="stop_id", how="left", validate="1:1")
    congestion_cutoff = frame.score_congestion_reliability.quantile(0.75)
    frame["compatible_alternative"] = frame.screened.fillna(False)
    frame["observed_low_boarding"] = frame.weekday_boardings_recent.lt(1)
    frame["high_congestion"] = frame.score_congestion_reliability.ge(congestion_cutoff)
    # This is intentionally a field-review condition. It does not establish ADA,
    # curb, crossing, transfer, safety, or current-demand feasibility.
    frame["field_review_candidate"] = (
        frame.compatible_alternative
        & frame.observed_low_boarding
        & frame.high_congestion
        & ~frame.protected
    )
    frame["recommendation"] = "retain; no automatic removal"
    frame.loc[frame.field_review_candidate, "recommendation"] = (
        "field-review possible consolidation/relocation; retain unless all field checks pass"
    )
    frame["congestion_cutoff"] = congestion_cutoff
    columns = ["stop_id", "stop_name", "alternative", "straight_m", "weekday_boardings_recent", "weekday_peak_trips", "seg_daily_delay", "seg_peak_tti", "score_congestion_reliability", "score_equity_access", "acs_zero_vehicle_household_pct", "acs_median_household_income", "protected", "high_priority_review", "low_ridership_review", "compatible_alternative", "observed_low_boarding", "high_congestion", "field_review_candidate", "recommendation", "reason", "congestion_cutoff"]
    result = frame[columns].sort_values(["field_review_candidate", "score_congestion_reliability"], ascending=[False, False])
    OUT.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUT / "consolidation_field_review.csv", index=False)
    (OUT / "README.md").write_text(
        "# Consolidation field-review screen\n\n"
        "A stop is listed for field review only when it has a compatible screened alternative within 400 m, observed recent weekday boardings below one, a congestion/reliability score in the top quartile, and is not protected. This does not authorize closure or prove travel-time savings. Verify current demand, ADA, crossings, curb space, safety, transfers, route operations and equity impacts before any change.\n"
    )
    return result


if __name__ == "__main__":
    table = run()
    print(table.loc[table.field_review_candidate].to_string(index=False))
