# Idea 218: the sine field of idea 204, timed inside winner 183's frame

Network set timed: **small network set (2 x 32, trained in this folder)**.

Gate: at least 4 of the 5 statues: the sine field of idea 204, timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and skips more triangles than the atlas on the fresh views (worst seed); the wrong-pixel match on the fresh views is reported and does not decide

The deciding numbers come first; every other table is reported only.

## The small network (2 x 32) against the 2 x 64 network and the atlas: skipped triangles on the fresh quality views

Median over the quality views, each arm at its own threshold. Reported beside the result; the gate reads the quality and timed views together (section 4).

| statue | seed | atlas skipped | 2 x 64 skipped | 2 x 32 skipped | 2 x 32 minus 2 x 64 (points) | 2 x 32 minus atlas (points) | 2 x 64 wrong px median / p95 | 2 x 32 wrong px median / p95 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| armadillo | 1337 | 32.2 % | 30.1 % | 26.7 % | -3.44 | -5.49 | 0.06 % / 0.17 % | 0.05 % / 0.13 % |
| dragon_res1 | 1337 | 30.6 % | 30.8 % | 26.7 % | -4.14 | -3.92 | 0.09 % / 0.22 % | 0.08 % / 0.31 % |

Worst seed per statue, small minus 2 x 64: armadillo -3.44 points; dragon_res1 -4.14 points.

Training (stage train_small, CUDA, idea 204's function): armadillo: chosen 2x32_w0_10_lr_0.0003; dragon_res1: chosen 2x32_w0_10_lr_0.0003. Trained in this run: 0 s; statues found done: armadillo, dragon_res1.

## 1. The gate rows (worst seed per statue)

| statue | sine / field (worst seed) | upper end | sine / whole | upper end | more triangles skipped (points, fresh views) | option A |
|---|---:|---:|---:|---:|---:|---|
| armadillo | 1.0223 | 1.0413 | 0.9840 | 1.0490 | -4.99 | fail |
| dragon_res1 | 0.9891 | 1.0304 | 0.9290 | 0.9724 | -3.68 | fail |

A statue passes when sine / field and its upper end are at most 1.015 (faster, or equal within the stopwatch tolerance), sine / whole and its upper end are below 1, and the sine arm skips more triangles than the atlas.

## 2. Controls (A/A twins: the mean ratio over views and seeds, idea 179's statistic)

| statue | twin | mean ratio | error | half-width | holds |
|---|---|---:|---:|---:|---|
| armadillo | whole_b / whole | 1.00057 | 0.00057 | 0.00106 | yes |
| armadillo | field_b / field | 0.99811 | 0.00189 | 0.00733 | yes |
| dragon_res1 | whole_b / whole | 1.02625 | 0.02625 | 0.03904 | NO |
| dragon_res1 | field_b / field | 1.00070 | 0.00070 | 0.00528 | yes |

## 3. The match (set on the match views; checked on the fresh views, reported, not deciding)

| statue | seed | atlas wrong px median / p95 (match views) | sine wrong px median / p95 (match views) | fresh: atlas median / p95 | fresh: sine median / p95 | difference (points) median / p95 | holds |
|---|---:|---|---|---|---|---|---|
| armadillo | 1337 | 0.06 % / 0.31 % | 0.06 % / 0.14 % | 0.11 % / 0.33 % | 0.05 % / 0.14 % | -0.052 / -0.198 | yes |
| dragon_res1 | 1337 | 0.09 % / 0.35 % | 0.08 % / 0.20 % | 0.09 % / 0.49 % | 0.08 % / 0.37 % | -0.011 / -0.115 | yes |

## 4. Skipped triangles and wrongly hidden parts on the fresh views (quality and timed sets together)

| statue | seed | atlas skipped | sine skipped | difference (points) | atlas facing skipped | sine facing skipped | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 31.3 % | 26.3 % | -4.99 | 17.4 % | 10.1 % | 10 | 6 |
| dragon_res1 | 1337 | 30.3 % | 26.6 % | -3.68 | 20.8 % | 14.9 % | 12 | 11 |

## 5. Time by part, seed 1337 (microseconds per frame, median over the timed views)

Frame = the larger of (GPU, submit) + host decision. The scoring pass is inside the GPU time on the frames that rescore; 'one pass' is read by difference from the arm that rescores every frame.

| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | fallback frames | skipped in the timed frames | wrong px in the timed frames |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| armadillo | whole | 44.9 | 44.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | whole_b | 45.1 | 45.1 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | field | 44.2 | 43.9 | 0.2 | 0.3 | gpu | 0.8 % | 7.0 | 0 | 30.7 % | 0.090 % |
| armadillo | field_b | 43.9 | 43.6 | 0.2 | 0.3 | gpu | 0.8 % | 7.0 | 0 | 30.7 % | 0.090 % |
| armadillo | sine | 46.2 | 46.1 | 0.1 | 0.1 | gpu | 0.1 % | 7.0 | 0 | 25.0 % | 0.045 % |
| armadillo | exact | 31.2 | 31.2 | 0.1 | 0.1 | gpu | 0.2 % | 7.0 | 0 | 55.4 % | 0.486 % |
| armadillo | stored_mask_wide | 33.2 | 33.0 | 0.1 | 0.2 | gpu | 0.6 % | 7.0 | 0 | 51.9 % | 0.370 % |
| armadillo | field_nocache | 104.0 | 101.6 | 0.3 | 2.3 | gpu | 2.2 % | 64.0 | 0 | 30.8 % | 0.082 % |
| armadillo | sine_nocache | 88.6 | 88.5 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 25.0 % | 0.045 % |
| dragon_res1 | whole | 103.6 | 103.6 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | whole_b | 103.7 | 103.7 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | field | 96.5 | 96.2 | 0.2 | 0.3 | gpu | 0.3 % | 6.8 | 0 | 29.6 % | 0.138 % |
| dragon_res1 | field_b | 96.2 | 95.8 | 0.2 | 0.3 | gpu | 0.3 % | 6.8 | 0 | 29.6 % | 0.138 % |
| dragon_res1 | sine | 96.3 | 96.3 | 0.1 | 0.0 | gpu | 0.0 % | 6.8 | 0 | 25.8 % | 0.057 % |
| dragon_res1 | exact | 61.5 | 61.4 | 0.1 | 0.1 | gpu | 0.1 % | 6.8 | 0 | 65.5 % | 0.703 % |
| dragon_res1 | stored_mask_wide | 67.7 | 67.6 | 0.1 | 0.2 | gpu | 0.3 % | 6.8 | 0 | 58.9 % | 0.443 % |
| dragon_res1 | field_nocache | 188.8 | 186.6 | 0.3 | 2.3 | gpu | 1.2 % | 64.0 | 0 | 29.4 % | 0.128 % |
| dragon_res1 | sine_nocache | 155.8 | 155.7 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 25.8 % | 0.059 % |

### Which part decided sine against field

| statue | frame difference (sine - field) | of which host decision | of which GPU or submit | one sine pass | one atlas pass | pass difference per frame (at the measured rescoring rate) | read |
|---|---:|---:|---:|---:|---:|---:|---|
| armadillo | 1.9 | -0.3 | 2.2 | 47.6 | 64.8 | -1.9 | sine slower although its pass is not dearer: the draw lost it |
| dragon_res1 | -0.1 | -0.3 | 0.1 | 66.4 | 101.1 | -3.7 | sine faster: pass and draw both lower |

## 6. Reported arms, seed 1337 (median over the timed views of the frame-time ratio)

| statue | field / whole | sine / whole | exact / whole | stored_mask_wide / whole | sine / exact | sine / stored_mask_wide |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 0.9443 | 0.9840 | 0.6893 | 0.7349 | 1.4143 | 1.3573 |
| dragon_res1 | 0.9244 | 0.9290 | 0.5967 | 0.6656 | 1.5439 | 1.4198 |

The exact arm is exact at each path's centre view only; along the path its list is up to 4 degrees stale. The widened stored mask is winner 183's own file (its record has it ahead of the field).

## 7. Model files and the tool's sine arm against numpy (before any timing)

| statue | seed | sine file (bytes) | atlas file (bytes) | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 5448 | 1879140 | 4.84e-06 | 0 of 10812 | 4.53e-06 |
| dragon_res1 | 1337 | 5448 | 1879140 | 5.90e-06 | 0 of 27232 | 4.89e-06 |

## 8. The tool's profile of the atlas (cost by difference, microseconds per frame with a rescoring on every frame)

| statue | variant | GPU | GPU minus the draw |
|---|---|---:|---:|
| armadillo | whole | 46.0 | 11.0 |
| armadillo | whole_mdi_one | 46.1 | 11.1 |
| armadillo | whole_mdi_units | 48.7 | 13.7 |
| armadillo | draw_only | 35.0 | 0.0 |
| armadillo | upload_buffer | 45.1 | 10.1 |
| armadillo | upload_uniform | 34.5 | -0.5 |
| armadillo | compute_side | 83.8 | 48.7 |
| armadillo | compute_side_d2 | 46.2 | 11.2 |
| armadillo | compute_side_barrier | 86.8 | 51.7 |
| armadillo | uniform_compute_side | 63.8 | 28.7 |
| armadillo | vertex_side | 66.7 | 31.7 |
| armadillo | vertex_side_d2 | 35.4 | 0.4 |
| armadillo | vertex_side_barrier | 87.7 | 52.7 |
| armadillo | uniform_vertex_side | 47.8 | 12.8 |
| armadillo | old_compute | 84.2 | 49.2 |
| armadillo | old_vertex | 86.1 | 51.1 |
| armadillo | uniform_compute | 66.0 | 31.0 |
| armadillo | uniform_vertex | 65.5 | 30.5 |
| armadillo | list_subdata | 78.3 | 43.3 |
| armadillo | list_new_store | 67.0 | 32.0 |
| dragon_res1 | whole | 100.0 | 30.1 |
| dragon_res1 | whole_mdi_one | 101.5 | 31.6 |
| dragon_res1 | whole_mdi_units | 101.2 | 31.4 |
| dragon_res1 | draw_only | 69.9 | 0.0 |
| dragon_res1 | upload_buffer | 88.0 | 18.2 |
| dragon_res1 | upload_uniform | 69.8 | -0.1 |
| dragon_res1 | compute_side | 164.4 | 94.5 |
| dragon_res1 | compute_side_d2 | 86.7 | 16.8 |
| dragon_res1 | compute_side_barrier | 165.9 | 96.0 |
| dragon_res1 | uniform_compute_side | 141.5 | 71.6 |
| dragon_res1 | vertex_side | 151.5 | 81.7 |
| dragon_res1 | vertex_side_d2 | 72.2 | 2.3 |
| dragon_res1 | vertex_side_barrier | 170.5 | 100.7 |
| dragon_res1 | uniform_vertex_side | 113.5 | 43.7 |
| dragon_res1 | old_compute | 169.2 | 99.3 |
| dragon_res1 | old_vertex | 177.5 | 107.7 |
| dragon_res1 | uniform_compute | 146.5 | 76.7 |
| dragon_res1 | uniform_vertex | 133.8 | 63.9 |
| dragon_res1 | list_subdata | 167.8 | 97.9 |
| dragon_res1 | list_new_store | 146.3 | 76.5 |

## 9. PyTorch side table (reported only; not frame times). Inference timed on the GPU and on the CPU

| statue | device | cameras | arm | microseconds per pass | per camera | spread of the block medians | steady |
|---|---|---:|---|---:|---:|---:|---|
| armadillo | cuda | 1 | atlas | 222.2 | 222.2 | 2.405 | unsteady |
| armadillo | cuda | 1 | sine | 660.2 | 660.2 | 2.375 | unsteady |
| armadillo | cuda | 1 | sine / atlas | 2.971 (a ratio) | | | unsteady |
| armadillo | cuda | 16 | atlas | 198.6 | 12.4 | 1.022 | yes |
| armadillo | cuda | 16 | sine | 643.9 | 40.2 | 1.009 | yes |
| armadillo | cuda | 16 | sine / atlas | 3.241 (a ratio) | | | yes |
| armadillo | cpu | 1 | atlas | 470.8 | 470.8 | 1.670 | unsteady |
| armadillo | cpu | 1 | sine | 903.4 | 903.4 | 1.110 | unsteady |
| armadillo | cpu | 1 | sine / atlas | 1.919 (a ratio) | | | unsteady |
| armadillo | cpu | 16 | atlas | 1175.5 | 73.5 | 1.510 | unsteady |
| armadillo | cpu | 16 | sine | 27068.1 | 1691.8 | 1.059 | yes |
| armadillo | cpu | 16 | sine / atlas | 23.027 (a ratio) | | | unsteady |
| dragon_res1 | cuda | 1 | atlas | 212.5 | 212.5 | 1.011 | yes |
| dragon_res1 | cuda | 1 | sine | 404.5 | 404.5 | 1.021 | yes |
| dragon_res1 | cuda | 1 | sine / atlas | 1.904 (a ratio) | | | yes |
| dragon_res1 | cuda | 16 | atlas | 246.3 | 15.4 | 1.038 | yes |
| dragon_res1 | cuda | 16 | sine | 1485.9 | 92.9 | 1.003 | yes |
| dragon_res1 | cuda | 16 | sine / atlas | 6.032 (a ratio) | | | yes |
| dragon_res1 | cpu | 1 | atlas | 1100.7 | 1100.7 | 1.007 | yes |
| dragon_res1 | cpu | 1 | sine | 1706.3 | 1706.3 | 1.105 | unsteady |
| dragon_res1 | cpu | 1 | sine / atlas | 1.550 (a ratio) | | | unsteady |
| dragon_res1 | cpu | 16 | atlas | 2768.0 | 173.0 | 1.068 | yes |
| dragon_res1 | cpu | 16 | sine | 60409.7 | 3775.6 | 1.003 | yes |
| dragon_res1 | cpu | 16 | sine / atlas | 21.824 (a ratio) | | | yes |

## 10. Run time by stage (stages run in this process)

- source: 0.3 s (0.6 %)
- views: 5.1 s (8.9 %)
- labels: 15.2 s (26.6 %)
- train_small: 2.5 s (4.4 %)
- reproduce: 0.3 s (0.5 %)
- match: 1.5 s (2.6 %)
- fresh: 0.4 s (0.8 %)
- export: 4.1 s (7.2 %)
- timing: 13.2 s (23.0 %)
- profile: 7.1 s (12.4 %)
- shots: 4.1 s (7.1 %)
- side: 3.5 s (6.0 %)

## Cautions

- The small networks were trained in this folder through idea 204's training function, on idea 204's data, split and labels, with its measured convergence guard. The fresh views were also used by any run of the other network set; each set fixed its threshold on the match views before reading them.
- Wrongly hidden cells and pixels are reported only; they never decide.
- The screenshots of the shots stage must be read before this result is accepted.
- Lucy and the Thai statue are the copies of about 2.5 million triangles; meshes with little self-hiding are not run.

QUICK RUN: wiring and rates only, never a result.
