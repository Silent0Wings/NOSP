import { CONFIG, WINNER_COLORS } from '../config/constants.js'
import { POSE_DIRS } from '../config/poses.js'
import { WINNERS } from '../config/winners.js'

// Draws the recorded camera directions (6000 poses from 01_poses/poses.csv) as points on a sphere
// around the bunny. Positions are real pose directions scaled to CONFIG.poseRadius. Each point is
// coloured by the measured winner of that recorded view (config/winners.js, WINNERS).
export function buildPoseCloud(scene) {
  const n = POSE_DIRS.length
  const positions = new Float32Array(n * 3)
  const colors = new Float32Array(n * 4)
  const indices = new Uint32Array(n)
  const r = CONFIG.poseRadius
  for (let i = 0; i < n; i++) {
    positions[i * 3] = POSE_DIRS[i][0] * r
    positions[i * 3 + 1] = POSE_DIRS[i][1] * r + 0.05
    positions[i * 3 + 2] = POSE_DIRS[i][2] * r
    const c = BABYLON.Color3.FromHexString(WINNER_COLORS[WINNERS[i]] || '#ffffff')
    colors[i * 4] = c.r
    colors[i * 4 + 1] = c.g
    colors[i * 4 + 2] = c.b
    colors[i * 4 + 3] = 1
    indices[i] = i
  }
  const mesh = new BABYLON.Mesh('poseCloud', scene)
  const data = new BABYLON.VertexData()
  data.positions = positions
  data.colors = colors
  data.indices = indices
  data.applyToMesh(mesh, false)
  const material = new BABYLON.StandardMaterial('poseCloudMat', scene)
  material.pointsCloud = true
  material.pointSize = 3
  material.disableLighting = true
  material.useVertexColor = true
  material.emissiveColor = new BABYLON.Color3(1, 1, 1)
  material.diffuseColor = new BABYLON.Color3(0, 0, 0)
  mesh.material = material
  mesh.isPickable = false
  return mesh
}

// A small marker sphere, used for the camera direction and for the nearest recorded pose.
export function buildMarker(scene, name, hex) {
  const sphere = BABYLON.MeshBuilder.CreateSphere(name, { diameter: 0.07, segments: 12 }, scene)
  const material = new BABYLON.StandardMaterial(name + 'Mat', scene)
  material.emissiveColor = BABYLON.Color3.FromHexString(hex)
  material.disableLighting = true
  sphere.material = material
  sphere.isPickable = false
  return sphere
}

export function placeMarker(marker, dir) {
  const r = CONFIG.poseRadius
  marker.position.x = dir[0] * r
  marker.position.y = dir[1] * r + 0.05
  marker.position.z = dir[2] * r
}
