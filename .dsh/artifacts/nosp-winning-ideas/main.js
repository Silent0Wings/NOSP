import { CONFIG } from './config/constants.js'
import { loadBabylon, loadScript, createEngine } from './engine.js'
import { createScene, disposeScene } from './scene.js'
import { startLoop } from './loop.js'
import { loadBunny, buildBunny } from './bunny.js'
import { createSplitGizmo, groundGrid } from './gizmo.js'
import { bucketForDirection, pickForBucket, meshBounds, splitBounds, splitTriangleCounts, describePick } from './pick.js'
import { createViewPanel } from './viewPanel.js'
import { createReadout, createStatusBar } from './readout.js'

function showError(message) {
  const app = document.getElementById('app')
  if (!app) return
  const box = document.createElement('div')
  box.className = 'b3d-error'
  box.textContent = message
  app.appendChild(box)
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
  const VERTS = data.verts
  const FACES = data.faces
  const bunny = buildBunny(scene, data)
  const world = groundGrid(scene)
  const gizmo = createSplitGizmo(scene)
  const bounds = meshBounds(VERTS)

  const readout = createReadout(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  let selected = null
  let panel = null

  function paint(meshRow, depth) {
    if (!meshRow) return
    const cam = scene.activeCamera
    const camDir = cam.position.subtract(cam.target).asArray()
    const bucket = bucketForDirection(camDir)
    const pick = pickForBucket(bucket)
    const split = splitBounds(bounds, pick)
    const counts = splitTriangleCounts(VERTS, FACES, split.axis, split.plane, pick.sign)

    const levels = []
    if (depth >= 2) {
      for (const side of [split.near, split.far]) {
        levels.push({ bounds: side, alpha: 0.0 })
      }
    }
    gizmo.show(levels, { axis: split.axis, plane: split.plane })

    readout.update({
      mesh: meshRow.label,
      bucket,
      split: describePick(pick),
      depth,
      ratio: meshRow.counted,
      ci: meshRow.ci,
      triangles: counts
    })
    if (panel) panel.highlightBucket(bucket)
  }

  panel = createViewPanel(panelWrap, {
    onSelect: (row, depth) => {
      selected = row
      paint(row, depth)
    },
    onToggleDepth: (depth) => {
      if (selected) paint(selected, depth)
    }
  })

  let lastBucket = -1
  scene.onAfterRenderObservable.add(() => {
    status.tick()
    const cam = scene.activeCamera
    if (!cam) return
    const dir = cam.position.subtract(cam.target).asArray()
    const bucket = bucketForDirection(dir)
    if (bucket !== lastBucket) {
      lastBucket = bucket
      if (panel) panel.highlightBucket(bucket)
    }
  })

  scene.onKeyboardObservable.add((info) => {
    if (
      info.type === BABYLON.KeyboardEventTypes.KEYDOWN &&
      info.event.ctrlKey &&
      info.event.shiftKey &&
      (info.event.key === 'I' || info.event.key === 'i')
    ) {
      const v = CONFIG.babylonVersion
      loadScript('https://cdn.babylonjs.com/v' + v + '/inspector/babylon.inspector.bundle.js')
        .then(() => scene.debugLayer.show({ overlay: true }))
        .catch((error) => console.warn('[scene3d] inspector unavailable', error.message))
    }
  })

  const stopLoop = startLoop(engine, scene, canvas)
  panel.select('crytek_sponza')
  console.info('[scene3d] ready with ' + FACES.length / 3 + ' triangles')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    panel.dispose()
    readout.dispose()
    status.dispose()
    gizmo.dispose()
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
