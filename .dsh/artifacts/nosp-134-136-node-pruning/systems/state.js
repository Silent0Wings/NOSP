import { GROUPS } from '../world/data_groups.js'
import { VISIBLE, MASK_SETS, MASK_OF, DRAW } from '../world/data_views.js'

// Pure data logic: no Babylon.js here. All inputs are the recorded extracts in world/data_*.js.
export const GROUP_COUNT = GROUPS.length / 9
export const VIEW_COUNT = VISIBLE.length

// Category codes (index into CONFIG.categories).
export const CAT = { visKept: 0, hidKept: 1, removed: 2, hole: 3, whole: 4 }

function maskRows(idea, seed) {
  return MASK_SETS[MASK_OF[idea][seed]]
}

// Number of groups the network removes in one view (recorded mask).
export function removedCount(idea, seed, view) {
  return maskRows(idea, seed)[view].length
}

// Removed-group counts for the 108 views, their sum, and the view with the most removed groups.
export function removedPerView(idea, seed) {
  const rows = maskRows(idea, seed)
  const counts = rows.map((r) => r.length)
  let best = 0
  let total = 0
  let viewsWithAny = 0
  counts.forEach((c, i) => {
    total += c
    if (c > 0) viewsWithAny += 1
    if (c > counts[best]) best = i
  })
  return { counts, total, viewsWithAny, best }
}

// One category per group for the chosen arm and view.
//   arm 'net'      = the network's mask, then back-face culling (ours)
//   arm 'backface' = back-face culling only (baseline): no group is removed
//   arm 'full'     = the whole mesh, no test
export function classify(idea, seed, arm, view) {
  const cat = new Uint8Array(GROUP_COUNT)
  const counts = [0, 0, 0, 0, 0]
  if (arm === 'full') {
    cat.fill(CAT.whole)
    counts[CAT.whole] = GROUP_COUNT
    return { cat, counts }
  }
  cat.fill(CAT.hidKept)
  for (const g of VISIBLE[view]) cat[g] = CAT.visKept
  if (arm === 'net') {
    for (const g of maskRows(idea, seed)[view]) cat[g] = cat[g] === CAT.visKept ? CAT.hole : CAT.removed
  }
  for (let g = 0; g < GROUP_COUNT; g++) counts[cat[g]] += 1
  return { cat, counts }
}

// Recorded draw numbers of one view (run_draw.csv of the chosen idea): triangles sent and median GPU ns per arm.
export function drawNumbers(idea, seed, view) {
  const d = DRAW[idea]
  const pick = (arm) => ({ tris: d[arm].tris[view], ns: d[arm].ns[view] })
  return { full: pick('full'), backface: pick('backface'), net: pick('net_seed' + seed) }
}

export function groupInfo(g) {
  const o = g * 9
  return { id: g, area: GROUPS[o + 6], triangles: GROUPS[o + 7], removable: GROUPS[o + 8] === 1 }
}
