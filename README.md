# What is a chess piece worth?

This study estimates exchange rates from the results of rated Lichess blitz and rapid games. Its offline reviewer follows individual pieces through a game and shows which features changed their estimated values.

Read the [results](REPORT.md) and the [method and decision rules](PROTOCOL.md).

## Open the reviewer

The repository includes the fitted weights and study results. With Node 22.22, run these commands from the repository root.

```sh
npm ci
npm run build
npm test
```

Open `dist/index.html` directly in a browser. It is a single offline file. Import a PGN, FEN or Chess Coach JSON record with a `pgn` or `game.pgn` field. Imports stay in memory in the current tab. Select a piece and use ← and →, the graph or automatic playback. **Try moves** explores a variation. **Back to game** restores your selection and the original line.

## Reproduce the analysis

Use Python 3.12 and the same Node installation. Stockfish 16 is needed for the independent checks. Set `STOCKFISH` to its executable path if it is outside your PATH. These commands regenerate the files in `results/`. The archive downloads use byte ranges and verify the stored checksums. Allow several GB of disk space and time for extraction, fitting and search.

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

Each engine check saves the sampled positions, edits, exclusions and raw scores in a compressed CSV. The raw game archives and intermediate arrays are cached under `data/`. Small floating-point differences across machines can change fitted file hashes.

Game data come from the [Lichess open database](https://database.lichess.org/) under CC0. The page includes chessops and Colin M. L. Burnett's piece artwork under the GPL. [Example game sources](examples/README.md)
