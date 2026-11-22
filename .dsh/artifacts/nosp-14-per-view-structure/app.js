import { CONFIG, SCENE_CLEAR } from './config/constants.js'
import { RUN } from './config/dataset.js'
import { POSE_DIRS } from './config/poses.js'
import { ENTRANTS, WINNERS } from './config/winners.js'
import { loadBabylon, createEngine } from './core/engine.js'
import { createScene, disposeScene } from './core/scene.js'
import { startLoop } from './core/loop.js'
import { loadBunny, buildBunny } from './world/bunny.js'
import { buildPoseCloud, buildMarker, placeMarker } from './world/viewSphere.js'
import { buildCells, disposeCells, familyOf, labelOf } from './world/cells.js'
import { nearestPose, unitVector, angles } from './systems/nearest.js'
import { bandAround } from './systems/band.js'
import { createViewPanel } from './ui/viewPanel.js'
import { createReadout, createStatusBar } from './ui/readout.js'
import { createAzimuthChart } from './ui/chart.js'
import { initialTheme, applyTheme } from './ui/theme.js'

function showError(message) {
  const node = document.createElement('div')
  node.className = 'scene-error'
  node.textContent = message
  document.getElementById('stage').appendChild(node)
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  const stage = document.getElementById('stage')
  const panelHost = document.getElementById('panelHost')
  const statusHost = document.getElementById('statusHost')
  const chartHost = document.getElementById('chartHost')

  let theme = initialTheme()
  applyTheme(theme)

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  const scene = createScene(engine)
  scene.clearColor = BABYLON.Color4.FromHexString(SCENE_CLEAR[theme] + 'ff')

  const data = loadBunny()
  if (data.faces.length / 3 !== RUN.triangles) {
    console.warn('[scene3d] mesh has ' + data.faces.length / 3 + ' triangles, run recorded ' + RUN.triangles)
  }
  const TRIS = data.faces.length / 3
  const bunny = buildBunny(scene, data)
  const cloud = buildPoseCloud(scene)
  const camMarker = buildMarker(scene, 'camMarker', '#7fb2ff')
  const nearMarker = buildMarker(scene, 'nearMarker', '#58d68d')

  // Cell state. cellKey = family + detail of the cells currently drawn.
  let cellsOn = false
  let cellMeshes = []
  let cellKey = null
  let cellLabel = ''
  let detail = 3
  let lastIndex = -2

  // Turns the cells on or off. Used by the toggle and by the stage stepper.
  function setCellsOn(on) {
    cellsOn = on
    cellKey = null
    lastIndex = -2
    panel.setCellsOn(on)
    if (!on) {
      disposeCells(cellMeshes)
      cellMeshes = []
      panel.setCellsInfo('Off.')
      panel.setInspector('Click a cell in the scene to see its size.')
    }
  }

  // Stage effects on the scene. Stage 1 = mesh alone; 2 = structure cells; 3 and 4 = recorded views.
  function applyStage(n) {
    const showViews = n >= 3
    cloud.setEnabled(showViews)
    camMarker.setEnabled(showViews)
    nearMarker.setEnabled(showViews)
    if (n === 1) setCellsOn(false)
    if (n === 2) setCellsOn(true)
    chartHost.dataset.stage = String(n)
  }

  const panel = createViewPanel(panelHost, {
    onTheme() {
      theme = theme === 'dark' ? 'light' : 'dark'
      applyTheme(theme)
      scene.clearColor = BABYLON.Color4.FromHexString(SCENE_CLEAR[theme] + 'ff')
      panel.setTheme(theme)
    },
    onReset() {
      const cam = scene.activeCamera
      if (!cam) return
      cam.alpha = CONFIG.camera.alpha
      cam.beta = CONFIG.camera.beta
      cam.radius = CONFIG.camera.radius
    },
    onCells(on) {
      setCellsOn(on)
    },
    onDetail(n) {
      detail = n
      cellKey = null
    },
    onStage(n) {
      applyStage(n)
    }
  })
  panel.setTheme(theme)
  const readout = createReadout(stage)
  const chart = createAzimuthChart(chartHost)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  scene.onAfterRenderObservable.add(() => {
    status.tick()
    const cam = scene.activeCamera
    if (!cam) return
    const dir = unitVector([
      cam.position.x - cam.target.x,
      cam.position.y - cam.target.y,
      cam.position.z - cam.target.z
    ])
    const near = nearestPose(dir)
    placeMarker(camMarker, dir)
    placeMarker(nearMarker, near.dir)
    readout.update({ ...angles(dir), index: near.index, angleDeg: near.angleDeg })

    const moved = near.index !== lastIndex
    if (moved) {
      lastIndex = near.index
      chart.update(bandAround(near.index, 10))
    }
    if (!cellsOn) return

    const name = ENTRANTS[WINNERS[near.index]]
    const family = familyOf(name)
    const key = family + ':' + detail
    let rebuilt = false
    if (key !== cellKey) {
      cellKey = key
      disposeCells(cellMeshes)
      const built = buildCells(scene, data.verts, data.faces, family, detail)
      cellMeshes = built.meshes
      cellLabel = labelOf(family, detail)
      rebuilt = true
    }
    if (moved || rebuilt) {
      panel.setCellsInfo('Nearest view #' + near.index + ' (measured winner: ' + name + '). Drawing: ' + cellLabel + '.')
    }
  })

  // Click a cell in the scene: show its triangle count. Only cell meshes are considered.
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    if (!cellsOn) {
      panel.setInspector('Turn on Show cells to pick a cell.')
      return
    }
    const hit = scene.pick(scene.pointerX, scene.pointerY, (m) => m.name.indexOf('cell') === 0)
    if (!hit || !hit.hit || !hit.pickedMesh) {
      panel.setInspector('No cell under the cursor. Click a coloured box.')
      return
    }
    const count = hit.pickedMesh.metadata ? hit.pickedMesh.metadata.count : 0
    panel.setInspector(
      'Picked cell: ' + count.toLocaleString('en-US') + ' of ' + TRIS.toLocaleString('en-US') +
        ' triangles (' + ((count / TRIS) * 100).toFixed(1) + ' %). Illustration.'
    )
  })

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready: ' + data.faces.length / 3 + ' triangles, ' + POSE_DIRS.length + ' recorded poses')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    panel.dispose()
    readout.dispose()
    status.dispose()
    disposeCells(cellMeshes)
    cloud.dispose()
    bunny.dispose()
    disposeScene(scene, engine)
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error)
  console.error('[scene3d] failed to start: ' + detail)
  showError('3D scene failed to start: ' + detail)
})
