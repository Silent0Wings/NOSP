// Recorded numbers of the scene test. Every value is copied from a run summary (playground/_output/<idea>/full/...)
// or from the owner's decision record (.ignore/owner_decisions.md, item named in the comment). Nothing is rounded
// beyond what the record gives; percentages on the page are computed from the microseconds below, as noted.

// Frame time in microseconds on the walk-through mix, one row per run and scene size (10, 40, 160 objects).
// Each run has its own per-object frustum culling row: a method is shown as a % of that run's frustum culling.
export const RUNS = {
  // Source: 171_scene_visibility_caches_fixed/full/06_summary/gate_summary.md, walk_through table.
  r171: {
    label: 'run 171',
    draw: [228.9, 872.9, 3475.6],
    frustum: [149.0, 453.1, 1512.3],
    v3: [101.3, 285.8, 945.1],
    v2: [105.3, 270.0, 957.2],
    onion4: [97.0, 260.6, 959.5]
  },
  // Source: 168_scene_stored_tables/full/06_summary/gate_summary.md, walk_through table.
  // t147 is the failed second arm (table plus bins on the processor).
  r168: {
    label: 'run 168',
    draw: [228.7, 886.0, 3461.4],
    frustum: [148.8, 459.0, 1506.8],
    t145: [119.5, 363.9, 1216.3],
    t147: [240.9, 848.3, 3228.0]
  },
  // Source: 174_scene_table_gpu_bins_pass/full/06_summary/gate_summary.md, walk_through table.
  r174: {
    label: 'run 174',
    draw: [228.9, 891.6, 3417.7],
    frustum: [149.0, 487.6, 1295.4],
    gpu: [132.8, 377.7, 990.7]
  }
}

// Harness 166 (measurement): ratios against drawing everything, pooled over 9 camera paths.
// Source: 166_real_scene_harness/full/08_summary/gate_summary.md (ratio column; frame us in brackets).
export const HARNESS = {
  frustumRatio: [0.6021, 0.5352, 0.3517],
  frustumRange: [[0.5239, 0.6752], [0.4571, 0.608], [0.2696, 0.4348]],
  pyramidRatio: [0.9044, 0.607, 0.372],
  frameUs: { draw: [216.8, 884.8, 3419.9], frustum: [132.3, 477.1, 1222.4], pyramid: [197.2, 540.7, 1291.7] }
}

// Shadow pass of 169, fixed sun, microseconds per frame. Source: 169_scene_shadow_tables/full/07_summary/
// gate_summary.md, the "fixed" rows. t_sun is the stored table (the winner's arm); tuned is the per-group test.
export const SHADOW = {
  all: [309.4, 1256.2, 5225.3],
  tuned: [390.3, 1587.0, 6608.0],
  table: [217.8, 911.3, 3797.7]
}

export const SIZES = [10, 40, 160]

// Cards on the result board. Ids are used by the bars to highlight a card.
// status: one of measurement, winner, conditional, failed, invalid, rest, notrun.
export const STATUS_TEXT = {
  measurement: 'measurement',
  winner: 'winner',
  conditional: 'conditional winner',
  failed: 'failed',
  invalid: 'invalid',
  rest: 'at rest',
  notrun: 'built, not run'
}
