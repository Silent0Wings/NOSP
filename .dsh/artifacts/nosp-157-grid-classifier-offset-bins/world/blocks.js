// Illustration geometry: a seeded set of boxes, a set of candidate cut directions and the 25 measured positions.
// Nothing here is measured; it only draws the mechanism.

// A small seeded random generator, so the same blocks appear on every visit.
function rng(seed) {
  let s = seed >>> 0
  return function next() {
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function makeBlocks(count, seed, spread) {
  const rand = rng(seed)
  const blocks = []
  for (let i = 0; i < count; i++) {
    const half = [0.5 + rand() * 0.7, 0.4 + rand() * 1.4, 0.5 + rand() * 0.7]
    const x = (rand() * 2 - 1) * spread
    const z = (rand() * 2 - 1) * spread
    blocks.push({ c: [x, half[1], z], h: half })
  }
  return blocks
}

// n directions spread evenly over the sphere (a Fibonacci spiral).
export function makeDirections(n) {
  const out = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < n; i++) {
    const y = 1 - (2 * i) / (n - 1)
    const r = Math.sqrt(Math.max(0, 1 - y * y))
    const theta = golden * i
    out.push([Math.cos(theta) * r, y, Math.sin(theta) * r])
  }
  return out
}

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

// The span of the blocks along a direction: the cut positions run from its low end to its high end.
export function span(blocks, n) {
  let lo = Infinity
  let hi = -Infinity
  for (const b of blocks) {
    const p = dot(b.c, n)
    const r = Math.abs(n[0]) * b.h[0] + Math.abs(n[1]) * b.h[1] + Math.abs(n[2]) * b.h[2]
    lo = Math.min(lo, p - r)
    hi = Math.max(hi, p + r)
  }
  return [lo, hi]
}

// The k-th of the measured positions (k = 0 to bins - 1), evenly spread over the span.
export function position(range, k, bins) {
  return range[0] + ((range[1] - range[0]) * k) / (bins - 1)
}

// 0 = front (near side), 1 = behind (far side), 2 = crossed by the cut.
export function classify(blocks, n, t) {
  return blocks.map((b) => {
    const p = dot(b.c, n)
    const r = Math.abs(n[0]) * b.h[0] + Math.abs(n[1]) * b.h[1] + Math.abs(n[2]) * b.h[2]
    if (p - r >= t) return 0
    if (p + r <= t) return 1
    return 2
  })
}
