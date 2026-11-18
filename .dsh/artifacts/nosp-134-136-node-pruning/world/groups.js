import { CONFIG } from '../config/constants.js'
import { GROUPS } from './data_groups.js'

// One disc per recorded group (about 64 triangles each): centre, normal and area from groups.csv. The disc's area
// equals the group's recorded area. The triangles themselves are not embedded (down-sampled extract).
// One base disc per category, drawn with thin instances; a category change only rewrites the matrix buffers.

const G = GROUPS.length / 9

// World matrix of one disc: unit disc in the XY plane (normal +Z) scaled, turned to the group normal, moved to the centre.
function discMatrices() {
  const out = new Float32Array(G * 16)
  const scale = new BABYLON.Vector3()
  const quat = new BABYLON.Quaternion()
  const pos = new BABYLON.Vector3()
  const m = new BABYLON.Matrix()
  for (let g = 0; g < G; g++) {
    const o = g * 9
    const nx = GROUPS[o + 3]
    const ny = GROUPS[o + 4]
    const nz = GROUPS[o + 5]
    const len = Math.hypot(nx, ny, nz) || 1
    const x = nx / len
    const y = ny / len
    const z = nz / len
    // Shortest rotation from (0,0,1) to the normal: axis (0,0,1) x n = (-y, x, 0), w = 1 + z.
    if (z < -0.9999) quat.copyFromFloats(1, 0, 0, 0)
    else {
      quat.copyFromFloats(-y, x, 0, 1 + z)
      quat.normalize()
    }
    const r = Math.sqrt(Math.max(GROUPS[o + 6], 1e-6) / Math.PI)
    scale.copyFromFloats(r, r, r)
    pos.copyFromFloats(GROUPS[o], GROUPS[o + 1], GROUPS[o + 2])
    BABYLON.Matrix.ComposeToRef(scale, quat, pos, m)
    m.copyToArray(out, g * 16)
  }
  return out
}

export function buildGroups(scene) {
  const all = discMatrices()
  const layers = CONFIG.categories.map((c, i) => {
    const mesh = BABYLON.MeshBuilder.CreateDisc(
      'groups_' + c.key,
      { radius: 1, tessellation: 10, sideOrientation: BABYLON.Mesh.DOUBLESIDE },
      scene
    )
    const mat = new BABYLON.StandardMaterial('groupsMat_' + c.key, scene)
    const col = BABYLON.Color3.FromHexString(c.color)
    mat.diffuseColor = col
    mat.emissiveColor = col.scale(0.35)
    mat.specularColor = new BABYLON.Color3(0, 0, 0)
    mesh.material = mat
    mesh.alwaysSelectAsActiveMesh = true
    mesh.thinInstanceEnablePicking = true
    mesh.metadata = { category: i, groupIds: [] }
    mesh.setEnabled(false)
    return mesh
  })

  // cat: Uint8Array (one category per group). show: boolean per category.
  function update(cat, show) {
    const ids = layers.map(() => [])
    for (let g = 0; g < G; g++) ids[cat[g]].push(g)
    layers.forEach((mesh, i) => {
      const list = ids[i]
      mesh.metadata.groupIds = list
      // A mesh with no thin instance would draw its base disc at the origin, so it is switched off instead.
      if (list.length === 0 || !show[i]) {
        mesh.setEnabled(false)
        return
      }
      const buf = new Float32Array(list.length * 16)
      for (let k = 0; k < list.length; k++) buf.set(all.subarray(list[k] * 16, list[k] * 16 + 16), k * 16)
      mesh.thinInstanceSetBuffer('matrix', buf, 16, true)
      mesh.thinInstanceRefreshBoundingInfo(false)
      mesh.setEnabled(true)
    })
  }

  // Group id of a pick on one of the layers, or -1.
  function groupOfPick(pickInfo) {
    const mesh = pickInfo && pickInfo.pickedMesh
    if (!mesh || layers.indexOf(mesh) < 0) return -1
    const k = pickInfo.thinInstanceIndex
    const list = mesh.metadata.groupIds
    return k >= 0 && k < list.length ? list[k] : -1
  }

  return { update, groupOfPick, count: G }
}
