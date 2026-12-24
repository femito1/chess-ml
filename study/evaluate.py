"""Out-of-time comparison. Every comparison uses the same rows within a panel."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.special import expit

from .context import calibrated_scores, coeffs
from .data import CONTROLS, CONVENTION, MATERIAL, MAY, TEST, TRAIN, VALID, design, features, holdout, quiet, starts
from .matched import comparisons
from .material import trade
from .curve import predict
from .regression import fit, se
from .train import save, summary


def forecast(a, models):
    result = {key: np.zeros(len(a)) for key in models}
    columns = features(a, refined="refined" in models)
    widths = {"context": len(features(a)), "refined": len(columns)}
    for ph in range(3):
        mask = a["phase"] == ph
        rows = a[mask]
        x = design(rows, columns)
        for key, params in models.items():
            b = params[ph]
            part = x[:, :len(CONTROLS) + widths.get(key, len(MATERIAL))]
            result[key][mask] = part @ b if len(b) == part.shape[1] else predict(part, b)
    return result


def loss(z, y):
    return np.logaddexp(0., z) - y*z


def panel(a, predicted, mask):
    rows = a[mask]
    y = rows["y"]
    groups = starts(rows["game"])
    perf, losses = {}, {}
    for name, logits in predicted.items():
        z = logits[mask]
        p = expit(z)
        errors = loss(z, y)
        losses[name] = errors
        cal = fit(np.column_stack([np.ones(len(z)), z]), y)[0]
        bins = np.minimum(9, (10*p).astype(int))
        bins_n = np.bincount(bins, minlength=10)
        bins_p = np.bincount(bins, p, minlength=10)
        bins_y = np.bincount(bins, y, minlength=10)
        perf[name] = dict(logLoss=errors.mean(), mse=np.mean((y-p)**2), calibration=cal,
                          ece=np.abs(bins_p - bins_y).sum() / len(y),
                          bins=np.stack([bins_n, bins_p, bins_y], axis=1))
    gains = {}
    comparisons = [("classic", "classicPhase"), ("classic", "global"),
                   ("classicPhase", "phase"), ("shape", "phase"), ("global", "phase"),
                   ("linear", "phase"), ("phase", "context"), ("classicPhase", "context")]
    if "refined" in predicted:
        comparisons.extend([("context", "refined"), ("refined", "calibrated"), ("context", "calibrated")])
    for base, new in comparisons:
        diff = losses[base] - losses[new]
        gains[base + "-" + new] = dict(delta=diff.mean(),
                                      se=se(diff - diff.mean(), groups) / len(diff))
    return dict(n=len(y), games=len(groups), scores=perf, gains=gains)


def calibration(a, preds, mask):
    """Orient scores to the side ahead, so equal colour frequencies cannot hide errors."""
    lead = sum(a[k]*w for k, w in zip(MATERIAL, CONVENTION))

    def score(subset, sign):
        direction = sign[subset]
        if not len(direction):
            return dict(n=0)
        y = (a["y"][subset]-.5)*direction + .5
        return dict(n=len(y), actual=y.mean(), se=y.std()/np.sqrt(len(y)),
                    **{k: expit(preds[k][subset]*direction).mean()
                       for k in ("linear", "phase", "shape", "classicPhase", "context", "refined", "calibrated")
                       if k in preds})

    bins = [(1, 1), (2, 3), (4, 6), (7, 9), (10, 12), (13, 99)]
    by_lead = []
    for i in range(3):
        phase = mask & (a["phase"] == i)
        by_lead.append([score(phase & (abs(lead) >= lo) & (abs(lead) <= hi), np.sign(lead))
                        for lo, hi in bins])
    queen = a["queen"]
    qr = (mask & (a["phase"] == 2) & (abs(queen) == 1) & (a["rook"] == -queen)
          & (a["knight"] == 0) & (a["bishop"] == 0))
    return dict(bins=bins, lead=by_lead,
                queenVsRook=[score(qr & (a["pawn"] * queen == -k), queen) for k in range(6)])


def evaluate(model, a, unseen, reviewer=None):
    if features(a) != model["featureNames"]:
        raise ValueError("feature mismatch")
    reviewers = {"context": coeffs(model["context"], features(a))}
    if reviewer is not None:
        if features(a, refined=True) != reviewer["featureNames"]:
            raise ValueError("refined feature mismatch")
        reviewers["refined"] = coeffs(reviewer["context"], reviewer["featureNames"])
        calibrated = calibrated_scores(a, reviewer)
    report = {}
    imbalanced = np.any(np.column_stack([a[k] != 0 for k in MATERIAL]), axis=1)
    for name, mask in (("quiet", quiet(a)), ("all", np.ones(len(a), bool))):
        preds = forecast(a, {**model[name], **reviewers})
        if reviewer is not None:
            preds["calibrated"] = calibrated
        for key, subset in (("", mask), ("Unseen", mask & unseen), ("Imbalanced", mask & imbalanced)):
            report[name + key] = panel(a, preds, subset)
        report[name+"Calibration"] = calibration(a, preds, mask)
        report[name+"Phases"] = [panel(a, preds, mask & (a["phase"] == i)) for i in range(3)]
    held = a[quiet(a) & trade(a)]
    rook_sign = held["rook"]
    actual = (held["y"]-.5)*rook_sign+.5
    logits = forecast(held, dict(held=model["held"], classicPhase=model["quiet"]["classicPhase"]))
    diff = loss(logits["classicPhase"], held["y"]) - loss(logits["held"], held["y"])
    report["held"] = dict(n=len(held), games=len(starts(held["game"])), actual=actual.mean(),
                          se=se(actual-actual.mean(), starts(held["game"]))/len(held),
                          gain=diff.mean(), gainSE=se(diff - diff.mean(), starts(held["game"]))/len(held),
                          **{k: dict(predicted=expit(z*rook_sign).mean(), logLoss=loss(z, held["y"]).mean())
                             for k, z in logits.items()})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replication", action="store_true", help="Test both frozen reviewers in May 2026")
    replication = parser.parse_args().replication
    frozen = Path("results/model.json").read_bytes()
    model = json.loads(frozen)
    reviewer = Path("results/reviewer.json").read_bytes() if replication else None
    ids, prior = (MAY, TRAIN + VALID + TEST) if replication else (TEST, TRAIN + VALID)
    test, unseen, overlap = holdout(ids, prior)
    result = evaluate(model, test, unseen, json.loads(reviewer) if replication else None)
    result.update(sample=summary(ids), repeatedBoards=overlap, modelHash=hashlib.sha256(frozen).hexdigest())
    if replication:
        result.update(balanced=comparisons(test), reviewerHash=hashlib.sha256(reviewer).hexdigest())
    save("results/replication.json" if replication else "results/test.json", result)
    for k in ("quiet", "all"):
        print(k, result[k]["n"], {name: v["logLoss"] for name, v in result[k]["scores"].items()})
