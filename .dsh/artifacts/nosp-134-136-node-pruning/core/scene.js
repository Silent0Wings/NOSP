import { CONFIG } from '../config/constants.js'
import { MESH } from '../world/data_groups.js'

// The recorded data is right-handed, Y up (poses.csv up vector 0,1,0), so the scene is right-handed too.
export function createScene(engine, canvas) {
  const scene = new BABYLON.Scene(engine)
  scene.useRightHandedSystem = true
  scene.ambientColor = new BABYLON.Color3(0.3, 0.3, 0.34)

  const k = CONFIG.camera
  const c = MESH.rigCentre
  const centre = new BABYLON.Vector3(c[0], c[1], c[2])
  const camera = new BABYLON.ArcRotateCamera('camera', 1, 0.6, k.shellRadius[0], centre.clone(), scene)
  camera.fov = k.fov
  camera.minZ = 0.05
  camera.maxZ = 200
  camera.lowerRadiusLimit = k.minRadius
  camera.upperRadiusLimit = k.maxRadius
  camera.lowerBetaLimit = k.minBeta
  camera.upperBetaLimit = k.maxBeta
  camera.wheelDeltaPercentage = k.wheelDeltaPercentage
  camera.pinchDeltaPercentage = k.wheelDeltaPercentage
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)
  camera.inputs.removeByType('ArcRotateCameraKeyboardMoveInput') // the arrow keys step the tour instead
  const d = new BABYLON.Vector3(k.startDir[0], k.startDir[1], k.startDir[2]).normalize()
  camera.setPosition(centre.add(d.scale(k.shellRadius[0])))

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0.2, 1, 0.3), scene)
  fill.intensity = 0.9
  fill.diffuse = new BABYLON.Color3(1, 1, 1)
  fill.groundColor = new BABYLON.Color3(0.45, 0.47, 0.55)
  fill.specular = new BABYLON.Color3(0, 0, 0)

  return scene
}
