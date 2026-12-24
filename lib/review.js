import { Chess, fen, kingCastlesTo, makeSquare, pgn, san } from 'chessops'
import { rookCastlesTo } from 'chessops/util'
import { castlingSide, isImpossibleCheck, isStandardMaterial, normalizeMove } from 'chessops/chess'
import { describe, names, refinedNames } from './features.js'

export function readGames(input) {
  let source = input.trim()
  let userColor
  if (source.length > 2_000_000) throw Error('Choose a PGN under 2 MB.')
  if (/^\{\s*"[^"]+"\s*:/.test(source)) {
    let record
    try { record = JSON.parse(source) }
    catch { throw Error('Could not read the JSON record. Paste a complete record or its PGN.') }
    const game = record.pgn != null ? record : record.game
    source = game?.pgn
    if (game?.userColor === 'black' || game?.userColor === 'white') userColor = game.userColor
    if (typeof source !== 'string') throw Error('Expected a PGN in the game record.')
    source = source.trim()
  }
  if (/^([prnbqk1-8]+\/){7}[prnbqk1-8]+\s/i.test(source)) {
    if (!fen.parseFen(source).isOk) throw Error('Check the FEN fields.')
    return [{ headers: new Map([['FEN', source]]), moves: new pgn.Node() }]
  }
  // The PGN reader can silently skip an unrecognised token at the end of a line.
  const tokens = source.replace(/^%[^\n]*|\[[\w+#=:-]+\s+"(?:\\.|[^"\\])*"\s*\]|\{[^{}]*\}|;[^\n]*/gm, ' ')
    .replace(/\b\d+\.+|\.{2,}|[!?]|\$\d+|e\.p\./g, ' ').replace(/[()]/g, ' $& ').trim()
  const sanToken = /^(?:[KQRBN]?[a-h]?[1-8]?[-x]?[a-h][1-8](?:=?[QRBNqrbn])?|[0Oo](?:[-–—][0Oo]){1,2})[+#]?$/
  let depth = 0
  for (const token of tokens.split(/\s+/)) {
    if (token === '(') { depth++; continue }
    if (token === ')') {
      if (!depth) throw Error('Unexpected closing parenthesis in the PGN.')
      depth--
      continue
    }
    if (token && !/^(?:1[-–—]0|0[-–—]1|1\/2[-–—]1\/2|\*)$/.test(token) && !sanToken.test(token)) {
      throw Error('Unrecognised PGN token “' + token.slice(0, 30) + '”. Check the moves and comments.')
    }
  }
  if (depth) throw Error('A PGN variation is missing its closing parenthesis.')
  const games = []
  let failed = false
  new pgn.PgnParser((game, error) => {
    if (error) failed = true
    else {
      if (userColor) game.userColor = userColor
      games.push(game)
    }
  }).parse(source)
  if (failed) throw Error('Could not parse this game. Try a shorter PGN.')
  if (!games.length || games.some(g => !g.moves.children.length && !g.headers.has('FEN'))) {
    throw Error('No moves found. Paste a standard PGN, a FEN, or a Chess Coach game record.')
  }
  return games
}

export function start(game) {
  if (!/^(chess|standard|classical|normal|from position)$/i.test(game.headers.get('Variant') || 'chess')) {
    throw Error('Only standard chess games are supported.')
  }
  const setup = game.headers.get('FEN')
  if (!setup) {
    if (game.headers.get('SetUp') === '1') throw Error('This game needs its starting FEN.')
    return Chess.default()
  }
  const parsed = fen.parseFen(setup)
  if (parsed.isOk && !parsed.value.pockets && !parsed.value.remainingChecks) {
    const result = Chess.fromSetup(parsed.value)
    if (result.isOk) {
      const pos = result.value
      const rights = pos.castles.castlingRights
      const standard = rights.equals(parsed.value.castlingRights) && [...rights].every(sq =>
        [0, 7, 56, 63].includes(sq) && pos.board.king.has(sq < 8 ? 4 : 60))
      if (standard && pos.epSquare === parsed.value.epSquare && !isImpossibleCheck(pos) && isStandardMaterial(pos)) {
        return pos
      }
    }
  }
  throw Error('The starting FEN is not a valid standard position.')
}

export function scorePosition(pos, model, captureSquare = -1) {
  const refined = model.featureNames.length === refinedNames.length
  const { phase, pieces, signed, danger } = describe(pos, refined ? captureSquare : undefined)
  const fit = model.context[phase]
  const byKey = new Map()
  const ctx = pos.ctx()
  let terminal = ''
  if (!pos.hasDests(ctx)) terminal = ctx.checkers.nonEmpty() ? 'Checkmate' : 'Stalemate'
  else if (pos.isInsufficientMaterial()) terminal = 'Insufficient material'
  else if (pos.halfmoves >= 150) terminal = '75-move draw'
  for (const piece of pieces) {
    const terms = Object.entries(piece.terms).filter(([, count]) => count !== 0)
    const details = terms.map(([key, count]) => ({ key, count, amount: count * fit.weights[key] }))
    const contribution = details.reduce((sum, d) => sum + d.amount, 0)
    let variance = 0
    for (const [k, x] of terms) {
      const row = fit.cov[model.featureNames.indexOf(k)]
      for (const [m, y] of terms) variance += x * row[model.featureNames.indexOf(m)] * y
    }
    byKey.set(piece.square, {
      ...piece, details, contribution,
      value: terminal || piece.role === 'king' ? null : contribution,
      se: Math.sqrt(Math.max(0, variance)),
      rare: terms.some(([key]) => fit.support[key] < 200),
    })
  }
  return { phase, pieces: byKey, signed, danger, terminal }
}

function snapshot(pos, model, ids, captureSquare, history = []) {
  const scored = scorePosition(pos, model, captureSquare)
  const position = fen.makeFen(pos.toSetup())
  const key = position.split(' ', 4).join(' ')
  if (pos.halfmoves === 0) history = []
  if (!scored.terminal && history.filter(board => board === key).length === 4) {
    scored.terminal = 'Fivefold repetition'
    for (const piece of scored.pieces.values()) piece.value = null
  }
  const tracked = new Map()
  for (const [sq, piece] of scored.pieces) {
    piece.id = ids.get(sq)
    tracked.set(piece.id, piece)
  }
  return { ...scored, tracked, pos, ids, label: 'Start', san: '', fen: position, history: [...history, key] }
}

export function advance(frame, move, model) {
  const pos = frame.pos.clone()
  if (frame.terminal || !pos.isLegal(move)) throw Error('This move is not legal here.')
  const ids = new Map(frame.ids), color = pos.turn
  const { from, to } = normalizeMove(pos, move)
  const side = castlingSide(pos, move)
  const dest = side ? kingCastlesTo(color, side) : to
  const prefix = pos.fullmoves + (color === 'white' ? '.' : '…')
  const moving = ids.get(from)
  ids.delete(from)
  if (side) {
    const rook = ids.get(to)
    ids.delete(to)
    ids.set(rookCastlesTo(color, side), rook)
  } else if (to === pos.epSquare && pos.board.pawn.has(from)) {
    ids.delete(to ^ 8)
  }
  ids.set(dest, moving)
  const notation = san.makeSanAndPlay(pos, move)
  const materialChange = notation.includes('x') || Boolean(move.promotion)
  return {
    ...snapshot(pos, model, ids, materialChange ? dest : -1, frame.history),
    from, to: dest, moving, color, prefix, materialChange,
    san: notation, label: prefix + ' ' + notation,
  }
}

export function replay(game, model) {
  const expected = model.featureNames.length === refinedNames.length ? refinedNames : names
  if (model.featureNames.length !== expected.length || !expected.every((key, i) => key === model.featureNames[i])) {
    throw Error('The fitted model and the board features differ. Rebuild with matching versions.')
  }
  const pos = start(game)
  const ids = new Map(Array.from(pos.board.occupied, sq => [sq, makeSquare(sq)]))
  const frames = [snapshot(pos, model, ids)]
  for (const node of game.moves.mainline()) {
    const previous = frames.at(-1)
    const move = san.parseSan(previous.pos, node.san)
    if (!move) throw Error('Illegal move ' + node.san + ' at ply ' + frames.length + '.')
    frames.push(advance(previous, move, model))
  }
  if (frames.length === 1 && !game.headers.has('FEN')) throw Error('No main line found in this game.')
  return frames
}
