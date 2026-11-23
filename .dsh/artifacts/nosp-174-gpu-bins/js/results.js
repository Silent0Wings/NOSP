// The recorded numbers this page prints. Each value is copied from the record; the `line` fields are line numbers of
// the file named beside them. Ratios are against a baseline: below 1 is faster. Nothing here is computed by the 3D scene.

export const SRC_174 = 'winning_ideas/_output/174_scene_table_gpu_bins_pass/full/06_summary/gate_summary.md'
export const SRC_173 = 'playground/_output/173_scene_table_gpu_bins/full/06_summary/gate_summary.md'
export const SRC_GRAD = 'winning_ideas/174_scene_table_gpu_bins_pass/GRADUATION.md'
export const SRC_OWNER = '.ignore/owner_decisions.md, items 185, 186, 196, 200, 201, 203 and 204'

// Frame time per frame in microseconds (median of the timed rounds), walk-through mix, full run of idea 174.
// Lines of SRC_174: frustum culling, table alone (t145), GPU bins (t147_gpu), upper limit (t147_oracle), processor bins
// (t147), draw everything. The upper limit knows the camera path in advance: a bound, not a method.
export const FRAME = {
  10: { drawAll: 228.9, frustum: 149.0, table: 119.4, gpu: 132.8, upper: 106.8, processor: 238.1, line: { drawAll: 47, frustum: 48, table: 50, gpu: 53, upper: 52, processor: 51 } },
  40: { drawAll: 891.6, frustum: 487.6, table: 385.8, gpu: 377.7, upper: 344.8, processor: 855.1, line: { drawAll: 54, frustum: 55, table: 57, gpu: 60, upper: 59, processor: 58 } },
  160: { drawAll: 3417.7, frustum: 1295.4, table: 1043.4, gpu: 990.7, upper: 937.7, processor: 2363.0, line: { drawAll: 61, frustum: 62, table: 64, gpu: 67, upper: 66, processor: 65 } }
}

// Gate of idea 174 (SRC_174 lines 13 to 15): the GPU-bins arm against frustum culling and against drawing everything.
// medians and the 95 % upper end, worst of the three seeds. Below 1 is faster.
export const GATE = {
  10: { medDraw: 0.5856, upDraw: 0.6316, medFrustum: 0.8995, upFrustum: 0.944, line: 13 },
  40: { medDraw: 0.4252, upDraw: 0.5632, medFrustum: 0.7804, upFrustum: 0.7885, line: 14 },
  160: { medDraw: 0.2913, upDraw: 0.3775, medFrustum: 0.7649, upFrustum: 0.7855, line: 15 }
}

// "Is the GPU bin test worth it?" (SRC_174 lines 23 to 25): the GPU-bins arm against the table alone (winner 168),
// the processor bins (t147, winner 147's bins on the host) and the upper limit.
export const WORTH = {
  10: { vsTable: 1.1176, vsTableUp: 1.1508, vsProcessor: 0.5625, vsProcessorUp: 0.6075, vsUpper: 1.2459, vsUpperUp: 1.2966, line: 23 },
  40: { vsTable: 0.9861, vsTableUp: 1.0143, vsProcessor: 0.4507, vsProcessorUp: 0.4826, vsUpper: 1.0975, vsUpperUp: 1.111, line: 24 },
  160: { vsTable: 0.9522, vsTableUp: 0.9592, vsProcessor: 0.4217, vsProcessorUp: 0.4256, vsUpper: 1.059, vsUpperUp: 1.0679, line: 25 }
}

// Walk-through rows against frustum culling (SRC_174 column "vs obj_frustum"): the table alone, and the processor bins.
export const VS_FRUSTUM_WALK = {
  table: { 10: { r: 0.8003, line: 50 }, 40: { r: 0.7995, line: 57 }, 160: { r: 0.799, line: 64 } },
  processor: { 10: { r: 1.5666, line: 51 }, 40: { r: 1.7694, line: 58 }, 160: { r: 1.8402, line: 65 } }
}

// Work of the GPU pass per frame, walk-through mix (SRC_174 lines 53, 60, 67): entries the pass writes (one per bin
// entry of every kept object, zero counts included) and draw commands with a non-zero count.
export const PASS_WORK = {
  10: { touched: 21236, drawn: 16776, line: 53 },
  40: { touched: 90322, drawn: 71438, line: 60 },
  160: { touched: 278632, drawn: 220798, line: 67 }
}

// Index ranges per frame of the processor version and the table alone, measured in idea 173 (SRC_173 lines 26 to 27,
// 32 to 33, 38 to 39): the processor version merges its bins into ranges; the GPU pass does not merge.
export const RANGES = {
  10: { table: 1235.65, processor: 1972.74, line: 26 },
  40: { table: 3884.61, processor: 6428.76, line: 32 },
  160: { table: 17228.45, processor: 27794.2, line: 38 }
}

// Idea 173 (a measurement, not a method): the upper limit against the table alone and against frustum culling
// (SRC_173 lines 15 to 17), walk-through mix.
export const BOUND_173 = {
  10: { vsTable: 0.8968, vsFrustum: 0.7252, line: 15 },
  40: { vsTable: 0.902, vsFrustum: 0.7292, line: 16 },
  160: { vsTable: 0.9009, vsFrustum: 0.7309, line: 17 }
}

// Slow path set, S10 (SRC_174 lines 73 to 79): the table alone is faster than the GPU bins there.
export const SLOW_S10 = { frustum: 89.5, table: 71.9, gpu: 82.3, processor: 139.9, line: 74 }

// Wrongly hidden pixels of the GPU-bins arm at 10 objects (SRC_174 line 101): reported only, never a criterion.
export const HIDDEN_PIXELS_S10 = { pixels: 5.208, line: 101 }

// Winner 168 (the processor bins were its second arm, failed in the scene): owner decision item 185.
export const SRC_185 = 'Winner 168 run (my decision, item 185): its second arm, winner 147 bins on the processor, is 62 % to 99 % slower than frustum culling.'
