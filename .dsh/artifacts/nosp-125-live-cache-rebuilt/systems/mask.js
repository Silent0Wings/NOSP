// The scene is the reduced T100k_2 mesh (24,544 triangles, from 120,414), its triangles stored group after group. Each group
// is one cell (the run had 1,902 groups of the full mesh; the reduced mesh has 512). A mask keeps the cells that face the
// camera most until the kept share of triangles reaches the RECORDED share of that mask (kept_triangles / triangles).
// So how much is skipped is measured; which groups are skipped is an illustration of the trained network's choice.
// No Babylon in this file.

export function buildCells(verts, faces, groupTris) {
  const cells = []
  let first = 0
  for (let g = 0; g < groupTris.length; g++) {
    const cell = { tris: [], normal: [0, 0, 0] }
    for (let t = first; t < first + groupTris[g]; t++) {
      cell.tris.push(t)
      const a = faces[t * 3] * 3
      const b = faces[t * 3 + 1] * 3
      const c = faces[t * 3 + 2] * 3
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
    first += groupTris[g]
    const len = Math.hypot(cell.normal[0], cell.normal[1], cell.normal[2]) || 1
    cell.normal = cell.normal.map((v) => v / len)
    cells.push(cell)
  }
  return { cells, triCount: faces.length / 3 }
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
