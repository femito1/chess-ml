import { build } from 'esbuild'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'

const read = file => readFileSync(file, 'utf8')
const prefix = process.argv[2] || 'results/'
const load = name => JSON.parse(read(prefix + name + '.json'))
// The follow-up reviewer passed its adoption rule on May 2026. The original stays in results/model.json.
const { featureNames, context } = load('reviewer')
const { material, position, training } = load('study')
const test = load('test')
const later = load('replication')
const engine = load('replication-engine')
const census = load('census')
const games = ['strategy', 'short', 'promotion'].map(file => read('examples/' + file + '.pgn'))
const data = { model: { featureNames, context }, material, position, training, games,
  test: { quiet: test.quiet, held: test.held },
  later: { quiet: later.quiet, lead: later.quietCalibration.lead[1][1] },
  engine: { all: engine.checks.all, quiet: engine.checks.quiet, stability: engine.checks.engineStability,
    pawn: engine.roles.pawn.match },
  census: { games: census.games, quietness: census.quietness, recentGames: census.recentGames, overall: census.original.overall,
    stages: census.original.stages, scores: census.original.score, rules: census.rules,
    matched: census.primary.stages, change: census.primary.bonferroni,
    recent: { change: census.recent.primary.change, se: census.recent.primary.changeSE } } }
const script = await build({
  entryPoints: ['web/main.js'], bundle: true, write: false, minify: true,
  format: 'iife', target: 'es2022', define: { STUDY: JSON.stringify(data) },
})
const license = ['Chessops © Niklas Fiekas, GPL v3 or later. Pieces © Colin M.L. Burnett via python-chess, GPL.',
  read('node_modules/@badrap/result/LICENSE'), read('web/GPL-3.0.txt')].join('\n')
const html = read('web/index.html')
  .replace('<!-- css -->', () => '<style>' + read('web/style.css') + '</style>')
  .replace('<!-- pieces -->', () => read('web/pieces.svg'))
  .replace('<!-- js -->', () => '<script>' + script.outputFiles[0].text + '</script>')
  .replace('<!-- notices -->', () => '<!--\n' + license.replaceAll('--', '—') + '\n-->')
mkdirSync('dist', { recursive: true })
writeFileSync('dist/index.html', html)
console.log('Offline reviewer written to dist/index.html')
