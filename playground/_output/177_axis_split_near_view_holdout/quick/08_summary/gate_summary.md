# 177_axis_split_near_view_holdout - gate summary (quick run, mesh high_depth_complexity)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v240_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]; resamples: 200; gated arm: the smoothed early stop  
near views: test directions closer than 22 degrees to the nearest trained direction (bands 0-14, 14-22, pooled); training directions are 23.44 degrees apart  
gate: for every seed: on the near views of high_depth_complexity (test directions closer than 6 degrees to the nearest trained direction, never trained), pooled eta >= 0.85, and the upper end of the 95 % bootstrap range, resampling whole directions, of pooled model cost / pooled best-fixed-plane cost < 1, and the upper end of the same range of pooled model cost / pooled SAH cost < 1  
Gate confirmed by the owner on 2026-11-24 (option 1), before any run.

**Verdict: none - quick run: wiring only, never a result (the gate table is printed to check the wiring; nothing is decided).**  
Wiring check of the gate rows: 0/2 seeds would pass on this tiny run (2 seeds, 3 epochs, 16 x 16 rays); this says nothing about the idea.

**The model does not work in the nearest band that has test views.** (0-14: 0/2 seeds pass)

The network's range differs from the nearest-trained-view lookup's on 2 of 2 seeds (near views).

## Gated: the near views

810 views over 135 directions. Oracle / SAH 0.9443 [0.9292, 0.9560]. Best fixed plane / SAH 1.0000 [1.0000, 1.0000]. Nearest-trained-view lookup / SAH 0.9548 [0.9396, 0.9664].

| seed | eta (>= 0.85) | model / best fixed plane [95 % range] (upper end < 1) | model / SAH [95 % range] (upper end < 1) | model / lookup [95 % range] | rejected picks | passes |
|---:|---:|---:|---:|---:|---:|---|
| 1337 | -0.424 [-0.692, -0.219] | 1.0236 [1.0142, 1.0320] | 1.0236 [1.0142, 1.0320] | 1.0721 [1.0601, 1.0840] | 0 | no |
| 2024 | -0.728 [-1.136, -0.402] | 1.0405 [1.0270, 1.0523] | 1.0405 [1.0270, 1.0523] | 1.0898 [1.0779, 1.1017] | 0 | no |

## Reported, not gated: every band

Bands are the angle to the nearest trained direction. A band with no test direction, or with few, says so (see the split report).

| | 0-14 deg | 14-22 deg | 22-40 deg | over 40 deg |
|---|---:|---:|---:|---:|
| scored directions / views | 99 / 594 | 36 / 216 | 40 / 240 | 5 / 30 |
| oracle / SAH | 0.9460 [0.9303, 0.9607] | 0.9396 [0.9103, 0.9621] | 0.9324 [0.9070, 0.9517] | 0.9756 [0.9606, 0.9888] |
| best fixed plane / SAH | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] | 1.0000 [1.0000, 1.0000] |
| oracle's gain over the fixed plane (%) | 5.40 | 6.04 | 6.76 | 2.44 |
| nearest-trained-view lookup / SAH | 0.9559 [0.9401, 0.9709] | 0.9518 [0.9225, 0.9759] | 0.9499 [0.9232, 0.9684] | 1.0018 [0.9911, 1.0115] |
| lookup eta | 0.817 [0.718, 0.878] | 0.798 [0.628, 0.895] | 0.742 [0.592, 0.857] | -0.073 [-0.709, 0.472] |
| seed 1337: model / SAH | 1.0280 [1.0185, 1.0369] | 1.0115 [0.9871, 1.0296] | 1.0117 [0.9852, 1.0321] | 1.0350 [1.0127, 1.0503] |
| seed 1337: model / best fixed plane | 1.0280 [1.0185, 1.0369] | 1.0115 [0.9871, 1.0296] | 1.0117 [0.9852, 1.0321] | 1.0350 [1.0127, 1.0503] |
| seed 1337: eta | -0.519 [-0.883, -0.290] | -0.191 [-0.739, 0.163] | -0.173 [-0.636, 0.174] | -1.439 [-4.096, -0.324] |
| seed 2024: model / SAH | 1.0444 [1.0267, 1.0582] | 1.0298 [0.9925, 1.0548] | 1.0231 [0.9947, 1.0452] | 1.0471 [1.0061, 1.0768] |
| seed 2024: model / best fixed plane | 1.0444 [1.0267, 1.0582] | 1.0298 [0.9925, 1.0548] | 1.0231 [0.9947, 1.0452] | 1.0471 [1.0061, 1.0768] |
| seed 2024: eta | -0.823 [-1.328, -0.436] | -0.494 [-1.277, 0.101] | -0.342 [-0.871, 0.079] | -1.934 [-6.006, -0.155] |

## Reported, not gated: the old cap (test directions with y > 0.7)

In idea 22 the whole cap was held out; here it holds training directions too, so this is a region report and not idea 22's test.

| | old cap deg |
|---|---:|
| scored directions / views | 28 / 168 |
| oracle / SAH | 0.8425 [0.8140, 0.8702] |
| best fixed plane / SAH | 1.0000 [1.0000, 1.0000] |
| oracle's gain over the fixed plane (%) | 15.75 |
| nearest-trained-view lookup / SAH | 0.8593 [0.8254, 0.8925] |
| lookup eta | 0.893 [0.817, 0.947] |
| seed 1337: model / SAH | 1.0238 [1.0001, 1.0440] |
| seed 1337: model / best fixed plane | 1.0238 [1.0001, 1.0440] |
| seed 1337: eta | -0.151 [-0.275, -0.000] |
| seed 2024: model / SAH | 1.0785 [1.0762, 1.0805] |
| seed 2024: model / best fixed plane | 1.0785 [1.0762, 1.0805] |
| seed 2024: eta | -0.498 [-0.602, -0.429] |

## Reported, not gated: fixed epochs with no selection (near views)

| seed | eta | model / best fixed plane [95 % range] | model / SAH [95 % range] |
|---:|---:|---:|---:|
| 1337 | -0.424 [-0.692, -0.219] | 1.0236 [1.0142, 1.0320] | 1.0236 [1.0142, 1.0320] |
| 2024 | -0.725 [-1.154, -0.397] | 1.0404 [1.0267, 1.0519] | 1.0404 [1.0267, 1.0519] |

## Training (GPU) and inference (processor)

Device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (cuda 12.6). Early stop: at least 2 epochs, mean of the last 2 validation values, patience 2, at most 3 epochs.

| seed | kept epoch | early stop reached at epoch | epochs run | seconds | weights |
|---:|---:|---:|---:|---:|---:|
| 1337 | 3 | 3 | 3 | 0.9 | 142729 |
| 2024 | 2 | 3 | 3 | 0.4 | 142729 |

Inference on the processor (ONNX Runtime, one thread, one view per call, 500 calls per seed): median 0.0647 ms, 99th percentile 0.1298 ms (worst seed). The time includes the Python call. No speed claim is made here; a later timing idea must add this time.

Headroom on all near test directions (label grid): the oracle is 5.57 % below the best fixed plane and 5.57 % below SAH.

## Full-run estimate from this quick run (gated mesh)

Collection about 0 min (not measured: the dataset was reused), training about 54 min, scoring about 21 min: about 74 min in all (plan: about 120 min). Training: 123200 steps at 26.1 ms a step. Scaled by rays, views, steps and seeds; a rough figure.
**Training would pass its time limit (30 min): check before the full run.**


## What this does not show

A range covers which directions were sampled, on one mesh, fixed rays and one trained model per seed. Cost is the frozen Ct * box + Ci * tri count, not wall time. A rejected pick costs the SAH tree's. Nothing is culled, so wrongly hidden parts do not apply; if a later step culls, they are reported only.
