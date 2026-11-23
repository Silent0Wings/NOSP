import { RUN, SHAPE, TIERS, MESHES, COUNTED, NOT_COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { el, button, fasterText, pct, micro, count } from './dom.js'

// Left panel of the guided demo: headline number, the three-step tour, the few controls, the comparison of the three
// kinds of caching, and one folded "Details" block with every table, limit and source.
// info: { frames, misses, mesh, triangles, groups, meshTris, meshSourceTris, meshCells, agree }

function kv(pairs) {
  const dl = el('dl', 'kv')
  for (const [k, v] of pairs) {
    dl.appendChild(el('dt', '', k))
    dl.appendChild(el('dd', '', v))
  }
  return dl
}

function list(items) {
  const ul = el('ul', 'plain-list')
  for (const text of items) ul.appendChild(el('li', '', text))
  return ul
}

function table(headers, rows, onRow) {
  const wrap = el('div', 'tbl-wrap')
  const t = el('table', 'tbl')
  wrap.appendChild(t)
  const head = el('tr', '')
  for (const h of headers) head.appendChild(el('th', '', h))
  t.appendChild(head)
  rows.forEach((cells, i) => {
    const tr = el('tr', onRow && onRow(i) ? 'row-on' : '')
    for (const c of cells) tr.appendChild(el('td', '', c))
    t.appendChild(tr)
  })
  return wrap
}

// Two large buttons that act as one switch (shared .switch). The group is named for screen readers.
function switchRow(label, options, onPick) {
  const box = el('div', 'switch')
  box.setAttribute('role', 'group')
  box.setAttribute('aria-label', label)
  const buttons = {}
  for (const o of options) {
    const b = button(o.label, o.title, () => onPick(o.key))
    b.className = ''
    buttons[o.key] = b
    box.appendChild(b)
  }
  return {
    node: box,
    set(key) {
      for (const k of Object.keys(buttons)) buttons[k].setAttribute('aria-pressed', k === key ? 'true' : 'false')
    }
  }
}

export function createPanel(container, handlers, info, dockHost) {
  const root = el('div', 'panel-body')

  const gains = TIERS.map((t) => (1 - t.ratio) * 100)
  const lo = Math.min(...gains).toFixed(0)
  const hi = Math.max(...gains).toFixed(0)
  const missCount = info.misses.length
  const missShare = pct(missCount / info.frames)

  // The one headline number.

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

  const tour = el('section', 'tour')
  tour.setAttribute('aria-live', 'polite')
  tour.setAttribute('aria-label', 'Guide')
  const tourDots = el('div', 'tour-steps')
  const dots = STEPS.map((s, k) => {
    const d = el('button', 'tour-dot', String(k + 1))
    d.type = 'button'
    d.title = 'Go to step ' + (k + 1) + ': ' + s.title
    d.setAttribute('aria-label', 'Step ' + (k + 1) + ' of ' + STEPS.length + ': ' + s.title)
    d.addEventListener('click', () => handlers.onStep(k - current))
    tourDots.appendChild(d)
    return d
  })
  const tourTitle = el('h2', '', '')
  const tourText = el('p', '', '')
  const tourLook = el('p', 'tour-try', '')
  const tourRow = el('div', 'tour-nav')
  const backBtn = button('← Back', 'Previous step of the tour (Left arrow key).', () => handlers.onStep(-1))
  const nextBtn = button('Next →', 'Next step of the tour (Right arrow key).', () => handlers.onStep(1))
  backBtn.className = 'btn-big'
  nextBtn.className = 'btn-big btn-primary'
  tourRow.appendChild(backBtn)
  tourRow.appendChild(nextBtn)
  tour.appendChild(tourDots)
  tour.appendChild(tourTitle)
  tour.appendChild(tourText)
  tour.appendChild(tourLook)
  tour.appendChild(tourRow)
  root.appendChild(tour)
  let current = 0

  // The one headline number, under the guide.
  const headline = el('div', 'headline')
  headline.appendChild(el('div', 'headline-num', lo + '-' + hi + ' %'))
  headline.appendChild(el('div', 'headline-text', 'faster than drawing the whole mesh, recorded, every cost counted (details below).'))
  root.appendChild(headline)
  root.appendChild(
    el('p', 'caveat', 'A fixed mask is faster still (see Details). The scene is the T100k_2 mesh the idea ran on, reduced for the browser; the camera path, the hits and the misses are from the recorded run.')
  )

  // The viewer drives. Over the scene (the dock): the slider along the recorded camera path, play, and what is drawn.
  const playBtn = button('▶ Play', 'Fly the camera along its recorded path, or pause it (Space).', () => handlers.onPlay())
  playBtn.className = 'btn-big'
  playBtn.setAttribute('aria-pressed', 'false')
  const sliderLabel = el('label', 'slide-label', 'Move the camera')
  sliderLabel.htmlFor = 'b3dFrame'
  const sliderBox = el('div', 'slider-box')
  const slider = el('input', '')
  slider.id = 'b3dFrame'
  slider.type = 'range'
  slider.min = '0'
  slider.max = String(info.frames - 1)
  slider.step = '1'
  slider.value = '0'
  slider.title = 'Drag to move the camera along its recorded path.'
  slider.setAttribute('aria-label', 'Move the camera along the recorded path')
  slider.addEventListener('input', () => handlers.onSeek(Number(slider.value)))
  sliderBox.appendChild(slider)
  // Orange marks: where the recorded misses are (the frames on which the network ran).
  const ticks = el('div', 'ticks')
  for (const g of info.misses) {
    const t = el('span', 'tick-miss')
    t.style.left = ((g / (info.frames - 1)) * 100).toFixed(3) + '%'
    ticks.appendChild(t)
  }
  sliderBox.appendChild(ticks)
  const slideRow = el('div', 'dock-slide')
  slideRow.appendChild(playBtn)
  slideRow.appendChild(sliderLabel)
  slideRow.appendChild(sliderBox)

  const armSwitch = switchRow(
    'Draw with',
    [
      { key: 'live', label: 'Ours', title: 'Our live cache: the hidden parts are skipped (red wire).' },
      { key: 'whole', label: 'Whole mesh', title: 'The baseline: every part is drawn on every frame. No cache, no network.' }
    ],
    (key) => handlers.onArm(key)
  )
  const dockRow = el('div', 'dock-row')
  dockRow.appendChild(armSwitch.node)
  const dockHint = el('div', 'dock-hint', 'Orange marks: the network ran here. Drag the 3D view to look around.')
  dockHost.appendChild(slideRow)
  dockHost.appendChild(dockRow)
  dockHost.appendChild(dockHint)

  // In the guide: where to look from, and what the colours in the scene mean.
  const look = el('section', 'look')
  look.appendChild(el('h2', 'side-h', 'Look around'))
  const viewSwitch = switchRow(
    'Look from',
    [
      { key: 'overview', label: 'Outside', title: 'See the mesh, the camera path and the stored balls from outside.' },
      { key: 'camera', label: 'The camera', title: 'Look through the moving camera: the skipped parts are the ones it cannot see.' }
    ],
    (key) => handlers.onView(key)
  )
  look.appendChild(viewSwitch.node)
  const legendHost = el('div', 'legend')
  look.appendChild(legendHost)
  root.appendChild(look)

  // The three kinds of caching, side by side.
  const kinds = el('section', 'kinds')
  kinds.appendChild(el('h2', 'side-h', 'Three kinds of caching'))
  const KINDS = [
    { name: 'Table (idea 145)', text: 'Filled before the run. Never a network at run time.', link: '../nosp-145-table-vs-live-occlusion/index.html' },
    { name: 'Live cache (idea 125, this page)', text: 'Filled on a miss, while running. Network only on a miss.', here: true },
    { name: 'Onion', text: 'Stored answers, each with a safe zone. The balls on this page are that safe zone.' }
  ]
  for (const k of KINDS) {
    const card = el('div', 'kind' + (k.here ? ' kind-here' : ''))
    if (k.link) {
      const a = el('a', 'kind-name', k.name)
      a.href = k.link
      a.title = 'Open the page of idea 145.'
      card.appendChild(a)
    } else {
      card.appendChild(el('span', 'kind-name', k.name))
    }
    card.appendChild(el('span', 'kind-text', k.text))
    kinds.appendChild(card)
  }
  root.appendChild(kinds)

  // Everything else is folded away.
  const details = el('details', 'details')
  const summary = el('summary', '', 'Details: numbers, limits, sources')
  summary.title = 'Open or close the tables, the limits and the source files.'
  details.appendChild(summary)
  const body = el('div', 'details-body')
  details.appendChild(body)

  const fixed = TIERS.map((t) => (1 - t.constant) * 100)
  body.appendChild(el('h4', '', 'Read this first'))
  body.appendChild(
    list([
      'A fixed mask (one mask for every camera, no cache, no network) is faster still: ' + Math.min(...fixed).toFixed(0) + '-' + Math.max(...fixed).toFixed(0) + ' % faster than the whole mesh, in the same run. The run marks this PASS "unearned" for that reason; I read it as a speed win against the whole mesh.',
      'Holes are not measured: nothing here checks that a skipped part was really hidden.'
    ])
  )

  body.appendChild(el('h4', '', 'Per mesh size'))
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
      'details-note',
      RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' sizes, full run finished ' + RUN.finished.slice(0, 10) + ', graduated ' + RUN.graduated + '. ' +
        'All against drawing the whole mesh; "likely range" is the 95 % range. ' +
        SHAPE.meshes + ' meshes (3 per size), ' + SHAPE.pathsPerMesh + ' camera paths of ' + SHAPE.framesPerPath + ' frames each, ' + SHAPE.seeds + ' network seeds (the worst is taken), ' + RUN.gpu + '. ' +
        'Cache hit rate ' + pct(RUN.hitShare) + '.'
    )
  )

  body.appendChild(el('h4', '', 'Per mesh'))
  body.appendChild(
    table(
      ['Mesh', 'Triangles', 'Hits', 'Network, one miss', 'Result'],
      MESHES.map((m) => [m.mesh, count(m.triangles), pct(m.hit), micro(m.inferNs), fasterText(m.worst)]),
      (i) => MESHES[i].mesh === info.mesh
    )
  )
  body.appendChild(el('p', 'details-note', 'Result = worst of 3 seeds, every cost counted. The highlighted mesh is the one replayed in the scene.'))

  const shown = MESHES.find((m) => m.mesh === info.mesh)
  body.appendChild(el('h4', '', 'How the network runs'))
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

  body.appendChild(el('h4', '', 'What is in the frame cost'))
  body.appendChild(list(COUNTED))
  body.appendChild(el('h4', '', 'Not in it'))
  body.appendChild(list(NOT_COUNTED))

  body.appendChild(el('h4', '', 'Limits'))
  body.appendChild(list(CAVEATS))

  body.appendChild(el('h4', '', 'Recorded and illustration'))
  body.appendChild(
    list([
      'Recorded: the camera path, the hit or miss of every frame, the share of triangles drawn (mesh ' + info.mesh + ', ' + count(info.triangles) + ' triangles in ' + count(info.groups) + ' groups, network seed 7). The balls use the run’s own rule; replayed on this page it gives the recorded hit or miss on ' + count(info.agree) + ' of ' + count(info.frames) + ' frames.',
      'The scene is the T100k mesh the idea ran on, reduced from ' + count(info.meshSourceTris) + ' to ' + count(info.meshTris) + ' triangles for the browser (' + info.meshCells + ' groups). Which of its groups are skipped is an illustration: the ones facing away from the camera, up to the recorded share. The network is not run in the browser. Playback is not real time.'
    ])
  )

  body.appendChild(el('h4', '', 'Files'))
  const files = el('ul', 'plain-list')
  for (const [path, whatFor] of SOURCES) {
    const li = el('li', '')
    li.appendChild(el('code', 'code', path))
    li.appendChild(document.createTextNode(': ' + whatFor))
    files.appendChild(li)
  }
  body.appendChild(files)
  root.appendChild(details)

  container.appendChild(root)

  return {
    setStep(i) {
      const s = STEPS[i]
      current = i
      tourTitle.textContent = 'Step ' + (i + 1) + ' of ' + STEPS.length + ' · ' + s.title
      tourText.textContent = s.text
      tourLook.textContent = s.look
      backBtn.disabled = i === 0
      nextBtn.disabled = i === STEPS.length - 1
      dots.forEach((d, k) => {
        d.classList.toggle('on', k === i)
        if (k === i) d.setAttribute('aria-current', 'step')
        else d.removeAttribute('aria-current')
      })
      headline.classList.toggle('on', i === STEPS.length - 1)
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
    legendHost,
    steps: STEPS.length,
    dispose() {
      root.remove()
      slideRow.remove()
      dockRow.remove()
      dockHint.remove()
    }
  }
}
