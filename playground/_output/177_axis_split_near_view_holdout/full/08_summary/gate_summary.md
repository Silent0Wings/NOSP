The nearest-trained-view lookup is as good as the network on the near views (the 95 % ranges overlap for 8 of 8 seeds): a table, not a network, is enough here.

# 177_axis_split_near_view_holdout - gate summary (full run, mesh high_depth_complexity)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v4000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7, 11, 23, 42, 99, 314]; resamples: 10000; gated arm: the smoothed early stop  
near views: test directions closer than 6 degrees to the nearest trained direction (bands 0-3, 3-6, pooled); training directions are 5.06 degrees apart  
gate: for every seed: on the near views of high_depth_complexity (test directions closer than 6 degrees to the nearest trained direction, never trained), pooled eta >= 0.85, and the upper end of the 95 % bootstrap range, resampling whole directions, of pooled model cost / pooled best-fixed-plane cost < 1, and the upper end of the same range of pooled model cost / pooled SAH cost < 1  
Gate confirmed by the owner on 2026-11-24 (option 1), before any run.

**Verdict: FAIL - 0/8 seeds pass**

**The model does not work in the nearest band that has test views.** (0-3: no test direction; 3-6: 0/8 seeds pass)

## Gated: the near views

1800 views over 300 directions. Oracle / SAH 0.9465 [0.9374, 0.9554]. Best fixed plane / SAH 1.0000 [1.0000, 1.0000]. Nearest-trained-view lookup / SAH 0.9478 [0.9387, 0.9567].

| seed | eta (>= 0.85) | model / best fixed plane [95 % range] (upper end < 1) | model / SAH [95 % range] (upper end < 1) | model / lookup [95 % range] | rejected picks | passes |
|---:|---:|---:|---:|---:|---:|---|
| 1337 | 0.808 [0.750, 0.852] | 0.9568 [0.9472, 0.9662] | 0.9568 [0.9472, 0.9662] | 1.0095 [1.0077, 1.0115] | 0 | no |
| 2024 | 0.798 [0.733, 0.847] | 0.9574 [0.9477, 0.9668] | 0.9574 [0.9477, 0.9668] | 1.0101 [1.0081, 1.0123] | 0 | no |
| 7 | 0.816 [0.756, 0.861] | 0.9564 [0.9467, 0.9659] | 0.9564 [0.9467, 0.9659] | 1.0091 [1.0073, 1.0109] | 0 | no |
| 11 | 0.832 [0.780, 0.872] | 0.9555 [0.9460, 0.9647] | 0.9555 [0.9460, 0.9647] | 1.0082 [1.0064, 1.0101] | 0 | no |
| 23 | 0.815 [0.757, 0.860] | 0.9564 [0.9469, 0.9657] | 0.9564 [0.9469, 0.9657] | 1.0091 [1.0072, 1.0110] | 0 | no |
| 42 | 0.817 [0.762, 0.861] | 0.9563 [0.9468, 0.9656] | 0.9563 [0.9468, 0.9656] | 1.0090 [1.0072, 1.0109] | 0 | no |
| 99 | 0.810 [0.752, 0.855] | 0.9567 [0.9470, 0.9660] | 0.9567 [0.9470, 0.9660] | 1.0094 [1.0075, 1.0113] | 0 | no |
| 314 | 0.831 [0.778, 0.872] | 0.9556 [0.9460, 0.9648] | 0.9556 [0.9460, 0.9648] | 1.0082 [1.0064, 1.0101] | 0 | no |

## Reported, not gated: every band

Bands are the angle to the nearest trained direction. A band with no test direction, or with few, says so (see the split report).

| | 0-3 deg | 3-6 deg | 6-15 deg | over 15 deg |
|---|---:|---:|---:|---:|
| scored directions / views | no views | 300 / 1800 | 300 / 1800 | 95 / 570 |
| oracle / SAH | no views | 0.9465 [0.9374, 0.9554] | 0.9814 [0.9775, 0.9850] | 0.9851 [0.9807, 0.9889] |
| best fixed plane / SAH | no views | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] |
| oracle's gain over the fixed plane (%) | no views | 5.35 | 1.86 | 1.49 |
| nearest-trained-view lookup / SAH | no views | 0.9478 [0.9387, 0.9567] | 0.9866 [0.9826, 0.9902] | 0.9958 [0.9911, 0.9999] |
| lookup eta | no views | 0.976 [0.969, 0.982] | 0.724 [0.643, 0.788] | 0.285 [0.006, 0.484] |
| seed 1337: model / SAH | no views | 0.9568 [0.9472, 0.9662] | 0.9955 [0.9911, 0.9998] | 0.9978 [0.9933, 1.0019] |
| seed 1337: model / best fixed plane | no views | 0.9568 [0.9472, 0.9662] | 0.9955 [0.9911, 0.9998] | 0.9978 [0.9933, 1.0019] |
| seed 1337: eta | no views | 0.808 [0.750, 0.852] | 0.240 [0.013, 0.408] | 0.150 [-0.153, 0.367] |
| seed 2024: model / SAH | no views | 0.9574 [0.9477, 0.9668] | 0.9946 [0.9903, 0.9987] | 0.9961 [0.9917, 1.0004] |
| seed 2024: model / best fixed plane | no views | 0.9574 [0.9477, 0.9668] | 0.9946 [0.9903, 0.9987] | 0.9961 [0.9917, 1.0004] |
| seed 2024: eta | no views | 0.798 [0.733, 0.847] | 0.292 [0.086, 0.442] | 0.259 [-0.033, 0.459] |
| seed 7: model / SAH | no views | 0.9564 [0.9467, 0.9659] | 0.9955 [0.9908, 0.9998] | 0.9991 [0.9942, 1.0041] |
| seed 7: model / best fixed plane | no views | 0.9564 [0.9467, 0.9659] | 0.9955 [0.9908, 0.9998] | 0.9991 [0.9942, 1.0041] |
| seed 7: eta | no views | 0.816 [0.756, 0.861] | 0.244 [0.010, 0.419] | 0.060 [-0.344, 0.324] |
| seed 11: model / SAH | no views | 0.9555 [0.9460, 0.9647] | 0.9920 [0.9879, 0.9959] | 0.9971 [0.9925, 1.0015] |
| seed 11: model / best fixed plane | no views | 0.9555 [0.9460, 0.9647] | 0.9920 [0.9879, 0.9959] | 0.9971 [0.9925, 1.0015] |
| seed 11: eta | no views | 0.832 [0.780, 0.872] | 0.431 [0.269, 0.552] | 0.191 [-0.123, 0.421] |
| seed 23: model / SAH | no views | 0.9564 [0.9469, 0.9657] | 0.9917 [0.9875, 0.9957] | 0.9935 [0.9889, 0.9978] |
| seed 23: model / best fixed plane | no views | 0.9564 [0.9469, 0.9657] | 0.9917 [0.9875, 0.9957] | 0.9935 [0.9889, 0.9978] |
| seed 23: eta | no views | 0.815 [0.757, 0.860] | 0.445 [0.279, 0.569] | 0.433 [0.189, 0.601] |
| seed 42: model / SAH | no views | 0.9563 [0.9468, 0.9656] | 0.9933 [0.9891, 0.9973] | 0.9931 [0.9893, 0.9966] |
| seed 42: model / best fixed plane | no views | 0.9563 [0.9468, 0.9656] | 0.9933 [0.9891, 0.9973] | 0.9931 [0.9893, 0.9966] |
| seed 42: eta | no views | 0.817 [0.762, 0.861] | 0.360 [0.178, 0.501] | 0.460 [0.281, 0.592] |
| seed 99: model / SAH | no views | 0.9567 [0.9470, 0.9660] | 0.9940 [0.9900, 0.9978] | 1.0003 [0.9963, 1.0042] |
| seed 99: model / best fixed plane | no views | 0.9567 [0.9470, 0.9660] | 0.9940 [0.9900, 0.9978] | 1.0003 [0.9963, 1.0042] |
| seed 99: eta | no views | 0.810 [0.752, 0.855] | 0.322 [0.140, 0.459] | -0.022 [-0.348, 0.207] |
| seed 314: model / SAH | no views | 0.9556 [0.9460, 0.9648] | 0.9937 [0.9893, 0.9978] | 0.9974 [0.9923, 1.0021] |
| seed 314: model / best fixed plane | no views | 0.9556 [0.9460, 0.9648] | 0.9937 [0.9893, 0.9978] | 0.9974 [0.9923, 1.0021] |
| seed 314: eta | no views | 0.831 [0.778, 0.872] | 0.341 [0.142, 0.492] | 0.177 [-0.174, 0.424] |

## Reported, not gated: the old cap (test directions with y > 0.7)

In idea 22 the whole cap was held out; here it holds training directions too, so this is a region report and not idea 22's test.

| | old cap deg |
|---|---:|
| scored directions / views | 91 / 546 |
| oracle / SAH | 0.8710 [0.8560, 0.8855] |
| best fixed plane / SAH | 1.0000 [1.0000, 1.0000] |
| oracle's gain over the fixed plane (%) | 12.90 |
| nearest-trained-view lookup / SAH | 0.8758 [0.8597, 0.8915] |
| lookup eta | 0.963 [0.943, 0.978] |
| seed 1337: model / SAH | 0.8812 [0.8647, 0.8975] |
| seed 1337: model / best fixed plane | 0.8812 [0.8647, 0.8975] |
| seed 1337: eta | 0.921 [0.889, 0.947] |
| seed 2024: model / SAH | 0.8842 [0.8671, 0.9007] |
| seed 2024: model / best fixed plane | 0.8842 [0.8671, 0.9007] |
| seed 2024: eta | 0.898 [0.854, 0.934] |
| seed 7: model / SAH | 0.8784 [0.8619, 0.8943] |
| seed 7: model / best fixed plane | 0.8784 [0.8619, 0.8943] |
| seed 7: eta | 0.943 [0.915, 0.965] |
| seed 11: model / SAH | 0.8810 [0.8647, 0.8970] |
| seed 11: model / best fixed plane | 0.8810 [0.8647, 0.8970] |
| seed 11: eta | 0.922 [0.888, 0.950] |
| seed 23: model / SAH | 0.8780 [0.8620, 0.8939] |
| seed 23: model / best fixed plane | 0.8780 [0.8620, 0.8939] |
| seed 23: eta | 0.945 [0.920, 0.966] |
| seed 42: model / SAH | 0.8821 [0.8653, 0.8985] |
| seed 42: model / best fixed plane | 0.8821 [0.8653, 0.8985] |
| seed 42: eta | 0.914 [0.877, 0.945] |
| seed 99: model / SAH | 0.8835 [0.8665, 0.9001] |
| seed 99: model / best fixed plane | 0.8835 [0.8665, 0.9001] |
| seed 99: eta | 0.903 [0.863, 0.935] |
| seed 314: model / SAH | 0.8802 [0.8635, 0.8967] |
| seed 314: model / best fixed plane | 0.8802 [0.8635, 0.8967] |
| seed 314: eta | 0.928 [0.893, 0.955] |

## Reported, not gated: fixed epochs with no selection (near views)

| seed | eta | model / best fixed plane [95 % range] | model / SAH [95 % range] |
|---:|---:|---:|---:|
| 1337 | 0.832 [0.781, 0.872] | 0.9555 [0.9460, 0.9647] | 0.9555 [0.9460, 0.9647] |
| 2024 | 0.805 [0.743, 0.853] | 0.9570 [0.9474, 0.9664] | 0.9570 [0.9474, 0.9664] |
| 7 | 0.816 [0.756, 0.861] | 0.9564 [0.9467, 0.9659] | 0.9564 [0.9467, 0.9659] |
| 11 | 0.832 [0.780, 0.872] | 0.9555 [0.9460, 0.9647] | 0.9555 [0.9460, 0.9647] |
| 23 | 0.821 [0.766, 0.863] | 0.9561 [0.9466, 0.9654] | 0.9561 [0.9466, 0.9654] |
| 42 | 0.813 [0.757, 0.857] | 0.9565 [0.9470, 0.9657] | 0.9565 [0.9470, 0.9657] |
| 99 | 0.807 [0.746, 0.852] | 0.9569 [0.9472, 0.9663] | 0.9569 [0.9472, 0.9663] |
| 314 | 0.861 [0.815, 0.894] | 0.9540 [0.9445, 0.9633] | 0.9540 [0.9445, 0.9633] |

## Training (GPU) and inference (processor)

Device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (cuda 12.6). Early stop: at least 60 epochs, mean of the last 5 validation values, patience 30, at most 200 epochs.

| seed | kept epoch | early stop reached at epoch | epochs run | seconds | weights |
|---:|---:|---:|---:|---:|---:|
| 1337 | 169 | 199 | 200 | 318.7 | 142729 |
| 2024 | 171 | 200 | 200 | 317.4 | 142729 |
| 7 | 200 | 200 | 200 | 315.3 | 142729 |
| 11 | 200 | 200 | 200 | 317.3 | 142729 |
| 23 | 163 | 193 | 200 | 307.3 | 142729 |
| 42 | 176 | 200 | 200 | 318.4 | 142729 |
| 99 | 164 | 194 | 200 | 308.3 | 142729 |
| 314 | 82 | 112 | 200 | 278.5 | 142729 |

Inference on the processor (ONNX Runtime, one thread, one view per call, 10000 calls per seed): median 0.0483 ms, 99th percentile 0.0866 ms (worst seed). The time includes the Python call. No speed claim is made here; a later timing idea must add this time.

Headroom on all near test directions (label grid): the oracle is 5.85 % below the best fixed plane and 5.85 % below SAH.

## What this does not show

A range covers which directions were sampled, on one mesh, fixed rays and one trained model per seed. Cost is the frozen Ct * box + Ci * tri count, not wall time. A rejected pick costs the SAH tree's. Nothing is culled, so wrongly hidden parts do not apply; if a later step culls, they are reported only.
