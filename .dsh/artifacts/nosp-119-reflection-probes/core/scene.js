import { CONFIG } from '../config/constants.js'

export function createScene(engine, canvas) {
  const scene = new BABYLON.Scene(engine)
  scene.clearColor = BABYLON.Color4.FromHexString(CONFIG.clearColor + 'ff')
  scene.ambientColor = new BABYLON.Color3(0.18, 0.19, 0.23)

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    CONFIG.camera.radius,
    new BABYLON.Vector3(0, 0.05, 0),
    scene
  )
  camera.wheelPrecision = CONFIG.camera.wheelPrecision
  camera.lowerRadiusLimit = 1.1
  camera.upperRadiusLimit = 6
  camera.panningSensibility = 900
  camera.attachControl(canvas, true)

  const key = new BABYLON.DirectionalLight('key', new BABYLON.Vector3(-0.35, -1, -0.45), scene)
  key.intensity = 0.9
  key.diffuse = new BABYLON.Color3(0.95, 0.96, 1)
  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.5
  fill.diffuse = new BABYLON.Color3(0.55, 0.6, 0.72)
  fill.groundColor = new BABYLON.Color3(0.08, 0.09, 0.12)

  return scene
}
