import { CONFIG, STEPS, ARMS, palette } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import * as W from './world.js'
import { renderHeadlines, renderMeter, renderDetails } from './results.js'

const MODE_OF_STEP = STEPS.map((s) => s.mode)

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

async function main() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene175] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.FreeCamera('camera', new BABYLON.Vector3(0, 2.2, -20), scene)
  camera.minZ = 0.1
  camera.maxZ = 260
  camera.fov = CONFIG.fov
  camera.inputs.clear()

  const hemi = new BABYLON.HemisphericLight('hemi', new BABYLON.Vector3(0, 1, 0), scene)
  hemi.intensity = 0.55
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(0, -1, 0), scene)
  sun.intensity = 0.95
  // The shadow window is set by hand (it follows the size of the grid), so the shadows do not depend on which parts
  // are drawn into the shadow map.
  sun.autoUpdateExtends = false
  sun.shadowMinZ = 20
  sun.shadowMaxZ = 300

  const shadows = new BABYLON.ShadowGenerator(CONFIG.shadowMapSize, sun)
  shadows.bias = 0.0008
  shadows.normalBias = 0.02

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 260, height: 260 }, scene)
  ground.position.y = -0.45
  ground.material = groundMat
  ground.receiveShadows = true
  ground.isPickable = false

  // One material and one unit box per state; each draws its parts as thin instances (one matrix per part).
  // State 0: drawn in both passes. 1: skipped in the shadow pass. 2: skipped in the camera pass. 3: skipped in both.
  // The parts that are drawn in the shadow pass (states 0 and 2) are the shadow casters.
  const names = ['both-drawn', 'skip-shadow', 'skip-camera', 'skip-both']
  const mats = names.map((n) => {
    const m = new BABYLON.StandardMaterial('state-' + n, scene)
    m.specularColor = new BABYLON.Color3(0, 0, 0)
    return m
  })
  const capacity = 160 * W.PARTS_PER_OBJECT
  const buffers = names.map(() => new Float32Array(capacity * 16))
  const boxes = names.map((n, s) => {
    const box = BABYLON.MeshBuilder.CreateBox('part-' + n, { size: CONFIG.partSize }, scene)
    box.material = mats[s]
    box.isPickable = false
    box.alwaysSelectAsActiveMesh = true
    box.receiveShadows = true
    box.thinInstanceSetBuffer('matrix', buffers[s], 16, false)
    box.thinInstanceCount = 0
    box.doNotSyncBoundingInfo = true
    box.setBoundingInfo(new BABYLON.BoundingInfo(new BABYLON.Vector3(-150, -3, -150), new BABYLON.Vector3(150, 8, 150)))
    return box
  })
  shadows.addShadowCaster(boxes[0])
  shadows.addShadowCaster(boxes[2])

  const offsets = W.partOffsets()
  const state = { mode: MODE_OF_STEP[0], step: 0, count: 10, t: 0, yaw: 0, play: false, az: CONFIG.sunStartAz, misses: 0 }
  let objects = W.buildObjects(state.count)
  let cache = new Uint8Array(objects.length * W.BUCKETS)
  let states = new Uint8Array(objects.length * W.PARTS_PER_OBJECT)
  let lastAz = -1

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.drawn, pal.sunskip, pal.camskip, pal.both]
    mats.forEach((m, s) => {
      const c = BABYLON.Color3.FromHexString(hex[s])
      m.diffuseColor = c
      m.emissiveColor = c.scale(0.12)
    })
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.25)
  }

  // The sun: direction from the slider. Light travels the other way. The shadow window covers the grid.
  function applySun() {
    const d = W.sunVector(state.az, CONFIG.sunHeight)
    sun.direction = new BABYLON.Vector3(-d[0], -d[1], -d[2])
    sun.position = new BABYLON.Vector3(d[0] * CONFIG.sunDistance, d[1] * CONFIG.sunDistance, d[2] * CONFIG.sunDistance)
    lastAz = state.az
  }

  function applyShadowWindow() {
    const e = W.extentOf(state.count)
    const r = Math.hypot(e.halfWidth, e.halfDepth) + CONFIG.shadowMargin
    sun.orthoLeft = -r
    sun.orthoRight = r
    sun.orthoBottom = -r
    sun.orthoTop = r
  }

  function frame() {
    if (lastAz !== state.az) applySun()
    const pose = W.pathPose(state.t, state.count, state.yaw)
    camera.position = new BABYLON.Vector3(pose.eye[0], pose.eye[1], pose.eye[2])
    camera.setTarget(new BABYLON.Vector3(pose.target[0], pose.target[1], pose.target[2]))
    const aspect = engine.getRenderWidth() / Math.max(1, engine.getRenderHeight())
    const planes = W.framePlanes(W.viewProjection(pose.eye, pose.target, CONFIG.fov, aspect, 0.1, 260))
    const arm = ARMS[state.mode]
    const row = W.rowFor(state.az)
    const r = W.evaluate({ objects, planes, eye: pose.eye, sunTable: arm.sunTable, cacheOn: arm.cache, row, cache, states })
    state.misses += r.misses

    const counts = [0, 0, 0, 0]
    for (let n = 0; n < objects.length; n++) {
      const ob = objects[n]
      for (let p = 0; p < W.PARTS_PER_OBJECT; p++) {
        const s = states[n * W.PARTS_PER_OBJECT + p]
        const b = buffers[s]
        const at = counts[s] * 16
        b[at] = 1
        b[at + 1] = 0
        b[at + 2] = 0
        b[at + 3] = 0
        b[at + 4] = 0
        b[at + 5] = 1
        b[at + 6] = 0
        b[at + 7] = 0
        b[at + 8] = 0
        b[at + 9] = 0
        b[at + 10] = 1
        b[at + 11] = 0
        b[at + 12] = ob.x + offsets[p * 3]
        b[at + 13] = ob.y + offsets[p * 3 + 1]
        b[at + 14] = ob.z + offsets[p * 3 + 2]
        b[at + 15] = 1
        counts[s]++
      }
    }
    boxes.forEach((box, s) => {
      box.thinInstanceCount = counts[s]
      box.isVisible = counts[s] > 0
      if (counts[s] > 0) box.thinInstanceBufferUpdated('matrix')
    })

    const total = objects.length * W.PARTS_PER_OBJECT
    setText('hudShadowDrawn', r.shadowDrawn)
    setText('hudShadowOf', total)
    setText('hudShadowSkipped', r.shadowSkipped)
    setText('hudRow', arm.sunTable ? 'Sun row ' + (row + 1) + ' of ' + W.ROWS : 'No sun table: all parts drawn')
    setText('hudObjects', r.objectsDrawn)
    setText('hudObjectsOf', state.count)
    setText('hudCamDrawn', r.camDrawn)
    setText('hudCamOf', total)
    setText('hudSkipFrustum', r.skippedFrustum)
    setText('hudSkipCache', arm.cache ? r.skippedCache : 'cache off')
    setText('hudHits', r.hits)
    setText('hudMisses', r.misses)
    const bar1 = $('hudBarShadow')
    if (bar1) bar1.style.width = ((100 * r.shadowDrawn) / Math.max(1, total)).toFixed(1) + '%'
    const bar2 = $('hudBarCamera')
    if (bar2) bar2.style.width = ((100 * r.camDrawn) / Math.max(1, total)).toFixed(1) + '%'
    $('hudCacheRow').hidden = !arm.cache
  }

  function showMeter() {
    renderMeter($('meterRows'), state.count, ARMS[state.mode].recorded)
    setText('meterSize', state.count)
  }

  function setMode(mode) {
    state.mode = mode
    const step = MODE_OF_STEP.indexOf(mode)
    if (step >= 0) setStep(step, false)
    for (const b of document.querySelectorAll('[data-mode]')) {
      b.setAttribute('aria-pressed', String(b.dataset.mode === mode))
    }
    showMeter()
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
    objects = W.buildObjects(n)
    cache = new Uint8Array(objects.length * W.BUCKETS)
    states = new Uint8Array(objects.length * W.PARTS_PER_OBJECT)
    state.misses = 0
    applyShadowWindow()
    for (const b of document.querySelectorAll('[data-count]')) {
      b.setAttribute('aria-pressed', String(Number(b.dataset.count) === n))
    }
    showMeter()
  }

  function setPlay(on) {
    state.play = on
    const btn = $('playBtn')
    btn.textContent = on ? 'Pause' : 'Play'
    btn.setAttribute('aria-pressed', String(on))
  }

  function setTheme(name, remember = true) {
    theme = name
    applyTheme(name)
    if (remember) storeTheme(name)
    applyColors()
    $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
  }

  for (const b of document.querySelectorAll('[data-mode]')) {
    b.addEventListener('click', () => setMode(b.dataset.mode))
  }
  for (const b of document.querySelectorAll('[data-count]')) {
    b.addEventListener('click', () => setCount(Number(b.dataset.count)))
  }
  $('playBtn').addEventListener('click', () => setPlay(!state.play))
  $('restartBtn').addEventListener('click', () => {
    state.t = 0
    cache.fill(0)
    state.misses = 0
    walk.value = '0'
  })
  const walk = $('walkSlider')
  walk.addEventListener('input', () => {
    setPlay(false)
    state.t = Number(walk.value) / 1000
  })
  $('sunAz').addEventListener('input', (e) => {
    state.az = Number(e.target.value)
  })
  $('backBtn').addEventListener('click', () => setStep(Math.max(0, state.step - 1)))
  $('nextBtn').addEventListener('click', () => setStep(Math.min(STEPS.length - 1, state.step + 1)))
  $('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))

  // Drag on the scene turns the view left and right.
  let dragging = false
  let lastX = 0
  canvas.addEventListener('pointerdown', (e) => {
    dragging = true
    lastX = e.clientX
    canvas.setPointerCapture(e.pointerId)
  })
  canvas.addEventListener('pointermove', (e) => {
    if (!dragging) return
    state.yaw = Math.max(-CONFIG.maxYaw, Math.min(CONFIG.maxYaw, state.yaw + (e.clientX - lastX) * CONFIG.dragRadiansPerPixel))
    lastX = e.clientX
  })
  const endDrag = () => {
    dragging = false
  }
  canvas.addEventListener('pointerup', endDrag)
  canvas.addEventListener('pointercancel', endDrag)

  renderHeadlines($('headlines'))
  renderDetails($('detailsBody'))

  scene.onBeforeRenderObservable.add(() => {
    if (state.play) {
      state.t += engine.getDeltaTime() / 1000 / CONFIG.pathSeconds
      if (state.t > 1) state.t -= 1
      walk.value = String(Math.round(state.t * 1000))
    }
    frame()
  })

  $('sunAz').value = String(CONFIG.sunStartAz)
  setTheme(theme, false)
  setCount(10)
  setMode(MODE_OF_STEP[0])
  setStep(0, false)
  setPlay(false)
  applySun()

  const observer = new ResizeObserver(() => engine.resize())
  observer.observe(canvas.parentElement || canvas)
  engine.runRenderLoop(() => scene.render())
  console.info('[scene175] ready (' + kind + ')')

  window.addEventListener('beforeunload', () => {
    observer.disconnect()
    engine.stopRenderLoop()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene175] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
