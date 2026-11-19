# 164_tiled_lights_wide_pose_table - gate summary (quick run)

gate: the standard gate with the plain arm as its whole-frame counterpart: for every size tier (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's light set (128 point lights) and the held-out far cap views of idea 140's run (read from its recorded run and pinned), each mesh entering with its worst of the 3 draw-order seeds, the median over the tier's meshes of the method's whole cost (the table arm: the pose key of the view; on a hit the cell's conservative per-tile light lists copied out, on a miss the binned build; then the per-tile light loop over the lists; then the upload of the tile grid and the light index list to two GL buffers; every cost counted) is below 1 against the binned baseline (the view's boundary planes, every light tested against them, the per-tile lists from column and row bit sets, the same per-tile light loop, the same upload) AND below 1 against the plain arm (every tile's light loop over all lights of the scene, with no list build, no lookup and no hand-off upload), and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, resampled jointly across the tier's meshes) is below 1 against each of the two; the table arm misses no (tile, light) pair of the exact lists on any held-out view of the tier; and the table serves at least half of the tier's held-out views, else INCOMPLETE. The pooled A/A control (the binned build timed twice, alternating) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, and the renderer must be the RTX 3080; if one of these fails, the verdict is INCOMPLETE. A PASS is recorded unearned when a tier's table lists hold more than 10 % more pairs than the exact lists, or when its table arm, timed as single calls with the cell evicted from the CPU cache before each call, is not faster than the binned build timed as single calls. The 16 x 4 x 4 layout, the narrow table of idea 148, the exact lists (oracle), the table memory, the list growth and the cold calls are reported only.

DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, PLAYGROUND_RULES sections 16 and 17).

Decision: PASS UNEARNED: T100k (the table lists hold 375.3 % more pairs than the exact lists).

## The gate: the wide table against the binned build and against the plain arm (whole cost, every cost counted)

| tier | meshes | wide / binned | CI upper | wide / plain | CI upper | missed pairs | hits | list growth | table MiB | cold / binned | A/A | A/A half-width | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| T100k | 1 | 0.5432 | 0.6168 | 0.1282 | 0.1465 | 0 | 100.00 % | 375.31 % | 412.9 | 0.7447 | 1.0008 | 0.171 % | pass | yes |

## Reported only: the other layouts, the exact lists and the plain arm against the binned build

| tier | arm | arm / binned | CI upper | missed pairs | table MiB |
|---|---|---:|---:|---:|---:|
| T100k | 16x4x4 | 0.5922 | 0.6592 | 0 | 287.7 |
| T100k | narrow148 | 0.8695 | 0.9433 | 0 | 177.9 |
| T100k | plain (no tiling) | 4.2374 | 4.2789 | - | - |
| T100k | exact (oracle, copied lists) | 0.3486 | 0.3500 | 0 | - |

## Per mesh (reporting seed: the worst of the 3 for the table against the binned build)

- T100k_1 (T100k, seed 1337): binned 3.02 us, plain 12.82 us, wide table 1.64 us, oracle 1.05 us per call; hits 100.00 %, missed 0 over all seeds; list growth wide +375.31 %, 16x4x4 +497.69 %, narrow148 +94.08 %; memory wide 412.9 MiB (186432 of 186624 cells, 192 degenerate skipped), 16x4x4 287.7 MiB, narrow148 177.9 MiB

## What this does not say

- The gate's whole cost counts the per-tile light loop after the lists (the same code in every arm); the loop is a stand-in for shading (one weight per light summed per tile), not the renderer's shading.
- The plain arm is the tiled counterpart of the whole mesh: no tiling, every tile's loop over all lights, no list build, no lookup and no hand-off upload (its lists are prepared once, untimed).
- Growth above 10 % still makes a PASS unearned (idea 148's rule, kept).
- A gated sample repeats one view's call (configs inner); the cell stays in the CPU cache. The 'cold' column times single calls with the cell evicted first.
- The upload is the CPU time of two glBufferSubData calls; the GPU side is not waited for.
- Each mesh enters the gate with its worst of 3 draw-order seeds, once per baseline; the tables are built once per mesh (no seed).
- Quick runs time one tier mesh (T100k_1), 36 views, one seed, the real layouts and the plain arm; they never give a verdict.
