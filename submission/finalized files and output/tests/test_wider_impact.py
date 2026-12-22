import unittest
import numpy as np
from wider_service import expected_wait, schedule
from wider_impact import inputs, evaluate, exposure, solve, stress, schedule_details


class TestWider(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = inputs()
        cls.chosen = solve(cls.data, "M5 combined", 400)

    def test_wait_integral(self):
        self.assertAlmostEqual(expected_wait([30, 60], (0, 60)), 15)
        self.assertAlmostEqual(expected_wait([15, 30, 45, 60], (0, 60)), 7.5)
        self.assertEqual(expected_wait([], (0, 60)), 60)

    def test_no_changes(self):
        self.assertEqual(solve(self.data, "M5 combined", 0), [])
        for k in ("potential_reach", "new_access", "bus_minutes"):
            self.assertEqual(evaluate(self.data, [])[k], 0)

    def test_population_and_protection(self):
        plan = self.chosen
        g = exposure(self.data, plan)
        out = evaluate(self.data, plan)
        self.assertEqual(g.population.sum(), 180587)
        self.assertEqual(out["new_access"], 484)
        self.assertTrue((g.served_after >= g.served).all())
        self.assertEqual(g.loc[g.qualifies, "population"].sum(), out["potential_reach"])
        self.assertEqual(out["potential_reach"], 14201)
        self.assertLessEqual(out["bus_minutes"] * 1.2, 480)
        self.assertEqual(stress(self.data, plan), stress(self.data, plan))

    def test_added_departures(self):
        trips = self.data[3]
        plan = trips[trips.action.isin(self.chosen)]
        times = schedule_details(plan)
        original = {r["trip"]: r for r in schedule()}
        existing = {
            (r["route"], r["direction"], r["stops"][0], r["depart"][0])
            for r in original.values()
        }

        def minutes(s):
            h, m = s.split(":")
            return int(h) * 60 + int(m)

        for i, frame in times.groupby("proposed_run"):
            r = original[frame.template.iloc[0]]
            self.assertEqual(list(frame.stop_id), r["stops"])
            t = frame.departure.map(minutes).to_numpy()
            np.testing.assert_allclose(np.diff(t), np.diff(r["depart"]), atol=1)
            self.assertNotIn(
                (r["route"], r["direction"], r["stops"][0], t[0]), existing
            )
        self.assertEqual(times.proposed_run.nunique(), 9)
