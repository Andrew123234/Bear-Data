"""Overlay the 50-stop screen with congestion and consolidation evidence.

This is an intervention screen, not a forecast of vehicle congestion or a
permission to close stops. It protects candidates that create first access and
defers convenience-only candidates located beside a high-delay segment.
"""

import json
from pathlib import Path

import pandas as pd
from shapely import wkt
from shapely.geometry import Point, mapping


ROOT = Path(__file__).resolve().parents[1]
EXPANDED = ROOT / "optimization" / "expanded_50"
CONSOLIDATION = ROOT / "optimization" / "consolidation_screen"
OUT = ROOT / "optimization" / "congestion_aware"


def nearest_segment(point, segments):
    distances = segments.geometry.map(lambda line: point.distance(line))
    return segments.loc[distances.idxmin()]


def geojson(frame, geometry, path):
    features = []
    for row in frame.itertuples(index=False):
        props = {k: (None if pd.isna(v) else v) for k, v in row._asdict().items() if k != geometry}
        geom = getattr(row, geometry)
        features.append({"type": "Feature", "properties": props, "geometry": mapping(geom)})
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))


def run():
    segments = pd.read_csv(ROOT / "segment_master.csv")
    segments = segments[segments.in_tempe_boundary].copy()
    segments["geometry"] = segments.geometry_wkt.map(wkt.loads)
    candidates = pd.read_csv(EXPANDED / "shortlist.csv")
    rows = []
    for group, sites in candidates.groupby("group"):
        point = Point(sites.lon.mean(), sites.lat.mean())
        seg = nearest_segment(point, segments)
        first_access = sites.new_residents_group.max() > 0
        high_delay = bool(seg.top_quartile_delay)
        if first_access:
            action = "retain as access-gap candidate; verify reliability treatment if high delay"
        elif high_delay:
            action = "defer stop addition; prioritize corridor reliability before convenience stop"
        else:
            action = "convenience-only candidate; field review after access-gap sites"
        rows.append(dict(group=group, route=" / ".join(sorted(sites.route.astype(str).unique())),
            nearby_streets=" / ".join(sites.nearby_streets.drop_duplicates()),
            latitude=sites.lat.mean(), longitude=sites.lon.mean(), candidate_sites=len(sites),
            new_access_residents=sites.new_residents_group.max(),
            closer_walk_residents=sites.closer_group.max(), nearest_segment_id=seg.xd_segment_id,
            nearest_road=seg.road_name, nearest_daily_delay=seg.daily_delay,
            nearest_peak_tti=seg.peak_tti, high_delay_segment=high_delay,
            weekday_peak_bus_trips_near_segment=seg.weekday_peak_trips_within_400m,
            intervention=action, geometry=point))
    additions = pd.DataFrame(rows)
    corridor = segments[
        segments.top_quartile_delay
        & segments.weekday_peak_trips_within_400m.gt(0)
        & segments.stops_within_400m.gt(0)
    ].copy()
    corridor["intervention"] = "priority corridor: evaluate signal priority, queue jump, peak bus lane, schedule and stop-spacing review"
    consolidation = pd.read_csv(CONSOLIDATION / "consolidation_field_review.csv")
    review = consolidation[consolidation.field_review_candidate].copy()
    OUT.mkdir(parents=True, exist_ok=True)
    additions.drop(columns="geometry").to_csv(OUT / "stop_addition_interventions.csv", index=False)
    corridor.drop(columns=["geometry_wkt"]).to_csv(OUT / "reliability_corridors.csv", index=False)
    review.to_csv(OUT / "consolidation_field_review.csv", index=False)
    geojson(additions, "geometry", OUT / "stop_addition_interventions.geojson")
    geojson(corridor, "geometry", OUT / "reliability_corridors.geojson")
    (OUT / "README.md").write_text(
        "# Congestion-aware intervention screen\n\n"
        "The 50-stop candidates are overlaid with their nearest Tempe road segment. First-access candidates are retained for field review even when nearby delay is high; convenience-only candidates beside a top-quartile-delay segment are deferred in favor of bus-reliability treatments. Reliability corridors have top-quartile delay, existing stops and peak bus trips. Outputs do not forecast vehicle congestion, emissions or ridership, and the consolidation list does not authorize removal.\n"
    )
    return additions, corridor, review


if __name__ == "__main__":
    additions, corridors, review = run()
    print(additions.intervention.value_counts().to_string())
    print(f"Reliability corridor segments: {len(corridors)}")
    print(f"Consolidation field-review stops: {len(review)}")
