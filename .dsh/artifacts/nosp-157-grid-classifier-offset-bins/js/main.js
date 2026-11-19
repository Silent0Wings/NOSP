import { CONFIG, palette, STEPS } from '../config/constants.js'
import { RECORD } from '../config/recorded.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { makeBlocks, makeDirections, span, position, classify } from '../world/blocks.js'

const FRONT = 0
const BEHIND = 1
const CROSSED = 2

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

function setText(id, text) {
  const el = document.getElementById(id)
  if (el) el.textContent = text
}

// The page text that depends on the recorded numbers. Filled from config/recorded.js only.
function fillRecorded() {
  setText('headlineNum', RECORD.gainVsAaSah)
  setText('headlineText', 'less cut cost than the standard rule (AA-SAH) on each of the 3 test seeds. Against PCA it is ' + RECORD.gainVsPca + ' less. The gain is small.')
  setText('netValue', RECORD.decisionMeanUs + ' µs')
  const body = document.getElementById('numbersBody')
  if (!body) return
  let rows = ''
  for (const r of RECORD.rows) {
    rows += '<tr><td>' + r.seed + '</td><td>' + r.aa + '</td><td>' + r.pca + '</td><td>' + r.mean + '</td><td>' + r.p99 + '</td></tr>'
  }
  body.innerHTML = rows
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  fillRecorded()

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const scene = new BABYLON.Scene(engine)
  const camera = new BABYLON.ArcRotateCamera('cam', -2.0, 1.0, 34, new BABYLON.Vector3(0, 1, 0), scene)
  camera.attachControl(canvas, true)
  camera.lowerRadiusLimit = 14
  camera.upperRadiusLimit = 60
  camera.wheelPrecision = 20

  const hemi = new BABYLON.HemisphericLight('hemi', new BABYLON.Vector3(0, 1, 0), scene)
  hemi.intensity = 0.9
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, -0.6), scene)
  sun.intensity = 0.5

  const blocks = makeBlocks(CONFIG.blocks.count, CONFIG.blocks.seed, CONFIG.blocks.spread)
  const dirs = makeDirections(CONFIG.directions)

  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 30, height: 30 }, scene)
  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = groundMat
  ground.isPickable = false

  const mats = [0, 1, 2].map((i) => {
    const m = new BABYLON.StandardMaterial('state' + i, scene)
    m.specularColor = new BABYLON.Color3(0, 0, 0)
    return m
  })
  const meshes = blocks.map((b, i) => {
    const mesh = BABYLON.MeshBuilder.CreateBox('block' + i, { width: 2 * b.h[0], height: 2 * b.h[1], depth: 2 * b.h[2] }, scene)
    mesh.position = new BABYLON.Vector3(b.c[0], b.c[1], b.c[2])
    mesh.isPickable = false
    return mesh
  })

  // The cut: a large see-through plane at the chosen position, facing the chosen direction, and a short arrow.
  const cutMat = new BABYLON.StandardMaterial('cutMat', scene)
  cutMat.specularColor = new BABYLON.Color3(0, 0, 0)
  cutMat.alpha = 0.35
  cutMat.backFaceCulling = false
  const cut = BABYLON.MeshBuilder.CreatePlane('cut', { width: 30, height: 30 }, scene)
  cut.material = cutMat
  cut.isPickable = false
  let arrow = null

  const state = { dir: CONFIG.start.dir, bin: CONFIG.start.bin, play: false, step: 0 }
  const counts = [0, 0, 0]
  const shown = new Int8Array(blocks.length).fill(-1)
  const ranges = dirs.map((n) => span(blocks, n))

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.front, pal.behind, pal.crossed]
    for (let i = 0; i < 3; i++) {
      const c = BABYLON.Color3.FromHexString(hex[i])
      mats[i].diffuseColor = c
      mats[i].emissiveColor = c.scale(0.15)
    }
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    const cc = BABYLON.Color3.FromHexString(pal.cut)
    cutMat.diffuseColor = cc
    cutMat.emissiveColor = cc.scale(0.4)
    if (arrow) arrow.color = cc
    shown.fill(-1)
  }

  // Recomputes the cut and every block's side, then the counters and the slider read-outs.
  function evaluate() {
    const n = dirs[state.dir - 1]
    const range = ranges[state.dir - 1]
    const t = position(range, state.bin - 1, CONFIG.bins)
    const sides = classify(blocks, n, t)

    counts[0] = 0
    counts[1] = 0
    counts[2] = 0
    for (let i = 0; i < blocks.length; i++) {
      const s = sides[i]
      counts[s] += 1
      if (shown[i] !== s) {
        meshes[i].material = mats[s]
        shown[i] = s
      }
    }

    const at = new BABYLON.Vector3(n[0] * t, n[1] * t, n[2] * t)
    const dir = new BABYLON.Vector3(n[0], n[1], n[2])
    cut.position = at
    cut.lookAt(at.add(dir))
    if (arrow) arrow.dispose()
    arrow = BABYLON.MeshBuilder.CreateLines('arrow', { points: [at, at.add(dir.scale(6))] }, scene)
    arrow.isPickable = false
    arrow.color = BABYLON.Color3.FromHexString(palette(theme).cut)

    setText('hudFront', String(counts[FRONT]))
    setText('hudBehind', String(counts[BEHIND]))
    setText('hudCrossed', String(counts[CROSSED]))
    const total = blocks.length
    const bar = document.getElementById('hudBar')
    if (bar) {
      bar.children[0].style.width = (100 * counts[FRONT]) / total + '%'
      bar.children[1].style.width = (100 * counts[CROSSED]) / total + '%'
      bar.children[2].style.width = (100 * counts[BEHIND]) / total + '%'
    }
    setText('dirOut', 'Direction ' + state.dir + ' of ' + CONFIG.directions)
    setText('binOut', 'Position ' + state.bin + ' of ' + CONFIG.bins)
    const dirSlider = document.getElementById('dirSlider')
    const binSlider = document.getElementById('binSlider')
    if (dirSlider && Number(dirSlider.value) !== state.dir) dirSlider.value = String(state.dir)
    if (binSlider && Number(binSlider.value) !== state.bin) binSlider.value = String(state.bin)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    setText('themeBtn', name === 'dark' ? 'Light' : 'Dark')
    evaluate()
  }

  function setPlay(on) {
    state.play = on
    const btn = document.getElementById('playBtn')
    if (btn) {
      btn.setAttribute('aria-pressed', on ? 'true' : 'false')
      btn.textContent = on ? 'Pause' : 'Play'
    }
  }

  function showStep(i) {
    state.step = i
    const s = STEPS[i]
    setText('tourTitle', s.title)
    setText('tourText', s.text)
    setText('tourTry', s.tryIt)
    state.dir = s.dir
    state.bin = s.bin
    const dots = document.getElementById('tourDots')
    if (dots) {
      dots.innerHTML = ''
      STEPS.forEach((_, k) => {
        const b = document.createElement('span')
        b.className = 'tour-dot' + (k === i ? ' on' : '')
        b.textContent = String(k + 1)
        dots.appendChild(b)
      })
    }
    const back = document.getElementById('backBtn')
    const next = document.getElementById('nextBtn')
    if (back) back.disabled = i === 0
    if (next) next.textContent = i === STEPS.length - 1 ? 'Start again' : 'Next →'
    evaluate()
  }

  // Sliders and buttons. Moving a slider stops the sweep.
  document.getElementById('dirSlider').addEventListener('input', (e) => {
    setPlay(false)
    state.dir = Number(e.target.value)
    evaluate()
  })
  document.getElementById('binSlider').addEventListener('input', (e) => {
    setPlay(false)
    state.bin = Number(e.target.value)
    evaluate()
  })
  document.getElementById('playBtn').addEventListener('click', () => setPlay(!state.play))
  document.getElementById('resetBtn').addEventListener('click', () => {
    setPlay(false)
    state.dir = CONFIG.start.dir
    state.bin = CONFIG.start.bin
    evaluate()
  })
  document.getElementById('backBtn').addEventListener('click', () => showStep(Math.max(0, state.step - 1)))
  document.getElementById('nextBtn').addEventListener('click', () => showStep((state.step + 1) % STEPS.length))
  document.getElementById('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))
  document.getElementById('dirSlider').max = String(CONFIG.directions)
  document.getElementById('binSlider').max = String(CONFIG.bins)

  // Play sweeps the cut position from the near end to the far end and back.
  let acc = 0
  let sweepUp = true
  scene.onBeforeRenderObservable.add(() => {
    if (!state.play) return
    acc += engine.getDeltaTime() / 1000
    const step = CONFIG.playSeconds / (2 * (CONFIG.bins - 1))
    if (acc < step) return
    acc = 0
    if (sweepUp) {
      state.bin += 1
      if (state.bin >= CONFIG.bins) sweepUp = false
    } else {
      state.bin -= 1
      if (state.bin <= 1) sweepUp = true
    }
    evaluate()
  })

  applyColors()
  showStep(0)
  setTheme(theme)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + blocks.length + ' blocks')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
