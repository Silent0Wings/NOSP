// Geometry for the split illustration. Nothing here is a measured result: the fixed root plane
// uses the axis and t recorded in config/dataset.js, and the local splits are a stand-in rule
// (see localSplit) that only shows how a below-root split can follow the view. The trained
// model's splits are not reproduced in the browser.

export const AXIS_NAMES = ['X', 'Y', 'Z']

export function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

export function normalize(v) {
  const len = Math.hypot(v[0], v[1], v[2]) || 1
  return [v[0] / len, v[1] / len, v[2] / len]
}

// Axis-aligned bounds of the mesh. `lift` moves the box up by the same amount the mesh is moved.
export function meshBounds(verts, lift = 0) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      const v = verts[i + k]
      if (v < min[k]) min[k] = v
      if (v > max[k]) max[k] = v
    }
  }
  min[1] += lift
  max[1] += lift
  return { min, max }
}

export function extents(box) {
  return [box.max[0] - box.min[0], box.max[1] - box.min[1], box.max[2] - box.min[2]]
}

export function centre(box) {
  return [
    (box.max[0] + box.min[0]) / 2,
    (box.max[1] + box.min[1]) / 2,
    (box.max[2] + box.min[2]) / 2
  ]
}

// Cut a box on one axis at fraction t of its extent. `low` keeps the small side of the axis.
export function splitBox(box, axis, t) {
  const lo = box.min[axis]
  const hi = box.max[axis]
  const plane = lo + t * (hi - lo)
  const low = { min: box.min.slice(), max: box.max.slice() }
  const high = { min: box.min.slice(), max: box.max.slice() }
  low.max[axis] = plane
  high.min[axis] = plane
  return { axis, t, plane, bounds: box, low, high }
}

// The one root split shared by every view: the axis and t come from the recorded runs.
export function rootSplit(bounds, axis, t) {
  return splitBox(bounds, axis, t)
}

// Illustration only: for one child box and the current camera direction, cut the axis that
// faces the viewer most (largest extent, weighted down along the view direction), at the midpoint.
// This is a stand-in for the learned below-root split, so the geometry can change with the view.
export function localSplit(box, viewDir) {
  const v = normalize(viewDir)
  const ext = extents(box)
  let best = 0
  let bestScore = -Infinity
  for (let a = 0; a < 3; a++) {
    const score = ext[a] * (1 - Math.abs(v[a]))
    if (score > bestScore) {
      bestScore = score
      best = a
    }
  }
  return splitBox(box, best, 0.5)
}

// Triangles on each side of a root plane, counted by centroid (the rule the labeler uses).
// `lift` is the amount the mesh was moved on Y, which applies to the centroids on axis 1.
export function countTriangles(verts, faces, axis, plane, lift = 0) {
  let low = 0
  let high = 0
  const shift = axis === 1 ? lift : 0
  for (let f = 0; f < faces.length; f += 3) {
    const a = faces[f] * 3 + axis
    const b = faces[f + 1] * 3 + axis
    const c = faces[f + 2] * 3 + axis
    const centroid = (verts[a] + verts[b] + verts[c]) / 3 + shift
    if (centroid <= plane) low += 1
    else high += 1
  }
  return { low, high }
}

// Short label for the camera side, e.g. "+X" when the camera looks down from the +X side.
export function sideLabel(dir) {
  const v = normalize(dir)
  let best = 0
  for (let a = 1; a < 3; a++) {
    if (Math.abs(v[a]) > Math.abs(v[best])) best = a
  }
  return (v[best] >= 0 ? '+' : '-') + AXIS_NAMES[best]
}
