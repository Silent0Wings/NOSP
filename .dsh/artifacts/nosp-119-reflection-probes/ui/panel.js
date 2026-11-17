import { RUN, TIERS, MESHES, CAVEATS } from '../config/dataset.js'

// The four pipeline stages. Each one changes what the 3-D scene shows (see js/main.js applyStage).
const STAGES = [
  { name: 'Input', text: 'The bunny mesh alone. No probes and no picks yet.' },
  { name: 'Structure', text: 'The recorded probe positions and the ground cell each one owns. Illustration.' },
  { name: 'Decision', text: 'Nearest (orange) and the learned stand-in (green) each pick one probe for this camera. Illustration.' },
  { name: 'Result', text: 'Measured: lower image error than the best constant, nearest and blend on all 3 tiers.' }
]
const PLAY_MS = 2500

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Percent lower than 1, computed from the recorded ratio (1 - ratio).
function lowerPct(ratio) {
  return ((1 - ratio) * 100).toFixed(1) + ' %'
}

function fmt4(v) {
  return v.toFixed(4)
}

// Headline range in whole percents, rounded from the recorded ratios (1 - ratio) * 100.
function rangeText(values) {
  const lo = Math.round(Math.min(...values))
  const hi = Math.round(Math.max(...values))
  return lo === hi ? String(lo) : lo + '-' + hi
}

const SVGNS = 'http://www.w3.org/2000/svg'

function svgEl(tag, attrs, cls) {
  const n = document.createElementNS(SVGNS, tag)
  for (const k of Object.keys(attrs)) n.setAttribute(k, String(attrs[k]))
  if (cls) n.setAttribute('class', cls)
  return n
}

function svgText(x, y, text, cls, anchor) {
  const t = svgEl('text', { x, y, 'text-anchor': anchor || 'start' }, cls)
  t.textContent = text
  return t
}

function section(title, summary, open) {
  const d = el('details', 'b3d-section')
  d.open = !!open
  const s = el('summary', 'b3d-summary')
  s.appendChild(el('span', 'b3d-summary-title', title))
  s.appendChild(el('span', 'b3d-summary-line', summary))
  d.appendChild(s)
  const body = el('div', 'b3d-section-body')
  d.appendChild(body)
  return { node: d, body }
}

const SERIES_NAMES = {
  quality: 'learned / best constant',
  vsNearest: 'learned / nearest',
  vsBlend: 'learned / blend'
}

// MEASURED. Grouped bars per tier: learned / best constant (the gate, with its recorded 95 % CI), learned / nearest and
// learned / blend (reported only, no CI recorded). Values come from config/dataset.js. Line at 1.0 is the gate.
// Each bar has a hover tooltip with its exact value (SVG title).
function buildChart() {
  const W = 340
  const H = 240
  const L = 36
  const R = 8
  const T = 14
  const B = 30
  const plotW = W - L - R
  const plotH = H - T - B
  const yOf = (v) => T + (1 - v / 1.1) * plotH

  const svg = svgEl('svg', {
    viewBox: '0 0 ' + W + ' ' + H,
    role: 'img',
    'aria-label': 'Grouped bars of image error ratios per size tier, gate line at 1.0'
  }, 'b3d-chart')

  svg.appendChild(svgEl('line', { x1: L, y1: T, x2: L, y2: T + plotH }, 'b3d-axis'))
  svg.appendChild(svgEl('line', { x1: L, y1: T + plotH, x2: W - R, y2: T + plotH }, 'b3d-axis'))
  for (const v of [0, 0.25, 0.5, 0.75, 1]) {
    const y = yOf(v)
    svg.appendChild(svgEl('line', { x1: L - 3, y1: y, x2: L, y2: y }, 'b3d-axis'))
    svg.appendChild(svgText(L - 5, y + 3, v.toFixed(2), 'b3d-tick', 'end'))
  }
  svg.appendChild(svgEl('line', { x1: L, y1: yOf(1), x2: W - R, y2: yOf(1) }, 'b3d-gate-line'))
  svg.appendChild(svgText(W - R, yOf(1) - 4, 'gate 1.0', 'b3d-gate-text', 'end'))

  const series = [
    { key: 'quality', cls: 'b3d-bar-a' },
    { key: 'vsNearest', cls: 'b3d-bar-b' },
    { key: 'vsBlend', cls: 'b3d-bar-c' }
  ]
  const groupW = plotW / TIERS.length
  const barW = 20
  const gap = 4
  const totalW = series.length * barW + (series.length - 1) * gap
  const bars = []

  TIERS.forEach((t, gi) => {
    const gx = L + gi * groupW + groupW / 2
    series.forEach((s, si) => {
      const v = t[s.key]
      const x = gx - totalW / 2 + si * (barW + gap)
      const y = yOf(v)
      const rect = svgEl('rect', { x, y, width: barW, height: T + plotH - y, rx: 2 }, s.cls)
      const tip = svgEl('title', {})
      tip.textContent = t.tier + ' · ' + SERIES_NAMES[s.key] + ' = ' + v.toFixed(4)
      rect.appendChild(tip)
      svg.appendChild(rect)
      bars.push(rect)
      svg.appendChild(svgText(x + barW / 2, y - 4, v.toFixed(3), 'b3d-val', 'middle'))
      if (s.key === 'quality') {
        const cx = x + barW / 2
        svg.appendChild(svgEl('line', { x1: cx, y1: yOf(t.ciLower), x2: cx, y2: yOf(t.ciUpper) }, 'b3d-ci'))
        svg.appendChild(svgEl('line', { x1: cx - 4, y1: yOf(t.ciLower), x2: cx + 4, y2: yOf(t.ciLower) }, 'b3d-ci'))
        svg.appendChild(svgEl('line', { x1: cx - 4, y1: yOf(t.ciUpper), x2: cx + 4, y2: yOf(t.ciUpper) }, 'b3d-ci'))
      }
    })
    svg.appendChild(svgText(gx, T + plotH + 16, t.tier, 'b3d-tick', 'middle'))
  })
  return { svg, bars }
}

export function createPanel(container, handlers) {
  const root = el('div', 'b3d-panel')

  // Fixed header (never collapsed): title, conclusion, what it is.
  root.appendChild(el('h2', 'b3d-title', 'Idea 119 · reflection probe choice'))

  const conclusion = el('div', 'b3d-conclusion')
  conclusion.appendChild(el('span', 'b3d-verdict-pill', RUN.verdict))
  const blendPct = TIERS.map((t) => (1 - t.vsBlend) * 100)
  const constPct = TIERS.map((t) => (1 - t.quality) * 100)
  conclusion.appendChild(
    el(
      'p',
      'b3d-conclusion-line',
      RUN.passed +
        ' of ' +
        RUN.total +
        ' tiers: ' +
        rangeText(blendPct) +
        ' % less image error than blend, ' +
        rangeText(constPct) +
        ' % less than the best constant probe.'
    )
  )
  root.appendChild(conclusion)

  const what = el('div', 'b3d-what')
  what.appendChild(el('h3', 'b3d-h3', 'What it is'))
  what.appendChild(
    el(
      'p',
      'b3d-what-text',
      'A small network reads the camera position and picks one baked reflection probe per region. Each pixel then takes its reflection from that one probe, at the same GPU cost as the blend.'
    )
  )
  root.appendChild(what)

  // Theme and view controls.
  const controls = el('div', 'b3d-controls')
  const themeBtn = el('button', 'b3d-btn')
  themeBtn.type = 'button'
  themeBtn.addEventListener('click', () => handlers.onTheme())
  const resetBtn = el('button', 'b3d-btn', 'Reset view')
  resetBtn.type = 'button'
  resetBtn.addEventListener('click', () => handlers.onReset())
  controls.appendChild(themeBtn)
  controls.appendChild(resetBtn)
  root.appendChild(controls)

  // Stage stepper: walks the pipeline on the 3-D scene.
  const stages = el('div', 'b3d-stages')
  stages.appendChild(el('h3', 'b3d-h3', 'Stages'))
  const stepRow = el('div', 'b3d-step-row')
  let stage = 1
  let timer = null
  const stepBtns = STAGES.map((s, i) => {
    const b = el('button', 'b3d-btn b3d-step', String(i + 1))
    b.type = 'button'
    b.setAttribute('aria-label', 'Stage ' + (i + 1) + ': ' + s.name)
    b.addEventListener('click', () => {
      setPlaying(false)
      setStage(i + 1)
    })
    stepRow.appendChild(b)
    return b
  })
  stages.appendChild(stepRow)
  const navRow = el('div', 'b3d-step-row')
  const prevBtn = el('button', 'b3d-btn', 'Prev')
  prevBtn.type = 'button'
  prevBtn.addEventListener('click', () => {
    setPlaying(false)
    setStage(stage - 1)
  })
  const playBtn = el('button', 'b3d-btn', 'Play')
  playBtn.type = 'button'
  playBtn.addEventListener('click', () => setPlaying(!timer))
  const nextBtn = el('button', 'b3d-btn', 'Next')
  nextBtn.type = 'button'
  nextBtn.addEventListener('click', () => {
    setPlaying(false)
    setStage(stage + 1)
  })
  navRow.appendChild(prevBtn)
  navRow.appendChild(playBtn)
  navRow.appendChild(nextBtn)
  stages.appendChild(navRow)
  const stageTitle = el('p', 'b3d-stage-title')
  const stageText = el('p', 'b3d-stage-text')
  stages.appendChild(stageTitle)
  stages.appendChild(stageText)
  root.appendChild(stages)

  // Results per tier (measured).
  const tiers = section('Results per tier', TIERS.length + ' tiers · ' + RUN.passed + ' of ' + RUN.total + ' pass', true)
  const tierList = el('ul', 'b3d-rows')
  const tierNodes = new Map()
  for (const t of TIERS) {
    const li = el('li', 'b3d-row')
    li.tabIndex = 0
    const name = el('span', 'b3d-row-name', t.tier + ' (' + t.meshes + ' meshes)')
    const track = el('span', 'b3d-track')
    const fill = el('span', 'b3d-fill')
    const gate = el('span', 'b3d-gate')
    fill.style.width = Math.max(4, Math.min(100, ((1 - t.quality) / 0.35) * 100)) + '%'
    gate.style.left = '0%'
    track.appendChild(fill)
    track.appendChild(gate)
    const value = el('span', 'b3d-row-value', fmt4(t.quality))
    li.appendChild(name)
    li.appendChild(track)
    li.appendChild(value)
    li.addEventListener('click', () => select(t.tier))
    li.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        select(t.tier)
      }
    })
    tierList.appendChild(li)
    tierNodes.set(t.tier, li)
  }
  tiers.body.appendChild(tierList)
  const detailHead = el('h3', 'b3d-h3', '')
  const detailBody = el('dl', 'b3d-kv')
  tiers.body.appendChild(detailHead)
  tiers.body.appendChild(detailBody)
  root.appendChild(tiers.node)

  // Graph (measured).
  const graph = section('Graph · image error ratios', 'hover a bar for its value', true)
  const chart = buildChart()
  graph.body.appendChild(chart.svg)
  const legend = el('ul', 'b3d-legend-row')
  const items = [
    ['b3d-bar-a', 'learned / best constant (gate, 95 % CI)'],
    ['b3d-bar-b', 'learned / nearest-to-camera'],
    ['b3d-bar-c', 'learned / blend baseline']
  ]
  for (const [cls, text] of items) {
    const li = el('li', 'b3d-legend-item')
    li.appendChild(el('span', 'b3d-swatch ' + cls))
    li.appendChild(el('span', '', text))
    legend.appendChild(li)
  }
  graph.body.appendChild(legend)
  graph.body.appendChild(el('p', 'b3d-note', 'Measured. Bars under the 1.0 line mean the learned choice has lower image error.'))
  root.appendChild(graph.node)

  // Spatial cells (illustration).
  const cells = section('Spatial cells', 'illustration, not measured', false)
  const cellsBtn = el('button', 'b3d-btn', 'Show cells')
  cellsBtn.type = 'button'
  cellsBtn.addEventListener('click', () => {
    const on = cellsBtn.getAttribute('aria-pressed') !== 'true'
    setCells(on)
    handlers.onCells(on)
  })
  cells.body.appendChild(cellsBtn)
  cells.body.appendChild(el('p', 'b3d-note', 'Each colour is one probe’s ground cell. Illustration only.'))
  root.appendChild(cells.node)

  // Per mesh (reported).
  const meshes = section('Per mesh', 'reported, never gated', false)
  const meshList = el('ul', 'b3d-meshes')
  meshes.body.appendChild(meshList)
  root.appendChild(meshes.node)

  // Long caveats, one collapsed block at the bottom.
  const limits = section('Limits of this page', CAVEATS.length + 1 + ' points', false)
  limits.node.classList.add('b3d-limits')
  const cl = el('ul', 'b3d-caveat-list')
  cl.appendChild(el('li', '', 'Gate status: ' + RUN.gateStatus + ' (owner has not confirmed the redesigned gate).'))
  for (const c of CAVEATS) cl.appendChild(el('li', '', c))
  limits.body.appendChild(cl)
  root.appendChild(limits.node)

  container.appendChild(root)

  function kv(dl, label, value) {
    dl.appendChild(el('dt', '', label))
    dl.appendChild(el('dd', '', value))
  }

  function select(tier) {
    for (const [k, li] of tierNodes) li.classList.toggle('b3d-row-selected', k === tier)
    const t = TIERS.find((x) => x.tier === tier)
    detailHead.textContent = tier + ' · measured'
    detailBody.replaceChildren()
    kv(detailBody, 'Learned / best constant', fmt4(t.quality) + ' · ' + lowerPct(t.quality) + ' lower')
    kv(detailBody, 'CI 95 % (lower to upper)', fmt4(t.ciLower) + ' to ' + fmt4(t.ciUpper))
    kv(detailBody, 'A/A determinism control', fmt4(t.aa))
    kv(detailBody, 'Learned / nearest-to-camera', fmt4(t.vsNearest) + ' · ' + lowerPct(t.vsNearest) + ' lower')
    kv(detailBody, 'Learned / blend baseline', fmt4(t.vsBlend) + ' · ' + lowerPct(t.vsBlend) + ' lower')
    kv(detailBody, 'GPU time learned / blend', fmt4(t.timeVsBlend) + ' (same cost)')

    meshList.replaceChildren()
    for (const m of MESHES.filter((x) => x.tier === tier)) {
      const li = el('li', 'b3d-mesh')
      li.appendChild(el('span', 'b3d-mesh-name', m.mesh + ' · ' + m.triangles.toLocaleString('en-US') + ' tris'))
      li.appendChild(
        el(
          'span',
          'b3d-note',
          'worst seed ' + fmt4(m.worstSeed) + ' · blend on ' + (m.blendShare * 100).toFixed(1) + ' % of views · time ' + fmt4(m.timeRatio)
        )
      )
      meshList.appendChild(li)
    }
    if (handlers.onSelectTier) handlers.onSelectTier(t)
  }

  function setStage(n) {
    stage = Math.min(STAGES.length, Math.max(1, n))
    stepBtns.forEach((b, i) => {
      const on = i + 1 === stage
      b.setAttribute('aria-pressed', String(on))
      b.classList.toggle('b3d-step-on', on)
    })
    prevBtn.disabled = stage === 1
    nextBtn.disabled = stage === STAGES.length
    stageTitle.textContent = stage + ' of ' + STAGES.length + ' · ' + STAGES[stage - 1].name
    stageText.textContent = STAGES[stage - 1].text
    chart.bars.forEach((r) => r.classList.toggle('b3d-bar-win', stage === STAGES.length))
    if (handlers.onStage) handlers.onStage(stage)
  }

  function setPlaying(on) {
    if (on && !timer) {
      timer = setInterval(() => setStage(stage === STAGES.length ? 1 : stage + 1), PLAY_MS)
    } else if (!on && timer) {
      clearInterval(timer)
      timer = null
    }
    playBtn.textContent = timer ? 'Pause' : 'Play'
    playBtn.setAttribute('aria-pressed', String(!!timer))
  }

  // Left and right arrows step through the stages (ignored while typing in a field).
  function onKey(event) {
    if (event.target && /INPUT|TEXTAREA|SELECT/.test(event.target.tagName)) return
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault()
      setPlaying(false)
      setStage(stage + (event.key === 'ArrowRight' ? 1 : -1))
    }
  }
  document.addEventListener('keydown', onKey)

  function setTheme(name) {
    const light = name === 'light'
    themeBtn.textContent = light ? '☾ Dark' : '☀ Light'
    themeBtn.setAttribute('aria-pressed', String(light))
    themeBtn.setAttribute('aria-label', light ? 'Switch to dark theme' : 'Switch to light theme')
  }

  function setCells(on) {
    cellsBtn.setAttribute('aria-pressed', String(on))
    cellsBtn.textContent = on ? 'Hide cells' : 'Show cells'
  }

  setTheme(handlers.theme || 'dark')
  setCells(false)

  return {
    select,
    setTheme,
    setCells,
    setStage,
    dispose: () => {
      setPlaying(false)
      document.removeEventListener('keydown', onKey)
      root.remove()
    }
  }
}
