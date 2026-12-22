"""Combine final stop, corridor and consolidation actions into one plan table."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "optimization" / "congestion_aware"
OUT = ROOT / "optimization" / "final_plan"


def before_after_summary() -> pd.DataFrame:
    """Make one presentation-ready comparison for the recommended reserve plan.

    The stop-only and combined-service models do not estimate identical metrics.
    This table deliberately compares only existing service with the one recommended
    combined plan, and labels the scope of every value.
    """
    wider = ROOT / "optimization" / "wider_impact"
    blocks = pd.read_csv(wider / "blocks.csv")
    portfolio = pd.read_csv(wider / "portfolios.csv").set_index("plan").loc["with reserve"]
    waits = pd.read_csv(wider / "wait_comparison.csv")
    city_population = blocks.population.sum()
    access_before = blocks.loc[blocks.served, "population"].sum()
    access_after = blocks.loc[blocks.served_after, "population"].sum()
    wait_population = waits["Potential residents"].sum()
    wait_before = (waits["Potential residents"] * waits["Before (min)"]).sum() / wait_population
    wait_after = (waits["Potential residents"] * waits["After (min)"]).sum() / wait_population
    rows = [
        {
            "metric": "Residents with a stop within 400 m",
            "unit": "residents",
            "before": access_before,
            "after": access_after,
            "change": access_after - access_before,
            "scope": "All modeled Tempe Census-block representative points",
            "interpretation": "Total modeled bus access, not actual ridership.",
        },
        {
            "metric": "Share of residents with a stop within 400 m",
            "unit": "percent",
            "before": 100 * access_before / city_population,
            "after": 100 * access_after / city_population,
            "change": 100 * (access_after - access_before) / city_population,
            "scope": "All modeled Tempe Census-block representative points",
            "interpretation": "Percentage-point change in modeled access.",
        },
        {
            "metric": "Average scheduled wait",
            "unit": "minutes",
            "before": wait_before,
            "after": wait_after,
            "change": wait_after - wait_before,
            "scope": f"{wait_population:,.0f} residents near the two modeled frequency improvements",
            "interpretation": "Scheduled-wait estimate; not observed rider waiting time.",
        },
        {
            "metric": "Additional weekday bus operating time",
            "unit": "bus-minutes per weekday",
            "before": 0.0,
            "after": portfolio.bus_minutes,
            "change": portfolio.bus_minutes,
            "scope": "Recommended reserve plan: 9 added stops and 9 added trips",
            "interpretation": "Incremental service time; citywide passenger time onboard is not modeled.",
        },
        {
            "metric": "Residents with any modeled benefit",
            "unit": "residents",
            "before": 0.0,
            "after": portfolio.potential_reach,
            "change": portfolio.potential_reach,
            "scope": "Deduplicated union of qualifying first-access, walk, and wait benefits",
            "interpretation": "Potential reach, not predicted riders or car trips removed.",
        },
    ]
    return pd.DataFrame(rows)


def specific_stop_changes() -> pd.DataFrame:
    """List individual stops for both final alternatives and any review item."""
    wider = ROOT / "optimization" / "wider_impact"
    reserve = pd.read_csv(wider / "stops.csv", dtype={"site": str, "return_stop": str})
    site_actions = reserve.set_index("site").action
    reserve = reserve.assign(
        plan_option="Combined reserve plan — 9 stops plus 9 added trips",
        action="ADD — field verification required",
        existing_stop_id=pd.NA,
        alternative_stop_id=pd.NA,
        removal_status="No existing stop removed",
    )
    shortlist = pd.read_csv(ROOT / "optimization" / "expanded_50" / "shortlist.csv", dtype={"site": str, "return_stop": str})
    maximum_access = shortlist[shortlist.access_only.eq("add")].copy()
    maximum_access = maximum_access.assign(
        plan_option="Maximum-access plan — 12 stops only",
        action="ADD — field verification required",
        existing_stop_id=pd.NA,
        alternative_stop_id=pd.NA,
        removal_status="No existing stop removed",
    )
    review = pd.read_csv(SOURCE / "consolidation_field_review.csv", dtype={"stop_id": str, "alternative": str})
    review = review[review.field_review_candidate].copy()
    review = review.assign(
        plan_option="Applies to either plan — consolidation field review",
        action="FIELD REVIEW — do not remove yet",
        site=pd.NA,
        group=pd.NA,
        route=pd.NA,
        nearby_streets=lambda x: x.stop_name,
        direction_id=pd.NA,
        lat=pd.NA,
        lon=pd.NA,
        new_residents_group=pd.NA,
        closer_group=pd.NA,
        existing_stop_id=lambda x: x.stop_id,
        alternative_stop_id=lambda x: x.alternative,
        explanation=lambda x: x.apply(
            lambda r: (
                f"Potential dwell savings unquantified. Retain pending review of {r.weekday_boardings_recent:.2f} "
                f"recent weekday boardings and a compatible alternative {r.straight_m:.0f} m away."
            ),
            axis=1,
        ),
        removal_status="Retain unless ADA, access, safety, demand, transfer and operations checks all pass",
    )
    columns = [
        "plan_option", "action", "site", "group", "route", "nearby_streets", "direction_id", "lat", "lon",
        "new_residents_group", "closer_group", "existing_stop_id", "alternative_stop_id",
        "explanation", "removal_status",
    ]
    # The screening model counts a 25 m improvement for either direction.
    # Both sides share a catchment and first access can overlap walk gains.
    additions = pd.concat([maximum_access, reserve], ignore_index=True)
    additions["explanation"] = [
        f"Route {row.route}, direction {row.direction_id}. Group {row.group} screening estimates "
        f"{row.new_residents_group} residents gaining first access and {row.closer_group} "
        "with a shorter walk. Counts overlap and repeat across paired stops."
        for row in additions.itertuples()
    ]
    # Reserve blocks are credited once to their chosen action. The site ID
    # represents the group, so a paired return stop shares the benefit.
    blocks = pd.read_csv(wider / "blocks.csv")
    for flag in ["first_access", "walk_gain"]:
        totals = blocks.loc[blocks[flag]].groupby("action").population.sum()
        name = "reserve_" + flag + "_group"
        additions[name] = additions.site.map(
            site_actions.map(totals).fillna(0)
        ).where(additions.plan_option.str.startswith("Combined")).astype("Int64")
        columns.append(name)
    return pd.concat([additions, review], ignore_index=True, sort=False)[columns]


def write_stop_prediction_files() -> None:
    """Write unambiguous action files; these are planning outputs, not Kaggle CSVs."""
    changes = specific_stop_changes()
    common = [
        "site", "group", "route", "nearby_streets", "direction_id", "lat", "lon",
        "new_residents_group", "closer_group", "explanation",
    ]
    for label, filename in [
        ("Maximum-access plan — 12 stops only", "maximum_access_stop_predictions.csv"),
        ("Combined reserve plan — 9 stops plus 9 added trips", "combined_service_stop_predictions.csv"),
    ]:
        tab = changes[changes.plan_option.eq(label)].copy()
        if label.startswith("Combined"):
            common.extend(["reserve_first_access_group", "reserve_walk_gain_group"])
        tab.insert(0, "predicted_action", "proposed_add")
        tab[common + ["predicted_action"]].loc[:, ["predicted_action"] + common].to_csv(
            OUT / filename, index=False
        )
    review = changes[changes.action.eq("FIELD REVIEW — do not remove yet")].copy()
    review = review.rename(columns={"existing_stop_id": "stop_id", "alternative_stop_id": "compatible_alternative_stop_id"})
    review.insert(0, "predicted_action", "retain_pending_field_review")
    review[[
        "predicted_action", "stop_id", "nearby_streets", "compatible_alternative_stop_id",
        "explanation", "removal_status",
    ]].to_csv(OUT / "stop_removal_prediction.csv", index=False)


def run() -> pd.DataFrame:
    additions = pd.read_csv(SOURCE / "stop_addition_interventions.csv")
    additions = additions.assign(
        entity_type="stop addition group",
        entity_id=lambda x: "addition-" + x.group.astype(str),
        priority=lambda x: x.intervention.map({
            "retain as access-gap candidate; verify reliability treatment if high delay": "high — first access",
            "defer stop addition; prioritize corridor reliability before convenience stop": "defer — reliability first",
            "convenience-only candidate; field review after access-gap sites": "lower — convenience",
        }),
        benefit_type=lambda x: x.new_access_residents.gt(0).map({True: "first-time two-way access", False: "shorter walk / route convenience"}),
        beneficiaries=lambda x: x.new_access_residents.where(x.new_access_residents.gt(0), x.closer_walk_residents),
        current_boardings=pd.NA,
        compatible_alternative=pd.NA,
    )
    additions = additions.rename(columns={"nearby_streets": "location", "route": "routes", "intervention": "recommended_action", "nearest_road": "related_road", "nearest_daily_delay": "daily_delay", "nearest_peak_tti": "peak_tti", "weekday_peak_bus_trips_near_segment": "peak_bus_trips"})
    corridors = pd.read_csv(SOURCE / "reliability_corridors.csv")
    corridors = corridors.assign(
        entity_type="reliability corridor segment",
        entity_id=lambda x: "corridor-" + x.xd_segment_id.astype(str),
        priority="high — bus reliability",
        benefit_type="faster / more reliable bus service",
        beneficiaries=pd.NA,
        current_boardings=lambda x: x.weekday_boardings_within_400m,
        compatible_alternative=pd.NA,
        routes=lambda x: x.route_id,
        location=lambda x: x.road_name,
        related_road=lambda x: x.road_name,
        recommended_action=lambda x: x.intervention,
        peak_bus_trips=lambda x: x.weekday_peak_trips_within_400m,
    )
    consolidation = pd.read_csv(SOURCE / "consolidation_field_review.csv")
    consolidation = consolidation.assign(
        entity_type="consolidation field-review stop",
        entity_id=lambda x: "consolidation-" + x.stop_id.astype(str),
        priority="field review only",
        benefit_type="possible dwell-time reduction; protect access",
        beneficiaries=pd.NA,
        current_boardings=lambda x: x.weekday_boardings_recent,
        compatible_alternative=lambda x: x.alternative,
        routes=pd.NA,
        location=lambda x: x.stop_name,
        related_road=pd.NA,
        recommended_action=lambda x: x.recommendation,
        peak_bus_trips=lambda x: x.weekday_peak_trips,
    )
    columns = ["entity_type", "entity_id", "priority", "location", "routes", "related_road", "recommended_action", "benefit_type", "beneficiaries", "new_access_residents", "closer_walk_residents", "candidate_sites", "high_delay_segment", "daily_delay", "peak_tti", "peak_bus_trips", "current_boardings", "compatible_alternative"]
    plan = pd.concat([additions, corridors, consolidation], ignore_index=True, sort=False)
    for column in columns:
        if column not in plan:
            plan[column] = pd.NA
    plan = plan[columns].sort_values(["entity_type", "priority", "location"], kind="stable")
    OUT.mkdir(parents=True, exist_ok=True)
    plan.to_csv(OUT / "final_intervention_plan.csv", index=False)
    before_after_summary().to_csv(OUT / "before_after_summary.csv", index=False)
    specific_stop_changes().to_csv(OUT / "specific_stop_changes.csv", index=False)
    write_stop_prediction_files()
    (OUT / "README.md").write_text(
        "# Final intervention plan\n\n"
        "This table combines three different action types: new stop groups, high-delay reliability-corridor segments, and a protected consolidation field-review stop. A row is an implementation recommendation or review target, not a construction order, removal authorization, traffic forecast, rider forecast, or carbon estimate.\n\n"
        "`before_after_summary.csv` is the presentation-ready comparison of existing service and the recommended reserve plan. It reports total modeled access, modeled scheduled wait for the affected service areas, and incremental weekday bus operating time. It does not estimate citywide passenger time on buses.\n"
        "`specific_stop_changes.csv` lists individual boarding positions for both final alternatives: the 12-stop maximum-access plan and the 9-stop-plus-frequency reserve plan. It also lists the one possible consolidation item as a field review, not an approved removal.\n"
        "`maximum_access_stop_predictions.csv`, `combined_service_stop_predictions.csv`, and `stop_removal_prediction.csv` are the exact, plan-specific model action outputs. They are not a Kaggle competition prediction CSV.\n"
    )
    return plan


if __name__ == "__main__":
    print(run().entity_type.value_counts().to_string())
