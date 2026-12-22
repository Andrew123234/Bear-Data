"""Synthetic unit tests only. No fixture is used in Tempe reporting."""

import unittest
import pandas as pd

from equity_network import SCHEMA, prepare, report, stress_equity, decisions
from optimization import config, solve_equity


class TestEquity(unittest.TestCase):
    def setUp(self):
        self.cfg = config()
        self.d = pd.DataFrame(
            dict(
                stop_id=["a", "b", "c"],
                routes="1",
                in_scope=True,
                stop_lat=33.0,
                stop_lon=-112.0,
                protected=False,
                rank_std=1,
            )
        )
        rows = dict(
            areas=[("A", 0, 5), ("B", 0, 5)],
            existing=[("a", "A"), ("b", "A"), ("c", "B")],
            candidates=[("x", "A", 33, -112, 1, 1), ("y", "B", 33, -112, 1, 1)],
            service=[(i, "1", "E", "p", k * 300) for k, i in enumerate("axbyc")],
            demand=[
                ("1", "A", 33, -112, 1, 0, 0),
                ("2", "A", 33, -112, 3, 1, 0),
                ("3", "B", 33, -112, 100, 0, 1),
                ("4", "B", 33, -112, 100, 0, 0),
            ],
            needs=[(i, "1", "E") for i in "1234"],
            walk=[
                ("1", "a", 50),
                ("1", "b", 250),
                ("2", "x", 300),
                ("3", "c", 100),
                ("4", "y", 20),
            ],
            transfers=[("b", "a", 350)],
            effects=[("x", 0, 0), ("y", 0, 0), ("b", 0, -5)],
            conflicts=[],
        )
        self.tables = {
            k: pd.DataFrame(v, columns=SCHEMA[k].split()) for k, v in rows.items()
        }

    def run_model(self, cap, disparity=None):
        self.p = prepare(self.d, self.tables, self.cfg)
        return solve_equity(self.p, self.cfg, cap, disparity)

    def test_maximin(self):
        self.assertEqual(self.run_model(0)[0], set("abc"))
        opened, stats = self.run_model(1)
        self.assertEqual(opened, set("abcx"))
        self.assertEqual(stats["minimum"], 0.6)
        self.assertEqual(report(self.p, opened).loc["A", "population_before"], 0.25)
        self.assertEqual(len(decisions(self.p, opened)), 4)
        self.assertEqual(len(stress_equity(self.p, opened, self.cfg)), 1000)
        self.assertEqual(self.run_model(2)[0], set("abcxy"))
        self.assertEqual(self.run_model(1, 0)[1]["status"], "infeasible")

    def test_removal(self):
        self.tables["effects"].loc[0, "added_seconds"] = 5
        self.assertEqual(self.run_model(2)[0], set("abcy"))
        self.cfg["equity"]["max_gap_m"] = 900
        self.assertEqual(self.run_model(2)[0], set("acx"))
        self.d.loc[1, "protected"] = True
        self.assertEqual(self.run_model(2)[0], set("abcy"))

    def test_compatibility(self):
        self.tables["needs"].loc[1, "direction"] = "W"
        self.assertEqual(self.run_model(2)[0], set("abcy"))
        self.tables["conflicts"].loc[0] = ["x", "y"]
        self.tables["needs"].loc[1, "direction"] = "E"
        self.assertEqual(self.run_model(2)[0], set("abcx"))


class MappedEquityTest(unittest.TestCase):
    def test_screened_pairs(self):
        from mapped_equity import mapped_problem, counts
        from intervention_effects import baseline

        cfg = config()
        d, _, _ = baseline()
        network = mapped_problem(d, cfg)
        original = network["old"]
        self.assertEqual(counts(network, original)["residents"], 90738)
        self.assertEqual(solve_equity(network, cfg)[0], original)
        cfg["equity"]["max_seconds"] = 1800
        self.assertEqual(solve_equity(network, cfg, cap=1)[0], original)
        opened, status = solve_equity(network, cfg)
        self.assertEqual(status["projects"], 6)
        self.assertEqual(counts(network, opened)["residents"], 91222)
        self.assertEqual(
            opened - original, {f"P{i}-{j}" for i in (2, 3, 4) for j in (0, 1)}
        )
        self.assertIsNone(solve_equity(network, cfg, disparity=0.1)[0])
