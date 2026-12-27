# What is a chess piece worth?

**Short answer.** For players rated 1000–2499 in blitz and rapid, in quiet positions:

| Pawn | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1 | 2.99 ± 0.01 | 3.20 ± 0.01 | 4.98 ± 0.02 | 10.41 ± 0.04 |

These come from 17.6 million games. **In pawn units, there is no consistent direction of change as the board empties.** Across whole games, pieces are worth fewer pawns late on. At the same move number, knights and rooks are worth more late on average. After eight half-moves without a capture or promotion, neither shows a clear rise.

There is no single "true" value. These are averages. Position features (activity, threats, pawn structure, king safety) improve predictions far more than stage-specific values do: about 46 times as much on games from January 2026 and 50 times on games from May 2026.

± is an approximate 95% interval throughout. It covers chance in the sample of games. It does not cover the choice of model or of which positions count.

## How it works

The model learns from results instead of from an engine or a textbook. It asks: with everything else equal, how much does one extra piece raise a player's expected score (win 1, draw ½, loss 0)?

    m = pawns + a·knights + b·bishops + c·rooks + d·queens     (White minus Black)
    log-odds of White's score = f(m) + rating gap + clocks + turn + colour

- **a, b, c and d** are the piece values, learned with the pawn fixed at 1.
- **f** is a learned curve that can only rise. It flattens for big leads, because going from +9 to +12 barely changes the result. Without it, a straight-line model exaggerates the late drop in the queen's value. We confirmed this on simulated games with known values.
- **Quiet** means not in check and not directly after a capture or promotion. A piece captured mid-trade is often about to be won back, so counting it would understate the piece.
- **Stages** count knights, bishops, rooks and queens on the board: early 10 or more, middle 5–9, late 4 or fewer.

| Data | Months | Games accepted | Positions |
|---|---|---|---|
| Census, values only | 12 other months, February 2024 to August 2025 | 19,876,208 | 28,801,689 overall, 74,078,831 at matched timing |
| Census check | June to November 2026 | 1,901,857 | 2,739,711 overall, 7,047,283 at matched timing |
| Training | January and May 2025 | 1,014,930 | 2,298,948 |
| Tuning | September 2025 | 257,566 | 582,116 |
| Final test, models already frozen | January 2026 | 380,003 | 861,079 (833,360 scored after removing repeated boards) |
| Follow-up test, both reviewers frozen | May 2026 | 382,363 | 860,731 (829,495 scored) |

Not every accepted census game has a usable position. The overall values rest on 17,553,889 games, and the early-to-late change at matched timing on 11,534,848 (1,677,350 and 1,098,449 in the check).

The census estimates the values, stages and rules below. The other sets fitted and tested the reviewer.

## Does value change during the game?

**In expected score, yes.** Every piece adds more as the board empties. Percentage points gained from an even position, quiet positions:

| | Early | Middle | Late |
|---|---|---|---|
| Pawn | 4.6 | 8.6 | 15.4 |
| Knight | 15.6 | 23.5 | 31.0 |
| Bishop | 17.0 | 24.4 | 31.5 |
| Rook | 22.4 | 30.7 | 38.3 |
| Queen | 38.8 | 41.4 | 43.5 |

The margins are 0.4 points or less.

**In pawns, it depends on which positions you compare.** Across whole games, pieces get cheaper:

| | Early | Middle | Late |
|---|---|---|---|
| Knight | 3.50 ± 0.04 | 3.29 ± 0.01 | 2.62 ± 0.01 |
| Bishop | 3.86 ± 0.04 | 3.48 ± 0.02 | 2.70 ± 0.02 |
| Rook | 5.32 ± 0.07 | 5.15 ± 0.02 | 4.53 ± 0.02 |
| Queen | 13.17 ± 0.19 | 11.27 ± 0.06 | 8.85 ± 0.04 |

That compares openings with long, still undecided endgames. To compare like with like, we used moves 18–30 and gave every stage exactly the same mix of move numbers. The direction reverses:

| Same move timing | Early | Middle | Late | Change | Change, June–November 2026 |
|---|---|---|---|---|---|
| Knight | 2.83 ± 0.04 | 3.35 ± 0.02 | 3.31 ± 0.03 | **+0.47 ± 0.06** | +0.58 ± 0.15 |
| Bishop | 3.22 ± 0.04 | 3.55 ± 0.02 | 3.34 ± 0.03 | **+0.12 ± 0.06** | +0.20 ± 0.16 |
| Rook | 4.45 ± 0.07 | 5.23 ± 0.03 | 5.40 ± 0.04 | **+0.95 ± 0.10** | +1.04 ± 0.24 |
| Queen | 10.53 ± 0.21 | 11.22 ± 0.06 | 11.05 ± 0.10 | **+0.52 ± 0.30** | +0.98 ± 0.68 |

The change column uses a stricter interval, because four pieces are tested together. The rules for each verdict were set before any of these games were extracted:

- **Knight and rook: rise.** All 15 cross-checks agree, as do all 12 months and the 2026 games. Most of the rise comes between early and middle.
- **Bishop: leans up, but small.** One cross-check disagrees: with at least four plies since a capture, the change is −0.072 ± 0.071.
- **Queen: leans up.** The same cross-check gives −0.02 ± 0.37.
- **Bishop over knight:** the bishop's lead shrinks from 0.39 pawns to 0.03 at matched timing. All 15 cross-checks agree.

| Change, early to late | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| Also balancing speed and rating band | +0.46 ± 0.05 | +0.08 ± 0.05 | +0.89 ± 0.08 | +0.32 ± 0.24 |
| Moves 16–20 only | +0.51 ± 0.15 | +0.09 ± 0.16 | +0.96 ± 0.21 | +0.57 ± 0.60 |
| Moves 21–25 only | +0.55 ± 0.08 | +0.19 ± 0.08 | +1.05 ± 0.11 | +0.83 ± 0.27 |
| Moves 26–30 only | +0.44 ± 0.06 | +0.09 ± 0.07 | +0.90 ± 0.10 | +0.38 ± 0.32 |
| At least four plies since a capture | +0.31 ± 0.07 | −0.07 ± 0.07 | +0.57 ± 0.11 | −0.02 ± 0.37 |
| Stages set by the smaller side's pieces | +0.34 ± 0.04 | +0.07 ± 0.05 | +0.81 ± 0.07 | +0.16 ± 0.26 |
| No promotion so far | +0.47 ± 0.05 | +0.12 ± 0.05 | +0.95 ± 0.08 | +0.49 ± 0.24 |
| Lead of at most 3 | +0.49 ± 0.05 | +0.13 ± 0.05 | +0.93 ± 0.08 | +1.22 ± 0.28 |
| Curve scale × 0.7 | +0.48 ± 0.05 | +0.12 ± 0.05 | +0.96 ± 0.08 | +0.55 ± 0.23 |
| Curve scale × 1.5 | +0.47 ± 0.05 | +0.11 ± 0.05 | +0.94 ± 0.08 | +0.51 ± 0.24 |
| No clock terms | +0.42 ± 0.05 | +0.04 ± 0.05 | +0.97 ± 0.08 | +0.54 ± 0.25 |
| Mean rating 1700 or more | +0.53 ± 0.06 | +0.15 ± 0.07 | +0.91 ± 0.10 | +0.52 ± 0.30 |
| Mean rating below 1700 | +0.40 ± 0.08 | +0.08 ± 0.08 | +0.99 ± 0.16 | +0.64 ± 0.39 |
| Blitz | +0.49 ± 0.06 | +0.12 ± 0.06 | +0.93 ± 0.09 | +0.33 ± 0.28 |
| Rapid | +0.44 ± 0.10 | +0.10 ± 0.11 | +0.98 ± 0.16 | +0.81 ± 0.45 |
| No time forfeits (audit only) | +0.55 ± 0.05 | +0.14 ± 0.05 | +1.08 ± 0.08 | +0.85 ± 0.24 |

**The rise fades in settled positions.** A later check found this in one month, so we ran it on all twelve. This check was not planned in advance:

| Since the last capture or promotion | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1–3 half-moves | +0.66 ± 0.05 | +0.30 ± 0.05 | +1.27 ± 0.08 | +0.97 ± 0.23 |
| 4–7 | +0.47 ± 0.06 | +0.07 ± 0.07 | +0.83 ± 0.10 | +0.29 ± 0.40 |
| 8 or more | +0.08 ± 0.11 | −0.31 ± 0.12 | +0.12 ± 0.20 | −0.62 ± 0.59 |
| 12 or more, part of the row above | −0.09 ± 0.24 | −0.46 ± 0.25 | −0.23 ± 0.44 | −1.04 ± 0.99 |
| All, balanced on this time too, with 12 or more as one group | +0.54 ± 0.05 | +0.16 ± 0.05 | +0.99 ± 0.08 | +0.56 ± 0.23 |

After eight quiet half-moves the knight and rook show no clear change, and the bishop falls. The intervals still allow a rise of up to about 0.2 pawns for the knight and 0.3 for the rook. About a quarter of the matched positions are that settled. One possible reason is that a lead just after captures is often about to be won back, which would make pieces look cheap early on. We have not tested that. Settled positions also differ in other ways, such as closed pawn structures.

So neither "pieces lose value as they come off the board" nor "pieces gain value" is a general rule in pawn units. The whole-game and matched comparisons differ in timing, in how positions are drawn and in which games last long enough to count, so we cannot pin the gap between them on one cause. The one change that shows up in every comparison is that the bishop's advantage over the knight shrinks.

This controls when a position occurred, not why the pieces came off. It does not show that trading causes the change.

Our earlier, smaller comparison could not settle this. It gave the knight +0.65 ± 0.50 in training, −0.11 ± 0.96 in January 2026 and +0.07 ± 0.80 in May 2026. The census result lies inside all three.

## Does it depend on the players?

Stronger players' results put a lower price on every piece, most of all the queen:

| Mean rating | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1000–1399 | 3.11 ± 0.02 | 3.39 ± 0.03 | 5.29 ± 0.04 | 11.31 ± 0.10 |
| 1400–1799 | 3.05 ± 0.02 | 3.25 ± 0.02 | 5.06 ± 0.03 | 10.50 ± 0.06 |
| 1800–2199 | 2.97 ± 0.02 | 3.14 ± 0.02 | 4.80 ± 0.03 | 9.90 ± 0.06 |
| 2200–2499 | 2.91 ± 0.05 | 3.04 ± 0.05 | 4.61 ± 0.07 | 9.40 ± 0.19 |

Blitz and rapid agree to within 0.06 pawns for every piece.

## When does a piece's value change?

From a third of the census games, on all sampled boards, including checks and positions just after a capture. Each cell shows pawns, then percentage points of expected score. A dash means the interval, adjusted for testing 63 effects together, includes zero.

| Rule | Early | Middle | Late |
|---|---|---|---|
| Passed pawn, one step from promoting | +0.87 (2.8) | +1.74 (10.3) | +2.46 (26.7) |
| Passed pawn, two steps away | +0.98 (3.2) | +1.22 (7.3) | +1.35 (17.1) |
| Bishop pair, shared by both bishops | +0.30 (0.9) | +0.48 (2.9) | +0.43 (5.8) |
| Knight outpost | +0.64 (2.1) | +0.48 (2.9) | +0.22 (3.0) |
| Rook on an open file | +0.70 (2.2) | +0.58 (3.5) | +0.26 (3.6) |
| Pawn behind another on its file | −0.38 (−1.2) | −0.18 (−1.1) | −0.16 (−2.2) |
| Piece pinned to its king | −0.22 (−0.7) | −0.52 (−3.1) | −0.12 (−1.7) |
| One more active square for a knight | +0.17 (0.5) | +0.17 (1.0) | +0.08 (1.1) |
| King one step farther from the edge | −0.93 (−3.0) | +0.40 (2.4) | +0.29 (3.9) |

- **Open files:** the late drop in pawns is the pawn getting dearer. In expected score the file is worth slightly more late.
- **King:** moving away from the edge costs points early and gains them later. The feature gives e1 and g1 the same score, so it says nothing about castling.

## Did it hold up?

| Check, set before the test was opened | Result |
|---|---|
| Stage-specific rates beat fixed rates on later games | **Pass, but tiny.** Log loss improves by 0.00025 ± 0.00005 on quiet boards. It also holds on all boards and for unseen players. |
| Early-to-late drop in pawns is clear under all 13 filters | **Bishop and queen pass. Knight and rook fail.** The filters did not include matching by move timing, which removes the clear drop. |
| Withheld trade, rook against bishop and pawn | **Pass.** Predicted 57.9%, actual 57.7% ± 1.8 over 2,694 positions. The 1/3/3/5/9 scale said 60.5%. |
| Per-piece values agree with Stockfish 16 better than a simple baseline (mobility for pieces, pawn rank for pawns) | **Pass overall, but weak.** 59.0% against 56.4%, where guessing gives 50%. |

| Model, quiet positions, January 2026 | Log loss, lower is better |
|---|---|
| Ratings, clocks and turn only | 0.65778 |
| Classic 1/3/3/5/9, separate curve per stage | 0.58995 |
| Learned values, same at every stage, separate curve per stage | 0.58939 |
| Learned values by stage | 0.58914 |
| Learned values plus position | 0.57758 |

With a separate curve per stage, the classic scale is nearly as good as the learned one for predicting results.

The original models repeated on May 2026. Stage-specific rates again gained 0.00025 ± 0.00005 on quiet boards. The withheld trade scored 56.8% ± 1.9 over 2,611 positions, against 57.9% predicted and 60.5% on the 1/3/3/5/9 scale.

## Follow-up: a refined reviewer

After January we built a second reviewer, froze it, and set its rules before looking at any May 2026 result. It recognises a piece that has just captured and can be taken straight back, and it adds terms for pawn activity. A separate step recalibrates the predicted score on quiet and other boards.

| Check on May 2026 | Result |
|---|---|
| Predicts results better on quiet and on all boards | **Pass, but tiny.** Log loss improves by 0.00021 ± 0.00006 on quiet boards and 0.00023 ± 0.00005 on all boards. |
| Recalibrated score improves it further | **Pass.** Another 0.00061 ± 0.00010 on quiet boards and 0.00050 ± 0.00007 on all boards. |
| Ranks like pieces closer to Stockfish 16 than the original did | **Fail.** 59.5% against 60.0% overall, a change of −0.5 ± 0.5 points. On quiet boards it was worse: 58.5% against 59.3%, a change of −0.8 ± 0.7. |

The original reviewer underrated small leads. Sides 2–3 points ahead in quiet middle positions scored 69.9% in May. The original predicted 66.9%, the refined model 66.9% and the recalibrated score 69.3%. The new terms did not fix this; the recalibration closed most of the gap.

The replay uses the refined model, because it met the rule set in advance. Its piece-by-piece numbers are no more trustworthy than the original's.

## What to be careful about

- **Per-piece numbers in the reviewer are rough.** On 5,941 fresh pairs from May 2026 the refined reviewer matched Stockfish 59.5% of the time, against 57.0% for the simple baseline and 50% for guessing. For pawns it matched 52.4%, below the baseline's 53.2%. Stockfish agrees with its own deeper search 83.0% of the time, so noise in the engine explains only part of the gap.
- **The small margins are about chance only.** Changing the definition of a stage or a quiet position can move a value by more than its ±, as the cross-checks show.
- **These are associations.** Sacrifices, resignations, time trouble and which games reach an ending all affect them. They do not say what a particular trade will cause.
- **They describe human play** at this level and speed, not perfect play, classical chess or master games.
- **The king has no exchange value**, since it can never be traded.

## Checks that changed the results

Trying to break the study changed it several times:

- A straight-line model exaggerated the drop in the late queen's value, so the model now learns a curve.
- The drop in pawns turned out to depend on move timing.
- The sampling had biased the first version of the timing comparison.
- An early headline, that knights and rooks rise at the same move number, was too strong. The rise fades in settled positions.

The Rust replay program matched all 4,602,874 rows of the original JavaScript one. The census code reproduced the earlier published values from the earlier games before it saw new ones. The pooled census values, margins and verdicts were recomputed from the monthly fits, with no error that changes a published estimate.

Refitting the original models from scratch on the same machine reproduced all 8,264 saved numbers exactly.

Full rules and amendments are in `PROTOCOL.md`. Numbers are in `results/`.
