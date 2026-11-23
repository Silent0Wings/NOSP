import { CONFIG, palette } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { PATH } from '../world/path_data.js'
import { loadMesh, meshBounds, buildMeshParts } from '../world/mesh.js'
import { buildPathViz } from '../world/pathviz.js'
import { buildReplay } from '../systems/cache.js'
import { buildCells, maskFor, fullMask } from '../systems/mask.js'
import { createPanel } from '../ui/panel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'

// Playback: recorded frames per second (the whole record of 1920 frames takes 20 s). Not real time.
const PLAY_RATE = 96
// Playback stops this long on a miss, so the MISS lamp and the new ball can be seen.
const MISS_HOLD_S = 0.9

// The tour. Each step sets the scene: what is drawn, where the camera is on its path, and whether it flies.
const TOUR = [
  { arm: 'whole', frame: 'first', play: true }, // the problem: everything is drawn
  { arm: 'live', frame: 'first', play: true }, // what we do: the cache fills as the camera travels
  { arm: 'live', frame: 'last', play: false } // the result: every stored ball, the final counts
]

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

async function main() {
  const canvas = document.getElementById('renderCanvas')
  const panelHost = document.getElementById('panelHost')
  const stage = document.getElementById('stage')
  const statusHost = document.getElementById('statusHost')
  const dockHost = document.getElementById('dockHost')
  const themeBtn = document.getElementById('themeBtn')

  let theme = initialTheme()
  applyTheme(theme)

  // The record, its replay and the reduced T100k_2 mesh (pure data, no scene yet).
  const replay = buildReplay(PATH)
  const lastFrame = replay.frames - 1
  const data = loadMesh()
  const bounds = meshBounds(data.verts)
  const cellSet = buildCells(data.verts, data.faces, data.groupTris)

  // Page state.
  let step = 0
  let arm = 'whole'
  let frame = 0
  let playing = false
  let viewMode = 'overview'
  let carry = 0
  let hold = 0
  let scene3d = null // set once the 3D scene exists; the panel and the counter work without it

  let readout = null // built right after the panel, which holds the legend's place
  const status = createStatusBar(statusHost, themeBtn, () => setTheme(theme === 'dark' ? 'light' : 'dark'))
  status.setTheme(theme)

  // quiet: no MISS flash (used by playback, which stops on each miss anyway, and by the tour steps).
  function show(g, quiet) {
    const from = frame
    frame = Math.max(0, Math.min(lastFrame, Math.round(g)))
    const hit = replay.isHit(frame)
    const live = arm === 'live'

    if (scene3d) scene3d.show(frame, hit)

    const so = replay.soFar(frame)
    readout.update({
      arm,
      hit,
      hits: so.hits,
      frames: so.frames,
      drawnShare: live ? PATH.netKept[frame] / PATH.triangles : 1
    })
    // Dragged forward over a miss without landing on it: light the MISS lamp for a moment.
    const crossed = live && hit && frame > from && replay.storedAt(frame) > replay.storedAt(from)
    if (quiet) readout.clearFlash()
    else if (crossed) readout.flashMiss()
    panel.setFrame(frame)
  }

  function setPlaying(on) {
    playing = on
    carry = 0
    if (!on) hold = 0
    panel.setPlaying(on)
  }

  function setArm(key) {
    arm = key
    panel.setArm(key)
  }

  function setView(mode) {
    viewMode = mode
    panel.setView(mode)
    if (scene3d) scene3d.setView(mode)
  }

  function setStep(i) {
    step = Math.max(0, Math.min(TOUR.length - 1, i))
    const s = TOUR[step]
    setPlaying(false)
    setArm(s.arm)
    setView('overview')
    show(s.frame === 'last' ? lastFrame : 0, true)
    panel.setStep(step)
    const calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (s.play && !calm) {
      setPlaying(true)
      // The first frame of the record is a miss (the cache is empty): stay on it for a moment.
      if (s.arm === 'live' && !replay.isHit(frame)) hold = MISS_HOLD_S
    }
  }

  function togglePlay() {
    if (!playing && frame >= lastFrame) show(0, true)
    setPlaying(!playing)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    status.setTheme(name)
    if (scene3d) scene3d.setTheme(name)
  }

  const panel = createPanel(
    panelHost,
    {
      onStep: (delta) => setStep(step + delta),
      onPlay: togglePlay,
      onSeek: (g) => {
        setPlaying(false)
        show(g, false)
      },
      onArm: (key) => {
        setArm(key)
        show(frame, true)
      },
      onView: (mode) => {
        setView(mode)
        show(frame, true)
      }
    },
    {
      frames: replay.frames,
      agree: replay.agree,
      misses: replay.balls.map((b) => b.g),
      mesh: PATH.mesh,
      triangles: PATH.triangles,
      groups: PATH.groups,
      meshTris: cellSet.triCount,
      meshSourceTris: data.sourceTriangles,
      meshCells: cellSet.cells.length
    },
    dockHost
  )
  readout = createReadout(stage, panel.legendHost)

  // The tour text, the lamps and the counter work from here on, even if the 3D scene fails to start.
  setStep(0)

  // Keys: Left / Right step the tour, Space plays or pauses. Ignored while a control has the focus.
  const onKey = (e) => {
    const tag = e.target && e.target.tagName
    if (tag === 'INPUT' || tag === 'BUTTON' || tag === 'SUMMARY' || tag === 'A') return
    if (e.key === ' ') {
      e.preventDefault()
      togglePlay()
    } else if (e.key === 'ArrowRight') {
      setStep(step + 1)
    } else if (e.key === 'ArrowLeft') {
      setStep(step - 1)
    }
  }
  window.addEventListener('keydown', onKey)

  // ---- 3D scene ----
  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)
  status.setEngine(kind)

  // Recorded positions are mapped so that the run's unit radius equals the mesh's radius, centred on the mesh.
  const scale = bounds.radius / PATH.unitRadius
  const c = bounds.centre
  const t = PATH.target
  const toScene = (x, y, z) => new BABYLON.Vector3(c[0] + (x - t[0]) * scale, c[1] + (y - t[1]) * scale, c[2] + (z - t[2]) * scale)
  let far = 0
  for (const b of replay.balls) far = Math.max(far, b.distance)
  for (let g = 0; g < replay.frames; g++) {
    far = Math.max(far, Math.hypot(PATH.pos[g * 3] - t[0], PATH.pos[g * 3 + 1] - t[1], PATH.pos[g * 3 + 2] - t[2]))
  }
  const extent = far * scale

  const { scene, camera } = createScene(engine, canvas, c, extent, bounds.radius)
  scene.clearColor = BABYLON.Color4.FromHexString(palette(theme).clear + 'ff')

  // Masks. How many triangles each one keeps is recorded; which groups of the reduced mesh that is, is an illustration of the network's choice (systems/mask.js).
  const liveMasks = replay.balls.map((b) =>
    maskFor(cellSet, [b.centre[0] - t[0], b.centre[1] - t[1], b.centre[2] - t[2]], b.kept / PATH.triangles)
  )
  const wholeMask = fullMask(cellSet)

  const parts = buildMeshParts(scene, data, cellSet)
  parts.setColor(palette(theme).mesh)
  const viz = buildPathViz(scene, PATH, replay, toScene, scale, bounds.radius)
  viz.setTheme(theme)

  const start = { alpha: camera.alpha, beta: camera.beta, radius: camera.radius }
  let maskKey = ''

  scene3d = {
    show(g, hit) {
      const live = arm === 'live'
      const slot = replay.slotOf[g]
      const key = live ? 'live:' + slot : 'whole'
      if (key !== maskKey) {
        parts.setMask((live ? liveMasks[slot] || wholeMask : wholeMask).keep)
        maskKey = key
      }
      viz.update(g, { showCache: live, showBalls: viewMode === 'overview', hit, slot, stored: replay.storedAt(g) })
      if (viewMode === 'camera') camera.setPosition(viz.position(g).clone())
    },
    setView(mode) {
      viz.setMarkerVisible(mode === 'overview')
      if (mode === 'overview') {
        camera.alpha = start.alpha
        camera.beta = start.beta
        camera.radius = start.radius
      }
    },
    setTheme(name) {
      scene.clearColor = BABYLON.Color4.FromHexString(palette(name).clear + 'ff')
      parts.setColor(palette(name).mesh)
      viz.setTheme(name)
    }
  }

  // Playback: recorded frames advance at PLAY_RATE, independent of the render rate, and stop a moment on each miss.
  scene.onBeforeRenderObservable.add(() => {
    if (!playing) return
    const dt = Math.min(0.1, engine.getDeltaTime() / 1000)
    if (hold > 0) {
      hold -= dt
      return
    }
    carry += dt * PLAY_RATE
    const steps = Math.floor(carry)
    if (steps < 1) return
    carry -= steps
    let next = Math.min(lastFrame, frame + steps)
    if (arm === 'live') {
      const miss = replay.nextMiss(frame)
      if (miss > frame && miss <= next) {
        next = miss
        hold = MISS_HOLD_S
        carry = 0
      }
    }
    show(next, true)
    if (next >= lastFrame) setPlaying(false)
  })
  scene.onAfterRenderObservable.add(() => status.tick())

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready: ' + replay.frames + ' recorded frames, ' + replay.balls.length + ' misses, rule replay agrees on ' + replay.agree)

  // Start the tour again at step 1, now with the scene.
  setStep(0)

  window.addEventListener('beforeunload', () => {
    window.removeEventListener('keydown', onKey)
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
