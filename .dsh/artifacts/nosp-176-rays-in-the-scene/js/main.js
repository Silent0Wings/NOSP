import { CONFIG, STEPS, palette } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import * as W from './world.js'
import { renderHeadlines, renderDetails, counterValues } from './ui.js'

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

// The step of the guide sets these switches.
const STEP_ARM = ['sah_default', 'rule75_sun', 'best_panel']

async function main() {
  const canvas = $('renderCanvas')
  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.ArcRotateCamera('camera', -1.2, 1.0, 40, new BABYLON.Vector3(0, 1.5, 0), scene)
  camera.lowerRadiusLimit = 8
  camera.upperRadiusLimit = 150
  camera.wheelPrecision = 20
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.9
  const sunLight = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(0, -1, 0), scene)
  sunLight.intensity = 0.5

  const state = {
    size: 10,
    sun: 0,
    arm: 'sah_default',
    step: 0,
    batch: 0,
    meshes: [],
    lines: null
  }

  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 2, height: 2 }, scene)
  ground.material = groundMat
  ground.isPickable = false

  const objMat = new BABYLON.StandardMaterial('objMat', scene)
  objMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const boxMat = new BABYLON.StandardMaterial('boxMat', scene)
  boxMat.wireframe = true
  boxMat.disableLighting = true
  boxMat.emissiveColor = new BABYLON.Color3(0.5, 0.7, 1)
  const planeMat = new BABYLON.StandardMaterial('planeMat', scene)
  planeMat.alpha = 0.55
  planeMat.backFaceCulling = false
  planeMat.specularColor = new BABYLON.Color3(0, 0, 0)

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    objMat.diffuseColor = BABYLON.Color3.FromHexString(pal.object)
    objMat.emissiveColor = BABYLON.Color3.FromHexString(pal.object).scale(0.15)
    boxMat.emissiveColor = BABYLON.Color3.FromHexString(pal.box)
    planeMat.diffuseColor = BABYLON.Color3.FromHexString(pal.plane)
    planeMat.emissiveColor = BABYLON.Color3.FromHexString(pal.plane).scale(0.5)
    rebuildRays()
  }

  // Objects, their boxes and their split planes. Rebuilt on a change of size or tree.
  let objects = []
  function rebuildScene() {
    for (const m of state.meshes) m.dispose()
    state.meshes = []
    objects = W.buildObjects(state.size)
    const extent = W.sceneExtent(objects)
    ground.scaling = new BABYLON.Vector3(extent * 2 / 2, 1, extent * 2 / 2)
    ground.position.y = 0
    objects.forEach((ob, i) => {
      const size = [ob.max[0] - ob.min[0], ob.max[1] - ob.min[1], ob.max[2] - ob.min[2]]
      const c = [(ob.min[0] + ob.max[0]) / 2, (ob.min[1] + ob.max[1]) / 2, (ob.min[2] + ob.max[2]) / 2]
      const body = BABYLON.MeshBuilder.CreateBox('ob' + i, { width: size[0], height: size[1], depth: size[2] }, scene)
      body.position = new BABYLON.Vector3(c[0], c[1], c[2])
      body.material = objMat
      body.isPickable = false
      state.meshes.push(body)

      const box = BABYLON.MeshBuilder.CreateBox('bb' + i, {
        width: size[0] * 1.04, height: size[1] * 1.04, depth: size[2] * 1.04
      }, scene)
      box.position = new BABYLON.Vector3(c[0], c[1], c[2])
      box.material = boxMat
      box.isPickable = false
      state.meshes.push(box)

      const sp = W.splitPlane(ob, i, state.arm, state.sun)
      // Local width and height of the plane after its rotation (see below): the two sides across the cut.
      const across = [[size[2], size[1]], [size[0], size[2]], [size[0], size[1]]][sp.axis]
      const plane = BABYLON.MeshBuilder.CreatePlane('sp' + i, {
        width: across[0] * 1.1, height: across[1] * 1.1
      }, scene)
      const pos = c.slice()
      pos[sp.axis] = sp.pos
      plane.position = new BABYLON.Vector3(pos[0], pos[1], pos[2])
      if (sp.axis === 0) plane.rotation.y = Math.PI / 2
      if (sp.axis === 1) plane.rotation.x = Math.PI / 2
      plane.material = planeMat
      plane.isPickable = false
      state.meshes.push(plane)
    })
    applyColors()
  }

  // Shadow rays of the current batch. Each ray is a thin line from its start to its first box, or the full length.
  let rayStats = { drawn: 0, inShadow: 0 }
  function rebuildRays() {
    if (state.lines) state.lines.dispose()
    const pal = palette(theme)
    const rays = W.sampleRays(objects, state.sun, state.batch, CONFIG.raysDrawn)
    const lines = []
    const colors = []
    const hit = BABYLON.Color4.FromHexString(pal.hit + 'ff')
    const free = BABYLON.Color4.FromHexString(pal.free + 'cc')
    let inShadow = 0
    for (const r of rays) {
      const a = new BABYLON.Vector3(r.o[0], r.o[1], r.o[2])
      const dir = r.d
      const b = a.add(new BABYLON.Vector3(dir[0], dir[1], dir[2]).scale(r.length))
      lines.push([a, b])
      colors.push([r.hit ? hit : free, r.hit ? hit : free])
      if (r.hit) inShadow++
    }
    state.lines = BABYLON.MeshBuilder.CreateLineSystem('rays', { lines, colors, useVertexAlpha: true }, scene)
    state.lines.isPickable = false
    rayStats = { drawn: rays.length, inShadow }
    updateCounter()
  }

  function updateCounter() {
    const v = counterValues(state.size, state.sun, state.arm)
    const list = $('armRows')
    list.innerHTML = ''
    for (const r of v.rows) {
      const row = document.createElement('div')
      row.className = 'arm-row' + (r.key === state.arm ? ' on' : '')
      const name = document.createElement('span')
      name.className = 'arm-name'
      name.textContent = r.label
      const box = document.createElement('strong')
      box.textContent = Number(r.box).toFixed(2)
      const cost = document.createElement('span')
      cost.className = 'arm-cost'
      cost.textContent = 'cost ' + Number(r.cost).toFixed(2)
      row.appendChild(name)
      row.appendChild(box)
      row.appendChild(cost)
      list.appendChild(row)
    }
    setText('hudLine', v.line)
    setText('hudCase', 'Recorded case: ' + state.size + ' objects, sun ' + (state.sun + 1))
    setText('hudOcc', Number(v.occluded).toFixed(1))
    setText('hudHitShare', Number(v.hitShare).toFixed(1))
    setText('hudDrawn', rayStats.drawn)
    setText('hudDrawnShadow', rayStats.inShadow)
    for (const b of document.querySelectorAll('[data-arm]')) {
      b.setAttribute('aria-pressed', String(b.dataset.arm === state.arm))
    }
    for (const b of document.querySelectorAll('[data-count]')) {
      b.setAttribute('aria-pressed', String(Number(b.dataset.count) === state.size))
    }
    $('sunSlider').value = String(state.sun + 1)
    $('sunLabel').textContent = 'Sun ' + (state.sun + 1) + ' of 3'
    const dir = W.sunDirection(state.sun)
    sunLight.direction = new BABYLON.Vector3(-dir[0], -dir[1], -dir[2])
  }

  function setArm(arm) {
    state.arm = arm
    rebuildScene()
    updateCounter()
  }

  function setSize(n) {
    state.size = n
    rebuildScene()
    updateCounter()
    camera.radius = Math.max(camera.lowerRadiusLimit, Math.min(camera.upperRadiusLimit, 12 + Math.sqrt(n) * 7))
  }

  function setSun(index) {
    state.sun = index
    rebuildScene()
    updateCounter()
  }

  function fire() {
    state.batch += 1
    rebuildRays()
  }

  function setStep(i) {
    state.step = i
    setText('stepTitle', STEPS[i].title)
    $('stepText').textContent = STEPS[i].text
    $('stepTry').textContent = STEPS[i].try
    $('backBtn').disabled = i === 0
    $('nextBtn').disabled = i === STEPS.length - 1
    document.querySelectorAll('.tour-dot').forEach((d, k) => d.classList.toggle('on', k === i))
    if (state.arm !== STEP_ARM[i]) setArm(STEP_ARM[i])
  }

  function setTheme(name, remember = true) {
    theme = name
    applyTheme(name)
    if (remember) storeTheme(name)
    applyColors()
    $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
  }

  // Controls.
  for (const b of document.querySelectorAll('[data-arm]')) b.addEventListener('click', () => setArm(b.dataset.arm))
  for (const b of document.querySelectorAll('[data-count]')) b.addEventListener('click', () => setSize(Number(b.dataset.count)))
  $('sunSlider').addEventListener('input', (e) => setSun(Number(e.target.value) - 1))
  $('fireBtn').addEventListener('click', fire)
  $('backBtn').addEventListener('click', () => setStep(Math.max(0, state.step - 1)))
  $('nextBtn').addEventListener('click', () => setStep(Math.min(STEPS.length - 1, state.step + 1)))
  $('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))

  renderHeadlines($('headlines'))
  renderDetails($('detailsBody'))

  // Build the first picture before the first frame, so the scene is visible without a click.
  setTheme(theme, false)
  setSize(10)
  setStep(0)
  $('sunSlider').value = '1'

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
