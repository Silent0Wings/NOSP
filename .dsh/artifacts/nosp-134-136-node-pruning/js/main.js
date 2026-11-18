import { CONFIG, palette } from '../config/constants.js'
import { TOUR } from '../config/dataset.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { MESH } from '../world/data_groups.js'
import { buildGroups } from '../world/groups.js'
import { buildTree } from '../world/tree.js'
import { classify, removedPerView, nearestView, viewDirection, bestViewInShell, wholeDrawUs } from '../systems/state.js'
import { createPanel } from '../ui/panel.js'

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'b3d-error'
  note.textContent = message
  box.appendChild(note)
}

// Distance shell (0 near, 1 middle, 2 far) that a page-camera radius stands for.
function shellOfRadius(radius) {
  const split = CONFIG.camera.shellSplit
  return radius < split[0] ? 0 : radius < split[1] ? 1 : 2
}

async function main() {
  const canvas = document.getElementById('renderCanvas')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)
  const scene = createScene(engine, canvas)
  scene.clearColor = BABYLON.Color4.FromHexString(palette(theme).clear + 'ff')
  const cam = scene.activeCamera
  const centre = new BABYLON.Vector3(MESH.rigCentre[0], MESH.rigCentre[1], MESH.rigCentre[2])

  const groups = buildGroups(scene)
  const tree = buildTree(scene)
  tree.setTheme(theme)

  // The page opens on step 1 with idea 136, the only one whose rule changed a network.
  const state = { idea: '136', seed: '7', arm: 'whole', view: 0, boxes: false }
  const show = CONFIG.categories.map(() => true)
  let step = 0
  let panel = null

  function refresh() {
    const result = classify(state.idea, state.seed, state.arm, state.view)
    groups.update(result.cat, show)
    panel.update({
      state,
      step,
      counts: result.counts,
      shell: shellOfRadius(cam.radius),
      perView: removedPerView(state.idea, state.seed),
      wholeUs: wholeDrawUs(state.idea)
    })
  }

  // ---- camera moves made by the page (tour steps, distance buttons). A drag or a scroll cancels them. ----
  let fly = null
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches

  function cameraDir() {
    return cam.position.subtract(centre).normalize()
  }

  function placeCamera(dir, radius) {
    cam.setTarget(centre.clone())
    cam.setPosition(centre.add(dir.scale(radius)))
  }

  // dir: unit BABYLON.Vector3 or null (keep the direction). radius: number.
  function flyTo(dir, radius) {
    const toDir = dir || cameraDir()
    if (reduced) {
      placeCamera(toDir, radius)
      return
    }
    fly = { fromDir: cameraDir(), toDir, fromRadius: cam.radius, toRadius: radius, start: performance.now(), ms: 600 }
  }

  scene.onBeforeRenderObservable.add(() => {
    if (!fly) return
    const t = Math.min(1, (performance.now() - fly.start) / fly.ms)
    const k = t * t * (3 - 2 * t)
    const dir = BABYLON.Vector3.Lerp(fly.fromDir, fly.toDir, k).normalize()
    placeCamera(dir, fly.fromRadius + (fly.toRadius - fly.fromRadius) * k)
    if (t >= 1) fly = null
  })
  canvas.addEventListener('pointerdown', () => (fly = null))
  canvas.addEventListener('wheel', () => (fly = null), { passive: true })

  // ---- the viewer drives the scene: the nearest recorded camera to the page camera is the one shown ----
  let lastShell = -1
  scene.onAfterRenderObservable.add(() => {
    const d = cam.position.subtract(centre)
    const shell = shellOfRadius(d.length())
    const view = nearestView(d.x, d.y, d.z, shell)
    if (view !== state.view || shell !== lastShell) {
      state.view = view
      lastShell = shell
      refresh()
    }
  })

  function setBoxes(on) {
    state.boxes = on
    tree.setDepth(on ? CONFIG.treeDepth : 0)
  }

  // Enter a tour step: set the switches the step needs and move the camera. The viewer can change all of it after.
  function enterStep(index) {
    step = index
    const s = TOUR[index].scene
    state.arm = s.arm
    if (s.seed) state.seed = s.seed
    setBoxes(!!s.boxes)
    let dir = null
    if (s.best) {
      const v = viewDirection(bestViewInShell(s.bestIdea || state.idea, state.seed, s.shell))
      dir = new BABYLON.Vector3(v[0], v[1], v[2])
    }
    flyTo(dir, CONFIG.camera.shellRadius[s.shell])
    refresh()
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    scene.clearColor = BABYLON.Color4.FromHexString(palette(name).clear + 'ff')
    tree.setTheme(name)
    panel.setTheme(name)
  }

  panel = createPanel({
    onStep: (delta) => enterStep(Math.max(0, Math.min(TOUR.length - 1, step + delta))),
    onIdea: (id) => {
      state.idea = id
      refresh()
    },
    onArm: (arm) => {
      state.arm = arm
      refresh()
    },
    onShell: (shell) => flyTo(null, CONFIG.camera.shellRadius[shell]),
    onSeed: (seed) => {
      state.seed = seed
      refresh()
    },
    onBoxes: (on) => {
      setBoxes(on)
      refresh()
    },
    onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
  })
  panel.setTheme(theme)
  enterStep(0)

  // Left / Right arrow keys step the tour when no control has the focus.
  window.addEventListener('keydown', (event) => {
    const tag = (event.target && event.target.tagName) || ''
    if (tag === 'INPUT' || tag === 'BUTTON' || tag === 'SUMMARY' || tag === 'A') return
    if (event.key === 'ArrowRight') enterStep(Math.min(TOUR.length - 1, step + 1))
    if (event.key === 'ArrowLeft') enterStep(Math.max(0, step - 1))
  })

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + groups.count + ' tree leaves')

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
