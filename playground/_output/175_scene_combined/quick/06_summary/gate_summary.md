# Idea 175: scene combined, summary (QUICK RUN (wiring and control only; never a result))

Plain English; percentages are of the frame. Frame time = the shadow pass plus the shaded camera pass, every cost inside, per frame (max(GPU, submit) + decide). Holes are reported only.

## Gate: one verdict per combined arm

| combined arm | median vs plain (worst size) | upper vs plain | median vs all_all (worst size) | upper vs all_all | per-arm verdict |
|---|---:|---:|---:|---:|---|
| comb_a | 0.6977 | 0.7187 | 0.6026 | 0.6251 | PASS |
| comb_b | 0.7655 | 0.7668 | 0.6509 | 0.6842 | PASS |

## A/A control (plain_b against plain, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 0.99973 | 0.00027 | 0.00154 | 6 | yes |

## Tool checks (untimed)

- FRAME_MIXED (every arm, camera list and sun casters against their own references): plain 0/0, plain_b 0/0, all_all 0/0, comb_a 0/0, comb_b 0/0, only_171 0/0, only_168 0/0, only_169 0/0 (differing camera / caster object-frames; must be 0).
- FRAME_CHECK of plain, plain_b and all_all: sun texels, image, hidden parts, hidden pixels: all 0 (checked by the tool stage).
- INDEPENDENCE_CHECK: {'differing': 0, 'offscreen_casters_drawn': 1356, 'offscreen_casters_missing': 0, 'sun_map_differing_texels': 0, 'frames': 32}
- SHADING_CHECK: {'frustum_vs_all_differing_pixels': 0, 'shadow_live_pixels': 638212, 'sunmap_differing_texels': 0}

## Wrongly hidden parts and pixels (reported only, never a criterion)

| arm | hidden parts (share of visible parts) | hidden pixels (share of visible pixels) | image differs from all_all |
|---|---:|---:|---:|
| plain | 0.000 % | 0.000 % | 0.000 % |
| plain_b | 0.000 % | 0.000 % | 0.000 % |
| all_all | 0.000 % | 0.000 % | 0.000 % |
| comb_a | 1.205 % | 0.089 % | 0.004 % |
| comb_b | 2.531 % | 5.207 % | 0.175 % |
| only_171 | 1.205 % | 0.089 % | 0.004 % |
| only_168 | 2.531 % | 5.207 % | 0.175 % |
| only_169 | 0.000 % | 0.000 % | 0.000 % |

## Tables per path set and scene size, every arm

### walk_through (paths: mix_1, mix_2, mix_3, mix_4)

| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects | network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | plain | 479.1 | - | - | 2258561 | 1233137 | 5.45 | - | - | - | 479.1 | 542.6 | 542.6 | 0.70 |
| S10 | plain_b | 477.8 | - | - | 2258561 | 1233137 | 5.45 | - | - | - | 477.8 | 546.1 | 546.1 | 0.68 |
| S10 | all_all | 562.2 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 562.2 | 574.5 | 574.5 | 0.60 |
| S10 | comb_a | 338.7 | 0.6977 | 0.6026 | 1471211 | 496640 | 5.45 | 0.26 | 94.9 % | - | 338.7 | 376.0 | 376.0 | 2.86 |
| S10 | comb_b | 365.9 | 0.7655 | 0.6509 | 1471211 | 869029 | 5.45 | - | - | 0.12 | 365.9 | 421.2 | 421.2 | 1.24 |
| S10 | only_171 | 425.0 | 0.8776 | 0.7562 | 2258561 | 496640 | 5.45 | 0.26 | 94.9 % | - | 425.0 | 463.5 | 463.5 | 2.64 |
| S10 | only_168 | 454.4 | 0.9484 | 0.8083 | 2258561 | 869029 | 5.45 | - | - | 0.12 | 454.4 | 511.2 | 511.2 | 1.04 |
| S10 | only_169 | 390.4 | 0.8148 | 0.6944 | 1471211 | 1233137 | 5.45 | - | - | - | 390.4 | 456.6 | 456.6 | 0.83 |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects | network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | plain | 419.0 | - | - | 2258561 | 680033 | 2.36 | - | - | - | 419.0 | 432.6 | 432.6 | 0.73 |
| S10 | plain_b | 419.3 | - | - | 2258561 | 680033 | 2.36 | - | - | - | 419.3 | 433.5 | 433.5 | 0.73 |
| S10 | all_all | 536.5 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 536.5 | 546.7 | 546.7 | 0.66 |
| S10 | comb_a | 306.9 | 0.7323 | 0.5720 | 1471211 | 320841 | 2.36 | 0.17 | 92.8 % | - | 306.9 | 318.9 | 318.9 | 2.19 |
| S10 | comb_b | 316.5 | 0.7551 | 0.5900 | 1471211 | 460917 | 2.36 | - | - | 0.00 | 316.5 | 327.4 | 327.4 | 1.07 |
| S10 | only_171 | 396.8 | 0.9470 | 0.7397 | 2258561 | 320841 | 2.36 | 0.17 | 92.8 % | - | 396.8 | 408.6 | 408.6 | 2.13 |
| S10 | only_168 | 404.7 | 0.9657 | 0.7544 | 2258561 | 460917 | 2.36 | - | - | 0.00 | 404.7 | 418.5 | 418.5 | 0.97 |
| S10 | only_169 | 329.5 | 0.7864 | 0.6143 | 1471211 | 680033 | 2.36 | - | - | - | 329.5 | 343.2 | 343.2 | 0.86 |

## Is the whole more than its best part?

Each combined arm against each single winner, walk-through mix, fixed sun; median and 95 % upper end of the ratio (worst seed). Reported only.

| combined arm | single winner | size | median | upper end | pairs |
|---|---|---|---:|---:|---:|
| comb_a | only_171 | S10 | 0.7971 | 0.8030 | 4 |
| comb_a | only_168 | S10 | 0.7357 | 0.7619 | 4 |
| comb_a | only_169 | S10 | 0.8534 | 0.8858 | 4 |
| comb_b | only_171 | S10 | 0.8723 | 0.8814 | 4 |
| comb_b | only_168 | S10 | 0.8053 | 0.8126 | 4 |
| comb_b | only_169 | S10 | 0.9373 | 0.9491 | 4 |

- At S10, comb_a is faster than only_171: its frame is 20.3 % shorter (median; 95 % upper end 80.3 % of the single winner's frame, worst seed).
- At S10, comb_a is faster than only_168: its frame is 26.4 % shorter (median; 95 % upper end 76.2 % of the single winner's frame, worst seed).
- At S10, comb_a is faster than only_169: its frame is 14.7 % shorter (median; 95 % upper end 88.6 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_171: its frame is 12.8 % shorter (median; 95 % upper end 88.1 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_168: its frame is 19.5 % shorter (median; 95 % upper end 81.3 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_169: its frame is 6.3 % shorter (median; 95 % upper end 94.9 % of the single winner's frame, worst seed).

## Conditional results (slow, fast and in-place sets; decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs plain | vs all_all | beats both baselines |
|---|---|---|---:|---:|---|
| S10 | slow (0.165 deg per frame) | comb_a | 0.7323 | 0.5720 | yes |
| S10 | slow (0.165 deg per frame) | comb_b | 0.7551 | 0.5900 | yes |
| S10 | slow (0.165 deg per frame) | only_168 | 0.9657 | 0.7544 | yes |
| S10 | slow (0.165 deg per frame) | only_169 | 0.7864 | 0.6143 | yes |
| S10 | slow (0.165 deg per frame) | only_171 | 0.9470 | 0.7397 | yes |

- plain: not measured.
- plain_b: not measured.
- all_all: not measured.
- comb_a: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame).
- comb_b: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame).
- only_171: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame).
- only_168: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame).
- only_169: beats both baselines in every cell measured (slow at S10, camera turn 0.165 deg per frame).

## Rows missing

- none

## Limits

- (a) The shadow bias is a constant 0.0010 in depth-buffer units and untuned. In the tool's own check about a quarter of sun-facing pixels show self-shadowing (acne) and nearly half of the shadow pixels are affected by bias loss (peter-panning). This is picture quality, identical for every arm; it does not change which arm is faster. The shaded picture is not a finished renderer's.
- (b) The sun is fixed (one sun per seed). Moving suns are not in this gate.
- (c) comb_b (winner 168's tables) wrongly hides visible pixels; comb_a (winner 171's caches) hides far fewer. The measured figures are in the table above.
- The percentiles are over the timed rounds of each run (per frame), not per decision.
- Not measured: GPU memory, the per-pass GPU time (only the whole frame is timed).
