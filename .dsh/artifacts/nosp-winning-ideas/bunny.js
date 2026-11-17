import { CONFIG } from './config/constants.js'
import { VERTS, FACES } from './mesh_data.js'

// The mesh is bundled as JavaScript, never fetched: the artifact server serves module files
// but not bare assets, and a failed fetch would leave the canvas blank.
export function loadBunny() {
  const data = { verts: VERTS, faces: FACES }
  console.info('[scene3d] mesh loaded: ' + data.verts.length / 3 + ' vertices, ' + data.faces.length / 3 + ' triangles')
  return data
}

export function buildBunny(scene, data) {
  const VERTS = data.verts
  const FACES = data.faces
  const mesh = new BABYLON.Mesh('bunny', scene)
  const positions = new Float32Array(VERTS.length)
  for (let i = 0; i < VERTS.length; i++) positions[i] = VERTS[i]

  const normals = new Float32Array(VERTS.length)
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
  const flipped = new Uint32Array(FACES.length)
  for (let f = 0; f < FACES.length; f += 3) {
    flipped[f] = FACES[f]
    flipped[f + 1] = FACES[f + 2]
    flipped[f + 2] = FACES[f + 1]
  }
  vertexData.indices = flipped
  vertexData.applyToMesh(mesh, false)

  const material = new BABYLON.StandardMaterial('bunnyMat', scene)
  material.diffuseColor = new BABYLON.Color3(0.92, 0.92, 0.96)
  // A broad specular on soft scan normals reads as glow at the silhouette, which looks like
  // inverted normals. Keep it tight and weak.
  material.specularColor = new BABYLON.Color3(0.04, 0.04, 0.05)
  material.specularPower = 64
  material.ambientColor = new BABYLON.Color3(0.10, 0.10, 0.12)
  mesh.material = material
  mesh.position.y = 0.02

  // A DirectionalLight's vector is the direction light TRAVELS, so a key light must point
  // downward. The old rig pointed it up-left into the body and lit the underside.
  const key = new BABYLON.DirectionalLight('key', new BABYLON.Vector3(-0.35, -1, -0.45), scene)
  key.position = new BABYLON.Vector3(0.8, 2.0, 1.0)
  key.intensity = 1.25
  key.diffuse = new BABYLON.Color3(0.95, 0.96, 1)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.35
  fill.diffuse = new BABYLON.Color3(0.55, 0.60, 0.72)
  fill.groundColor = new BABYLON.Color3(0.08, 0.09, 0.12)

  return mesh
}
