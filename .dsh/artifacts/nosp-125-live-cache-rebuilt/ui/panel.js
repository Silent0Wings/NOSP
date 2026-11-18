import { RUN, SHAPE, TIERS, MESHES, COUNTED, NOT_COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { el, button, fasterText, pct, micro, count } from './dom.js'

const ARMS = [
  {
    key: 'live',
    label: 'Ours: live cache',
    title: 'The live arm: a cache of masks, a network on a miss.',
    note: 'Ours. Inside a stored ball: draw with its mask (green). Outside every ball: the network runs once and a new ball is stored (orange). Red wire = cells not drawn.'
  },
  {
    key: 'whole',
    label: 'Whole mesh',
    title: 'The baseline: every triangle drawn, no cache, no network.',
    note: 'The baseline. Every triangle is drawn on every frame. No cache and no CPU work; its GPU time is what the others are divided by.'
  },
  {
    key: 'fixed',
    label: 'Fixed mask',
    title: 'Reported only: one mask for every camera, no cache, no network.',
    note: 'Reported beside the gate. One mask from the training labels for every camera. Faster than ours, but it never looks at the camera, and holes are not measured.'
  }
]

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

function list(items) {
  const ul = el('ul', 'b3d-caveat-list')
  for (const text of items) ul.appendChild(el('li', '', text))
  return ul
}

function kv(pairs) {
  const dl = el('dl', 'b3d-kv')
  for (const [k, v] of pairs) {
    dl.appendChild(el('dt', '', k))
    dl.appendChild(el('dd', '', v))
  }
  return dl
}

// info: { frames, framesPerPath, paths, agree, misses, mesh, triangles, groups, bunnyTris, bunnyCells }
export function createPanel(container, handlers, info) {
  const root = el('div', 'b3d-panel')

  // Fixed header (never collapsed): title, conclusion, what it is.
  root.appendChild(el('h2', 'b3d-title', 'Idea 125 · live occlusion mask cache'))

  const gains = TIERS.map((t) => (1 - t.ratio) * 100)
  const conclusion = el('div', 'b3d-conclusion')
  const pillRow = el('div', 'b3d-verdict')
  pillRow.appendChild(el('span', 'b3d-verdict-pill', RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' tiers · graduated ' + RUN.graduated))
  conclusion.appendChild(pillRow)
  conclusion.appendChild(
    el(
      'p',
      'b3d-conclusion-line',
      Math.min(...gains).toFixed(1) + '-' + Math.max(...gains).toFixed(1) + ' % faster than drawing the whole mesh, with every cost counted. Cache hit rate ' + pct(RUN.hitShare) + '.'
    )
  )
  conclusion.appendChild(el('p', 'b3d-sub', 'A graduated speed win (owner, 2026-11-17). The run file marks the PASS "unearned" because a fixed mask is faster still. Holes are not measured. See "What this does not show".'))
  root.appendChild(conclusion)

  const what = el('div', 'b3d-what')
  what.appendChild(el('h3', 'b3d-h3', 'What it does'))
  what.appendChild(
    el(
      'p',
      'b3d-what-text',
      'A camera moves around a mesh. Each frame the cache asks one thing: is this camera inside a ball we already stored? Yes: draw with that ball’s mask (one test). No: a small network runs once, picks the cells to skip, and a new ball is stored. The mesh is uploaded once; a mask only changes the list of ranges to draw.'
    )
  )
  root.appendChild(what)

  // Arm switch.
  const armBox = el('div', 'b3d-stages')
  armBox.appendChild(el('h3', 'b3d-h3', 'Arm'))
  const armRow = el('div', 'b3d-step-row')
  const armNote = el('p', 'b3d-stage-text', '')
  const armButtons = {}
  for (const arm of ARMS) {
    const b = button(arm.label, arm.title, () => handlers.onArm(arm.key))
    armButtons[arm.key] = b
    armRow.appendChild(b)
  }
  armBox.appendChild(armRow)
  armBox.appendChild(armNote)
  root.appendChild(armBox)

  // Playback of the recorded frames.
  const play = el('div', 'b3d-stages')
  play.appendChild(el('h3', 'b3d-h3', 'Recorded camera paths (' + info.mesh + ')'))
  const playRow = el('div', 'b3d-step-row')
  const playBtn = button('Play', 'Play or pause the recorded frames (Space).', () => handlers.onPlay())
  const missBtn = button('Next miss', 'Jump to the next recorded cache miss.', () => handlers.onNextMiss())
  const speedBtn = button('Speed x1', 'Playback speed: x1, x4 or x16.', () => handlers.onSpeed())
  playRow.appendChild(playBtn)
  playRow.appendChild(missBtn)
  playRow.appendChild(speedBtn)
  play.appendChild(playRow)

  const slider = el('input', 'b3d-slider')
  slider.type = 'range'
  slider.min = '0'
  slider.max = String(info.frames - 1)
  slider.step = '1'
  slider.value = '0'
  slider.title = 'Recorded frame, 1 to ' + info.frames + ' (8 paths of 240 frames).'
  slider.setAttribute('aria-label', 'Recorded frame')
  slider.addEventListener('input', () => handlers.onSeek(Number(slider.value)))
  play.appendChild(slider)

  // Tick marks: where the recorded misses are on the slider.
  const ticks = el('div', 'b3d-ticks')
  for (const g of info.misses) {
    const t = el('span', 'b3d-tick-miss')
    t.style.left = ((g / (info.frames - 1)) * 100).toFixed(3) + '%'
    t.title = 'Recorded miss at frame ' + (g + 1)
    ticks.appendChild(t)
  }
  play.appendChild(ticks)

  const pathRow = el('div', 'b3d-step-row')
  const pathButtons = []
  for (let p = 0; p < info.paths; p++) {
    const b = button(String(p + 1), 'Jump to the start of recorded path ' + (p + 1) + '.', () => handlers.onSeek(p * info.framesPerPath))
    b.classList.add('b3d-step')
    pathButtons.push(b)
    pathRow.appendChild(b)
  }
  play.appendChild(pathRow)
  play.appendChild(
    el(
      'p',
      'b3d-stage-text',
      count(info.misses.length) + ' misses in ' + count(info.frames) + ' frames (orange marks). The cache rule replayed on this page gives the recorded hit or miss on ' + count(info.agree) + ' of ' + count(info.frames) + ' frames.'
    )
  )
  root.appendChild(play)

  // View controls.
  const view = el('div', 'b3d-stages')
  view.appendChild(el('h3', 'b3d-h3', 'View'))
  const viewRow = el('div', 'b3d-step-row')
  const overBtn = button('Overview', 'See the paths, the stored balls and the mesh from outside.', () => handlers.onView('overview'))
  const camBtn = button('From the camera', 'Look from the recorded camera of the current frame.', () => handlers.onView('camera'))
  viewRow.appendChild(overBtn)
  viewRow.appendChild(camBtn)
  view.appendChild(viewRow)
  const viewRow2 = el('div', 'b3d-step-row')
  const ghostBtn = button('Skipped cells: shown', 'Show or hide the red wire outline of the cells that are not drawn.', () => handlers.onGhost())
  const resetBtn = button('Reset view', 'Put the camera back to its starting position.', () => handlers.onReset())
  const themeBtn = button('Light theme', 'Switch between the dark and the light theme (remembered).', () => handlers.onTheme())
  viewRow2.appendChild(ghostBtn)
  viewRow2.appendChild(resetBtn)
  viewRow2.appendChild(themeBtn)
  view.appendChild(viewRow2)
  root.appendChild(view)

  // Result per tier.
  const result = section('Result per size tier', 'Frame cost against the whole mesh; below the orange line is a pass.', true)
  const rowsUl = el('ul', 'b3d-rows')
  const tierDetail = el('div', '')
  const tierRows = {}
  for (const t of TIERS) {
    const li = el('li', 'b3d-row')
    li.tabIndex = 0
    li.setAttribute('role', 'button')
    li.title = t.tier + ': frame cost ' + t.ratio.toFixed(4) + ' of the whole mesh (gate: below 1).'
    li.appendChild(el('span', 'b3d-row-name', t.tier + ' · ' + fasterText(t.ratio)))
    const track = el('span', 'b3d-track')
    const fill = el('span', 'b3d-fill')
    fill.style.width = ((t.ratio / 1.1) * 100).toFixed(1) + '%'
    const gate = el('span', 'b3d-gate')
    gate.style.left = ((1 / 1.1) * 100).toFixed(1) + '%'
    track.appendChild(fill)
    track.appendChild(gate)
    li.appendChild(track)
    li.appendChild(el('span', 'b3d-row-value', t.ratio.toFixed(3)))
    const pick = () => select(t.tier)
    li.addEventListener('click', pick)
    li.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        pick()
      }
    })
    tierRows[t.tier] = li
    rowsUl.appendChild(li)
  }
  result.body.appendChild(rowsUl)
  result.body.appendChild(tierDetail)
  result.body.appendChild(
    el(
      'p',
      'b3d-note',
      'Gate: in every tier the middle mesh’s frame cost (worst of 3 seeds) and the top of its 95 % range must both be below 1. ' +
        SHAPE.meshes + ' meshes (3 per tier), ' + SHAPE.pathsPerMesh + ' camera paths x ' + SHAPE.framesPerPath + ' frames each, ' + SHAPE.seeds + ' network seeds, ' +
        SHAPE.repeats + ' timed rounds after ' + SHAPE.warmup + ' warm-up, ' + SHAPE.image + ' pixels, ' + RUN.gpu + '.'
    )
  )
  root.appendChild(result.node)

  function select(tier) {
    const t = TIERS.find((x) => x.tier === tier) || TIERS[0]
    for (const key of Object.keys(tierRows)) tierRows[key].classList.toggle('b3d-row-selected', key === t.tier)
    tierDetail.replaceChildren(
      kv([
        ['Frame cost / whole mesh', t.ratio.toFixed(4) + ' (' + fasterText(t.ratio) + ')'],
        ['95 % range', t.ciLower.toFixed(4) + ' to ' + t.ciUpper.toFixed(4)],
        ['GPU draw alone', fasterText(t.gpuOnly)],
        ['CPU cache work', pct(t.cpuShare) + ' of a whole-mesh draw'],
        ['Fixed mask (reported)', fasterText(t.constant)],
        ['All cells through the same path', fasterText(t.allCells).replace('0.0 % faster', 'same as the whole mesh')],
        ['Whole mesh twice (noise check)', 'differs by ' + pct(Math.abs(t.aa - 1), 3)],
        ['Frames on the previous mask', pct(t.fallback, 2)],
        ['Meshes', String(t.meshes)]
      ])
    )
  }

  // Per mesh.
  const perMesh = section('Per mesh', '8 of 9 meshes are faster with their worst seed.', false)
  const table = el('table', 'b3d-table')
  const head = el('tr', '')
  for (const h of ['Mesh', 'Triangles', 'Net', 'Hits', 'Net time', 'Result']) head.appendChild(el('th', '', h))
  table.appendChild(head)
  for (const m of MESHES) {
    const tr = el('tr', '')
    if (m.mesh === info.mesh) tr.className = 'b3d-table-on'
    for (const v of [m.mesh, count(m.triangles), m.engine, pct(m.hit), micro(m.inferNs), fasterText(m.worst)]) tr.appendChild(el('td', '', v))
    table.appendChild(tr)
  }
  perMesh.body.appendChild(table)
  perMesh.body.appendChild(
    el('p', 'b3d-note', 'Net = output layer picked by measurement per mesh. Net time = mean network time of one miss. Result = worst of 3 seeds, every cost counted. The highlighted mesh is the one replayed in the scene.')
  )
  root.appendChild(perMesh.node)

  // What is counted.
  const counted = section('What is in the frame cost', 'Cache work + network + draw, against the whole-mesh draw.', false)
  counted.body.appendChild(list(COUNTED))
  counted.body.appendChild(el('h3', 'b3d-h3', 'Not in it'))
  counted.body.appendChild(list(NOT_COUNTED))
  root.appendChild(counted.node)

  // How it runs.
  const runs = section('How it runs', 'Native C++ network, only on a miss.', false)
  runs.body.appendChild(
    kv([
      ['Network input', '5 numbers from the camera'],
      ['Runs with', 'native C++ (AVX2), INT8 on 7 meshes, FP16 on 2'],
      ['When', 'on a cache miss only'],
      ['One miss, this mesh', micro(MESHES.find((m) => m.mesh === info.mesh).inferNs + MESHES.find((m) => m.mesh === info.mesh).walkNs) + ' (network + walk)'],
      ['Cache', SHAPE.cacheSlots + ' ball slots, least recently used out'],
      ['Counted in the result?', 'yes, all of it']
    ])
  )
  root.appendChild(runs.node)

  // Limits.
  const limits = section('What this does not show', 'Read before quoting the number.', false)
  limits.node.classList.add('b3d-limits')
  limits.body.appendChild(list(CAVEATS))
  root.appendChild(limits.node)

  // Real vs illustration, sources.
  const src = section('Real data and sources', 'What is recorded and what is an illustration.', false)
  src.body.appendChild(el('h3', 'b3d-h3', 'Recorded'))
  src.body.appendChild(
    list([
      'The camera paths, the hit or miss of every frame, the triangle and range counts, the CPU and GPU times: mesh ' + info.mesh + ' (' + count(info.triangles) + ' triangles, ' + count(info.groups) + ' groups), network seed 7, the arm that sets the T100k number.',
      'The balls: centre = the camera that missed, radius from the run’s own rule and constants.',
      'Every number in this panel.'
    ])
  )
  src.body.appendChild(el('h3', 'b3d-h3', 'Illustration'))
  src.body.appendChild(
    list([
      'The bunny (' + count(info.bunnyTris) + ' triangles in ' + info.bunnyCells + ' grid cells) stands in for the measured mesh, scaled to the run’s unit radius.',
      'Which bunny cells a mask skips: the cells facing away from the camera that stored the mask, until the recorded share of triangles is reached. The trained network is not run in the browser.',
      'Playback speed: the recorded frames are not real time.'
    ])
  )
  src.body.appendChild(el('h3', 'b3d-h3', 'Files'))
  const files = el('ul', 'b3d-caveat-list')
  for (const [path, whatFor] of SOURCES) {
    const li = el('li', '')
    li.appendChild(el('code', 'b3d-code', path))
    li.appendChild(document.createTextNode(': ' + whatFor))
    files.appendChild(li)
  }
  src.body.appendChild(files)
  root.appendChild(src.node)

  container.appendChild(root)
  select('T100k')

  return {
    setArm(key) {
      for (const arm of ARMS) {
        const on = arm.key === key
        armButtons[arm.key].setAttribute('aria-pressed', on ? 'true' : 'false')
        if (on) armNote.textContent = arm.note
      }
    },
    setFrame(g) {
      if (Number(slider.value) !== g) slider.value = String(g)
      const path = Math.floor(g / info.framesPerPath)
      pathButtons.forEach((b, p) => b.classList.toggle('b3d-step-on', p === path))
    },
    setPlaying(on) {
      playBtn.textContent = on ? 'Pause' : 'Play'
      playBtn.setAttribute('aria-pressed', on ? 'true' : 'false')
    },
    setSpeed(x) {
      speedBtn.textContent = 'Speed x' + x
    },
    setView(mode) {
      overBtn.setAttribute('aria-pressed', mode === 'overview' ? 'true' : 'false')
      camBtn.setAttribute('aria-pressed', mode === 'camera' ? 'true' : 'false')
    },
    setGhost(on) {
      ghostBtn.textContent = 'Skipped cells: ' + (on ? 'shown' : 'hidden')
      ghostBtn.setAttribute('aria-pressed', on ? 'true' : 'false')
    },
    setTheme(name) {
      themeBtn.textContent = name === 'dark' ? 'Light theme' : 'Dark theme'
    },
    select,
    dispose() {
      root.remove()
    }
  }
}
