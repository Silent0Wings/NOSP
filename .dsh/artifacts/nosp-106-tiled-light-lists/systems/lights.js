// Light set and light-ball placement. The set is drawn from a fixed seed, so every visit shows the
// same lights. A new view moves the whole ball by a seeded offset within half the mesh's extent,
// which is what makes the lit tiles change across the screen.

export function mulberry32(seed) {
  let a = seed >>> 0
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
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
  const centre = [0, 1, 2].map((k) => (min[k] + max[k]) / 2)
  const half = Math.max(...[0, 1, 2].map((k) => (max[k] - min[k]) / 2))
  return { min, max, centre, half }
}

// Points drawn uniformly in a ball of radius ballScale * half (rejection sampling).
export function lightSet(half, seed, count, ballScale, radiusFrac) {
  const rnd = mulberry32(seed)
  const ball = ballScale * half
  const out = []
  while (out.length < count) {
    const x = rnd() * 2 - 1
    const y = rnd() * 2 - 1
    const z = rnd() * 2 - 1
    if (x * x + y * y + z * z > 1) continue
    out.push({ index: out.length, local: [x * ball, y * ball, z * ball], radius: radiusFrac * half })
  }
  return out
}

// Offset of the light ball for one view: each axis within +-half/2.
export function ballOffset(half, seed, view) {
  const rnd = mulberry32(seed * 1000 + view + 1)
  return [0, 1, 2].map(() => (rnd() * 2 - 1) * (half / 2))
}
