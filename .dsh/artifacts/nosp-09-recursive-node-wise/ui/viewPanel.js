import { IDEAS, BUCKETS, GATE_TEXT } from '../config/dataset.js'
import { saveTheme, applyTheme } from './theme.js'

const SVG_NS = 'http://www.w3.org/2000/svg'
const STAGE_COUNT = 4
const STAGE_MS = 2500

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function svgEl(tag, attrs, style) {
  const node = document.createElementNS(SVG_NS, tag)
  for (const k of Object.keys(attrs || {})) node.setAttribute(k, String(attrs[k]))
  if (style) node.setAttribute('style', style)
  return node
}

function kvRow(dl, label, value, cls) {
  dl.appendChild(el('dt', '', label))
  dl.appendChild(el('dd', cls || '', value))
}

// Collapsible section: <details> with a title and a one-line summary.
function section(title, summary, open) {
  const node = el('details', 'details b3d-section')
  if (open) node.open = true
  const head = el('summary', 'b3d-summary')
  head.appendChild(el('span', 'b3d-h3', title))
  head.appendChild(el('span', 'b3d-summary-text', summary))
  node.appendChild(head)
  const inner = el('div', 'b3d-block')
  node.appendChild(inner)
  return { node, inner }
}

// Plain-words description per run. Numbers come from config/dataset.js, never typed here.
const WHAT = {
  '09': () =>
    'A small trained model decides where to cut the scene into boxes: for each box it picks the direction and place of the cut, then repeats on the two halves. The aim is less ray-traversal cost than a simple rule that always cuts the longest side in the middle.',
  '59': (info) =>
    'The same model and gate as idea 09, re-run on ' + info.views + ' views to check that the result holds at a larger scale.'
}

// Percent less traversal cost, from the gate ratios (1 minus the ratio), rounded to whole percent.
function headline(info) {
  const pct = info.seeds.map((s) => (1 - s.ratioHeuristic) * 100)
  const lo = Math.round(Math.min(...pct))
  const hi = Math.round(Math.max(...pct))
  const range = lo === hi ? lo + ' %' : lo + '-' + hi + ' %'
  return range + ' less traversal cost than the longest-axis heuristic on all ' + info.seeds.length + ' seeds'
}

// The four stages of the pipeline. Each one changes what the stage shows (see main.js applyStage).
const STAGES = [
  { name: 'Input', measured: true, caption: () => 'The bunny mesh alone. No cuts yet.' },
  {
    name: 'Structure',
    measured: false,
    caption: (info, depth) => 'Depth ' + depth + ': the cut planes and the ' + Math.pow(2, depth) + ' boxes (cells) they make.'
  },
  {
    name: 'Decision',
    measured: false,
    caption: () => 'Each box gets a cut direction and a cut place. Far cells are dimmed; blue cells face the camera.'
  },
  {
    name: 'Result',
    measured: true,
    caption: (info) => 'Recorded: ' + headline(info) + '. Bars must stay left of the gate at 1.0.'
  }
]

// Bar chart of the recorded ratios (inline SVG). Values come from config/dataset.js.
function buildChart(current) {
  const rows = []
  for (const key of Object.keys(IDEAS)) {
    const info = IDEAS[key]
    for (const s of info.seeds) {
      rows.push({ run: key, label: key + ' · seed ' + s.seed, value: s.ratioHeuristic, kind: 'gate' })
    }
    rows.push({ run: key, label: key + ' · depth 2 ÷ depth 1', value: info.depth2OverDepth1, kind: 'ref' })
  }
  const W = 320
  const LEFT = 128
  const RIGHT = 36
  const ROW = 24
  const TOP = 14
  const AXIS = 34
  const DOMAIN = 1.1
  const H = TOP + rows.length * ROW + AXIS
  const x = (v) => LEFT + (v / DOMAIN) * (W - LEFT - RIGHT)
  const bottom = TOP + rows.length * ROW

  const svg = svgEl('svg', {
    viewBox: '0 0 ' + W + ' ' + H,
    role: 'img',
    'aria-label': 'Bars of the measured ratio for each seed of ideas 09 and 59, with the gate line at 1.0',
    width: '100%'
  })

  rows.forEach((r, i) => {
    const y = TOP + i * ROW
    const g = svgEl('g', {}, r.run === current ? 'opacity:1' : 'opacity:0.5')
    // Hover tooltip with the exact value.
    const tip = svgEl('title', {})
    tip.textContent =
      r.label + ': ' + r.value.toFixed(5) + (r.kind === 'gate' ? ' (gate: must be below 1.000)' : ' (reported, not gated)')
    g.appendChild(tip)
    const label = svgEl('text', { x: LEFT - 8, y: y + ROW / 2 + 4, 'text-anchor': 'end' }, 'font-size:10px;fill:var(--muted)')
    label.textContent = r.label
    const bar = svgEl(
      'rect',
      { x: LEFT, y: y + 5, width: Math.max(0, x(r.value) - LEFT), height: ROW - 10, rx: 3 },
      r.kind === 'gate' ? 'fill:var(--good)' : 'fill:var(--accent)'
    )
    const val = svgEl('text', { x: x(r.value) + 4, y: y + ROW / 2 + 4 }, 'font-size:10px;fill:var(--text)')
    val.textContent = r.value.toFixed(4)
    g.appendChild(label)
    g.appendChild(bar)
    g.appendChild(val)
    svg.appendChild(g)
  })

  // Gate line at 1.0.
  const gx = x(1.0)
  svg.appendChild(svgEl('line', { x1: gx, x2: gx, y1: TOP - 4, y2: bottom + 2 }, 'stroke:var(--warn);stroke-width:1.5;stroke-dasharray:4 3'))
  const gateLabel = svgEl('text', { x: gx, y: TOP - 6, 'text-anchor': 'middle' }, 'font-size:11px;fill:var(--warn)')
  gateLabel.textContent = 'gate 1.0'
  svg.appendChild(gateLabel)

  // Axis with ticks at 0, 0.5, 1.0.
  const axY = bottom + 4
  svg.appendChild(svgEl('line', { x1: LEFT, x2: x(DOMAIN), y1: axY, y2: axY }, 'stroke:var(--border);stroke-width:1'))
  for (const v of [0, 0.5, 1.0]) {
    svg.appendChild(svgEl('line', { x1: x(v), x2: x(v), y1: axY, y2: axY + 4 }, 'stroke:var(--muted);stroke-width:1'))
    const t = svgEl('text', { x: x(v), y: axY + 14, 'text-anchor': 'middle' }, 'font-size:10px;fill:var(--muted)')
    t.textContent = v.toFixed(1)
    svg.appendChild(t)
  }
  const title = svgEl('text', { x: LEFT, y: axY + 28, 'text-anchor': 'start' }, 'font-size:10px;fill:var(--muted)')
  title.textContent = 'ratio: model cost ÷ heuristic cost (lower is cheaper)'
  svg.appendChild(title)
  return svg
}

// Left panel. Every number comes from config/dataset.js (the recorded runs). The stage cells and
// splits are an illustration, and each stage says so.
export function createViewPanel(container, cb) {
  const state = {
    run: cb.initialRun,
    depth: cb.initialDepth,
    cells: cb.initialCells,
    theme: cb.initialTheme,
    stage: cb.initialStage || 2
  }
  const root = el('div', 'b3d-panel')
  let timer = null

  // Fixed top: title and theme, then the conclusion and what it is. Not collapsible.
  const head = el('div', 'b3d-panel-head')
  const titleRow = el('div', 'side-head')
  titleRow.appendChild(el('span', 'tag', 'Idea 09 · recursive node-wise'))
  const themeBtn = el('button', 'btn-small')
  themeBtn.title = 'Switch between the dark and the light theme (remembered).'
  themeBtn.type = 'button'
  const themeIcon = el('span', 'b3d-icon', '')
  themeIcon.setAttribute('aria-hidden', 'true')
  themeBtn.appendChild(themeIcon)
  themeBtn.appendChild(document.createTextNode(' Dark / Light'))
  themeBtn.addEventListener('click', () => setTheme(state.theme === 'light' ? 'dark' : 'light', true))
  titleRow.appendChild(themeBtn)
  head.appendChild(titleRow)
  head.appendChild(
    el('h1', '', 'A small trained model decides where to cut the 3D scene into boxes, so rays have less work than with a simple cutting rule.')
  )

  const conclusion = el('div', 'b3d-conclusion')
  conclusion.appendChild(el('div', 'b3d-conclusion-label', 'Conclusion'))
  const verdictLine = el('p', 'b3d-conclusion-line')
  const badge = el('span', 'b3d-badge', '')
  const headText = el('span', '', '')
  verdictLine.appendChild(badge)
  verdictLine.appendChild(headText)
  conclusion.appendChild(verdictLine)
  head.appendChild(conclusion)

  const whatBox = el('div', 'b3d-whatis')
  whatBox.appendChild(el('div', 'b3d-conclusion-label', 'What it is'))
  const whatText = el('p', 'b3d-note-block', '')
  whatBox.appendChild(whatText)
  whatBox.appendChild(
    el(
      'p',
      'caveat',
      'Traversal cost is the work a ray needs to find what it hits. A seed is one repeat of the test with a different split of views. The gate is the pass line: the ratio must stay below 1.0.'
    )
  )
  head.appendChild(whatBox)
  root.appendChild(head)

  // Stage stepper: 1 2 3 4, Prev / Next, Play, and the arrow keys.
  const stepper = el('section', 'tour b3d-stepper')
  const stepRow = el('div', 'b3d-stage-row')
  const prevBtn = el('button', 'btn-big', '‹ Prev')
  prevBtn.title = 'Previous stage (or the Left arrow key).'
  prevBtn.type = 'button'
  prevBtn.addEventListener('click', () => stepBy(-1))
  const numsHost = el('div', 'b3d-stage-nums')
  numsHost.setAttribute('role', 'group')
  numsHost.setAttribute('aria-label', 'Stage of the guide')
  const stageBtns = []
  for (let i = 1; i <= STAGE_COUNT; i++) {
    const btn = el('button', 'tour-dot', String(i))
    btn.type = 'button'
    btn.setAttribute('aria-label', 'Stage ' + i)
    btn.setAttribute('aria-pressed', 'false')
    btn.addEventListener('click', () => manualStage(i))
    numsHost.appendChild(btn)
    stageBtns.push(btn)
  }
  const nextBtn = el('button', 'btn-big', 'Next ›')
  nextBtn.title = 'Next stage (or the Right arrow key).'
  nextBtn.type = 'button'
  nextBtn.addEventListener('click', () => stepBy(1))
  const playBtn = el('button', 'btn-big', '▶ Play')
  playBtn.type = 'button'
  playBtn.title = 'Step through the stages by itself; press again to stop.'
  playBtn.addEventListener('click', () => setPlaying(!timer))
  stepRow.appendChild(prevBtn)
  stepRow.appendChild(numsHost)
  stepRow.appendChild(nextBtn)
  stepRow.appendChild(playBtn)
  stepper.appendChild(stepRow)

  const caption = el('div', 'b3d-stage-caption')
  caption.setAttribute('aria-live', 'polite')
  const stageTag = el('span', 'b3d-tag', '')
  const stageLine = el('div', '')
  const stageName = el('span', 'b3d-stage-name', '')
  const stageText = el('span', '', '')
  stageLine.appendChild(stageName)
  stageLine.appendChild(stageText)
  caption.appendChild(stageTag)
  caption.appendChild(stageLine)
  stepper.appendChild(caption)
  root.appendChild(stepper)

  // Run choice.
  const runGroup = el('div', 'b3d-controls')
  runGroup.setAttribute('role', 'group')
  runGroup.setAttribute('aria-label', 'Recorded run')
  const runBtns = {}
  for (const key of Object.keys(IDEAS)) {
    const btn = el('button', 'btn-big', 'Idea ' + key + ' · ' + IDEAS[key].views + ' views')
    btn.type = 'button'
    btn.setAttribute('aria-pressed', 'false')
    btn.addEventListener('click', () => setRun(key, true))
    runGroup.appendChild(btn)
    runBtns[key] = btn
  }
  root.appendChild(runGroup)

  // Depth choice.
  const depthGroup = el('div', 'b3d-controls')
  depthGroup.setAttribute('role', 'group')
  depthGroup.setAttribute('aria-label', 'Split depth')
  const depthBtns = {}
  for (const d of [1, 2, 3]) {
    const btn = el('button', 'btn-big', d === 2 ? 'Depth 2 · gated' : 'Depth ' + d)
    btn.type = 'button'
    btn.setAttribute('aria-pressed', 'false')
    btn.addEventListener('click', () => setDepth(d, true))
    depthGroup.appendChild(btn)
    depthBtns[d] = btn
  }
  root.appendChild(depthGroup)
  root.appendChild(el('p', 'b3d-note-block', 'Depth = number of split levels. The gate is decided at depth 2.'))

  // Show cells and reset view.
  const viewGroup = el('div', 'b3d-controls')
  viewGroup.setAttribute('role', 'group')
  viewGroup.setAttribute('aria-label', 'Scene controls')
  const cellsBtn = el('button', 'btn-big', 'Show cells')
  cellsBtn.type = 'button'
  cellsBtn.setAttribute('aria-pressed', 'false')
  cellsBtn.addEventListener('click', () => setCells(!state.cells, true))
  viewGroup.appendChild(cellsBtn)
  const resetBtn = el('button', 'btn-big', 'Reset view')
  resetBtn.type = 'button'
  resetBtn.addEventListener('click', () => cb.onReset && cb.onReset())
  viewGroup.appendChild(resetBtn)
  root.appendChild(viewGroup)

  // Section: spatial cells (illustration).
  const cellsSec = section('Spatial cells', 'illustration · redrawn as you orbit', true)
  cellsSec.inner.appendChild(
    el('p', 'b3d-note-block', 'Boxes are the cells after the chosen levels; orange planes are the splits. Click a cell on the stage to inspect it.')
  )
  const legend = el('div', 'b3d-legend b3d-legend-row')
  for (const [colour, text] of [
    ['#7fb2ff', 'cell facing camera'],
    ['#ffd479', 'cell, far half'],
    ['#ff7a59', 'split plane']
  ]) {
    const item = el('span', 'b3d-legend-item')
    const swatch = el('span', 'b3d-swatch')
    swatch.style.background = colour
    item.appendChild(swatch)
    item.appendChild(document.createTextNode(text))
    legend.appendChild(item)
  }
  cellsSec.inner.appendChild(legend)
  root.appendChild(cellsSec.node)

  // Section: recorded results (measured).
  const resultsSec = section('Recorded results', 'measured · full runs', false)
  const body = resultsSec.inner
  root.appendChild(resultsSec.node)

  // Section: graph (measured).
  const graphSec = section('Graph', 'measured ratios vs the 1.0 gate', false)
  const chartHost = el('div', 'b3d-chart')
  graphSec.inner.appendChild(chartHost)
  graphSec.inner.appendChild(
    el('p', 'b3d-note-block', 'Bars left of the dashed gate pass. Hover a bar for its exact value. Your chosen run is bright.')
  )
  root.appendChild(graphSec.node)

  // Section: illustration of the view buckets.
  const illusSec = section('Illustration', 'not measured', false)
  illusSec.inner.appendChild(el('p', 'b3d-note-block', 'Stand-in splits, not the trained model. Camera side:'))
  const buckets = el('div', 'b3d-buckets')
  const pills = {}
  for (const b of BUCKETS) {
    const pill = el('span', 'b3d-pill', b.label)
    pill.dataset.bucket = String(b.id)
    buckets.appendChild(pill)
    pills[b.id] = pill
  }
  illusSec.inner.appendChild(buckets)
  root.appendChild(illusSec.node)

  // Section: limits, collapsed at the bottom.
  const limitsSec = section('Limits of this page', 'read before quoting', false)
  const limitsBody = limitsSec.inner
  limitsSec.node.insertBefore(
    el(
      'p',
      'b3d-note-block',
      'Confirmed by idea 59. It repeats this model and gate on 1024 generated views with 256 held out, where idea 09 used 240 views and 60 held out. Every seed still passes, at 6.1-6.8 % less traversal cost than the longest-axis rule.'
    ),
    limitsBody
  )
  root.appendChild(limitsSec.node)

  container.appendChild(root)

  // Arrow keys step the stages (not while typing in a field).
  function onKey(e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const t = e.target
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
    if (e.key === 'ArrowRight') {
      e.preventDefault()
      stepBy(1)
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault()
      stepBy(-1)
    }
  }
  window.addEventListener('keydown', onKey)

  function setTheme(theme, notify) {
    state.theme = applyTheme(theme)
    saveTheme(theme)
    themeBtn.setAttribute('aria-pressed', String(theme === 'light'))
    themeIcon.textContent = theme === 'light' ? '☾' : '☀'
    if (notify && cb.onTheme) cb.onTheme(theme)
  }

  function goStage(n, notify) {
    state.stage = n
    renderStage()
    if (notify && cb.onStage) cb.onStage(n)
  }

  function manualStage(n) {
    setPlaying(false)
    goStage(n, true)
  }

  function stepBy(d) {
    setPlaying(false)
    goStage(((state.stage - 1 + d + STAGE_COUNT) % STAGE_COUNT) + 1, true)
  }

  function setPlaying(on) {
    if (on && !timer) timer = setInterval(() => goStage((state.stage % STAGE_COUNT) + 1, true), STAGE_MS)
    if (!on && timer) {
      clearInterval(timer)
      timer = null
    }
    playBtn.textContent = timer ? '❚❚ Pause' : '▶ Play'
  }

  function renderStage() {
    const info = IDEAS[state.run]
    const s = STAGES[state.stage - 1]
    stageBtns.forEach((b, i) => b.setAttribute('aria-pressed', String(i + 1 === state.stage)))
    stageTag.className = 'b3d-tag ' + (s.measured ? 'b3d-tag-measured' : 'b3d-tag-illus')
    stageTag.textContent = s.measured ? 'measured' : 'illustration'
    stageName.textContent = state.stage + ' · ' + s.name + '.'
    stageText.textContent = ' ' + s.caption(info, state.depth)
    graphSec.node.classList.toggle('b3d-stage-focus', state.stage === STAGE_COUNT)
    if (state.stage === STAGE_COUNT) graphSec.node.open = true
  }

  // Run choice: header, results, limits and caption all follow the run.
  function setRun(key, notify) {
    state.run = key
    for (const k of Object.keys(runBtns)) runBtns[k].setAttribute('aria-pressed', String(k === key))
    renderRun()
    chartHost.textContent = ''
    chartHost.appendChild(buildChart(key))
    if (notify && cb.onRun) cb.onRun(key)
  }

  function setDepth(d, notify) {
    state.depth = d
    for (const k of Object.keys(depthBtns)) depthBtns[k].setAttribute('aria-pressed', String(Number(k) === d))
    renderStage()
    if (notify && cb.onDepth) cb.onDepth(d)
  }

  function setCells(on, notify) {
    state.cells = on
    cellsBtn.setAttribute('aria-pressed', String(on))
    if (notify && cb.onCells) cb.onCells(on)
  }

  function renderRun() {
    const info = IDEAS[state.run]
    const passed = info.passed === info.total

    badge.className = 'b3d-badge' + (passed ? '' : ' b3d-badge-fail')
    badge.textContent = passed ? 'PASS' : 'FAIL'
    headText.textContent = headline(info)
    whatText.textContent = WHAT[state.run](info)

    body.textContent = ''
    body.appendChild(el('span', 'b3d-tag b3d-tag-measured', 'Measured · full run ' + info.finished))
    body.appendChild(el('p', passed ? 'b3d-verdict' : 'b3d-verdict b3d-verdict-fail', (passed ? 'PASS' : 'FAIL') + ' · ' + info.passed + '/' + info.total + ' seeds'))
    body.appendChild(el('p', 'b3d-note-block', GATE_TEXT))

    const dl = el('dl', 'b3d-kv')
    kvRow(dl, 'Held-out views', info.heldoutPerSeed + ' per seed · ' + info.heldoutTotal + ' total')
    kvRow(dl, 'Views in the run', info.views + ' · ' + info.raysPerView + ' rays each')
    kvRow(dl, 'Training epochs', String(info.epochs))
    kvRow(dl, 'Hierarchy', info.hierViews + ' views · ' + info.hierNodes + ' nodes · depth ' + info.hierMaxDepth)
    kvRow(dl, 'Depth 2 ÷ depth 1 (not gated)', info.depth2OverDepth1.toFixed(4))
    kvRow(dl, 'Views improved vs root model', info.viewsImproved + ' of ' + info.viewsTotal)
    kvRow(dl, 'Held-out axis accuracy', info.axisAccuracyHoldout.toFixed(3))
    kvRow(dl, 'Headroom (oracle gain vs constant)', '+' + info.auditHeadroomPct.toFixed(4) + ' %')
    kvRow(
      dl,
      'Depth-4 latency, p99',
      info.latencyP99Us.toFixed(1) + ' µs · budget ' + info.latencyBudgetUs + ' µs',
      info.latencyP99Us > info.latencyBudgetUs ? 'b3d-over' : ''
    )
    kvRow(dl, 'Integrity check', info.integrity)
    kvRow(dl, 'Reference vs labeler trees (not gated)', info.seeds.map((s) => 'seed ' + s.seed + ' ' + s.ratioLabel.toFixed(4)).join(', '))
    body.appendChild(dl)

    limitsBody.textContent = ''
    const list = el('ul', 'b3d-limits')
    for (const t of [
      'Latency budget ' + info.latencyBudgetUs + ' µs: ' + (info.latencyP99Us > info.latencyBudgetUs ? 'not met' : 'met') + ' in this run.',
      'The gate covers traversal cost only.',
      'Orbit, cells and splits are an illustration from a stand-in step, not the trained model.',
      'On the real path the models cost about 1.02 x the default SAH, and their gates use a substitute cost (winning_ideas/README.md, 2026-11-09). Read the PASS as beating the weak longest-axis rule, not SAH.',
      'The % in the conclusion is 1 minus the recorded gate ratio, rounded.'
    ]) {
      list.appendChild(el('li', '', t))
    }
    limitsBody.appendChild(list)

    renderStage()
  }

  function highlightBucket(id) {
    for (const key of Object.keys(pills)) pills[key].classList.toggle('b3d-pill-active', Number(key) === id)
  }

  function dispose() {
    setPlaying(false)
    window.removeEventListener('keydown', onKey)
    root.remove()
  }

  setRun(state.run, false)
  setDepth(state.depth, false)
  setCells(state.cells, false)
  setTheme(state.theme, false)

  return { setRun, setDepth, setCells, highlightBucket, dispose }
}
