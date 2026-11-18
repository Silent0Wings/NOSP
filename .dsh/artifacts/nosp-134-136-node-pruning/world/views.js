import { CONFIG, palette } from '../config/constants.js'
import { MESH } from './data_groups.js'
import { VIEWS } from './data_views.js'

// The 108 recorded held-out camera positions (36 directions on 3 distance shells), one small sphere each.
// Colour = how many groups the chosen network removes from that camera (recorded mask). Click one to select it.
export function buildViewDots(scene) {
  const mats = {}
  for (const key of Object.keys(CONFIG.dots)) {
    const m = new BABYLON.StandardMaterial('dot_' + key, scene)
    m.disableLighting = true
    m.emissiveColor = BABYLON.Color3.FromHexString(CONFIG.dots[key])
    mats[key] = m
  }
  const dots = VIEWS.map((v, i) => {
    // Size grows with the distance so that the three shells look alike from the centre.
    const s = BABYLON.MeshBuilder.CreateSphere('view_' + i, { diameter: 0.045 * v.dist, segments: 8 }, scene)
    s.position.set(v.pos[0], v.pos[1], v.pos[2])
    s.metadata = { viewIndex: i }
    s.material = mats.none
    return s
  })

  const centre = new BABYLON.Vector3(MESH.rigCentre[0], MESH.rigCentre[1], MESH.rigCentre[2])
  let line = null
  let lineColor = BABYLON.Color3.FromHexString(palette('dark').line)

  function bucket(n) {
    if (n === 0) return 'none'
    if (n < 10) return 'few'
    if (n < 100) return 'some'
    return 'many'
  }

  function update(counts, selected) {
    dots.forEach((d, i) => {
      d.material = i === selected ? mats.selected : mats[bucket(counts[i])]
      d.scaling.setAll(i === selected ? 1.7 : 1)
    })
    const p = VIEWS[selected].pos
    line = BABYLON.MeshBuilder.CreateLines(
      'viewLine',
      { points: [new BABYLON.Vector3(p[0], p[1], p[2]), centre], instance: line || undefined, updatable: true },
      scene
    )
    line.color = lineColor
    line.isPickable = false
  }

  function setTheme(name) {
    lineColor = BABYLON.Color3.FromHexString(palette(name).line)
    if (line) line.color = lineColor
  }

  function viewOfPick(pickInfo) {
    const mesh = pickInfo && pickInfo.pickedMesh
    return mesh && mesh.metadata && typeof mesh.metadata.viewIndex === 'number' ? mesh.metadata.viewIndex : -1
  }

  return { update, setTheme, viewOfPick }
}
