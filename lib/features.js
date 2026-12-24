import { attacks, kingAttacks, opposite, pawnAttacks, squareFile, squareRank, SquareSet } from 'chessops'
import { nonPawns, stage } from './phase.js'

export const material = ['pawn', 'knight', 'bishop', 'rook', 'queen']
export const names = [
  ...material, 'bishopPair', 'rookPair', 'outpost', 'openFile', 'halfOpenFile',
  'centralPawn', 'isolated', 'doubled', 'passer', 'passer5', 'passer6', 'passer7',
  'protectedPawn', 'pawnGuard', 'pinned', 'kingZone', 'kingCenter', 'shield', 'castle', 'check',
  ...material.slice(1).map(r => r + 'Mobility'),
  ...material.flatMap(r => [r + 'Loose', r + 'Chased', r + 'Contact']),
]
export const refinedNames = [
  ...names, ...material.map(role => role + 'Recapture'),
  'pawnAdvance', 'blockedPawn', 'blockedPasser', 'phalanx', 'pawnThreat', 'pawnSupport',
]

const file = Array.from({ length: 8 }, (_, i) => SquareSet.fromFile(i))
const neighbors = file.map((_, i) =>
  (file[i - 1] || SquareSet.empty()).union(file[i + 1] || SquareSet.empty()))
const ahead = { white: [], black: [] }
for (let rank = 0; rank < 8; rank++) {
  let white = SquareSet.empty(), black = SquareSet.empty()
  for (let i = 0; i < 8; i++) {
    if (i > rank) white = white.union(SquareSet.fromRank(i))
    if (i < rank) black = black.union(SquareSet.fromRank(i))
  }
  ahead.white.push(white)
  ahead.black.push(black)
}

function side(pos, color) {
  const b = pos.board
  const pawns = b.pieces(color, 'pawn'), bishops = b.pieces(color, 'bishop')
  let pawnMap = SquareSet.empty()
  for (const sq of pawns) pawnMap = pawnMap.union(pawnAttacks(color, sq))
  const king = b.kingOf(color)
  const view = pos.clone()
  view.turn = color
  return {
    pawns, pawnMap, king, ring: kingAttacks(king), pins: view.ctx().blockers.intersect(b[color]),
    pair: bishops.intersects(SquareSet.darkSquares()) && bishops.intersects(SquareSet.lightSquares()),
    bishopCount: bishops.size(), rookCount: b.pieces(color, 'rook').size(),
    // Only ordinal comparisons here, no assigned point values.
    minors: b.knight.union(b.bishop).intersect(b[color]),
  }
}

export function describe(pos, captureSquare) {
  const b = pos.board, pieces = [], sides = { white: side(pos, 'white'), black: side(pos, 'black') }
  const refined = captureSquare !== undefined
  const signed = Object.fromEntries((refined ? refinedNames : names).map(k => [k, 0]))
  let danger = false
  for (const [square, piece] of b) {
    const { color, role } = piece, enemy = opposite(color), us = sides[color], them = sides[enemy]
    const f = squareFile(square), r = squareRank(square), rank = color === 'white' ? r + 1 : 8 - r
    const terms = {}
    if (role === 'king') {
      terms.kingCenter = Math.min(f, 7 - f, r, 7 - r)
      terms.shield = us.ring.intersect(us.pawns).size()
      if (pos.castles.castlingRights.intersects(b[color])) terms.castle = 1
      if (pos.turn === color && pos.isCheck()) terms.check = 1
    } else {
      terms[role] = 1
      const targets = attacks(piece, square, b.occupied)
      const front = ahead[color][r]
      const challenge = them.pawns.intersects(front.intersect(neighbors[f]))
      if (role === 'pawn') {
        if (f >= 2 && f <= 5) terms.centralPawn = 1
        if (us.pawns.isDisjoint(neighbors[f])) terms.isolated = 1
        if (us.pawns.intersects(front.intersect(file[f]))) terms.doubled = 1
        else if (!challenge && them.pawns.isDisjoint(front.intersect(file[f]))) {
          terms.passer = 1
          if (rank >= 5) terms['passer' + rank] = 1
        }
        if (us.pawnMap.has(square)) terms.protectedPawn = 1
        if (refined) {
          terms.pawnAdvance = rank - 2
          if (b.occupied.has(square + (color === 'white' ? 8 : -8))) {
            terms[terms.passer ? 'blockedPasser' : 'blockedPawn'] = 1
          }
          if (us.pawns.intersects(neighbors[f].intersect(SquareSet.fromRank(r)))) terms.phalanx = 1
          const piecesAttacked = targets.diff(b.pawn).diff(b.king)
          terms.pawnThreat = piecesAttacked.intersect(b[enemy]).size()
          terms.pawnSupport = piecesAttacked.intersect(b[color]).size()
        }
      } else {
        terms[role + 'Mobility'] = targets.diff(b[color]).diff(them.pawnMap).size()
        if (us.pawnMap.has(square)) terms.pawnGuard = 1
        if (role === 'knight' && rank >= 4 && rank <= 6 && terms.pawnGuard && !challenge) terms.outpost = 1
        // Split each joint feature evenly so the sum credits the pair exactly once.
        if (role === 'bishop' && us.pair) terms.bishopPair = 1 / us.bishopCount
        if (role === 'rook') {
          if (us.rookCount >= 2) terms.rookPair = 1 / us.rookCount
          if (us.pawns.isDisjoint(file[f])) {
            terms[them.pawns.isDisjoint(file[f]) ? 'openFile' : 'halfOpenFile'] = 1
          }
        }
      }
      if (us.pins.has(square)) terms.pinned = 1
      const hits = targets.intersect(them.ring).size()
      if (hits) terms.kingZone = hits
      const attackers = pos.kingAttackers(square, enemy, b.occupied)
      if (attackers.nonEmpty()) {
        const loose = pos.kingAttackers(square, color, b.occupied).isEmpty() ||
          (role !== 'pawn' && attackers.intersects(them.pawns)) ||
          (['rook', 'queen'].includes(role) && attackers.intersects(them.minors)) ||
          (role === 'queen' && attackers.intersects(b.rook))
        if (loose) {
          danger = true
          terms[role + (pos.turn === enemy ? 'Loose' : 'Chased')] = 1
        } else if (pos.turn === enemy) {
          terms[role + 'Contact'] = 1
          // Exposed pieces already get their own discount. Detect an unfinished defended trade.
          if (square === captureSquare && [...attackers].some(from => pos.dests(from).has(square))) {
            terms[role + 'Recapture'] = 1
          }
        }
      }
    }
    for (const [key, value] of Object.entries(terms)) signed[key] += color === 'white' ? value : -value
    pieces.push({ square, color, role, terms })
  }
  const heavy = nonPawns(b)
  const smaller = Math.min(heavy.intersect(b.white).size(), heavy.intersect(b.black).size())
  return { phase: stage(heavy.size()), smaller, danger, pieces, signed }
}
