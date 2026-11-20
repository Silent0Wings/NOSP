// Pure logic of the illustration. No Babylon here: js/main.js draws what this file decides.
// Each object is a box of 3 x 2 x 3 parts. The camera has a frustum; an object outside it is skipped.
// A kept object with the cache uses a stored answer per view direction (8 buckets around the object) that
// says which of its parts another part hides from that direction. The stored answer is written on a miss.

export const PARTS_X = 3
export const PARTS_Y = 2
export const PARTS_Z = 3
export const PARTS_PER_OBJECT = PARTS_X * PARTS_Y * PARTS_Z
export const PART_STEP = 0.9
export const BUCKETS = 8
// Radius of a sphere around one object that holds all its parts.
export const OBJECT_RADIUS = 2.1
export const SPACING = 3.6
export const OBJECT_CENTRE_Y = 0.45
export const COUNTS = [10, 40, 160]
export const MAX_OBJECTS = 160
// Grid of objects (columns along x, rows along z) for each scene size.
export const LAYOUT = { 10: [5, 2], 40: [8, 5], 160: [20, 8] }

// State codes of one part on screen.
export const DRAWN = 0
export const SKIPPED_FRUSTUM = 1
export const SKIPPED_CACHE = 2

export function buildObjects(count) {
  const [cols, rows] = LAYOUT[count]
  const out = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      out.push({ x: (c - (cols - 1) / 2) * SPACING, y: OBJECT_CENTRE_Y, z: (r - (rows - 1) / 2) * SPACING })
    }
  }
  return out
}

export function extentOf(count) {
  const [cols, rows] = LAYOUT[count]
  return { halfWidth: ((cols - 1) / 2) * SPACING + 2, halfDepth: ((rows - 1) / 2) * SPACING + 2 }
}

// Part centres relative to the object centre, part index = (i * PARTS_Y + j) * PARTS_Z + k.
export function partOffsets() {
  const out = new Float64Array(PARTS_PER_OBJECT * 3)
  let p = 0
  for (let i = 0; i < PARTS_X; i++) {
    for (let j = 0; j < PARTS_Y; j++) {
      for (let k = 0; k < PARTS_Z; k++) {
        out[p * 3] = (i - 1) * PART_STEP
        out[p * 3 + 1] = (j - 0.5) * PART_STEP
        out[p * 3 + 2] = (k - 1) * PART_STEP
        p++
      }
    }
  }
  return out
}

// Bucket of the view direction (from the object towards the camera), 0 to BUCKETS - 1.
export function bucketOf(dx, dz) {
  const a = Math.atan2(dz, dx)
  const b = Math.floor(((a + Math.PI) / (2 * Math.PI)) * BUCKETS)
  return Math.min(BUCKETS - 1, Math.max(0, b))
}

// The stored answer for one bucket: 1 where a part is hidden, because a neighbour stands between it and the
// camera on every axis. The camera is always above the objects, so the y side always faces it.
export function hiddenFor(bucket) {
  const az = ((bucket + 0.5) / BUCKETS) * 2 * Math.PI - Math.PI
  const sx = Math.cos(az) >= 0 ? 1 : -1
  const sz = Math.sin(az) >= 0 ? 1 : -1
  const out = new Uint8Array(PARTS_PER_OBJECT)
  let p = 0
  for (let i = 0; i < PARTS_X; i++) {
    for (let j = 0; j < PARTS_Y; j++) {
      for (let k = 0; k < PARTS_Z; k++) {
        const hideX = sx > 0 ? i < PARTS_X - 1 : i > 0
        const hideY = j < PARTS_Y - 1
        const hideZ = sz > 0 ? k < PARTS_Z - 1 : k > 0
        out[p++] = hideX && hideY && hideZ ? 1 : 0
      }
    }
  }
  return out
}

export const HIDDEN = Array.from({ length: BUCKETS }, (_, b) => hiddenFor(b))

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

// The camera walks through the grid for t from 0 to 1, above the blocks. yaw turns the view (drag).
export function pathPose(t, count, yaw) {
  const e = extentOf(count)
  const z = -e.halfDepth - 8 + t * (2 * e.halfDepth + 16)
  const x = 0.2 * e.halfWidth * Math.sin(2 * Math.PI * t)
  const eye = [x, 2.2, z]
  const target = [eye[0] + Math.sin(yaw), eye[1] - 0.12, eye[2] + Math.cos(yaw)]
  return { eye, target }
}

// One frame. Fills `states` (one code per part) and `cache` (one flag per object and bucket, 1 = stored).
// Returns the counts shown on the page. A miss is one stored answer (where the real method runs its network).
export function evaluate({ objects, planes, eye, mode, cache, states }) {
  let objectsDrawn = 0
  let partsDrawn = 0
  let skippedFrustum = 0
  let skippedCache = 0
  let hits = 0
  let misses = 0
  for (let n = 0; n < objects.length; n++) {
    const ob = objects[n]
    const base = n * PARTS_PER_OBJECT
    const inView = sphereVisible(planes, ob.x, ob.y, ob.z, OBJECT_RADIUS)
    if (mode === 'all') {
      states.fill(DRAWN, base, base + PARTS_PER_OBJECT)
      objectsDrawn++
      partsDrawn += PARTS_PER_OBJECT
      continue
    }
    if (!inView) {
      states.fill(SKIPPED_FRUSTUM, base, base + PARTS_PER_OBJECT)
      skippedFrustum += PARTS_PER_OBJECT
      continue
    }
    if (mode === 'frustum') {
      states.fill(DRAWN, base, base + PARTS_PER_OBJECT)
      objectsDrawn++
      partsDrawn += PARTS_PER_OBJECT
      continue
    }
    const b = bucketOf(eye[0] - ob.x, eye[2] - ob.z)
    const slot = n * BUCKETS + b
    if (cache[slot]) {
      hits++
    } else {
      misses++
      cache[slot] = 1
    }
    const hidden = HIDDEN[b]
    let drawnHere = 0
    for (let p = 0; p < PARTS_PER_OBJECT; p++) {
      if (hidden[p]) {
        states[base + p] = SKIPPED_CACHE
        skippedCache++
      } else {
        states[base + p] = DRAWN
        drawnHere++
      }
    }
    partsDrawn += drawnHere
    if (drawnHere > 0) objectsDrawn++
  }
  return { objectsDrawn, partsDrawn, skippedFrustum, skippedCache, hits, misses }
}
