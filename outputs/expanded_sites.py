"""Screen candidate pairs, with cached local pedestrian shortest paths."""

import json
from pathlib import Path
from heapq import heappop, heappush
import pandas as pd
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from itertools import product
from functools import lru_cache


def search(
    data, pairs, coords, graph, bi, bd, stops, sd, b, existing, lines, ll, cross_ids, si
):
    from access_helpers import local_xy

    roads = json.loads((data / "named.json").read_text())
    freeway = [
        sh.LineString([local_xy(lat, lon) for lon, lat in pts])
        for _, kind, pts in roads
        if kind in ("motorway", "motorway_link", "trunk", "trunk_link") and len(pts) > 1
    ]
    freeway = sh.STRtree(freeway)
    crossings = set(cross_ids)
    invalid = stops[~np.isfinite(sd)]
    allowed = bd <= 100
    if len(invalid):
        allowed &= (
            cKDTree(invalid[["x", "y"]]).query(np.column_stack(local_xy(b.lat, b.lon)))[
                0
            ]
            > 400
        )
    ind, cols, weights = graph.indptr, graph.indices, graph.data

    @lru_cache(None)
    def path(i):
        dist = {i: 0.0}
        heap = [(0.0, i)]
        while heap:
            d, j = heappop(heap)
            if dist[j] < d:
                continue
            for k in range(ind[j], ind[j + 1]):
                node = cols[k]
                cost = d + weights[k]
                if cost <= 400 and cost < dist.get(node, np.inf):
                    dist[node] = cost
                    heappush(heap, (cost, node))
        good = {
            idx: dist[key] + bd[idx]
            for idx, key in enumerate(bi)
            if key in dist and dist[key] + bd[idx] <= 400 and allowed[idx]
        }
        return dist, good

    def clear(node):
        return np.linalg.norm(
            coords[node] - local_xy(33.3863, -111.95231)
        ) > 250 and not len(
            freeway.query(sh.Point(coords[node]), predicate="dwithin", distance=100)
        )

    records = []
    seen = set()
    singles = []
    done = set()
    for route, ends in pairs:
        for direct, choices in enumerate(ends):
            opposite = stops.index.get_indexer(lines[route][1 - direct][2])
            for _, node, gap, off, shape, trips in choices:
                if (route, direct, node) in done or not clear(node) or trips < 5:
                    continue
                done.add((route, direct, node))
                di, gi = path(node)
                if not gi:
                    continue
                for k in opposite:
                    if si[k] not in di or di[si[k]] + sd[k] > 260:
                        continue
                    dj, _ = path(si[k])
                    if not any(
                        v in crossings and v in dj and di[v] + dj[v] <= di[si[k]] + 1
                        for v in di
                    ):
                        continue
                    served = {
                        b.id.iloc[t]: [walk, dj[bi[t]] + bd[t] + sd[k]]
                        for t, walk in gi.items()
                        if bi[t] in dj and dj[bi[t]] + bd[t] + sd[k] <= 400
                    }
                    if not served:
                        continue
                    lat, lon = ll(*coords[node])
                    singles.append(
                        dict(
                            route=route,
                            sides=[
                                dict(
                                    direction_id=direct,
                                    lat=lat,
                                    lon=lon,
                                    spacing_m=gap,
                                    route_offset_m=off,
                                    shape_id=shape,
                                    shape_trips=int(trips),
                                    chainage=lines[route][direct][0].project(
                                        sh.Point(coords[node])
                                    ),
                                )
                            ],
                            between_sides_m=di[si[k]] + sd[k],
                            receiver=stops.index[k],
                            walks=served,
                        )
                    )
        for a, c in product(*ends):
            i, j = a[1], c[1]
            if i == j or (route, i, j) in seen:
                continue
            seen.add((route, i, j))
            if not clear(i) or not clear(j):
                continue
            if min(a[5], c[5]) < 5:
                continue
            di, gi = path(i)
            if j not in di or di[j] > 260:
                continue
            dj, gj = path(j)
            if not any(
                v in crossings and v in dj and di[v] + dj[v] <= di[j] + 1 for v in di
            ):
                continue
            served = gi.keys() & gj.keys()
            if not served:
                continue

            def side(v, idx):
                _, node, gap, off, shape, trips = v
                lat, lon = ll(*coords[node])
                return dict(
                    direction_id=idx,
                    lat=lat,
                    lon=lon,
                    spacing_m=gap,
                    route_offset_m=off,
                    shape_id=shape,
                    shape_trips=int(trips),
                    chainage=lines[route][idx][0].project(sh.Point(coords[node])),
                )

            records.append(
                dict(
                    route=route,
                    sides=[side(a, 0), side(c, 1)],
                    between_sides_m=di[j],
                    walks={b.id.iloc[k]: [gi[k], gj[k]] for k in sorted(served)},
                )
            )
    print("screened configurations", len(records))
    (data / "singles.json").write_text(json.dumps(singles))
    (data / "screened.json").write_text(json.dumps(records))
    (data / "expanded_shapes.json").write_text(
        json.dumps(
            {
                k: [[ll(x, y) for x, y in t[0].simplify(5).coords] for t in v]
                for k, v in lines.items()
            }
        )
    )
