// The illustration's object: one faceted ball of 320 triangles, split into 24 groups (patches) and, inside each group,
// up to 6 bins of triangles that face the same way. The rules are those of winner 147's page
// (.dsh/artifacts/nosp-147-table-normal-bins/js/shape.js): the bin test is conservative (a bin is switched off only when
// every triangle in it faces away), and the table keeps a group when some triangle of it could face the camera.
// Built here from simple geometry; no asset is loaded. Pure logic: no Babylon in this file.

export const GROUPS = 24
export const BINS = 6
export const TABLE_DIRS = 36
const SUBDIVISIONS = 2
const MARGIN_SAMPLES = 4000

const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const sub3 = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
const clamp1 = (x) => Math.max(-1, Math.min(1, x))
const len3 = (a) => Math.hypot(a[0], a[1], a[2])
const unit3 = (a) => {
  const l = len3(a) || 1
  return [a[0] / l, a[1] / l, a[2] / l]
}

// n nearly evenly spread unit vectors (Fibonacci sphere). Deterministic.
export function fibPoints(n) {
  const pts = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * (i + 0.5)) / n
    const r = Math.sqrt(Math.max(0, 1 - y * y))
    const th = golden * i
    pts.push([Math.cos(th) * r, y, Math.sin(th) * r])
  }
  return pts
}

// Index of the point of `points` nearest in direction to unit vector u.
export function nearestIndex(points, u) {
  let best = 0
  let bestDot = -2
  for (let i = 0; i < points.length; i++) {
    const d = dot3(points[i], u)
    if (d > bestDot) {
      bestDot = d
      best = i
    }
  }
  return best
}

// Conservative skip test for one bin, seen from P (the camera, in the object's own frame). The bin is skipped only
// when every triangle in it faces away from every point of the bin's bounding sphere.
export function binSkipped(bin, P) {
  const d = sub3(P, bin.centre)
  const D = len3(d)
  if (D < 1e-9) return false
  const theta = Math.acos(clamp1(dot3(bin.n, d) / D))
  const reach = Math.max(0, theta - bin.halfAngle)
  return D * Math.cos(reach) + bin.radius <= 0
}

// The icosahedron, subdivided: each face becomes four, every new point is pushed onto the unit sphere.
export function icosphere(subdivisions) {
  const t = (1 + Math.sqrt(5)) / 2
  const verts = [
    [-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
    [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
    [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]
  ].map(unit3)
  let faces = [
    [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
    [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
    [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
    [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]
  ]
  for (let s = 0; s < subdivisions; s++) {
    const cache = new Map()
    const mid = (a, b) => {
      const key = a < b ? a + '_' + b : b + '_' + a
      if (cache.has(key)) return cache.get(key)
      verts.push(unit3([(verts[a][0] + verts[b][0]) / 2, (verts[a][1] + verts[b][1]) / 2, (verts[a][2] + verts[b][2]) / 2]))
      cache.set(key, verts.length - 1)
      return verts.length - 1
    }
    const next = []
    for (const [a, b, c] of faces) {
      const ab = mid(a, b)
      const bc = mid(b, c)
      const ca = mid(c, a)
      next.push([a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca])
    }
    faces = next
  }
  return { verts, faces }
}

// The shape of one object, at the given radius: triangles (with their group and bin), bins (one per group and
// direction, with the cone of their normals), and the table: for each of TABLE_DIRS directions, the groups kept.
export function buildShape(radius) {
  const { verts, faces } = icosphere(SUBDIVISIONS)
  const groupSeeds = fibPoints(GROUPS)
  const binSeeds = fibPoints(BINS)
  const tris = []
  for (const face of faces) {
    const v = face.map((i) => verts[i].map((x) => x * radius))
    let n = cross3(sub3(v[1], v[0]), sub3(v[2], v[0]))
    const g = [0, 1, 2].map((k) => (v[0][k] + v[1][k] + v[2][k]) / 3)
    if (dot3(n, g) < 0) {
      const keep = v[1]
      v[1] = v[2]
      v[2] = keep
      n = [-n[0], -n[1], -n[2]]
    }
    n = unit3(n)
    tris.push({ v, n, g, group: nearestIndex(groupSeeds, unit3(g)), bin: nearestIndex(binSeeds, n) })
  }

  const byKey = new Map()
  tris.forEach((tr, t) => {
    const key = tr.group * BINS + tr.bin
    if (!byKey.has(key)) byKey.set(key, [])
    byKey.get(key).push(t)
  })

  const bins = []
  for (const [key, list] of byKey) {
    const sum = [0, 0, 0]
    const c = [0, 0, 0]
    for (const t of list) {
      const tr = tris[t]
      for (let k = 0; k < 3; k++) {
        sum[k] += tr.n[k]
        c[k] += tr.g[k] / list.length
      }
    }
    const nb = unit3(sum)
    let halfAngle = 0
    let R = 0
    for (const t of list) {
      const tr = tris[t]
      halfAngle = Math.max(halfAngle, Math.acos(clamp1(dot3(tr.n, nb))))
      for (const p of tr.v) R = Math.max(R, len3(sub3(p, c)))
    }
    bins.push({
      group: Math.floor(key / BINS),
      colour: key % BINS,
      n: nb,
      halfAngle,
      centre: c,
      radius: R,
      tris: list
    })
  }

  const dirs = fibPoints(TABLE_DIRS)
  const samples = fibPoints(MARGIN_SAMPLES)
  let worst = 0
  for (const s of samples) {
    const i = nearestIndex(dirs, s)
    worst = Math.max(worst, Math.acos(clamp1(dot3(dirs[i], s))))
  }
  const margin = Math.sin(worst)
  const rows = dirs.map((u) => {
    const keep = new Uint8Array(GROUPS)
    for (const tr of tris) if (dot3(tr.n, u) > -margin) keep[tr.group] = 1
    return keep
  })
  const keptCount = rows.map((keep) => keep.reduce((a, b) => a + b, 0))

  return { tris, bins, dirs, rows, keptCount, triCount: tris.length, worstDeg: (worst * 180) / Math.PI }
}
