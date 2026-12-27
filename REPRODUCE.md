# Reproduce the analysis

Use Python 3.12 and Node 22, and run `npm ci` first. Stockfish 16 is needed for the engine checks. Set `STOCKFISH` to its executable path if it is outside your PATH. These commands regenerate the files in `results/`. The archive downloads use byte ranges and verify the stored checksums. Allow several GB of disk space and time for extraction, fitting and search.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest tests.test_study
.venv/bin/python -m study.download
node study/sample.js
node study/features.js
.venv/bin/python tests/audit_data.py 2025-01-00
.venv/bin/python -m study.train
.venv/bin/python -m study.evaluate
.venv/bin/python -m study.engine
.venv/bin/python -m study.matched
```

The original fit uses January and May 2025, tunes on September 2025 and tests on January 2026. The follow-up fits a second reviewer using the 2025 data, then tests both on May 2026.

```sh
.venv/bin/python -m study.train --refine
.venv/bin/python -m study.download --replication
node study/sample.js --replication
node study/features.js --replication
.venv/bin/python tests/audit_data.py 2026-05-00
.venv/bin/python -m study.evaluate --replication
.venv/bin/python -m study.engine --replication
npm run build
```

The census estimates the values in the report from about 20 million more games. It needs a Rust toolchain, a large download, about 20 GB of disk space and at least 3 GB of free memory. Run the loop in Bash. The first command builds the replayer.

```bash
cargo build --release --manifest-path study/replay/Cargo.toml --target-dir data/replay-target
.venv/bin/python -m unittest tests.test_census
.venv/bin/python -m study.census_fetch
.venv/bin/python -m study.download --recent
.venv/bin/python -m study.census_fetch --recent
for month in 2024-{02,04,06,08,10,12} 2025-{02,03,04,06,07,08}; do
  .venv/bin/python -m study.census fit $month
  node study/features.js --census $month
  .venv/bin/python -m study.census rules $month
  .venv/bin/python -m study.census quiet $month
done
.venv/bin/python -m study.census fit recent
.venv/bin/python -m study.census pool
npm run build
```

Each engine check saves the sampled positions, edits, exclusions and raw scores in a compressed CSV. The raw game archives and intermediate arrays are cached under `data/`. Small floating-point differences across machines can change fitted file hashes.
