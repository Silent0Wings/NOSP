import { CONFIG } from '../config/constants.js'

// The bunny mesh sits 0.02 above the origin (world/bunny.js), so every drawn box and plane uses this lift.
export const LIFT = 0.02

export function liftBounds(b) {
  return { min: [b.min[0], b.min[1] + LIFT, b.min[2]], max: [b.max[0], b.max[1] + LIFT, b.max[2]] }
}

export function groundGrid(scene) {
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 4, height: 4 }, scene)
  ground.position.y = CONFIG.groundY
  const mat = new BABYLON.StandardMaterial('groundMat', scene)
  mat.diffuseColor = new BABYLON.Color3(0.055, 0.06, 0.08)
  mat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = mat
  ground.isPickable = false

  const lines = []
  for (let i = -4; i <= 4; i++) {
    const v = i * 0.5
    lines.push([new BABYLON.Vector3(v, 0, -2), new BABYLON.Vector3(v, 0, 2)])
    lines.push([new BABYLON.Vector3(-2, 0, v), new BABYLON.Vector3(2, 0, v)])
  }
  const grid = BABYLON.MeshBuilder.CreateLineSystem('grid', { lines, updatable: false }, scene)
  grid.color = new BABYLON.Color3(0.16, 0.18, 0.24)
  grid.position.y = CONFIG.groundY + 0.002
  grid.isPickable = false
  return [ground, grid]
}

// Wire box around the mesh bounds, so the planes sit inside a visible volume.
export function boxWire(scene, b) {
  const ext = [0, 1, 2].map((k) => b.max[k] - b.min[k])
  const box = BABYLON.MeshBuilder.CreateBox('bbox', { width: ext[0], height: ext[1], depth: ext[2] }, scene)
  box.position = new BABYLON.Vector3(
    (b.min[0] + b.max[0]) / 2,
    (b.min[1] + b.max[1]) / 2,
    (b.min[2] + b.max[2]) / 2
  )
  const mat = new BABYLON.StandardMaterial('bboxMat', scene)
  mat.wireframe = true
  mat.diffuseColor = BABYLON.Color3.Black()
  mat.emissiveColor = new BABYLON.Color3(0.5, 0.7, 1)
  mat.disableLighting = true
  box.material = mat
  box.isPickable = false
  return box
}

// The two child boxes of a split: low side (min..plane) and high side (plane..max).
export function childBounds(b, axis, plane) {
  const low = { min: b.min.slice(), max: b.max.slice() }
  low.max[axis] = plane
  const high = { min: b.min.slice(), max: b.max.slice() }
  high.min[axis] = plane
  return { low, high }
}

// A translucent solid box over one cell.
export function solidBox(scene, name, b, hex) {
  const ext = [0, 1, 2].map((k) => Math.max(1e-4, b.max[k] - b.min[k]))
  const box = BABYLON.MeshBuilder.CreateBox(name, { width: ext[0], height: ext[1], depth: ext[2] }, scene)
  box.position = new BABYLON.Vector3(
    (b.min[0] + b.max[0]) / 2,
    (b.min[1] + b.max[1]) / 2,
    (b.min[2] + b.max[2]) / 2
  )
  const mat = new BABYLON.StandardMaterial(name + 'Mat', scene)
  mat.emissiveColor = BABYLON.Color3.FromHexString(hex)
  mat.diffuseColor = BABYLON.Color3.Black()
  mat.alpha = 0.16
  mat.disableLighting = true
  mat.backFaceCulling = false
  box.material = mat
  box.isPickable = false
  return box
}

// A translucent plane across one axis at `value` (a world coordinate), sized to the bounds.
export function planeMesh(scene, name, hex, b, axis, value) {
  const ext = [0, 1, 2].map((k) => b.max[k] - b.min[k])
  const center = [0, 1, 2].map((k) => (b.max[k] + b.min[k]) / 2)
  const margin = 1.08
  let w
  let h
  let rotX = 0
  let rotY = 0
  if (axis === 0) {
    w = ext[2] * margin
    h = ext[1] * margin
    rotY = Math.PI / 2
  } else if (axis === 1) {
    w = ext[0] * margin
    h = ext[2] * margin
    rotX = Math.PI / 2
  } else {
    w = ext[0] * margin
    h = ext[1] * margin
  }
  const mesh = BABYLON.MeshBuilder.CreatePlane(name, { width: w, height: h, sideOrientation: BABYLON.Mesh.DOUBLESIDE }, scene)
  const pos = center.slice()
  pos[axis] = value
  mesh.position = new BABYLON.Vector3(pos[0], pos[1], pos[2])
  mesh.rotation = new BABYLON.Vector3(rotX, rotY, 0)
  const mat = new BABYLON.StandardMaterial(name + 'Mat', scene)
  mat.emissiveColor = BABYLON.Color3.FromHexString(hex)
  mat.diffuseColor = BABYLON.Color3.Black()
  mat.alpha = 0.32
  mat.disableLighting = true
  mat.backFaceCulling = false
  mesh.material = mat
  mesh.isPickable = false
  return mesh
}
