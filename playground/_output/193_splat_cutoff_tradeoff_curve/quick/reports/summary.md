# Idea 193 summary (quick run): splat cutoff trade-off curve

MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins.

**Validity (gate, deciding): PASS.** every evaluator run must satisfy pins_match == 1 and finished_all_views == 1 and b0_equal_185 == 1 and oracle_equal_185 == 1: 4/4 pass

**Scope.** Bunny-derived splats, 256 x 256, one mesh. Counted tile keys (sort keys) against no cutoff. No time claim. The test views are the ones idea 185 already read twice.

**Raw values.** Network heads: 185's raw graph (pre-margin), run on the CPU. Pose table and constant: 185's raw cutoffs (pre-margin), recomputed by 185's own functions. Each margin is added and clipped to 1. The grid arm's scalar column carries the scalar head at the same margin and is not scored.

Pre-margin check (max abs difference to 185's stored predictions): network_scalar 2.4e-10, network_grid 4.0e-10, pose_table 0.0e+00, constant 0.0e+00.

185 record (test views): no-cutoff keys 40809, oracle keys 29568.

## Validity rows (one per evaluator run)

| run | finished, all views | b0 equal to 185 | oracle equal to 185 | scored views | exit code |
|---|---|---|---|---:|---:|
| network_scalar_m00 | yes | yes | yes | 4 of 4 | 0 |
| network_scalar_m01 | yes | yes | yes | 4 of 4 | 0 |
| pose_table_m00 | yes | yes | yes | 4 of 4 | 0 |
| pose_table_m01 | yes | yes | yes | 4 of 4 | 0 |

## Curve (per arm and margin)

The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median and the count at the cap are shown beside the mean.

| arm | margin | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| network_scalar | 0.0000 | list | 45.32 | 0.0000 | 0.2500 | 0.2500 | 25.80 | 29.62 | 27.06 | 0 |
| network_scalar | 0.0500 | list | 36.46 | 0.2500 | 0.5000 | 0.7500 | 29.48 | 36.96 | 36.05 | 0 |
| pose_table | 0.0000 | list | 0.00 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 4 |
| pose_table | 0.0500 | list | 0.00 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 4 |

## Matched quality (largest removal per arm at each level)

**q40_99**: at least 99 % of the test views at 40 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | none (no margin meets the level) | - | - |
| pose_table | 0.00 | 0.0000 | list |
| network_scalar minus pose_table | n/a | - | - |

**q35_95**: at least 95 % of the test views at 35 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | none (no margin meets the level) | - | - |
| pose_table | 0.00 | 0.0000 | list |
| network_scalar minus pose_table | n/a | - | - |

**q30_90**: at least 90 % of the test views at 30 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | none (no margin meets the level) | - | - |
| pose_table | 0.00 | 0.0000 | list |
| network_scalar minus pose_table | n/a | - | - |

## Time per view, measured (microseconds)

4 test views, 50 warm-up calls not timed, each timing repeated 5 times (the per-view median over the passes is kept). Shares are of the mean per view, within the path named in the column.

| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |
|---|---:|---:|---:|---:|---:|
| feature build, 185's pose_features (CPU, one pose) | 1121.6 | 1142.9 | 1125.6 | 98.4 | 74.9 |
| network, ONNX on CPU, batch 1 | 18.2 | 18.3 | 18.1 | 1.6 | - |
| network, GPU, batch 1, transfers included | 375.9 | 384.7 | 377.1 | - | 25.1 |
| network, GPU, batched (4 views), per view (p50 of reps) | 96.0 | - | - | - | - |
| pose table lookup (CPU, one pose) | 11.6 | 12.2 | 11.7 | - | - |
| feature build, fast Python version (CPU, one pose, comparable with 185's row) | 11.0 | 11.1 | 11.0 | 37.7 | - |
| feature build, fast Python version (compute only, inputs pre-converted) | 8.5 | 8.6 | 8.5 | - | - |

Learned CPU path with the fast feature build (shares of its mean): feature_build_fast_cpu 37.7 %, network_onnx_cpu_batch1 62.3 %.

GPU runtime timed: torch 2.8.0+cu126 on cuda, 185's stored weights fit_t0.60_s2.pt (inference only).

Validity of each part: feature_build_cpu: measured; network_onnx_cpu_batch1: measured; network_gpu: measured; pose_table_lookup_cpu: measured; feature_build_fast_cpu: measured; splat_pass_sort_and_raster: not measurable here: the evaluator writes no time column (rough figure only).

**Splat pass (sort and raster).** the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff is therefore not measured here.
Rough upper figure, labelled rough: 43299 to 44912 us per view (mean 44060 us over 4 runs). ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not sort or raster time alone.

**Reading.** For the learned arm on the CPU, the feature build costs most per view: 98 % of the measured time.
The splat pass is not measured; its rough upper figure (44060 us per view, rough) is about 39 times the learned path, so it is very likely the largest part overall.
On the GPU at batch 1, with transfers, the network takes 377.1 us per view on average, against 18.1 us on the CPU; at batch 1 the GPU loses to the CPU for this small network, because the transfers cost more than the compute. Batched on the GPU it takes 96.0 us per view.
So inference should run where its answer is used: the CPU culling needs one cutoff per pose, so the batch-1 CPU path is the one that counts for this use. The feature build, not the network, is the cost to fix first.
Of the feature time in 185 (1126 us per view on average), about 99 % was avoidable in Python alone: the same 30 features, built from precomputed polynomial coefficients and plain Python floats, take 11.0 us per view (same conversion and indexing in both rows), a speed-up of 102.6 times. A native (C++) version would be faster still; that is not measured here.

## Limits

- The 309 test views were already read twice by idea 185: this is a description of those views, not fresh evidence.
- Counted sort keys, not time. The feature build takes 1125.6 us per view in this run (see the time table above); a time claim needs the rest of the path timed in the same way.
- One mesh (bunny splats), 256 x 256.

A passing validity gate means the measurement is valid. It never means that a method wins.
