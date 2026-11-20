// Pure logic of the illustration. No Babylon here: js/main.js draws what this file decides.
// Each object stands for one copy of a heavy mesh; it is a box with a bounding sphere. The layout is seeded, so
// every visit shows the same scene. The camera has a frustum; an object outside it is skipped (outside the view).
// "Frustum + pyramid" also skips an object that a nearer object hides completely, tested here on whole spheres.
// The recorded depth-pyramid test is per screen pixel; this illustration is a simpler stand-in.

export const COUNTS = [10, 40, 160]
export const MAX_OBJECTS = 160
export const LAYOUT = { 10: [5, 2], 40: [10, 4], 160: [20, 8] }
export const SPACING = 4
export const JITTER = 0.8
export const BOX = { w: 1.8, h: 2.2, d: 1.8 }
export const OBJECT_Y = BOX.h / 2
// Radius of the sphere around one object (half the box diagonal, rounded up).
export const RADIUS = 1.8
export const SEED = 20261119

// State codes of one object on screen.
export const DRAWN = 0
export const OUTSIDE = 1
export const HIDDEN = 2

// Small seeded generator (mulberry32): the same numbers on every visit.
function rng(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function buildObjects(count) {
  const [cols, rows] = LAYOUT[count]
  const rand = rng(SEED + count)
  const out = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const jx = (rand() * 2 - 1) * JITTER
      const jz = (rand() * 2 - 1) * JITTER
      out.push({
        x: (c - (cols - 1) / 2) * SPACING + jx,
        y: OBJECT_Y,
        z: (r - (rows - 1) / 2) * SPACING + jz
      })
    }
  }
  return out
}

export function extentOf(count) {
  const [cols, rows] = LAYOUT[count]
  return { halfWidth: ((cols - 1) / 2) * SPACING + 2, halfDepth: ((rows - 1) / 2) * SPACING + 2 }
}

// ---- Camera frustum (row-vector convention, left-handed, depth 0 to 1, as Babylon uses).

function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
function normalise(a) {
  const l = Math.hypot(a[0], a[1], a[2]) || 1
  return [a[0] / l, a[1] / l, a[2] / l]
}
function mul(a, b) {
  const out = new Float64Array(16)
  for (let i = 0; i < 4; i++) {
    for (let j = 0; j < 4; j++) {
      let s = 0
      for (let k = 0; k < 4; k++) s += a[i * 4 + k] * b[k * 4 + j]
      out[i * 4 + j] = s
    }
  }
  return out
}

export function viewProjection(eye, target, fov, aspect, near, far) {
  const z = normalise([target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]])
  const x = normalise(cross([0, 1, 0], z))
  const y = cross(z, x)
  const view = new Float64Array([
    x[0], y[0], z[0], 0,
    x[1], y[1], z[1], 0,
    x[2], y[2], z[2], 0,
    -dot(x, eye), -dot(y, eye), -dot(z, eye), 1
  ])
  const ys = 1 / Math.tan(fov / 2)
  const xs = ys / aspect
  const f = far / (far - near)
  const proj = new Float64Array([
    xs, 0, 0, 0,
    0, ys, 0, 0,
    0, 0, f, 1,
    0, 0, -near * f, 0
  ])
  return mul(view, proj)
}

// Six planes (a, b, c, d) with a x + b y + c z + d >= 0 inside, normalised.
export function framePlanes(m) {
  const col = (j) => [m[j], m[4 + j], m[8 + j], m[12 + j]]
  const c0 = col(0)
  const c1 = col(1)
  const c2 = col(2)
  const c3 = col(3)
  const add = (p, q) => [p[0] + q[0], p[1] + q[1], p[2] + q[2], p[3] + q[3]]
  const sub = (p, q) => [p[0] - q[0], p[1] - q[1], p[2] - q[2], p[3] - q[3]]
  const raw = [add(c3, c0), sub(c3, c0), add(c3, c1), sub(c3, c1), c2, sub(c3, c2)]
  return raw.map((p) => {
    const l = Math.hypot(p[0], p[1], p[2]) || 1
    return [p[0] / l, p[1] / l, p[2] / l, p[3] / l]
  })
}

export function sphereVisible(planes, x, y, z, r) {
  for (let i = 0; i < planes.length; i++) {
    const p = planes[i]
    if (p[0] * x + p[1] * y + p[2] * z + p[3] < -r) return false
  }
  return true
}

// The camera walks through the grid for t from 0 to 1, above the boxes. yaw turns the view (drag).
export function pathPose(t, count, yaw) {
  const e = extentOf(count)
  const z = -e.halfDepth - 8 + t * (2 * e.halfDepth + 16)
  const x = 0.2 * e.halfWidth * Math.sin(2 * Math.PI * t)
  const eye = [x, 3.0, z]
  const target = [eye[0] + Math.sin(yaw), eye[1] - 0.6, eye[2] + Math.cos(yaw)]
  return { eye, target }
}

// Is object i hidden: its whole sphere, seen from the eye, lies inside the disc of a nearer object's sphere.
// `info` holds, for each object in view, its distance, unit direction and angular radius from the eye.
function hiddenBehind(i, info, inView, objects) {
  const a = info[i]
  for (let j = 0; j < objects.length; j++) {
    if (j === i || !inView[j]) continue
    const b = info[j]
    if (!b || b.d + RADIUS >= a.d) continue
    const c = Math.min(1, Math.max(-1, dot(a.u, b.u)))
    const theta = Math.acos(c)
    if (theta + a.ang <= b.ang) return true
  }
  return false
}

// One frame. Fills `states` (one code per object). Returns the counts shown on the page.
export function evaluate({ objects, planes, eye, mode, states }) {
  const n = objects.length
  const inView = new Uint8Array(n)
  for (let i = 0; i < n; i++) {
    const o = objects[i]
    inView[i] = sphereVisible(planes, o.x, o.y, o.z, RADIUS) ? 1 : 0
  }
  let drawn = 0
  let outside = 0
  let hidden = 0
  if (mode === 'all') {
    states.fill(DRAWN)
    return { drawn: n, outside: 0, hidden: 0 }
  }
  const info = new Array(n)
  if (mode === 'pyr') {
    for (let i = 0; i < n; i++) {
      if (!inView[i]) continue
      const o = objects[i]
      const v = [o.x - eye[0], o.y - eye[1], o.z - eye[2]]
      const d = Math.hypot(v[0], v[1], v[2])
      info[i] = { d, u: [v[0] / d, v[1] / d, v[2] / d], ang: Math.asin(Math.min(1, RADIUS / d)) }
    }
  }
  for (let i = 0; i < n; i++) {
    if (!inView[i]) {
      states[i] = OUTSIDE
      outside++
      continue
    }
    if (mode === 'pyr' && hiddenBehind(i, info, inView, objects)) {
      states[i] = HIDDEN
      hidden++
      continue
    }
    states[i] = DRAWN
    drawn++
  }
  return { drawn, outside, hidden }
}
