import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Chess, fen, parseSquare } from 'chessops'
import { describe, material, names, refinedNames } from '../lib/features.js'
import { advance, readGames, replay, start } from '../lib/review.js'
import { sample } from '../study/sample.js'
import { biggestChange, breakdown } from '../web/display.js'

const model = JSON.parse(readFileSync('results/model.json'))
const reviewer = JSON.parse(readFileSync('results/reviewer.json'))
const game = text => replay(readGames(text)[0], model)
const example = name => game(readFileSync('examples/'+name+'.pgn','utf8'))
const board = text => describe(Chess.fromSetup(fen.parseFen(text).unwrap()).unwrap())

test('All example positions reconstruct the fitted index, even after exchanges', () => {
  assert.deepEqual(model.featureNames, names)
  for (const [name, n] of [['short',33],['strategy',103],['promotion',106]]) {
    const frames = example(name)
    assert.equal(frames.length,n+1)
    for (const f of frames) {
      assert.equal(f.pieces.size, f.tracked.size)
      assert.equal(f.pieces.size, f.ids.size)
      assert(!f.tracked.has(undefined))
      const fit = model.context[f.phase]
      const total = [...f.pieces.values()].reduce((sum,p) => sum + (p.color==='white'?1:-1)*p.contribution, 0)
      const fitted = names.reduce((sum,k) => sum + f.signed[k]*fit.weights[k], 0)
      assert(Math.abs(total-fitted)<1e-9)
      assert(Math.abs(fit.averages.pawn-1)<1e-9)
      for (const p of f.pieces.values()) {
        assert(Number.isFinite(p.se))
        if (p.role === 'king' || f.terminal) assert.equal(p.value,null)
      }
    }
  }
})

test('Castling, captures and two real promotions keep physical identity', () => {
  const opera = example('short')
  assert.equal(opera[23].ids.get(parseSquare('c1')),'e1')
  assert.equal(opera[23].ids.get(parseSquare('d1')),'a1')
  assert.equal(opera.at(-1).terminal, 'Checkmate')
  const game = example('promotion')
  for (const [i,captured] of [[66,95],[98,99]]) {
    const id = game[i].moving
    assert.equal(game[i-1].tracked.get(id).role, 'pawn')
    assert.equal(game[i].tracked.get(id).role, 'queen')
    assert(game[captured-1].tracked.has(id))
    assert(!game[captured].tracked.has(id))
  }
})

test('Black to move, en passant, annotations, JSON and underpromotion', () => {
  const pg = '[SetUp "1"]\n[FEN "7k/3p4/8/4P3/8/8/8/K7 b - - 0 15"]\n\n15...d5 16.exd6 *'
  const parsed = game(JSON.stringify({game:{pgn:pg}}))
  assert.equal(parsed[1].label,'15… d5')
  assert(!parsed[2].tracked.has('d7'))
  assert.equal(parsed[2].ids.get(parseSquare('d6')), 'e5')
  assert.equal(game('1.e4 { [%clk 0:02:02] } e5 (1...c5) 2.Nf3!? *').length,4)
  assert.equal(game('[FEN "8/1P5k/8/8/8/8/4K3/8 w - - 0 41"]\n\n41. b8=N *')[1].tracked.get('b7').role,'knight')
  assert.equal(game('8/1P5k/8/8/8/8/4K3/8 w - - 0 41').length,1)
  assert.equal(readGames('1. e4 *\n\n1. d4 *').length, 2)
  assert.equal(readGames(JSON.stringify({userColor:'black', pgn:'1. e4 e5 *'}))[0].userColor, 'black')
})

test('Bad input never yields a partial game', () => {
  for (const text of ['', '1. e4 e5 2. garbage', '1. e4 e5 2. Bh6', '8/8/8/8/8/8/8/8 w - - 0 1',
    '1. e4 (1. d4 d5 2. c4', '1. e4 ) e5', '[SetUp "1"]\n\n1. e4',
    '4k3/8/8/8/8/8/8/4K3 w K - 0 1', '4k3/8/8/8/8/8/8/4K3 w - e6 0 1',
    '[Variant "Crazyhouse"]\n\n1. e4 e5 *']) assert.throws(() => game(text))
  assert.throws(() => start(readGames('[FEN "no"]\n\n*')[0]))
})

test('Automatic draws end the line and variations keep separate histories', () => {
  const cycle = 'Nf3 Nf6 Ng1 Ng8 '
  const frames = game(cycle.repeat(4))
  assert.equal(frames[12].terminal, '')
  assert.equal(frames[16].terminal, 'Fivefold repetition')
  assert([...frames[16].pieces.values()].every(p => p.value == null))
  assert.throws(() => game(cycle.repeat(4) + 'e4'))
  const alternative = advance(frames[12], { from: parseSquare('e2'), to: parseSquare('e4') }, model)
  assert.equal(alternative.history.length, 1)
  assert.equal(frames[12].history.length, 13)
  assert.equal(game('4k3/7r/8/8/8/8/8/K7 w - - 150 100')[0].terminal, '75-move draw')
})

test('A defended recent capture must have a legal reply on its square', () => {
  const gameText = '1. d4 d5 2. c4 c6 3. Nc3 Nf6 4. cxd5'
  const frame = game(gameText).at(-1)
  assert.equal(describe(frame.pos, frame.to).signed.pawnRecapture, 1)
  assert.equal(describe(frame.pos, -1).signed.pawnRecapture, 0)
  // The e6 pawn attacks d5 but cannot leave the e-file.
  const pinned = game('4k3/8/4p3/3P4/2P5/8/8/K3R3 b - - 0 15')[0]
  assert.equal(describe(pinned.pos, parseSquare('d5')).signed.pawnRecapture, 0)
  assert(!refinedNames.includes('phasePlies'))
  assert.deepEqual(reviewer.featureNames, refinedNames)
  const live = replay(readGames(gameText)[0], reviewer).at(-1)
  const staticBoard = replay(readGames(live.fen)[0], reviewer)[0]
  const shift = live.pieces.get(frame.to).value - staticBoard.pieces.get(frame.to).value
  assert(Math.abs(shift - reviewer.context[live.phase].weights.pawnRecapture) < 1e-9)
  for (const f of [live, staticBoard]) {
    const weights = reviewer.context[f.phase].weights
    const total = [...f.pieces.values()].reduce((sum,p) => sum + (p.color==='white'?1:-1)*p.contribution, 0)
    assert(Math.abs(total - refinedNames.reduce((sum,k) => sum + f.signed[k]*weights[k],0)) < 1e-9)
    assert([...f.pieces.values()].every(p => Number.isFinite(p.se)))
  }
})

test('A phase change cannot be credited to a move or highlighted as a gain', () => {
  const frames = example('strategy')
  const i = frames.findIndex((f, n) => n > 0 && f.phase !== frames[n-1].phase)
  const [before, after] = frames.slice(i-1,i+1)
  const reason = breakdown(after.tracked.get('a1'), before.tracked.get('a1'), after, before)
  assert.match(reason, /New phase/)
  assert.doesNotMatch(reason, /class="(positive|negative)"/)
  assert.equal(biggestChange([before, after], 'a1'), '')
  assert.match(biggestChange(frames, 'a1'), /data-ply=/)
})

test('Phase, passed pawn, pair credit and blocked rook file', () => {
  const begin = describe(Chess.default())
  assert.equal(begin.phase,0)
  assert(material.every(k => begin.signed[k] === 0))
  assert.equal(begin.pieces.filter(p => p.terms.bishopPair).length,4)
  const pos = board('4k3/8/6P1/8/8/8/P7/R1B1KB1R w - - 0 21')
  assert.equal(pos.phase,2)
  assert.equal(pos.signed.bishopPair,1)
  assert.equal(pos.signed.openFile,1)
  assert.equal(pos.signed.passer6,1)
  assert.equal(board('4k3/5p2/6P1/8/8/8/8/4K3 w - - 0 21').signed.passer6,0)
})

test('Changing the result cannot change sampling or features', () => {
  const record = readFileSync('examples/short.pgn','utf8')
  const parsed = readGames(record)[0]
  const moves = Array.from(parsed.moves.mainline(), (node,i) =>
    Math.floor(i/2)+1 + (i%2 ? '... ' : '. ') + node.san + ' { [%clk 0:02:00] }').join(' ')
  function snapshots(result) {
    const tags = 'Rated Blitz game"]\n[Site "test"]\n[UTCDate "2025.01.01"]\n[White "A"]\n[Black "B"]\n[WhiteElo "1500"]\n[BlackElo "1540"]\n[Termination "Normal"]\n[Result "'+result+'"]'
    return sample(tags+'\n\n'+moves+' '+result+'\n')
  }
  const rows = snapshots('1-0')
  assert(Array.isArray(rows) && rows.length > 0)
  const omitLabel = line => line.split('\t').filter((_,i) => i!==8)
  assert.deepEqual(rows.map(omitLabel), snapshots('0-1').map(omitLabel))
  for (const row of rows) assert(+row.split('\t')[9]<33)
  assert.equal(rows.reduce((total, row) => total + Number(row.split('\t')[16]), 0), 23)
})
