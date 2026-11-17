// Every measured number on this page is copied from the idea 119 full run:
//   playground/_output/119_reflection_probe_choice/full/
// Each value names its file and key. Nothing here is a guess; derived percentages are computed in ui/panel.js.

// verdict.json (top level) and hardware_run.md. The run is PASS, 3 of 3 tiers.
export const RUN = {
  verdict: 'PASS', // verdict.json `verdict`
  passed: 3, // verdict.json `passed`
  total: 3, // verdict.json `total`
  mode: 'full', // verdict.json `mode`
  finished: '2026-11-16T00:41:32+00:00', // verdict.json `finished_utc`
  hardwareRecord: 'VALID', // hardware_run.md, heading "Measured run: VALID"
  cpu: 'AMD Ryzen 9 5900HS', // verdict.json `provenance.hardware.cpu`
  gpu: 'NVIDIA GeForce RTX 3080 Laptop GPU', // verdict.json `provenance.hardware.gpus` (second entry)
  detail: 'every tier must satisfy median_ratio_vs_nearest < 1 and ci_upper_vs_nearest < 1: 3/3 pass', // verdict.json `detail`
  gateStatus: '[ambigious] [need revision]' // verdict.json `detail` and gate_summary.md (owner has not confirmed the redesigned gate)
}

// Per size tier. Gate quantities (verdict.json `key_metrics`):
//   quality_ratio_vs_nearest_<tier>  = 0.8968 / 0.8554 / 0.9003. NOTE: the key says "nearest", but
//     gate_summary.md (gate table, "quality learned / best constant") shows that these values are learned / best constant probe.
//   ci_upper_vs_nearest_<tier>       = CI upper, same naming note as above (gate_summary.md, CI upper column).
//   aa_quality_ratio_<tier>          = A/A determinism control (verdict.json `aa_quality_ratio_T100k` etc.).
// Values from gate_summary.md, "Reported beside the gate" and the gate table (not in key_metrics):
//   learned / nearest-to-camera (quality), learned / blend baseline (quality), learned / blend (GPU time),
//   and CI lower (gate table, CI lower column).
export const TIERS = [
  {
    tier: 'T100k',
    meshes: 3, // gate_summary.md, gate table, `meshes`
    quality: 0.896823356, // verdict.json key_metrics.quality_ratio_vs_nearest_T100k (= learned / best constant, see note)
    ciLower: 0.8602, // gate_summary.md gate table, CI lower
    ciUpper: 0.932545616, // verdict.json key_metrics.ci_upper_vs_nearest_T100k
    aa: 1.0, // verdict.json key_metrics.aa_quality_ratio_T100k
    vsNearest: 0.7669, // gate_summary.md "Reported beside the gate", learned / nearest-to-camera (quality), row T100k
    vsBlend: 0.6332, // gate_summary.md "Reported beside the gate", learned / blend baseline (quality), row T100k
    timeVsBlend: 1.0003 // gate_summary.md "Reported beside the gate", learned / blend (GPU time), row T100k
  },
  {
    tier: 'T250k',
    meshes: 3,
    quality: 0.855402147, // verdict.json key_metrics.quality_ratio_vs_nearest_T250k
    ciLower: 0.8078, // gate_summary.md gate table
    ciUpper: 0.903784332, // verdict.json key_metrics.ci_upper_vs_nearest_T250k
    aa: 1.0, // verdict.json key_metrics.aa_quality_ratio_T250k
    vsNearest: 0.7198, // gate_summary.md, row T250k
    vsBlend: 0.589, // gate_summary.md, row T250k
    timeVsBlend: 1.0002 // gate_summary.md, row T250k
  },
  {
    tier: 'T500k',
    meshes: 3,
    quality: 0.900260648, // verdict.json key_metrics.quality_ratio_vs_nearest_T500k
    ciLower: 0.847, // gate_summary.md gate table
    ciUpper: 0.942819629, // verdict.json key_metrics.ci_upper_vs_nearest_T500k
    aa: 1.0, // verdict.json key_metrics.aa_quality_ratio_T500k
    vsNearest: 0.7453, // gate_summary.md, row T500k
    vsBlend: 0.6133, // gate_summary.md, row T500k
    timeVsBlend: 0.9999 // gate_summary.md, row T500k
  }
]

// Per mesh, gate_summary.md "Per mesh (reported, never gated)" table.
// columns: tier, triangles, blend share (share of held-out far views where the blend baseline blends two probes),
// worst-seed quality ratio, time learned / blend.
export const MESHES = [
  { mesh: 'T100k_3', tier: 'T100k', triangles: 86431, blendShare: 0.898, worstSeed: 0.8189, timeRatio: 1.0004 },
  { mesh: 'T100k_1', tier: 'T100k', triangles: 92507, blendShare: 0.898, worstSeed: 0.8968, timeRatio: 1.0001 },
  { mesh: 'T100k_2', tier: 'T100k', triangles: 120414, blendShare: 0.898, worstSeed: 0.9542, timeRatio: 1.0003 },
  { mesh: 'T250k_3', tier: 'T250k', triangles: 202027, blendShare: 0.898, worstSeed: 0.8554, timeRatio: 1.0002 },
  { mesh: 'T250k_2', tier: 'T250k', triangles: 208739, blendShare: 0.898, worstSeed: 0.7908, timeRatio: 0.9998 },
  { mesh: 'T250k_1', tier: 'T250k', triangles: 210815, blendShare: 0.898, worstSeed: 0.9028, timeRatio: 1.0002 },
  { mesh: 'T500k_3', tier: 'T500k', triangles: 402375, blendShare: 0.898, worstSeed: 0.8796, timeRatio: 0.9999 },
  { mesh: 'T500k_1', tier: 'T500k', triangles: 403068, blendShare: 0.898, worstSeed: 0.9003, timeRatio: 0.9998 },
  { mesh: 'T500k_2', tier: 'T500k', triangles: 439678, blendShare: 0.898, worstSeed: 0.9017, timeRatio: 1.0002 }
]

// Gate and scope as written in gate_summary.md "What this does not say" and the gate paragraph.
export const CAVEATS = [
  'Probes and environment are synthetic (split_probes, split_env); captured probes would change the errors.',
  'The A/A control is a determinism check, not a noise control; there is no render-noise measurement.',
  'GPU time is reported beside the gate, never gated.',
  'The gate is marked [ambigious] [need revision] by the owner; the verdict card reports integrity as not checked.',
  'The bunny here is not one of the nine measured meshes. The probe layout is from T100k_1, shown as an illustration.'
]
