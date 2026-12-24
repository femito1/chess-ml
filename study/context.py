"""Additive model used by the reviewer, including tactical positions."""
import numpy as np
from scipy.special import expit, ndtri

from .data import CONTROLS, IDS, MATERIAL, design, features, quiet, totals
from .curve import curve, flex, information, predict
from .regression import ratio

# Raw-feature ridge. Zero on controls and the five count coefficients.
PENALTIES = [0., .3, 3., 30.]
# Each rule is a partial contrast. Passer rank indicators add to the base effect.
RULES = [
    "bishopPair", "rookPair", "outpost", "openFile", "halfOpenFile", "isolated",
    "doubled", "protectedPawn", "passer", "passer5", "passer6", "passer7",
    "pawnGuard", "pinned", "kingZone", "kingCenter", "shield",
    "knightMobility", "bishopMobility", "rookMobility", "queenMobility",
]
CUTOFF = ndtri(1 - .05 / (2 * 3 * len(RULES)))


def matrix(names, sums):
    return np.array([[sums[r][k] / sums[r][r] for k in names] for r in MATERIAL])


def contrasts(names):
    rows = np.eye(len(names))[[names.index(k) for k in RULES]]
    for key in ("passer5", "passer6", "passer7"):
        rows[RULES.index(key), names.index("passer")] = 1
    return rows


def train_context(train, valid, ids, *, refined=False):
    names = features(train, refined)
    nc = len(CONTROLS)
    n = len(names)
    estimates, losses = [], np.zeros(len(PENALTIES))
    for ph in range(3):
        rows = train[train["phase"] == ph]
        val = valid[valid["phase"] == ph]
        x, vx = design(rows, names), design(val, names)
        initial, fitted = None, []
        for j, lam in enumerate(PENALTIES):
            b = flex(x, rows["y"], ridge=lam, initial=initial, multistart=lam == 0)
            z = predict(vx, b)
            losses[j] += np.sum(np.logaddexp(0, z) - val["y"] * z)
            fitted.append(b)
            initial = b
        estimates.append(fitted)
        print("Position fits", ph, flush=True)
        del x, vx, rows, val
    chosen = int(losses.argmin())
    print("Validation log losses", losses / len(valid), "penalty", PENALTIES[chosen], flush=True)

    model, rules = [], []
    contrast = contrasts(names)
    for ph in range(3):
        rows = train[train["phase"] == ph]
        x, y = design(rows, names), rows["y"]
        avg = matrix(names, totals(ids, ph))
        b = estimates[ph][chosen]
        w = b[nc:-3]
        scale = avg[0] @ w
        if scale <= 0:
            raise ValueError("non-positive mean pawn")
        normalized, gradients = ratio(w, avg[0], np.eye(n))
        wcov = information(x, y, b, ridge=PENALTIES[chosen])[1][nc:-3, nc:-3]
        cov = gradients[:, 1:] @ wcov @ gradients[:, 1:].T
        support = (x[:, nc:] != 0).sum(axis=0)
        model.append(dict(controls=dict(zip(CONTROLS, b[:nc])), pawnIndex=scale, curve=b[-3:],
                          weights=dict(zip(names, normalized)), cov=cov, support=dict(zip(names, support)),
                          averages=dict(zip(MATERIAL, avg @ normalized))))
        if refined:
            # The follow-up tests prediction. Keep the original family of rule estimates frozen.
            del x, rows
            continue
        # Rules use the unpenalized fit regardless of the prediction tuning.
        ub = estimates[ph][0]
        effects, gradient = ratio(ub[nc:-3], avg[0], contrast)
        points = expit(curve(contrast @ ub[nc:-3], ub[-3:])[0]) - .5
        ucov = wcov if chosen == 0 else information(x, y, ub)[1][nc:-3, nc:-3]
        sd = np.sqrt(np.diag(gradient[:, 1:] @ ucov @ gradient[:, 1:].T))
        del x
        high = (rows["wr"] + rows["br"]) >= 3400
        first = rows["block"] < IDS.index(ids[len(ids) // 2])
        effects_by_group = []
        for mask in (first, ~first, high, ~high):
            sub = rows[mask]
            # A small fixed ridge stabilizes rare cells in subgroup checks.
            sb = flex(design(sub, names), sub["y"], ridge=.3, initial=ub)
            effects_by_group.append((contrast @ sb[nc:-3]) / (avg[0] @ sb[nc:-3]))
        stable = (np.sign(effects_by_group) == np.sign(effects)).all(axis=0)
        rules.append({key: dict(effect=effects[j], se=sd[j], scoreChange=points[j],
                                subgroups=[group[j] for group in effects_by_group],
                                stable=bool(stable[j] and abs(effects[j]) > CUTOFF * sd[j]
                                                and support[names.index(key)] >= 200))
                      for j, key in enumerate(RULES)})
        del rows
    diagnostics = dict(penalty=PENALTIES[chosen], validation=dict(zip(map(str, PENALTIES), losses / len(valid))))
    if rules:
        diagnostics.update(cutoff=CUTOFF, rules=rules)
    return model, diagnostics


def coeffs(model, names):
    return [np.array([*(m["controls"][k] for k in CONTROLS),
                      *(m["weights"][k] * m["pawnIndex"] for k in names), *m["curve"]]) for m in model]


def score_design(rows, reviewer, rates, phase):
    """Keep the displayed index fixed and calibrate conversion separately."""
    nc = len(CONTROLS)
    names = reviewer["featureNames"]
    x = design(rows, names)
    material = x[:, nc:nc+len(MATERIAL)] @ rates
    weights = coeffs(reviewer["context"], names)[phase][nc:-3]
    return np.column_stack([x[:, :nc], np.tanh(material / 3), x[:, nc:] @ weights])


def fit_conversion(train, reviewer, rates):
    parameters = []
    for phase in range(3):
        rows = train[train["phase"] == phase]
        x = score_design(rows, reviewer, rates, phase)
        stable = quiet(rows)
        parameters.append([flex(x[mask], rows["y"][mask], nc=len(CONTROLS)+1, fixed=np.ones(1))
                           for mask in (~stable, stable)])
    return dict(rates=rates, parameters=parameters)


def calibrated_scores(a, reviewer):
    conversion = reviewer["conversion"]
    scores = np.empty(len(a))
    for phase, parameters in enumerate(conversion["parameters"]):
        mask = a["phase"] == phase
        rows = a[mask]
        x = score_design(rows, reviewer, conversion["rates"], phase)
        stable = quiet(rows)
        logits = np.empty(len(rows))
        for b, subset in zip(parameters, (~stable, stable), strict=True):
            logits[subset] = predict(x[subset], b, nc=len(CONTROLS)+1)
        scores[mask] = logits
    return scores
