"""Fractional logistic regression and clustered inference for linear contrasts."""
import numpy as np
from scipy.special import expit


def fit(x, y, penalty=0., initial=None):
    """Newton steps on the summed log loss. Chunk the weighted cross-product."""
    b = np.zeros(x.shape[1]) if initial is None else initial.copy()
    for _ in range(40):
        p = expit(x @ b)
        g = (y - p) @ x - penalty * b
        h = np.diag(np.broadcast_to(penalty, len(b)).astype(float))
        for i in range(0, len(y), 32768):
            rows = slice(i, i + 32768)
            weights = p[rows] * (1 - p[rows])
            chunk = x[rows]
            h += chunk.T @ (chunk * weights[:, None])
        step = np.linalg.solve(h, g)
        b += step
        if abs(step).max() < 1e-8:
            return b, np.linalg.inv(h)
    raise ArithmeticError("logistic fit did not converge")


def se(scores, groups):
    """Rows of scores already include inverse curvature and contrast gradients."""
    grouped = np.add.reduceat(scores, groups, axis=0)
    return np.sqrt(np.square(grouped).sum(axis=0))


def ratio(b, denominator, contrasts):
    """Joint delta method. A fluctuating pawn denominator affects every ratio."""
    unit = denominator @ b
    ratios = contrasts @ b / unit
    grads = (contrasts - ratios[:, None] * denominator) / unit
    return ratios, grads
