import { CONFIG } from '../config/constants.js'

// One dot per recorded camera direction (36 held-out directions; each has 3 recorded distances). The dots are drawn
// close to the mesh for display; the real cameras are 7.9 to 31.8 mesh units away along the same line.
export function buildCameraDots(scene, views, target) {
  const centre = new BABYLON.Vector3(target[0], target[1], target[2])
  const seen = new Set()
  const dots = []
  views.forEach((v) => {
    if (seen.has(v.dir)) return
    seen.add(v.dir)
    const dir = new BABYLON.Vector3(v.pos[0], v.pos[1], v.pos[2]).subtract(centre).normalize()
    const dot = BABYLON.MeshBuilder.CreateSphere('dir_' + v.dir, { diameter: 0.07, segments: 8 }, scene)
    dot.position = centre.add(dir.scale(CONFIG.dotRadius))
    const mat = new BABYLON.StandardMaterial('dirmat_' + v.dir, scene)
    mat.disableLighting = true
    dot.material = mat
    dots.push({ dot, mat, dir: v.dir, unit: dir })
  })

  let line = null
  let current = -1
  let pal = { dot: '#6b7488', dotOn: '#7fb2ff' }
  let visible = true

  function paint() {
    for (const d of dots) {
      const on = d.dir === current
      d.mat.emissiveColor = BABYLON.Color3.FromHexString(on ? pal.dotOn : pal.dot)
      d.dot.scaling.setAll(on ? 1.9 : 1)
    }
    if (line) line.color = BABYLON.Color3.FromHexString(pal.dotOn)
  }

  function setCurrent(dirId) {
    current = dirId
    const d = dots.find((x) => x.dir === dirId)
    if (line) line.dispose()
    line = null
    if (d) {
      line = BABYLON.MeshBuilder.CreateLines(
        'dir_line',
        { points: [centre.add(d.unit.scale(1.15)), centre.add(d.unit.scale(CONFIG.dotRadius))] },
        scene
      )
      line.isPickable = false
      line.setEnabled(visible)
    }
    paint()
  }

  function setVisible(on) {
    visible = on
    for (const d of dots) d.dot.setEnabled(on)
    if (line) line.setEnabled(on)
  }

  function setTheme(p) {
    pal = p
    paint()
  }

  // Direction id of a picked dot mesh, or -1.
  function dirOf(mesh) {
    const d = dots.find((x) => x.dot === mesh)
    return d ? d.dir : -1
  }

  return { setCurrent, setVisible, setTheme, dirOf, count: dots.length }
}
