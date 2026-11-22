import { CONFIG } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { loadBunny, buildBunny } from '../world/bunny.js'
import { groundGrid, boxWire, planeMesh, solidBox, childBounds, liftBounds, LIFT } from '../world/planes.js'
import {
  bucketForDirection,
  meshBounds,
  sahIllustration,
  classifierIllustration,
  describePlane,
  countSides,
  BUCKETS,
  CELL_COLORS
} from '../systems/pick.js'
import { createResultsPanel } from '../ui/resultsPanel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'
import { initTheme, bindThemeButton, onTheme, currentTheme, SCENE } from '../ui/theme.js'
import { createLiveNetwork } from '../network/live.js'

// The four cell boxes: which split and which side each one is (used by the click inspector).
const CELL_INFO = {
  sahLow: { split: 'SAH', side: 'low' },
  sahHigh: { split: 'SAH', side: 'high' },
  clsLow: { split: 'Classifier', side: 'low' },
  clsHigh: { split: 'Classifier', side: 'high' }
}
const CELL_NAMES = Object.keys(CELL_INFO)

function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v))
}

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
  const panelHost = document.getElementById('panelHost')
  const stage = document.getElementById('stage')
  const statusHost = document.getElementById('statusHost')
  const canvas = document.getElementById('renderCanvas')

  initTheme()
  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  const scene = createScene(engine)

  const data = loadBunny()
  buildBunny(scene, data)
  const [ground, grid] = groundGrid(scene)
  const bounds = liftBounds(meshBounds(data.verts))
  const ext = [0, 1, 2].map((k) => bounds.max[k] - bounds.min[k])
  boxWire(scene, bounds)

  // Theme: scene colours follow the CSS theme. Applied now and on every toggle.
  function applySceneTheme(name) {
    const c = SCENE[name]
    scene.clearColor = BABYLON.Color4.FromHexString(c.clear + 'ff')
    scene.fogColor = BABYLON.Color3.FromHexString(c.fog)
    ground.material.diffuseColor = new BABYLON.Color3(c.ground[0], c.ground[1], c.ground[2])
    grid.color = new BABYLON.Color3(c.grid[0], c.grid[1], c.grid[2])
  }
  applySceneTheme(currentTheme())
  onTheme(applySceneTheme)
  bindThemeButton(document.getElementById('themeBtn'))

  document.getElementById('resetBtn').addEventListener('click', () => {
    const cam = scene.activeCamera
    cam.alpha = CONFIG.camera.alpha
    cam.beta = CONFIG.camera.beta
    cam.radius = CONFIG.camera.radius
    cam.setTarget(new BABYLON.Vector3(0, 0.05, 0))
  })

  const sah = sahIllustration(bounds)
  const sahPlane = planeMesh(scene, 'sahPlane', '#9aa3b5', bounds, sah.axis, sah.plane)

  const readout = createReadout(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  const totalTris = data.faces.length / 3
  const unlift = (axis) => (axis === 1 ? LIFT : 0)

  // Page state. stageNo is the pipeline stage (1 Input .. 4 Result); the DOM box is `stage` above.
  let stageNo = 1
  let cellsOn = false
  let shift = 0 // classifier cut shift, as a fraction of the box extent (illustration only)
  let shiftApplied = null
  let bucket = -1
  let clsMesh = null
  let cellMeshes = {}
  let lastCounts = null
  let lastCut = null
  const cellsBtn = document.getElementById('cellsBtn')

  // The real network (network/live.js). Until it has loaded, or if it cannot load, the cut stays the illustration.
  let liveNet = null
  let livePick = null
  let liveView = -1
  let liveBusy = false
  let liveApplied = null
  const liveStatus = document.getElementById('liveStatus')
  const liveViewLine = document.getElementById('liveView')
  const AXES = ['X', 'Y', 'Z']
  function pct(t) {
    return Math.round(t * 100) + ' %'
  }
  function describeLive(p) {
    const where = p.held
      ? 'view ' + p.view + ', held out (never seen in training)'
      : 'view ' + p.view + ', a training view (seen in training)'
    let text = 'Network pick for ' + where + ': cut ' + AXES[p.axis] + ' at ' + pct(p.t) + ' of the box (cell ' + p.id + '), in ' + p.ms.toFixed(1) + ' ms.'
    if (p.held) {
      text += p.recordedPick === p.id ? ' The recorded run picked the same cell.' : ' The recorded run picked cell ' + p.recordedPick + '.'
      text += ' Recorded tree cost: ' + (p.costs.cls / p.costs.sah).toFixed(4) + ' of SAH (the best cell: ' + (p.costs.best / p.costs.sah).toFixed(4) + ').'
    } else {
      text += ' No recorded pick for training views.'
    }
    return text
  }
  createLiveNetwork()
    .then(async (net) => {
      const check = await net.checkRecorded()
      liveNet = net
      liveStatus.innerHTML = '<strong>' + check.same + ' of ' + check.total + '</strong> held-out picks made here match the recorded run (the ' + net.meta.split.replace('_', ' ') + ' model, seed ' + net.meta.seed + '; ' + check.ms.toFixed(0) + ' ms for all ' + check.total + ' in your browser).'
      console.info('[live56] ONNX Runtime Web from ' + net.source + '; ' + check.same + '/' + check.total + ' recorded picks reproduced')
    })
    .catch((error) => {
      console.warn('[live56] ' + (error && error.message ? error.message : error))
      liveStatus.textContent = 'The live network could not load here (' + (error && error.message ? error.message : error) + '). The cut shown is the illustration.'
    })

  // Shows what the current stage asks for. Stage 1: mesh only. 2: both cuts and their cells.
  // 3: classifier cells highlighted, SAH dimmed. 4: classifier cells only (the result side).
  function applyStage() {
    const cellsVisible = cellsOn && stageNo >= 2
    sahPlane.setEnabled(stageNo === 2)
    if (clsMesh) clsMesh.setEnabled(stageNo === 2 || stageNo === 3)
    const sahOn = cellsVisible && stageNo <= 3
    const clsAlpha = stageNo >= 3 ? 0.34 : 0.16
    const sahAlpha = stageNo === 3 ? 0.04 : 0.16
    for (const name of CELL_NAMES) {
      const m = cellMeshes[name]
      if (!m) continue
      const isSah = CELL_INFO[name].split === 'SAH'
      m.setEnabled(isSah ? sahOn : cellsVisible)
      m.material.alpha = isSah ? sahAlpha : clsAlpha
    }
    cellsBtn.disabled = stageNo === 1
  }

  function setCellsOn(on) {
    cellsOn = on
    cellsBtn.textContent = on ? 'Hide cells' : 'Show cells'
    cellsBtn.setAttribute('aria-pressed', String(on))
    applyStage()
  }
  cellsBtn.addEventListener('click', () => setCellsOn(!cellsOn))

  function onStage(n) {
    const prev = stageNo
    stageNo = n
    // Entering the Structure stage shows the cells, unless the viewer already turned them off.
    if (prev === 1 && n >= 2 && !cellsOn) setCellsOn(true)
    else applyStage()
  }

  function onShift(fraction) {
    shift = fraction
    refresh()
  }

  const panel = createResultsPanel(panelHost, { onStage, onShift })

  // Re-place the classifier illustration and the cells only when the camera moves into another bucket
  // or the cut shift changes.
  function refresh() {
    const cam = scene.activeCamera
    const id = bucketForDirection(cam.position.subtract(cam.target).asArray())
    if (liveNet && !liveBusy) {
      const near = liveNet.nearestView(cam.position.asArray())
      if (near.view !== liveView) {
        liveBusy = true
        liveView = near.view
        liveNet.pickFor(near.view).then((p) => {
          livePick = p
          liveBusy = false
          liveViewLine.textContent = describeLive(p) + ' (' + near.angleDeg.toFixed(1) + '° from your camera)'
        }, (error) => {
          liveBusy = false
          console.warn('[live56] ' + error)
        })
      }
    }
    if (id === bucket && shift === shiftApplied && livePick === liveApplied) return
    bucket = id
    shiftApplied = shift
    liveApplied = livePick

    const cls = livePick ? { axis: livePick.axis, t: livePick.t } : classifierIllustration(id, bounds)
    cls.t = clamp(cls.t + shift, livePick ? 0 : 0.05, livePick ? 1 : 0.95)
    cls.plane = bounds.min[cls.axis] + cls.t * ext[cls.axis]

    if (clsMesh) clsMesh.dispose()
    clsMesh = planeMesh(scene, 'clsPlane', '#ffb454', bounds, cls.axis, cls.plane)

    for (const name of CELL_NAMES) if (cellMeshes[name]) cellMeshes[name].dispose()
    const sahCh = childBounds(bounds, sah.axis, sah.plane)
    const clsCh = childBounds(bounds, cls.axis, cls.plane)
    cellMeshes = {
      sahLow: solidBox(scene, 'sahLow', sahCh.low, CELL_COLORS.sah[0]),
      sahHigh: solidBox(scene, 'sahHigh', sahCh.high, CELL_COLORS.sah[1]),
      clsLow: solidBox(scene, 'clsLow', clsCh.low, CELL_COLORS.cls[0]),
      clsHigh: solidBox(scene, 'clsHigh', clsCh.high, CELL_COLORS.cls[1])
    }
    for (const name of CELL_NAMES) cellMeshes[name].isPickable = true

    const sahCount = countSides(data.verts, data.faces, sah.axis, sah.plane - unlift(sah.axis))
    const clsCount = countSides(data.verts, data.faces, cls.axis, cls.plane - unlift(cls.axis))
    lastCounts = { sah: sahCount, cls: clsCount }
    lastCut = { sah: sah, cls: cls }
    readout.update({
      bucket: BUCKETS[id].label,
      sah: ['X', 'Y', 'Z'][sah.axis] + ' at 50 % (illustration)',
      cls: describePlane(cls) + (livePick ? (shift ? ' (network pick, moved by your shift)' : ' (network pick)') : ' (illustration)'),
      view: livePick ? livePick.view + (livePick.held ? ' (held out)' : ' (training)') : '',
      rec: livePick && livePick.held ? 'cell ' + livePick.recordedPick + ', ' + (livePick.costs.cls / livePick.costs.sah).toFixed(4) + ' of SAH' : livePick ? 'none (training view)' : '',
      sahCount: sahCount,
      clsCount: clsCount
    })
    applyStage()
  }

  // Click a box: its split, side and triangle count (illustration; counts are from the bunny triangles).
  scene.onPointerObservable.add((pointer) => {
    if (pointer.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    if (stageNo === 1 || !lastCut) return
    const hit = scene.pick(scene.pointerX, scene.pointerY, (m) => CELL_NAMES.indexOf(m.name) >= 0)
    if (!hit || !hit.hit || !hit.pickedMesh) {
      panel.setInspector('No box under the pointer. Click inside one of the translucent boxes.')
      return
    }
    const info = CELL_INFO[hit.pickedMesh.name]
    const isSah = info.split === 'SAH'
    const n = isSah ? lastCounts.sah[info.side] : lastCounts.cls[info.side]
    const cut = isSah ? lastCut.sah : lastCut.cls
    panel.setInspector(
      info.split + ' split, ' + info.side + ' side: ' + n + ' of ' + totalTris + ' triangles (cut ' + describePlane(cut) + '). Illustration.'
    )
  })

  // Stage 1 at start. The first render frame places the cuts and cells.
  applyStage()
  setCellsOn(false)

  scene.onBeforeRenderObservable.add(() => {
    refresh()
    status.tick()
  })

  startLoop(engine, scene, canvas, () => {})
}

main().catch((error) => {
  console.error(error)
  showError('This page could not start: ' + (error && error.message ? error.message : error))
})
