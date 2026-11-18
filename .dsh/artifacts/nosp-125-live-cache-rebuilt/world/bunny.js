import { VERTS } from './bunny_verts.js'
import { FACES } from './bunny_faces.js'
import { CONFIG } from '../config/constants.js'

// The mesh is bundled as JavaScript, never fetched: a failed fetch would leave the canvas blank.
// ILLUSTRATION: the Stanford bunny stands in for the measured mesh (T100k_2), which is not on this page.
export function loadBunny() {
  const data = { verts: VERTS, faces: FACES }
  console.info('[scene3d] mesh loaded: ' + data.verts.length / 3 + ' vertices, ' + data.faces.length / 3 + ' triangles')
  return data
}

export function meshBounds(verts) {
  const min = [Infinity, Infinity, Infinity]
  const max = [-Infinity, -Infinity, -Infinity]
  for (let i = 0; i < verts.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      const v = verts[i + k]
      if (v < min[k]) min[k] = v
      if (v > max[k]) max[k] = v
    }
  }
  const centre = [0, 1, 2].map((k) => (min[k] + max[k]) / 2)
  let radius = 0
  for (let i = 0; i < verts.length; i += 3) {
    const d = Math.hypot(verts[i] - centre[0], verts[i + 1] - centre[1], verts[i + 2] - centre[2])
    if (d > radius) radius = d
  }
  return { min, max, centre, radius }
}

function vertexNormals(V, F) {
  const normals = new Float32Array(V.length)
  for (let f = 0; f < F.length; f += 3) {
    const a = F[f] * 3
    const b = F[f + 1] * 3
    const c = F[f + 2] * 3
    const ux = V[b] - V[a]
    const uy = V[b + 1] - V[a + 1]
    const uz = V[b + 2] - V[a + 2]
    const vx = V[c] - V[a]
    const vy = V[c + 1] - V[a + 1]
    const vz = V[c + 2] - V[a + 2]
    const nx = uy * vz - uz * vy
    const ny = uz * vx - ux * vz
    const nz = ux * vy - uy * vx
    for (const idx of [a, b, c]) {
      normals[idx] += nx
      normals[idx + 1] += ny
      normals[idx + 2] += nz
    }
  }
  for (let i = 0; i < normals.length; i += 3) {
    const len = Math.hypot(normals[i], normals[i + 1], normals[i + 2]) || 1
    normals[i] /= len
    normals[i + 1] /= len
    normals[i + 2] /= len
  }
  return normals
}

// Two meshes: `kept` is drawn solid; `skipped` is the wire outline of what the mask leaves out.
// The idea itself uploads the vertices once and a mask only changes which index ranges are drawn. This page is simpler:
// the two small meshes are rebuilt when the mask changes (11 times over the whole record), which is always correct.
export function buildBunnyParts(scene, data, cellSet) {
  const V = data.verts
  const F = data.faces
  const positions = new Float32Array(V)
  const normals = vertexNormals(V, F)

  // Indices per cell. The OBJ lists triangles counter-clockwise; Babylon.js (left-handed) treats clockwise as the front
  // face, so the order is flipped here (same as the other pages); the normals stay outward.
  const cellIdx = cellSet.cells.map((cell) => {
    const out = new Uint32Array(cell.tris.length * 3)
    cell.tris.forEach((t, i) => {
      out[i * 3] = F[t * 3]
      out[i * 3 + 1] = F[t * 3 + 2]
      out[i * 3 + 2] = F[t * 3 + 1]
    })
    return out
  })

  function gather(keep, want) {
    let n = 0
    cellIdx.forEach((idx, i) => {
      if (!!keep[i] === want) n += idx.length
    })
    const out = new Uint32Array(n)
    let at = 0
    cellIdx.forEach((idx, i) => {
      if (!!keep[i] === want) {
        out.set(idx, at)
        at += idx.length
      }
    })
    return out
  }

  const keptMat = new BABYLON.StandardMaterial('bunnyKeptMat', scene)
  keptMat.specularColor = new BABYLON.Color3(0.18, 0.18, 0.2)
  keptMat.ambientColor = new BABYLON.Color3(0.3, 0.3, 0.35)
  // Both faces drawn: where cells are skipped you look into the mesh, and the inside must not vanish as well.
  keptMat.backFaceCulling = false
  keptMat.twoSidedLighting = true

  const skipMat = new BABYLON.StandardMaterial('bunnySkippedMat', scene)
  skipMat.disableLighting = true
  skipMat.emissiveColor = BABYLON.Color3.FromHexString(CONFIG.colors.skipped)
  skipMat.wireframe = true
  skipMat.backFaceCulling = false

  function make(name, indices, material) {
    if (indices.length === 0) return null
    const mesh = new BABYLON.Mesh(name, scene)
    const vd = new BABYLON.VertexData()
    vd.positions = new Float32Array(positions)
    vd.normals = new Float32Array(normals)
    vd.indices = indices
    vd.applyToMesh(mesh, false)
    mesh.material = material
    mesh.isPickable = false
    return mesh
  }

  let kept = null
  let skipped = null
  let ghost = true

  return {
    // `keep` holds one flag per cell.
    setMask(keep) {
      if (kept) kept.dispose()
      if (skipped) skipped.dispose()
      kept = make('bunnyKept', gather(keep, true), keptMat)
      skipped = make('bunnySkipped', gather(keep, false), skipMat)
      if (skipped) skipped.setEnabled(ghost)
    },
    setGhost(on) {
      ghost = !!on
      if (skipped) skipped.setEnabled(ghost)
    },
    setColor(rgb) {
      keptMat.diffuseColor = new BABYLON.Color3(rgb[0], rgb[1], rgb[2])
    }
  }
}
