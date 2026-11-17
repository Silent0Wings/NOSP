import { TIERS, MESH_ROWS, RUN, KEPT_EXACT } from '../config/dataset.js'

const NS = 'http://www.w3.org/2000/svg'
const SVG_W = 330
const PLOT_L = 60
const PLOT_R = 300
const MAX_V = 1.3
const TOP = 30
const ROW_H = 52
const PLAY_MS = 2500

const STAGE_NAMES = ['Input', 'Lights and tiles', 'Per-tile lists', 'Build cost']
const STAGE_CAPTIONS = [
  'Only the bunny mesh. Lights, tiles and lists are hidden.',
  '128 lights around the mesh, cut into a 16 x 16 tile grid. Cells show exact counts.',
  'The learned list picks the tiles each light is tested on. Stand-in shown (illustration).',
  'Result: the learned list builds faster than the exact build; the two simpler rules do not.'
]

// Headline numbers are derived from the verdict values in config/dataset.js (labelled "derived" where shown).
function rangeText(values) {
  const lo = Math.round(Math.min(...values))
  const hi = Math.round(Math.max(...values))
  return lo === hi ? String(lo) : lo + '-' + hi
}
const FASTER_PCT = rangeText(TIERS.map((t) => (1 - t.ratio) * 100))
const SIMPLE_SLOWER_PCT = rangeText(TIERS.flatMap((t) => [(t.constant - 1) * 100, (t.distance - 1) * 100]))

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function svgEl(tag, attrs, cls) {
  const node = document.createElementNS(NS, tag)
  for (const k of Object.keys(attrs)) node.setAttribute(k, String(attrs[k]))
  if (cls) node.setAttribute('class', cls)
  return node
}

// Native hover tooltip for an SVG element.
function svgTitle(node, text) {
  const t = svgEl('title', {})
  t.textContent = text
  node.appendChild(t)
}

// Font size is a viewBox unit (10), so the labels scale with the chart instead of the panel font.
function svgText(x, y, str, cls, anchor = 'start') {
  const node = svgEl('text', { x, y, 'text-anchor': anchor, 'font-size': 10 }, cls)
  node.textContent = str
  return node
}

function pct(x, digits = 1) {
  return (x * 100).toFixed(digits) + ' %'
}

function section(title, summary, open = true) {
  const node = el('details', 'b3d-section')
  node.open = open
  const head = el('summary', 'b3d-summary')
  head.appendChild(el('span', 'b3d-summary-title', title))
  head.appendChild(el('span', 'b3d-summary-line', summary))
  node.appendChild(head)
  const body = el('div', 'b3d-section-body')
  node.appendChild(body)
  return { node, body }
}

function button(label, cls, onClick) {
  const b = el('button', 'b3d-btn ' + (cls || ''), label)
  b.type = 'button'
  b.addEventListener('click', onClick)
  return b
}

// Inline SVG: per tier, the learned / exact ratio with its 95 % CI, and the constant and distance
// ablations beside it. Values are verdict-recorded numbers from config/dataset.js (never recomputed).
function buildChart(onSelect) {
  const xOf = (v) => PLOT_L + (v / MAX_V) * (PLOT_R - PLOT_L)
  const H = TOP + TIERS.length * ROW_H + 24
  const svg = svgEl(
    'svg',
    {
      viewBox: '0 0 ' + SVG_W + ' ' + H,
      preserveAspectRatio: 'xMidYMid meet',
      style: 'display:block;width:100%;max-width:380px;height:auto',
      role: 'img',
      'aria-label': 'Build time relative to the exact build, per size tier: learned list, constant list and distance rule'
    },
    'b3d-chart'
  )

  for (const v of [0, 0.5, 1.25]) {
    svg.appendChild(svgEl('line', { x1: xOf(v), x2: xOf(v), y1: TOP - 6, y2: H - 20 }, 'b3d-grid'))
    svg.appendChild(svgText(xOf(v), H - 6, v.toFixed(2), 'b3d-axis', 'middle'))
  }
  svg.appendChild(svgEl('line', { x1: xOf(1), x2: xOf(1), y1: TOP - 6, y2: H - 20 }, 'b3d-gate-line'))
  svg.appendChild(svgText(xOf(1), TOP - 12, 'exact build = 1.0', 'b3d-gate-text', 'middle'))

  const groups = new Map()
  TIERS.forEach((tier, i) => {
    const y0 = TOP + i * ROW_H
    const g = svgEl('g', { tabindex: '0', role: 'button', 'aria-label': 'Show ' + tier.key + ' details' }, 'b3d-chart-tier')
    const bg = svgEl('rect', { x: 0, y: y0 - 7, width: SVG_W, height: ROW_H - 6, rx: 6 }, 'b3d-chart-bg')
    g.appendChild(bg)
    g.appendChild(svgText(PLOT_L - 8, y0 + 9, tier.key, 'b3d-axis', 'end'))

    const learnedBar = svgEl('rect', { x: PLOT_L, y: y0, width: xOf(tier.ratio) - PLOT_L, height: 10, rx: 2 }, 'b3d-bar-learned')
    svgTitle(learnedBar, tier.key + ' learned / exact: ' + tier.ratio.toFixed(4) + ' (95 % CI ' + tier.ciLower.toFixed(4) + ' to ' + tier.ciUpper.toFixed(4) + ')')
    g.appendChild(learnedBar)
    g.appendChild(svgEl('line', { x1: xOf(tier.ciLower), x2: xOf(tier.ciUpper), y1: y0 + 5, y2: y0 + 5 }, 'b3d-whisker'))
    for (const v of [tier.ciLower, tier.ciUpper]) {
      g.appendChild(svgEl('line', { x1: xOf(v), x2: xOf(v), y1: y0 + 1, y2: y0 + 9 }, 'b3d-whisker'))
    }
    g.appendChild(svgText(xOf(tier.ciUpper) + 5, y0 + 9, tier.ratio.toFixed(3), 'b3d-value'))

    const constBar = svgEl('rect', { x: PLOT_L, y: y0 + 14, width: xOf(tier.constant) - PLOT_L, height: 9, rx: 2 }, 'b3d-bar-const')
    svgTitle(constBar, tier.key + ' constant list / exact: ' + tier.constant.toFixed(4) + ' (ablation)')
    g.appendChild(constBar)
    g.appendChild(svgText(xOf(tier.constant) + 4, y0 + 22, tier.constant.toFixed(3), 'b3d-value'))

    const distBar = svgEl('rect', { x: PLOT_L, y: y0 + 27, width: xOf(tier.distance) - PLOT_L, height: 9, rx: 2 }, 'b3d-bar-dist')
    svgTitle(distBar, tier.key + ' distance rule / exact: ' + tier.distance.toFixed(4) + ' (ablation)')
    g.appendChild(distBar)
    g.appendChild(svgText(xOf(tier.distance) + 4, y0 + 35, tier.distance.toFixed(3), 'b3d-value'))

    g.addEventListener('click', () => onSelect(tier.key))
    g.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        onSelect(tier.key)
      }
    })
    svg.appendChild(g)
    groups.set(tier.key, bg)
  })
  return { svg, groups }
}

// Left panel. Every number shown is a verdict.json key_metrics value or a gate_summary.md
// table value (see config/dataset.js), or a value derived from them and labelled as such.
// The learned list on the stage is an illustration only.
export function createViewPanel(container, handlers) {
  const { themeButton, onNewView, onResetView, onToggleLearned, onToggleCells, onStage, onRing } = handlers
  const root = el('div', 'b3d-panel')

  // Fixed header: title, conclusion, what it is, stage stepper. Always visible, not collapsible.
  const titleRow = el('div', 'b3d-title-row')
  titleRow.appendChild(el('h2', 'b3d-title', 'Idea 106 · tiled light lists'))
  titleRow.appendChild(themeButton)
  root.appendChild(titleRow)

  const concl = el('section', 'b3d-conclusion')
  const badgeRow = el('div', 'b3d-conclusion-top')
  const badgeCls =
    RUN.verdict === 'PASS' ? 'b3d-badge-pass' : RUN.verdict === 'FAIL' ? 'b3d-badge-fail' : 'b3d-badge-blocked'
  badgeRow.appendChild(el('span', 'b3d-badge ' + badgeCls, RUN.verdict))
  badgeRow.appendChild(el('span', 'b3d-conclusion-label', 'Conclusion'))
  concl.appendChild(badgeRow)
  concl.appendChild(
    el('p', 'b3d-conclusion-line', FASTER_PCT + ' % faster than the exact build, on all ' + TIERS.length + ' size tiers.')
  )
  root.appendChild(concl)

  const what = el('section', 'b3d-whatis')
  what.appendChild(el('h3', 'b3d-h3', 'What it is'))
  what.appendChild(
    el(
      'p',
      'b3d-whatis-text',
      'A network predicts which lights can touch each screen tile, so the light-list step runs fewer light-tile tests. ' +
        'This page times that step against the exact test on bunny meshes of about 100k, 250k and 500k triangles.'
    )
  )
  root.appendChild(what)

  // Stage stepper (always visible). Stage changes are applied by main.js through onStage.
  let current = STAGE_NAMES.length
  let timer = null
  const stepper = el('section', 'b3d-block b3d-stepper')
  stepper.setAttribute('aria-label', 'Pipeline stages')
  const stepRow = el('div', 'b3d-stage-row')
  const numBtns = STAGE_NAMES.map((name, i) => {
    const b = button(String(i + 1), 'b3d-stage-num', () => {
      stopPlay()
      onStage(i + 1)
    })
    b.setAttribute('aria-label', 'Stage ' + (i + 1) + ': ' + name)
    stepRow.appendChild(b)
    return b
  })
  const prevBtn = button('Prev', 'b3d-btn-ghost b3d-stage-nav', () => {
    stopPlay()
    onStage(Math.max(1, current - 1))
  })
  const nextBtn = button('Next', 'b3d-btn-ghost b3d-stage-nav', () => {
    stopPlay()
    onStage(Math.min(STAGE_NAMES.length, current + 1))
  })
  const playBtn = button('Play', 'b3d-btn-ghost b3d-stage-nav', () => togglePlay())
  playBtn.setAttribute('aria-pressed', 'false')
  const navRow = el('div', 'b3d-controls')
  navRow.append(prevBtn, nextBtn, playBtn)
  const stageName = el('div', 'b3d-stage-name')
  const stageCaption = el('p', 'b3d-stage-caption')
  stepper.append(stepRow, navRow, stageName, stageCaption)
  stepper.addEventListener('keydown', (event) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    stopPlay()
    onStage(event.key === 'ArrowLeft' ? Math.max(1, current - 1) : Math.min(STAGE_NAMES.length, current + 1))
  })
  root.appendChild(stepper)

  function stopPlay() {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    playBtn.textContent = 'Play'
    playBtn.setAttribute('aria-pressed', 'false')
  }

  function togglePlay() {
    if (timer !== null) {
      stopPlay()
      return
    }
    if (current >= STAGE_NAMES.length) onStage(1)
    playBtn.textContent = 'Pause'
    playBtn.setAttribute('aria-pressed', 'true')
    timer = setInterval(() => {
      if (current >= STAGE_NAMES.length) {
        stopPlay()
        return
      }
      onStage(current + 1)
    }, PLAY_MS)
  }

  // Build time graph
  const chart = buildChart(selectTier)
  const chartSec = section('Build time: learned vs exact', 'Lower = faster. Whisker = 95 % CI.')
  chartSec.body.appendChild(chart.svg)
  const swatches = el('div', 'b3d-swatches')
  for (const [cls, label] of [
    ['b3d-swatch-learned', 'learned list (95 % CI)'],
    ['b3d-swatch-const', 'constant list (ablation)'],
    ['b3d-swatch-dist', 'distance rule (ablation)']
  ]) {
    const item = el('span', 'b3d-swatch-item')
    item.appendChild(el('span', 'b3d-swatch ' + cls))
    item.appendChild(el('span', '', label))
    swatches.appendChild(item)
  }
  chartSec.body.appendChild(swatches)
  chartSec.body.appendChild(el('p', 'b3d-note', 'Hover a bar for its value. Ablations: reported, not gated. Faster by = 1 - ratio (derived).'))
  root.appendChild(chartSec.node)

  // Tier detail
  const detailSec = section('Tier detail', 'Select a tier in the graph', true)
  const detailTitle = el('div', 'b3d-readout-title', '')
  const dl = el('dl', 'b3d-kv')
  detailSec.body.appendChild(detailTitle)
  detailSec.body.appendChild(dl)
  root.appendChild(detailSec.node)

  // Scene controls
  const controlsSec = section('Scene controls', 'Views, cells, stand-in list, margin')
  const row1 = el('div', 'b3d-controls')
  row1.appendChild(button('New light view', '', () => onNewView()))
  row1.appendChild(button('Reset view', 'b3d-btn-ghost', () => onResetView()))
  controlsSec.body.appendChild(row1)

  let cellsOn = false
  let learnedOn = true
  const cellsBtn = button('', 'b3d-pill-toggle', () => {
    cellsOn = !cellsOn
    paintCells()
    onToggleCells(cellsOn)
  })
  const learnedBtn = button('', 'b3d-pill-toggle', () => {
    learnedOn = !learnedOn
    paintLearned()
    onToggleLearned(learnedOn)
  })
  function paintCells() {
    cellsBtn.textContent = 'Show cells: ' + (cellsOn ? 'on' : 'off')
    cellsBtn.classList.toggle('b3d-pill-active', cellsOn)
    cellsBtn.setAttribute('aria-pressed', String(cellsOn))
  }
  function paintLearned() {
    learnedBtn.textContent = 'Stand-in learned list: ' + (learnedOn ? 'on' : 'off')
    learnedBtn.classList.toggle('b3d-pill-active', learnedOn)
    learnedBtn.setAttribute('aria-pressed', String(learnedOn))
  }
  const row2 = el('div', 'b3d-controls')
  row2.appendChild(cellsBtn)
  row2.appendChild(learnedBtn)
  controlsSec.body.appendChild(row2)

  const ringInput = document.createElement('input')
  ringInput.type = 'range'
  ringInput.min = '0'
  ringInput.max = '2'
  ringInput.step = '1'
  ringInput.value = '1'
  ringInput.className = 'b3d-range'
  ringInput.setAttribute('aria-label', 'Stand-in margin in tiles')
  const ringText = el('span', 'b3d-slider-label')
  function paintRing(n) {
    ringText.textContent =
      'Stand-in margin: ' + (n === 0 ? 'exact footprint only' : n + (n === 1 ? ' tile ring' : ' tile rings')) + ' (illustration)'
  }
  ringInput.addEventListener('input', () => {
    const n = Number(ringInput.value)
    paintRing(n)
    onRing(n)
  })
  paintRing(Number(ringInput.value))
  const sliderWrap = el('label', 'b3d-slider')
  sliderWrap.append(ringText, ringInput)
  controlsSec.body.appendChild(sliderWrap)
  controlsSec.body.appendChild(el('p', 'b3d-note', 'Cells are measured live. The stand-in list is an illustration, not measured.'))
  root.appendChild(controlsSec.node)

  paintCells()
  paintLearned()

  // Selected light inspector (filled by main.js on pick)
  const inspSec = section('Selected light', 'Click a light in the scene', true)
  const inspHint = el('p', 'b3d-note', 'Click a light to see its tiles.')
  const inspDl = el('dl', 'b3d-kv')
  inspSec.body.appendChild(inspHint)
  inspSec.body.appendChild(inspDl)
  root.appendChild(inspSec.node)

  // Per-mesh table
  const meshSec = section('Per mesh', 'Worst of 3 seeds, gate_summary.md', false)
  const table = el('table', 'b3d-table')
  const thead = el('tr')
  for (const h of ['mesh', 'ratio', 'tested', 'holes']) thead.appendChild(el('th', '', h))
  table.appendChild(thead)
  for (const m of MESH_ROWS) {
    const tr = el('tr')
    tr.appendChild(el('td', '', m.mesh))
    tr.appendChild(el('td', '', m.ratio.toFixed(4)))
    tr.appendChild(el('td', '', Math.round(m.tested).toLocaleString('en-US') + ' / 32,768'))
    tr.appendChild(el('td', '', m.holeShare))
    table.appendChild(tr)
  }
  meshSec.body.appendChild(table)
  meshSec.body.appendChild(
    el(
      'p',
      'b3d-note',
      'Holes = exact pairs the learned list skips (not gated). Exact keeps ' +
        KEPT_EXACT.min.toFixed(0) + ' to ' + KEPT_EXACT.max.toFixed(0) + ' pairs per view.'
    )
  )
  root.appendChild(meshSec.node)

  // Limits (long caveats, collapsed)
  const limitsSec = section('Limits of this page', 'Gate status, what is not shown', false)
  limitsSec.body.appendChild(el('p', 'b3d-caveat', 'Full run: ' + RUN.finished + ', gate GPU ' + RUN.gpu + '. The timed build is CPU; shading is not timed.'))
  limitsSec.body.appendChild(el('p', 'b3d-caveat', 'Constant and distance rules are about ' + SIMPLE_SLOWER_PCT + ' % slower than the exact build (derived). Reported, not gated.'))
  limitsSec.body.appendChild(el('p', 'b3d-caveat', 'Gate status: redesigned 2026-11-13 (owner round 51), [ambiguous] [need revision]. Not yet confirmed by the owner (plan_tiled_light_lists.md, section 2).'))
  limitsSec.body.appendChild(el('p', 'b3d-caveat', 'Not shown: the trained network, its per-view lists, and any GPU timing.'))
  root.appendChild(limitsSec.node)

  container.appendChild(root)

  function selectTier(key) {
    for (const [k, bg] of chart.groups) bg.classList.toggle('b3d-chart-selected', k === key)
    const tier = TIERS.find((t) => t.key === key)
    detailSec.node.querySelector('.b3d-summary-line').textContent = tier.key + ' selected'
    detailTitle.textContent = tier.key + ' · triangles per mesh ' + tier.triangles
    dl.replaceChildren()
    const pairs = [
      ['Pooled learned / exact', tier.ratio.toFixed(4)],
      ['Faster by (derived)', pct(1 - tier.ratio, 1)],
      ['95 % CI upper', tier.ciUpper.toFixed(4)],
      ['95 % CI lower', tier.ciLower.toFixed(4)],
      ['A/A control ratio', tier.aaRatio.toFixed(4)],
      ['A/A half-width', pct(tier.aaHalf, 3)],
      ['Constant list / exact', tier.constant.toFixed(4)],
      ['Distance rule / exact', tier.distance.toFixed(4)]
    ]
    for (const [k, v] of pairs) {
      dl.appendChild(el('dt', '', k))
      dl.appendChild(el('dd', '', v))
    }
  }

  function setStage(n) {
    current = n
    numBtns.forEach((b, i) => {
      const on = i + 1 === n
      b.classList.toggle('b3d-stage-active', on)
      b.setAttribute('aria-pressed', String(on))
    })
    stageName.textContent = 'Stage ' + n + ' of ' + STAGE_NAMES.length + ': ' + STAGE_NAMES[n - 1]
    stageCaption.textContent = STAGE_CAPTIONS[n - 1]
    prevBtn.disabled = n <= 1
    nextBtn.disabled = n >= STAGE_NAMES.length
    chart.svg.classList.toggle('b3d-chart-focus', n === STAGE_NAMES.length)
  }

  function setToggles(cells, learned) {
    cellsOn = !!cells
    learnedOn = !!learned
    paintCells()
    paintLearned()
  }

  // inspector: null, or { index, exact, stand, extra, lit } (counts of tiles)
  function setInspector(info) {
    inspDl.replaceChildren()
    if (!info) {
      inspHint.hidden = false
      return
    }
    inspHint.hidden = true
    const rows = [
      ['Light', String(info.index)],
      ['Exact tiles (measured)', String(info.exact)],
      ['Stand-in tiles (illustration)', String(info.stand)],
      ['Stand-in only (illustration)', String(info.extra)],
      ['Lit in this view', info.lit ? 'yes' : 'no']
    ]
    for (const [k, v] of rows) {
      inspDl.appendChild(el('dt', '', k))
      inspDl.appendChild(el('dd', '', v))
    }
  }

  function selectDefault() {
    selectTier(TIERS[0].key)
  }

  function dispose() {
    stopPlay()
    root.remove()
  }

  return { selectDefault, setStage, setToggles, setInspector, dispose }
}
