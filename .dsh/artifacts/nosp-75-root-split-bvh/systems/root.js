import { CONFIG } from '../config/constants.js'

// The demo's root split. A scene of blocks is cut in two by one axis plane. A ray first tests the two half boxes
// (2 tests), then tests every block of each half whose box it enters. The count is the demo's own, not a measurement.

function mulberry32(seed) {
  let a = seed >>> 0
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// Blocks in a grid, each with its column, row and axis-aligned box (min, max).
export function buildBlocks() {
  const { cols, rows, spacing, minHeight, maxHeight, seed } = CONFIG.mesh
  const rnd = mulberry32(seed)
  const blocks = []
  const half = spacing * 0.42
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const h = minHeight + rnd() * (maxHeight - minHeight)
      const x = (c - (cols - 1) / 2) * spacing
      const z = (r - (rows - 1) / 2) * spacing
      blocks.push({
        col: c,
        row: r,
        min: [x - half, 0, z - half],
        max: [x + half, h, z + half],
        centre: [x, h / 2, z]
      })
    }
  }
  return blocks
}

// Candidate root planes: 7 across the columns and 7 across the rows. The middle plane across the columns comes
// first, so it wins ties. k counts the blocks on the first side (column or row index below k).
export function candidatePlanes(cols) {
  const planes = [{ axis: 'x', k: Math.floor(cols / 2) }]
  for (let k = 1; k < cols; k++) {
    if (k !== Math.floor(cols / 2)) planes.push({ axis: 'x', k })
  }
  for (let k = 1; k < cols; k++) planes.push({ axis: 'z', k })
  return planes
}

// Coordinate of a plane on its axis, and which side a block is on (0 first side, 1 second side).
export function planeCoord(plane) {
  return (plane.k - CONFIG.mesh.cols / 2) * CONFIG.mesh.spacing
}

export function sideOf(block, plane) {
  const index = plane.axis === 'x' ? block.col : block.row
  return index < plane.k ? 0 : 1
}

// Rays: parallel, from a source far along the direction (az, el) from the scene, towards the scene.
export function rayView(az, el) {
  const a = (az * Math.PI) / 180
  const e = (el * Math.PI) / 180
  const s = [Math.cos(e) * Math.sin(a), Math.sin(e), Math.cos(e) * Math.cos(a)]
  // u is perpendicular to s (up cross s), v completes the basis.
  let u = [s[2], 0, -s[0]]
  const lu = Math.hypot(u[0], u[1], u[2])
  u = [u[0] / lu, u[1] / lu, u[2] / lu]
  const v = [s[1] * u[2] - s[2] * u[1], s[2] * u[0] - s[0] * u[2], s[0] * u[1] - s[1] * u[0]]
  const rays = []
  const n = CONFIG.rays.perSide
  const span = CONFIG.rays.span
  const d = CONFIG.rays.distance
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const ox = -span + (2 * span * i) / (n - 1)
      const oy = -span + (2 * span * j) / (n - 1)
      const o = [
        s[0] * d + u[0] * ox + v[0] * oy,
        s[1] * d + u[1] * ox + v[1] * oy,
        s[2] * d + u[2] * ox + v[2] * oy
      ]
      rays.push({ o, dir: [-s[0], -s[1], -s[2]] })
    }
  }
  return { s, rays }
}

// Slab test: does the ray (o, dir) enter the box within the ray's length?
function enters(ray, min, max) {
  let t0 = 0
  let t1 = CONFIG.rays.tMax
  for (let a = 0; a < 3; a++) {
    const inv = 1 / ray.dir[a]
    let ta = (min[a] - ray.o[a]) * inv
    let tb = (max[a] - ray.o[a]) * inv
    if (ta > tb) {
      const tmp = ta
      ta = tb
      tb = tmp
    }
    if (ta > t0) t0 = ta
    if (tb < t1) t1 = tb
    if (t0 > t1) return false
  }
  return true
}

// Union box of one side of a plane.
function sideBox(blocks, plane, side) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  let count = 0
  for (const b of blocks) {
    if (sideOf(b, plane) !== side) continue
    count += 1
    for (let a = 0; a < 3; a++) {
      if (b.min[a] < min[a]) min[a] = b.min[a]
      if (b.max[a] > max[a]) max[a] = b.max[a]
    }
  }
  return { min, max, count }
}

// Cost of one plane for one view: total tests over all rays, and which halves any ray enters.
export function evaluatePlane(view, blocks, plane) {
  const boxes = [sideBox(blocks, plane, 0), sideBox(blocks, plane, 1)]
  const entered = [false, false]
  let tests = 0
  for (const ray of view.rays) {
    tests += 2
    for (let side = 0; side < 2; side++) {
      if (enters(ray, boxes[side].min, boxes[side].max)) {
        tests += boxes[side].count
        entered[side] = true
      }
    }
  }
  const skipped = blocks.reduce((n, b) => n + (entered[sideOf(b, plane)] ? 0 : 1), 0)
  return { plane, tests, entered, skipped, boxes }
}

// The cheapest plane for this view (the first one wins a tie). Returns the same record as evaluatePlane.
export function pickPlane(view, blocks, planes) {
  let best = null
  for (const plane of planes) {
    const r = evaluatePlane(view, blocks, plane)
    if (!best || r.tests < best.tests) best = r
  }
  return best
}
