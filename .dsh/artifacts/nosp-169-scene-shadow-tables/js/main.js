import { CONFIG, CAMERA_RADIUS, STEPS, palette } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import * as T from './table.js'
import { renderHeadlines, renderDetails } from './results.js'

const MODE_OF_STEP = STEPS.map((s) => s.mode)
const CAP_PARTS = T.LAYOUT[160][0] * T.LAYOUT[160][1] * T.PARTS

function $(id) {
  return document.getElementById(id)
}

function setText(id, value) {
  const node = $(id)
  if (node && node.textContent !== String(value)) node.textContent = String(value)
}

function fail(message) {
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  $('stage').appendChild(note)
}

// Writes one part as an identity matrix moved to (x, y, z). Babylon reads the translation at 12 to 14.
function putPart(buf, at, x, y, z) {
  buf.fill(0, at, at + 16)
  buf[at] = 1
  buf[at + 5] = 1
  buf[at + 10] = 1
  buf[at + 15] = 1
  buf[at + 12] = x
  buf[at + 13] = y
  buf[at + 14] = z
}

async function main() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene169] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.ArcRotateCamera('camera', -Math.PI / 2, 1.0, 46, new BABYLON.Vector3(0, 1, 0), scene)
  camera.lowerBetaLimit = 0.2
  camera.upperBetaLimit = 1.45
  camera.lowerRadiusLimit = 12
  camera.upperRadiusLimit = 220
  camera.minZ = 0.5
  camera.maxZ = 500
  camera.attachControl(canvas, true)

  const hemi = new BABYLON.HemisphericLight('hemi', new BABYLON.Vector3(0, 1, 0), scene)
  hemi.intensity = 0.55
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(0, -1, 0), scene)
  sun.intensity = 0.95

  // Real shadows from one shadow map. Only the parts drawn into it are casters.
  const shadows = new BABYLON.ShadowGenerator(CONFIG.shadowMapSize, sun)
  shadows.bias = 0.0008
  shadows.normalBias = 0.02

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 220, height: 130 }, scene)
  ground.material = groundMat
  ground.receiveShadows = true
  ground.isPickable = false

  const drawnMat = new BABYLON.StandardMaterial('drawnMat', scene)
  drawnMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const skippedMat = new BABYLON.StandardMaterial('skippedMat', scene)
  skippedMat.specularColor = new BABYLON.Color3(0, 0, 0)

  function partBox(name, mat) {
    const box = BABYLON.MeshBuilder.CreateBox(name, { size: CONFIG.partSize }, scene)
    box.material = mat
    box.isPickable = false
    box.alwaysSelectAsActiveMesh = true
    box.receiveShadows = true
    box.isVisible = false
    return box
  }
  // Drawn parts are the only shadow casters; skipped parts are shown but never drawn into the shadow map.
  const drawnMesh = partBox('drawnParts', drawnMat)
  const skippedMesh = partBox('skippedParts', skippedMat)
  shadows.addShadowCaster(drawnMesh)

  const bufD = new Float32Array(CAP_PARTS * 16)
  const bufS = new Float32Array(CAP_PARTS * 16)
  drawnMesh.thinInstanceSetBuffer('matrix', bufD, 16, false)
  skippedMesh.thinInstanceSetBuffer('matrix', bufS, 16, false)

  const table = T.buildTable()
  const offsets = []
  for (let p = 0; p < T.PARTS; p++) offsets.push(T.partOffset(p, CONFIG.partStep))

  const state = {
    mode: MODE_OF_STEP[0],
    step: 0,
    count: 10,
    az: 215,
    el: 45,
    play: false
  }
  let objects = T.objectsFor(state.count, CONFIG.spacing)
  let shown = { count: -1, mode: '', row: -1 }
  let counts = { drawn: 0, skipped: 0 }

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    for (const [m, hex] of [
      [drawnMat, pal.drawn],
      [skippedMat, pal.skipped]
    ]) {
      const c = BABYLON.Color3.FromHexString(hex)
      m.diffuseColor = c
      m.emissiveColor = c.scale(0.12)
    }
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.25)
  }

  // In "all" every part is drawn; in "table" the object's row says which parts are drawn, the rest are skipped.
  // Rewritten only when the count, the mode or the table row changes.
  function writeParts(row) {
    const kept = table[row]
    let cd = 0
    let cs = 0
    for (let n = 0; n < objects.length; n++) {
      const [ox, , oz] = objects[n]
      for (let p = 0; p < T.PARTS; p++) {
        const drawn = state.mode === 'all' || kept[p] === 1
        const [px, py, pz] = offsets[p]
        if (drawn) {
          putPart(bufD, cd * 16, ox + px, py, oz + pz)
          cd++
        } else {
          putPart(bufS, cs * 16, ox + px, py, oz + pz)
          cs++
        }
      }
    }
    drawnMesh.thinInstanceCount = cd
    skippedMesh.thinInstanceCount = cs
    drawnMesh.isVisible = cd > 0
    skippedMesh.isVisible = cs > 0
    if (cd > 0) drawnMesh.thinInstanceBufferUpdated('matrix')
    if (cs > 0) skippedMesh.thinInstanceBufferUpdated('matrix')
    return { drawn: cd, skipped: cs }
  }

  // The sun: direction from the sliders (or the slow day). Light travels the other way.
  function applySun() {
    const d = T.sunVector(state.az, state.el)
    sun.direction = new BABYLON.Vector3(-d[0], -d[1], -d[2])
    sun.position = new BABYLON.Vector3(d[0] * CONFIG.sunDistance, d[1] * CONFIG.sunDistance, d[2] * CONFIG.sunDistance)
  }

  function frame(dt) {
    if (state.play) {
      state.az = (state.az + (dt * CONFIG.slowDayDegPerSecond) / 1000) % 360
      state.el = CONFIG.slowDayBaseHeight + CONFIG.slowDayHeightSwing * Math.sin((state.az * Math.PI) / 180)
      syncSliders()
    }
    applySun()
    const row = T.rowFor(state.az)
    let readNow = false
    if (shown.count !== state.count || shown.mode !== state.mode || shown.row !== row) {
      readNow = true
      counts = writeParts(row)
      shown = { count: state.count, mode: state.mode, row }
    }
    const total = objects.length * T.PARTS
    setText('hudObjects', objects.length)
    setText('hudParts', counts.drawn)
    setText('hudPartsOf', total)
    setText('hudSkipped', ((100 * counts.skipped) / Math.max(1, total)).toFixed(0) + ' %')
    const bar = $('hudBar')
    if (bar) bar.style.width = ((100 * counts.drawn) / Math.max(1, total)).toFixed(1) + '%'
    setText('hudRow', 'Table row ' + (row + 1) + ' of ' + T.ROWS + ', ' + (readNow ? 'read again now' : 'same row, not read again'))
    setText('hudSun', 'Sun: ' + Math.round(state.az) % 360 + ' degrees, height ' + Math.round(state.el) + ' degrees')
    $('hudTable').hidden = state.mode !== 'table'
  }

  function setMode(mode) {
    state.mode = mode
    const step = MODE_OF_STEP.indexOf(mode)
    if (step >= 0) setStep(step, false)
    for (const b of document.querySelectorAll('[data-mode]')) {
      b.setAttribute('aria-pressed', String(b.dataset.mode === mode))
    }
  }

  function setStep(i, andMode = true) {
    state.step = i
    const s = STEPS[i]
    setText('stepTitle', s.title)
    $('stepText').textContent = s.text
    $('backBtn').disabled = i === 0
    $('nextBtn').disabled = i === STEPS.length - 1
    document.querySelectorAll('.tour-dot').forEach((d, k) => d.classList.toggle('on', k === i))
    if (andMode) setMode(s.mode)
  }

  function setCount(n) {
    state.count = n
    objects = T.objectsFor(n, CONFIG.spacing)
    camera.radius = CAMERA_RADIUS[n]
    for (const b of document.querySelectorAll('[data-count]')) {
      b.setAttribute('aria-pressed', String(Number(b.dataset.count) === n))
    }
  }

  function syncSliders() {
    $('sunAz').value = String(Math.round(state.az) % 360)
    $('sunEl').value = String(Math.round(state.el))
  }

  function setPlay(on) {
    state.play = on
    const btn = $('playBtn')
    btn.textContent = on ? 'Pause' : 'Slow day'
    btn.setAttribute('aria-pressed', String(on))
  }

  function setTheme(name, remember = true) {
    theme = name
    applyTheme(name)
    if (remember) storeTheme(name)
    applyColors()
    $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
  }

  // Controls.
  for (const b of document.querySelectorAll('[data-mode]')) {
    b.addEventListener('click', () => setMode(b.dataset.mode))
  }
  for (const b of document.querySelectorAll('[data-count]')) {
    b.addEventListener('click', () => setCount(Number(b.dataset.count)))
  }
  $('sunAz').addEventListener('input', (e) => {
    setPlay(false)
    state.az = Number(e.target.value)
  })
  $('sunEl').addEventListener('input', (e) => {
    setPlay(false)
    state.el = Number(e.target.value)
  })
  $('playBtn').addEventListener('click', () => setPlay(!state.play))
  $('backBtn').addEventListener('click', () => setStep(Math.max(0, state.step - 1)))
  $('nextBtn').addEventListener('click', () => setStep(Math.min(STEPS.length - 1, state.step + 1)))
  $('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))

  renderHeadlines($('headlines'))
  renderDetails($('detailsBody'))

  scene.onBeforeRenderObservable.add(() => frame(engine.getDeltaTime()))

  setTheme(theme, false)
  setCount(10)
  setMode(MODE_OF_STEP[0])
  setStep(0, false)
  setPlay(false)
  syncSliders()
  applySun()

  const observer = new ResizeObserver(() => engine.resize())
  observer.observe(canvas.parentElement || canvas)
  engine.runRenderLoop(() => scene.render())
  console.info('[scene169] ready (' + kind + ')')

  window.addEventListener('beforeunload', () => {
    observer.disconnect()
    engine.stopRenderLoop()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene169] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
