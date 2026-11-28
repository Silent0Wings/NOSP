# Idea 218: the sine field of idea 204, timed inside winner 183's frame

Network set timed: **small network set (2 x 32, trained in this folder)**.

Gate: at least 4 of the 5 statues: the sine field of idea 204, timed in winner 183's frame (idea 218's tool, shuffled rounds, GPU timer), is faster or equal to winner 183's atlas field, with the sine / field frame-time ratio at most 1.015 (its 95 % bootstrap upper end too), is faster than the whole statue's draw, with the sine / whole ratio below 1 (its upper end too), and skips more triangles than the atlas on the fresh views (worst seed); the wrong-pixel match on the fresh views is reported and does not decide

The deciding numbers come first; every other table is reported only.

## The small network (2 x 32) against the 2 x 64 network and the atlas: skipped triangles on the fresh quality views

Median over the quality views, each arm at its own threshold. Reported beside the result; the gate reads the quality and timed views together (section 4).

| statue | seed | atlas skipped | 2 x 64 skipped | 2 x 32 skipped | 2 x 32 minus 2 x 64 (points) | 2 x 32 minus atlas (points) | 2 x 64 wrong px median / p95 | 2 x 32 wrong px median / p95 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| armadillo | 1337 | 31.4 % | 32.5 % | 28.6 % | -3.91 | -2.85 | 0.08 % / 0.23 % | 0.08 % / 0.21 % |
| armadillo | 2024 | 31.0 % | 32.2 % | 27.7 % | -4.56 | -3.32 | 0.07 % / 0.21 % | 0.08 % / 0.19 % |
| armadillo | 7 | 31.9 % | 33.7 % | 28.4 % | -5.26 | -3.49 | 0.08 % / 0.25 % | 0.08 % / 0.22 % |
| happy_buddha | 1337 | 35.5 % | 37.3 % | 32.5 % | -4.80 | -3.00 | 0.08 % / 0.29 % | 0.08 % / 0.29 % |
| happy_buddha | 2024 | 36.8 % | 39.5 % | 35.7 % | -3.76 | -1.13 | 0.10 % / 0.36 % | 0.10 % / 0.37 % |
| happy_buddha | 7 | 36.1 % | 38.5 % | 34.0 % | -4.45 | -2.13 | 0.09 % / 0.32 % | 0.09 % / 0.32 % |
| lucy_2m5 | 1337 | 25.2 % | 31.6 % | 26.4 % | -5.18 | +1.21 | 0.04 % / 0.30 % | 0.04 % / 0.45 % |
| lucy_2m5 | 2024 | 26.1 % | 33.3 % | 28.3 % | -5.04 | +2.18 | 0.05 % / 0.42 % | 0.04 % / 0.70 % |
| lucy_2m5 | 7 | 26.0 % | 33.0 % | 28.0 % | -4.98 | +1.98 | 0.05 % / 0.40 % | 0.04 % / 0.58 % |
| thai_statue_2m5 | 1337 | 28.9 % | 33.3 % | 26.6 % | -6.70 | -2.35 | 0.07 % / 0.29 % | 0.06 % / 0.42 % |
| thai_statue_2m5 | 2024 | 28.4 % | 38.8 % | 28.8 % | -10.03 | +0.40 | 0.06 % / 0.55 % | 0.06 % / 0.59 % |
| thai_statue_2m5 | 7 | 28.4 % | 38.2 % | 28.0 % | -10.19 | -0.36 | 0.06 % / 0.58 % | 0.06 % / 0.55 % |
| dragon_res1 | 1337 | 29.8 % | 32.2 % | 28.1 % | -4.17 | -1.77 | 0.09 % / 0.24 % | 0.08 % / 0.28 % |
| dragon_res1 | 2024 | 30.4 % | 32.3 % | 28.4 % | -3.95 | -2.06 | 0.09 % / 0.24 % | 0.09 % / 0.26 % |
| dragon_res1 | 7 | 30.1 % | 32.8 % | 27.7 % | -5.07 | -2.37 | 0.08 % / 0.22 % | 0.08 % / 0.26 % |

Worst seed per statue, small minus 2 x 64: armadillo -5.26 points; happy_buddha -4.80 points; lucy_2m5 -5.18 points; thai_statue_2m5 -10.19 points; dragon_res1 -5.07 points.

Training (stage train_small, CUDA, idea 204's function): armadillo: chosen 2x32_w0_10_lr_0.0003; happy_buddha: chosen 2x32_w0_30_lr_0.0003; lucy_2m5: chosen 2x32_w0_10_lr_0.0003; thai_statue_2m5: chosen 2x32_w0_30_lr_0.0003; dragon_res1: chosen 2x32_w0_10_lr_0.0003. Trained in this run: 5911 s; statues found done: armadillo, dragon_res1.

## 1. The gate rows (worst seed per statue)

| statue | sine / field (worst seed) | upper end | sine / whole | upper end | more triangles skipped (points, fresh views) | option A |
|---|---:|---:|---:|---:|---:|---|
| armadillo | 1.0096 | 1.0198 | 0.8724 | 0.8871 | -3.51 | fail |
| happy_buddha | 0.9928 | 0.9996 | 0.7846 | 0.8006 | -3.05 | fail |
| lucy_2m5 | 0.9624 | 0.9753 | 0.8165 | 0.8290 | +1.12 | pass |
| thai_statue_2m5 | 0.9763 | 0.9896 | 0.8037 | 0.8169 | -2.36 | fail |
| dragon_res1 | 0.9924 | 1.0061 | 0.8177 | 0.8394 | -2.39 | fail |

A statue passes when sine / field and its upper end are at most 1.015 (faster, or equal within the stopwatch tolerance), sine / whole and its upper end are below 1, and the sine arm skips more triangles than the atlas.

## 2. Controls (A/A twins: the mean ratio over views and seeds, idea 179's statistic)

| statue | twin | mean ratio | error | half-width | holds |
|---|---|---:|---:|---:|---|
| armadillo | whole_b / whole | 1.00013 | 0.00013 | 0.00022 | yes |
| armadillo | field_b / field | 0.99970 | 0.00030 | 0.00056 | yes |
| happy_buddha | whole_b / whole | 1.00000 | 0.00000 | 0.00021 | yes |
| happy_buddha | field_b / field | 1.00034 | 0.00034 | 0.00037 | yes |
| lucy_2m5 | whole_b / whole | 1.00007 | 0.00007 | 0.00045 | yes |
| lucy_2m5 | field_b / field | 0.99981 | 0.00019 | 0.00043 | yes |
| thai_statue_2m5 | whole_b / whole | 1.00019 | 0.00019 | 0.00034 | yes |
| thai_statue_2m5 | field_b / field | 0.99988 | 0.00012 | 0.00038 | yes |
| dragon_res1 | whole_b / whole | 0.99991 | 0.00009 | 0.00023 | yes |
| dragon_res1 | field_b / field | 0.99986 | 0.00014 | 0.00034 | yes |

## 3. The match (set on the match views; checked on the fresh views, reported, not deciding)

| statue | seed | atlas wrong px median / p95 (match views) | sine wrong px median / p95 (match views) | fresh: atlas median / p95 | fresh: sine median / p95 | difference (points) median / p95 | holds |
|---|---:|---|---|---|---|---|---|
| armadillo | 1337 | 0.08 % / 0.55 % | 0.08 % / 0.21 % | 0.08 % / 0.47 % | 0.08 % / 0.21 % | +0.003 / -0.268 | yes |
| armadillo | 2024 | 0.07 % / 0.41 % | 0.07 % / 0.19 % | 0.07 % / 0.39 % | 0.08 % / 0.19 % | +0.004 / -0.201 | yes |
| armadillo | 7 | 0.08 % / 0.48 % | 0.08 % / 0.21 % | 0.08 % / 0.43 % | 0.08 % / 0.21 % | -0.004 / -0.219 | yes |
| happy_buddha | 1337 | 0.08 % / 0.39 % | 0.08 % / 0.28 % | 0.08 % / 0.32 % | 0.08 % / 0.30 % | +0.002 / -0.023 | yes |
| happy_buddha | 2024 | 0.10 % / 0.53 % | 0.10 % / 0.35 % | 0.10 % / 0.38 % | 0.10 % / 0.36 % | +0.004 / -0.012 | yes |
| happy_buddha | 7 | 0.09 % / 0.48 % | 0.09 % / 0.34 % | 0.09 % / 0.38 % | 0.09 % / 0.32 % | +0.002 / -0.056 | yes |
| lucy_2m5 | 1337 | 0.04 % / 0.46 % | 0.04 % / 0.46 % | 0.04 % / 0.34 % | 0.04 % / 0.43 % | -0.003 / +0.097 | yes |
| lucy_2m5 | 2024 | 0.05 % / 0.67 % | 0.04 % / 0.63 % | 0.05 % / 0.45 % | 0.04 % / 0.68 % | -0.009 / +0.230 | yes |
| lucy_2m5 | 7 | 0.05 % / 0.61 % | 0.04 % / 0.60 % | 0.05 % / 0.52 % | 0.04 % / 0.60 % | -0.011 / +0.080 | yes |
| thai_statue_2m5 | 1337 | 0.06 % / 0.71 % | 0.06 % / 0.37 % | 0.06 % / 0.61 % | 0.06 % / 0.40 % | -0.002 / -0.206 | yes |
| thai_statue_2m5 | 2024 | 0.06 % / 0.58 % | 0.05 % / 0.57 % | 0.05 % / 0.50 % | 0.05 % / 0.55 % | +0.001 / +0.051 | yes |
| thai_statue_2m5 | 7 | 0.06 % / 0.60 % | 0.05 % / 0.53 % | 0.06 % / 0.58 % | 0.06 % / 0.56 % | -0.002 / -0.021 | yes |
| dragon_res1 | 1337 | 0.09 % / 0.45 % | 0.08 % / 0.27 % | 0.08 % / 0.45 % | 0.08 % / 0.28 % | +0.006 / -0.170 | yes |
| dragon_res1 | 2024 | 0.09 % / 0.45 % | 0.09 % / 0.27 % | 0.08 % / 0.50 % | 0.09 % / 0.27 % | +0.007 / -0.227 | yes |
| dragon_res1 | 7 | 0.08 % / 0.50 % | 0.08 % / 0.26 % | 0.08 % / 0.48 % | 0.08 % / 0.24 % | -0.000 / -0.232 | yes |

## 4. Skipped triangles and wrongly hidden parts on the fresh views (quality and timed sets together)

| statue | seed | atlas skipped | sine skipped | difference (points) | atlas facing skipped | sine facing skipped | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 31.4 % | 28.6 % | -2.79 | 17.7 % | 12.8 % | 9 | 9 |
| armadillo | 2024 | 30.9 % | 27.4 % | -3.51 | 17.2 % | 11.8 % | 8 | 8 |
| armadillo | 7 | 31.9 % | 28.4 % | -3.48 | 18.2 % | 12.7 % | 9 | 8 |
| happy_buddha | 1337 | 35.5 % | 32.4 % | -3.05 | 24.3 % | 20.6 % | 10 | 9 |
| happy_buddha | 2024 | 36.8 % | 35.6 % | -1.26 | 25.3 % | 23.2 % | 13 | 12 |
| happy_buddha | 7 | 36.2 % | 33.9 % | -2.26 | 24.9 % | 21.9 % | 12 | 11 |
| lucy_2m5 | 1337 | 25.4 % | 26.5 % | +1.12 | 21.7 % | 21.5 % | 7 | 7 |
| lucy_2m5 | 2024 | 26.4 % | 28.3 % | +1.91 | 22.6 % | 23.1 % | 9 | 8 |
| lucy_2m5 | 7 | 26.4 % | 28.0 % | +1.60 | 22.6 % | 23.3 % | 9 | 9 |
| thai_statue_2m5 | 1337 | 29.0 % | 26.6 % | -2.36 | 25.3 % | 22.7 % | 11 | 8 |
| thai_statue_2m5 | 2024 | 28.5 % | 28.9 % | +0.45 | 24.7 % | 25.0 % | 10 | 9 |
| thai_statue_2m5 | 7 | 28.5 % | 28.1 % | -0.38 | 24.8 % | 24.1 % | 10 | 9 |
| dragon_res1 | 1337 | 29.9 % | 28.1 % | -1.78 | 20.0 % | 15.8 % | 11 | 11 |
| dragon_res1 | 2024 | 30.4 % | 28.3 % | -2.09 | 20.4 % | 16.2 % | 12 | 11 |
| dragon_res1 | 7 | 30.1 % | 27.7 % | -2.39 | 19.9 % | 15.9 % | 11 | 10 |

## 5. Time by part, seed 1337 (microseconds per frame, median over the timed views)

Frame = the larger of (GPU, submit) + host decision. The scoring pass is inside the GPU time on the frames that rescore; 'one pass' is read by difference from the arm that rescores every frame.

| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | fallback frames | skipped in the timed frames | wrong px in the timed frames |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| armadillo | whole | 45.8 | 45.8 | 0.0 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | whole_b | 45.9 | 45.9 | 0.0 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| armadillo | field | 39.2 | 39.0 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 31.3 % | 0.074 % |
| armadillo | field_b | 39.3 | 39.0 | 0.1 | 0.3 | gpu | 0.7 % | 7.0 | 0 | 31.3 % | 0.074 % |
| armadillo | sine | 39.2 | 39.1 | 0.1 | 0.0 | gpu | 0.1 % | 7.0 | 0 | 28.6 % | 0.067 % |
| armadillo | exact | 26.3 | 26.2 | 0.1 | 0.1 | gpu | 0.2 % | 7.0 | 0 | 55.8 % | 0.361 % |
| armadillo | stored_mask_wide | 27.6 | 27.4 | 0.1 | 0.2 | gpu | 0.6 % | 7.0 | 0 | 52.6 % | 0.392 % |
| armadillo | field_nocache | 68.5 | 66.3 | 0.3 | 2.2 | gpu | 3.2 % | 64.0 | 0 | 31.3 % | 0.073 % |
| armadillo | sine_nocache | 59.4 | 59.3 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 28.6 % | 0.067 % |
| happy_buddha | whole | 131.7 | 131.7 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| happy_buddha | whole_b | 131.9 | 131.9 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| happy_buddha | field | 102.8 | 102.6 | 0.1 | 0.3 | gpu | 0.3 % | 6.5 | 0 | 35.9 % | 0.078 % |
| happy_buddha | field_b | 103.0 | 102.7 | 0.1 | 0.3 | gpu | 0.2 % | 6.5 | 0 | 35.9 % | 0.078 % |
| happy_buddha | sine | 102.4 | 102.4 | 0.1 | 0.0 | gpu | 0.0 % | 6.5 | 0 | 32.2 % | 0.081 % |
| happy_buddha | exact | 63.7 | 63.6 | 0.1 | 0.1 | gpu | 0.1 % | 6.5 | 0 | 68.1 % | 0.825 % |
| happy_buddha | stored_mask_wide | 71.6 | 71.4 | 0.1 | 0.2 | gpu | 0.2 % | 6.5 | 0 | 60.2 % | 0.208 % |
| happy_buddha | field_nocache | 177.3 | 175.1 | 0.3 | 2.2 | gpu | 1.2 % | 64.0 | 0 | 35.9 % | 0.081 % |
| happy_buddha | sine_nocache | 132.4 | 132.3 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 32.2 % | 0.079 % |
| lucy_2m5 | whole | 319.7 | 319.7 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| lucy_2m5 | whole_b | 319.7 | 319.7 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| lucy_2m5 | field | 274.2 | 273.9 | 0.2 | 0.3 | gpu | 0.1 % | 6.7 | 0 | 26.1 % | 0.061 % |
| lucy_2m5 | field_b | 274.2 | 273.9 | 0.2 | 0.3 | gpu | 0.1 % | 6.7 | 0 | 26.1 % | 0.061 % |
| lucy_2m5 | sine | 259.8 | 259.8 | 0.1 | 0.0 | gpu | 0.0 % | 6.7 | 0 | 26.9 % | 0.040 % |
| lucy_2m5 | exact | 154.3 | 154.2 | 0.1 | 0.1 | gpu | 0.0 % | 6.7 | 0 | 74.4 % | 3.510 % |
| lucy_2m5 | stored_mask_wide | 195.1 | 194.9 | 0.1 | 0.2 | gpu | 0.1 % | 6.7 | 0 | 56.8 % | 0.063 % |
| lucy_2m5 | field_nocache | 418.6 | 416.4 | 0.3 | 2.2 | gpu | 0.5 % | 64.0 | 0 | 26.2 % | 0.065 % |
| lucy_2m5 | sine_nocache | 300.9 | 300.8 | 0.2 | 0.1 | gpu | 0.0 % | 64.0 | 0 | 26.9 % | 0.040 % |
| thai_statue_2m5 | whole | 314.4 | 314.3 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| thai_statue_2m5 | whole_b | 314.5 | 314.5 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| thai_statue_2m5 | field | 258.5 | 258.3 | 0.2 | 0.3 | gpu | 0.1 % | 6.5 | 0 | 30.6 % | 0.119 % |
| thai_statue_2m5 | field_b | 258.0 | 257.7 | 0.2 | 0.3 | gpu | 0.1 % | 6.5 | 0 | 30.6 % | 0.119 % |
| thai_statue_2m5 | sine | 254.3 | 254.2 | 0.1 | 0.0 | gpu | 0.0 % | 6.5 | 0 | 27.0 % | 0.053 % |
| thai_statue_2m5 | exact | 142.7 | 142.6 | 0.1 | 0.1 | gpu | 0.0 % | 6.5 | 0 | 75.3 % | 2.713 % |
| thai_statue_2m5 | stored_mask_wide | 181.9 | 181.7 | 0.1 | 0.2 | gpu | 0.1 % | 6.5 | 0 | 61.8 % | 0.130 % |
| thai_statue_2m5 | field_nocache | 404.4 | 402.1 | 0.3 | 2.2 | gpu | 0.5 % | 64.0 | 0 | 30.6 % | 0.124 % |
| thai_statue_2m5 | sine_nocache | 294.2 | 294.1 | 0.2 | 0.1 | gpu | 0.0 % | 64.0 | 0 | 27.0 % | 0.053 % |
| dragon_res1 | whole | 105.3 | 105.2 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | whole_b | 105.2 | 105.2 | 0.1 | 0.0 | gpu | 0.0 % | 0.0 | 0 | 0.0 % | 0.000 % |
| dragon_res1 | field | 87.0 | 86.7 | 0.1 | 0.3 | gpu | 0.3 % | 6.7 | 0 | 31.1 % | 0.103 % |
| dragon_res1 | field_b | 86.9 | 86.6 | 0.1 | 0.3 | gpu | 0.3 % | 6.7 | 0 | 31.1 % | 0.103 % |
| dragon_res1 | sine | 86.1 | 86.1 | 0.1 | 0.0 | gpu | 0.1 % | 6.7 | 0 | 29.3 % | 0.076 % |
| dragon_res1 | exact | 52.9 | 52.8 | 0.1 | 0.1 | gpu | 0.1 % | 6.7 | 0 | 65.8 % | 0.606 % |
| dragon_res1 | stored_mask_wide | 58.1 | 58.0 | 0.1 | 0.2 | gpu | 0.3 % | 6.7 | 0 | 59.7 % | 0.234 % |
| dragon_res1 | field_nocache | 145.3 | 143.1 | 0.3 | 2.2 | gpu | 1.5 % | 64.0 | 0 | 31.1 % | 0.108 % |
| dragon_res1 | sine_nocache | 110.8 | 110.7 | 0.2 | 0.1 | gpu | 0.1 % | 64.0 | 0 | 29.3 % | 0.077 % |

### Which part decided sine against field

| statue | frame difference (sine - field) | of which host decision | of which GPU or submit | one sine pass | one atlas pass | pass difference per frame (at the measured rescoring rate) | read |
|---|---:|---:|---:|---:|---:|---:|---|
| armadillo | -0.1 | -0.2 | 0.2 | 22.7 | 30.7 | -0.9 | sine faster: pass and draw both lower |
| happy_buddha | -0.4 | -0.2 | -0.2 | 33.3 | 80.7 | -4.8 | sine faster: pass and draw both lower |
| lucy_2m5 | -14.4 | -0.2 | -14.2 | 45.9 | 159.1 | -11.9 | sine faster: pass and draw both lower |
| thai_statue_2m5 | -4.3 | -0.2 | -4.0 | 44.4 | 160.2 | -11.8 | sine faster: pass and draw both lower |
| dragon_res1 | -0.9 | -0.2 | -0.6 | 27.5 | 63.0 | -3.7 | sine faster: pass and draw both lower |

## 6. Reported arms, seed 1337 (median over the timed views of the frame-time ratio)

| statue | field / whole | sine / whole | exact / whole | stored_mask_wide / whole | sine / exact | sine / stored_mask_wide |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 0.8481 | 0.8506 | 0.5693 | 0.6045 | 1.4912 | 1.4101 |
| happy_buddha | 0.7854 | 0.7846 | 0.4909 | 0.5438 | 1.5683 | 1.4222 |
| lucy_2m5 | 0.8584 | 0.8165 | 0.4772 | 0.6080 | 1.7190 | 1.3278 |
| thai_statue_2m5 | 0.8194 | 0.8037 | 0.4692 | 0.5763 | 1.7024 | 1.4097 |
| dragon_res1 | 0.8271 | 0.8177 | 0.5190 | 0.5632 | 1.5672 | 1.4325 |

The exact arm is exact at each path's centre view only; along the path its list is up to 4 degrees stale. The widened stored mask is winner 183's own file (its record has it ahead of the field).

## 7. Model files and the tool's sine arm against numpy (before any timing)

| statue | seed | sine file (bytes) | atlas file (bytes) | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |
|---|---:|---:|---:|---:|---:|---:|
| armadillo | 1337 | 5448 | 1879140 | 7.47e-06 | 0 of 43248 | 6.32e-06 |
| armadillo | 2024 | 5448 | 1879140 | 6.61e-06 | 0 of 43248 | 5.84e-06 |
| armadillo | 7 | 5448 | 1879140 | 5.71e-06 | 0 of 43248 | 6.08e-06 |
| happy_buddha | 1337 | 5448 | 1879140 | 1.09e-05 | 0 of 135936 | 1.03e-05 |
| happy_buddha | 2024 | 5448 | 1879140 | 1.58e-05 | 0 of 135936 | 1.32e-05 |
| happy_buddha | 7 | 5448 | 1879140 | 1.89e-05 | 0 of 135936 | 1.44e-05 |
| lucy_2m5 | 1337 | 5448 | 1879140 | 7.93e-06 | 0 of 306208 | 7.03e-06 |
| lucy_2m5 | 2024 | 5448 | 1879140 | 7.93e-06 | 0 of 306208 | 7.75e-06 |
| lucy_2m5 | 7 | 5448 | 1879140 | 7.22e-06 | 0 of 306208 | 6.79e-06 |
| thai_statue_2m5 | 1337 | 5448 | 1879140 | 1.65e-05 | 0 of 310000 | 1.67e-05 |
| thai_statue_2m5 | 2024 | 5448 | 1879140 | 2.05e-05 | 0 of 310000 | 1.43e-05 |
| thai_statue_2m5 | 7 | 5448 | 1879140 | 1.34e-05 | 0 of 310000 | 1.16e-05 |
| dragon_res1 | 1337 | 5448 | 1879140 | 7.78e-06 | 0 of 108928 | 6.20e-06 |
| dragon_res1 | 2024 | 5448 | 1879140 | 6.56e-06 | 0 of 108928 | 6.20e-06 |
| dragon_res1 | 7 | 5448 | 1879140 | 5.79e-06 | 0 of 108928 | 5.84e-06 |

## 8. The tool's profile of the atlas (cost by difference, microseconds per frame with a rescoring on every frame)

| statue | variant | GPU | GPU minus the draw |
|---|---|---:|---:|
| armadillo | whole | 47.4 | 15.0 |
| armadillo | whole_mdi_one | 47.2 | 14.7 |
| armadillo | whole_mdi_units | 49.9 | 17.5 |
| armadillo | draw_only | 32.5 | 0.0 |
| armadillo | upload_buffer | 45.4 | 12.9 |
| armadillo | upload_uniform | 32.5 | 0.1 |
| armadillo | compute_side | 89.3 | 56.9 |
| armadillo | compute_side_d2 | 47.0 | 14.5 |
| armadillo | compute_side_barrier | 90.9 | 58.5 |
| armadillo | uniform_compute_side | 66.4 | 33.9 |
| armadillo | vertex_side | 67.1 | 34.6 |
| armadillo | vertex_side_d2 | 32.9 | 0.5 |
| armadillo | vertex_side_barrier | 92.3 | 59.8 |
| armadillo | uniform_vertex_side | 46.6 | 14.1 |
| armadillo | old_compute | 88.2 | 55.7 |
| armadillo | old_vertex | 89.8 | 57.4 |
| armadillo | uniform_compute | 68.2 | 35.7 |
| armadillo | uniform_vertex | 67.1 | 34.7 |
| armadillo | list_subdata | 77.5 | 45.1 |
| armadillo | list_new_store | 70.7 | 38.2 |
| happy_buddha | whole | 133.8 | 40.8 |
| happy_buddha | whole_mdi_one | 133.8 | 40.7 |
| happy_buddha | whole_mdi_units | 133.2 | 40.1 |
| happy_buddha | draw_only | 93.1 | 0.0 |
| happy_buddha | upload_buffer | 104.9 | 11.9 |
| happy_buddha | upload_uniform | 93.1 | 0.0 |
| happy_buddha | compute_side | 205.2 | 112.2 |
| happy_buddha | compute_side_d2 | 110.0 | 16.9 |
| happy_buddha | compute_side_barrier | 210.4 | 117.3 |
| happy_buddha | uniform_compute_side | 185.9 | 92.8 |
| happy_buddha | vertex_side | 202.8 | 109.7 |
| happy_buddha | vertex_side_d2 | 93.0 | -0.1 |
| happy_buddha | vertex_side_barrier | 217.6 | 124.5 |
| happy_buddha | uniform_vertex_side | 152.8 | 59.7 |
| happy_buddha | old_compute | 211.8 | 118.8 |
| happy_buddha | old_vertex | 223.0 | 129.9 |
| happy_buddha | uniform_compute | 190.2 | 97.1 |
| happy_buddha | uniform_vertex | 171.7 | 78.7 |
| happy_buddha | list_subdata | 211.6 | 118.5 |
| happy_buddha | list_new_store | 186.8 | 93.7 |
| lucy_2m5 | whole | 318.0 | 66.6 |
| lucy_2m5 | whole_mdi_one | 319.6 | 68.2 |
| lucy_2m5 | whole_mdi_units | 319.5 | 68.1 |
| lucy_2m5 | draw_only | 251.4 | 0.0 |
| lucy_2m5 | upload_buffer | 260.6 | 9.2 |
| lucy_2m5 | upload_uniform | 251.7 | 0.2 |
| lucy_2m5 | compute_side | 640.8 | 389.3 |
| lucy_2m5 | compute_side_d2 | 265.3 | 13.9 |
| lucy_2m5 | compute_side_barrier | 642.3 | 390.9 |
| lucy_2m5 | uniform_compute_side | 513.9 | 262.5 |
| lucy_2m5 | vertex_side | 614.4 | 363.0 |
| lucy_2m5 | vertex_side_d2 | 255.2 | 3.8 |
| lucy_2m5 | vertex_side_barrier | 628.3 | 376.9 |
| lucy_2m5 | uniform_vertex_side | 391.9 | 140.4 |
| lucy_2m5 | old_compute | 643.5 | 392.1 |
| lucy_2m5 | old_vertex | 630.3 | 378.9 |
| lucy_2m5 | uniform_compute | 516.5 | 265.1 |
| lucy_2m5 | uniform_vertex | 406.7 | 155.3 |
| lucy_2m5 | list_subdata | 459.1 | 207.7 |
| lucy_2m5 | list_new_store | 456.1 | 204.7 |
| thai_statue_2m5 | whole | 321.0 | 63.5 |
| thai_statue_2m5 | whole_mdi_one | 321.5 | 63.9 |
| thai_statue_2m5 | whole_mdi_units | 321.2 | 63.7 |
| thai_statue_2m5 | draw_only | 257.6 | 0.0 |
| thai_statue_2m5 | upload_buffer | 272.3 | 14.7 |
| thai_statue_2m5 | upload_uniform | 258.8 | 1.3 |
| thai_statue_2m5 | compute_side | 642.0 | 384.5 |
| thai_statue_2m5 | compute_side_d2 | 275.8 | 18.2 |
| thai_statue_2m5 | compute_side_barrier | 645.6 | 388.0 |
| thai_statue_2m5 | uniform_compute_side | 524.5 | 266.9 |
| thai_statue_2m5 | vertex_side | 620.2 | 362.7 |
| thai_statue_2m5 | vertex_side_d2 | 258.8 | 1.3 |
| thai_statue_2m5 | vertex_side_barrier | 639.9 | 382.4 |
| thai_statue_2m5 | uniform_vertex_side | 396.6 | 139.0 |
| thai_statue_2m5 | old_compute | 646.5 | 388.9 |
| thai_statue_2m5 | old_vertex | 645.4 | 387.8 |
| thai_statue_2m5 | uniform_compute | 529.3 | 271.7 |
| thai_statue_2m5 | uniform_vertex | 415.3 | 157.8 |
| thai_statue_2m5 | list_subdata | 459.7 | 202.1 |
| thai_statue_2m5 | list_new_store | 456.2 | 198.7 |
| dragon_res1 | whole | 104.1 | 21.8 |
| dragon_res1 | whole_mdi_one | 102.8 | 20.5 |
| dragon_res1 | whole_mdi_units | 102.9 | 20.6 |
| dragon_res1 | draw_only | 82.3 | 0.0 |
| dragon_res1 | upload_buffer | 97.0 | 14.7 |
| dragon_res1 | upload_uniform | 82.3 | -0.0 |
| dragon_res1 | compute_side | 174.8 | 92.5 |
| dragon_res1 | compute_side_d2 | 98.0 | 15.7 |
| dragon_res1 | compute_side_barrier | 178.5 | 96.2 |
| dragon_res1 | uniform_compute_side | 153.9 | 71.6 |
| dragon_res1 | vertex_side | 163.4 | 81.1 |
| dragon_res1 | vertex_side_d2 | 82.7 | 0.4 |
| dragon_res1 | vertex_side_barrier | 182.4 | 100.1 |
| dragon_res1 | uniform_vertex_side | 121.3 | 39.0 |
| dragon_res1 | old_compute | 180.5 | 98.2 |
| dragon_res1 | old_vertex | 186.4 | 104.1 |
| dragon_res1 | uniform_compute | 158.4 | 76.2 |
| dragon_res1 | uniform_vertex | 143.9 | 61.6 |
| dragon_res1 | list_subdata | 171.5 | 89.2 |
| dragon_res1 | list_new_store | 146.5 | 64.2 |

## 9. PyTorch side table (reported only; not frame times). Inference timed on the GPU and on the CPU

| statue | device | cameras | arm | microseconds per pass | per camera | spread of the block medians | steady |
|---|---|---:|---|---:|---:|---:|---|
| armadillo | cuda | 1 | atlas | 227.7 | 227.7 | 2.468 | unsteady |
| armadillo | cuda | 1 | sine | 406.2 | 406.2 | 1.029 | yes |
| armadillo | cuda | 1 | sine / atlas | 1.784 (a ratio) | | | unsteady |
| armadillo | cuda | 16 | atlas | 205.6 | 12.8 | 1.039 | yes |
| armadillo | cuda | 16 | sine | 646.8 | 40.4 | 1.005 | yes |
| armadillo | cuda | 16 | sine / atlas | 3.146 (a ratio) | | | yes |
| armadillo | cpu | 1 | atlas | 229.3 | 229.3 | 1.570 | unsteady |
| armadillo | cpu | 1 | sine | 810.4 | 810.4 | 1.083 | yes |
| armadillo | cpu | 1 | sine / atlas | 3.535 (a ratio) | | | unsteady |
| armadillo | cpu | 16 | atlas | 831.8 | 52.0 | 1.181 | unsteady |
| armadillo | cpu | 16 | sine | 25890.7 | 1618.2 | 1.021 | yes |
| armadillo | cpu | 16 | sine / atlas | 31.126 (a ratio) | | | unsteady |
| happy_buddha | cuda | 1 | atlas | 239.8 | 239.8 | 1.652 | unsteady |
| happy_buddha | cuda | 1 | sine | 410.6 | 410.6 | 1.023 | yes |
| happy_buddha | cuda | 1 | sine / atlas | 1.712 (a ratio) | | | unsteady |
| happy_buddha | cuda | 16 | atlas | 245.6 | 15.4 | 1.600 | unsteady |
| happy_buddha | cuda | 16 | sine | 1824.6 | 114.0 | 1.012 | yes |
| happy_buddha | cuda | 16 | sine / atlas | 7.428 (a ratio) | | | unsteady |
| happy_buddha | cpu | 1 | atlas | 1065.3 | 1065.3 | 1.044 | yes |
| happy_buddha | cpu | 1 | sine | 2304.5 | 2304.5 | 1.134 | unsteady |
| happy_buddha | cpu | 1 | sine / atlas | 2.163 (a ratio) | | | unsteady |
| happy_buddha | cpu | 16 | atlas | 3229.9 | 201.9 | 1.153 | unsteady |
| happy_buddha | cpu | 16 | sine | 74317.5 | 4644.8 | 1.027 | yes |
| happy_buddha | cpu | 16 | sine / atlas | 23.010 (a ratio) | | | unsteady |
| lucy_2m5 | cuda | 1 | atlas | 360.9 | 360.9 | 1.033 | yes |
| lucy_2m5 | cuda | 1 | sine | 383.7 | 383.7 | 1.064 | yes |
| lucy_2m5 | cuda | 1 | sine / atlas | 1.063 (a ratio) | | | yes |
| lucy_2m5 | cuda | 16 | atlas | 424.0 | 26.5 | 1.353 | unsteady |
| lucy_2m5 | cuda | 16 | sine | 3895.5 | 243.5 | 1.006 | yes |
| lucy_2m5 | cuda | 16 | sine / atlas | 9.186 (a ratio) | | | unsteady |
| lucy_2m5 | cpu | 1 | atlas | 2655.5 | 2655.5 | 1.017 | yes |
| lucy_2m5 | cpu | 1 | sine | 5373.0 | 5373.0 | 1.029 | yes |
| lucy_2m5 | cpu | 1 | sine / atlas | 2.023 (a ratio) | | | yes |
| lucy_2m5 | cpu | 16 | atlas | 6574.8 | 410.9 | 1.118 | unsteady |
| lucy_2m5 | cpu | 16 | sine | 162978.7 | 10186.2 | 1.023 | yes |
| lucy_2m5 | cpu | 16 | sine / atlas | 24.788 (a ratio) | | | unsteady |
| thai_statue_2m5 | cuda | 1 | atlas | 364.3 | 364.3 | 1.024 | yes |
| thai_statue_2m5 | cuda | 1 | sine | 383.0 | 383.0 | 1.058 | yes |
| thai_statue_2m5 | cuda | 1 | sine / atlas | 1.051 (a ratio) | | | yes |
| thai_statue_2m5 | cuda | 16 | atlas | 426.8 | 26.7 | 1.355 | unsteady |
| thai_statue_2m5 | cuda | 16 | sine | 3943.9 | 246.5 | 1.009 | yes |
| thai_statue_2m5 | cuda | 16 | sine / atlas | 9.241 (a ratio) | | | unsteady |
| thai_statue_2m5 | cpu | 1 | atlas | 2705.2 | 2705.2 | 1.047 | yes |
| thai_statue_2m5 | cpu | 1 | sine | 5419.4 | 5419.4 | 1.022 | yes |
| thai_statue_2m5 | cpu | 1 | sine / atlas | 2.003 (a ratio) | | | yes |
| thai_statue_2m5 | cpu | 16 | atlas | 6348.2 | 396.8 | 1.023 | yes |
| thai_statue_2m5 | cpu | 16 | sine | 165307.7 | 10331.7 | 1.021 | yes |
| thai_statue_2m5 | cpu | 16 | sine / atlas | 26.040 (a ratio) | | | yes |
| dragon_res1 | cuda | 1 | atlas | 221.5 | 221.5 | 1.023 | yes |
| dragon_res1 | cuda | 1 | sine | 408.4 | 408.4 | 1.069 | yes |
| dragon_res1 | cuda | 1 | sine / atlas | 1.843 (a ratio) | | | yes |
| dragon_res1 | cuda | 16 | atlas | 241.8 | 15.1 | 1.048 | yes |
| dragon_res1 | cuda | 16 | sine | 1477.9 | 92.4 | 1.002 | yes |
| dragon_res1 | cuda | 16 | sine / atlas | 6.111 (a ratio) | | | yes |
| dragon_res1 | cpu | 1 | atlas | 816.6 | 816.6 | 1.236 | unsteady |
| dragon_res1 | cpu | 1 | sine | 1680.0 | 1680.0 | 1.070 | yes |
| dragon_res1 | cpu | 1 | sine / atlas | 2.057 (a ratio) | | | unsteady |
| dragon_res1 | cpu | 16 | atlas | 2635.9 | 164.7 | 1.282 | unsteady |
| dragon_res1 | cpu | 16 | sine | 60742.4 | 3796.4 | 1.034 | yes |
| dragon_res1 | cpu | 16 | sine / atlas | 23.044 (a ratio) | | | unsteady |

## 10. Run time by stage (stages run in this process)

- source: 0.9 s (0.0 %)
- views: 17.8 s (0.2 %)
- labels: 70.8 s (0.7 %)
- train_small: 5930.2 s (60.1 %)
- reproduce: 3.5 s (0.0 %)
- match: 43.2 s (0.4 %)
- fresh: 21.4 s (0.2 %)
- export: 47.0 s (0.5 %)
- timing: 3486.2 s (35.3 %)
- profile: 134.4 s (1.4 %)
- shots: 16.2 s (0.2 %)
- side: 101.1 s (1.0 %)

## Cautions

- The small networks were trained in this folder through idea 204's training function, on idea 204's data, split and labels, with its measured convergence guard. The fresh views were also used by any run of the other network set; each set fixed its threshold on the match views before reading them.
- Wrongly hidden cells and pixels are reported only; they never decide.
- The screenshots of the shots stage must be read before this result is accepted.
- Lucy and the Thai statue are the copies of about 2.5 million triangles; meshes with little self-hiding are not run.
