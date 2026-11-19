// Camera, lights and ground of the demo. The camera orbits the hill; drag to look around.
// The camera's angles are read by the caches each frame, so a drag counts the same as the automatic orbit.
export function createScene(engine, canvas, target, camera0) {
  const scene = new BABYLON.Scene(engine)

  const camera = new BABYLON.ArcRotateCamera(
    'camera',
    camera0.alpha,
    camera0.beta,
    camera0.radius,
    new BABYLON.Vector3(target[0], target[1], target[2]),
    scene
  )
  camera.fov = camera0.fov
  camera.minZ = 0.05
  camera.maxZ = 200
  camera.lowerRadiusLimit = 9
  camera.upperRadiusLimit = 26
  camera.lowerBetaLimit = 0.15
  camera.upperBetaLimit = Math.PI / 2 - 0.05
  camera.wheelDeltaPercentage = 0.02
  camera.pinchDeltaPercentage = 0.02
  camera.panningSensibility = 0
  camera.attachControl(canvas, true)

  const fill = new BABYLON.HemisphericLight('fill', new BABYLON.Vector3(0, 1, 0), scene)
  fill.intensity = 0.9
  const sun = new BABYLON.DirectionalLight('sun', new BABYLON.Vector3(-0.4, -1, -0.3), scene)
  sun.intensity = 0.5

  return { scene, camera }
}
