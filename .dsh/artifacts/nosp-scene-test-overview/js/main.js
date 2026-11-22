import { RUNS, SHADOW, SIZES } from './data.js'

// Babylon.js 8.56.2 (the version the other scene pages use). CDNs are tried in order.
const BABYLON_VERSION = '8.56.2'
const SOURCES = [
  'https://cdn.babylonjs.com/v{v}/babylon.js',
  'https://cdn.jsdelivr.net/npm/babylonjs@{v}/babylon.js',
  'https://unpkg.com/babylonjs@{v}/babylon.js'
]

// Illustration settings. They only drive the drawing in the sketch; every number on the page is recorded.
const SPACING = 3.2
const GRID_COLS = { 10: 5, 40: 8, 160: 16 }
const CAMERA_RADIUS = { 10: 26, 40: 34, 160: 62 }
const HALF_ANGLE = 0.5 // radians, half of the horizontal view angle of the sketch
const SCENE_COLOURS = {
  dark: { clear: '#0b0c10', ground: '#161922', drawn: '#7fb2ff', grey: '#3b4152', wedge: '#ffb84d' },
  light: { clear: '#eef1f6', ground: '#d9deea', drawn: '#2456c4', grey: '#b4bccb', wedge: '#c27a10' }
}

let size = 10
let mode = 'all'
let scene = null
let engine = null
let camera = null
let objects = []
let wedge = null
let materials = null
let lastKey = ''

const $ = (id) => document.getElementById(id)

// ---------- theme ----------
function currentTheme() {
  const set = document.documentElement.dataset.theme
  if (set === 'light' || set === 'dark') return set
  return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

function setupTheme() {
  const btn = $('themeBtn')
  const stored = (() => {
    try {
      const v = window.localStorage.getItem('nosp-theme')
      return v === 'light' || v === 'dark' ? v : null
    } catch (e) {
      return null
    }
  })()
  // Resolve the system preference once, so the shared css (which reads data-theme) and the scene agree.
  document.documentElement.dataset.theme = stored || currentTheme()
  const label = () => (currentTheme() === 'dark' ? 'Light' : 'Dark')
  btn.textContent = label()
  btn.addEventListener('click', () => {
    const next = currentTheme() === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try {
      window.localStorage.setItem('nosp-theme', next)
    } catch (e) {
      // Storage blocked: the theme still applies for this view.
    }
    btn.textContent = label()
    applySceneColours()
  })
}

// ---------- Babylon ----------
function inject(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src
    s.async = true
    s.onload = () => (window.BABYLON ? resolve(src) : reject(new Error(src + ' loaded but BABYLON is undefined')))
    s.onerror = () => reject(new Error('could not load ' + src))
    document.head.appendChild(s)
  })
}

async function loadBabylon() {
  if (window.BABYLON) return
  const failures = []
  for (const template of SOURCES) {
    try {
      await inject(template.replace('{v}', BABYLON_VERSION))
      return
    } catch (error) {
      failures.push(error.message)
    }
  }
  throw new Error('Babylon.js could not be loaded: ' + failures.join(' | '))
}

function colour3(hex) {
  return BABYLON.Color3.FromHexString(hex)
}

function applySceneColours() {
  if (!scene) return
  const c = SCENE_COLOURS[currentTheme()]
  scene.clearColor = BABYLON.Color4.FromHexString(c.clear + 'ff')
  materials.drawn.diffuseColor = colour3(c.drawn)
  materials.grey.diffuseColor = colour3(c.grey)
  materials.ground.diffuseColor = colour3(c.ground)
  materials.wedge.diffuseColor = colour3(c.wedge)
  if (wedge) wedge.color = colour3(c.wedge)
}

function makeMaterials() {
  const c = SCENE_COLOURS[currentTheme()]
  const mk = (name, hex) => {
    const m = new BABYLON.StandardMaterial(name, scene)
    m.diffuseColor = colour3(hex)
    m.specularColor = new BABYLON.Color3(0.05, 0.05, 0.05)
    return m
  }
  materials = {
    drawn: mk('drawn', c.drawn),
    grey: mk('grey', c.grey),
    ground: mk('ground', c.ground),
    wedge: mk('wedge', c.wedge)
  }
}

async function initScene(canvas) {
  await loadBabylon()
  engine = new BABYLON.Engine(canvas, true, { preserveDrawingBuffer: false, stencil: true })
  scene = new BABYLON.Scene(engine)
  scene.clearColor = BABYLON.Color4.FromHexString(SCENE_COLOURS[currentTheme()].clear + 'ff')

  camera = new BABYLON.ArcRotateCamera('cam', -Math.PI / 2, 1.0, CAMERA_RADIUS[10], new BABYLON.Vector3(0, 1, 0), scene)
  camera.lowerBetaLimit = 0.25
  camera.upperBetaLimit = 1.45
  camera.lowerRadiusLimit = 10
  camera.upperRadiusLimit = 90
  camera.attachControl(canvas, true)

  const light = new BABYLON.HemisphericLight('sun', new BABYLON.Vector3(0.3, 1, 0.2), scene)
  light.intensity = 0.95

  makeMaterials()
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 90, height: 90 }, scene)
  ground.material = materials.ground

  wedge = BABYLON.MeshBuilder.CreateLines('wedge', {
    points: [new BABYLON.Vector3(0, 0.3, 0), new BABYLON.Vector3(1, 0.3, 0), new BABYLON.Vector3(2, 0.3, 0), new BABYLON.Vector3(0, 0.3, 0)],
    updatable: true
  }, scene)
  wedge.color = colour3(SCENE_COLOURS[currentTheme()].wedge)
  wedge.isPickable = false

  scene.onBeforeRenderObservable.add(onFrame)
  buildGrid()
  engine.runRenderLoop(() => scene.render())
  window.addEventListener('resize', () => engine.resize())
}

// The object grid: one box per object, heights taken from a fixed pattern (no random numbers).
function buildGrid() {
  for (const o of objects) o.dispose()
  objects = []
  const cols = GRID_COLS[size]
  const rows = size / cols
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const h = 1.2 + ((r * 7 + c * 5) % 5) * 0.7
      const box = BABYLON.MeshBuilder.CreateBox('o' + objects.length, { width: 1.7, depth: 1.7, height: h }, scene)
      box.position.x = (c - (cols - 1) / 2) * SPACING
      box.position.z = (r - (rows - 1) / 2) * SPACING
      box.position.y = h / 2
      box.material = materials.drawn
      objects.push(box)
    }
  }
  camera.radius = CAMERA_RADIUS[size]
  lastKey = ''
}

function rotateY(v, angle) {
  const cos = Math.cos(angle)
  const sin = Math.sin(angle)
  return new BABYLON.Vector3(v.x * cos + v.z * sin, 0, -v.x * sin + v.z * cos)
}

// Per frame: which boxes the view keeps (horizontal angle and distance test in the sketch), and the view wedge.
function onFrame() {
  if (!camera || objects.length === 0) return
  const P = camera.position
  const T = camera.target
  const key = [P.x, P.z, camera.alpha, camera.beta, camera.radius, mode, size].map((x) => (typeof x === 'number' ? x.toFixed(3) : x)).join('|')
  if (key === lastKey) return
  lastKey = key

  const forward = new BABYLON.Vector3(T.x - P.x, 0, T.z - P.z)
  const far = camera.radius * 1.1
  if (forward.length() < 1e-6) return
  forward.normalize()
  const cosHalf = Math.cos(HALF_ANGLE)
  let drawn = 0
  for (const box of objects) {
    let inside = true
    if (mode === 'frustum') {
      const vx = box.position.x - P.x
      const vz = box.position.z - P.z
      const d = Math.hypot(vx, vz)
      inside = d <= far && d > 1e-6 && (vx * forward.x + vz * forward.z) / d >= cosHalf
    }
    if (inside) drawn++
    box.material = mode === 'all' || inside ? materials.drawn : materials.grey
  }

  const left = rotateY(forward, HALF_ANGLE).scale(far)
  const right = rotateY(forward, -HALF_ANGLE).scale(far)
  const a = new BABYLON.Vector3(P.x + left.x, 0.3, P.z + left.z)
  const b = new BABYLON.Vector3(P.x + right.x, 0.3, P.z + right.z)
  const p = new BABYLON.Vector3(P.x, 0.3, P.z)
  wedge = BABYLON.MeshBuilder.CreateLines('wedge', { points: [a, p, b, a], instance: wedge })
  wedge.isPickable = false
  wedge.color = colour3(SCENE_COLOURS[currentTheme()].wedge)
  wedge.setEnabled(mode === 'frustum')

  const total = objects.length
  const shown = mode === 'all' ? total : drawn
  $('hudDrawn').textContent = String(shown)
  $('hudTotal').textContent = String(total)
  document.querySelector('.hud-grey').hidden = mode === 'all'

  // Keep the turn slider in step with a drag of the scene.
  const deg = ((camera.alpha * 180) / Math.PI) % 360
  const norm = Math.round(deg < 0 ? deg + 360 : deg)
  const slider = $('turn')
  if (Math.abs(Number(slider.value) - norm) > 1 && Math.abs(Number(slider.value) - norm) < 359) slider.value = String(norm)
}

// ---------- bars ----------
function pct(us, ref) {
  return Math.round((us / ref) * 100)
}

function barRow({ label, run, us, ref, scale, cls, card, ref100 }) {
  const p = pct(us, ref)
  const width = Math.min((p / scale) * 100, 100)
  const refLeft = (100 / scale) * 100
  const row = document.createElement('button')
  row.type = 'button'
  row.className = 'bar-row'
  row.dataset.card = card
  row.title = 'Highlight the card: ' + label
  row.innerHTML =
    '<span class="bar-label">' + label + (run ? ' <span class="bar-run">' + run + '</span>' : '') + '</span>' +
    '<span class="bar-value">' + (ref100 ? '100 %' : p + ' %') + ' <span class="bar-us">(' + Math.round(us) + ' µs)</span></span>' +
    '<span class="bar-track" aria-hidden="true">' +
    '<span class="bar-fill ' + cls + '" style="width:' + width.toFixed(1) + '%"></span>' +
    '<span class="bar-ref" style="left:' + refLeft.toFixed(2) + '%"></span>' +
    '</span>'
  row.addEventListener('click', () => highlightCard(card))
  return row
}

function renderBars() {
  const i = SIZES.indexOf(size)
  const f = $('frameBars')
  f.innerHTML = ''
  const r171 = RUNS.r171
  const r168 = RUNS.r168
  const r174 = RUNS.r174
  const caches = [
    { name: 'v3', us: r171.v3[i] },
    { name: 'v2', us: r171.v2[i] },
    { name: 'onion4', us: r171.onion4[i] }
  ].sort((a, b) => a.us - b.us)[0]
  const rows = [
    { label: 'Draw everything', run: 'run 171', us: r171.draw[i], ref: r171.frustum[i], scale: 240, cls: 'b', card: 'card-166' },
    { label: 'Frustum culling (the baseline)', run: 'run 171', us: r171.frustum[i], ref: r171.frustum[i], scale: 240, cls: 'b', card: 'card-166', ref100: true },
    { label: 'Visibility caches, fastest arm (' + caches.name + ')', run: 'idea 171', us: caches.us, ref: r171.frustum[i], scale: 240, cls: 'a', card: 'card-171' },
    { label: 'Stored table, one arm (t145)', run: 'idea 168', us: r168.t145[i], ref: r168.frustum[i], scale: 240, cls: 'a', card: 'card-168' },
    { label: 'Table with bins on the processor (failed)', run: 'idea 168', us: r168.t147[i], ref: r168.frustum[i], scale: 240, cls: 'c', card: 'card-168f' },
    { label: 'Table with bins in one GPU pass', run: 'idea 174', us: r174.gpu[i], ref: r174.frustum[i], scale: 240, cls: 'a', card: 'card-174' }
  ]
  for (const r of rows) f.appendChild(barRow(r))
  f.appendChild(note('Each percentage is of that run\'s own frustum culling. The 100 % line marks it.'))

  const s = $('shadowBars')
  s.innerHTML = ''
  const sRows = [
    { label: 'Draw all shadow casters', us: SHADOW.all[i], ref: SHADOW.all[i], scale: 130, cls: 'b', card: 'card-169', ref100: true },
    { label: 'Tuned per-group test', us: SHADOW.tuned[i], ref: SHADOW.all[i], scale: 130, cls: 'c', card: 'card-169' },
    { label: 'Stored table, fixed sun', us: SHADOW.table[i], ref: SHADOW.all[i], scale: 130, cls: 'a', card: 'card-169' }
  ]
  for (const r of sRows) s.appendChild(barRow(r))
  s.appendChild(note('Shorter is faster. The 100 % line is drawing all shadow casters.'))
}

function note(text) {
  const p = document.createElement('p')
  p.className = 'note'
  p.style.margin = '4px 0 0'
  p.textContent = text
  return p
}

function highlightCard(id) {
  document.querySelectorAll('.card.hl').forEach((el) => el.classList.remove('hl'))
  const el = document.getElementById(id)
  if (!el) return
  el.classList.add('hl')
  el.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
}

// ---------- controls ----------
function setSize(n) {
  size = n
  for (const b of document.querySelectorAll('[data-size]')) b.setAttribute('aria-pressed', String(Number(b.dataset.size) === n))
  $('hudTotal').textContent = String(n)
  renderBars()
  if (scene) buildGrid()
}

function setMode(m) {
  mode = m
  for (const b of document.querySelectorAll('[data-mode]')) b.setAttribute('aria-pressed', String(b.dataset.mode === m))
  lastKey = ''
}

function setupControls() {
  for (const b of document.querySelectorAll('[data-size]')) b.addEventListener('click', () => setSize(Number(b.dataset.size)))
  for (const b of document.querySelectorAll('[data-mode]')) b.addEventListener('click', () => setMode(b.dataset.mode))
  $('turn').addEventListener('input', (e) => {
    if (camera) camera.alpha = (Number(e.target.value) * Math.PI) / 180
  })
  $('hudTotal').textContent = String(size)
}

// ---------- start ----------
setupTheme()
setupControls()
renderBars()

const canvas = $('renderCanvas')
initScene(canvas).catch((error) => {
  console.warn('[overview] scene could not start: ' + error.message)
  const hud = document.querySelector('.hud')
  if (hud) hud.innerHTML = '<span>The 3D sketch could not load. The bars and cards still work.</span>'
})
