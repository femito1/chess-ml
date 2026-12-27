"""Extract the large census from Lichess's dataset on Hugging Face. Raw games are not kept.

Build the replayer first:
    cargo build --release --manifest-path study/replay/Cargo.toml --target-dir data/replay-target
"""
import argparse
import gzip
import hashlib
import json
import random
import re
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

import pyarrow as pa
import pyarrow.parquet as pq
import zstandard as zstd

MONTHS = [f"2024-{m:02}" for m in (2, 4, 6, 8, 10, 12)] + [f"2025-{m:02}" for m in (2, 3, 4, 6, 7, 8)]
RUNS, GROUPS = 300, 10
DATASET = "https://huggingface.co/{}datasets/Lichess/standard-chess-games/{}/main/"
REPLAY = "data/replay-target/release/replay"
OUT = Path("data/census")
SOURCES = Path("results/census-sources.json")
COLUMNS = ["Event", "Site", "White", "Black", "WhiteTitle", "BlackTitle", "WhiteElo", "BlackElo",
           "UTCDate", "Termination", "Result", "movetext"]
HEADER = "game white black day wr br rapid flag y ply wc bc age promo phase captureSquare phasePlies fen"


def retry(action):
    for attempt in range(6):
        try:
            return action()
        except (OSError, EOFError) as error:
            if attempt == 5:
                raise
            print("retry", type(error).__name__, error, flush=True)
            time.sleep(4 * 2**attempt)


def get(url, start=None, stop=None):
    headers = {} if start is None else {"Range": f"bytes={start}-{stop-1}"}

    def read():
        with urlopen(Request(url, headers=headers), timeout=90) as response:
            data = response.read()
        if start is not None and len(data) != stop - start:
            raise EOFError("short read")
        return data
    return retry(read)


class Sparse:
    """A read-only file with only some byte ranges present."""
    closed = False

    def __init__(self, size, parts):
        self.size, self.parts, self.at = size, parts, 0

    def readable(self): return True
    def seekable(self): return True
    def writable(self): return False
    def tell(self): return self.at
    def close(self): pass
    def flush(self): pass

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n is None or n < 0 else n
        for start, data in self.parts:
            if start <= self.at and self.at + n <= start + len(data):
                out = data[self.at-start:self.at-start+n]
                self.at += n
                return out
        raise EOFError("range not fetched")


def replay(lines, mode):
    r = subprocess.run([REPLAY, mode], input="\n".join(lines).encode(), capture_output=True, check=True)
    return r.stdout, json.loads(r.stderr)


def renumber(moves):
    """The dataset's October 2024 numbers every move one ply late ("0... d4 { } 1. d6 { }").

    Anything irregular is returned as it is, and the replayer then rejects it.
    """
    if not moves.startswith("0... "):
        return moves
    labels = re.compile(r"(?:^|(?<=} ))\d+\.(?:\.\.)? ")
    ply = -1

    def label(match):
        nonlocal ply
        ply += 1
        late = f"{(ply+1)//2}. " if ply % 2 else f"{ply//2}... "
        if match[0] != late:
            raise ValueError("unexpected move number")
        return f"{ply//2 + 1}... " if ply % 2 else f"{ply//2 + 1}. "
    try:
        return labels.sub(label, moves)
    except ValueError:
        return moves


def save_records(lines, name):
    records, counts = replay(lines, "records")
    path = OUT / f"{name}.bin"
    path.with_suffix(".tmp").write_bytes(records)
    path.with_suffix(".tmp").replace(path)
    return counts


def save_snapshots(lines, name):
    """The original sampler's file, so study/features.js can read it."""
    rows, counts = replay(lines, "snapshots")
    prefix = Path("data/sample") / name
    prefix.parent.mkdir(exist_ok=True)
    Path(f"{prefix}.json").write_text(json.dumps(counts))
    Path(f"{prefix}.tsv.gz").write_bytes(gzip.compress(HEADER.replace(" ", "\t").encode() + b"\n" + rows, 2))
    Path(f"{prefix}.version").write_text(hashlib.sha256(rows).hexdigest())


def plan(month):
    """One file from every consecutive pair, then evenly spread runs with a random offset."""
    year, number = month.split("-")
    listing = json.loads(get(DATASET.format("api/", "tree") + f"data/year={year}/month={number}"))
    files = sorted((f["path"], f["size"], f["lfs"]["oid"]) for f in listing if f["path"].endswith(".parquet"))
    rng = random.Random(f"census {month}")
    chosen = [rng.choice(files[i:i+2]) for i in range(0, len(files), 2)]
    offset = rng.random()
    places = [(i + offset) / RUNS * len(chosen) for i in range(RUNS)]
    return [(*file, [(i, p - k) for i, p in enumerate(places) if int(p) == k])
            for k, file in enumerate(chosen)]


def check(path, oid, run=None):
    """Refuse a file or run that differs from the committed list of sources."""
    if SOURCES.exists():
        known = json.loads(SOURCES.read_text())["files"].get(path)
        if known is None or known["sha256"] != oid or (run is not None and run not in known["runs"]):
            raise ValueError(f"dataset changed: {path}")


def extract(month, path, size, oid, runs):
    check(path, oid)
    names = [f"{month}-{i:03}" for i, _ in runs]
    marks = [OUT / f"{n}.json" for n in names]
    if all(m.exists() for m in marks):
        return
    url = DATASET.format("", "resolve") + path

    def resolve():
        with urlopen(Request(url, headers={"Range": "bytes=0-0"}), timeout=60) as r:
            if int(r.headers["Content-Range"].split("/")[1]) != size:
                raise ValueError("dataset changed")
            return r.url
    direct = retry(resolve)
    tail = get(direct, size - 8, size)
    length = int.from_bytes(tail[:4], "little") + 8
    footer = (size - length, get(direct, size - length, size))
    meta = pq.read_metadata(pa.PythonFile(Sparse(size, [footer]), mode="r"))
    for (index, fraction), name, mark in zip(runs, names, marks):
        if mark.exists():
            continue
        first = int(fraction * (meta.num_row_groups - GROUPS + 1))
        groups = range(first, first + GROUPS)
        spans = []
        for g in (first, first + GROUPS - 1):
            for c in range(meta.num_columns):
                col = meta.row_group(g).column(c)
                at = col.dictionary_page_offset or col.data_page_offset
                spans.append((at, at + col.total_compressed_size))
        start, stop = min(a for a, _ in spans), max(b for _, b in spans)
        block = get(direct, start, stop)
        digest = hashlib.sha256(block).hexdigest()
        check(path, oid, [first, digest[:16]])
        file = pq.ParquetFile(pa.PythonFile(Sparse(size, [footer, (start, block)]), mode="r"), metadata=meta)
        table = file.read_row_groups(groups, columns=COLUMNS, use_threads=False).to_pydict()
        table["UTCDate"] = [d.day for d in table["UTCDate"]]
        table["movetext"] = [renumber(m or "") for m in table["movetext"]]
        lines = ["\t".join("" if v is None else str(v) for v in row)
                 for row in zip(*(table[c] for c in COLUMNS))]
        if index % 3 == 0:
            save_snapshots(lines, name)
        counts = save_records(lines, name)
        if counts.get("accepted", 0) < .4 * counts["total"]:
            raise ValueError(f"unusual data in {name}: {counts}")
        mark.write_text(json.dumps(dict(path=path, file=oid, groups=[first, first + GROUPS],
                                        sha256=digest, counts=counts)))
        print(name, counts["accepted"], flush=True)


def recent():
    """Replay the 2026 windows downloaded by `python -m study.download --recent`."""
    sources = json.loads(Path("results/recent-sources.json").read_text())
    for name, source in sources.items():
        mark = OUT / f"{name}.json"
        if mark.exists():
            continue
        data = Path(f"data/recent/{name}.zst").read_bytes()
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("source mismatch " + name)
        counts = save_records(pgn_lines(data), name)
        mark.write_text(json.dumps(dict(counts=counts)))


def pgn_lines(data):
    second = 12 + int.from_bytes(data[8:12], "little")
    pgn = "".join(zstd.ZstdDecompressor().decompress(part, max_output_size=32 * 1024**2).decode("latin1")
                  for part in (data[12:second], data[second+12:]))
    lines = []
    for record in pgn.split('\n[Event "')[1:-1]:
        tags, _, moves = record.rstrip().partition("\n\n")
        h = dict(re.findall(r'^\[(\w+) "([^"]*)"\]$', tags, re.M))
        h.update(Event=tags[:tags.index('"')], UTCDate=h.get("UTCDate", "")[-2:], movetext=moves)
        if h.get("FEN") or h.get("Variant"):
            h["Site"] = ""  # refused as an unusual setup, as in study/sample.js
        lines.append("\t".join(h.get(c, "") for c in COLUMNS))
    return lines


def manifest():
    """Sources and counts for the whole census, compact enough to commit."""
    total, files = Counter(), {}
    for month in MONTHS:
        for i in range(RUNS):
            run = json.loads((OUT / f"{month}-{i:03}.json").read_text())
            total.update(run["counts"])
            entry = files.setdefault(run["path"], dict(sha256=run["file"], runs=[]))
            entry["runs"].append([run["groups"][0], run["sha256"][:16]])
    return dict(groupsPerRun=GROUPS, counts=dict(total), files=files)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recent", action="store_true")
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.recent:
        return recent()
    for month in MONTHS:
        with ThreadPoolExecutor(args.jobs) as pool:
            list(pool.map(lambda file: extract(month, *file), plan(month)))
        print(month, "complete", flush=True)
    sources = manifest()
    if SOURCES.exists() and json.loads(SOURCES.read_text()) != sources:
        raise ValueError(f"the extracted games differ from {SOURCES}")
    SOURCES.write_text(json.dumps(sources, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
