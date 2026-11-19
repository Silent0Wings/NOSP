import { CONFIG } from '../config/constants.js'

// The overview camera: drag to look around the scene. It does not move the view the tiles are cut from; that is
// set by the Turn and Tilt sliders.
export function createScene(engine, canvas) {
  const scene = new BABYLON.Scene(engine)

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    CONFIG.camera.alpha,
    CONFIG.camera.beta,
    CONFIG.camera.radius,
    new BABYLON.Vector3(0, 2, 0),
    scene
  )
  camera.fov = CONFIG.camera.fov
  camera.minZ = 0.1
  camera.maxZ = 300
  camera.lowerRadiusLimit = 20
  camera.upperRadiusLimit = 100
  camera.lowerBetaLimit = 0.1
  camera.upperBetaLimit = Math.PI / 2 - 0.05
  camera.wheelDeltaPercentage = 0.02
  camera.pinchDeltaPercentage = 0.02
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.9

  return scene
}
