# 198_motion_aware_prefetch - untimed count, step 1 (full run)

gate: idea 198, motion-aware texture prefetch (plan_198), step 1: the untimed count. Validity of the count, for every run (one per mesh, texture seed and walk speed): every pinned file matches its pin. PASS means only that the count is valid, never that an arm is ahead. Scope: the scoring walks are new camera path seeds (score_path_seed_base plus the mesh index; never read by ideas 113, 187, 192, 195, 196 or 206). Each walk has five speeds (k = 1, 2, 4, 8, 16): speed 1 is the coarse walk, the others a smooth curve through its poses with k views per step. The arms are feedback, the oracle (idea 187's rule on the true need), a constant-velocity guess, and the gated guess (the guess only where the guess for the previous view was within 2 degrees, else feedback). No model is used. The verdict line is reported beside the gate, not in it: GO to step 2 only when, in every size tier, pooled over the five speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes at upload bytes at most 1.0 times feedback's; otherwise NO second step.

MEASUREMENT ONLY, plan_198 step 1 (the untimed count): a velocity guess and its gate against feedback and the oracle, on new camera path seeds at five speeds (speed 1 the coarse walk, the others smooth curves). PASS means the count is valid, never that an arm is ahead.

## Verdict line

**NO second step**

Rule (config count_rule, read per size tier and pooled over the speeds: bytes summed over the speeds first): in every tier, the gated guess's gap to the oracle is at least 2 % of the needed bytes, and its upload bytes are at most 1 times feedback's.

| tier | pooled gap to oracle (% of needed bytes) | pooled upload / feedback | pass |
|---|---:|---:|---|
| T100k | 0.72 | 1.031 | no |
| T250k | 1.04 | 1.073 | no |
| T500k | 0.92 | 1.093 | no |

Tiers that fail: T100k, T250k, T500k.

## Walks left out for a non-binding budget

A walk left out at any speed is dropped from all five speeds, so every speed compares the same walks. Walks dropped in all: 1: T100k_1|20280800.

| tier | speed k | walks left out at this speed | names |
|---|---:|---:|---|
| T100k | 1 | 1 | T100k_1|20280800 |
| T100k | 2 | 0 | - |
| T100k | 4 | 0 | - |
| T100k | 8 | 0 | - |
| T100k | 16 | 0 | - |
| T250k | 1 | 0 | - |
| T250k | 2 | 0 | - |
| T250k | 4 | 0 | - |
| T250k | 8 | 0 | - |
| T250k | 16 | 0 | - |
| T500k | 1 | 0 | - |
| T500k | 2 | 0 | - |
| T500k | 4 | 0 | - |
| T500k | 8 | 0 | - |
| T500k | 16 | 0 | - |

## Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 4.466 | 4.159 | 1.614 | 6.777 | 1.588 | 0.607 |
| T100k | 2 | 2.260 | 2.153 | 0.378 | 2.240 | 0.469 | 0.937 |
| T100k | 4 | 1.119 | 1.066 | 0.111 | 0.621 | 0.122 | 0.999 |
| T100k | 8 | 0.564 | 0.538 | 0.029 | 0.169 | 0.033 | 1.000 |
| T100k | 16 | 0.283 | 0.270 | 0.007 | 0.043 | 0.009 | 1.000 |
| T250k | 1 | 9.085 | 5.526 | 2.260 | 6.900 | 2.332 | 0.437 |
| T250k | 2 | 4.580 | 3.062 | 0.466 | 2.445 | 0.582 | 0.915 |
| T250k | 4 | 2.291 | 1.419 | 0.151 | 0.671 | 0.164 | 1.000 |
| T250k | 8 | 1.154 | 0.701 | 0.038 | 0.176 | 0.042 | 1.000 |
| T250k | 16 | 0.575 | 0.352 | 0.010 | 0.045 | 0.011 | 1.000 |
| T500k | 1 | 8.120 | 11.161 | 1.575 | 6.270 | 3.825 | 0.553 |
| T500k | 2 | 4.054 | 5.614 | 0.403 | 2.269 | 1.027 | 0.915 |
| T500k | 4 | 2.007 | 2.849 | 0.110 | 0.636 | 0.280 | 0.998 |
| T500k | 8 | 1.013 | 1.425 | 0.028 | 0.166 | 0.071 | 1.000 |
| T500k | 16 | 0.506 | 0.713 | 0.007 | 0.041 | 0.018 | 1.000 |

## Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.182 | 0.765 | 1.061 | 0.897 | 0.988 | 0.414 | 11.13 | 9.16 | 0.177 |
| T100k | 2 | 1.150 | 0.764 | 1.136 | 0.768 | 0.990 | 0.517 | 6.76 | 3.51 | 0.480 |
| T100k | 4 | 1.056 | 0.747 | 1.056 | 0.747 | 0.993 | 0.662 | 3.72 | 0.93 | 0.749 |
| T100k | 8 | 1.010 | 0.816 | 1.010 | 0.816 | 0.995 | 0.796 | 1.91 | 0.19 | 0.898 |
| T100k | 16 | 1.002 | 0.890 | 1.002 | 0.890 | 0.997 | 0.882 | 0.99 | 0.07 | 0.929 |
| T250k | 1 | 1.188 | 0.634 | 1.052 | 0.788 | 1.002 | 0.000 | 16.26 | 12.81 | 0.212 |
| T250k | 2 | 1.175 | 0.451 | 1.161 | 0.556 | 1.003 | 0.000 | 9.38 | 5.22 | 0.444 |
| T250k | 4 | 1.099 | 0.245 | 1.099 | 0.245 | 1.001 | 0.000 | 5.17 | 1.27 | 0.755 |
| T250k | 8 | 1.040 | 0.118 | 1.040 | 0.118 | 1.000 | 0.000 | 2.74 | 0.32 | 0.882 |
| T250k | 16 | 1.022 | 0.072 | 1.022 | 0.072 | 0.994 | 0.010 | 1.40 | 0.09 | 0.937 |
| T500k | 1 | 1.395 | 0.729 | 1.144 | 0.858 | 1.000 | 0.000 | 14.01 | 12.02 | 0.142 |
| T500k | 2 | 1.206 | 0.389 | 1.197 | 0.485 | 0.997 | 0.000 | 8.54 | 4.14 | 0.515 |
| T500k | 4 | 1.109 | 0.248 | 1.107 | 0.249 | 1.001 | 0.000 | 4.85 | 1.21 | 0.751 |
| T500k | 8 | 1.046 | 0.114 | 1.046 | 0.114 | 0.998 | 0.000 | 2.58 | 0.29 | 0.886 |
| T500k | 16 | 1.019 | 0.042 | 1.019 | 0.042 | 1.000 | 0.000 | 1.36 | 0.06 | 0.958 |

## Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 69.71 | 48.44 | 21.27 | 255.17 |
| T100k | 1 | oracle | 68.91 | 20.05 | 48.85 | 255.17 |
| T100k | 1 | guess | 82.40 | 37.04 | 45.36 | 255.17 |
| T100k | 1 | gated_guess | 73.96 | 43.43 | 30.53 | 255.17 |
| T100k | 2 | feedback | 97.08 | 71.52 | 25.56 | 511.29 |
| T100k | 2 | oracle | 96.10 | 36.98 | 59.12 | 511.29 |
| T100k | 2 | guess | 111.61 | 54.67 | 56.94 | 511.29 |
| T100k | 2 | gated_guess | 110.24 | 54.94 | 55.30 | 511.29 |
| T100k | 4 | feedback | 142.03 | 113.34 | 28.69 | 1028.71 |
| T100k | 4 | oracle | 141.03 | 75.06 | 65.97 | 1028.71 |
| T100k | 4 | guess | 150.04 | 84.65 | 65.40 | 1028.71 |
| T100k | 4 | gated_guess | 150.03 | 84.65 | 65.38 | 1028.71 |
| T100k | 8 | feedback | 222.88 | 192.71 | 30.17 | 2064.73 |
| T100k | 8 | oracle | 221.81 | 153.34 | 68.48 | 2064.73 |
| T100k | 8 | guess | 225.07 | 157.34 | 67.74 | 2064.73 |
| T100k | 8 | gated_guess | 225.07 | 157.34 | 67.74 | 2064.73 |
| T100k | 16 | feedback | 377.15 | 345.46 | 31.69 | 4129.42 |
| T100k | 16 | oracle | 375.87 | 304.59 | 71.27 | 4129.42 |
| T100k | 16 | guess | 378.02 | 307.48 | 70.54 | 4129.42 |
| T100k | 16 | gated_guess | 378.02 | 307.48 | 70.54 | 4129.42 |
| T250k | 1 | feedback | 125.61 | 73.40 | 52.21 | 451.52 |
| T250k | 1 | oracle | 125.90 | 0.00 | 125.90 | 451.52 |
| T250k | 1 | guess | 149.23 | 46.53 | 102.70 | 451.52 |
| T250k | 1 | gated_guess | 132.14 | 57.83 | 74.31 | 451.52 |
| T250k | 2 | feedback | 144.79 | 84.85 | 59.94 | 904.47 |
| T250k | 2 | oracle | 145.22 | 0.00 | 145.22 | 904.47 |
| T250k | 2 | guess | 170.07 | 38.31 | 131.76 | 904.47 |
| T250k | 2 | gated_guess | 168.14 | 47.20 | 120.93 | 904.47 |
| T250k | 4 | feedback | 158.74 | 93.36 | 65.38 | 1806.15 |
| T250k | 4 | oracle | 158.92 | 0.00 | 158.92 | 1806.15 |
| T250k | 4 | guess | 174.43 | 22.86 | 151.57 | 1806.15 |
| T250k | 4 | gated_guess | 174.43 | 22.86 | 151.57 | 1806.15 |
| T250k | 8 | feedback | 169.60 | 99.27 | 70.32 | 3617.15 |
| T250k | 8 | oracle | 169.65 | 0.00 | 169.65 | 3617.15 |
| T250k | 8 | guess | 176.33 | 11.73 | 164.60 | 3617.15 |
| T250k | 8 | gated_guess | 176.33 | 11.73 | 164.60 | 3617.15 |
| T250k | 16 | feedback | 175.19 | 102.05 | 73.14 | 7235.79 |
| T250k | 16 | oracle | 174.14 | 1.05 | 173.09 | 7235.79 |
| T250k | 16 | guess | 179.04 | 7.37 | 171.67 | 7235.79 |
| T250k | 16 | gated_guess | 179.04 | 7.37 | 171.67 | 7235.79 |
| T500k | 1 | feedback | 279.97 | 176.91 | 103.06 | 1262.52 |
| T500k | 1 | oracle | 280.09 | 0.00 | 280.09 | 1262.52 |
| T500k | 1 | guess | 390.51 | 128.89 | 261.62 | 1262.52 |
| T500k | 1 | gated_guess | 320.28 | 151.76 | 168.51 | 1262.52 |
| T500k | 2 | feedback | 352.51 | 215.79 | 136.71 | 2526.52 |
| T500k | 2 | oracle | 351.52 | 0.00 | 351.52 | 2526.52 |
| T500k | 2 | guess | 424.99 | 84.02 | 340.97 | 2526.52 |
| T500k | 2 | gated_guess | 421.88 | 104.61 | 317.27 | 2526.52 |
| T500k | 4 | feedback | 406.10 | 244.63 | 161.47 | 5040.83 |
| T500k | 4 | oracle | 406.43 | 0.00 | 406.43 | 5040.83 |
| T500k | 4 | guess | 450.17 | 60.65 | 389.52 | 5040.83 |
| T500k | 4 | gated_guess | 449.53 | 60.98 | 388.55 | 5040.83 |
| T500k | 8 | feedback | 440.66 | 260.10 | 180.57 | 10088.44 |
| T500k | 8 | oracle | 439.58 | 0.00 | 439.58 | 10088.44 |
| T500k | 8 | guess | 461.04 | 29.64 | 431.40 | 10088.44 |
| T500k | 8 | gated_guess | 461.04 | 29.64 | 431.40 | 10088.44 |
| T500k | 16 | feedback | 475.14 | 274.96 | 200.19 | 20193.95 |
| T500k | 16 | oracle | 475.14 | 0.00 | 475.14 | 20193.95 |
| T500k | 16 | guess | 484.09 | 11.50 | 472.59 | 20193.95 |
| T500k | 16 | gated_guess | 484.09 | 11.50 | 472.59 | 20193.95 |

## Room in time: idea 196's recorded per-view times (microseconds per view)

| tier | stall time, feedback_fast | network part (feature + forward), learned | network part / stall |
|---|---:|---:|---:|
| T100k | 3.02 | 6.53 | 2.17 |
| T250k | 8.78 | 14.65 | 1.67 |
| T500k | 12.11 | 30.59 | 2.53 |

- T100k: the network part is 2.17 times the stall time per view (6.53 us against 3.02 us, idea 196's recorded times). Time is shown, not measured here.
- T250k: the network part is 1.67 times the stall time per view (14.65 us against 8.78 us, idea 196's recorded times). Time is shown, not measured here.
- T500k: the network part is 2.53 times the stall time per view (30.59 us against 12.11 us, idea 196's recorded times). Time is shown, not measured here.

## Elapsed seconds per stage

Read from the run's state.json (a resumed stage keeps the seconds of the run that made it):

- source: 0.0 s
- labels: 9.1 s
- count: 49.7 s

## What this does not say

- Bytes, stalls and recorded per-view times only. No frame time is measured (the timed step is not built).
- How the walks are made: speed 1 is the coarse walk from idea 113's split_camera_path (no step parameter, so the slower walks cannot come from it). Speeds 2, 4, 8 and 16 are a uniform Catmull-Rom curve through those coarse poses, k views per step, with the end poses repeated at the ends; positions follow the curve, forwards follow the same curve and are normalised. Each walk is smooth, so a constant-velocity guess is not exact on it, but the curves are not built from a random draw, and the budget rule is the same at every speed.
- The velocity guess is one step ahead with constant velocity; no learned model is in this count.
- The gate threshold (2 degrees) is a stand-in choice fixed before the count, not tuned.
- The oracle is idea 187's oracle rule (true need, the same greedy step and budget), not an optimal plan, so a gap can be negative.
- A valid count is never a win.
