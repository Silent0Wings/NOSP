import { MESH, GROUPS } from '../world/data_groups.js'
import { VIEWS, VISIBLE, MASK_SETS, MASK_OF, DRAW } from '../world/data_views.js'

// Pure data logic: no Babylon.js here. All inputs are the recorded extracts in world/data_*.js.
export const GROUP_COUNT = GROUPS.length / 9
export const VIEW_COUNT = VISIBLE.length

// Category codes (index into CONFIG.categories).
export const CAT = { visKept: 0, hidKept: 1, removed: 2, hole: 3 }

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
//   arm 'ours'  = the network's recorded mask is applied (skipped leaves are marked)
//   arm 'whole' = nothing is skipped
// In both arms a kept leaf is marked "can be seen" or not from the run's recorded ray labels.
export function classify(idea, seed, arm, view) {
  const cat = new Uint8Array(GROUP_COUNT)
  const counts = [0, 0, 0, 0]
  cat.fill(CAT.hidKept)
  for (const g of VISIBLE[view]) cat[g] = CAT.visKept
  if (arm === 'ours') {
    for (const g of maskRows(idea, seed)[view]) cat[g] = cat[g] === CAT.visKept ? CAT.hole : CAT.removed
  }
  for (let g = 0; g < GROUP_COUNT; g++) counts[cat[g]] += 1
  return { cat, counts }
}

// Unit direction (from the mesh centre) and distance shell (0 near, 1 middle, 2 far) of each recorded camera.
const VIEW_DIR = VIEWS.map((v) => {
  const d = [v.pos[0] - MESH.rigCentre[0], v.pos[1] - MESH.rigCentre[1], v.pos[2] - MESH.rigCentre[2]]
  const len = Math.hypot(d[0], d[1], d[2]) || 1
  return [d[0] / len, d[1] / len, d[2] / len]
})
const VIEW_SHELL = VIEWS.map((v) => {
  let best = 0
  MESH.distances.forEach((r, i) => {
    if (Math.abs(v.dist - r) < Math.abs(v.dist - MESH.distances[best])) best = i
  })
  return best
})

// The recorded camera of one distance shell whose direction is nearest to (x, y, z) (any length).
export function nearestView(x, y, z, shell) {
  let best = -1
  let bestDot = -Infinity
  for (let i = 0; i < VIEWS.length; i++) {
    if (VIEW_SHELL[i] !== shell) continue
    const d = VIEW_DIR[i]
    const dot = d[0] * x + d[1] * y + d[2] * z
    if (dot > bestDot) {
      bestDot = dot
      best = i
    }
  }
  return best
}

export function viewDirection(view) {
  return VIEW_DIR[view]
}

export function viewShell(view) {
  return VIEW_SHELL[view]
}

// Of one shell's recorded cameras, the one where this network skips the most leaves.
export function bestViewInShell(idea, seed, shell) {
  const rows = maskRows(idea, seed)
  let best = -1
  for (let i = 0; i < rows.length; i++) {
    if (VIEW_SHELL[i] !== shell) continue
    if (best < 0 || rows[i].length > rows[best].length) best = i
  }
  return best
}

// Median over the 108 views of the recorded GPU time of drawing the whole mesh, in microseconds.
export function wholeDrawUs(idea) {
  const ns = [...DRAW[idea].full.ns].sort((a, b) => a - b)
  return ns[ns.length >> 1] / 1000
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
