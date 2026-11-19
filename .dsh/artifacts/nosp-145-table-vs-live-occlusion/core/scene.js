import { CONFIG } from '../config/constants.js'

// The recorded data is right-handed (OpenGL, y up, counter-clockwise front faces), so the scene is too.
export function createScene(engine, canvas, target) {
  const scene = new BABYLON.Scene(engine)
  scene.useRightHandedSystem = true
  scene.ambientColor = new BABYLON.Color3(0.2, 0.21, 0.25)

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
  camera.lowerRadiusLimit = 1.2
  camera.upperRadiusLimit = 40
  camera.wheelDeltaPercentage = 0.02
  camera.pinchDeltaPercentage = 0.02
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  // The key light follows the camera a little, so the side you look at is never black.
  const key = new BABYLON.DirectionalLight('key', new BABYLON.Vector3(-0.35, -1, -0.45), scene)
  key.intensity = 0.75
  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.65
  fill.groundColor = new BABYLON.Color3(0.25, 0.26, 0.3)
  scene.onBeforeRenderObservable.add(() => {
    const d = camera.target.subtract(camera.position).normalize()
    key.direction.set(d.x - 0.25, d.y - 0.45, d.z - 0.15)
  })

  return scene
}
