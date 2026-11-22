import { RUN, ENTRANTS, GRID_VARIANTS, SUPERSEDED_RUN, CAVEATS } from '../config/dataset.js'
import { ENTRANTS as REC_NAMES, WINNERS } from '../config/winners.js'
import { WINNER_COLORS } from '../config/constants.js'

const STAGE_NAMES = ['Input', 'Structure', 'Decision', 'Result']
const START_STAGE = 3
const PLAY_MS = 2500

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function fmt(v, digits) {
  return v === null || v === undefined ? 'n/a' : v.toFixed(digits)
}

function statCard(label, value, note) {
  const card = el('div', 'b3d-stat-card')
  card.appendChild(el('span', 'b3d-stat-label', label))
  card.appendChild(el('span', 'b3d-stat-value', value))
  if (note) card.appendChild(el('span', 'b3d-stat-note', note))
  return card
}

// A collapsible section: a title, a one-line summary, and the body.
function section(title, summary, open) {
  const d = el('details', 'b3d-section')
  if (open) d.open = true
  const s = el('summary', 'b3d-summary')
  s.appendChild(el('span', 'b3d-summary-title', title))
  s.appendChild(el('span', 'b3d-summary-line', summary))
  d.appendChild(s)
  const body = el('div', 'b3d-section-body')
  d.appendChild(body)
  return { node: d, body }
}

// One line per stage. Every number comes from config/dataset.js.
function stageText(n) {
  if (n === 1) return 'The bunny mesh alone, ' + RUN.triangles.toLocaleString('en-US') + ' triangles.'
  if (n === 2) return 'The winner’s structure for the nearest view, drawn as cells (illustration).'
  if (n === 3) return 'The nearest recorded view takes its measured winner (green marker).'
  return RUN.globalBest + ' is the best single pick. Picking per view would cut mean cost ' + fmt(RUN.oracleGainPct, 1) + ' % (in sample).'
}

// Left panel. Every value is read from config/dataset.js or config/winners.js (both cite the run).
export function createViewPanel(container, { onTheme, onReset, onCells, onDetail, onStage }) {
  const root = el('div', 'b3d-panel')

  // Fixed header: the conclusion, then what the idea is. Not collapsible.
  const head = el('div', 'b3d-panel-head')
  const sideHead = el('div', 'side-head')
  sideHead.appendChild(el('span', 'tag', 'Idea 14 · per-view structure'))
  const themeBtn = el('button', 'btn-small')
  themeBtn.type = 'button'
  themeBtn.addEventListener('click', () => onTheme())
  sideHead.appendChild(themeBtn)
  head.appendChild(sideHead)
  head.appendChild(
    el(
      'h1',
      '',
      'The cheapest way to organise a mesh for ray tracing changes with the camera view, and picking one per view cuts the mean cost by ' +
        fmt(RUN.oracleGainPct, 1) + ' % (in sample).'
    )
  )

  const conclusion = el('div', 'b3d-conclusion')
  conclusion.appendChild(el('span', 'tag', 'Conclusion'))
  const badgeClass =
    RUN.verdict === 'PASS' ? 'b3d-badge' : RUN.verdict === 'FAIL' ? 'b3d-badge b3d-badge-err' : 'b3d-badge b3d-badge-gate'
  conclusion.appendChild(el('span', badgeClass, RUN.verdict + ' · ' + RUN.passed + ' of ' + RUN.total + ' gate rows'))
  conclusion.appendChild(
    el(
      'p',
      'b3d-conclusion-line',
      'Picking the best structure for each view, instead of one structure for all, cuts the mean cost by ' + fmt(RUN.oracleGainPct, 1) + ' % (in sample: measured on the same views it was chosen from).'
    )
  )
  head.appendChild(conclusion)

  const what = el('p', 'b3d-what')
  what.appendChild(el('strong', '', 'What it is. '))
  what.appendChild(
    document.createTextNode(
      'The question: does the best way to organise the mesh for tracing rays change with where the camera looks from? ' +
        'Each of the ' + RUN.poses.toLocaleString('en-US') +
        ' recorded views of the bunny has its own cheapest structure. There is no network here. Orbit the bunny to see the winner change.'
    )
  )
  head.appendChild(what)

  const toolbar = el('div', 'b3d-toolbar')
  const resetBtn = el('button', 'btn-big', 'Reset view')
  resetBtn.type = 'button'
  resetBtn.addEventListener('click', () => onReset())
  toolbar.appendChild(resetBtn)
  head.appendChild(toolbar)
  root.appendChild(head)

  // Stage stepper: walks the pipeline on the 3-D scene, one stage at a time.
  const stepper = el('section', 'b3d-stepper')
  stepper.setAttribute('aria-live', 'polite')
  stepper.setAttribute('aria-label', 'Guide: pipeline stages')
  const stageRow = el('div', 'b3d-stage-row')
  stageRow.setAttribute('role', 'group')
  stageRow.setAttribute('aria-label', 'Pipeline stage')
  const stageBtns = STAGE_NAMES.map((name, i) => {
    const b = el('button', 'btn-big b3d-stage-btn', String(i + 1))
    b.type = 'button'
    b.title = name
    b.setAttribute('aria-label', 'Stage ' + (i + 1) + ', ' + name)
    b.addEventListener('click', () => {
      stop()
      go(i + 1)
    })
    stageRow.appendChild(b)
    return b
  })
  const nav = el('div', 'b3d-stage-nav')
  const prevBtn = el('button', 'btn-big', 'Prev')
  prevBtn.type = 'button'
  const playBtn = el('button', 'btn-big', 'Play')
  playBtn.type = 'button'
  const nextBtn = el('button', 'btn-big', 'Next')
  nextBtn.type = 'button'
  prevBtn.addEventListener('click', () => {
    stop()
    go(stage - 1)
  })
  nextBtn.addEventListener('click', () => {
    stop()
    go(stage + 1)
  })
  playBtn.addEventListener('click', () => play())
  nav.appendChild(prevBtn)
  nav.appendChild(playBtn)
  nav.appendChild(nextBtn)
  const stageTitle = el('span', 'b3d-stage-title')
  const stageCaption = el('p', 'b3d-stage-caption')
  stepper.appendChild(stageRow)
  stepper.appendChild(nav)
  stepper.appendChild(stageTitle)
  stepper.appendChild(stageCaption)
  root.appendChild(stepper)

  const stats = el('div', 'b3d-stats')
  stats.appendChild(statCard('View-dependence index', fmt(RUN.viewDependenceIndex, 4), 'share of views whose winner is not the global best'))
  stats.appendChild(statCard('Oracle gain', fmt(RUN.oracleGainPct, 3) + ' %', 'mean cost cut if each view picks its own winner'))
  stats.appendChild(statCard('Applicable entrants Ok', RUN.applicableOk + ' / ' + RUN.gateApplicable, 'entrants are the competing structures; the gate needs at least ' + RUN.gateMinOk))
  root.appendChild(stats)

  // Winner colours: counted from the recorded per-view winners (config/winners.js).
  const counts = new Map()
  for (const w of WINNERS) counts.set(w, (counts.get(w) || 0) + 1)
  const colours = section('Winner colours (measured)', 'one dot = one recorded view', false)
  colours.body.appendChild(el('p', 'b3d-note', 'Each dot in the scene is one recorded view; its colour is the cheapest structure for that view. Counted from ' + WINNERS.length.toLocaleString('en-US') + ' recorded winners.'))
  const legend = el('ul', 'b3d-swatches')
  for (const [id, n] of [...counts.entries()].sort((a, b) => b[1] - a[1])) {
    const li = el('li', 'b3d-swatch-row')
    const dot = el('span', 'b3d-swatch')
    dot.style.background = WINNER_COLORS[id]
    li.appendChild(dot)
    li.appendChild(el('span', 'b3d-swatch-name', REC_NAMES[id]))
    li.appendChild(el('span', 'b3d-swatch-n', n.toLocaleString('en-US') + ' (' + ((n / WINNERS.length) * 100).toFixed(2) + ' %)'))
    legend.appendChild(li)
  }
  colours.body.appendChild(legend)
  root.appendChild(colours.node)

  // Show cells: an illustration. The detail slider and the pick inspector act on the drawn cells only.
  const cells = section('Show cells', 'illustration, computed in the page', true)
  const label = el('label', 'b3d-switch')
  const box = el('input')
  box.type = 'checkbox'
  box.setAttribute('role', 'switch')
  box.addEventListener('change', () => onCells(box.checked))
  label.appendChild(box)
  label.appendChild(el('span', 'b3d-switch-text', 'Show cells for this view'))
  cells.body.appendChild(label)

  const slider = el('div', 'b3d-slider')
  slider.appendChild(el('span', '', 'Detail'))
  const range = el('input')
  range.type = 'range'
  range.min = '1'
  range.max = '4'
  range.step = '1'
  range.value = '3'
  range.setAttribute('aria-label', 'Cell detail, illustration only')
  const detailOut = el('span', 'b3d-slider-value', '3')
  range.addEventListener('input', () => {
    detailOut.textContent = range.value
    onDetail(Number(range.value))
  })
  slider.appendChild(range)
  slider.appendChild(detailOut)
  cells.body.appendChild(slider)
  cells.body.appendChild(el('p', 'b3d-note', 'Detail changes the drawn cells only. Measured numbers stay the same.'))

  const cellsInfo = el('p', 'b3d-note', 'Off.')
  cells.body.appendChild(cellsInfo)
  const inspector = el('p', 'b3d-inspector', 'Click a cell in the scene to see its size.')
  cells.body.appendChild(inspector)

  const ramp = el('div', 'b3d-ramp')
  ramp.appendChild(el('span', 'b3d-ramp-lo', 'few triangles'))
  ramp.appendChild(el('span', 'b3d-ramp-bar'))
  ramp.appendChild(el('span', 'b3d-ramp-hi', 'many triangles'))
  cells.body.appendChild(ramp)
  root.appendChild(cells.node)

  // Winner share: the result against the baseline.
  const share = section('Winner share across all views', 'measured, ' + RUN.poses.toLocaleString('en-US') + ' views', false)
  share.body.appendChild(el('p', 'b3d-note', 'Bar = share of views won. Value = paired ratio vs flatbvh-sah (1.000 = baseline).'))
  const list = el('ul', 'b3d-rows')
  const sorted = ENTRANTS.slice().sort((a, b) => {
    if (a.status !== 'Ok' && b.status === 'Ok') return 1
    if (b.status !== 'Ok' && a.status === 'Ok') return -1
    return (b.share - a.share) || (a.paired || 0) - (b.paired || 0)
  })
  for (const e of sorted) {
    const isBest = e.name === RUN.globalBest
    const li = el('li', 'b3d-row' + (isBest ? ' b3d-row-hl' : ''))
    li.appendChild(el('span', 'b3d-row-name', e.name + (isBest ? ' (global best)' : '')))
    const track = el('span', 'b3d-track')
    if (e.status === 'Ok') {
      const fill = el('span', 'b3d-fill')
      fill.style.width = Math.max(e.share > 0 ? 2 : 0, Math.min(100, e.share)) + '%'
      track.appendChild(fill)
      li.appendChild(track)
      li.appendChild(el('span', 'b3d-row-value', fmt(e.paired, 3)))
    } else {
      li.classList.add('b3d-row-off')
      li.appendChild(el('span', 'b3d-row-off-text', e.status === 'Uncounted' ? 'not exported (uncounted)' : 'not applicable (2-D)'))
      li.appendChild(el('span', 'b3d-row-value', 'n/a'))
    }
    li.title = e.note
    list.appendChild(li)
  }
  share.body.appendChild(list)
  share.body.appendChild(
    el(
      'p',
      'b3d-note',
      'Global best: ' + RUN.globalBest + '. The per-view winner differs from it on ' + (RUN.viewDependenceIndex * 100).toFixed(2) + ' % of views.'
    )
  )
  root.appendChild(share.node)

  const grid = section('Uniform-grid cell sweep', 'diagnostic, not an entrant', false)
  const table = el('table', 'b3d-table')
  const head2 = el('tr')
  head2.appendChild(el('th', '', 'variant'))
  head2.appendChild(el('th', '', 'cell size'))
  head2.appendChild(el('th', '', 'mean composite'))
  table.appendChild(head2)
  for (const g of GRID_VARIANTS) {
    const tr = el('tr', g.label.includes('best') ? 'b3d-row-best' : '')
    tr.appendChild(el('td', '', g.label))
    tr.appendChild(el('td', '', g.cell.toPrecision(6)))
    tr.appendChild(el('td', '', g.mean.toFixed(1)))
    table.appendChild(tr)
  }
  const tableWrap = el('div', 'tbl-wrap')
  tableWrap.appendChild(table)
  grid.body.appendChild(tableWrap)
  root.appendChild(grid.node)

  // Everything long and cautionary sits in one collapsed block at the bottom.
  const limits = section('Limits of this page', CAVEATS.length + ' caveats, one superseded run', false)
  limits.node.classList.add('b3d-limits')
  const ul = el('ul', 'b3d-caveats')
  for (const c of CAVEATS) ul.appendChild(el('li', '', c))
  limits.body.appendChild(ul)
  limits.body.appendChild(
    el(
      'p',
      'b3d-note',
      SUPERSEDED_RUN.date +
        ' run, before the exporter fix: global best ' + SUPERSEDED_RUN.globalBest +
        ', view-dependence index ' + SUPERSEDED_RUN.viewDependenceIndex.toFixed(4) +
        ', oracle gain ' + SUPERSEDED_RUN.oracleGainPct.toFixed(3) + ' %. Not used in any calculation here.'
    )
  )
  root.appendChild(limits.node)

  container.appendChild(root)

  // Stage state. go() also calls onStage, which changes the 3-D scene.
  let stage = START_STAGE
  let timer = null

  function show(n) {
    stage = Math.min(4, Math.max(1, n))
    stageBtns.forEach((b, i) => b.setAttribute('aria-pressed', i + 1 === stage ? 'true' : 'false'))
    stageTitle.textContent = 'Stage ' + stage + ' of 4 · ' + STAGE_NAMES[stage - 1]
    stageCaption.textContent = stageText(stage)
    if (stage === 4) share.node.open = true
  }

  function go(n) {
    show(n)
    onStage(stage)
  }

  function stop() {
    if (timer !== null) clearInterval(timer)
    timer = null
    playBtn.textContent = 'Play'
    playBtn.setAttribute('aria-pressed', 'false')
  }

  function play() {
    if (timer !== null) {
      stop()
      return
    }
    if (stage >= 4) go(1)
    playBtn.textContent = 'Pause'
    playBtn.setAttribute('aria-pressed', 'true')
    timer = setInterval(() => {
      go(stage + 1)
      if (stage >= 4) stop()
    }, PLAY_MS)
  }

  // Arrow keys step the stages, unless focus is on a form control (the slider uses arrows itself).
  const onKey = (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    const t = e.target
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      stop()
      go(stage + (e.key === 'ArrowRight' ? 1 : -1))
    }
  }
  document.addEventListener('keydown', onKey)

  show(START_STAGE)

  return {
    setTheme(theme) {
      themeBtn.textContent = theme === 'dark' ? '☀ Light' : '☾ Dark'
      themeBtn.setAttribute('aria-label', 'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme')
    },
    setCellsInfo(text) {
      cellsInfo.textContent = text
    },
    setCellsOn(on) {
      box.checked = on
    },
    setInspector(text) {
      inspector.textContent = text
    },
    dispose() {
      stop()
      document.removeEventListener('keydown', onKey)
      root.remove()
    }
  }
}
