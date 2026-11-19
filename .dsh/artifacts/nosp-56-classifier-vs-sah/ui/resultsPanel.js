import { RUN56, RUN62, PICKS56 } from '../config/dataset.js'
import { ratioChart, barChart } from './chart.js'

// Stage stepper text. Each stage changes what the 3-D scene shows (see applyStage in js/main.js).
const STAGES = [
  { name: 'Input', caption: 'The bunny mesh alone. Nothing is drawn yet.', tag: 'Real mesh, nothing measured' },
  { name: 'Structure', caption: 'The SAH cut (grey) and the classifier cut (orange), each with the two boxes it makes.', tag: 'Illustration' },
  { name: 'Decision', caption: 'For this camera view, the classifier cut is the one the illustration picks. SAH is dimmed.', tag: 'Illustration, not the recorded pick' },
  { name: 'Result', caption: 'Recorded cost against SAH on unseen directions. The graph is open below.', tag: 'Measured' }
]

const WHAT =
  'The idea replaces the default cut rule of a ray-tracing tree (SAH, the surface-area heuristic) with a small classifier that picks a cell for each view direction. ' +
  'The test counts its cost against SAH on directions it never trained on; idea 62 repeats the check with re-jittered rays.'

const LIMITS = [
  'Cost is the frozen proxy (Ct · box + Ci · tri), not wall time. Idea 58 found no wall-clock gain.',
  'winning_ideas/README.md: bvh-index alone is about 1.2 % cheaper than the default SAH on the bunny.',
  'Boxes and planes in the scene are illustrations computed from the bunny triangles, not the classifier\'s output.',
  'The summaries give cell ids only, so a cell cannot be tied to a plane.',
  'Reported (interleaved) is not gated. Gated (unseen directions) is the verdict test.'
]

// Headline numbers are read from config/dataset.js (verdict.json and gate_summary.md values).
const gatedVs = RUN56.gated.perSeed.map((s) => s.vsSah)
const cheaperLo = ((1 - Math.max(...gatedVs)) * 100).toFixed(1)
const cheaperHi = ((1 - Math.min(...gatedVs)) * 100).toFixed(1)
const HEADLINE =
  RUN56.passed + '/' + RUN56.total + ' seeds pass: ' + cheaperLo + '-' + cheaperHi +
  ' % cheaper than SAH on unseen directions (ratio ' + Math.min(...gatedVs).toFixed(5) + ' to ' + Math.max(...gatedVs).toFixed(5) + ').'

function el(tag, cls, text) {
  const n = document.createElement(tag)
  if (cls) n.className = cls
  if (text !== undefined) n.textContent = text
  return n
}

function button(text, pressed, onClick, label) {
  const b = el('button', 'b3d-btn r-pill' + (pressed ? ' r-tab-on' : ''), text)
  b.type = 'button'
  b.setAttribute('aria-pressed', String(!!pressed))
  if (label) b.setAttribute('aria-label', label)
  b.addEventListener('click', onClick)
  return b
}

// Same test the verdict applies: all three criteria below 1.
function passes(s) {
  return s.vsSah < 1 && s.vsSahCi[1] < 1 && s.vsConstantCiUpper < 1
}

// Open/closed state of each section survives a re-render.
const openState = new Map([
  ['graph', true],
  ['results', true],
  ['picks', false],
  ['r62', false],
  ['limits', false]
])

function section(id, title, summary, nodes) {
  const d = el('details', 'r-sec r-sec-' + id)
  d.open = openState.get(id) === true
  d.addEventListener('toggle', () => openState.set(id, d.open))
  d.appendChild(el('summary', '', title))
  if (summary) d.appendChild(el('p', 'r-sum', summary))
  for (const n of nodes) d.appendChild(n)
  return d
}

// rows: arrays of strings, or { text, cls } objects
function table(headers, rows) {
  const wrap = el('div', 'r-scroll')
  const t = el('table', 'r-table')
  const head = el('tr')
  for (const h of headers) head.appendChild(el('th', '', h))
  t.appendChild(head)
  for (const r of rows) {
    const tr = el('tr')
    for (const c of r) {
      if (typeof c === 'string') tr.appendChild(el('td', '', c))
      else tr.appendChild(el('td', c.cls, c.text))
    }
    t.appendChild(tr)
  }
  wrap.appendChild(t)
  return wrap
}

// ctl: { onStage(n) called when the stage changes, onShift(fraction) called by the cut-shift slider }.
// Returns { setStage, setInspector, render }.
export function createResultsPanel(container, ctl) {
  const state = { split: 'gated', seed: RUN56.seeds[0], stage: 1 }
  const root = el('div', 'b3d-panel r-panel')
  root.dataset.stage = '1'
  container.appendChild(root)

  // Fixed top: the verdict and what the idea is. Not collapsible, stays at the top while the panel scrolls.
  const head = el('div', 'r-head')
  head.appendChild(el('h2', 'b3d-title', 'Idea 56 · classifier vs SAH'))
  const concl = el('div', 'r-concl')
  concl.appendChild(el('div', 'b3d-h3', 'Conclusion'))
  const crow = el('div', 'r-concl-row')
  const badgeCls = RUN56.verdict === 'PASS' ? 'pass' : RUN56.verdict === 'FAIL' ? 'fail' : 'gate'
  crow.appendChild(el('span', 'r-badge r-badge-' + badgeCls, RUN56.verdict))
  crow.appendChild(el('p', 'r-concl-text', HEADLINE))
  concl.appendChild(crow)
  head.appendChild(concl)
  const what = el('div', 'r-what')
  what.appendChild(el('div', 'b3d-h3', 'What it is'))
  what.appendChild(el('p', 'b3d-sub', WHAT))
  head.appendChild(what)
  root.appendChild(head)

  // Stage stepper and the try-it controls. Built once; render() only redraws the sections below.
  const stageBox = el('div', 'r-stagebox')
  stageBox.tabIndex = 0
  stageBox.setAttribute('aria-label', 'Pipeline stages. Left and right arrow keys step through them.')
  stageBox.appendChild(el('div', 'b3d-h3', 'Stages'))

  const stepRow = el('div', 'b3d-controls r-steps')
  const prevBtn = button('‹ Prev', false, () => manual(state.stage - 1), 'previous stage')
  const stepBtns = STAGES.map((s, k) => button(String(k + 1), false, () => manual(k + 1), 'stage ' + (k + 1) + ': ' + s.name))
  const nextBtn = button('Next ›', false, () => manual(state.stage + 1), 'next stage')
  stepRow.append(prevBtn, ...stepBtns, nextBtn)
  const playRow = el('div', 'b3d-controls')
  const playBtn = button('Play', false, () => togglePlay(), 'play stages every 2.5 seconds')
  playBtn.style.flex = '0 0 auto'
  playRow.appendChild(playBtn)

  const capTitle = el('p', 'r-stage-title')
  const capText = el('p', 'r-stage-cap')
  const capTag = el('p', 'r-tag')
  stageBox.append(stepRow, playRow, capTitle, capText, capTag)

  const tryHead = el('div', 'b3d-h3', 'Try it')
  tryHead.style.marginTop = '4px'
  stageBox.appendChild(tryHead)
  const shiftRow = el('div', 'r-shift')
  const shiftTop = el('div', 'r-shift-top')
  const shiftOut = el('span', 'r-muted', '0 %')
  shiftTop.append(el('span', '', 'Classifier cut shift (illustration only)'), shiftOut)
  const shiftIn = el('input', 'r-range')
  shiftIn.type = 'range'
  shiftIn.min = '-20'
  shiftIn.max = '20'
  shiftIn.step = '1'
  shiftIn.value = '0'
  shiftIn.setAttribute('aria-label', 'Classifier cut shift in percent of the box, illustration only')
  shiftIn.addEventListener('input', () => {
    const v = Number(shiftIn.value)
    shiftOut.textContent = (v > 0 ? '+' : '') + v + ' %'
    ctl.onShift(v / 100)
  })
  shiftRow.append(shiftTop, shiftIn)
  stageBox.appendChild(shiftRow)
  const insp = el('p', 'r-insp', 'Click a translucent box in the scene (from stage 2 on, with Show cells on) to read its triangle count.')
  stageBox.appendChild(insp)

  const body = el('div', 'r-body')
  root.append(stageBox, body)

  function current() {
    return state.split === 'gated' ? RUN56.gated : RUN56.reported
  }

  function pickRow() {
    const key = (state.split === 'gated' ? 'cap_holdout' : 'interleaved') + '/' + state.seed
    return PICKS56.find((p) => p.key === key)
  }

  function paintStage() {
    const s = STAGES[state.stage - 1]
    root.dataset.stage = String(state.stage)
    stepBtns.forEach((b, k) => {
      const on = k + 1 === state.stage
      b.classList.toggle('r-tab-on', on)
      b.setAttribute('aria-pressed', String(on))
    })
    capTitle.textContent = state.stage + ' · ' + s.name
    capText.textContent = s.caption
    capTag.textContent = s.tag
    prevBtn.disabled = state.stage === 1
    nextBtn.disabled = state.stage === STAGES.length
  }

  let timer = null
  function stopPlay() {
    if (timer) clearInterval(timer)
    timer = null
    playBtn.textContent = 'Play'
    playBtn.setAttribute('aria-pressed', 'false')
  }

  function setStage(n) {
    const next = Math.max(1, Math.min(STAGES.length, n))
    state.stage = next
    if (next === 4) {
      openState.set('graph', true)
      openState.set('results', true)
    }
    paintStage()
    ctl.onStage(next)
    if (next === 4) render()
  }

  function manual(n) {
    stopPlay()
    setStage(n)
  }

  function togglePlay() {
    if (timer) {
      stopPlay()
      return
    }
    if (state.stage === STAGES.length) setStage(1)
    playBtn.textContent = 'Pause'
    playBtn.setAttribute('aria-pressed', 'true')
    timer = setInterval(() => {
      if (state.stage >= STAGES.length) {
        stopPlay()
        return
      }
      setStage(state.stage + 1)
    }, 2500)
  }

  // Arrow keys step the stages while focus is inside the stepper (click it or tab to it first).
  stageBox.addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    if (e.key === 'ArrowRight') {
      e.preventDefault()
      manual(state.stage + 1)
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault()
      manual(state.stage - 1)
    }
  })

  function render() {
    const sd = current()
    const kids = []

    const groups = [
      {
        label: 'gated cap_holdout',
        rows: RUN56.gated.perSeed.map((s) => ({ label: 'seed ' + s.seed, value: s.vsSah, lo: s.vsSahCi[0], hi: s.vsSahCi[1] }))
      },
      {
        label: 'reported interleaved',
        rows: RUN56.reported.perSeed.map((s) => ({ label: 'seed ' + s.seed, value: s.vsSah, lo: s.vsSahCi[0], hi: s.vsSahCi[1] }))
      }
    ]
    kids.push(
      section(
        'graph',
        'Graph · ratio vs SAH (measured)',
        'Per seed, 95 % CI. Gated is the verdict test. Hover a point or bar for its value.',
        [ratioChart(groups, 'classifier over SAH per seed with 95 percent CI bars and the 1.0 gate line')]
      )
    )

    const tabs = el('div', 'b3d-controls')
    tabs.appendChild(button('Gated · unseen', state.split === 'gated', () => { state.split = 'gated'; render() }))
    tabs.appendChild(button('Reported · interleaved', state.split === 'reported', () => { state.split = 'reported'; render() }))
    const rows = sd.perSeed.map((s) => {
      let gate = { text: 'not gated', cls: 'r-muted' }
      if (state.split === 'gated') gate = passes(s) ? { text: 'pass', cls: 'r-pass' } : { text: 'fail', cls: 'r-fail' }
      return [String(s.seed), s.vsSah.toFixed(5), s.vsSahCi[0].toFixed(5) + ' – ' + s.vsSahCi[1].toFixed(5), s.vsConstantCiUpper.toFixed(5), gate]
    })
    kids.push(
      section(
        'results',
        'Results · per seed (measured)',
        sd.label + ' · ' + sd.views + ' views over ' + sd.directions + ' directions',
        [
          tabs,
          table(['Seed', 'Cls / SAH', '95 % CI', 'Cls / const CI up', 'Gate'], rows),
          el(
            'p',
            'r-note',
            'Best constant cell ' +
              RUN56.gated.constantCell +
              ' / SAH ' +
              RUN56.gated.constantVsSah.toFixed(5) +
              ' (CI upper ' +
              RUN56.gated.constantVsSahCiUpper.toFixed(5) +
              '). Oracle / SAH ' +
              RUN56.gated.oracleVsSah.toFixed(5) +
              '.'
          )
        ]
      )
    )

    const seedRow = el('div', 'r-seeds')
    for (const sid of RUN56.seeds) {
      seedRow.appendChild(button(String(sid), state.seed === sid, () => { state.seed = sid; render() }, 'seed ' + sid))
    }
    const pr = pickRow()
    const bars = barChart(
      pr.top.map(([cell, count]) => ({
        label: 'cell ' + cell + (cell === RUN56.gated.constantCell ? ' (const)' : ''),
        count: count,
        isConst: cell === RUN56.gated.constantCell
      })),
      pr.views,
      'recorded pick histogram: cell chosen per held-out view'
    )
    kids.push(
      section('picks', 'Recorded picks · cell per view (measured)', 'Top six cells, counted from 04_picks/picks.json.', [
        seedRow,
        bars,
        el('p', 'r-note', pr.distinct + ' distinct cells used. Cell ids only.')
      ])
    )

    const t62 = table(
      ['Seed', 'Cls / SAH', 'CI upper', 'Label grid'],
      RUN62.perSeed.map((s) => [String(s.seed), s.vsSah.toFixed(5), s.vsSahCiUpper.toFixed(5), s.labelGrid.toFixed(5)])
    )
    kids.push(
      section('r62', 'Idea 62 · re-jittered rays (' + RUN62.verdict + ' ' + RUN62.passed + '/' + RUN62.total + ')', 'Same trees on new ray grids.', [
        t62,
        el(
          'p',
          'r-note',
          'Jitter seeds 1-4 pooled over ' +
            RUN62.gateViews +
            ' views of idea 56\'s cap_holdout. Constant / SAH ' +
            RUN62.constantVsSah.toFixed(5) +
            ' (CI ' +
            RUN62.constantVsSahCi[0].toFixed(5) +
            ' – ' +
            RUN62.constantVsSahCi[1].toFixed(5) +
            ').'
        ),
        el(
          'p',
          'r-note',
          'Confirmed by idea 62. It re-scores idea 56\'s trees on new jittered rays (four jitter seeds, 972 views pooled), and all three seeds still pass. The classifier stays 0.2-0.5 % cheaper than SAH.'
        )
      ])
    )

    const ul = el('ul', 'r-limit-list')
    for (const t of LIMITS) ul.appendChild(el('li', '', t))
    kids.push(section('limits', 'Limits of this page', null, [ul]))

    body.replaceChildren(...kids)
  }

  paintStage()
  render()
  return {
    setStage,
    setInspector(text) {
      insp.textContent = text
    },
    render
  }
}
