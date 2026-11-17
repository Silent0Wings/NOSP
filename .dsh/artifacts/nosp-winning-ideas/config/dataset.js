// Per-mesh rows. Values are copied from the frozen records (index.html carries the same rows,
// because a file:// page cannot import this module; verify-imports.mjs checks they match):
//   winning_ideas/_output/75_root_split_bvh_index/full/verdict.json
//     key `ratio_vs_sah_<mesh>` = pooled counted cost of the per-view pick / default SAH
//     key `ci_upper_<mesh>`     = upper end of the 95 % bootstrap CI over whole directions
//   winning_ideas/_output/81_root_bvh_time_wider/full/05_summary/gate_summary.md
//     timed rows = median of each family's pick / SAH time column in that table:
//     architecture 0.8396 -> 0.840, clutter 0.8585 -> 0.858, interior 0.9315 -> 0.932,
//     organic 0.9518 -> 0.952
export const MESHES = [
  { key: 'crytek_sponza', label: 'crytek_sponza', counted: 0.8452, ci: 0.8493, type: 'architecture', beaten: 0.875 },
  { key: 'suzane_lvl_1', label: 'suzane_lvl_1', counted: 0.9439, ci: 0.9505, type: 'single object', beaten: 0.875 },
  { key: 'high_depth_complexity', label: 'high_depth_complexity', counted: 0.9443, ci: 0.9514, type: 'organic', beaten: 1.0 },
  { key: 'curved_torus', label: 'curved_torus', counted: 0.9530, ci: 0.9542, type: 'organic', beaten: 0.875 },
  { key: 'dragon_res4', label: 'dragon_res4', counted: 0.9672, ci: 0.9713, type: 'organic', beaten: 1.0 },
  { key: 'bunny', label: 'bunny', counted: 0.9743, ci: 0.9767, type: 'single object', beaten: 1.0 },
  { key: 'dragon_res3', label: 'dragon_res3', counted: 0.9761, ci: 0.9793, type: 'organic', beaten: 1.0 },
  { key: 'ellipsoid_cluster', label: 'ellipsoid_cluster', counted: 0.9811, ci: 0.9834, type: 'clutter', beaten: 1.0 },
  { key: 'elongated_diagonal', label: 'elongated_diagonal', counted: 0.9853, ci: 0.9887, type: 'organic', beaten: 0.875 },
  { key: 'architecture_time', label: 'architecture (median time)', counted: 0.840, ci: null, type: 'architecture', timed: true },
  { key: 'clutter_time', label: 'clutter (median time)', counted: 0.858, ci: null, type: 'clutter', timed: true },
  { key: 'interior_time', label: 'interior (median time)', counted: 0.932, ci: null, type: 'interior', timed: true },
  { key: 'organic_time', label: 'organic (median time)', counted: 0.952, ci: null, type: 'organic', timed: true }
]

export const DERIVED = {
  countedMedian: 0.9672,
  gateRatio: 1.0,
  worst: 0.8452
}

// Illustration only: six view-direction buckets for this page's bucket device (keys 1 to 6).
// Idea 75 does not pick per bucket: it picks a root per recorded view by nearest-neighbour
// lookup. The recorded per-view data is in data/bunny_views.js. A camera is assigned to the
// bucket with the largest dot product with these unit directions.
export const BUCKETS = [
  { id: 0, dir: [1, 0.15, 0.35], label: '+X front' },
  { id: 1, dir: [-1, 0.15, 0.35], label: '-X front' },
  { id: 2, dir: [0.35, 0.15, -1], label: '+Z back' },
  { id: 3, dir: [-0.35, 0.15, -1], label: '-Z back' },
  { id: 4, dir: [0.35, 1, 0.2], label: 'top' },
  { id: 5, dir: [0.35, -1, 0.2], label: 'bottom' }
]
