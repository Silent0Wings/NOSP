# Idea 204 step 1: the count (sine field with the planar term, against winner 183's atlas)

A count, not a winner: a PASS here must not be graduated.

Gate: at least 4 of the 5 statues: at equal wrongly hidden pixels, matched on the INNER VALIDATION views (no held label chooses the threshold; read on the held views), the sine field skips at least 5 percentage points more triangles than the atlas (median over held views, worst of the 3 seeds), and its GPU device pass (all cells, one camera, batch 1; host preparation not counted) is at most 2 times the atlas's in this run. A count, not a winner: a PASS here must not be graduated.

## A. The go rule: matched on validation views, read on held views

| statue | seed | atlas skipped (median, lowest to highest view) | sine skipped (matched on validation) | gain | exact share | 183 widened stored mask |
|---|---:|---|---|---:|---:|---:|
| armadillo | 1337 | 31.5 % (15.6 % to 51.6 %) | 5.7 % (0.0 % to 19.1 %) | -25.81 pp | 55.9 % | 52.5 % |

## B. Wrong pixels and facing cells (the go rule's arms)

| statue | seed | atlas wrong px median / p95 / max | sine (validation-matched) wrong px median / p95 / max | atlas facing skipped | sine facing skipped |
|---|---:|---|---|---:|---:|
| armadillo | 1337 | 0.1 % / 0.5 % / 1.8 % | 0.3 % / 5.9 % / 8.5 % | 18.8 % | 4.3 % |

## C. matched on held views: a description, not used by the go rule

| statue | seed | sine skipped | sine wrong px median / p95 / max | gain (description only) |
|---|---:|---:|---|---:|
| armadillo | 1337 | 3.4 % | 0.1 % / 4.9 % / 7.2 % | -28.16 pp |

## D. Reproduction, selection and stop reasons

- armadillo seed 1337: atlas arm reproduces 183 (skipped 0.315149 vs 0.315149; wrong px 0.000861 vs 0.000861; tolerance 0.0005); sine 2x32 w0 10 lr 0.0003, stopped by max_epochs, best epoch 3
- armadillo: winner 2x32_w0_10_lr_0.0003 of 3 candidates (size x w0 x lr; seed 1337, inner validation views)

## E. Inference (microseconds per camera; the training library's times, not frame times)

The gated number is the device pass with synchronise. Host preparation is reported in its own column. The CPU rows are whole calls: the atlas arm runs in float64 (numpy), the sine arm in float32 (numpy).

| statue | arm | device | cameras | pass p50 | pass p95 | host prep p50 | host prep p95 |
|---|---|---|---:|---:|---:|---:|---:|
| armadillo | atlas | cuda | 1 | 304.3 | 317.12 | 753.9 | 846.86 |
| armadillo | sine | cuda | 1 | 420.1 | 471.0 | 186.6 | 195.6 |
| armadillo | atlas | cpu | 1 | 1464.6 | 1514.2 |  |  |
| armadillo | sine | cpu | 1 | 871.4 | 963.36 |  |  |
| armadillo | atlas | cuda | 16 | 21.119 | 23.779 | 310.069 | 330.724 |
| armadillo | sine | cuda | 16 | 42.931 | 43.486 | 11.756 | 12.746 |
| armadillo | atlas | cpu | 16 | 455.531 | 483.495 |  |  |
| armadillo | sine | cpu | 16 | 1695.256 | 1719.04 |  |  |

Stated limit, not counted: T500k_1 (idea 179's record): the field skips 3.0 % of its triangles (median over held views).

## F. Time breakdown

- training (all candidates and seeds): 3.9 s (84.3 %)
- scoring: 0.5 s (10.8 %)
- inference CPU: 0.2 s (4.0 %)
- inference GPU: 0.0 s (0.9 %)
- elapsed per stage: source 0.8 s, train 6.7 s, score 0.5 s, inference 0.4 s

VERDICT: NO GO (0 of 5 statues; armadillo: gain -25.80764516800407 pp, cost ratio 1.3805455142861813, fail). A count, not a winner: a PASS here must not be graduated.

QUICK RUN: wiring only, never a result.
