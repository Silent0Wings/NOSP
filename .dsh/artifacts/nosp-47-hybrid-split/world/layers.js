import { CONFIG } from '../config/constants.js'
import { localSplit, extents, centre } from '../systems/splits.js'

// Scene colours per theme. The page's CSS tokens switch on the same data-theme attribute.
export const SCENE_THEMES = {
  dark: { clear: '#0b0c10', grid: '#293040', ground: '#0e0f14' },
  light: { clear: '#e9edf5', grid: '#b9c1d1', ground: '#d9dee9' }
}

// Scene layers: the one fixed root plane (recorded axis and t), the two root cells, and in local
// mode a below-root cut inside each cell (illustration). The cell alpha follows the share of the
// bunny's triangles on that side, computed from the mesh.
export function createLayers(scene) {
  const root = new BABYLON.TransformNode('splitLayers', scene)
  const meshes = []
  const materials = new Map()

  function materialFor(hex, alpha) {
    const key = hex + ':' + alpha
    if (!materials.has(key)) {
      const mat = new BABYLON.StandardMaterial('mat' + materials.size, scene)
      mat.emissiveColor = BABYLON.Color3.FromHexString(hex)
      mat.diffuseColor = BABYLON.Color3.Black()
      mat.specularColor = BABYLON.Color3.Black()
      mat.disableLighting = true
      mat.alpha = alpha
      mat.backFaceCulling = false
      materials.set(key, mat)
    }
    return materials.get(key)
  }

  function wireBox(box, hex, alpha, side) {
    const ext = extents(box).map((e) => Math.max(1e-4, e))
    const c = centre(box)
    const mesh = BABYLON.MeshBuilder.CreateBox('cell', { width: ext[0], height: ext[1], depth: ext[2] }, scene)
    mesh.position = new BABYLON.Vector3(c[0], c[1], c[2])
    mesh.material = materialFor(hex, alpha)
    mesh.enableEdgesRendering()
    mesh.edgesWidth = 2.0
    mesh.edgesColor = BABYLON.Color4.FromHexString(hex + 'ff')
    // Cells can be clicked to show their numbers in the readout; the planes cannot.
    mesh.isPickable = true
    mesh.metadata = { side }
    mesh.parent = root
    meshes.push(mesh)
  }

  // A plane that cuts `box` at `plane` on `axis`, spanning the box on the other two axes.
  function planeOn(axis, plane, box, hex, alpha) {
    const ext = extents(box)
    const c = centre(box)
    let width
    let height
    let pos
    const rot = [0, 0, 0]
    if (axis === 0) {
      width = ext[2]
      height = ext[1]
      pos = [plane, c[1], c[2]]
      rot[1] = Math.PI / 2
    } else if (axis === 1) {
      width = ext[0]
      height = ext[2]
      pos = [c[0], plane, c[2]]
      rot[0] = Math.PI / 2
    } else {
      width = ext[0]
      height = ext[1]
      pos = [c[0], c[1], plane]
    }
    const mesh = BABYLON.MeshBuilder.CreatePlane(
      'cut',
      { width: Math.max(1e-4, width), height: Math.max(1e-4, height), sideOrientation: BABYLON.Mesh.DOUBLESIDE },
      scene
    )
    mesh.position = new BABYLON.Vector3(pos[0], pos[1], pos[2])
    mesh.rotation = new BABYLON.Vector3(rot[0], rot[1], rot[2])
    mesh.material = materialFor(hex, alpha)
    mesh.isPickable = false
    mesh.parent = root
    meshes.push(mesh)
  }

  function clear() {
    for (const m of meshes) m.dispose()
    meshes.length = 0
  }

  // mode: 'global' shows the fixed root cut; 'local' adds a below-root cut in each cell: the network's (liveCuts) or, without them, the stand-in.
  // showCells: when false, only the root plane is drawn.
  // shares: { low, high } fractions of the bunny's triangles on each side of the root plane.
  function show({ mode, showCells, rootSplit, viewDir, shares, liveCuts }) {
    clear()
    planeOn(rootSplit.axis, rootSplit.plane, rootSplit.bounds, CONFIG.colors.global, mode === 'global' ? 0.3 : 0.14)
    if (!showCells) return
    wireBox(rootSplit.low, CONFIG.colors.near, 0.06 + 0.34 * shares.low, 'low')
    wireBox(rootSplit.high, CONFIG.colors.far, 0.06 + 0.34 * shares.high, 'high')
    if (mode === 'local' && liveCuts) {
      // The real network's cuts, each inside the box of its node (the walker's tight box).
      for (const cut of liveCuts) if (cut.axis >= 0) planeOn(cut.axis, cut.plane, cut.box, CONFIG.colors.local, 0.34)
    } else if (mode === 'local') {
      for (const child of [rootSplit.low, rootSplit.high]) {
        const cut = localSplit(child, viewDir)
        planeOn(cut.axis, cut.plane, child, CONFIG.colors.local, 0.34)
      }
    }
  }

  function dispose() {
    clear()
    for (const m of materials.values()) m.dispose()
    materials.clear()
    root.dispose()
  }

  return { show, clear, dispose }
}

// Floor grid, as in the example scene. Returns [ground, lines].
export function groundGrid(scene) {
  const ground = BABYLON.MeshBuilder.CreateGround('ground', { width: 4, height: 4 }, scene)
  ground.position.y = CONFIG.groundY
  const mat = new BABYLON.StandardMaterial('groundMat', scene)
  mat.diffuseColor = new BABYLON.Color3(0.055, 0.06, 0.08)
  mat.specularColor = new BABYLON.Color3(0, 0, 0)
  ground.material = mat
  const half = 2
  const out = []
  for (let i = -4; i <= 4; i++) {
    const p = (i / 4) * half
    out.push([new BABYLON.Vector3(-half, 0, p), new BABYLON.Vector3(half, 0, p)])
    out.push([new BABYLON.Vector3(p, 0, -half), new BABYLON.Vector3(p, 0, half)])
  }
  const lines = BABYLON.MeshBuilder.CreateLineSystem('grid', { lines: out, updatable: false }, scene)
  lines.color = new BABYLON.Color3(0.16, 0.18, 0.24)
  lines.position.y = CONFIG.groundY + 0.002
  lines.isPickable = false
  return [ground, lines]
}

// Re-colour the scene for the theme: clear colour, fog, floor and grid.
export function applyTheme(scene, ground, theme) {
  const t = SCENE_THEMES[theme] || SCENE_THEMES.dark
  scene.clearColor = BABYLON.Color4.FromHexString(t.clear + 'ff')
  scene.fogColor = BABYLON.Color3.FromHexString(t.clear)
  if (ground[0].material) ground[0].material.diffuseColor = BABYLON.Color3.FromHexString(t.ground)
  ground[1].color = BABYLON.Color3.FromHexString(t.grid)
}
