import { CONFIG, palette } from '../config/constants.js'
import { PROBE_LAYOUT } from './probe_layout.js'

// Places the recorded probe directions around the bunny. Directions come from probes.json (mesh frame, relative to
// its origin); distances are rescaled into [near, far] bunny radii, because the recorded layout belongs to T100k_1,
// not to the bunny. This is an illustration of the layout, not the measured geometry.
export function probePositions(bunnyCentre, bunnyRadius) {
  const raw = PROBE_LAYOUT.positions
  const norms = raw.map((p) => Math.hypot(p[0], p[1], p[2]) || 1)
  const lo = Math.min(...norms)
  const hi = Math.max(...norms)
  const { near, far } = CONFIG.probeRadii
  return raw.map((p, i) => {
    const t = hi > lo ? (norms[i] - lo) / (hi - lo) : 0.5
    const dist = bunnyRadius * (near + (far - near) * t)
    const n = norms[i]
    return new BABYLON.Vector3(
      bunnyCentre[0] + (p[0] / n) * dist,
      bunnyCentre[1] + (p[1] / n) * dist,
      bunnyCentre[2] + (p[2] / n) * dist
    )
  })
}

// One small sphere per probe, its material set later by main.js to show which probe is picked. Markers are pickable
// so a click can open the inspector (main.js ignores clicks while the markers are hidden).
export function buildProbeMarkers(scene, positions, bunnyRadius) {
  const markers = positions.map((pos, i) => {
    const sphere = BABYLON.MeshBuilder.CreateSphere('probe' + i, { diameter: bunnyRadius * 0.16, segments: 16 }, scene)
    sphere.position = pos.clone()
    sphere.isPickable = true
    const mat = new BABYLON.StandardMaterial('probeMat' + i, scene)
    mat.disableLighting = true
    mat.diffuseColor = BABYLON.Color3.Black()
    mat.emissiveColor = BABYLON.Color3.FromHexString(palette('dark').other)
    sphere.material = mat
    return sphere
  })
  return markers
}

// A missing or non-string hex falls back to the dark palette's marker colour instead of throwing.
export function setMarkerColor(marker, hex) {
  const safe = typeof hex === 'string' && /^#[0-9a-fA-F]{6}$/.test(hex) ? hex : palette('dark').other
  marker.material.emissiveColor = BABYLON.Color3.FromHexString(safe)
}
