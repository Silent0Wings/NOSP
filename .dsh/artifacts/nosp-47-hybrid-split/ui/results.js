import { IDEAS, SEEDS, GATE, SHARED } from '../config/dataset.js'
import { STAGE_NAMES } from '../config/constants.js'

// Every value shown here is read from config/dataset.js, which copies it from the recorded
// verdict.json files. Bars and the chart scale are for display only. The plain % in the
// conclusion are only 1 minus (or the gap from 1 of) the recorded ratio.
const LO = 0.96
const HI = 1.04
const SVG_NS = 'http://www.w3.org/2000/svg'
const PLAY_MS = 2500
export const ROOT_T_MIN = 0.2
export const ROOT_T_MAX = 0.8
const ROOT_T_STEP = 0.01

const WHAT_IT_IS =
  'The bunny is cut once by one plane that every camera view shares. Below that plane, a trained network ' +
  'picks a cut for each side, based on the view. It is scored on views it never trained on, by counted ' +
  'traversal steps against a plain SAH tree.'

// One caption per stage. The tag says whether the stage shows recorded numbers, an illustration or measured results.
const STAGE_INFO = [
  { caption: 'The bunny mesh alone. Nothing is split yet.', tag: 'no numbers', kind: 'none' },
  {
    caption: 'One fixed root cut and the two cells it makes. The cut is recorded; the triangle counts come from the mesh.',
    tag: 'recorded cut',
    kind: 'recorded'
  },
  {
    caption: 'Each side gets a cut below the root that follows the camera view. A stand-in rule until the real network has loaded.',
    tag: 'illustration',
    kind: 'illus'
  },
  {
    caption: 'Cost against default SAH on held-out views, seeds 1337, 7 and 42. Lower is cheaper. The H1 bars are highlighted.',
    tag: 'measured',
    kind: 'measured'
  }
]

// Stage 3 when the real network's cuts are drawn (main.js decides: idea 47 at its recorded root, network loaded).
const LIVE_STAGE = {
  caption:
    'Each side gets a cut below the root from the real trained network, run in your browser on the recorded held-out view nearest your camera.',
  tag: 'live network',
  kind: 'recorded'
}

const SAH_LINE = 'SAH = 1.000'

const H1_TEXT =
  'One shared cut splits the 3D bunny in two, then a small trained model cuts each half, so rays do less work than with a simple cutting rule.'
const WORDS_TEXT =
  'SAH is the usual cost-based way to cut a scene into boxes. H0, H1 and H2 are three ways to choose the cuts (see the graph). Held-out views are test views the model never trained on. A seed is one repeat of the test.'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function svgEl(tag, attrs) {
  const node = document.createElementNS(SVG_NS, tag)
  for (const k of Object.keys(attrs || {})) node.setAttribute(k, String(attrs[k]))
  return node
}

function button(label, cls, onClick) {
  const b = el('button', cls, label)
  b.type = 'button'
  b.addEventListener('click', onClick)
  return b
}

function pct(v) {
  return Math.max(1, Math.min(100, ((v - LO) / (HI - LO)) * 100))
}

// Plain % from recorded ratios across seeds, e.g. ratios 0.98431 and 0.98170 give "1.6-1.8 %".
function rangeText(ratios) {
  const pcts = ratios.map((r) => Math.abs(1 - r) * 100)
  const lo = Math.min(...pcts).toFixed(1)
  const hi = Math.max(...pcts).toFixed(1)
  return (lo === hi ? lo : lo + '-' + hi) + ' %'
}

function compareText(ratios, other) {
  const worse = ratios.some((r) => r >= 1)
  return rangeText(ratios) + (worse ? ' more' : ' cheaper') + ' than ' + other
}

function conclusionLine(run, runs) {
  const seeds = run.passed === run.total ? 'all ' + run.total + ' seeds' : run.passed + ' of ' + run.total + ' seeds'
  const heur = compareText(runs.map((r) => r.h1VsHeuristic), 'the longest-axis rule')
  const node = compareText(runs.map((r) => r.h1VsH0), 'fully node-wise')
  return run.verdict + ': H1 is ' + heur + ' and ' + node + ', on ' + seeds + '.'
}

function segmented(options, onPick, groupLabel) {
  const wrap = el('div', 'switch')
  wrap.setAttribute('role', 'group')
  wrap.setAttribute('aria-label', groupLabel)
  const buttons = new Map()
  for (const [key, label] of options) {
    const b = button(label, '', () => onPick(key))
    b.setAttribute('aria-pressed', 'false')
    wrap.appendChild(b)
    buttons.set(key, b)
  }
  function mark(key) {
    for (const [k, b] of buttons) b.setAttribute('aria-pressed', String(k === key))
  }
  return { node: wrap, mark }
}

function section(title, summary, nodes, open = false) {
  const d = el('details', 'details b3d-section')
  d.open = open
  const s = el('summary', 'b3d-sum')
  s.appendChild(el('span', 'b3d-sum-title', title))
  s.appendChild(el('span', 'b3d-sum-text', summary))
  d.appendChild(s)
  const body = el('div', 'b3d-sum-body')
  for (const n of nodes) body.appendChild(n)
  d.appendChild(body)
  return d
}

function line(text, cls) {
  return el('p', cls || 'b3d-note-block', text)
}

// Measured chart: per seed, the three arms' cost divided by default SAH, bars from the SAH line.
function ratioChart(run) {
  const W = 320
  const H = 200
  const padL = 46
  const padR = 12
  const padT = 16
  const padB = 36
  const yMin = 1.0
  const yMax = 1.03
  const plotH = H - padT - padB
  const plotW = W - padL - padR
  const yOf = (v) => padT + ((yMax - v) / (yMax - yMin)) * plotH

  const svg = svgEl('svg', {
    viewBox: '0 0 ' + W + ' ' + H,
    class: 'b3d-chart',
    role: 'img',
    'aria-label': run.shortTitle + ': cost divided by default SAH for H0, H1 and H2 on seeds 1337, 7 and 42'
  })
  for (const t of [1.0, 1.01, 1.02, 1.03]) {
    svg.appendChild(svgEl('line', { x1: padL, x2: W - padR, y1: yOf(t), y2: yOf(t), class: 'b3d-grid' }))
    const lbl = svgEl('text', { x: padL - 6, y: yOf(t) + 3, 'text-anchor': 'end', class: 'b3d-axis' })
    lbl.textContent = t.toFixed(2)
    svg.appendChild(lbl)
  }
  const yTitle = svgEl('text', { x: 4, y: padT - 4, class: 'b3d-axis' })
  yTitle.textContent = 'cost / SAH'
  svg.appendChild(yTitle)

  const series = [
    ['H0', 'h0VsSah', 'b3d-bar-h0'],
    ['H1', 'h1VsSah', 'b3d-bar-h1'],
    ['H2', 'h2VsSah', 'b3d-bar-h2']
  ]
  const groupW = plotW / SEEDS.length
  const barW = 22
  const gap = 6
  SEEDS.forEach((sd, i) => {
    const gx = padL + i * groupW + groupW / 2
    const startX = gx - (series.length * barW + (series.length - 1) * gap) / 2
    series.forEach(([name, key, cls], j) => {
      const v = run.seeds[sd][key]
      const x = startX + j * (barW + gap)
      const top = yOf(v)
      const base = yOf(1.0)
      const rect = svgEl('rect', { x, y: Math.min(top, base), width: barW, height: Math.abs(base - top), rx: 2, class: cls })
      // Hover tooltip with the exact recorded value.
      const tip = svgEl('title')
      tip.textContent = name + ' / SAH, seed ' + sd + ': ' + v.toFixed(5)
      rect.appendChild(tip)
      svg.appendChild(rect)
      const val = svgEl('text', { x: x + barW / 2, y: top - 4, 'text-anchor': 'middle', class: 'b3d-axis' })
      val.textContent = v.toFixed(3)
      svg.appendChild(val)
    })
    const xl = svgEl('text', { x: gx, y: H - 12, 'text-anchor': 'middle', class: 'b3d-axis' })
    xl.textContent = 'seed ' + sd
    svg.appendChild(xl)
  })
  // The gate line: SAH = 1.000. Its label sits in the legend below the chart, clear of the bars.
  svg.appendChild(svgEl('line', { x1: padL, x2: W - padR, y1: yOf(1), y2: yOf(1), class: 'b3d-sah-line' }))
  return svg
}

function keyItem(cls, text) {
  const item = el('span', 'b3d-key')
  item.appendChild(el('span', 'b3d-swatch ' + cls))
  item.appendChild(document.createTextNode(text))
  return item
}

function chartBlock(run) {
  const wrap = el('div', 'b3d-chart-wrap')
  wrap.appendChild(el('div', 'b3d-chart-cap', run.shortTitle + ' · ' + run.heldOutViews + ' held-out views (measured)'))
  wrap.appendChild(ratioChart(run))
  const legend = el('div', 'b3d-chart-legend')
  legend.appendChild(keyItem('b3d-bar-h0', 'H0 fully node-wise'))
  legend.appendChild(keyItem('b3d-bar-h1', 'H1 fixed root + node-wise (gate arm)'))
  legend.appendChild(keyItem('b3d-bar-h2', 'H2 per-view root (oracle)'))
  legend.appendChild(keyItem('b3d-sah-key', 'dashed line: ' + SAH_LINE + ', the gate baseline'))
  wrap.appendChild(legend)
  return wrap
}

export function createResults(container, handlers) {
  const root = el('div', 'b3d-panel')
  let timer = null
  let currentStage = 2

  // Header: title and theme switch.
  const head = el('div', 'side-head')
  head.appendChild(el('span', 'tag', 'Ideas 47 and 61 · hybrid split'))
  const themeBtn = button('Dark / Light', 'btn-small', () => handlers.onTheme())
  themeBtn.setAttribute('aria-pressed', 'false')
  themeBtn.title = 'Switch between the dark and the light theme (remembered).'
  head.appendChild(themeBtn)
  root.appendChild(head)
  root.appendChild(el('h1', '', H1_TEXT))

  // Always visible: the verdict, then one line with the measured headline.
  const conclusion = el('div', 'b3d-conclusion')
  const concHead = el('div', 'b3d-conc-head')
  concHead.appendChild(el('span', 'b3d-sum-title', 'Conclusion'))
  const verdictNode = el('span', 'b3d-verdict', 'PASS')
  concHead.appendChild(verdictNode)
  const concLine = el('p', 'b3d-conc-line', '')
  const concSah = el('p', 'b3d-conc-sub', '')
  conclusion.appendChild(concHead)
  conclusion.appendChild(concLine)
  conclusion.appendChild(concSah)
  root.appendChild(conclusion)

  const what = el('div', 'b3d-what')
  what.appendChild(el('span', 'b3d-sum-title', 'What it is'))
  what.appendChild(el('p', 'b3d-what-text', WHAT_IT_IS))
  what.appendChild(el('p', 'caveat', WORDS_TEXT))
  root.appendChild(what)

  // The real network, live (network/live47.js): what was checked against the recorded run, and the cuts for the nearest view.
  const liveBox = el('section', 'live-net')
  liveBox.setAttribute('aria-live', 'polite')
  liveBox.appendChild(el('span', 'b3d-sum-title', 'The real network, live'))
  const liveStatus = el('p', '', 'Loading the recorded model and ONNX Runtime Web...')
  const liveLineNode = el('p', 'live-view', '')
  liveBox.appendChild(liveStatus)
  liveBox.appendChild(liveLineNode)
  liveBox.appendChild(
    el(
      'p',
      'caveat',
      'This is idea 47\'s own trained network (the one that picks the cuts below the fixed root, seed 1337). A node\'s inputs need its own triangles, which the recorded run built with its C++ walker, so the page runs the network on the recorded held-out view nearest your camera, not on a camera it has never seen. Time in your browser is not the recorded time. Idea 61 repeats this flow with its own networks, which are not loaded here: with idea 61 selected, or a moved root, the cuts stay the stand-in.'
    )
  )
  root.appendChild(liveBox)

  // Stage stepper: walks the pipeline on the 3-D scene, one stage per step.
  function stopPlay() {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    playBtn.textContent = 'Play'
  }

  function goTo(stage) {
    const next = Math.min(4, Math.max(1, stage))
    if (next !== currentStage) handlers.onStage(next)
  }

  function step(delta) {
    stopPlay()
    goTo(currentStage + delta)
  }

  function togglePlay() {
    if (timer !== null) {
      stopPlay()
      return
    }
    if (currentStage >= 4) goTo(1)
    playBtn.textContent = 'Pause'
    timer = setInterval(() => {
      if (currentStage >= 4) {
        stopPlay()
        return
      }
      goTo(currentStage + 1)
    }, PLAY_MS)
  }

  function onKey(event) {
    if (event.altKey || event.ctrlKey || event.metaKey) return
    const tag = event.target && event.target.tagName
    // The camera uses the arrow keys when the scene canvas has focus, so those keys are left to it.
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || tag === 'CANVAS') return
    if (event.key === 'ArrowRight') {
      event.preventDefault()
      step(1)
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault()
      step(-1)
    }
  }
  document.addEventListener('keydown', onKey)

  const stepper = el('section', 'tour b3d-stepper')
  stepper.appendChild(el('span', 'b3d-sum-title', 'Stages'))
  const stageSeg = segmented(
    [
      ['1', '1'],
      ['2', '2'],
      ['3', '3'],
      ['4', '4']
    ],
    (k) => {
      stopPlay()
      goTo(Number(k))
    },
    'Stage of the guide'
  )
  stepper.appendChild(stageSeg.node)
  const prevBtn = button('Prev', 'btn-big', () => step(-1))
  prevBtn.title = 'Previous stage (or the Left arrow key).'
  const playBtn = button('Play', 'btn-big', togglePlay)
  playBtn.title = 'Step through the stages by itself; press again to stop.'
  const nextBtn = button('Next', 'btn-big', () => step(1))
  nextBtn.title = 'Next stage (or the Right arrow key).'
  const nav = el('div', 'b3d-stage-nav')
  nav.appendChild(prevBtn)
  nav.appendChild(playBtn)
  nav.appendChild(nextBtn)
  stepper.appendChild(nav)
  const stageLive = el('div', 'b3d-stage-live')
  stageLive.setAttribute('aria-live', 'polite')
  const stageHead = el('div', 'b3d-stage-head')
  const stageName = el('span', 'b3d-stage-name', '')
  const stageTag = el('span', 'b3d-stage-tag', '')
  stageHead.appendChild(stageName)
  stageHead.appendChild(stageTag)
  const stageCap = el('p', 'b3d-stage-cap', '')
  stageLive.appendChild(stageHead)
  stageLive.appendChild(stageCap)
  stepper.appendChild(stageLive)
  root.appendChild(stepper)

  // Scene controls.
  const modeSeg = segmented(
    [
      ['global', 'Global root split'],
      ['local', 'Local splits below root']
    ],
    (m) => handlers.onMode(m),
    'What the scene shows'
  )

  const cellsBtn = button('Show cells', 'btn-big', () => handlers.onCells(cellsBtn.getAttribute('aria-pressed') !== 'true'))
  cellsBtn.setAttribute('aria-pressed', 'true')
  const resetBtn = button('Reset view', 'btn-big', () => handlers.onReset())
  const toolRow = el('div', 'b3d-controls')
  toolRow.setAttribute('role', 'group')
  toolRow.setAttribute('aria-label', 'Scene controls')
  toolRow.appendChild(cellsBtn)
  toolRow.appendChild(resetBtn)

  // Slider for the root cut position. It redraws the illustration only.
  const sliderTop = el('div', 'b3d-slider-top')
  sliderTop.appendChild(el('span', '', 'Root cut position t'))
  const sliderOut = el('span', 'b3d-stage-tag', '')
  sliderTop.appendChild(sliderOut)
  const slider = el('input')
  slider.type = 'range'
  slider.min = String(ROOT_T_MIN)
  slider.max = String(ROOT_T_MAX)
  slider.step = String(ROOT_T_STEP)
  slider.setAttribute('aria-label', 'Root cut position t')
  slider.addEventListener('input', () => handlers.onRootT(Number(slider.value)))
  const sliderNote = el('p', 'b3d-slider-note', '')
  const sliderBox = el('div', 'b3d-slider')
  sliderBox.appendChild(sliderTop)
  sliderBox.appendChild(slider)
  sliderBox.appendChild(sliderNote)

  root.appendChild(section('Scene', 'cuts, cells, cut position', [modeSeg.node, toolRow, sliderBox], true))

  const ideaSeg = segmented(
    IDEAS.map((i) => [i.id, 'Idea ' + i.id]),
    (id) => handlers.onIdea(id),
    'Recorded idea'
  )
  const seedSeg = segmented(
    SEEDS.map((s) => [String(s), 'seed ' + s]),
    (s) => handlers.onSeed(Number(s)),
    'Seed of the recorded run'
  )
  root.appendChild(section('Recorded run', 'idea and seed', [ideaSeg.node, seedSeg.node], true))

  const chartsBox = el('div', 'b3d-group')
  chartsBox.appendChild(chartBlock(IDEAS[0]))
  chartsBox.appendChild(chartBlock(IDEAS[1]))
  const graphSec = section('Graph: cost vs SAH per seed (measured)', 'idea 47 and idea 61', [chartsBox])
  root.appendChild(graphSec)

  const armsBox = el('div', 'b3d-group')
  const gateBox = el('div', 'b3d-group')
  const rootBox = el('div', 'b3d-group')
  const noteBox = el('div', 'b3d-group')
  root.appendChild(section('Arms vs default SAH', 'selected run and seed', [armsBox]))
  root.appendChild(section('Gate: every seed must pass', 'two checks per seed', [gateBox]))
  root.appendChild(section('Fixed root and checks', 'recorded', [rootBox]))

  noteBox.appendChild(el('p', 'caveat', SHARED.sahNote))
  noteBox.appendChild(
    line('Costs are nosp_pred_eval counts: predicted levels, then SAH below them. They are counted traversal cost, not measured time.')
  )
  noteBox.appendChild(line(SHARED.thresholdsNote))
  noteBox.appendChild(
    line('The root cut and the triangle shares come from the mesh and the record. The below-root cuts are the real network\'s once it has loaded, for idea 47 at its recorded root; a moved root slider, idea 61 or a network that cannot load leave the stand-in rule, which is an illustration.')
  )
  noteBox.appendChild(
    line(
      'Confirmed by idea 61. It repeats this flow on 1024 generated views with 256 held out, where idea 47 held out 60, and trains the fully node-wise control for 120 epochs, not 60. Every seed still passes: H1 is 1.8-1.9 % cheaper than the longest-axis rule and 0.8-1.0 % cheaper than the fully node-wise control.'
    )
  )
  root.appendChild(section('Limits of this page', 'SAH, counts, illustration', [noteBox]))

  const footer = el('div', 'b3d-footer')
  footer.appendChild(el('span', 'b3d-note', 'Idea 47: 240-view dataset, 60 held out. Idea 61: 1024 views, 256 held out.'))
  root.appendChild(footer)

  container.appendChild(root)

  function setTheme(theme) {
    themeBtn.setAttribute('aria-pressed', String(theme === 'light'))
  }

  function setState(state) {
    const run = IDEAS.find((i) => i.id === state.idea)
    const s = run.seeds[state.seed]
    const runs = SEEDS.map((sd) => run.seeds[sd])
    const recorded = Math.abs(state.rootT - run.fixedRootT) < 1e-9
    currentStage = state.stage

    modeSeg.mark(state.mode)
    ideaSeg.mark(state.idea)
    seedSeg.mark(String(state.seed))
    stageSeg.mark(String(state.stage))
    cellsBtn.setAttribute('aria-pressed', String(!!state.cells))
    setTheme(state.theme)
    root.classList.toggle('b3d-stage-result', state.stage === 4)
    if (state.stage === 4) graphSec.open = true

    // Conclusion: verdict and headline from the recorded runs.
    verdictNode.textContent = run.verdict
    verdictNode.className = run.verdict === 'PASS' ? 'b3d-verdict' : 'b3d-verdict b3d-verdict-warn'
    concLine.textContent = conclusionLine(run, runs)
    concSah.textContent = 'Plain SAH is still cheaper: H1 costs ' + rangeText(runs.map((r) => r.h1VsSah)) + ' more (not part of the gate).'

    // Stage stepper.
    const info = state.stage === 3 && state.liveOn ? LIVE_STAGE : STAGE_INFO[state.stage - 1]
    stageName.textContent = state.stage + ' · ' + STAGE_NAMES[state.stage - 1]
    stageTag.textContent = info.tag
    stageTag.className = 'b3d-stage-tag b3d-stage-tag-' + info.kind
    stageCap.textContent = info.caption
    prevBtn.disabled = state.stage <= 1
    nextBtn.disabled = state.stage >= 4

    // Root slider.
    slider.value = String(state.rootT)
    sliderOut.textContent = 't = ' + state.rootT.toFixed(2)
    sliderNote.textContent = recorded
      ? 'Recorded cut. The numbers on this page use this value.'
      : 'Moved cut: illustration only. Recorded numbers stay at t = ' + run.fixedRootT.toFixed(2) + '.'

    const arms = [
      ['H0 · fully node-wise', 'control (idea 09 recipe)', s.h0VsSah, false],
      ['H1 · fixed root + node-wise', 'gate arm', s.h1VsSah, true],
      ['H2 · each view\'s own root', 'oracle, reported only', s.h2VsSah, false],
      ['Heuristic · longest axis', 'gate baseline, one value per run', run.heuristicVsSah, false]
    ]
    const armRows = []
    for (const [name, role, value, win] of arms) {
      const row = el('div', 'b3d-arm' + (win ? ' b3d-arm-win' : ''))
      const label = el('div')
      label.appendChild(el('div', '', name))
      label.appendChild(el('div', 'b3d-arm-role', role))
      const track = el('span', 'b3d-track')
      const fill = el('span', 'b3d-fill b3d-fill-sah')
      fill.style.width = pct(value) + '%'
      const sahLine = el('span', 'b3d-sahline')
      sahLine.style.left = pct(1) + '%'
      track.appendChild(fill)
      track.appendChild(sahLine)
      row.appendChild(label)
      row.appendChild(track)
      row.appendChild(el('span', 'b3d-arm-value', value.toFixed(5)))
      armRows.push(row)
    }
    armsBox.replaceChildren(...armRows)

    const gateRows = [el('div', 'b3d-tag', 'Recorded verdict: ' + run.verdict + ', ' + run.passed + '/' + run.total + ' seeds pass.')]
    for (const sd of SEEDS) {
      const r = run.seeds[sd]
      const okA = r.h1VsH0 <= GATE.h1VsH0Max
      const okB = r.h1VsHeuristic < GATE.h1VsHeuristicMax
      const rowA = el('div', 'b3d-check')
      rowA.appendChild(el('span', '', 'seed ' + sd + ' · H1 / H0 (need <= 1)'))
      rowA.appendChild(el('b', '', r.h1VsH0.toFixed(5)))
      rowA.appendChild(el('span', okA ? 'b3d-badge' : 'b3d-badge b3d-badge-warn', okA ? 'pass' : 'fail'))
      const rowB = el('div', 'b3d-check')
      rowB.appendChild(el('span', '', 'seed ' + sd + ' · H1 / heuristic (need < 1)'))
      rowB.appendChild(el('b', '', r.h1VsHeuristic.toFixed(5)))
      rowB.appendChild(el('span', okB ? 'b3d-badge' : 'b3d-badge b3d-badge-warn', okB ? 'pass' : 'fail'))
      gateRows.push(rowA, rowB)
    }
    gateBox.replaceChildren(...gateRows)

    rootBox.replaceChildren(
      line('Root cut: axis ' + run.fixedRootAxis + ', t = ' + run.fixedRootT.toFixed(2) + ', chosen on ' + run.trainingViews + ' training views.'),
      line(
        'Cost of that root vs each view\'s best root: ' + run.regretTrain.toFixed(5) + ' (training), ' +
          run.regretHeldout.toFixed(5) + ' (held-out).'
      ),
      line(
        'Held-out axis accuracy, seed ' + state.seed + ': H0 ' + (s.axisAccH0 * 100).toFixed(1) +
          ' %, H1 ' + (s.axisAccH1 * 100).toFixed(1) + ' %.'
      ),
      line(
        'Parity with a loop over all triangles: ' + run.parityRays + ' rays, ' + run.parityHits +
          ' hits, ' + run.parityMismatches + ' mismatches.'
      ),
      line('Dataset: ' + run.dataset + ' (' + run.heldOutViews + ' held-out views).')
    )
  }

  function dispose() {
    stopPlay()
    document.removeEventListener('keydown', onKey)
    root.remove()
  }

  function setLive(info) {
    if (info.status) liveStatus.textContent = info.status
    liveLineNode.textContent = info.line || ''
  }

  return { setState, setTheme, setLive, dispose }
}
