import { CONFIG } from '../config/constants.js'

export function groundGrid(scene) {
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 4, height: 4 }, scene)
  ground.position.y = CONFIG.groundY
  const mat = new BABYLON.StandardMaterial('groundMat', scene)
  mat.diffuseColor = new BABYLON.Color3(0.055, 0.06, 0.08)
  mat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = mat
  ground.isPickable = false
  const lines = BABYLON.MeshBuilder.CreateLineSystem('grid', { lines: buildGridLines(), updatable: false }, scene)
  lines.color = new BABYLON.Color3(0.16, 0.18, 0.24)
  lines.position.y = CONFIG.groundY + 0.002
  lines.isPickable = false
  return [ground, lines]
}

function buildGridLines() {
  const out = []
  const half = 2
  for (let i = -4; i <= 4; i++) {
    const p = (i / 4) * half
    out.push([new BABYLON.Vector3(-half, 0, p), new BABYLON.Vector3(half, 0, p)])
    out.push([new BABYLON.Vector3(p, 0, -half), new BABYLON.Vector3(p, 0, half)])
  }
  return out
}
