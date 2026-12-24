# What is a chess piece worth?

**Short answer.** For players rated 1000–2499 in blitz and rapid, in quiet positions:

| Pawn | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1 | 3.00 ± 0.04 | 3.20 ± 0.05 | 4.96 ± 0.07 | 10.38 ± 0.17 |

There is no single "true" value. These are averages. Position features (activity, threats, pawn structure, king safety) improve predictions far more than stage-specific values do: about 46 times as much on games from January 2026 and 50 times on games from May 2026.

± is an approximate 95% interval throughout.

## How it works

The model learns from results instead of from an engine or a textbook. It asks: with everything else equal, how much does one extra piece raise a player's expected score (win 1, draw ½, loss 0)?

    m = pawns + a·knights + b·bishops + c·rooks + d·queens     (White minus Black)
    log-odds of White's score = f(m) + rating gap + clocks + turn + colour

- **a, b, c and d** are the piece values, learned with the pawn fixed at 1.
- **f** is a learned curve that can only rise. It flattens for big leads, because going from +9 to +12 barely changes the result. Without it, a straight-line model exaggerates the late drop in the queen's value. We confirmed this on simulated games with known values.
- **Quiet** means not in check and not directly after a capture or promotion. A piece captured mid-trade is often about to be won back, so counting it would understate the piece.
- **Stages** count knights, bishops, rooks and queens on the board: early 10 or more, middle 5–9, late 4 or fewer.

| Data | Months | Games | Positions |
|---|---|---|---|
| Training | January and May 2025 | 1,014,930 | 2,298,948 |
| Tuning | September 2025 | 257,566 | 582,116 |
| Final test, models already frozen | January 2026 | 380,003 | 861,079 (833,360 scored after removing repeated boards) |
| Follow-up test, both reviewers frozen | May 2026 | 382,363 | 860,731 (829,495 scored) |

## Does value change during the game?

**In expected score, yes.** Every piece adds more as the board empties. Percentage points gained from an even position, quiet positions:

| | Early | Middle | Late |
|---|---|---|---|
| Pawn | 4.7 | 8.7 | 15.5 |
| Knight | 15.7 | 23.7 | 31.2 |
| Bishop | 17.2 | 24.6 | 31.7 |
| Rook | 22.8 | 30.8 | 38.4 |
| Queen | 39.3 | 41.3 | 43.4 |

**In pawns, the obvious answer is misleading.** Pieces seem to get cheaper as the game goes on:

| | Early | Middle | Late |
|---|---|---|---|
| Knight | 3.52 ± 0.15 | 3.30 ± 0.06 | 2.61 ± 0.05 |
| Bishop | 3.90 ± 0.16 | 3.49 ± 0.07 | 2.70 ± 0.05 |
| Rook | 5.45 ± 0.30 | 5.13 ± 0.11 | 4.51 ± 0.08 |
| Queen | 12.98 ± 0.78 | 11.24 ± 0.25 | 8.80 ± 0.18 |

That compares openings with long, still undecided endgames. To compare like with like, we used moves 18–30, gave every stage exactly the same mix of move numbers, and corrected for short stages being oversampled. The steep fall is gone:

| Same move timing | Early | Middle | Late | Change |
|---|---|---|---|---|
| Knight, training | 2.75 ± 0.42 | 3.35 ± 0.10 | 3.39 ± 0.27 | +0.65 ± 0.50 |
| Knight, January 2026 | 3.19 ± 0.88 | 3.28 ± 0.17 | 3.08 ± 0.39 | −0.11 ± 0.96 |
| Knight, May 2026 | 2.83 ± 0.70 | 3.29 ± 0.17 | 2.90 ± 0.39 | +0.07 ± 0.80 |
| Bishop, training | 3.28 ± 0.46 | 3.50 ± 0.11 | 3.46 ± 0.26 | +0.19 ± 0.53 |
| Rook, training | 4.38 ± 0.72 | 5.16 ± 0.17 | 5.53 ± 0.38 | +1.15 ± 0.81 |
| Queen, training | 9.69 ± 1.98 | 11.13 ± 0.39 | 11.10 ± 0.88 | +1.41 ± 2.17 |

So "pieces lose value as they come off the board" is not supported. The reverse is not established either: the knight and rook rise in the training games, but neither later month confirms it, and the margins are wide. Much of the apparent fall comes from the pawn, which adds about 6 points of expected score early and 13 late even at matched timing.

The January version of this comparison was exploratory. For May, the knight contrast and its corrections were fixed before we looked at the results. Without the sampling correction the training knight would have seemed to rise by 1.15 ± 0.43. Also balancing game speed and player rating gives +0.79 ± 0.49 in training and −0.00 ± 0.84 in May. This controls when a position occurred, not why the pieces came off.

## When does a piece's value change?

These directions held in both training months and both rating groups, with intervals adjusted for testing many rules together. Each cell shows pawns, then percentage points of expected score.

| Rule | Early | Middle | Late |
|---|---|---|---|
| Passed pawn, one step from promoting | +0.87 (2.9) | +1.51 (9.3) | +2.38 (26.3) |
| Passed pawn, two steps away | +0.88 (3.0) | +1.20 (7.4) | +1.31 (16.8) |
| Bishop pair, shared by both bishops | +0.25 (0.8) | +0.50 (3.1) | +0.42 (5.8) |
| Knight outpost | +0.55 (1.8) | +0.44 (2.8) | +0.23 (3.2) |
| Rook on an open file | +0.76 (2.6) | +0.53 (3.3) | +0.26 (3.5) |
| Pawn behind another on its file | −0.37 (−1.2) | −0.21 (−1.3) | −0.17 (−2.3) |
| Piece pinned to its king | −0.18 (−0.6) | −0.54 (−3.4) | −0.13 (−1.8) |
| One more active square for a knight | +0.16 (0.5) | +0.17 (1.1) | +0.09 (1.2) |

- **Bishop over knight:** the bishop's edge shrinks from about 0.4 pawns to 0.1. This held under all 13 ways of filtering the training positions.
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
- **These are associations.** Sacrifices, resignations, time trouble and which games reach an ending all affect them. They do not say what a particular trade will cause.
- **They describe human play** at this level and speed, not perfect play, classical chess or master games.
- **The king has no exchange value**, since it can never be traded.

## Independent challenge

A separate Claude Opus 5.6 agent challenged the design, the code and the claims. It changed the results three times. It found that a straight-line model exaggerated the drop in the late queen's value, that the drop in pawns depended on move timing, and that our sampling had biased the first version of that timing comparison. It found no arithmetic errors in the fitting and evaluation code, and later reproduced the engine comparison from the saved pairs.

Refitting the original models from scratch on the same machine reproduced all 8,264 saved numbers exactly.

Full rules and amendments are in `PROTOCOL.md`. Numbers are in `results/`.
