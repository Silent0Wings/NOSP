# Idea 193 summary (full run): splat cutoff trade-off curve

MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins.

**Validity (gate, deciding): PASS.** every evaluator run must satisfy pins_match == 1 and finished_all_views == 1 and b0_equal_185 == 1 and oracle_equal_185 == 1: 32/32 pass

**Scope.** Bunny-derived splats, 256 x 256, one mesh. Counted tile keys (sort keys) against no cutoff. No time claim. The test views are the ones idea 185 already read twice.

**Raw values.** Network heads: 185's raw graph (pre-margin), run on the CPU. Pose table and constant: 185's raw cutoffs (pre-margin), recomputed by 185's own functions. Each margin is added and clipped to 1. The grid arm's scalar column carries the scalar head at the same margin and is not scored.

Pre-margin check (max abs difference to 185's stored predictions): network_scalar 3.1e-08, network_grid 3.0e-08, pose_table 1.1e-16, constant 5.0e-10.

185 record (test views): no-cutoff keys 28727335, oracle keys 20359953.

## Validity rows (one per evaluator run)

| run | finished, all views | b0 equal to 185 | oracle equal to 185 | scored views | exit code |
|---|---|---|---|---:|---:|
| network_scalar_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m01 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m02 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m03 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m04 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m05 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m06 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m07 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m01 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m02 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m03 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m04 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m05 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m06 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m07 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m00 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m01 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m02 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m03 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m04 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m05 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m06 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m07 | yes | yes | yes | 309 of 309 | 0 |
| constant_m00 | yes | yes | yes | 309 of 309 | 0 |
| constant_m01 | yes | yes | yes | 309 of 309 | 0 |
| constant_m02 | yes | yes | yes | 309 of 309 | 0 |
| constant_m03 | yes | yes | yes | 309 of 309 | 0 |
| constant_m04 | yes | yes | yes | 309 of 309 | 0 |
| constant_m05 | yes | yes | yes | 309 of 309 | 0 |
| constant_m06 | yes | yes | yes | 309 of 309 | 0 |
| constant_m07 | yes | yes | yes | 309 of 309 | 0 |

## Curve (per arm and margin)

The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median and the count at the cap are shown beside the mean.

| arm | margin | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| network_scalar | 0.0000 | list | 19.74 | 0.9871 | 1.0000 | 1.0000 | 38.44 | 80.84 | 45.46 | 63 |
| network_scalar | 0.0100 | list | 18.40 | 0.9935 | 1.0000 | 1.0000 | 39.24 | 84.45 | 48.86 | 67 |
| network_scalar | 0.0200 | list | 17.13 | 1.0000 | 1.0000 | 1.0000 | 40.11 | 88.74 | 52.71 | 73 |
| network_scalar | 0.0300 | list | 15.88 | 1.0000 | 1.0000 | 1.0000 | 40.92 | 92.95 | 55.88 | 77 |
| network_scalar | 0.0500 | list | 13.49 | 1.0000 | 1.0000 | 1.0000 | 42.46 | 104.57 | 64.89 | 94 |
| network_scalar | 0.0654 | own | 11.78 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 111.92 | 78.18 | 105 |
| network_scalar | 0.0700 | list | 11.29 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 114.25 | 83.00 | 107 |
| network_scalar | 0.1000 | list | 8.30 | 1.0000 | 1.0000 | 1.0000 | 43.22 | 133.90 | 111.10 | 141 |
| network_grid | 0.0000 | list | 19.31 | 0.9871 | 1.0000 | 1.0000 | 39.28 | 79.64 | 46.60 | 58 |
| network_grid | 0.0100 | list | 17.97 | 1.0000 | 1.0000 | 1.0000 | 40.45 | 84.05 | 49.88 | 64 |
| network_grid | 0.0200 | list | 16.66 | 1.0000 | 1.0000 | 1.0000 | 41.01 | 89.22 | 53.64 | 71 |
| network_grid | 0.0300 | list | 15.41 | 1.0000 | 1.0000 | 1.0000 | 41.38 | 94.17 | 58.50 | 78 |
| network_grid | 0.0500 | list | 13.03 | 1.0000 | 1.0000 | 1.0000 | 41.84 | 104.18 | 67.85 | 90 |
| network_grid | 0.0700 | list | 10.82 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 115.22 | 85.94 | 105 |
| network_grid | 0.0889 | own | 8.86 | 1.0000 | 1.0000 | 1.0000 | 42.88 | 128.82 | 102.95 | 129 |
| network_grid | 0.1000 | list | 7.79 | 1.0000 | 1.0000 | 1.0000 | 45.10 | 136.59 | 122.84 | 145 |
| pose_table | 0.0000 | list | 21.83 | 0.9191 | 0.9968 | 1.0000 | 33.52 | 58.30 | 45.39 | 15 |
| pose_table | 0.0100 | list | 20.28 | 0.9547 | 1.0000 | 1.0000 | 36.53 | 65.64 | 47.68 | 28 |
| pose_table | 0.0200 | list | 18.81 | 0.9676 | 1.0000 | 1.0000 | 37.68 | 71.42 | 50.60 | 35 |
| pose_table | 0.0300 | list | 17.39 | 0.9903 | 1.0000 | 1.0000 | 38.90 | 76.60 | 53.71 | 42 |
| pose_table | 0.0500 | list | 14.70 | 1.0000 | 1.0000 | 1.0000 | 40.27 | 90.07 | 62.28 | 60 |
| pose_table | 0.0607 | own | 13.37 | 1.0000 | 1.0000 | 1.0000 | 40.41 | 97.69 | 69.57 | 71 |
| pose_table | 0.0700 | list | 12.25 | 1.0000 | 1.0000 | 1.0000 | 40.83 | 105.76 | 76.24 | 86 |
| pose_table | 0.1000 | list | 8.90 | 1.0000 | 1.0000 | 1.0000 | 42.04 | 127.46 | 98.75 | 130 |
| constant | 0.0000 | list | 27.92 | 0.5437 | 0.7961 | 0.9709 | 26.91 | 46.22 | 40.47 | 2 |
| constant | 0.0100 | list | 26.14 | 0.6019 | 0.8414 | 0.9773 | 27.07 | 48.93 | 41.64 | 5 |
| constant | 0.0200 | list | 24.39 | 0.6408 | 0.8706 | 0.9806 | 27.35 | 51.37 | 42.86 | 5 |
| constant | 0.0300 | list | 22.67 | 0.6990 | 0.8964 | 0.9838 | 27.78 | 55.48 | 44.34 | 10 |
| constant | 0.0500 | list | 19.39 | 0.7735 | 0.9385 | 0.9935 | 28.46 | 63.49 | 48.19 | 19 |
| constant | 0.0700 | list | 16.31 | 0.8576 | 0.9741 | 0.9968 | 28.79 | 74.56 | 52.07 | 36 |
| constant | 0.1000 | list | 12.15 | 0.9353 | 0.9935 | 1.0000 | 32.45 | 93.66 | 67.57 | 67 |
| constant | 0.3668 | own | 0.00 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 309 |

## Matched quality (largest removal per arm at each level)

**q40_99**: at least 99 % of the test views at 40 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | 18.40 | 0.0100 | list |
| network_grid | 17.97 | 0.0100 | list |
| pose_table | 17.39 | 0.0300 | list |
| constant | 0.00 | 0.3668 | own |
| network_scalar minus pose_table | +1.01 points | - | - |
| network_grid minus pose_table | +0.58 points | - | - |

**q35_95**: at least 95 % of the test views at 35 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | 19.74 | 0.0000 | list |
| network_grid | 19.31 | 0.0000 | list |
| pose_table | 21.83 | 0.0000 | list |
| constant | 16.31 | 0.0700 | list |
| network_scalar minus pose_table | -2.08 points | - | - |
| network_grid minus pose_table | -2.52 points | - | - |

**q30_90**: at least 90 % of the test views at 30 dB or more.

| arm | largest removal (%) | margin | margin source |
|---|---:|---:|---|
| network_scalar | 19.74 | 0.0000 | list |
| network_grid | 19.31 | 0.0000 | list |
| pose_table | 21.83 | 0.0000 | list |
| constant | 27.92 | 0.0000 | list |
| network_scalar minus pose_table | -2.08 points | - | - |
| network_grid minus pose_table | -2.52 points | - | - |

## Time per view, measured (microseconds)

309 test views, 50 warm-up calls not timed, each timing repeated 5 times (the per-view median over the passes is kept). Shares are of the mean per view, within the path named in the column.

| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |
|---|---:|---:|---:|---:|---:|
| feature build, 185's pose_features (CPU, one pose) | 1118.0 | 1142.9 | 1118.8 | 98.4 | 74.7 |
| network, ONNX on CPU, batch 1 | 17.8 | 18.4 | 17.9 | 1.6 | - |
| network, GPU, batch 1, transfers included | 378.1 | 387.7 | 378.6 | - | 25.3 |
| network, GPU, batched (309 views), per view (p50 of reps) | 1.3 | - | - | - | - |
| pose table lookup (CPU, one pose) | 20.2 | 20.7 | 20.2 | - | - |
| feature build, fast Python version (CPU, one pose, comparable with 185's row) | 10.8 | 11.1 | 10.8 | 37.7 | - |
| feature build, fast Python version (compute only, inputs pre-converted) | 8.5 | 8.7 | 8.5 | - | - |

Learned CPU path with the fast feature build (shares of its mean): feature_build_fast_cpu 37.7 %, network_onnx_cpu_batch1 62.3 %.

GPU runtime timed: torch 2.8.0+cu126 on cuda, 185's stored weights fit_t0.99_s3.pt (inference only).

Validity of each part: feature_build_cpu: measured; network_onnx_cpu_batch1: measured; network_gpu: measured; pose_table_lookup_cpu: measured; feature_build_fast_cpu: measured; splat_pass_sort_and_raster: not measurable here: the evaluator writes no time column (rough figure only).

**Splat pass (sort and raster).** the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff is therefore not measured here.
Rough upper figure, labelled rough: 141274 to 172031 us per view (mean 150488 us over 32 runs). ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not sort or raster time alone.

**Reading.** For the learned arm on the CPU, the feature build costs most per view: 98 % of the measured time.
The splat pass is not measured; its rough upper figure (150488 us per view, rough) is about 132 times the learned path, so it is very likely the largest part overall.
On the GPU at batch 1, with transfers, the network takes 378.6 us per view on average, against 17.9 us on the CPU; at batch 1 the GPU loses to the CPU for this small network, because the transfers cost more than the compute. Batched on the GPU it takes 1.3 us per view.
So inference should run where its answer is used: the CPU culling needs one cutoff per pose, so the batch-1 CPU path is the one that counts for this use. The feature build, not the network, is the cost to fix first.
Of the feature time in 185 (1119 us per view on average), about 99 % was avoidable in Python alone: the same 30 features, built from precomputed polynomial coefficients and plain Python floats, take 10.8 us per view (same conversion and indexing in both rows), a speed-up of 103.2 times. A native (C++) version would be faster still; that is not measured here.

## Limits

- The 309 test views were already read twice by idea 185: this is a description of those views, not fresh evidence.
- Counted sort keys, not time. The feature build takes 1118.8 us per view in this run (see the time table above); a time claim needs the rest of the path timed in the same way.
- One mesh (bunny splats), 256 x 256.

A passing validity gate means the measurement is valid. It never means that a method wins.
