"""Fit and freeze all models without loading the final test games."""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .context import fit_conversion, train_context
from .data import TRAIN, VALID, design, features, holdout, load, quiet, starts
from .material import material_models, sensitivity, simulate, trade
from .curve import flex


def save(path, result):
    def convert(x):
        if isinstance(x, (np.ndarray, np.generic)):
            return x.tolist()
        raise TypeError(type(x))
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, default=convert, allow_nan=False, indent=2) + "\n")
    tmp.replace(path)


def summary(ids):
    total = Counter()
    for name in ids:
        total.update(json.loads(Path(f"data/sample/{name}.json").read_text()))
    return dict(total)


def exclude_trade(a):
    group = starts(a["game"])
    held = np.logical_or.reduceat(trade(a), group)
    removed = np.repeat(held, np.diff(np.r_[group, len(a)]))
    keep = quiet(a) & ~removed
    models = []
    for ph in range(3):
        part = a[keep & (a["phase"] == ph)]
        models.append(flex(design(part), part["y"]))
    return models, int(held.sum())


def train(ids=TRAIN, validation=VALID):
    a = load(ids)
    recovery = simulate(a)
    print(len(a), "training snapshots. Synthetic recovery passed.", flush=True)
    quiet_models, estimates = material_models(a[quiet(a)])
    print("Pooled rates", estimates["overall"]["rates"], flush=True)
    held_fit, held_games = exclude_trade(a)
    checks, contrasts = sensitivity(a)
    all_models, _ = material_models(a, inference=False)
    print("Material models complete.", flush=True)
    val, _, overlap = holdout(validation, ids)
    position, diagnostics = train_context(a, val, ids)
    model = dict(quiet=quiet_models, all=all_models, held=held_fit, context=position,
                 featureNames=features(a))
    stats = dict(training=summary(ids), validation=summary(validation), validationOverlap=overlap,
                 trainingDays=len(np.unique((a["block"] // 32) * 32 + a["day"])),
                 simulation=recovery, material=estimates, sensitivity=checks, stageContrasts=contrasts,
                 withheldGames=held_games, position=diagnostics)
    return model, stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--refine", action="store_true", help="Fit the follow-up reviewer only")
    if parser.parse_args().refine:
        a = load(TRAIN)
        validation, _, _ = holdout(VALID, TRAIN)
        context, diagnostics = train_context(a, validation, TRAIN, refined=True)
        reviewer = dict(featureNames=features(a, refined=True), context=context, **diagnostics)
        rates = json.loads(Path("results/study.json").read_text())["material"]["overall"]["rates"][:5]
        reviewer["conversion"] = fit_conversion(a, reviewer, rates)
        save("results/reviewer.json", reviewer)
    else:
        model, stats = train()
        save("results/model.json", model)
        save("results/study.json", stats)
