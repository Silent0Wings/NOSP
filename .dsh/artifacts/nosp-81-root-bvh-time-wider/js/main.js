import { CONFIG, palette, STEPS } from '../config/constants.js'
import { RECORD } from '../config/recorded.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { makeBoxes, DIRECTIONS, makeCandidates, makeDefaultCut, classify, countSides, pickStandIn } from '../world/blocks.js'

const NEAR = 0
const FAR = 1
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

function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
}

// Every number on the page comes from config/recorded.js. Nothing here computes a result.
function fillRecorded() {
  const body = document.getElementById('sceneBody')
  if (body) {
    let rows = ''
    for (const t of RECORD.sceneTypes) {
      rows += '<tr><td>' + esc(t.label) + '</td><td>' + esc(t.ratio) + '</td><td>' + esc(t.fasterPct) + '</td></tr>'
    }
    body.innerHTML = rows
  }
  const plain = document.getElementById('plainBody')
  if (plain) {
    let rows = ''
    for (const t of RECORD.vsPlain) {
      rows += '<tr><td>' + esc(t.label) + '</td><td>' + esc(t.ratio) + '</td><td>' + esc(t.fasterPct) + '</td></tr>'
    }
    plain.innerHTML = rows
  }
  setText('passText', RECORD.meshesPassed + ' of ' + RECORD.meshesTotal + ' meshes passed the gate')
  setText('rangeText', 'From ' + RECORD.rangeFasterMin + ' to ' + RECORD.rangeFasterMax + ' faster on single meshes (times of the picked cut against the default tree).')
  setText('aaText', 'Control: two copies of the default tree give a ratio of ' + RECORD.aaRatioLow + ' to ' + RECORD.aaRatioHigh + ', with a widest half-width of ' + RECORD.aaHalfWidthMax + '.')
  setText('plainSummary', 'Against plain bvh-index (not gated): below 1 on ' + RECORD.vsPlainBelowOne + ' meshes.')
}

// The headline: either all meshes (the gate) or one scene type (its median, as a percent faster).
function showHeadline(key) {
  const btns = document.querySelectorAll('#typeBtns button')
  btns.forEach((b) => b.setAttribute('aria-pressed', b.dataset.key === key ? 'true' : 'false'))
  if (key === 'all') {
    setText('headlineNum', RECORD.meshesPassed + ' of ' + RECORD.meshesTotal)
    setText('headlineText', 'test meshes where the picked cut took less time than the default tree, on held-out views (directions the cut was not chosen on).')
    return
  }
  const t = RECORD.sceneTypes.find((x) => x.id === key)
  if (!t) return
  setText('headlineNum', t.fasterPct)
  setText('headlineText', 'faster, as a median over the ' + t.label.toLowerCase() + ' meshes (3 or 4 per type) against the default tree. The gain is small on some types.')
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  fillRecorded()

  const typeBox = document.getElementById('typeBtns')
  const keys = [{ id: 'all', label: 'All meshes' }].concat(RECORD.sceneTypes)
  typeBox.innerHTML = ''
  for (const k of keys) {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = 'chip'
    b.dataset.key = k.id
    b.setAttribute('aria-pressed', 'false')
    b.textContent = k.label
    b.title = k.id === 'all' ? 'Show the gate result over all 26 meshes.' : 'Show the median gain for ' + k.label.toLowerCase() + ' meshes.'
    b.addEventListener('click', () => showHeadline(k.id))
    typeBox.appendChild(b)
  }
  showHeadline('all')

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

  const boxes = makeBoxes(CONFIG.boxes.count, CONFIG.boxes.seed, CONFIG.boxes.spread)
  const quantiles = CONFIG.positions
  const candidates = makeCandidates(boxes, DIRECTIONS, quantiles)
  // The default cut is a stand-in for the standard rule; the picked cut is a stand-in rule (see world/blocks.js).
  const defaultCut = makeDefaultCut(boxes)
  const pickedIndex = pickStandIn(boxes, candidates)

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
  const meshes = boxes.map((b, i) => {
    const mesh = BABYLON.MeshBuilder.CreateBox('box' + i, { width: 2 * b.h[0], height: 2 * b.h[1], depth: 2 * b.h[2] }, scene)
    mesh.position = new BABYLON.Vector3(b.c[0], b.c[1], b.c[2])
    mesh.isPickable = false
    return mesh
  })

  // The cut: a see-through wall at the chosen position, facing the chosen direction.
  const cutMat = new BABYLON.StandardMaterial('cutMat', scene)
  cutMat.specularColor = new BABYLON.Color3(0, 0, 0)
  cutMat.alpha = 0.35
  cutMat.backFaceCulling = false
  const cut = BABYLON.MeshBuilder.CreatePlane('cut', { width: 26, height: 8 }, scene)
  cut.material = cutMat
  cut.isPickable = false

  // mode: 'default' (the stand-in default cut), 'picked' (the stand-in picked cut), or 'custom' (the slider).
  const state = { mode: 'default', cand: CONFIG.start.candidate, play: false, step: 0 }
  const shown = new Int8Array(boxes.length).fill(-1)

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
    shown.fill(-1)
  }

  function currentCut() {
    if (state.mode === 'default') return defaultCut
    if (state.mode === 'picked') return candidates[pickedIndex]
    return candidates[state.cand - 1]
  }

  function cutLabel() {
    if (state.mode === 'default') return 'Default cut (stand-in)'
    if (state.mode === 'picked') return 'Picked cut (stand-in rule)'
    return 'Candidate cut ' + state.cand + ' of ' + candidates.length
  }

  // Recomputes the side of every box for the current cut, then the counters and the read-outs.
  function evaluate() {
    const cand = currentCut()
    const sides = classify(boxes, cand.n, cand.t)
    const counts = countSides(sides)

    for (let i = 0; i < boxes.length; i++) {
      const s = sides[i]
      if (shown[i] !== s) {
        meshes[i].material = mats[s]
        shown[i] = s
      }
    }

    const at = new BABYLON.Vector3(cand.n[0] * cand.t, 4, cand.n[2] * cand.t)
    cut.position = at
    cut.lookAt(at.add(new BABYLON.Vector3(cand.n[0], 0, cand.n[2])))

    setText('hudNear', String(counts[NEAR]))
    setText('hudFar', String(counts[FAR]))
    setText('hudCrossed', String(counts[CROSSED]))
    setText('hudCut', cutLabel())
    const total = boxes.length
    const bar = document.getElementById('hudBar')
    if (bar) {
      bar.children[0].style.width = (100 * counts[NEAR]) / total + '%'
      bar.children[1].style.width = (100 * counts[CROSSED]) / total + '%'
      bar.children[2].style.width = (100 * counts[FAR]) / total + '%'
    }
    setText('candOut', 'Cut ' + state.cand + ' of ' + candidates.length)
    const slider = document.getElementById('candSlider')
    if (slider && Number(slider.value) !== state.cand) slider.value = String(state.cand)

    const pressed = { default: 'btnDefault', picked: 'btnPicked' }
    for (const key of ['btnDefault', 'btnPicked']) {
      const el = document.getElementById(key)
      if (el) el.setAttribute('aria-pressed', 'false')
    }
    const on = pressed[state.mode]
    if (on) document.getElementById(on).setAttribute('aria-pressed', 'true')
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    setText('themeBtn', name === 'dark' ? 'Light' : 'Dark')
    evaluate()
  }

  function showStep(i) {
    state.step = i
    const s = STEPS[i]
    setText('tourTitle', s.title)
    setText('tourText', s.text)
    setText('tourTry', s.tryIt)
    state.mode = s.mode
    state.cand = s.candidate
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

  // Controls. Moving the slider switches to the custom cut.
  const slider = document.getElementById('candSlider')
  slider.max = String(candidates.length)
  slider.addEventListener('input', (e) => {
    state.mode = 'custom'
    state.cand = Number(e.target.value)
    evaluate()
  })
  document.getElementById('btnDefault').addEventListener('click', () => {
    state.mode = 'default'
    evaluate()
  })
  document.getElementById('btnPicked').addEventListener('click', () => {
    state.mode = 'picked'
    evaluate()
  })
  document.getElementById('btnNext').addEventListener('click', () => {
    state.mode = 'custom'
    state.cand = (state.cand % candidates.length) + 1
    evaluate()
  })
  document.getElementById('backBtn').addEventListener('click', () => showStep(Math.max(0, state.step - 1)))
  document.getElementById('nextBtn').addEventListener('click', () => showStep((state.step + 1) % STEPS.length))
  document.getElementById('themeBtn').addEventListener('click', () => setTheme(theme === 'dark' ? 'light' : 'dark'))

  applyColors()
  showStep(0)
  setTheme(theme)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + boxes.length + ' boxes')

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
