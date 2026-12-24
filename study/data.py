"""Load small numeric arrays, keeping games contiguous and raw names off disk here."""
import gzip
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .download import REPLICATION, windows

IDS = [name for name, _, _ in windows()]
TRAIN, VALID, TEST = IDS[:64], IDS[64:80], IDS[80:]
MAY = [name for name, _, _ in windows(REPLICATION)]
IDS += MAY
MATERIAL = ["pawn", "knight", "bishop", "rook", "queen"]
CONVENTION = np.array([1., 3., 3., 5., 9.])
CONTROLS = ["whiteBias", "turn", "ratingGap", "clock", "rapidRating", "rapidClock"]
ROOT = Path("data/features")


def block(name):
    src = ROOT / f"{name}.tsv.gz"
    cache = src.with_suffix(".npy")
    if not cache.exists() or src.stat().st_mtime > cache.stat().st_mtime:
        with gzip.open(src, "rt") as f:
            names = f.readline().strip().split("\t")
            types = dict(game="S16", white="S16", black="S16", board="S16", wr="i2", br="i2",
                         y="f4", ply="i2", wc="i4", bc="i4", age="i2", phasePlies="i2")
            a = np.loadtxt(f, dtype=[(key, types.get(key, "i1")) for key in names], delimiter="\t")
        result = np.empty(len(a), dtype=a.dtype.descr + [("block", "i2")])
        for key in names:
            result[key] = a[key]
        result["block"] = IDS.index(name)
        np.save(cache, result, allow_pickle=False)
    return np.load(cache, mmap_mode="r")


def starts(keys):
    return np.r_[0, np.flatnonzero(keys[1:] != keys[:-1]) + 1]


def load(ids):
    a = np.concatenate([block(name) for name in ids])
    games = a["game"][starts(a["game"])]
    expected = sum(json.loads(Path(f"data/sample/{s}.json").read_text())["accepted"] for s in ids)
    if len(games) != expected or len(np.unique(games)) != expected:
        raise ValueError("missing, duplicated or non-contiguous games")
    return a


def holdout(ids, prior):
    """Deduplicate against prior snapshots. Flag players seen in either colour."""
    a = load(ids)
    previous = [block(s) for s in prior]
    def previous_field(key):
        return np.concatenate([r[key] for r in previous])
    if np.isin(a["game"][starts(a["game"])], previous_field("game")).any():
        raise ValueError("game leakage")
    unique = ~np.isin(a["board"], previous_field("board"))
    retained = a[unique]
    players = np.unique(np.concatenate([previous_field("white"), previous_field("black")]))
    unseen = ~np.isin(retained["white"], players) & ~np.isin(retained["black"], players)
    return retained, unseen, int((~unique).sum())


def totals(ids, phase):
    sums = {k: Counter() for k in MATERIAL}
    for name in ids:
        record = json.loads((ROOT / f"{name}.json").read_text())[phase]
        for k in sums:
            sums[k].update(record[k])
    return sums


def features(a, refined=False):
    keys = a.dtype.names
    if refined and "pawnRecapture" not in keys:
        raise ValueError("Regenerate the sample and features for the refined model")
    end = "block" if refined or "pawnRecapture" not in keys else "pawnRecapture"
    return list(keys[keys.index("pawn"):keys.index(end)])


def quiet(a):
    return (a["age"] > 0) & (a["check"] == 0)


def design(a, names=MATERIAL):
    x = np.empty((len(a), len(CONTROLS) + len(names)), dtype=float)
    x[:, 0] = 1
    x[:, 1] = 1 - 2 * (a["ply"] % 2)
    x[:, 2] = (a["wr"] - a["br"]) / 200
    x[:, 3] = np.log((a["wc"] + 5.) / (a["bc"] + 5.))
    x[:, 4:6] = x[:, 2:4] * a["rapid"][:, None]
    for i, key in enumerate(names, len(CONTROLS)):
        x[:, i] = a[key]
    return x
