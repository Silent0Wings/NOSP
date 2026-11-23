// The "true" answer for one camera spot: which parts can be seen from it. A part is seen when the straight line from
// the camera to its surface point is not blocked by another part of the mesh. The line is walked through a voxel grid
// of the reduced T100k_1 mesh. The demo uses this as the network's answer on a miss.
// It is a stand-in for the network, not the network itself.

const DEG = Math.PI / 180
const VOXEL = 0.1
const STEP = 0.06
// The walk stops this far short of the part, so the part's own surface does not block it.
const MARGIN = 0.3

// Camera position for an orbit angle pair (degrees) around the target, as Babylon's ArcRotateCamera places it.
export function cameraPos(a, b, radius, target) {
  const ar = a * DEG
  const br = b * DEG
  return [
    target[0] + radius * Math.cos(ar) * Math.sin(br),
    target[1] + radius * Math.cos(br),
    target[2] + radius * Math.sin(ar) * Math.sin(br)
  ]
}

// Fills a grid of voxels that hold mesh surface (every vertex and every triangle middle marks its voxel).
export function buildGrid(mesh) {
  const { verts, faces } = mesh
  const lo = [Infinity, Infinity, Infinity]
  const hi = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let c = 0; c < 3; c++) {
      if (verts[i + c] < lo[c]) lo[c] = verts[i + c]
      if (verts[i + c] > hi[c]) hi[c] = verts[i + c]
    }
  }
  const dim = [0, 1, 2].map((c) => Math.ceil((hi[c] - lo[c]) / VOXEL) + 1)
  const cells = new Uint8Array(dim[0] * dim[1] * dim[2])
  const mark = (x, y, z) => {
    const i = Math.floor((x - lo[0]) / VOXEL)
    const j = Math.floor((y - lo[1]) / VOXEL)
    const k = Math.floor((z - lo[2]) / VOXEL)
    cells[(k * dim[1] + j) * dim[0] + i] = 1
  }
  for (let i = 0; i < verts.length; i += 3) mark(verts[i], verts[i + 1], verts[i + 2])
  for (let f = 0; f < faces.length; f += 3) {
    const a = faces[f] * 3
    const b = faces[f + 1] * 3
    const c = faces[f + 2] * 3
    mark(
      (verts[a] + verts[b] + verts[c]) / 3,
      (verts[a + 1] + verts[b + 1] + verts[c + 1]) / 3,
      (verts[a + 2] + verts[b + 2] + verts[c + 2]) / 3
    )
  }
  return { lo, hi, dim, cells }
}

// The part of the segment c -> p inside the grid's box, as t0..t1 along it (or null if it misses the box).
function clip(c, d, lo, hi) {
  let t0 = 0
  let t1 = 1
  for (let k = 0; k < 3; k++) {
    if (Math.abs(d[k]) < 1e-9) {
      if (c[k] < lo[k] || c[k] > hi[k]) return null
    } else {
      let ta = (lo[k] - c[k]) / d[k]
      let tb = (hi[k] - c[k]) / d[k]
      if (ta > tb) {
        const t = ta
        ta = tb
        tb = t
      }
      if (ta > t0) t0 = ta
      if (tb < t1) t1 = tb
      if (t0 > t1) return null
    }
  }
  return [t0, t1]
}

// Returns a Uint8Array: 1 for each part that can be seen from the camera position, 0 otherwise.
export function visibleParts(cam, parts, grid) {
  const out = new Uint8Array(parts.length)
  const { lo, hi, dim, cells } = grid
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i].point
    const d = [p[0] - cam[0], p[1] - cam[1], p[2] - cam[2]]
    const len = Math.hypot(d[0], d[1], d[2])
    const r = clip(cam, d, lo, hi)
    let blocked = false
    if (r) {
      const tEnd = Math.min(r[1], 1 - MARGIN / len)
      const dt = STEP / len
      for (let t = r[0]; t < tEnd; t += dt) {
        const x = Math.floor((cam[0] + d[0] * t - lo[0]) / VOXEL)
        const y = Math.floor((cam[1] + d[1] * t - lo[1]) / VOXEL)
        const z = Math.floor((cam[2] + d[2] * t - lo[2]) / VOXEL)
        if (x < 0 || y < 0 || z < 0 || x >= dim[0] || y >= dim[1] || z >= dim[2]) continue
        if (cells[(z * dim[1] + y) * dim[0] + x]) {
          blocked = true
          break
        }
      }
    }
    out[i] = blocked ? 0 : 1
  }
  return out
}
