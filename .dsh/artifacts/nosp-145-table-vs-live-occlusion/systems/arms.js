import {
  GROUP_COUNT,
  VIEW_COUNT,
  ROW_BYTES,
  GROUP_TRIS_B64,
  REMOVABLE_B64,
  TABLE_B64,
  LIVE_B64,
  LIVE16_B64
} from '../world/masks.js'

export function bytesOf(b64) {
  const s = atob(b64)
  const out = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i)
  return out
}

// Layer indices used by the scene (world/mesh.js builds one mesh per layer).
export const LAYER = { drawn: 0, skipped: 1, onlyTable: 2, onlyLive: 3 }

// Decodes the recorded masks once. Every mask is bit-packed: one row per recorded view, bit g = 1 when group g is drawn.
export function createArms() {
  const packed = { table: bytesOf(TABLE_B64), live: bytesOf(LIVE_B64), live16: bytesOf(LIVE16_B64) }
  for (const key of Object.keys(packed)) {
    if (packed[key].length !== VIEW_COUNT * ROW_BYTES) throw new Error('mask ' + key + ' has the wrong size')
  }
  const groupTris = bytesOf(GROUP_TRIS_B64)
  const removableBits = bytesOf(REMOVABLE_B64)
  if (groupTris.length !== GROUP_COUNT) throw new Error('group sizes do not match the group count')

  function bit(arr, row, g) {
    return (arr[row * ROW_BYTES + (g >> 3)] >> (g & 7)) & 1
  }

  // 1 = the arm draws group g on recorded view v. The whole mesh draws every group.
  function keeps(arm, v, g) {
    if (arm === 'full') return 1
    return bit(packed[arm], v, g)
  }

  // Per group, the layer it belongs to for this arm and view, plus the counts shown in the readout.
  function classify(arm, v) {
    const layer = new Uint8Array(GROUP_COUNT)
    const count = { groups: [0, 0, 0, 0], tris: [0, 0, 0, 0] }
    for (let g = 0; g < GROUP_COUNT; g++) {
      let l
      if (arm === 'diff') {
        const t = bit(packed.table, v, g)
        const q = bit(packed.live, v, g)
        l = t && q ? LAYER.drawn : t ? LAYER.onlyTable : q ? LAYER.onlyLive : LAYER.skipped
      } else {
        l = keeps(arm, v, g) ? LAYER.drawn : LAYER.skipped
      }
      layer[g] = l
      count.groups[l] += 1
      count.tris[l] += groupTris[g]
    }
    return { layer, count }
  }

  return {
    groupCount: GROUP_COUNT,
    viewCount: VIEW_COUNT,
    groupTris,
    removable: (g) => (removableBits[g >> 3] >> (g & 7)) & 1,
    keeps,
    classify
  }
}
