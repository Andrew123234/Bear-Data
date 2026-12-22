"""Select signed benefits. Plan inputs use raw changes, never post-priority scores."""

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path

import gurobipy as gp
import pandas as pd

from intervention_effects import ROOT, actions, baseline, config

OUTPUT = ROOT / "optimization"


def routes(row):
    return {r.strip() for r in row.routes.split(",") if r.strip()}


def service(row):
    return {(r, row.travel_dir) for r in routes(row)}


def templates(folder, d):
    folder.mkdir(parents=True, exist_ok=False)
    d[["stop_id", "rank_std", "routes", "travel_dir", "protected"]].assign(
        neighborhood=""
    ).to_csv(folder / "stops.csv", index=False)
    for file, fields in {
        "actions": "stop_id action merge_into verified E C R P",
        "limits": "neighborhood min max",
        "demand": "demand_id route travel_dir",
        "walk": "demand_id site_id distance_m",
        "conflicts": "stop_id_1 action_1 stop_id_2 action_2",
    }.items():
        pd.DataFrame(columns=fields.split()).to_csv(
            folder / (file + ".csv"), index=False
        )


def problem(d, cfg, folder=None):
    a = actions(d, cfg)
    keep = a[a.action == 0]
    options = a[a.eligible & a.scenario.isin(["baseline", "nominal"])]
    stops = {r.stop_id: r for r in keep.itertuples()}
    limits, coverage, conflicts = {}, {}, []
    if folder is not None:

        def read(name, required=True):
            frame = pd.read_csv(
                folder / (name + ".csv"), dtype=str, keep_default_na=False
            )
            if required and (
                frame.empty or frame.apply(lambda s: s.str.strip().eq("").any()).any()
            ):
                raise ValueError("Incomplete " + name)
            return frame

        meta = read("stops").set_index("stop_id")
        if not meta.index.is_unique or set(meta.index) != set(stops):
            raise ValueError("Mismatched stop universe")
        for row in read("limits").itertuples(index=False, name=None):
            name, low, high = row
            if name in limits or not 0 <= int(low) <= int(high):
                raise ValueError("Invalid neighborhood bounds")
            limits[name] = (
                set(meta.index[meta.neighborhood == name]),
                int(low),
                int(high),
            )
        if set(meta.neighborhood) != set(limits):
            raise ValueError("Missing neighborhood bounds")
        demand = read("demand").set_index("demand_id")
        if not demand.index.is_unique:
            raise ValueError("Duplicate demand ID")
        coverage = {g: set() for g in demand.index}
        for r in read("walk").itertuples():
            dist = float(r.distance_m)
            point = demand.loc[r.demand_id]
            if not math.isfinite(dist) or dist < 0:
                raise ValueError("Bad walking distance")
            if (point.route, point.travel_dir) in service(
                stops[r.site_id]
            ) and dist <= cfg["walk_m"]:
                coverage[r.demand_id].add(r.site_id)
        changes = read("actions", False)
        if changes.empty or not changes.verified.eq("1").all():
            raise ValueError("Verified action estimates required")
        changes["action"] = changes.action.astype(int)
        if (
            not changes.action.isin([3, 4]).all()
            or not changes.stop_id.isin(d.loc[d.in_scope, "stop_id"]).all()
        ):
            raise ValueError("Only verified in-scope actions 3 and 4 supported")
        for k in "ECRP":
            changes[k] = changes[k].astype(float)
            if not changes[k].map(math.isfinite).all():
                raise ValueError("Non-finite benefit")
        for r in changes.itertuples():
            if r.action == 3:
                if (
                    r.merge_into not in set(d.loc[d.in_scope, "stop_id"])
                    or r.merge_into == r.stop_id
                    or not service(stops[r.stop_id]) <= service(stops[r.merge_into])
                ):
                    raise ValueError("Incompatible receiver")
            elif r.merge_into:
                raise ValueError("Unexpected receiver")
        options = pd.concat([keep, changes], ignore_index=True)
        for r in read("conflicts", False).itertuples():
            conflicts.append(
                ((r.stop_id_1, int(r.action_1)), (r.stop_id_2, int(r.action_2)))
            )
    keys = [(r.stop_id, r.action) for r in options.itertuples()]
    if len(set(keys)) != len(keys) or any(
        not service(r) or not math.isfinite(r.rank_std) or r.rank_std < 0
        for r in stops.values()
    ):
        raise ValueError("Invalid actions, routes or stability")
    return dict(
        stops=stops,
        options=dict(zip(keys, options.itertuples())),
        limits=limits,
        coverage=coverage,
        conflicts=conflicts,
        mode="plan" if folder is not None else "demo",
    )


def value(row, cfg):
    return sum(getattr(row, k) * cfg["weights"][k] / cfg["scales"][k] for k in "ECRP")


def audit(p, chosen, cfg):
    """Reconstruct the operating network without using solver variables."""
    stops = p["stops"]
    if (
        Counter(i for i, a in chosen) != Counter(stops.keys())
        or not set(chosen) <= p["options"].keys()
    ):
        raise ValueError("Invalid decision set")
    active = {i for i, a in chosen if a != 3}
    projects = [i for i, a in chosen if a]
    closed = [i for i, a in chosen if a == 3]
    selected = [p["options"][key] for key in chosen]
    counts = Counter(r for i in projects for r in routes(stops[i]))
    segments = [stops[i].seg_xd_segment_id for i in projects]
    checks = dict(
        project_cap=len(projects) <= cfg["project_limit"],
        route_cap=max(counts.values(), default=0) <= cfg["route_cap"],
        stability=sum(stops[i].rank_std for i in projects)
        <= cfg["tau"] * len(projects) + 1e-7,
        protected=all(not stops[i].protected for i in closed),
        receivers=all(
            r.merge_into in active
            and service(stops[r.stop_id]) <= service(stops[r.merge_into])
            for r in selected
            if r.action == 3
        ),
        service=set.union(*(service(r) for r in stops.values()))
        == {pair for i in active for pair in service(stops[i])},
        segments=len(set(segments)) == len(segments),
        conflicts=all(not (a in chosen and b in chosen) for a, b in p["conflicts"]),
        neighborhoods=all(
            lo <= len(ids.intersection(projects)) <= hi
            for ids, lo, hi in p["limits"].values()
        ),
        sites=all(a in (0, 3, 4) for i, a in chosen),
    )
    if p["coverage"]:
        checks["coverage"] = all(bool(ids & active) for ids in p["coverage"].values())
    for k in "ECRP":
        checks[k] = (
            sum(getattr(r, k) for r in selected) >= cfg["minimum_totals"][k] - 1e-7
        )
    return checks


def solve(p, cfg, unchanged=False, iis=None):
    stops, options = p["stops"], p["options"]
    if any(
        not math.isfinite(cfg[k]) or cfg[k] < 0
        for k in ["tau", "route_cap", "project_limit", "walk_m"]
    ):
        raise ValueError("Invalid policy")
    for k in "ECRP":
        if not (0 < cfg["scales"][k] < math.inf and 0 <= cfg["weights"][k] < math.inf):
            raise ValueError("Invalid normalization or weight")
    if unchanged:
        chosen = [(i, 0) for i in stops]
        stats = dict(status="reference", gap=None, runtime_s=0)
    else:
        with gp.Env(params={"OutputFlag": 0}) as env, gp.Model("Tempe", env=env) as m:
            m.Params.OutputFlag = 0
            m.Params.MIPGap = m.Params.MIPGapAbs = 0
            x = m.addVars(list(options), vtype=gp.GRB.BINARY, name="action")
            z = {i: 1 - x[i, 0] for i in stops}
            open_site = {i: 1 - x.get((i, 3), 0) for i in stops}
            groups = defaultdict(list)
            for i, r in stops.items():
                m.addConstr(x.sum(i, "*") == 1)
                if r.protected:
                    m.addConstr(open_site[i] == 1)
                if (i, 3) in x:
                    m.addConstr(x[i, 3] <= open_site[options[i, 3].merge_into])
                for route in routes(r):
                    groups["route", route].append(z[i])
                    groups["service", route, r.travel_dir].append(open_site[i])
                groups["segment", r.seg_xd_segment_id].append(z[i])
            for key, terms in groups.items():
                total = gp.quicksum(terms)
                if key[0] == "service":
                    m.addConstr(total >= 1)
                else:
                    m.addConstr(total <= (cfg["route_cap"] if key[0] == "route" else 1))
            for ids in p["coverage"].values():
                m.addConstr(gp.quicksum(open_site[i] for i in ids) >= 1)
            for ids, lo, hi in p["limits"].values():
                total = gp.quicksum(z[i] for i in ids)
                m.addConstr(total >= lo)
                m.addConstr(total <= hi)
            for a, b in p["conflicts"]:
                m.addConstr(x[a] + x[b] <= 1)
            count = gp.quicksum(z.values())
            m.addConstr(count <= cfg["project_limit"])
            m.addConstr(
                gp.quicksum((r.rank_std - cfg["tau"]) * z[i] for i, r in stops.items())
                <= 0
            )
            for k in "ECRP":
                m.addConstr(
                    gp.quicksum(getattr(r, k) * x[key] for key, r in options.items())
                    >= cfg["minimum_totals"][k]
                )
            obj = gp.quicksum(value(r, cfg) * x[key] for key, r in options.items())
            m.setObjectiveN(obj, 0, priority=2, abstol=0)
            m.setObjectiveN(-count, 1, priority=1, abstol=0)
            m.ModelSense = gp.GRB.MAXIMIZE
            m.optimize()
            if m.Status != gp.GRB.OPTIMAL:
                if m.Status == gp.GRB.INFEASIBLE and iis:
                    m.computeIIS()
                    m.write(str(iis))
                return (
                    [],
                    dict(
                        status="infeasible" if m.Status == 3 else str(m.Status),
                        feasible=False,
                        runtime_s=m.Runtime,
                        gap=None,
                        benefit=None,
                        projects=None,
                    ),
                    {},
                )
            chosen = [key for key, var in x.items() if var.X > 0.5]
            stats = dict(status="optimal", gap=0.0, runtime_s=m.Runtime)
            assert (
                abs(obj.getValue() - sum(value(options[key], cfg) for key in chosen))
                < 1e-6
            )
    checks = audit(p, chosen, cfg)
    if not unchanged and not all(checks.values()):
        raise RuntimeError(checks)
    stats.update(
        feasible=all(checks.values()),
        projects=sum(a != 0 for i, a in chosen),
        benefit=sum(value(options[key], cfg) for key in chosen),
    )
    stats.update({k: sum(getattr(options[key], k) for key in chosen) for k in "ECRP"})
    return chosen, stats, checks


def decision_table(d, p, chosen, cfg):
    decisions = pd.DataFrame(
        [
            (i, a, p["options"][i, a].merge_into, value(p["options"][i, a], cfg))
            for i, a in chosen
        ],
        columns=["stop_id", "action", "merge_into", "benefit"],
    )
    return decisions.merge(
        d[
            [
                "stop_id",
                "stop_name",
                "routes",
                "travel_dir",
                "seg_xd_segment_id",
                "rank_std",
            ]
        ],
        on="stop_id",
        validate="1:1",
    )


def solve_equity(p, cfg, cap=None, disparity=None):
    """Maximize the minimum neighborhood share, then total access, then avoid churn."""
    from equity_network import report, audit_equity

    q = cfg["equity"]
    cap = cfg["project_limit"] if cap is None else cap
    disparity = q["max_disparity"] if disparity is None else disparity
    if cap < 0 or (disparity is not None and not 0 <= disparity <= 1):
        raise ValueError("Invalid cap or disparity")
    g = p["g"]
    old = p["old"]
    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model("equity", env=env) as m:
        m.ModelSense = gp.GRB.MAXIMIZE
        m.Params.MIPGap = m.Params.MIPGapAbs = 0
        m.Params.FeasibilityTol = 1e-9
        x = m.addVars(list(p["sites"].index), vtype=gp.GRB.BINARY, name="open")
        y = m.addVars(list(g.index), vtype=gp.GRB.BINARY, name="covered")
        floor = m.addVar(ub=1, name="minimum")
        z = {i: 1 - x[i] if i in old else x[i] for i in x}
        projects = gp.quicksum(z.values())
        m.addConstr(projects <= cap)
        route_terms = defaultdict(list)
        for i in x:
            if i not in p["changes"]:
                m.addConstr(z[i] == 0)
            elif i in old:
                m.addConstr(z[i] <= gp.quicksum(x[j] for j in p["receivers"][i]))
            for route in {s[0] for s in p["service"][i]}:
                route_terms[route].append(z[i])
        for terms in route_terms.values():
            m.addConstr(gp.quicksum(terms) <= cfg["route_cap"])
        m.addConstr(gp.quicksum((p["rank"][i] - cfg["tau"]) * z[i] for i in old) <= 0)
        for i, j in p.get("paired", []):
            m.addConstr(x[i] == x[j])
        for i, j in p["conflicts"]:
            m.addConstr(z[i] + z[j] <= 1)
        for i, j in p["short"]:
            m.addConstr(x[i] + x[j] <= 1)
        for ids in p["windows"]:
            m.addConstr(gp.quicksum(x[j] for j in ids) >= 1)
        for k, limit in [
            ("lost_boardings", "max_loss"),
            ("added_seconds", "max_seconds"),
        ]:
            m.addConstr(
                gp.quicksum(z[i] * p["effects"].loc[i, k] for i in p["changes"])
                <= q[limit]
            )
        for j, ids in p["links"].items():
            if j in p.get("external", set()):
                m.addConstr(y[j] == 1)
                continue
            m.addConstr(y[j] <= gp.quicksum(x[i] for i in ids))
            for i in ids:
                m.addConstr(y[j] >= x[i])
            if p["before"][j] and g.loc[j, "need"] > g.loc[j, "population"]:
                m.addConstr(y[j] == 1)
        ceiling = m.addVar(ub=1)
        for area, r in p["areas"].iterrows():
            count = gp.quicksum(
                z[i] for i in p["sites"].index[p["sites"].neighborhood == area]
            )
            m.addConstr(count >= r.minimum)
            m.addConstr(count <= r.maximum)
            sub = g[g.neighborhood == area]
            for k in ["population", "need"]:
                share = gp.quicksum(y[j] * w for j, w in sub[k].items()) / sub[k].sum()
                m.addConstr(
                    share
                    >= sub.loc[p["before"].reindex(sub.index), k].sum() / sub[k].sum()
                )
                if k == "need":
                    m.addConstr(share >= floor)
                    m.addConstr(share <= ceiling)
        if disparity is not None:
            m.addConstr(ceiling - floor <= disparity)
        total = gp.quicksum(y[j] * w for j, w in g.need.items()) / g.need.sum()
        runtime = 0
        for objective, tol in [(floor, q["tolerance"]), (total, 0), (-projects, None)]:
            m.setObjective(objective, gp.GRB.MAXIMIZE)
            m.optimize()
            runtime += m.Runtime
            if m.Status != gp.GRB.OPTIMAL:
                return None, dict(
                    status=(
                        "infeasible" if m.Status == gp.GRB.INFEASIBLE else str(m.Status)
                    ),
                    runtime_s=runtime,
                )
            if tol is not None:
                m.addConstr(objective >= m.ObjVal - tol)
        opened = {i for i in x if x[i].X > 0.5}
        checks = audit_equity(p, opened, cfg, cap, disparity)
        if not all(checks.values()):
            raise RuntimeError(checks)
        tab = report(p, opened)
        return opened, dict(
            status="optimal",
            runtime_s=runtime,
            gap=m.MIPGap,
            projects=len(old ^ opened),
            minimum=tab.need_after.min(),
            disparity=tab.need_after.max() - tab.need_after.min(),
            weighted=total.getValue(),
            population=(
                tab.population_after * g.groupby("neighborhood").population.sum()
            ).sum()
            / g.population.sum(),
        )


def equity_run(d, cfg, folder, output):
    from equity_network import prepare, read_inputs, report, decisions

    network = prepare(d, read_inputs(folder), cfg)
    opened, stats = solve_equity(network, cfg)
    if opened is None:
        raise SystemExit(stats)
    output.mkdir(parents=True, exist_ok=True)
    report(network, opened).to_csv(output / "equity_areas.csv")
    decisions(network, opened).to_csv(output / "equity_sites.csv", index=False)
    print(stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=["mapped", "equity", "init", "plan", "baseline", "demo"]
    )
    parser.add_argument("tau", nargs="?", type=float)
    parser.add_argument("route_cap", nargs="?", type=int)
    parser.add_argument("--project-limit", type=int)
    parser.add_argument("--inputs", type=Path, default=ROOT / "inputs")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    d, _, _ = baseline()
    cfg = config()
    if args.mode == "init":
        return templates(args.inputs, d)
    if args.mode == "plan" and (args.tau is None or args.route_cap is None):
        parser.error("plan requires TAU and ROUTE_CAP")
    cfg.update({k: v for k, v in vars(args).items() if k in cfg and v is not None})
    if args.mode == "mapped":
        from mapped_equity import run

        print(run(d, cfg, args.output / "mapped_equity")["scenarios"])
        return
    if args.mode == "equity":
        return equity_run(d, cfg, args.inputs / "equity", args.output)
    p = problem(d, cfg, args.inputs if args.mode == "plan" else None)
    args.output.mkdir(exist_ok=True, parents=True)
    chosen, stats, checks = solve(
        p, cfg, args.mode == "baseline", args.output / "infeasible.ilp"
    )
    if not chosen:
        raise SystemExit(stats)
    decision_table(d, p, chosen, cfg).to_csv(
        args.output / (args.mode + ".csv"), index=False
    )
    print(args.mode, stats, checks)


if __name__ == "__main__":
    main()
