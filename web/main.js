import { makeSquare, kingCastlesTo } from 'chessops'
import { castlingSide } from 'chessops/chess'
import { advance, readGames, replay } from '../lib/review.js'
import { biggestChange, cap, chart, delta, breakdown, phases, pieceIcon, pieceLabel, roles } from './display.js'
import { findings } from './findings.js'

const $ = id => document.getElementById(id)
const paths = {
  upload: 'M12 15V3M7 8l5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
  down: 'M5 9l7 7 7-7', flip: 'M3 8h17l-5-5M21 16H4l5 5',
  branch: 'M6 21V7m0 9c0-5 12-3 12-10M3 8l3-4 3 4m6-1 3-4 3 4',
  close: 'M5 5l14 14M19 5 5 19', prev: 'M15 5l-7 7 7 7', next: 'M9 5l7 7-7 7',
  home: 'M17 5l-7 7 7 7M6 5v14', end: 'M7 5l7 7-7 7M18 5v14',
  play: 'M7 4v16l13-8Z', pause: 'M8 5v14M16 5v14', forward: 'M4 12h16m-7-7 7 7-7 7',
  file: 'M5 2h9l5 5v15H5zM14 2v6h5M9 13h6M9 17h6',
}
const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`
document.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon) })

const { model } = STUDY
const games = STUDY.games.map(text => readGames(text)[0])
const examples = [
  { title: 'Capablanca vs Tartakower', ply: 59, track: 'a1' },
  { title: 'Morphy vs Duke Karl & Count Isouard', ply: 18, track: 'c1' },
  { title: 'Bogoljubow vs Alekhine', ply: 60, track: 'b7' },
]
let frames, ply, tracked, gameIndex, timer, variation, from
let flipped = false, numbers = true, view = 'piece'
let destinations = new Map()

function title(game, i) {
  if (examples[i]) return examples[i].title
  const h = game.headers
  const n = i - examples.length + 1
  if (!game.moves.children.length) return 'Position ' + n
  const players = ['White', 'Black'].map(k => h.get(k) && h.get(k) !== '?' ? h.get(k) : k)
  return players.join(' vs ') === 'White vs Black' ? 'Game ' + n : players.join(' vs ')
}

function options() {
  $('games').replaceChildren(...games.map((game, i) => new Option(title(game, i), String(i))))
}

function load(i, loaded = replay(games[i], model)) {
  pause()
  const game = games[i], h = game.headers
  if (game.userColor) flipped = game.userColor === 'black'
  frames = loaded
  gameIndex = i
  variation = from = undefined
  ply = examples[i]?.ply ?? 0
  tracked = examples[i]?.track ?? frames.find(f => f.color === game.userColor && f.moving)?.moving ?? frames[1]?.moving ??
    [...frames[0].pieces.values()].find(p => p.color === frames[0].pos.turn && p.role !== 'king')?.id ??
    frames[0].pieces.values().next().value.id
  $('games').value = String(i)
  $('matchTitle').textContent = title(game, i)
  const meta = [h.get('Event'), h.get('Date')?.split('.')[0], h.get('Result')]
    .filter(s => s && s !== '*' && s !== '-' && !s.startsWith('?'))
  meta.push(frames.length === 1 ? 'FEN' : `${frames.length - 1} half-moves`)
  $('matchMeta').textContent = meta.join('  ·  ')
  setView('piece')
}

function jump(n) {
  ply = Math.min(Math.max(n, 0), frames.length-1)
  from = undefined
  render()
}

function pause() {
  clearInterval(timer)
  timer = undefined
  $('play').innerHTML = icon('play')
  $('play').setAttribute('aria-label','Play')
}

function togglePlay() {
  if (timer) return pause()
  if (frames.length === 1) return
  if (ply === frames.length-1) jump(0)
  $('play').innerHTML = icon('pause')
  $('play').setAttribute('aria-label', 'Pause')
  timer = setInterval(() => {
    jump(ply+1)
    if (ply === frames.length-1) pause()
  }, 1050)
}

function setView(next) {
  view = next
  for (const el of document.querySelectorAll('[data-view]')) {
    const active = el.dataset.view === next
    el.setAttribute('aria-pressed', String(active))
    $(el.dataset.view).hidden = !active
  }
  render()
}

function drawBoard(frame) {
  const focused = document.activeElement?.dataset.square
  const squares = []
  destinations = new Map()
  if (variation && from != null && !frame.terminal) {
    for (const to of frame.pos.dests(from)) {
      const side = castlingSide(frame.pos, { from, to })
      destinations.set(side ? kingCastlesTo(frame.pos.turn, side) : to, { from, to })
    }
  }
  for (let i=0; i<64; i++) {
    const square = i ^ (flipped ? 7 : 56)
    const sq = makeSquare(square), p = frame.pieces.get(square)
    const dest = destinations.has(square)
    const selected = p && tracked === p.id
    const cls = ['square', ((i>>3) + (i%8)) % 2 ? 'dark' : 'light']
    if (frame.from === square || frame.to === square) cls.push('last')
    if (selected) cls.push('picked')
    if (dest) cls.push('target')
    if (p?.terms.check) cls.push('checked')
    const value = p?.value != null ? `${p.value.toFixed(1)}` : ''
    const label = p ? pieceLabel(p) + (value ? ', ' + value + ' pawns' : '') : sq
    squares.push(`<button class="${cls.join(' ')}" data-square="${square}" ${!p && !dest ? 'disabled' : ''}
      title="${label}" aria-label="${dest ? 'Move to ' : ''}${label}" aria-pressed="${Boolean(selected)}">
      ${i % 8 === 0 ? `<span class="rank">${sq[1]}</span>` : ''}
      ${i >= 56 ? `<span class="file">${sq[0]}</span>` : ''}
      ${p ? pieceIcon(p) : ''}
      ${numbers && value ? `<span class="value ${p.color}">${value}</span>` : ''}
    </button>`)
  }
  $('board').innerHTML = squares.join('')
  if (focused != null) $('board').querySelector(`[data-square="${focused}"]`)?.focus({ preventScroll: true })
}

function drawPiece(frame, oldFrame) {
  const selected = frame.tracked.get(tracked)
  const prev = oldFrame?.tracked.get(tracked)
  const gone = !selected
  const last = gone ? frames.findIndex(f => !f.tracked.has(tracked)) - 1 : ply
  const p = selected ?? frames[last].tracked.get(tracked)
  const change = prev && selected && oldFrame.phase === frame.phase ? selected.contribution - prev.contribution : null
  const info = [cap(p.color), p.role, '·', makeSquare(p.square)].join(' ')
  const king = p.role === 'king'
  const value = gone ? 'Captured' : frame.terminal || (king ? 'Royal' : p.value.toFixed(2))
  const changeText = change != null && Math.abs(change) >= .005 && !king && !frame.terminal
    ? `<span class="diff ${change > 0 ? 'positive' : 'negative'}">${delta(change)}</span>` : ''
  $('focus').innerHTML = `<div class="pieceTitle">
    <div class="pieceName">${pieceIcon(p)}<div><div class="eyebrow">Tracking from ${tracked}</div><h2>${info}</h2></div></div>
    <div class="number"><strong class="${value.length > 6 ? 'long' : ''}">${value}</strong>
      ${p.value != null && !gone ? `<span>pawns ${changeText}</span>` : ''}</div></div>`
  const oldInput = $('curve').querySelector('input')
  const plot = chart(frames, tracked, ply)
  if (plot && oldInput && oldInput.max === String(frames.length-1)) {
    // Keep the actual slider alive under the pointer throughout a drag.
    const scratch = document.createElement('div')
    scratch.innerHTML = plot
    $('curve').querySelector('svg').replaceWith(scratch.querySelector('svg'))
    $('curve').querySelector('.chartTitle').replaceWith(scratch.querySelector('.chartTitle'))
    oldInput.value = ply
    oldInput.setAttribute('aria-valuetext',frame.label)
  } else $('curve').innerHTML = plot
  $('highlight').innerHTML = biggestChange(frames, tracked)
  if (gone) {
    $('why').innerHTML = `<p>Captured on <strong>${frames[last+1].label}</strong>. The line ends at the last position where the piece was on the board.</p>
      <button class="secondary" data-ply="${last}">Before capture ${icon('forward')}</button>`
  } else if (frame.terminal) {
    $('why').innerHTML = '<p>The position is over. There is no remaining material forecast.</p>'
  } else $('why').innerHTML = breakdown(p, prev, frame, oldFrame)
}

function drawPosition(frame) {
  const list = [...frame.pieces.values()].sort((a,b) =>
    roles.indexOf(b.role)-roles.indexOf(a.role) || a.square-b.square)
  const previous = frames[ply - 1]
  const changedPhase = previous && previous.phase !== frame.phase
  const captured = previous && [...previous.tracked.values()].find(p => !frame.tracked.has(p.id))
  const row = piece => {
    const before = previous?.tracked.get(piece.id)?.value
    const change = !changedPhase && before != null && piece.value != null ? piece.value - before : 0
    const value = piece.value?.toFixed(2) ?? '—'
    const diff = Math.abs(change) >= .005 ? delta(change) : ''
    return `<button data-track="${piece.id}" aria-label="${pieceLabel(piece)}, ${value} ${diff}">
      ${pieceIcon(piece)} ${makeSquare(piece.square)} <strong>${value}</strong>
      <span class="${change > 0 ? 'positive' : 'negative'}">${diff}</span></button>`
  }
  const side = color => `<div><h3>${cap(color)}</h3>${list.filter(p => p.color === color).map(row).join('')}</div>`
  const caption = frame.terminal || (changedPhase ? 'New phase. Values use a new pawn unit.' :
    previous ? 'Values in pawns and change since the previous move' : 'Starting values in pawns')
  $('position').innerHTML = `<p class="small">${caption}</p>
    ${captured ? `<button class="shift" data-track="${captured.id}">Captured · ${pieceLabel(captured)} →</button>` : ''}
    <div class="rosters">${side('white')}${side('black')}</div>`
}

function drawMoves() {
  const focused = document.activeElement?.dataset.ply
  const buttons = frames.slice(1).map((f,i) => {
    const first = f.color === 'white' || i === 0
    return (first ? `<span>${f.prefix}</span>` : '') + (i===0 && f.color==='black' ? '<span></span>' : '') +
      `<button data-ply="${i+1}" aria-current="${i+1===ply}">${f.san}</button>`
  })
  $('moves').innerHTML = buttons.length ? `<div class="movelist">${buttons.join('')}</div>` : '<p>Try moves on the board to build a line.</p>'
  const active = $('moves').querySelector('[aria-current="true"]')
  if (active) $('moves').scrollTop = active.offsetTop - $('moves').clientHeight/2
  if (focused != null) active?.focus({ preventScroll: true })
  if (ply === 0) $('moves').scrollTop = 0
}

function render() {
  const f = frames[ply]
  drawBoard(f)
  $('move').textContent = f.label
  $('turn').innerHTML = `<span class="turnDot ${f.pos.turn}"></span>` +
    (f.terminal || cap(f.pos.turn)+' to move'+(f.pos.isCheck() ? ' · Check' : ''))
  $('phase').textContent = phases[f.phase] + ' phase'
  $('home').disabled = $('prev').disabled = ply === 0
  $('end').disabled = $('next').disabled = ply === frames.length-1
  $('scrub').max = frames.length-1
  $('scrub').value = ply
  $('scrub').setAttribute('aria-valuetext', f.label)
  $('scrub').style.setProperty('--progress', 100*ply/Math.max(1,frames.length-1) + '%')
  $('play').disabled = $('scrub').disabled = frames.length === 1
  $('branchLabel').textContent = variation ? 'Back to game' : 'Try moves'
  $('branch').setAttribute('aria-pressed',String(Boolean(variation)))
  $('branchHelp').hidden = !variation
  $('branchHelp').textContent = f.terminal || (from == null ? 'Select a piece of the side to move.' : 'Choose a highlighted square to play your move.')
  if (view === 'piece') drawPiece(f, frames[ply-1])
  else if (view === 'position') drawPosition(f)
  else drawMoves()
}

function tryMove(move) {
  const next = advance(frames[ply],move,model)
  if (frames[ply+1]?.san !== next.san) frames = [...frames.slice(0,ply+1),next]
  tracked = next.moving
  jump(ply+1)
}

$('board').onclick = e => {
  const button = e.target.closest('[data-square]')
  if (!button) return
  const sq = Number(button.dataset.square)
  const frame = frames[ply]
  const p = frame.pieces.get(sq)
  if (variation) {
    pause()
    if (destinations.has(sq)) {
      const move = destinations.get(sq)
      if (frame.pos.board.pawn.has(from) && (sq < 8 || sq >= 56)) {
        const chooser = $('promote').querySelector('.dialogActions')
        chooser.innerHTML = ['queen','rook','bishop','knight'].map(role =>
          `<button aria-label="Promote to ${role}" data-role="${role}">${pieceIcon({role,color:frame.pos.turn})}</button>`).join('')
        chooser.onclick = click => {
          const promotion = click.target.closest('button')?.dataset.role
          if (promotion) {
            $('promote').close()
            tryMove({ ...move,promotion })
          }
        }
        $('promote').showModal()
      } else tryMove(move)
      return
    }
    from = p?.color === frame.pos.turn && from !== sq ? sq : undefined
  }
  if (!p) return
  tracked = p.id
  setView('piece')
}

$('branch').onclick = () => {
  pause()
  if (variation) {
    ;({frames,ply,tracked} = variation)
    variation = undefined
  } else variation = {frames,ply,tracked}
  from = undefined
  setView('piece')
}

$('numbers').onclick = () => {
  numbers = !numbers
  $('numbers').setAttribute('aria-pressed',String(numbers))
  drawBoard(frames[ply])
}
$('flip').onclick = () => { flipped = !flipped; drawBoard(frames[ply]) }
$('play').onclick = togglePlay
for (const [id, target] of Object.entries({
  prev: () => ply-1, next: () => ply+1, home: () => 0, end: () => frames.length-1,
})) $(id).onclick = () => { pause(); jump(target()) }
$('scrub').oninput = $('curve').oninput = e => { pause(); jump(Number(e.target.value)) }
document.querySelectorAll('[data-view]').forEach(tab => {
  tab.onclick = () => setView(tab.dataset.view)
})
document.querySelector('.panel').addEventListener('click',e => {
  const target = e.target.closest('button')
  if (target?.dataset.ply != null) { pause(); jump(Number(target.dataset.ply)) }
  if (target?.dataset.track) {
    pause()
    from = undefined
    tracked = target.dataset.track
    setView('piece')
  }
})
window.addEventListener('keydown', e => {
  if ($('review').hidden || e.altKey || e.ctrlKey || e.metaKey || document.querySelector('dialog[open]') ||
      e.target.matches('select,textarea,input') || (e.key === ' ' && e.target.closest('button'))) return
  const key = { ArrowLeft: 'prev', ArrowRight: 'next', Home: 'home', End: 'end', ' ': 'play' }[e.key]
  if (key) { e.preventDefault(); $(key).click() }
})

function section(study) {
  pause()
  $('review').hidden = study
  $('findings').hidden = !study
  $('reviewTab').setAttribute('aria-pressed',String(!study))
  $('studyTab').setAttribute('aria-pressed',String(study))
  if (study) findings($('findings'),STUDY)
  window.scrollTo(0,0)
}

$('studyTab').onclick = () => section(true)
$('reviewTab').onclick = () => section(false)
$('learn').onclick = () => { pause(); $('about').showModal() }
$('toFindings').onclick = () => { $('about').close(); section(true) }
document.querySelectorAll('[data-close]').forEach(b => { b.onclick = () => b.closest('dialog').close() })
function openImport(error) {
  pause()
  $('error').hidden = !error
  $('error').textContent = error ? error.message : ''
  if (!$('importDialog').open) $('importDialog').showModal()
}
$('import').onclick = () => openImport()
$('browse').onclick = () => $('file').click()
$('file').onchange = async () => {
  const file = $('file').files[0]
  if (!file) return
  $('file').value = ''
  if (file.size>2_000_000) return openImport(Error('Choose a file under 2 MB.'))
  try { $('source').value = await file.text(); $('error').hidden = true }
  catch { openImport(Error('Could not read the file. Paste the game instead.')) }
}
$('importForm').onsubmit = e => {
  e.preventDefault()
  try {
    const incoming = readGames($('source').value)
    const loaded = replay(incoming[0], model)
    const index = games.length
    games.push(...incoming)
    options()
    load(index, loaded)
    $('importDialog').close()
    $('source').value = ''
    section(false)
  } catch (error) { openImport(error) }
}
$('games').onchange = () => {
  try { load(Number($('games').value)) }
  catch (error) { $('games').value = String(gameIndex); openImport(error) }
}
options()
load(0)

$('findings').onclick = e => {
  if (e.target.id === 'seePasser') {
    load(0)
    tracked = 'g2'
    jump(73)
    section(false)
  }
}
