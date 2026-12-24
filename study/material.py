"""Material estimates, phase tests and robust intervals in pawn units."""
import numpy as np
from scipy.special import expit

from .data import CONTROLS, CONVENTION, MATERIAL, design, quiet, starts
from .regression import fit, se
from .curve import curve, flex, influences, predict, solve

NC = len(CONTROLS)


def player_se(rows, scores):
    """Dyadic clustering: sum incident scores for each player, subtract double-counted pairs."""
    first = starts(rows["game"])
    by_game = np.add.reduceat(scores, first, axis=0)
    players = np.concatenate((rows["white"][first], rows["black"][first]))
    ids = np.unique(players, return_inverse=True)[1]
    u, v = np.split(ids, 2)
    pairs = np.minimum(u, v) * (ids.max() + 1) + np.maximum(u, v)
    pair_ids = np.unique(pairs, return_inverse=True)[1]
    out = []
    for col in by_game.T:
        player = np.bincount(u, col, minlength=ids.max()+1) + np.bincount(v, col, minlength=ids.max()+1)
        pair = np.bincount(pair_ids, col)
        out.append(np.sqrt(max(0, player @ player - pair @ pair)))
    return np.array(out)


def pooled(x, phase):
    """Independent nuisance coefficients by phase, shared material weights."""
    full = np.zeros((len(x), 3 * NC + 5))
    for i in range(3):
        mask = phase == i
        full[mask, i*NC:(i+1)*NC] = x[mask, :NC]
    full[:, -5:] = x[:, -5:]
    return full


def rate_gradients(b, nc=NC):
    # Fixed pawn rate, then four free rates and three slopes.
    mat = b[nc:-3]
    d = np.zeros((5, len(b)-1))
    d[1:, nc:nc+4] = np.eye(4)
    rates = np.r_[mat, mat[2]-mat[1], mat[3]-mat[2], mat[4]/mat[1], mat[4]/mat[3]]
    grad = np.vstack([d, d[2]-d[1], d[3]-d[2],
                      (d[4]-rates[7]*d[1])/mat[1], (d[4]-rates[8]*d[3])/mat[3]])
    return rates, grad


def estimate(a, x, b, nc=NC, weights=None):
    rates, gradients = rate_gradients(b, nc)
    mat = rates[:5]
    h, slope, v, l = curve(mat, b[-3:])
    score = expit(h)
    # From a neutral reference with zero other terms, holding phase fixed.
    g = gradients[:5] * slope[:, None]
    g[:, -3:] = np.column_stack([v, l-v, mat-l])
    g *= (score*(1-score))[:, None]
    influence = influences(x, a["y"], b, np.vstack([gradients, g]), nc, weights=weights)
    sd = se(influence, starts(a["game"]))
    pos = (x[:, -5:] > 0).sum(axis=0)
    neg = (x[:, -5:] < 0).sum(axis=0)
    if min(pos + neg) < 200 or score[0]-.5 <= 1.96*sd[-5]:
        raise ArithmeticError("unsupported material estimate")
    # Wild cluster multiplier check, keeping each time window intact.
    window = np.add.reduceat(influence[:, :9], starts(a["block"]), axis=0)
    signs = np.random.default_rng(191).choice([-1., 1.], size=(9999, len(window)))
    limits = rates + np.quantile(signs @ window, [.025, .975], axis=0)
    return dict(windowCI=limits, n=len(x), games=len(starts(a["game"])), positive=pos, negative=neg,
                curve=b[-3:], scoreChange=score-.5, scoreSE=sd[-5:],
                rates=rates, se=sd[:9], playerSE=player_se(a, influence[:, :9]),
                windowSE=se(influence[:, :9], starts(a["block"])),
                condition=np.sqrt(np.linalg.cond(x.T @ x))), influence[:, :9]


def simulate(train):
    rng = np.random.default_rng(775)
    rows = []
    for ph in range(3):
        a = train[(train["phase"] == ph) & quiet(train)]
        x = design(a)
        controls = np.array([.06, .08, .7, .4, .02, -.1])
        linear = np.r_[controls, CONVENTION * (.2 + .1*ph)]
        np.testing.assert_allclose(fit(x, expit(x @ linear))[0], linear, atol=1e-7)
        # Same exchange rates every time. Only conversion of the lead changes.
        q = [[.21, .2, .14], [.36, .22, .05], [.66, .13, .065]][ph]
        truth = np.r_[controls, 1., 3., 3.3, 5., 11., q]
        p = expit(predict(x, truth))
        y = rng.binomial(1, p)
        b = flex(x, y)
        rates, g = rate_gradients(b)
        sd = se(influences(x, y, b, g[:5]), starts(a["game"]))
        ordinary = fit(x, y)[0][-5:]
        if np.any(abs(rates[:5]-truth[NC:-3]) > 4*sd + 1e-8):
            raise ArithmeticError("failed recovery on simulated outcomes")
        rows.append(dict(truth=truth[NC:-3], curve=q, rates=rates[:5], se=sd,
                         linear=ordinary/ordinary[0]))
    return rows


def trade(a):
    """Only rook against bishop and pawn, either colour."""
    return ((abs(a["rook"]) == 1) & (a["bishop"] == -a["rook"]) &
            (a["pawn"] == a["bishop"]) & (a["queen"] == 0) & (a["knight"] == 0))


def material_models(train, inference=True):
    """Same controls and curve family for all material models."""
    models = {k: [] for k in ("controls", "classicPhase", "linear", "phase")}
    parts, estimates = [], []
    ph = train["phase"]
    x, y = design(train), train["y"]
    changes = np.zeros((len(train), 9)) if inference else None
    for i in range(3):
        mask = ph == i
        xi, yi = x[mask], y[mask]
        parts.append((xi, yi))
        models["controls"].append(np.r_[fit(xi[:, :NC], yi)[0], np.zeros(5)])
        models["linear"].append(fit(xi, yi)[0])
        models["classicPhase"].append(flex(xi, yi, fixed=CONVENTION))
        b = flex(xi, yi, multistart=inference)
        models["phase"].append(b)
        print("Phase", i, "rates", b[NC:-3], flush=True)
        if inference:
            info, influence = estimate(train[mask], xi, b)
            estimates.append(info)
            if i != 1:
                changes[mask] = influence if i == 2 else -influence
    models["shape"] = solve(parts, multistart=inference)
    del parts, x
    full = pooled(design(train), ph)
    for name, fixed in (("classic", CONVENTION), ("global", None)):
        b = flex(full, y, nc=3*NC, fixed=fixed, multistart=inference and fixed is None)
        models[name] = [np.r_[control, b[3*NC:]] for control in b[:3*NC].reshape(3, NC)]
    results = {}
    if inference:
        results = dict(overall=estimate(train, full, b, 3*NC)[0], stages=estimates,
                       change=estimates[2]["rates"]-estimates[0]["rates"],
                       changeSE=se(changes, starts(train["game"])))
    return models, results


def sensitivity(train):
    """Refit with different populations, filters, and phase proxies."""
    q = quiet(train)
    narrow = abs(sum(train[k] * w for k, w in zip(MATERIAL, CONVENTION))) <= 3
    alt = np.where(train["smaller"] >= 5, 0, np.where(train["smaller"] >= 3, 1, 2))
    ply = np.where(train["ply"] <= 30, 0, np.where(train["ply"] <= 60, 1, 2))
    high = (train["wr"] + train["br"]) >= 3400
    filters = dict(raw=np.ones(len(q), bool), quiet=q, stable=q & (train["age"] >= 4),
                   safe=q & (train["danger"] == 0), normal=q & (train["flag"] == 0),
                   prePromotion=q & (train["promo"] == 0),
                   blitz=q & (train["rapid"] == 0), rapid=q & (train["rapid"] == 1),
                   high=q & high, low=q & ~high, narrow=q & narrow, smaller=q, ply=q)
    out, contrasts = {}, {}
    groups = starts(train["game"])
    for key, selection in filters.items():
        phases = {"smaller": alt, "ply": ply}.get(key, train["phase"])
        out[key] = []
        change = np.zeros((len(train), 6))
        endpoints = []
        for ph in range(3):
            mask = selection & (phases == ph)
            a = train[mask]
            x = design(a)
            if key in ("blitz", "rapid"):
                # The speed interactions are zero or exact copies in a single speed.
                x = np.delete(x, [4, 5], axis=1)
            nc = x.shape[1]-5
            b = flex(x, a["y"], nc=nc)
            support = (x[:, -5:] != 0).sum(axis=0)
            rates, g = rate_gradients(b, nc)
            h, _, v, l = curve(1., b[-3:])
            gp = np.r_[np.zeros(len(b)-4), v, l-v, 1-l]
            influence = influences(x, a["y"], b, np.vstack([g[:6], gp]), nc)
            sd = se(influence, starts(a["game"]))
            if ph != 1:
                change[mask] = (ph - 1) * influence[:, :6]
                endpoints.append(rates[:6])
            kept = [r if n >= 200 and h > 1.96*sd[-1] else None for r, n in zip(rates, support)]
            out[key].append(dict(n=len(a), rates=kept, support=support, se=sd[:5], curve=b[-3:]))
        if all(None not in out[key][i]["rates"] for i in (0, 2)):
            contrasts[key] = dict(change=endpoints[1] - endpoints[0], se=se(change, groups))
        print("Sensitivity", key, flush=True)
    return out, contrasts
