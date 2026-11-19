// Every number on this page is read from the recorded run of idea 14, under
//   winning_ideas/_output/14_per_view_structure_selection/full/
// Each block names the file and key (or report section) it came from. Nothing is typed from memory.
// Idea: per-view structure selection on the Stanford bunny (4968 triangles), 6000 views.

// verdict.json (top level and key_metrics). Run finished 2026-11-07 20:39 UTC.
export const RUN = {
  // verdict.json: "verdict"
  verdict: 'PASS',
  // verdict.json: "passed" and "total" (9 of 11 gate rows)
  passed: 9,
  total: 11,
  // verdict.json: "key_metrics.poses"
  poses: 6000,
  // verdict.json: "key_metrics.applicable_entrants_ok"
  applicableOk: 8,
  // verdict.json: "gate" text, G1 needs at least 7 of the 10 applicable entrants
  gateMinOk: 7,
  gateApplicable: 10,
  // 03_report/structure_selection_bunny.md header: "triangles: 4968"
  triangles: 4968,
  // 03_report/structure_selection_bunny.md header: "rays per view (header field raysPerView): 4096"
  raysPerView: 4096,
  // 03_report/structure_selection_bunny.md header: "traversal cost Ct = 1, intersection cost Ci = 1.2"
  ct: 1,
  ci: 1.2,
  // 03_report/structure_selection_bunny.md, "View dependence": "global best ... : tinybvh"
  globalBest: 'tinybvh',
  // verdict.json: "key_metrics.view_dependence_index" (a finding, not part of the pass gate)
  viewDependenceIndex: 0.3955,
  // verdict.json: "key_metrics.oracle_gain_pct" (mean composite cut when the pick is per view)
  oracleGainPct: 5.693
}

// Entrant table. Status from 02_select/entrants.csv (column status: 0 Ok, 1 Uncounted, 2 NotApplicable).
// mean / median / paired ratio from 03_report/structure_selection_bunny.md, "Entrants" table.
// wins / share from 03_report/structure_selection_bunny.md, "Winner histogram" table.
// Lower composite is better. Composite = Ct * nodeTests + Ci * triTests.
export const ENTRANTS = [
  { id: 0, name: 'bruteforce', status: 'Ok', mean: 9572814.1, median: 4624336.2, paired: 165.448, wins: 0, share: 0.0, note: 'triangle tests only, parity reference' },
  { id: 1, name: 'bvh-index', status: 'Ok', mean: 57088.2, median: 23240.4, paired: 0.987, wins: 128, share: 2.13, note: 'common counted kernel, not native traversal' },
  { id: 2, name: 'tinybvh', status: 'Ok', mean: 54466.0, median: 22610.0, paired: 0.941, wins: 3627, share: 60.45, note: 'common counted kernel, not native traversal' },
  { id: 3, name: 'flatbvh-sah', status: 'Ok', mean: 57860.0, median: 23835.2, paired: 1.0, wins: 116, share: 1.93, note: 'SAH baseline; every paired ratio is taken against it' },
  { id: 4, name: 'octree', status: 'Uncounted', mean: null, median: null, paired: null, wins: 0, share: 0.0, note: 'internal nodes hold boxes the counted form cannot carry' },
  { id: 5, name: 'uniform-grid', status: 'Ok', mean: 55004.2, median: 22574.0, paired: 0.951, wins: 2129, share: 35.48, note: 'counted 3-D DDA at the backend cell size' },
  { id: 6, name: 'kdtree', status: 'Uncounted', mean: null, median: null, paired: null, wins: 0, share: 0.0, note: 'node regions are not primitive bounds; unsound to export' },
  { id: 7, name: 'rtree', status: 'Ok', mean: 321045.9, median: 128313.6, paired: 5.549, wins: 0, share: 0.0, note: 'common counted kernel, not native traversal' },
  { id: 8, name: 'pca-oriented', status: 'Ok', mean: 82863.5, median: 29832.6, paired: 1.432, wins: 0, share: 0.0, note: 'world-space node boxes' },
  { id: 9, name: 'nosp-oracle', status: 'Ok', mean: 56930.8, median: 23281.2, paired: 0.984, wins: 0, share: 0.0, note: 'reference row, built per pose, never a winner' },
  { id: 10, name: 'quadtree', status: 'NotApplicable', mean: null, median: null, paired: null, wins: 0, share: 0.0, note: '2-D structure; the workloads are 3-D' }
]

// Diagnostic uniform-grid variants. 03_report/structure_selection_bunny.md, "Grid variants" table.
// Never entrants. The best sweep point is the one with the lowest mean (variant 2).
export const GRID_VARIANTS = [
  { variant: 0, label: 'backend cell x 0.5', cell: 0.00303798, mean: 66178.4 },
  { variant: 1, label: 'backend cell x 0.75', cell: 0.00455698, mean: 56135.6 },
  { variant: 2, label: 'backend cell x 1 (best)', cell: 0.00607597, mean: 55004.2 },
  { variant: 3, label: 'backend cell x 1.5', cell: 0.00911395, mean: 65980.3 },
  { variant: 4, label: 'backend cell x 2', cell: 0.0121519, mean: 83723.9 },
  { variant: 5, label: 'cube-root rule (diagnostic)', cell: 0.00832936, mean: 61385.8 }
]

// The earlier 2026-10-28 run, kept only to show it was superseded. Source: README.md "Results"
// and "Review 2026-11-07" (view-dependence index 0.4962 before the exporter fix; gain 4.369 %).
// It is not the current result and is not used in any calculation on the page.
export const SUPERSEDED_RUN = {
  date: '2026-10-28',
  globalBest: 'uniform-grid',
  viewDependenceIndex: 0.4962,
  oracleGainPct: 4.369
}

// Notes that travel with the numbers (report and README caveats, not findings).
export const CAVEATS = [
  'Vendored exports (bvh-index, tinybvh, rtree) are traced by one common counted kernel, so they show that structure under common traversal, not the libraries’ own speed.',
  'Means use each entrant’s own Ok views. The paired ratio is the fair comparison: it uses only views where the entrant and flatbvh-sah are both Ok.',
  'The numbers are proxy units (counted node and triangle tests), not measured time.',
  'The 5.693 % oracle gain is an in-sample ceiling: winners are chosen and scored on the same recorded views, so it is the most a per-view pick could gain here, not a held-out gain (idea README and winning_ideas/README.md).',
  'The view-dependence index is a finding, not a pass or fail. The gate only checks coverage and that the report exists.'
]
