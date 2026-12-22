"""Fixed decisions under hypothetical city, corridor and local time shocks."""

import numpy as np
import pandas as pd
from optimization import audit, solve


def frontier(p, cfg):
    plans, rows = {}, []
    for cap in sorted(set(cfg["caps"] + [cfg["project_limit"]])):
        plan, stats, _ = solve(p, dict(cfg, project_limit=cap))
        rows.append(dict(cap=cap, **stats))
        plans[cap] = plan
    frame = pd.DataFrame(rows).set_index("cap")
    valid = frame.loc[frame.status == "optimal"]
    if (valid.benefit.diff() < -1e-7).any():
        raise RuntimeError("Nonmonotone optimum")
    frame["marginal"] = valid.benefit.diff() / valid.projects.diff().replace(0, np.nan)
    return frame, plans


def simulate(p, plan, cfg):
    if p["mode"] != "demo" or not plan:
        raise ValueError("Expected a solved in-place demo")
    fixed = audit(p, plan, cfg)
    selected = [p["options"][key] for key in plan if key[1]]
    trips = np.array([r.weekday_peak_trips for r in selected], dtype=float)
    roads = [r.seg_road_name for r in selected]
    unique, indices = np.unique(roads, return_inverse=True)
    rng = np.random.default_rng(cfg["seed"])
    n = cfg["draws"]
    low, base, high = cfg["seconds_per_peak_trip"]
    city, road, local = cfg["shock_shares"]
    if (
        not np.isclose(city + road + local, 1)
        or min(city, road, local) < 0
        or not low <= base <= high
    ):
        raise ValueError("Invalid stress assumptions")

    def sample(width):
        return rng.choice([low, base, high], size=(n, width))

    effects = (
        city * sample(1)
        + road * sample(len(unique))[:, indices]
        + local * sample(len(trips))
    )
    out = pd.DataFrame(
        dict(C=np.round(effects @ trips, 8), E=0.0, R=0.0, P=0.0, baseline=0.0)
    )
    out["benefit"] = sum(out[k] * cfg["weights"][k] / cfg["scales"][k] for k in "ECRP")
    # The operating sites and assignments are invariant. Only time can vary.
    for k, ok in fixed.items():
        out["fail_" + k] = (
            out[k] < cfg["minimum_totals"][k] - 1e-7 if k in list("ECRP") else not ok
        )
    return out
