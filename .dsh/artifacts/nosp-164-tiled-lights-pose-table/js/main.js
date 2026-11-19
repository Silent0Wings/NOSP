import { CONFIG, palette, STEPS } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { buildLights } from '../world/lights.js'
import {
  poseBasis,
  viewPoints,
  buildTileFrusta,
  exactLists,
  buildTable,
  tableLookup,
  frustumLines
} from '../systems/tiles.js'
import { createGuide } from '../ui/guide.js'

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

async function main() {
  const canvas = document.getElementById('renderCanvas')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const view = CONFIG.view
  const eye = view.eye
  const frusta = buildTileFrusta(view.grid, (view.fovDeg * Math.PI) / 180, view.near, view.far)
  const lights = buildLights(CONFIG.lights)
  const N = lights.pos.length
  const T = frusta.length
  const table = buildTable(lights.pos, lights.radius, frusta, eye, CONFIG.table)
  const allLights = Array.from({ length: N }, (_, i) => i)

  const scene = createScene(engine, canvas)

  // Scenery: a ground plane, the eye, the lights as dots.
  const groundMat = new BABYLON.StandardMaterial('groundMat', scene)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 44, height: 44 }, scene)
  ground.position.y = -0.5
  ground.material = groundMat
  ground.isPickable = false

  const eyeMat = new BABYLON.StandardMaterial('eyeMat', scene)
  eyeMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const eyeMesh = BABYLON.MeshBuilder.CreateSphere('eye', { diameter: 1.2 }, scene)
  eyeMesh.position = new BABYLON.Vector3(eye[0], eye[1], eye[2])
  eyeMesh.material = eyeMat
  eyeMesh.isPickable = false

  // Two materials: a light not on the selected tile's list (0), and a light on it (1).
  const lightMats = [new BABYLON.StandardMaterial('lightBase', scene), new BABYLON.StandardMaterial('lightHot', scene)]
  for (const m of lightMats) m.specularColor = new BABYLON.Color3(0, 0, 0)
  const lightMeshes = lights.pos.map((p, i) => {
    const m = BABYLON.MeshBuilder.CreateSphere('light_' + i, { diameter: 0.9 }, scene)
    m.position = new BABYLON.Vector3(p[0], p[1], p[2])
    m.isPickable = false
    return m
  })
  const shown = new Int8Array(N).fill(-1)

  let frustum = null
  let frustumKey = ''
  const state = {
    arm: 'plain',
    yaw: CONFIG.pose.yawDefault,
    pitch: CONFIG.pose.pitchDefault,
    play: false,
    clock: 0,
    tile: -1
  }

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    const base = BABYLON.Color3.FromHexString(pal.base)
    const hot = BABYLON.Color3.FromHexString(pal.hot)
    lightMats[0].diffuseColor = base
    lightMats[0].emissiveColor = base.scale(0.3)
    lightMats[1].diffuseColor = hot
    lightMats[1].emissiveColor = hot.scale(0.5)
    const e = BABYLON.Color3.FromHexString(pal.eye)
    eyeMat.diffuseColor = e
    eyeMat.emissiveColor = e.scale(0.5)
    if (frustum) frustum.color = BABYLON.Color3.FromHexString(pal.frustum)
  }

  // Recomputes the lists for the current pose and arm, then the lights, the pyramid, the tile map and the counter.
  function evaluate() {
    const basis = poseBasis(state.yaw, state.pitch)
    const exact = exactLists(viewPoints(lights.pos, eye, basis), lights.radius, frusta)
    const hit = tableLookup(table, state.yaw, state.pitch)

    let lists
    let checks
    let missed = 0
    if (state.arm === 'plain') {
      lists = frusta.map(() => allLights)
      checks = T * N
    } else if (state.arm === 'binned' || hit === null) {
      lists = exact.perTile
      checks = exact.pairs
    } else {
      // The table's lists for this pose, and a count of the exact pairs they leave out (demo check).
      lists = []
      for (let t = 0; t < T; t++) {
        const arr = []
        for (let l = 0; l < N; l++) {
          if (hit.mask[t * N + l]) arr.push(l)
        }
        lists.push(arr)
        for (const l of exact.perTile[t]) {
          if (!hit.mask[t * N + l]) missed += 1
        }
      }
      checks = hit.total
    }

    const tileCounts = lists.map((l) => l.length)
    const selected = state.tile
    const onList = new Uint8Array(N)
    if (selected >= 0) {
      for (const l of lists[selected]) onList[l] = 1
    }
    for (let l = 0; l < N; l++) {
      const s = onList[l]
      if (shown[l] !== s) {
        lightMeshes[l].material = lightMats[s]
        shown[l] = s
      }
    }

    // The view's pyramid and tile grid, redrawn only when the pose changes.
    const key = state.yaw.toFixed(1) + ',' + state.pitch.toFixed(1)
    if (key !== frustumKey) {
      frustumKey = key
      if (frustum) frustum.dispose()
      const lines = frustumLines(eye, basis, view.fovDeg, view.grid, view.pyramidDepth).map(([a, b]) => [
        new BABYLON.Vector3(a[0], a[1], a[2]),
        new BABYLON.Vector3(b[0], b[1], b[2])
      ])
      frustum = BABYLON.MeshBuilder.CreateLineSystem('frustum', { lines }, scene)
      frustum.isPickable = false
      frustum.color = BABYLON.Color3.FromHexString(palette(theme).frustum)
    }

    const listsMore =
      state.arm === 'table' && hit !== null && exact.pairs > 0
        ? Math.round((checks / exact.pairs - 1) * 100) + ' %'
        : '-'
    guide.updateTiles(tileCounts, selected, N)
    guide.update({
      arm: state.arm,
      checks,
      plainChecks: T * N,
      missed,
      served: hit !== null,
      outside: state.arm === 'table' && hit === null,
      selected,
      selectedCount: selected >= 0 ? tileCounts[selected] : 0,
      listsMore
    })
  }

  function setArm(a) {
    state.arm = a
    guide.setArm(a)
    evaluate()
  }

  function setPlay(on) {
    state.play = on
    guide.setPlay(on)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    guide.setTheme(name)
    evaluate()
  }

  const guide = createGuide(
    {
      onStep: (i) => {
        guide.setStep(i)
        setArm(STEPS[i].arm)
      },
      onArm: (a) => setArm(a),
      onYaw: (v) => {
        setPlay(false)
        state.yaw = v
        evaluate()
      },
      onPitch: (v) => {
        setPlay(false)
        state.pitch = v
        evaluate()
      },
      onPlay: () => setPlay(!state.play),
      onTile: (t) => {
        state.tile = state.tile === t ? -1 : t
        evaluate()
      },
      onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
    },
    { grid: view.grid }
  )

  // Play turns the view back and forth: yaw follows a sine, so it leaves the table's range at its ends.
  scene.onBeforeRenderObservable.add(() => {
    if (!state.play) return
    state.clock += engine.getDeltaTime() / 1000
    state.yaw = CONFIG.pose.yawMax * Math.sin((2 * Math.PI * state.clock) / CONFIG.playSeconds)
    guide.setPose(state.yaw, state.pitch)
    evaluate()
  })

  guide.setStep(0)
  guide.setPose(state.yaw, state.pitch)
  guide.setPlay(false)
  guide.setTheme(theme)
  applyColors()
  setArm(STEPS[0].arm)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + N + ' lights and ' + table.cells.size + ' table cells')

  window.addEventListener('beforeunload', () => {
    stopLoop()
    scene.dispose()
    engine.dispose()
  })
}

main().catch((error) => {
  const detail = error && error.message ? error.message : String(error) + ' (no message)'
  console.error('[scene3d] failed to start: ' + detail)
  fail('3D scene failed to start: ' + detail)
})
