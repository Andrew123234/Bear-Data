"""Build block-group demographic features and spatially enrich project masters.

Downloads expected in ``data/census/`` (see README):
* 2024 ACS 5-year block-group API response for Maricopa County, AZ
* 2024 TIGER/Line Arizona block-group ZIP

Run with the project environment:
    .venv/bin/python scripts/build_demographic_join.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import geopandas as gpd
import pandas as pd
from shapely import wkt


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "census"
OUT = ROOT / "outputs"
ACS_FILE = DATA / "acs_2024_block_groups.json"
TIGER_FILE = DATA / "tl_2024_04_bg.zip"
CRS = "EPSG:4326"

ACS_COLUMNS = [
    "NAME", "B01003_001E", "B19013_001E", "B25044_001E", "B25044_003E", "B25044_010E",
    "B08301_001E", "B08301_010E", "state", "county", "tract", "block group",
]


def download_acs() -> None:
    """Fetch ACS values once using the Census API key required by the API."""
    key = os.environ.get("CENSUS_API_KEY")
    if not key:
        raise RuntimeError(
            "Set CENSUS_API_KEY to a free Census API key, then rerun this script. "
            "The Census API now requires a key for every query."
        )
    params = {
        "get": ",".join(ACS_COLUMNS[:-4]),
        "for": "block group:*",
        "in": "state:04 county:013",
        "key": key,
    }
    url = "https://api.census.gov/data/2024/acs/acs5?" + urlencode(params)
    with urlopen(url) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or len(payload) < 2:
        raise ValueError("Census API returned an unexpected response")
    ACS_FILE.write_text(json.dumps(payload))


def acs_block_groups() -> pd.DataFrame:
    """Return clean ACS features keyed by the 12-character Census GEOID."""
    with ACS_FILE.open() as f:
        payload = json.load(f)
    raw = pd.DataFrame(payload[1:], columns=payload[0])
    raw = raw[ACS_COLUMNS].copy()
    raw["GEOID"] = raw["state"] + raw["county"] + raw["tract"] + raw["block group"]
    raw = raw.drop(columns=["state", "county", "tract", "block group"])
    raw = raw.rename(columns={
        "B01003_001E": "acs_population",
        "B19013_001E": "acs_median_household_income",
        "B25044_001E": "acs_households",
        "B08301_001E": "acs_workers_16_plus",
        "B08301_010E": "acs_transit_commuters",
    })
    raw["acs_zero_vehicle_households"] = (pd.to_numeric(raw.pop("B25044_003E"), errors="coerce") + pd.to_numeric(raw.pop("B25044_010E"), errors="coerce"))
    numeric = [c for c in raw if c.startswith("acs_")]
    raw[numeric] = raw[numeric].apply(pd.to_numeric, errors="coerce")
    raw[numeric] = raw[numeric].mask(raw[numeric] < 0)
    raw["acs_zero_vehicle_household_pct"] = (
        100 * raw.acs_zero_vehicle_households / raw.acs_households.replace(0, pd.NA)
    )
    raw["acs_transit_commuter_pct"] = (
        100 * raw.acs_transit_commuters / raw.acs_workers_16_plus.replace(0, pd.NA)
    )
    return raw


def load_geography(acs: pd.DataFrame) -> gpd.GeoDataFrame:
    """Read Maricopa block groups, then merge ACS values with validation."""
    bg = gpd.read_file(TIGER_FILE)
    bg = bg.loc[(bg.STATEFP == "04") & (bg.COUNTYFP == "013")].copy()
    bg = bg[["GEOID", "NAMELSAD", "ALAND", "AWATER", "geometry"]]
    bg = bg.merge(acs, on="GEOID", how="left", validate="one_to_one")
    if bg.acs_population.notna().mean() < 0.99:
        raise ValueError("ACS/TIGER GEOID merge unexpectedly left unmatched block groups")
    return bg.set_crs(CRS, allow_override=True)


def demographic_columns(frame: pd.DataFrame) -> list[str]:
    return ["GEOID", "NAMELSAD"] + [c for c in frame if c.startswith("acs_")]


def join_stops(stop_master: pd.DataFrame, bg: gpd.GeoDataFrame) -> pd.DataFrame:
    points = gpd.GeoDataFrame(
        stop_master.copy(),
        geometry=gpd.points_from_xy(stop_master.stop_lon, stop_master.stop_lat),
        crs=CRS,
    )
    joined = gpd.sjoin(points, bg[demographic_columns(bg) + ["geometry"]], how="left", predicate="within")
    # A boundary point can satisfy two polygons; retain a deterministic single record.
    joined = joined.sort_values("GEOID").drop_duplicates("stop_id", keep="first")
    return pd.DataFrame(joined.drop(columns=["geometry", "index_right"]))


def join_segments(segment_master: pd.DataFrame, bg: gpd.GeoDataFrame) -> pd.DataFrame:
    # A segment may cross multiple block groups.  Its representative point creates one
    # reproducible geography assignment without duplicating segment-level measures.
    geoms = segment_master.geometry_wkt.map(wkt.loads)
    segments = gpd.GeoDataFrame(segment_master.copy(), geometry=geoms, crs=CRS)
    points = segments.copy()
    points.geometry = points.representative_point()
    joined = gpd.sjoin(points, bg[demographic_columns(bg) + ["geometry"]], how="left", predicate="within")
    joined = joined.sort_values("GEOID").drop_duplicates("xd_segment_id", keep="first")
    return pd.DataFrame(joined.drop(columns=["geometry", "index_right"]))


def main() -> None:
    if not TIGER_FILE.exists():
        raise FileNotFoundError("Download the official TIGER/Line ZIP listed in README.md first.")
    # Remove an older failed API download (an HTML 'Missing Key' response).
    if ACS_FILE.exists() and not ACS_FILE.read_text(encoding="utf-8", errors="ignore").lstrip().startswith("["):
        ACS_FILE.unlink()
    if ACS_FILE.exists():
        with ACS_FILE.open() as f:
            cached_columns = json.load(f)[0]
        if not set(ACS_COLUMNS).issubset(cached_columns):
            download_acs()
    else:
        download_acs()
    OUT.mkdir(exist_ok=True)
    acs = acs_block_groups()
    block_groups = load_geography(acs)
    block_groups.drop(columns="geometry").to_csv(OUT / "tempe_area_block_groups_acs_2024.csv", index=False)
    block_groups.to_parquet(OUT / "tempe_area_block_groups_acs_2024.parquet", index=False)

    stops = pd.read_csv(OUT / "stop_master.csv", dtype={"stop_id": str})
    segments = pd.read_csv(OUT / "segment_master.csv", dtype={"xd_segment_id": str})
    stops_enriched = join_stops(stops, block_groups)
    segments_enriched = join_segments(segments, block_groups)
    stops_enriched.to_csv(OUT / "stop_master_demographics.csv", index=False)
    stops_enriched.to_parquet(OUT / "stop_master_demographics.parquet", index=False)
    segments_enriched.to_csv(OUT / "segment_master_demographics.csv", index=False)
    segments_enriched.to_parquet(OUT / "segment_master_demographics.parquet", index=False)

    report = pd.DataFrame([
        {"output": "tempe_area_block_groups_acs_2024", "rows": len(block_groups),
         "matched": int(block_groups.acs_population.notna().sum()), "match_rate_pct": round(100 * block_groups.acs_population.notna().mean(), 2),
         "method": "GEOID merge: 2024 TIGER/Line + 2024 ACS 5-year"},
        {"output": "stop_master_demographics", "rows": len(stops_enriched),
         "matched": int(stops_enriched.GEOID.notna().sum()), "match_rate_pct": round(100 * stops_enriched.GEOID.notna().mean(), 2),
         "method": "GeoPandas point-in-polygon spatial join"},
        {"output": "segment_master_demographics", "rows": len(segments_enriched),
         "matched": int(segments_enriched.GEOID.notna().sum()), "match_rate_pct": round(100 * segments_enriched.GEOID.notna().mean(), 2),
         "method": "GeoPandas representative-point-in-polygon spatial join"},
    ])
    report.to_csv(OUT / "demographic_join_report.csv", index=False)
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
