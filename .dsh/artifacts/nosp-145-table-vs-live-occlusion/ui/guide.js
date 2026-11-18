import { RUN, TIERS, MESHES, COUNTED, CAVEATS, SOURCES } from '../config/dataset.js'
import { STEPS } from '../config/constants.js'
import { MESH_NAME, TABLE_SEED } from '../world/views.js'
import { el, faster, int } from './format.js'

function byId(id) {
  const node = document.getElementById(id)
  if (!node) throw new Error('the page is missing the element #' + id)
  return node
}

// Lowest and highest of a list as 'a to b', or one number when they round the same.
function range(values, digits) {
  const lo = Math.min(...values).toFixed(digits)
  const hi = Math.max(...values).toFixed(digits)
  return lo === hi ? lo : lo + ' to ' + hi
}

function table(head, rows) {
  const wrap = el('div', 'tbl-wrap')
  const t = el('table', 'tbl')
  const tr = el('tr')
  for (const h of head) tr.appendChild(el('th', '', h))
  t.appendChild(tr)
  for (const row of rows) {
    const r = el('tr')
    for (const cell of row) r.appendChild(el('td', '', cell))
    t.appendChild(r)
  }
  wrap.appendChild(t)
  return wrap
}

function list(items) {
  const ul = el('ul', 'plain-list')
  for (const item of items) ul.appendChild(el('li', '', item))
  return ul
}

// Everything behind the Details control: the recorded tables, what the time includes, limits and sources.
function buildDetails(body, info) {
  body.appendChild(
    el(
      'p',
      'details-lead',
      'Full run of ' +
        RUN.finished.slice(0, 10) +
        ': ' +
        RUN.verdict +
        ' ' +
        RUN.passed +
        '/' +
        RUN.total +
        ' size tiers. ' +
        RUN.meshes +
        ' meshes, ' +
        RUN.viewsPerMesh +
        ' views each, ' +
        RUN.seeds.length +
        ' training seeds, on the ' +
        RUN.gpu +
        '.'
    )
  )

  body.appendChild(el('h4', '', 'Per mesh size'))
  body.appendChild(
    table(
      ['Size tier', 'Table vs live culling', 'Table vs whole mesh', 'Whole mesh vs live culling', 'Network every frame vs live culling'],
      TIERS.map((t) => [t.tier, faster(t.ratio), faster(t.tableVsFull), faster(t.fullVsLive), faster(t.netVsLive)])
    )
  )
  body.appendChild(
    el('p', 'details-note', 'Frame time, worst of 3 seeds per mesh, middle mesh of each tier. The pass rule is the first column.')
  )

  body.appendChild(el('h4', '', 'Per mesh'))
  body.appendChild(
    table(
      ['Mesh', 'Parts', 'Parts the table draws', 'Wrongly missing parts per view', 'Row lookup'],
      MESHES.map((m) => [
        m.mesh,
        int(m.groups),
        range(m.drawnTable.map((x) => x * 100), 1) + ' %',
        range(m.holes, 2),
        range(m.lookupNs, 0) + ' ns'
      ])
    )
  )
  body.appendChild(el('p', 'details-note', 'Ranges are over the 3 training seeds (one table per seed).'))

  body.appendChild(el('h4', '', 'Where the table comes from'))
  body.appendChild(
    list([
      'The network is idea 100’s. Its answers were merged per camera region by idea 132: a part is kept if any view of the region needs it.',
      'One table per training seed. This idea (145) only reads the table and times the draw.',
      'The network also exists as an every-frame version (last column of the first table); the table needs no network at run time and is faster.'
    ])
  )

  body.appendChild(el('h4', '', 'What the frame time includes'))
  body.appendChild(list(COUNTED))

  body.appendChild(el('h4', '', 'Limits'))
  body.appendChild(list(CAVEATS))

  body.appendChild(el('h4', '', 'About the 3D scene'))
  body.appendChild(
    list([
      'The mesh is ' + MESH_NAME + ' of the run (' + int(info.triCount) + ' triangles in ' + int(info.total) + ' parts). The table is the one of seed ' + TABLE_SEED + '.',
      'The run recorded ' + info.dirCount + ' camera directions above this mesh (3 distances each; the page uses the nearest distance). They use ' + info.rowCount + ' different rows. Row numbers are this page’s own.',
      'Between recorded directions the page takes the row of the nearest one.',
      'Orange parts (whole mesh mode) are the parts the run’s live GPU test, one box per part, found hidden for that view.',
      'The camera marker is drawn close to the mesh; the real cameras were 7.9 to 31.8 mesh units away.'
    ])
  )

  body.appendChild(el('h4', '', 'Sources'))
  const src = el('dl', 'sources')
  for (const [name, path] of SOURCES) {
    src.appendChild(el('dt', '', name))
    src.appendChild(el('dd', '', path))
  }
  body.appendChild(src)
}

// Wires the static page (index.html) to the scene. `info`: { total, triCount, dirCount, rowCount, kept, headline }.
export function createGuide(handlers, info) {
  const side = byId('side')
  const tourDots = byId('tourDots')
  const tourTitle = byId('tourTitle')
  const tourText = byId('tourText')
  const tourTry = byId('tourTry')
  const backBtn = byId('backBtn')
  const nextBtn = byId('nextBtn')
  const twoPart = byId('twoPart')
  const headline = byId('headline')
  const themeBtn = byId('themeBtn')
  const slider = byId('camSlider')
  const playBtn = byId('playBtn')
  const armOurs = byId('armOurs')
  const armWhole = byId('armWhole')
  const throughBtn = byId('throughBtn')
  const strip = byId('strip')
  const hud = { drawn: byId('hudDrawn'), of: byId('hudOf'), fill: byId('hudFill'), note: byId('hudNote'), row: byId('hudRow') }
  const partLive = byId('partLive')
  const dockHint = byId('dockHint')

  byId('headlineNum').textContent = info.headline
  buildDetails(byId('detailsBody'), info)

  let step = 0
  const dots = STEPS.map((s, i) => {
    const b = el('button', 'tour-dot', String(i + 1))
    b.type = 'button'
    b.title = 'Step ' + (i + 1) + ': ' + s.title
    b.addEventListener('click', () => setStep(i))
    tourDots.appendChild(b)
    return b
  })

  function setStep(i) {
    step = Math.max(0, Math.min(STEPS.length - 1, i))
    const s = STEPS[step]
    tourTitle.textContent = 'Step ' + (step + 1) + ' of ' + STEPS.length + ': ' + s.title
    tourText.textContent = s.text.replace('{headline}', info.headline)
    tourTry.textContent = s.tryIt
    dots.forEach((d, k) => d.classList.toggle('on', k === step))
    backBtn.disabled = step === 0
    const last = step === STEPS.length - 1
    nextBtn.textContent = last ? 'Start again' : 'Next →'
    nextBtn.title = last ? 'Back to the first step of the tour.' : 'Next step of the tour (or the Right arrow key).'
    twoPart.classList.toggle('lit', step === 1)
    headline.classList.toggle('lit', last)
    handlers.onStep(s)
  }

  backBtn.addEventListener('click', () => setStep(step - 1))
  nextBtn.addEventListener('click', () => setStep(step === STEPS.length - 1 ? 0 : step + 1))

  function onKey(event) {
    const tag = event.target && event.target.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
    if (event.key === 'ArrowRight' && step < STEPS.length - 1) setStep(step + 1)
    if (event.key === 'ArrowLeft' && step > 0) setStep(step - 1)
  }
  window.addEventListener('keydown', onKey)

  armOurs.addEventListener('click', () => handlers.onArm('ours'))
  armWhole.addEventListener('click', () => handlers.onArm('whole'))
  throughBtn.addEventListener('click', () => handlers.onThrough(throughBtn.getAttribute('aria-pressed') !== 'true'))
  playBtn.addEventListener('click', () => handlers.onPlay(playBtn.getAttribute('aria-pressed') !== 'true'))
  slider.addEventListener('input', () => handlers.onSlide(Number(slider.value) / Number(slider.max)))
  themeBtn.addEventListener('click', () => handlers.onTheme())

  // One cell per table row; its height shows how many parts the row keeps.
  const cells = info.kept.map((n, r) => {
    const c = el('button', 'strip-cell')
    c.type = 'button'
    c.title = 'Row ' + (r + 1) + ': ' + int(n) + ' of ' + int(info.total) + ' parts. Click to move the camera to its region.'
    c.setAttribute('aria-label', 'Row ' + (r + 1))
    const bar = el('span', 'strip-bar')
    bar.style.height = Math.round((n / info.total) * 100) + '%'
    c.appendChild(bar)
    c.addEventListener('click', () => handlers.onRow(r))
    strip.appendChild(c)
    return c
  })

  // data: { arm, drawn, hidden, row }
  function update(data) {
    const ours = data.arm === 'ours'
    hud.drawn.textContent = int(data.drawn)
    hud.of.textContent = 'of ' + int(info.total) + ' parts drawn'
    hud.fill.style.width = (data.drawn / info.total) * 100 + '%'
    const rowText = 'row ' + (data.row + 1) + ' of ' + info.rowCount
    if (ours) {
      hud.note.textContent = Math.round((1 - data.drawn / info.total) * 100) + ' % of the mesh is left out'
      hud.row.textContent = 'Table ' + rowText
    } else {
      hud.note.textContent = int(data.hidden) + ' of them are hidden from the camera (orange)'
      hud.row.textContent = 'No table used. Ours would read ' + rowText + '.'
    }
    strip.classList.toggle('off', !ours)
    cells.forEach((c, r) => c.classList.toggle('on', r === data.row))
    partLive.textContent = 'Now: ' + rowText + '.'
  }

  function setArm(arm) {
    armOurs.setAttribute('aria-pressed', String(arm === 'ours'))
    armWhole.setAttribute('aria-pressed', String(arm === 'whole'))
  }

  function setThrough(on) {
    throughBtn.setAttribute('aria-pressed', String(on))
    throughBtn.textContent = on ? 'Step back outside' : 'See through the camera'
    dockHint.textContent = on
      ? 'You are the run’s camera. Drag to move it, scroll to zoom.'
      : 'Yellow ball: the run’s camera. Green dots: its region. Drag the scene to look around, scroll to zoom.'
  }

  function setPlay(on) {
    playBtn.setAttribute('aria-pressed', String(on))
    playBtn.textContent = on ? 'Pause' : 'Play'
  }

  function setSlider(t) {
    slider.value = String(Math.round(t * Number(slider.max)))
  }

  function setTheme(name) {
    themeBtn.textContent = name === 'dark' ? 'Light' : 'Dark'
  }

  function dispose() {
    window.removeEventListener('keydown', onKey)
  }

  return { setStep, update, setArm, setThrough, setPlay, setSlider, setTheme, dispose, side }
}
