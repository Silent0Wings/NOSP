# dsb_bench: directional scene buckets on the P_E workloads

P_L: 64 directions x 3 radii, M = 16, seed 1001. P_E: 64 directions x 3 radii, M = 16, seed 2002. A pose is served by T_{F(p)}.

Entrants: E0 static SAH; E1 direct-optimized (dsb_collect winners); E2_sK model-built (RunSceneStart, model K); E3 fixed heuristic {Sah, alpha 0.75, leaf 4}; E4 per-frame NOSP: **not run** (never estimated).

## Mean composite ray cost (C_ray)

Cell = value (change vs E0; negative is better).

| scene | split | tris | E0 | E1 | E2_s0 | E3 |
|---|---|---:|---:|---:|---:|---:|
| S01 | train | 4968 | 2656.5125 (+0.00 %) | 2517.03958333 (-5.25 %) | 2545.32291667 (-4.19 %) | 2536.92916667 (-4.50 %) |
| S03 | train | 196608 | 4295.46666667 (+0.00 %) | 3915.46875 (-8.85 %) | 3944.18541667 (-8.18 %) | 3956.51458333 (-7.89 %) |
| S08 | held_out | 202520 | 3006.90208333 (+0.00 %) | 2667.44583333 (-11.29 %) | 2680.58125 (-10.85 %) | 2678.39166667 (-10.93 %) |
| pooled | held_out | | +0.00 % | -11.29 % | -10.85 % | -10.93 % |
| pooled | train | | +0.00 % | -7.47 % | -6.65 % | -6.60 % |

Pooled = ratio of the per-scene sums (sum E / sum E0 - 1).

## Mean culling cost (C_cull, nodeTests + objectTests)

Cell = value (change vs E0; negative is better).

| scene | split | tris | E0 | E1 | E2_s0 | E3 |
|---|---|---:|---:|---:|---:|---:|
| S01 | train | 4968 | 2636.97916667 (+0.00 %) | 2537.07291667 (-3.79 %) | 2551.44270833 (-3.24 %) | 2506.94791667 (-4.93 %) |
| S03 | train | 196608 | 99924.2552083 (+0.00 %) | 74767.8802083 (-25.18 %) | 74779.7135417 (-25.16 %) | 74603.0625 (-25.34 %) |
| S08 | held_out | 202520 | 105769.421875 (+0.00 %) | 78319.2239583 (-25.95 %) | 78208.765625 (-26.06 %) | 78202.2552083 (-26.06 %) |
| pooled | held_out | | +0.00 % | -25.95 % | -26.06 % | -26.06 % |
| pooled | train | | +0.00 % | -24.63 % | -24.60 % | -24.82 % |

Pooled = ratio of the per-scene sums (sum E / sum E0 - 1).

## Memory (bytes of all resident trees: E0 = 1 tree, others = 6 + the static fallback)

| scene | E0 | E1 | E2_s0 | E3 |
|---|---:|---:|---:|---:|
| S01 | 124352 | 786560 | 784192 | 754176 |
| S03 | 4834656 | 17591200 | 17605664 | 17519392 |
| S08 | 5105408 | 18086336 | 18028992 | 18033536 |

## Scripted paths through DsbBucketRuntime (K = 3, margin 1/32; 36 frames, M = 16)

flips / held frames / margin flips / frames served by a non-ideal tree / mean ray cost per frame (ideal = T_{F(camera)} without hysteresis).

| scene | entrant | path | flips | held | margin | non-ideal | mean ray | ideal ray | held penalty (sum) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| S01 | E0 | slow_orbit | 0 | 0 | 0 | 0 | 2528.58888889 | 2528.58888889 | 0 |
| S01 | E0 | fast_orbit | 0 | 0 | 0 | 0 | 2489.64444444 | 2489.64444444 | 0 |
| S01 | E0 | pole_crossing | 0 | 0 | 0 | 0 | 2319.78888889 | 2319.78888889 | 0 |
| S01 | E0 | teleport | 0 | 0 | 0 | 0 | 2669.2 | 2669.2 | 0 |
| S01 | E1 | slow_orbit | 4 | 0 | 4 | 0 | 2522.73333333 | 2522.73333333 | 0 |
| S01 | E1 | fast_orbit | 16 | 0 | 16 | 0 | 2515.6 | 2515.6 | 0 |
| S01 | E1 | pole_crossing | 4 | 2 | 4 | 2 | 2303.84444444 | 2308.52222222 | -168.4 |
| S01 | E1 | teleport | 2 | 4 | 0 | 4 | 2722.15555556 | 2696.8 | 912.8 |
| S01 | E2_s0 | slow_orbit | 4 | 0 | 4 | 0 | 2576.57777778 | 2576.57777778 | 0 |
| S01 | E2_s0 | fast_orbit | 16 | 0 | 16 | 0 | 2549.11111111 | 2549.11111111 | 0 |
| S01 | E2_s0 | pole_crossing | 4 | 2 | 4 | 2 | 2352.13333333 | 2351.5 | 22.8 |
| S01 | E2_s0 | teleport | 2 | 4 | 0 | 4 | 2789.35555556 | 2770.26666667 | 687.2 |
| S01 | E3 | slow_orbit | 4 | 0 | 4 | 0 | 2540.04444444 | 2540.04444444 | 0 |
| S01 | E3 | fast_orbit | 16 | 0 | 16 | 0 | 2512.84444444 | 2512.84444444 | 0 |
| S01 | E3 | pole_crossing | 4 | 2 | 4 | 2 | 2323.42222222 | 2318.91111111 | 162.4 |
| S01 | E3 | teleport | 2 | 4 | 0 | 4 | 2752.64444444 | 2734 | 671.2 |
| S03 | E0 | slow_orbit | 0 | 0 | 0 | 0 | 4114.91111111 | 4114.91111111 | 0 |
| S03 | E0 | fast_orbit | 0 | 0 | 0 | 0 | 4202.84444444 | 4202.84444444 | 0 |
| S03 | E0 | pole_crossing | 0 | 0 | 0 | 0 | 4084.03333333 | 4084.03333333 | 0 |
| S03 | E0 | teleport | 0 | 0 | 0 | 0 | 4490.13333333 | 4490.13333333 | 0 |
| S03 | E1 | slow_orbit | 4 | 0 | 4 | 0 | 4605.75555556 | 4605.75555556 | 0 |
| S03 | E1 | fast_orbit | 16 | 0 | 16 | 0 | 4702.53333333 | 4702.53333333 | 0 |
| S03 | E1 | pole_crossing | 4 | 2 | 4 | 2 | 4495.44444444 | 4485.66666667 | 352 |
| S03 | E1 | teleport | 2 | 4 | 0 | 4 | 5159.13333333 | 5134.93333333 | 871.2 |
| S03 | E2_s0 | slow_orbit | 4 | 0 | 4 | 0 | 4661.72222222 | 4661.72222222 | 0 |
| S03 | E2_s0 | fast_orbit | 16 | 0 | 16 | 0 | 4768.93333333 | 4768.93333333 | 0 |
| S03 | E2_s0 | pole_crossing | 4 | 2 | 4 | 2 | 4545.46666667 | 4548.98888889 | -126.8 |
| S03 | E2_s0 | teleport | 2 | 4 | 0 | 4 | 5208.46666667 | 5180.4 | 1010.4 |
| S03 | E3 | slow_orbit | 4 | 0 | 4 | 0 | 4662.55555556 | 4662.55555556 | 0 |
| S03 | E3 | fast_orbit | 16 | 0 | 16 | 0 | 4735.55555556 | 4735.55555556 | 0 |
| S03 | E3 | pole_crossing | 4 | 2 | 4 | 2 | 4556.34444444 | 4549.75555556 | 237.2 |
| S03 | E3 | teleport | 2 | 4 | 0 | 4 | 5205.13333333 | 5185.73333333 | 698.4 |
| S08 | E0 | slow_orbit | 0 | 0 | 0 | 0 | 2920.24444444 | 2920.24444444 | 0 |
| S08 | E0 | fast_orbit | 0 | 0 | 0 | 0 | 2958.75555556 | 2958.75555556 | 0 |
| S08 | E0 | pole_crossing | 0 | 0 | 0 | 0 | 2525.65555556 | 2525.65555556 | 0 |
| S08 | E0 | teleport | 0 | 0 | 0 | 0 | 3121.86666667 | 3121.86666667 | 0 |
| S08 | E1 | slow_orbit | 4 | 0 | 4 | 0 | 3353.85555556 | 3353.85555556 | 0 |
| S08 | E1 | fast_orbit | 16 | 0 | 16 | 0 | 3423.6 | 3423.6 | 0 |
| S08 | E1 | pole_crossing | 4 | 2 | 4 | 2 | 2858.95555556 | 2853.74444444 | 187.6 |
| S08 | E1 | teleport | 2 | 4 | 0 | 4 | 3659.22222222 | 3631.2 | 1008.8 |
| S08 | E2_s0 | slow_orbit | 4 | 0 | 4 | 0 | 3350.83333333 | 3350.83333333 | 0 |
| S08 | E2_s0 | fast_orbit | 16 | 0 | 16 | 0 | 3401.28888889 | 3401.28888889 | 0 |
| S08 | E2_s0 | pole_crossing | 4 | 2 | 4 | 2 | 2830.82222222 | 2822.23333333 | 309.2 |
| S08 | E2_s0 | teleport | 2 | 4 | 0 | 4 | 3649.8 | 3629.46666667 | 732 |
| S08 | E3 | slow_orbit | 4 | 0 | 4 | 0 | 3350.83333333 | 3350.83333333 | 0 |
| S08 | E3 | fast_orbit | 16 | 0 | 16 | 0 | 3401.28888889 | 3401.28888889 | 0 |
| S08 | E3 | pole_crossing | 4 | 2 | 4 | 2 | 2831.88888889 | 2824.8 | 255.2 |
| S08 | E3 | teleport | 2 | 4 | 0 | 4 | 3649.8 | 3629.46666667 | 732 |

## Oracle parity (every tree of every entrant; closest hit vs brute force, culled set vs BruteForceIndex)

| scene | entrant | ray ok / n | cull ok / n | ONNX calls after scene start | E1 vs dsb_collect max rel diff |
|---|---|---:|---:|---:|---:|
| S01 | E0 | 192 / 192 | 48 / 48 | n/a | n/a |
| S01 | E1 | 192 / 192 | 48 / 48 | n/a | 0 |
| S01 | E2_s0 | 192 / 192 | 48 / 48 | 0 | n/a |
| S01 | E3 | 192 / 192 | 48 / 48 | n/a | n/a |
| S03 | E0 | 192 / 192 | 48 / 48 | n/a | n/a |
| S03 | E1 | 192 / 192 | 48 / 48 | n/a | 0 |
| S03 | E2_s0 | 192 / 192 | 48 / 48 | 0 | n/a |
| S03 | E3 | 192 / 192 | 48 / 48 | n/a | n/a |
| S08 | E0 | 192 / 192 | 48 / 48 | n/a | n/a |
| S08 | E1 | 192 / 192 | 48 / 48 | n/a | 0 |
| S08 | E2_s0 | 192 / 192 | 48 / 48 | 0 | n/a |
| S08 | E3 | 192 / 192 | 48 / 48 | n/a | n/a |

Total: ray 2304/2304, cull 576/576 (100 % parity).

Scene-start timings (descriptor / inference / builds) are in bench_timing.json (not deterministic).
