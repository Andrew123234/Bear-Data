"""Construct and score timetable alternatives using real weekday trips."""

from pathlib import Path
from collections import defaultdict
import zipfile, json
import numpy as np
import pandas as pd
from expanded_equity import OUT as EXP
from mapped_equity import MAP, ROOT

OUT = ROOT / "optimization" / "wider_impact"
OUT.mkdir(exist_ok=True, parents=True)


def settings():
    return json.loads((ROOT / "config" / "wider_config.json").read_text())


def make_timetable(feed):
    cfg = settings()
    with zipfile.ZipFile(feed) as z:

        def read(k):
            return pd.read_csv(z.open(k + ".txt"), dtype=str)

        calendar = read("calendar_dates")
        day = calendar[
            (calendar.date == cfg["date"]) & calendar.exception_type.eq("1")
        ].service_id
        trips = read("trips").merge(read("routes"), on="route_id")
        trips = trips[
            trips.service_id.isin(day)
            & trips.route_type.eq("3")
            & ~trips.trip_id.isin(read("frequencies").trip_id)
        ]
        times = read("stop_times")
    scope = set(pd.read_csv(MAP / "existing_hotspots.csv", dtype=str).stop_id)
    ids = times[times.stop_id.isin(scope)].trip_id.unique()
    times = times[times.trip_id.isin(ids) & times.trip_id.isin(trips.trip_id)].copy()
    times["seq"] = times.stop_sequence.astype(int)
    hh = times.departure_time.str.split(":", expand=True).astype(int)
    times["dep"] = hh[0] * 60 + hh[1] + hh[2] / 60
    times = times.sort_values(["trip_id", "seq"])
    lookup = trips.set_index("trip_id")
    rows = []
    for tid, g in times.groupby("trip_id", sort=False):
        tr = lookup.loc[tid]
        if tr.route_short_name.endswith("s") or tr.route_short_name == "MARz":
            continue
        if not g.dep.is_monotonic_increasing:
            raise ValueError(tid)
        rows.append(
            dict(
                trip=tid,
                route=tr.route_short_name,
                direction=tr.direction_id,
                shape=tr.shape_id,
                stops=g.stop_id.tolist(),
                depart=g.dep.tolist(),
                pickup=g.pickup_type.eq("0").tolist(),
            )
        )
    if not rows:
        raise ValueError("No scheduled bus trips for configured date")
    import gzip

    with gzip.open(OUT / "weekday.json.gz", "wt") as f:
        json.dump(dict(date=cfg["date"], rows=rows), f)
    return rows


def schedule():
    import gzip

    with gzip.open(OUT / "weekday.json.gz", "rt") as f:
        data = json.load(f)
    if data["date"] != settings()["date"]:
        raise ValueError("Rebuild schedule for new service date")
    return data["rows"]


def clock(minute):
    return f"{int(minute//60):02d}:{int(minute%60):02d}"


def service_options(rows, scope, cfg):
    """One option per route may be used. Costs cover complete added runs or tails."""
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        groups[r["route"], r["direction"]][tuple(r["stops"])].append(r)
    ops = defaultdict(list)
    for (route, direction), patterns in groups.items():
        if (not route.isdigit() and route not in cfg["circulators"]) or sum(
            map(len, patterns.values())
        ) < 8:
            continue
        for pattern, trips in patterns.items():
            # Require an exact shared prefix/suffix. Preserve all original departure times.
            supers = [
                p
                for p in patterns
                if len(p) > len(pattern)
                and (p[: len(pattern)] == pattern or p[-len(pattern) :] == pattern)
            ]
            for r in trips:
                possible = []
                for p in supers:
                    tail = p[: len(pattern)] == pattern
                    extra = (
                        list(range(len(pattern) - 1, len(p)))
                        if tail
                        else list(range(len(p) - len(pattern)))
                    )
                    if not scope.intersection(p[i] for i in extra):
                        continue
                    j = len(pattern) - 1 if tail else len(p) - len(pattern)
                    target = r["depart"][-1 if tail else 0]
                    template = min(
                        patterns[p], key=lambda v: abs(v["depart"][j] - target)
                    )
                    offset = target - template["depart"][j]
                    adds = [
                        (p[i], template["depart"][i] + offset)
                        for i in extra
                        if template["pickup"][i]
                        and (not tail or i != j or not r["pickup"][-1])
                    ]
                    cost = (
                        (template["depart"][-1] - template["depart"][j])
                        if tail
                        else template["depart"][j] - template["depart"][0]
                    )
                    if cost <= 0:
                        continue
                    count = sum(
                        s in scope
                        and any(lo <= t < hi for lo, hi in cfg["windows"].values())
                        for s, t in adds
                    )
                    if count > 0:
                        possible.append(
                            (
                                count,
                                -cost,
                                dict(
                                    route=route,
                                    direction=direction,
                                    kind="extend",
                                    trip=r["trip"],
                                    template=template["trip"],
                                    start=template["depart"][0] + offset,
                                    end=template["depart"][-1] + offset,
                                    added_min=cost,
                                    adds=adds,
                                    shape=template["shape"],
                                ),
                            )
                        )
                if possible:
                    ops["extend", route, "peaks"].append(
                        max(possible, key=lambda z: z[:2])[2]
                    )
        # Fill gaps between consecutive identical patterns. Use the local middle stop as a clock.
        line = max(
            patterns, key=lambda p: len(patterns[p]) * len(scope.intersection(p))
        )
        local = [i for i, k in enumerate(line) if k in scope]
        if len(local) < 3:
            continue
        j = local[len(local) // 2]
        departures = sorted(patterns[line], key=lambda r: r["depart"][j])
        all_times = sorted(
            t
            for v in patterns.values()
            for r in v
            for s, t in zip(r["stops"], r["depart"])
            if s == line[j]
        )
        kind = "circulator" if route in cfg["circulators"] else "frequency"
        for prev, nxt in zip(departures, departures[1:]):
            a, b = prev["depart"][j], nxt["depart"][j]
            if not cfg["min_gap"] <= b - a <= cfg["max_gap"] or any(
                a < t < b for t in all_times
            ):
                continue
            shift = int((b - a) // 2)
            for period, (lo, hi) in cfg["windows"].items():
                if lo <= a + shift < hi:
                    ops[kind, route, period].append(
                        dict(
                            route=route,
                            direction=direction,
                            kind=kind,
                            trip="new",
                            template=prev["trip"],
                            shape=prev["shape"],
                            start=prev["depart"][0] + shift,
                            end=prev["depart"][-1] + shift,
                            added_min=prev["depart"][-1] - prev["depart"][0],
                            adds=[
                                (s, t + shift)
                                for s, t, ok in zip(
                                    line, prev["depart"], prev["pickup"]
                                )
                                if ok
                            ],
                        )
                    )
    for kind, route in sorted(set((k, r) for k, r, t in ops if k != "extend")):
        periods = [
            ops[kind, route, t] for t in cfg["windows"] if (kind, route, t) in ops
        ]
        if len(periods) > 1:
            ops[kind, route, "peaks"] = sum(periods, [])
    return {"-".join(k): v for k, v in ops.items() if v}


def expected_wait(times, window):
    """Midpoint quadrature for uniform arrivals each minute. No destination inference."""
    arrival = np.arange(*window) + 0.5
    ordered = np.sort(np.append(times, np.inf))
    waits = ordered[np.searchsorted(ordered, arrival)] - arrival
    return np.minimum(60, waits).mean()


def opportunities(g, cfg):
    rows = schedule()
    walk = pd.read_csv(MAP / "equity_walk.csv", dtype={"site": str, "point": str})
    walk = walk[~walk.site.str.startswith("P")]
    scope = set(pd.read_csv(MAP / "existing_hotspots.csv", dtype=str).stop_id)
    opts = service_options(rows, scope, cfg)
    links = defaultdict(list)
    for r in walk.itertuples():
        links[r.site].append((r.point, r.meters))
    departures = defaultdict(list)
    for r in rows:
        for s, t, ok in zip(r["stops"], r["depart"], r["pickup"]):
            if ok and s in links:
                departures[r["route"], r["direction"], s].append(t)
    nearest = {}
    for route, direction, s in departures:
        for point, meters in links[s]:
            key = (point, route, direction)
            nearest[key] = min(nearest.get(key, np.inf), meters)
    actions = []
    impacts = []
    runs = []
    for name, records in opts.items():
        route = records[0]["route"]
        added = defaultdict(list)
        for run in records:
            for s, t in run["adds"]:
                added[route, run["direction"], s].append(t)
        best = {}
        for key, times in added.items():
            s = key[2]
            if s not in links or key not in departures:
                continue
            for period, window in cfg["windows"].items():
                before = expected_wait(departures[key], window)
                after = expected_wait(departures[key] + times, window)
                if before - after < cfg["min_wait_gain"] - 1e-8:
                    continue
                for point, meters in links[s]:
                    # Only claim improvement at the nearest reachable stop for that route and direction.
                    if meters > nearest.get((point, route, key[1]), np.inf) + 1e-6:
                        continue
                    score = (before - after, -meters)
                    if point not in best or score > best[point][0]:
                        best[point] = (
                            score,
                            dict(
                                action=name,
                                point=point,
                                site=s,
                                period=period,
                                before=before,
                                after=after,
                                meters=meters,
                                wait=before - after,
                                walk=0.0,
                                new=False,
                            ),
                        )
        if not best:
            continue
        impacts.extend(v[1] for v in best.values())
        for run in records:
            runs.append(
                dict(
                    action=name,
                    **{
                        k: v
                        for k, v in run.items()
                        if k not in ("adds", "start", "end")
                    },
                    start=clock(run["start"]),
                    end=clock(run["end"]),
                )
            )
        actions.append(
            dict(
                action=name,
                kind=records[0]["kind"],
                route=route,
                projects=1,
                minutes=sum(v["added_min"] for v in records) * cfg["recovery_factor"],
                trips=len(records),
            )
        )
    sites = pd.read_csv(EXP / "locations.csv", dtype={"site": str, "route": str})
    sw = pd.read_csv(EXP / "walks.csv", dtype={"site": str, "point": str})
    for group, sub in sites.groupby("group"):
        route = sub.route.iloc[0]
        name = f"stops-{group:02d}"
        best = {}
        for v in sub.itertuples():
            for row in sw[sw.site == v.site].itertuples():
                point = row.point
                old = nearest.get((point, route, str(v.direction_id)), 400)
                delta = old - row.meters
                if not row.new and delta < cfg["min_walk_gain"]:
                    continue
                if point not in best or delta > best[point]["walk"]:
                    best[point] = dict(
                        action=name,
                        point=point,
                        site=v.site,
                        period="weekday",
                        before=old,
                        after=row.meters,
                        meters=row.meters,
                        wait=0.0,
                        walk=max(delta, 0),
                        new=row.new,
                    )
        if not best:
            continue
        impacts.extend(best.values())
        actions.append(
            dict(
                action=name,
                kind="stops",
                route=route,
                projects=len(sub),
                minutes=sub.shape_trips.sum() * cfg["seconds_per_stop"] / 60,
                trips=0,
            )
        )
    return (
        pd.DataFrame(actions).set_index("action"),
        pd.DataFrame(impacts),
        pd.DataFrame(runs),
    )


def shape_cache(feed):
    """Store only representative polylines for the service alternatives."""
    import shapely as sh

    with zipfile.ZipFile(feed) as z:
        shapes = pd.read_csv(z.open("shapes.txt"), dtype={"shape_id": str})
    scheduled = schedule()
    ids = {r["shape"] for r in scheduled}
    geom = {
        k: list(
            sh.LineString(v[["shape_pt_lat", "shape_pt_lon"]].to_numpy())
            .simplify(0.00005)
            .coords
        )
        for k, v in shapes[shapes.shape_id.isin(ids)]
        .sort_values("shape_pt_sequence")
        .groupby("shape_id")
        if len(v) > 1
    }
    (OUT / "route_shapes.json").write_text(json.dumps(geom))


if __name__ == "__main__":
    import sys

    make_timetable(sys.argv[1])
    shape_cache(sys.argv[1])
