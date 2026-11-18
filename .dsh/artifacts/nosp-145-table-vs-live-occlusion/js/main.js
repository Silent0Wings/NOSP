import { CONFIG, palette } from '../config/constants.js'
import { TIERS } from '../config/dataset.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { createArms, LAYER } from '../systems/arms.js'
import { buildTable } from '../systems/table.js'
import { loadMesh, buildLayers } from '../world/mesh.js'
import { buildCameraMarker } from '../world/cameras.js'
import { VIEWS, TARGET } from '../world/views.js'
import { createGuide } from '../ui/guide.js'

// The recorded views come as 3 distances x 36 directions; the page uses the 36 of the nearest distance.
const DIR_COUNT = 36

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

// Point t (0 to 1) of the camera path: a spiral over the cap of recorded directions. Unit vector, y up.
function dirAt(t) {
  const p = CONFIG.path
  const polar = p.fromAngle + t * (p.toAngle - p.fromAngle)
  const turn = t * p.turns * 2 * Math.PI
  return [Math.sin(polar) * Math.cos(turn), Math.cos(polar), Math.sin(polar) * Math.sin(turn)]
}

async function main() {
  const canvas = document.getElementById('renderCanvas')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const arms = createArms()
  if (arms.viewCount !== VIEWS.length) throw new Error('the masks and the view list disagree on the number of views')
  if (VIEWS.length < DIR_COUNT) throw new Error('fewer recorded views than directions')
  const data = loadMesh(arms.groupTris)
  const table = buildTable(arms, VIEWS, TARGET, DIR_COUNT)

  const scene = createScene(engine, canvas, TARGET)
  const cam = scene.activeCamera
  const layers = buildLayers(scene, data)
  // Only the direction dots answer clicks; picking against the whole mesh on every click would be wasted work.
  for (const m of scene.meshes) if (m.name.indexOf('layer_') === 0) m.isPickable = false
  const marker = buildCameraMarker(scene, table, TARGET)
  const centre = new BABYLON.Vector3(TARGET[0], TARGET[1], TARGET[2])
  const viewRadius = VIEWS[0].radius

  const state = { arm: 'ours', through: false, play: false, t: 0.35, dir: dirAt(0.35), view: -1 }

  // Headline: the worst size tier, as "x % faster than live culling" (same number as the graduation record: 99 %).
  const worst = Math.max(...TIERS.map((t) => t.ratio))
  const headline = Math.round((1 - worst) * 100) + ' %'

  let guide = null

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    layers.setTheme(pal)
    marker.setTheme(pal)
  }

  // Rebuilds what the scene draws for the current mode and table row, then the counter.
  function refresh() {
    const v = state.view
    const layerOf = new Uint8Array(data.groupCount)
    let drawn = 0
    let hidden = 0
    for (let g = 0; g < data.groupCount; g++) {
      const seen = arms.keeps('live', v, g)
      if (!seen) hidden += 1
      if (state.arm === 'ours') {
        const keep = arms.keeps('table', v, g)
        layerOf[g] = keep ? LAYER.drawn : LAYER.skipped
        drawn += keep
      } else {
        layerOf[g] = seen ? LAYER.drawn : LAYER.onlyLive
        drawn += 1
      }
    }
    layers.apply(layerOf)
    marker.setRow(table.rowOf[v])
    guide.update({ arm: state.arm, drawn, hidden, row: table.rowOf[v] })
  }

  // Puts the viewer where the run's camera is (recorded distance, narrow lens).
  function placeViewer() {
    const d = state.dir
    cam.setPosition(centre.add(new BABYLON.Vector3(d[0], d[1], d[2]).scale(viewRadius)))
  }

  // d = unit vector from the mesh centre to the run's camera. The nearest recorded direction gives the table row.
  function setDir(d, moveViewer) {
    state.dir = d
    marker.setDirection(d)
    if (state.through && moveViewer) placeViewer()
    const v = table.nearest(d)
    if (v !== state.view) {
      state.view = v
      refresh()
    }
  }

  function setArm(arm) {
    state.arm = arm
    guide.setArm(arm)
    refresh()
  }

  function setPlay(on) {
    state.play = on
    guide.setPlay(on)
  }

  function setThrough(on) {
    if (on === state.through) {
      guide.setThrough(on)
      return
    }
    state.through = on
    if (on) {
      cam.fov = 2 * Math.atan(data.radius / (viewRadius * CONFIG.snapFill))
      cam.lowerBetaLimit = 0.02
      cam.upperBetaLimit = CONFIG.capAngle
      placeViewer()
    } else {
      cam.lowerBetaLimit = 0.01
      cam.upperBetaLimit = Math.PI - 0.01
      cam.fov = CONFIG.camera.fov
      cam.alpha = CONFIG.camera.alpha
      cam.beta = CONFIG.camera.beta
      cam.radius = CONFIG.camera.radius
    }
    marker.setVisible(!on)
    layers.setGhost(!on)
    guide.setThrough(on)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    guide.setTheme(name)
  }

  guide = createGuide(
    {
      onStep: (step) => {
        setThrough(step.through)
        setArm(step.arm)
        setPlay(step.play)
      },
      onArm: setArm,
      onThrough: setThrough,
      onPlay: setPlay,
      onSlide: (t) => {
        setPlay(false)
        state.t = t
        setDir(dirAt(t), true)
      },
      onRow: (r) => {
        setPlay(false)
        setDir(table.dirs[table.firstView[r]], true)
      },
      onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
    },
    {
      total: data.groupCount,
      triCount: data.triCount,
      dirCount: DIR_COUNT,
      rowCount: table.rowCount,
      kept: table.kept,
      headline
    }
  )

  // A click (no drag) on a direction dot moves the run's camera there.
  scene.onPointerObservable.add((info) => {
    if (info.type === BABYLON.PointerEventTypes.POINTERDOWN && state.through) setPlay(false)
    if (info.type !== BABYLON.PointerEventTypes.POINTERPICK) return
    const mesh = info.pickInfo && info.pickInfo.pickedMesh
    const i = mesh ? marker.dirOf(mesh) : -1
    if (i < 0) return
    setPlay(false)
    setDir(table.dirs[i], true)
  })

  // Each frame: Play moves the run's camera along its path; seen through the camera, the viewer's orbit is the camera.
  scene.onBeforeRenderObservable.add(() => {
    if (state.play) {
      state.t = (state.t + engine.getDeltaTime() / 1000 / CONFIG.playSeconds) % 1
      guide.setSlider(state.t)
      setDir(dirAt(state.t), true)
      return
    }
    if (!state.through) return
    const p = cam.position.subtract(centre)
    const l = p.length()
    if (l < 1e-6) return
    const d = [p.x / l, p.y / l, p.z / l]
    const same = d[0] * state.dir[0] + d[1] * state.dir[1] + d[2] * state.dir[2]
    if (same < 0.999999) setDir(d, false)
  })

  guide.setTheme(theme)
  guide.setSlider(state.t)
  applyColors()
  state.view = table.nearest(state.dir)
  marker.setDirection(state.dir)
  guide.setStep(0)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + data.triCount + ' triangles in ' + data.groupCount + ' parts, ' + table.rowCount + ' table rows')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    guide.dispose()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
