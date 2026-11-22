import { IDEAS } from '../config/dataset.js'
import { CONFIG, STAGE_NAMES } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene, disposeScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { loadBunny, buildBunny } from '../world/bunny.js'
import { createLayers, groundGrid, applyTheme } from '../world/layers.js'
import {
  meshBounds,
  rootSplit,
  normalize,
  dot,
  sideLabel,
  AXIS_NAMES,
  localSplit,
  countTriangles
} from '../systems/splits.js'
import { createResults } from '../ui/results.js'
import { createReadout, createStatusBar } from '../ui/readout.js'

// The bunny sits 0.02 above the origin (world/bunny.js), so the bounds are lifted to match.
const MESH_LIFT = 0.02
const THEME_KEY = 'nosp-theme'

function showError(message) {
  const host = document.getElementById('stage')
  if (!host) return
  const box = document.createElement('div')
  box.className = 'scene-error'
  box.setAttribute('role', 'alert')
  box.textContent = message
  host.appendChild(box)
}

// Storage can be blocked (private windows, cleared site data): every access is guarded.
function storedTheme() {
  try {
    return localStorage.getItem(THEME_KEY)
  } catch (error) {
    return null
  }
}

function saveTheme(theme) {
  try {
    localStorage.setItem(THEME_KEY, theme)
  } catch (error) {
    // Not stored; the choice still applies for this page view.
  }
}

function systemTheme() {
  try {
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  } catch (error) {
    return 'dark'
  }
}

function initialTheme() {
  const stored = storedTheme()
  return stored === 'light' || stored === 'dark' ? stored : systemTheme()
}

async function main() {
  document.documentElement.dataset.theme = initialTheme()

  const panelWrap = document.getElementById('panelHost')
  const stage = document.getElementById('stage')
  const statusHost = document.getElementById('statusHost')
  const canvas = document.getElementById('renderCanvas')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  const scene = createScene(engine)

  const data = loadBunny()
  const bunny = buildBunny(scene, data)
  const ground = groundGrid(scene)
  const layers = createLayers(scene)
  const bounds = meshBounds(data.verts, MESH_LIFT)

  const readout = createReadout(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  // stage: 1 input, 2 structure (default, the same view as before), 3 decision, 4 result.
  // rootT: the root cut position. It starts at the recorded value and the slider can move it
  // (illustration only; the recorded numbers do not change).
  // pick: the text for the cell the user clicked, or null.
  const state = {
    mode: 'global',
    idea: IDEAS[0].id,
    seed: 1337,
    cells: true,
    theme: document.documentElement.dataset.theme,
    stage: 2,
    rootT: IDEAS[0].fixedRootT,
    pick: null
  }
  applyTheme(scene, ground, state.theme)

  function currentRun() {
    return IDEAS.find((i) => i.id === state.idea)
  }

  const rootCache = new Map()
  function currentRoot() {
    const run = currentRun()
    const key = run.id + ':' + run.fixedRootAxis + ':' + state.rootT
    if (!rootCache.has(key)) rootCache.set(key, rootSplit(bounds, run.fixedRootAxis, state.rootT))
    return rootCache.get(key)
  }

  // Triangles on each side of the root cut, computed from the bunny's own faces.
  const shareCache = new Map()
  function currentShares() {
    const cut = currentRoot()
    const key = currentRun().id + ':' + cut.axis + ':' + cut.plane
    if (!shareCache.has(key)) {
      const counts = countTriangles(data.verts, data.faces, cut.axis, cut.plane, MESH_LIFT)
      const total = counts.low + counts.high || 1
      shareCache.set(key, { counts, low: counts.low / total, high: counts.high / total })
    }
    return shareCache.get(key)
  }

  function viewDir() {
    const cam = scene.activeCamera
    return normalize(cam.position.subtract(cam.target).asArray())
  }

  let lastDir = null
  function localLabel(dir) {
    const cut = currentRoot()
    const a = localSplit(cut.low, dir).axis
    const b = localSplit(cut.high, dir).axis
    return 'low cell ' + AXIS_NAMES[a] + ' · high cell ' + AXIS_NAMES[b]
  }

  // Stage 1 shows the mesh alone. Stages 2 and 4 show the root cut and cells. Stage 3 shows the
  // below-root cuts for the current view (illustration).
  function drawScene(dir) {
    if (state.stage === 1) {
      layers.clear()
      return
    }
    layers.show({
      mode: state.mode,
      showCells: state.cells,
      rootSplit: currentRoot(),
      viewDir: dir,
      shares: currentShares()
    })
  }

  function describePick(side) {
    const cut = currentRoot()
    const shares = currentShares()
    const tris = side === 'low' ? shares.counts.low : shares.counts.high
    const share = side === 'low' ? shares.low : shares.high
    return side + ' cell · ' + tris.toLocaleString('en-US') + ' triangles · ' + (share * 100).toFixed(1) +
      ' % of mesh · axis ' + AXIS_NAMES[cut.axis] + ' at t = ' + cut.t.toFixed(2)
  }

  function pushReadout(dir) {
    const run = currentRun()
    const cut = currentRoot()
    const counts = currentShares().counts
    const recorded = Math.abs(state.rootT - run.fixedRootT) < 1e-9
    readout.update({
      mode: state.mode,
      stage: state.stage + ' · ' + STAGE_NAMES[state.stage - 1],
      root: 'axis ' + AXIS_NAMES[cut.axis] + ' at t = ' + state.rootT.toFixed(2) +
        (recorded ? ' (recorded, all views)' : ' (moved, illustration)'),
      cells: state.cells
        ? 'low ' + counts.low.toLocaleString('en-US') + ' · high ' + counts.high.toLocaleString('en-US') + ' triangles'
        : 'cells hidden',
      side: sideLabel(dir),
      local: state.mode === 'local' && state.cells ? localLabel(dir) : 'off',
      pick: state.pick || 'click a cell in the scene',
      run: run.shortTitle + ' · seed ' + state.seed
    })
  }

  // Layers are rebuilt when the mode, cells, stage, cut or run change, and in local mode as the
  // camera moves (the local cuts depend on the view). The root cut and the shares do not depend on the view.
  function refresh(force) {
    const dir = viewDir()
    const moved = !lastDir || dot(dir, lastDir) < 0.9995
    if (!force && !moved) return
    if (force || state.mode === 'local') drawScene(dir)
    lastDir = dir
    pushReadout(dir)
  }

  const results = createResults(panelWrap, {
    onMode(mode) {
      state.mode = mode
      results.setState(state)
      refresh(true)
    },
    onIdea(id) {
      state.idea = id
      state.rootT = currentRun().fixedRootT
      state.pick = null
      results.setState(state)
      refresh(true)
    },
    onSeed(seed) {
      state.seed = seed
      results.setState(state)
      refresh(true)
    },
    onCells(on) {
      state.cells = on
      state.pick = null
      results.setState(state)
      refresh(true)
    },
    onStage(stage) {
      state.stage = stage
      // Stage 3 shows the below-root cuts; the other stages show the root cut and cells.
      state.mode = stage === 3 ? 'local' : 'global'
      results.setState(state)
      refresh(true)
    },
    onRootT(t) {
      state.rootT = t
      state.pick = null
      results.setState(state)
      refresh(true)
    },
    onReset() {
      const cam = scene.activeCamera
      cam.alpha = CONFIG.camera.alpha
      cam.beta = CONFIG.camera.beta
      cam.radius = CONFIG.camera.radius
      cam.setTarget(new BABYLON.Vector3(0, 0.05, 0))
      refresh(false)
    },
    onTheme() {
      const next = state.theme === 'light' ? 'dark' : 'light'
      state.theme = next
      document.documentElement.dataset.theme = next
      saveTheme(next)
      applyTheme(scene, ground, next)
      results.setState(state)
    }
  })
  results.setState(state)

  // Click a cell to show its numbers. Only cells are picked; the bunny and the planes are skipped.
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const hit = scene.pick(scene.pointerX, scene.pointerY, (m) => !!(m.metadata && m.metadata.side))
    state.pick = hit && hit.hit && hit.pickedMesh ? describePick(hit.pickedMesh.metadata.side) : null
    pushReadout(viewDir())
  })

  scene.onAfterRenderObservable.add(() => {
    status.tick()
    if (scene.activeCamera) refresh(false)
  })

  const stopLoop = startLoop(engine, scene, canvas)
  refresh(true)
  console.info('[scene3d] ready with ' + data.faces.length / 3 + ' triangles')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    results.dispose()
    readout.dispose()
    status.dispose()
    layers.dispose()
    for (const m of ground) m.dispose()
    bunny.dispose()
    disposeScene(scene, engine)
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  showError('3D scene failed to start: ' + detail)
})
