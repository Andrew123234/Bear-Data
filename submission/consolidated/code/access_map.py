"""Tempe screening, using Census blocks, scheduled GTFS and mapped pedestrian links.
Run with python src/access_map.py /path/to/input-directory (see map notes).
"""

import io, sys, zipfile, json
from pathlib import Path
from collections import defaultdict
import numpy as np
import shapefile, shapely as sh, pandas as pd
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from intervention_effects import baseline

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(sys.argv[1])
OUT = ROOT / "optimization" / "access_map"
OUT.mkdir(exist_ok=True, parents=True)


def xy(lat, lon):
    return (lon + 111.94) * 93000, (lat - 33.4) * 110920


def ll(x, y):
    return y / 110920 + 33.4, x / 93000 - 111.94


def extract():
    import osmium

    edges = []
    # Cache only local way geometry, excluding controlled or private paths.
    stream = (
        osmium.FileProcessor(str(DATA / "az.osm.pbf"))
        .with_locations("flex_mem")
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("highway"))
    )
    for w in stream:
        if not w.nodes or not w.nodes[0].location.valid():
            continue
        p = w.nodes[0]
        if not (-112.01 < p.lon < -111.85 and 33.29 < p.lat < 33.49):
            continue
        tag = w.tags
        h = tag["highway"]
        if (
            tag.get("foot", tag.get("access"))
            in ("no", "private", "customers", "delivery")
            or tag.get("area") == "yes"
        ):
            continue
        if h not in (
            "footway",
            "residential",
            "pedestrian",
            "living_street",
            "path",
            "unclassified",
            "service",
            "steps",
            "track",
            "cycleway",
        ):
            continue
        if h == "cycleway" and tag.get("foot") not in (
            "yes",
            "designated",
            "permissive",
        ):
            continue
        if h == "service" and tag.get("service") == "driveway":
            continue
        pts = [(n.ref, n.lat, n.lon) for n in w.nodes]
        edges.append([h, tag.get("footway", ""), pts])
    (DATA / "links.json").write_text(json.dumps(edges))


if not (DATA / "links.json").exists():
    extract()

city = sh.geometry.shape(
    next(
        r.shape.__geo_interface__
        for r in shapefile.Reader(str(DATA / "place.zip")).iterShapeRecords()
        if r.record.NAME == "Tempe"
    )
)


def inside(lat, lon):
    return sh.contains_xy(city, lon, lat)


db = shapefile.Reader(
    dbf=io.BytesIO(
        zipfile.ZipFile(DATA / "blocks.zip").read("tl_2020_04_tabblock20.dbf")
    )
)
blocks = []
for r in db.iterRecords():
    if r.COUNTYFP20 != "013" or r.POP20 <= 0:
        continue
    lat, lon = float(r.INTPTLAT20), float(r.INTPTLON20)
    if inside(lat, lon):
        blocks.append([r.GEOID20, lat, lon, r.POP20])
b = pd.DataFrame(blocks, columns=["id", "lat", "lon", "pop20"])
gt = zipfile.ZipFile(DATA / "gtfs.zip")


def read(name):
    return pd.read_csv(gt.open(name + ".txt"), dtype=str)


cal = read("calendar_dates")
weekday = cal[(cal.date == "20261216") & (cal.exception_type == "1")].service_id
trips = read("trips").merge(read("routes"), on="route_id")
trips = trips[trips.service_id.isin(weekday) & trips.route_type.eq("3")]
times = read("stop_times")
times = times[times.trip_id.isin(trips.trip_id) & times.pickup_type.ne("1")]
stops = read("stops").set_index("stop_id").loc[times.stop_id.unique()].copy()
for c in ["stop_lat", "stop_lon"]:
    stops[c] = stops[c].astype(float)
stops = stops[
    stops.stop_lat.between(33.3, 33.48) & stops.stop_lon.between(-112, -111.855)
]
stops["x"], stops["y"] = xy(stops.stop_lat, stops.stop_lon)
tracks = read("shapes")
tracks["x"], tracks["y"] = xy(
    tracks.shape_pt_lat.astype(float), tracks.shape_pt_lon.astype(float)
)
tracks["seq"] = tracks.shape_pt_sequence.astype(int)
shapes = {
    i: sh.LineString(v[["x", "y"]].to_numpy())
    for i, v in tracks.sort_values("seq").groupby("shape_id")
    if len(v) > 1
}
print("Population, blocks, stops", b.pop20.sum(), len(b), len(stops), flush=True)

# Densify edges so long sidewalks provide realistic attachment points.
points = {}
edge = {}
side = set()
cross = set()


def node(i, pt):
    if i not in points:
        points[i] = pt
    return i


extra = -1
for h, kind, pts in json.loads((DATA / "links.json").read_text()):
    prev = None
    for idx, lat, lon in pts:
        pos = np.array(xy(lat, lon))
        node(idx, pos)
        if prev is not None:
            length = np.linalg.norm(pos - points[prev])
            parts = max(1, int(np.ceil(length / 25)))
            if parts > 1 and kind != "crossing":
                origin = points[prev]
                for j in range(1, parts):
                    extra -= 1
                    node(extra, origin + (pos - origin) * j / parts)
                    edge[prev, extra] = length / parts
                    prev = extra
                    if kind == "sidewalk":
                        side.add(extra)
                length /= parts
            edge[prev, idx] = length
        if kind == "sidewalk":
            side.add(idx)
        if kind == "crossing":
            cross.add(idx)
        prev = idx
ids = {k: i for i, k in enumerate(points)}
coords = np.array(list(points.values()))
graph = csr_matrix(
    (list(edge.values()), ([ids[i] for i, j in edge], [ids[j] for i, j in edge])),
    shape=(len(ids),) * 2,
)
graph = graph.maximum(graph.T)
tree = cKDTree(coords)
side_ids = np.array([ids[k] for k in sorted(side)])
side_tree = cKDTree(coords[side_ids])
cross_ids = np.array([ids[k] for k in sorted(cross)])
cross_tree = cKDTree(coords[cross_ids])
bd, bi = tree.query(np.column_stack(xy(b.lat, b.lon)))
sd, si = tree.query(stops[["x", "y"]])


# Include terminal connectors in every distance. Remove isolated demand points.
def paths(nodes, limit=400):
    return dijkstra(graph, directed=True, indices=nodes, limit=limit)


def reachable(nodes, offset):
    out = []
    for i in range(0, len(nodes), 36):
        dist = paths(nodes[i : i + 36])[:, bi] + bd + offset[i : i + 36, None]
        dist[:, bd > 100] = np.inf
        out.extend(dist)
    return np.array(out)


sd[sd > 45] = np.inf
dist = reachable(si, sd)
existing = dist.min(axis=0)
pop = b.pop20.to_numpy()
print(
    "Network",
    len(ids),
    len(side),
    len(cross),
    "unmatched",
    sum(bd > 100),
    sum(sd > 45),
    "served",
    pop[existing <= 400].sum(),
    flush=True,
)
d, _, _ = baseline()
f = d[d.in_scope & d.stop_id.isin(stops.index)].copy()
f = f.set_index("stop_id")
f["walk_pop"] = (dist[stops.index.get_indexer(f.index)] <= 400) @ pop
f["connector_m"] = sd[stops.index.get_indexer(f.index)]
f.loc[f.connector_m > 45, "walk_pop"] = np.nan
f["high_access"] = f.walk_pop >= f.walk_pop.quantile(0.9)
f["high_congestion"] = (
    f.score_congestion_reliability >= f.score_congestion_reliability.quantile(0.9)
)
print(
    f[["high_access", "high_congestion"]].sum(),
    (f.high_access & f.high_congestion).sum(),
)
print(
    f[f.high_access & f.high_congestion].nlargest(5, "walk_pop")[
        ["stop_name", "walk_pop", "score_congestion_reliability"]
    ]
)
# Use the dominant weekday pattern in each direction. Build route service baselines from all weekday trips.
times = times[times.stop_id.isin(stops.index)].merge(
    trips[["trip_id", "route_short_name", "direction_id"]], on="trip_id"
)
stop_tree = cKDTree(stops[["x", "y"]])
expanded = "--expanded" in sys.argv
pairs = []
lines = {}
for route, group in trips.groupby("route_short_name"):
    if not route.isdigit():
        continue
    tracks2 = []
    for direction in ["0", "1"]:
        subset = group[group.direction_id == direction]
        if subset.empty:
            break
        shape = subset.shape_id.value_counts().index[0]
        if shape not in shapes:
            break
        line = shapes[shape]
        station = times[
            (times.route_short_name == route) & (times.direction_id == direction)
        ].stop_id.unique()
        if len(station) < 2:
            break
        station_pts = stops.loc[station, ["x", "y"]].to_numpy()
        chain = sh.line_locate_point(line, sh.points(station_pts))
        tracks2.append((line, chain, station, shape, (subset.shape_id == shape).sum()))
    if len(tracks2) != 2:
        continue
    lines[route] = tracks2
    # Pair directional boarding points near the same mapped crossing.
    near = np.where(sh.distance(tracks2[0][0], sh.points(coords[cross_ids])) < 22)[0]
    if not len(near):
        continue
    prior = []
    for anchor in coords[cross_ids[near]]:
        if not inside(*ll(*anchor)) or any(
            np.linalg.norm(a - anchor) < 35 for a in prior
        ):
            continue
        if tracks2[1][0].distance(sh.Point(anchor)) > 32:
            continue
        prior.append(anchor)
        local = side_ids[side_tree.query_ball_point(anchor, 185 if expanded else 110)]
        if not len(local):
            continue
        ends = []
        for line, chain, station, shape, ntrips in tracks2:
            start = line.project(sh.Point(anchor))
            pts = sh.points(coords[local])
            loc = sh.line_locate_point(line, pts)
            off = sh.distance(line, pts)
            delta = abs(loc - start) if expanded else loc - start
            mask = (
                (delta >= 22)
                & (delta <= (165 if expanded else 90))
                & (off <= 23)
                & (off >= 1)
                & (loc > chain.min())
                & (loc < chain.max())
            )
            choices = []
            for k in np.where(mask)[0]:
                i = local[k]
                x, y = coords[i]
                gap = min(abs(chain - loc[k]))
                if (
                    gap < 200
                    or stop_tree.query([x, y])[0] < 100
                    or not inside(*ll(x, y))
                ):
                    continue
                here = np.array(line.interpolate(loc[k]).coords[0])
                along = np.array(line.interpolate(loc[k] + 5).coords[0]) - here
                if along[0] * (y - here[1]) - along[1] * (x - here[0]) >= 0:
                    continue
                choices.append(
                    (abs(loc[k] - start - 45) + off[k], i, gap, off[k], shape, ntrips)
                )
            if not choices and not expanded:
                break
            if expanded:
                # Sample near and far side positions instead of assuming far side.
                pick = {}
                for v in sorted(choices):
                    shift = line.project(sh.Point(coords[v[1]])) - start
                    pick.setdefault((shift > 0, int(abs(shift) // 25)), v)
                ends.append(list(pick.values()))
            else:
                ends.append(min(choices))
        if len(ends) == 2 and (expanded or ends[0][1] != ends[1][1]):
            pairs.append((route, ends))
print("Paired screen", len(pairs), flush=True)
if expanded:
    from expanded_sites import search

    search(
        DATA,
        pairs,
        coords,
        graph,
        bi,
        bd,
        stops,
        sd,
        b,
        existing,
        lines,
        ll,
        cross_ids,
        si,
    )
    sys.exit()
# Rank pairs by distinct newly served residents; exclude ambiguous nearby unmatched stops.
benefits = []
unmatched = stops[~np.isfinite(sd)]
valid = bd <= 100
if len(unmatched):
    valid &= (
        cKDTree(unmatched[["x", "y"]]).query(np.column_stack(xy(b.lat, b.lon)))[0] > 400
    )
for route, ends in pairs:
    i, j = [v[1] for v in ends]
    network = paths([i, j])
    if network[0, j] > 260:
        continue
    walking = network[:, bi] + bd
    both = (walking.max(axis=0) <= 400) & valid
    new = both & (existing > 400)
    if not new.any():
        continue
    benefits.append((route, ends, new, both, network[0, j], walking))
print("With gain", len(benefits))
chosen = []
claimed = np.zeros(len(b), bool)
while benefits and len(chosen) < 5:
    item = max(benefits, key=lambda v: (pop[v[2] & ~claimed].sum(), pop[v[3]].sum()))
    route, ends, new, both, link, walking = item
    if not (new & ~claimed).any():
        break
    chosen.append((route, ends, new & ~claimed, both, link, walking))
    claimed |= new
    center = coords[ends[0][1]]
    benefits = [
        v for v in benefits if np.linalg.norm(coords[v[1][0][1]] - center) >= 800
    ]
rows = []
for k, (route, ends, new, both, link, walking) in enumerate(chosen, 1):
    for direct, (_, node_id, gap, off, shape, ntrips) in enumerate(ends):
        x, y = coords[node_id]
        lat, lon = ll(x, y)
        ref = stops.iloc[stop_tree.query([x, y])[1]]
        rows.append(
            dict(
                pair=k,
                route=route,
                direction_id=direct,
                shape_id=shape,
                lat=round(lat, 6),
                lon=round(lon, 6),
                nearby_reference=ref.stop_name,
                shape_trips=ntrips,
                route_offset_m=round(off, 1),
                spacing_m=round(gap),
                between_sides_m=round(link),
                pair_population=int(pop[both].sum()),
                incremental_pair_population=int(pop[new].sum()),
                blocks=int(new.sum()),
                max_new_walk_m=round(walking[direct, new].max(), 1),
                status="Screened only. Field verification required",
            )
        )
sites = pd.DataFrame(rows)
print(sites.to_string(index=False))
if "--equity-links" in sys.argv:
    prior = pd.read_csv(
        OUT / "proposed_pairs.csv", dtype={"route": str, "shape_id": str}
    )
    pd.testing.assert_frame_equal(prior[sites.columns], sites, check_dtype=False)
    tab = []
    for i, j in zip(*np.where(dist <= 400)):
        tab.append((b.id.iloc[j], stops.index[i], dist[i, j]))
    for k, (_, ends, _, both, _, walking) in enumerate(chosen, 1):
        for j in np.flatnonzero(both):
            for a in [0, 1]:
                tab.append((b.id.iloc[j], f"P{k}-{a}", walking[a, j]))
    pd.DataFrame(tab, columns=["point", "site", "meters"]).to_csv(
        OUT / "equity_walk.csv", index=False
    )
    # Walking alternatives must serve every weekday route-direction pattern.
    patterns = times.merge(trips[["trip_id", "shape_id"]], on="trip_id")
    svc = {
        i: set(zip(v.route_short_name, v.direction_id, v.shape_id))
        for i, v in patterns.groupby("stop_id")
    }
    receivers = []
    for start in range(0, len(f), 24):
        ix = stops.index.get_indexer(f.index[start : start + 24])
        walks = paths(si[ix])[:, si] + sd + sd[ix, None]
        for u, v in zip(*np.where(walks <= 400)):
            i, j = stops.index[ix[u]], stops.index[v]
            if i != j and j in f.index and svc[i] <= svc[j]:
                receivers.append((i, j, walks[u, v]))
    pd.DataFrame(receivers, columns=["site", "alternative", "meters"]).to_csv(
        OUT / "equity_transfers.csv", index=False
    )
    sys.exit()
sites.to_csv(OUT / "proposed_pairs.csv", index=False)
f[
    [
        "stop_name",
        "stop_lat",
        "stop_lon",
        "routes",
        "walk_pop",
        "connector_m",
        "score_congestion_reliability",
        "high_access",
        "high_congestion",
    ]
].to_csv(OUT / "existing_hotspots.csv")
b["baseline_m"] = existing
b["snap_m"] = bd
b["pair"] = 0
for k, (_, ends, new, _, _, walking) in enumerate(chosen, 1):
    b.loc[new, "pair"] = k
    for direction in [0, 1]:
        b.loc[new, f"walk_{direction}_m"] = walking[direction, new]
# Reverse the origin/destination for an independent shortest-path check.
walklines = []
for idx, r in b[b.pair > 0].iterrows():
    lengths, pred = dijkstra(
        graph, directed=True, indices=bi[idx], return_predecessors=True
    )
    b.loc[idx, "baseline_m"] = np.min(lengths[si] + sd) + bd[idx]
    for direct, end in enumerate(chosen[r.pair - 1][1]):
        j = end[1]
        assert abs(lengths[j] + bd[idx] - r[f"walk_{direct}_m"]) < 1e-4
        path = []
        while j != -9999:
            path.append(ll(*coords[j]))
            j = pred[j]
        walklines.append(dict(pair=r.pair, direction=direct, block=r.id, path=path))
b[b.pair > 0].to_csv(OUT / "newly_reached_blocks.csv", index=False)
routes_out = {
    k: [[ll(x, y) for x, y in t[0].simplify(6).coords] for t in lines[k]]
    for k in sites.route.unique()
}
(OUT / "map_geometry.json").write_text(
    json.dumps(
        dict(
            routes=routes_out,
            walks=walklines,
            boundary=sh.geometry.mapping(city.simplify(0.00015)),
        ),
        default=int,
    )
)
b["served"] = existing <= 400
b["linked"] = bd <= 100
b[["id", "lat", "lon", "pop20", "served", "linked", "pair"]].to_csv(
    OUT / "residential_blocks.csv", index=False
)
