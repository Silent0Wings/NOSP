import { CONFIG } from '../config/constants.js'

// Cells are coloured by the side of the last split they fall on: blue faces the camera, amber is
// the far half. Planes (the splits) are orange.
const NEAR_COLOR = '#7fb2ff'
const FAR_COLOR = '#ffd479'
const SPLIT_COLOR = '#ff7a59'
// Opacity of the far-half cells in the Decision stage.
const FAR_DIM = 0.25
// The bunny mesh sits 0.02 above the origin (see world/bunny.js), so the overlay does too.
const BUNNY_Y = 0.02

// Draws the recursive split as geometry: the cells at the chosen depth, and the plane of every split
// above them. Illustration only; see systems/recursion.js.
export function createSplitTree(scene) {
  const root = new BABYLON.TransformNode('splitTree', scene)
  const meshes = []
  const materials = new Map()
  let farDim = false

  function materialFor(hex, alpha) {
    const key = hex + ':' + alpha
    if (!materials.has(key)) {
      const mat = new BABYLON.StandardMaterial('splitMat' + materials.size, scene)
      mat.emissiveColor = BABYLON.Color3.FromHexString(hex)
      mat.diffuseColor = BABYLON.Color3.Black()
      mat.alpha = alpha
      mat.disableLighting = true
      mat.backFaceCulling = false
      materials.set(key, mat)
    }
    return materials.get(key)
  }

  function addCell(item, index) {
    const b = item.bounds
    const w = Math.max(1e-4, b.max[0] - b.min[0])
    const h = Math.max(1e-4, b.max[1] - b.min[1])
    const d = Math.max(1e-4, b.max[2] - b.min[2])
    const box = BABYLON.MeshBuilder.CreateBox('cell', { width: w, height: h, depth: d }, scene)
    const hex = item.side === 'near' ? NEAR_COLOR : FAR_COLOR
    box.position = new BABYLON.Vector3(
      (b.max[0] + b.min[0]) / 2,
      (b.max[1] + b.min[1]) / 2 + BUNNY_Y,
      (b.max[2] + b.min[2]) / 2
    )
    box.material = materialFor(hex, 0.1)
    box.enableEdgesRendering()
    box.edgesWidth = 2
    box.edgesColor = BABYLON.Color4.FromHexString(hex + 'ff')
    box.isPickable = true
    box.metadata = { bounds: b, side: item.side, index }
    box.visibility = farDim && item.side === 'far' ? FAR_DIM : 1
    box.parent = root
    meshes.push(box)
  }

  function addPlane(node) {
    const b = node.bounds
    const ext = [0, 1, 2].map((i) => b.max[i] - b.min[i])
    const ctr = [0, 1, 2].map((i) => (b.max[i] + b.min[i]) / 2)
    const ax = node.axis
    const plane = BABYLON.MeshBuilder.CreatePlane('splitPlane', { size: 1, sideOrientation: BABYLON.Mesh.DOUBLESIDE }, scene)
    let width
    let height
    if (ax === 0) {
      width = ext[2]
      height = ext[1]
      plane.rotation.y = Math.PI / 2
    } else if (ax === 1) {
      width = ext[0]
      height = ext[2]
      plane.rotation.x = Math.PI / 2
    } else {
      width = ext[0]
      height = ext[1]
    }
    plane.scaling = new BABYLON.Vector3(width, height, 1)
    const pos = ctr.slice()
    pos[ax] = node.plane
    pos[1] += BUNNY_Y
    plane.position = new BABYLON.Vector3(pos[0], pos[1], pos[2])
    plane.material = materialFor(SPLIT_COLOR, 0.2)
    plane.isPickable = false
    plane.parent = root
    meshes.push(plane)
  }

  function clear() {
    for (const m of meshes) m.dispose()
    meshes.length = 0
  }

  // levels: array of levels, each an array of { bounds, axis, plane }. cells: { bounds, side }[].
  function show(levels, cells) {
    clear()
    for (const nodes of levels) {
      for (const node of nodes) addPlane(node)
    }
    cells.forEach((cell, i) => addCell(cell, i))
  }

  function setVisible(on) {
    root.setEnabled(on)
  }

  // Dims the far-half cells (Decision stage). Cells drawn later follow the same flag.
  function setFarDim(on) {
    farDim = on
    for (const m of meshes) {
      if (m.metadata && m.metadata.side) m.visibility = on && m.metadata.side === 'far' ? FAR_DIM : 1
    }
  }

  function dispose() {
    clear()
    for (const m of materials.values()) m.dispose()
    materials.clear()
    root.dispose()
  }

  return { show, clear, setVisible, setFarDim, dispose, root }
}

export function groundGrid(scene) {
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 4, height: 4 }, scene)
  ground.position.y = CONFIG.groundY
  const mat = new BABYLON.StandardMaterial('groundMat', scene)
  mat.diffuseColor = new BABYLON.Color3(0.055, 0.06, 0.08)
  mat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = mat
  ground.receiveShadows = false
  const lines = BABYLON.MeshBuilder.CreateLineSystem('grid', { lines: buildGridLines(), updatable: false }, scene)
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
