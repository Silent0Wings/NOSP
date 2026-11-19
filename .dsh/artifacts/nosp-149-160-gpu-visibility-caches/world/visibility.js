// The "true" answer for one camera spot: which parts can be seen from it. A part is seen when the straight line from
// the camera to its centre is not blocked by another part. The demo uses this as the network's answer on a miss.
// It is a stand-in for the network, not the network itself.

const DEG = Math.PI / 180

// Camera position for an orbit angle pair (degrees) around the target, as Babylon's ArcRotateCamera places it.
export function cameraPos(a, b, radius, target) {
  const ar = a * DEG
  const br = b * DEG
  return [
    target[0] + radius * Math.cos(ar) * Math.sin(br),
    target[1] + radius * Math.cos(br),
    target[2] + radius * Math.sin(ar) * Math.sin(br)
  ]
}

// Does the segment from c to p pass through the box [bmin, bmax]? Slab test.
function segmentHitsBox(c, p, bmin, bmax) {
  let t0 = 0
  let t1 = 1
  for (let k = 0; k < 3; k++) {
    const d = p[k] - c[k]
    if (Math.abs(d) < 1e-9) {
      if (c[k] < bmin[k] || c[k] > bmax[k]) return false
    } else {
      let ta = (bmin[k] - c[k]) / d
      let tb = (bmax[k] - c[k]) / d
      if (ta > tb) {
        const t = ta
        ta = tb
        tb = t
      }
      if (ta > t0) t0 = ta
      if (tb < t1) t1 = tb
      if (t0 > t1) return false
    }
  }
  return true
}

// Returns a Uint8Array: 1 for each part that can be seen from the camera position, 0 otherwise.
export function visibleParts(cam, parts) {
  const out = new Uint8Array(parts.length)
  for (let i = 0; i < parts.length; i++) {
    const p = parts[i].centre
    let blocked = false
    for (let j = 0; j < parts.length && !blocked; j++) {
      if (j === i) continue
      if (segmentHitsBox(cam, p, parts[j].min, parts[j].max)) blocked = true
    }
    out[i] = blocked ? 0 : 1
  }
  return out
}
