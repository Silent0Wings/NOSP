import { CONFIG, THEMES, palette, STEPS, METHODS } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import * as W from './world.js'
import { buildShape } from './shape.js'
import { renderHeadlines, buildMeter, updateMeter, renderDetails } from './ui.js'

const TWO_PI = 2 * Math.PI

function $(id) {
  return document.getElementById(id)
}

function setText(id, value) {
  const node = $(id)
  if (node && node.textContent !== String(value)) node.textContent = String(value)
}

const fmt = (n) => Math.round(n).toLocaleString('en-US')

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
  const camera = new BABYLON.FreeCamera('camera', new BABYLON.Vector3(0, 6, -12), scene)
  camera.minZ = 0.1
  camera.maxZ = 400
  camera.fov = CONFIG.fov
  camera.inputs.clear()

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0.2, 1, -0.3), scene)
  fill.intensity = 0.95
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, 0.6), scene)
  sun.intensity = 0.45

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 400, height: 400 }, scene)
  ground.position.y = -0.01
  ground.material = groundMat
  ground.isPickable = false

  // One material per bin direction (six colours). The triangles of each colour form one mesh; a frame sets its indices.
  const binMats = [0, 1, 2, 3, 4, 5].map((c) => {
    const m = new BABYLON.StandardMaterial('bin' + c, scene)
    m.specularColor = new BABYLON.Color3(0.1, 0.1, 0.1)
    m.backFaceCulling = false
    return m
  })

  const shape = buildShape(CONFIG.radius)
  const meter = buildMeter($('meter'))
  const state = { size: 10, method: 'table', play: false, yaw: 0.6, hash: -2, sc: null, out: null, meshes: [] }

  function disposeMeshes() {
    for (const m of state.meshes) m.dispose()
    state.meshes = []
  }

  // Builds the static geometry of one scene size: one mesh per colour, with every triangle of every object unrolled.
  function buildMeshes(count) {
    disposeMeshes()
    state.sc = W.buildScene(count, shape)
    state.out = W.makeOut(state.sc)
    state.hash = -2
    for (let c = 0; c < 6; c++) {
      const vertexCount = state.sc.pos[c].length / 3
      const mesh = new BABYLON.Mesh('bins' + c, scene)
      const vd = new BABYLON.VertexData()
      vd.positions = Float32Array.from(state.sc.pos[c])
      vd.normals = Float32Array.from(state.sc.nor[c])
      const ids = new Uint32Array(vertexCount)
      for (let i = 0; i < vertexCount; i++) ids[i] = i
      vd.indices = ids
      vd.applyToMesh(mesh, false)
      mesh.material = binMats[c]
      mesh.isPickable = false
      mesh.alwaysSelectAsActiveMesh = true
      state.meshes.push(mesh)
    }
  }

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    binMats.forEach((m, c) => {
      const col = BABYLON.Color3.FromHexString(pal.bins[c])
      m.diffuseColor = col
      m.emissiveColor = col.scale(0.12)
    })
  }

  // Once per frame: the camera, the frustum, the bins decided, the upload when the drawn set changed, the counters.
  function frame(dt) {
    if (state.play) state.yaw += dt * CONFIG.spin
    const pose = W.cameraPose(state.size, state.yaw)
    camera.position = new BABYLON.Vector3(pose.eye[0], pose.eye[1], pose.eye[2])
    camera.setTarget(new BABYLON.Vector3(pose.target[0], pose.target[1], pose.target[2]))
    const aspect = engine.getRenderWidth() / Math.max(1, engine.getRenderHeight())
    const vp = W.viewProjection(pose.eye, pose.target, CONFIG.fov, aspect, camera.minZ, camera.maxZ)
    const planes = W.framePlanes(vp)
    const binTest = METHODS[state.method].bins
    const r = W.evaluate(state.sc, planes, pose.eye, binTest, state.out)

    if (r.hash !== state.hash) {
      state.hash = r.hash
      for (let c = 0; c < 6; c++) {
        const n = state.out.len[c]
        const mesh = state.meshes[c]
        mesh.isVisible = n > 0
        if (n > 0) mesh.setIndices(state.out.idx[c].slice(0, n), null)
      }
    }

    const total = state.sc.totalTris
    setText('hudObjects', r.objectsDrawn)
    setText('hudObjectsOf', state.sc.objects.length)
    setText('hudTris', fmt(r.trisSent))
    setText('hudTrisOf', 'of ' + fmt(total) + ' triangles')
    $('hudFill').style.width = ((100 * r.trisSent) / Math.max(1, total)).toFixed(1) + '%'
    setText('hudGroups', fmt(r.groupsSkipped))
    setText('hudBins', binTest ? fmt(r.binsOff) : 'none (no bin test)')
    const turn = ((state.yaw % TWO_PI) + TWO_PI) % TWO_PI
    $('camSlider').value = String(Math.round((turn / TWO_PI) * 1000))
  }

  function setStep(i, andMethod = true) {
    const s = STEPS[i]
    setText('stepTitle', s.title)
    $('stepText').textContent = s.text
    $('backBtn').disabled = i === 0
    $('nextBtn').disabled = i === STEPS.length - 1
    document.querySelectorAll('.tour-dot').forEach((d, k) => d.classList.toggle('on', k === i))
    state.step = i
    if (andMethod) setMethod(s.method)
  }

  function setMethod(m) {
    state.method = m
    for (const b of document.querySelectorAll('[data-method]')) {
      b.setAttribute('aria-pressed', String(b.dataset.method === m))
    }
    const sentence = updateMeter(meter, state.size, m)
    const line = $('methodLine')
    line.textContent = sentence.text
    line.classList.toggle('bad', sentence.bad)
    $('dockHint').textContent = METHODS[m].bins
      ? 'Bins that face away are switched off each frame. The picture hardly changes; the cost does.'
      : 'Only the groups the table keeps are drawn, every triangle of them sent.'
    const step = STEPS.findIndex((s) => s.method === m)
    if (step >= 0 && step !== state.step) setStep(step, false)
  }

  function setSize(n) {
    state.size = n
    buildMeshes(n)
    for (const b of document.querySelectorAll('[data-size]')) {
      b.setAttribute('aria-pressed', String(Number(b.dataset.size) === n))
    }
    setMethod(state.method)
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
  for (const b of document.querySelectorAll('[data-method]')) {
    b.addEventListener('click', () => setMethod(b.dataset.method))
  }
  for (const b of document.querySelectorAll('[data-size]')) {
    b.addEventListener('click', () => setSize(Number(b.dataset.size)))
  }
  $('playBtn').addEventListener('click', () => setPlay(!state.play))
  const slider = $('camSlider')
  slider.addEventListener('input', () => {
    setPlay(false)
    state.yaw = (Number(slider.value) / 1000) * TWO_PI
  })
  $('backBtn').addEventListener('click', () => setStep(Math.max(0, state.step - 1)))
  $('nextBtn').addEventListener('click', () => setStep(Math.min(STEPS.length - 1, state.step + 1)))
  $('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))

  // Drag on the scene turns the camera around the grid.
  let dragging = false
  let lastX = 0
  canvas.addEventListener('pointerdown', (e) => {
    dragging = true
    lastX = e.clientX
    setPlay(false)
    canvas.setPointerCapture(e.pointerId)
  })
  canvas.addEventListener('pointermove', (e) => {
    if (!dragging) return
    state.yaw += (e.clientX - lastX) * CONFIG.dragRadiansPerPixel
    lastX = e.clientX
  })
  const endDrag = () => {
    dragging = false
  }
  canvas.addEventListener('pointerup', endDrag)
  canvas.addEventListener('pointercancel', endDrag)

  // Text and tables from the recorded results.
  renderHeadlines($('headlines'))
  renderDetails($('detailsBody'))

  setTheme(theme, false)
  setSize(10)
  setMethod('table')
  setStep(0, false)
  setPlay(false)
  frame(0)

  scene.onBeforeRenderObservable.add(() => frame(engine.getDeltaTime() / 1000))

  const observer = new ResizeObserver(() => engine.resize())
  observer.observe(canvas.parentElement || canvas)
  engine.runRenderLoop(() => scene.render())
  console.info('[scene3d] ready (' + kind + ', ' + state.sc.totalTris + ' triangles)')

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
