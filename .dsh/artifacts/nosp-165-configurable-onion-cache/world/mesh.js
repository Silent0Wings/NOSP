// The scene is the T100k_1 mesh the idea ran on, reduced for the browser (data/meshes/tier_T100k_1_decimated.js,
// loaded by a script tag in index.html). The parts are its 512 groups of about 49 triangles each.
// Each part is { id, tris, first, min, max, centre, point }: `centre` is the middle of its box, `point` is the mesh
// vertex nearest to the part's middle, the spot the visibility test aims at.

const NAME = 'tier_T100k_1_decimated'
// The mesh is 2.1 long and 1 high; this makes it 8.4 long, standing on the ground, centred on the camera's target.
const SCALE = 4

export function loadMesh() {
  const src = window.NOSP_MESHES && window.NOSP_MESHES[NAME]
  if (!src) throw new Error('the mesh file ' + NAME + '.js is missing')
  const n = src.verts.length / 3
  const verts = new Float32Array(src.verts.length)
  let minX = Infinity
  let maxX = -Infinity
  let minZ = Infinity
  let maxZ = -Infinity
  let minY = Infinity
  for (let i = 0; i < n; i++) {
    const x = src.verts[3 * i]
    const y = src.verts[3 * i + 1]
    const z = src.verts[3 * i + 2]
    if (x < minX) minX = x
    if (x > maxX) maxX = x
    if (z < minZ) minZ = z
    if (z > maxZ) maxZ = z
    if (y < minY) minY = y
  }
  const cx = (minX + maxX) / 2
  const cz = (minZ + maxZ) / 2
  for (let i = 0; i < n; i++) {
    verts[3 * i] = (src.verts[3 * i] - cx) * SCALE
    verts[3 * i + 1] = (src.verts[3 * i + 1] - minY) * SCALE
    verts[3 * i + 2] = (src.verts[3 * i + 2] - cz) * SCALE
  }
  const faces = Uint32Array.from(src.faces)
  const parts = []
  let first = 0
  for (let g = 0; g < src.groupTris.length; g++) {
    const tris = src.groupTris[g]
    const min = [Infinity, Infinity, Infinity]
    const max = [-Infinity, -Infinity, -Infinity]
    const sum = [0, 0, 0]
    for (let k = first * 3; k < (first + tris) * 3; k++) {
      const v = faces[k]
      for (let c = 0; c < 3; c++) {
        const val = verts[3 * v + c]
        if (val < min[c]) min[c] = val
        if (val > max[c]) max[c] = val
        sum[c] += val
      }
    }
    const count = tris * 3
    const mean = [sum[0] / count, sum[1] / count, sum[2] / count]
    let best = Infinity
    let point = mean
    for (let k = first * 3; k < (first + tris) * 3; k++) {
      const v = faces[k]
      const d =
        (verts[3 * v] - mean[0]) ** 2 + (verts[3 * v + 1] - mean[1]) ** 2 + (verts[3 * v + 2] - mean[2]) ** 2
      if (d < best) {
        best = d
        point = [verts[3 * v], verts[3 * v + 1], verts[3 * v + 2]]
      }
    }
    parts.push({
      id: g,
      tris,
      first,
      min,
      max,
      centre: [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2],
      point
    })
    first += tris
  }
  return { verts, faces, parts, triangles: src.triangles, sourceTriangles: src.sourceTriangles }
}
