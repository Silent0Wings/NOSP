// The illustration: one sphere made of triangles, split into 24 groups (patches), and each group into up to 6 normal
// bins (triangles whose normals point the same way). Built here from simple geometry; no asset file is loaded.
// The table and the bin test use the same rules as the recorded idea, but on this simple shape only.

export const GROUPS = 24
export const BINS = 6
export const TABLE_DIRS = 36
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

// Conservative skip test for one bin, seen from the camera at P. The bin is skipped only when every triangle in it
// faces away from every point of the bin's bounding sphere, so no front-facing triangle is dropped.
export function binSkipped(bin, P) {
  const d = sub3(P, bin.centre)
  const D = len3(d)
  if (D < 1e-9) return false
  const theta = Math.acos(clamp1(dot3(bin.n, d) / D))
  const reach = Math.max(0, theta - bin.halfAngle)
  return D * Math.cos(reach) + bin.radius <= 0
}

// Builds the sphere, its groups and bins as Babylon meshes (one mesh per bin), and the table: for each of the
// TABLE_DIRS directions, which groups are kept. A group is kept when some triangle could face the camera anywhere
// within the angle to the nearest table direction (margin, measured on MARGIN_SAMPLES sampled directions).
export function buildShape(scene, radius) {
  const ico = BABYLON.MeshBuilder.CreateIcoSphere('ico_source', { subdivisions: 3, radius }, scene)
  const pos = ico.getVerticesData(BABYLON.VertexBuffer.PositionKind)
  const idx = ico.getIndices()
  ico.dispose()

  const groupSeeds = fibPoints(GROUPS)
  const binSeeds = fibPoints(BINS)
  const tris = []
  for (let t = 0; t < idx.length; t += 3) {
    const v = [0, 1, 2].map((k) => {
      const i = idx[t + k] * 3
      return [pos[i], pos[i + 1], pos[i + 2]]
    })
    let n = cross3(sub3(v[1], v[0]), sub3(v[2], v[0]))
    const g = [(v[0][0] + v[1][0] + v[2][0]) / 3, (v[0][1] + v[1][1] + v[2][1]) / 3, (v[0][2] + v[1][2] + v[2][2]) / 3]
    if (dot3(n, g) < 0) {
      const keep = v[1]
      v[1] = v[2]
      v[2] = keep
      n = [-n[0], -n[1], -n[2]]
    }
    n = unit3(n)
    tris.push({ v, n, g, group: nearestIndex(groupSeeds, unit3(g)), bin: nearestIndex(binSeeds, n), owner: null })
  }

  const byKey = new Map()
  for (const tr of tris) {
    const key = tr.group * BINS + tr.bin
    if (!byKey.has(key)) byKey.set(key, [])
    byKey.get(key).push(tr)
  }

  const bins = []
  for (const [key, list] of byKey) {
    const sum = [0, 0, 0]
    const c = [0, 0, 0]
    for (const tr of list) {
      sum[0] += tr.n[0]
      sum[1] += tr.n[1]
      sum[2] += tr.n[2]
      c[0] += tr.g[0] / list.length
      c[1] += tr.g[1] / list.length
      c[2] += tr.g[2] / list.length
    }
    const nb = unit3(sum)
    let halfAngle = 0
    let R = 0
    for (const tr of list) {
      halfAngle = Math.max(halfAngle, Math.acos(clamp1(dot3(tr.n, nb))))
      for (const p of tr.v) R = Math.max(R, len3(sub3(p, c)))
    }

    const positions = []
    const normals = []
    const indices = []
    list.forEach((tr, ti) => {
      for (let k = 0; k < 3; k++) {
        positions.push(tr.v[k][0], tr.v[k][1], tr.v[k][2])
        normals.push(tr.n[0], tr.n[1], tr.n[2])
        indices.push(3 * ti + k)
      }
    })
    const mesh = new BABYLON.Mesh('bin_' + key, scene)
    const vd = new BABYLON.VertexData()
    vd.positions = positions
    vd.indices = indices
    vd.normals = normals
    vd.applyToMesh(mesh)

    const bin = {
      mesh,
      tris: list,
      group: Math.floor(key / BINS),
      n: nb,
      halfAngle,
      centre: c,
      radius: R,
      on: true
    }
    for (const tr of list) tr.owner = bin
    bins.push(bin)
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

  return { bins, tris, dirs, rows, worstDeg: (worst * 180) / Math.PI, margin }
}
