# Idea 175: scene combined, summary (FULL RUN)

Plain English; percentages are of the frame. Frame time = the shadow pass plus the shaded camera pass, every cost inside, per frame (max(GPU, submit) + decide). Holes are reported only.

## Gate: one verdict per combined arm

| combined arm | median vs plain (worst size) | upper vs plain | median vs all_all (worst size) | upper vs all_all | per-arm verdict |
|---|---:|---:|---:|---:|---|
| comb_a | 0.6998 | 0.7261 | 0.6065 | 0.6249 | PASS |
| comb_b | 0.7629 | 0.7681 | 0.6516 | 0.6795 | PASS |

## A/A control (plain_b against plain, per size)

| size | ratio | error from 1 | half-width | pairs | within limits |
|---|---:|---:|---:|---:|---|
| S10 | 1.00036 | 0.00036 | 0.00070 | 27 | yes |
| S160 | 1.00003 | 0.00003 | 0.00010 | 27 | yes |
| S40 | 1.00000 | 0.00000 | 0.00013 | 27 | yes |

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
| S10 | plain | 482.4 | - | - | 2258561 | 1233137 | 5.45 | - | - | - | 482.4 | 544.6 | 544.6 | 0.61 |
| S10 | plain_b | 482.0 | - | - | 2258561 | 1233137 | 5.45 | - | - | - | 482.0 | 543.9 | 543.9 | 0.60 |
| S10 | all_all | 567.1 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 567.1 | 580.9 | 580.9 | 0.53 |
| S10 | comb_a | 337.1 | 0.6932 | 0.5947 | 1471211 | 498637 | 5.45 | 0.26 | 94.9 % | - | 337.1 | 374.0 | 374.0 | 2.66 |
| S10 | comb_b | 365.8 | 0.7600 | 0.6498 | 1471211 | 849481 | 5.45 | - | - | 0.12 | 365.8 | 420.2 | 420.2 | 1.01 |
| S10 | only_171 | 428.4 | 0.8815 | 0.7558 | 2258561 | 498637 | 5.45 | 0.26 | 94.9 % | - | 428.4 | 463.7 | 463.7 | 2.61 |
| S10 | only_168 | 455.3 | 0.9432 | 0.8046 | 2258561 | 849481 | 5.45 | - | - | 0.12 | 455.3 | 510.8 | 510.8 | 0.92 |
| S10 | only_169 | 392.5 | 0.8122 | 0.6954 | 1471211 | 1233137 | 5.45 | - | - | - | 392.5 | 454.6 | 454.6 | 0.73 |
| S40 | plain | 1763.2 | - | - | 9174383 | 5148069 | 23.09 | - | - | - | 1763.2 | 2058.4 | 2058.4 | 1.30 |
| S40 | plain_b | 1763.2 | - | - | 9174383 | 5148069 | 23.09 | - | - | - | 1763.2 | 2058.3 | 2058.3 | 1.29 |
| S40 | all_all | 2162.9 | - | - | 9174383 | 9174383 | 40.00 | - | - | - | 2162.9 | 2268.3 | 2268.3 | 1.01 |
| S40 | comb_a | 1210.9 | 0.6804 | 0.5598 | 6086701 | 1701264 | 23.09 | 0.67 | 96.8 % | - | 1210.9 | 1315.0 | 1315.0 | 6.54 |
| S40 | comb_b | 1325.4 | 0.7518 | 0.6127 | 6086701 | 3570010 | 23.09 | - | - | 11.48 | 1325.4 | 1560.4 | 1560.4 | 2.56 |
| S40 | only_171 | 1552.0 | 0.8780 | 0.7169 | 9174383 | 1701264 | 23.09 | 0.67 | 96.8 % | - | 1552.0 | 1657.2 | 1657.2 | 6.28 |
| S40 | only_168 | 1666.6 | 0.9467 | 0.7704 | 9174383 | 3570010 | 23.09 | - | - | 11.48 | 1666.6 | 1904.0 | 1904.0 | 2.10 |
| S40 | only_169 | 1421.7 | 0.8062 | 0.6572 | 6086701 | 5148069 | 23.09 | - | - | - | 1421.7 | 1715.1 | 1715.1 | 1.76 |
| S160 | plain | 6531.4 | - | - | 38146919 | 16351151 | 68.28 | - | - | - | 6531.4 | 7628.8 | 7628.8 | 3.82 |
| S160 | plain_b | 6532.4 | - | - | 38146919 | 16351151 | 68.28 | - | - | - | 6532.4 | 7629.9 | 7629.9 | 3.80 |
| S160 | all_all | 8673.5 | - | - | 38146919 | 38146919 | 160.00 | - | - | - | 8673.5 | 9009.8 | 9009.8 | 2.87 |
| S160 | comb_a | 4524.1 | 0.6852 | 0.5218 | 25270319 | 4537097 | 68.28 | 2.33 | 96.7 % | - | 4524.1 | 4943.0 | 4943.0 | 18.07 |
| S160 | comb_b | 4883.5 | 0.7485 | 0.5640 | 25270319 | 11256987 | 68.28 | - | - | 48.20 | 4883.5 | 5746.3 | 5746.3 | 7.64 |
| S160 | only_171 | 5942.7 | 0.9077 | 0.6848 | 38146919 | 4537097 | 68.28 | 2.33 | 96.7 % | - | 5942.7 | 6343.8 | 6343.8 | 16.60 |
| S160 | only_168 | 6282.4 | 0.9623 | 0.7252 | 38146919 | 11256987 | 68.28 | - | - | 48.20 | 6282.4 | 7176.6 | 7176.6 | 5.52 |
| S160 | only_169 | 5105.4 | 0.7838 | 0.5896 | 25270319 | 16351151 | 68.28 | - | - | - | 5105.4 | 6207.9 | 6207.9 | 5.75 |

### slow (paths: slow_5, slow_6)

| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects | network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | plain | 419.5 | - | - | 2258561 | 680033 | 2.36 | - | - | - | 419.5 | 432.1 | 432.1 | 0.59 |
| S10 | plain_b | 420.3 | - | - | 2258561 | 680033 | 2.36 | - | - | - | 420.3 | 433.1 | 433.1 | 0.59 |
| S10 | all_all | 536.5 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 536.5 | 544.8 | 544.8 | 0.53 |
| S10 | comb_a | 307.0 | 0.7334 | 0.5723 | 1471211 | 325674 | 2.36 | 0.17 | 92.8 % | - | 307.0 | 318.3 | 318.3 | 1.95 |
| S10 | comb_b | 312.1 | 0.7439 | 0.5818 | 1471211 | 457916 | 2.36 | - | - | 0.00 | 312.1 | 326.0 | 326.0 | 0.92 |
| S10 | only_171 | 398.4 | 0.9451 | 0.7439 | 2258561 | 325674 | 2.36 | 0.17 | 92.8 % | - | 398.4 | 411.0 | 411.0 | 1.85 |
| S10 | only_168 | 404.6 | 0.9582 | 0.7543 | 2258561 | 457916 | 2.36 | - | - | 0.00 | 404.6 | 417.8 | 417.8 | 0.79 |
| S10 | only_169 | 327.5 | 0.7873 | 0.6105 | 1471211 | 680033 | 2.36 | - | - | - | 327.5 | 342.0 | 342.0 | 0.71 |
| S40 | plain | 1864.4 | - | - | 9174383 | 1732287 | 6.77 | - | - | - | 1864.4 | 2013.2 | 2013.2 | 1.29 |
| S40 | plain_b | 1864.7 | - | - | 9174383 | 1732287 | 6.77 | - | - | - | 1864.7 | 2013.3 | 2013.3 | 1.31 |
| S40 | all_all | 2191.1 | - | - | 9174383 | 9174383 | 40.00 | - | - | - | 2191.1 | 2254.8 | 2254.8 | 1.04 |
| S40 | comb_a | 1237.6 | 0.6609 | 0.5624 | 6086701 | 668082 | 6.77 | 0.21 | 94.9 % | - | 1237.6 | 1300.8 | 1300.8 | 7.12 |
| S40 | comb_b | 1405.8 | 0.7544 | 0.6415 | 6086701 | 1158740 | 6.77 | - | - | 1.00 | 1405.8 | 1528.1 | 1528.1 | 2.58 |
| S40 | only_171 | 1580.6 | 0.8436 | 0.7209 | 9174383 | 668082 | 6.77 | 0.21 | 94.9 % | - | 1580.6 | 1656.3 | 1656.3 | 6.70 |
| S40 | only_168 | 1747.0 | 0.9389 | 0.7973 | 9174383 | 1158740 | 6.77 | - | - | 1.00 | 1747.0 | 1895.0 | 1895.0 | 2.13 |
| S40 | only_169 | 1521.7 | 0.8164 | 0.6925 | 6086701 | 1732287 | 6.77 | - | - | - | 1521.7 | 1670.9 | 1670.9 | 1.79 |
| S160 | plain | 6250.3 | - | - | 38146919 | 6065677 | 22.53 | - | - | - | 6250.3 | 6479.3 | 6479.3 | 3.74 |
| S160 | plain_b | 6250.4 | - | - | 38146919 | 6065677 | 22.53 | - | - | - | 6250.4 | 6477.7 | 6477.7 | 3.74 |
| S160 | all_all | 8613.8 | - | - | 38146919 | 38146919 | 160.00 | - | - | - | 8613.8 | 8756.7 | 8756.7 | 2.87 |
| S160 | comb_a | 4350.4 | 0.6963 | 0.5051 | 25270319 | 1931439 | 22.53 | 0.77 | 96.6 % | - | 4350.4 | 4415.4 | 4415.4 | 14.78 |
| S160 | comb_b | 4649.4 | 0.7431 | 0.5396 | 25270319 | 4131311 | 22.53 | - | - | 7.55 | 4649.4 | 4826.8 | 4826.8 | 6.99 |
| S160 | only_171 | 5763.1 | 0.9258 | 0.6688 | 38146919 | 1931439 | 22.53 | 0.77 | 96.6 % | - | 5763.1 | 5829.7 | 5829.7 | 12.99 |
| S160 | only_168 | 6092.2 | 0.9738 | 0.7070 | 38146919 | 4131311 | 22.53 | - | - | 7.55 | 6092.2 | 6259.0 | 6259.0 | 5.05 |
| S160 | only_169 | 4829.0 | 0.7711 | 0.5603 | 25270319 | 6065677 | 22.53 | - | - | - | 4829.0 | 5062.4 | 5062.4 | 5.63 |

### fast (paths: fast_7, fast_8)

| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects | network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | plain | 495.0 | - | - | 2258561 | 1315971 | 5.88 | - | - | - | 495.0 | 537.5 | 537.5 | 0.61 |
| S10 | plain_b | 496.2 | - | - | 2258561 | 1315971 | 5.88 | - | - | - | 496.2 | 536.9 | 536.9 | 0.60 |
| S10 | all_all | 567.8 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 567.8 | 583.6 | 583.6 | 0.52 |
| S10 | comb_a | 350.4 | 0.7115 | 0.6206 | 1471211 | 525486 | 5.88 | 0.40 | 93.2 % | - | 350.4 | 375.7 | 375.7 | 2.62 |
| S10 | comb_b | 371.6 | 0.7552 | 0.6585 | 1471211 | 897548 | 5.88 | - | - | 0.48 | 371.6 | 404.1 | 404.1 | 1.02 |
| S10 | only_171 | 444.3 | 0.8952 | 0.7830 | 2258561 | 525486 | 5.88 | 0.40 | 93.2 % | - | 444.3 | 468.5 | 468.5 | 2.56 |
| S10 | only_168 | 462.4 | 0.9352 | 0.8153 | 2258561 | 897548 | 5.88 | - | - | 0.48 | 462.4 | 497.5 | 497.5 | 0.90 |
| S10 | only_169 | 403.0 | 0.8193 | 0.7127 | 1471211 | 1315971 | 5.88 | - | - | - | 403.0 | 442.2 | 442.2 | 0.73 |
| S40 | plain | 1730.2 | - | - | 9174383 | 4655263 | 19.80 | - | - | - | 1730.2 | 1935.0 | 1935.0 | 1.29 |
| S40 | plain_b | 1730.3 | - | - | 9174383 | 4655263 | 19.80 | - | - | - | 1730.3 | 1935.0 | 1935.0 | 1.28 |
| S40 | all_all | 2155.2 | - | - | 9174383 | 9174383 | 40.00 | - | - | - | 2155.2 | 2223.3 | 2223.3 | 1.02 |
| S40 | comb_a | 1224.8 | 0.7087 | 0.5690 | 6086701 | 1554128 | 19.80 | 1.30 | 93.5 % | - | 1224.8 | 1323.6 | 1323.6 | 6.39 |
| S40 | comb_b | 1302.8 | 0.7546 | 0.6053 | 6086701 | 3173178 | 19.80 | - | - | 9.22 | 1302.8 | 1468.9 | 1468.9 | 2.44 |
| S40 | only_171 | 1567.5 | 0.9064 | 0.7281 | 9174383 | 1554128 | 19.80 | 1.30 | 93.5 % | - | 1567.5 | 1665.0 | 1665.0 | 6.01 |
| S40 | only_168 | 1646.2 | 0.9512 | 0.7638 | 9174383 | 3173178 | 19.80 | - | - | 9.22 | 1646.2 | 1813.0 | 1813.0 | 1.98 |
| S40 | only_169 | 1386.5 | 0.8025 | 0.6442 | 6086701 | 4655263 | 19.80 | - | - | - | 1386.5 | 1591.8 | 1591.8 | 1.75 |
| S160 | plain | 6487.0 | - | - | 38146919 | 6815336 | 26.47 | - | - | - | 6487.0 | 8284.9 | 8284.9 | 3.83 |
| S160 | plain_b | 6487.4 | - | - | 38146919 | 6815336 | 26.47 | - | - | - | 6487.4 | 8285.3 | 8285.3 | 3.79 |
| S160 | all_all | 8650.7 | - | - | 38146919 | 38146919 | 160.00 | - | - | - | 8650.7 | 9267.9 | 9267.9 | 2.91 |
| S160 | comb_a | 4486.5 | 0.6920 | 0.5190 | 25270319 | 2218821 | 26.47 | 1.78 | 93.3 % | - | 4486.5 | 5193.0 | 5193.0 | 17.02 |
| S160 | comb_b | 4835.0 | 0.7478 | 0.5592 | 25270319 | 4666271 | 26.47 | - | - | 9.36 | 4835.0 | 6294.1 | 6294.1 | 7.50 |
| S160 | only_171 | 5905.0 | 0.9116 | 0.6826 | 38146919 | 2218821 | 26.47 | 1.78 | 93.3 % | - | 5905.0 | 6587.9 | 6587.9 | 15.04 |
| S160 | only_168 | 6262.4 | 0.9668 | 0.7242 | 38146919 | 4666271 | 26.47 | - | - | 9.36 | 6262.4 | 7728.5 | 7728.5 | 5.58 |
| S160 | only_169 | 5063.0 | 0.7801 | 0.5855 | 25270319 | 6815336 | 26.47 | - | - | - | 5063.0 | 6863.3 | 6863.3 | 5.77 |

### in_place (paths: inplace_9)

| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects | network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S10 | plain | 424.6 | - | - | 2258561 | 706932 | 2.20 | - | - | - | 424.6 | 427.7 | 427.7 | 0.60 |
| S10 | plain_b | 424.6 | - | - | 2258561 | 706932 | 2.20 | - | - | - | 424.6 | 427.8 | 427.8 | 0.60 |
| S10 | all_all | 526.4 | - | - | 2258561 | 2258561 | 10.00 | - | - | - | 526.4 | 529.9 | 529.9 | 0.53 |
| S10 | comb_a | 309.6 | 0.7290 | 0.5881 | 1471211 | 331759 | 2.20 | 0.02 | 98.9 % | - | 309.6 | 310.9 | 310.9 | 1.42 |
| S10 | comb_b | 329.1 | 0.7749 | 0.6252 | 1471211 | 471825 | 2.20 | - | - | 0.00 | 329.1 | 332.4 | 332.4 | 0.87 |
| S10 | only_171 | 399.6 | 0.9411 | 0.7592 | 2258561 | 331759 | 2.20 | 0.02 | 98.9 % | - | 399.6 | 401.7 | 401.7 | 1.33 |
| S10 | only_168 | 419.5 | 0.9880 | 0.7970 | 2258561 | 471825 | 2.20 | - | - | 0.00 | 419.5 | 422.7 | 422.7 | 0.78 |
| S10 | only_169 | 334.4 | 0.7874 | 0.6352 | 1471211 | 706932 | 2.20 | - | - | - | 334.4 | 337.2 | 337.2 | 0.72 |
| S40 | plain | 1763.7 | - | - | 9174383 | 3380449 | 13.20 | - | - | - | 1763.7 | 1815.8 | 1815.8 | 1.31 |
| S40 | plain_b | 1763.6 | - | - | 9174383 | 3380449 | 13.20 | - | - | - | 1763.6 | 1814.3 | 1814.3 | 1.35 |
| S40 | all_all | 2165.5 | - | - | 9174383 | 9174383 | 40.00 | - | - | - | 2165.5 | 2219.0 | 2219.0 | 1.04 |
| S40 | comb_a | 1164.8 | 0.6603 | 0.5372 | 6086701 | 1035712 | 13.20 | 0.23 | 98.2 % | - | 1164.8 | 1198.2 | 1198.2 | 5.61 |
| S40 | comb_b | 1322.4 | 0.7491 | 0.6087 | 6086701 | 2249790 | 13.20 | - | - | 3.77 | 1322.4 | 1356.4 | 1356.4 | 2.45 |
| S40 | only_171 | 1511.1 | 0.8583 | 0.6985 | 9174383 | 1035712 | 13.20 | 0.23 | 98.2 % | - | 1511.1 | 1534.5 | 1534.5 | 5.01 |
| S40 | only_168 | 1666.1 | 0.9447 | 0.7678 | 9174383 | 2249790 | 13.20 | - | - | 3.77 | 1666.1 | 1702.1 | 1702.1 | 1.93 |
| S40 | only_169 | 1418.5 | 0.8035 | 0.6529 | 6086701 | 3380449 | 13.20 | - | - | - | 1418.5 | 1469.4 | 1469.4 | 1.79 |
| S160 | plain | 6552.0 | - | - | 38146919 | 9762556 | 43.72 | - | - | - | 6552.0 | 6764.6 | 6764.6 | 3.91 |
| S160 | plain_b | 6552.4 | - | - | 38146919 | 9762556 | 43.72 | - | - | - | 6552.4 | 6763.9 | 6763.9 | 3.95 |
| S160 | all_all | 8678.6 | - | - | 38146919 | 38146919 | 160.00 | - | - | - | 8678.6 | 8755.2 | 8755.2 | 2.91 |
| S160 | comb_a | 4357.4 | 0.6650 | 0.5029 | 25270319 | 2481350 | 43.72 | 1.44 | 96.7 % | - | 4357.4 | 4460.6 | 4460.6 | 17.19 |
| S160 | comb_b | 4881.2 | 0.7450 | 0.5633 | 25270319 | 6595453 | 43.72 | - | - | 36.03 | 4881.2 | 5054.4 | 5054.4 | 7.65 |
| S160 | only_171 | 5802.6 | 0.8848 | 0.6679 | 38146919 | 2481350 | 43.72 | 1.44 | 96.7 % | - | 5802.6 | 5918.8 | 5918.8 | 15.27 |
| S160 | only_168 | 6299.8 | 0.9610 | 0.7259 | 38146919 | 6595453 | 43.72 | - | - | 36.03 | 6299.8 | 6465.4 | 6465.4 | 5.73 |
| S160 | only_169 | 5140.2 | 0.7845 | 0.5932 | 25270319 | 9762556 | 43.72 | - | - | - | 5140.2 | 5354.7 | 5354.7 | 5.86 |

## Is the whole more than its best part?

Each combined arm against each single winner, walk-through mix, fixed sun; median and 95 % upper end of the ratio (worst seed). Reported only.

| combined arm | single winner | size | median | upper end | pairs |
|---|---|---|---:|---:|---:|
| comb_a | only_171 | S10 | 0.7964 | 0.8032 | 12 |
| comb_a | only_171 | S40 | 0.7843 | 0.7941 | 12 |
| comb_a | only_171 | S160 | 0.7662 | 0.7714 | 12 |
| comb_a | only_168 | S10 | 0.7462 | 0.7717 | 12 |
| comb_a | only_168 | S40 | 0.7213 | 0.7440 | 12 |
| comb_a | only_168 | S160 | 0.7168 | 0.7350 | 12 |
| comb_a | only_169 | S10 | 0.8533 | 0.8873 | 12 |
| comb_a | only_169 | S40 | 0.8495 | 0.8816 | 12 |
| comb_a | only_169 | S160 | 0.8825 | 0.9019 | 12 |
| comb_b | only_171 | S10 | 0.8673 | 0.8755 | 12 |
| comb_b | only_171 | S40 | 0.8638 | 0.9289 | 12 |
| comb_b | only_171 | S160 | 0.8255 | 0.8685 | 12 |
| comb_b | only_168 | S10 | 0.8099 | 0.8227 | 12 |
| comb_b | only_168 | S40 | 0.8003 | 0.8176 | 12 |
| comb_b | only_168 | S160 | 0.7815 | 0.7920 | 12 |
| comb_b | only_169 | S10 | 0.9367 | 0.9493 | 12 |
| comb_b | only_169 | S40 | 0.9382 | 0.9396 | 12 |
| comb_b | only_169 | S160 | 0.9556 | 0.9636 | 12 |

- At S10, comb_a is faster than only_171: its frame is 20.4 % shorter (median; 95 % upper end 80.3 % of the single winner's frame, worst seed).
- At S10, comb_a is faster than only_168: its frame is 25.4 % shorter (median; 95 % upper end 77.2 % of the single winner's frame, worst seed).
- At S10, comb_a is faster than only_169: its frame is 14.7 % shorter (median; 95 % upper end 88.7 % of the single winner's frame, worst seed).
- At S40, comb_a is faster than only_171: its frame is 21.6 % shorter (median; 95 % upper end 79.4 % of the single winner's frame, worst seed).
- At S40, comb_a is faster than only_168: its frame is 27.9 % shorter (median; 95 % upper end 74.4 % of the single winner's frame, worst seed).
- At S40, comb_a is faster than only_169: its frame is 15.1 % shorter (median; 95 % upper end 88.2 % of the single winner's frame, worst seed).
- At S160, comb_a is faster than only_171: its frame is 23.4 % shorter (median; 95 % upper end 77.1 % of the single winner's frame, worst seed).
- At S160, comb_a is faster than only_168: its frame is 28.3 % shorter (median; 95 % upper end 73.5 % of the single winner's frame, worst seed).
- At S160, comb_a is faster than only_169: its frame is 11.8 % shorter (median; 95 % upper end 90.2 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_171: its frame is 13.3 % shorter (median; 95 % upper end 87.6 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_168: its frame is 19.0 % shorter (median; 95 % upper end 82.3 % of the single winner's frame, worst seed).
- At S10, comb_b is faster than only_169: its frame is 6.3 % shorter (median; 95 % upper end 94.9 % of the single winner's frame, worst seed).
- At S40, comb_b is faster than only_171: its frame is 13.6 % shorter (median; 95 % upper end 92.9 % of the single winner's frame, worst seed).
- At S40, comb_b is faster than only_168: its frame is 20.0 % shorter (median; 95 % upper end 81.8 % of the single winner's frame, worst seed).
- At S40, comb_b is faster than only_169: its frame is 6.2 % shorter (median; 95 % upper end 94.0 % of the single winner's frame, worst seed).
- At S160, comb_b is faster than only_171: its frame is 17.4 % shorter (median; 95 % upper end 86.9 % of the single winner's frame, worst seed).
- At S160, comb_b is faster than only_168: its frame is 21.8 % shorter (median; 95 % upper end 79.2 % of the single winner's frame, worst seed).
- At S160, comb_b is faster than only_169: its frame is 4.4 % shorter (median; 95 % upper end 96.4 % of the single winner's frame, worst seed).

## Conditional results (slow, fast and in-place sets; decide nothing; each claim carries its condition)

| size | path set (camera turn) | arm | vs plain | vs all_all | beats both baselines |
|---|---|---|---:|---:|---|
| S10 | fast (6.668 deg per frame) | comb_a | 0.7115 | 0.6206 | yes |
| S10 | fast (6.668 deg per frame) | comb_b | 0.7552 | 0.6585 | yes |
| S10 | fast (6.668 deg per frame) | only_168 | 0.9352 | 0.8153 | yes |
| S10 | fast (6.668 deg per frame) | only_169 | 0.8193 | 0.7127 | yes |
| S10 | fast (6.668 deg per frame) | only_171 | 0.8952 | 0.7830 | yes |
| S10 | in_place (0.213 deg per frame) | comb_a | 0.7290 | 0.5881 | yes |
| S10 | in_place (0.213 deg per frame) | comb_b | 0.7749 | 0.6252 | yes |
| S10 | in_place (0.213 deg per frame) | only_168 | 0.9880 | 0.7970 | yes |
| S10 | in_place (0.213 deg per frame) | only_169 | 0.7874 | 0.6352 | yes |
| S10 | in_place (0.213 deg per frame) | only_171 | 0.9411 | 0.7592 | yes |
| S10 | slow (0.165 deg per frame) | comb_a | 0.7334 | 0.5723 | yes |
| S10 | slow (0.165 deg per frame) | comb_b | 0.7439 | 0.5818 | yes |
| S10 | slow (0.165 deg per frame) | only_168 | 0.9582 | 0.7543 | yes |
| S10 | slow (0.165 deg per frame) | only_169 | 0.7873 | 0.6105 | yes |
| S10 | slow (0.165 deg per frame) | only_171 | 0.9451 | 0.7439 | yes |
| S160 | fast (6.564 deg per frame) | comb_a | 0.6920 | 0.5190 | yes |
| S160 | fast (6.564 deg per frame) | comb_b | 0.7478 | 0.5592 | yes |
| S160 | fast (6.564 deg per frame) | only_168 | 0.9668 | 0.7242 | yes |
| S160 | fast (6.564 deg per frame) | only_169 | 0.7801 | 0.5855 | yes |
| S160 | fast (6.564 deg per frame) | only_171 | 0.9116 | 0.6826 | yes |
| S160 | in_place (0.036 deg per frame) | comb_a | 0.6650 | 0.5029 | yes |
| S160 | in_place (0.036 deg per frame) | comb_b | 0.7450 | 0.5633 | yes |
| S160 | in_place (0.036 deg per frame) | only_168 | 0.9610 | 0.7259 | yes |
| S160 | in_place (0.036 deg per frame) | only_169 | 0.7845 | 0.5932 | yes |
| S160 | in_place (0.036 deg per frame) | only_171 | 0.8848 | 0.6679 | yes |
| S160 | slow (0.143 deg per frame) | comb_a | 0.6963 | 0.5051 | yes |
| S160 | slow (0.143 deg per frame) | comb_b | 0.7431 | 0.5396 | yes |
| S160 | slow (0.143 deg per frame) | only_168 | 0.9738 | 0.7070 | yes |
| S160 | slow (0.143 deg per frame) | only_169 | 0.7711 | 0.5603 | yes |
| S160 | slow (0.143 deg per frame) | only_171 | 0.9258 | 0.6688 | yes |
| S40 | fast (6.421 deg per frame) | comb_a | 0.7087 | 0.5690 | yes |
| S40 | fast (6.421 deg per frame) | comb_b | 0.7546 | 0.6053 | yes |
| S40 | fast (6.421 deg per frame) | only_168 | 0.9512 | 0.7638 | yes |
| S40 | fast (6.421 deg per frame) | only_169 | 0.8025 | 0.6442 | yes |
| S40 | fast (6.421 deg per frame) | only_171 | 0.9064 | 0.7281 | yes |
| S40 | in_place (0.094 deg per frame) | comb_a | 0.6603 | 0.5372 | yes |
| S40 | in_place (0.094 deg per frame) | comb_b | 0.7491 | 0.6087 | yes |
| S40 | in_place (0.094 deg per frame) | only_168 | 0.9447 | 0.7678 | yes |
| S40 | in_place (0.094 deg per frame) | only_169 | 0.8035 | 0.6529 | yes |
| S40 | in_place (0.094 deg per frame) | only_171 | 0.8583 | 0.6985 | yes |
| S40 | slow (0.126 deg per frame) | comb_a | 0.6609 | 0.5624 | yes |
| S40 | slow (0.126 deg per frame) | comb_b | 0.7544 | 0.6415 | yes |
| S40 | slow (0.126 deg per frame) | only_168 | 0.9389 | 0.7973 | yes |
| S40 | slow (0.126 deg per frame) | only_169 | 0.8164 | 0.6925 | yes |
| S40 | slow (0.126 deg per frame) | only_171 | 0.8436 | 0.7209 | yes |

- plain: not measured.
- plain_b: not measured.
- all_all: not measured.
- comb_a: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame).
- comb_b: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame).
- only_171: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame).
- only_168: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame).
- only_169: beats both baselines in every cell measured (fast at S10, camera turn 6.668 deg per frame; in_place at S10, camera turn 0.213 deg per frame; slow at S10, camera turn 0.165 deg per frame; fast at S160, camera turn 6.564 deg per frame; in_place at S160, camera turn 0.036 deg per frame; slow at S160, camera turn 0.143 deg per frame; fast at S40, camera turn 6.421 deg per frame; in_place at S40, camera turn 0.094 deg per frame; slow at S40, camera turn 0.126 deg per frame).

## Rows missing

- none

## Limits

- (a) The shadow bias is a constant 0.0010 in depth-buffer units and untuned. In the tool's own check about a quarter of sun-facing pixels show self-shadowing (acne) and nearly half of the shadow pixels are affected by bias loss (peter-panning). This is picture quality, identical for every arm; it does not change which arm is faster. The shaded picture is not a finished renderer's.
- (b) The sun is fixed (one sun per seed). Moving suns are not in this gate.
- (c) comb_b (winner 168's tables) wrongly hides visible pixels; comb_a (winner 171's caches) hides far fewer. The measured figures are in the table above.
- The percentiles are over the timed rounds of each run (per frame), not per decision.
- Not measured: GPU memory, the per-pass GPU time (only the whole frame is timed).
