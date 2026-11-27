# Idea 204 step 1: the count (sine field with the planar term, against winner 183's atlas)

A count, not a winner: a PASS here must not be graduated.

Gate: at least 4 of the 5 statues: at equal wrongly hidden pixels, matched on the INNER VALIDATION views (no held label chooses the threshold; read on the held views), the sine field skips at least 5 percentage points more triangles than the atlas (median over held views, worst of the 3 seeds), and its GPU device pass (all cells, one camera, batch 1; host preparation not counted) is at most 2 times the atlas's in this run. A count, not a winner: a PASS here must not be graduated.

## A. The go rule: matched on validation views, read on held views

| statue | seed | atlas skipped (median, lowest to highest view) | sine skipped (matched on validation) | gain | exact share | 183 widened stored mask |
|---|---:|---|---|---:|---:|---:|
| armadillo | 1337 | 31.5 % (15.6 % to 51.6 %) | 40.8 % (28.7 % to 57.5 %) | +9.32 pp | 55.9 % | 52.5 % |
| armadillo | 2024 | 31.0 % (15.2 % to 58.1 %) | 40.8 % (28.6 % to 57.0 %) | +9.80 pp | 55.9 % | 50.0 % |
| armadillo | 7 | 32.0 % (16.0 % to 58.6 %) | 41.8 % (29.2 % to 57.5 %) | +9.82 pp | 55.9 % | 52.5 % |
| happy_buddha | 1337 | 35.6 % (17.4 % to 74.6 %) | 44.8 % (27.5 % to 74.1 %) | +9.11 pp | 67.4 % | 60.2 % |
| happy_buddha | 2024 | 37.1 % (18.0 % to 75.7 %) | 45.7 % (25.4 % to 73.3 %) | +8.64 pp | 67.4 % | 61.6 % |
| happy_buddha | 7 | 36.5 % (14.6 % to 75.2 %) | 45.6 % (25.0 % to 75.1 %) | +9.07 pp | 67.4 % | 61.7 % |
| lucy_2m5 | 1337 | 25.8 % (10.5 % to 60.3 %) | 41.0 % (28.9 % to 67.6 %) | +15.18 pp | 70.6 % | 56.8 % |
| lucy_2m5 | 2024 | 26.2 % (13.8 % to 61.3 %) | 43.1 % (30.1 % to 72.1 %) | +16.94 pp | 70.6 % | 58.8 % |
| lucy_2m5 | 7 | 25.9 % (12.5 % to 62.8 %) | 44.0 % (31.1 % to 72.5 %) | +18.09 pp | 70.6 % | 58.7 % |
| thai_statue_2m5 | 1337 | 29.4 % (15.8 % to 55.9 %) | 40.7 % (31.4 % to 58.6 %) | +11.36 pp | 73.6 % | 60.4 % |
| thai_statue_2m5 | 2024 | 28.9 % (15.1 % to 64.0 %) | 45.5 % (33.0 % to 71.7 %) | +16.60 pp | 73.6 % | 60.3 % |
| thai_statue_2m5 | 7 | 29.4 % (15.3 % to 64.2 %) | 45.5 % (32.4 % to 73.7 %) | +16.15 pp | 73.6 % | 60.0 % |
| dragon_res1 | 1337 | 30.1 % (12.9 % to 54.3 %) | 41.3 % (24.4 % to 61.3 %) | +11.14 pp | 65.1 % | 58.9 % |
| dragon_res1 | 2024 | 30.2 % (11.6 % to 54.5 %) | 41.2 % (25.4 % to 61.1 %) | +10.98 pp | 65.1 % | 59.0 % |
| dragon_res1 | 7 | 30.0 % (10.9 % to 51.9 %) | 41.5 % (25.3 % to 61.5 %) | +11.48 pp | 65.1 % | 59.0 % |

## B. Wrong pixels and facing cells (the go rule's arms)

| statue | seed | atlas wrong px median / p95 / max | sine (validation-matched) wrong px median / p95 / max | atlas facing skipped | sine facing skipped |
|---|---:|---|---|---:|---:|
| armadillo | 1337 | 0.1 % / 0.5 % / 1.8 % | 0.2 % / 0.6 % / 1.1 % | 18.8 % | 23.2 % |
| armadillo | 2024 | 0.1 % / 0.4 % / 1.7 % | 0.2 % / 0.6 % / 1.0 % | 18.9 % | 23.1 % |
| armadillo | 7 | 0.1 % / 0.5 % / 0.8 % | 0.3 % / 0.7 % / 1.1 % | 19.0 % | 23.6 % |
| happy_buddha | 1337 | 0.1 % / 0.4 % / 0.8 % | 0.2 % / 0.9 % / 1.6 % | 24.6 % | 31.7 % |
| happy_buddha | 2024 | 0.1 % / 0.4 % / 1.1 % | 0.2 % / 1.0 % / 1.3 % | 26.0 % | 32.2 % |
| happy_buddha | 7 | 0.1 % / 0.5 % / 0.7 % | 0.3 % / 0.8 % / 2.1 % | 25.2 % | 32.1 % |
| lucy_2m5 | 1337 | 0.0 % / 0.3 % / 1.2 % | 0.1 % / 2.2 % / 4.8 % | 22.2 % | 35.1 % |
| lucy_2m5 | 2024 | 0.1 % / 0.5 % / 1.6 % | 0.2 % / 3.5 % / 6.5 % | 22.2 % | 37.0 % |
| lucy_2m5 | 7 | 0.0 % / 0.4 % / 5.3 % | 0.2 % / 3.7 % / 7.4 % | 22.0 % | 37.6 % |
| thai_statue_2m5 | 1337 | 0.1 % / 0.7 % / 4.4 % | 0.2 % / 1.1 % / 1.8 % | 25.1 % | 36.5 % |
| thai_statue_2m5 | 2024 | 0.1 % / 0.5 % / 4.0 % | 0.1 % / 1.7 % / 2.8 % | 24.8 % | 39.7 % |
| thai_statue_2m5 | 7 | 0.1 % / 1.0 % / 2.1 % | 0.2 % / 2.2 % / 4.7 % | 26.0 % | 39.8 % |
| dragon_res1 | 1337 | 0.1 % / 0.7 % / 3.3 % | 0.2 % / 0.7 % / 1.4 % | 20.1 % | 27.0 % |
| dragon_res1 | 2024 | 0.1 % / 0.3 % / 0.6 % | 0.2 % / 0.7 % / 1.4 % | 20.0 % | 26.7 % |
| dragon_res1 | 7 | 0.1 % / 0.3 % / 3.3 % | 0.2 % / 0.7 % / 1.4 % | 20.2 % | 26.7 % |

## C. matched on held views: a description, not used by the go rule

| statue | seed | sine skipped | sine wrong px median / p95 / max | gain (description only) |
|---|---:|---:|---|---:|
| armadillo | 1337 | 32.2 % | 0.1 % / 0.2 % / 0.3 % | +0.64 pp |
| armadillo | 2024 | 34.2 % | 0.1 % / 0.3 % / 0.5 % | +3.17 pp |
| armadillo | 7 | 34.0 % | 0.1 % / 0.2 % / 0.4 % | +2.01 pp |
| happy_buddha | 1337 | 37.7 % | 0.1 % / 0.3 % / 0.6 % | +2.06 pp |
| happy_buddha | 2024 | 40.2 % | 0.1 % / 0.4 % / 0.5 % | +3.12 pp |
| happy_buddha | 7 | 39.0 % | 0.1 % / 0.3 % / 0.5 % | +2.51 pp |
| lucy_2m5 | 1337 | 30.7 % | 0.0 % / 0.2 % / 0.7 % | +4.88 pp |
| lucy_2m5 | 2024 | 33.2 % | 0.1 % / 0.5 % / 1.3 % | +7.04 pp |
| lucy_2m5 | 7 | 32.1 % | 0.0 % / 0.3 % / 0.7 % | +6.16 pp |
| thai_statue_2m5 | 1337 | 33.2 % | 0.1 % / 0.3 % / 0.6 % | +3.82 pp |
| thai_statue_2m5 | 2024 | 37.3 % | 0.1 % / 0.4 % / 0.6 % | +8.41 pp |
| thai_statue_2m5 | 7 | 38.5 % | 0.1 % / 0.6 % / 1.3 % | +9.19 pp |
| dragon_res1 | 1337 | 32.2 % | 0.1 % / 0.2 % / 0.7 % | +2.04 pp |
| dragon_res1 | 2024 | 31.9 % | 0.1 % / 0.2 % / 0.7 % | +1.66 pp |
| dragon_res1 | 7 | 32.3 % | 0.1 % / 0.2 % / 0.3 % | +2.27 pp |

## D. Reproduction, selection and stop reasons

- armadillo seed 1337: atlas arm reproduces 183 (skipped 0.315149 vs 0.315149; wrong px 0.000861 vs 0.000861; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 394
- armadillo seed 2024: atlas arm reproduces 183 (skipped 0.310154 vs 0.310154; wrong px 0.000891 vs 0.000891; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 400
- armadillo seed 7: atlas arm reproduces 183 (skipped 0.319994 vs 0.319994; wrong px 0.000860 vs 0.000860; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 398
- happy_buddha seed 1337: atlas arm reproduces 183 (skipped 0.356460 vs 0.356460; wrong px 0.000843 vs 0.000843; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 399
- happy_buddha seed 2024: atlas arm reproduces 183 (skipped 0.370931 vs 0.370931; wrong px 0.001126 vs 0.001126; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 398
- happy_buddha seed 7: atlas arm reproduces 183 (skipped 0.365147 vs 0.365147; wrong px 0.000959 vs 0.000959; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 400
- lucy_2m5 seed 1337: atlas arm reproduces 183 (skipped 0.258152 vs 0.258152; wrong px 0.000376 vs 0.000376; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 397
- lucy_2m5 seed 2024: atlas arm reproduces 183 (skipped 0.261770 vs 0.261770; wrong px 0.000519 vs 0.000519; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 399
- lucy_2m5 seed 7: atlas arm reproduces 183 (skipped 0.259170 vs 0.259170; wrong px 0.000398 vs 0.000398; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 399
- thai_statue_2m5 seed 1337: atlas arm reproduces 183 (skipped 0.293783 vs 0.293783; wrong px 0.000638 vs 0.000638; tolerance 0.0005); sine 2x64 w0 30 lr 0.0003, stopped by max_epochs, best epoch 394
- thai_statue_2m5 seed 2024: atlas arm reproduces 183 (skipped 0.288972 vs 0.288972; wrong px 0.000511 vs 0.000511; tolerance 0.0005); sine 2x64 w0 30 lr 0.0003, stopped by max_epochs, best epoch 399
- thai_statue_2m5 seed 7: atlas arm reproduces 183 (skipped 0.293501 vs 0.293501; wrong px 0.000565 vs 0.000565; tolerance 0.0005); sine 2x64 w0 30 lr 0.0003, stopped by max_epochs, best epoch 399
- dragon_res1 seed 1337: atlas arm reproduces 183 (skipped 0.301120 vs 0.301120; wrong px 0.000861 vs 0.000861; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 399
- dragon_res1 seed 2024: atlas arm reproduces 183 (skipped 0.302075 vs 0.302075; wrong px 0.000910 vs 0.000910; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 398
- dragon_res1 seed 7: atlas arm reproduces 183 (skipped 0.300459 vs 0.300459; wrong px 0.000856 vs 0.000856; tolerance 0.0005); sine 2x64 w0 10 lr 0.0003, stopped by max_epochs, best epoch 400
- armadillo: winner 2x64_w0_10_lr_0.0003 of 9 candidates (size x w0 x lr; seed 1337, inner validation views)
- happy_buddha: winner 2x64_w0_10_lr_0.0003 of 9 candidates (size x w0 x lr; seed 1337, inner validation views)
- lucy_2m5: winner 2x64_w0_10_lr_0.0003 of 9 candidates (size x w0 x lr; seed 1337, inner validation views)
- thai_statue_2m5: winner 2x64_w0_30_lr_0.0003 of 9 candidates (size x w0 x lr; seed 1337, inner validation views)
- dragon_res1: winner 2x64_w0_10_lr_0.0003 of 9 candidates (size x w0 x lr; seed 1337, inner validation views)

## E. Inference (microseconds per camera; the training library's times, not frame times)

The gated number is the device pass with synchronise. Host preparation is reported in its own column. The CPU rows are whole calls: the atlas arm runs in float64 (numpy), the sine arm in float32 (numpy).

| statue | arm | device | cameras | pass p50 | pass p95 | host prep p50 | host prep p95 |
|---|---|---|---:|---:|---:|---:|---:|
| armadillo | atlas | cuda | 1 | 282.65 | 307.44 | 722.3 | 767.325 |
| armadillo | sine | cuda | 1 | 409.75 | 443.235 | 184.5 | 215.045 |
| armadillo | atlas | cpu | 1 | 1256.0 | 1472.085 |  |  |
| armadillo | sine | cpu | 1 | 1449.65 | 1584.975 |  |  |
| armadillo | atlas | cuda | 16 | 22.35 | 24.464 | 311.941 | 330.059 |
| armadillo | sine | cuda | 16 | 105.678 | 107.297 | 13.772 | 16.442 |
| armadillo | atlas | cpu | 16 | 514.609 | 906.534 |  |  |
| armadillo | sine | cpu | 16 | 2924.731 | 3003.153 |  |  |
| happy_buddha | atlas | cuda | 1 | 1163.4 | 1196.28 | 1113.05 | 1230.695 |
| happy_buddha | sine | cuda | 1 | 4211.9 | 4251.54 | 213.55 | 229.63 |
| happy_buddha | atlas | cpu | 1 | 2871.35 | 3127.84 |  |  |
| happy_buddha | sine | cpu | 1 | 5166.2 | 5936.14 |  |  |
| happy_buddha | atlas | cuda | 16 | 86.247 | 90.982 | 321.388 | 387.672 |
| happy_buddha | sine | cuda | 16 | 205.022 | 206.86 | 15.191 | 18.045 |
| happy_buddha | atlas | cpu | 16 | 753.559 | 797.31 |  |  |
| happy_buddha | sine | cpu | 16 | 9044.847 | 9313.434 |  |  |
| lucy_2m5 | atlas | cuda | 1 | 4797.6 | 4822.72 | 1140.05 | 1365.16 |
| lucy_2m5 | sine | cuda | 1 | 611.4 | 622.415 | 181.8 | 194.205 |
| lucy_2m5 | atlas | cpu | 1 | 5886.05 | 6094.045 |  |  |
| lucy_2m5 | sine | cpu | 1 | 22531.6 | 23264.89 |  |  |
| lucy_2m5 | atlas | cuda | 16 | 188.35 | 190.089 | 284.153 | 297.351 |
| lucy_2m5 | sine | cuda | 16 | 449.272 | 450.522 | 23.206 | 26.234 |
| lucy_2m5 | atlas | cpu | 16 | 1253.788 | 1389.638 |  |  |
| lucy_2m5 | sine | cpu | 16 | 21603.631 | 21978.629 |  |  |
| thai_statue_2m5 | atlas | cuda | 1 | 4826.6 | 4978.825 | 949.3 | 1646.625 |
| thai_statue_2m5 | sine | cuda | 1 | 616.75 | 625.005 | 184.65 | 213.02 |
| thai_statue_2m5 | atlas | cpu | 1 | 5967.85 | 6388.76 |  |  |
| thai_statue_2m5 | sine | cpu | 1 | 22685.85 | 23404.785 |  |  |
| thai_statue_2m5 | atlas | cuda | 16 | 77.628 | 80.378 | 279.734 | 293.338 |
| thai_statue_2m5 | sine | cuda | 16 | 454.913 | 773.749 | 23.225 | 33.841 |
| thai_statue_2m5 | atlas | cpu | 16 | 1318.816 | 1467.354 |  |  |
| thai_statue_2m5 | sine | cpu | 16 | 21843.191 | 22176.28 |  |  |
| dragon_res1 | atlas | cuda | 1 | 1926.05 | 1952.745 | 1150.6 | 1236.71 |
| dragon_res1 | sine | cuda | 1 | 440.1 | 2940.655 | 193.45 | 247.885 |
| dragon_res1 | atlas | cpu | 1 | 2192.45 | 2485.18 |  |  |
| dragon_res1 | sine | cpu | 1 | 3760.65 | 4064.61 |  |  |
| dragon_res1 | atlas | cuda | 16 | 22.037 | 28.786 | 283.116 | 338.926 |
| dragon_res1 | sine | cuda | 16 | 167.266 | 168.499 | 14.175 | 15.973 |
| dragon_res1 | atlas | cpu | 16 | 649.322 | 702.782 |  |  |
| dragon_res1 | sine | cpu | 16 | 7201.056 | 7457.651 |  |  |

Stated limit, not counted: T500k_1 (idea 179's record): the field skips 3.0 % of its triangles (median over held views).

## F. Time breakdown

- training (all candidates and seeds): 23674.6 s (99.6 %)
- scoring: 25.2 s (0.1 %)
- inference CPU: 69.0 s (0.3 %)
- inference GPU: 4.6 s (0.0 %)
- elapsed per stage: train 2.4 s, score 25.2 s, inference 87.2 s

VERDICT: GO (4 of 5 statues; armadillo: gain 9.318271165275311 pp, cost ratio 1.4496727401313283, pass; happy_buddha: gain 8.637172015147026 pp, cost ratio 3.6203369434558357, fail; lucy_2m5: gain 15.175318064288051 pp, cost ratio 0.12743871935976162, pass; thai_statue_2m5: gain 11.364287033430347 pp, cost ratio 0.1277814610696529, pass; dragon_res1: gain 10.983527921286552 pp, cost ratio 0.22849874094564734, pass). A count, not a winner: a PASS here must not be graduated.
