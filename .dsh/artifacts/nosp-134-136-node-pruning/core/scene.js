import { CONFIG } from '../config/constants.js'
import { MESH } from '../world/data_groups.js'

// The recorded data is right-handed, Y up (poses.csv up vector 0,1,0), so the scene is right-handed too.
export function createScene(engine, canvas) {
  const scene = new BABYLON.Scene(engine)
  scene.useRightHandedSystem = true
  scene.ambientColor = new BABYLON.Color3(0.3, 0.3, 0.34)

  const c = MESH.rigCentre
  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    CONFIG.camera.closeRadius,
    new BABYLON.Vector3(c[0], c[1], c[2]),
    scene
  )
  camera.fov = (MESH.fovy * Math.PI) / 180 // the recorded views use a 45 degree vertical field of view
  camera.minZ = 0.05
  camera.maxZ = 500
  camera.wheelPrecision = CONFIG.camera.wheelPrecision
  camera.lowerRadiusLimit = 1.2
  camera.upperRadiusLimit = CONFIG.camera.maxRadius
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0.2, 1, 0.3), scene)
  fill.intensity = 0.9
  fill.diffuse = new BABYLON.Color3(1, 1, 1)
  fill.groundColor = new BABYLON.Color3(0.45, 0.47, 0.55)
  fill.specular = new BABYLON.Color3(0, 0, 0)

  return scene
}
