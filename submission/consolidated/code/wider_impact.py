"""Maximize demand-weighted access, scheduled wait relief, reach and shorter walks."""

import json
import numpy as np
import pandas as pd
import gurobipy as gp
from intervention_effects import baseline, config, REVISION
from mapped_equity import mapped_problem
from wider_service import opportunities, settings, OUT, EXP

MODELS = {
    "M1 additions": ["stops"],
    "M2 protected siting": ["stops"],
    "M3 longer service": ["extend", "circulator"],
    "M4 frequency": ["frequency"],
    "M5 combined": ["stops", "frequency", "circulator", "extend"],
}


def inputs():
    d, _, _ = baseline()
    cfg = config()
    network = mapped_problem(d, cfg)
    g = network["g"].copy()
    g["served"] = network["before"]
    policy = settings()
    weights = json.loads((REVISION / "final_weights.json").read_text())[
        "objective_weights"
    ]
    a, v, runs = opportunities(g, policy)
    # Population shares represent opportunity, not ridership forecasts.
    pop = g.population / g.population.sum()
    need = g.need / g.need.sum()
    strength = np.minimum(1, v.wait / policy["wait_scale"])
    decay = np.exp2(-v.meters / policy["walk_half_distance"])
    closer = np.minimum(1, v.walk / policy["walk_scale"])
    access = np.where(
        v.new,
        decay,
        np.where(
            v.wait > 0,
            decay * strength,
            decay - np.exp2(-(v.meters + v.walk) / policy["walk_half_distance"]),
        ),
    )
    v["E"] = access * v.point.map(need)
    v["C"] = strength * v.point.map(pop)
    v["R"] = v.point.map(pop)
    v["P"] = closer * v.point.map(pop)
    v["value"] = sum(
        v[k] * weights[w]
        for k, w in zip(
            "ECRP",
            [
                "equity_access",
                "congestion_reliability",
                "ridership_impact",
                "placement_efficiency",
            ],
        )
    )
    assert not v.duplicated(["point", "action"]).any() and v.value.gt(0).all()
    assert not g.loc[v.loc[v.new, "point"], "served"].any()
    return g, a, v, runs, cfg, policy


def solve(data, model, limit=None, target=None):
    g, a, v, _, cfg, policy = data
    a = a[a.kind.isin(MODELS[model])]
    v = v[v.action.isin(a.index)]
    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model(env=env) as m:
        m.Params.MIPGap = m.Params.MIPGapAbs = 0
        m.ModelSense = gp.GRB.MAXIMIZE
        x = m.addVars(list(a.index), vtype=gp.GRB.BINARY)
        # Select one best qualifying improvement per populated point. Conditional
        # on x these continuous assignment constraints have integral optima.
        z = m.addVars(list(v.index), ub=1)
        for i, k in v.action.items():
            m.addConstr(z[i] <= x[k])
        for _, ids in v.groupby("point").groups.items():
            m.addConstr(gp.quicksum(z[i] for i in ids) <= 1)
        cost = gp.quicksum(x[k] * c for k, c in a.minutes.items())
        count = gp.quicksum(x[k] * c for k, c in a.projects.items())
        m.addConstr(count <= cfg["project_limit"])
        if limit is not None:
            m.addConstr(cost <= limit)
        for route, group in a.groupby("route"):
            m.addConstr(
                gp.quicksum(x[k] * row.projects for k, row in group.iterrows())
                <= cfg["route_cap"]
            )
            # Do not silently mix altered stop patterns with trips costed on the original pattern.
            timetable = gp.quicksum(x[k] for k in group.index[group.kind != "stops"])
            m.addConstr(timetable <= 1)
            for k in group.index[group.kind == "stops"]:
                m.addConstr(x[k] + timetable <= 1)
        if model in ["M1 additions", "M2 protected siting", "M5 combined"] and (
            limit is None or limit >= 30
        ):
            for k in policy["preserve_access"]:
                m.addConstr(x[k] == 1)
        objective = gp.quicksum(z[i] * w * 10000 for i, w in v.value.items())
        if target is not None:
            m.addConstr(gp.quicksum(z[i] * r for i, r in v.R.items()) >= target / 100)
            m.setObjectiveN(-cost, 0, priority=3, abstol=0)
        m.setObjectiveN(objective, 1, priority=2, abstol=0)
        m.setObjectiveN(-cost, 2, priority=1, abstol=0)
        m.optimize()
        if m.Status == gp.GRB.INFEASIBLE:
            return None
        if m.Status != gp.GRB.OPTIMAL:
            raise RuntimeError(m.Status)
        selected = [k for k in x if x[k].X > 0.5]
        result = evaluate(data, selected)
        assert abs(result["score"] * 100 - objective.getValue()) < 1e-4
        assert limit is None or result["bus_minutes"] <= limit + 1e-6
        assert target is None or result["reach_pct"] >= target - 1e-6
        return selected


def best(v):
    return v.sort_values(["value", "action"], ascending=[False, True]).drop_duplicates(
        "point"
    )


def evaluate(data, selected):
    g, a, v, _, cfg, policy = data
    actions = a.loc[selected]
    assert actions.projects.sum() <= cfg["project_limit"]
    for _, group in actions.groupby("route"):
        assert group.projects.sum() <= cfg["route_cap"]
        assert group.kind.eq("stops").all() or len(group) == 1
    links = v[v.action.isin(selected)]
    h = best(links)

    def population(mask):
        return g.loc[links.loc[mask, "point"].unique(), "population"].sum()

    reach = g.loc[h.point, "population"].sum()
    touched = g.loc[h.point, "neighborhood"].nunique()
    new = population(links.new)
    return dict(
        projects=actions.projects.sum(),
        added_stops=actions.loc[actions.kind == "stops", "projects"].sum(),
        added_trips=actions.loc[
            actions.kind.isin(["circulator", "frequency"]), "trips"
        ].sum(),
        extended_trips=actions.loc[actions.kind == "extend", "trips"].sum(),
        bus_minutes=actions.minutes.sum(),
        new_access=new,
        walk_improved=population(links.walk >= policy["min_walk_gain"]),
        wait_improved=population(links.wait >= policy["min_wait_gain"] - 1e-8),
        potential_reach=reach,
        reach_pct=100 * reach / g.population.sum(),
        block_groups=touched,
        coverage_pct=100 * (g.population[g.served].sum() + new) / g.population.sum(),
        score=100 * h.value.sum(),
        **{k: 100 * h[k].sum() for k in "ECRP"},
    )


def analysis(data):
    g, a, v, runs, cfg, policy = data
    results = []
    plans = {}
    for model in MODELS:
        for cap in policy["minutes"]:
            keys = solve(data, model, cap)
            if keys is None:
                raise RuntimeError((model, cap))
            plans[model, cap] = keys
            results.append(
                dict(
                    model=model,
                    cap=cap,
                    **evaluate(data, keys),
                    actions=" | ".join(keys),
                )
            )
    goals = []
    for goal in policy["targets"]:
        keys = solve(data, "M5 combined", target=goal)
        goals.append(
            dict(
                target_pct=goal,
                status="infeasible" if keys is None else "optimal",
                **({} if keys is None else evaluate(data, keys)),
                actions=" | ".join(keys or []),
            )
        )
    return pd.DataFrame(results), pd.DataFrame(goals), plans


def exposure(data, keys):
    g, a, v, *_ = data
    sub = v[v.action.isin(keys)]
    h = best(sub).set_index("point")
    point = g[["lat", "lon", "population", "neighborhood", "served", "need"]].join(
        h[["action", "site", "period", "before", "after", "wait", "walk"]]
    )
    point["qualifies"] = point.action.notna()
    point["first_access"] = point.index.isin(sub[sub.new].point)
    point["wait_gain"] = point.index.isin(sub[sub.wait > 0].point)
    point["walk_gain"] = point.index.isin(
        sub[sub.walk >= data[-1]["min_walk_gain"]].point
    )
    point["served_after"] = point.served | point.first_access
    assert not (point.first_access & point.served).any()
    assert point.index.is_unique
    return point


def stress(data, keys):
    """Shared city and action shocks, on fixed decisions and a fixed demand geography."""
    g, a, v, _, cfg, policy = data
    rng = np.random.default_rng(cfg["seed"])
    n = cfg["draws"]
    h = v[v.action.isin(keys)]
    # Hold the block weights fixed. Vary realized wait improvement and time costs.
    frac = cfg["equity"]["stress_fraction"]
    common = rng.uniform(-frac, frac, (n, 1))
    local = rng.uniform(-frac, frac, (n, len(keys)))
    multiplier = 1 + (common + local) / 2
    minutes = multiplier @ a.loc[keys, "minutes"].to_numpy()
    reach = np.zeros(n)
    for point, rows in h.groupby("point"):
        included = np.zeros(n, bool)
        for r in rows.itertuples():
            if r.new or r.walk >= policy["min_walk_gain"]:
                included[:] = True
            else:
                included |= (
                    2 - multiplier[:, keys.index(r.action)]
                ) * r.wait >= policy["min_wait_gain"]
        reach += g.at[point, "population"] * included
    return dict(
        p05_minutes=np.percentile(minutes, 5),
        median_minutes=np.median(minutes),
        p95_minutes=np.percentile(minutes, 95),
        over_cap=(minutes > policy["primary_minutes"]).mean(),
        p05_reach=np.percentile(reach, 5),
        median_reach=np.median(reach),
        p95_reach=np.percentile(reach, 95),
    )


def run():
    data = inputs()
    g, a, v, runs, cfg, policy = data
    models, goals, plans = analysis(data)
    budget = policy["primary_minutes"]
    conservative = budget / (1 + cfg["equity"]["stress_fraction"])
    keys = solve(data, "M5 combined", conservative)
    point = exposure(data, keys)
    chosen = evaluate(data, keys)
    assert point.loc[point.qualifies, "population"].sum() == chosen["potential_reach"]
    assert point.loc[point.first_access, "population"].sum() == chosen["new_access"]
    original = plans["M5 combined", budget]
    robust = pd.DataFrame(
        [
            dict(plan=label, **evaluate(data, k), **stress(data, k))
            for label, k in [("full allowance", original), ("with reserve", keys)]
        ]
    )
    thresholds = []
    for time, distance in [(2, 100), (3, 150), (5, 200)]:
        r = v[v.action.isin(keys) & (v.new | v.wait.ge(time) | v.walk.ge(distance))]
        ids = r.point.unique()
        thresholds.append(
            dict(
                min_wait=time,
                min_walk=distance,
                residents=g.loc[ids, "population"].sum(),
                groups=g.loc[ids, "neighborhood"].nunique(),
            )
        )
    area = point.groupby("neighborhood").population.sum().to_frame()
    for metric in [
        "served",
        "served_after",
        "first_access",
        "wait_gain",
        "walk_gain",
        "qualifies",
    ]:
        area[metric] = (
            (point[metric] * point.population).groupby(point.neighborhood).sum()
        )
    area["benefit_pct"] = 100 * area.qualifies / area.population
    assert (area.served_after >= area.served).all()
    runs = runs[runs.action.isin(keys)].copy()
    stops = pd.read_csv(
        EXP / "locations.csv", dtype={"shape_id": str, "block_group": str}
    )
    stops["action"] = stops.group.map(lambda k: f"stops-{k:02d}")
    stops = stops[stops.action.isin(keys)]
    candidates = a.copy()
    candidates["in_pilot"] = a.index.isin(keys)
    candidates["standalone_reach"] = v.point.map(g.population).groupby(v.action).sum()
    tables = dict(
        models=models,
        targets=goals,
        portfolios=robust,
        thresholds=pd.DataFrame(thresholds),
        projects=a.loc[keys].reset_index(),
        trips=runs,
        stops=stops,
        blocks=point.rename_axis("block_id").reset_index(),
        areas=area.reset_index(),
        candidates=candidates.reset_index(),
        effects=v[v.action.isin(keys)],
        pilot_runs=schedule_details(runs),
    )
    for key, tab in tables.items():
        tab.to_csv(OUT / (key + ".csv"), index=False)
    return tables


def schedule_details(runs):
    """Proposed pickup times on the unmodified service pattern for each extra departure."""
    from wider_service import schedule, clock

    by_id = {r["trip"]: r for r in schedule()}
    stops = []
    for i, r in enumerate(runs.itertuples()):
        if r.kind == "extend":
            continue
        ref = by_id[r.template]
        hh, mm = map(int, r.start.split(":"))
        for j, (s, t, ok) in enumerate(zip(ref["stops"], ref["depart"], ref["pickup"])):
            stops.append(
                dict(
                    proposed_run=i + 1,
                    template=r.template,
                    route=r.route,
                    direction=r.direction,
                    sequence=j + 1,
                    stop_id=s,
                    departure=clock(hh * 60 + mm + t - ref["depart"][0]),
                    pickup=ok,
                )
            )
    return pd.DataFrame(stops)


if __name__ == "__main__":
    results = run()
    print(results["portfolios"].T)
