// The shape: the T100k_1 mesh the idea ran on, reduced for the browser, split into its 512 groups, and each group into up to
// 6 normal bins (triangles whose normals point the same way). The table and the bin test use the same rules as the
// recorded idea, on the reduced mesh.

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

// Builds the shape from the reduced T100k_1 mesh: its groups, the normal bins inside each group, one Babylon mesh
// whose triangle list holds the bins that are drawn, and the table: for each of the TABLE_DIRS directions, which
// groups are kept. A group is kept when some triangle could face the camera anywhere within the angle to the nearest
// table direction (margin, measured on MARGIN_SAMPLES sampled directions).
export const MESH_NAME = 'tier_T100k_1_decimated'
// The mesh is 2.1 long; this makes it 2.94 long, centred on the middle of its box, so the camera orbits its middle.
const SCALE = 1.4

export function buildShape(scene) {
  const src = window.NOSP_MESHES && window.NOSP_MESHES[MESH_NAME]
  if (!src) throw new Error('the mesh file ' + MESH_NAME + '.js is missing')
  const nv = src.verts.length / 3
  const lo = [Infinity, Infinity, Infinity]
  const hi = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < nv; i++) {
    for (let c = 0; c < 3; c++) {
      const val = src.verts[3 * i + c]
      if (val < lo[c]) lo[c] = val
      if (val > hi[c]) hi[c] = val
    }
  }
  const pos = new Float32Array(nv * 3)
  for (let i = 0; i < nv; i++) {
    for (let c = 0; c < 3; c++) pos[3 * i + c] = (src.verts[3 * i + c] - (lo[c] + hi[c]) / 2) * SCALE
  }
  const idx = Uint32Array.from(src.faces)

  const binSeeds = fibPoints(BINS)
  const tris = []
  let flip = 0
  let tally = 0
  for (let g = 0, t = 0; g < src.groupTris.length; g++) {
    for (let k = 0; k < src.groupTris[g]; k++, t++) {
      const v = [0, 1, 2].map((q) => {
        const i = idx[3 * t + q] * 3
        return [pos[i], pos[i + 1], pos[i + 2]]
      })
      const n = unit3(cross3(sub3(v[1], v[0]), sub3(v[2], v[0])))
      const c = [(v[0][0] + v[1][0] + v[2][0]) / 3, (v[0][1] + v[1][1] + v[2][1]) / 3, (v[0][2] + v[1][2] + v[2][2]) / 3]
      tris.push({ v, n, g: c, group: g, bin: 0, owner: null, t })
      tally += 1
      if (dot3(n, c) < 0) flip += 1
    }
  }
  // The surface is open, so "outward" is judged against the middle of the box: if most triangles wind inward, flip all.
  const inward = flip > tally / 2
  for (const tr of tris) {
    if (inward) {
      tr.n = [-tr.n[0], -tr.n[1], -tr.n[2]]
      const keep = tr.v[1]
      tr.v[1] = tr.v[2]
      tr.v[2] = keep
    }
    tr.bin = nearestIndex(binSeeds, tr.n)
  }
  if (inward) {
    for (let t = 0; t < idx.length; t += 3) {
      const keep = idx[t + 1]
      idx[t + 1] = idx[t + 2]
      idx[t + 2] = keep
    }
  }

  const groupCount = src.groupTris.length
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
    const bin = { tris: list, group: Math.floor(key / BINS), n: nb, halfAngle, centre: c, radius: R, on: true }
    for (const tr of list) tr.owner = bin
    bins.push(bin)
  }

  // One mesh; its triangle list is rebuilt (flush) on a frame where some bin switched on or off.
  const normals = new Float32Array(pos.length)
  BABYLON.VertexData.ComputeNormals(pos, idx, normals)
  const mesh = new BABYLON.Mesh('shape', scene)
  const vd = new BABYLON.VertexData()
  vd.positions = pos
  vd.normals = normals
  vd.indices = idx
  vd.applyToMesh(mesh, true)
  mesh.isPickable = false
  let dirty = false
  const flush = () => {
    if (!dirty) return
    dirty = false
    let n = 0
    for (const b of bins) if (b.on) n += b.tris.length
    mesh.isVisible = n > 0
    if (n === 0) return
    const out = new Uint32Array(n * 3)
    let at = 0
    for (const b of bins) {
      if (!b.on) continue
      for (const tr of b.tris) {
        out[at++] = idx[3 * tr.t]
        out[at++] = idx[3 * tr.t + 1]
        out[at++] = idx[3 * tr.t + 2]
      }
    }
    mesh.setIndices(out, nv, true)
  }
  const setOn = (bin, on) => {
    if (bin.on !== on) {
      bin.on = on
      dirty = true
    }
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
    const keep = new Uint8Array(groupCount)
    for (const tr of tris) if (dot3(tr.n, u) > -margin) keep[tr.group] = 1
    return keep
  })

  return {
    mesh,
    bins,
    tris,
    dirs,
    rows,
    groupCount,
    flush,
    setOn,
    worstDeg: (worst * 180) / Math.PI,
    margin,
    sourceTriangles: src.sourceTriangles
  }
}
