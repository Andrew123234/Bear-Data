import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Row
import numpy as np
from optimization import baseline, config, solve, problem, audit


class TestOptimization(unittest.TestCase):
    def test_direction(self):
        cfg = config()
        stops = {
            i: Row(
                routes="1",
                travel_dir="N",
                rank_std=0,
                protected=False,
                seg_xd_segment_id=i,
            )
            for i in "abcd"
        }
        opts = {
            (i, a): Row(E=0, C=a * v, R=0, P=0, action=a)
            for i, v in zip(stops, [2, -2, 0, 1])
            for a in [0, 4]
        }
        p = dict(stops=stops, options=opts, limits={}, coverage={}, conflicts=[])
        self.assertEqual(solve(p, cfg, True)[1]["benefit"], 0)
        self.assertEqual(solve(p, dict(cfg, project_limit=0))[1]["projects"], 0)
        self.assertEqual({i for i, a in solve(p, cfg)[0] if a}, {"a", "d"})
        p["conflicts"] = [(("a", 4), ("d", 4))]
        self.assertEqual({i for i, a in solve(p, cfg)[0] if a}, {"a"})
        self.assertFalse(audit(p, [(i, 4) for i in stops], cfg)["conflicts"])
        p["coverage"] = {"unserved": set()}
        self.assertEqual(solve(p, cfg)[1]["status"], "infeasible")

    def test_inputs(self):
        d, _, c = baseline()
        np.testing.assert_allclose(c.sum(axis=1), d.overall_score, atol=1e-10, rtol=0)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                problem(d, config(), Path(tmp))

    def test_plan_inputs(self):
        from optimization import templates, routes

        d, _, _ = baseline()
        d = d[d.in_scope].head(5)
        cfg = dict(config(), tau=150)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "plan"
            templates(folder, d)
            r = next(d.itertuples())
            d[["stop_id"]].assign(neighborhood="A").to_csv(
                folder / "stops.csv", index=False
            )
            (folder / "limits.csv").write_text("neighborhood,min,max\nA,1,2\n")
            (folder / "demand.csv").write_text(
                f"demand_id,route,travel_dir\ng,{sorted(routes(r))[0]},{r.travel_dir}\n"
            )
            (folder / "walk.csv").write_text(
                f"demand_id,site_id,distance_m\ng,{r.stop_id},1609.344\n"
            )
            (folder / "actions.csv").write_text(
                f"stop_id,action,merge_into,verified,E,C,R,P\n{r.stop_id},4,,1,0,60,0,0\n"
            )
            p = problem(d, cfg, folder)
            self.assertFalse(solve(p, cfg, True)[1]["feasible"])
            self.assertEqual(solve(p, cfg)[1]["benefit"], 1)
            self.assertEqual(
                solve(problem(d, dict(cfg, walk_m=800), folder), cfg)[1]["status"],
                "infeasible",
            )
