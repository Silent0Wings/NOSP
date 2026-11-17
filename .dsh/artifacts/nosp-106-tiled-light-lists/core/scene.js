import { CONFIG } from '../config/constants.js'

export function createScene(engine) {
  const scene = new BABYLON.Scene(engine)
  scene.clearColor = BABYLON.Color4.FromHexString(CONFIG.clearColor + 'ff')
  scene.ambientColor = new BABYLON.Color3(0.18, 0.19, 0.23)
  scene.fogMode = BABYLON.Scene.FOGMODE_EXP2
  scene.fogColor = BABYLON.Color3.FromHexString(CONFIG.fogColor)
  scene.fogDensity = 0.035

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    CONFIG.camera.radius,
    new BABYLON.Vector3(0, 0.05, 0),
    scene
  )
  camera.wheelPrecision = CONFIG.camera.wheelPrecision
  camera.lowerRadiusLimit = 1.4
  camera.upperRadiusLimit = 7
  camera.panningSensibility = 900
  camera.attachControl(engine.getRenderingCanvas(), true)

  return scene
}

export function disposeScene(scene, engine) {
  if (scene) scene.dispose()
  if (engine) engine.dispose()
}
