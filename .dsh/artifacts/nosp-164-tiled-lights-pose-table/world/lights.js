// The demo's lights: seeded positions in a box in front of the eye. The same seed gives the same lights for every visitor.

// Seeded random numbers (mulberry32): the same seed gives the same sequence.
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

// Returns { pos: [[x, y, z], ...], radius } in world units.
export function buildLights(cfg) {
  const rnd = mulberry32(cfg.seed)
  const pos = []
  for (let i = 0; i < cfg.count; i++) {
    const x = (rnd() * 2 - 1) * cfg.xMax
    const y = cfg.yMin + rnd() * (cfg.yMax - cfg.yMin)
    const z = cfg.zMin + rnd() * (cfg.zMax - cfg.zMin)
    pos.push([x, y, z])
  }
  return { pos, radius: cfg.radius }
}
