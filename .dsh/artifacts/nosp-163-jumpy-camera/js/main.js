import { CONFIG, STEPS, SPEEDS, JUMPS, JUMP_LABEL, SIZES, SIZE_LABEL, NET_RUN_US, palette } from './config.js'
import { RECORDED } from './results.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'

// ---------- small helpers ----------

function $(id) {
  return document.getElementById(id)
}

function setText(id, value) {
  const node = $(id)
  const text = String(value)
  if (node && node.textContent !== text) node.textContent = text
}

// The recorded setting keys: s<speed>_n<jump> or s<speed>_nNone.
function settingKey(speed, jump) {
  return 's' + String(speed) + '_n' + (jump ? String(jump) : 'None')
}

function rowFor(speed, jump, tier) {
  return RECORDED.rows.find((r) => r.setting === settingKey(speed, jump) && r.tier === tier) || null
}

function fmtGain(g) {
  const r = Math.round(g)
  return r >= 0 ? r + ' % faster' : -r + ' % slower'
}

function fmtRange(lo, hi) {
  return 'range ' + Math.round(Math.min(lo, hi)) + ' to ' + Math.round(Math.max(lo, hi)) + ' %'
}

function fmtBE(x) {
  return x.toFixed(2)
}

// Angle difference in degrees, 0 to 180.
function angDiff(a, b) {
  const d = (((a - b) % 360) + 540) % 360 - 180
  return Math.abs(d)
}

// Seeded random numbers (mulberry32), so a jump sequence is the same on every load.
function makeRng(seed) {
  let s = seed >>> 0
  return function () {
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const rng = makeRng(1337)
const RING_HEIGHTS = [0.45, 1.2, 1.95]
const COLUMNS = 16
const PART_RADIUS = 1.7
const ORBIT_Y = CONFIG.orbitHeight
// The zone and its marker float a little above the camera's path, so they never pass through the lens.
const ZONE_Y = CONFIG.orbitHeight + 1.0
const LOOK_Y = 1.2

// ---------- page state ----------

const state = {
  speedIdx: 0,
  jumpIdx: 0,
  sizeIdx: 0,
  mode: 'cache',
  play: true,
  step: 0,
  started: false,
  frame: 0,
  phi: 0,
  anchor: null,
  misses: 0,
  lastOutcome: '-',
  flashKind: null,
  flashUntil: 0,
  dirtyZone: true,
  partsSkipped: 0,
  partsDrawn: 0,
  theme: 'dark'
}

// Set by the scene once it exists; the page works without it (the numbers and the meter still show).
let scene3d = null

// ---------- meter and text (from the recorded runs) ----------

function breakEven(tier) {
  return RECORDED.breakeven[tier]
}

function updateMeter() {
  const speed = SPEEDS[state.speedIdx]
  const jump = JUMPS[state.jumpIdx]
  const tier = SIZES[state.sizeIdx]
  const row = rowFor(speed, jump, tier)
  const sizeText = SIZE_LABEL[state.sizeIdx]
  const jumpText = JUMP_LABEL[state.jumpIdx].toLowerCase()
  const conditions = speed + ' degrees per frame, ' + jumpText + ', ' + sizeText

  if (!row) {
    setText('meterV3Val', '-')
    setText('meterV2Val', '-')
    setBar('meterV3', 0)
    setBar('meterV2', 0)
    setText('meterNote', 'Not measured: ' + conditions + ' was not one of the recorded runs. Only the combinations in the details were run.')
    return
  }

  const v3cost = 100 - row.v3[0]
  const v2cost = 100 - row.v2[0]
  setBar('meterV3', v3cost)
  setBar('meterV2', v2cost)
  setText('meterV3Val', Math.round(v3cost) + ' %')
  setText('meterV2Val', Math.round(v2cost) + ' %')
  setText(
    'meterNote',
    'Table: ' + fmtGain(row.v3[0]) + ' (' + fmtRange(row.v3[1], row.v3[2]) + '). Onion: ' +
      fmtGain(row.v2[0]) + ' (' + fmtRange(row.v2[1], row.v2[2]) + '). Recorded for ' + conditions +
      '. The meter uses the recorded gains; the time of one hit and one miss was not recorded on its own.'
  )
}

// The bar scale runs from 0 to 150 % of the whole-mesh cost; 100 % is the mark for no cache.
function setBar(id, costPct) {
  const node = $(id)
  if (!node) return
  const width = Math.max(0, Math.min(150, costPct)) / 150 * 100
  node.style.width = width.toFixed(1) + '%'
}

function updateSpeedText() {
  const speed = SPEEDS[state.speedIdx]
  const tier = SIZES[state.sizeIdx]
  const be = breakEven(tier)
  setText(
    'speedText',
    'Turn ' + speed + ' degrees per frame. For ' + SIZE_LABEL[state.sizeIdx] + ' the table costs as much as the whole mesh above ' +
      fmtBE(be.v3) + ' degrees per frame, the onion cache above ' + fmtBE(be.v2) + ' (no jumps, recorded).'
  )
}

function positionTicks() {
  // Slider track runs on a log scale: 0.125 at the left end, 2 at the right end.
  const posOf = (v) => ((Math.log2(v) + 3) / 4) * 100
  const be = breakEven(SIZES[state.sizeIdx])
  const t3 = $('tickV3')
  const t2 = $('tickV2')
  if (t3) t3.style.left = posOf(be.v3).toFixed(2) + '%'
  if (t2) t2.style.left = posOf(be.v2).toFixed(2) + '%'
}

function syncControls() {
  const slider = $('speedSlider')
  if (slider) slider.value = String(state.speedIdx * 500)
  document.querySelectorAll('[data-jump]').forEach((b) => b.setAttribute('aria-pressed', String(JUMPS[state.jumpIdx] === Number(b.dataset.jump))))
  document.querySelectorAll('[data-size]').forEach((b) => b.setAttribute('aria-pressed', String(SIZES[state.sizeIdx] === b.dataset.size)))
  document.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-pressed', String(state.mode === b.dataset.mode)))
  const play = $('playBtn')
  if (play) {
    play.textContent = state.play ? 'Pause' : 'Play'
    play.setAttribute('aria-pressed', String(state.play))
  }
  updateSpeedText()
  positionTicks()
  updateMeter()
}

function setStep(index) {
  state.step = Math.max(0, Math.min(STEPS.length - 1, index))
  const s = STEPS[state.step]
  state.speedIdx = SPEEDS.indexOf(s.speed)
  state.jumpIdx = JUMPS.indexOf(s.jump)
  state.sizeIdx = SIZES.indexOf(s.size)
  setText('stepTitle', s.title)
  setText('stepText', s.text)
  document.querySelectorAll('.tour-dot').forEach((d, i) => d.classList.toggle('on', i === state.step))
  $('backBtn').disabled = state.step === 0
  $('nextBtn').disabled = state.step === STEPS.length - 1
  syncControls()
}

function restart() {
  state.frame = 0
  state.phi = 0
  state.anchor = null
  state.misses = 0
  state.started = false
  state.lastOutcome = '-'
  state.dirtyZone = true
}

// ---------- headlines and details (all from the recorded runs) ----------

function renderHeadlines() {
  const be = breakEven('T100k')
  const slow = rowFor(0.125, 0, 'T100k')
  const fast = rowFor(2, 0, 'T100k')
  const far = rowFor(2, 0, 'T500k')
  const cards = [
    {
      num: be.v3.toFixed(2),
      text: 'degrees per frame: the table costs as much as the whole mesh above this turn, for 100k triangles (no jumps).',
      extra: '250k: ' + breakEven('T250k').v3.toFixed(2) + ', 500k: ' + breakEven('T500k').v3.toFixed(2) + ' degrees per frame.'
    },
    {
      num: Math.round(slow.v3[0]) + ' %',
      text: 'faster with the table at a slow turn (0.125 degrees per frame), 100k triangles, no jumps.',
      extra: fmtRange(slow.v3[1], slow.v3[2]) + '.'
    },
    {
      num: Math.round(-fast.v3[0]) + ' %',
      text: 'slower with the table at 2 degrees per frame, 100k triangles, no jumps. At 500k the same turn is ' + Math.round(-far.v3[0]) + ' % slower.',
      extra: fmtRange(fast.v3[1], fast.v3[2]) + '.'
    }
  ]
  const box = $('headlines')
  box.innerHTML = ''
  cards.forEach((c, i) => {
    const card = document.createElement('div')
    card.className = 'headline-card'
    const num = document.createElement('div')
    num.className = 'headline-num'
    num.textContent = c.num
    const text = document.createElement('div')
    text.className = 'headline-text'
    text.textContent = c.text
    const extra = document.createElement('div')
    extra.className = 'headline-extra'
    extra.textContent = c.extra
    card.append(num, text, extra)
    if (i === 0) card.classList.add('first')
    box.appendChild(card)
  })
}

function el(tag, attrs, text) {
  const node = document.createElement(tag)
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k])
  if (text !== undefined) node.textContent = text
  return node
}

function table(headers, rows) {
  const wrap = el('div', { class: 'tbl-wrap' })
  const t = el('table', { class: 'tbl' })
  const thead = el('thead')
  const hr = el('tr')
  headers.forEach((h) => hr.appendChild(el('th', { scope: 'col' }, h)))
  thead.appendChild(hr)
  t.appendChild(thead)
  const tbody = el('tbody')
  rows.forEach((r) => {
    const tr = el('tr')
    r.forEach((c) => tr.appendChild(el('td', null, c)))
    tbody.appendChild(tr)
  })
  t.appendChild(tbody)
  wrap.appendChild(t)
  return wrap
}

function para(cls, text) {
  return el('p', { class: cls }, text)
}

function renderDetails() {
  const body = $('detailsBody')
  body.innerHTML = ''

  body.appendChild(el('h4', null, 'The recorded gains against the whole mesh'))
  body.appendChild(para('details-lead', 'Gain = % faster than the whole mesh (negative = slower). Range = 95 % bootstrap range over the held-out views. Hit rate = share of frames answered from the stored table.'))
  const labelSetting = (s) => {
    const speed = s.split('_')[0].slice(1)
    const j = s.split('_')[1]
    return speed + ' deg/frame, ' + (j === 'nNone' ? 'no jumps' : 'jump every ' + j.slice(1) + ' frames')
  }
  const rows = RECORDED.rows.map((r) => [
    labelSetting(r.setting),
    r.tier.replace('T', '') + 'k',
    Math.round(r.v2[0]) + ' % (' + Math.round(r.v2[1]) + ' to ' + Math.round(r.v2[2]) + ')',
    Math.round(r.v3[0]) + ' % (' + Math.round(r.v3[1]) + ' to ' + Math.round(r.v3[2]) + ')',
    r.v3Hit + ' %'
  ])
  body.appendChild(table(['Turn and jumps', 'Size', 'Onion (V2)', 'Table (V3)', 'Table hits'], rows))

  body.appendChild(el('h4', null, 'Break-even turn speed'))
  body.appendChild(para('details-lead', 'The turn speed (degrees per frame, no jumps) at which the cache costs as much as the whole mesh. Found by interpolation in log scale between the measured speeds 0.125, 0.5 and 2, so the values are estimates between those points.'))
  const be = ['T100k', 'T250k', 'T500k'].map((t) => {
    const us = Object.keys(RECORDED.wholeUsPerMesh)
      .filter((k) => k.startsWith(t + '_'))
      .map((k) => RECORDED.wholeUsPerMesh[k])
    const lo = Math.min(...us)
    const hi = Math.max(...us)
    return [
      t.replace('T', '') + ' triangles',
      breakEven(t).v3.toFixed(2),
      breakEven(t).v2.toFixed(2),
      lo.toFixed(1) + ' to ' + hi.toFixed(1)
    ]
  })
  body.appendChild(table(['Size', 'Table (V3)', 'Onion (V2)', 'Whole mesh, microseconds per frame'], be))

  body.appendChild(el('h4', null, 'What a frame\'s cost includes'))
  const list = el('ul', { class: 'plain-list' })
  body.appendChild(list)
  ;[
    'Every cost of the method sits inside the frame time: the network runs, the cache lookups and their upkeep, the GL submit, and the host decision time. The whole mesh is timed the same way.',
    'The network runs on the graphics card (RTX 3080 laptop). No network work runs on the CPU.',
    'One network run costs about ' + NET_RUN_US + ' microseconds (main-session note, owner_decisions item 143 (d); not a field of the run summary).',
    'Timing: GPU timer queries over 64-frame cycles, 5 warm-up rounds and 20 timed rounds, the order of the arms shuffled in each round. Machine: Ryzen 9 5900HS, 31 GB, Windows 11.'
  ].forEach((t) => list.appendChild(el('li', null, t)))

  body.appendChild(el('h4', null, 'Limits'))
  const lim = el('ul', { class: 'plain-list' })
  ;[
    'The camera paths are synthetic: a constant turn, with random jumps. They say how the caches behave under such motion, not how real players move.',
    'One seed (1337) in the recorded run; 108 held-out views per mesh; three meshes per size tier. The A/A control is steady (within 0.14 % of 1 at every tier).',
    'The run took 193 minutes against an estimate of 129, over the 3-hour limit by 13 minutes; it was not stopped and the overrun is recorded.',
    'The pre-check by simulation predicted higher gains than the run measured (for example 42 % to 50 % for the table at a slow turn, against 31 % to 46 % here).',
    'This is a measurement only: no pass or fail on the caches. The gate only says the timing is usable.',
    'The 3D scene is an illustration. Its zone is drawn wider than the real one, and its hits and misses are not the recorded ones.'
  ].forEach((t) => lim.appendChild(el('li', null, t)))
  body.appendChild(lim)

  body.appendChild(el('h4', null, 'Sources'))
  const src = el('dl', { class: 'sources' })
  ;[
    ['Run summary', 'playground/_output/163_gpu_visibility_jumpy_camera/full/07_summary/gate_summary.md, 06_score/scores.json, verdict.json'],
    ['Idea', 'playground/163_gpu_visibility_jumpy_camera/README.md; doc/ideas/catalog.json (gate_note)'],
    ['Decisions', '.ignore/owner_decisions.md, items 147 and 148 (break-even values and the reading)']
  ].forEach(([k, v]) => {
    src.appendChild(el('dt', null, k))
    src.appendChild(el('dd', null, v))
  })
  body.appendChild(src)
}

// ---------- the 3D scene ----------

async function startScene() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene163] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  console.info('[scene163] engine: ' + kind)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.FreeCamera('camera', new BABYLON.Vector3(0, ORBIT_Y, -CONFIG.orbitRadius), scene)
  camera.minZ = 0.1
  camera.maxZ = 200
  camera.fov = CONFIG.fov
  camera.inputs.clear()

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0.2, 1, -0.3), scene)
  fill.intensity = 0.95
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, 0.6), scene)
  sun.intensity = 0.45

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 60, height: 60 }, scene)
  ground.position.y = -0.05
  ground.material = groundMat
  ground.isPickable = false

  const matDrawn = new BABYLON.StandardMaterial('matDrawn', scene)
  matDrawn.specularColor = new BABYLON.Color3(0, 0, 0)
  const matSkip = new BABYLON.StandardMaterial('matSkip', scene)
  matSkip.specularColor = new BABYLON.Color3(0, 0, 0)
  matSkip.alpha = 0.28

  const pathMat = new BABYLON.StandardMaterial('pathMat', scene)
  pathMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const zoneMat = new BABYLON.StandardMaterial('zoneMat', scene)
  zoneMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const anchorMat = new BABYLON.StandardMaterial('anchorMat', scene)
  anchorMat.specularColor = new BABYLON.Color3(0, 0, 0)

  // The object: 3 rings of 16 boxes around the centre.
  const parts = []
  for (let r = 0; r < RING_HEIGHTS.length; r++) {
    for (let c = 0; c < COLUMNS; c++) {
      const angle = (c * 360) / COLUMNS
      const box = BABYLON.MeshBuilder.CreateBox('part' + parts.length, { size: CONFIG.partSize }, scene)
      const a = (angle * Math.PI) / 180
      box.position = new BABYLON.Vector3(PART_RADIUS * Math.cos(a), RING_HEIGHTS[r], PART_RADIUS * Math.sin(a))
      box.material = matDrawn
      box.isPickable = false
      parts.push({ mesh: box, angle, skip: false })
    }
  }

  // The camera's path: a faint full circle on the ground.
  const circle = []
  for (let i = 0; i <= 72; i++) circle.push(polar(i * 5, CONFIG.orbitRadius, 0))
  const pathTube = BABYLON.MeshBuilder.CreateTube('pathTube', { path: circle, radius: 0.03, tessellation: 8 }, scene)
  pathTube.material = pathMat
  pathTube.isPickable = false

  const anchorMesh = BABYLON.MeshBuilder.CreateSphere('anchor', { diameter: 0.34, segments: 10 }, scene)
  anchorMesh.material = anchorMat
  anchorMesh.isPickable = false
  anchorMesh.setEnabled(false)

  let zoneMesh = null
  function rebuildZone() {
    if (zoneMesh) zoneMesh.dispose()
    zoneMesh = null
    if (state.anchor === null || state.mode !== 'cache') {
      anchorMesh.setEnabled(false)
      return
    }
    const pts = []
    for (let i = 0; i <= 16; i++) {
      const d = state.anchor - CONFIG.zoneHalfDeg + (2 * CONFIG.zoneHalfDeg * i) / 16
      pts.push(polar(d, CONFIG.orbitRadius, ZONE_Y))
    }
    zoneMesh = BABYLON.MeshBuilder.CreateTube('zone', { path: pts, radius: 0.1, tessellation: 10 }, scene)
    zoneMesh.material = zoneMat
    zoneMesh.isPickable = false
    anchorMesh.position = polar(state.anchor, CONFIG.orbitRadius, ZONE_Y)
    anchorMesh.setEnabled(true)
  }

  function applyColors(name) {
    const pal = palette(name)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const set = (mat, hex, emit) => {
      const c = BABYLON.Color3.FromHexString(hex)
      mat.diffuseColor = c
      mat.emissiveColor = c.scale(emit)
    }
    set(matDrawn, pal.drawn, 0.12)
    set(matSkip, pal.skip, 0.25)
    set(pathMat, pal.ground, 1.6)
    set(zoneMat, pal.zone, 0.3)
    set(anchorMat, pal.anchor, 0.2)
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
  }

  // One frame: move the camera (when playing), decide hit or miss, draw the parts, flash, count.
  function tick(now) {
    const speed = SPEEDS[state.speedIdx]
    const jump = JUMPS[state.jumpIdx]
    if (state.started && state.play) {
      state.frame += 1
      state.phi = (state.phi + speed) % 360
      if (jump && state.frame % jump === 0) state.phi = rng() * 360
    }
    state.started = true

    let outcome
    if (state.mode === 'all') {
      outcome = 'none'
      if (state.anchor !== null) {
        state.anchor = null
        state.dirtyZone = true
      }
    } else if (state.anchor !== null && angDiff(state.phi, state.anchor) <= CONFIG.zoneHalfDeg) {
      outcome = 'hit'
    } else {
      outcome = 'miss'
      state.anchor = state.phi
      state.misses += 1
      state.dirtyZone = true
      state.flashKind = 'miss'
      state.flashUntil = now + 450
    }
    if (outcome === 'hit') {
      state.flashKind = 'hit'
      state.flashUntil = now + 160
    }
    state.lastOutcome = outcome

    if (state.dirtyZone) {
      rebuildZone()
      state.dirtyZone = false
    }

    // Camera and markers.
    const eye = polar(state.phi, CONFIG.orbitRadius, ORBIT_Y)
    camera.position = eye
    camera.setTarget(new BABYLON.Vector3(0, LOOK_Y, 0))

    // Parts: on a hit, the parts the stored answer says are hidden (the back half, seen from the anchor) are skipped.
    let skipped = 0
    for (const p of parts) {
      const hide = outcome === 'hit' && Math.cos(((p.angle - state.anchor) * Math.PI) / 180) < 0
      if (hide !== p.skip) {
        p.skip = hide
        p.mesh.material = hide ? matSkip : matDrawn
      }
      if (hide) skipped += 1
    }
    state.partsSkipped = skipped
    state.partsDrawn = parts.length - skipped

    // Flash the zone: green on a hit, red on a miss.
    if (zoneMesh) {
      const flashing = now < state.flashUntil
      if (flashing && state.flashKind === 'miss') {
        zoneMat.emissiveColor = BABYLON.Color3.FromHexString(palette(state.theme).miss).scale(0.9)
      } else {
        const pal = palette(state.theme)
        zoneMat.emissiveColor = BABYLON.Color3.FromHexString(pal.zone).scale(flashing ? 0.9 : 0.3)
      }
    }
    updateHud()
  }

  function updateHud() {
    const outcome = state.lastOutcome
    const names = { hit: 'hit: the stored answer is reused', miss: 'miss: network runs again', none: 'no cache: everything drawn', '-': 'starting' }
    setText('hudFrame', names[outcome] || outcome)
    setText('hudDrawn', state.partsDrawn)
    setText('hudParts', parts.length)
    setText('hudSkipped', state.partsSkipped)
    setText('hudRuns', state.mode === 'all' ? '-' : state.misses)
  }

  // Colours follow the theme; set once now and again on every switch.
  scene3d = {
    setTheme(name) {
      applyColors(name)
    }
  }
  applyColors(state.theme)

  // Keep the drawing size in step with the stage.
  const observer = new ResizeObserver(() => engine.resize())
  observer.observe($('stage'))

  engine.runRenderLoop(() => {
    tick(performance.now())
    scene.render()
  })
  window.addEventListener('beforeunload', () => {
    observer.disconnect()
    engine.stopRenderLoop()
    engine.dispose()
  })
}

function polar(deg, r, y) {
  const a = (deg * Math.PI) / 180
  return new BABYLON.Vector3(r * Math.cos(a), y, r * Math.sin(a))
}

function fail(message) {
  const box = $('stage')
  const note = el('div', { class: 'scene-error' }, message)
  box.appendChild(note)
}

// ---------- controls ----------

function setTheme(name, remember = true) {
  state.theme = name
  applyTheme(name)
  if (remember) storeTheme(name)
  $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
  if (scene3d) scene3d.setTheme(name)
}

function wireControls() {
  $('speedSlider').addEventListener('input', (e) => {
    state.speedIdx = Math.round(Number(e.target.value) / 500)
    syncControls()
  })
  document.querySelectorAll('[data-jump]').forEach((b) =>
    b.addEventListener('click', () => {
      state.jumpIdx = JUMPS.indexOf(Number(b.dataset.jump))
      syncControls()
    })
  )
  document.querySelectorAll('[data-size]').forEach((b) =>
    b.addEventListener('click', () => {
      state.sizeIdx = SIZES.indexOf(b.dataset.size)
      syncControls()
    })
  )
  document.querySelectorAll('[data-mode]').forEach((b) =>
    b.addEventListener('click', () => {
      state.mode = b.dataset.mode
      state.dirtyZone = true
      if (state.mode === 'all') state.anchor = null
      syncControls()
    })
  )
  $('playBtn').addEventListener('click', () => {
    state.play = !state.play
    syncControls()
  })
  $('restartBtn').addEventListener('click', () => {
    restart()
    syncControls()
  })
  $('backBtn').addEventListener('click', () => setStep(state.step - 1))
  $('nextBtn').addEventListener('click', () => setStep(state.step + 1))
  $('themeBtn').addEventListener('click', () => setTheme(state.theme === 'dark' ? 'light' : 'dark'))
}

// ---------- start ----------

function init() {
  state.theme = initialTheme()
  applyTheme(state.theme)
  $('themeBtn').textContent = state.theme === 'dark' ? 'Light' : 'Dark'
  renderHeadlines()
  renderDetails()
  wireControls()
  setBar('meterNone', 100)
  setStep(0)
  // The text and meter work without the scene; a failure to load Babylon is shown in the stage.
  startScene().catch((error) => {
    console.warn('[scene163] ' + error.message)
    fail('The 3D scene could not start (' + error.message + '). The numbers and the meter still work.')
  })
}

init()
