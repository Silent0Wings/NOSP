import { CONFIG, palette } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { createArms } from '../systems/arms.js'
import { loadMesh, buildLayers } from '../world/mesh.js'
import { buildBoxes } from '../world/boxes.js'
import { buildCameraDots } from '../world/cameras.js'
import { VIEWS, TARGET } from '../world/views.js'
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
  const statusHost = document.getElementById('statusHost')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const arms = createArms()
  if (arms.viewCount !== VIEWS.length) throw new Error('the masks and the view list disagree on the number of views')
  const data = loadMesh(arms.groupTris)

  const scene = createScene(engine, canvas, TARGET)
  const cam = scene.activeCamera
  const layers = buildLayers(scene, data)
  const boxes = buildBoxes(scene, data)
  const dots = buildCameraDots(scene, VIEWS, TARGET)

  const state = { arm: 'table', view: 0, follow: false, boxes: false, picked: -1 }
  let panel = null

  const readout = createReadout(stage, { onClear: () => setPicked(-1) })
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    layers.setTheme(pal)
    boxes.setTheme(pal)
    dots.setTheme(pal)
  }

  function pickedInfo(layerOf) {
    const g = state.picked
    if (g < 0) return null
    return {
      group: g,
      layer: layerOf[g],
      tris: arms.groupTris[g],
      table: arms.keeps('table', state.view, g),
      live: arms.keeps('live', state.view, g),
      live16: arms.keeps('live16', state.view, g),
      removable: arms.removable(g)
    }
  }

  // Rebuilds what the scene shows for the current arm and recorded view, then the readout.
  function refresh() {
    const v = VIEWS[state.view]
    const cls = arms.classify(state.arm, state.view)
    layers.apply(cls.layer)
    const cluster = state.arm === 'live' ? 1 : state.arm === 'live16' ? 16 : 0
    if (state.boxes && cluster > 0) boxes.show(cluster, (g) => arms.keeps(state.arm, state.view, g))
    else boxes.hide()
    dots.setCurrent(v.dir)
    if (panel) panel.setView(state.view, v)
    readout.update({
      index: state.view,
      total: VIEWS.length,
      view: v,
      arm: state.arm,
      count: cls.count,
      groupCount: data.groupCount,
      triCount: data.triCount,
      picked: pickedInfo(cls.layer)
    })
  }

  function setPicked(g) {
    state.picked = g
    layers.setPicked(g)
    refresh()
  }

  // The real recorded camera position, with a narrow lens so the far mesh still fills the view.
  function snapToView() {
    const v = VIEWS[state.view]
    cam.setPosition(new BABYLON.Vector3(v.pos[0], v.pos[1], v.pos[2]))
    cam.fov = 2 * Math.atan(data.radius / (v.radius * CONFIG.snapFill))
  }

  function resetView() {
    cam.fov = CONFIG.camera.fov
    cam.alpha = CONFIG.camera.alpha
    cam.beta = CONFIG.camera.beta
    cam.radius = CONFIG.camera.radius
  }

  function setView(i) {
    state.view = i
    refresh()
    if (state.follow) snapToView()
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    if (panel) panel.setTheme(name)
  }

  // A click (no drag): a camera dot selects its direction, a triangle selects its group.
  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const pick = info.pickInfo
    const mesh = pick && pick.pickedMesh
    if (!mesh) return
    const dir = dots.dirOf(mesh)
    if (dir >= 0) {
      const shell = Math.floor(state.view / dots.count)
      const i = VIEWS.findIndex((v, k) => v.dir === dir && Math.floor(k / dots.count) === shell)
      if (i >= 0) setView(i)
      return
    }
    const g = layers.groupAt(mesh, pick.faceId)
    if (g >= 0) setPicked(g)
  })

  scene.onAfterRenderObservable.add(() => status.tick())

  panel = createPanel(panelWrap, {
    theme,
    viewCount: VIEWS.length,
    onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark'),
    onReset: resetView,
    onArm: (key) => {
      state.arm = key
      refresh()
    },
    onView: setView,
    onSnap: snapToView,
    onFollow: (on) => {
      state.follow = on
      if (on) snapToView()
    },
    onGhost: (on) => layers.setGhost(on),
    onBoxes: (on) => {
      state.boxes = on
      refresh()
    },
    onDots: (on) => dots.setVisible(on)
  })
  panel.setArm(state.arm)
  applyColors()
  refresh()

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready with ' + data.triCount + ' triangles in ' + data.groupCount + ' groups')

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
