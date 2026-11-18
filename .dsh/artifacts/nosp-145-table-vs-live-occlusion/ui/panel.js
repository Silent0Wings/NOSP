import { RUN, TIERS, MESHES, COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { ARMS, CONFIG } from '../config/constants.js'
import { MESH_NAME } from '../world/views.js'
import { el, faster, micros, int, pct } from './format.js'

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

function button(text, tip, onClick) {
  const b = el('button', 'b3d-btn', text)
  b.type = 'button'
  if (tip) b.title = tip
  b.addEventListener('click', onClick)
  return b
}

function toggle(text, tip, on, onChange) {
  const b = button(text, tip, () => {
    const next = b.getAttribute('aria-pressed') !== 'true'
    b.setAttribute('aria-pressed', String(next))
    onChange(next)
  })
  b.setAttribute('aria-pressed', String(on))
  return b
}

// Lowest and highest of a list as 'a to b' with one decimal, or one number when they round the same.
function range(values, digits) {
  const lo = Math.min(...values).toFixed(digits)
  const hi = Math.max(...values).toFixed(digits)
  return lo === hi ? lo : lo + ' to ' + hi
}

const SERIES = [
  { key: 'ratio', cls: 'b3d-bar-a', name: 'table (gate)' },
  { key: 'fullVsLive', cls: 'b3d-bar-b', name: 'whole mesh' },
  { key: 'netVsLive', cls: 'b3d-bar-c', name: 'network every frame' }
]

// MEASURED. Per tier: frame cost as a share of the faster live culler (= 100 %), log scale. The table bar carries its
// recorded 95 % CI. Values come from config/dataset.js. The line at 100 % is the gate.
function buildChart() {
  const W = 340
  const H = 230
  const L = 40
  const R = 8
  const T = 16
  const B = 28
  const plotW = W - L - R
  const plotH = H - T - B
  const LOW = 0.005
  const yOf = (v) => T + (1 - (Math.log10(v) - Math.log10(LOW)) / (0 - Math.log10(LOW))) * plotH

  const svg = svgEl(
    'svg',
    { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'Frame cost per tier as a share of the live culler, log scale' },
    'b3d-chart'
  )
  svg.appendChild(svgEl('line', { x1: L, y1: T, x2: L, y2: T + plotH }, 'b3d-axis'))
  svg.appendChild(svgEl('line', { x1: L, y1: T + plotH, x2: W - R, y2: T + plotH }, 'b3d-axis'))
  for (const v of [0.01, 0.1, 1]) {
    const y = yOf(v)
    svg.appendChild(svgEl('line', { x1: L - 3, y1: y, x2: L, y2: y }, 'b3d-axis'))
    svg.appendChild(svgText(L - 5, y + 3, v * 100 + ' %', 'b3d-tick', 'end'))
  }
  svg.appendChild(svgEl('line', { x1: L, y1: yOf(1), x2: W - R, y2: yOf(1) }, 'b3d-gate-line'))
  svg.appendChild(svgText(W - R, yOf(1) - 4, 'live culler = 100 % (gate)', 'b3d-gate-text', 'end'))

  const groupW = plotW / TIERS.length
  const barW = 20
  const gap = 4
  const totalW = SERIES.length * barW + (SERIES.length - 1) * gap
  TIERS.forEach((t, gi) => {
    const gx = L + gi * groupW + groupW / 2
    SERIES.forEach((s, si) => {
      const v = t[s.key]
      const x = gx - totalW / 2 + si * (barW + gap)
      const y = yOf(v)
      const rect = svgEl('rect', { x, y, width: barW, height: T + plotH - y, rx: 2 }, s.cls)
      const tip = svgEl('title', {})
      tip.textContent = t.tier + ' · ' + s.name + ' = ' + (v * 100).toFixed(2) + ' % of the live culler (' + faster(v) + ')'
      rect.appendChild(tip)
      svg.appendChild(rect)
      svg.appendChild(svgText(x + barW / 2, y - 4, (v * 100).toFixed(1), 'b3d-val', 'middle'))
      if (s.key === 'ratio') {
        const cx = x + barW / 2
        svg.appendChild(svgEl('line', { x1: cx, y1: yOf(t.ciLower), x2: cx, y2: yOf(t.ciUpper) }, 'b3d-ci'))
      }
    })
    svg.appendChild(svgText(gx, T + plotH + 16, t.tier, 'b3d-tick', 'middle'))
  })
  return svg
}

export function createPanel(container, handlers) {
  const root = el('div', 'b3d-panel')
  const viewCount = handlers.viewCount

  // Fixed header (never collapsed): title, conclusion, what it is.
  root.appendChild(el('h2', 'b3d-title', 'Idea 145 · table vs live occlusion culling'))

  const liveRange = range(TIERS.map((t) => (1 - t.ratio) * 100), 0)
  const fullRange = range(TIERS.map((t) => (1 - t.tableVsFull) * 100), 1)
  const conclusion = el('div', 'b3d-conclusion')
  conclusion.appendChild(el('span', 'b3d-verdict-pill', RUN.verdict + ' · graduated winner'))
  conclusion.appendChild(
    el(
      'p',
      'b3d-conclusion-line',
      RUN.passed +
        ' of ' +
        RUN.total +
        ' tiers: the table is ' +
        liveRange +
        ' % faster than live GPU occlusion culling and ' +
        fullRange +
        ' % faster than drawing the whole mesh.'
    )
  )
  root.appendChild(conclusion)

  const lookups = MESHES.flatMap((m) => m.lookupNs)
  const what = el('div', 'b3d-what')
  what.appendChild(el('h3', 'b3d-h3', 'What it is'))
  what.appendChild(
    el(
      'p',
      'b3d-what-text',
      'Which groups of triangles are hidden from each camera direction is worked out ahead of time and stored in a table. ' +
        'Each frame reads one row (' +
        range(lookups, 0) +
        ' ns) and draws only the kept groups in one call. Live culling instead asks the GPU every frame whether the box of each group can be seen.'
    )
  )
  root.appendChild(what)

  // Theme and view controls.
  const controls = el('div', 'b3d-controls')
  const themeBtn = button('', 'Switch between the dark and the light theme (remembered).', () => handlers.onTheme())
  controls.appendChild(themeBtn)
  controls.appendChild(button('Reset view', 'Put the camera back to its starting position.', () => handlers.onReset()))
  root.appendChild(controls)

  // Arm switch.
  const armBox = el('div', 'b3d-stages')
  armBox.appendChild(el('h3', 'b3d-h3', 'What is drawn'))
  const armRow = el('div', 'b3d-step-row b3d-wrap')
  const armBtns = new Map()
  for (const a of ARMS) {
    const b = button(a.label, a.text, () => {
      setArm(a.key)
      handlers.onArm(a.key)
    })
    b.classList.add('b3d-step')
    armRow.appendChild(b)
    armBtns.set(a.key, b)
  }
  armBox.appendChild(armRow)
  const armText = el('p', 'b3d-stage-text')
  armBox.appendChild(armText)
  const legend = el('ul', 'b3d-legend-row')
  armBox.appendChild(legend)
  root.appendChild(armBox)

  // Recorded view picker.
  const viewBox = el('div', 'b3d-stages')
  viewBox.appendChild(el('h3', 'b3d-h3', 'Recorded camera view'))
  const slider = el('input', 'b3d-slider')
  slider.type = 'range'
  slider.min = '1'
  slider.max = String(viewCount)
  slider.step = '1'
  slider.value = '1'
  slider.title = 'Pick one of the ' + viewCount + ' recorded views of the mesh in the scene.'
  slider.setAttribute('aria-label', 'Recorded view')
  slider.addEventListener('input', () => {
    setPlaying(false)
    go(Number(slider.value) - 1)
  })
  viewBox.appendChild(slider)
  const viewText = el('p', 'b3d-stage-title')
  viewBox.appendChild(viewText)
  const navRow = el('div', 'b3d-step-row')
  let view = 0
  let timer = null
  const playBtn = button('Play recorded views', 'Step through the recorded views; the drawn groups and the readout follow.', () =>
    setPlaying(!timer)
  )
  navRow.appendChild(
    button('Prev', 'Previous recorded view (or the Left arrow key).', () => {
      setPlaying(false)
      go(view - 1)
    })
  )
  navRow.appendChild(playBtn)
  navRow.appendChild(
    button('Next', 'Next recorded view (or the Right arrow key).', () => {
      setPlaying(false)
      go(view + 1)
    })
  )
  viewBox.appendChild(navRow)
  const camRow = el('div', 'b3d-step-row')
  camRow.appendChild(
    button('Look from this camera', 'Move to the recorded camera position (zoomed in). From there the mesh must look complete.', () =>
      handlers.onSnap()
    )
  )
  camRow.appendChild(
    toggle('Follow', 'Keep the camera on the recorded position when the view changes.', false, (on) => handlers.onFollow(on))
  )
  viewBox.appendChild(camRow)
  const showRow = el('div', 'b3d-step-row')
  showRow.appendChild(
    toggle('Skipped parts', 'Show the groups that are not drawn as a faint ghost.', true, (on) => handlers.onGhost(on))
  )
  showRow.appendChild(
    toggle('Query boxes', 'Show the boxes the live cullers ask the GPU about (live arms only).', false, (on) => handlers.onBoxes(on))
  )
  showRow.appendChild(
    toggle('Camera dots', 'Show the ' + RUN.directions + ' recorded camera directions around the mesh.', true, (on) => handlers.onDots(on))
  )
  viewBox.appendChild(showRow)
  viewBox.appendChild(
    el(
      'p',
      'b3d-note',
      'The masks belong to the recorded view, not to your camera. Orbit away to see what was left out; look from the recorded camera to see that nothing visible is missing.'
    )
  )
  root.appendChild(viewBox)

  // Results per tier (measured).
  const tiers = section('Results per tier', TIERS.length + ' tiers · ' + RUN.passed + ' of ' + RUN.total + ' pass', true)
  const tierList = el('ul', 'b3d-rows')
  const tierNodes = new Map()
  for (const t of TIERS) {
    const li = el('li', 'b3d-row')
    li.tabIndex = 0
    li.title = 'Show the measured numbers of ' + t.tier
    const name = el('span', 'b3d-row-name', t.tier + ' (' + t.meshes + ' meshes)')
    const track = el('span', 'b3d-track')
    const fill = el('span', 'b3d-fill')
    fill.style.width = Math.max(4, Math.min(100, (1 - t.ratio) * 100)) + '%'
    track.appendChild(fill)
    const value = el('span', 'b3d-row-value', ((1 - t.ratio) * 100).toFixed(1) + ' %')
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
  tiers.body.appendChild(el('p', 'b3d-note', 'Bar and number: how much faster the table is than the faster live culler.'))
  const detailHead = el('h3', 'b3d-h3', '')
  const detailBody = el('dl', 'b3d-kv')
  tiers.body.appendChild(detailHead)
  tiers.body.appendChild(detailBody)
  root.appendChild(tiers.node)

  // Run facts and gate.
  const facts = section('Run and gate', RUN.meshes + ' meshes · ' + RUN.viewsPerMesh + ' views each · ' + RUN.seeds.length + ' seeds', false)
  const factDl = el('dl', 'b3d-kv')
  const kv = (dl, label, value) => {
    dl.appendChild(el('dt', '', label))
    dl.appendChild(el('dd', '', value))
  }
  kv(factDl, 'Verdict', RUN.verdict + ', ' + RUN.passed + ' of ' + RUN.total + ' tiers (' + RUN.mode + ' run)')
  kv(factDl, 'Meshes', RUN.meshes + ' (3 per tier)')
  kv(factDl, 'Views per mesh', RUN.viewsPerMesh + ' (' + RUN.directions + ' directions × 3 distances)')
  kv(factDl, 'Seeds', RUN.seeds.join(', ') + ' (worst one counts)')
  kv(factDl, 'Hardware record', RUN.hardwareRecord)
  kv(factDl, 'GPU', RUN.gpu)
  kv(factDl, 'Finished', RUN.finished.slice(0, 10))
  facts.body.appendChild(factDl)
  facts.body.appendChild(
    el(
      'p',
      'b3d-note',
      'Gate: in every tier, table frame cost / faster live culler frame cost must be below 1, and so must the upper end of its 95 % interval. An A/A control (the whole mesh from two uploads) must stay within 0.25 % of 1.'
    )
  )
  facts.body.appendChild(el('h3', 'b3d-h3', 'Counted in the frame cost'))
  const countedList = el('ul', 'b3d-caveat-list')
  for (const c of COUNTED) countedList.appendChild(el('li', '', c))
  facts.body.appendChild(countedList)
  root.appendChild(facts.node)

  // Graph (measured).
  const graph = section('Graph · share of the live culler’s time', 'log scale · hover a bar', true)
  graph.body.appendChild(buildChart())
  const chartLegend = el('ul', 'b3d-legend-row')
  for (const s of SERIES) {
    const li = el('li', 'b3d-legend-item')
    li.appendChild(el('span', 'b3d-swatch ' + s.cls))
    li.appendChild(el('span', '', s.name + (s.key === 'ratio' ? ', with its 95 % interval' : ' (reported only)')))
    chartLegend.appendChild(li)
  }
  graph.body.appendChild(chartLegend)
  graph.body.appendChild(el('p', 'b3d-note', 'Measured. Numbers above the bars are % of the live culler’s frame cost; lower is faster.'))
  root.appendChild(graph.node)

  // Per mesh (reported).
  const meshes = section('Per mesh', 'mean frame cost per view · reported', false)
  const meshList = el('ul', 'b3d-meshes')
  for (const m of MESHES) {
    const li = el('li', 'b3d-mesh')
    const shown = m.mesh === MESH_NAME
    li.appendChild(
      el('span', 'b3d-mesh-name', m.mesh + ' · ' + int(m.triangles) + ' triangles · ' + int(m.groups) + ' groups' + (shown ? ' · in the scene' : ''))
    )
    li.appendChild(
      el(
        'span',
        'b3d-sub',
        'table ' +
          m.tableNs.map((x) => (x / 1000).toFixed(1)).join(' / ') +
          ' µs · whole ' +
          micros(m.fullNs) +
          ' · live ×16 ' +
          micros(m.live16Ns) +
          ' · live ×1 ' +
          micros(m.liveNs)
      )
    )
    li.appendChild(
      el(
        'span',
        'b3d-sub',
        'groups drawn: table ' +
          m.drawnTable.map((x) => (x * 100).toFixed(0)).join(' / ') +
          ' %, live ×1 ' +
          pct(m.drawnLive) +
          ', live ×16 ' +
          pct(m.drawnLive16) +
          ' · holes per view ' +
          m.holes.map((x) => x.toFixed(2)).join(' / ')
      )
    )
    meshList.appendChild(li)
  }
  meshes.body.appendChild(meshList)
  meshes.body.appendChild(el('p', 'b3d-note', 'Three numbers = the three seeds (' + RUN.seeds.join(', ') + ').'))
  root.appendChild(meshes.node)

  // Limits.
  const limits = section('Limits · what this does not show', CAVEATS.length + ' points', false)
  limits.node.classList.add('b3d-limits')
  const cl = el('ul', 'b3d-caveat-list')
  for (const c of CAVEATS) cl.appendChild(el('li', '', c))
  limits.body.appendChild(cl)
  root.appendChild(limits.node)

  // Real vs illustration, and sources.
  const sources = section('Sources', 'real data · file names', false)
  const real = el('ul', 'b3d-caveat-list')
  for (const line of [
    'Real: the mesh (' + MESH_NAME + ', all its triangles, positions stored with 16 bits per axis), its groups, the per-view masks of the table and of both live cullers, the camera positions and every time shown.',
    'Display only: colours, lighting, the ghost of the skipped parts, the camera dots (drawn close; the real cameras are 7.9 to 31.8 units away) and the zoom lens of “Look from this camera”.',
    'Not shown: the depth pre-pass of the live cullers, the network arm, the other 8 meshes and the other 2 table seeds.'
  ]) {
    real.appendChild(el('li', '', line))
  }
  sources.body.appendChild(real)
  const srcList = el('ul', 'b3d-meshes b3d-sources')
  for (const [label, path] of SOURCES) {
    const li = el('li', 'b3d-mesh')
    li.appendChild(el('span', 'b3d-mesh-name', label))
    li.appendChild(el('code', 'b3d-path', path))
    srcList.appendChild(li)
  }
  sources.body.appendChild(srcList)
  root.appendChild(sources.node)

  container.appendChild(root)

  function select(tier) {
    for (const [k, li] of tierNodes) li.classList.toggle('b3d-row-selected', k === tier)
    const t = TIERS.find((x) => x.tier === tier)
    detailHead.textContent = tier + ' · measured'
    detailBody.replaceChildren()
    kv(detailBody, 'Table vs faster live culler', faster(t.ratio))
    kv(detailBody, 'Ratio (gate: below 1)', t.ratio.toFixed(4))
    kv(detailBody, '95 % interval', t.ciLower.toFixed(4) + ' to ' + t.ciUpper.toFixed(4))
    kv(detailBody, 'Faster live culler', t.baseline.map((b) => (b === 'live16' ? 'per 16 groups' : 'per group')).join(', '))
    kv(detailBody, 'Table vs whole mesh', faster(t.tableVsFull) + ' (upper ' + t.tableVsFullCiUpper.toFixed(4) + ')')
    kv(detailBody, 'Whole mesh vs live', faster(t.fullVsLive))
    kv(detailBody, 'Network every frame vs live', faster(t.netVsLive))
    kv(detailBody, 'Live per 16 vs per group', faster(t.live16VsLive))
    kv(detailBody, 'A/A control', t.aa.toFixed(4) + ' ± ' + (t.aaHalfWidth * 100).toFixed(3) + ' %')
    kv(detailBody, 'Meshes · directions', t.meshes + ' · ' + t.directions)
  }

  const LEGENDS = {
    table: [['drawn', 'kept by the table row: drawn'], ['skipped', 'removed by the table: never sent']],
    live16: [['drawn', 'box passed: all 16 groups drawn'], ['skipped', 'box hidden: skipped']],
    live: [['drawn', 'box passed: group drawn'], ['skipped', 'box hidden: skipped']],
    full: [['drawn', 'every group is sent; the GPU drops back faces']],
    diff: [
      ['drawn', 'both draw it'],
      ['onlyTable', 'only the table draws it'],
      ['onlyLive', 'only live draws it (its box is seen, its triangles may not be)'],
      ['skipped', 'both skip it']
    ]
  }

  function setArm(key) {
    for (const [k, b] of armBtns) b.classList.toggle('b3d-step-on', k === key)
    armText.textContent = ARMS.find((a) => a.key === key).text
    legend.replaceChildren()
    for (const [cls, text] of LEGENDS[key]) {
      const li = el('li', 'b3d-legend-item')
      li.appendChild(el('span', 'b3d-swatch b3d-sw-' + cls))
      li.appendChild(el('span', '', text))
      legend.appendChild(li)
    }
  }

  function go(i) {
    const n = ((i % viewCount) + viewCount) % viewCount
    handlers.onView(n)
  }

  // Called by main.js after the view changed (from the slider, the keys, a dot or the player).
  function setView(i, v) {
    view = i
    slider.value = String(i + 1)
    viewText.textContent = 'View ' + (i + 1) + ' of ' + viewCount + ' · direction ' + v.dir + ' · ' + v.radius.toFixed(1) + ' units'
  }

  function setPlaying(on) {
    if (timer) window.clearInterval(timer)
    timer = null
    if (on) timer = window.setInterval(() => go(view + 1), CONFIG.playMs)
    playBtn.textContent = on ? 'Pause' : 'Play recorded views'
    playBtn.setAttribute('aria-pressed', String(on))
  }

  function onKey(event) {
    const tag = event.target && event.target.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA') return
    if (event.key === 'ArrowLeft') {
      setPlaying(false)
      go(view - 1)
    } else if (event.key === 'ArrowRight') {
      setPlaying(false)
      go(view + 1)
    }
  }
  window.addEventListener('keydown', onKey)

  function setTheme(name) {
    themeBtn.textContent = name === 'dark' ? '☀ Light theme' : '☾ Dark theme'
  }
  setTheme(handlers.theme)
  select(TIERS[0].tier)

  return {
    setArm,
    setView,
    setTheme,
    dispose() {
      setPlaying(false)
      window.removeEventListener('keydown', onKey)
      root.remove()
    }
  }
}
