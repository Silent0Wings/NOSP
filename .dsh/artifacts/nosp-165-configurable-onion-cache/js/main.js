import { CONFIG, palette, STEPS } from '../config/constants.js'
import { loadBabylon, createEngine } from '../core/engine.js'
import { createScene } from '../core/scene.js'
import { startLoop } from '../core/loop.js'
import { initialTheme, applyTheme, storeTheme } from '../core/theme.js'
import { buildParts } from '../world/mesh.js'
import { cameraPos, visibleParts } from '../world/visibility.js'
import { ConfigurableOnion } from '../cache/onion.js'
import { createGuide } from '../ui/guide.js'

// What each part is drawn as: 0 skipped, 1 drawn from a stored answer (hit), 2 drawn from a fresh answer (miss).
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

  // One mesh per part, with three materials: skipped, stored answer, fresh answer.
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

  // The starting values are the first step of the tour.
  const first = STEPS[0]
  const state = {
    anchors: first.anchors,
    zone: first.zone,
    speed: first.speed,
    playing: true,
    view: 0,
    jump: first.jump,
    proto: 'per_view',
    sizeIdx: 0,
    frames: 0,
    misses: new Uint8Array(CONFIG.window),
    at: 0
  }
  const cache = new ConfigurableOnion(state.anchors, state.zone)
  let cones = []
  let coneKey = ''

  // The network stands in here: the exact visibility of the parts from this camera spot.
  const net = (pose) => visibleParts(cameraPos(pose.a, pose.b, camera.radius, target), parts)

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

  // The zone of each stored answer, drawn as a cone from the hill's centre out to the stored camera spot.
  // The cone's half-angle is the zone size in degrees.
  function buildCones(anchors) {
    const key = anchors.map((p) => p.a.toFixed(2) + ',' + p.b.toFixed(2)).join(';') + '|' + state.zone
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
      const rim = Math.tan(state.zone * RAD) * len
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

  function resetWindow() {
    state.misses.fill(0)
    state.at = 0
    state.frames = 0
  }

  // Changing the anchor count or the zone clears the stored answers and the read-out.
  function changeCache() {
    cache.setSettings(state.anchors, state.zone)
    resetWindow()
  }

  // One frame: move the camera, ask the cache, colour the parts, update the read-out.
  function frame() {
    if (state.playing && state.speed > 0) camera.alpha += state.speed * RAD
    const pose = { a: wrapDeg(camera.alpha * DEG), b: camera.beta * DEG }

    const res = cache.decide(pose, net)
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

    // The read-out: hits and misses over the last frames.
    state.misses[state.at] = res.fresh ? 1 : 0
    state.at = (state.at + 1) % CONFIG.window
    state.frames += 1
    const seen = Math.min(state.frames, CONFIG.window)
    let misses = 0
    for (let k = 0; k < seen; k++) misses += state.misses[k]
    const hits = seen - misses

    buildCones(cache.anchors())

    guide.update({
      hitPct: Math.round((hits / seen) * 100),
      hits,
      misses,
      fresh: res.fresh,
      drawn,
      total: parts.length,
      holes,
      stored: cache.stored(),
      max: state.anchors
    })
  }

  function setPlaying(on) {
    state.playing = on
    guide.setPlay(on)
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
      const s = STEPS[i]
      guide.setStep(i)
      state.anchors = s.anchors
      state.zone = s.zone
      state.speed = s.speed
      state.jump = s.jump
      changeCache()
      guide.setSliders(state)
      guide.setJump(state.jump)
      setPlaying(true)
    },
    onAnchors: (n) => {
      state.anchors = n
      changeCache()
      guide.setSliders(state)
    },
    onZone: (z) => {
      state.zone = z
      changeCache()
      guide.setSliders(state)
    },
    onSpeed: (v) => {
      state.speed = v
      if (v > 0) setPlaying(true)
      guide.setSliders(state)
    },
    onTeleport: () => {
      state.view = (state.view + 1) % CONFIG.views.length
      const v = CONFIG.views[state.view]
      camera.alpha = v.a * RAD
      camera.beta = v.b * RAD
      if (state.jump === 'clear') {
        cache.reset()
        resetWindow()
      }
    },
    onPlay: () => setPlaying(!state.playing),
    onJump: (mode) => {
      state.jump = mode
      guide.setJump(mode)
    },
    onSize: (i) => {
      state.sizeIdx = i
      guide.setSize(i)
      guide.setHeadline(state.proto, i)
    },
    onProtocol: (id) => {
      state.proto = id
      guide.setProtocol(id)
      guide.setHeadline(id, state.sizeIdx)
    },
    onTheme: () => setTheme(theme === 'dark' ? 'light' : 'dark')
  })

  guide.setStep(0)
  guide.setSize(0)
  guide.setProtocol(state.proto)
  guide.setHeadline(state.proto, state.sizeIdx)
  guide.setSliders(state)
  guide.setJump(state.jump)
  guide.setPlay(state.playing)
  guide.setTheme(theme)
  applyColors()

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
