"""Tempe project selection. Run baseline, demo, init, or plan TAU ROUTE_CAP."""
import argparse
import csv
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ("score_equity_access", "score_congestion_reliability",
          "score_ridership_impact", "score_placement_efficiency")
WEIGHTS = (.30, .30, .25, .15)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [{k: v.strip() for k, v in row.items()} for row in csv.DictReader(stream)]


def write(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header.split())
        writer.writerows(rows)


def score(levels):
    return sum(w * v for w, v in zip(WEIGHTS, levels))


def levels(row):
    values = tuple(float(row[k]) for k in ("ECRP" if "E" in row else FIELDS))
    if not all(0 <= v <= 1 for v in values):
        raise ValueError(f"Invalid component scores for {row['stop_id']}")
    return values


def unique(rows, field):
    result = {}
    for row in rows:
        key = row[field]
        if not key or key in result:
            raise ValueError(f"Missing or duplicate {field} {key!r}")
        result[key] = row
    if not result:
        raise ValueError(f"No records for {field}")
    return result


def templates(folder, stops):
    routes = {r["stop_id"]: r["routes"] for r in read(ROOT / "Main_Stop.csv")}
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / "stops.csv", "stop_id routes neighborhood rank_std low_ridership_review",
          ((i, r.get("routes") or routes.get(i, ""), "", "",
            {"true": 1, "false": 0}.get(r.get("low_ridership_review", "").lower(),
                                       r.get("low_ridership_review", ""))) for i, r in stops.items()))
    write(folder / "actions.csv", "stop_id action site_id merge_into E C R P",
          ((i, a, "", "", "", "", "", "") for i in stops for a in range(1, 5)))
    for name, header in [("limits", "neighborhood min max"), ("demand", "demand_id"),
                         ("walk", "demand_id site_id distance_m"),
                         ("conflicts", "stop_id_1 action_1 stop_id_2 action_2")]:
        write(folder / f"{name}.csv", header, [])


def solve(args, base, out):
    import gurobipy as gp

    folder = args.inputs
    options = {(i, 0): v for i, v in base.items()}
    openings = defaultdict(list)
    receivers = {}
    if args.mode == "demo":
        # Synthetic placement improvements only. No residential coverage claim.
        for i, (e, c, r, p) in base.items():
            options[i, 4] = (e, c, r, p * .8)
    else:
        seen = set()
        for row in read(folder / "actions.csv"):
            i, a = key = row["stop_id"], int(row["action"])
            if i not in base or a not in range(1, 5) or key in seen:
                raise ValueError(f"Invalid or duplicate action {key}")
            seen.add(key)
            if not any(row[k] for k in "ECRP"):
                continue
            options[key] = levels(row)
            if a in (1, 2):
                site = row["site_id"]
                if not site or site in base:
                    raise ValueError(f"Expected new site for {key}")
                openings[site].append(key)
            elif a == 3:
                target = row["merge_into"]
                if target not in base or target == i:
                    raise ValueError(f"Invalid receiving stop for {key}")
                receivers[key] = target

    model = gp.Model("Tempe")
    model.Params.MIPGap = 0
    x = model.addVars(list(options), vtype=gp.GRB.BINARY, name="action")
    projects = {i: 1 - x[i, 0] for i in base}
    for i in base:
        model.addConstr(x.sum(i, "*") == 1)
    count = gp.quicksum(projects.values())
    model.addConstr(count <= 50)
    for k in (0, 1):
        model.addConstr(gp.quicksum((v[k] - base[i][k]) * x[i, a]
                                    for (i, a), v in options.items()) <= 0)
    model.setObjectiveN(gp.quicksum(score(v) * x[key] for key, v in options.items()),
                        0, priority=2, abstol=0)
    model.setObjectiveN(count, 1, priority=1)

    if args.mode == "plan":
        y = model.addVars([*base, *openings], vtype=gp.GRB.BINARY, name="open")
        for i in base:
            model.addConstr(y[i] == 1 - x.get((i, 1), 0) - x.get((i, 3), 0))
        for site, keys in openings.items():
            model.addConstr(y[site] == gp.quicksum(x[key] for key in keys))
        for key, target in receivers.items():
            model.addConstr(x[key] <= y[target])

        coverage = {g: set() for g in unique(read(folder / "demand.csv"), "demand_id")}
        for row in read(folder / "walk.csv"):
            g, site, distance = row["demand_id"], row["site_id"], float(row["distance_m"])
            if g not in coverage or site not in y or not math.isfinite(distance) or distance < 0:
                raise ValueError(f"Invalid walk record {row}")
            if distance <= 1609.344:
                coverage[g].add(site)
        for g, sites in coverage.items():
            model.addConstr(gp.quicksum(y[s] for s in sites) >= 1, name=f"coverage[{g}]")

        stops = unique(read(folder / "stops.csv"), "stop_id")
        limits = unique(read(folder / "limits.csv"), "neighborhood")
        if stops.keys() != base.keys():
            raise ValueError("stops.csv must match the baseline IDs")
        areas, routes = defaultdict(list), defaultdict(list)
        stability = gp.LinExpr()
        for i, row in stops.items():
            sigma = float(row["rank_std"])
            flag = row["low_ridership_review"]
            served = {s.strip() for s in re.split("[,;|]", row["routes"]) if s.strip()}
            if not served or flag not in ("0", "1") or not math.isfinite(sigma) or sigma < 0:
                raise ValueError(f"Invalid stop data for {i}")
            if flag == "1" and (i, 3) in x:
                x[i, 3].UB = 0
            stability += (sigma - args.tau) * projects[i]
            areas[row["neighborhood"]].append(projects[i])
            for route in served:
                routes[route].append(projects[i])
        model.addConstr(stability <= 0)
        if areas.keys() != limits.keys():
            raise ValueError("Neighborhoods and limits must match")
        for area, row in limits.items():
            lo, hi = int(row["min"]), int(row["max"])
            if not 0 <= lo <= hi:
                raise ValueError(f"Invalid bounds for {area}")
            total = gp.quicksum(areas[area])
            model.addConstr(total >= lo)
            model.addConstr(total <= hi)
        for terms in routes.values():
            model.addConstr(gp.quicksum(terms) <= args.route_cap)
        for row in read(folder / "conflicts.csv"):
            pair = [(row[f"stop_id_{k}"], int(row[f"action_{k}"])) for k in (1, 2)]
            model.addConstr(gp.quicksum(x[key] for key in pair) <= 1)

    model.write(str(out / "model.lp"))
    model.optimize()
    if model.Status == gp.GRB.INFEASIBLE:
        model.computeIIS()
        model.write(str(out / "infeasible.ilp"))
    if model.Status != gp.GRB.OPTIMAL:
        raise SystemExit(f"No optimal plan (Gurobi status {model.Status}). See {out}")
    model.write(str(out / "model.sol"))
    return {i: (a, options[i, a]) for (i, a), var in x.items() if var.X > .5}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["baseline", "demo", "init", "plan"])
    parser.add_argument("tau", nargs="?", type=float)
    parser.add_argument("route_cap", nargs="?", type=int)
    parser.add_argument("--scores", type=Path, default=ROOT / "bus_stop_overall_scores_final.csv")
    parser.add_argument("--inputs", type=Path, default=ROOT / "inputs")
    parser.add_argument("--output", type=Path, default=ROOT / "optimization_results")
    args = parser.parse_args()
    if args.mode == "plan" and (args.tau is None or not math.isfinite(args.tau)
                                or args.tau < 0 or args.route_cap is None or args.route_cap < 0):
        parser.error("plan requires nonnegative TAU and ROUTE_CAP")
    stops = unique(read(args.scores), "stop_id")
    base = {i: levels(row) for i, row in stops.items()}
    if args.mode == "init":
        templates(args.inputs, stops)
        return
    out = args.output / args.mode
    out.mkdir(parents=True, exist_ok=True)
    if args.mode == "demo":
        print("Synthetic placement effects only. No access or representation checks.")
    chosen = ({i: (0, v) for i, v in base.items()} if args.mode == "baseline"
              else solve(args, base, out))
    write(out / "decisions.csv", "stop_id action E C R P score",
          ((i, a, *v, score(v)) for i, (a, v) in chosen.items()))
    totals = tuple(map(sum, zip(*(v for a, v in chosen.values()))))
    count = sum(a != 0 for a, v in chosen.values())
    write(out / "summary.csv", "mode stops projects E C R P score",
          [(args.mode, len(base), count, *totals, score(totals))])
    ranked = sorted(base, key=lambda i: score(base[i]), reverse=True)
    groups = []
    for k, name in enumerate(("high", "middle", "low")):
        ids = ranked[(k*len(base)+2)//3:((k+1)*len(base)+2)//3]
        if ids:
            groups.append((name, len(ids), *(sum(col)/len(ids) for col in zip(*(base[i] for i in ids)))))
    write(args.output / "group_means.csv", "group stops E C R P", groups)
    print(f"{len(base)} stops, {count} projects, score {score(totals):.6f}. Results in {out}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit(f"Input/output error: {error}") from error
