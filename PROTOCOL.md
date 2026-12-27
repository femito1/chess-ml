# Piece values · analysis protocol

Written before fitting on the game outcomes. This is a local analysis plan, not an externally registered trial. Changes after inspecting outcomes belong in the study report.

## What is being measured?

Estimate practical material exchange rates from expected points in rated human games. Within the same phase, what pawn imbalance has the same fitted log-odds contribution as a one-piece imbalance? Keep other counts and the controls fixed. Publish a single pooled rate, rates within each phase and the change in predicted points from a common 50% starting forecast. No inference about optimal play, causal effects of trades, or a universal price for the king.

A separate additive predictor attributes its material and position terms to individual pieces for replay. It must predict previously unseen games better than a phase-specific material model on the same rows. Its attributions are conventions. Counts, piece activities and king safety interact in reality. Independently check whether it typically ranks same-type, same-side pieces in the same order as a controlled Stockfish removal experiment. Report failures as well as successes.

## Data and partition

- Use the CC0 Lichess standard rated pzstd archives. Divide Jan and May 2025 into 32 equal byte strata each, Sep 2025 into 16, Jan 2026 into 24. Take two consecutive complete 32 MiB frames after a seeded random offset per stratum. Drop edge records. Frames cluster games in time. This is a spread of time windows, not a census or a uniform sample of players.
- Train on Jan and May, use September for validation and reserve Jan 2026 for a single final out-of-time assessment. Separate games. For the primary validation and test comparisons remove positions also sampled in earlier months by board, turn, castling and legal en passant. Also score games with both players absent from prior samples.
- Include rated blitz and rapid, ratings 1000–2499 for both players, actual recorded result, normal or timeout, complete usable clocks, no BOT tag, standard initial position and legal main line. Exclude abandoned games. Do not condition on embedded engine evaluations or future moves to classify a board as quiet.
- Draw a uniform nonfinal snapshot after at least ten plies in each phase reached. Count both sides' queens, rooks, bishops and knights together. Early means at least 10, middle 5–9, late at most 4. These are material bands, not opening theory. A game can contribute up to three rows. Late games and long transitions have different selection. Audit alternative boundaries based on the smaller side's count, and on move number.
- The main material estimate uses boards outside check immediately following a noncapture, nonpromotion. Audit all snapshots, at least four plies since a material change and a stricter danger filter. Report coverage. No filter based on a subsequent recapture.

## Estimation and decision criteria

1. Target White's score (win 1, draw ½, loss 0). Fit fractional logistic regression on signed piece counts (White minus Black). Include phase-specific controls for White advantage, turn, player strength difference and clock advantage. Do not penalize the five material slopes in the estimates. Use the joint covariance for ratios with game clustering. Check repeated-player dependence. Suppress poorly supported rates if fewer than 200 imbalanced training rows or the pawn's 95% interval reaches zero.
2. Compare controls, conventional 1/3/3/5/9 with fitted overall and phase scales, freely learned global and phase rates, and a positional model. Use paired per-game clustered uncertainty for mean log loss differences. Report squared score error, calibration and imbalances. Verify recovery on synthetic responses generated with known rates on the observed training design. Check holdout types, strength, clock and speed sensitivities. Separate the predictive benefit of fitting the overall scale in each phase from the benefit of changing exchange rates.
3. For phase claims require a held-out improvement versus the phase-scaled conventional baseline and check stability of specific contrasts. A change in the fitted pawn scale alone is insufficient. Compare to a constant set of learned rates with a separate overall scale per phase. Label changes sensitive to filters or phase boundaries as such.
4. Fit the additive position model on all eligible snapshots, including tactics. Share features with the browser. Fit phase-specific terms for mobility, pawn structure and advancement, bishop pair, rook files, danger, king safety and other board context. Use validation for shrinkage. Attribute interactions explicitly. Use the mean fitted pawn contribution in that phase as its unit. Verify that contributions plus controls reconstruct the model. Never equate a coefficient with the value of an actual capture.
5. Treat individual rules as exploratory. Prefer directions reproduced in both training months and both rating bands, with simultaneous uncertainty for the reported family. Include a failed hypothesis if found. Check whether the engine agrees in a separate paired experiment. Vary search budget on a subset, clear the hash and reject illegal edits. Do not use Stockfish scores as outcome labels or convert its centipawns into the human model's units.

## Amendment after January 2025 training pilots, before validation or test

The unbounded linear material term overpredicted conversion of large leads and undervalued the leading side in close late positions. In a training-only challenge even a constant true exchange vector could appear phase-dependent if converting large leads into points saturated. Keep the linear model as an audit. The primary fit now uses a monotone, nonlinear mapping from signed material index m to the logit of expected score, with additive nuisance controls. Set V = 3 tanh(m/3) and L = 10 tanh(m/10). Learn nonnegative weights on V, L − V and m − L. Each basis has a nonnegative derivative, allowing the far slope to approach zero without forcing a drop. Fix the count coefficient for pawns at one to set the unit. Compare phase-specific rates against **common learned rates with separate flexible curves** as well as conventional piece values with the same flexibility. Apply the same curve family to positional predictions.

Run a second simulation with the same known exchange vector and different degrees of saturation across phases. Check that nominally constant rates are recovered. Report leading-side calibration across conventional lead bins, queen versus rook at different pawn deficits, and repeat the fit excluding boards after a promotion. Compare contextual terms in the two training months and the two rating bands as sign-stability checks. Rules are exploratory and receive simultaneous intervals conditional on the chosen specification. Record time-forfeit exclusions as retrospective descriptions only.

For the independent engine check draw one phase snapshot per game, then one eligible side and like-type pair, before filtering edits. Oversample rare pairs by type and stage, disclose cell counts, and never compare raw centipawns to the pawn unit. Use Stockfish 16 with 12,000 nodes per edited board, one thread and fresh game state, 48,000 on a deterministic subsample. Exclude invalid edits, terminal boards and mate scores, count the exclusions. Compare same-board orderings with ties worth half. Also give agreement away from small engine gaps. Include a control that uses mobility only. No result or engine labels go into the user interface features.

## Amendment after the full training fit, before opening January 2026

The models are frozen (`results/model.json`, SHA-256 `fb5eb3b46be414e0722a240b25d406738caa8268ccee7bd0b01500b51f61e714`). The training sensitivity table shows that the size of the early-to-late fall in piece rates depends on the position filter. With every snapshot included, the knight rate is flat (2.56 early, 2.56 late). After removing checks and fresh captures it falls from 3.52 to 2.61, and after four plies without a material change from 3.92 to 2.45. These decision rules were chosen after seeing that table but before seeing any test outcome.

1. Say that exchange rates vary by stage only if `shape-phase` improves test log loss with a 95% interval above zero in **both** the quiet and the all-snapshot panels, and among quiet games of unseen players. State the size next to the gain from position features.
2. Describe the direction of an individual rate as robust only if its early-to-late change has the same sign and is more than 1.96 standard errors from zero under all thirteen training filters (the first draft of this rule asked for the sign alone, which a change of −0.01 would have passed). Otherwise call it filter-dependent and print the range.
3. Report the withheld rook versus bishop-and-pawn trade whichever model predicts it better.
4. Say that the piece attributions agree with the engine only if they beat the mobility and pawn-rank ordering with a 95% interval above zero. Report the raw match rate too.

## After the test was opened

Rules 1, 3 and 4 were met, with a very small gain for rule 1 and weak engine agreement for rule 4. For rule 2, bishop and queen passed while knight and rook failed. An adversarial review then compared stages at matched move numbers and the fall in pawn units disappeared. `study/matched.py` repeats that comparison on all training data and on the test month. It is exploratory and was not used to change any model.

## Follow-up after January, before analysing May 2026

The first move comparison restricted all phases to plies 35–60. Their mean plies were still 41.3, 47.0 and 53.2 in training. Repeat the comparison by giving all phases exactly the same distribution of plies. Within each ply use the smallest of the three sample counts as the target, divide it by each count for the row weight and omit plies missing a phase. Estimate late minus early with game-clustered uncertainty, conditional on the observed weights. The knight is the primary contrast. Report all four rates, their score equivalents and uncertainty. This controls the timing of the snapshot only. It cannot equate games that trade quickly and slowly.

The original reviewer understated the score of the side ahead on quiet boards. Test a refinement that identifies immediate recaptures and accounts for pawn activity and vulnerability. Use January and May 2025 for fitting and September 2025 for model choices. Keep the original January 2026 results and model intact. Freeze the candidate before examining any May 2026 outcomes or Stockfish rankings.

Use 24 new windows from May 2026 with the original sampling design. Remove boards appearing in any of the four earlier samples. Compare the two reviewers on the same rows. Adopt the refinement only if the 95% game-clustered interval for log loss improvement is above zero on both all and quiet boards. Check calibration for the leading side, especially quiet middle positions with a conventional lead of 2–3. Give results for previously unseen players and report the original phase comparison again. Repeat the paired engine check on fresh games with both reviewers and the same baseline. Require a positive paired 95% lower bound before claiming better rankings. Report the new result even if it fails.

### Sampling correction before extracting May 2026

Adversarial review of the timing analysis found that sampling one snapshot per game and phase overrepresents short phases at any fixed ply. A board with 10 eligible plies in its phase is twice as likely to be chosen as one with 20. For the primary May knight contrast, multiply each sampled row by its phase's eligible ply count before balancing exact plies 35–60. Use the minimum weighted mass across phases at each ply as the common target. Report the uncorrected calculation alongside it. As an additional sensitivity, balance exact ply, speed and 200-point bands of mean player rating jointly, dropping cells that lack overlap. Use two-sided 95% intervals. This correction changes the target to eligible positions at matched plies. Duration uses future moves and is confined to this retrospective analysis. Neither the predictors nor the reviewer may use it.

### Candidate and calibration check before extracting May

The candidate adds 11 terms. Five distinguish a defended pawn, knight, bishop, rook or queen that just captured or promoted and can legally be taken in reply. The existing exposure term takes precedence for an unguarded target or an attack by a cheaper piece. Six describe pawn advancement, blocked ordinary and passed pawns, an adjacent pawn on the same rank, and attacks on enemy or friendly pieces other than kings and pawns. Validation selected ridge 0.3.

The September validation games still showed a shortfall on small leads. A secondary score model keeps the piece weights fixed and fits the controls and monotone conversion separately on quiet and other positions in each phase. It includes one additional control, tanh(material lead / 3), using the original pooled exchange rates. September comparisons included separate curves alone and a conventional material control. The displayed values and the adoption test use the additive model before this extra calibration. Report both forecasts in the 2–3 point bin. Test the score correction against the uncalibrated candidate with the same paired loss criterion on quiet and all positions.

Frozen file `results/reviewer.json` has SHA-256 `c2155108592725911da683684c923f8b3bf2a890bd43ec4aab46925749c731df`. On September's 33,146 quiet middle positions with a 2–3 point lead, the leading side scored 69.40%. The original forecast was 66.78%, the refined index alone gave 66.83% and the calibrated forecast gave 69.24%. May is the fresh assessment.

### Outcome in May 2026

The refinement met the adoption rule: log loss improved by 0.00021 ± 0.00006 on quiet boards and 0.00023 ± 0.00005 on all boards (95% intervals). The score correction added 0.00061 ± 0.00010 and 0.00050 ± 0.00007. On 49,016 quiet middle positions with a 2–3 point lead the leading side scored 69.88%, against forecasts of 66.89% (original), 66.93% (refined) and 69.34% (calibrated). The engine rule was not met. The refined reviewer's agreement with Stockfish changed by −0.47 ± 0.55 points on all pairs and −0.78 ± 0.71 on quiet pairs, so no better ranking is claimed. With the sampling correction the primary knight contrast was +0.07 ± 0.80 pawns, which establishes neither a rise nor a fall.

## Large census, written before extracting any of its games

The earlier follow-up left the knight contrast at +0.07 ± 0.80 pawns, too wide to exclude either a rise or a fall. This stage asks the same questions with about 20 times as many games. It estimates and does not tune the reviewer.

### Data

- **Main set.** Twelve months not used before: February, April, June, August, October and December 2024, and February, March, April, June, July and August 2025. Source: the Lichess organisation's own copy of its rated games on Hugging Face. In each month draw half of the files (one of every consecutive pair) and spread 300 runs of ten consecutive row groups (10,000 games each) evenly over them with a seeded random offset. That is 36 million games before the original filters and an expected 20 million after.
- **Recent set.** 120 windows from June to November 2026, taken from the original Lichess archives as before. It checks whether the main answer still holds. It is analysed separately.
- Game filters and piece counting are unchanged. `study/replay` replays games in Rust. It reproduced all 4,602,874 rows of the 128 existing windows exactly.

### Sampling at matched timing

Keep each quiet nonfinal position with a fixed probability that depends only on ply and stage: 1/2 early and late, 1/6 middle at plies 35–60, and 1/8 elsewhere from 31 to 80. The draw is a hash of game and ply. Weight by the inverse probability, then give all stages the same ply distribution. The duration of a stage no longer enters, so the earlier duration correction is unnecessary. A pilot on the already used 2025 training windows reduced the knight standard error from 0.255 to 0.105. Those estimates are not part of the new evidence.

### Estimates

1. **Primary.** Late minus early rate, in pawns, for knight, bishop, rook and queen at plies 35–60 with exact ply balance and the same curve family. Fit each month separately and average the twelve months equally.
2. Overall rates and rates within each stage using the original design (one random position per game and stage, quiet boards), again averaged over months.
3. Expected score gained by each piece in each stage, both designs.
4. The 21 positional rules in each stage, fitted without a penalty on every third run of games.
5. Descriptive: overall rates by speed and by 400-point rating band.

### Uncertainty

Compute (a) the game-clustered standard error and (b) the standard error from the spread of the twelve monthly estimates with a t distribution on 11 degrees of freedom. Report the wider 95% interval. For the primary contrasts also compute a standard error clustered by player across all months, and use it if it is widest. The four primary verdicts use Bonferroni intervals. The rules use the 63-test cutoff from the original study.

### Verdicts, fixed now

A primary contrast is checked against 15 variants: exact ply with speed and 200-point rating band; plies 31–40, 41–50 and 51–60 alone; at least four plies since a capture; stages defined by the smaller side's pieces (5 or more, 2 or fewer); no promotion so far; conventional lead of at most 3; curve scales multiplied by 0.7 and 1.5; no clock controls; ratings above and below a mean of 1700; blitz and rapid alone.

- **Rises** or **falls**: the primary Bonferroni interval excludes zero, and all 15 variants have the same sign.
- **Leans** up or down: the primary interval excludes zero but one or more variants disagree in sign. Name them.
- **No material change**: the primary interval lies within ±0.25 pawns for knight and bishop, ±0.40 for rook and ±0.80 for queen (about 8% of each piece's value). This can hold together with a rise or a fall, and is then called small.
- Otherwise **unresolved**.

Report every variant, including an audit without time forfeits, which conditions on how the game ended and does not enter the verdict. None of this identifies the effect of making a particular trade.

### Deviation during extraction, before any October 2024 result

The Hugging Face copy numbers every October 2024 move one ply late (`0... d4`, `1. d6`), so the first runs of that month were rejected by the format check. `study/census_fetch.py` renumbers that exact pattern and still checks every move for legality. Eight sampled games then matched lichess.org's own export exactly, and all 257 checkmates in one block had the recorded winner. No estimate had been read when this was changed. A run is now refused if fewer than 40% of its games are accepted.

### Numerical note, before any census estimate was read

One cross-check (lead of at most 3, June 2025) stopped short of the optimizer's tolerance when started from the primary fit. `study/census.py` now retries from the ordinary start and then a distant one, with the same tolerance. An estimate that does not meet it is still refused. The analysis also skips plies it never uses and saves after every contrast. Both changes gave the same numbers as before on finished data.

### Outcome of the large census

The twelve months gave 19,876,208 accepted games. The overall rates use 17,553,889 of them, and 11,534,848 supply early or late positions to the primary contrast. With the middle stage, the primary fits use 15,976,546 games from 2,323,912 players. The recent set gave 1,901,857 accepted games, 1,677,350 and 1,098,449 for the same two uses. The twelve months were combined only after every month was saved, and no estimate was read before that.

Late minus early, in pawns, plies 35–60. ± is the Bonferroni interval. The player-clustered and game-clustered errors agree within 0.3%. The spread between months gave narrower intervals.

| | Change | Verdict |
|---|---|---|
| Knight | +0.47 ± 0.06 | **Rises.** All 15 variants agree. |
| Bishop | +0.12 ± 0.06 | **Leans up, small.** At least four plies since a capture gives −0.07 ± 0.07. |
| Rook | +0.95 ± 0.10 | **Rises.** All 15 variants agree. |
| Queen | +0.52 ± 0.30 | **Leans up.** At least four plies since a capture gives −0.02 ± 0.37. |

The recent set gave +0.58 ± 0.15, +0.20 ± 0.16, +1.04 ± 0.24 and +0.98 ± 0.68 (ordinary 95% intervals clustered by game). The report lists every variant.

Changes to the code during fitting, none of which changes a method: large arrays moved from memory to temporary files, and the player-clustered error was computed in smaller pieces. The new code reproduced finished fits of July 2025 to within 1e-14, and the player error of two months exactly.

### Recheck of the census, and a check added after seeing the results

A recheck after the fits reproduced the pooled numbers and the verdicts. It changed no estimate. It also refitted February 2024 with only positions at least eight plies after a capture and found a much smaller rise. We then ran that for all twelve months with `python -m study.census quiet`. This check was chosen after the results were known, so it is exploratory and does not alter the verdicts above. It does limit what they mean. Changes at matched ply, 95% intervals:

| Since the last capture or promotion | Knight | Bishop | Rook | Queen |
|---|---|---|---|---|
| 1–3 half-moves | +0.66 ± 0.05 | +0.30 ± 0.05 | +1.27 ± 0.08 | +0.97 ± 0.23 |
| 4–7 | +0.47 ± 0.06 | +0.07 ± 0.07 | +0.83 ± 0.10 | +0.29 ± 0.40 |
| 8 or more | +0.08 ± 0.11 | −0.31 ± 0.12 | +0.12 ± 0.20 | −0.62 ± 0.59 |
| 12 or more, part of the row above | −0.09 ± 0.24 | −0.46 ± 0.25 | −0.23 ± 0.44 | −1.04 ± 0.99 |
| All, balanced on this time too, with 12 or more as one group | +0.54 ± 0.05 | +0.16 ± 0.05 | +0.99 ± 0.08 | +0.56 ± 0.23 |

The verdicts "rises" for the knight and rook therefore describe the matched positions as a whole. In settled positions neither rise is clear, although the intervals still allow a small one.

The recheck also led to these fixes. New downloads are compared with the committed source list, record files with the wrong number of games are refused, and 2026 games with a `FEN` or `Variant` tag are refused as in the original sampler. None of the 120 windows of 2026 has either tag. The copy used for the main set holds standard games only, and none of its replayed games had an illegal move. The list of sources is unchanged.
