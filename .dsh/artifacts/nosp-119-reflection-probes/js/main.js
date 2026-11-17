import { CONFIG, palette } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { loadBunny, buildBunny, meshBounds } from '../world/bunny.js'
import { probePositions, buildProbeMarkers, setMarkerColor } from '../world/probes.js'
import { buildCells } from '../world/cells.js'
import { nearestProbe, learnedStandIn } from '../systems/choice.js'
import { createPanel } from '../ui/panel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'b3d-error'
  note.textContent = message
  box.appendChild(note)
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  const panelWrap = document.getElementById('panelHost')
  const stage = document.getElementById('stage')
  const labelHost = document.getElementById('labels')
  const statusHost = document.getElementById('statusHost')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)
  const scene = createScene(engine, canvas)
  scene.clearColor = BABYLON.Color4.FromHexString(palette(theme).clear + 'ff')

  const data = loadBunny()
  const bounds = meshBounds(data.verts)
  buildBunny(scene, data)

  const centre = bounds.centre
  const radius = bounds.radius
  const centreVec = new BABYLON.Vector3(centre[0], centre[1], centre[2])
  const positions = probePositions(centre, radius)
  const markers = buildProbeMarkers(scene, positions, radius)
  const cells = buildCells(scene, positions, bounds)
  cells.setTheme(theme)
  cells.setVisible(false)

  const labels = positions.map((_, i) => {
    const node = document.createElement('span')
    node.className = 'b3d-probe-label'
    node.textContent = 'P' + i
    labelHost.appendChild(node)
    return node
  })

  let picked = -1
  function setPicked(i) {
    picked = i
    labels.forEach((node, k) => node.classList.toggle('b3d-probe-picked', k === i))
  }

  const readout = createReadout(stage, { onClear: () => setPicked(-1) })
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  const cam = scene.activeCamera
  cam.setTarget(new BABYLON.Vector3(centre[0], centre[1], centre[2]))
  const start = { alpha: cam.alpha, beta: cam.beta, radius: cam.radius, target: cam.target.clone() }

  const ghostLine = { nearest: null, learned: null }
  let lastNearest = -1
  let lastLearned = -1
  let panel = null

  // Stage state (1 Input, 2 Structure, 3 Decision, 4 Result) and the user's own "show cells" toggle.
  let currentStage = 1
  let userCells = false

  function resetView() {
    cam.alpha = start.alpha
    cam.beta = start.beta
    cam.radius = start.radius
    cam.setTarget(start.target.clone())
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    scene.clearColor = BABYLON.Color4.FromHexString(palette(name).clear + 'ff')
    cells.setTheme(name)
    lastNearest = -1
    lastLearned = -1
    if (panel) panel.setTheme(name)
  }

  // Each stage changes what the scene shows. The user's "show cells" toggle always wins on top of the stages.
  function applyStage(n) {
    currentStage = n
    const probesOn = n >= 2
    const linesOn = n === 3
    markers.forEach((m) => m.setEnabled(probesOn))
    if (!probesOn) setPicked(-1)
    cells.setVisible(userCells || n === 2 || n === 3)
    if (ghostLine.nearest) ghostLine.nearest.setEnabled(linesOn)
    if (ghostLine.learned) ghostLine.learned.setEnabled(linesOn)
    lastNearest = -1
    lastLearned = -1
  }

  function drawLine(key, from, to, hex) {
    ghostLine[key] = BABYLON.MeshBuilder.CreateLines(
      'pick_' + key,
      { points: [from, to], instance: ghostLine[key] || undefined, updatable: true },
      scene
    )
    ghostLine[key].color = BABYLON.Color3.FromHexString(hex)
    ghostLine[key].isPickable = false
  }

  scene.onBeforeRenderObservable.add(() => {
    const camPos = cam.position
    const near = nearestProbe(camPos, positions)
    const learned = learnedStandIn(camPos, centre, positions)
    const picksOn = currentStage >= 3

    if (near.index !== lastNearest || learned.index !== lastLearned) {
      markers.forEach((m, i) => {
        let hex = palette(theme).other
        if (picksOn && i === near.index) hex = CONFIG.colors.nearest
        if (picksOn && i === learned.index) hex = CONFIG.colors.learned
        setMarkerColor(m, hex)
      })
      // Redraw the cells highlight only when the stand-in pick changes.
      cells.highlight(picksOn ? learned.index : -1)
      lastNearest = near.index
      lastLearned = learned.index
    }

    const pickInfo =
      picked >= 0
        ? {
            index: picked,
            camDistance: BABYLON.Vector3.Distance(camPos, positions[picked]),
            radii: BABYLON.Vector3.Distance(positions[picked], centreVec) / radius,
            share: cells.share(picked),
            isNearest: near.index === picked,
            isStandIn: learned.index === picked
          }
        : null
    readout.update({ nearest: near.index, distance: near.distance, learned: learned.index, picked: pickInfo })

    if (picksOn) {
      drawLine('nearest', camPos.clone(), positions[near.index], CONFIG.colors.nearest)
      drawLine('learned', camPos.clone(), positions[learned.index], CONFIG.colors.learned)
    }
  })

  // A click (no drag) on a probe marker opens its inspector. Hidden markers are not clickable.
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const mesh = info.pickInfo && info.pickInfo.pickedMesh
    const i = mesh ? markers.indexOf(mesh) : -1
    if (i < 0 || !mesh.isEnabled()) return
    setPicked(i)
  })

  scene.onAfterRenderObservable.add(() => {
    status.tick()
    const vp = cam.viewport.toGlobal(engine.getRenderWidth(), engine.getRenderHeight())
    const tm = scene.getTransformMatrix()
    const probesOn = currentStage >= 2
    positions.forEach((p, i) => {
      const s = BABYLON.Vector3.Project(p, BABYLON.Matrix.Identity(), tm, vp)
      const node = labels[i]
      node.style.transform = 'translate(' + s.x.toFixed(1) + 'px,' + s.y.toFixed(1) + 'px)'
      node.style.opacity = probesOn && s.z > 0 && s.z < 1 ? '1' : '0'
    })
  })

  panel = createPanel(panelWrap, {
    theme,
    onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark'),
    onReset: resetView,
    onCells: (on) => {
      userCells = on
      applyStage(currentStage)
    },
    onStage: (n) => applyStage(n)
  })
  panel.select('T100k')
  panel.setStage(1)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready with ' + data.faces.length / 3 + ' triangles')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    panel.dispose()
    readout.dispose()
    status.dispose()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
