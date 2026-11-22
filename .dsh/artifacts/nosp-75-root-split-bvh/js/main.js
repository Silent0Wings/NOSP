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
    paintBunny()
    planeMat.emissiveColor = BABYLON.Color3.FromHexString(pal.plane).scale(0.4)
    // The ray line and the wall are rebuilt on the next evaluate, so they pick up the new colour too.
    rayKey = ''
    wallKey = ''
  }

  // Recomputes the split for the current rays and mode, then the block colours, the wall, the ray marker and counters.
  function evaluate() {
    if (bunnyOn) return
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

  // -- The recorded bunny and the real lookup (network/live75.js, world/bunny.js). Loaded on the side: if it fails, the
  // block demo is untouched and the live block says so in one line.
  const BUNNY_SIZE = 5 // page units for the longest side of the bunny
  const app = document.getElementById('app')
  const bunnyBtn = document.getElementById('bunnyBtn')
  const liveStatus = document.getElementById('liveStatus')
  const liveViewLine = document.getElementById('liveView')
  const dockHint = document.getElementById('dockHint')
  const AXES = ['X', 'Y', 'Z']
  let lookup = null
  let bunny = null // { frame, mesh, material, box, ext, plane, planeId, pick }
  let bunnyOn = false
  let saved = null
  let lastCam = ''
  let liveView = -1

  function paintBunny() {
    if (!bunny) return
    const pal = palette(theme)
    const c = BABYLON.Color3.FromHexString(pal.sideA)
    bunny.material.diffuseColor = c
    bunny.material.emissiveColor = c.scale(0.15)
    bunny.box.material.emissiveColor = BABYLON.Color3.FromHexString(pal.source)
    bunny.planeId = -1 // the plane is rebuilt with the new colour on the next frame
  }

  async function ensureBunny() {
    if (bunny) return
    const mod = await import('../world/bunny.js')
    const frame = mod.bunnyFrame(BUNNY_SIZE)
    const made = mod.buildBunny(scene, frame)
    const ext = [0, 1, 2].map((k) => (frame.max[k] - frame.min[k]) * frame.size)
    const box = BABYLON.MeshBuilder.CreateBox('bunnyBox', { width: ext[0], height: ext[1], depth: ext[2] }, scene)
    box.position = new BABYLON.Vector3(
      ((frame.min[0] + frame.max[0]) / 2) * frame.size,
      ((frame.min[1] + frame.max[1]) / 2) * frame.size + frame.lift,
      ((frame.min[2] + frame.max[2]) / 2) * frame.size
    )
    const wire = new BABYLON.StandardMaterial('bunnyBoxMat', scene)
    wire.wireframe = true
    wire.disableLighting = true
    box.material = wire
    box.isPickable = false
    bunny = { frame, mesh: made.mesh, material: made.material, box, ext, plane: null, planeId: -1, pick: null }
    paintBunny()
  }

  // The picked plane as a thin translucent wall across the bunny's box: axis 0..2, t = fraction of the box.
  function drawPlane(axis, t, id) {
    if (!bunny || bunny.planeId === id) return
    bunny.planeId = id
    if (bunny.plane) bunny.plane.dispose()
    const f = bunny.frame
    const ext = bunny.ext.map((e) => e * 1.1)
    ext[axis] = 0.05
    const wallBox = BABYLON.MeshBuilder.CreateBox('bunnyPlane', { width: ext[0], height: ext[1], depth: ext[2] }, scene)
    const pos = [
      ((f.min[0] + f.max[0]) / 2) * f.size,
      ((f.min[1] + f.max[1]) / 2) * f.size + f.lift,
      ((f.min[2] + f.max[2]) / 2) * f.size
    ]
    pos[axis] = (f.min[axis] + t * (f.max[axis] - f.min[axis])) * f.size + (axis === 1 ? f.lift : 0)
    wallBox.position = new BABYLON.Vector3(pos[0], pos[1], pos[2])
    wallBox.material = planeMat
    wallBox.isPickable = false
    bunny.plane = wallBox
  }

  function fmt(x) {
    return Math.round(x).toLocaleString('en-US')
  }

  function describe(p, angleDeg) {
    const where = p.held ? 'a held-out view (a cap view: the table never saw it)' : 'a training row (it is in the table)'
    let text =
      'Nearest recorded view: ' + p.view + ' (distance shell ' + (p.shell + 1) + ' of 6, direction ' + p.direction + '), ' +
      angleDeg.toFixed(1) + '° from your camera. It is ' + where + '. '
    text += 'Root plane picked here, in your browser: cut ' + AXES[p.axis] + ' at ' + Math.round(p.t * 100) + ' % of the box (plane ' + p.id + ').'
    if (p.held) text += p.recordedPick === p.id ? ' The recorded rule picked the same plane.' : ' The recorded rule picked plane ' + p.recordedPick + '.'
    else text += ' The recorded run made no pick for training rows; this is the rule run with that row left out.'
    if (p.rejected) text += ' The build rejected that plane, so it counts as plain bvh-index.'
    text +=
      ' Counted cost, recorded: ' + fmt(p.cost) + ' with this root, ' + fmt(p.plain) + ' for plain bvh-index (this root is ' +
      (p.cost / p.plain).toFixed(3) + ' of it), ' + fmt(p.sah) + ' for the default SAH tree (' + (p.cost / p.sah).toFixed(3) + ' of it).'
    return text
  }

  // Each frame in bunny mode: the recorded view nearest the camera, and its pick, only when the camera moved.
  function updateBunny() {
    const cam = scene.activeCamera
    const key = cam.alpha.toFixed(3) + ',' + cam.beta.toFixed(3) + ',' + cam.radius.toFixed(2)
    if (key === lastCam && bunny.planeId >= 0) return
    lastCam = key
    const scale = lookup.meta.meshScale / BUNNY_SIZE // page units -> the recorded mesh's own units
    const off = cam.position.subtract(cam.target)
    const near = lookup.nearestView([off.x * scale, off.y * scale, off.z * scale])
    if (near.view !== liveView || bunny.planeId < 0) {
      liveView = near.view
      bunny.pick = lookup.pickFor(near.view)
      drawPlane(bunny.pick.axis, bunny.pick.t, bunny.pick.id)
    }
    const p = bunny.pick
    liveViewLine.textContent = describe(p, near.angleDeg)
    dockHint.textContent =
      'View ' + p.view + (p.held ? ' (held out)' : ' (training row)') + ': cut ' + AXES[p.axis] + ' at ' + Math.round(p.t * 100) +
      ' %, counted cost ' + (p.cost / p.plain).toFixed(3) + ' of plain bvh-index, ' + (p.cost / p.sah).toFixed(3) + ' of the default SAH. Drag to turn the bunny.'
  }

  async function setBunny(on) {
    if (on === bunnyOn) return
    const cam = scene.activeCamera
    if (on) {
      try {
        await ensureBunny()
      } catch (error) {
        console.warn('[live75] ' + error)
        liveViewLine.textContent = 'The bunny could not be drawn here (' + (error && error.message ? error.message : error) + '). The block demo is unchanged.'
        return
      }
      bunnyOn = true
      saved = { alpha: cam.alpha, beta: cam.beta, radius: cam.radius, target: cam.target.clone(), lo: cam.lowerRadiusLimit, hi: cam.upperRadiusLimit }
      setPlay(false)
      app.classList.add('bunny-mode')
      for (const m of meshes) m.setEnabled(false)
      if (wall) wall.setEnabled(false)
      if (ray) ray.setEnabled(false)
      sourceMesh.setEnabled(false)
      bunny.mesh.setEnabled(true)
      bunny.box.setEnabled(true)
      cam.lowerRadiusLimit = 3
      cam.upperRadiusLimit = 110
      cam.setTarget(new BABYLON.Vector3(0, bunny.frame.lift, 0))
      // Shell 3 of the recorded rig (radius 0.3747 in the mesh's own units) to start.
      cam.radius = (0.3746995 / lookup.meta.meshScale) * BUNNY_SIZE
      cam.alpha = -2.0
      cam.beta = 1.2
      lastCam = ''
      bunny.planeId = -1
      liveView = -1
    } else {
      bunnyOn = false
      app.classList.remove('bunny-mode')
      for (const m of meshes) m.setEnabled(true)
      if (wall) wall.setEnabled(true)
      if (ray) ray.setEnabled(true)
      sourceMesh.setEnabled(true)
      if (bunny) {
        bunny.mesh.setEnabled(false)
        bunny.box.setEnabled(false)
        if (bunny.plane) {
          bunny.plane.dispose()
          bunny.plane = null
        }
        bunny.planeId = -1
      }
      cam.lowerRadiusLimit = saved.lo
      cam.upperRadiusLimit = saved.hi
      cam.setTarget(saved.target)
      cam.alpha = saved.alpha
      cam.beta = saved.beta
      cam.radius = saved.radius
      guide.setMode(state.mode)
      evaluate()
    }
    bunnyBtn.setAttribute('aria-pressed', String(bunnyOn))
    bunnyBtn.textContent = bunnyOn ? 'Back to the blocks' : 'Recorded bunny'
    if (bunnyOn) updateBunny()
    else liveViewLine.textContent = 'Press "Recorded bunny" under the scene, then turn the bunny: the page finds the recorded view nearest your camera and draws the root plane the recorded rule picks for it.'
  }

  bunnyBtn.addEventListener('click', () => setBunny(!bunnyOn))

  import('../network/live75.js')
    .then((mod) => {
      const net = mod.createLookup()
      const check = net.checkRecorded()
      lookup = net
      const m = net.meta
      liveStatus.textContent = ''
      const strong = document.createElement('strong')
      strong.textContent = check.same + ' of ' + check.total
      liveStatus.appendChild(strong)
      liveStatus.appendChild(
        document.createTextNode(
          ' cap picks made here match the recorded rule (nearest-neighbour lookup, k = ' + m.k + ', beta = ' + m.beta +
            ', lam = ' + m.lam + '; ' + check.ms.toFixed(0) + ' ms for all ' + check.total + ' in your browser, not the recorded timing). ' +
            'Idea 75 stored no picks, so the reference picks were recomputed with the recorded Python code and checked against the recorded bunny numbers.'
        )
      )
      bunnyBtn.disabled = false
      console.info('[live75] ' + check.same + '/' + check.total + ' recorded cap picks reproduced')
    })
    .catch((error) => {
      console.warn('[live75] ' + (error && error.message ? error.message : error))
      liveStatus.textContent = 'The live lookup could not load here (' + (error && error.message ? error.message : error) + '). The block demo works as before.'
      liveViewLine.textContent = ''
    })

  scene.onBeforeRenderObservable.add(() => {
    if (bunnyOn && lookup && bunny) updateBunny()
  })

  function setMode(m) {
    if (bunnyOn) setBunny(false)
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
