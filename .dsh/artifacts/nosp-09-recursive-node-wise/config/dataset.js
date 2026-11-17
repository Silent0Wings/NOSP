// Every number shown on this page is read from a recorded full run. Nothing here is estimated.
// Each value names its source file and key. Where a key is not in verdict.json, the line says so.
//
// Idea 09 (recursive node-wise predictor), full run finished 2026-11-05:
//   winning_ideas/_output/09_recursive_node_wise_predictor/full/verdict.json
//   winning_ideas/_output/09_recursive_node_wise_predictor/full/06_summary/gate_summary.md
//
// Idea 59 (confirmation of 09 at 1024 views), full run finished 2026-11-07:
//   winning_ideas/_output/59_recursive_node_wise_confirm/full/verdict.json
//   winning_ideas/_output/59_recursive_node_wise_confirm/full/06_summary/gate_summary.md
//
// The verdict.json file decides. The gate_summary.md header still names the older depth-2 versus
// depth-1 gate; its per-seed lines agree with verdict.json, so those lines are quoted.

export const GATE_TEXT =
  'For every seed: pooled depth-2 model cost ÷ pooled depth-2 heuristic cost (longest axis, t = 0.5) on the held-out views must be below 1.000.'

export const IDEAS = {
  '09': {
    key: '09',
    title: 'Idea 09 · recursive node-wise predictor',
    shortTitle: 'Idea 09',
    // verdict.json key `passed` / `total`
    passed: 3,
    total: 3,
    // verdict.json key `dataset` names the cache file: bunny_v240_r64_seed1337 => 240 views, 64 rays
    views: 240,
    raysPerView: 64,
    // verdict.json key `hier_views`
    hierViews: 240,
    // verdict.json key `hier_nodes`
    hierNodes: 3600,
    // verdict.json key `hier_max_depth`
    hierMaxDepth: 3,
    // verdict.json key `heldout_views_seed1337` (same 60 for seeds 42 and 7); gate_summary.md: "held-out views: 180" in total
    heldoutPerSeed: 60,
    heldoutTotal: 180,
    // verdict.json key `finished_utc` (date only)
    finished: '2026-11-05',
    // verdict.json key `ratio_vs_heuristic_seed1337` / `_seed42` / `_seed7`: the gate values
    seeds: [
      { seed: 1337, ratioHeuristic: 0.93673, ratioLabel: 0.95557 },
      { seed: 42, ratioHeuristic: 0.93441, ratioLabel: 0.9532 },
      { seed: 7, ratioHeuristic: 0.93216, ratioLabel: 0.95092 }
    ],
    // verdict.json key `meanCostRatio_d2_d1` (reported, not gated)
    depth2OverDepth1: 0.5771,
    // verdict.json keys `viewsImproved` / `viewsTotal`: depth-2 model against the single-split root model
    viewsImproved: 180,
    viewsTotal: 180,
    // verdict.json key `axisAccuracy_holdout`
    axisAccuracyHoldout: 0.646,
    // verdict.json key `latencyP99_us_D4` (microseconds, ONNX Runtime, depth 4)
    latencyP99Us: 304.0,
    // budget 200 us: winning_ideas/_output/09_recursive_node_wise_predictor/full/06_summary/gate_summary.md ("budget 200 us")
    latencyBudgetUs: 200,
    // verdict.json key `audit_oracle_gain_vs_const_pct` (headroom audit)
    auditHeadroomPct: 1.2537,
    // Integrity check from playground/09_recursive_node_wise_predictor/README.md (card, 2026-11-09)
    integrity: 'REVIEW: 240 views is below the 256 the integrity check asks for.',
    // playground/09_recursive_node_wise_predictor/README.md, "How to run": full run = 120 epochs
    epochs: 120
  },
  '59': {
    key: '59',
    title: 'Idea 59 · confirmation of idea 09',
    shortTitle: 'Idea 59',
    // verdict.json key `passed` / `total`
    passed: 3,
    total: 3,
    // verdict.json key `dataset` names bunny_v1024_r64_seed1337
    views: 1024,
    raysPerView: 64,
    // verdict.json key `hier_views`
    hierViews: 1024,
    // verdict.json key `hier_nodes`
    hierNodes: 15360,
    // verdict.json key `hier_max_depth`
    hierMaxDepth: 3,
    // verdict.json key `heldout_views_seed1337` (same 256 for seeds 42 and 7); gate_summary.md: "held-out views: 768" in total
    heldoutPerSeed: 256,
    heldoutTotal: 768,
    // verdict.json key `finished_utc` (date only)
    finished: '2026-11-07',
    // verdict.json keys `ratio_vs_heuristic_seed*` (gate) and `ratio_vs_label_seed*` (reference)
    seeds: [
      { seed: 1337, ratioHeuristic: 0.93939, ratioLabel: 0.94644 },
      { seed: 42, ratioHeuristic: 0.93856, ratioLabel: 0.9456 },
      { seed: 7, ratioHeuristic: 0.93248, ratioLabel: 0.93948 }
    ],
    // verdict.json key `meanCostRatio_d2_d1` (reported, not gated)
    depth2OverDepth1: 0.5829,
    // verdict.json keys `viewsImproved` / `viewsTotal`
    viewsImproved: 768,
    viewsTotal: 768,
    // verdict.json key `axisAccuracy_holdout`
    axisAccuracyHoldout: 0.6786,
    // verdict.json key `latencyP99_us_D4`
    latencyP99Us: 382.5,
    // budget 200 us: winning_ideas/_output/59_recursive_node_wise_confirm/full/06_summary/gate_summary.md ("budget 200 us")
    latencyBudgetUs: 200,
    // verdict.json key `audit_oracle_gain_vs_const_pct`
    auditHeadroomPct: 1.242,
    // Integrity check from playground/59_recursive_node_wise_confirm/README.md (card, 2026-11-09)
    integrity: 'OK',
    // The 59 README says idea 09's flow is copied unchanged (120 epochs)
    epochs: 120
  }
}

// The page's own illustration uses only these camera-direction buckets. They are not results.
export const BUCKETS = [
  { id: 0, dir: [1, 0.15, 0.35], label: '+X side' },
  { id: 1, dir: [-1, 0.15, 0.35], label: '-X side' },
  { id: 2, dir: [0.35, 0.15, -1], label: '+Z side' },
  { id: 3, dir: [-0.35, 0.15, -1], label: '-Z side' },
  { id: 4, dir: [0.35, 1, 0.2], label: 'from above' },
  { id: 5, dir: [0.35, -1, 0.2], label: 'from below' }
]
