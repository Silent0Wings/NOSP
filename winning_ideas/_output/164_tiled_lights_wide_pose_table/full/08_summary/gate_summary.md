# 164_tiled_lights_wide_pose_table - gate summary (full run)

gate: the standard gate with the plain arm as its whole-frame counterpart: for every size tier (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's light set (128 point lights) and the held-out far cap views of idea 140's run (read from its recorded run and pinned), each mesh entering with its worst of the 3 draw-order seeds, the median over the tier's meshes of the method's whole cost (the table arm: the pose key of the view; on a hit the cell's conservative per-tile light lists copied out, on a miss the binned build; then the per-tile light loop over the lists; then the upload of the tile grid and the light index list to two GL buffers; every cost counted) is below 1 against the binned baseline (the view's boundary planes, every light tested against them, the per-tile lists from column and row bit sets, the same per-tile light loop, the same upload) AND below 1 against the plain arm (every tile's light loop over all lights of the scene, with no list build, no lookup and no hand-off upload), and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is below 1 against each of the two; the table arm misses no (tile, light) pair of the exact lists on any held-out view of the tier; and the table serves at least half of the tier's held-out views, else INCOMPLETE. The pooled A/A control (the binned build timed twice, alternating) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, and the renderer must be the RTX 3080; if one of these fails, the verdict is INCOMPLETE. A PASS is recorded unearned when a tier's table lists hold more than 10 % more pairs than the exact lists, or when its table arm, timed as single calls with the cell evicted from the CPU cache before each call, is not faster than the binned build timed as single calls. The 16 x 4 x 4 layout, the narrow table of idea 148, the exact lists (oracle), the table memory, the list growth and the cold calls are reported only.

DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, PLAYGROUND_RULES sections 16 and 17).

Decision: PASS UNEARNED: T100k (the table lists hold 359.4 % more pairs than the exact lists); T250k (the table lists hold 374.5 % more pairs than the exact lists); T500k (the table lists hold 378.5 % more pairs than the exact lists).

## The gate: the wide table against the binned build and against the plain arm (whole cost, every cost counted)

| tier | meshes | wide / binned | CI upper | wide / plain | CI upper | missed pairs | hits | list growth | table MiB | cold / binned | A/A | A/A half-width | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| T100k | 3 | 0.5620 | 0.6098 | 0.1300 | 0.1410 | 0 | 98.46 % | 359.38 % | 400.6 | 0.7951 | 1.0000 | 0.057 % | pass | yes |
| T250k | 3 | 0.5754 | 0.6213 | 0.1333 | 0.1443 | 0 | 98.46 % | 374.48 % | 412.5 | 0.8377 | 1.0005 | 0.073 % | pass | yes |
| T500k | 3 | 0.5798 | 0.6317 | 0.1351 | 0.1470 | 0 | 97.84 % | 378.51 % | 431.3 | 0.7803 | 0.9997 | 0.062 % | pass | yes |

## Reported only: the other layouts, the exact lists and the plain arm against the binned build

| tier | arm | arm / binned | CI upper | missed pairs | table MiB |
|---|---|---:|---:|---:|---:|
| T100k | 16x4x4 | 0.6109 | 0.6544 | 0 | 277.5 |
| T100k | narrow148 | 0.8545 | 0.9279 | 0 | 172.6 |
| T100k | plain (no tiling) | 4.3532 | 4.3599 | - | - |
| T100k | exact (oracle, copied lists) | 0.3525 | 0.3530 | 0 | - |
| T250k | 16x4x4 | 0.6043 | 0.6352 | 0 | 286.8 |
| T250k | narrow148 | 0.8524 | 0.9264 | 0 | 177.8 |
| T250k | plain (no tiling) | 4.3552 | 4.3608 | - | - |
| T250k | exact (oracle, copied lists) | 0.3552 | 0.3561 | 0 | - |
| T500k | 16x4x4 | 0.6419 | 0.6880 | 0 | 301.1 |
| T500k | narrow148 | 0.8728 | 0.9363 | 0 | 186.2 |
| T500k | plain (no tiling) | 4.3232 | 4.3279 | - | - |
| T500k | exact (oracle, copied lists) | 0.3490 | 0.3496 | 0 | - |

## Per mesh (reporting seed: the worst of the 3 for the table against the binned build)

- T100k_3 (T100k, seed 1337): binned 2.95 us, plain 12.80 us, wide table 1.73 us, oracle 1.04 us per call; hits 97.22 %, missed 0 over all seeds; list growth wide +390.19 %, 16x4x4 +505.94 %, narrow148 +97.94 %; memory wide 419.5 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 293.5 MiB, narrow148 181.0 MiB
- T100k_1 (T100k, seed 7): binned 2.97 us, plain 12.88 us, wide table 1.67 us, oracle 1.03 us per call; hits 99.07 %, missed 0 over all seeds; list growth wide +369.73 %, 16x4x4 +461.93 %, narrow148 +98.20 %; memory wide 412.9 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 287.7 MiB, narrow148 177.9 MiB
- T100k_2 (T100k, seed 1337): binned 2.94 us, plain 12.83 us, wide table 1.57 us, oracle 1.03 us per call; hits 99.07 %, missed 0 over all seeds; list growth wide +315.82 %, 16x4x4 +402.97 %, narrow148 +93.25 %; memory wide 369.4 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 251.4 MiB, narrow148 158.9 MiB
- T250k_3 (T250k, seed 7): binned 2.94 us, plain 12.87 us, wide table 1.77 us, oracle 1.04 us per call; hits 100.00 %, missed 0 over all seeds; list growth wide +436.10 %, 16x4x4 +476.07 %, narrow148 +102.48 %; memory wide 417.4 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 290.7 MiB, narrow148 179.9 MiB
- T250k_2 (T250k, seed 1337): binned 2.96 us, plain 12.83 us, wide table 1.63 us, oracle 1.03 us per call; hits 96.30 %, missed 0 over all seeds; list growth wide +309.34 %, 16x4x4 +427.97 %, narrow148 +81.75 %; memory wide 409.9 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 284.8 MiB, narrow148 176.7 MiB
- T250k_1 (T250k, seed 2024): binned 2.98 us, plain 12.85 us, wide table 1.71 us, oracle 1.07 us per call; hits 99.07 %, missed 0 over all seeds; list growth wide +376.70 %, 16x4x4 +443.08 %, narrow148 +112.34 %; memory wide 410.3 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 284.8 MiB, narrow148 176.7 MiB
- T500k_3 (T500k, seed 2024): binned 2.97 us, plain 12.81 us, wide table 1.76 us, oracle 1.04 us per call; hits 99.07 %, missed 0 over all seeds; list growth wide +383.98 %, 16x4x4 +473.87 %, narrow148 +100.85 %; memory wide 441.5 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 308.3 MiB, narrow148 190.7 MiB
- T500k_1 (T500k, seed 1337): binned 2.99 us, plain 12.89 us, wide table 1.72 us, oracle 1.04 us per call; hits 96.30 %, missed 0 over all seeds; list growth wide +364.97 %, 16x4x4 +458.99 %, narrow148 +98.50 %; memory wide 425.9 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 297.8 MiB, narrow148 183.7 MiB
- T500k_2 (T500k, seed 2024): binned 2.97 us, plain 12.86 us, wide table 1.72 us, oracle 1.04 us per call; hits 98.15 %, missed 0 over all seeds; list growth wide +386.40 %, 16x4x4 +512.39 %, narrow148 +92.03 %; memory wide 426.5 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 297.3 MiB, narrow148 184.3 MiB

## What this does not say

- The gate's whole cost counts the per-tile light loop after the lists (the same code in every arm); the loop is a stand-in for shading (one weight per light summed per tile), not the renderer's shading.
- The plain arm is the tiled counterpart of the whole mesh: no tiling, every tile's loop over all lights, no list build, no lookup and no hand-off upload (its lists are prepared once, untimed).
- Growth above 10 % still makes a PASS unearned (idea 148's rule, kept).
- A gated sample repeats one view's call (configs inner); the cell stays in the CPU cache. The 'cold' column times single calls with the cell evicted first.
- The upload is the CPU time of two glBufferSubData calls; the GPU side is not waited for.
- Each mesh enters the gate with its worst of 3 draw-order seeds, once per baseline; the tables are built once per mesh (no seed).
- Quick runs time one tier mesh (T100k_1), 36 views, one seed, the real layouts and the plain arm; they never give a verdict.
