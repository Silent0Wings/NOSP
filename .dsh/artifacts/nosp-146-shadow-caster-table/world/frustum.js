// Light frustum, box tests and ray casts. Plain numbers only (arrays of 3), no Babylon in here.

function sub(a, b) {
  return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
function add(a, b) {
  return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
function scale(a, s) {
  return [a[0] * s, a[1] * s, a[2] * s]
}
function dot(a, b) {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
function cross(a, b) {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
function norm(a) {
  const l = Math.hypot(a[0], a[1], a[2])
  return [a[0] / l, a[1] / l, a[2] / l]
}

// The light's pose: position on a ring around the target, looking at it.
// Returns the position, the forward, right and up unit vectors, and tan(half field of view).
export function lightPose(cfg, azDeg, elDeg, target) {
  const az = (azDeg * Math.PI) / 180
  const el = (elDeg * Math.PI) / 180
  const d = cfg.distance
  const pos = add(target, [d * Math.cos(el) * Math.cos(az), d * Math.sin(el), d * Math.cos(el) * Math.sin(az)])
  const fw = norm(sub(target, pos))
  const r = norm(cross(fw, [0, 1, 0]))
  const u = cross(r, fw)
  return { pos, fw, r, u, tanA: Math.tan((cfg.fovDeg * Math.PI) / 360), near: cfg.near, far: cfg.far }
}

// Six planes of the frustum, each as an inward normal n and a point p on it.
// The four side planes pass through the light position; the near and far planes sit at their distances.
export function framePlanes(pose) {
  const a = Math.atan(pose.tanA)
  const sa = Math.sin(a)
  const ca = Math.cos(a)
  const { pos, fw, r, u } = pose
  return [
    { n: add(scale(fw, sa), scale(r, ca)), p: pos },
    { n: sub(scale(fw, sa), scale(r, ca)), p: pos },
    { n: sub(scale(fw, sa), scale(u, ca)), p: pos },
    { n: add(scale(fw, sa), scale(u, ca)), p: pos },
    { n: fw, p: add(pos, scale(fw, pose.near)) },
    { n: scale(fw, -1), p: add(pos, scale(fw, pose.far)) }
  ]
}

// Exact box test against the six planes: the box is outside when its corner furthest along a normal is behind it.
export function inFrustum(group, planes) {
  for (const pl of planes) {
    const pv = [
      pl.n[0] >= 0 ? group.max[0] : group.min[0],
      pl.n[1] >= 0 ? group.max[1] : group.min[1],
      pl.n[2] >= 0 ? group.max[2] : group.min[2]
    ]
    if (dot(pl.n, sub(pv, pl.p)) < 0) return false
  }
  return true
}

// Distance along a ray to a box, or Infinity when the ray misses it or starts inside it.
function hitDistance(o, d, mn, mx) {
  let t0 = -Infinity
  let t1 = Infinity
  for (let k = 0; k < 3; k++) {
    if (Math.abs(d[k]) < 1e-12) {
      if (o[k] < mn[k] || o[k] > mx[k]) return Infinity
      continue
    }
    let a = (mn[k] - o[k]) / d[k]
    let b = (mx[k] - o[k]) / d[k]
    if (a > b) {
      const s = a
      a = b
      b = s
    }
    if (a > t0) t0 = a
    if (b < t1) t1 = b
    if (t0 > t1) return Infinity
  }
  return t0 >= 0 ? t0 : Infinity
}

// The groups that own a shadow texel: from the light, a grid of rays across the frustum; each ray's nearest
// group is its owner. A group behind another one from every ray owns nothing.
export function ownersOf(pose, groups, side) {
  const owners = new Set()
  const { pos, fw, r, u, tanA } = pose
  for (let iy = 0; iy < side; iy++) {
    for (let ix = 0; ix < side; ix++) {
      const sx = -1 + ((2 * ix + 1) / side)
      const sy = -1 + ((2 * iy + 1) / side)
      const d = add(fw, scale(add(scale(r, sx), scale(u, sy)), tanA))
      let best = Infinity
      let who = -1
      for (const g of groups) {
        const t = hitDistance(pos, d, g.min, g.max)
        if (t < best) {
          best = t
          who = g.id
        }
      }
      if (who >= 0) owners.add(who)
    }
  }
  return owners
}

// Line segments that draw the frustum: four edges from the light, then the near and far rectangles.
export function frustumSegments(pose) {
  const { pos, fw, r, u, tanA, near, far } = pose
  const corner = (dist, sx, sy) => {
    const h = dist * tanA
    return add(add(add(pos, scale(fw, dist)), scale(r, sx * h)), scale(u, sy * h))
  }
  const signs = [
    [-1, -1],
    [1, -1],
    [1, 1],
    [-1, 1]
  ]
  const farC = signs.map(([sx, sy]) => corner(far, sx, sy))
  const nearC = signs.map(([sx, sy]) => corner(near, sx, sy))
  const segs = []
  for (const c of farC) segs.push([pos, c])
  for (let i = 0; i < 4; i++) {
    segs.push([farC[i], farC[(i + 1) % 4]])
    segs.push([nearC[i], nearC[(i + 1) % 4]])
  }
  return segs
}
