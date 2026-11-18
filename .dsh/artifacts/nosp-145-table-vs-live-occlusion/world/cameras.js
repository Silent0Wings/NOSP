import { CONFIG } from '../config/constants.js'

// The run's camera as a marker (ball and sight line) plus one dot per recorded direction. The dots of the camera
// region in use are lit. All of it is drawn close to the mesh for display; the real cameras are farther away.
export function buildCameraMarker(scene, table, target) {
  const centre = new BABYLON.Vector3(target[0], target[1], target[2])
  const at = (d, r) => centre.add(new BABYLON.Vector3(d[0], d[1], d[2]).scale(r))

  const dots = table.dirs.map((d, i) => {
    const dot = BABYLON.MeshBuilder.CreateSphere('dir_' + i, { diameter: 0.07, segments: 8 }, scene)
    dot.position = at(d, CONFIG.markerRadius)
    const mat = new BABYLON.StandardMaterial('dirmat_' + i, scene)
    mat.disableLighting = true
    dot.material = mat
    return { dot, mat }
  })

  const ball = BABYLON.MeshBuilder.CreateSphere('run_camera', { diameter: 0.16, segments: 12 }, scene)
  ball.isPickable = false
  const ballMat = new BABYLON.StandardMaterial('run_camera_mat', scene)
  ballMat.disableLighting = true
  ball.material = ballMat
  let line = BABYLON.MeshBuilder.CreateLines(
    'run_camera_line',
    { points: [at([0, 1, 0], 1.1), at([0, 1, 0], CONFIG.markerRadius)], updatable: true },
    scene
  )
  line.isPickable = false

  let pal = { dot: '#4d5567', dotOn: '#58d68d', marker: '#ffe66b' }
  let row = -1

  function paint() {
    for (let i = 0; i < dots.length; i++) {
      const on = table.rowOf[i] === row
      dots[i].mat.emissiveColor = BABYLON.Color3.FromHexString(on ? pal.dotOn : pal.dot)
      dots[i].dot.scaling.setAll(on ? 1.8 : 1)
    }
    const c = BABYLON.Color3.FromHexString(pal.marker)
    ballMat.emissiveColor = c
    line.color = c
  }

  // d = unit vector from the mesh centre to the run's camera.
  function setDirection(d) {
    ball.position = at(d, CONFIG.markerRadius)
    line = BABYLON.MeshBuilder.CreateLines(
      'run_camera_line',
      { points: [at(d, 1.1), at(d, CONFIG.markerRadius)], instance: line },
      scene
    )
  }

  function setRow(r) {
    if (r === row) return
    row = r
    paint()
  }

  function setVisible(on) {
    for (const d of dots) d.dot.setEnabled(on)
    ball.setEnabled(on)
    line.setEnabled(on)
  }

  function setTheme(p) {
    pal = p
    paint()
  }

  // Index of the recorded direction of a picked dot mesh, or -1.
  function dirOf(mesh) {
    return dots.findIndex((x) => x.dot === mesh)
  }

  return { setDirection, setRow, setVisible, setTheme, dirOf }
}
