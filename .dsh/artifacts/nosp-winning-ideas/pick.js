// The mechanism idea 75 tests: bucket the camera by view direction, and let each bucket keep
// the root split that measured cheapest on its own views. Depth 2 repeats the pick on each
// child. This module builds the geometry only; the numbers stay in config/dataset.js.
import { BUCKETS } from './config/dataset.js'

export function normalize(v) {
  const len = Math.hypot(v[0], v[1], v[2]) || 1
  return [v[0] / len, v[1] / len, v[2] / len]
}

export function bucketForDirection(dir) {
  const d = normalize(dir)
  let best = BUCKETS[0].id
  let bestDot = -Infinity
  for (const b of BUCKETS) {
    const bd = normalize(b.dir)
    const dot = d[0] * bd[0] + d[1] * bd[1] + d[2] * bd[2]
    if (dot > bestDot) {
      bestDot = dot
      best = b.id
    }
  }
  return best
}

export function meshBounds(verts) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      const v = verts[i + k]
      if (v < min[k]) min[k] = v
      if (v > max[k]) max[k] = v
    }
  }
  return { min, max }
}

// One deterministic pick per bucket: an axis, a side and a normalized offset t in (0, 1).
// A real run learns these from labelled views; here they are fixed so the demo is stable.
const PICK_TABLE = BUCKETS.map((b) => {
  const axis = b.id % 3
  const sign = b.id % 2 === 0 ? 1 : -1
  const t = 0.44 + 0.08 * ((b.id * 5) % 3)
  return { bucket: b.id, axis, sign, t }
})

export function pickForBucket(bucketId) {
  return PICK_TABLE[bucketId % PICK_TABLE.length]
}

// Split a box by the pick. `sign` chooses which half keeps the low side of the axis.
export function splitBounds(bounds, pick) {
  const { axis, sign, t } = pick
  const extent = bounds.max[axis] - bounds.min[axis]
  const plane = bounds.min[axis] + t * extent
  const low = { min: bounds.min.slice(), max: bounds.max.slice() }
  const high = { min: bounds.min.slice(), max: bounds.max.slice() }
  low.max[axis] = plane
  high.min[axis] = plane
  const near = sign > 0 ? high : low
  const far = sign > 0 ? low : high
  return { axis, plane, near, far }
}

// Count triangles per side using centroids, the same rule the labeler uses.
export function splitTriangleCounts(verts, faces, axis, plane, sign) {
  let near = 0
  let far = 0
  for (let f = 0; f < faces.length; f += 3) {
    const a = faces[f] * 3
    const b = faces[f + 1] * 3
    const c = faces[f + 2] * 3
    const cen = (verts[a + axis] + verts[b + axis] + verts[c + axis]) / 3
    const isNear = sign > 0 ? cen > plane : cen <= plane
    if (isNear) near += 1
    else far += 1
  }
  return { near, far }
}

export function describePick(pick) {
  const axisName = ['X', 'Y', 'Z'][pick.axis]
  return axisName + (pick.sign > 0 ? '+' : '-') + ' at t=' + pick.t.toFixed(2)
}
