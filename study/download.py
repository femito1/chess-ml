"""Reproducible, stratified byte ranges from Lichess's public CC0 pzstd files."""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path
from urllib.request import Request, urlopen

import zstandard as zstd

# Bytes in the source file and number of non-overlapping strata.
ARCHIVES = {
    "2025-01": (32_870_953_370, 32),
    "2025-05": (30_673_986_651, 32),
    "2025-09": (28_334_624_323, 16),
    "2026-01": (30_661_381_578, 24),
}
REPLICATION = {"2026-05": (29_689_176_290, 24)}
# The recent check of the large census. See study/census.py.
RECENT = {
    "2026-06": (28_241_946_492, 20),
    "2026-07": (29_051_046_504, 20),
    "2026-08": (30_145_862_359, 20),
    "2026-09": (29_224_520_887, 20),
    "2026-10": (30_982_323_881, 20),
    "2026-11": (30_885_485_643, 20),
}
MARKER = b"P*M\x18\x04\x00\x00\x00"
FRAME = 32 * 1024**2
WINDOW = 15 * 1024**2


def windows(archives=ARCHIVES):
    rng = random.Random(314159)
    for month, (total, count) in archives.items():
        for i in range(count):
            start = rng.randrange(total * i // count, total * (i+1) // count - WINDOW)
            yield f"{month}-{i:02}", start, total


def frames(block):
    """Keep the first two *complete* consecutive frames, with checksums."""
    start = pos = block.index(MARKER)
    for _ in range(2):
        if block[pos:pos+8] != MARKER or block[pos+12:pos+16] != b"\x28\xb5\x2f\xfd":
            raise ValueError("unknown pzstd format")
        end = pos + 12 + int.from_bytes(block[pos+8:pos+12], "little")
        if end > len(block):
            raise ValueError("range too small")
        raw = zstd.ZstdDecompressor().decompress(block[pos+12:end], max_output_size=FRAME)
        if len(raw) != FRAME:
            raise ValueError("unexpected uncompressed size")
        pos = end
    return start, block[start:end]


def download(name, start, total):
    url = f"https://database.lichess.org/standard/lichess_db_standard_rated_{name[:7]}.pgn.zst"
    span = f"{start}-{start+WINDOW-1}"
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers={"Range": f"bytes={span}"}), timeout=75) as response:
                if response.status != 206 or response.headers["Content-Range"] != f"bytes {span}/{total}":
                    raise ValueError("archive changed or missing range support")
                offset, pair = frames(response.read(WINDOW))
                return start + offset, pair
        except (OSError, EOFError) as e:
            if attempt == 3:
                raise
            print(name, "retry", e, flush=True)
            time.sleep(3 * (attempt+1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--replication", action="store_true", help="Download the separate May 2026 sample")
    parser.add_argument("--recent", action="store_true", help="Download the 2026 check for the census")
    args = parser.parse_args()
    if args.recent:
        archives, folder, file = RECENT, "data/recent", "results/recent-sources.json"
    elif args.replication:
        archives, folder, file = REPLICATION, "data/replication", "results/replication-sources.json"
    else:
        archives, folder, file = ARCHIVES, "data/raw", "results/sources.json"
    raw, manifest = Path(folder), Path(file)
    raw.mkdir(parents=True, exist_ok=True)
    manifest.parent.mkdir(exist_ok=True)
    sources = json.loads(manifest.read_text()) if manifest.exists() else {}
    for name, start, total in windows(archives):
        path = raw / f"{name}.zst"
        if name in sources and path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() == sources[name]["sha256"]:
                continue
        pos, pair = download(name, start, total)
        entry = dict(start=pos, size=len(pair), sha256=hashlib.sha256(pair).hexdigest())
        if name in sources and entry != sources[name]:
            raise ValueError(f"source changed for {name}")
        temp = path.with_suffix(".tmp")
        temp.write_bytes(pair)
        temp.replace(path)
        sources[name] = entry
        temp = manifest.with_suffix(".tmp")
        temp.write_text(json.dumps(sources, indent=2) + "\n")
        temp.replace(manifest)
        print(name, pos, len(pair), flush=True)


if __name__ == "__main__":
    main()
