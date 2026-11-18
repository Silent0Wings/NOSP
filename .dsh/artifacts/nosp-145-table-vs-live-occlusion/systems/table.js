// The table as this page shows it. The run recorded 36 camera directions for the mesh in the scene; each one is
// served by one table row (a bit mask of the parts to draw). Directions of the same camera region share a row, so
// identical masks are counted as one row. Row numbers are this page's own (order of first use), not ids of the run.
export function buildTable(arms, views, target, dirCount) {
  const dirs = []
  const rowOf = []
  const keys = new Map()
  const firstView = []
  for (let i = 0; i < dirCount; i++) {
    const p = views[i].pos
    const d = [p[0] - target[0], p[1] - target[1], p[2] - target[2]]
    const l = Math.hypot(d[0], d[1], d[2]) || 1
    dirs.push([d[0] / l, d[1] / l, d[2] / l])
    let key = ''
    for (let g = 0; g < arms.groupCount; g++) key += arms.keeps('table', i, g)
    if (!keys.has(key)) {
      keys.set(key, keys.size)
      firstView.push(i)
    }
    rowOf.push(keys.get(key))
  }

  // Parts kept by each row.
  const kept = firstView.map((v) => {
    let n = 0
    for (let g = 0; g < arms.groupCount; g++) n += arms.keeps('table', v, g)
    return n
  })

  // Recorded direction closest to the unit vector d: the stand-in for "which region is the camera in".
  function nearest(d) {
    let best = 0
    let bestDot = -Infinity
    for (let i = 0; i < dirs.length; i++) {
      const dot = dirs[i][0] * d[0] + dirs[i][1] * d[1] + dirs[i][2] * d[2]
      if (dot > bestDot) {
        bestDot = dot
        best = i
      }
    }
    return best
  }

  return { dirs, rowOf, rowCount: keys.size, firstView, kept, nearest }
}
