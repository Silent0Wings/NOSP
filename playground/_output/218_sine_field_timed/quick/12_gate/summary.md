# Idea 218: the sine field of idea 204, timed inside winner 183's frame

Gate: at least 4 of the 5 statues: the sine field of idea 204, timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and skips more triangles than the atlas on the fresh views (worst seed); the wrong-pixel match on the fresh views is reported and does not decide

The deciding numbers come first; every other table is reported only.

## 1. The gate rows (worst seed per statue)

| statue | sine / field (worst seed) | upper end | sine / whole | upper end | more triangles skipped (points, fresh views) | option A |
|---|---:|---:|---:|---:|---:|---|
| armadillo | 1.0809 | 1.0896 | 1.0421 | 1.0681 | -2.33 | fail |
| dragon_res1 | 1.0435 | 1.0885 | 0.9378 | 0.9865 | +0.36 | fail |

A statue passes when sine / field and its upper end are at most 1.015 (faster, or equal within the stopwatch tolerance), sine / whole and its upper end are below 1, and the sine arm skips more triangles than the atlas.

## 2. Controls (A/A twins: the mean ratio over views and seeds, idea 179's statistic)

| statue | twin | mean ratio | error | half-width | holds |
|---|---|---:|---:|---:|---|
| armadillo | whole_b / whole | 0.99984 | 0.00016 | 0.00025 | yes |
| armadillo | field_b / field | 1.00387 | 0.00387 | 0.00426 | yes |
| dragon_res1 | whole_b / whole | 1.00213 | 0.00213 | 0.00338 | yes |
| dragon_res1 | field_b / field | 0.99915 | 0.00085 | 0.00475 | yes |

## 3. The match (set on the match views; checked on the fresh views, reported, not deciding)

| statue | seed | atlas wrong px median / p95 (match views) | sine wrong px median / p95 (match views) | fresh: atlas median / p95 | fresh: sine median / p95 | difference (points) median / p95 | holds |
|---|---:|---|---|---|---|---|---|
| armadillo | 1337 | 0.06 % / 0.34 % | 0.06 % / 0.16 % | 0.09 % / 0.33 % | 0.06 % / 0.19 % | -0.030 / -0.141 | yes |
| dragon_res1 | 1337 | 0.08 % / 0.24 % | 0.08 % / 0.22 % | 0.08 % / 0.49 % | 0.08 % / 0.21 % | +0.000 / -0.277 | yes |

## 4. Skipped triangles and wrongly hidden parts on the fresh views (quality and timed sets together)

| statue | seed | atlas skipped | sine skipped | difference (points) | atlas facing skipped | sine facing skipped | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 32.2 % | 29.8 % | -2.33 | 18.5 % | 14.6 % | 10 | 7 |
| dragon_res1 | 1337 | 30.3 % | 30.6 % | +0.36 | 20.8 % | 19.3 % | 11 | 10 |

## 5. Time by part, seed 1337 (microseconds per frame, median over the timed views)

Frame = the larger of (GPU, submit) + host decision. The scoring pass is inside the GPU time on the frames that rescore; 'one pass' is read by difference from the arm that rescores every frame.

| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | fallback frames | skipped in the timed frames | wrong px in the timed frames |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| armadillo | whole | 44.9 | 44.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | whole_b | 44.9 | 44.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | field | 44.3 | 43.9 | 0.2 | 0.3 | gpu | 0.8 % | 6.8 | 0 | 30.5 % | 0.047 % |
| armadillo | field_b | 44.8 | 44.4 | 0.2 | 0.3 | gpu | 0.7 % | 6.8 | 0 | 30.5 % | 0.047 % |
| armadillo | sine | 47.7 | 47.7 | 0.1 | 0.1 | gpu | 0.1 % | 6.8 | 0 | 30.0 % | 0.045 % |
| armadillo | exact | 31.4 | 31.3 | 0.1 | 0.1 | gpu | 0.2 % | 6.8 | 0 | 56.0 % | 0.333 % |
| armadillo | stored_mask_wide | 33.2 | 32.9 | 0.1 | 0.2 | gpu | 0.7 % | 6.8 | 0 | 53.1 % | 0.270 % |
| armadillo | field_nocache | 97.1 | 94.4 | 0.3 | 2.7 | gpu | 2.8 % | 64.0 | 0 | 30.6 % | 0.045 % |
| armadillo | sine_nocache | 138.4 | 138.3 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 30.0 % | 0.046 % |
| dragon_res1 | whole | 102.3 | 102.2 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | whole_b | 102.2 | 102.2 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | field | 90.0 | 89.6 | 0.2 | 0.3 | gpu | 0.4 % | 6.7 | 0 | 32.0 % | 0.088 % |
| dragon_res1 | field_b | 90.3 | 89.9 | 0.2 | 0.3 | gpu | 0.4 % | 6.7 | 0 | 32.0 % | 0.088 % |
| dragon_res1 | sine | 93.6 | 93.6 | 0.1 | 0.1 | gpu | 0.1 % | 6.7 | 0 | 32.9 % | 0.088 % |
| dragon_res1 | exact | 57.2 | 57.2 | 0.1 | 0.0 | gpu | 0.1 % | 6.7 | 0 | 66.3 % | 0.708 % |
| dragon_res1 | stored_mask_wide | 61.9 | 61.7 | 0.1 | 0.2 | gpu | 0.4 % | 6.7 | 0 | 60.1 % | 0.196 % |
| dragon_res1 | field_nocache | 190.8 | 188.2 | 0.3 | 2.6 | gpu | 1.4 % | 64.0 | 0 | 32.0 % | 0.088 % |
| dragon_res1 | sine_nocache | 239.6 | 239.4 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 33.0 % | 0.086 % |

### Which part decided sine against field

| statue | frame difference (sine - field) | of which host decision | of which GPU or submit | one sine pass | one atlas pass | pass difference per frame (at the measured rescoring rate) | read |
|---|---:|---:|---:|---:|---:|---:|---|
| armadillo | 3.5 | -0.3 | 3.8 | 101.3 | 56.4 | 4.7 | sine slower: its pass costs more than the skipped triangles give back |
| dragon_res1 | 3.7 | -0.3 | 4.0 | 162.8 | 110.1 | 5.5 | sine slower: its pass costs more than the skipped triangles give back |

## 6. Reported arms, seed 1337 (median over the timed views of the frame-time ratio)

| statue | field / whole | sine / whole | exact / whole | stored_mask_wide / whole | sine / exact | sine / stored_mask_wide |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 0.9588 | 1.0421 | 0.6774 | 0.7295 | 1.4989 | 1.4085 |
| dragon_res1 | 0.8931 | 0.9378 | 0.5621 | 0.6242 | 1.6234 | 1.4934 |

The exact arm is exact at each path's centre view only; along the path its list is up to 4 degrees stale. The widened stored mask is winner 183's own file (its record has it ahead of the field).

## 7. Model files and the tool's sine arm against numpy (before any timing)

| statue | seed | sine file (bytes) | atlas file (bytes) | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 19016 | 1879140 | 7.52e-06 | 0 of 10812 | 6.91e-06 |
| dragon_res1 | 1337 | 19016 | 1879140 | 6.37e-06 | 0 of 27232 | 6.32e-06 |

## 8. The tool's profile of the atlas (cost by difference, microseconds per frame with a rescoring on every frame)

| statue | variant | GPU | GPU minus the draw |
|---|---|---:|---:|
| armadillo | whole | 47.4 | 9.8 |
| armadillo | whole_mdi_one | 47.9 | 10.3 |
| armadillo | whole_mdi_units | 49.9 | 12.3 |
| armadillo | draw_only | 37.6 | 0.0 |
| armadillo | upload_buffer | 51.5 | 13.9 |
| armadillo | upload_uniform | 37.1 | -0.5 |
| armadillo | compute_side | 93.4 | 55.9 |
| armadillo | compute_side_d2 | 52.8 | 15.2 |
| armadillo | compute_side_barrier | 96.8 | 59.2 |
| armadillo | uniform_compute_side | 70.4 | 32.8 |
| armadillo | vertex_side | 70.9 | 33.3 |
| armadillo | vertex_side_d2 | 37.2 | -0.3 |
| armadillo | vertex_side_barrier | 92.5 | 55.0 |
| armadillo | uniform_vertex_side | 49.8 | 12.2 |
| armadillo | old_compute | 90.0 | 52.5 |
| armadillo | old_vertex | 94.3 | 56.7 |
| armadillo | uniform_compute | 71.1 | 33.5 |
| armadillo | uniform_vertex | 70.1 | 32.5 |
| armadillo | list_subdata | 79.8 | 42.2 |
| armadillo | list_new_store | 69.7 | 32.1 |
| dragon_res1 | whole | 102.5 | 33.7 |
| dragon_res1 | whole_mdi_one | 102.5 | 33.8 |
| dragon_res1 | whole_mdi_units | 102.7 | 34.0 |
| dragon_res1 | draw_only | 68.7 | 0.0 |
| dragon_res1 | upload_buffer | 82.8 | 14.1 |
| dragon_res1 | upload_uniform | 70.4 | 1.7 |
| dragon_res1 | compute_side | 160.3 | 91.6 |
| dragon_res1 | compute_side_d2 | 82.8 | 14.1 |
| dragon_res1 | compute_side_barrier | 164.9 | 96.2 |
| dragon_res1 | uniform_compute_side | 141.2 | 72.4 |
| dragon_res1 | vertex_side | 149.3 | 80.5 |
| dragon_res1 | vertex_side_d2 | 68.1 | -0.6 |
| dragon_res1 | vertex_side_barrier | 166.9 | 98.2 |
| dragon_res1 | uniform_vertex_side | 108.0 | 39.3 |
| dragon_res1 | old_compute | 167.8 | 99.0 |
| dragon_res1 | old_vertex | 174.8 | 106.1 |
| dragon_res1 | uniform_compute | 146.3 | 77.5 |
| dragon_res1 | uniform_vertex | 130.9 | 62.1 |
| dragon_res1 | list_subdata | 174.3 | 105.6 |
| dragon_res1 | list_new_store | 146.2 | 77.5 |

## 9. PyTorch side table (reported only; not frame times). Inference timed on the GPU and on the CPU

| statue | device | cameras | arm | microseconds per pass | per camera | spread of the block medians | steady |
|---|---|---:|---|---:|---:|---:|---|
| armadillo | cuda | 1 | atlas | 218.4 | 218.4 | 1.054 | yes |
| armadillo | cuda | 1 | sine | 400.2 | 400.2 | 1.016 | yes |
| armadillo | cuda | 1 | sine / atlas | 1.832 (a ratio) | | | yes |
| armadillo | cuda | 16 | atlas | 203.0 | 12.7 | 1.022 | yes |
| armadillo | cuda | 16 | sine | 1107.9 | 69.2 | 1.001 | yes |
| armadillo | cuda | 16 | sine / atlas | 5.458 (a ratio) | | | yes |
| armadillo | cpu | 1 | atlas | 380.7 | 380.7 | 1.123 | unsteady |
| armadillo | cpu | 1 | sine | 1498.3 | 1498.3 | 1.126 | unsteady |
| armadillo | cpu | 1 | sine / atlas | 3.936 (a ratio) | | | unsteady |
| armadillo | cpu | 16 | atlas | 1185.9 | 74.1 | 1.111 | unsteady |
| armadillo | cpu | 16 | sine | 47175.0 | 2948.4 | 1.001 | yes |
| armadillo | cpu | 16 | sine / atlas | 39.778 (a ratio) | | | unsteady |
| dragon_res1 | cuda | 1 | atlas | 305.5 | 305.5 | 1.042 | yes |
| dragon_res1 | cuda | 1 | sine | 610.2 | 610.2 | 1.027 | yes |
| dragon_res1 | cuda | 1 | sine / atlas | 1.998 (a ratio) | | | yes |
| dragon_res1 | cuda | 16 | atlas | 246.0 | 15.4 | 1.043 | yes |
| dragon_res1 | cuda | 16 | sine | 2615.5 | 163.5 | 1.001 | yes |
| dragon_res1 | cuda | 16 | sine / atlas | 10.633 (a ratio) | | | yes |
| dragon_res1 | cpu | 1 | atlas | 1176.4 | 1176.4 | 1.244 | unsteady |
| dragon_res1 | cpu | 1 | sine | 3927.2 | 3927.2 | 1.193 | unsteady |
| dragon_res1 | cpu | 1 | sine / atlas | 3.338 (a ratio) | | | unsteady |
| dragon_res1 | cpu | 16 | atlas | 2818.7 | 176.2 | 1.177 | unsteady |
| dragon_res1 | cpu | 16 | sine | 118471.3 | 7404.5 | 1.006 | yes |
| dragon_res1 | cpu | 16 | sine / atlas | 42.030 (a ratio) | | | unsteady |

## 10. Run time by stage (stages run in this process)

- source: 0.2 s (0.4 %)
- views: 5.1 s (9.0 %)
- labels: 15.2 s (26.7 %)
- reproduce: 3.0 s (5.3 %)
- match: 0.3 s (0.5 %)
- fresh: 0.4 s (0.7 %)
- export: 4.2 s (7.4 %)
- timing: 13.2 s (23.2 %)
- profile: 7.1 s (12.5 %)
- shots: 4.0 s (7.1 %)
- side: 4.0 s (7.1 %)

## Cautions

- Idea 204's networks are reused, not retrained. Idea 204's convergence guard was replaced after its training (decision 343); that mark stays on this record.
- Wrongly hidden cells and pixels are reported only; they never decide.
- The screenshots of the shots stage must be read before this result is accepted.
- Lucy and the Thai statue are the copies of about 2.5 million triangles; meshes with little self-hiding are not run.

QUICK RUN: wiring and rates only, never a result.
