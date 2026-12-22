"""Tempe 50-location screen and rerun. Reuses the existing equity optimizer."""

from pathlib import Path
import json, zipfile, io
from itertools import combinations
from collections import defaultdict
import numpy as np
import pandas as pd
import gurobipy as gp
import shapefile
import shapely as sh
from scipy.spatial import cKDTree
from access_helpers import local_xy
from mapped_equity import MAP, ROOT, mapped_problem, counts
from equity_network import coverage, report, audit_equity, stress_equity
from optimization import solve_equity
from intervention_effects import baseline, config

OUT = ROOT / "optimization" / "expanded_50"


def catalogue(data):
    b = pd.read_csv(MAP / "residential_blocks.csv", dtype={"id": str}).set_index("id")
    walk = pd.read_csv(MAP / "equity_walk.csv", dtype=str)
    gt = zipfile.ZipFile(data / "gtfs.zip")

    def read(name):
        return pd.read_csv(gt.open(name + ".txt"), dtype=str)

    cal = read("calendar_dates")
    day = cal[(cal.date == "20261216") & (cal.exception_type == "1")].service_id
    tr = read("trips").merge(read("routes"), on="route_id")
    tr = tr[tr.service_id.isin(day) & tr.route_type.eq("3")]
    times = read("stop_times")
    t = times[times.stop_id.isin(walk.site) & times.pickup_type.ne("1")].merge(
        tr, on="trip_id"
    )
    svc = defaultdict(set)
    for stop, route, direction in (
        t[["stop_id", "route_short_name", "direction_id"]]
        .drop_duplicates()
        .itertuples(index=False, name=None)
    ):
        svc[stop].add((route, int(direction)))
    reached = defaultdict(set)
    nearest = defaultdict(lambda: 400.0)
    for r in walk.itertuples():
        reached[r.point] |= svc[r.site]
        for route, direction in svc[r.site]:
            key = (r.point, route, direction)
            nearest[key] = min(nearest[key], float(r.meters))
    configs = []
    for name in ["screened", "singles"]:
        for v in json.loads((data / (name + ".json")).read_text()):
            sides = v["sides"]
            route = v["route"]
            if (
                len(sides) == 1
                and (route, 1 - sides[0]["direction_id"]) not in svc[v["receiver"]]
            ):
                continue
            if len(sides) == 2 and np.linalg.norm(xy(sides[0]) - xy(sides[1])) < 5:
                continue
            v["xy"] = np.array([xy(z) for z in sides])
            v["center"] = v["xy"].mean(axis=0)
            v["new"] = {k for k in v["walks"] if not b.at[k, "served"]}
            v["roundtrip"] = {
                k for k in v["walks"] if not {(route, 0), (route, 1)} <= reached[k]
            }
            v["closer"] = {
                k
                for k, walks in v["walks"].items()
                if any(
                    nearest[k, route, z["direction_id"]] - walks[idx] >= 25
                    for idx, z in enumerate(sides)
                )
            }
            v["reduced"] = sum(b.at[k, "pop20"] for k in v["closer"])
            if not v["roundtrip"] and not v["closer"]:
                continue
            v["pop"] = sum(b.at[k, "pop20"] for k in v["new"])
            v["two"] = sum(b.at[k, "pop20"] for k in v["roundtrip"])
            configs.append(v)
    return b, configs


def xy(z):
    return np.array(local_xy(z["lat"], z["lon"]))


def select(b, s):
    """Maximize unique residents in each tier, then favor lower time exposure."""
    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model(env=env) as m:
        x = m.addVars(len(s), vtype=gp.GRB.BINARY)
        m.ModelSense = gp.GRB.MAXIMIZE
        m.Params.MIPGap = 0
        m.addConstr(gp.quicksum(len(v["sides"]) * x[i] for i, v in enumerate(s)) == 50)
        for route in sorted(set(v["route"] for v in s)):
            m.addConstr(
                gp.quicksum(
                    len(v["sides"]) * x[i]
                    for i, v in enumerate(s)
                    if v["route"] == route
                )
                <= 8
            )
        for i, j in cKDTree([v["center"] for v in s]).query_pairs(600):
            v, w = s[i], s[j]
            if (
                np.linalg.norm(v["center"] - w["center"]) < 300
                or np.min(np.linalg.norm(v["xy"][:, None] - w["xy"][None, :], axis=2))
                < 200
            ):
                m.addConstr(x[i] + x[j] <= 1)
        for tier, key in enumerate(["new", "roundtrip", "closer"]):
            options = defaultdict(list)
            for i, v in enumerate(s):
                for k in v[key]:
                    options[k].append(x[i])
            y = m.addVars(list(options), vtype=gp.GRB.BINARY)
            for k, terms in options.items():
                m.addConstr(y[k] <= gp.quicksum(terms))
            m.setObjectiveN(
                gp.quicksum(b.at[k, "pop20"] * y[k] for k in options),
                tier,
                priority=4 - tier,
                abstol=0,
            )
        m.setObjectiveN(
            -gp.quicksum(
                sum(z["shape_trips"] for z in v["sides"]) * x[i]
                for i, v in enumerate(s)
            ),
            3,
            priority=1,
        )
        m.optimize()
        if m.Status != 2:
            raise ValueError(m.Status)
        return sorted(
            [v for i, v in enumerate(s) if x[i].X > 0.5],
            key=lambda v: (-v["pop"], -v["two"], -v["reduced"], v["route"]),
        )


def geography(data):
    z = zipfile.ZipFile(data / "blocks.zip")
    reader = shapefile.Reader(
        **{
            e: io.BytesIO(z.read("tl_2020_04_tabblock20." + e))
            for e in ["dbf", "shp", "shx"]
        }
    )
    polys = []
    names = []
    for rec in reader.iterShapeRecords(bbox=[-112.0, 33.30, -111.86, 33.47]):
        polys.append(sh.geometry.shape(rec.shape.__geo_interface__))
        names.append(rec.record.GEOID20[:12])
    tree = sh.STRtree(polys)

    def area(z):
        return names[
            tree.query(sh.Point(z["lon"], z["lat"]), predicate="intersects")[0]
        ]

    return area


def build(data):
    b, s = catalogue(data)
    selected = select(b, s)
    area = geography(data)
    names = []
    roads = []
    for name, h, pts in json.loads((data / "named.json").read_text()):
        if (
            h
            in (
                "primary",
                "secondary",
                "tertiary",
                "residential",
                "unclassified",
                "living_street",
            )
            and len(pts) > 1
        ):
            names.append(name)
            roads.append(sh.LineString([local_xy(lat, lon) for lon, lat in pts]))
    tree = sh.STRtree(roads)
    sites = []
    walks = []
    for number, v in enumerate(selected, 1):
        pt = sh.Point(v["center"])
        nearby = sorted(
            tree.query(pt, predicate="dwithin", distance=240),
            key=lambda i: pt.distance(roads[i]),
        )
        label = " / ".join(list(dict.fromkeys(names[i] for i in nearby))[:2])
        for index, z in enumerate(v["sides"]):
            site = f"X{number:02d}-{z['direction_id']}"
            sites.append(
                dict(
                    site=site,
                    group=number,
                    route=v["route"],
                    nearby_streets=label,
                    **z,
                    block_group=area(z),
                    return_stop=v.get(
                        "receiver", f"X{number:02d}-{1-z['direction_id']}"
                    ),
                    between_sides_m=v["between_sides_m"],
                    new_residents_group=v["pop"],
                    two_way_gain_group=v["two"],
                    closer_group=v["reduced"],
                    status="Network screen only • verify curb, safety and operations",
                )
            )
            for k, dist in v["walks"].items():
                walks.append(
                    dict(
                        site=site,
                        point=k,
                        meters=dist[index],
                        opposite_m=dist[1 - index],
                        new=k in v["new"],
                        roundtrip=k in v["roundtrip"],
                        closer=k in v["closer"],
                    )
                )
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(sites).to_csv(OUT / "locations.csv", index=False, float_format="%.7f")
    pd.DataFrame(walks).to_csv(OUT / "walks.csv", index=False, float_format="%.5f")
    lines = json.loads((data / "expanded_shapes.json").read_text())
    (OUT / "routes.json").write_text(
        json.dumps({v["route"]: lines[v["route"]] for v in selected})
    )


def problem50(d, cfg):
    p = mapped_problem(d, cfg)
    old = p["old"]
    c = pd.read_csv(
        OUT / "locations.csv",
        dtype={
            "site": str,
            "route": str,
            "block_group": str,
            "return_stop": str,
            "shape_id": str,
        },
    ).set_index("site")
    w = pd.read_csv(OUT / "walks.csv", dtype={"point": str})
    assert len(c) == 50 and c.index.is_unique and not c.duplicated(["lat", "lon"]).any()
    assert (
        c.spacing_m.min() >= 200
        and c.between_sides_m.max() <= 260
        and c.route_offset_m.max() <= 23
    )
    assert w[["meters", "opposite_m"]].max().max() <= 400 and set(c.index) == set(
        w.site
    )
    assert c.groupby("route").size().max() <= cfg["route_cap"]
    arr = np.column_stack(local_xy(c.lat, c.lon))
    for i, j in combinations(range(len(c)), 2):
        if c.group.iloc[i] != c.group.iloc[j]:
            assert np.linalg.norm(arr[i] - arr[j]) >= 200
    pairs = [tuple(group.index) for _, group in c.groupby("group") if len(group) == 2]
    links = {j: s & old for j, s in p["links"].items()}
    for row in w.itertuples():
        links[row.point].add(row.site)
    for i, j in pairs:
        assert all((i in s) == (j in s) for s in links.values())
    service = {i: p["service"][i] for i in old}
    service.update({i: {(r.route, str(r.direction_id))} for i, r in c.iterrows()})
    sites = pd.concat(
        [
            p["sites"].loc[sorted(old)],
            c.rename(
                columns={
                    "block_group": "neighborhood",
                    "nearby_streets": "name",
                    "route": "routes",
                }
            )[["neighborhood", "name", "lat", "lon", "routes"]],
        ]
    )
    p.update(
        links=links,
        sites=sites,
        paired=pairs,
        c=c,
        changes=set(c.index),
        service=service,
        effects=pd.DataFrame(
            dict(
                added_seconds=c.shape_trips
                * cfg["mapped"]["seconds_per_scheduled_trip"],
                lost_boardings=0,
            )
        ),
    )
    assert coverage(p, old).equals(p["before"])
    return p, w


def evaluate():
    cfg = config()
    d, _, _ = baseline()
    p, w = problem50(d, cfg)
    c = p["c"]
    old = p["old"]
    g = p["g"]

    def allowance(minutes):
        return {**cfg, "equity": {**cfg["equity"], "max_seconds": minutes * 60}}

    alt = allowance(cfg["mapped"]["alternative_seconds"] / 60)
    total_seconds = p["effects"].added_seconds.sum()
    wide = allowance(total_seconds / 60)
    strict, st = solve_equity(p, cfg)
    trial, tt = solve_equity(p, alt)
    limited, lt = solve_equity(p, wide)
    assert strict == old and trial is not None and limited is not None
    plans = {
        "unchanged": old,
        "strict": strict,
        "30_min": trial,
        "access_only": limited,
        "all_50": old | set(c.index),
    }
    summary = []
    audits = {}
    areas = []
    stresses = []
    for name, opened in plans.items():
        chosen = opened - old
        v = counts(p, opened)
        gain = coverage(p, opened) & ~p["before"]
        v["gain"] = g.loc[gain, "population"].sum()
        v["groups_improved"] = g.loc[gain, "neighborhood"].nunique()
        v["zero_groups"] = (report(p, opened).need_after == 0).sum()
        used = w[w.site.isin(chosen)]
        for k in ["roundtrip", "closer", "new"]:
            v[k] = g.loc[used.loc[used[k], "point"].unique(), "population"].sum()
        assert v["new"] == v["gain"]
        summary.append(dict(scenario=name, **v))
        checks = audit_equity(p, opened, alt, 50, None)
        checks["time_strict"] = v["minutes"] == 0
        checks["time_30min"] = checks.pop("time")
        checks["no_closure"] = old <= opened
        assert all(ok for key, ok in checks.items() if not key.startswith("time"))
        audits[name] = checks
        area = report(p, opened)
        area["population"] = g.groupby("neighborhood").population.sum()
        area["gained"] = (
            g.loc[gain]
            .groupby("neighborhood")
            .population.sum()
            .reindex(area.index, fill_value=0)
        )
        extra = p["sites"].loc[sorted(old)].neighborhood.value_counts()
        for key in set(extra.index) - set(area.index):
            area.loc[key, ["retained", "added", "removed", "population", "gained"]] = [
                extra[key],
                0,
                0,
                0,
                0,
            ]
        assert area.retained.sum() == len(old) and area.added.sum() == len(chosen)
        areas.append(area.rename_axis("block_group").assign(scenario=name))
        stress = stress_equity(p, opened, alt)
        for col in [
            "weighted_gain",
            "after_population",
            "after_need",
            "after_minimum",
            "after_gap",
            "added_seconds",
            "lost_boardings",
        ]:
            x = stress[col]
            stresses.append(
                dict(
                    scenario=name,
                    measure=col,
                    mean=x.mean(),
                    median=x.median(),
                    p05=x.quantile(0.05),
                    p95=x.quantile(0.95),
                    worst=(
                        x.max()
                        if col in ("added_seconds", "after_gap", "lost_boardings")
                        else x.min()
                    ),
                    violation_30m=stress.added_seconds_violation.mean(),
                    population_loss=stress.population_loss.mean(),
                    need_loss=stress.need_loss.mean(),
                )
            )
    curves = []
    # Evaluate every cap from zero through the full 50-site candidate library.
    # Some consecutive caps produce the same portfolio because paired stops must
    # be added together; retaining those rows makes the plateau explicit.
    for label, settings in [("30_min", alt), ("access_only", wide)]:
        for cap in range(51):
            solution, status = solve_equity(p, settings, cap)
            curves.append(
                dict(
                    policy=label,
                    cap=cap,
                    **status,
                    gain=counts(p, solution)["residents"] - summary[0]["residents"],
                )
            )
    _, gap = solve_equity(p, wide, disparity=cfg["equity"]["disparity_test"])
    sites = p["sites"].copy()
    for name, opened in plans.items():
        sites[name] = [
            "retain" if i in old else "add" if i in opened else "do not open"
            for i in sites.index
        ]
    sites["reason"] = np.where(
        sites.index.isin(old),
        "Keep existing service • no verified closure effects",
        np.where(
            sites.index.isin(limited),
            "New 400 m access",
            "Route access or shorter walking option only",
        ),
    )
    sites["site_status"] = np.where(
        sites.index.isin(old), "existing", "field review pending"
    )
    sites = sites.join(
        c[["group", "direction_id", "return_stop", "new_residents_group"]]
    )
    tables = {
        "scenarios": pd.DataFrame(summary).set_index("scenario"),
        "decisions": sites,
        "areas": pd.concat(areas),
        "checks": pd.DataFrame(audits),
        "simulation": pd.DataFrame(stresses).set_index("scenario"),
        "sensitivity": pd.DataFrame(curves).set_index("policy"),
        "solver": pd.DataFrame(
            [st, tt, lt, gap],
            index=["strict", "30_min", "access_only", "disparity_test"],
        ),
    }
    tables["shortlist"] = c.join(sites[list(plans) + ["reason"]])
    for key, table in tables.items():
        table.to_csv(OUT / (key + ".csv"))
    # Build the accompanying reliability and consolidation screen from this
    # freshly written 50-site shortlist. These are field-review outputs, not
    # additional solver decisions or automatic closures.
    from consolidation_screen import run as consolidation_screen
    from congestion_aware_interventions import run as congestion_interventions

    consolidation_screen()
    congestion_interventions()
    return tables


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        build(Path(sys.argv[1]))
    print(evaluate()["scenarios"].to_string())
