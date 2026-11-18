// The cache of idea 125, replayed from the record. No Babylon in this file.
//
// REAL: the hit rule and its constants. A stored entry is a ball around the camera that missed; its radius is
//   scale x 2 x (distance to the mesh centre) x sin(covering radius / 2) x (1 + margin)
// (playground/125_occlusion_live_cache_rebuilt/scripts/live_rebuilt_core.py `ball_radius`, `hit_in_ball`), and a later
// camera inside any stored ball is a hit. The constants are the run's own (run_frames.csv header).
// REAL: which frames hit and which missed (run_frames.csv `hit`). `agree` counts how many recorded frames this
// replay of the rule gets right; it is computed here in the browser, not copied.

function dist(ax, ay, az, bx, by, bz) {
  return Math.hypot(ax - bx, ay - by, az - bz)
}

export function buildReplay(P) {
  const n = P.netHit.length
  const t = P.target
  const k = P.radiusScale * 2 * Math.sin(0.5 * P.coveringRadiusRad) * (1 + P.margin)

  // One ball per recorded miss, in order.
  const balls = P.misses.map((m, i) => {
    const x = P.pos[m.g * 3]
    const y = P.pos[m.g * 3 + 1]
    const z = P.pos[m.g * 3 + 2]
    const d = dist(x, y, z, t[0], t[1], t[2])
    return { index: i, g: m.g, centre: [x, y, z], distance: d, radius: k * d, kept: P.netKept[m.g], phases: m }
  })

  // The slot a frame draws from: the stored mask with the same recorded triangle count (all counts are distinct).
  const byKept = new Map()
  balls.forEach((b) => byKept.set(b.kept, b.index))
  const slotOf = new Int16Array(n)
  for (let g = 0; g < n; g++) {
    const s = byKept.get(P.netKept[g])
    slotOf[g] = s === undefined ? -1 : s
  }

  // Replay the rule over the recorded positions and count agreement with the recorded hit flags.
  let agree = 0
  let stored = 0
  for (let g = 0; g < n; g++) {
    const x = P.pos[g * 3]
    const y = P.pos[g * 3 + 1]
    const z = P.pos[g * 3 + 2]
    let hit = false
    for (let b = 0; b < stored && !hit; b++) {
      const c = balls[b].centre
      hit = dist(x, y, z, c[0], c[1], c[2]) <= balls[b].radius
    }
    const recorded = P.netHit[g] === '1'
    if (hit === recorded) agree += 1
    if (!recorded && stored < balls.length && balls[stored].g === g) stored += 1
  }

  // Running sums, so "so far" ratios are one division away. cum[g] = sum over frames 0..g-1.
  const cumFull = new Float64Array(n + 1)
  const cumNet = new Float64Array(n + 1)
  const cumConst = new Float64Array(n + 1)
  const cumHits = new Int32Array(n + 1)
  for (let g = 0; g < n; g++) {
    cumFull[g + 1] = cumFull[g] + P.fullGpu[g]
    cumNet[g + 1] = cumNet[g] + P.netGpu[g] + P.netCpu[g]
    cumConst[g + 1] = cumConst[g] + P.constGpu[g]
    cumHits[g + 1] = cumHits[g] + (P.netHit[g] === '1' ? 1 : 0)
  }

  return {
    frames: n,
    balls,
    slotOf,
    agree,
    isHit: (g) => P.netHit[g] === '1',
    // Balls stored once frame g has been drawn.
    storedAt(g) {
      let c = 0
      while (c < balls.length && balls[c].g <= g) c += 1
      return c
    },
    nextMiss(g) {
      for (const b of balls) if (b.g > g) return b.g
      return balls.length ? balls[0].g : 0
    },
    soFar(g) {
      const full = cumFull[g + 1]
      return { net: cumNet[g + 1] / full, constant: cumConst[g + 1] / full, hits: cumHits[g + 1], frames: g + 1 }
    }
  }
}
