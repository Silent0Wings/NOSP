// Geometry only. Nothing here is a recorded result. The camera buckets and the two planes are
// ILLUSTRATIONS, used until the real network (network/live.js) has loaded, or if it cannot load. Once it has,
// the classifier cut is the network's own pick: cell id -> axis = id / 51, cut at (id % 51) / 50 of the box.

// Six view buckets from the camera direction (illustration; same bucketing as the idea 75 page).
export const BUCKETS = [
  { id: 0, dir: [1, 0.15, 0.35], label: '+X front' },
  { id: 1, dir: [-1, 0.15, 0.35], label: '-X front' },
  { id: 2, dir: [0.35, 0.15, -1], label: '+Z back' },
  { id: 3, dir: [-0.35, 0.15, -1], label: '-Z back' },
  { id: 4, dir: [0.35, 1, 0.2], label: 'top' },
  { id: 5, dir: [0.35, -1, 0.2], label: 'bottom' }
]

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

// ILLUSTRATION of the SAH default: a plane across the longest axis at the middle. The real SAH
// plane is computed by the tree builder and is not drawn here.
export function sahIllustration(bounds) {
  const ext = [0, 1, 2].map((k) => bounds.max[k] - bounds.min[k])
  let axis = 0
  for (let k = 1; k < 3; k++) if (ext[k] > ext[axis]) axis = k
  const t = 0.5
  return { axis, t, plane: bounds.min[axis] + t * ext[axis] }
}

// ILLUSTRATION of a classifier pick: one fixed axis and offset per view bucket. It stands in for
// "the plane the classifier would choose here"; it is not the classifier's output.
export function classifierIllustration(bucketId, bounds) {
  const ext = [0, 1, 2].map((k) => bounds.max[k] - bounds.min[k])
  const axis = bucketId % 3
  const t = 0.38 + 0.06 * ((bucketId * 5) % 5)
  return { axis, t, plane: bounds.min[axis] + t * ext[axis] }
}

// Triangle counts on each side of a plane, by centroid (the labeler's rule). The caller passes the
// plane in unlifted mesh coordinates.
export function countSides(verts, faces, axis, plane) {
  let low = 0
  let high = 0
  for (let f = 0; f < faces.length; f += 3) {
    const c = (verts[faces[f] * 3 + axis] + verts[faces[f + 1] * 3 + axis] + verts[faces[f + 2] * 3 + axis]) / 3
    if (c <= plane) low += 1
    else high += 1
  }
  return { low, high }
}

// Cell colours: [low side, high side] per split. Illustration colours, not results.
export const CELL_COLORS = {
  sah: ['#7fb2ff', '#5a6b8c'],
  cls: ['#ffb454', '#c77d2a']
}

export function describePlane(p) {
  return ['X', 'Y', 'Z'][p.axis] + ' at ' + Math.round(p.t * 100) + ' % of the extent'
}
