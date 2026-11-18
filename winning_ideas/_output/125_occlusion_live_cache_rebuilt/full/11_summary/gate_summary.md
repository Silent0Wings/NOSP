# 125_occlusion_live_cache_rebuilt - gate summary (full run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 99's 8 camera paths per mesh at a direction step of 0.03 rad per frame (240 frames each, seed 20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost (CPU cache work including feature building, inference, mask walk and draw-list upload, plus the GPU draw time) of the live arm / the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI (10000 resamples, seed 20261109, resampled as idea 99 resamples) < 1. Per tier, a pooled A/A control (full_b / full) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, or if the network decides nothing (on any mesh and seed: the same mask on every miss, every cell kept, or every removable cell dropped), the verdict is INCOMPLETE, recorded BLOCKED. A PASS where the constant ablation is at least as fast as the live arm (worst seed) is recorded unearned with the verdict kept. Holes are reported only.

Status: declared 2026-11-15, owner_decisions item 40.

Decision: PASS, 3/3 tiers pass (every tier must satisfy median_ratio_vs_full < 1 and ci_upper_vs_full < 1: 3/3 pass).

UNEARNED (verdict kept): T100k: the constant mask (0.2473 of the full draw) is at least as fast as the live arm (0.8431); T250k: the constant mask (0.1005 of the full draw) is at least as fast as the live arm (0.8708); T500k: the constant mask (0.1959 of the full draw) is at least as fast as the live arm (0.7471).

## Gate (gate speed, 0.03 rad per frame)

| tier | meshes | (CPU cache work + GPU) / full GPU, pooled, worst seed | CI lower | CI upper | A/A | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| T100k | 3 | 0.8431 | 0.8266 | 0.8588 | 1.0002 | 0.013 % | pass (unearned) |
| T250k | 3 | 0.8708 | 0.8571 | 0.8843 | 1.0000 | 0.002 % | pass (unearned) |
| T500k | 3 | 0.7471 | 0.7376 | 0.7580 | 1.0000 | 0.002 % | pass (unearned) |

## Reported, never gated: every speed, every tier

| speed (rad per frame) | tier | live GPU only / full | constant / full | all cells / full | CPU share of full | A/A |
|---|---|---:|---:|---:|---:|---:|
| 0.03 | T100k | 0.7757 | 0.2473 | 1.0000 | 0.0730 | 1.0002 |
| 0.03 | T250k | 0.8173 | 0.1005 | 1.0000 | 0.0551 | 1.0000 |
| 0.03 | T500k | 0.7046 | 0.1959 | 1.0000 | 0.0466 | 1.0000 |

## Per mesh at the gate speed (reported)

| mesh | tier | triangles | engine | hit / ran / fallback share | lookup ns (mean) | features ns | infer ns | walk and mask ns | ranges ns | upload ns (means over the misses that ran) | units evaluated | network ns per frame | draw submit ns | full GPU ns (mean) |
|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k_3 | T100k | 86431 | native_f16 | 0.9943 / 0.0057 / 0.0000 | 368.4201 | 327.2727 | 20569.6970 | 44175.7576 | 2466.6667 | 90.9091 | 1191.0606 | 370.9375 | 1057.7946 | 2577625.0000 |
| T100k_1 | T100k | 92507 | native_i8 | 0.9939 / 0.0057 / 0.0003 | 380.0694 | 354.5455 | 21075.7576 | 77533.3333 | 1821.2121 | 169.6970 | 2907.6061 | 564.9479 | 491.5991 | 2960798.0000 |
| T100k_2 | T100k | 120414 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 362.6910 | 303.0303 | 20581.8182 | 100024.2424 | 3112.1212 | 109.0909 | 3267.7879 | 690.9722 | 1973.5358 | 3873424.0000 |
| T250k_3 | T250k | 202027 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 393.5938 | 357.5758 | 23042.4242 | 161854.5455 | 5657.5758 | 193.9394 | 5630.9394 | 1059.3056 | 3536.3429 | 6602042.0000 |
| T250k_2 | T250k | 208739 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 388.8021 | 318.1818 | 22330.3030 | 171418.1818 | 5812.1212 | 112.1212 | 5850.6364 | 1110.0174 | 3746.0061 | 6723829.0000 |
| T250k_1 | T250k | 210815 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 379.0104 | 321.2121 | 23000.0000 | 182069.6970 | 6160.6061 | 72.7273 | 5962.2727 | 1174.8785 | 4117.9493 | 7141720.0000 |
| T500k_3 | T500k | 402375 | native_f16 | 0.9899 / 0.0059 / 0.0042 | 392.4653 | 402.9412 | 26776.4706 | 348961.7647 | 11444.1176 | 229.4118 | 8472.2353 | 2217.8993 | 7378.3608 | 12702059.0000 |
| T500k_1 | T500k | 403068 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 445.3125 | 387.8788 | 23878.7879 | 350412.1212 | 12278.7879 | 163.6364 | 10835.1212 | 2144.3750 | 11056.8932 | 15134904.0000 |
| T500k_2 | T500k | 439678 | native_i8 | 0.9943 / 0.0057 / 0.0000 | 440.2951 | 403.0303 | 23630.3030 | 390196.9697 | 12957.5758 | 103.0303 | 12305.8485 | 2370.8854 | 10844.5182 | 15599367.0000 |

## Counted per net arm (reported beside the gate): (cache work + inference + live draw) / full draw

| mesh | arm | counted ratio | CPU / full | live GPU / full | network ns per frame | fallback share of misses |
|---|---|---:|---:|---:|---:|---:|
| T100k_3 | net_seed1337 | 0.5353 | 0.0700 | 0.4653 | 365.6771 | 0.0000 |
| T100k_3 | net_seed2024 | 0.5291 | 0.0681 | 0.4610 | 354.6875 | 0.0000 |
| T100k_3 | net_seed7 | 0.5863 | 0.0730 | 0.5133 | 392.4479 | 0.0000 |
| T100k_1 | net_seed1337 | 1.0812 | 0.0812 | 1.0000 | 570.4688 | 0.0000 |
| T100k_1 | net_seed2024 | 1.0741 | 0.0759 | 0.9982 | 554.0625 | 0.0000 |
| T100k_1 | net_seed7 | 1.0456 | 0.0760 | 0.9696 | 570.3125 | 0.1538 |
| T100k_2 | net_seed1337 | 0.8262 | 0.0660 | 0.7602 | 681.1458 | 0.0000 |
| T100k_2 | net_seed2024 | 0.8201 | 0.0662 | 0.7539 | 685.0000 | 0.0000 |
| T100k_2 | net_seed7 | 0.8431 | 0.0674 | 0.7757 | 706.7708 | 0.0000 |
| T250k_3 | net_seed1337 | 0.8711 | 0.0551 | 0.8160 | 1055.0521 | 0.0000 |
| T250k_3 | net_seed2024 | 0.8662 | 0.0539 | 0.8123 | 1062.2396 | 0.0000 |
| T250k_3 | net_seed7 | 0.8882 | 0.0534 | 0.8347 | 1060.6250 | 0.0000 |
| T250k_2 | net_seed1337 | 0.8568 | 0.0549 | 0.8019 | 1120.2083 | 0.0000 |
| T250k_2 | net_seed2024 | 0.8708 | 0.0535 | 0.8173 | 1100.6250 | 0.0000 |
| T250k_2 | net_seed7 | 0.8627 | 0.0559 | 0.8068 | 1109.2188 | 0.0000 |
| T250k_1 | net_seed1337 | 0.8658 | 0.0545 | 0.8113 | 1214.5312 | 0.0000 |
| T250k_1 | net_seed2024 | 0.8503 | 0.0535 | 0.7968 | 1151.1458 | 0.0000 |
| T250k_1 | net_seed7 | 0.8415 | 0.0524 | 0.7892 | 1158.9583 | 0.0000 |
| T500k_3 | net_seed1337 | 0.7142 | 0.0519 | 0.6623 | 2322.0833 | 0.4762 |
| T500k_3 | net_seed2024 | 0.7195 | 0.0461 | 0.6734 | 1967.5521 | 0.0000 |
| T500k_3 | net_seed7 | 0.7124 | 0.0540 | 0.6584 | 2364.0625 | 0.5385 |
| T500k_1 | net_seed1337 | 0.7471 | 0.0425 | 0.7046 | 2173.0729 | 0.0000 |
| T500k_1 | net_seed2024 | 0.7420 | 0.0418 | 0.7001 | 2137.5000 | 0.0000 |
| T500k_1 | net_seed7 | 0.6861 | 0.0423 | 0.6438 | 2122.5521 | 0.0000 |
| T500k_2 | net_seed1337 | 0.8602 | 0.0466 | 0.8136 | 2503.6979 | 0.0000 |
| T500k_2 | net_seed2024 | 0.8281 | 0.0440 | 0.7841 | 2327.9688 | 0.0000 |
| T500k_2 | net_seed7 | 0.8232 | 0.0426 | 0.7806 | 2280.9896 | 0.0000 |

## Inference engine, picked by measurement (infer stage, held-out bench paths, cold calls)

| mesh | pick | measured (summed median over the net arms) |
|---|---|---|
| T100k_3 | native_f16 | native_f16 325.9 us; native_f32 450.9 us; native_i8 302.0 us (out); ort_t1 721.8 us; ort_t4 807.8 us; ort_t8 790.7 us |
| T100k_1 | native_i8 | native_f16 474.8 us; native_f32 690.9 us; native_i8 402.4 us; ort_t1 727.7 us; ort_t4 839.2 us; ort_t8 832.2 us |
| T100k_2 | native_i8 | native_f16 585.0 us; native_f32 831.6 us; native_i8 497.7 us; ort_t1 871.3 us; ort_t4 908.7 us; ort_t8 873.7 us |
| T250k_3 | native_i8 | native_f16 802.3 us; native_f32 1221.2 us; native_i8 718.7 us; ort_t1 1197.0 us; ort_t4 7854.5 us; ort_t8 1285.8 us |
| T250k_2 | native_i8 | native_f16 814.8 us; native_f32 1246.6 us; native_i8 731.6 us; ort_t1 1201.1 us; ort_t4 1386.7 us; ort_t8 22632.1 us |
| T250k_1 | native_i8 | native_f16 828.9 us; native_f32 1268.2 us; native_i8 743.5 us; ort_t1 1218.0 us; ort_t4 1283.7 us; ort_t8 1255.3 us |
| T500k_3 | native_f16 | native_f16 1170.9 us; native_f32 1793.8 us; native_i8 1059.4 us (out); ort_t1 1970.9 us; ort_t4 8269.5 us; ort_t8 2243.4 us |
| T500k_1 | native_i8 | native_f16 1396.2 us; native_f32 2193.8 us; native_i8 1244.7 us; ort_t1 2071.1 us; ort_t4 2443.5 us; ort_t8 2400.2 us |
| T500k_2 | native_i8 | native_f16 1484.3 us; native_f32 2372.5 us; native_i8 1388.2 us; ort_t1 2127.5 us; ort_t4 33371.5 us; ort_t8 33657.3 us |

CI: 95 % percentile bootstrap, the 8 camera path ids resampled jointly across the tier's meshes (10000 resamples, seed 20261109). Paths: seed 20261299, 240 frames each; order seed 20261299; draws per query 64.

## What this does not say

- The gate is declared 2026-11-15, owner_decisions item 40.
- Only the gate speed (0.03 rad per frame) is timed; the other speeds are reported-only runs later (owner_decisions item 40a).
- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.
- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.
- The constant mask uses idea 100's training labels, so it is the best fixed answer the training data gives, not a random one.
- Holes are not measured in this version; the network-decides guard is the only check on the mask's content. A fallback frame draws the previous mask outside its ball, so its share is reported beside the gate.
- draw_submit_ns (the CPU time of issuing glMultiDrawElements) is reported, not counted: the gate's sum is as declared (a proposal to count it is in the plan).
- Quick runs use idea 96's quick pair, one seed and 3 timed rounds, and are never a verdict.
