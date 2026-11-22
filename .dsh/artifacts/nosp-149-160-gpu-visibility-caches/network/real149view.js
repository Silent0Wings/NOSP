// The "real network" view of the 149 page (item 250): the 1464 parts of mesh T100k_1 as dots at their bounding
// spheres, coloured each frame by the real network's keep / hide decision for the visitor's camera (network/live149.js).
import { createLive149 } from './live149.js'

const KEEP = [0.35, 0.84, 0.55, 1]
const HIDE = [0.88, 0.35, 0.84, 1]

export function attachReal149({ scene, camera, palette, onEnter, onLeave }) {
  const btn = document.getElementById('realBtn')
  const status = document.getElementById('realStatus')
  const line = document.getElementById('realLine')
  let live = null
  let dots = null
  let on = false
  let saved = null
  let lastKey = ''
  let out = null
  const matrices = []

  function ensure() {
    if (live) return true
    try {
      live = createLive149()
    } catch (error) {
      status.textContent = 'The real network could not load here (' + (error && error.message ? error.message : error) + ').'
      return false
    }
    const check = live.checkRecorded()
    status.innerHTML =
      '<strong>' + check.same + ' of ' + check.total + '</strong> keep or hide decisions made here match the recorded GPU run ' +
      '(108 held-out views x ' + live.n + ' parts; largest difference ' + check.worst.toExponential(1) + '; ' +
      check.ms.toFixed(0) + ' ms in your browser).'
    console.info('[live149] ' + check.same + '/' + check.total + ' recorded decisions reproduced, worst ' + check.worst)
    out = new Float64Array(live.n)
    const base = BABYLON.MeshBuilder.CreateSphere('realDot', { diameter: 1, segments: 6 }, scene)
    const mat = new BABYLON.StandardMaterial('realDotMat', scene)
    mat.specularColor = new BABYLON.Color3(0, 0, 0)
    base.material = mat
    base.isPickable = false
    const m = new Float32Array(16 * live.n)
    for (let p = 0; p < live.n; p++) {
      const s = Math.max(0.02, live.radii[p] * 0.55)
      const mat4 = BABYLON.Matrix.Compose(
        new BABYLON.Vector3(s, s, s),
        BABYLON.Quaternion.Identity(),
        new BABYLON.Vector3(live.centres[p * 3], live.centres[p * 3 + 1], live.centres[p * 3 + 2])
      )
      mat4.copyToArray(m, p * 16)
      matrices.push(s)
    }
    base.thinInstanceSetBuffer('matrix', m, 16)
    base.thinInstanceSetBuffer('color', new Float32Array(4 * live.n).fill(1), 4)
    base.setEnabled(false)
    dots = base
    return true
  }

  function nearestRecorded(eye) {
    const m = live.meta
    let best = -1
    let bestDot = -2
    const r = m.rig
    const d = [eye[0] - r[0], eye[1] - r[1], eye[2] - r[2]]
    const l = Math.hypot(d[0], d[1], d[2]) || 1
    for (let v = 0; v < m.views; v++) {
      const e = m.eyes[v]
      const u = [e[0] - r[0], e[1] - r[1], e[2] - r[2]]
      const lu = Math.hypot(u[0], u[1], u[2]) || 1
      const dot = (d[0] * u[0] + d[1] * u[1] + d[2] * u[2]) / (l * lu)
      if (dot > bestDot) {
        bestDot = dot
        best = v
      }
    }
    return { view: best, angleDeg: (Math.acos(Math.min(1, bestDot)) * 180) / Math.PI }
  }

  function update() {
    if (!on) return
    const eye = camera.position.asArray()
    const key = eye.map((v) => v.toFixed(3)).join(',')
    if (key === lastKey) return
    lastKey = key
    const t = camera.target
    const f = [t.x - eye[0], t.y - eye[1], t.z - eye[2]]
    const fl = Math.hypot(f[0], f[1], f[2]) || 1
    const fwd = [f[0] / fl, f[1] / fl, f[2] / fl]
    const t0 = performance.now()
    live.logits(eye, fwd, out)
    const ms = performance.now() - t0
    const colors = new Float32Array(4 * live.n)
    let kept = 0
    for (let p = 0; p < live.n; p++) {
      const keep = out[p] >= live.cut
      if (keep) kept += 1
      colors.set(keep ? KEEP : HIDE, p * 4)
    }
    dots.thinInstanceSetBuffer('color', colors, 4)
    const near = nearestRecorded(eye)
    let text = 'The network keeps ' + kept + ' of ' + live.n + ' parts for your camera and hides ' + (live.n - kept) +
      ' (green: drawn, magenta: skipped), in ' + ms.toFixed(1) + ' ms in your browser.'
    if (near.angleDeg < 4) {
      let holes = 0
      // The recorded view's own decisions are checked at load; here: of the parts the network hides from this
      // nearly-recorded spot, how many were truly visible on the recorded view (reported, never gated).
      for (let p = 0; p < live.n; p++) if (out[p] < live.cut && live.trulyVisible(near.view, p)) holes += 1
      text += ' You are within ' + near.angleDeg.toFixed(1) + '° of recorded view ' + (near.view + 1) + ' of 108: of the parts hidden, ' +
        holes + ' were truly visible there (recorded).'
    }
    line.textContent = text
  }

  function enter() {
    if (!ensure()) return
    on = true
    saved = {
      alpha: camera.alpha, beta: camera.beta, radius: camera.radius, target: camera.target.clone(),
      fov: camera.fov,
      lo: camera.lowerRadiusLimit, hi: camera.upperRadiusLimit, blo: camera.lowerBetaLimit, bhi: camera.upperBetaLimit
    }
    const m = live.meta
    const rig = new BABYLON.Vector3(m.rig[0], m.rig[1], m.rig[2])
    const e0 = m.eyes[0]
    const dist = Math.hypot(e0[0] - m.rig[0], e0[1] - m.rig[1], e0[2] - m.rig[2])
    camera.lowerRadiusLimit = dist * 0.35
    camera.upperRadiusLimit = dist * 2.5
    camera.lowerBetaLimit = 0.05
    camera.upperBetaLimit = Math.PI - 0.05
    camera.fov = (m.fovy * Math.PI) / 180 // the recorded camera's field of view
    camera.setTarget(rig)
    camera.setPosition(new BABYLON.Vector3(e0[0], e0[1], e0[2]))
    dots.setEnabled(true)
    lastKey = ''
    btn.setAttribute('aria-pressed', 'true')
    btn.textContent = 'Back to the illustration'
    if (onEnter) onEnter()
  }

  function leave() {
    on = false
    if (dots) dots.setEnabled(false)
    if (saved) {
      camera.fov = saved.fov
      camera.lowerRadiusLimit = saved.lo
      camera.upperRadiusLimit = saved.hi
      camera.lowerBetaLimit = saved.blo
      camera.upperBetaLimit = saved.bhi
      camera.setTarget(saved.target)
      camera.alpha = saved.alpha
      camera.beta = saved.beta
      camera.radius = saved.radius
    }
    btn.setAttribute('aria-pressed', 'false')
    btn.textContent = 'Show the real network'
    line.textContent = ''
    if (onLeave) onLeave()
  }

  btn.addEventListener('click', () => (on ? leave() : enter()))
  scene.onBeforeRenderObservable.add(update)
  return { isOn: () => on }
}
