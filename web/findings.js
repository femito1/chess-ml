import { cap, delta, phases, pieceIcon, roles } from './display.js'

const ruleText = {
  bishopPair: 'Two bishops on opposite colours, jointly',
  rookPair: 'Two rooks, jointly',
  outpost: 'Knight outpost, beyond pawn support',
  openFile: 'Rook on an open file',
  halfOpenFile: 'Rook on a half-open file',
  doubled: 'Pawn behind another on its file',
  protectedPawn: 'Pawn defended by a pawn',
  passer5: 'Passed pawn on rank 5',
  passer6: 'Passed pawn on rank 6',
  passer7: 'Passed pawn on rank 7',
  pinned: 'Piece pinned to its king',
  knightMobility: 'One more active knight square',
  bishopMobility: 'One more active bishop square',
  rookMobility: 'One more active rook square',
  queenMobility: 'One more active queen square',
  kingCenter: 'King one step farther from the edge',
}
const count = n => n.toLocaleString('en-GB')
const loss = n => n.toFixed(5)

export function findings(root, { test, later, training, engine, census }) {
  const { matched, change, quietness, recent, rules, scores } = census
  const rows = [census.overall, ...census.stages]
  const tests = test.quiet.scores
  const fresh = later.quiet.scores
  const gain = test.quiet.gains['shape-phase']
  const definitive = gain.delta > 1.96*gain.se
  const placement = test.quiet.gains['phase-context']
  const pct = n => (100*n).toFixed(1) + '%'
  const million = n => (n/1e6).toFixed(1) + ' million'
  const settled = i => `${delta(quietness.plies8up.change.mean[i])} ± ${quietness.plies8up.change.half[i].toFixed(2)}`
  const cell = (row, i) => `<td>${row.mean[i].toFixed(2)}<small>± ${row.half[i].toFixed(2)}</small></td>`
  root.innerHTML = `<article>
    <div class="eyebrow">Human play · Rated blitz and rapid</div>
    <h1>What is a piece worth?</h1>
    <p>In quiet positions from ${million(census.games.overall)} games, a knight was worth about
    ${rows[0].mean[1].toFixed(1)} pawns, a bishop ${rows[0].mean[2].toFixed(1)}, a rook ${rows[0].mean[3].toFixed(1)}
    and a queen ${rows[0].mean[4].toFixed(1)}. These are averages for human play. No single number is true in every position.</p>
    <div class="modes"><button aria-pressed="true">Pawn values</button><button aria-pressed="false">Score gain</button></div>
    <div id="rates"></div>
    <p id="units" class="small"></p>
    <p>The phase counts all knights, bishops, rooks and queens on both sides. Early has 10 or more, middle has 5–9 and late has 0–4. These are material bands. A long opening can enter a later band early.</p>
    <h2>Do values change as the game goes on?</h2>
    <p><b>In expected score, yes.</b> Every piece adds more as the board empties. An extra pawn is worth
    ${(100*scores[0].mean[0]).toFixed(1)} percentage points early and ${(100*scores[2].mean[0]).toFixed(1)} late.
    Choose “Score gain” above to see the rest.</p>
    <p><b>In pawns, do not read the falling columns above as a rule.</b> They compare openings with long endgames.
    At the same point in the game, moves 18–30, with timing balanced exactly, the fall is gone:</p>
    <div class="tableWrap"><table class="est even"><thead><tr><th>Same move timing</th>${phases.map(p => `<th>${p}</th>`).join('')}<th>Change</th></tr></thead><tbody>
      ${[1,2,3,4].map(i => `<tr><th>${pieceIcon({role:roles[i],color:'white'})}${cap(roles[i])}</th>${matched.map(s => cell(s,i)).join('')}<td>${delta(change.mean[i])}<small>± ${change.half[i].toFixed(2)}</small></td></tr>`).join('')}
    </tbody></table></div>
    <p class="small">The knight and rook rise in all 12 months and all 15 cross-checks. A separate ${million(census.recentGames.contrast)} games from June to November 2026 agree: the knight changed by ${delta(recent.change[1])} ± ${(1.96*recent.se[1]).toFixed(2)} and the rook by ${delta(recent.change[3])} ± ${(1.96*recent.se[3]).toFixed(2)}. The bishop and queen only lean up. The margins in the Change column are wider because four pieces are tested together.</p>
    <p><b>The rise fades in settled positions.</b> When at least eight half-moves have passed since a capture or promotion, the knight changes by ${settled(1)}, the bishop by ${settled(2)} and the rook by ${settled(3)}. So neither “pieces lose value” nor “pieces gain value” is a general rule in pawns. We added this check after seeing the main result.</p>
    <p class="small">The bishop’s lead over the knight shrinks from ${matched[0].mean[5].toFixed(2)} pawns to ${matched[2].mean[5].toFixed(2)}. This balances when a position occurred. It does not show that trading causes the change.</p>
    <h2>When the same piece changes</h2>
    <p>The reviewer also considers the square and its surroundings. These are conditional adjustments in its own units, where one pawn is the average pawn contribution in that phase. The first table uses material counts alone. The smaller figure is the change in expected score, in percentage points. An open file looks less valuable late in pawns because the pawn itself is worth more by then.</p>
    <div class="tableWrap"><table class="rules"><thead><tr><th>Feature</th>${phases.map(p => `<th>${p}</th>`).join('')}</tr></thead>
    <tbody>${Object.entries(ruleText).map(([key, name]) => `<tr><th>${name}</th>${rules.stages.map(stage => {
      const j = rules.names.indexOf(key)
      const points = 100*stage.points[j]
      return Math.abs(stage.mean[j]) > stage.half[j] ? `<td class="${stage.mean[j]>0?'positive':'negative'}">${delta(stage.mean[j])}<small>${points<0?'−':'+'}${Math.abs(points).toFixed(1)} pts</small></td>` : '<td>—</td>'
    }).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="small">These come from a third of the games and all sampled boards, including checks and positions just after a capture. A dash means the interval, adjusted for testing 63 effects together, includes zero. Active squares exclude friendly pieces and enemy pawn control. Ranks count from the pawn’s side. A king on e1 and a king on g1 are both on the edge, so that row does not measure castling. The replay uses its own refined fit from 2025 games, which also recognises pieces about to be recaptured.</p>
    <button class="secondary" id="seePasser">Follow Capablanca’s passed pawn →</button>
    <h2>What improved on later games?</h2>
    <p>${count(training.accepted)} training games supplied ${count(training.snapshots)} positions. The table shows log loss on ${count(test.quiet.n)} positions from January 2026 and ${count(later.quiet.n)} from May 2026. It excludes boards seen in earlier samples, checks and positions just after captures or promotions.</p>
    <div class="tableWrap"><table><thead><tr><th>Model</th><th>January 2026</th><th>May 2026</th></tr></thead><tbody>
      ${[['controls','Ratings, clocks and turn'],['classicPhase','1 / 3 / 3 / 5 / 9'],['shape','Learned values, fixed ratios'],['phase','Learned values by phase'],['context','Phase and position'],['refined','Refined, used in the replay'],['calibrated','Refined, with recalibrated scores']].map(([key, name]) => `<tr><th>${name}</th><td>${tests[key] ? loss(tests[key].logLoss) : '—'}</td><td>${loss(fresh[key].logLoss)}</td></tr>`).join('')}
    </tbody></table></div>
    <p>Lower is better. Each material model in this comparison can learn a separate conversion curve per phase.
    ${definitive ? 'Letting the exchange rates vary by phase gave a measurable but tiny improvement.' : 'There was no clear gain from letting the rates vary.'}
    Position features such as activity, threats and pawn structure helped about ${Math.round(placement.delta/gain.delta)} times as much in January. The refined model was built after January, so only May is a fair test of it. It passed the rule set in advance, but the gain is tiny. Most of its improvement comes from recalibrating the scores: sides 2–3 points ahead in quiet middle positions scored ${pct(later.lead.actual)}. The original forecast was ${pct(later.lead.context)} and the recalibrated one ${pct(later.lead.calibrated)}.</p>
    <p>One trade was withheld from training. A rook against a bishop and pawn was predicted to score ${pct(test.held.held.predicted)} for the rook’s side. It scored ${pct(test.held.actual)} in ${count(test.held.n)} later positions. The 1 / 3 / 3 / 5 / 9 scale predicted ${pct(test.held.classicPhase.predicted)}.</p>
    <h2>Does a chess engine agree?</h2>
    <p>Only weakly. Stockfish 16 judged which of two like pieces a side would miss more, in ${count(engine.all.n)} pairs from May 2026. The reviewer picked the same piece ${pct(engine.all.match)} of the time, against ${pct(engine.all.simple)} for counting active squares and pawn rank. Guessing gives 50%. For pawns the match was ${pct(engine.pawn)}. The refined model did not improve this: the original matched ${pct(engine.all.original)} overall, and in quiet positions ${pct(engine.quiet.original)} against ${pct(engine.quiet.match)}. Stockfish agreed with its own deeper search ${pct(engine.stability)} of the time.</p>
    <p>Treat the numbers on individual pieces in the replay as a rough guide, not a verdict.</p>
    <h2>What the estimates mean</h2>
    <p>Labels are game scores from the <a href="https://database.lichess.org/" target="_blank" rel="noreferrer">Lichess open database</a> under CC0. Wins score one point, draws half and losses zero. The model adjusts for rating gap, remaining clocks, colour and turn. It learns how a lead translates into points as positions become lopsided.</p>
    <p>These are associations for players rated 1000–2499. Sacrifices, resignation, time pressure and which games reach an ending all affect the estimates. They do not establish what a trade will cause. The king has no exchange value because both kings must remain on the board.</p>
    <p class="small">Chess rules by chessops. Pieces by Colin M.L. Burnett via python-chess. This reviewer runs locally.</p>
  </article>`
  function show(score) {
    root.querySelectorAll('.modes button').forEach((b,i) => {
      b.setAttribute('aria-pressed',String(Boolean(i) === score))
      b.onclick = () => show(Boolean(i))
    })
    root.querySelector('#rates').innerHTML = `<div class="tableWrap"><table class="est${score ? ' even' : ''}"><thead>
      <tr><th>Piece</th>${score ? '' : '<th>Overall</th>'}${phases.map(p => `<th>${p}</th>`).join('')}</tr></thead><tbody>
      ${roles.slice(0,5).map((role,i) => `<tr><th>${pieceIcon({role,color:'white'})}${cap(role)}</th>
        ${(score ? scores : rows).map(row => {
          const n = (score ? 100 : 1)*row.mean[i]
          const err = (score ? 100 : 1)*row.half[i]
          return `<td>${score ? '+'+n.toFixed(1) : n.toFixed(2)}<small>${err ? '± '+err.toFixed(score?1:2) : 'unit'}</small></td>`
        }).join('')}</tr>`).join('')}
      </tbody></table></div>`
    root.querySelector('#units').textContent = (score
      ? 'Percentage-point gain in expected score from an even 50% forecast, holding the phase and other terms fixed. A draw counts as half.'
      : 'Pawn equivalents in the same material model. One pawn sets the unit in each column.') +
      ' The margins are approximate 95% intervals. They cover chance, not the choice of model.'
  }
  show(false)
}
