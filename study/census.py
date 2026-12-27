"""Analysis of the large census. Rules and verdicts were fixed in PROTOCOL.md before extraction.

    python -m study.census fit 2024-02     one month (or `recent`) to data/census/fit
    python -m study.census rules 2024-02   positional rules, after `node study/features.js --census 2024-02`
    python -m study.census quiet 2024-02   added later: the change by time since a capture
    python -m study.census pool            results/census.json
"""
import json
import sys
from math import prod
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from scipy.special import expit
from scipy.stats import norm, t

from . import data
from .census_fetch import MONTHS, OUT, RUNS
from .context import CUTOFF, RULES, contrasts, matrix
from .curve import curve, flex, information
from .data import CONTROLS, CONVENTION, MATERIAL, design, starts, totals
from .material import estimate
from .regression import ratio, se
from .train import save

NC = len(CONTROLS)
RAW = np.dtype([("game", "<u8"), ("white", "<u8"), ("black", "<u8"), ("wc", "<i4"), ("bc", "<i4"),
                ("wr", "<i2"), ("br", "<i2"), ("ply", "<i2"), ("age", "<i2"), ("phasePlies", "<i2"),
                ("day", "u1"), ("y2", "u1"), ("rapid", "u1"), ("flag", "u1"), ("promo", "u1"), ("phase", "u1"),
                ("keep", "u1"), ("check", "u1"), ("total", "u1"), ("smaller", "u1"),
                *((k, "i1") for k in MATERIAL), ("pad", "V7")])
ROWS = np.dtype([(k, RAW[k]) for k in RAW.names if k not in ("pad", "y2", "day", "phasePlies", "total")]
                + [("y", "f4"), ("block", "i2")])
FIT = OUT / "fit"
SMALL = np.array([.25, .25, .40, .80])
PIECES = MATERIAL[1:]


def blank(shape, dtype=float):
    """Zeros in a temporary file on disk, so the system can take the memory back whenever it needs it."""
    with TemporaryFile(dir=OUT) as f:
        f.truncate(prod(np.atleast_1d(shape).tolist()) * np.dtype(dtype).itemsize)
        return np.asarray(np.memmap(f, dtype, "r+", shape=shape))


def spill(x):
    out = blank(x.shape, x.dtype)
    out[...] = x
    return out


def load(names, thinned, folder=OUT):
    """Quiet rows of one design: the thinned positions, or one snapshot per game and stage."""
    parts = []
    for block, name in enumerate(names):
        raw = np.fromfile(folder / f"{name}.bin", RAW)
        if len(starts(raw["game"])) != accepted([folder / f"{name}.json"]):
            raise ValueError(f"wrong number of games in {name}")
        keep = ((raw["keep"] > 0) == thinned) & (raw["age"] > 0) & (raw["check"] == 0)
        if thinned:
            keep &= (raw["ply"] >= 31) & (raw["ply"] <= 60)  # the widest range any contrast uses
        raw = raw[keep]
        rows = np.empty(len(raw), ROWS)
        for key in ROWS.names[:-2]:
            rows[key] = raw[key]
        rows["y"], rows["block"] = raw["y2"] / 2, block
        parts.append(rows)
    a = blank(sum(map(len, parts)), ROWS)
    np.concatenate(parts, out=a)
    del parts
    first = starts(a["game"])
    if len(np.unique(a["game"][first])) != len(first):
        raise ValueError("duplicated or non-contiguous games")
    return a


def balance(rows, phase, strata, stages):
    """Undo the known sampling rate, then give every stage the same distribution of strata."""
    mass = rows["keep"].astype(float)
    counts = np.zeros((3, strata.max() + 1))
    np.add.at(counts, (phase, strata), mass)
    return mass * counts[list(stages)].min(axis=0)[strata] / counts[phase, strata]


def solve_from(x, y, starts, **options):
    """Same model and tolerance from each start in turn, until the optimizer meets the tolerance."""
    for i, start in enumerate(starts):
        try:
            return flex(x, y, initial=start, **options)
        except ArithmeticError as error:
            if i == len(starts) - 1:
                raise
            print("start", i, "refused:", error, flush=True)


def contrast(a, *, plies=(35, 60), select=None, phase=None, composition=False, age=False, drop=(), scale=1.,
             stages=(0, 2), initial=None):
    """Late minus early rates at matched plies. Returns a summary, influences by row and the fits."""
    mask = (a["ply"] >= plies[0]) & (a["ply"] <= plies[1])
    if select is not None:
        mask &= select
    if phase is None:
        phase = a["phase"]
    mask &= np.isin(phase, stages)
    rows, phase = spill(a[mask]), phase[mask]
    strata = rows["ply"].astype(int)
    if composition:
        strata = 32 * strata + 16 * rows["rapid"] + (rows["wr"].astype(int) + rows["br"] - 2000) // 400
    if age:
        strata = 13 * strata + np.minimum(rows["age"], 12)
    w = balance(rows, phase, strata, stages)
    if (w <= 0).any():
        rows, phase, w = spill(rows[w > 0]), phase[w > 0], w[w > 0]
    difference, fits, out = blank((len(rows), 6)), {}, []
    for stage in stages:
        inside = phase == stage
        part, weights = spill(rows[inside]), w[inside] / w[inside].mean()
        x = design(part)
        x = spill(np.delete(x, drop, axis=1) if drop else x)
        nc = NC - len(drop)
        x[:, nc:] *= scale  # a scaled index is the same as rescaling both tanh constants by 1/scale
        far = np.r_[np.zeros(nc), 1., 2., 4., 6., 13., .15, .4, .2]
        near = [] if initial is None or drop else [initial[stage]]
        b = solve_from(x, part["y"], [*near, None, far], nc=nc, weights=weights)
        info, influence = estimate(part, x, b, nc, weights=weights)
        difference[inside] = (stage - 1) * influence[:, :6]
        fits[stage] = b
        out.append(dict(stage=stage, n=len(part), games=info["games"], rates=info["rates"][:6], se=info["se"][:6],
                        score=None if scale != 1 else info["scoreChange"], scoreSE=None if scale != 1 else info["scoreSE"],
                        meanPly=np.average(part["ply"], weights=weights)))
        del x, influence
    change = np.array(out[-1]["rates"]) - out[0]["rates"]
    summary = dict(stages=out, change=change, changeSE=se(difference, starts(rows["game"])),
                   windowSE=se(difference, starts(rows["block"])))
    return summary, rows, difference, fits


def variants(a):
    mean = (a["wr"].astype(int) + a["br"]) / 2
    lead = abs(sum(a[k] * w for k, w in zip(MATERIAL, CONVENTION)))
    smaller = np.where(a["smaller"] >= 5, 0, np.where(a["smaller"] >= 3, 1, 2))
    return dict(
        composition=dict(composition=True), plies31=dict(plies=(31, 40)), plies41=dict(plies=(41, 50)),
        plies51=dict(plies=(51, 60)), stable=dict(select=a["age"] >= 4), smaller=dict(phase=smaller),
        noPromotion=dict(select=a["promo"] == 0), narrow=dict(select=lead <= 3),
        curveNarrow=dict(scale=1/.7), curveWide=dict(scale=1/1.5), noClock=dict(drop=(3, 5)),
        high=dict(select=mean >= 1700), low=dict(select=mean < 1700),
        blitz=dict(select=a["rapid"] == 0, drop=(4, 5)), rapid=dict(select=a["rapid"] == 1, drop=(4, 5)),
        noTimeForfeit=dict(select=a["flag"] == 0))


def original(a):
    """Overall and stage rates with the first study's design."""
    def overall(rows, drop=()):
        x = np.delete(design(rows), drop, axis=1)
        nc = NC - len(drop)
        full = blank((len(x), 3*nc + 5))
        for i in range(3):
            mask = rows["phase"] == i
            full[mask, i*nc:(i+1)*nc] = x[mask, :nc]
        full[:, -5:] = x[:, -5:]
        del x
        b = flex(full, rows["y"], nc=3*nc)
        info = estimate(rows, full, b, 3*nc)[0]
        return dict(n=len(rows), rates=info["rates"][:6], se=info["se"][:6], playerSE=info["playerSE"][:6])
    result = dict(overall=overall(a), stages=[])
    change = blank((len(a), 6))
    for stage in range(3):
        mask = a["phase"] == stage
        rows = spill(a[mask])
        x = spill(design(rows))
        info, influence = estimate(rows, x, flex(x, rows["y"]))
        if stage != 1:
            change[mask] = (stage - 1) * influence[:, :6]
        result["stages"].append(dict(n=len(rows), rates=info["rates"][:6], se=info["se"][:6],
                                     score=info["scoreChange"], scoreSE=info["scoreSE"]))
    result.update(change=result["stages"][2]["rates"] - result["stages"][0]["rates"],
                  changeSE=se(change, starts(a["game"])))
    mean = (a["wr"].astype(int) + a["br"]) // 2
    result["groups"] = {f"{lo}": overall(a[(mean >= lo) & (mean < lo + 400)]) for lo in (1000, 1400, 1800, 2200)}
    result["groups"].update(blitz=overall(a[a["rapid"] == 0], (4, 5)), rapid=overall(a[a["rapid"] == 1], (4, 5)))
    return result


def fit(label, names, folder=OUT):
    """Saves after every contrast, so an interrupted month resumes with identical numbers."""
    FIT.mkdir(exist_ok=True)
    partial = FIT / f"{label}.partial"
    a = load(names, True, folder)
    if partial.exists():
        result, fits = json.loads(partial.read_text())
        fits = {int(k): np.array(v) for k, v in fits.items()}
    else:
        primary, rows, influence, fits = contrast(a, stages=(0, 1, 2))
        first = starts(rows["game"])
        np.savez(FIT / f"{label}.npz", white=rows["white"][first], black=rows["black"][first],
                 influence=np.add.reduceat(influence, first, axis=0))
        del rows, influence
        result = dict(primary=primary, variants={})
        save(partial, [result, fits])
        print(label, "primary done", flush=True)
    for key, options in variants(a).items():
        if key in result["variants"]:
            continue
        initial = None if "scale" in options else fits
        result["variants"][key] = contrast(a, initial=initial, **options)[0]
        save(partial, [result, fits])
        print(label, key, "done", flush=True)
    del a
    result["original"] = original(load(names, False, folder))
    save(FIT / f"{label}.json", result)
    partial.unlink()


def quietness(month):
    """Not pre-registered. Change by plies since the last capture or promotion, and with that also balanced."""
    a = load([f"{month}-{i:03}" for i in range(RUNS)], True)
    spans = dict(plies1to3=(1, 3), plies4to7=(4, 7), plies8up=(8, 999), plies12up=(12, 999))
    out = {k: contrast(a, select=(a["age"] >= lo) & (a["age"] <= hi))[0] for k, (lo, hi) in spans.items()}
    out["balanced"] = contrast(a, age=True)[0]
    save(FIT / f"{month}-quiet.json", out)
    print(month, "quiet done", flush=True)


def rules(month):
    names = [f"{month}-{i:03}" for i in range(0, RUNS, 3)]
    data.IDS[:] = names
    a = spill(data.load(names))
    keys = data.features(a)
    rows = contrasts(keys)
    out = []
    for phase in range(3):
        part = spill(a[a["phase"] == phase])
        x = spill(design(part, keys))
        b = flex(x, part["y"])
        average = matrix(keys, totals(names, phase))[0]
        effects, gradient = ratio(b[NC:-3], average, rows)
        cov = information(x, part["y"], b)[1][NC:-3, NC:-3]
        out.append(dict(n=len(part), effect=effects, points=expit(curve(rows @ b[NC:-3], b[-3:])[0]) - .5,
                        se=np.sqrt(np.diag(gradient[:, 1:] @ cov @ gradient[:, 1:].T))))
        del x
    save(FIT / f"{month}-rules.json", dict(rules=RULES, stages=out))
    print(month, "rules done", flush=True)


def combine(values, errors, player=None, tests=1):
    """Equal months. Use the widest of the clustered, between-month and player intervals."""
    values, errors = np.array(values, float), np.array(errors, float)
    k, tail = len(values), 1 - .025 / tests
    model = np.sqrt((errors**2).sum(axis=0)) / k
    between = values.std(axis=0, ddof=1) / np.sqrt(k)
    widths = [norm.ppf(tail) * model, t.ppf(tail, k-1) * between]
    if player is not None:
        widths.append(norm.ppf(tail) * player)
    return dict(mean=values.mean(axis=0), half=np.max(widths, axis=0), modelSE=model, monthSE=between)


def player_error():
    """Dyadic clustering over every census game, for the average of the monthly contrasts."""
    def column(key):
        for m in MONTHS:
            with np.load(FIT / f"{m}.npz") as part:
                yield part[key]

    def find(values, groups):
        return np.concatenate([np.searchsorted(values, g).astype(np.int32) for g in groups])

    players = np.empty(0, "<u8")
    for key in ("white", "black"):
        for ids in column(key):
            players = np.union1d(players, ids)
    u, v = find(players, column("white")), find(players, column("black"))
    n = len(players)
    del players
    pairs = np.minimum(u, v).astype(np.int64) * n + np.maximum(u, v)
    distinct = pairs.copy()
    distinct.sort()
    distinct = distinct[np.r_[True, distinct[1:] != distinct[:-1]]]
    pairs = find(distinct, np.array_split(pairs, 50))
    del distinct
    out = []
    for i in range(6):
        col = np.concatenate([part[:, i] for part in column("influence")]) / len(MONTHS)
        incident = np.bincount(u, col, n) + np.bincount(v, col, n)
        pair = np.bincount(pairs, col)
        out.append(np.sqrt(max(0, incident @ incident - pair @ pair)))
    return np.array(out), n, len(u)


def verdict(mean, half, others, margin):
    small = abs(mean) + half <= margin
    if abs(mean) > half:
        direction = "rises" if mean > 0 else "falls"
        if any(np.sign(o) != np.sign(mean) for o in others.values()):
            direction = "leans up" if mean > 0 else "leans down"
        return direction + (", small" if small else "")
    return "no material change" if small else "unresolved"


def table(parts, field="rates", error="se", **options):
    return combine([p[field] for p in parts], [p[error] for p in parts], **options)


def accepted(marks):
    return sum(json.loads(mark.read_text())["counts"]["accepted"] for mark in marks)


def contributing(names):
    """Games accepted, games behind the overall rates, and games behind the late-minus-early contrast."""
    overall = contrast_games = 0
    for name in names:
        raw = np.fromfile(OUT / f"{name}.bin", RAW)
        raw = raw[(raw["age"] > 0) & (raw["check"] == 0)]
        overall += len(np.unique(raw["game"][raw["keep"] == 0]))
        matched = (raw["keep"] > 0) & (raw["ply"] >= 35) & (raw["ply"] <= 60) & (raw["phase"] != 1)
        contrast_games += len(np.unique(raw["game"][matched]))
    return dict(accepted=accepted([OUT / f"{n}.json" for n in names]), overall=overall, contrast=contrast_games)


def pool():
    months = [json.loads((FIT / f"{m}.json").read_text()) for m in MONTHS]
    player, players, games = player_error()
    primary = [m["primary"] for m in months]
    main = table(primary, "change", "changeSE", player=player, tests=4)
    checks = {k: table([m["variants"][k] for m in months], "change", "changeSE") for k in months[0]["variants"]}
    core = [k for k in checks if k != "noTimeForfeit"]
    assert len(core) == 15
    verdicts = {}
    for i, piece in enumerate(PIECES, 1):
        others = {k: checks[k]["mean"][i] for k in core}
        verdicts[piece] = dict(
            verdict=verdict(main["mean"][i], main["half"][i], others, SMALL[i-1]),
            disagree=[k for k, v in others.items() if np.sign(v) != np.sign(main["mean"][i])])
    first = [m["original"] for m in months]
    result = dict(
        months=MONTHS, games=contributing([f"{m}-{i:03}" for m in MONTHS for i in range(RUNS)]),
        recentGames=contributing(sorted(json.loads(Path("results/recent-sources.json").read_text()))),
        allStageGames=games, allStagePlayers=players, playerSE=player,
        primary=dict(bonferroni=main, interval95=table(primary, "change", "changeSE", player=player),
                     byMonth=[p["change"] for p in primary], byMonthSE=[p["changeSE"] for p in primary],
                     stages=[table([p["stages"][i] for p in primary]) for i in range(3)],
                     score=[table([p["stages"][i] for p in primary], "score", "scoreSE") for i in range(3)]),
        variants=checks, verdicts=verdicts,
        original=dict(overall=table([f["overall"] for f in first]),
                      change=table(first, "change", "changeSE"),
                      stages=[table([f["stages"][i] for f in first]) for i in range(3)],
                      score=[table([f["stages"][i] for f in first], "score", "scoreSE") for i in range(3)],
                      groups={k: table([f["groups"][k] for f in first]) for k in first[0]["groups"]}))
    recent = FIT / "recent.json"
    if recent.exists():
        result["recent"] = json.loads(recent.read_text())
    if (FIT / f"{MONTHS[-1]}-quiet.json").exists():
        monthly = [json.loads((FIT / f"{m}-quiet.json").read_text()) for m in MONTHS]
        result["quietness"] = {k: dict(change=table([m[k] for m in monthly], "change", "changeSE"),
                                       stages=[table([m[k]["stages"][i] for m in monthly]) for i in range(2)],
                                       n=[sum(m[k]["stages"][i]["n"] for m in monthly) for i in range(2)])
                               for k in monthly[0]}
    if (FIT / f"{MONTHS[-1]}-rules.json").exists():
        monthly = [json.loads((FIT / f"{m}-rules.json").read_text())["stages"] for m in MONTHS]
        tests = round(.05 / (2 * norm.sf(CUTOFF)))
        result["rules"] = dict(names=RULES, tests=tests, stages=[
            dict(**table([m[i] for m in monthly], "effect", "se", tests=tests),
                 points=np.mean([m[i]["points"] for m in monthly], axis=0)) for i in range(3)])
    save("results/census.json", result)


def main():
    action, *labels = sys.argv[1:]
    if action == "pool":
        return pool()
    for label in labels:
        if action == "rules":
            rules(label)
        elif action == "quiet":
            quietness(label)
        elif label == "recent":
            fit(label, sorted(json.loads(Path("results/recent-sources.json").read_text())))
        else:
            fit(label, [f"{label}-{i:03}" for i in range(RUNS)])


if __name__ == "__main__":
    main()
