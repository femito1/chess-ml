// Evaluate the very same per-piece attributions used by the offline reviewer.
import { readFileSync } from 'node:fs'
import { makeSquare, squareRank } from 'chessops'
import { scorePosition, start } from '../lib/review.js'

const model = JSON.parse(readFileSync(process.argv[2]))
const results = JSON.parse(readFileSync(0, 'utf8')).map(([fen, first, second, captureSquare]) => {
  const pos = start({ headers: new Map([['FEN', fen]]) })
  const { pieces, phase, danger } = scorePosition(pos, model, captureSquare)
  const a = pieces.get(first), b = pieces.get(second)
  if (!a || !b || a.role !== b.role || a.color !== b.color || a.value == null || b.value == null) {
    throw Error('invalid comparison on ' + fen + ' ' + makeSquare(first) + ' ' + makeSquare(second))
  }
  const mobility = p => p.terms[p.role+'Mobility'] || 0
  const rank = p => p.color === 'white' ? squareRank(p.square) : 7-squareRank(p.square)
  return [phase, a.value-b.value, mobility(a)-mobility(b), rank(a)-rank(b), danger]
})
process.stdout.write(JSON.stringify(results))
