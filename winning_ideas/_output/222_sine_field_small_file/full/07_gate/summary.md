# Idea 222: the small sine file against winner 183's atlas, timed in winner 183's frame

Gate: at least 4 of the 5 statues: on the fresh views, worst seed, the small sine field (idea 218's 2 x 32 network file), timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer, the network scored on the GPU inside the frame), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and its model file is smaller in bytes than the atlas file; skipped triangles, the wrong-pixel match and wrongly hidden cells are reported and never decide

The deciding table comes first; every other table is reported only.

## 1. The gate (worst seed per statue, fresh views)

| statue | sine / field (worst seed) | upper end | sine / whole | upper end | sine file (bytes) | atlas file (bytes) | times smaller | result |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| armadillo | 1.0091 | 1.0220 | 0.8620 | 0.8772 | 5448 | 1879140 | 345 | fail |
| happy_buddha | 0.9894 | 0.9994 | 0.7708 | 0.7862 | 5448 | 1879140 | 345 | pass |
| lucy_2m5 | 0.9577 | 0.9732 | 0.8161 | 0.8300 | 5448 | 1879140 | 345 | pass |
| thai_statue_2m5 | 0.9745 | 0.9866 | 0.8086 | 0.8214 | 5448 | 1879140 | 345 | pass |
| dragon_res1 | 0.9980 | 1.0121 | 0.8096 | 0.8302 | 5448 | 1879140 | 345 | pass |

A statue passes when sine / field and its upper end are at most 1.015, sine / whole and its upper end are below 1, and the sine file is smaller than the atlas file. The file size is the model file only (both arms share the mesh and cell data). Passing statues: 4 of 5.

## 2. Controls and checks (a broken one ends the run INCOMPLETE, never FAIL)

| statue | twin | mean ratio | error | half-width | holds |
|---|---|---:|---:|---:|---|
| armadillo | whole_b / whole | 0.99999 | 0.00001 | 0.00013 | yes |
| armadillo | field_b / field | 1.00004 | 0.00004 | 0.00061 | yes |
| happy_buddha | whole_b / whole | 0.99997 | 0.00003 | 0.00018 | yes |
| happy_buddha | field_b / field | 0.99976 | 0.00024 | 0.00031 | yes |
| lucy_2m5 | whole_b / whole | 0.99974 | 0.00026 | 0.00030 | yes |
| lucy_2m5 | field_b / field | 1.00001 | 0.00001 | 0.00030 | yes |
| thai_statue_2m5 | whole_b / whole | 1.00005 | 0.00005 | 0.00023 | yes |
| thai_statue_2m5 | field_b / field | 0.99981 | 0.00019 | 0.00025 | yes |
| dragon_res1 | whole_b / whole | 1.00006 | 0.00006 | 0.00012 | yes |
| dragon_res1 | field_b / field | 0.99997 | 0.00003 | 0.00016 | yes |

- Power plan before the timing: {'ok': True, 'plan': 'Turbo', 'override': False}; after: {'ok': True, 'plan': 'Turbo', 'override': False}.
- Pins checked: 101 (idea 218's tool, views, match files, model files, networks; winner 183's views and atlas files). Nothing is trained or exported again.
- New views apart from every view of winner 183, of idea 218's match, quality and timed sets, and of the other new set (0 collisions at 0.05 degrees and 0.05 log distance); nearest other view in degrees:

| statue | set | views | seed | nearest winner 183 | nearest idea 218 | nearest other new set |
|---|---|---:|---:|---:|---:|---:|
| armadillo | quality | 256 | 202622220 | 0.203 | 0.323 | 360.000 |
| armadillo | timed | 108 | 202622270 | 0.925 | 0.375 | 0.898 |
| happy_buddha | quality | 256 | 202622221 | 0.201 | 0.323 | 360.000 |
| happy_buddha | timed | 108 | 202622271 | 0.708 | 0.375 | 0.898 |
| lucy_2m5 | quality | 256 | 202622222 | 0.119 | 0.253 | 360.000 |
| lucy_2m5 | timed | 108 | 202622272 | 0.692 | 0.780 | 0.778 |
| thai_statue_2m5 | quality | 256 | 202622223 | 0.518 | 0.529 | 360.000 |
| thai_statue_2m5 | timed | 108 | 202622273 | 0.521 | 0.280 | 0.778 |
| dragon_res1 | quality | 256 | 202622224 | 0.260 | 0.544 | 360.000 |
| dragon_res1 | timed | 108 | 202622274 | 0.444 | 0.443 | 0.532 |

- The tool's sine arm against numpy (before any timing):

| statue | seed | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |
|---|---:|---:|---:|---:|
| armadillo | 1337 | 6.93e-06 | 0 of 43248 | 5.84e-06 |
| armadillo | 2024 | 6.26e-06 | 0 of 43248 | 5.72e-06 |
| armadillo | 7 | 5.52e-06 | 0 of 43248 | 5.78e-06 |
| happy_buddha | 1337 | 1.29e-05 | 0 of 135936 | 1.20e-05 |
| happy_buddha | 2024 | 1.61e-05 | 0 of 135936 | 1.45e-05 |
| happy_buddha | 7 | 1.72e-05 | 0 of 135936 | 1.41e-05 |
| lucy_2m5 | 1337 | 9.26e-06 | 0 of 306208 | 9.63e-06 |
| lucy_2m5 | 2024 | 1.15e-05 | 0 of 306208 | 1.27e-05 |
| lucy_2m5 | 7 | 6.73e-06 | 0 of 306208 | 6.99e-06 |
| thai_statue_2m5 | 1337 | 1.93e-05 | 0 of 310000 | 1.76e-05 |
| thai_statue_2m5 | 2024 | 1.69e-05 | 0 of 310000 | 1.68e-05 |
| thai_statue_2m5 | 7 | 1.54e-05 | 0 of 310000 | 1.29e-05 |
| dragon_res1 | 1337 | 5.84e-06 | 0 of 108928 | 5.60e-06 |
| dragon_res1 | 2024 | 6.60e-06 | 0 of 108928 | 6.30e-06 |
| dragon_res1 | 7 | 5.59e-06 | 0 of 108928 | 5.60e-06 |

## 3. Reported only: skipped triangles, wrong pixels, wrongly hidden cells (fresh quality and timed views together)

| statue | seed | atlas skipped | sine skipped | difference (points) | atlas wrong px median / p95 | sine wrong px median / p95 | match holds | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |
|---|---:|---:|---:|---:|---|---|---|---:|---:|
| armadillo | 1337 | 31.4 % | 29.1 % | -2.35 | 0.08 % / 0.37 % | 0.08 % / 0.21 % | yes | 9 | 8 |
| armadillo | 2024 | 31.0 % | 27.7 % | -3.35 | 0.08 % / 0.36 % | 0.07 % / 0.20 % | yes | 9 | 7 |
| armadillo | 7 | 31.9 % | 28.6 % | -3.28 | 0.09 % / 0.47 % | 0.08 % / 0.23 % | yes | 10 | 8 |
| happy_buddha | 1337 | 35.5 % | 32.9 % | -2.56 | 0.08 % / 0.37 % | 0.08 % / 0.26 % | yes | 10 | 9 |
| happy_buddha | 2024 | 36.9 % | 35.9 % | -0.92 | 0.10 % / 0.48 % | 0.10 % / 0.38 % | yes | 12 | 12 |
| happy_buddha | 7 | 36.5 % | 34.1 % | -2.34 | 0.09 % / 0.52 % | 0.10 % / 0.32 % | yes | 11 | 11 |
| lucy_2m5 | 1337 | 25.2 % | 26.5 % | +1.29 | 0.04 % / 0.38 % | 0.04 % / 0.46 % | yes | 7 | 7 |
| lucy_2m5 | 2024 | 26.5 % | 27.9 % | +1.37 | 0.05 % / 0.46 % | 0.04 % / 0.64 % | yes | 10 | 9 |
| lucy_2m5 | 7 | 26.1 % | 28.1 % | +1.93 | 0.05 % / 0.61 % | 0.04 % / 0.59 % | yes | 9 | 8 |
| thai_statue_2m5 | 1337 | 28.7 % | 26.5 % | -2.17 | 0.06 % / 0.68 % | 0.06 % / 0.39 % | yes | 11 | 8 |
| thai_statue_2m5 | 2024 | 28.2 % | 28.6 % | +0.40 | 0.06 % / 0.55 % | 0.06 % / 0.53 % | yes | 10 | 9 |
| thai_statue_2m5 | 7 | 28.3 % | 27.7 % | -0.60 | 0.06 % / 0.60 % | 0.05 % / 0.54 % | yes | 10 | 9 |
| dragon_res1 | 1337 | 30.2 % | 28.5 % | -1.70 | 0.09 % / 0.42 % | 0.09 % / 0.27 % | yes | 11 | 12 |
| dragon_res1 | 2024 | 30.4 % | 28.3 % | -2.11 | 0.09 % / 0.53 % | 0.09 % / 0.26 % | yes | 12 | 11 |
| dragon_res1 | 7 | 30.2 % | 28.4 % | -1.74 | 0.09 % / 0.53 % | 0.09 % / 0.27 % | yes | 12 | 10 |

The sine threshold of each network is idea 218's, set on its own match views, not on these views.

## 4. Time by part, seed 1337 (microseconds per frame, median over the timed views)

Frame = the larger of (GPU, submit) + host decision. The network is scored on the GPU inside the frame, so its cost is inside the GPU number of every frame that rescores.

| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | fallback frames | skipped in the timed frames | wrong px in the timed frames |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| armadillo | whole | 46.1 | 46.1 | 0.0 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | whole_b | 46.1 | 46.1 | 0.0 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | field | 38.8 | 38.6 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 31.2 % | 0.083 % |
| armadillo | field_b | 38.7 | 38.4 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 31.2 % | 0.083 % |
| armadillo | sine | 39.2 | 39.1 | 0.1 | 0.0 | gpu | 0.1 % | 7.0 | 0 | 28.6 % | 0.067 % |
| happy_buddha | whole | 134.1 | 134.1 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| happy_buddha | whole_b | 134.1 | 134.1 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| happy_buddha | field | 103.7 | 103.4 | 0.2 | 0.3 | gpu | 0.3 % | 6.5 | 0 | 35.6 % | 0.085 % |
| happy_buddha | field_b | 103.8 | 103.5 | 0.1 | 0.3 | gpu | 0.3 % | 6.5 | 0 | 35.6 % | 0.085 % |
| happy_buddha | sine | 103.4 | 103.4 | 0.1 | 0.0 | gpu | 0.0 % | 6.5 | 0 | 32.1 % | 0.069 % |
| lucy_2m5 | whole | 319.9 | 319.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| lucy_2m5 | whole_b | 319.9 | 319.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| lucy_2m5 | field | 276.6 | 276.3 | 0.2 | 0.3 | gpu | 0.1 % | 6.8 | 0 | 25.8 % | 0.062 % |
| lucy_2m5 | field_b | 276.2 | 275.9 | 0.2 | 0.3 | gpu | 0.1 % | 6.8 | 0 | 25.8 % | 0.062 % |
| lucy_2m5 | sine | 260.5 | 260.5 | 0.1 | 0.1 | gpu | 0.0 % | 6.8 | 0 | 26.8 % | 0.044 % |
| thai_statue_2m5 | whole | 315.0 | 315.0 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| thai_statue_2m5 | whole_b | 314.8 | 314.8 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| thai_statue_2m5 | field | 261.3 | 261.0 | 0.2 | 0.3 | gpu | 0.1 % | 6.5 | 0 | 30.0 % | 0.137 % |
| thai_statue_2m5 | field_b | 261.7 | 261.4 | 0.2 | 0.3 | gpu | 0.1 % | 6.5 | 0 | 30.0 % | 0.137 % |
| thai_statue_2m5 | sine | 256.3 | 256.2 | 0.1 | 0.0 | gpu | 0.0 % | 6.5 | 0 | 27.0 % | 0.049 % |
| dragon_res1 | whole | 107.2 | 107.1 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | whole_b | 107.3 | 107.3 | 0.0 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | field | 86.3 | 86.0 | 0.1 | 0.3 | gpu | 0.3 % | 6.5 | 0 | 31.4 % | 0.108 % |
| dragon_res1 | field_b | 86.3 | 86.1 | 0.1 | 0.3 | gpu | 0.3 % | 6.5 | 0 | 31.4 % | 0.108 % |
| dragon_res1 | sine | 87.2 | 87.2 | 0.1 | 0.0 | gpu | 0.1 % | 6.5 | 0 | 29.3 % | 0.079 % |

### Sine against field, seed 1337

| statue | frame difference (sine - field) | of which host decision | of which GPU or submit |
|---|---:|---:|---:|
| armadillo | 0.3 | -0.2 | 0.6 |
| happy_buddha | -0.3 | -0.2 | -0.0 |
| lucy_2m5 | -16.1 | -0.2 | -15.9 |
| thai_statue_2m5 | -5.1 | -0.2 | -4.8 |
| dragon_res1 | 0.9 | -0.2 | 1.1 |

## 5. Run time by stage

- source: 0.2 s
- views: 54.8 s
- fresh: 14.1 s
- parity: 43.6 s
- timing: 2435.7 s
- shots: 16.2 s
- gate: this stage (not yet recorded)

## Cautions

- The network is scored in the frame on the GPU (the scoring pass in the shader, FP32), inside the timed number. The CPU and GPU PyTorch side table is not redone: it is in idea 218's record (GPU 383 to 411 microseconds, CPU 810 to 5419 microseconds per camera, one camera).
- Nothing is trained here. The networks, model files, thresholds and tool are idea 218's, read by path and pinned.
- Skipped triangles, the wrong-pixel match and wrongly hidden cells are reported only; they never decide.
- The screenshots of the shots stage must be read before this result is accepted.
- One resolution (1024 x 1024); five statues; statues with little self-hiding are not run; the 2 x 64 network is not run.
- The file size is the model file only; the mesh and cell data are shared by both arms.
