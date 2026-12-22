"""Exploratory equity rerun on the mapped stop pairs. Never certifies site feasibility."""

from pathlib import Path
import pandas as pd
import numpy as np
from equity_network import audit_equity, report, coverage, stress_equity
from optimization import solve_equity

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "optimization" / "access_map"


def mapped_problem(d, cfg):
    q = cfg["equity"]
    policy = cfg["mapped"]
    if q["walk_m"] != 400:
        raise ValueError("Regenerate the 400 m screening links for a different radius")

    def load(name):
        return pd.read_csv(
            MAP / (name + ".csv"),
            dtype={
                x: str
                for x in [
                    "id",
                    "site",
                    "point",
                    "neighborhood",
                    "route",
                    "direction_id",
                    "shape_id",
                    "alternative",
                ]
            },
        )

    g = (
        load("residential_blocks")
        .set_index("id")
        .rename(columns={"pop20": "population"})
    )
    g["neighborhood"] = g.index.str[:12]
    acs = (
        pd.read_csv(ROOT / "tempe_area_block_groups_acs_2024.csv", dtype={"GEOID": str})
        .set_index("GEOID")
        .loc[g.neighborhood.unique()]
    )
    income = acs.acs_median_household_income
    zero = acs.acs_zero_vehicle_household_pct
    g["income_proxy"] = g.neighborhood.map(1 - income.rank(pct=True).fillna(0.5))
    g["zero_vehicle"] = g.neighborhood.map(zero.fillna(zero.median()) / 100)
    a, b = q["need_weights"]
    g["need"] = g.population * (1 + a * g.zero_vehicle + b * g.income_proxy)
    areas = pd.DataFrame(
        {"minimum": 0, "maximum": cfg["project_limit"]}, index=acs.index
    )
    old = d[d.in_scope].set_index("stop_id")
    sites = load("equity_geography").set_index("site")
    c = load("proposed_pairs")
    c.index = "P" + c.pair.astype(str) + "-" + c.direction_id
    assert (
        sites.index.is_unique
        and g.index.is_unique
        and set(sites.index) == set(old.index) | set(c.index)
    )
    assert c.groupby("pair").direction_id.nunique().eq(2).all() and c.index.is_unique
    sites["lat"] = pd.concat([old.stop_lat, c.lat])
    sites["lon"] = pd.concat([old.stop_lon, c.lon])
    sites["name"] = pd.concat([old.stop_name, c.intersection])
    sites["routes"] = pd.concat([old.routes, c.route])
    service = {
        i: {(r.strip(), row.travel_dir) for r in row.routes.split(",")}
        for i, row in old.iterrows()
    }
    service.update({i: {(r.route, r.direction_id)} for i, r in c.iterrows()})
    links = {i: set() for i in g.index}
    external = set()
    walks = load("equity_walk")
    assert walks.meters.between(0, 400).all()
    for r in walks.itertuples():
        if r.site in sites.index:
            links[r.point].add(r.site)
        elif r.site.startswith("P") and "-" in r.site:
            raise ValueError(r.site)
        else:
            external.add(r.point)
    original = set(old.index)
    before = pd.Series(
        {i: (i in external or bool(s & original)) for i, s in links.items()}
    )
    assert before.equals(g.served)
    pairs = [tuple(rows.index) for _, rows in c.groupby("pair")]
    for i, j in pairs:
        assert all((i in s) == (j in s) for s in links.values())
    eligible = set(
        c.index[~c.pair.isin(policy["hold_pairs"]) & c.spacing_m.ge(q["spacing_m"])]
    )
    eligible = {
        i for i in eligible if any(i in s and not before[j] for j, s in links.items())
    }
    effects = pd.DataFrame(
        dict(
            added_seconds=c.shape_trips * policy["seconds_per_scheduled_trip"],
            lost_boardings=0,
        )
    )
    # Receiver screening is necessary but cannot establish safety or displaced boardings.
    transfers = load("equity_transfers")
    receivers = {i: set() for i in old.index}
    for r in transfers.itertuples():
        if r.meters <= q["transfer_m"]:
            receivers[r.site].add(r.alternative)
    return dict(
        g=g,
        areas=areas,
        old=original,
        sites=sites,
        service=service,
        links=links,
        external=external,
        before=before,
        changes=eligible,
        receivers=receivers,
        rank=old.rank_std.to_dict(),
        effects=effects,
        paired=pairs,
        windows=[],
        short=[],
        conflicts=[],
        c=c,
        protected=set(old.index[old.protected]),
    )


def counts(p, opened):
    g = p["g"]
    served = coverage(p, opened)
    ar = report(p, opened)
    return dict(
        added=len(opened - p["old"]),
        removed=len(p["old"] - opened),
        retained=len(opened & p["old"]),
        residents=int(g.population[served].sum()),
        population=g.population[served].sum() / g.population.sum(),
        weighted=g.need[served].sum() / g.need.sum(),
        minimum=ar.need_after.min(),
        disparity=ar.need_after.max() - ar.need_after.min(),
        minutes=p["effects"].loc[sorted(opened - p["old"]), "added_seconds"].sum() / 60,
    )


def run(d, cfg, out):
    out.mkdir(exist_ok=True, parents=True)
    p = mapped_problem(d, cfg)
    alt = {
        **cfg,
        "equity": {
            **cfg["equity"],
            "max_seconds": cfg["mapped"]["alternative_seconds"],
        },
    }
    strict, status = solve_equity(p, cfg)
    proposed, trial = solve_equity(p, alt)
    if strict is None or proposed is None:
        raise RuntimeError((status, trial))
    scenarios = {"unchanged": p["old"], "strict": strict, "time_trial": proposed}
    stats = pd.DataFrame({k: counts(p, v) for k, v in scenarios.items()}).T
    checks = {}
    for name, v in scenarios.items():
        policy = alt if name == "time_trial" else cfg
        checks[name] = audit_equity(
            p, v, policy, policy["project_limit"], policy["equity"]["max_disparity"]
        )
        checks[name]["all_existing_retained"] = p["old"] <= v
        checks[name]["mapped_spacing"] = (
            p["c"]
            .loc[sorted(v - p["old"]), "spacing_m"]
            .ge(policy["equity"]["spacing_m"])
            .all()
        )
        assert all(checks[name].values())
    caprows = []
    for cap in cfg["mapped"]["caps"]:
        v, r = solve_equity(p, alt, cap)
        caprows.append(dict(cap=cap, **r))
    delta = cfg["equity"]["disparity_test"]
    _, gap = solve_equity(p, alt, disparity=delta)
    areas = report(p, proposed)
    areas["population"] = p["g"].groupby("neighborhood").population.sum()
    areas["gained"] = (
        ((coverage(p, proposed) & ~p["before"]) * p["g"].population)
        .groupby(p["g"].neighborhood)
        .sum()
    )
    areas["strict_need"] = report(p, strict).need_after
    areas["strict_population"] = report(p, strict).population_after
    extra = p["sites"].loc[sorted(p["old"])].neighborhood.value_counts()
    for key in set(extra.index) - set(areas.index):
        areas.loc[key, ["retained", "added", "removed", "population", "gained"]] = [
            extra[key],
            0,
            0,
            0,
            0,
        ]
    areas.index.name = "block_group"
    assert areas.retained.sum() == len(p["old"])
    sites = p["sites"].copy()
    sites["action_gain"] = 0
    sites["direction_id"] = p["c"].direction_id
    sites["pair_id"] = p["c"].pair
    sites["shape_id"] = p["c"].shape_id
    for k, v in scenarios.items():
        sites[k] = [
            "retain" if i in p["old"] else "add" if i in v else "do not open"
            for i in sites.index
        ]
    sites["status"] = "Retain. No validated closure impacts or receiving capacity."
    sites["alternatives"] = sites.index.map(lambda i: len(p["receivers"].get(i, set())))
    sites["protected"] = sites.index.isin(p["protected"])
    sites["pair_gain"] = 0
    for i, j in p["paired"]:
        gain = (
            counts(p, p["old"] | {i, j})["residents"]
            - stats.loc["unchanged", "residents"]
        )
        sites.loc[[i, j], "pair_gain"] = gain
        if i in proposed:
            sites.loc[[i, j], "action_gain"] = gain
        sites.loc[[i, j], "status"] = (
            p["c"].loc[i, "review"] + " • field clearance pending"
        )
    sites.rename(
        columns={
            "action_gain": "trial_pair_gain_count_once",
            "pair_gain": "potential_pair_gain_count_once",
            "neighborhood": "block_group",
        },
        inplace=True,
    )
    stress = stress_equity(p, proposed, alt)
    timing = []
    for seconds in [5, 10, 15, 20]:
        test = {
            **p,
            "effects": p["effects"].assign(added_seconds=p["c"].shape_trips * seconds),
        }
        v, st = solve_equity(test, alt)
        timing.append(dict(seconds=seconds, status=st["status"], **counts(test, v)))
    results = dict(
        timing=pd.DataFrame(timing).set_index("seconds"),
        scenarios=stats,
        checks=pd.DataFrame(checks),
        areas=areas.sort_index(),
        decisions=sites,
        caps=pd.DataFrame(caprows).set_index("cap"),
        solver=pd.DataFrame(
            [status, trial, gap], index=["strict", "time_trial", "disparity_test"]
        ),
        stress=stress.select_dtypes(exclude="bool")
        .describe(percentiles=[0.05, 0.5, 0.95])
        .T,
        frequencies=stress.select_dtypes("bool")
        .mean()
        .rename("failure_fraction")
        .to_frame(),
    )
    for k, v in results.items():
        v.to_csv(out / (k + ".csv"))
    return dict(**results, network=p, opened=proposed, draws=stress)
