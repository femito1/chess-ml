import { hash } from 'node:crypto'
import { mkdirSync, existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { gzipSync, zstdDecompressSync } from 'node:zlib'
import { pathToFileURL } from 'node:url'
import { Chess } from 'chessops/chess'
import { parseSan } from 'chessops/san'
import { makeFen } from 'chessops/fen'
import { nonPawns, stage } from '../lib/phase.js'

const digest = text => hash('sha256', text).slice(0, 16)
const score = new Map([['1-0', 1], ['1/2-1/2', 0.5], ['0-1', 0]])
const header = 'game white black day wr br rapid flag y ply wc bc age promo phase captureSquare phasePlies fen'

// Lichess's standard archive has one movetext line per game. Fail closed if
// the move numbers or clocks don't match, even when the PGN contains evals.
export function sample(record) {
  const [tags, moves] = record.trimEnd().split('\n\n')
  if (!/^Rated (Blitz|Rapid) /.test(tags)) return 'speed'
  const h = Object.fromEntries(Array.from(tags.matchAll(/^\[(\w+) "([^"]*)"\]$/gm), m => [m[1], m[2]]))
  const { Site, White, Black, Termination, Result, UTCDate } = h
  if (!Site || !UTCDate || !White || !Black || White === Black || h.FEN || h.Variant ||
      h.WhiteTitle === 'BOT' || h.BlackTitle === 'BOT') return 'setup'
  const wr = Number(h.WhiteElo), br = Number(h.BlackElo)
  if (!(wr >= 1000 && wr < 2500 && br >= 1000 && br < 2500)) return 'rating'
  if (!score.has(Result) || !['Normal', 'Time forfeit'].includes(Termination)) return 'termination'
  if (!moves?.endsWith(' ' + Result)) return 'format'

  const game = digest(Site)
  let state = parseInt(game.slice(0, 8), 16) || 1
  const board = Chess.default(), slots = [], seen = [0, 0, 0], clock = [0, 0]
  let ply = 0, age = 0, end = 0, promo = 0
  const turn = /(\d+)\.(\.\.)? (\S+?)\s*\{[^{}]*?\[%clk (\d+):(\d\d):(\d\d)\][^{}]*\} /gy
  while (true) {
    const m = turn.exec(moves)
    if (!m) break
    end = turn.lastIndex
    if (+m[1] !== board.fullmoves || Boolean(m[2]) !== Boolean(ply % 2)) return 'format'
    const san = m[3].replace(/[?!]+$/, '')
    const move = parseSan(board, san)
    if (!move) return 'illegal'
    if (move.promotion) promo = 1
    age = san.includes('x') || move.promotion ? 0 : age + 1
    clock[ply % 2] = +m[4] * 3600 + +m[5] * 60 + +m[6]
    board.play(move)
    ply++
    if (ply < 10 || end + Result.length === moves.length) continue
    const phase = stage(nonPawns(board.board).size())
    // Reservoir sampling, seeded by game. No outcome or clock in the draw.
    state ^= state << 13
    state ^= state >>> 17
    state ^= state << 5
    if ((state >>> 0) / 2 ** 32 * ++seen[phase] < 1) {
      slots[phase] = [ply, ...clock, age, promo, phase, age === 0 ? move.to : -1, board.clone()]
    }
  }
  if (moves.slice(end) !== Result) return 'format'
  if (!slots.length) return 'short'
  const info = [game, digest(White.toLowerCase()), digest(Black.toLowerCase()), +UTCDate.slice(-2),
    wr, br, +tags.startsWith('Rated Rapid'), +(Termination === 'Time forfeit'), score.get(Result)]
  return slots.filter(Boolean).map(([ply, wc, bc, age, promo, phase, captureSquare, pos]) =>
    [...info, ply, wc, bc, age, promo, phase, captureSquare, seen[phase], makeFen(pos.toSetup())].join('\t'))
}

export function fingerprint(input, paths) {
  return hash('sha256', input + paths.concat('package-lock.json').map(path => readFileSync(path)).join(''))
}

export function current(prefix, key) {
  return existsSync(prefix + '.tsv.gz') && existsSync(prefix + '.json') && existsSync(prefix + '.version') &&
    readFileSync(prefix + '.version', 'utf8') === key
}

const replication = process.argv.includes('--replication')

export function sources() {
  const file = replication ? 'results/replication-sources.json' : 'results/sources.json'
  return JSON.parse(readFileSync(file))
}

function extract(name, source) {
  const prefix = 'data/sample/' + name
  const key = fingerprint(source.sha256, ['study/sample.js', 'lib/phase.js'])
  if (current(prefix, key)) return
  const bytes = readFileSync((replication ? 'data/replication/' : 'data/raw/') + name + '.zst')
  if (hash('sha256', bytes) !== source.sha256) throw Error('source mismatch ' + name)
  const second = 12 + bytes.readUInt32LE(8)
  const frames = [bytes.subarray(12, second), bytes.subarray(second + 12)]
  const pgn = frames.map(frame => zstdDecompressSync(frame).toString('latin1')).join('')
  const games = pgn.split('\n[Event "').slice(1, -1)
  const counts = { total: games.length, accepted: 0, snapshots: 0 }
  const rows = [header.replaceAll(' ', '\t')]
  for (const record of games) {
    const result = sample(record)
    if (typeof result === 'string') counts[result] = (counts[result] || 0) + 1
    else {
      counts.accepted++
      counts.snapshots += result.length
      rows.push(...result)
    }
  }
  if (!counts.accepted) throw Error('no games ' + name)
  writeFileSync(prefix + '.json', JSON.stringify(counts))
  writeFileSync(prefix + '.tmp', gzipSync(rows.join('\n') + '\n', { level: 2 }))
  renameSync(prefix + '.tmp', prefix + '.tsv.gz')
  writeFileSync(prefix + '.version', key)
  console.log(name, JSON.stringify(counts))
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  mkdirSync('data/sample', { recursive: true })
  for (const [name, source] of Object.entries(sources())) {
    extract(name, source)
  }
}
