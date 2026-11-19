import { VERT_COUNT, VERT_LO, VERT_EXTENT, VERTS_B64 } from './mesh_verts.js'
import { TRI_COUNT, INDEX_BYTES, FACES_B64 } from './mesh_faces.js'
import { bytesOf, LAYER } from '../systems/arms.js'

// The real mesh T100k_3 of the run (86 431 triangles), welded, positions stored with 16 bits per axis.
// Triangles are stored in draw order: group after group, as the tool of the run uploads them.
export function loadMesh(groupTris) {
  const q = new Uint16Array(bytesOf(VERTS_B64).buffer)
  if (q.length !== VERT_COUNT * 3) throw new Error('vertex data has the wrong size')
  const positions = new Float32Array(VERT_COUNT * 3)
  for (let i = 0; i < q.length; i++) {
    const a = i % 3
    positions[i] = VERT_LO[a] + (q[i] / 65535) * VERT_EXTENT[a]
  }

  const raw = bytesOf(FACES_B64)
  const packed = INDEX_BYTES === 2 ? new Uint16Array(raw.buffer) : new Uint32Array(raw.buffer)
  if (packed.length !== TRI_COUNT * 3) throw new Error('index data has the wrong size')
  const indices = Uint32Array.from(packed)

  // Area-weighted vertex normals; front faces are counter-clockwise (right-handed data).
  const normals = new Float32Array(VERT_COUNT * 3)
  for (let t = 0; t < indices.length; t += 3) {
    const a = indices[t] * 3
    const b = indices[t + 1] * 3
    const c = indices[t + 2] * 3
    const ux = positions[b] - positions[a]
    const uy = positions[b + 1] - positions[a + 1]
    const uz = positions[b + 2] - positions[a + 2]
    const vx = positions[c] - positions[a]
    const vy = positions[c + 1] - positions[a + 1]
    const vz = positions[c + 2] - positions[a + 2]
    const nx = uy * vz - uz * vy
    const ny = uz * vx - ux * vz
    const nz = ux * vy - uy * vx
    for (const k of [a, b, c]) {
      normals[k] += nx
      normals[k + 1] += ny
      normals[k + 2] += nz
    }
  }
  for (let i = 0; i < normals.length; i += 3) {
    const l = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1
    normals[i] /= l
    normals[i + 1] /= l
    normals[i + 2] /= l
  }

  // First triangle of every group in the draw-ordered list, and the bounding box of every group.
  const groupCount = groupTris.length
  const first = new Uint32Array(groupCount + 1)
  for (let g = 0; g < groupCount; g++) first[g + 1] = first[g] + groupTris[g]
  if (first[groupCount] !== TRI_COUNT) throw new Error('group sizes do not add up to the triangle count')
  const lo = new Float32Array(groupCount * 3).fill(Infinity)
  const hi = new Float32Array(groupCount * 3).fill(-Infinity)
  for (let g = 0; g < groupCount; g++) {
    for (let i = first[g] * 3; i < first[g + 1] * 3; i++) {
      const p = indices[i] * 3
      for (let a = 0; a < 3; a++) {
        const v = positions[p + a]
        if (v < lo[g * 3 + a]) lo[g * 3 + a] = v
        if (v > hi[g * 3 + a]) hi[g * 3 + a] = v
      }
    }
  }

  const centre = [0, 1, 2].map((a) => VERT_LO[a] + VERT_EXTENT[a] / 2)
  const radius = Math.hypot(VERT_EXTENT[0], VERT_EXTENT[1], VERT_EXTENT[2]) / 2
  return { positions, normals, indices, first, lo, hi, groupCount, triCount: TRI_COUNT, vertCount: VERT_COUNT, centre, radius }
}

// One mesh per layer (drawn, skipped, only-table, only-live) plus one for the picked group. All use the same
// vertices; only the index list changes when the view or the arm changes: the same trick as the one buffer of the run.
export function buildLayers(scene, data) {
  const defs = [
    { name: 'drawn', key: 'drawn', alpha: 1, cull: true },
    { name: 'skipped', key: 'skipped', alpha: 0.2, cull: false },
    { name: 'onlyTable', key: 'onlyTable', alpha: 1, cull: true },
    { name: 'onlyLive', key: 'onlyLive', alpha: 1, cull: true },
    { name: 'picked', key: 'picked', alpha: 1, cull: false }
  ]
  const layers = defs.map((d) => {
    const mesh = new BABYLON.Mesh('layer_' + d.name, scene)
    mesh.setVerticesData(BABYLON.VertexBuffer.PositionKind, data.positions, false)
    mesh.setVerticesData(BABYLON.VertexBuffer.NormalKind, data.normals, false)
    mesh.setIndices(new Uint32Array([0, 0, 0]), data.vertCount, false)
    mesh.alwaysSelectAsActiveMesh = true
    const mat = new BABYLON.StandardMaterial('mat_' + d.name, scene)
    mat.specularColor = new BABYLON.Color3(0.08, 0.08, 0.08)
    // The data is right-handed with counter-clockwise front faces. A plain Mesh defaults to clockwise, which would
    // show the inside of the mesh, so the orientation is set here.
    mat.sideOrientation = BABYLON.Material.CounterClockWiseSideOrientation
    mat.backFaceCulling = d.cull
    mat.twoSidedLighting = !d.cull
    mat.alpha = d.alpha
    if (d.alpha < 1) mat.disableDepthWrite = true
    if (d.name === 'picked') {
      mat.zOffset = -4
      mat.disableLighting = true
    }
    mesh.material = mat
    mesh.setEnabled(false)
    return { mesh, mat, def: d, groups: new Uint32Array(0) }
  })
  const picked = layers[4]
  picked.mesh.isPickable = false

  let ghost = true

  function setIndices(layer, list) {
    if (list.length === 0) {
      layer.mesh.setEnabled(false)
      return
    }
    layer.mesh.setIndices(list, data.vertCount, false)
    layer.mesh.setEnabled(true)
  }

  // layerOf[g] = layer index of group g. Builds the index list of each layer from whole group ranges.
  function apply(layerOf) {
    const tris = [0, 0, 0, 0]
    for (let g = 0; g < data.groupCount; g++) tris[layerOf[g]] += data.first[g + 1] - data.first[g]
    const lists = tris.map((n) => new Uint32Array(n * 3))
    const owners = tris.map((n) => new Uint32Array(n))
    const cursor = [0, 0, 0, 0]
    for (let g = 0; g < data.groupCount; g++) {
      const l = layerOf[g]
      const a = data.first[g]
      const b = data.first[g + 1]
      lists[l].set(data.indices.subarray(a * 3, b * 3), cursor[l] * 3)
      owners[l].fill(g, cursor[l], cursor[l] + (b - a))
      cursor[l] += b - a
    }
    for (let l = 0; l < 4; l++) {
      layers[l].groups = owners[l]
      setIndices(layers[l], lists[l])
    }
    if (!ghost) layers[LAYER.skipped].mesh.setEnabled(false)
  }

  function setGhost(on) {
    ghost = on
    const layer = layers[LAYER.skipped]
    layer.mesh.setEnabled(on && layer.groups.length > 0)
  }

  function setPicked(g) {
    if (g < 0) {
      picked.mesh.setEnabled(false)
      return
    }
    setIndices(picked, data.indices.slice(data.first[g] * 3, data.first[g + 1] * 3))
  }

  function setTheme(pal) {
    for (const layer of layers) {
      const c = BABYLON.Color3.FromHexString(pal[layer.def.key])
      layer.mat.diffuseColor = c
      layer.mat.emissiveColor = layer.def.name === 'picked' ? c : c.scale(layer.def.alpha < 1 ? 0.35 : 0.06)
    }
  }

  // Group under a picked triangle of one of the four state layers, or -1.
  function groupAt(mesh, faceId) {
    for (let l = 0; l < 4; l++) {
      if (layers[l].mesh === mesh && faceId >= 0 && faceId < layers[l].groups.length) return layers[l].groups[faceId]
    }
    return -1
  }

  return { apply, setGhost, setPicked, setTheme, groupAt }
}
