import { CONFIG, THEMES } from './config.js'
import { loadBabylon, createEngine } from './engine.js'
import { initialTheme, applyTheme, storeTheme } from './theme.js'
import { buildShapes, drawnIds, checkDifferences, scopeCatchesFault, totals } from './logic.js'

// The guided walk: each step sets the two switches. Plain sentences.
const STEPS = [
  {
    title: 'Each object uses its own list',
    text: 'Every object draws the parts of its own list. Nothing is missing, so the picture is complete.',
    list: 'own',
    scope: 'one'
  },
  {
    title: 'The fault: every object uses the last list',
    text:
      'The torus is the last object, so its list is used for all of them. The torus stays complete. The cube and the sphere lose every part that the torus list does not name. Those parts show as grey outlines.',
    list: 'last',
    scope: 'one'
  },
  {
    title: 'Two ways to check it',
    text:
      'A check that looks at one object finds nothing, because one object has only its own table. A check that looks at all the objects finds the missing parts. Press "one object" to see the difference.',
    list: 'last',
    scope: 'all'
  }
]

const shapes = buildShapes()
const state = { list: CONFIG.defaultList, scope: CONFIG.defaultScope, step: 0, theme: 'dark' }
const $ = (id) => document.getElementById(id)

let B = null
let engine = null
let scene = null
let mats = null
const objects = []

const TICK =
  '<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#2f9e63"/><path d="M6.5 12.5l3.6 3.6 7.4-7.6" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
const CROSS =
  '<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#d1462f"/><path d="M8 8l8 8M16 8l-8 8" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/></svg>'

function buildScene(canvas) {
  scene = new B.Scene(engine)
  const camera = new B.ArcRotateCamera('cam', -Math.PI / 2, 1.1, 19, new B.Vector3(0, 1.3, 0), scene)
  camera.attachControl(canvas, true)
  camera.lowerRadiusLimit = 9
  camera.upperRadiusLimit = 34
  camera.lowerBetaLimit = 0.25
  camera.upperBetaLimit = 1.5
  camera.wheelPrecision = 40

  const hemi = new B.HemisphericLight('hemi', new B.Vector3(0.3, 1, -0.4), scene)
  hemi.intensity = 0.95

  const ground = B.MeshBuilder.CreateGround('ground', { width: 30, height: 12 }, scene)
  mats = {
    ground: new B.StandardMaterial('matGround', scene),
    drawn: new B.StandardMaterial('matDrawn', scene),
    ghost: new B.StandardMaterial('matGhost', scene)
  }
  mats.ghost.wireframe = true
  mats.ghost.disableLighting = true
  ground.material = mats.ground

  shapes.forEach((shape, o) => {
    const root = new B.TransformNode('object' + o, scene)
    root.position.x = (o - 1) * CONFIG.spacing
    const parts = shape.parts.map((p) => {
      const solid = B.MeshBuilder.CreateBox('solid' + o + '_' + p.id, { size: CONFIG.partSize }, scene)
      solid.parent = root
      solid.position = new B.Vector3(p.x, p.y, p.z)
      solid.material = mats.drawn
      const ghost = B.MeshBuilder.CreateBox('ghost' + o + '_' + p.id, { size: CONFIG.partSize + 0.08 }, scene)
      ghost.parent = root
      ghost.position = new B.Vector3(p.x, p.y, p.z)
      ghost.material = mats.ghost
      ghost.isPickable = false
      return { id: p.id, solid, ghost }
    })
    objects.push({ root, parts })
  })
  applyPalette()
}

function applyPalette() {
  const p = THEMES[state.theme] || THEMES.dark
  const c = B.Color3.FromHexString(p.clear)
  scene.clearColor = new B.Color4(c.r, c.g, c.b, 1)
  mats.ground.diffuseColor = B.Color3.FromHexString(p.ground)
  mats.ground.specularColor = new B.Color3(0, 0, 0)
  mats.drawn.diffuseColor = B.Color3.FromHexString(p.drawn)
  mats.drawn.specularColor = new B.Color3(0.15, 0.15, 0.15)
  mats.ghost.emissiveColor = B.Color3.FromHexString(p.missing)
}

function setPressed(selector, attr, value) {
  document.querySelectorAll(selector).forEach((b) => {
    b.setAttribute('aria-pressed', b.dataset[attr] === value ? 'true' : 'false')
  })
}

function renderStep() {
  const step = STEPS[state.step]
  $('stepTitle').textContent = 'Step ' + (state.step + 1) + ' of ' + STEPS.length + ': ' + step.title
  $('stepText').textContent = step.text
  document.querySelectorAll('#stepDots .tour-dot').forEach((d, i) => d.classList.toggle('on', i === state.step))
  $('backBtn').disabled = state.step === 0
  $('nextBtn').disabled = state.step === STEPS.length - 1
}

function goStep(n) {
  state.step = Math.max(0, Math.min(STEPS.length - 1, n))
  state.list = STEPS[state.step].list
  state.scope = STEPS[state.step].scope
  render()
}

function render() {
  // Scene: a part is drawn (solid) or missing (grey outline) from the list mode.
  objects.forEach((obj, o) => {
    const drawn = new Set(drawnIds(shapes, o, state.list))
    obj.parts.forEach((part) => {
      const d = drawn.has(part.id)
      part.solid.setEnabled(d)
      part.ghost.setEnabled(!d)
    })
  })

  // Counters.
  const t = totals(shapes, state.list)
  $('hudDrawn').textContent = t.drawn
  $('hudAll').textContent = t.all
  $('hudMissing').textContent = t.missing
  $('hudBar').style.width = ((t.drawn / t.all) * 100).toFixed(1) + '%'
  $('hudObjects').innerHTML = ''
  t.perObject.forEach((row) => {
    const line = document.createElement('div')
    line.className = 'hud-obj'
    line.textContent = row.name + ': ' + row.drawn + ' of ' + row.count + ' drawn, ' + row.missing + ' missing'
    $('hudObjects').appendChild(line)
  })

  // Self-check.
  const c = checkDifferences(shapes, state.scope, state.list)
  const catches = scopeCatchesFault(state.scope)
  $('checkIcon').innerHTML = catches ? TICK : CROSS
  $('checkVerdict').textContent = catches
    ? 'Yes: this check catches the fault.'
    : 'No: with one object this check cannot see the fault.'
  $('checkDiff').textContent = c.differing
  $('checkNote').textContent =
    state.scope === 'one'
      ? 'One object has one table, so this check always finds 0 differing parts.'
      : 'Parts drawn with a list that is not the object’s own, compared with its full list.'

  setPressed('[data-list]', 'list', state.list)
  setPressed('[data-scope]', 'scope', state.scope)
  renderStep()
}

function setTheme(name) {
  state.theme = name
  applyTheme(name)
  storeTheme(name)
  $('themeBtn').textContent = name === 'dark' ? 'Light' : 'Dark'
  if (scene) applyPalette()
}

function wire() {
  $('backBtn').addEventListener('click', () => goStep(state.step - 1))
  $('nextBtn').addEventListener('click', () => goStep(state.step + 1))
  document.querySelectorAll('#stepDots .tour-dot').forEach((d, i) => {
    d.addEventListener('click', () => goStep(i))
    d.style.cursor = 'pointer'
  })
  document.querySelectorAll('[data-list]').forEach((b) =>
    b.addEventListener('click', () => {
      state.list = b.dataset.list
      render()
    })
  )
  document.querySelectorAll('[data-scope]').forEach((b) =>
    b.addEventListener('click', () => {
      state.scope = b.dataset.scope
      render()
    })
  )
  $('themeBtn').addEventListener('click', () => setTheme(state.theme === 'dark' ? 'light' : 'dark'))
}

function showError(message) {
  const box = document.createElement('div')
  box.className = 'scene-error'
  box.textContent = 'The 3D picture could not start: ' + message + '. The text and the recorded numbers still apply.'
  $('stage').appendChild(box)
}

async function start() {
  const t = initialTheme()
  state.theme = t
  applyTheme(t)
  $('themeBtn').textContent = t === 'dark' ? 'Light' : 'Dark'
  wire()
  try {
    await loadBabylon()
    B = window.BABYLON
    const canvas = $('renderCanvas')
    const made = await createEngine(canvas)
    engine = made.engine
    buildScene(canvas)
    goStep(0)
    engine.runRenderLoop(() => scene.render())
    window.addEventListener('resize', () => engine.resize())
  } catch (error) {
    showError(error.message)
    render()
  }
}

start()
