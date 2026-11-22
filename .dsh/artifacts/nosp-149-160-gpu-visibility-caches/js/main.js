import { CONFIG, palette, STEPS } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { buildParts } from '../world/mesh.js'
import { cameraPos, visibleParts } from '../world/visibility.js'
import { EveryFrame, Onion, TunedOnion, Table } from '../cache/caches.js'
import { createGuide } from '../ui/guide.js'
import { attachReal149 } from '../network/real149view.js'

// What each part is drawn as: 0 skipped, 1 drawn from a stored answer, 2 drawn from a fresh answer this frame.
const SKIPPED = 0
const CACHED = 1
const FRESH = 2

const RAD = Math.PI / 180
const DEG = 180 / Math.PI

function fail(message) {
  const box = document.getElementById('stage')
  const note = document.createElement('div')
  note.className = 'scene-error'
  note.textContent = message
  box.appendChild(note)
}

// Angle in degrees, wrapped to -180..180 for the read-out.
function wrapDeg(d) {
  return ((((d + 180) % 360) + 360) % 360) - 180
}

// Unit vector and the two perpendicular unit vectors of a direction (plain arrays, no library call).
function basis(d) {
  const helper = Math.abs(d[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]
  let u = [d[1] * helper[2] - d[2] * helper[1], d[2] * helper[0] - d[0] * helper[2], d[0] * helper[1] - d[1] * helper[0]]
  const lu = Math.hypot(u[0], u[1], u[2])
  u = [u[0] / lu, u[1] / lu, u[2] / lu]
  const v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
  return [u, v]
}

async function main() {
  const canvas = document.getElementById('renderCanvas')

  const source = await loadBabylon()
  console.info('[scene3d] Babylon.js loaded from ' + source)
  const { engine, kind } = await createEngine(canvas)

  let theme = initialTheme()
  applyTheme(theme)

  const target = CONFIG.target
  const parts = buildParts(CONFIG.mesh)
  const { scene, camera } = createScene(engine, canvas, target, CONFIG.camera)

  // One mesh per part, with three materials: skipped, cached, fresh.
  const mats = [0, 1, 2].map((i) => new BABYLON.StandardMaterial('state' + i, scene))
  const groundMat = new BABYLON.StandardMaterial('ground', scene)
  for (const m of mats) m.specularColor = new BABYLON.Color3(0, 0, 0)
  groundMat.specularColor = new BABYLON.Color3(0, 0, 0)
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 30, height: 30 }, scene)
  ground.material = groundMat
  ground.isPickable = false

  const blocks = parts.map((p) => {
    const box = BABYLON.MeshBuilder.CreateBox('part' + p.id, { width: p.size, depth: p.size, height: p.height }, scene)
    box.position = new BABYLON.Vector3(p.x, p.height / 2, p.z)
    box.isPickable = false
    box.material = mats[SKIPPED]
    return box
  })
  const shown = new Int8Array(parts.length).fill(-1)

  // The caches. Each variant keeps its own stored answers.
  const zone = CONFIG.zoneDeg
  const caches = {
    every: new EveryFrame(),
    onion: new Onion(zone),
    table: new Table(CONFIG.table.cellDeg, CONFIG.table.capacity),
    tuned: new TunedOnion(zone, CONFIG.tunedAnchors)
  }
  const labels = {
    every: 'stored answers',
    onion: 'anchor, zone around it',
    table: 'stored answers in the table',
    tuned: 'anchors, of 4'
  }

  const state = {
    variant: 'every',
    speed: CONFIG.speedStart,
    playing: true,
    view: 0,
    sizeIdx: 0,
    step: 0,
    frames: 0,
    ring: new Uint8Array(CONFIG.window),
    ringAt: 0
  }
  let cur = caches[state.variant]
  let coneKey = ''
  let cones = []

  function applyColors() {
    const pal = palette(theme)
    scene.clearColor = BABYLON.Color4.FromHexString(pal.clear + 'ff')
    const hex = [pal.skipped, pal.cached, pal.fresh]
    for (let i = 0; i < 3; i++) {
      const c = BABYLON.Color3.FromHexString(hex[i])
      mats[i].diffuseColor = c
      mats[i].emissiveColor = c.scale(0.15)
    }
    groundMat.diffuseColor = BABYLON.Color3.FromHexString(pal.ground)
    groundMat.emissiveColor = BABYLON.Color3.FromHexString(pal.ground).scale(0.3)
    for (const c of cones) c.color = BABYLON.Color3.FromHexString(pal.cone)
    shown.fill(-1)
  }

  // The validity zone of each anchor, drawn as a cone from the hill's centre out to the anchor's camera spot.
  // The cone's half-angle is the zone size in degrees.
  function buildCones(anchors) {
    const key = anchors.map((p) => p.a.toFixed(2) + ',' + p.b.toFixed(2)).join(';')
    if (key === coneKey) return
    coneKey = key
    for (const c of cones) c.dispose()
    cones = []
    const pal = palette(theme)
    for (const pose of anchors) {
      const pos = cameraPos(pose.a, pose.b, camera.radius, target)
      const dx = pos[0] - target[0]
      const dy = pos[1] - target[1]
      const dz = pos[2] - target[2]
      const len = Math.hypot(dx, dy, dz)
      const dir = [dx / len, dy / len, dz / len]
      const [u, v] = basis(dir)
      const rim = Math.tan(zone * RAD) * len
      const apex = new BABYLON.Vector3(target[0], target[1], target[2])
      const rimPoint = (t) => {
        const c = Math.cos(t)
        const s = Math.sin(t)
        return new BABYLON.Vector3(
          target[0] + dir[0] * len + rim * (c * u[0] + s * v[0]),
          target[1] + dir[1] * len + rim * (c * u[1] + s * v[1]),
          target[2] + dir[2] * len + rim * (c * u[2] + s * v[2])
        )
      }
      const lines = []
      for (let k = 0; k < 8; k++) lines.push([apex, rimPoint((k * Math.PI) / 4)])
      const circle = []
      for (let k = 0; k <= 32; k++) circle.push(rimPoint((k * Math.PI) / 16))
      lines.push(circle)
      const sys = BABYLON.MeshBuilder.CreateLineSystem('cone' + cones.length, { lines }, scene)
      sys.isPickable = false
      sys.color = BABYLON.Color3.FromHexString(pal.cone)
      cones.push(sys)
    }
  }

  // The network stands in here: the exact visibility of the parts from this camera spot.
  const net = (pose) => visibleParts(cameraPos(pose.a, pose.b, camera.radius, target), parts)

  // One frame: move the camera, ask the current variant, colour the parts, update the read-out.
  function frame() {
    if (real && real.isOn()) return
    if (state.playing && state.speed > 0) camera.alpha += state.speed * RAD
    const pose = { a: wrapDeg(camera.alpha * DEG), b: camera.beta * DEG }

    const res = cur.decide(pose, net)
    const answer = res.answer
    // The true answer is only needed to count the wrongly skipped parts (reported, never a pass or fail).
    const truth = res.fresh ? answer : net(pose)

    let drawn = 0
    let holes = 0
    for (let i = 0; i < parts.length; i++) {
      if (answer[i]) drawn += 1
      if (truth[i] && !answer[i]) holes += 1
      const s = !answer[i] ? SKIPPED : res.fresh ? FRESH : CACHED
      if (shown[i] !== s) {
        blocks[i].material = mats[s]
        shown[i] = s
      }
    }

    // The read-out: the share of the last frames on which the network ran.
    state.ring[state.ringAt] = res.fresh ? 1 : 0
    state.ringAt = (state.ringAt + 1) % CONFIG.window
    state.frames += 1
    const seen = Math.min(state.frames, CONFIG.window)
    let runsInWindow = 0
    for (let k = 0; k < seen; k++) runsInWindow += state.ring[k]

    buildCones(cur.anchors())

    guide.update({
      runPct: Math.round((runsInWindow / seen) * 100),
      fresh: res.fresh,
      drawn,
      total: parts.length,
      holes,
      stored: cur.stored(),
      storedLabel: labels[state.variant]
    })
  }

  function resetVariant(id) {
    state.variant = id
    cur = caches[id]
    cur.reset()
    state.ring.fill(0)
    state.ringAt = 0
    state.frames = 0
    guide.setVariant(id)
    guide.setHeadline(id, state.sizeIdx)
  }

  function setTheme(name) {
    theme = name
    applyTheme(name)
    storeTheme(name)
    applyColors()
    guide.setTheme(name)
  }

  const guide = createGuide({
    onStep: (i) => {
      state.step = i
      guide.setStep(i)
      const s = STEPS[i]
      resetVariant(s.variant)
      state.speed = s.speed
      if (s.speed > 0) state.playing = true
      guide.setSpeed(state.speed)
      guide.setPlay(state.playing)
    },
    onVariant: (id) => resetVariant(id),
    onSpeed: (n) => {
      state.speed = n * CONFIG.speedStep
      if (state.speed > 0) state.playing = true
      guide.setSpeed(state.speed)
      guide.setPlay(state.playing)
    },
    onTeleport: () => {
      state.view = (state.view + 1) % CONFIG.views.length
      const v = CONFIG.views[state.view]
      camera.alpha = v.a * RAD
      camera.beta = v.b * RAD
    },
    onPlay: () => {
      state.playing = !state.playing
      guide.setPlay(state.playing)
    },
    onSize: (i) => {
      state.sizeIdx = i
      guide.setSize(i)
      guide.setHeadline(state.variant, i)
    },
    onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
  })

  guide.setStep(0)
  guide.setSize(0)
  guide.setSpeed(state.speed)
  guide.setPlay(state.playing)
  guide.setTheme(theme)
  applyColors()
  resetVariant(STEPS[0].variant)

  // The real network view (network/real149view.js): hides the illustration while it is on.
  const real = attachReal149({
    scene,
    camera,
    onEnter: () => {
      state.playing = false
      guide.setPlay(false)
      for (const b of blocks) b.setEnabled(false)
      ground.setEnabled(false)
      for (const c of cones) c.setEnabled(false)
      for (const el of document.querySelectorAll('.stage .hud, .stage .dock')) el.hidden = true
    },
    onLeave: () => {
      for (const b of blocks) b.setEnabled(true)
      ground.setEnabled(true)
      for (const c of cones) c.setEnabled(true)
      for (const el of document.querySelectorAll('.stage .hud, .stage .dock')) el.hidden = false
      shown.fill(-1)
    }
  })

  scene.onBeforeRenderObservable.add(frame)

  const stopLoop = startLoop(engine, scene, canvas)
  console.info('[scene3d] ready (' + kind + ') with ' + parts.length + ' parts')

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
