import { CONFIG, palette } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { PATH } from '../world/path_data.js'
import { loadBunny, meshBounds, buildBunnyParts } from '../world/bunny.js'
import { buildPathViz } from '../world/pathviz.js'
import { buildReplay } from '../systems/cache.js'
import { buildCells, maskFor, fullMask } from '../systems/mask.js'
import { createPanel } from '../ui/panel.js'
import { createReadout, createStatusBar } from '../ui/readout.js'

const SPEEDS = [1, 4, 16]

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

  // The record and its replay (pure data, no scene yet).
  const replay = buildReplay(PATH)
  const data = loadBunny()
  const bounds = meshBounds(data.verts)
  const cellSet = buildCells(data.verts, data.faces, CONFIG.cellGrid)

  // Recorded positions are mapped so that the run's unit radius equals the bunny's radius, centred on the bunny.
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

  // Masks. How many triangles each one keeps is recorded; which bunny cells that is, is an illustration (systems/mask.js).
  const liveMasks = replay.balls.map((b) =>
    maskFor(cellSet, [b.centre[0] - t[0], b.centre[1] - t[1], b.centre[2] - t[2]], b.kept / PATH.triangles)
  )
  const mean = [0, 0, 0]
  for (let g = 0; g < replay.frames; g++) for (let k = 0; k < 3; k++) mean[k] += PATH.pos[g * 3 + k] - t[k]
  const fixedMask = maskFor(cellSet, mean, PATH.constKept / PATH.triangles)
  const wholeMask = fullMask(cellSet)

  const parts = buildBunnyParts(scene, data, cellSet)
  parts.setColor(palette(theme).mesh)
  const viz = buildPathViz(scene, PATH, replay, toScene, scale, bounds.radius)
  viz.setTheme(theme)

  const readout = createReadout(stage)
  const status = createStatusBar(statusHost)
  status.setEngine(kind)

  const start = { alpha: camera.alpha, beta: camera.beta, radius: camera.radius }

  // Page state.
  let arm = 'live'
  let frame = 0
  let playing = false
  let speedIndex = 0
  let viewMode = 'overview'
  let ghost = true
  let carry = 0
  let maskKey = ''
  let shownMask = wholeMask
  let panel = null

  function show(g) {
    frame = Math.max(0, Math.min(replay.frames - 1, Math.round(g)))
    const hit = replay.isHit(frame)
    const slot = replay.slotOf[frame]
    const stored = replay.storedAt(frame)

    const key = arm === 'live' ? 'live:' + slot : arm
    if (key !== maskKey) {
      shownMask = arm === 'live' ? liveMasks[slot] || wholeMask : arm === 'fixed' ? fixedMask : wholeMask
      parts.setMask(shownMask.keep)
      maskKey = key
    }

    viz.update(frame, { showCache: arm === 'live', showBalls: viewMode === 'overview', hit, slot, stored })
    if (viewMode === 'camera') camera.setPosition(viz.position(frame).clone())

    const so = replay.soFar(frame)
    readout.update({
      arm,
      hit,
      slot,
      stored,
      path: Math.floor(frame / PATH.framesPerPath),
      paths: PATH.paths,
      frame: frame % PATH.framesPerPath,
      framesPerPath: PATH.framesPerPath,
      triangles: PATH.triangles,
      kept: arm === 'live' ? PATH.netKept[frame] : arm === 'fixed' ? PATH.constKept : PATH.triangles,
      ranges: arm === 'live' ? PATH.netRanges[frame] : arm === 'fixed' ? PATH.constRanges : 1,
      cpuNs: arm === 'live' ? PATH.netCpu[frame] : 0,
      gpuNs: arm === 'live' ? PATH.netGpu[frame] : arm === 'fixed' ? PATH.constGpu[frame] : PATH.fullGpu[frame],
      fullNs: PATH.fullGpu[frame],
      soFar: arm === 'live' ? so.net : arm === 'fixed' ? so.constant : 1,
      hits: so.hits,
      frames: so.frames,
      phases: !hit && replay.balls[slot] ? replay.balls[slot].phases : null,
      bunnyKept: shownMask.keptTris,
      bunnyTris: cellSet.triCount
    })
    if (panel) panel.setFrame(frame)
  }

  function setPlaying(on) {
    playing = on
    carry = 0
    if (panel) panel.setPlaying(on)
  }

  function setView(mode) {
    viewMode = mode
    viz.setMarkerVisible(mode === 'overview')
    if (mode === 'overview') {
      camera.alpha = start.alpha
      camera.beta = start.beta
      camera.radius = start.radius
    }
    if (panel) panel.setView(mode)
    show(frame)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    scene.clearColor = BABYLON.Color4.FromHexString(palette(name).clear + 'ff')
    parts.setColor(palette(name).mesh)
    viz.setTheme(name)
    if (panel) panel.setTheme(name)
  }

  panel = createPanel(
    panelWrap,
    {
      onArm: (key) => {
        arm = key
        panel.setArm(key)
        show(frame)
      },
      onPlay: () => {
        if (!playing && frame >= replay.frames - 1) show(0)
        setPlaying(!playing)
      },
      onNextMiss: () => {
        setPlaying(false)
        show(replay.nextMiss(frame))
      },
      onSpeed: () => {
        speedIndex = (speedIndex + 1) % SPEEDS.length
        panel.setSpeed(SPEEDS[speedIndex])
      },
      onSeek: (g) => {
        setPlaying(false)
        show(g)
      },
      onView: setView,
      onGhost: () => {
        ghost = !ghost
        parts.setGhost(ghost)
        panel.setGhost(ghost)
      },
      onReset: () => setView('overview'),
      onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
    },
    {
      frames: replay.frames,
      framesPerPath: PATH.framesPerPath,
      paths: PATH.paths,
      agree: replay.agree,
      misses: replay.balls.map((b) => b.g),
      mesh: PATH.mesh,
      triangles: PATH.triangles,
      groups: PATH.groups,
      bunnyTris: cellSet.triCount,
      bunnyCells: cellSet.cells.length
    }
  )
  panel.setArm(arm)
  panel.setSpeed(SPEEDS[speedIndex])
  panel.setGhost(ghost)
  panel.setTheme(theme)
  panel.setPlaying(false)
  setView('overview')

  // Playback: recorded frames advance at CONFIG.playFps x speed, independent of the render rate.
  scene.onBeforeRenderObservable.add(() => {
    if (!playing) return
    carry += (engine.getDeltaTime() / 1000) * CONFIG.playFps * SPEEDS[speedIndex]
    const steps = Math.floor(carry)
    if (steps < 1) return
    carry -= steps
    const next = frame + steps
    if (next >= replay.frames - 1) {
      show(replay.frames - 1)
      setPlaying(false)
    } else {
      show(next)
    }
  })
  scene.onAfterRenderObservable.add(() => status.tick())

  // Keys: Space plays or pauses, the arrow keys step one recorded frame. Ignored while a control has the focus.
  const onKey = (e) => {
    const tag = e.target && e.target.tagName
    if (tag === 'INPUT' || tag === 'BUTTON' || tag === 'SUMMARY' || tag === 'LI') return
    if (e.key === ' ') {
      e.preventDefault()
      if (!playing && frame >= replay.frames - 1) show(0)
      setPlaying(!playing)
    } else if (e.key === 'ArrowRight') {
      setPlaying(false)
      show(frame + 1)
    } else if (e.key === 'ArrowLeft') {
      setPlaying(false)
      show(frame - 1)
    }
  }
  window.addEventListener('keydown', onKey)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready: ' + replay.frames + ' recorded frames, ' + replay.balls.length + ' misses, rule replay agrees on ' + replay.agree)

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
