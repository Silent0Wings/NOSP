import { VERTS } from './bunny_verts.js'
import { FACES } from './bunny_faces.js'

// The recorded bunny: the obj centred on its box and scaled by its longest side (verified by
// tools/docs/build_page75_lookup.py), here scaled by `size` and put on the ground. The mesh is bundled as JavaScript,
// never fetched. Page position of a mesh point p is p * size + (0, lift, 0), so the box centre (the rig's target) is
// at (0, lift, 0).
export function bunnyFrame(size) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < VERTS.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      if (VERTS[i + k] < min[k]) min[k] = VERTS[i + k]
      if (VERTS[i + k] > max[k]) max[k] = VERTS[i + k]
    }
  }
  const lift = -min[1] * size + 0.05
  return { size, lift, min, max }
}

export function buildBunny(scene, frame) {
  const n = VERTS.length
  const positions = new Float32Array(n)
  for (let i = 0; i < n; i += 3) {
    positions[i] = VERTS[i] * frame.size
    positions[i + 1] = VERTS[i + 1] * frame.size + frame.lift
    positions[i + 2] = VERTS[i + 2] * frame.size
  }
  const normals = new Float32Array(n)
  for (let f = 0; f < FACES.length; f += 3) {
    const a = FACES[f] * 3
    const b = FACES[f + 1] * 3
    const c = FACES[f + 2] * 3
    const ux = VERTS[b] - VERTS[a]
    const uy = VERTS[b + 1] - VERTS[a + 1]
    const uz = VERTS[b + 2] - VERTS[a + 2]
    const vx = VERTS[c] - VERTS[a]
    const vy = VERTS[c + 1] - VERTS[a + 1]
    const vz = VERTS[c + 2] - VERTS[a + 2]
    const nx = uy * vz - uz * vy
    const ny = uz * vx - ux * vz
    const nz = ux * vy - uy * vx
    for (const idx of [a, b, c]) {
      normals[idx] += nx
      normals[idx + 1] += ny
      normals[idx + 2] += nz
    }
  }
  for (let i = 0; i < n; i += 3) {
    const len = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1
    normals[i] /= len
    normals[i + 1] /= len
    normals[i + 2] /= len
  }
  // The obj lists triangles counter-clockwise; Babylon.js (left-handed) wants clockwise, so the order is flipped.
  const indices = new Uint32Array(FACES.length)
  for (let f = 0; f < FACES.length; f += 3) {
    indices[f] = FACES[f]
    indices[f + 1] = FACES[f + 2]
    indices[f + 2] = FACES[f + 1]
  }
  const mesh = new BABYLON.Mesh('bunny', scene)
  const data = new BABYLON.VertexData()
  data.positions = positions
  data.normals = normals
  data.indices = indices
  data.applyToMesh(mesh, false)
  mesh.isPickable = false
  const material = new BABYLON.StandardMaterial('bunnyMat', scene)
  material.specularColor = new BABYLON.Color3(0.1, 0.1, 0.1)
  mesh.material = material
  return { mesh, material }
}
