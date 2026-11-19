import { VERTS } from './bunny_verts.js'
import { FACES } from './bunny_faces.js'

// The mesh is bundled as JavaScript, never fetched: a failed fetch would leave the canvas blank.
export function loadBunny() {
  const data = { verts: VERTS, faces: FACES }
  console.info('[scene3d] mesh loaded: ' + data.verts.length / 3 + ' vertices, ' + data.faces.length / 3 + ' triangles')
  return data
}

// Axis-aligned bounds and the centre and radius used to place the probe markers around the bunny.
export function meshBounds(verts) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      const v = verts[i + k]
      if (v < min[k]) min[k] = v
      if (v > max[k]) max[k] = v
    }
  }
  const centre = [0, 1, 2].map((k) => (min[k] + max[k]) / 2)
  let radius = 0
  for (let i = 0; i < verts.length; i += 3) {
    const d = Math.hypot(verts[i] - centre[0], verts[i + 1] - centre[1], verts[i + 2] - centre[2])
    if (d > radius) radius = d
  }
  return { min, max, centre, radius }
}

export function buildBunny(scene, data) {
  const V = data.verts
  const F = data.faces
  const mesh = new BABYLON.Mesh('bunny', scene)
  const positions = new Float32Array(V.length)
  for (let i = 0; i < V.length; i++) positions[i] = V[i]

  const normals = new Float32Array(V.length)
  for (let f = 0; f < F.length; f += 3) {
    const a = F[f] * 3
    const b = F[f + 1] * 3
    const c = F[f + 2] * 3
    const ux = V[b] - V[a]
    const uy = V[b + 1] - V[a + 1]
    const uz = V[b + 2] - V[a + 2]
    const vx = V[c] - V[a]
    const vy = V[c + 1] - V[a + 1]
    const vz = V[c + 2] - V[a + 2]
    const nx = uy * vz - uz * vy
    const ny = uz * vx - ux * vz
    const nz = ux * vy - uy * vx
    for (const idx of [a, b, c]) {
      normals[idx] += nx
      normals[idx + 1] += ny
      normals[idx + 2] += nz
    }
  }
  for (let i = 0; i < normals.length; i += 3) {
    const len = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1
    normals[i] /= len
    normals[i + 1] /= len
    normals[i + 2] /= len
  }

  const vertexData = new BABYLON.VertexData()
  vertexData.positions = positions
  vertexData.normals = normals
  // The OBJ lists triangles counter-clockwise; Babylon.js (left-handed) treats clockwise as the
  // front face, so the order is flipped here or back-face culling hides the outer surface and
  // the inside of the mesh is drawn (a smooth blob with spiky ears). The normals stay outward.
  const flipped = new Uint32Array(F.length)
  for (let f = 0; f < F.length; f += 3) {
    flipped[f] = F[f]
    flipped[f + 1] = F[f + 2]
    flipped[f + 2] = F[f + 1]
  }
  vertexData.indices = flipped
  vertexData.applyToMesh(mesh, false)

  const material = new BABYLON.StandardMaterial('bunnyMat', scene)
  material.diffuseColor = new BABYLON.Color3(0.92, 0.92, 0.96)
  material.specularColor = new BABYLON.Color3(0.18, 0.18, 0.2)
  material.ambientColor = new BABYLON.Color3(0.3, 0.3, 0.35)
  mesh.material = material
  mesh.isPickable = false
  return mesh
}
