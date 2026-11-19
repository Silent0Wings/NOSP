import { CONFIG } from '../config/constants.js'

// Camera and lights of the demo. Orbit by dragging; the light is a plain marker, not a real shadow source.
export function createScene(engine, canvas, target) {
  const scene = new BABYLON.Scene(engine)

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    CONFIG.camera.radius,
    new BABYLON.Vector3(target[0], target[1], target[2]),
    scene
  )
  camera.fov = CONFIG.camera.fov
  camera.minZ = 0.05
  camera.maxZ = 200
  camera.lowerRadiusLimit = 8
  camera.upperRadiusLimit = 56
  camera.lowerBetaLimit = 0.05
  camera.upperBetaLimit = Math.PI / 2 - 0.05
  camera.wheelDeltaPercentage = 0.02
  camera.pinchDeltaPercentage = 0.02
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.9
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, -0.3), scene)
  sun.intensity = 0.5

  return scene
}
