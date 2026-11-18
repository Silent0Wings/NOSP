// ILLUSTRATION. The measured mesh (T100k_2, 120,414 triangles in 1,902 groups) is not on this page. The bunny is cut
// into grid cells that stand in for the groups, and a mask keeps the cells that face the camera most until the kept
// share of triangles reaches the RECORDED share of that mask (kept_triangles / triangles). So how much is skipped is
// measured; which bunny cells are skipped is a stand-in for the trained network's choice. No Babylon in this file.

export function buildCells(verts, faces, grid) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      if (verts[i + k] < min[k]) min[k] = verts[i + k]
      if (verts[i + k] > max[k]) max[k] = verts[i + k]
    }
  }
  const size = [0, 1, 2].map((k) => Math.max(max[k] - min[k], 1e-9))
  const byKey = new Map()
  const triCount = faces.length / 3
  for (let f = 0; f < faces.length; f += 3) {
    const a = faces[f] * 3
    const b = faces[f + 1] * 3
    const c = faces[f + 2] * 3
    const cx = (verts[a] + verts[b] + verts[c]) / 3
    const cy = (verts[a + 1] + verts[b + 1] + verts[c + 1]) / 3
    const cz = (verts[a + 2] + verts[b + 2] + verts[c + 2]) / 3
    const ix = Math.min(grid - 1, Math.floor(((cx - min[0]) / size[0]) * grid))
    const iy = Math.min(grid - 1, Math.floor(((cy - min[1]) / size[1]) * grid))
    const iz = Math.min(grid - 1, Math.floor(((cz - min[2]) / size[2]) * grid))
    const key = (ix * grid + iy) * grid + iz
    let cell = byKey.get(key)
    if (!cell) {
      cell = { tris: [], normal: [0, 0, 0] }
      byKey.set(key, cell)
    }
    cell.tris.push(f / 3)
    // Area-weighted outward normal (the mesh lists triangles counter-clockwise).
    const ux = verts[b] - verts[a]
    const uy = verts[b + 1] - verts[a + 1]
    const uz = verts[b + 2] - verts[a + 2]
    const vx = verts[c] - verts[a]
    const vy = verts[c + 1] - verts[a + 1]
    const vz = verts[c + 2] - verts[a + 2]
    cell.normal[0] += uy * vz - uz * vy
    cell.normal[1] += uz * vx - ux * vz
    cell.normal[2] += ux * vy - uy * vx
  }
  const cells = Array.from(byKey.values())
  for (const cell of cells) {
    const len = Math.hypot(cell.normal[0], cell.normal[1], cell.normal[2]) || 1
    cell.normal = cell.normal.map((v) => v / len)
  }
  return { cells, triCount }
}

// Keep the cells facing `dir` most, until at least `share` of the triangles are kept. Returns one flag per cell.
export function maskFor(cellSet, dir, share) {
  const { cells, triCount } = cellSet
  const len = Math.hypot(dir[0], dir[1], dir[2]) || 1
  const d = [dir[0] / len, dir[1] / len, dir[2] / len]
  const order = cells
    .map((cell, i) => ({ i, score: cell.normal[0] * d[0] + cell.normal[1] * d[1] + cell.normal[2] * d[2] }))
    .sort((p, q) => q.score - p.score)
  const keep = new Uint8Array(cells.length)
  const want = Math.min(1, Math.max(0, share)) * triCount
  let kept = 0
  let keptCells = 0
  for (const o of order) {
    if (kept >= want) break
    keep[o.i] = 1
    kept += cells[o.i].tris.length
    keptCells += 1
  }
  return { keep, keptTris: kept, keptCells }
}

export function fullMask(cellSet) {
  return { keep: new Uint8Array(cellSet.cells.length).fill(1), keptTris: cellSet.triCount, keptCells: cellSet.cells.length }
}
