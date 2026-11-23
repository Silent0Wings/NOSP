// Draws the mesh as three layers (skipped, drawn from a stored answer, drawn from a fresh answer). Each layer is one
// Babylon mesh with its own list of triangles; a part moves between layers by changing those lists, and the lists
// are rebuilt only on a frame where some part changed layer.

export function createLayers(scene, mesh, mats) {
  const { verts, faces, parts } = mesh
  const normals = new Float32Array(verts.length)
  BABYLON.VertexData.ComputeNormals(verts, faces, normals)
  const state = new Int8Array(parts.length).fill(-1)
  let dirty = true
  const meshes = mats.map((mat, s) => {
    const m = new BABYLON.Mesh('layer' + s, scene)
    const vd = new BABYLON.VertexData()
    vd.positions = verts
    vd.normals = normals
    vd.indices = new Uint32Array(3)
    vd.applyToMesh(m, true)
    m.material = mat
    m.isPickable = false
    m.isVisible = false
    return m
  })

  function set(i, s) {
    if (state[i] !== s) {
      state[i] = s
      dirty = true
    }
  }

  // Rebuilds the three index lists if any part changed layer since the last call.
  function flush() {
    if (!dirty) return
    dirty = false
    const lists = [[], [], []]
    for (let i = 0; i < parts.length; i++) {
      if (state[i] < 0) continue
      const p = parts[i]
      lists[state[i]].push(faces.subarray(p.first * 3, (p.first + p.tris) * 3))
    }
    for (let s = 0; s < 3; s++) {
      let n = 0
      for (const r of lists[s]) n += r.length
      meshes[s].isVisible = n > 0
      if (n === 0) continue
      const idx = new Uint32Array(n)
      let at = 0
      for (const r of lists[s]) {
        idx.set(r, at)
        at += r.length
      }
      meshes[s].setIndices(idx, verts.length / 3, true)
    }
  }

  // Forgets the layers, so the next frame sets every part again.
  function reset() {
    state.fill(-1)
    dirty = true
  }

  return { meshes, set, flush, reset }
}
