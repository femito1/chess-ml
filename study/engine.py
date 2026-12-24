"""External check of *order within a pair*, never a source of training outcomes."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chess
import chess.engine
import numpy as np

from .data import MAY, TRAIN, VALID, TEST, block, starts
from .train import save

NODES = 12_000
PER_CELL = 24
ROLES = [chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK]


def remove(board, square):
    alt = board.copy(stack=False)
    alt.remove_piece_at(square)
    alt.castling_rights = alt.clean_castling_rights()
    if not alt.has_legal_en_passant():
        alt.ep_square = None
    return alt


def sample_pairs(name, previous):
    """One random phase, one side/role and one pair per game at most."""
    rng = random.Random(7200 + int(name[-2:]))
    a = block(name)
    group = starts(a["game"])
    chosen = {rng.randrange(lo, hi) for lo, hi in zip(group.tolist(), group[1:].tolist() + [len(a)])}
    cells = defaultdict(list)
    with gzip.open(f"data/sample/{name}.tsv.gz", "rt") as f:
        for i, row in enumerate(csv.DictReader(f, delimiter="\t")):
            if i not in chosen:
                continue
            key = a["board"][i]
            idx = np.searchsorted(previous, key)
            if idx < len(previous) and previous[idx] == key:
                continue
            fen = row["fen"]
            board = chess.Board(fen)
            eligible = [(r, c) for r in ROLES for c in chess.COLORS if len(board.pieces(r, c)) >= 2]
            if not eligible:
                continue
            role, color = rng.choice(eligible)
            sq1, sq2 = rng.sample(list(board.pieces(role, color)), 2)
            cells[int(row["phase"]), chess.piece_name(role)].append(
                (fen, sq1, sq2, int(row["age"]) > 0 and not board.is_check(), int(row.get("captureSquare", -1))))
    for (stage, role), pool in sorted(cells.items()):
        for i, (fen, first, second, quiet, capture) in enumerate(rng.sample(pool, min(PER_CELL, len(pool)))):
            yield dict(window=name, phase=stage, role=role, fen=fen, a=first, b=second,
                       quiet=quiet, deep=i % 5 == 0, captureSquare=capture)


def measure(engine, trial):
    board = chess.Board(trial["fen"])
    owner = board.color_at(trial["a"])
    boards = [board, remove(board, trial["a"]), remove(board, trial["b"])]
    if not all(b.is_valid() for b in boards):
        return dict(trial, status="invalid")
    if any(b.is_game_over() for b in boards):
        return dict(trial, status="terminal")

    def scores(nodes):
        # A unique game token sends ucinewgame before each search, clearing the hash.
        return [engine.analyse(b, chess.engine.Limit(nodes=nodes), info=chess.engine.INFO_SCORE,
                               game=object())["score"].pov(owner).score() for b in boards]

    base, left, right = scores(NODES)
    if None in (base, left, right):
        return dict(trial, status="mate")
    deep = scores(4*NODES) if trial["deep"] else [None]*3
    return dict(trial, status="ok", ownerTurn=board.turn == owner, base=base, left=left, right=right,
                deepBase=deep[0], deepLeft=deep[1], deepRight=deep[2])


def collect(names, previous, path, cache):
    engine = chess.engine.SimpleEngine.popen_uci(path)
    engine.configure({"Hash": 8, "Threads": 1})
    try:
        if engine.id["name"] != "Stockfish 16":
            raise ValueError("The study uses Stockfish 16")
        for name in names:
            file = cache / f"{name}.json"
            if not file.exists():
                records = [measure(engine, pair) for pair in sample_pairs(name, previous)]
                save(file, records)
                print(name, Counter(t["status"] for t in records), flush=True)
    finally:
        engine.quit()


def credit(first, second):
    sign = np.sign(np.where(abs(first) < 1e-9, 0, first)) * np.sign(second)
    return .5 + .5*sign


def assessment(rows, model, baseline_model=None):
    ok = [r for r in rows if r["status"] == "ok"]
    query = json.dumps([[r["fen"], r["a"], r["b"], r.get("captureSquare", -1)] for r in ok])

    def rank_pairs(path):
        raw = subprocess.run(["node", "study/rank.js", path], input=query, text=True,
                             capture_output=True, check=True)
        return json.loads(raw.stdout)

    if baseline_model:
        for trial, original in zip(ok, rank_pairs(baseline_model), strict=True):
            trial["originalDiff"] = original[1]
    for trial, (stage, diff, mobility, rank, danger) in zip(ok, rank_pairs(model), strict=True):
        assert stage == trial["phase"]
        trial.update(diff=diff, mobility=mobility, rank=rank, danger=danger)
    # Deleting A hurts more if eval(without A) is smaller than eval(without B).
    def arr(key):
        return np.array([t[key] for t in ok])
    gap = arr("right") - arr("left")
    role = arr("role")
    deep = np.array([t["deepRight"]-t["deepLeft"] if t["deep"] and
                     None not in (t["deepBase"], t["deepLeft"], t["deepRight"]) else np.nan for t in ok])
    deep_mask = np.isfinite(deep)
    model_score = credit(arr("diff"), gap)
    original = credit(arr("originalDiff"), gap) if baseline_model else None
    baseline = credit(arr("mobility"), gap)
    simple = np.where(role == "pawn", credit(arr("rank"), gap), baseline)

    def metrics(mask):
        m = model_score[mask]
        if not len(m):
            return dict(n=0)
        gain = m - simple[mask]
        result = dict(n=len(m), match=m.mean(), se=m.std()/np.sqrt(len(m)),
                      mobility=baseline[mask].mean(), simple=simple[mask].mean(),
                      gain=gain.mean(), gainSE=gain.std()/np.sqrt(len(m)),
                      modelTies=int((abs(arr("diff")[mask])<1e-9).sum()),
                      engineTies=int((gap[mask] == 0).sum()))
        if original is not None:
            diff = m - original[mask]
            result.update(original=original[mask].mean(), change=diff.mean(), changeSE=diff.std()/np.sqrt(len(m)))
        return result

    checks = dict(all=metrics(np.ones(len(ok), bool)), clear=metrics(abs(gap)>=30),
                  quiet=metrics(arr("quiet")), safe=metrics(arr("quiet") & ~arr("danger")),
                  near=metrics(abs(arr("base")) <= 150), owner=metrics(arr("ownerTurn")),
                  opponent=metrics(~arr("ownerTurn")), deepN=int(deep_mask.sum()),
                  deepMatch=credit(arr("diff")[deep_mask], deep[deep_mask]).mean(),
                  shallowMatch=metrics(deep_mask)["match"],
                  engineStability=credit(gap[deep_mask], deep[deep_mask]).mean())
    return dict(counts=Counter(t["status"] for t in rows), checks=checks,
                roles={r: dict(metrics(role == r), exclusions=Counter(t["status"] for t in rows if t["role"] == r),
                               stages=[metrics((role == r) & (arr("phase") == i)) for i in range(3)])
                       for r in sorted(set(role))})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replication", action="store_true", help="Assess both reviewers on May 2026 pairs")
    replication = parser.parse_args().replication
    ids, prior = (MAY, TRAIN + VALID + TEST) if replication else (TEST, TRAIN + VALID)
    prefix = "results/replication-" if replication else "results/"
    path = os.getenv("STOCKFISH") or shutil.which("stockfish")
    if not path:
        raise SystemExit("Set STOCKFISH to a Stockfish 16 executable")
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    inputs = [Path(__file__), Path("results/sources.json")]
    if replication:
        inputs.append(Path(prefix + "sources.json"))
    key = hashlib.sha256(digest.encode() + b"".join(f.read_bytes() for f in inputs))
    for name in prior + ids:
        key.update(Path(f"data/features/{name}.version").read_bytes())
    cache = Path("data/engine") / key.hexdigest()
    cache.mkdir(parents=True, exist_ok=True)
    previous = np.unique(np.concatenate([block(s)["board"] for s in prior]))
    with ThreadPoolExecutor(2) as pool:
        tasks = [pool.submit(collect, ids[i::2], previous, path, cache) for i in range(2)]
        for task in tasks:
            task.result()
    rows = [t for name in ids for t in json.loads((cache / f"{name}.json").read_text())]
    if replication:
        report = assessment(rows, "results/reviewer.json", "results/model.json")
        report["reviewerHash"] = hashlib.sha256(Path("results/reviewer.json").read_bytes()).hexdigest()
    else:
        report = assessment(rows, "results/model.json")
    report["modelHash"] = hashlib.sha256(Path("results/model.json").read_bytes()).hexdigest()
    report.update(engine="Stockfish 16", sha256=digest, nodes=NODES, deepNodes=4*NODES)
    save(prefix + "engine.json", report)
    with gzip.GzipFile(prefix + "pairs.csv.gz", "wb", mtime=0) as file:
        with io.TextIOWrapper(file, encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=sorted({k for t in rows for k in t}))
            writer.writeheader()
            writer.writerows(rows)
    print(report["checks"])


if __name__ == "__main__":
    main()
