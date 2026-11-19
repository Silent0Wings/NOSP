import { CONFIG } from '../config/constants.js'
import { VERTS } from './bunny_verts.js'
import { FACES } from './bunny_faces.js'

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
  material.specularColor = new BABYLON.Color3(0.18, 0.18, 0.2)
  material.ambientColor = new BABYLON.Color3(0.3, 0.3, 0.35)
  mesh.material = material
  mesh.position.y = 0.02

  const { shade } = CONFIG
  const key = new BABYLON.HemisphericLight('key', new BABYLON.Vector3(0.2, 1, 0.1), scene)
  key.intensity = 0.85
  key.diffuse = new BABYLON.Color3(shade.key[0], shade.key[1], shade.key[2])
  key.groundColor = new BABYLON.Color3(0.12, 0.13, 0.17)

  const rim = new BABYLON.DirectionalLight('rim', new BABYLON.Vector3(-0.7, -0.4, 0.6), scene)
  rim.position = new BABYLON.Vector3(1.5, 1.5, -1.5)
  rim.intensity = 1.1
  rim.diffuse = new BABYLON.Color3(shade.rim[0], shade.rim[1], shade.rim[2])

  return mesh
}
