// ILLUSTRATION. The run did not record cell boxes, so these are computed in the page from the
// bunny's own triangles, with a simple rule per structure family:
//   grid  : uniform grid over the mesh bounds, (detail + 1) cells per side
//   tree  : median splits on the longest axis of the triangle centroids, `detail` levels
//   split : one median split (2 cells), the root-plane style
// Boxes are coloured by the number of triangles they hold. Only the family comes from the
// measured winner; the box sizes are NOT the run's cell sizes. `detail` (1-4) is an illustration
// control and does not change any measured number.

const DEFAULT_DETAIL = 3
const RAMP_LO = '#3a6ea5'
const RAMP_HI = '#ffb454'

export function familyOf(entrantName) {
  if (entrantName === 'uniform-grid') return 'grid'
  if (['bvh-index', 'tinybvh', 'flatbvh-sah', 'rtree', 'pca-oriented'].includes(entrantName)) return 'tree'
  if (entrantName === 'nosp-oracle') return 'split'
  return 'none'
}

// Label shown next to the drawn cells. Says it is an illustration.
export function labelOf(family, detail = DEFAULT_DETAIL) {
  if (family === 'grid') {
    const n = detail + 1
    return 'uniform grid ' + n + ' x ' + n + ' x ' + n + ' (illustration)'
  }
  if (family === 'tree') return 'top BVH boxes, ' + detail + ' median level' + (detail === 1 ? '' : 's') + ' (illustration)'
  if (family === 'split') return 'one root plane, 2 cells (illustration)'
  return 'no partition: brute force tests every triangle'
}

function centroidsOf(verts, faces) {
  const tris = faces.length / 3
  const cent = new Float64Array(tris * 3)
  for (let t = 0; t < tris; t++) {
    for (let k = 0; k < 3; k++) {
      let s = 0
      for (let j = 0; j < 3; j++) s += verts[faces[t * 3 + j] * 3 + k]
      cent[t * 3 + k] = s / 3
    }
  }
  return cent
}

function boundsOfTris(verts, faces, tris) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (const t of tris) {
    for (let j = 0; j < 3; j++) {
      const v = faces[t * 3 + j] * 3
      for (let k = 0; k < 3; k++) {
        if (verts[v + k] < min[k]) min[k] = verts[v + k]
        if (verts[v + k] > max[k]) max[k] = verts[v + k]
      }
    }
  }
  return { min, max }
}

function splitTris(tris, cent, depth, out) {
  if (depth === 0 || tris.length <= 1) {
    out.push(tris)
    return
  }
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (const t of tris) {
    for (let k = 0; k < 3; k++) {
      const c = cent[t * 3 + k]
      if (c < min[k]) min[k] = c
      if (c > max[k]) max[k] = c
    }
  }
  let axis = 0
  for (let k = 1; k < 3; k++) if (max[k] - min[k] > max[axis] - min[axis]) axis = k
  const sorted = tris.slice().sort((a, b) => cent[a * 3 + axis] - cent[b * 3 + axis])
  const mid = Math.floor(sorted.length / 2)
  splitTris(sorted.slice(0, mid), cent, depth - 1, out)
  splitTris(sorted.slice(mid), cent, depth - 1, out)
}

function lerpHex(a, b, t) {
  const ca = BABYLON.Color3.FromHexString(a)
  const cb = BABYLON.Color3.FromHexString(b)
  return BABYLON.Color3.Lerp(ca, cb, t)
}

function makeBox(scene, name, min, max, count, maxCount) {
  const size = [max[0] - min[0], max[1] - min[1], max[2] - min[2]].map((s) => Math.max(s * 0.97, 1e-4))
  const box = BABYLON.MeshBuilder.CreateBox(name, { width: size[0], height: size[1], depth: size[2] }, scene)
  box.position.x = (min[0] + max[0]) / 2
  box.position.y = (min[1] + max[1]) / 2 + 0.02
  box.position.z = (min[2] + max[2]) / 2
  const material = new BABYLON.StandardMaterial(name + 'Mat', scene)
  const color = lerpHex(RAMP_LO, RAMP_HI, maxCount ? count / maxCount : 0)
  material.diffuseColor = color
  material.emissiveColor = color.scale(0.5)
  material.alpha = 0.26
  material.backFaceCulling = false
  material.disableLighting = true
  box.material = material
  // Pickable so a click can show the cell's size (the scene pick uses a name filter).
  box.isPickable = true
  box.metadata = { count }
  return box
}

// Builds the illustrative cells for one structure family. Returns the meshes and a label.
export function buildCells(scene, verts, faces, family, detail = DEFAULT_DETAIL) {
  const meshes = []
  if (family === 'none') return { meshes, label: labelOf(family, detail), count: 0 }
  const tris = faces.length / 3
  const all = Array.from({ length: tris }, (_, i) => i)

  if (family === 'grid') {
    const n = detail + 1
    const b = boundsOfTris(verts, faces, all)
    const cell = [0, 1, 2].map((k) => (b.max[k] - b.min[k]) / n)
    const counts = new Array(n * n * n).fill(0)
    const cent = centroidsOf(verts, faces)
    for (let t = 0; t < tris; t++) {
      const idx = [0, 1, 2].map((k) => {
        const i = Math.floor((cent[t * 3 + k] - b.min[k]) / cell[k])
        return Math.min(n - 1, Math.max(0, i))
      })
      counts[(idx[2] * n + idx[1]) * n + idx[0]] += 1
    }
    const maxCount = Math.max(...counts)
    for (let z = 0; z < n; z++) {
      for (let y = 0; y < n; y++) {
        for (let x = 0; x < n; x++) {
          const c = counts[(z * n + y) * n + x]
          if (c === 0) continue
          const min = [b.min[0] + x * cell[0], b.min[1] + y * cell[1], b.min[2] + z * cell[2]]
          const max = [min[0] + cell[0], min[1] + cell[1], min[2] + cell[2]]
          meshes.push(makeBox(scene, 'cell' + meshes.length, min, max, c, maxCount))
        }
      }
    }
    return { meshes, label: labelOf(family, detail), count: meshes.length }
  }

  const cent = centroidsOf(verts, faces)
  const leaves = []
  splitTris(all, cent, family === 'split' ? 1 : detail, leaves)
  const maxCount = Math.max(...leaves.map((l) => l.length))
  leaves.forEach((tris2, i) => {
    const b = boundsOfTris(verts, faces, tris2)
    meshes.push(makeBox(scene, 'cell' + i, b.min, b.max, tris2.length, maxCount))
  })
  return { meshes, label: labelOf(family, detail), count: meshes.length }
}

export function disposeCells(meshes) {
  for (const m of meshes) {
    if (m.material) m.material.dispose()
    m.dispose()
  }
}
