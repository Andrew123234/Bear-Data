"""Prepare independently verified network inputs, plus a separate proximity screen."""

from itertools import combinations
import numpy as np
import pandas as pd

SCHEMA = {
    "areas": "neighborhood minimum maximum",
    "existing": "site neighborhood",
    "candidates": "site neighborhood lat lon accessible feasible",
    "service": "site route direction pattern chainage_m",
    "demand": "point neighborhood lat lon population zero_vehicle_share low_income_share",
    "needs": "point route direction",
    "walk": "point site meters",
    "transfers": "origin receiver meters",
    "effects": "site lost_boardings added_seconds",
    "conflicts": "first second",
    "sources": "dataset evidence",
}


def missing(folder):
    return [name for name in SCHEMA if not (folder / (name + ".csv")).is_file()]


def read_inputs(folder):
    absent = missing(folder)
    if absent:
        raise FileNotFoundError("Missing equity inputs: " + ", ".join(absent))
    tables = {}
    for name, fields in SCHEMA.items():
        t = pd.read_csv(folder / (name + ".csv"), dtype=str, keep_default_na=False)
        t = t[fields.split()].apply(lambda col: col.str.strip())
        if (t == "").any().any() or t.duplicated().any():
            raise ValueError("Blank or duplicate records in " + name)
        tables[name] = t
    evidence = tables["sources"].set_index("dataset", verify_integrity=True)
    if set(SCHEMA) - {"sources"} - set(evidence.index):
        raise ValueError("Document all input sources")
    return tables


def distance(lat, lon, lat2, lon2):
    a, b, c, d = map(np.radians, (lat, lon, lat2, lon2))
    return 12742000 * np.arcsin(
        np.sqrt(
            np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2
        )
    )


def screen(d, cfg):
    """A short straight-line distance cannot establish pedestrian feasibility."""
    f = d[d.in_scope].copy().reset_index(drop=True)
    service = [set(map(str.strip, r.split(","))) for r in f.routes]
    lat, lon = f.stop_lat.to_numpy(), f.stop_lon.to_numpy()
    dist = distance(lat[:, None], lon[:, None], lat, lon)
    np.fill_diagonal(dist, np.inf)
    direction = f.travel_dir.to_numpy()
    rows = []
    for i, r in enumerate(f.itertuples()):
        j = next(
            (
                j
                for j in dist[i].argsort()
                if dist[i, j] <= cfg["equity"]["transfer_m"]
                and direction[i] == direction[j]
                and service[i] <= service[j]
            ),
            None,
        )
        rows.append(
            dict(
                stop_id=r.stop_id,
                alternative=None if j is None else f.stop_id[j],
                straight_m=None if j is None else dist[i, j],
                screened=j is not None and not r.protected,
            )
        )
    out = d[
        [
            "stop_id",
            "stop_name",
            "stop_lat",
            "stop_lon",
            "GEOID",
            "score_equity_access",
            "in_scope",
            "protected",
        ]
    ].merge(pd.DataFrame(rows), how="left", validate="1:1")
    out["action"] = "retain"
    out["neighborhood"] = "unverified"
    out["reason"] = np.select(
        [~out.in_scope, out.protected, out.alternative.isna()],
        ["outside fixed bus scope", "protected", "no compatible stop in radius"],
        default="verify route, walk and demand before considering change",
    )
    out["status"] = "unchanged reference only"
    out["access_change"] = 0
    return out


def prepare(d, tables, cfg):
    """Use verified, linear-referenced route patterns and pedestrian paths."""
    q = cfg["equity"]
    t = {k: v.copy() for k, v in tables.items()}
    for key, cols in dict(
        areas="minimum maximum",
        candidates="lat lon accessible feasible",
        demand="population lat lon zero_vehicle_share low_income_share",
        walk="meters",
        transfers="meters",
        service="chainage_m",
        effects="lost_boardings added_seconds",
    ).items():
        for col in cols.split():
            v = t[key][col] = pd.to_numeric(t[key][col])
            if not np.isfinite(v).all() or (
                col not in ["added_seconds", "lat", "lon"] and (v < 0).any()
            ):
                raise ValueError(col)

    def indexed(name, key="site"):
        if not t[name][key].is_unique:
            raise ValueError("Duplicate IDs in " + name)
        return t[name].set_index(key)

    areas = indexed("areas", "neighborhood")
    g = indexed("demand", "point")
    old = indexed("existing")
    new = indexed("candidates")
    effects = indexed("effects")
    fixed = d[d.in_scope].set_index("stop_id")
    if (
        not fixed.index.is_unique
        or set(old.index) != set(fixed.index)
        or set(new.index) & set(d.stop_id)
    ):
        raise ValueError("Existing and candidate IDs must match scope and be disjoint")
    old["lat"] = fixed.stop_lat
    old["lon"] = fixed.stop_lon
    sites = pd.concat([old, new])
    if (
        not len(areas)
        or set(g.neighborhood) != set(areas.index)
        or not set(sites.neighborhood) <= set(areas.index)
        or (areas.minimum > areas.maximum).any()
        or (g.population <= 0).any()
        or (g[["zero_vehicle_share", "low_income_share"]] > 1).any().any()
        or not new[["accessible", "feasible"]].isin([0, 1]).all().all()
    ):
        raise ValueError("Invalid geography, demand or bounds")
    for frame in [g, sites]:
        if not (frame.lat.between(-90, 90) & frame.lon.between(-180, 180)).all():
            raise ValueError("Bad coordinates")
    a, b = q["need_weights"]
    g["need"] = g.population * (1 + a * g.zero_vehicle_share + b * g.low_income_share)
    service = {i: set() for i in sites.index}
    for r in t["service"].itertuples():
        service[r.site].add((r.route, r.direction, r.pattern))
    if any(not v for v in service.values()):
        raise ValueError("Missing route geometry")
    for i, r in fixed.iterrows():
        if {x[0] for x in service[i]} != set(map(str.strip, r.routes.split(","))):
            raise ValueError("Route mismatch at " + i)
    needs = {i: set() for i in g.index}
    for r in t["needs"].itertuples():
        needs[r.point].add((r.route, r.direction))
    if not all(needs.values()):
        raise ValueError("Missing service requirements")
    links = {i: set() for i in g.index}
    for r in t["walk"].itertuples():
        pairs = {(route, direction) for route, direction, _ in service[r.site]}
        if r.meters <= q["walk_m"] and pairs & needs[r.point]:
            links[r.point].add(r.site)
    original = set(old.index)
    before = pd.Series({i: bool(v & original) for i, v in links.items()})
    uncovered = set(g.loc[~before, "neighborhood"])
    candidates = {
        i
        for i, r in new.iterrows()
        if r.feasible
        and r.accessible
        and r.neighborhood in uncovered
        and any(i in links[j] for j in g.index if not before[j])
    }
    receivers = {i: set() for i in original}
    for r in t["transfers"].itertuples():
        if (
            r.origin not in original
            or r.receiver not in original
            or r.origin == r.receiver
        ):
            raise ValueError("Invalid receiver")
        if r.meters <= q["transfer_m"] and service[r.origin] <= service[r.receiver]:
            receivers[r.origin].add(r.receiver)
    # Preserve endpoints and prevent new long gaps, even for simultaneous closures.
    short, windows, ends = [], [], set()
    for _, line in t["service"].groupby(["route", "direction", "pattern"]):
        line = line.sort_values("chainage_m")
        if not line.site.is_unique:
            raise ValueError("Split loops into ordered patterns")
        base = line[line.site.isin(original)]
        if (
            base.empty
            or line.chainage_m.min() < base.chainage_m.min()
            or line.chainage_m.max() > base.chainage_m.max()
        ):
            raise ValueError("Candidates must lie on existing route patterns")
        ends.update([base.site.iloc[0], base.site.iloc[-1]])
        for u, v in combinations(line.itertuples(), 2):
            if (
                v.chainage_m - u.chainage_m < q["spacing_m"]
                and {u.site, v.site} - original
            ):
                short.append((u.site, v.site))
        for start in line.chainage_m.unique():
            group = set(
                line.loc[
                    line.chainage_m.between(
                        start, start + q["max_gap_m"], inclusive="right"
                    ),
                    "site",
                ]
            )
            if group & original:
                windows.append(group)
    removable = {
        i for i in original - ends if receivers[i] and not fixed.loc[i, "protected"]
    }
    if not set(effects.index) <= set(sites.index):
        raise ValueError("Unknown effects")
    changes = (removable | candidates) & set(effects.index)
    conflicts = list(t["conflicts"].itertuples(index=False, name=None))
    if any(u not in service or v not in service for u, v in conflicts):
        raise ValueError("Unknown conflict site")
    return dict(
        g=g,
        sites=sites,
        areas=areas,
        old=original,
        links=links,
        before=before,
        changes=changes,
        receivers=receivers,
        service=service,
        short=short,
        windows=windows,
        conflicts=conflicts,
        effects=effects,
        rank=fixed.rank_std.to_dict(),
    )


def coverage(p, opened):
    return pd.Series(
        {
            i: (i in p.get("external", set()) or bool(s & opened))
            for i, s in p["links"].items()
        }
    )


def report(p, opened):
    g = p["g"]
    result = {}
    for k in ["population", "need"]:
        for label, served in [("before", p["before"]), ("after", coverage(p, opened))]:
            result[k + "_" + label] = (g[k] * served).groupby(g.neighborhood).sum() / g[
                k
            ].groupby(g.neighborhood).sum()
    for action, ids in [
        ("added", opened - p["old"]),
        ("removed", p["old"] - opened),
        ("retained", opened & p["old"]),
    ]:
        result[action] = (
            p["sites"]
            .loc[sorted(ids), "neighborhood"]
            .value_counts()
            .reindex(p["areas"].index, fill_value=0)
        )
    return pd.DataFrame(result)


def decisions(p, opened):
    g = p["g"]
    rows = []
    for i in sorted(opened | p["old"]):
        s = p["sites"].loc[i]
        action = (
            "retain" if i in opened & p["old"] else "add" if i in opened else "remove"
        )
        impact = sum(
            g.loc[j, "population"]
            for j, sites in p["links"].items()
            if i in sites and not (sites & (opened - {i}))
        )
        if action == "remove":
            impact = -impact
        rows.append(
            dict(
                site=i,
                action=action,
                lat=s.lat,
                lon=s.lon,
                neighborhood=s.neighborhood,
                reason={
                    "retain": "preserve existing service",
                    "add": "expand compatible access",
                    "remove": "compatible receiver retained under portfolio constraints",
                }[action],
                marginal_population=impact,
                status="modeled, field review required",
            )
        )
    return pd.DataFrame(rows)


def audit_equity(p, opened, cfg, cap, disparity):
    q = cfg["equity"]
    old = p["old"]
    changed = old ^ opened
    g = p["g"]
    area = report(p, opened)
    counts = area.added + area.removed
    routes = [{s[0] for s in p["service"][i]} for i in changed]
    costs = p["effects"].loc[sorted(changed)].sum()
    return dict(
        paired=all((i in opened) == (j in opened) for i, j in p.get("paired", [])),
        eligible=changed <= p["changes"],
        cap=len(changed) <= cap,
        route=all(
            sum(r in group for group in routes) <= cfg["route_cap"]
            for r in set().union(*routes)
        ),
        continuity=all(p["receivers"][i] & opened for i in old - opened),
        bounds=bool(
            counts.between(
                p["areas"].minimum.reindex(counts.index),
                p["areas"].maximum.reindex(counts.index),
            ).all()
        ),
        stability=sum(p["rank"][i] - cfg["tau"] for i in old - opened) <= 1e-7,
        conflicts=all(not {i, j} <= changed for i, j in p["conflicts"]),
        spacing=all(not {i, j} <= opened for i, j in p["short"])
        and all(group & opened for group in p["windows"]),
        population=bool((area.population_after >= area.population_before - 1e-8).all()),
        need=bool((area.need_after >= area.need_before - 1e-8).all()),
        dependent=not (
            p["before"] & (g.need > g.population) & ~coverage(p, opened)
        ).any(),
        disparity=disparity is None
        or area.need_after.max() - area.need_after.min() <= disparity + 1e-8,
        loss=costs.lost_boardings <= q["max_loss"] + 1e-8,
        time=costs.added_seconds <= q["max_seconds"] + 1e-8,
    )


def stress_equity(p, opened, cfg):
    """Fixed plan. Shared neighborhood demand shifts and common operational shocks."""
    q = cfg["equity"]
    rng = np.random.default_rng(cfg["seed"])
    n = cfg["draws"]

    def shocks(width):
        return rng.uniform(
            1 - q["stress_fraction"], 1 + q["stress_fraction"], (n, width)
        )

    g = p["g"]
    served = coverage(p, opened).to_numpy()
    before = p["before"].to_numpy()
    ratios = (
        0.5 * shocks(len(g))
        + 0.5 * shocks(len(p["areas"]))[:, pd.factorize(g.neighborhood)[0]]
    )
    result = {}
    floors = {}
    for key in ["population", "need"]:
        weights = ratios * g[key].to_numpy()
        for label, mask in [("before", before), ("after", served)]:
            result[label + "_" + key] = (weights @ mask) / weights.sum(axis=1)
            floors[label] = np.array(
                [
                    (weights[:, ids] @ mask[ids]) / weights[:, ids].sum(axis=1)
                    for ids in g.groupby("neighborhood").indices.values()
                ]
            )
            if key == "need":
                result[label + "_minimum"] = floors[label].min(axis=0)
                result[label + "_gap"] = np.ptp(floors[label], axis=0)
        result[key + "_loss"] = (floors["after"] < floors["before"] - 1e-8).any(axis=0)
    effects = p["effects"].loc[sorted(p["old"] ^ opened)]
    for k, limit in [("lost_boardings", "max_loss"), ("added_seconds", "max_seconds")]:
        result[k] = (0.5 * shocks(1) + 0.5 * shocks(len(effects))) @ effects[
            k
        ].to_numpy()
        result[k + "_violation"] = result[k] > q[limit] + 1e-8
    result["weighted_gain"] = result["after_need"] - result["before_need"]
    if q["max_disparity"] is not None:
        result["gap_violation"] = result["after_gap"] > q["max_disparity"] + 1e-8
    return pd.DataFrame(result)
