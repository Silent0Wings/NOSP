import { THEMES } from '../config/constants.js'

// ILLUSTRATION. Spatial cells: the ground plane under the bunny split by the nearest recorded probe position
// (a Voronoi partition in x and z, sampled on a grid). The partition is computed here from the probe layout; it is
// not a measured cell map. The highlighted cells are the stand-in rule's pick for the current camera view, and the
// highlight is redrawn only when that pick changes.
const GRID = 40

function hslToRgb(h, s, l) {
  const c = (1 - Math.abs(2 * l - 1)) * s
  const hp = (h % 360) / 60
  const x = c * (1 - Math.abs((hp % 2) - 1))
  let r = 0
  let g = 0
  let b = 0
  if (hp < 1) { r = c; g = x } else if (hp < 2) { r = x; g = c } else if (hp < 3) { g = c; b = x }
  else if (hp < 4) { g = x; b = c } else if (hp < 5) { r = x; b = c } else { r = c; b = x }
  const m = l - c / 2
  return [r + m, g + m, b + m]
}

export function buildCells(scene, positions, bounds) {
  const r = bounds.radius
  const xs = positions.map((p) => p.x)
  const zs = positions.map((p) => p.z)
  const x0 = Math.min(...xs, bounds.min[0]) - 0.4 * r
  const x1 = Math.max(...xs, bounds.max[0]) + 0.4 * r
  const z0 = Math.min(...zs, bounds.min[2]) - 0.4 * r
  const z1 = Math.max(...zs, bounds.max[2]) + 0.4 * r
  const y = bounds.min[1] - 0.02 * r
  const n = positions.length
  const palette = positions.map((_, i) => hslToRgb((i * 360) / n, 0.6, 0.6))

  const cellCount = GRID * GRID
  const owner = new Array(cellCount)
  const counts = new Array(n).fill(0)
  const pos = new Float32Array(cellCount * 4 * 3)
  const nrm = new Float32Array(cellCount * 4 * 3)
  const idx = []
  const col = new Float32Array(cellCount * 4 * 4)

  for (let j = 0; j < GRID; j++) {
    for (let i = 0; i < GRID; i++) {
      const ax = x0 + ((x1 - x0) * i) / GRID
      const bx = x0 + ((x1 - x0) * (i + 1)) / GRID
      const az = z0 + ((z1 - z0) * j) / GRID
      const bz = z0 + ((z1 - z0) * (j + 1)) / GRID
      const cx = (ax + bx) / 2
      const cz = (az + bz) / 2
      let best = 0
      let bestD = Infinity
      for (let p = 0; p < n; p++) {
        const dx = cx - positions[p].x
        const dz = cz - positions[p].z
        const d = dx * dx + dz * dz
        if (d < bestD) { bestD = d; best = p }
      }
      const cell = j * GRID + i
      owner[cell] = best
      counts[best] += 1
      const v0 = cell * 4
      const corners = [[ax, az], [bx, az], [bx, bz], [ax, bz]]
      corners.forEach(([x, z], c) => {
        const q = (v0 + c) * 3
        pos[q] = x
        pos[q + 1] = y
        pos[q + 2] = z
        nrm[q + 1] = 1
      })
      idx.push(v0, v0 + 1, v0 + 2, v0, v0 + 2, v0 + 3)
    }
  }

  const mesh = new BABYLON.Mesh('spatialCells', scene)
  const vd = new BABYLON.VertexData()
  vd.positions = pos
  vd.normals = nrm
  vd.indices = idx
  vd.colors = col
  vd.applyToMesh(mesh, true)
  mesh.hasVertexAlpha = true
  mesh.isPickable = false
  mesh.isVisible = false

  const mat = new BABYLON.StandardMaterial('cellsMat', scene)
  mat.disableLighting = true
  // With lighting off a StandardMaterial shows its emissive colour times the vertex colour: emissive must be white,
  // or every cell renders as an opaque black sheet (owner 2026-11-16: "black shadow" hiding the bunny's lower half).
  mat.diffuseColor = new BABYLON.Color3(1, 1, 1)
  mat.emissiveColor = new BABYLON.Color3(1, 1, 1)
  mat.specularColor = BABYLON.Color3.Black()
  mat.useVertexColor = true
  mat.backFaceCulling = false
  // Translucent overlay: blend with vertex alpha, never write depth, so it can never hide the mesh from any angle.
  mat.alpha = 0.999
  mat.disableDepthWrite = true
  mat.transparencyMode = BABYLON.Material.MATERIAL_ALPHABLEND
  mesh.alphaIndex = 1
  mesh.material = mat

  let highlight = -1
  let theme = 'dark'

  function paint() {
    const t = THEMES[theme]
    for (let c = 0; c < cellCount; c++) {
      const o = owner[c]
      const rgb = palette[o]
      const a = o === highlight ? t.cellHi : t.cellLo
      for (let v = 0; v < 4; v++) {
        const q = (c * 4 + v) * 4
        col[q] = rgb[0]
        col[q + 1] = rgb[1]
        col[q + 2] = rgb[2]
        col[q + 3] = a
      }
    }
    mesh.updateVerticesData(BABYLON.VertexBuffer.ColorKind, col)
  }
  paint()

  return {
    // Share of the illustration grid owned by probe `index` (0 to 1).
    share(index) {
      return counts[index] / cellCount
    },
    setVisible(on) {
      mesh.isVisible = !!on
    },
    highlight(index) {
      if (index === highlight) return
      highlight = index
      paint()
    },
    setTheme(name) {
      theme = THEMES[name] ? name : 'dark'
      paint()
    }
  }
}
