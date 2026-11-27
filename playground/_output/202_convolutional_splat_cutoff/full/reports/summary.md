# Idea 202 summary (full run): convolutional head for the splat depth cutoff

MEASUREMENT ONLY. PASS means the curve is valid, never that a method wins.

Gate status: MEASUREMENT ONLY (decided by a stand-in reader in the owner's absence, 2026-11-27, as idea 193).

**Validity (gate, deciding): PASS.** every evaluator run must satisfy pins_match == 1 and finished_all_views == 1 and b0_equal_185 == 1 and oracle_equal_185 == 1: 62/62 pass

**Scope.** Bunny-derived splats, 256 x 256, one mesh. Counted tile keys (sort keys) against no cutoff. No time claim for the splat pass. The test views are the ones idea 185 already read twice; the convolutional head was trained on idea 185's training views and selected on its selection views only.

**Raw values.** Convolutional head: the cutoff and the margin per tile cell, from its ONNX file on the CPU; the final cutoff is clip(cutoff + k x margin, 0, 1) per cell. The own k is computed on the calibration views only (rule in configs/flow.json, fixed before the run). 185 network heads: 185's raw graph (pre-margin), each margin added and clipped to 1. Pose table and constant: 185's raw cutoffs, recomputed by 185's own functions. The scalar column of the convolutional arm is not read.

**margin_or_k.** For the convolutional arm this column is the multiplier k (the final cutoff is cutoff + k x learned margin). For the other arms it is an additive margin in cutoff units. The rows 'own' are each arm's own margin, or the convolutional arm's own k. The two oracle rows are references, not methods: the scalar oracle (one cutoff per view) and the grid oracle (the true tile values).

**Deeper cuts and looser levels (added 2026-11-27 after the first full run, on the owner's word that quality may be lost for speed).** A negative margin_or_k is a deeper cut: the arm's smallest-margin cutoff lowered by that amount (the convolutional head at k = 0), the same amounts for every arm. The levels q30_75 and q25_90 are the looser ones. The test views have been read before, so this is a description, not fresh evidence.

Pre-margin check (max abs difference to 185's stored predictions): network_scalar 3.1e-08, network_grid 3.0e-08, pose_table 1.1e-16, constant 5.0e-10.

185 record (test views): no-cutoff keys 28727335, oracle keys 20359953.

## Validity rows (one per evaluator run)

| run | finished, all views | b0 equal to 185 | oracle equal to 185 | scored views | exit code |
|---|---|---|---|---:|---:|
| network_conv_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m01 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m02 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m03 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m04 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m05 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m06 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_m07 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_own | yes | yes | yes | 309 of 309 | 0 |
| network_conv_d00 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_d01 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_d02 | yes | yes | yes | 309 of 309 | 0 |
| network_conv_d03 | yes | yes | yes | 309 of 309 | 0 |
| grid_oracle_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m01 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m02 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m03 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m04 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m05 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m06 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_m07 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_d00 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_d01 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_d02 | yes | yes | yes | 309 of 309 | 0 |
| network_scalar_d03 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m00 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m01 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m02 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m03 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m04 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m05 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m06 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_m07 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_d00 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_d01 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_d02 | yes | yes | yes | 309 of 309 | 0 |
| network_grid_d03 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m00 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m01 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m02 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m03 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m04 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m05 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m06 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_m07 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_d00 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_d01 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_d02 | yes | yes | yes | 309 of 309 | 0 |
| pose_table_d03 | yes | yes | yes | 309 of 309 | 0 |
| constant_m00 | yes | yes | yes | 309 of 309 | 0 |
| constant_m01 | yes | yes | yes | 309 of 309 | 0 |
| constant_m02 | yes | yes | yes | 309 of 309 | 0 |
| constant_m03 | yes | yes | yes | 309 of 309 | 0 |
| constant_m04 | yes | yes | yes | 309 of 309 | 0 |
| constant_m05 | yes | yes | yes | 309 of 309 | 0 |
| constant_m06 | yes | yes | yes | 309 of 309 | 0 |
| constant_m07 | yes | yes | yes | 309 of 309 | 0 |
| constant_d00 | yes | yes | yes | 309 of 309 | 0 |
| constant_d01 | yes | yes | yes | 309 of 309 | 0 |
| constant_d02 | yes | yes | yes | 309 of 309 | 0 |
| constant_d03 | yes | yes | yes | 309 of 309 | 0 |

## Sort keys removed at each quality level (deciding read is the table; the shares are the quality cost)

The removal is the largest one each arm reaches while keeping the stated share of views at the stated dB or better. Each gain sits beside the quality it costs.

### q40_99: at least 99 % of the test views at 40 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 12.91 | 2.0000 | k x learned margin | 0.9935 | 1.0000 | 1.0000 | 1.0000 | 36.80 |
| 185 scalar network | 18.40 | 0.0100 | list | 0.9935 | 1.0000 | 1.0000 | 1.0000 | 39.24 |
| 185 grid network | 17.97 | 0.0100 | list | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.45 |
| pose table | 17.39 | 0.0300 | list | 0.9903 | 1.0000 | 1.0000 | 1.0000 | 38.90 |
| constant | 0.00 | 0.3668 | own | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 29.13 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| best possible per tile (grid oracle) | 38.28 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | -5.49 points | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | -5.06 points | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | -4.48 points | - | - | - | - | - | - | - |

### q35_95: at least 95 % of the test views at 35 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 28.50 | -0.0200 | deeper cut (cutoff lowered by this amount) | 0.5599 | 0.9773 | 1.0000 | 1.0000 | 32.25 |
| 185 scalar network | 22.59 | -0.0200 | deeper cut (cutoff lowered by this amount) | 0.6828 | 1.0000 | 1.0000 | 1.0000 | 35.01 |
| 185 grid network | 22.11 | -0.0200 | deeper cut (cutoff lowered by this amount) | 0.7896 | 1.0000 | 1.0000 | 1.0000 | 36.68 |
| pose table | 25.09 | -0.0200 | deeper cut (cutoff lowered by this amount) | 0.7249 | 0.9903 | 1.0000 | 1.0000 | 31.68 |
| constant | 16.31 | 0.0700 | list | 0.8576 | 0.9741 | 0.9968 | 1.0000 | 28.79 |
| best possible with one cutoff per view (scalar oracle) | 29.13 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| best possible per tile (grid oracle) | 38.28 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | +5.92 points | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | +6.39 points | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +3.41 points | - | - | - | - | - | - | - |

### q30_90: at least 90 % of the test views at 30 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 34.23 | -0.0500 | deeper cut (cutoff lowered by this amount) | 0.1942 | 0.7638 | 0.9871 | 1.0000 | 28.82 |
| 185 scalar network | 35.49 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.2816 | 0.4304 | 0.9061 | 1.0000 | 25.48 |
| 185 grid network | 35.10 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.2751 | 0.4563 | 0.9191 | 1.0000 | 25.66 |
| pose table | 30.43 | -0.0500 | deeper cut (cutoff lowered by this amount) | 0.2751 | 0.8641 | 0.9935 | 1.0000 | 29.66 |
| constant | 37.47 | -0.0500 | deeper cut (cutoff lowered by this amount) | 0.2913 | 0.5761 | 0.9061 | 1.0000 | 25.13 |
| best possible with one cutoff per view (scalar oracle) | 29.13 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| best possible per tile (grid oracle) | 38.28 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | -1.26 points | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | -0.87 points | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +3.80 points | - | - | - | - | - | - | - |

### q30_75: at least 75 % of the test views at 30 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 44.23 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.1036 | 0.3172 | 0.8608 | 1.0000 | 25.08 |
| 185 scalar network | 35.49 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.2816 | 0.4304 | 0.9061 | 1.0000 | 25.48 |
| 185 grid network | 35.10 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.2751 | 0.4563 | 0.9191 | 1.0000 | 25.66 |
| pose table | 39.95 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.1392 | 0.3883 | 0.8900 | 1.0000 | 25.11 |
| constant | 47.38 | -0.1000 | deeper cut (cutoff lowered by this amount) | 0.1197 | 0.2945 | 0.7540 | 0.9903 | 24.22 |
| best possible with one cutoff per view (scalar oracle) | 29.13 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| best possible per tile (grid oracle) | 38.28 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | +8.74 points | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | +9.12 points | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +4.28 points | - | - | - | - | - | - | - |

### q25_90: at least 90 % of the test views at 25 dB or more

| arm | removal (%) | margin_or_k | margin source | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst view (dB) |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| convolutional head | 54.11 | -0.1500 | deeper cut (cutoff lowered by this amount) | 0.0550 | 0.1683 | 0.5922 | 0.9579 | 22.31 |
| 185 scalar network | 43.89 | -0.1500 | deeper cut (cutoff lowered by this amount) | 0.2557 | 0.3495 | 0.6570 | 0.9741 | 21.57 |
| 185 grid network | 43.67 | -0.1500 | deeper cut (cutoff lowered by this amount) | 0.2330 | 0.3528 | 0.6828 | 0.9741 | 21.75 |
| pose table | 49.71 | -0.1500 | deeper cut (cutoff lowered by this amount) | 0.0874 | 0.2201 | 0.6472 | 0.9676 | 21.31 |
| constant | 57.17 | -0.1500 | deeper cut (cutoff lowered by this amount) | 0.0485 | 0.1715 | 0.5146 | 0.9223 | 22.71 |
| best possible with one cutoff per view (scalar oracle) | 29.13 | 0.0000 | best possible with one cutoff per view (scalar oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| best possible per tile (grid oracle) | 38.28 | 0.0000 | best possible per tile (grid oracle) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 |
| convolutional head minus 185 scalar network (points) | +10.22 points | - | - | - | - | - | - | - |
| convolutional head minus 185 grid network (points) | +10.44 points | - | - | - | - | - | - | - |
| convolutional head minus pose table (points) | +4.40 points | - | - | - | - | - | - | - |

## Curve (per arm and margin)

The evaluator caps PSNR at 200 dB. Lossless views sit at the cap and pull the mean up, so the median and the count at the cap are shown beside the mean.

| arm | margin_or_k | margin source | removal (%) | views at 40 dB | views at 35 dB | views at 30 dB | views at 25 dB | worst PSNR (dB) | mean PSNR (dB) | median PSNR (dB) | views at cap |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| network_conv | 0.0000 | k x learned margin | 24.91 | 0.9061 | 0.9935 | 1.0000 | 1.0000 | 32.46 | 50.09 | 43.41 | 4 |
| oracle | 0.0000 | best possible with one cutoff per view (scalar oracle) | 29.13 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 | 41.37 | 40.60 | 1 |
| network_conv | 0.2500 | k x learned margin | 23.16 | 0.9417 | 0.9935 | 1.0000 | 1.0000 | 32.81 | 54.51 | 45.30 | 6 |
| network_conv | 0.5000 | k x learned margin | 21.49 | 0.9612 | 0.9935 | 1.0000 | 1.0000 | 33.17 | 60.91 | 47.26 | 16 |
| network_conv | 1.0000 | k x learned margin | 18.36 | 0.9806 | 0.9968 | 1.0000 | 1.0000 | 34.16 | 73.90 | 52.65 | 32 |
| network_conv | 1.5000 | k x learned margin | 15.48 | 0.9871 | 1.0000 | 1.0000 | 1.0000 | 35.44 | 87.94 | 61.22 | 53 |
| network_conv | 2.0000 | k x learned margin | 12.91 | 0.9935 | 1.0000 | 1.0000 | 1.0000 | 36.80 | 102.48 | 72.90 | 80 |
| network_conv | 3.0000 | k x learned margin | 8.79 | 0.9968 | 1.0000 | 1.0000 | 1.0000 | 39.95 | 128.18 | 109.39 | 131 |
| network_conv | 4.0000 | k x learned margin | 5.90 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 43.97 | 149.46 | 200.00 | 176 |
| network_conv | 6.0000 | own | 2.49 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 51.84 | 179.66 | 200.00 | 256 |
| network_conv | -0.0200 | deeper cut (cutoff lowered by this amount) | 28.50 | 0.5599 | 0.9773 | 1.0000 | 1.0000 | 32.25 | 44.04 | 40.26 | 0 |
| network_conv | -0.0500 | deeper cut (cutoff lowered by this amount) | 34.23 | 0.1942 | 0.7638 | 0.9871 | 1.0000 | 28.82 | 39.00 | 36.98 | 0 |
| network_conv | -0.1000 | deeper cut (cutoff lowered by this amount) | 44.23 | 0.1036 | 0.3172 | 0.8608 | 1.0000 | 25.08 | 34.58 | 33.33 | 0 |
| network_conv | -0.1500 | deeper cut (cutoff lowered by this amount) | 54.11 | 0.0550 | 0.1683 | 0.5922 | 0.9579 | 22.31 | 31.52 | 30.87 | 0 |
| grid_oracle | 0.0000 | best possible per tile (grid oracle) | 38.28 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.00 | 40.02 | 40.01 | 0 |
| network_scalar | 0.0000 | list | 19.74 | 0.9871 | 1.0000 | 1.0000 | 1.0000 | 38.44 | 80.84 | 45.46 | 63 |
| network_scalar | 0.0100 | list | 18.40 | 0.9935 | 1.0000 | 1.0000 | 1.0000 | 39.24 | 84.45 | 48.86 | 67 |
| network_scalar | 0.0200 | list | 17.13 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.11 | 88.74 | 52.71 | 73 |
| network_scalar | 0.0300 | list | 15.88 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.92 | 92.95 | 55.88 | 77 |
| network_scalar | 0.0500 | list | 13.49 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.46 | 104.57 | 64.89 | 94 |
| network_scalar | 0.0654 | own | 11.78 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 111.92 | 78.18 | 105 |
| network_scalar | 0.0700 | list | 11.29 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 114.25 | 83.00 | 107 |
| network_scalar | 0.1000 | list | 8.30 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 43.22 | 133.90 | 111.10 | 141 |
| network_scalar | -0.0200 | deeper cut (cutoff lowered by this amount) | 22.59 | 0.6828 | 1.0000 | 1.0000 | 1.0000 | 35.01 | 74.93 | 41.66 | 57 |
| network_scalar | -0.0500 | deeper cut (cutoff lowered by this amount) | 27.19 | 0.3948 | 0.8803 | 0.9903 | 1.0000 | 28.26 | 68.31 | 38.26 | 53 |
| network_scalar | -0.1000 | deeper cut (cutoff lowered by this amount) | 35.49 | 0.2816 | 0.4304 | 0.9061 | 1.0000 | 25.48 | 60.67 | 34.28 | 45 |
| network_scalar | -0.1500 | deeper cut (cutoff lowered by this amount) | 43.89 | 0.2557 | 0.3495 | 0.6570 | 0.9741 | 21.57 | 52.47 | 32.09 | 33 |
| network_grid | 0.0000 | list | 19.31 | 0.9871 | 1.0000 | 1.0000 | 1.0000 | 39.28 | 79.64 | 46.60 | 58 |
| network_grid | 0.0100 | list | 17.97 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.45 | 84.05 | 49.88 | 64 |
| network_grid | 0.0200 | list | 16.66 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 41.01 | 89.22 | 53.64 | 71 |
| network_grid | 0.0300 | list | 15.41 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 41.38 | 94.17 | 58.50 | 78 |
| network_grid | 0.0500 | list | 13.03 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 41.84 | 104.18 | 67.85 | 90 |
| network_grid | 0.0700 | list | 10.82 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.53 | 115.22 | 85.94 | 105 |
| network_grid | 0.0889 | own | 8.86 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.88 | 128.82 | 102.95 | 129 |
| network_grid | 0.1000 | list | 7.79 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 45.10 | 136.59 | 122.84 | 145 |
| network_grid | -0.0200 | deeper cut (cutoff lowered by this amount) | 22.11 | 0.7896 | 1.0000 | 1.0000 | 1.0000 | 36.68 | 73.41 | 42.65 | 53 |
| network_grid | -0.0500 | deeper cut (cutoff lowered by this amount) | 26.70 | 0.4207 | 0.9094 | 0.9968 | 1.0000 | 29.79 | 67.52 | 38.83 | 50 |
| network_grid | -0.1000 | deeper cut (cutoff lowered by this amount) | 35.10 | 0.2751 | 0.4563 | 0.9191 | 1.0000 | 25.66 | 58.86 | 34.63 | 41 |
| network_grid | -0.1500 | deeper cut (cutoff lowered by this amount) | 43.67 | 0.2330 | 0.3528 | 0.6828 | 0.9741 | 21.75 | 48.52 | 32.30 | 25 |
| pose_table | 0.0000 | list | 21.83 | 0.9191 | 0.9968 | 1.0000 | 1.0000 | 33.52 | 58.30 | 45.39 | 15 |
| pose_table | 0.0100 | list | 20.28 | 0.9547 | 1.0000 | 1.0000 | 1.0000 | 36.53 | 65.64 | 47.68 | 28 |
| pose_table | 0.0200 | list | 18.81 | 0.9676 | 1.0000 | 1.0000 | 1.0000 | 37.68 | 71.42 | 50.60 | 35 |
| pose_table | 0.0300 | list | 17.39 | 0.9903 | 1.0000 | 1.0000 | 1.0000 | 38.90 | 76.60 | 53.71 | 42 |
| pose_table | 0.0500 | list | 14.70 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.27 | 90.07 | 62.28 | 60 |
| pose_table | 0.0607 | own | 13.37 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.41 | 97.69 | 69.57 | 71 |
| pose_table | 0.0700 | list | 12.25 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 40.83 | 105.76 | 76.24 | 86 |
| pose_table | 0.1000 | list | 8.90 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 42.04 | 127.46 | 98.75 | 130 |
| pose_table | -0.0200 | deeper cut (cutoff lowered by this amount) | 25.09 | 0.7249 | 0.9903 | 1.0000 | 1.0000 | 31.68 | 52.10 | 41.92 | 13 |
| pose_table | -0.0500 | deeper cut (cutoff lowered by this amount) | 30.43 | 0.2751 | 0.8641 | 0.9935 | 1.0000 | 29.66 | 45.03 | 38.01 | 9 |
| pose_table | -0.1000 | deeper cut (cutoff lowered by this amount) | 39.95 | 0.1392 | 0.3883 | 0.8900 | 1.0000 | 25.11 | 39.44 | 34.02 | 8 |
| pose_table | -0.1500 | deeper cut (cutoff lowered by this amount) | 49.71 | 0.0874 | 0.2201 | 0.6472 | 0.9676 | 21.31 | 35.92 | 31.44 | 7 |
| constant | 0.0000 | list | 27.92 | 0.5437 | 0.7961 | 0.9709 | 1.0000 | 26.91 | 46.22 | 40.47 | 2 |
| constant | 0.0100 | list | 26.14 | 0.6019 | 0.8414 | 0.9773 | 1.0000 | 27.07 | 48.93 | 41.64 | 5 |
| constant | 0.0200 | list | 24.39 | 0.6408 | 0.8706 | 0.9806 | 1.0000 | 27.35 | 51.37 | 42.86 | 5 |
| constant | 0.0300 | list | 22.67 | 0.6990 | 0.8964 | 0.9838 | 1.0000 | 27.78 | 55.48 | 44.34 | 10 |
| constant | 0.0500 | list | 19.39 | 0.7735 | 0.9385 | 0.9935 | 1.0000 | 28.46 | 63.49 | 48.19 | 19 |
| constant | 0.0700 | list | 16.31 | 0.8576 | 0.9741 | 0.9968 | 1.0000 | 28.79 | 74.56 | 52.07 | 36 |
| constant | 0.1000 | list | 12.15 | 0.9353 | 0.9935 | 1.0000 | 1.0000 | 32.45 | 93.66 | 67.57 | 67 |
| constant | 0.3668 | own | 0.00 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 200.00 | 200.00 | 200.00 | 309 |
| constant | -0.0200 | deeper cut (cutoff lowered by this amount) | 31.63 | 0.4369 | 0.7120 | 0.9385 | 1.0000 | 26.07 | 41.84 | 38.50 | 0 |
| constant | -0.0500 | deeper cut (cutoff lowered by this amount) | 37.47 | 0.2913 | 0.5761 | 0.9061 | 1.0000 | 25.13 | 37.91 | 36.22 | 0 |
| constant | -0.1000 | deeper cut (cutoff lowered by this amount) | 47.38 | 0.1197 | 0.2945 | 0.7540 | 0.9903 | 24.22 | 33.50 | 32.58 | 0 |
| constant | -0.1500 | deeper cut (cutoff lowered by this amount) | 57.17 | 0.0485 | 0.1715 | 0.5146 | 0.9223 | 22.71 | 30.83 | 30.20 | 0 |

## Worst view per arm

| arm | worst view at the smallest margin (dB) | worst view at the largest margin (dB) |
|---|---:|---:|
| convolutional head | 22.31 | 51.84 |
| 185 scalar network | 21.57 | 43.22 |
| 185 grid network | 21.75 | 45.10 |
| pose table | 21.31 | 42.04 |
| constant | 22.71 | 200.00 |
| best possible with one cutoff per view (scalar oracle) | 40.00 | 40.00 |
| best possible per tile (grid oracle) | 40.00 | 40.00 |

## Time per view, measured (microseconds)

309 test views, 50 warm-up calls not timed, each timing repeated 5 times (the per-view median over the repeats is kept). Shares are of the mean per view, within the learned path named in the column.

| part | p50 | p95 | mean | share of learned CPU path (%) | share of learned GPU path (%) |
|---|---:|---:|---:|---:|---:|
| feature build, fast Python version (idea 193, equal to 185 on the test views) (CPU, one pose) | 10.8 | 11.0 | 10.8 | 25.7 | 1.7 |
| convolutional head, ONNX on CPU, batch 1 | 31.0 | 31.8 | 31.1 | 74.3 | - |
| convolutional head, ONNX on CPU, batched (309 views), per view | 5.6 (p50 of repeats) | - | - | - | - |
| convolutional head, GPU rows: torch on CUDA, batch 1, transfers included | 631.5 | 654.2 | 632.7 | - | 98.3 |
| convolutional head, GPU rows: torch on CUDA, batched (309 views), per view | 2.7 (p50 of repeats) | - | - | - | - |
| pose table lookup (CPU, one pose, for comparison) | 20.5 | 21.3 | 20.5 | - | - |

GPU rows: torch on CUDA; ONNX Runtime's CUDA provider is not installed in this environment.
GPU method: torch 2.8.0+cu126 on cuda (torch.cuda.synchronize around each timed call; transfers included).
Feature build used in the shares: feature build, fast Python version (idea 193, equal to 185 on the test views); 185's own pose_features took 1110.2 us per view on average for comparison.

**Splat pass (sort and raster).** the evaluator counts sort keys and does not time the splat pass; the time saved by a cutoff is therefore not measured here, and no speed-up in time is claimed.
Rough upper figure, labelled rough: 136042 to 176725 us per view (mean 154414 us over 62 runs). ROUGH upper figure: wall time of one evaluator run divided by its views. Each run renders every method in its CSV, loads the mesh and computes PSNR, so it is not per arm and not sort or raster time alone.

## Elapsed time per stage

- breakdown: 3.0 s
- eval: 2958.6 s
- export: 0.5 s
- source: 2.5 s
- train: 18.0 s

## Limits

- The 309 test views were already read twice by idea 185: this is a description of those views, not fresh evidence.
- Counted sort keys, not time. The splat pass is not timed, so no time saving is claimed.
- One mesh (bunny splats), 256 x 256.
- The convolutional head was trained once per seed on CUDA; the seed is chosen on the selection views.

A passing validity gate means the measurement is valid. It never means that a method wins.
