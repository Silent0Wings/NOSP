// Every measured number on this page comes from the idea 106 full run (verdict PASS, 3 of 3).
//   playground/_output/106_tiled_light_lists/full/verdict.json                 key `key_metrics`
//   playground/_output/106_tiled_light_lists/full/10_summary/gate_summary.md   tier table and per-mesh table
// Values derived in the page (percent faster = 1 - ratio, shares of 32 768 pairs) are computed in the
// page code from the numbers below and are labelled as derived there.

export const RUN = {
  // verdict.json: "verdict": "PASS", "passed": 3, "total": 3
  verdict: 'PASS',
  passed: 3,
  total: 3,
  // verdict.json: "finished_utc"
  finished: '2026-11-15 01:25 UTC',
  // verdict.json: provenance.hardware.gpus (the gate requires the RTX 3080; the timed build itself is CPU)
  gpu: 'NVIDIA GeForce RTX 3080 Laptop GPU',
  // verdict.json: provenance.gate_spec.units / criteria (every tier must pass both)
  criteria: 'median ratio < 1 and CI upper < 1, every tier'
}

// verdict.json key_metrics: median_ratio_vs_full_<tier>, ci_upper_vs_full_<tier>,
// aa_pooled_ratio_<tier>, aa_pooled_half_width_<tier>.
// constant / distance columns: gate_summary.md, tier table (reported, never gated).
// triangles: gate_summary.md, per-mesh table, the three meshes of each tier (min - max).
export const TIERS = [
  {
    key: 'T100k',
    ratio: 0.383469005,
    ciUpper: 0.384636561,
    ciLower: 0.3829,
    aaRatio: 0.999857633,
    aaHalf: 0.000633095,
    constant: 1.2370,
    distance: 1.2372,
    triangles: '86 431 - 120 414'
  },
  {
    key: 'T250k',
    ratio: 0.40300643,
    ciUpper: 0.40444298,
    ciLower: 0.4016,
    aaRatio: 1.000275854,
    aaHalf: 0.0006982,
    constant: 1.2365,
    distance: 1.2373,
    triangles: '202 027 - 210 815'
  },
  {
    key: 'T500k',
    ratio: 0.409401135,
    ciUpper: 0.411503885,
    ciLower: 0.4073,
    aaRatio: 1.000199912,
    aaHalf: 0.000615685,
    constant: 1.2379,
    distance: 1.2403,
    triangles: '402 375 - 439 678'
  }
]

// gate_summary.md, per-mesh table (reported, never gated). Columns:
// mesh, tier, worst-seed ratio, tested learned (mean over views), holes learned share (of exact kept pairs).
// Tested exact is 32 768 for every mesh; exact kept is 228-257 pairs per view (0.70-0.78 %).
export const MESH_ROWS = [
  { mesh: 'T100k_3', tier: 'T100k', ratio: 0.4010, tested: 3790.5, holeShare: '1.13 %' },
  { mesh: 'T100k_1', tier: 'T100k', ratio: 0.3835, tested: 3356.0, holeShare: '1.62 %' },
  { mesh: 'T100k_2', tier: 'T100k', ratio: 0.3833, tested: 3221.5, holeShare: '0.79 %' },
  { mesh: 'T250k_3', tier: 'T250k', ratio: 0.4030, tested: 3704.1, holeShare: '1.08 %' },
  { mesh: 'T250k_2', tier: 'T250k', ratio: 0.4320, tested: 4281.5, holeShare: '0.42 %' },
  { mesh: 'T250k_1', tier: 'T250k', ratio: 0.3918, tested: 3529.3, holeShare: '0.98 %' },
  { mesh: 'T500k_3', tier: 'T500k', ratio: 0.4148, tested: 3844.0, holeShare: '1.80 %' },
  { mesh: 'T500k_1', tier: 'T500k', ratio: 0.4043, tested: 3605.6, holeShare: '1.22 %' },
  { mesh: 'T500k_2', tier: 'T500k', ratio: 0.4094, tested: 3641.4, holeShare: '1.26 %' }
]

export const TESTED_EXACT_PAIRS = 32768

// gate_summary.md, per-mesh table: exact kept per view, mean over views (range over meshes).
export const KEPT_EXACT = { min: 227.9, max: 256.9, shareMin: '0.70 %', shareMax: '0.78 %' }
