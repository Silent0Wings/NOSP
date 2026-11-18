// Every measured number on this page is copied from the idea 125 full run (frozen, read-only):
//   playground/_output/125_occlusion_live_cache_rebuilt/full/
// Each value names its file and key. Nothing here is a guess; percentages are computed from these in the ui files.

const OUT = 'playground/_output/125_occlusion_live_cache_rebuilt/full/'

export const RUN = {
  verdict: 'PASS', // verdict.json `verdict`
  passed: 3, // verdict.json `passed`
  total: 3, // verdict.json `total`
  mode: 'full', // verdict.json `mode`
  finished: '2026-11-17T22:46:52+00:00', // verdict.json `finished_utc`
  hardwareRecord: 'VALID', // playground/125_occlusion_live_cache_rebuilt/README.md card: "full run, hardware record VALID"
  cpu: 'AMD Ryzen 9 5900HS', // verdict.json `provenance.hardware.cpu`
  gpu: 'NVIDIA GeForce RTX 3080 Laptop GPU', // verdict.json `provenance.hardware.gpus`, and every tool.log `renderer`
  unearned: true, // verdict.json `detail`: "UNEARNED (verdict kept)", the fixed mask is faster in every tier
  graduated: '2026-11-17', // playground/125_occlusion_live_cache_rebuilt/GRADUATED.md
  integrity: 'BROKEN, owner override', // GRADUATED.md "integrity BROKEN"; README card: graduated "with an owner override"
  hitShare: 0.9943 // gate_summary.md per-mesh table: hit share 0.9943 on 7 of 9 meshes (0.9939 and 0.9899 on the others)
}

// The run's shape. gate_summary.md (gate paragraph and the CI line) and configs/live_cache_rebuilt.json.
export const SHAPE = {
  meshes: 9, // 3 per tier (gate table, `meshes`)
  pathsPerMesh: 8,
  framesPerPath: 240,
  seeds: 3, // net_seed1337, net_seed2024, net_seed7; the worst per mesh is taken
  stepRad: 0.03, // direction step per frame (the gate speed)
  warmup: 5, // config `warmup`
  repeats: 20, // config `repeats` (timed rounds)
  drawsPerQuery: 64, // gate_summary.md "draws per query 64"
  cacheSlots: 512, // config `cache_slots`
  bootstrap: 10000,
  image: '1024 x 1024' // run_frames.csv header `width` `height`
}

// Per size tier. verdict.json `key_metrics` unless a comment says gate_summary.md.
export const TIERS = [
  {
    tier: 'T100k',
    meshes: 3,
    ratio: 0.843137622, // median_ratio_vs_full_T100k
    ciLower: 0.8266, // gate_summary.md gate table, CI lower
    ciUpper: 0.858799043, // ci_upper_vs_full_T100k
    gpuOnly: 0.7757, // gate_summary.md "Reported, never gated", live GPU only / full
    cpuShare: 0.073037195, // cpu_share_of_full_T100k
    constant: 0.247298967, // constant_ratio_vs_full_T100k
    allCells: 1.0, // gate_summary.md "Reported, never gated", all cells / full
    aa: 1.000205761, // aa_pooled_ratio_T100k
    aaHalf: 0.000127275, // aa_pooled_half_width_T100k
    fallback: 0.000115741 // fallback_share_T100k
  },
  {
    tier: 'T250k',
    meshes: 3,
    ratio: 0.870777573,
    ciLower: 0.8571,
    ciUpper: 0.884326702,
    gpuOnly: 0.8173,
    cpuShare: 0.055053043,
    constant: 0.10050366,
    allCells: 1.0,
    aa: 1.000019183,
    aaHalf: 0.000019113,
    fallback: 0.0
  },
  {
    tier: 'T500k',
    meshes: 3,
    ratio: 0.747118085,
    ciLower: 0.7376,
    ciUpper: 0.758034536,
    gpuOnly: 0.7046,
    cpuShare: 0.046632501,
    constant: 0.195932822,
    allCells: 1.0,
    aa: 1.000022988,
    aaHalf: 0.000024659,
    fallback: 0.001388889
  }
]

// Per mesh. gate_summary.md "Per mesh at the gate speed (reported)": triangles, engine, hit / fallback share, and the
// mean inference and walk-and-mask time of the misses that ran (ns). `worst` is the largest counted ratio of the three
// net arms in "Counted per net arm" (the worst seed, which is what the gate uses).
export const MESHES = [
  { mesh: 'T100k_3', tier: 'T100k', triangles: 86431, engine: 'FP16', hit: 0.9943, fallback: 0.0, inferNs: 20569.697, walkNs: 44175.7576, worst: 0.5863 },
  { mesh: 'T100k_1', tier: 'T100k', triangles: 92507, engine: 'INT8', hit: 0.9939, fallback: 0.0003, inferNs: 21075.7576, walkNs: 77533.3333, worst: 1.0812 },
  { mesh: 'T100k_2', tier: 'T100k', triangles: 120414, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 20581.8182, walkNs: 100024.2424, worst: 0.8431 },
  { mesh: 'T250k_3', tier: 'T250k', triangles: 202027, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 23042.4242, walkNs: 161854.5455, worst: 0.8882 },
  { mesh: 'T250k_2', tier: 'T250k', triangles: 208739, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 22330.303, walkNs: 171418.1818, worst: 0.8708 },
  { mesh: 'T250k_1', tier: 'T250k', triangles: 210815, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 23000.0, walkNs: 182069.697, worst: 0.8658 },
  { mesh: 'T500k_3', tier: 'T500k', triangles: 402375, engine: 'FP16', hit: 0.9899, fallback: 0.0042, inferNs: 26776.4706, walkNs: 348961.7647, worst: 0.7195 },
  { mesh: 'T500k_1', tier: 'T500k', triangles: 403068, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 23878.7879, walkNs: 350412.1212, worst: 0.7471 },
  { mesh: 'T500k_2', tier: 'T500k', triangles: 439678, engine: 'INT8', hit: 0.9943, fallback: 0.0, inferNs: 23630.303, walkNs: 390196.9697, worst: 0.8602 }
]

// What the frame cost adds up. gate_summary.md gate paragraph and the run_frames.csv header ("cpu_ns: ...").
export const COUNTED = [
  'The cache lookup, every frame (CPU).',
  'On a miss: building the 5 camera inputs, the network (native C++, INT8 or FP16 output layer), the tree walk to the mask, the draw ranges, the upload.',
  'The GPU time of drawing the kept cells.',
  'All of it divided by the GPU time of drawing the whole mesh: same frames, same run.'
]
export const NOT_COUNTED = [
  'The CPU time of issuing the draw call (reported in the run, not added; the gate was declared that way).',
  'Training the network and building the tree (done once, before the timed frames).'
]

// gate_summary.md "What this does not say", verdict.json `detail`, GRADUATED.md.
export const CAVEATS = [
  'Holes are not measured: nothing here checks that a skipped cell was really hidden. By the owner’s decision holes are not a pass / fail point.',
  'A fixed mask (one mask for every camera, no cache, no network) is faster still: 75-90 % faster than the whole mesh. The gate’s own rule records this PASS as "unearned"; the owner reads it as a speed win against the whole mesh.',
  'One mesh of nine (T100k_1) is 8.1 % slower than the whole mesh with its worst seed; the gate takes the middle mesh of each tier.',
  'CPU work and GPU draw are added as if they never overlap; a real frame overlaps them.',
  'The camera paths are synthetic, and only 8 per mesh, so the confidence range is wide by construction.',
  'Only one camera speed is timed (0.03 rad per frame).',
  'On T500k_3 a few misses (0.42 % of frames) drew the previous mask because the time budget was spent.',
  'The integrity mark of this idea is BROKEN; it graduated with a recorded owner override.',
  'The bunny is not one of the nine measured meshes, and which of its cells are skipped is an illustration.'
]

export const SOURCES = [
  [OUT + 'verdict.json', 'verdict, tier ratios, CI upper, A/A, fixed-mask ratio, CPU share, fallback share, hardware'],
  [OUT + '11_summary/gate_summary.md', 'CI lower, GPU-only ratio, per-mesh table, engine pick, limits'],
  [OUT + '09_live/speed_0/T100k_2/run_frames.csv', 'per-frame hit, kept triangles, ranges, CPU and GPU time (arm net_seed7), cache constants'],
  [OUT + '07_paths/speed_0/T100k_2/camera_paths.csv', 'the 8 camera paths (1920 positions)'],
  ['playground/125_occlusion_live_cache_rebuilt/README.md and GRADUATED.md', 'the gate text, the owner’s reading, graduation'],
  ['playground/125_occlusion_live_cache_rebuilt/scripts/live_rebuilt_core.py', 'the cache rule: ball radius and the "inside the ball" hit']
]
