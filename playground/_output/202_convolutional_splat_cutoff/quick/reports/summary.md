# Idea 202 summary (quick run): convolutional head for the splat depth cutoff

MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins.

Gate status: MEASUREMENT ONLY (decided by a stand-in reader in the owner's absence, 2026-11-27, as idea 193).

**Validity (gate, deciding): PASS.** every evaluator run must satisfy pins_match == 1 and finished_all_views == 1 and b0_equal_185 == 1 and oracle_equal_185 == 1: 8/8 pass

**Scope.** Bunny-derived splats, 256 x 256, one mesh. Counted tile keys (sort keys) against no cutoff. No time claim for the splat pass. The test views are the ones idea 185 already read twice; the convolutional head was trained on idea 185's training views and selected on its selection views only.

**Raw values.** Convolutional head: the cutoff and the margin per tile cell, from its ONNX file on the CPU; the final cutoff is clip(cutoff + k x margin, 0, 1) per cell. The own k is computed on the calibration views only (rule in configs/flow.json, fixed before the run). 185 network heads: 185's raw graph (pre-margin), each margin added and clipped to 1. Pose table and constant: 185's raw cutoffs, recomputed by 185's own functions. The scalar column of the convolutional arm is not read.

**margin_or_k.** For the convolutional arm this column is the multiplier k (the final cutoff is cutoff + k x learned margin). For the other arms it is an additive margin in cutoff units. The rows 'own' are each arm's own margin, or the convolutional arm's own k. The two oracle rows are references, not methods: the scalar oracle (one cutoff per view) and the grid oracle (the true tile values).

**Deeper cuts and looser levels (added 2026-11-27 after the first full run, on the owner's word that quality may be lost for speed).** A negative margin_or_k is a deeper cut: the arm's smallest-margin cutoff lowered by that amount (the convolutional head at k = 0), the same amounts for every arm. The levels q30_75 and q25_90 are the looser ones. The test views have been read before, so this is a description, not fresh evidence.

Pre-margin check (max abs difference to 185's stored predictions): network_scalar 2.4e-10, network_grid 4.0e-10, pose_table 0.0e+00, constant 0.0e+00.

185 record (test views): no-cutoff keys 40809, oracle keys 29568.

## Validity rows (one per evaluator run)

| run | finished, all views | b0 equal to 185 | oracle equal to 185 | scored views | exit code |
|---|---|---|---|---:|---:|
| network_conv_m00 | yes | yes | yes | 4 of 4 | 0 |
| network_conv_m01 | yes | yes | yes | 4 of 4 | 0 |
| network_conv_own | yes | yes | yes | 4 of 4 | 0 |
| network_conv_d00 | yes | yes | yes | 4 of 4 | 0 |
| grid_oracle_m00 | yes | yes | yes | 4 of 4 | 0 |
| pose_table_m00 | yes | yes | yes | 4 of 4 | 0 |
| pose_table_m01 | yes | yes | yes | 4 of 4 | 0 |
| pose_table_d00 | yes | yes | yes | 4 of 4 | 0 |

## Sort keys removed at each quality level (deciding read is the table; the shares are the quality cost)

The removal is the largest one each arm reaches while keeping the stated share of views at the stated dB or better. Each gain sits beside the quality it costs.

### q40_99: at least 99 % of the test views at 40 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | none (no margin meets the level) | - | - | - | - | - | - | - |
| pose table | 0.00 | -0.0500 | deeper cut (cutoff lowered by this amount) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 27.55 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 |
| best possible per tile (grid oracle) | 35.37 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | n/a | - | - | - | - | - | - | - |

### q35_95: at least 95 % of the test views at 35 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | none (no margin meets the level) | - | - | - | - | - | - | - |
| pose table | 0.00 | -0.0500 | deeper cut (cutoff lowered by this amount) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 27.55 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 |
| best possible per tile (grid oracle) | 35.37 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | n/a | - | - | - | - | - | - | - |

### q30_90: at least 90 % of the test views at 30 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | none (no margin meets the level) | - | - | - | - | - | - | - |
| pose table | 0.00 | -0.0500 | deeper cut (cutoff lowered by this amount) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 27.55 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 |
| best possible per tile (grid oracle) | 35.37 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | n/a | - | - | - | - | - | - | - |

### q30_75: at least 75 % of the test views at 30 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 37.06 | 6.0000 | own | 0.2500 | 0.5000 | 0.7500 | 1.0000 | 29.58 |
| pose table | 0.00 | -0.0500 | deeper cut (cutoff lowered by this amount) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 27.55 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 |
| best possible per tile (grid oracle) | 35.37 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +37.06 points | - | - | - | - | - | - | - |

### q25_90: at least 90 % of the test views at 25 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 37.06 | 6.0000 | own | 0.2500 | 0.5000 | 0.7500 | 1.0000 | 29.58 |
| pose table | 0.00 | -0.0500 | deeper cut (cutoff lowered by this amount) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 27.55 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 |
| best possible per tile (grid oracle) | 35.37 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | n/a | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +37.06 points | - | - | - | - | - | - | - |

## Curve (per arm and margin)

The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median and the count at the cap are shown beside the mean.

| arm | margin_or_k | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| network_conv | 0.0000 | k x learned margin | 59.17 | 0.0000 | 0.0000 | 0.0000 | 0.2500 | 20.69 | 23.29 | 23.07 | 0 |
| oracle | 0.0000 | best possible with one cutoff per view (scalar oracle) | 27.55 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.87 | 42.50 | 42.38 | 0 |
| network_conv | 1.0000 | k x learned margin | 55.14 | 0.0000 | 0.0000 | 0.0000 | 0.2500 | 21.73 | 24.64 | 24.31 | 0 |
| network_conv | 6.0000 | own | 37.06 | 0.2500 | 0.5000 | 0.7500 | 1.0000 | 29.58 | 36.55 | 35.55 | 0 |
| network_conv | -0.0500 | deeper cut (cutoff lowered by this amount) | 68.94 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 18.68 | 21.00 | 20.59 | 0 |
| grid_oracle | 0.0000 | best possible per tile (grid oracle) | 35.37 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 | 40.01 | 40.00 | 0 |
| pose_table | 0.0000 | list | 0.00 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 4 |
| pose_table | 0.0500 | list | 0.00 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 4 |
| pose_table | -0.0500 | deeper cut (cutoff lowered by this amount) | 0.00 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 4 |

## Worst view per arm

| arm | worst view at the smallest margin (dB) | worst view at the largest margin (dB) |
|---|---:|---:|
| convolutional head | 18.68 | 29.58 |
| pose table | 200.00 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 40.87 | 40.87 |
| best possible per tile (grid oracle) | 40.00 | 40.00 |

## Time per view, measured (microseconds)

4 test views, 50 warm-up calls not timed, each timing repeated 5 times (the per-view median over the repeats is kept). Shares are of the mean per view, within the learned path named in the column.

| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |
|---|---:|---:|---:|---:|---:|
| feature build, fast Python version (idea 193, equal to 185 on the test views) (CPU, one pose) | 11.9 | 12.0 | 11.9 | 25.8 | 1.8 |
| convolutional head, ONNX on CPU, batch 1 | 34.5 | 35.0 | 34.2 | 74.2 | - |
| convolutional head, ONNX on CPU, batched (4 views), per view | 13.2 (p50 of repeats) | - | - | - | - |
| convolutional head, GPU rows: torch on CUDA, batch 1, transfers included | 644.5 | 652.1 | 644.1 | - | 98.2 |
| convolutional head, GPU rows: torch on CUDA, batched (4 views), per view | 160.7 (p50 of repeats) | - | - | - | - |
| pose table lookup (CPU, one pose, for comparison) | 11.8 | 12.1 | 11.9 | - | - |

GPU rows: torch on CUDA; ONNX Runtime's CUDA provider is not installed in this environment.
GPU method: torch 2.8.0+cu126 on cuda (torch.cuda.synchronize around each timed call; transfers included).
Feature build used in the shares: feature build, fast Python version (idea 193, equal to 185 on the test views); 185's own pose_features took 1128.7 us per view on average for comparison.

**Splat pass (sort and raster).** the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff is therefore not measured here, and no speed-up in time is claimed.
Rough upper figure, labelled rough: 43005 to 47352 us per view (mean 45061 us over 8 runs). ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not sort or raster time alone.

## Elapsed time per stage

- breakdown: 0.1 s
- eval: 1.4 s
- export: 0.4 s
- source: 2.8 s
- train: 2.0 s

## Limits

- The 4 test views were already read twice by idea 185: this is a description of those views, not fresh evidence.
- Counted sort keys, not time. The splat pass is not timed, so no time saving is claimed.
- One mesh (bunny splats), 256 x 256.
- The convolutional head was trained once per seed on CUDA; the seed is chosen on the selection views.

A passing validity gate means the measurement is valid. It never means that a method wins.
