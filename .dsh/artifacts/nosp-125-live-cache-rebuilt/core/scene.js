import { CONFIG } from '../config/constants.js'

// One orbit camera around `centre`. `extent` is the scene radius (the farthest recorded camera), `meshRadius` the bunny's.
export function createScene(engine, canvas, centre, extent, meshRadius) {
  const scene = new BABYLON.Scene(engine)
  scene.ambientColor = new BABYLON.Color3(0.18, 0.19, 0.23)

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    extent * 1.7,
    new BABYLON.Vector3(centre[0], centre[1], centre[2]),
    scene
  )
  camera.minZ = meshRadius * 0.05
  camera.maxZ = extent * 30
  camera.wheelDeltaPercentage = 0.02
  camera.lowerRadiusLimit = meshRadius * 1.3
  camera.upperRadiusLimit = extent * 5
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const key = new BABYLON.DirectionalLight('key', new BABYLON.Vector3(-0.35, -1, -0.45), scene)
  key.intensity = 0.9
  key.diffuse = new BABYLON.Color3(0.95, 0.96, 1)
  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.55
  fill.diffuse = new BABYLON.Color3(0.6, 0.64, 0.74)
  fill.groundColor = new BABYLON.Color3(0.16, 0.17, 0.2)

  return { scene, camera }
}
