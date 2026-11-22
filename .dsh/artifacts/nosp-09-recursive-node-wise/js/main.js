import { CONFIG } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene, disposeScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { loadBunny, buildBunny } from '../world/bunny.js'
import { createSplitTree, groundGrid } from '../world/gizmo.js'
import { bucketForDirection, meshBounds, buildRecursiveSplits, normalize, countInside } from '../systems/recursion.js'
import { createViewPanel } from '../ui/viewPanel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'
import { currentTheme, applyTheme } from '../ui/theme.js'

function showError(message) {
  const host = document.getElementById('stage')
  if (!host) return
  const box = document.createElement('div')
  box.className = 'scene-error'
  box.setAttribute('role', 'alert')
  box.textContent = message
  host.appendChild(box)
}

async function main() {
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
  const world = groundGrid(scene)
  const tree = createSplitTree(scene)
  const bounds = meshBounds(data.verts)

  const readout = createReadout(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  const theme = applyTheme(currentTheme())
  // Stage 2 (structure) is the default, so the first view keeps the cells on.
  const state = { run: '09', depth: 2, cells: true, dir: null, stage: 2 }
  // Cells of the current view, for the picked-cell readout.
  let lastCells = []

  // Stage colours follow the theme: background, fog and ground grid.
  function applyStageTheme(t) {
    const p = CONFIG.stageTheme[t] || CONFIG.stageTheme.dark
    scene.clearColor = BABYLON.Color4.FromHexString(p.clear + 'ff')
    scene.fogColor = BABYLON.Color3.FromHexString(p.clear)
    world[0].material.diffuseColor = new BABYLON.Color3(p.ground[0], p.ground[1], p.ground[2])
    world[1].color = new BABYLON.Color3(p.grid[0], p.grid[1], p.grid[2])
  }

  function resetView() {
    const cam = scene.activeCamera
    cam.alpha = CONFIG.camera.alpha
    cam.beta = CONFIG.camera.beta
    cam.radius = CONFIG.camera.radius
    cam.setTarget(new BABYLON.Vector3(0, 0.05, 0))
  }

  function viewDir() {
    const cam = scene.activeCamera
    return cam.position.subtract(cam.target).asArray()
  }

  // Redraw the cells and splits for the side the camera looks from.
  function paint() {
    const dir = viewDir()
    const bucket = bucketForDirection(dir)
    const built = buildRecursiveSplits(bounds, state.depth, bucket, dir)
    lastCells = built.cells
    if (state.cells) tree.show(built.levels, built.cells)
    readout.update({ bucket, depth: state.depth, levels: built.levels, cells: built.cells })
    panel.highlightBucket(bucket)
    state.dir = normalize(dir)
  }

  // Stage effects: 1 hides the structure, 2 and 4 show it, 3 dims the far half.
  function applyStage(n) {
    panel.setCells(n !== 1, true)
    tree.setFarDim(n === 3)
  }

  function cellLines(meta) {
    const b = meta.bounds
    const size = [0, 1, 2].map((i) => (b.max[i] - b.min[i]).toFixed(2)).join(' × ')
    return [
      'Cell ' + (meta.index + 1) + ' of ' + lastCells.length + ' · ' + (meta.side === 'near' ? 'near half (faces camera)' : 'far half'),
      'Size ' + size + ' scene units',
      'Mesh vertices inside: ' + countInside(data.verts, b) + ' (counted in the page, not recorded)'
    ]
  }

  const panel = createViewPanel(panelWrap, {
    initialRun: state.run,
    initialDepth: state.depth,
    initialCells: state.cells,
    initialStage: state.stage,
    initialTheme: theme,
    onRun: (key) => {
      state.run = key
    },
    onDepth: (depth) => {
      state.depth = depth
      readout.clearPick()
      paint()
    },
    onCells: (on) => {
      state.cells = on
      tree.setVisible(on)
      if (on) {
        paint()
      } else {
        tree.clear()
        readout.clearPick()
      }
    },
    onStage: (n) => {
      state.stage = n
      applyStage(n)
    },
    onReset: resetView,
    onTheme: (t) => applyStageTheme(t)
  })

  applyStageTheme(theme)
  tree.setVisible(state.cells)

  // Click a cell on the stage to inspect it (a click, not an orbit drag).
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERTAP) return
    const hit = info.pickInfo && info.pickInfo.hit ? info.pickInfo.pickedMesh : null
    if (!hit || !hit.metadata || !hit.metadata.bounds) return
    readout.showPick(cellLines(hit.metadata))
  })

  // Repaint when the camera has turned by more than about 4 degrees, so the cells re-split as the
  // user orbits.
  scene.onAfterRenderObservable.add(() => {
    if (!scene.activeCamera) return
    const d = normalize(viewDir())
    const s = state.dir
    const moved = !s || d[0] * s[0] + d[1] * s[1] + d[2] * s[2] < 0.998
    if (moved) paint()
  })

  const stopLoop = startLoop(engine, scene, canvas)
  paint()
  console.info('[scene3d] ready with ' + data.faces.length / 3 + ' triangles')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    panel.dispose()
    readout.dispose()
    status.dispose()
    tree.dispose()
    for (const m of world) m.dispose()
    bunny.dispose()
    disposeScene(scene, engine)
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  showError('3D scene failed to start: ' + detail)
})
