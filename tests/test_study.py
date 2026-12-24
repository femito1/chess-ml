import unittest

import chess
import numpy as np
from scipy.special import expit

from study.curve import curve, derivatives, flex, influences, information, predict, solve
from study.data import starts
from study.engine import credit, remove
from study.material import player_se, rate_gradients
from study.matched import overlap_weights
from study.regression import ratio, se


class StudyTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(112)
        self.x = rng.normal(size=(4000, 11))
        self.x[:, 0] = 1
        self.b = np.array([.1, .07, .65, .4, -.03, .01, 1., 3., 3.2, 5., 11., .58, .12, .05])

    def test_monotone_and_odd(self):
        m = np.linspace(-50, 50, 2001)
        for q in np.eye(3):
            h, slope, _, _ = curve(m, q)
            np.testing.assert_allclose(h, -h[::-1], atol=1e-12)
            self.assertGreaterEqual(slope.min(), 0)
            self.assertGreaterEqual(np.diff(h).min(), -1e-12)
        np.testing.assert_allclose(curve(m, [.23]*3)[0], .23*m)

    def test_constant_exchange_rates_with_unequal_saturation(self):
        xs = np.split(self.x, 2)
        truth = [self.b, np.r_[self.b[:-3], .21, .23, .14]]
        parts = [(x, expit(predict(x, b))) for x, b in zip(xs, truth)]
        for (x, y), b, joint in zip(parts, truth, solve(parts)):
            np.testing.assert_allclose(joint, b, atol=.001)
            np.testing.assert_allclose(flex(x, y), b, atol=.001)

    def test_exact_ply_balance_and_no_extrapolation(self):
        rows = np.array([(0, 35), (0, 35), (1, 35), (2, 35), (1, 36), (2, 36)],
                        dtype=[("phase", "i1"), ("ply", "i2")])
        np.testing.assert_equal(overlap_weights(rows), [.5, .5, 1., 1., 0., 0.])

    def test_duration_weights_and_common_speed_rating_cells(self):
        rows = np.array([(0, 10, 0, 1500), (0, 30, 0, 1500), (1, 20, 0, 1500),
                         (2, 40, 0, 1500), (2, 10, 1, 1500), (1, 10, 0, 2000)],
                        dtype=[("phase", "i1"), ("phasePlies", "i2"), ("rapid", "i1"), ("wr", "i2")])
        data = {name: rows[name] for name in rows.dtype.names}
        data.update(ply=np.full(len(rows), 35), br=rows["wr"])
        np.testing.assert_equal(overlap_weights(data, duration=True, composition=True), [5, 15, 20, 20, 0, 0])

    def test_weighted_fit_matches_repeated_rows_clustered_together(self):
        x = self.x
        y = expit(predict(x, self.b)) + .02 * np.sin(np.arange(len(x)))
        counts = 1 + np.arange(len(x)) % 3
        rows = np.repeat(np.arange(len(x)), counts)
        b = flex(x, y, weights=counts)
        np.testing.assert_allclose(b, flex(x[rows], y[rows]), atol=1e-4)
        _, gradients = rate_gradients(b)
        repeated = influences(x[rows], y[rows], b, gradients)
        weighted = influences(x, y, b, gradients, weights=counts)
        np.testing.assert_allclose(weighted, np.add.reduceat(repeated, starts(rows), axis=0), atol=1e-10)

    def test_curvature_and_delta_method_with_fixed_pawn(self):
        b, x = self.b, self.x
        y = expit(predict(x, b)) + .004 * x[:, 4]

        def score(t):
            p, jac, _, _ = derivatives(x, t)
            return (p-y) @ jac

        eps = 1e-5
        axes = np.delete(np.eye(len(b)), 6, axis=0)
        numerical = [(score(b+eps*d)-score(b-eps*d))/(2*eps) for d in axes]
        inv, _ = information(x, y, b)
        np.testing.assert_allclose(np.linalg.inv(inv), numerical, rtol=1e-6, atol=1e-7)
        rates, g = rate_gradients(b)
        self.assertAlmostEqual(rates[-1], 11/5)
        np.testing.assert_allclose(g @ np.ones(len(axes)),
            (rate_gradients(b+eps*axes.sum(0))[0]-rates)/eps, atol=1e-5)
        # A fluctuating shared unit produces zero uncertainty in its own ratio.
        units = np.array([.3, .7])
        r, grad = ratio(np.array([1.5, 2.]), units, units[None, :])
        np.testing.assert_allclose(r, [1.])
        np.testing.assert_allclose(grad, 0, atol=1e-10)

    def test_clusters_count_a_rematch_once_across_colours(self):
        rows = np.array([(0, 1, 2), (0, 1, 2), (1, 2, 1), (2, 1, 3), (3, 4, 5)],
                        dtype=[("game", "i4"), ("white", "i4"), ("black", "i4")])
        contributions = np.arange(1., 6.)[:, None]
        self.assertAlmostEqual(se(contributions, starts(rows["game"]))[0]**2, 9+9+16+25)
        self.assertAlmostEqual(player_se(rows, contributions)[0]**2, 100+25)

    def test_engine_edit_legality_and_sign(self):
        original = chess.Board()
        edited = remove(original, chess.H1)
        self.assertTrue(original.has_kingside_castling_rights(chess.WHITE))
        self.assertFalse(edited.has_kingside_castling_rights(chess.WHITE))
        self.assertTrue(edited.is_valid())
        board = chess.Board("4k3/8/4n3/8/8/8/8/K3R3 w - - 0 20")
        self.assertTrue(board.is_valid())
        self.assertFalse(remove(board, chess.E6).is_valid())
        np.testing.assert_equal(credit(np.array([.1, -.2, 0., .1]), np.array([11, 4, 8, 0])),
                                [1., 0., .5, .5])


if __name__ == "__main__":
    unittest.main()
