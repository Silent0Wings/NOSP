import { CONFIG, palette, STEPS } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { buildBlocks, makeBlockMeshes } from '../world/blocks.js'
import { lightPose, framePlanes, inFrustum, ownersOf, frustumSegments } from '../world/frustum.js'
import { buildTable } from '../systems/table.js'
import { createGuide } from '../ui/guide.js'

// What each group is drawn as: 0 drawn, 1 skipped by the table (inside the frustum), 2 outside the frustum.
const DRAWN = 0
const SKIPPED = 1
const OUTSIDE = 2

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

  const target = CONFIG.target
  const groups = buildBlocks(CONFIG.mesh)
  const table = buildTable(groups, CONFIG.light, CONFIG.table, target)
  const scene = createScene(engine, canvas, target)

  const blocks = makeBlockMeshes(scene, groups)
  const mats = [0, 1, 2].map((i) => new BABYLON.StandardMaterial('state' + i, scene))
  const groundMat = new BABYLON.StandardMaterial('ground', scene)
  const lightMat = new BABYLON.StandardMaterial('lightMat', scene)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 36, height: 36 }, scene)
  ground.material = groundMat
  ground.isPickable = false
  const lightMesh = BABYLON.MeshBuilder.CreateSphere('light', { diameter: 0.5 }, scene)
  lightMesh.material = lightMat
  lightMesh.isPickable = false
  for (const m of mats) {
    m.specularColor = new BABYLON.Color3(0, 0, 0)
    m.backFaceCulling = true
  }
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  lightMat.specularColor = new BABYLON.Color3(0, 0, 0)

  let frustum = null
  let frustumKey = ''
  const state = {
    mode: 'whole',
    az: CONFIG.light.azimuthDeg,
    el: CONFIG.light.elevationDeg,
    play: false,
    step: 0
  }
  const shown = new Int8Array(groups.length).fill(-1)

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.drawn, pal.skipped, pal.outside]
    for (let i = 0; i < 3; i++) {
      const c = BABYLON.Color3.FromHexString(hex[i])
      mats[i].diffuseColor = c
      mats[i].emissiveColor = c.scale(0.15)
    }
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    const lc = BABYLON.Color3.FromHexString(pal.light)
    lightMat.diffuseColor = lc
    lightMat.emissiveColor = lc
    if (frustum) frustum.color = BABYLON.Color3.FromHexString(pal.frustum)
  }

  // Recomputes the three states for the current light spot and mode, then the frustum, the light and the counters.
  // whole: nothing is tested, every group is drawn. tuned: every group is tested, the ones inside are drawn.
  // table: only the groups the table lists are tested, the ones inside the frustum are drawn.
  function evaluate() {
    const pose = lightPose(CONFIG.light, state.az, state.el, target)
    const planes = framePlanes(pose)
    const cell = table.lookup(state.az, state.el)
    const owners = ownersOf(pose, groups, CONFIG.table.rays)
    const isOwner = new Uint8Array(groups.length)
    for (const g of owners) isOwner[g] = 1

    let drawn = 0
    let inside = 0
    let missed = 0
    for (let g = 0; g < groups.length; g++) {
      const inF = inFrustum(groups[g], planes)
      if (inF) inside += 1
      let s
      if (state.mode === 'whole') {
        s = DRAWN
        drawn += 1
      } else if (state.mode === 'tuned') {
        s = inF ? DRAWN : OUTSIDE
        drawn += inF ? 1 : 0
      } else {
        const kept = inF && cell.flags[g] === 1
        if (kept) {
          s = DRAWN
          drawn += 1
        } else {
          s = inF ? SKIPPED : OUTSIDE
        }
        if (isOwner[g] && !kept) missed += 1
      }
      if (shown[g] !== s) {
        blocks[g].material = mats[s]
        shown[g] = s
      }
    }

    // The light marker, and the frustum wire when the light has moved.
    const p = pose.pos
    lightMesh.position = new BABYLON.Vector3(p[0], p[1], p[2])
    const key = state.az.toFixed(2) + ',' + state.el.toFixed(2)
    if (key !== frustumKey) {
      frustumKey = key
      if (frustum) frustum.dispose()
      const lines = frustumSegments(pose).map(([a, b]) => [
        new BABYLON.Vector3(a[0], a[1], a[2]),
        new BABYLON.Vector3(b[0], b[1], b[2])
      ])
      frustum = BABYLON.MeshBuilder.CreateLineSystem('frustum', { lines }, scene)
      frustum.isPickable = false
      frustum.color = BABYLON.Color3.FromHexString(palette(theme).frustum)
    }

    const tested = state.mode === 'whole' ? 0 : state.mode === 'tuned' ? groups.length : cell.count
    guide.update({ tested, drawn, missed, inside })
  }

  function setMode(m) {
    state.mode = m
    guide.setMode(m)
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
        state.step = i
        guide.setStep(i)
        setMode(STEPS[i].mode)
      },
      onMode: (m) => setMode(m),
      onAz: (v) => {
        setPlay(false)
        state.az = v
        evaluate()
      },
      onEl: (v) => {
        setPlay(false)
        state.el = v
        evaluate()
      },
      onPlay: () => setPlay(!state.play),
      onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
    },
    { total: groups.length }
  )

  // Play turns the light around the mesh once every playSeconds.
  scene.onBeforeRenderObservable.add(() => {
    if (!state.play) return
    state.az = (state.az + (engine.getDeltaTime() / 1000) * (360 / CONFIG.playSeconds)) % 360
    guide.setLight(state.az, state.el)
    evaluate()
  })

  guide.setStep(0)
  guide.setLight(state.az, state.el)
  guide.setPlay(false)
  guide.setTheme(theme)
  applyColors()
  state.mode = STEPS[0].mode
  evaluate()

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + groups.length + ' groups and ' + table.cellCount + ' table cells')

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
