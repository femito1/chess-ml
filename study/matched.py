"""Exploratory follow-up written after the test was opened. Nothing here tunes a model.

Compares stages at common plies and splits early rates by time since material changed.
"""
import numpy as np

from .curve import flex
from .data import TEST, TRAIN, VALID, design, holdout, load, quiet, starts
from .material import estimate, player_se
from .regression import se
from .train import save

BANDS = [(35, 60), (31, 40), (41, 50), (51, 60), (61, 80)]
AGES = [(0, 0), (1, 1), (2, 3), (4, 7), (8, 999)]


def cell(a):
    """None where the study's own support rule would suppress the estimate."""
    x = design(a)
    try:
        e = estimate(a, x, flex(x, a["y"]))[0]
    except (ArithmeticError, np.linalg.LinAlgError) as error:
        return dict(n=len(a), suppressed=str(error))
    return dict(n=len(a), rates=e["rates"][:5], se=e["se"][:5], score=e["scoreChange"], scoreSE=e["scoreSE"])


def bands(a):
    a = a[quiet(a)]
    out = []
    for lo, hi in BANDS:
        rows = a[(a["ply"] >= lo) & (a["ply"] <= hi)]
        out.append(dict(plies=[lo, hi], stages=[cell(rows[rows["phase"] == i]) for i in range(3)]))
        print(lo, hi, [np.round(s.get("rates", []), 2).tolist() for s in out[-1]["stages"]], flush=True)
    return out


def overlap_weights(rows, *, duration=False, composition=False):
    """Undo reservoir selection if requested, then match common strata in all phases."""
    phase, strata = rows["phase"], rows["ply"]
    if composition:
        rating_band = (rows["wr"] + rows["br"] - 2000) // 400
        strata = 16 * strata + 8 * rows["rapid"] + rating_band
    mass = rows["phasePlies"].astype(float) if duration else np.ones(len(rows))
    counts = np.zeros((3, strata.max() + 1))
    np.add.at(counts, (phase, strata), mass)
    return mass * counts.min(axis=0)[strata] / counts[phase, strata]


def balanced(a, *, duration=False, composition=False):
    lo, hi = BANDS[0]
    rows = a[quiet(a) & (a["ply"] >= lo) & (a["ply"] <= hi)]
    w = overlap_weights(rows, duration=duration, composition=composition)
    rows, w = rows[w > 0], w[w > 0]
    estimates = []
    difference = np.zeros((len(rows), 6))
    for phase in range(3):
        mask = rows["phase"] == phase
        sample = rows[mask]
        weights = w[mask] / w[mask].mean()
        x = design(sample)
        b = flex(x, sample["y"], weights=weights)
        info, influence = estimate(sample, x, b, weights=weights)
        difference[mask] = (phase - 1) * influence[:, :6]
        estimates.append(dict(n=len(sample), effectiveN=weights.sum()**2 / (weights @ weights),
                              support=info["positive"] + info["negative"],
                              meanPly=sample["ply"].mean(), balancedPly=np.average(sample["ply"], weights=weights),
                              rates=info["rates"][:6], se=info["se"][:6],
                              score=info["scoreChange"], scoreSE=info["scoreSE"]))
    return dict(plies=[lo, hi], stages=estimates,
                change=estimates[2]["rates"] - estimates[0]["rates"],
                changeSE=se(difference, starts(rows["game"])),
                playerSE=player_se(rows, difference), windowSE=se(difference, starts(rows["block"])))


def comparisons(a):
    return dict(exact=balanced(a), corrected=balanced(a, duration=True),
                adjusted=balanced(a, duration=True, composition=True))


def main():
    train = load(TRAIN)
    early = train[(train["phase"] == 0) & (train["check"] == 0)]
    result = dict(train=bands(train), balancedTrain=comparisons(train),
                  age=[dict(age=[lo, hi], **cell(early[(early["age"] >= lo) & (early["age"] <= hi)]))
                       for lo, hi in AGES])
    del train, early
    test = holdout(TEST, TRAIN + VALID)[0]
    result["test"] = bands(test)
    result["balancedTest"] = comparisons(test)
    save("results/matched.json", result)


if __name__ == "__main__":
    main()
