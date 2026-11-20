// The recorded numbers this page prints. Each value is copied from the run's own summary file; the `line` fields
// are the line numbers of that file. Ratios are frame time against draw-everything: below 1 is faster. "lo" and
// "hi" are the 95 % bootstrap range over the nine camera paths. Nothing on this page is computed by the 3D scene.

export const SRC_SUMMARY = 'playground/_output/166_real_scene_harness/full/08_summary/gate_summary.md'
export const SRC_README = 'playground/166_real_scene_harness/README.md'
export const SRC_DECISIONS = '.ignore/owner_decisions.md, items 166, 167, 168 and 189'

// One block per scene size. us = frame time in microseconds (mean over the nine paths). drawn = objects drawn,
// as the summary prints it: for the pyramid arm this is the frustum-kept count, not what the GPU drew (item 168).
export const SIZES = [
  {
    size: 10,
    triangles: '2.26 million',
    removedByFrustum: 50.7,
    line: 38,
    rows: [
      { arm: 'Draw everything', ratio: 1, lo: 1, hi: 1, us: 216.8, drawn: 10.0, line: 9 },
      { arm: 'Per-object frustum culling', ratio: 0.6021, lo: 0.5239, hi: 0.6752, us: 132.3, drawn: 4.93, line: 10 },
      { arm: 'Frustum + pyramid', ratio: 0.9044, lo: 0.8442, hi: 0.9604, us: 197.2, drawn: 4.93, line: 11 }
    ],
    control: { error: 0.00073, halfWidth: 0.00271, line: 26 }
  },
  {
    size: 40,
    triangles: '9.17 million',
    removedByFrustum: 57.9,
    line: 39,
    rows: [
      { arm: 'Draw everything', ratio: 1, lo: 1, hi: 1, us: 884.8, drawn: 40.0, line: 13 },
      { arm: 'Per-object frustum culling', ratio: 0.5352, lo: 0.4571, hi: 0.608, us: 477.1, drawn: 16.84, line: 14 },
      { arm: 'Frustum + pyramid', ratio: 0.607, lo: 0.5283, hi: 0.6815, us: 540.7, drawn: 16.84, line: 15 }
    ],
    control: { error: 0.00067, halfWidth: 0.00151, line: 27 }
  },
  {
    size: 160,
    triangles: '38.1 million',
    removedByFrustum: 71.6,
    line: 40,
    rows: [
      { arm: 'Draw everything', ratio: 1, lo: 1, hi: 1, us: 3419.9, drawn: 160.0, line: 17 },
      { arm: 'Per-object frustum culling', ratio: 0.3517, lo: 0.2696, hi: 0.4348, us: 1222.4, drawn: 45.45, line: 18 },
      { arm: 'Frustum + pyramid', ratio: 0.372, lo: 0.2888, hi: 0.4555, us: 1291.7, drawn: 45.45, line: 19 }
    ],
    control: { error: 0.00129, halfWidth: 0.00185, line: 28 }
  }
]

// Share of objects in view, mean over the frames of each camera path set, per size (README, "Camera paths"
// table). The second number in brackets is the share of frames with no object in view.
export const SHARES = [
  { size: 10, mix: 57.9, slow: 27.8, fast: 58.7, inplace: 19.6, empty: [0, 0, 0, 2.3], line: 76 },
  { size: 40, mix: 44.3, slow: 39.8, fast: 39.8, inplace: 40.5, empty: [0, 0, 0, 0], line: 77 },
  { size: 160, mix: 33.5, slow: 18.9, fast: 31.5, inplace: 30.6, empty: [0, 0, 0, 0], line: 78 }
]

// Untimed check of the pyramid's removals (item 168, read from the run's logs over 300 frames per path).
export const PYRAMID_UNTIMED = {
  walkPath: { frustum: 5.35, pyramid: 5.08, line: 1219 },
  slowPath: { frustum: 3.22, pyramid: 2.77, line: 1219 },
  visibleDropped: 0
}

// Untimed on-screen check in a copy (item 189, 10 objects, three paths, 128 frames each).
export const ONSCREEN_CHECK = {
  wrongMesh: 0,
  differingPixels: 0,
  pyramidExtraRemoved: 0,
  line: 1261
}
