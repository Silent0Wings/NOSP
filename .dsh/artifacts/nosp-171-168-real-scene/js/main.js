import { CONFIG, STEPS, palette } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import * as W from './world.js'
import { renderHeadlines, renderSecond, renderThird, renderDetails } from './ui.js'

const MODE_OF_STEP = STEPS.map((s) => s.mode)
const STATE_NAMES = ['drawn', 'frustum', 'cache']

function $(id) {
  return document.getElementById(id)
}

function setText(id, value) {
  const node = $(id)
  if (node && node.textContent !== String(value)) node.textContent = String(value)
}

function fail(message) {
  const box = $('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

async function main() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.FreeCamera('camera', new BABYLON.Vector3(0, 2.2, -20), scene)
  camera.minZ = 0.1
  camera.maxZ = 260
  camera.fov = CONFIG.fov
  camera.inputs.clear()

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0.2, 1, -0.3), scene)
  fill.intensity = 0.95
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, 0.6), scene)
  sun.intensity = 0.45

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 260, height: 260 }, scene)
  ground.position.y = -0.45
  ground.material = groundMat
  ground.isPickable = false

  // One material and one unit box per state; each draws its parts as thin instances (one matrix per part).
  const mats = [0, 1, 2].map((s) => {
    const m = new BABYLON.StandardMaterial('state' + STATE_NAMES[s], scene)
    m.specularColor = new BABYLON.Color3(0, 0, 0)
    return m
  })
  const boxes = mats.map((m, s) => {
    const box = BABYLON.MeshBuilder.CreateBox('part' + STATE_NAMES[s], { size: CONFIG.partSize }, scene)
    box.material = m
    box.isPickable = false
    box.alwaysSelectAsActiveMesh = true
    box.isVisible = false
    return box
  })
  const capacity = W.MAX_OBJECTS * W.PARTS_PER_OBJECT
  const buffers = [0, 1, 2].map(() => new Float32Array(capacity * 16))
  boxes.forEach((box, s) => box.thinInstanceSetBuffer('matrix', buffers[s], 16, false))

  const offsets = W.partOffsets()
  const partsTotalNow = () => state.count * W.PARTS_PER_OBJECT
  const state = {
    mode: MODE_OF_STEP[0],
    step: 0,
    count: 10,
    t: 0,
    yaw: 0,
    play: false,
    misses: 0
  }
  let objects = W.buildObjects(state.count)
  let cache = new Uint8Array(objects.length * W.BUCKETS)
  let states = new Uint8Array(objects.length * W.PARTS_PER_OBJECT)

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.drawn, pal.frustum, pal.cache]
    mats.forEach((m, s) => {
      const c = BABYLON.Color3.FromHexString(hex[s])
      m.diffuseColor = c
      m.emissiveColor = c.scale(0.12)
    })
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
  }

  // Counts the parts of each state, writes their matrices and shows the counters. Called once per frame.
  function frame() {
    const pose = W.pathPose(state.t, state.count, state.yaw)
    camera.position = new BABYLON.Vector3(pose.eye[0], pose.eye[1], pose.eye[2])
    camera.setTarget(new BABYLON.Vector3(pose.target[0], pose.target[1], pose.target[2]))
    const aspect = engine.getRenderWidth() / Math.max(1, engine.getRenderHeight())
    const vp = W.viewProjection(pose.eye, pose.target, CONFIG.fov, aspect, 0.1, 260)
    const planes = W.framePlanes(vp)
    const r = W.evaluate({ objects, planes, eye: pose.eye, mode: state.mode, cache, states })
    state.misses += r.misses

    const counts = [0, 0, 0]
    for (let n = 0; n < objects.length; n++) {
      const ob = objects[n]
      for (let p = 0; p < W.PARTS_PER_OBJECT; p++) {
        const s = states[n * W.PARTS_PER_OBJECT + p]
        const at = counts[s] * 16
        const b = buffers[s]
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

    const total = partsTotalNow()
    setText('hudObjects', r.objectsDrawn)
    setText('hudObjectsOf', state.count)
    setText('hudParts', r.partsDrawn)
    setText('hudPartsOf', total)
    setText('hudSkipFrustum', r.skippedFrustum)
    setText('hudSkipCache', r.skippedCache)
    setText('hudHits', r.hits)
    setText('hudMisses', r.misses)
    setText('hudRuns', state.misses)
    const bar = $('hudBar')
    if (bar) bar.style.width = (100 * r.partsDrawn / Math.max(1, total)).toFixed(1) + '%'
    const cacheOn = state.mode === 'cache'
    $('hudCacheRow').hidden = !cacheOn
    $('hudRunsRow').hidden = !cacheOn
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
    objects = W.buildObjects(n)
    cache = new Uint8Array(objects.length * W.BUCKETS)
    states = new Uint8Array(objects.length * W.PARTS_PER_OBJECT)
    state.misses = 0
    for (const b of document.querySelectorAll('[data-count]')) {
      b.setAttribute('aria-pressed', String(Number(b.dataset.count) === n))
    }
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

  // Controls.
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

  // Text and tables from the recorded results.
  renderHeadlines($('headlines'))
  renderSecond($('second168'))
  renderThird($('third174'))
  renderDetails($('detailsBody'))

  // Each frame: play moves the walk forward (and wraps), then the scene is drawn from the counted states.
  scene.onBeforeRenderObservable.add(() => {
    if (state.play) {
      state.t += engine.getDeltaTime() / 1000 / CONFIG.pathSeconds
      if (state.t > 1) state.t -= 1
      walk.value = String(Math.round(state.t * 1000))
    }
    frame()
  })

  setTheme(theme, false)
  setCount(10)
  setMode(MODE_OF_STEP[0])
  setStep(0, false)
  setPlay(false)

  const observer = new ResizeObserver(() => engine.resize())
  observer.observe(canvas.parentElement || canvas)
  engine.runRenderLoop(() => scene.render())
  console.info('[scene3d] ready (' + kind + ')')

  window.addEventListener('beforeunload', () => {
    observer.disconnect()
    engine.stopRenderLoop()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
