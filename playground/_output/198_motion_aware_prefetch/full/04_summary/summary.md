# 198_motion_aware_prefetch - untimed count, step 1 (full run)

gate: idea 198, motion-aware texture prefetch (plan_198), step 1: the untimed count. Validity of the count, for every run (one per mesh, texture seed, motion kind and walk speed): every pinned file matches its pin. PASS means only that the count is valid, never that an arm is ahead. Scope: the scoring walks are new camera path seeds (kind_seed_bases plus the mesh index; never read by ideas 113, 187, 192, 195, 196 or 206). Four motion kinds: smooth (the first run's walk), sudden turns, stop and go, reversals (abrupt, added 2026-11-27). Each walk has five speeds (k = 1, 2, 4, 8, 16). The arms are feedback, the oracle (idea 187's rule on the true need), a constant-velocity guess, and the gated guess (the guess only where the guess for the previous view was within 2 degrees, else feedback). No model is used. The verdict line is reported beside the gate, not in it: per motion kind, GO to step 2 only when, in every size tier, pooled over the five speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes at upload bytes at most 1.0 times feedback's; otherwise NO second step.

MEASUREMENT ONLY, plan_198 step 1 (the untimed count): a velocity guess and its gate against feedback and the oracle, on new camera path seeds, at five speeds and four motion kinds (smooth; sudden turns, stop and go and reversals added 2026-11-27 after the first full run). PASS means the count is valid, never that an arm is ahead.

## Verdict lines, per motion kind

Rule (config count_rule), applied to each motion kind on its own: in every tier, pooled over the speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes, and its upload bytes are at most 1 times feedback's. Each kind gets its own line; there is no single line across kinds. A kind with no walks in some tier is NO.

- smooth: gap 0.7 % (smallest tier T100k, uploads 1.03 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k, T250k, T500k; uploads above 1 times feedback's in T100k, T250k, T500k)
- sudden_turns: gap 1.9 % (smallest tier T100k, uploads 1.09 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k; uploads above 1 times feedback's in T100k, T250k, T500k)
- stop_and_go: gap 1.6 % (smallest tier T500k, uploads 1.13 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k, T250k, T500k; uploads above 1 times feedback's in T100k, T250k, T500k)
- reversals: gap 1.8 % (smallest tier T250k, uploads 1.15 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k, T250k, T500k; uploads above 1 times feedback's in T100k, T250k, T500k)

## The rule per tier, pooled over the speeds

| kind | tier | pooled gap to oracle (% of needed bytes) | pooled upload / feedback | pass |
|---|---|---:|---:|---|
| smooth | T100k | 0.72 | 1.031 | no |
| smooth | T250k | 1.04 | 1.073 | no |
| smooth | T500k | 0.92 | 1.093 | no |
| sudden_turns | T100k | 1.94 | 1.088 | no |
| sudden_turns | T250k | 2.43 | 1.128 | no |
| sudden_turns | T500k | 2.10 | 1.135 | no |
| stop_and_go | T100k | 1.59 | 1.102 | no |
| stop_and_go | T250k | 1.66 | 1.104 | no |
| stop_and_go | T500k | 1.56 | 1.132 | no |
| reversals | T100k | 1.91 | 1.107 | no |
| reversals | T250k | 1.80 | 1.154 | no |
| reversals | T500k | 1.96 | 1.102 | no |

## The rule per speed (the same test at one speed, for the reader; the pooled rule above decides)

| kind | tier | speed k | gap to oracle (% of needed) | upload / feedback | passes at this speed |
|---|---|---:|---:|---:|---|
| smooth | T100k | 1 | 9.16 | 1.061 | no |
| smooth | T100k | 2 | 3.51 | 1.136 | no |
| smooth | T100k | 4 | 0.93 | 1.056 | no |
| smooth | T100k | 8 | 0.19 | 1.010 | no |
| smooth | T100k | 16 | 0.07 | 1.002 | no |
| smooth | T250k | 1 | 12.81 | 1.052 | no |
| smooth | T250k | 2 | 5.22 | 1.161 | no |
| smooth | T250k | 4 | 1.27 | 1.099 | no |
| smooth | T250k | 8 | 0.32 | 1.040 | no |
| smooth | T250k | 16 | 0.09 | 1.022 | no |
| smooth | T500k | 1 | 12.02 | 1.144 | no |
| smooth | T500k | 2 | 4.14 | 1.197 | no |
| smooth | T500k | 4 | 1.21 | 1.107 | no |
| smooth | T500k | 8 | 0.29 | 1.046 | no |
| smooth | T500k | 16 | 0.06 | 1.019 | no |
| sudden_turns | T100k | 1 | 16.88 | 1.140 | no |
| sudden_turns | T100k | 2 | 6.64 | 1.097 | no |
| sudden_turns | T100k | 4 | 2.20 | 1.100 | no |
| sudden_turns | T100k | 8 | 1.16 | 1.109 | no |
| sudden_turns | T100k | 16 | 0.60 | 1.052 | no |
| sudden_turns | T250k | 1 | 19.08 | 1.095 | no |
| sudden_turns | T250k | 2 | 9.61 | 1.167 | no |
| sudden_turns | T250k | 4 | 3.17 | 1.132 | no |
| sudden_turns | T250k | 8 | 1.36 | 1.091 | no |
| sudden_turns | T250k | 16 | 0.76 | 1.164 | no |
| sudden_turns | T500k | 1 | 18.37 | 1.191 | no |
| sudden_turns | T500k | 2 | 8.18 | 1.112 | no |
| sudden_turns | T500k | 4 | 3.38 | 1.174 | no |
| sudden_turns | T500k | 8 | 0.96 | 1.097 | no |
| sudden_turns | T500k | 16 | 0.50 | 1.127 | no |
| stop_and_go | T100k | 1 | 13.19 | 1.110 | no |
| stop_and_go | T100k | 2 | 6.55 | 1.136 | no |
| stop_and_go | T100k | 4 | 2.55 | 1.123 | no |
| stop_and_go | T100k | 8 | 0.61 | 1.085 | no |
| stop_and_go | T100k | 16 | 0.45 | 1.078 | no |
| stop_and_go | T250k | 1 | 16.79 | 1.128 | no |
| stop_and_go | T250k | 2 | 6.42 | 1.101 | no |
| stop_and_go | T250k | 4 | 2.18 | 1.093 | no |
| stop_and_go | T250k | 8 | 0.87 | 1.115 | no |
| stop_and_go | T250k | 16 | 0.47 | 1.091 | no |
| stop_and_go | T500k | 1 | 14.63 | 1.084 | no |
| stop_and_go | T500k | 2 | 5.45 | 1.123 | no |
| stop_and_go | T500k | 4 | 1.80 | 1.185 | no |
| stop_and_go | T500k | 8 | 0.79 | 1.131 | no |
| stop_and_go | T500k | 16 | 0.39 | 1.138 | no |
| reversals | T100k | 1 | 14.25 | 1.104 | no |
| reversals | T100k | 2 | 5.96 | 1.183 | no |
| reversals | T100k | 4 | 3.84 | 1.208 | no |
| reversals | T100k | 8 | 0.95 | 1.079 | no |
| reversals | T100k | 16 | 0.56 | 1.037 | no |
| reversals | T250k | 1 | 15.00 | 1.106 | no |
| reversals | T250k | 2 | 7.68 | 1.172 | no |
| reversals | T250k | 4 | 2.43 | 1.230 | no |
| reversals | T250k | 8 | 1.38 | 1.153 | no |
| reversals | T250k | 16 | 0.57 | 1.117 | no |
| reversals | T500k | 1 | 17.64 | 1.105 | no |
| reversals | T500k | 2 | 8.82 | 1.099 | no |
| reversals | T500k | 4 | 2.36 | 1.110 | no |
| reversals | T500k | 8 | 0.88 | 1.100 | no |
| reversals | T500k | 16 | 0.49 | 1.099 | no |

## How much of each walk is abrupt (coarse walk, speed 1)

Window 10: frame v is counted when some abrupt change e (scheduled turns, reversals, stop starts and restarts, and every shell switch, for every kind including smooth) satisfies 0 <= v - e < 10. Window 1 is the event frames themselves: the frames where the one-step guess is most likely wrong. Means over the meshes and texture seeds.

| kind | tier | frames per walk | abrupt changes per walk | frames within window | share | frames within 1 | share |
|---|---|---:|---:|---:|---:|---:|---:|
| smooth | T100k | 108.0 | 2.7 | 22.0 | 0.204 | 2.7 | 0.025 |
| smooth | T250k | 108.0 | 2.7 | 26.3 | 0.244 | 2.7 | 0.025 |
| smooth | T500k | 108.0 | 2.3 | 16.7 | 0.154 | 2.3 | 0.022 |
| sudden_turns | T100k | 108.0 | 6.7 | 50.3 | 0.466 | 6.7 | 0.062 |
| sudden_turns | T250k | 108.0 | 5.7 | 46.0 | 0.426 | 5.7 | 0.052 |
| sudden_turns | T500k | 108.0 | 8.0 | 58.0 | 0.537 | 8.0 | 0.074 |
| stop_and_go | T100k | 108.0 | 9.0 | 66.7 | 0.617 | 9.0 | 0.083 |
| stop_and_go | T250k | 108.0 | 8.7 | 62.0 | 0.574 | 8.7 | 0.080 |
| stop_and_go | T500k | 108.0 | 7.7 | 64.7 | 0.599 | 7.7 | 0.071 |
| reversals | T100k | 108.0 | 4.7 | 37.3 | 0.346 | 4.7 | 0.043 |
| reversals | T250k | 108.0 | 4.7 | 32.3 | 0.299 | 4.7 | 0.043 |
| reversals | T500k | 108.0 | 3.3 | 29.3 | 0.272 | 3.3 | 0.031 |

## Walks left out for a non-binding budget

A walk left out at any speed is dropped from all speeds of its kind, so every speed compares the same walks. Walks dropped in all: 8: T100k_1|20280800|reversals, T100k_1|20280800|smooth, T100k_1|20280900|sudden_turns, T100k_3|20280800|reversals, T100k_3|20280900|reversals, T100k_3|20280900|stop_and_go, T250k_2|20280900|reversals, T250k_2|20281000|reversals.

| kind | tier | speed k | walks left out at this speed | names |
|---|---|---:|---:|---|
| smooth | T100k | 1 | 1 | T100k_1|20280800|smooth |
| smooth | T100k | 2 | 0 | - |
| smooth | T100k | 4 | 0 | - |
| smooth | T100k | 8 | 0 | - |
| smooth | T100k | 16 | 0 | - |
| smooth | T250k | 1 | 0 | - |
| smooth | T250k | 2 | 0 | - |
| smooth | T250k | 4 | 0 | - |
| smooth | T250k | 8 | 0 | - |
| smooth | T250k | 16 | 0 | - |
| smooth | T500k | 1 | 0 | - |
| smooth | T500k | 2 | 0 | - |
| smooth | T500k | 4 | 0 | - |
| smooth | T500k | 8 | 0 | - |
| smooth | T500k | 16 | 0 | - |
| sudden_turns | T100k | 1 | 0 | - |
| sudden_turns | T100k | 2 | 0 | - |
| sudden_turns | T100k | 4 | 1 | T100k_1|20280900|sudden_turns |
| sudden_turns | T100k | 8 | 0 | - |
| sudden_turns | T100k | 16 | 0 | - |
| sudden_turns | T250k | 1 | 0 | - |
| sudden_turns | T250k | 2 | 0 | - |
| sudden_turns | T250k | 4 | 0 | - |
| sudden_turns | T250k | 8 | 0 | - |
| sudden_turns | T250k | 16 | 0 | - |
| sudden_turns | T500k | 1 | 0 | - |
| sudden_turns | T500k | 2 | 0 | - |
| sudden_turns | T500k | 4 | 0 | - |
| sudden_turns | T500k | 8 | 0 | - |
| sudden_turns | T500k | 16 | 0 | - |
| stop_and_go | T100k | 1 | 1 | T100k_3|20280900|stop_and_go |
| stop_and_go | T100k | 2 | 0 | - |
| stop_and_go | T100k | 4 | 0 | - |
| stop_and_go | T100k | 8 | 0 | - |
| stop_and_go | T100k | 16 | 0 | - |
| stop_and_go | T250k | 1 | 0 | - |
| stop_and_go | T250k | 2 | 0 | - |
| stop_and_go | T250k | 4 | 0 | - |
| stop_and_go | T250k | 8 | 0 | - |
| stop_and_go | T250k | 16 | 0 | - |
| stop_and_go | T500k | 1 | 0 | - |
| stop_and_go | T500k | 2 | 0 | - |
| stop_and_go | T500k | 4 | 0 | - |
| stop_and_go | T500k | 8 | 0 | - |
| stop_and_go | T500k | 16 | 0 | - |
| reversals | T100k | 1 | 2 | T100k_3|20280800|reversals, T100k_3|20280900|reversals |
| reversals | T100k | 2 | 2 | T100k_3|20280800|reversals, T100k_3|20280900|reversals |
| reversals | T100k | 4 | 0 | - |
| reversals | T100k | 8 | 1 | T100k_1|20280800|reversals |
| reversals | T100k | 16 | 0 | - |
| reversals | T250k | 1 | 2 | T250k_2|20280900|reversals, T250k_2|20281000|reversals |
| reversals | T250k | 2 | 0 | - |
| reversals | T250k | 4 | 2 | T250k_2|20280900|reversals, T250k_2|20281000|reversals |
| reversals | T250k | 8 | 0 | - |
| reversals | T250k | 16 | 0 | - |
| reversals | T500k | 1 | 0 | - |
| reversals | T500k | 2 | 0 | - |
| reversals | T500k | 4 | 0 | - |
| reversals | T500k | 8 | 0 | - |
| reversals | T500k | 16 | 0 | - |

## Motion kind: smooth

### Guess error and the gate (median over meshes; views from the first scored view)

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

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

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

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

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

## Motion kind: sudden_turns

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 13.486 | 13.662 | 3.881 | 11.903 | 6.382 | 0.303 |
| T100k | 2 | 6.806 | 5.936 | 1.652 | 5.103 | 1.597 | 0.582 |
| T100k | 4 | 3.419 | 1.620 | 0.881 | 2.509 | 0.448 | 0.874 |
| T100k | 8 | 1.718 | 1.042 | 0.415 | 1.228 | 0.258 | 0.995 |
| T100k | 16 | 0.862 | 0.677 | 0.211 | 0.625 | 0.159 | 1.000 |
| T250k | 1 | 13.903 | 20.671 | 3.611 | 10.193 | 7.931 | 0.264 |
| T250k | 2 | 6.920 | 7.521 | 1.629 | 4.856 | 2.028 | 0.588 |
| T250k | 4 | 3.403 | 4.526 | 0.877 | 2.416 | 1.130 | 0.888 |
| T250k | 8 | 1.698 | 2.147 | 0.431 | 1.238 | 0.435 | 0.995 |
| T250k | 16 | 0.859 | 0.671 | 0.216 | 0.615 | 0.165 | 1.000 |
| T500k | 1 | 14.042 | 8.126 | 3.541 | 11.678 | 3.262 | 0.305 |
| T500k | 2 | 6.901 | 8.670 | 1.718 | 4.737 | 2.568 | 0.573 |
| T500k | 4 | 3.399 | 4.027 | 0.835 | 2.481 | 1.024 | 0.888 |
| T500k | 8 | 1.704 | 2.920 | 0.394 | 1.166 | 0.618 | 0.995 |
| T500k | 16 | 0.856 | 0.724 | 0.207 | 0.591 | 0.163 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.373 | 0.851 | 1.140 | 0.912 | 1.003 | 0.104 | 18.72 | 16.88 | 0.098 |
| T100k | 2 | 1.127 | 0.490 | 1.097 | 0.675 | 0.989 | 0.020 | 9.92 | 6.64 | 0.331 |
| T100k | 4 | 1.087 | 0.564 | 1.100 | 0.614 | 1.001 | 0.320 | 5.08 | 2.20 | 0.568 |
| T100k | 8 | 1.109 | 0.707 | 1.109 | 0.707 | 0.992 | 0.495 | 2.76 | 1.16 | 0.579 |
| T100k | 16 | 1.052 | 0.828 | 1.052 | 0.828 | 1.000 | 0.724 | 1.58 | 0.60 | 0.622 |
| T250k | 1 | 1.357 | 0.720 | 1.095 | 0.893 | 1.001 | 0.000 | 21.36 | 19.08 | 0.107 |
| T250k | 2 | 1.253 | 0.581 | 1.167 | 0.731 | 0.997 | 0.000 | 13.14 | 9.61 | 0.269 |
| T250k | 4 | 1.125 | 0.367 | 1.132 | 0.438 | 1.003 | 0.000 | 7.23 | 3.17 | 0.562 |
| T250k | 8 | 1.091 | 0.342 | 1.091 | 0.343 | 0.996 | 0.006 | 3.99 | 1.36 | 0.661 |
| T250k | 16 | 1.164 | 0.426 | 1.164 | 0.426 | 0.996 | 0.007 | 1.81 | 0.76 | 0.578 |
| T500k | 1 | 1.456 | 0.706 | 1.191 | 0.938 | 1.001 | 0.000 | 19.57 | 18.37 | 0.062 |
| T500k | 2 | 1.188 | 0.436 | 1.112 | 0.676 | 0.996 | 0.000 | 12.09 | 8.18 | 0.324 |
| T500k | 4 | 1.185 | 0.491 | 1.174 | 0.542 | 1.001 | 0.000 | 6.24 | 3.38 | 0.458 |
| T500k | 8 | 1.098 | 0.280 | 1.097 | 0.281 | 1.000 | 0.000 | 3.43 | 0.96 | 0.719 |
| T500k | 16 | 1.127 | 0.327 | 1.127 | 0.327 | 1.000 | 0.000 | 1.54 | 0.50 | 0.673 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 96.38 | 60.59 | 35.78 | 290.07 |
| T100k | 1 | oracle | 96.66 | 6.29 | 90.36 | 290.07 |
| T100k | 1 | guess | 132.28 | 51.56 | 80.72 | 290.07 |
| T100k | 1 | gated_guess | 109.88 | 55.26 | 54.62 | 290.07 |
| T100k | 2 | feedback | 87.27 | 52.65 | 34.62 | 520.01 |
| T100k | 2 | oracle | 86.30 | 1.05 | 85.25 | 520.01 |
| T100k | 2 | guess | 98.38 | 25.80 | 72.58 | 520.01 |
| T100k | 2 | gated_guess | 95.74 | 35.56 | 60.18 | 520.01 |
| T100k | 4 | feedback | 95.29 | 65.57 | 29.73 | 877.75 |
| T100k | 4 | oracle | 95.34 | 20.97 | 74.37 | 877.75 |
| T100k | 4 | guess | 103.56 | 36.97 | 66.59 | 877.75 |
| T100k | 4 | gated_guess | 104.84 | 40.25 | 64.59 | 877.75 |
| T100k | 8 | feedback | 142.04 | 106.49 | 35.55 | 1945.42 |
| T100k | 8 | oracle | 140.84 | 52.71 | 88.14 | 1945.42 |
| T100k | 8 | guess | 157.58 | 75.32 | 82.26 | 1945.42 |
| T100k | 8 | gated_guess | 157.58 | 75.33 | 82.25 | 1945.42 |
| T100k | 16 | feedback | 273.94 | 232.29 | 41.65 | 4071.85 |
| T100k | 16 | oracle | 273.84 | 168.10 | 105.74 | 4071.85 |
| T100k | 16 | guess | 288.19 | 192.39 | 95.80 | 4071.85 |
| T100k | 16 | gated_guess | 288.19 | 192.39 | 95.80 | 4071.85 |
| T250k | 1 | feedback | 191.67 | 121.18 | 70.49 | 567.21 |
| T250k | 1 | oracle | 191.77 | 0.00 | 191.77 | 567.21 |
| T250k | 1 | guess | 260.13 | 87.29 | 172.83 | 567.21 |
| T250k | 1 | gated_guess | 209.92 | 108.22 | 101.69 | 567.21 |
| T250k | 2 | feedback | 228.78 | 139.62 | 89.15 | 1062.68 |
| T250k | 2 | oracle | 228.07 | 0.00 | 228.07 | 1062.68 |
| T250k | 2 | guess | 286.68 | 81.10 | 205.58 | 1062.68 |
| T250k | 2 | gated_guess | 266.88 | 102.09 | 164.79 | 1062.68 |
| T250k | 4 | feedback | 278.31 | 163.91 | 114.40 | 2267.70 |
| T250k | 4 | oracle | 279.11 | 0.00 | 279.11 | 2267.70 |
| T250k | 4 | guess | 313.14 | 60.23 | 252.91 | 2267.70 |
| T250k | 4 | gated_guess | 314.91 | 71.84 | 243.06 | 2267.70 |
| T250k | 8 | feedback | 317.02 | 186.22 | 130.80 | 4635.96 |
| T250k | 8 | oracle | 315.91 | 1.05 | 314.86 | 4635.96 |
| T250k | 8 | guess | 345.87 | 63.70 | 282.17 | 4635.96 |
| T250k | 8 | gated_guess | 345.74 | 63.90 | 281.84 | 4635.96 |
| T250k | 16 | feedback | 250.49 | 150.49 | 100.00 | 8242.46 |
| T250k | 16 | oracle | 249.37 | 1.05 | 248.32 | 8242.46 |
| T250k | 16 | guess | 291.45 | 64.08 | 227.37 | 8242.46 |
| T250k | 16 | gated_guess | 291.45 | 64.08 | 227.37 | 8242.46 |
| T500k | 1 | feedback | 293.30 | 199.93 | 93.38 | 1021.45 |
| T500k | 1 | oracle | 293.50 | 0.00 | 293.50 | 1021.45 |
| T500k | 1 | guess | 426.93 | 141.16 | 285.76 | 1021.45 |
| T500k | 1 | gated_guess | 349.25 | 187.63 | 161.62 | 1021.45 |
| T500k | 2 | feedback | 461.50 | 294.63 | 166.87 | 2437.02 |
| T500k | 2 | oracle | 459.75 | 0.00 | 459.75 | 2437.02 |
| T500k | 2 | guess | 548.43 | 128.53 | 419.90 | 2437.02 |
| T500k | 2 | gated_guess | 513.18 | 199.29 | 313.88 | 2437.02 |
| T500k | 4 | feedback | 442.64 | 276.55 | 166.10 | 4431.46 |
| T500k | 4 | oracle | 442.99 | 0.00 | 442.99 | 4431.46 |
| T500k | 4 | guess | 524.35 | 135.81 | 388.54 | 4431.46 |
| T500k | 4 | gated_guess | 519.75 | 149.82 | 369.93 | 4431.46 |
| T500k | 8 | feedback | 539.63 | 318.21 | 221.42 | 9286.66 |
| T500k | 8 | oracle | 539.44 | 0.00 | 539.44 | 9286.66 |
| T500k | 8 | guess | 592.35 | 89.01 | 503.34 | 9286.66 |
| T500k | 8 | gated_guess | 592.20 | 89.41 | 502.79 | 9286.66 |
| T500k | 16 | feedback | 427.07 | 257.00 | 170.07 | 16703.94 |
| T500k | 16 | oracle | 427.04 | 0.00 | 427.04 | 16703.94 |
| T500k | 16 | guess | 481.39 | 84.03 | 397.35 | 16703.94 |
| T500k | 16 | gated_guess | 481.39 | 84.03 | 397.35 | 16703.94 |

## Motion kind: stop_and_go

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 12.563 | 11.173 | 3.171 | 11.723 | 4.462 | 0.392 |
| T100k | 2 | 6.440 | 6.119 | 1.364 | 5.188 | 1.873 | 0.642 |
| T100k | 4 | 3.140 | 3.552 | 0.619 | 2.507 | 0.868 | 0.898 |
| T100k | 8 | 1.595 | 1.224 | 0.287 | 1.158 | 0.247 | 0.997 |
| T100k | 16 | 0.793 | 0.448 | 0.155 | 0.562 | 0.115 | 1.000 |
| T250k | 1 | 13.260 | 8.633 | 2.791 | 12.764 | 4.080 | 0.403 |
| T250k | 2 | 6.407 | 3.020 | 1.267 | 4.851 | 0.928 | 0.653 |
| T250k | 4 | 3.275 | 3.700 | 0.653 | 2.586 | 0.911 | 0.897 |
| T250k | 8 | 1.614 | 1.044 | 0.306 | 1.240 | 0.259 | 0.998 |
| T250k | 16 | 0.806 | 0.511 | 0.158 | 0.596 | 0.116 | 1.000 |
| T500k | 1 | 13.063 | 12.838 | 2.717 | 12.520 | 5.143 | 0.415 |
| T500k | 2 | 6.282 | 5.163 | 1.264 | 5.164 | 1.219 | 0.628 |
| T500k | 4 | 3.121 | 2.579 | 0.660 | 2.491 | 0.532 | 0.893 |
| T500k | 8 | 1.571 | 1.037 | 0.343 | 1.163 | 0.238 | 0.995 |
| T500k | 16 | 0.793 | 0.393 | 0.154 | 0.586 | 0.085 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.328 | 0.770 | 1.110 | 0.945 | 1.005 | 0.138 | 14.09 | 13.19 | 0.064 |
| T100k | 2 | 1.219 | 0.713 | 1.136 | 0.793 | 1.001 | 0.160 | 8.70 | 6.55 | 0.246 |
| T100k | 4 | 1.142 | 0.500 | 1.123 | 0.527 | 1.000 | 0.099 | 5.36 | 2.55 | 0.525 |
| T100k | 8 | 1.085 | 0.548 | 1.085 | 0.548 | 1.000 | 0.349 | 2.01 | 0.61 | 0.694 |
| T100k | 16 | 1.078 | 0.729 | 1.078 | 0.729 | 1.000 | 0.586 | 1.29 | 0.45 | 0.655 |
| T250k | 1 | 1.353 | 0.768 | 1.128 | 0.912 | 1.005 | 0.000 | 18.42 | 16.79 | 0.088 |
| T250k | 2 | 1.189 | 0.477 | 1.101 | 0.641 | 0.994 | 0.000 | 10.01 | 6.42 | 0.359 |
| T250k | 4 | 1.097 | 0.312 | 1.093 | 0.368 | 1.002 | 0.000 | 5.93 | 2.18 | 0.632 |
| T250k | 8 | 1.115 | 0.318 | 1.115 | 0.319 | 0.995 | 0.009 | 2.77 | 0.87 | 0.687 |
| T250k | 16 | 1.091 | 0.355 | 1.091 | 0.355 | 1.000 | 0.000 | 1.32 | 0.47 | 0.645 |
| T500k | 1 | 1.382 | 0.696 | 1.084 | 0.874 | 1.004 | 0.000 | 16.74 | 14.63 | 0.126 |
| T500k | 2 | 1.219 | 0.489 | 1.123 | 0.648 | 0.999 | 0.000 | 8.42 | 5.45 | 0.352 |
| T500k | 4 | 1.183 | 0.369 | 1.185 | 0.442 | 1.006 | 0.000 | 4.09 | 1.80 | 0.558 |
| T500k | 8 | 1.132 | 0.383 | 1.131 | 0.384 | 1.000 | 0.000 | 2.05 | 0.79 | 0.616 |
| T500k | 16 | 1.138 | 0.341 | 1.138 | 0.341 | 1.000 | 0.000 | 1.13 | 0.39 | 0.659 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 60.77 | 38.13 | 22.64 | 233.34 |
| T100k | 1 | oracle | 61.07 | 5.24 | 55.82 | 233.34 |
| T100k | 1 | guess | 80.72 | 29.37 | 51.35 | 233.34 |
| T100k | 1 | gated_guess | 67.44 | 36.02 | 31.42 | 233.34 |
| T100k | 2 | feedback | 83.83 | 52.54 | 31.29 | 507.81 |
| T100k | 2 | oracle | 83.92 | 8.39 | 75.53 | 507.81 |
| T100k | 2 | guess | 102.16 | 37.45 | 64.71 | 507.81 |
| T100k | 2 | gated_guess | 95.21 | 41.66 | 53.54 | 507.81 |
| T100k | 4 | feedback | 107.04 | 64.38 | 42.66 | 1082.23 |
| T100k | 4 | oracle | 106.98 | 6.36 | 100.62 | 1082.23 |
| T100k | 4 | guess | 122.18 | 32.19 | 89.99 | 1082.23 |
| T100k | 4 | gated_guess | 120.17 | 33.94 | 86.23 | 1082.23 |
| T100k | 8 | feedback | 85.68 | 57.10 | 28.58 | 1850.72 |
| T100k | 8 | oracle | 85.68 | 19.92 | 65.76 | 1850.72 |
| T100k | 8 | guess | 92.97 | 31.30 | 61.67 | 1850.72 |
| T100k | 8 | gated_guess | 92.97 | 31.30 | 61.67 | 1850.72 |
| T100k | 16 | feedback | 160.66 | 121.79 | 38.87 | 3901.86 |
| T100k | 16 | oracle | 160.58 | 71.37 | 89.22 | 3901.86 |
| T100k | 16 | guess | 173.15 | 88.75 | 84.40 | 3901.86 |
| T100k | 16 | gated_guess | 173.15 | 88.75 | 84.40 | 3901.86 |
| T250k | 1 | feedback | 141.32 | 87.51 | 53.81 | 475.19 |
| T250k | 1 | oracle | 142.02 | 0.00 | 142.02 | 475.19 |
| T250k | 1 | guess | 191.16 | 67.21 | 123.94 | 475.19 |
| T250k | 1 | gated_guess | 159.41 | 79.78 | 79.63 | 475.19 |
| T250k | 2 | feedback | 160.44 | 97.53 | 62.91 | 974.83 |
| T250k | 2 | oracle | 159.54 | 0.00 | 159.54 | 974.83 |
| T250k | 2 | guess | 190.72 | 46.56 | 144.16 | 974.83 |
| T250k | 2 | gated_guess | 176.67 | 62.57 | 114.10 | 974.83 |
| T250k | 4 | feedback | 221.83 | 128.95 | 92.89 | 2173.99 |
| T250k | 4 | oracle | 222.31 | 0.00 | 222.31 | 2173.99 |
| T250k | 4 | guess | 243.27 | 40.28 | 202.99 | 2173.99 |
| T250k | 4 | gated_guess | 242.38 | 47.49 | 194.89 | 2173.99 |
| T250k | 8 | feedback | 203.84 | 117.62 | 86.21 | 4209.79 |
| T250k | 8 | oracle | 202.79 | 1.05 | 201.74 | 4209.79 |
| T250k | 8 | guess | 227.25 | 37.45 | 189.80 | 4209.79 |
| T250k | 8 | gated_guess | 227.27 | 37.56 | 189.70 | 4209.79 |
| T250k | 16 | feedback | 188.07 | 107.54 | 80.54 | 8136.07 |
| T250k | 16 | oracle | 188.07 | 0.00 | 188.07 | 8136.07 |
| T250k | 16 | guess | 205.24 | 38.13 | 167.11 | 8136.07 |
| T250k | 16 | gated_guess | 205.24 | 38.13 | 167.11 | 8136.07 |
| T500k | 1 | feedback | 291.35 | 191.10 | 100.24 | 1141.28 |
| T500k | 1 | oracle | 292.38 | 0.00 | 292.38 | 1141.28 |
| T500k | 1 | guess | 402.56 | 133.05 | 269.51 | 1141.28 |
| T500k | 1 | gated_guess | 315.78 | 166.95 | 148.82 | 1141.28 |
| T500k | 2 | feedback | 263.16 | 162.04 | 101.12 | 1924.93 |
| T500k | 2 | oracle | 262.85 | 0.00 | 262.85 | 1924.93 |
| T500k | 2 | guess | 320.89 | 79.27 | 241.63 | 1924.93 |
| T500k | 2 | gated_guess | 295.60 | 104.96 | 190.64 | 1924.93 |
| T500k | 4 | feedback | 269.73 | 158.01 | 111.72 | 3866.62 |
| T500k | 4 | oracle | 271.25 | 0.00 | 271.25 | 3866.62 |
| T500k | 4 | guess | 319.03 | 58.38 | 260.65 | 3866.62 |
| T500k | 4 | gated_guess | 319.50 | 69.78 | 249.73 | 3866.62 |
| T500k | 8 | feedback | 264.08 | 151.26 | 112.82 | 7384.04 |
| T500k | 8 | oracle | 264.08 | 0.00 | 264.08 | 7384.04 |
| T500k | 8 | guess | 298.83 | 57.87 | 240.96 | 7384.04 |
| T500k | 8 | gated_guess | 298.56 | 58.08 | 240.48 | 7384.04 |
| T500k | 16 | feedback | 296.86 | 170.18 | 126.68 | 15085.71 |
| T500k | 16 | oracle | 296.88 | 0.00 | 296.88 | 15085.71 |
| T500k | 16 | guess | 337.92 | 58.08 | 279.84 | 15085.71 |
| T500k | 16 | gated_guess | 337.92 | 58.08 | 279.84 | 15085.71 |

## Motion kind: reversals

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 13.310 | 11.589 | 3.635 | 9.618 | 4.723 | 0.277 |
| T100k | 2 | 6.748 | 9.568 | 1.788 | 4.732 | 2.728 | 0.561 |
| T100k | 4 | 3.388 | 2.875 | 0.863 | 2.404 | 0.747 | 0.876 |
| T100k | 8 | 1.720 | 2.906 | 0.415 | 1.207 | 0.670 | 0.997 |
| T100k | 16 | 0.860 | 0.712 | 0.207 | 0.608 | 0.165 | 1.000 |
| T250k | 1 | 13.927 | 7.358 | 3.300 | 10.251 | 2.832 | 0.280 |
| T250k | 2 | 6.959 | 3.802 | 1.648 | 4.585 | 1.379 | 0.584 |
| T250k | 4 | 3.406 | 1.608 | 0.750 | 2.336 | 0.455 | 0.909 |
| T250k | 8 | 1.706 | 1.438 | 0.392 | 1.136 | 0.348 | 0.997 |
| T250k | 16 | 0.859 | 0.845 | 0.198 | 0.579 | 0.195 | 1.000 |
| T500k | 1 | 13.841 | 6.506 | 3.771 | 9.907 | 2.618 | 0.267 |
| T500k | 2 | 6.970 | 6.760 | 1.736 | 4.668 | 2.120 | 0.567 |
| T500k | 4 | 3.454 | 2.578 | 0.877 | 2.394 | 0.636 | 0.894 |
| T500k | 8 | 1.730 | 0.959 | 0.423 | 1.268 | 0.240 | 0.997 |
| T500k | 16 | 0.859 | 0.717 | 0.203 | 0.613 | 0.162 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.353 | 0.708 | 1.104 | 0.884 | 0.999 | 0.156 | 16.53 | 14.25 | 0.138 |
| T100k | 2 | 1.226 | 0.620 | 1.183 | 0.753 | 0.997 | 0.246 | 8.87 | 5.96 | 0.328 |
| T100k | 4 | 1.202 | 0.673 | 1.208 | 0.705 | 0.975 | 0.187 | 6.02 | 3.84 | 0.363 |
| T100k | 8 | 1.079 | 0.594 | 1.079 | 0.597 | 0.992 | 0.380 | 2.71 | 0.95 | 0.650 |
| T100k | 16 | 1.037 | 0.834 | 1.037 | 0.834 | 0.993 | 0.707 | 1.30 | 0.56 | 0.567 |
| T250k | 1 | 1.383 | 0.696 | 1.106 | 0.920 | 0.999 | 0.000 | 16.31 | 15.00 | 0.080 |
| T250k | 2 | 1.235 | 0.601 | 1.172 | 0.754 | 0.999 | 0.000 | 10.19 | 7.68 | 0.246 |
| T250k | 4 | 1.255 | 0.410 | 1.230 | 0.453 | 1.002 | 0.000 | 5.37 | 2.43 | 0.547 |
| T250k | 8 | 1.160 | 0.468 | 1.153 | 0.457 | 0.993 | 0.000 | 3.03 | 1.38 | 0.543 |
| T250k | 16 | 1.117 | 0.335 | 1.117 | 0.335 | 1.000 | 0.000 | 1.71 | 0.57 | 0.665 |
| T500k | 1 | 1.334 | 0.557 | 1.105 | 0.893 | 1.000 | 0.000 | 19.75 | 17.64 | 0.107 |
| T500k | 2 | 1.168 | 0.467 | 1.099 | 0.677 | 1.000 | 0.000 | 13.02 | 8.82 | 0.323 |
| T500k | 4 | 1.117 | 0.329 | 1.110 | 0.366 | 0.997 | 0.000 | 6.45 | 2.36 | 0.634 |
| T500k | 8 | 1.103 | 0.320 | 1.100 | 0.322 | 1.002 | 0.000 | 2.75 | 0.88 | 0.678 |
| T500k | 16 | 1.099 | 0.308 | 1.099 | 0.308 | 1.003 | 0.000 | 1.58 | 0.49 | 0.692 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 59.77 | 40.43 | 19.34 | 206.54 |
| T100k | 1 | oracle | 59.74 | 6.29 | 53.44 | 206.54 |
| T100k | 1 | guess | 80.85 | 28.62 | 52.23 | 206.54 |
| T100k | 1 | gated_guess | 66.01 | 35.73 | 30.28 | 206.54 |
| T100k | 2 | feedback | 83.11 | 55.38 | 27.73 | 470.75 |
| T100k | 2 | oracle | 82.88 | 13.63 | 69.25 | 470.75 |
| T100k | 2 | guess | 101.86 | 34.36 | 67.50 | 470.75 |
| T100k | 2 | gated_guess | 98.29 | 41.70 | 56.59 | 470.75 |
| T100k | 4 | feedback | 87.17 | 56.55 | 30.62 | 763.36 |
| T100k | 4 | oracle | 84.97 | 10.58 | 74.39 | 763.36 |
| T100k | 4 | guess | 104.80 | 38.06 | 66.74 | 763.36 |
| T100k | 4 | gated_guess | 105.29 | 39.86 | 65.43 | 763.36 |
| T100k | 8 | feedback | 119.17 | 81.48 | 37.70 | 1865.12 |
| T100k | 8 | oracle | 118.24 | 30.97 | 87.27 | 1865.12 |
| T100k | 8 | guess | 128.59 | 48.37 | 80.23 | 1865.12 |
| T100k | 8 | gated_guess | 128.54 | 48.63 | 79.91 | 1865.12 |
| T100k | 16 | feedback | 165.63 | 136.74 | 28.89 | 3086.49 |
| T100k | 16 | oracle | 164.55 | 96.65 | 67.90 | 3086.49 |
| T100k | 16 | guess | 171.81 | 114.03 | 57.79 | 3086.49 |
| T100k | 16 | gated_guess | 171.81 | 114.03 | 57.79 | 3086.49 |
| T250k | 1 | feedback | 83.67 | 54.62 | 29.05 | 334.99 |
| T250k | 1 | oracle | 83.58 | 0.00 | 83.58 | 334.99 |
| T250k | 1 | guess | 115.74 | 37.99 | 77.74 | 334.99 |
| T250k | 1 | gated_guess | 92.57 | 50.25 | 42.32 | 334.99 |
| T250k | 2 | feedback | 115.49 | 73.88 | 41.62 | 724.63 |
| T250k | 2 | oracle | 115.33 | 0.00 | 115.33 | 724.63 |
| T250k | 2 | guess | 142.59 | 44.40 | 98.19 | 724.63 |
| T250k | 2 | gated_guess | 135.37 | 55.67 | 79.69 | 724.63 |
| T250k | 4 | feedback | 126.72 | 79.43 | 47.29 | 1479.20 |
| T250k | 4 | oracle | 126.99 | 0.00 | 126.99 | 1479.20 |
| T250k | 4 | guess | 159.07 | 32.54 | 126.53 | 1479.20 |
| T250k | 4 | gated_guess | 155.87 | 36.00 | 119.87 | 1479.20 |
| T250k | 8 | feedback | 145.67 | 89.96 | 55.71 | 2968.30 |
| T250k | 8 | oracle | 144.66 | 0.00 | 144.66 | 2968.30 |
| T250k | 8 | guess | 169.02 | 42.13 | 126.89 | 2968.30 |
| T250k | 8 | gated_guess | 167.92 | 41.10 | 126.82 | 2968.30 |
| T250k | 16 | feedback | 196.34 | 116.81 | 79.54 | 6814.09 |
| T250k | 16 | oracle | 196.29 | 0.00 | 196.29 | 6814.09 |
| T250k | 16 | guess | 219.31 | 39.18 | 180.13 | 6814.09 |
| T250k | 16 | gated_guess | 219.31 | 39.18 | 180.13 | 6814.09 |
| T500k | 1 | feedback | 304.65 | 207.22 | 97.42 | 1049.01 |
| T500k | 1 | oracle | 304.53 | 0.00 | 304.53 | 1049.01 |
| T500k | 1 | guess | 406.37 | 115.46 | 290.92 | 1049.01 |
| T500k | 1 | gated_guess | 336.53 | 185.02 | 151.51 | 1049.01 |
| T500k | 2 | feedback | 504.48 | 319.24 | 185.24 | 2451.35 |
| T500k | 2 | oracle | 504.50 | 0.00 | 504.50 | 2451.35 |
| T500k | 2 | guess | 589.30 | 149.19 | 440.11 | 2451.35 |
| T500k | 2 | gated_guess | 554.26 | 216.27 | 337.99 | 2451.35 |
| T500k | 4 | feedback | 494.34 | 293.93 | 200.41 | 4560.35 |
| T500k | 4 | oracle | 492.64 | 0.00 | 492.64 | 4560.35 |
| T500k | 4 | guess | 552.21 | 96.62 | 455.59 | 4560.35 |
| T500k | 4 | gated_guess | 548.93 | 107.53 | 441.40 | 4560.35 |
| T500k | 8 | feedback | 365.08 | 217.94 | 147.14 | 7929.93 |
| T500k | 8 | oracle | 365.74 | 0.00 | 365.74 | 7929.93 |
| T500k | 8 | guess | 402.50 | 69.83 | 332.67 | 7929.93 |
| T500k | 8 | gated_guess | 401.53 | 70.12 | 331.41 | 7929.93 |
| T500k | 16 | feedback | 484.05 | 282.15 | 201.90 | 17906.84 |
| T500k | 16 | oracle | 485.28 | 0.00 | 485.28 | 17906.84 |
| T500k | 16 | guess | 531.84 | 86.85 | 444.99 | 17906.84 |
| T500k | 16 | gated_guess | 531.77 | 86.87 | 444.91 | 17906.84 |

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
- labels: 41.2 s
- count: 236.2 s

## What this does not say

- Bytes, stalls and recorded per-view times only. No frame time is measured (the timed step is not built).
- How the walks are made: smooth is idea 113's coarse walk (split_camera_path), with its speeds 2 to 16 as Catmull-Rom curves through the coarse poses. The abrupt kinds are seeded walks built at each speed's fine step: between changes they move like the smooth kind (the same step law, divided by k); an abrupt change is one sharp corner at its fine frame, not smoothed by a curve.
- The velocity guess is one step ahead with constant velocity; no learned model is in this count.
- The gate threshold (2 degrees) is a stand-in choice fixed before the count, not tuned.
- The oracle is idea 187's oracle rule (true need, the same greedy step and budget), not an optimal plan, so a gap can be negative.
- The abrupt kinds are synthetic, not recorded camera motion.
- A valid count is never a win.
