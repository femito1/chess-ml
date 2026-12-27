import { hash } from 'node:crypto'
import { mkdirSync, existsSync, readdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs'
import { gzipSync, gunzipSync } from 'node:zlib'
import { Chess, fen, ROLES } from 'chessops'
import { current, fingerprint, sources } from './sample.js'
import { describe, refinedNames } from '../lib/features.js'

mkdirSync('data/features', { recursive: true })
// The census writes its own snapshot files, one run in three. `--census 2024-02` selects a month.
const census = process.argv.indexOf('--census') + 1
const ids = census ? readdirSync('data/sample').filter(f => f.startsWith(process.argv[census] + '-') && /-\d{3}\.version$/.test(f))
  .sort().map(f => f.replace('.version', '')) : Object.keys(sources())
for (const id of ids) {
  const file = 'data/sample/' + id + '.tsv.gz', out = 'data/features/' + id
  if (!existsSync(file)) continue
  const version = fingerprint(readFileSync('data/sample/' + id + '.version', 'utf8'),
    ['study/features.js', 'lib/features.js'])
  if (current(out, version)) continue
  const totals = Array.from({ length: 3 }, () => Object.fromEntries(ROLES.map(r => [r, {}])))
  const lines = gunzipSync(readFileSync(file)).toString().trim().split('\n')
  if (!lines[0].endsWith('\tcaptureSquare\tphasePlies\tfen')) throw Error('Run node study/sample.js first')
  const cols = ['board', 'smaller', 'danger', ...refinedNames]
  const rows = [lines[0].replace(/fen$/, cols.join('\t'))]
  for (const line of lines.slice(1)) {
    const fields = line.split('\t')
    const position = fields.pop()
    const key = hash('sha256', position.split(' ', 4).join(' ')).slice(0, 16)
    const pos = Chess.fromSetup(fen.parseFen(position).unwrap()).unwrap()
    const captureSquare = Number(fields[15])
    const { phase, smaller, danger, pieces, signed } = describe(pos, captureSquare)
    if (phase !== Number(fields[14])) throw Error('inconsistent phase')
    for (const { role, terms } of pieces) {
      const sums = totals[phase][role]
      for (const [key, value] of Object.entries(terms)) sums[key] = (sums[key] || 0) + value
    }
    rows.push([...fields, key, smaller, +danger, ...refinedNames.map(n => Math.round(signed[n]))].join('\t'))
  }
  writeFileSync(out + '.json', JSON.stringify(totals))
  writeFileSync(out + '.tmp', gzipSync(rows.join('\n') + '\n', { level: 2 }))
  renameSync(out + '.tmp', out + '.tsv.gz')
  writeFileSync(out + '.version', version)
  console.log(id, rows.length - 1)
}
