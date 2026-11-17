// Every number on this page is copied from a recorded run. Each entry names the file and the key
// it came from. Roots: winning_ideas/_output/<idea>/full/. "gate_summary.md" is the file
// 07_summary/ (idea 56) or 04_summary/ (idea 62). Numbers are not rounded beyond the file's own digits.
// The picks histogram is counted from 04_picks/picks.json, which is not a verdict key.

export const RUN56 = {
  idea: '56 classifier vs SAH',
  // 56 verdict.json: verdict, passed, total
  verdict: 'PASS',
  passed: 3,
  total: 3,
  // 56 verdict.json: detail; gate_summary.md header "seeds: [1337, 7, 42]"
  seeds: [1337, 7, 42],
  // gate_summary.md: "972 views over 162 directions" / "648 views over 108 directions"
  gated: {
    label: 'cap_holdout (gated, unseen directions)',
    views: 972, // verdict.json key_metrics.heldout_views_cap_holdout
    directions: 162, // gate_summary.md, "Gated: cap_holdout"
    constantCell: 73, // verdict.json key_metrics.constant_cell_cap_holdout
    oracleVsSah: 0.98644, // verdict.json key_metrics.oracle_vs_sah_cap_holdout
    constantVsSah: 0.99958, // verdict.json key_metrics.constant_vs_sah_cap_holdout
    constantVsSahCiUpper: 0.99983, // verdict.json key_metrics.constant_vs_sah_ci_upper_cap_holdout
    perSeed: [
      {
        seed: 1337,
        vsSah: 0.99459, // key classifier_vs_sah_cap_holdout_seed1337
        vsSahCi: [0.99370, 0.99543], // CI lower from gate_summary.md; upper = key classifier_vs_sah_ci_upper_cap_holdout_seed1337
        vsConstant: 0.99501, // gate_summary.md table "classifier / constant", seed 1337
        vsConstantCiUpper: 0.99598, // key classifier_vs_constant_ci_upper_cap_holdout_seed1337
        rejected: 0 // gate_summary.md "rejected picks"
      },
      {
        seed: 7,
        vsSah: 0.99641, // key classifier_vs_sah_cap_holdout_seed7
        vsSahCi: [0.99549, 0.99730], // gate_summary.md; upper = key classifier_vs_sah_ci_upper_cap_holdout_seed7
        vsConstant: 0.99683, // gate_summary.md, seed 7
        vsConstantCiUpper: 0.99782, // key classifier_vs_constant_ci_upper_cap_holdout_seed7
        rejected: 0
      },
      {
        seed: 42,
        vsSah: 0.99773, // key classifier_vs_sah_cap_holdout_seed42
        vsSahCi: [0.99664, 0.99890], // gate_summary.md; upper = key classifier_vs_sah_ci_upper_cap_holdout_seed42
        vsConstant: 0.99814, // gate_summary.md, seed 42
        vsConstantCiUpper: 0.99937, // key classifier_vs_constant_ci_upper_cap_holdout_seed42
        rejected: 0
      }
    ]
  },
  // Reported, not gated (gate_summary.md "Reported, not gated: interleaved")
  reported: {
    label: 'interleaved (reported, not gated)',
    views: 648, // key heldout_views_interleaved
    directions: 108, // gate_summary.md
    constantCell: 73, // key constant_cell_interleaved
    oracleVsSah: 0.98525, // key oracle_vs_sah_interleaved
    constantVsSah: 1.00029, // key constant_vs_sah_interleaved
    constantVsSahCiUpper: 1.0011, // key constant_vs_sah_ci_upper_interleaved
    perSeed: [
      { seed: 1337, vsSah: 0.98916, vsSahCi: [0.98652, 0.99167], vsConstant: 0.98888, vsConstantCiUpper: 0.99105, rejected: 0 },
      { seed: 7, vsSah: 0.98937, vsSahCi: [0.98670, 0.99189], vsConstant: 0.98909, vsConstantCiUpper: 0.99129, rejected: 0 },
      { seed: 42, vsSah: 0.98919, vsSahCi: [0.98653, 0.99168], vsConstant: 0.98890, vsConstantCiUpper: 0.99108, rejected: 0 }
    ]
  },
  // Paraphrase of verdict.json "gate" (the full text is in winning_ideas/_output/56_classifier_vs_sah/full/verdict.json)
  gate: 'for every seed: on the held-out unseen directions, classifier / SAH < 1, its 95 % CI upper bound < 1, and the CI upper bound of classifier / best constant < 1'
}

// 62 verdict.json: re-jittered rays (jitter seeds 1-4 pooled) over idea 56's cap_holdout views.
export const RUN62 = {
  idea: '62 classifier re-jittered rays',
  verdict: 'PASS', // 62 verdict.json verdict
  passed: 3, // verdict.json passed
  total: 3, // verdict.json total
  gateViews: 972, // verdict.json key_metrics.gate_views
  directions: 1080, // verdict.json key_metrics.directions (idea 56 kept 162 held-out directions of these)
  constantCell: 73, // verdict.json key_metrics.constant_cell
  constantVsSah: 0.99956, // gate_summary.md, constant / SAH column (all seeds, same value)
  constantVsSahCi: [0.99934, 0.99980], // gate_summary.md
  perSeed: [
    {
      seed: 1337,
      vsSah: 0.99467, // key rejitter_vs_sah_seed1337
      vsSahCiUpper: 0.99549, // key rejitter_vs_sah_ci_upper_seed1337
      vsSahCi: [0.99381, 0.99549], // gate_summary.md
      vsConstant: 0.99511, // key rejitter_vs_constant_seed1337
      vsConstantCiUpper: 0.99605, // key rejitter_vs_constant_ci_upper_seed1337
      labelGrid: 0.99459 // key label_grid_vs_sah_seed1337 (idea 56's own label grid)
    },
    {
      seed: 7,
      vsSah: 0.99637, // key rejitter_vs_sah_seed7
      vsSahCiUpper: 0.99723, // key rejitter_vs_sah_ci_upper_seed7
      vsSahCi: [0.99548, 0.99723],
      vsConstant: 0.99681, // key rejitter_vs_constant_seed7
      vsConstantCiUpper: 0.99777, // key rejitter_vs_constant_ci_upper_seed7
      labelGrid: 0.99641 // key label_grid_vs_sah_seed7
    },
    {
      seed: 42,
      vsSah: 0.99777, // key rejitter_vs_sah_seed42
      vsSahCiUpper: 0.99893, // key rejitter_vs_sah_ci_upper_seed42
      vsSahCi: [0.99671, 0.99893],
      vsConstant: 0.99821, // key rejitter_vs_constant_seed42
      vsConstantCiUpper: 0.99943, // key rejitter_vs_constant_ci_upper_seed42
      labelGrid: 0.99773 // key label_grid_vs_sah_seed42
    }
  ]
}

// Recorded pick histograms: one cell id per held-out view, counted from
// winning_ideas/_output/56_classifier_vs_sah/full/04_picks/picks.json. The cell-to-plane mapping
// is not in the readable summaries, so the page shows cell ids and does not draw a cell's plane.
// Each row: views, distinct cells used, uses of the constant cell 73, the six most used [cell, count].
export const PICKS56 = [
  { key: 'cap_holdout/1337', views: 972, distinct: 18, constantUses: 314, top: [[73, 314], [86, 218], [16, 178], [87, 78], [18, 59], [133, 34]] },
  { key: 'cap_holdout/7', views: 972, distinct: 19, constantUses: 285, top: [[73, 285], [18, 163], [87, 123], [16, 105], [86, 85], [133, 58]] },
  { key: 'cap_holdout/42', views: 972, distinct: 17, constantUses: 393, top: [[73, 393], [87, 159], [16, 128], [86, 83], [122, 42], [12, 41]] },
  { key: 'interleaved/1337', views: 648, distinct: 50, constantUses: 146, top: [[73, 146], [18, 79], [83, 49], [28, 38], [40, 31], [16, 27]] },
  { key: 'interleaved/7', views: 648, distinct: 51, constantUses: 173, top: [[73, 173], [18, 80], [40, 53], [76, 31], [77, 29], [83, 27]] },
  { key: 'interleaved/42', views: 648, distinct: 52, constantUses: 178, top: [[73, 178], [18, 91], [28, 31], [40, 31], [87, 29], [32, 26]] }
]
