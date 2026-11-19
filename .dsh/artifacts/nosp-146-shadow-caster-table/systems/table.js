import { mulberry32 } from '../world/blocks.js'
import { lightPose, ownersOf } from '../world/frustum.js'

// The cell of a light spot: a direction bucket around the mesh x a height band.
export function cellIndex(tableCfg, lightCfg, azDeg, elDeg) {
  const az = ((azDeg % 360) + 360) % 360
  const bucket = Math.min(tableCfg.azBuckets - 1, Math.floor(az / (360 / tableCfg.azBuckets)))
  const span = (lightCfg.maxEl - lightCfg.minEl) / tableCfg.elBands
  const band = Math.min(tableCfg.elBands - 1, Math.max(0, Math.floor((elDeg - lightCfg.minEl) / span)))
  return bucket * tableCfg.elBands + band
}

// Builds the demo's table in the browser. For each cell, sampled light spots inside it contribute the groups they
// own; the cell lists the union. Returns the cells and a lookup for any light spot.
export function buildTable(groups, lightCfg, tableCfg, target) {
  const rnd = mulberry32(tableCfg.seed)
  const n = groups.length
  const azStep = 360 / tableCfg.azBuckets
  const span = (lightCfg.maxEl - lightCfg.minEl) / tableCfg.elBands
  const cells = []
  for (let c = 0; c < tableCfg.azBuckets * tableCfg.elBands; c++) {
    const bucket = Math.floor(c / tableCfg.elBands)
    const band = c % tableCfg.elBands
    const flags = new Uint8Array(n)
    for (let k = 0; k < tableCfg.posesPerCell; k++) {
      const az = (bucket + rnd()) * azStep
      const el = lightCfg.minEl + (band + rnd()) * span
      const pose = lightPose(lightCfg, az, el, target)
      for (const g of ownersOf(pose, groups, tableCfg.rays)) flags[g] = 1
    }
    let count = 0
    for (let g = 0; g < n; g++) count += flags[g]
    cells.push({ flags, count })
  }
  return {
    cellCount: cells.length,
    lookup(azDeg, elDeg) {
      return cells[cellIndex(tableCfg, lightCfg, azDeg, elDeg)]
    }
  }
}
