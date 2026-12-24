import { makeSquare } from 'chessops'

export const phases = ['Early', 'Middle', 'Late']
export const roles = ['pawn', 'knight', 'bishop', 'rook', 'queen', 'king']
export const cap = s => s[0].toUpperCase() + s.slice(1)
export const pieceIcon = ({ color, role }) =>
  `<svg class="chessman" aria-hidden="true" viewBox="0 0 45 45"><use href="#${color}-${role}"/></svg>`
export const delta = n => (n < -0.005 ? '−' : n > 0.005 ? '+' : '') + Math.abs(n).toFixed(2)
export const pieceLabel = p => `${cap(p.color)} ${p.role} on ${makeSquare(p.square)}`

const labels = {
  bishopPair: 'Bishop pair share', rookPair: 'Rook pair share', outpost: 'Knight outpost',
  openFile: 'Open file', halfOpenFile: 'Half-open file', centralPawn: 'On the c–f files',
  isolated: 'Isolated pawn', doubled: 'Pawn ahead on file', passer: 'Passed pawn',
  passer5: 'Passer on the fifth', passer6: 'Passer on the sixth', passer7: 'Passer on the seventh',
  pawnGuard: 'Guarded by a pawn', protectedPawn: 'Guarded by a pawn',
  pinned: 'Pinned to king', kingZone: 'Targets near enemy king', kingCenter: 'Distance from edge',
  shield: 'Adjacent friendly pawns', castle: 'Castling rights', check: 'In check',
  pawnAdvance: 'Ranks advanced', blockedPawn: 'Blocked pawn', blockedPasser: 'Blocked passed pawn',
  phalanx: 'Pawn alongside', pawnThreat: 'Pieces attacked', pawnSupport: 'Pieces defended',
}

export function label(key, count) {
  if (roles.includes(key)) return 'Base ' + key
  if (key.endsWith('Mobility')) return 'Active squares × ' + count
  if (key.endsWith('Loose')) return 'Exposed · opponent to move'
  if (key.endsWith('Chased')) return 'Exposed · own turn'
  if (key.endsWith('Contact')) return 'Attacked and defended'
  if (key.endsWith('Recapture')) return 'Immediate recapture available'
  return labels[key] + (count > 1 ? ' × ' + count : '')
}

export function chart(frames, id, ply) {
  const last = frames.length-1
  if (!last) return '<p class="muted">Play a move to start the timeline.</p>'
  const points = []
  for (const [i, frame] of frames.entries()) {
    const piece = frame.tracked.get(id)
    if (!piece || frame.terminal) break
    points.push({ i, y: piece.contribution, err: 1.96*piece.se })
  }
  if (!points.length) return ''
  const lo = Math.floor(Math.min(...points.map(p => p.y - p.err)))
  const hi = Math.max(lo + 2, Math.ceil(Math.max(...points.map(p => p.y + p.err))))
  const x = i => 32 + 454*i/last
  const y = v => 132 - 117*(v-lo)/(hi-lo)
  const path = (data, scale) => data.map(p => `${x(p.i).toFixed(2)},${y(p.y + scale*p.err).toFixed(2)}`).join(' ')
  const reversed = [...points].reverse()
  const current = points[ply]
  const edges = frames.flatMap((f, i) => i && f.phase !== frames[i-1].phase ? [i] : [])
  const ticks = [lo, Math.round((lo+hi)/2), hi]
  const number = i => frames[i].prefix
  const xlabels = [0, .25, .5, .75, 1].map(r => Math.round(last*r))
  const title = frames[0].tracked.get(id).role === 'king' ? 'King activity' : 'Value in pawns'
  const interval = current ? `${(current.y - current.err).toFixed(2)}–${(current.y + current.err).toFixed(2)}` : 'interval'
  return `<div class="chartTitle"><strong>${title}</strong><span class="muted">95% ${interval}</span></div>
    <div class="plot">
      <svg viewBox="0 0 500 166" aria-hidden="true">
        ${ticks.map(v => `<path d="M32 ${y(v)}H486" class="gridline"/><text x="23" y="${y(v)+5}" text-anchor="end">${v}</text>`).join('')}
        ${edges.map(i => `<path class="edge" d="M${x(i)} 9V132"/>`).join('')}
        <polygon class="band" points="${path(points, 1)} ${path(reversed, -1)}"/>
        <polyline class="trace" points="${path(points, 0)}"/>
        <path class="cursor" d="M${x(ply)} 8V132"/>
        ${current ? `<circle class="dot" cx="${x(ply)}" cy="${y(current.y)}" r="5.5"/>` : ''}
        ${[...new Set(xlabels)].map(i => `<text x="${x(i)}" y="157" text-anchor="${i === 0 ? 'start' : i === last ? 'end' : 'middle'}">${!i ? 'Start' : number(i)}</text>`).join('')}
      </svg>
      <input type="range" min="0" max="${last}" value="${ply}" aria-label="Jump to a move on the piece timeline" aria-valuetext="${frames[ply].label}">
    </div>`
}

export function biggestChange(frames, id) {
  let change = 0, at
  for (let i = 1; i < frames.length; i++) {
    const piece = frames[i].tracked.get(id)
    if (!piece || frames[i].terminal) break
    if (frames[i].phase !== frames[i-1].phase) continue
    const diff = piece.contribution - frames[i-1].tracked.get(id).contribution
    if (Math.abs(diff) > Math.abs(change)) {
      change = diff
      at = i
    }
  }
  if (Math.abs(change) < .005) return ''
  return `<button class="shift" data-ply="${at}">Largest change · ${frames[at].label}
    <strong class="${change > 0 ? 'positive' : 'negative'}">${delta(change)}</strong> →</button>`
}

export function breakdown(piece, prev, frame, oldFrame) {
  const terms = [...piece.details].sort((a,b) => Math.abs(b.amount) - Math.abs(a.amount))
  const changedStage = oldFrame && oldFrame.phase !== frame.phase
  const isKing = piece.role === 'king'
  const note = []
  if (changedStage) {
    prev = undefined
    note.push('New phase. The weights and the pawn unit changed, so move differences resume on the next move.')
  }
  if (piece.rare) note.push('At least one term has fewer than 200 imbalanced training positions.')
  if ((frame.pos.fullmoves-1)*2 + Number(frame.pos.turn === 'black') < 10) note.push('Before the training range, which starts after 5 moves.')
  if (piece.terms[piece.role + 'Loose'] || piece.terms[piece.role + 'Chased']) {
    note.push('Unguarded or under attack from a smaller piece. The model cannot see a forced sequence.')
  }
  if (isKing) note.unshift('The king cannot be exchanged. Only positional effects are shown.')
  const before = new Map(prev?.details.map(t => [t.key, t.amount]))
  const diffs = terms.map(t => ({ ...t, diff: t.amount - (before.get(t.key) ?? 0) }))
  for (const t of prev?.details ?? []) {
    if (!piece.terms[t.key]) diffs.push({ ...t, diff: -t.amount, amount: 0 })
  }
  const hasChange = prev && diffs.some(t => Math.abs(t.diff) >= .005)
  return `<div class="reasons">
    <div class="reason head"><strong>${isKing ? 'King activity' : 'Value breakdown'}</strong><span>Now</span><span>Change</span></div>
    ${diffs.filter(t => t.amount || (prev && Math.abs(t.diff) >= .005)).map(t => `
      <div class="reason"><span>${label(t.key,t.count)}</span><span>${t.key === piece.role ? t.amount.toFixed(2) : delta(t.amount)}</span>
        <span class="${prev && Math.abs(t.diff)>=.005 ? t.diff>0?'positive':'negative' : 'muted'}">${prev && Math.abs(t.diff)>=.005 ? delta(t.diff) : '·'}</span></div>`).join('')}
    </div>
    ${!hasChange && prev && !isKing ? '<p class="muted small">No change at this precision.</p>' : ''}
    ${note.length ? `<p class="notice">${note.join(' ')}</p>` : ''}`
}
