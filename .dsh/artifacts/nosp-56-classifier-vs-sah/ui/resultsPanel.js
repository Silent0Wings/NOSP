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
  'A ray-tracing tree cuts the scene into boxes so that rays can skip most of it. The usual rule for choosing the cuts is SAH (the surface-area heuristic). ' +
  'This idea replaces it with a small classifier that picks a cell for each view direction. ' +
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
const HEADLINE_NUM = cheaperLo + '-' + cheaperHi + ' %'
const HEADLINE_TEXT =
  'cheaper than SAH on unseen directions, recorded: ' + RUN56.passed + '/' + RUN56.total + ' seeds pass (ratio ' +
  Math.min(...gatedVs).toFixed(5) + ' to ' + Math.max(...gatedVs).toFixed(5) + ').'

function el(tag, cls, text) {
  const n = document.createElement(tag)
  if (cls) n.className = cls
  if (text !== undefined) n.textContent = text
  return n
}

function button(text, pressed, onClick, label) {
  const b = el('button', 'btn-small', text)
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
  const wrap = el('div', 'tbl-wrap')
  const t = el('table', 'tbl')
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
  const root = el('div', 'panel-body r-panel')
  root.dataset.stage = '1'
  container.appendChild(root)

  // The guide: the four pipeline stages. Dots, caption, Back / Next, Play. Arrow keys step while focus is inside it.
  const stageBox = el('section', 'tour r-stagebox')
  stageBox.tabIndex = 0
  stageBox.setAttribute('aria-live', 'polite')
  stageBox.setAttribute('aria-label', 'Guide: pipeline stages. Left and right arrow keys step through them.')

  const dotRow = el('div', 'tour-steps')
  const stepBtns = STAGES.map((s, k) => {
    const b = el('button', 'tour-dot', String(k + 1))
    b.type = 'button'
    b.setAttribute('aria-pressed', 'false')
    b.setAttribute('aria-label', 'Stage ' + (k + 1) + ': ' + s.name)
    b.addEventListener('click', () => manual(k + 1))
    dotRow.appendChild(b)
    return b
  })
  const capTitle = el('h2', '')
  const capText = el('p', '')
  const capTag = el('p', 'tour-try')

  const prevBtn = el('button', 'btn-big', '‹ Back')
  prevBtn.type = 'button'
  prevBtn.setAttribute('aria-label', 'previous stage')
  prevBtn.addEventListener('click', () => manual(state.stage - 1))
  const nextBtn = el('button', 'btn-big btn-primary', 'Next ›')
  nextBtn.type = 'button'
  nextBtn.setAttribute('aria-label', 'next stage')
  nextBtn.addEventListener('click', () => manual(state.stage + 1))
  const navRow = el('div', 'tour-nav')
  navRow.append(prevBtn, nextBtn)

  const playBtn = el('button', 'btn-big tour-play', 'Play')
  playBtn.type = 'button'
  playBtn.setAttribute('aria-pressed', 'false')
  playBtn.setAttribute('aria-label', 'play the stages, one every 2.5 seconds')
  playBtn.addEventListener('click', () => togglePlay())

  stageBox.append(dotRow, capTitle, capText, capTag, navRow, playBtn)
  root.appendChild(stageBox)

  // The headline: the recorded result, with its verdict.
  const headline = el('div', 'headline')
  headline.appendChild(el('div', 'headline-num', HEADLINE_NUM))
  headline.appendChild(el('div', 'headline-text', HEADLINE_TEXT))
  root.appendChild(headline)
  const chips = el('div', 'chips')
  const badgeCls = RUN56.verdict === 'PASS' ? '' : ' chip-bad'
  const verdictChip = el('span', 'chip' + badgeCls)
  verdictChip.appendChild(el('b', '', RUN56.verdict))
  verdictChip.appendChild(document.createTextNode(' verdict, ' + RUN56.passed + '/' + RUN56.total + ' seeds'))
  chips.appendChild(verdictChip)
  root.appendChild(chips)
  root.appendChild(
    el('p', 'caveat', 'Cost here is a counted proxy, not wall time (idea 58 found no wall-clock gain). The boxes and planes in the scene are an illustration; the numbers are the recorded measurements.')
  )

  // Try it: shift the classifier cut, click a box.
  const tryBox = el('section', 'try')
  tryBox.appendChild(el('h2', 'side-h', 'Try it'))
  const shiftRow = el('div', 'r-shift')
  const shiftTop = el('div', 'r-shift-top')
  const shiftOut = el('span', 'r-muted', '0 %')
  const shiftLabel = el('label', '', 'Classifier cut shift (illustration only)')
  shiftLabel.htmlFor = 'shiftRange'
  shiftTop.append(shiftLabel, shiftOut)
  const shiftIn = el('input', 'r-range')
  shiftIn.id = 'shiftRange'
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
  tryBox.appendChild(shiftRow)
  const insp = el('p', 'r-insp', 'Click a translucent box in the scene (from stage 2 on, with Show cells on) to read its triangle count.')
  insp.setAttribute('aria-live', 'polite')
  tryBox.appendChild(insp)
  root.appendChild(tryBox)

  // Everything else is folded away in one Details block.
  const details = el('details', 'details')
  details.appendChild(el('summary', '', 'Details: what it is, graph, numbers, limits'))
  const what = el('div', 'r-what')
  what.appendChild(el('h4', '', 'What it is'))
  what.appendChild(el('p', 'details-lead', WHAT))
  details.appendChild(what)
  const body = el('div', 'r-body')
  details.appendChild(body)
  root.appendChild(details)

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
      b.classList.toggle('on', on)
      b.setAttribute('aria-pressed', String(on))
    })
    capTitle.textContent = 'Stage ' + state.stage + ' of ' + STAGES.length + ' · ' + s.name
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
      details.open = true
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

    const tabs = el('div', 'r-tabs')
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
