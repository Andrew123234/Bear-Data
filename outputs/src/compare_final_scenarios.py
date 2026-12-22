"""Create one honest comparison table for stop and service scenarios."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPANDED = ROOT / "optimization" / "expanded_50"
WIDER = ROOT / "optimization" / "wider_impact"
OUT = ROOT / "optimization" / "final_comparison"


def run() -> pd.DataFrame:
    """Combine reported metrics; keep unmodeled quantities blank."""
    expanded = pd.read_csv(EXPANDED / "scenarios.csv").set_index("scenario")
    rows = []
    for key, label in [
        ("unchanged", "Existing service"),
        ("30_min", "6 stops / 30-minute stop-only limit"),
        ("access_only", "12 stops / first-access saturation"),
        ("all_50", "50 screened stop locations"),
    ]:
        r = expanded.loc[key]
        rows.append(dict(scenario=label, model_family="stop-only access model", added_stops=r.added,
            added_trips=0, operating_minutes=r.minutes, first_access_residents=r["new"],
            shorter_walk_residents=r.closer, two_way_or_route_access_residents=r.roundtrip,
            scheduled_wait_improved_residents=pd.NA, potential_reach_residents=pd.NA,
            equity_weighted_access=r.weighted, population_access_share=r.population,
            zero_proxy_groups=r.zero_groups, road_congestion_change="not modeled",
            note="Added minutes are assumed scheduled stop-pass time, not observed traffic delay."))
    curve = pd.read_csv(EXPANDED / "sensitivity.csv")
    ten = curve[(curve.policy == "access_only") & (curve.projects == 10)].iloc[0]
    rows.append(dict(scenario="10 stops / practical access elbow", model_family="stop-only access model",
        added_stops=10, added_trips=0, operating_minutes=pd.NA, first_access_residents=ten.gain,
        shorter_walk_residents=pd.NA, two_way_or_route_access_residents=pd.NA,
        scheduled_wait_improved_residents=pd.NA, potential_reach_residents=pd.NA,
        equity_weighted_access=ten.weighted, population_access_share=ten.population,
        zero_proxy_groups=pd.NA, road_congestion_change="not modeled",
        note="Sensitivity output reports first access and equity only; detailed walk/wait metrics were not saved for this cap."))
    r = pd.read_csv(WIDER / "portfolios.csv").set_index("plan").loc["with reserve"]
    rows.append(dict(scenario="Reserve combined plan", model_family="stops plus added trips",
        added_stops=r.added_stops, added_trips=r.added_trips, operating_minutes=r.bus_minutes,
        first_access_residents=r.new_access, shorter_walk_residents=r.walk_improved,
        two_way_or_route_access_residents=pd.NA, scheduled_wait_improved_residents=r.wait_improved,
        potential_reach_residents=r.potential_reach, equity_weighted_access=pd.NA,
        population_access_share=r.coverage_pct / 100, zero_proxy_groups=pd.NA,
        road_congestion_change="not modeled",
        note="Potential reach is the deduplicated union of qualifying walk, wait and first-access benefits; it is not ridership."))
    frame = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "scenario_comparison.csv", index=False)
    (OUT / "README.md").write_text(
        "# Final scenario comparison\n\nBlank values mean that the corresponding study did not model that metric. Neither model estimates actual rider shifts, road-traffic delay, vehicle congestion, or carbon emissions.\n"
    )
    return frame


if __name__ == "__main__":
    print(run().to_string(index=False))
