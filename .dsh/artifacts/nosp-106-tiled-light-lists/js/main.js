import { CONFIG, THEMES } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene, disposeScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { loadBunny, buildBunny } from '../world/bunny.js'
import { groundGrid } from '../world/ground.js'
import { createLightMarks } from '../world/lightmarks.js'
import { meshBounds, lightSet, ballOffset } from '../systems/lights.js'
import { buildTileFrusta, exactLists, illustrationLists } from '../systems/tiles.js'
import { createViewPanel } from '../ui/viewPanel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'
import { createThemeButton, currentTheme } from '../ui/theme.js'
import { createCellsOverlay } from '../ui/cells.js'

// What each pipeline stage shows on the stage. Stage 4 matches the page's plain default view.
const STAGES = [
  { marks: false, readout: false, cells: false, learned: false },
  { marks: true, readout: true, cells: true, learned: false },
  { marks: true, readout: true, cells: true, learned: true },
  { marks: true, readout: true, cells: false, learned: true }
]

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
  const T = CONFIG.tiles

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  const scene = createScene(engine)
  const cam = scene.activeCamera
  cam.fov = CONFIG.camera.fov

  const data = loadBunny()
  const bunny = buildBunny(scene, data)
  const world = groundGrid(scene)
  const bounds = meshBounds(data.verts)

  const lights = lightSet(bounds.half, T.seed, T.lights, T.ballScale, T.lightRadiusFrac)
  const marks = createLightMarks(scene, lights)
  const frusta = buildTileFrusta(T.grid, CONFIG.camera.fov, T.near, T.far)

  const readout = createReadout(stage)
  const overlay = createCellsOverlay(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  // Theme: the scene follows the palette (clear colour, fog, ground and grid lines).
  function applyScene(name) {
    const p = THEMES[name] || THEMES.dark
    scene.clearColor = BABYLON.Color4.FromHexString(p.clearColor + 'ff')
    scene.fogColor = BABYLON.Color3.FromHexString(p.clearColor)
    world[0].material.diffuseColor = BABYLON.Color3.FromHexString(p.ground)
    world[1].color = BABYLON.Color3.FromHexString(p.grid)
    readout.setTheme(name)
    overlay.setPalette(p)
  }
  const themeCtl = createThemeButton((name) => applyScene(name))

  const state = { view: 0, selected: -1, learned: true, cells: false, ring: 1, stage: 4, key: '', frame: null }

  function invalidate() {
    state.key = ''
  }

  // Applies one pipeline stage: what the scene shows, and the matching panel toggles.
  function applyStage(n) {
    const s = STAGES[n - 1]
    state.stage = n
    marks.setVisible(s.marks)
    readout.setVisible(s.readout)
    state.cells = s.cells
    overlay.setVisible(s.cells)
    state.learned = s.learned
    panel.setStage(n)
    panel.setToggles(s.cells, s.learned)
    invalidate()
  }

  function compute() {
    const view = cam.getViewMatrix()
    const off = ballOffset(bounds.half, T.seed, state.view)
    const worldPts = lights.map((l) => [
      bounds.centre[0] + off[0] + l.local[0],
      bounds.centre[1] + off[1] + l.local[1],
      bounds.centre[2] + off[2] + l.local[2]
    ])
    const viewPts = worldPts.map((p) => {
      const v = BABYLON.Vector3.TransformCoordinates(new BABYLON.Vector3(p[0], p[1], p[2]), view)
      return [v.x, v.y, v.z]
    })
    const exact = exactLists(viewPts, lights.map((l) => l.radius), frusta)
    const learned = illustrationLists(exact.perLight, T.grid, state.ring)
    const lit = exact.perLight.map((tiles) => tiles.length > 0)
    const frame = {
      exact,
      learned,
      kept: exact.perLight.reduce((s, t) => s + t.length, 0),
      stand: learned.reduce((s, t) => s + t.length, 0),
      lit
    }
    state.frame = frame
    marks.place(worldPts)
    marks.paint(lit, state.selected)
    readout.update({
      kept: frame.kept,
      lit: lit.filter(Boolean).length,
      lights: T.lights,
      stand: frame.stand,
      selected: state.selected,
      selectedTiles: state.selected >= 0 ? exact.perLight[state.selected].length : 0
    })
    readout.drawTiles(T.grid, frame, state.selected, state.learned)
    overlay.update(T.grid, exact.perTile.map((t) => t.length))
    status.setView(state.view + 1)
    if (state.selected >= 0 && state.selected < lights.length) {
      const sel = state.selected
      const exactSet = new Set(exact.perLight[sel])
      const stand = learned[sel]
      panel.setInspector({
        index: sel,
        exact: exactSet.size,
        stand: stand.length,
        extra: stand.filter((t) => !exactSet.has(t)).length,
        lit: lit[sel]
      })
    } else {
      panel.setInspector(null)
    }
  }

  scene.onBeforeRenderObservable.add(() => {
    const k =
      [cam.alpha, cam.beta, cam.radius, cam.target.x, cam.target.y, cam.target.z].map((v) => v.toFixed(5)).join(',') +
      '|' + state.view + '|' + state.selected + '|' + state.ring
    if (k !== state.key) {
      state.key = k
      compute()
    }
  })

  scene.onPointerObservable.add((info) => {
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const picked = info.pickInfo && info.pickInfo.pickedMesh
    const index = picked && picked.metadata && picked.metadata.index !== undefined ? picked.metadata.index : -1
    state.selected = index
    invalidate()
  })

  const panel = createViewPanel(panelWrap, {
    themeButton: themeCtl.node,
    onNewView: () => {
      state.view += 1
      invalidate()
    },
    onResetView: () => {
      cam.alpha = CONFIG.camera.alpha
      cam.beta = CONFIG.camera.beta
      cam.radius = CONFIG.camera.radius
      invalidate()
    },
    onToggleLearned: (on) => {
      state.learned = on
      invalidate()
    },
    onToggleCells: (on) => {
      state.cells = on
      overlay.setVisible(on)
    },
    onStage: (n) => applyStage(n),
    onRing: (n) => {
      state.ring = n
      invalidate()
    }
  })
  panel.selectDefault()
  applyStage(state.stage)

  applyScene(currentTheme())

  const resizeObserver = new ResizeObserver(() => overlay.redraw())
  resizeObserver.observe(stage)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready with ' + lights.length + ' lights and ' + T.grid * T.grid + ' tiles')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    resizeObserver.disconnect()
    panel.dispose()
    readout.dispose()
    overlay.dispose()
    status.dispose()
    marks.dispose()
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
