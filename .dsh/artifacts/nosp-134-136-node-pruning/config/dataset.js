// Every number on this page is copied from the recorded full runs of ideas 134, 135 and 136:
//   playground/_output/<idea>/full/   (verdict.json, 08_score/scores.json, 09_summary/gate_summary.md, state.json,
//   hardware_run.md). Nothing here is a guess. Percentages are computed in the UI as (1 - ratio) * 100.
// All three ideas use idea 100's gate, unchanged: network + back-face GPU time / back-face-only GPU time < 1 on every
// size tier (median and upper end of the 95 % CI).

export const IDEA_ORDER = ['134', '135', '136']
export const SEEDS = ['1337', '2024', '7']
export const TIER_ORDER = ['T100k', 'T250k', 'T500k']

// The run set-up shared by the three ideas (gate text in verdict.json `gate`; draw header in state.json, stage draw).
export const SETUP = {
  meshes: 9, // 3 per tier (scores.json units.<tier>.meshes)
  viewsPerMesh: 108, // state.json masks.<mesh>.<seed>.views
  directions: 36, // state.json source.direction_ids (36 held-out directions)
  shells: 3, // gate text: distance shells 2, 4 and 8
  seeds: 3, // 1337, 2024, 7; the gate takes each mesh's worst seed
  drawsPerQuery: 512, // run_draw.csv header `draws`
  timedRounds: 20, // run_draw.csv header `repeats`
  warmup: 5, // run_draw.csv header `warmup`
  target: '1024 x 1024', // run_draw.csv header width / height
  renderer: 'NVIDIA GeForce RTX 3080 Laptop GPU', // run_draw.csv header `renderer`
  bootstrap: 10000, // gate text
  gateDeclared: '2026-11-13' // verdict.json `detail`
}

// ratio / ciUpper / aa / aaHalf: verdict.json key_metrics (median_ratio_vs_backface_<tier>, ci_upper_vs_backface_<tier>,
//   aa_pooled_ratio_<tier>, aa_pooled_half_width_<tier>). ciLower: gate_summary.md gate table.
// netFull / bfFull: scores.json units.<tier>.reported (net_vs_full, backface_vs_full medians; reported, not gated).
// meshes: scores.json per_mesh.<mesh>.worst_seed_ratio and .triangles.
// t100k1: state.json masks.T100k_1.<seed> (kept_groups_mean of 1464, hole_share_pooled, hole_share_worst_view,
//   inference_us_median).
// attempts: state.json train.T100k_1.1337 (idea 136 lists every attempt) and gate_summary.md "Usable-network retries".
export const IDEAS = {
  134: {
    folder: '134_occlusion_node_pruning_usable',
    short: 'Test on validation views',
    verdict: 'PASS', // verdict.json `verdict`
    passed: 3, // verdict.json `passed`
    total: 3, // verdict.json `total`
    finished: '2026-11-16T03:57:37+00:00', // verdict.json `finished_utc`
    hardware: 'VALID', // hardware_run.md heading
    hardwareNote: 'Every load sample passed.',
    rule: 'A network that decides nothing on its own validation views is retrained with the next seed (at most 3 retries).',
    retries: 'none', // verdict.json `detail`: "Usable-network retries: none."
    outcome:
      'The rule never fired. The T100k_1 seed-1337 network was kept (tau 2.59e-06); on the 108 held-out views it removes nothing. Same result as idea 100; the catalog note says it does not unblock the ideas that read these networks.',
    inferenceUs: [61.8, 338.4], // min and max of inference_us_median over the 27 mesh-seed pairs
    tiers: {
      T100k: { ratio: 0.968832385, ciLower: 0.9653, ciUpper: 0.97228585, aa: 0.999659492, aaHalf: 0.000805808, netFull: 0.6005, bfFull: 0.6198 },
      T250k: { ratio: 0.900233566, ciLower: 0.8953, ciUpper: 0.903226439, aa: 0.999667227, aaHalf: 0.000497917, netFull: 0.5207, bfFull: 0.585 },
      T500k: { ratio: 0.819272491, ciLower: 0.8084, ciUpper: 0.830109819, aa: 0.99993525, aaHalf: 0.000399028, netFull: 0.5039, bfFull: 0.6227 }
    },
    meshes: { T100k_3: 0.5957, T100k_1: 1.0, T100k_2: 0.9688, T250k_3: 0.9044, T250k_2: 0.8726, T250k_1: 0.9002, T500k_3: 0.7667, T500k_1: 0.8193, T500k_2: 0.8911 },
    t100k1: {
      1337: { keptGroups: 1464.0, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 65.5 },
      2024: { keptGroups: 1454.7, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 62.9 },
      7: { keptGroups: 1388.1, holePooled: 0.00019, holeWorst: 0.00833, inferenceUs: 63.6 }
    },
    attempts: [{ seed: 1337, tau: '2.59e-06', result: 'usable (kept)' }]
  },
  135: {
    folder: '135_occlusion_node_pruning_far_usable',
    short: '+ test on far training views',
    verdict: 'PASS',
    passed: 3,
    total: 3,
    finished: '2026-11-16T19:45:40+00:00',
    hardware: 'INVALID',
    hardwareNote:
      'Hardware record INVALID: "measured under foreign load". One load sample was over the 8 % limit (sample 1: 31.4 %). The catalog note places it before training and timing.',
    rule: 'Idea 134 plus the same test on the far views of the training split. Both tests must pass.',
    retries: 'none',
    outcome:
      'The added test did not fire either. The T100k_1 seed-1337 network was kept (tau 2.59e-06) and still removes nothing on the 108 held-out views. The catalog note says the family stays blocked.',
    inferenceUs: [61.8, 351.4],
    tiers: {
      T100k: { ratio: 0.968822463, ciLower: 0.9653, ciUpper: 0.972224408, aa: 0.999872735, aaHalf: 0.000504979, netFull: 0.6009, bfFull: 0.6202 },
      T250k: { ratio: 0.900699592, ciLower: 0.8958, ciUpper: 0.903467843, aa: 0.99989271, aaHalf: 0.000483282, netFull: 0.5204, bfFull: 0.5849 },
      T500k: { ratio: 0.819582051, ciLower: 0.8086, ciUpper: 0.83054738, aa: 0.999724895, aaHalf: 0.000462166, netFull: 0.5037, bfFull: 0.6223 }
    },
    meshes: { T100k_3: 0.5953, T100k_1: 1.0, T100k_2: 0.9688, T250k_3: 0.9045, T250k_2: 0.8726, T250k_1: 0.9007, T500k_3: 0.7665, T500k_1: 0.8196, T500k_2: 0.8919 },
    t100k1: {
      1337: { keptGroups: 1464.0, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 82.8 },
      2024: { keptGroups: 1454.7, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 81.6 },
      7: { keptGroups: 1388.1, holePooled: 0.00019, holeWorst: 0.00833, inferenceUs: 97.6 }
    },
    attempts: [{ seed: 1337, tau: '2.59e-06', result: 'usable (kept)' }]
  },
  136: {
    folder: '136_occlusion_node_pruning_cap_usable',
    short: '+ test on the held-out views',
    verdict: 'PASS',
    passed: 3,
    total: 3,
    finished: '2026-11-17T00:20:00+00:00',
    hardware: 'INVALID',
    hardwareNote:
      'Hardware record INVALID: "measured under foreign load". Load samples 7 to 10 were over the 8 % limit (10.8 to 27.9 %). The catalog note places them during training, before the timing.',
    rule: 'Idea 135 plus the same test on the held-out far cap views themselves. All three tests must pass.',
    retries: 'T100k_1 seed 1337: 3 retries, kept train seed 1340', // verdict.json `detail`
    outcome:
      'The rule fired once. T100k_1 seed 1337 was retrained three times; train seed 1340 was kept (tau 1.56e-05). It now removes a few groups on some held-out views (mean 1462.8 of 1464 groups kept). A held-out view now helps choose the network (owner decision 56).',
    inferenceUs: [61.4, 306.4],
    tiers: {
      T100k: { ratio: 0.969099717, ciLower: 0.9657, ciUpper: 0.972455258, aa: 0.999941867, aaHalf: 0.000710735, netFull: 0.601, bfFull: 0.6202 },
      T250k: { ratio: 0.900936608, ciLower: 0.896, ciUpper: 0.903741507, aa: 0.999560864, aaHalf: 0.000486568, netFull: 0.5207, bfFull: 0.5846 },
      T500k: { ratio: 0.819287654, ciLower: 0.8082, ciUpper: 0.830226027, aa: 1.000289733, aaHalf: 0.000515974, netFull: 0.5039, bfFull: 0.6227 }
    },
    meshes: { T100k_3: 0.5955, T100k_1: 0.9998, T100k_2: 0.9691, T250k_3: 0.9047, T250k_2: 0.8731, T250k_1: 0.9009, T500k_3: 0.7665, T500k_1: 0.8193, T500k_2: 0.8916 },
    t100k1: {
      1337: { keptGroups: 1462.8, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 110.3 },
      2024: { keptGroups: 1454.7, holePooled: 0.0, holeWorst: 0.0, inferenceUs: 94.6 },
      7: { keptGroups: 1388.1, holePooled: 0.00019, holeWorst: 0.00833, inferenceUs: 83.3 }
    },
    attempts: [
      { seed: 1337, tau: '2.59e-06', result: 'rejected: keeps everything on the held-out views' },
      { seed: 1338, tau: '7.54e-06', result: 'rejected: keeps everything on the held-out views' },
      { seed: 1339, tau: '4.05e-06', result: 'rejected: keeps everything on the held-out views' },
      { seed: 1340, tau: '1.56e-05', result: 'usable (kept)' }
    ]
  }
}

// Mesh sizes, scores.json per_mesh.<mesh>.triangles (same in the three runs).
export const MESH_TRIANGLES = {
  T100k_3: 86431, T100k_1: 92507, T100k_2: 120414,
  T250k_3: 202027, T250k_2: 208739, T250k_1: 210815,
  T500k_3: 402375, T500k_1: 403068, T500k_2: 439678
}

export const COUNTED = [
  'Counted: GPU time of drawing the kept triangles, 512 draws per timer query, 20 timed rounds, 1024 x 1024 target, RTX 3080 Laptop.',
  'Both sides use exact back-face culling at the camera position. Ours also drops the groups the network removed.',
  'Not counted: the network\'s own time. It is reported only (CPU, Python, ONNX, one call per view).',
  'Not counted: training time, label rays, upload time.',
  'Holes (visible groups removed) are reported only. They are not part of the gate.',
  'Control: two uploads of the whole mesh timed against each other (A/A) must agree within 0.25 %.'
]

export const CAVEATS = [
  'The scene shows one of the 9 measured meshes, T100k_1. It is the weakest one: its worst-seed ratio is 1.0000 (134, 135) and 0.9998 (136), so no measurable gain on this mesh. The tier numbers come from all 3 meshes of a tier.',
  'Each disc is one group of about 64 triangles, placed at the group\'s recorded centre with its recorded normal and area. The triangles themselves are not on the page (down-sampled extract).',
  'Back-face culling is done per triangle on the GPU. The page cannot show it per disc; it shows the recorded triangle counts instead.',
  '"Marked visible" is the recorded ray label of the run (16384 rays per view), not an exact visibility test.',
  'Ideas 135 and 136 have a hardware record marked INVALID (foreign load). Their verdict.json still says PASS; the page shows both.',
  'The verdict cards report integrity as "not checked".',
  'The baseline, back-face culling, is free on a GPU. The network sees only the camera position: a moved object or a changed mesh needs new labels and training.',
  'One laptop, one GPU model, default material, hot buffers.'
]

export const SOURCES = [
  'playground/_output/<idea>/full/verdict.json (verdict, passed, key_metrics, detail)',
  'playground/_output/<idea>/full/09_summary/gate_summary.md (CI lower, retries table, limits)',
  'playground/_output/<idea>/full/08_score/scores.json (per mesh, reported ratios)',
  'playground/_output/<idea>/full/state.json (masks, train attempts, draw header)',
  'playground/_output/<idea>/full/hardware_run.md (VALID / INVALID)',
  'playground/_output/<idea>/full/06_masks/T100k_1/viewmask_seed<S>.bin (removed groups per view)',
  'playground/_output/<idea>/full/07_draw/T100k_1/run_draw.csv (triangles and GPU time per view)',
  'playground/_output/136_.../full/04_labels/T100k_1/labels_cap_visible.bin (visible groups per view)',
  'playground/_output/136_.../full/03_tree/T100k_1/tree.npz (tree boxes)',
  'playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/T100k_1/groups.csv (group centre, normal, area)',
  'playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_1/poses.csv (camera positions)',
  'doc/ideas/catalog.json (gate notes of 134, 135, 136)'
]

// ---- text of the guided page ----
// Where and when a network is used: the sentence is in index.html ("Network at run time"). Sources: idea 100's README
// (stage `masks`: "per held-out view: timed ONNX inference (reported), the walk"; "ONNX inference time per view (CPU,
// Python, onnxruntime)", reported, never gated); ideas 134-136 reuse those stages unchanged and add only the
// usable-network rule in the train stage.

// The three view sets the usable-network rule can test on. Idea 134 uses the first, 135 the first two, 136 all three.
export const RULE_CHECKS = ['its own validation views', 'far training views', 'the held-out test views']
export const RULE_COUNT = { 134: 1, 135: 2, 136: 3 }
export const RULE_RESULT = {
  134: 'Rule never fired. Every network was kept.',
  135: 'Rule never fired. Every network was kept.',
  136: 'Rule fired once: network 1 of this mesh was trained again 3 times, the 4th try was kept. A test view now helps choose the network.'
}

// The three steps of the tour. `scene` is applied when the step is entered (js/main.js).
export const TOUR = [
  {
    title: 'The problem',
    text: 'From any camera, most of a mesh cannot be seen (grey). The whole mesh is sent to the GPU anyway.',
    tryIt: 'Drag to turn the mesh: the green part changes, the amount drawn does not.',
    scene: { arm: 'whole', shell: 0, boxes: false }
  },
  {
    title: 'What we do',
    text: 'The mesh is cut into a tree of boxes. For each camera view, a small network marks the tree nodes to skip (red). Only the rest is drawn.',
    tryIt: 'Scroll to move the camera farther away: more is skipped.',
    scene: { arm: 'ours', shell: 2, seed: '7', boxes: true, best: true }
  },
  {
    title: 'The result',
    text: 'All three ideas pass on all 3 mesh sizes. They differ in one rule only, and only idea 136 changes a network: network 1 of this mesh.',
    tryIt: 'Switch between 134, 135 and 136: only in 136 does network 1 skip anything.',
    scene: { arm: 'ours', shell: 2, seed: '1337', boxes: false, best: true, bestIdea: '136' }
  }
]

// How the other example pages use a network (owner's wording, todo `babylon-pages-say-where-the-network-is`).
export const OTHER_PAGES = [
  { name: 'Ideas 134-136 (this page)', text: 'The network runs once per camera view.', href: '' },
  { name: 'Idea 145, table', text: 'Filled before the run; never a network at run time.', href: '../nosp-145-table-vs-live-occlusion/index.html' },
  { name: 'Idea 125, live cache', text: 'Filled while running; the network runs only on a miss.', href: '../nosp-125-live-cache-rebuilt/index.html' },
  { name: 'Onion cache', text: 'Stored answers with a safe zone around each.', href: '' }
]

export const PAGE_NOTES = [
  'Each disc is one leaf of the mesh tree: a group of about 64 triangles, at its recorded centre, with its recorded normal and area. The triangles themselves are not on the page.',
  'Green / grey, red and yellow are the recorded marks of the run for the nearest of the 108 recorded test cameras. Turning or zooming picks another recorded camera; nothing is computed on the page.',
  'The test cameras all look from above, at 3 distances. The page camera stays above the mesh too, but closer than the recorded distances, so the mesh stays readable.',
  'The wire boxes are the recorded tree boxes at one depth. The page does not know which box the network skipped, only which leaves.'
]
