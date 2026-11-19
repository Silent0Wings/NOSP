import { CONFIG } from './config/constants.js'

const NODE_COLORS = ['#7fb2ff', '#ffd479', '#9ee493', '#ff9eb5', '#c3a6ff', '#7fe3e0']

// Draws the two split levels as coloured wire boxes plus the picked plane, so the pick is
// visible as geometry instead of a sentence.
export function createSplitGizmo(scene) {
  const root = new BABYLON.TransformNode('splitGizmo', scene)
  const meshes = []
  const materials = new Map()

  function materialFor(hex) {
    if (!materials.has(hex)) {
      const mat = new BABYLON.StandardMaterial('gizmo' + hex, scene)
      mat.emissiveColor = BABYLON.Color3.FromHexString(hex)
      mat.diffuseColor = BABYLON.Color3.Black()
      mat.alpha = 0.85
      mat.disableLighting = true
      materials.set(hex, mat)
    }
    return materials.get(hex)
  }

  function makeBox(bounds, colorHex, alpha) {
    const size = [
      Math.max(1e-4, bounds.max[0] - bounds.min[0]),
      Math.max(1e-4, bounds.max[1] - bounds.min[1]),
      Math.max(1e-4, bounds.max[2] - bounds.min[2])
    ]
    const center = [
      (bounds.max[0] + bounds.min[0]) / 2,
      (bounds.max[1] + bounds.min[1]) / 2,
      (bounds.max[2] + bounds.min[2]) / 2
    ]
    const box = BABYLON.MeshBuilder.CreateBox('nodeBox', { width: size[0], height: size[1], depth: size[2] }, scene)
    box.position = new BABYLON.Vector3(center[0], center[1], center[2])
    const mat = materialFor(colorHex).clone('gizmoClone' + Math.random().toString(36).slice(2, 7))
    mat.alpha = alpha
    box.material = mat
    box.enableEdgesRendering()
    box.edgesWidth = 2.4
    box.edgesColor = new BABYLON.Color4(0.85, 0.9, 1, 1)
    box.isPickable = false
    box.parent = root
    meshes.push(box)
    return box
  }

  function clear() {
    for (const m of meshes) m.dispose()
    meshes.length = 0
  }

  // levels: [{ bounds, color, alpha }] for the tree boxes, plane: { axis, plane } or null.
  function show(levels, plane) {
    clear()
    levels.forEach((entry, i) => {
      makeBox(entry.bounds, entry.color || NODE_COLORS[i % NODE_COLORS.length], entry.alpha ?? 0)
    })
    if (plane) {
      const extent = 0.62
      // Back faces are culled deliberately: a double-sided translucent plane renders twice
      // from the same camera, and the two passes composite into an opaque red wall.
      const opts = { size: extent * 2, sideOrientation: BABYLON.Mesh.FRONTSIDE }
      const p = BABYLON.MeshBuilder.CreatePlane('splitPlane', opts, scene)
      if (plane.axis === 0) {
        p.rotation.y = Math.PI / 2
        p.position.x = plane.plane
      } else if (plane.axis === 1) {
        p.rotation.x = Math.PI / 2
        p.position.y = plane.plane
      } else {
        p.position.z = plane.plane
      }
      const mat = materialFor('#ff7a59').clone('planeMat')
      mat.alpha = 0.12
      mat.backFaceCulling = true
      p.material = mat
      p.isPickable = false
      p.parent = root
      meshes.push(p)
    }
  }

  function dispose() {
    clear()
    for (const m of materials.values()) m.dispose()
    materials.clear()
    root.dispose()
  }

  return { show, dispose, root }
}

export function groundGrid(scene) {
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 4, height: 4 }, scene)
  ground.position.y = CONFIG.groundY
  const mat = new BABYLON.StandardMaterial('groundMat', scene)
  mat.diffuseColor = new BABYLON.Color3(0.055, 0.06, 0.08)
  mat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = mat
  ground.receiveShadows = false
  const lines = BABYLON.MeshBuilder.CreateLineSystem(
    'grid',
    {
      lines: buildGridLines(),
      updatable: false
    },
    scene
  )
  lines.color = new BABYLON.Color3(0.16, 0.18, 0.24)
  lines.position.y = CONFIG.groundY + 0.002
  lines.isPickable = false
  return [ground, lines]
}

function buildGridLines() {
  const out = []
  const half = 2
  for (let i = -4; i <= 4; i++) {
    const p = (i / 4) * half
    out.push([new BABYLON.Vector3(-half, 0, p), new BABYLON.Vector3(half, 0, p)])
    out.push([new BABYLON.Vector3(p, 0, -half), new BABYLON.Vector3(p, 0, half)])
  }
  return out
}
