import { POSE_DIRS } from '../config/poses.js'

// Finds the recorded pose whose view direction is closest to the current camera direction.
// dir must be a unit vector. Returns the pose index (row in poses.csv) and the angle in degrees.
export function nearestPose(dir) {
  let best = -1
  let bestDot = -Infinity
  for (let i = 0; i < POSE_DIRS.length; i++) {
    const p = POSE_DIRS[i]
    const dot = dir[0] * p[0] + dir[1] * p[1] + dir[2] * p[2]
    if (dot > bestDot) {
      bestDot = dot
      best = i
    }
  }
  const clamped = Math.max(-1, Math.min(1, bestDot))
  return { index: best, angleDeg: (Math.acos(clamped) * 180) / Math.PI, dir: POSE_DIRS[best] }
}

export function unitVector(v) {
  const len = Math.hypot(v[0], v[1], v[2]) || 1
  return [v[0] / len, v[1] / len, v[2] / len]
}

// Azimuth and elevation in degrees of a unit view direction (Babylon y is up).
export function angles(dir) {
  const azimuth = (Math.atan2(dir[0], dir[2]) * 180) / Math.PI
  const elevation = (Math.asin(Math.max(-1, Math.min(1, dir[1]))) * 180) / Math.PI
  return { azimuth: (azimuth + 360) % 360, elevation }
}
