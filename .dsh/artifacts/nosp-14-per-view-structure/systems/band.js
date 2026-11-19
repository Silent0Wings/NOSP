import { POSE_DIRS } from '../config/poses.js'
import { ENTRANTS, COUNTED, WINNERS, COSTS } from '../config/winners.js'
import { angles } from './nearest.js'

// Measured per-view costs along the azimuth, for the elevation band of one recorded view.
// Uses only config/winners.js (WINNERS, COSTS); nothing is interpolated or invented.
const SAH_K = COUNTED.findIndex((e) => ENTRANTS[e] === 'flatbvh-sah')
const ANG = POSE_DIRS.map((d) => angles(d))

export function bandAround(index, halfDeg) {
  const e0 = ANG[index].elevation
  const points = []
  for (let i = 0; i < POSE_DIRS.length; i++) {
    if (Math.abs(ANG[i].elevation - e0) > halfDeg) continue
    const w = WINNERS[i]
    const wk = COUNTED.indexOf(w)
    points.push({
      i,
      az: ANG[i].azimuth,
      winner: w,
      wcost: wk >= 0 ? COSTS[i][wk] : null,
      scost: SAH_K >= 0 ? COSTS[i][SAH_K] : null
    })
  }
  points.sort((a, b) => a.az - b.az)
  return { index, e0, halfDeg, points, markerAz: ANG[index].azimuth }
}
