// Pure logic of the illustration: the grid of objects, the camera's frustum, and one frame's decisions.
// No Babylon here: js/main.js draws what this file decides. The rules are those of js/shape.js.
import { GROUPS, binSkipped, nearestIndex } from './shape.js'
import { CONFIG } from './config.js'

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

// The camera orbits the middle of the grid. yaw turns it around; pitch is its height angle.
export function cameraPose(count, yaw) {
  const d = CONFIG.distance[count]
  const p = CONFIG.pitch
  const eye = [d * Math.cos(p) * Math.sin(yaw), d * Math.sin(p), d * Math.cos(p) * Math.cos(yaw)]
  return { eye, target: [0, 0.4, 0] }
}

// The grid of objects for one scene size, centred on the origin, sitting on the ground.
export function gridOf(count) {
  const [cols, rows] = CONFIG.layout[count]
  const out = []
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      out.push({
        x: (c - (cols - 1) / 2) * CONFIG.spacing,
        y: CONFIG.radius,
        z: (r - (rows - 1) / 2) * CONFIG.spacing
      })
    }
  }
  return out
}

// Everything that does not change with the camera: the objects, and for each colour (bin direction) the unrolled
// triangles of all objects, so that a frame only has to choose which ranges to draw.
export function buildScene(count, shape) {
  const objects = gridOf(count)
  const B = shape.bins.length
  const pos = Array.from({ length: 6 }, () => [])
  const nor = Array.from({ length: 6 }, () => [])
  const colTris = new Int32Array(6)
  const start = new Int32Array(objects.length * B)
  for (let o = 0; o < objects.length; o++) {
    const ob = objects[o]
    for (let b = 0; b < B; b++) {
      const bin = shape.bins[b]
      const c = bin.colour
      start[o * B + b] = colTris[c]
      for (const t of bin.tris) {
        const tr = shape.tris[t]
        for (let k = 0; k < 3; k++) {
          pos[c].push(tr.v[k][0] + ob.x, tr.v[k][1] + ob.y, tr.v[k][2] + ob.z)
          nor[c].push(tr.n[0], tr.n[1], tr.n[2])
        }
      }
      colTris[c] += bin.tris.length
    }
  }
  return {
    count,
    objects,
    radius: CONFIG.radius,
    bins: shape.bins,
    B,
    start,
    pos,
    nor,
    colTris,
    dirs: shape.dirs,
    rows: shape.rows,
    keptCount: shape.keptCount,
    triPerObject: shape.triCount,
    totalTris: objects.length * shape.triCount
  }
}

// Index arrays for one frame: one per colour, room for every triangle of that colour.
export function makeOut(sc) {
  return {
    idx: Array.from({ length: 6 }, (_, c) => new Uint32Array(sc.colTris[c] * 3)),
    len: new Int32Array(6)
  }
}

// One frame. Fills out.idx and out.len (the ranges to draw, per colour) and returns the counts shown on the page.
// method: 'table' keeps the table's groups only; 'processor' and 'gpu' also switch off the bins that face away
// (the two bin methods draw the same picture; they differ in cost, which the meter shows).
export function evaluate(sc, planes, camPos, binTest, out) {
  const B = sc.B
  out.len.fill(0)
  let objectsDrawn = 0
  let objectsInView = 0
  let trisSent = 0
  let groupsKeptInView = 0
  let binsOff = 0
  let hash = 0
  for (let o = 0; o < sc.objects.length; o++) {
    const ob = sc.objects[o]
    if (!sphereVisible(planes, ob.x, ob.y, ob.z, sc.radius)) continue
    objectsInView++
    const px = camPos[0] - ob.x
    const py = camPos[1] - ob.y
    const pz = camPos[2] - ob.z
    const L = Math.hypot(px, py, pz) || 1
    const row = nearestIndex(sc.dirs, [px / L, py / L, pz / L])
    const keep = sc.rows[row]
    groupsKeptInView += sc.keptCount[row]
    const P = [px, py, pz]
    let drawnHere = 0
    for (let b = 0; b < B; b++) {
      const bin = sc.bins[b]
      if (!keep[bin.group]) continue
      if (binTest && binSkipped(bin, P)) {
        binsOff++
        continue
      }
      const c = bin.colour
      const first = sc.start[o * B + b] * 3
      const last = first + bin.tris.length * 3
      const arr = out.idx[c]
      let n = out.len[c]
      for (let k = first; k < last; k++) arr[n++] = k
      out.len[c] = n
      trisSent += bin.tris.length
      drawnHere++
      hash = (Math.imul(hash, 31) + o * B + b + 1) | 0
    }
    if (drawnHere > 0) objectsDrawn++
  }
  return {
    objectsInView,
    objectsDrawn,
    trisSent,
    groupsSkipped: objectsInView * GROUPS - groupsKeptInView,
    binsOff,
    hash
  }
}
