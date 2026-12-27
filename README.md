# What is a chess piece worth?

Every beginner learns the same values: knight 3, bishop 3, rook 5, queen 9. This project measures them from the results of 17.6 million rated Lichess games, without asking an engine.

![Measured piece values against the textbook ones](docs/values.svg)

| Pawn | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1 | 2.99 ± 0.01 | 3.20 ± 0.01 | 4.98 ± 0.02 | 10.41 ± 0.04 |

± is a 95% interval. It covers chance only, not the choice of model or positions.

## What came out

- **The textbook values hold up, except for the queen.** She is worth almost a pawn and a half more.
- **An extra pawn matters about three times as much late in the game.** It adds 4.6 percentage points to the expected score early and 15.4 late.
- **Lower-rated games put a higher price on the queen.** She is worth 11.3 pawns at 1000–1399 and 9.4 at 2200 and above.
- **Pieces have no general trend in pawns as the board empties.** At the same move number, knights and rooks are worth more late on average. After eight half-moves without a capture or promotion, neither shows a clear rise.

These are averages for human blitz and rapid play. They do not say what a particular trade will cause. The [full report](REPORT.md) has every table, cross-check and caution.

## How it works

1. **Data.** 36 million rated games from 12 months, filtered to blitz and rapid between players rated 1000–2499. A small Rust program replays every move.
2. **Positions.** Random quiet positions: no check, and no capture or promotion on the last move.
3. **Model.** A fractional logistic regression on the result (win 1, draw ½, loss 0):

   ```
   m = pawns + a·knights + b·bishops + c·rooks + d·queens      White minus Black
   log-odds of White's score = f(m) + rating gap + clocks + turn + colour
   ```

   The pawn is fixed at 1, so a, b, c and d come out in pawns. The curve f is learned too. It can only rise, and it flattens for big leads.
4. **Fitting.** Maximum likelihood with L-BFGS, one fit per month, averaged over the months. Errors are clustered by game and checked against the spread between months.

The rules for the main comparisons were [written down](PROTOCOL.md) before the games were extracted. Checks added later are labelled.

## Try the replay

The repository includes an offline page that follows each piece through a game and shows what changed its estimated value. Treat its numbers for single pieces as a rough guide.

![The replay, following a rook through Capablanca vs Tartakower, 1924](docs/replay.png)

With Node 22:

```sh
npm ci
npm run build
```

Then open `dist/index.html` in a browser. It is one file and works offline. Import a PGN or FEN, select a piece, and step through with ← and →. **Try moves** explores a variation. Imported games stay in the browser tab.

## Repository

| Path | Contents |
|---|---|
| [`REPORT.md`](REPORT.md) | Results, checks and cautions |
| [`PROTOCOL.md`](PROTOCOL.md) | Method, decision rules and amendments |
| [`REPRODUCE.md`](REPRODUCE.md) | Commands to rebuild everything from the raw games |
| `study/` | Sampling, fitting and evaluation in Python, JavaScript and Rust |
| `results/` | Saved estimates and data sources |
| `lib/`, `web/` | The replay |
| `tests/` | JavaScript and Python tests |

## Credits and licence

The code is under the [GNU GPL, version 3 or later](LICENSE). Game data come from the [Lichess open database](https://database.lichess.org/) under CC0. The page includes chessops and Colin M. L. Burnett's piece artwork under the GPL. [Example game sources](examples/README.md)
