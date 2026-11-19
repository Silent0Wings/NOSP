import { RUN, SHAPE, TIERS, MESHES, COUNTED, NOT_COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { el, button, fasterText, pct, micro, count } from './dom.js'

// Left panel of the guided demo: headline number, the three-step tour, the few controls, the comparison of the three
// kinds of caching, and one folded "Details" block with every table, limit and source.
// info: { frames, misses, mesh, triangles, groups, bunnyTris, bunnyCells, agree }

function kv(pairs) {
  const dl = el('dl', 'b3d-kv')
  for (const [k, v] of pairs) {
    dl.appendChild(el('dt', '', k))
    dl.appendChild(el('dd', '', v))
  }
  return dl
}

function list(items) {
  const ul = el('ul', 'b3d-list')
  for (const text of items) ul.appendChild(el('li', '', text))
  return ul
}

function table(headers, rows, onRow) {
  const t = el('table', 'b3d-table')
  const head = el('tr', '')
  for (const h of headers) head.appendChild(el('th', '', h))
  t.appendChild(head)
  rows.forEach((cells, i) => {
    const tr = el('tr', onRow && onRow(i) ? 'b3d-table-on' : '')
    for (const c of cells) tr.appendChild(el('td', '', c))
    t.appendChild(tr)
  })
  return t
}

// Two large buttons that act as one switch.
function switchRow(label, options, onPick) {
  const box = el('div', 'b3d-switch')
  box.appendChild(el('span', 'b3d-switch-label', label))
  const row = el('div', 'b3d-switch-row')
  const buttons = {}
  for (const o of options) {
    const b = button(o.label, o.title, () => onPick(o.key))
    buttons[o.key] = b
    row.appendChild(b)
  }
  box.appendChild(row)
  return {
    node: box,
    set(key) {
      for (const k of Object.keys(buttons)) buttons[k].setAttribute('aria-pressed', k === key ? 'true' : 'false')
    }
  }
}

export function createPanel(container, handlers, info) {
  const root = el('div', 'b3d-panel-body')

  const gains = TIERS.map((t) => (1 - t.ratio) * 100)
  const lo = Math.min(...gains).toFixed(0)
  const hi = Math.max(...gains).toFixed(0)
  const missCount = info.misses.length
  const missShare = pct(missCount / info.frames)

  // The one headline number.
  const headline = el('div', 'b3d-headline')
  headline.appendChild(el('span', 'b3d-headline-number', lo + '-' + hi + ' %'))
  headline.appendChild(el('span', 'b3d-headline-text', 'faster than drawing the whole mesh'))
  root.appendChild(headline)

  // The tour: three steps, each one sets the scene (js/main.js `setStep`).
  const STEPS = [
    {
      title: 'The problem',
      text: 'Every frame draws the whole mesh, even the parts the camera cannot see. A network can say which parts to skip, but asking it every frame costs time too.',
      look: 'In the scene: the camera (dot) flies around the mesh. Everything is drawn.'
    },
    {
      title: 'What we do',
      text: 'Ask the network once, then remember. Each answer is stored with a ball around the camera. Inside a ball: HIT, the answer is reused, no network. Outside every ball: MISS, the network runs once and a new ball appears.',
      look: 'In the scene: watch the balls appear. Then drag the slider yourself.'
    },
    {
      title: 'The result',
      text: missCount + ' misses in ' + count(info.frames) + ' frames: the network ran on ' + missShare + ' of them. With every cost counted, that is ' + lo + '-' + hi + ' % faster than drawing the whole mesh.',
      look: 'In the scene: all ' + missCount + ' stored balls. One honest note: a fixed mask is faster still (see Details).'
    }
  ]

  const tour = el('section', 'b3d-tour')
  const tourStep = el('div', 'b3d-tour-step', '')
  const tourTitle = el('h2', 'b3d-tour-title', '')
  const tourText = el('p', 'b3d-tour-text', '')
  const tourLook = el('p', 'b3d-tour-look', '')
  const tourRow = el('div', 'b3d-tour-row')
  const backBtn = button('← Back', 'Previous step of the tour (Left arrow key).', () => handlers.onStep(-1))
  const nextBtn = button('Next →', 'Next step of the tour (Right arrow key).', () => handlers.onStep(1))
  backBtn.classList.add('b3d-big')
  nextBtn.classList.add('b3d-big', 'b3d-primary')
  tourRow.appendChild(backBtn)
  tourRow.appendChild(nextBtn)
  tour.appendChild(tourStep)
  tour.appendChild(tourTitle)
  tour.appendChild(tourText)
  tour.appendChild(tourLook)
  tour.appendChild(tourRow)
  root.appendChild(tour)

  // The viewer drives: one slider along the recorded camera path, one play button, two switches.
  const drive = el('section', 'b3d-drive')
  const sliderLabel = el('label', 'b3d-drive-label', 'Move the camera')
  sliderLabel.htmlFor = 'b3dFrame'
  drive.appendChild(sliderLabel)
  const sliderRow = el('div', 'b3d-slider-row')
  const playBtn = button('▶ Play', 'Fly the camera along its recorded path, or pause it (Space).', () => handlers.onPlay())
  playBtn.classList.add('b3d-play')
  const sliderBox = el('div', 'b3d-slider-box')
  const slider = el('input', 'b3d-slider')
  slider.id = 'b3dFrame'
  slider.type = 'range'
  slider.min = '0'
  slider.max = String(info.frames - 1)
  slider.step = '1'
  slider.value = '0'
  slider.title = 'Drag to move the camera along its recorded path.'
  slider.addEventListener('input', () => handlers.onSeek(Number(slider.value)))
  sliderBox.appendChild(slider)
  // Orange marks: where the recorded misses are (the frames on which the network ran).
  const ticks = el('div', 'b3d-ticks')
  for (const g of info.misses) {
    const t = el('span', 'b3d-tick-miss')
    t.style.left = ((g / (info.frames - 1)) * 100).toFixed(3) + '%'
    ticks.appendChild(t)
  }
  sliderBox.appendChild(ticks)
  sliderRow.appendChild(playBtn)
  sliderRow.appendChild(sliderBox)
  drive.appendChild(sliderRow)
  drive.appendChild(el('p', 'b3d-hint', 'Orange marks: the network ran here. Drag the 3D view to look around.'))

  const armSwitch = switchRow(
    'Draw with',
    [
      { key: 'live', label: 'Ours', title: 'Our live cache: the hidden parts are skipped (red wire).' },
      { key: 'whole', label: 'Whole mesh', title: 'The baseline: every part is drawn on every frame. No cache, no network.' }
    ],
    (key) => handlers.onArm(key)
  )
  drive.appendChild(armSwitch.node)
  const viewSwitch = switchRow(
    'Look from',
    [
      { key: 'overview', label: 'Outside', title: 'See the mesh, the camera path and the stored balls from outside.' },
      { key: 'camera', label: 'The camera', title: 'Look through the moving camera: the skipped parts are the ones it cannot see.' }
    ],
    (key) => handlers.onView(key)
  )
  drive.appendChild(viewSwitch.node)
  root.appendChild(drive)

  // The three kinds of caching, side by side.
  const kinds = el('section', 'b3d-kinds')
  kinds.appendChild(el('h2', 'b3d-h2', 'Three kinds of caching'))
  const KINDS = [
    { name: 'Table (idea 145)', text: 'Filled before the run. Never a network at run time.', link: '../nosp-145-table-vs-live-occlusion/index.html' },
    { name: 'Live cache (idea 125, this page)', text: 'Filled on a miss, while running. Network only on a miss.', here: true },
    { name: 'Onion', text: 'Stored answers, each with a safe zone. The balls on this page are that safe zone.' }
  ]
  for (const k of KINDS) {
    const card = el('div', 'b3d-kind' + (k.here ? ' b3d-kind-here' : ''))
    if (k.link) {
      const a = el('a', 'b3d-kind-name', k.name)
      a.href = k.link
      a.title = 'Open the page of idea 145.'
      card.appendChild(a)
    } else {
      card.appendChild(el('span', 'b3d-kind-name', k.name))
    }
    card.appendChild(el('span', 'b3d-kind-text', k.text))
    kinds.appendChild(card)
  }
  root.appendChild(kinds)

  // Everything else is folded away.
  const details = el('details', 'b3d-details')
  const summary = el('summary', 'b3d-details-summary', 'Details: numbers, limits, sources')
  summary.title = 'Open or close the tables, the limits and the source files.'
  details.appendChild(summary)
  const body = el('div', 'b3d-details-body')
  details.appendChild(body)

  const fixed = TIERS.map((t) => (1 - t.constant) * 100)
  body.appendChild(el('h3', 'b3d-h3', 'Read this first'))
  body.appendChild(
    list([
      'A fixed mask (one mask for every camera, no cache, no network) is faster still: ' + Math.min(...fixed).toFixed(0) + '-' + Math.max(...fixed).toFixed(0) + ' % faster than the whole mesh, in the same run. The run marks this PASS "unearned" for that reason; the owner reads it as a speed win against the whole mesh.',
      'Holes are not measured: nothing here checks that a skipped part was really hidden.'
    ])
  )

  body.appendChild(el('h3', 'b3d-h3', 'Per mesh size'))
  body.appendChild(
    table(
      ['Size', 'Ours', 'Likely range', 'Fixed mask'],
      TIERS.map((t) => [
        t.tier,
        fasterText(t.ratio),
        ((1 - t.ciUpper) * 100).toFixed(1) + ' to ' + ((1 - t.ciLower) * 100).toFixed(1) + ' %',
        fasterText(t.constant)
      ])
    )
  )
  body.appendChild(
    el(
      'p',
      'b3d-note',
      RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' sizes, full run finished ' + RUN.finished.slice(0, 10) + ', graduated ' + RUN.graduated + '. ' +
        'All against drawing the whole mesh; "likely range" is the 95 % range. ' +
        SHAPE.meshes + ' meshes (3 per size), ' + SHAPE.pathsPerMesh + ' camera paths of ' + SHAPE.framesPerPath + ' frames each, ' + SHAPE.seeds + ' network seeds (the worst is taken), ' + RUN.gpu + '. ' +
        'Cache hit rate ' + pct(RUN.hitShare) + '.'
    )
  )

  body.appendChild(el('h3', 'b3d-h3', 'Per mesh'))
  body.appendChild(
    table(
      ['Mesh', 'Triangles', 'Hits', 'Network, one miss', 'Result'],
      MESHES.map((m) => [m.mesh, count(m.triangles), pct(m.hit), micro(m.inferNs), fasterText(m.worst)]),
      (i) => MESHES[i].mesh === info.mesh
    )
  )
  body.appendChild(el('p', 'b3d-note', 'Result = worst of 3 seeds, every cost counted. The highlighted mesh is the one replayed in the scene.'))

  const shown = MESHES.find((m) => m.mesh === info.mesh)
  body.appendChild(el('h3', 'b3d-h3', 'How the network runs'))
  body.appendChild(
    kv([
      ['When', 'on a cache miss only'],
      ['Input', '5 numbers from the camera'],
      ['Runs with', 'native C++ on the CPU (INT8 on 7 meshes, FP16 on 2)'],
      ['One miss, this mesh', shown ? micro(shown.inferNs + shown.walkNs) + ' (network + mask)' : '-'],
      ['Cache size', SHAPE.cacheSlots + ' balls, least recently used out'],
      ['Counted in the result?', 'yes, all of it']
    ])
  )

  body.appendChild(el('h3', 'b3d-h3', 'What is in the frame cost'))
  body.appendChild(list(COUNTED))
  body.appendChild(el('h3', 'b3d-h3', 'Not in it'))
  body.appendChild(list(NOT_COUNTED))

  body.appendChild(el('h3', 'b3d-h3', 'Limits'))
  body.appendChild(list(CAVEATS))

  body.appendChild(el('h3', 'b3d-h3', 'Recorded and illustration'))
  body.appendChild(
    list([
      'Recorded: the camera path, the hit or miss of every frame, the share of triangles drawn (mesh ' + info.mesh + ', ' + count(info.triangles) + ' triangles in ' + count(info.groups) + ' groups, network seed 7). The balls use the run’s own rule; replayed on this page it gives the recorded hit or miss on ' + count(info.agree) + ' of ' + count(info.frames) + ' frames.',
      'Illustration: the bunny (' + count(info.bunnyTris) + ' triangles in ' + info.bunnyCells + ' cells) stands in for the measured mesh, and which of its cells are skipped (the ones facing away from the camera, up to the recorded share). The network is not run in the browser. Playback is not real time.'
    ])
  )

  body.appendChild(el('h3', 'b3d-h3', 'Files'))
  const files = el('ul', 'b3d-list')
  for (const [path, whatFor] of SOURCES) {
    const li = el('li', '')
    li.appendChild(el('code', 'b3d-code', path))
    li.appendChild(document.createTextNode(': ' + whatFor))
    files.appendChild(li)
  }
  body.appendChild(files)
  root.appendChild(details)

  container.appendChild(root)

  return {
    setStep(i) {
      const s = STEPS[i]
      tourStep.textContent = 'Step ' + (i + 1) + ' of ' + STEPS.length
      tourTitle.textContent = s.title
      tourText.textContent = s.text
      tourLook.textContent = s.look
      backBtn.disabled = i === 0
      nextBtn.disabled = i === STEPS.length - 1
      headline.classList.toggle('b3d-headline-on', i === STEPS.length - 1)
    },
    setArm: (key) => armSwitch.set(key),
    setView: (mode) => viewSwitch.set(mode),
    setFrame(g) {
      if (Number(slider.value) !== g) slider.value = String(g)
    },
    setPlaying(on) {
      playBtn.textContent = on ? '❚❚ Pause' : '▶ Play'
      playBtn.setAttribute('aria-pressed', on ? 'true' : 'false')
    },
    steps: STEPS.length,
    dispose() {
      root.remove()
    }
  }
}
