// Illustration geometry: a seeded set of boxes, a short list of candidate cuts and a stand-in rule that picks one.
// Nothing here is measured; it only draws the mechanism. The recorded timings are in config/recorded.js.

// A small seeded random generator, so the same boxes appear on every visit.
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

// Boxes on the ground. c = [x, y, z] of the centre, h = [hx, hy, hz] of the half sizes.
export function makeBoxes(count, seed, spread) {
  const rand = rng(seed)
  const boxes = []
  for (let i = 0; i < count; i++) {
    const h = [0.6 + rand() * 0.7, 0.6 + rand() * 1.6, 0.6 + rand() * 0.7]
    const x = (rand() * 2 - 1) * spread
    const z = (rand() * 2 - 1) * spread
    boxes.push({ c: [x, h[1], z], h })
  }
  return boxes
}

// Four horizontal cut directions: along x, along z and the two diagonals.
const S = Math.SQRT1_2
export const DIRECTIONS = [
  [1, 0, 0],
  [0, 0, 1],
  [S, 0, S],
  [S, 0, -S]
]

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

// Half the width of a box measured along a horizontal direction n.
function radius(box, n) {
  return Math.abs(n[0]) * box.h[0] + Math.abs(n[2]) * box.h[2]
}

// 0 = near side, 1 = far side, 2 = crossed by the cut.
export function classify(boxes, n, t) {
  return boxes.map((b) => {
    const p = dot(b.c, n)
    const r = radius(b, n)
    if (p - r >= t) return 0
    if (p + r <= t) return 1
    return 2
  })
}

// Candidate cuts: each direction at 5 positions, taken from the sorted box centres so each cut lands among the boxes.
// Returns a list of { dir, pos, n, t } in the order the slider walks them.
export function makeCandidates(boxes, dirs, quantiles) {
  const out = []
  dirs.forEach((n, di) => {
    const proj = boxes.map((b) => dot(b.c, n)).sort((a, b) => a - b)
    quantiles.forEach((q, qi) => {
      const t = proj[Math.round(q * (proj.length - 1))]
      out.push({ dir: di, pos: qi, n, t })
    })
  })
  return out
}

// Counts of near, far and crossed boxes for one cut.
export function countSides(sides) {
  const counts = [0, 0, 0]
  for (const s of sides) counts[s] += 1
  return counts
}

// Stand-in for the default cut: the first direction, placed at the middle of the scene's extent (not the middle box).
export function makeDefaultCut(boxes) {
  let lo = Infinity
  let hi = -Infinity
  for (const b of boxes) {
    lo = Math.min(lo, b.c[0] - b.h[0])
    hi = Math.max(hi, b.c[0] + b.h[0])
  }
  return { dir: 0, n: DIRECTIONS[0], t: (lo + hi) / 2 }
}

// Stand-in rule for the picked cut (NOT the idea's method): fewest crossed boxes first, then the most even split.
// The idea itself picks a root per view with a lookup over prebuilt trees; this page only shows what a good cut looks like.
export function pickStandIn(boxes, candidates) {
  let best = 0
  let bestScore = Infinity
  candidates.forEach((cand, k) => {
    const counts = countSides(classify(boxes, cand.n, cand.t))
    const score = counts[2] * boxes.length + Math.abs(counts[0] - counts[1])
    if (score < bestScore) {
      bestScore = score
      best = k
    }
  })
  return best
}
