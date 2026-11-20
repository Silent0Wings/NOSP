// The recorded numbers this page prints. Each value is copied from the winner's own summary file; the `line`
// fields are the line numbers of that file. Ratios are frame time against a baseline: below 1 is faster.
// Nothing on this page is computed by the 3D scene.

export const SRC_171 = 'winning_ideas/_output/171_scene_visibility_caches_fixed/full/06_summary/gate_summary.md'
export const SRC_168 = 'winning_ideas/_output/168_scene_stored_tables/full/06_summary/gate_summary.md'
export const SRC_174 = 'winning_ideas/_output/174_scene_table_gpu_bins_pass/full/06_summary/gate_summary.md'

// Gate of winner 171 (lines 9 to 11). medFrustum and upFrustum are against per-object frustum culling,
// medDraw and upDraw against drawing everything. "worst size" is the scene size where the arm does least.
export const GATE_171 = [
  { arm: 'v3', medDraw: 0.4484, upDraw: 0.4877, medFrustum: 0.6675, upFrustum: 0.913, line: 9 },
  { arm: 'v2', medDraw: 0.4569, upDraw: 0.5168, medFrustum: 0.6864, upFrustum: 0.8747, line: 10 },
  { arm: 'onion4', medDraw: 0.4211, upDraw: 0.463, medFrustum: 0.6479, upFrustum: 0.8831, line: 11 }
]

// Gate of winner 168 (lines 11 and 12).
export const GATE_168 = [
  { arm: 't145', medDraw: 0.5307, upDraw: 0.5901, medFrustum: 0.8242, upFrustum: 0.8361, pass: true, line: 11 },
  { arm: 't147', medDraw: 1.066, upDraw: 1.3423, medFrustum: 1.9861, upFrustum: 2.5372, pass: false, line: 12 }
]

// Winner 174 (the GPU bin test on top of winner 168's table), walk-through mix, worst of seeds. Ratios: below 1 is faster.
// medFrustum and upFrustum: against per-object frustum culling (the Gate table, lines 13 to 15, median and 95 % upper end).
// medT145 and upT145: against winner 168's table alone, t145 (the "Is the GPU bin test worth it?" table, lines 23 to 25).
export const GATE_174 = [
  { size: 10, medFrustum: 0.8995, upFrustum: 0.944, medT145: 1.1176, upT145: 1.1508, line: 13 },
  { size: 40, medFrustum: 0.7804, upFrustum: 0.7885, medT145: 0.9861, upT145: 1.0143, line: 14 },
  { size: 160, medFrustum: 0.7649, upFrustum: 0.7855, medT145: 0.9522, upT145: 0.9592, line: 15 }
]

// Visible pixels of winner 171 wrongly hidden (drawn-pixel check, scene S10, path mix_1, reported only).
export const PIXELS_171_S10 = [
  { arm: 'v3', pixels: 0.391, line: 27 },
  { arm: 'v2', pixels: 0.126, line: 28 },
  { arm: 'onion4', pixels: 0.09, line: 29 }
]

// Visible pixels wrongly hidden by winner 168's t145 (drawn-pixel check, reported only).
export const PIXELS_168 = [
  { size: 10, pixels: 5.208, line: 108 },
  { size: 40, pixels: 4.105, line: 112 },
  { size: 160, pixels: 1.712, line: 110 }
]

// Walk-through path set, one block per scene size. us = frame time in microseconds; vsDraw and vsFrustum are the
// ratios the summary gives (null where the summary shows "-"). Lines are of the summary file.
export const WALK_171 = {
  10: [
    { arm: 'Draw everything', us: 228.9, line: 39 },
    { arm: 'Frustum culling', us: 149.0, vsDraw: 0.6508, line: 40 },
    { arm: 'Frustum + cache, v3', us: 101.3, vsDraw: 0.4369, vsFrustum: 0.6378, line: 42 },
    { arm: 'Frustum + cache, v2', us: 105.3, vsDraw: 0.4537, vsFrustum: 0.6858, line: 43 },
    { arm: 'Frustum + cache, onion4', us: 97.0, vsDraw: 0.4183, vsFrustum: 0.6126, line: 44 }
  ],
  40: [
    { arm: 'Draw everything', us: 872.9, line: 45 },
    { arm: 'Frustum culling', us: 453.1, vsDraw: 0.5157, line: 46 },
    { arm: 'Frustum + cache, v3', us: 285.8, vsDraw: 0.3319, vsFrustum: 0.5783, line: 48 },
    { arm: 'Frustum + cache, v2', us: 270.0, vsDraw: 0.3097, vsFrustum: 0.5875, line: 49 },
    { arm: 'Frustum + cache, onion4', us: 260.6, vsDraw: 0.3013, vsFrustum: 0.5473, line: 50 }
  ],
  160: [
    { arm: 'Draw everything', us: 3475.6, line: 51 },
    { arm: 'Frustum culling', us: 1512.3, vsDraw: 0.4323, line: 52 },
    { arm: 'Frustum + cache, v3', us: 945.1, vsDraw: 0.2707, vsFrustum: 0.6481, line: 54 },
    { arm: 'Frustum + cache, v2', us: 957.2, vsDraw: 0.2738, vsFrustum: 0.6384, line: 55 },
    { arm: 'Frustum + cache, onion4', us: 959.5, vsDraw: 0.2745, vsFrustum: 0.6405, line: 56 }
  ]
}

export const WALK_168 = {
  10: [
    { arm: 'Draw everything', us: 228.7, line: 28 },
    { arm: 'Frustum culling', us: 148.8, line: 29 },
    { arm: '145 table (t145)', us: 119.5, vsDraw: 0.5228, vsFrustum: 0.8012, line: 31 },
    { arm: '147 table with bins (t147)', us: 240.9, vsDraw: 1.0533, vsFrustum: 1.6219, line: 32 }
  ],
  40: [
    { arm: 'Draw everything', us: 886.0, line: 33 },
    { arm: 'Frustum culling', us: 459.0, line: 34 },
    { arm: '145 table (t145)', us: 363.9, vsDraw: 0.4118, vsFrustum: 0.8065, line: 36 },
    { arm: '147 table with bins (t147)', us: 848.3, vsDraw: 0.9608, vsFrustum: 1.8684, line: 37 }
  ],
  160: [
    { arm: 'Draw everything', us: 3461.4, line: 38 },
    { arm: 'Frustum culling', us: 1506.8, line: 39 },
    { arm: '145 table (t145)', us: 1216.3, vsDraw: 0.3488, vsFrustum: 0.8147, line: 41 },
    { arm: '147 table with bins (t147)', us: 3228.0, vsDraw: 0.9301, vsFrustum: 1.9401, line: 42 }
  ]
}
