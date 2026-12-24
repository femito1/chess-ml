"""A monotone single-index model with a fixed pawn loading of one."""
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from .data import CONTROLS, CONVENTION

NC = len(CONTROLS)


def curve(m, q):
    """Derivative is a convex combination of the three nonnegative slopes."""
    a, b = np.tanh(m / 3), np.tanh(m / 10)
    v, l = 3*a, 10*b
    h = q[0]*v + q[1]*(l-v) + q[2]*(m-l)
    derivative = q[0]*(1-a*a) + q[1]*(a*a-b*b) + q[2]*(b*b)
    return h, derivative, v, l


def predict(x, params, nc=NC):
    b = np.asarray(params)
    assert len(b) == x.shape[1] + 3
    m = x[:, nc:] @ b[nc:-3]
    return x[:, :nc] @ b[:nc] + curve(m, b[-3:])[0]


def solve(parts, nc=NC, fixed=None, ridge=0., initial=None, multistart=False, weights=None):
    """Fit one index across parts, each with its own controls and conversion curve."""
    n = sum(len(x) for x, _ in parts)
    if weights is not None and (len(parts) != 1 or weights.shape != (n,) or
                                not np.isfinite(weights).all() or np.any(weights <= 0)):
        raise ValueError("Expected one positive finite weight per row of a single fit")
    free = parts[0][0].shape[1] - nc - 1 if fixed is None else 0
    initial_rates = np.empty(0)
    if free:
        initial_rates = np.r_[CONVENTION[1:], np.zeros(free-4)] if initial is None else initial[nc+1:-3]
    init = [initial_rates]
    scales = [np.zeros(free)]
    bounds = [(None, None)] * free
    for x, _ in parts:
        init.append(np.r_[np.zeros(nc), .35, .25, .06] if initial is None
                    else np.r_[initial[:nc], initial[-3:]])
        # Scale the optimizer variables by approximate column norms.
        if free:
            scales[0] += .3**2 * np.einsum("ij,ij->j", x[:, nc+1:], x[:, nc+1:])
        scales.append(np.r_[np.einsum("ij,ij->j", x[:, :nc], x[:, :nc]),
                             len(x)*np.array([1.5, .85, 1.])**2])
        bounds.extend([(None, None)]*nc + [(0., None)]*3)
    scale = np.maximum(np.sqrt(np.concatenate(scales) / n), .005)

    def objective(z):
        theta = z / scale
        rates = np.r_[1., theta[:free]] if free else fixed
        penalty = theta[4:free]
        val = .5 * ridge * (penalty @ penalty)
        g = np.zeros_like(theta)
        g[4:free] = ridge * penalty
        for i, (x, y) in enumerate(parts):
            j = free + i * (nc+3)
            c = theta[j:j+nc]
            q = theta[j+nc:j+nc+3]
            m = x[:, nc:] @ rates
            h, slope, v, l = curve(m, q)
            eta = x[:, :nc] @ c + h
            loss = np.logaddexp(0., eta) - y*eta
            e = expit(eta) - y
            if weights is not None:
                loss *= weights
                e *= weights
            val += loss.sum()
            if free:
                g[:free] += (e * slope) @ x[:, nc+1:]
            g[j:j+nc] = e @ x[:, :nc]
            g[j+nc:j+nc+3] = e @ v, e @ (l-v), e @ (m-l)
        return val / n, g / (scale*n)

    def optimize(start):
        res = minimize(objective, start*scale, jac=True, bounds=bounds, method="L-BFGS-B",
                       options={"gtol": 2e-8, "ftol": 1e-13, "maxcor": 24, "maxiter": 500})
        projected = abs(res.x - np.array([max(0., t) if lo == 0 else t
                        for t, (lo, _) in zip(res.x - res.jac, bounds)])).max()
        if not np.isfinite(projected) or projected > 2e-6:
            raise ArithmeticError(f"{res.message}, projected gradient {projected:.3g}")
        return res, projected

    res, error = optimize(np.concatenate(init))
    if multistart:
        other = np.concatenate(init)
        other[:4] = [2., 4., 6., 13.]
        other[free:].reshape(-1, nc+3)[:, -3:] = [.15, .4, .2]
        alt, error2 = optimize(other)
        print("Two starts: loss gap", abs(alt.fun-res.fun), "projected gradients", error, error2,
              "largest weight gap", abs((alt.x-res.x)/scale).max(), flush=True)
        if alt.fun < res.fun:
            res = alt
    theta = res.x / scale
    rates = np.r_[1., theta[:free]] if free else fixed
    return [np.r_[row[:nc], rates, row[nc:]] for row in theta[free:].reshape(-1, nc+3)]


def flex(x, y, **kwargs):
    return solve([(x, y)], **kwargs)[0]


def derivatives(x, b, nc=NC):
    """Jacobian of the logit, slope derivatives and curvature for the sandwich."""
    m = x[:, nc:] @ b[nc:-3]
    q = b[-3:]
    h, slope, v, l = curve(m, q)
    a, d = v/3, l/10
    first = np.column_stack([1-a*a, a*a-d*d, d*d])
    second = (q[0]-q[1])*(-2/3)*a*(1-a*a) + (q[1]-q[2])*(-.2)*d*(1-d*d)
    jac = np.column_stack([x[:, :nc], x[:, nc+1:] * slope[:, None], v, l-v, m-l])
    return expit(x[:, :nc] @ b[:nc] + h), jac, first, second


def information(x, y, b, nc=NC, ridge=0., weights=None):
    """Exact observed curvature, conditioning on which nonnegativity bounds bind."""
    h = np.zeros((len(b)-1, len(b)-1))
    meat = np.zeros_like(h)
    for i in range(0, len(x), 32768):
        sl = slice(i, i+32768)
        p, jac, first, second = derivatives(x[sl], b, nc)
        e = p-y[sl]
        curvature = p * (1-p)
        if weights is not None:
            e *= weights[sl]
            curvature *= weights[sl]
        h += jac.T @ (jac * curvature[:, None])
        raw = x[sl, nc+1:]
        h[nc:-3, nc:-3] += raw.T @ (raw * (e * second)[:, None])
        cross = raw.T @ (first * e[:, None])
        h[nc:-3, -3:] += cross
        h[-3:, nc:-3] += cross.T
        scores = jac * e[:, None]
        meat += scores.T @ scores
    h[nc+4:-3, nc+4:-3] += ridge * np.eye(len(b)-nc-8)
    active = np.r_[np.ones(len(b)-4, bool), b[-3:] > 1e-8]
    selected = np.ix_(active, active)
    inv = np.zeros_like(h)
    np.linalg.cholesky(h[selected])
    inv[selected] = np.linalg.inv(h[selected])
    return inv, inv @ meat @ inv.T


def influences(x, y, b, gradients, nc=NC, ridge=0., weights=None):
    inv, _ = information(x, y, b, nc, ridge, weights)
    projection = inv @ gradients.T
    out = np.empty((len(x), len(gradients)))
    for i in range(0, len(x), 32768):
        sl = slice(i, i+32768)
        p, jac, _, _ = derivatives(x[sl], b, nc)
        out[sl] = (jac @ projection) * (y[sl]-p)[:, None]
        if weights is not None:
            out[sl] *= weights[sl, None]
    return out
