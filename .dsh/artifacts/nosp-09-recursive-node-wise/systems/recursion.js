// The recursion idea 09 tests, drawn for the current view. One shared step function is applied to
// every node of a tree level, and each level's children become the next level's nodes.
//
// ILLUSTRATION: the trained model is not run in the browser. stepNode() is a stand-in with the same
// shape (one function, per node, per level) so the recursion is visible. Its splits are not a
// measured result. The measured results are in config/dataset.js and shown on the left panel.
import { BUCKETS } from '../config/dataset.js'

export const AXIS_NAMES = ['X', 'Y', 'Z']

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

export function dominantAxis(dir) {
  let axis = 0
  for (let k = 1; k < 3; k++) {
    if (Math.abs(dir[k]) > Math.abs(dir[axis])) axis = k
  }
  return axis
}

// Shared step for one node. The axis turns with the tree level, the plane position depends on the
// camera bucket, and the half facing the camera is the "near" child.
export function stepNode(bounds, level, bucket, viewDir) {
  const axis = (dominantAxis(viewDir) + level) % 3
  const t = 0.5 + 0.12 * (((bucket + level) % 3) - 1)
  const sign = viewDir[axis] >= 0 ? 1 : -1
  const extent = bounds.max[axis] - bounds.min[axis]
  const plane = bounds.min[axis] + t * extent
  const low = { min: bounds.min.slice(), max: bounds.max.slice() }
  const high = { min: bounds.min.slice(), max: bounds.max.slice() }
  low.max[axis] = plane
  high.min[axis] = plane
  const near = sign > 0 ? high : low
  const far = sign > 0 ? low : high
  return { axis, sign, plane, near, far }
}

// depth = number of split levels. depth 1 is the root split only; depth 2 adds one split under
// each child (the gated depth); depth 3 adds the next level.
// Returns the split planes per level, and the cells after the last level (2^depth boxes). Each cell
// is tagged 'near' or 'far' by the last split: near = the half facing the camera.
export function buildRecursiveSplits(rootBounds, depth, bucket, viewDir) {
  const levels = []
  let frontier = [{ bounds: rootBounds, side: 'root' }]
  for (let level = 0; level < depth; level++) {
    const nodes = []
    const next = []
    for (const item of frontier) {
      const step = stepNode(item.bounds, level, bucket, viewDir)
      nodes.push({ bounds: item.bounds, axis: step.axis, sign: step.sign, plane: step.plane })
      next.push({ bounds: step.near, side: 'near' }, { bounds: step.far, side: 'far' })
    }
    levels.push(nodes)
    frontier = next
  }
  return { levels, cells: frontier }
}

// Number of mesh vertices inside a box. Counted in the page for the picked-cell readout (not a recorded result).
export function countInside(verts, box) {
  let n = 0
  for (let i = 0; i < verts.length; i += 3) {
    if (
      verts[i] >= box.min[0] && verts[i] <= box.max[0] &&
      verts[i + 1] >= box.min[1] && verts[i + 1] <= box.max[1] &&
      verts[i + 2] >= box.min[2] && verts[i + 2] <= box.max[2]
    ) {
      n++
    }
  }
  return n
}

export function describeLevel(nodes) {
  return nodes.map((n) => AXIS_NAMES[n.axis] + (n.sign > 0 ? '+' : '-')).join('  ')
}
