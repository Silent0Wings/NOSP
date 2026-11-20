// The illustration: boxes on a ground plane, one split plane per object, shadow rays towards the sun.
// Pure functions (no Babylon here). The picture uses seeded draws, so the same batch looks the same every time.
import { CONFIG, SUNS } from './config.js'

// Small seeded generator (mulberry32). Used for the picture only, never for a count.
export function rng(seed) {
  let a = seed >>> 0
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function norm(v) {
  const l = Math.hypot(v[0], v[1], v[2])
  return [v[0] / l, v[1] / l, v[2] / l]
}

export function sunDirection(index) {
  return norm(SUNS[index].dir)
}

// Objects are boxes standing on the ground. The layout depends only on the number of objects.
export function buildObjects(count) {
  const next = rng(1000 + count)
  const side = Math.sqrt(count) * 4.2
  const objects = []
  for (let i = 0; i < count; i++) {
    const w = 1.2 + next() * 1.6
    const d = 1.2 + next() * 1.6
    const h = 0.9 + next() * 2.6
    const x = (next() - 0.5) * side
    const z = (next() - 0.5) * side
    objects.push({
      min: [x - w / 2, 0, z - d / 2],
      max: [x + w / 2, h, z + d / 2]
    })
  }
  return objects
}

export function sceneExtent(objects) {
  let e = 6
  for (const o of objects) {
    e = Math.max(e, Math.abs(o.min[0]), Math.abs(o.max[0]), Math.abs(o.min[2]), Math.abs(o.max[2]))
  }
  return e + 2
}

// One split plane per object. The default cuts the longest side in the middle; the rule's place is drawn for
// the picture (it is picked once per object and sun in the record, not shown here as measured).
export function splitPlane(object, index, arm, sun) {
  const size = [object.max[0] - object.min[0], object.max[1] - object.min[1], object.max[2] - object.min[2]]
  let axis = 0
  if (size[1] > size[axis]) axis = 1
  if (size[2] > size[axis]) axis = 2
  let f = 0.5
  if (arm === 'rule75_sun' || arm === 'best_panel') {
    f = 0.25 + 0.5 * rng(7919 * (index + 1) + 31 * (sun + 1))()
  }
  return { axis, pos: object.min[axis] + size[axis] * f }
}

// The six faces of a box: a corner, two edge vectors and the outward normal.
function faceList(b) {
  const [x0, y0, z0] = b.min
  const [x1, y1, z1] = b.max
  return [
    { n: [1, 0, 0], p0: [x1, y0, z0], e1: [0, y1 - y0, 0], e2: [0, 0, z1 - z0] },
    { n: [-1, 0, 0], p0: [x0, y0, z0], e1: [0, y1 - y0, 0], e2: [0, 0, z1 - z0] },
    { n: [0, 1, 0], p0: [x0, y1, z0], e1: [x1 - x0, 0, 0], e2: [0, 0, z1 - z0] },
    { n: [0, -1, 0], p0: [x0, y0, z0], e1: [x1 - x0, 0, 0], e2: [0, 0, z1 - z0] },
    { n: [0, 0, 1], p0: [x0, y0, z1], e1: [x1 - x0, 0, 0], e2: [0, y1 - y0, 0] },
    { n: [0, 0, -1], p0: [x0, y0, z0], e1: [x1 - x0, 0, 0], e2: [0, y1 - y0, 0] }
  ]
}

// Slab test: the distance at which the ray from o along the unit direction d first enters an object box,
// if that is within length L; otherwise -1.
export function entryDistance(o, d, objects, L) {
  let best = -1
  for (const b of objects) {
    let tmin = 0
    let tmax = L
    let miss = false
    for (let a = 0; a < 3 && !miss; a++) {
      if (Math.abs(d[a]) < 1e-9) {
        if (o[a] < b.min[a] || o[a] > b.max[a]) miss = true
      } else {
        let t1 = (b.min[a] - o[a]) / d[a]
        let t2 = (b.max[a] - o[a]) / d[a]
        if (t1 > t2) {
          const t = t1
          t1 = t2
          t2 = t
        }
        if (t1 > tmin) tmin = t1
        if (t2 < tmax) tmax = t2
        if (tmin > tmax) miss = true
      }
    }
    if (!miss && (best < 0 || tmin < best)) best = tmin
  }
  return best
}

// Shadow rays of one batch: about 60 % start on the sunny faces of the objects, 40 % on the ground.
// The same batch number and sun give the same rays.
export function sampleRays(objects, sunIndex, batch, count) {
  const sun = sunDirection(sunIndex)
  const next = rng(5000 * (batch + 1) + 17 * (sunIndex + 1) + objects.length)
  const extent = sceneExtent(objects)
  const rays = []
  let guard = 0
  while (rays.length < count && guard < count * 20) {
    guard++
    const onObject = next() < 0.6 && objects.length > 0
    let o
    if (onObject) {
      const ob = objects[Math.floor(next() * objects.length)]
      const faces = faceList(ob).filter((f) => f.n[0] * sun[0] + f.n[1] * sun[1] + f.n[2] * sun[2] > 0.001)
      if (faces.length === 0) continue
      const f = faces[Math.floor(next() * faces.length)]
      const u = next()
      const v = next()
      o = [0, 0, 0]
      for (let a = 0; a < 3; a++) o[a] = f.p0[a] + u * f.e1[a] + v * f.e2[a] + f.n[a] * 0.02
    } else {
      o = [(next() * 2 - 1) * extent, 0.01, (next() * 2 - 1) * extent]
    }
    const t = entryDistance(o, sun, objects, CONFIG.rayLength)
    rays.push({ o, d: sun, hit: t >= 0, length: t >= 0 ? t : CONFIG.rayLength })
  }
  return rays
}
