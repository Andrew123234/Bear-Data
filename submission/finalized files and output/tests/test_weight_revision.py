import unittest
import numpy as np
import pandas as pd

from sensitivity_analysis import ahp_from_pairwise, compare_draws, sample_center
from critic_weights import calculate_critic
from hybrid_weights import blend


class TestRevision(unittest.TestCase):
    def test_critic(self):
        a = pd.Series([0.0, 0.5, 1.0])
        w, diag, _ = calculate_critic(dict(a=a, b=1 - a, c=a * 0), "inverse")
        np.testing.assert_allclose(list(w.values()), [0.5, 0.5, 0])
        self.assertFalse(diag.fallback_equal_weight.any())
        for b in [dict(x=a, y=a), dict(x=a * 0, y=a * 0), dict(x=a)]:
            w, diag, _ = calculate_critic(b, "fallback")
            self.assertTrue(diag.fallback_equal_weight.all())
            np.testing.assert_allclose(list(w.values()), 1 / len(b))

    def test_samples(self):
        center = {"a": 0.0, "b": 0.7, "c": 0.3}
        cfg = {"dirichlet_concentration": 80}

        def draw():
            return sample_center(
                center,
                list(center),
                100,
                cfg,
                np.random.default_rng(30),
                {"b": {"min": 0.65}},
            )[0]

        a = draw()
        np.testing.assert_array_equal(a, draw())
        np.testing.assert_allclose(a.sum(axis=1), 1)
        self.assertTrue((a[:, 0] == 0).all() and (a[:, 1] >= 0.65).all())
        with self.assertRaises(ValueError):
            ahp_from_pairwise([[1, 2], [1, 1]], ["a", "b"])
        self.assertEqual(blend(center, center, 0.5), center)

    def test_ties(self):
        x = np.array([1.0, 1.0, 0.0, 0.0])
        m, _, flags = compare_draws(x, x[None, :])
        self.assertEqual(flags["top_10"].sum(), 2)
        self.assertEqual(m.top_10_overlap[0], 1)
        self.assertAlmostEqual(m.spearman[0], 1)
