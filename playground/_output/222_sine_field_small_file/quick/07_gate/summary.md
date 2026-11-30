# Idea 222: the small sine file against winner 183's atlas, timed in winner 183's frame

Gate: at least 4 of the 5 statues: on the fresh views, worst seed, the small sine field (idea 218's 2 x 32 network file), timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer, the network scored on the GPU inside the frame), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and its model file is smaller in bytes than the atlas file; skipped triangles, the wrong-pixel match and wrongly hidden cells are reported and never decide

The deciding table comes first; every other table is reported only.

## 1. The gate (worst seed per statue, fresh views)

| statue | sine / field (worst seed) | upper end | sine / whole | upper end | sine file (bytes) | atlas file (bytes) | times smaller | result |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| armadillo | 1.0025 | 1.0259 | 0.9441 | 1.0291 | 5448 | 1879140 | 345 | fail |
| dragon_res1 | 0.9758 | 0.9942 | 0.9029 | 0.9711 | 5448 | 1879140 | 345 | pass |

A statue passes when sine / field and its upper end are at most 1.015, sine / whole and its upper end are below 1, and the sine file is smaller than the atlas file. The file size is the model file only (both arms share the mesh and cell data). Passing statues: 1 of 2.

## 2. Controls and checks (a broken one ends the run INCOMPLETE, never FAIL)

| statue | twin | mean ratio | error | half-width | holds |
|---|---|---:|---:|---:|---|
| armadillo | whole_b / whole | 1.00063 | 0.00063 | 0.00185 | yes |
| armadillo | field_b / field | 0.98740 | 0.01260 | 0.01440 | yes |
| dragon_res1 | whole_b / whole | 1.00065 | 0.00065 | 0.00118 | yes |
| dragon_res1 | field_b / field | 0.99448 | 0.00552 | 0.00886 | yes |

- Power plan before the timing: {'ok': True, 'plan': 'Turbo', 'override': False}; after: {'ok': True, 'plan': 'Turbo', 'override': False}.
- Pins checked: 41 (idea 218's tool, views, match files, model files, networks; winner 183's views and atlas files). Nothing is trained or exported again.
- New views apart from every view of winner 183, of idea 218's match, quality and timed sets, and of the other new set (0 collisions at 0.05 degrees and 0.05 log distance); nearest other view in degrees:

| statue | set | views | seed | nearest winner 183 | nearest idea 218 | nearest other new set |
|---|---|---:|---:|---:|---:|---:|
| armadillo | quality | 32 | 202622220 | 0.686 | 0.369 | 360.000 |
| armadillo | timed | 12 | 202622270 | 0.549 | 1.682 | 14.358 |
| dragon_res1 | quality | 32 | 202622224 | 0.697 | 0.674 | 360.000 |
| dragon_res1 | timed | 12 | 202622274 | 0.897 | 0.950 | 10.793 |

- The tool's sine arm against numpy (before any timing):

| statue | seed | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |
|---|---:|---:|---:|---:|
| armadillo | 1337 | 4.85e-06 | 0 of 10812 | 4.65e-06 |
| dragon_res1 | 1337 | 6.06e-06 | 0 of 27232 | 5.48e-06 |

## 3. Reported only: skipped triangles, wrong pixels, wrongly hidden cells (fresh quality and timed views together)

| statue | seed | atlas skipped | sine skipped | difference (points) | atlas wrong px median / p95 | sine wrong px median / p95 | match holds | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |
|---|---:|---:|---:|---:|---|---|---|---:|---:|
| armadillo | 1337 | 33.1 % | 30.3 % | -2.75 | 0.08 % / 0.85 % | 0.09 % / 0.26 % | yes | 8 | 9 |
| dragon_res1 | 1337 | 28.9 % | 27.0 % | -1.88 | 0.09 % / 0.56 % | 0.09 % / 0.24 % | yes | 12 | 12 |

The sine threshold of each network is idea 218's, set on its own match views, not on these views.

## 4. Time by part, seed 1337 (microseconds per frame, median over the timed views)

Frame = the larger of (GPU, submit) + host decision. The network is scored on the GPU inside the frame, so its cost is inside the GPU number of every frame that rescores.

| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | fallback frames | skipped in the timed frames | wrong px in the timed frames |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| armadillo | whole | 45.8 | 45.8 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | whole_b | 45.8 | 45.8 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | field | 41.1 | 40.8 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 34.0 % | 0.213 % |
| armadillo | field_b | 41.2 | 40.9 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 34.0 % | 0.213 % |
| armadillo | sine | 44.0 | 44.0 | 0.1 | 0.0 | gpu | 0.1 % | 7.0 | 0 | 30.7 % | 0.060 % |
| dragon_res1 | whole | 102.4 | 102.4 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | whole_b | 102.3 | 102.3 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | field | 96.9 | 96.6 | 0.2 | 0.3 | gpu | 0.3 % | 6.4 | 0 | 26.3 % | 0.135 % |
| dragon_res1 | field_b | 96.9 | 96.7 | 0.1 | 0.3 | gpu | 0.3 % | 6.4 | 0 | 26.3 % | 0.135 % |
| dragon_res1 | sine | 95.2 | 95.1 | 0.1 | 0.0 | gpu | 0.0 % | 6.4 | 0 | 26.3 % | 0.082 % |

### Sine against field, seed 1337

| statue | frame difference (sine - field) | of which host decision | of which GPU or submit |
|---|---:|---:|---:|
| armadillo | 2.9 | -0.2 | 3.2 |
| dragon_res1 | -1.7 | -0.2 | -1.5 |

## 5. Run time by stage

- source: 0.1 s
- views: 15.2 s
- fresh: 3.1 s
- parity: 4.1 s
- timing: 8.1 s
- shots: 4.1 s
- gate: this stage (not yet recorded)

## Cautions

- The network is scored in the frame on the GPU (the scoring pass in the shader, FP32), inside the timed number. The CPU and GPU PyTorch side table is not redone: it is in idea 218's record (GPU 383 to 411 microseconds, CPU 810 to 5419 microseconds per camera, one camera).
- Nothing is trained here. The networks, model files, thresholds and tool are idea 218's, read by path and pinned.
- Skipped triangles, the wrong-pixel match and wrongly hidden cells are reported only; they never decide.
- The screenshots of the shots stage must be read before this result is accepted.
- One resolution (1024 x 1024); five statues; statues with little self-hiding are not run; the 2 x 64 network is not run.
- The file size is the model file only; the mesh and cell data are shared by both arms.

QUICK RUN: wiring only, never a result.
