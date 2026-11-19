import { CONFIG, palette, STEPS } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { buildBlocks, candidatePlanes, planeCoord, sideOf, rayView, evaluatePlane, pickPlane } from '../systems/root.js'
import { createGuide } from '../ui/guide.js'

// What each block is drawn as: 0 entered half of the first side, 1 entered half of the second side, 2 skipped.
const SKIPPED = 2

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
  const cols = CONFIG.mesh.cols
  const blocks = buildBlocks()
  const planes = candidatePlanes(cols)
  const scene = createScene(engine, canvas, target)

  const mats = [0, 1, 2].map((i) => new BABYLON.StandardMaterial('state' + i, scene))
  const groundMat = new BABYLON.StandardMaterial('ground', scene)
  const sourceMat = new BABYLON.StandardMaterial('sourceMat', scene)
  const planeMat = new BABYLON.StandardMaterial('planeMat', scene)
  planeMat.alpha = 0.3
  planeMat.backFaceCulling = false
  for (const m of [...mats, groundMat, sourceMat, planeMat]) m.specularColor = new BABYLON.Color3(0, 0, 0)

  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 36, height: 36 }, scene)
  ground.material = groundMat
  ground.isPickable = false

  const sourceMesh = BABYLON.MeshBuilder.CreateSphere('source', { diameter: 0.5 }, scene)
  sourceMesh.material = sourceMat
  sourceMesh.isPickable = false

  // One box per block, scaled to its height. Its material is set by evaluate().
  const meshes = blocks.map((b, i) => {
    const m = BABYLON.MeshBuilder.CreateBox(
      'block' + i,
      { width: b.max[0] - b.min[0], height: b.max[1] - b.min[1], depth: b.max[2] - b.min[2] },
      scene
    )
    m.position = new BABYLON.Vector3(b.centre[0], b.centre[1], b.centre[2])
    m.isPickable = false
    return m
  })
  const shown = new Int8Array(blocks.length).fill(-1)

  let wall = null
  let wallKey = ''
  let ray = null
  let rayKey = ''

  const state = {
    mode: 'middle',
    az: CONFIG.rayAz,
    el: CONFIG.rayEl,
    play: false,
    step: 0
  }

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.sideA, pal.sideB, pal.skipped]
    for (let i = 0; i < 3; i++) {
      const c = BABYLON.Color3.FromHexString(hex[i])
      mats[i].diffuseColor = c
      mats[i].emissiveColor = c.scale(0.15)
      mats[i].backFaceCulling = true
    }
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    const sc = BABYLON.Color3.FromHexString(pal.source)
    sourceMat.diffuseColor = sc
    sourceMat.emissiveColor = sc
    planeMat.diffuseColor = BABYLON.Color3.FromHexString(pal.plane)
    planeMat.emissiveColor = BABYLON.Color3.FromHexString(pal.plane).scale(0.4)
    // The ray line and the wall are rebuilt on the next evaluate, so they pick up the new colour too.
    rayKey = ''
    wallKey = ''
  }

  // Recomputes the split for the current rays and mode, then the block colours, the wall, the ray marker and counters.
  function evaluate() {
    const view = rayView(state.az, state.el)
    const middle = evaluatePlane(view, blocks, planes[0])
    const picked = pickPlane(view, blocks, planes)
    const active = state.mode === 'middle' ? middle : picked

    // Which side each block is on, and whether any ray enters that side (the side is then tested, else skipped).
    for (let i = 0; i < blocks.length; i++) {
      const side = sideOf(blocks[i], active.plane)
      const s = active.entered[side] ? side : SKIPPED
      if (shown[i] !== s) {
        meshes[i].material = mats[s]
        shown[i] = s
      }
    }

    // The root plane as a translucent wall.
    const key = active.plane.axis + active.plane.k
    if (key !== wallKey) {
      wallKey = key
      if (wall) wall.dispose()
      const c = planeCoord(active.plane)
      const size = cols * CONFIG.mesh.spacing + 1
      wall =
        active.plane.axis === 'x'
          ? BABYLON.MeshBuilder.CreateBox('wall', { width: 0.06, height: 9, depth: size }, scene)
          : BABYLON.MeshBuilder.CreateBox('wall', { width: size, height: 9, depth: 0.06 }, scene)
      wall.position = active.plane.axis === 'x' ? new BABYLON.Vector3(c, 4.5, 0) : new BABYLON.Vector3(0, 4.5, c)
      wall.material = planeMat
      wall.isPickable = false
    }

    // The source marker and a line from it to the scene: the direction the rays come from.
    const s = view.s
    const far = 20
    const sp = new BABYLON.Vector3(s[0] * far, s[1] * far, s[2] * far)
    sourceMesh.position = sp
    const rk = state.az.toFixed(1) + ',' + state.el.toFixed(1)
    if (rk !== rayKey) {
      rayKey = rk
      if (ray) ray.dispose()
      ray = BABYLON.MeshBuilder.CreateLines(
        'rays',
        { points: [sp, new BABYLON.Vector3(0, 0, 0)] },
        scene
      )
      ray.isPickable = false
      ray.color = BABYLON.Color3.FromHexString(palette(theme).source)
    }

    guide.update({
      tests: active.tests,
      skipped: active.skipped,
      middleTests: middle.tests,
      pickedTests: picked.tests,
      plane: active.plane
    })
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
    { blocks: blocks.length, cols }
  )

  // Play turns the ray direction around once every playSeconds.
  scene.onBeforeRenderObservable.add(() => {
    if (!state.play) return
    state.az = (state.az + (engine.getDeltaTime() / 1000) * (360 / CONFIG.playSeconds)) % 360
    guide.setRays(state.az, state.el)
    evaluate()
  })

  guide.setStep(0)
  guide.setRays(state.az, state.el)
  guide.setPlay(false)
  guide.setTheme(theme)
  applyColors()
  guide.setMode(STEPS[0].mode)
  state.mode = STEPS[0].mode
  evaluate()

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + blocks.length + ' blocks and ' + planes.length + ' planes')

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
