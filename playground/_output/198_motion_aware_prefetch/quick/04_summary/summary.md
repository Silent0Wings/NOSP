# 198_motion_aware_prefetch - untimed count, step 1 (quick run)

gate: idea 198, motion-aware texture prefetch (plan_198), step 1: the untimed count. Validity of the count, for every run (one per mesh, texture seed, motion kind and walk speed): every pinned file matches its pin. PASS means only that the count is valid, never that an arm is ahead. Scope: the scoring walks are new camera path seeds (kind_seed_bases plus the mesh index; never read by ideas 113, 187, 192, 195, 196 or 206). Four motion kinds: smooth (the first run's walk), sudden turns, stop and go, reversals (abrupt, added 2026-11-27). Each walk has five speeds (k = 1, 2, 4, 8, 16). The arms are feedback, the oracle (idea 187's rule on the true need), a constant-velocity guess, and the gated guess (the guess only where the guess for the previous view was within 2 degrees, else feedback). No model is used. The verdict line is reported beside the gate, not in it: per motion kind, GO to step 2 only when, in every size tier, pooled over the five speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes at upload bytes at most 1.0 times feedback's; otherwise NO second step.

MEASUREMENT ONLY, plan_198 step 1 (the untimed count): a velocity guess and its gate against feedback and the oracle, on new camera path seeds, at five speeds and four motion kinds (smooth; sudden turns, stop and go and reversals added 2026-11-27 after the first full run). PASS means the count is valid, never that an arm is ahead.

## Verdict lines, per motion kind

Rule (config count_rule), applied to each motion kind on its own: in every tier, pooled over the speeds, the gated guess's gap to the oracle is at least 2 % of the needed bytes, and its upload bytes are at most 1 times feedback's. Each kind gets its own line; there is no single line across kinds. A kind with no walks in some tier is NO.

- smooth: gap 0.9 % (smallest tier T100k, uploads 1.08 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k; uploads above 1 times feedback's in T100k)
- sudden_turns: gap 2.1 % (smallest tier T100k, uploads 1.16 times feedback's), rule asks 2 %: second step no (fails: uploads above 1 times feedback's in T100k)
- stop_and_go: gap 1.5 % (smallest tier T100k, uploads 1.09 times feedback's), rule asks 2 %: second step no (fails: gap below 2 % in T100k; uploads above 1 times feedback's in T100k)
- reversals: gap 2.2 % (smallest tier T100k, uploads 1.18 times feedback's), rule asks 2 %: second step no (fails: uploads above 1 times feedback's in T100k)

## The rule per tier, pooled over the speeds

| kind | tier | pooled gap to oracle (% of needed bytes) | pooled upload / feedback | pass |
|---|---|---:|---:|---|
| smooth | T100k | 0.92 | 1.083 | no |
| sudden_turns | T100k | 2.14 | 1.164 | no |
| stop_and_go | T100k | 1.54 | 1.092 | no |
| reversals | T100k | 2.19 | 1.179 | no |

## The rule per speed (the same test at one speed, for the reader; the pooled rule above decides)

| kind | tier | speed k | gap to oracle (% of needed) | upload / feedback | passes at this speed |
|---|---|---:|---:|---:|---|
| smooth | T100k | 1 | 12.47 | 1.141 | no |
| smooth | T100k | 2 | 4.53 | 1.342 | no |
| smooth | T100k | 4 | 1.35 | 1.019 | no |
| smooth | T100k | 8 | 0.21 | 0.999 | no |
| smooth | T100k | 16 | 0.02 | 1.001 | no |
| sudden_turns | T100k | 1 | 16.45 | 1.079 | no |
| sudden_turns | T100k | 2 | 7.26 | 0.952 | yes |
| sudden_turns | T100k | 4 | 1.22 | 1.452 | no |
| sudden_turns | T100k | 8 | 1.25 | 1.290 | no |
| sudden_turns | T100k | 16 | 0.98 | 1.195 | no |
| stop_and_go | T100k | 1 | 15.71 | 1.060 | no |
| stop_and_go | T100k | 2 | 8.24 | 1.066 | no |
| stop_and_go | T100k | 4 | 1.18 | 1.126 | no |
| stop_and_go | T100k | 8 | 0.44 | 1.071 | no |
| stop_and_go | T100k | 16 | 0.31 | 1.127 | no |
| reversals | T100k | 1 | 17.25 | 1.161 | no |
| reversals | T100k | 2 | 8.20 | 1.192 | no |
| reversals | T100k | 4 | 3.92 | 1.377 | no |
| reversals | T100k | 8 | 0.96 | 1.091 | no |
| reversals | T100k | 16 | 0.44 | 1.102 | no |

## How much of each walk is abrupt (coarse walk, speed 1)

Window 10: frame v is counted when some abrupt change e (scheduled turns, reversals, stop starts and restarts, and every shell switch, for every kind including smooth) satisfies 0 <= v - e < 10. Window 1 is the event frames themselves: the frames where the one-step guess is most likely wrong. Means over the meshes and texture seeds.

| kind | tier | frames per walk | abrupt changes per walk | frames within window | share | frames within 1 | share |
|---|---|---:|---:|---:|---:|---:|---:|
| smooth | T100k | 108.0 | 2.0 | 20.0 | 0.185 | 2.0 | 0.019 |
| sudden_turns | T100k | 108.0 | 7.0 | 51.0 | 0.472 | 7.0 | 0.065 |
| stop_and_go | T100k | 108.0 | 9.0 | 69.0 | 0.639 | 9.0 | 0.083 |
| reversals | T100k | 108.0 | 7.0 | 51.0 | 0.472 | 7.0 | 0.065 |

## Walks left out for a non-binding budget

A walk left out at any speed is dropped from all speeds of its kind, so every speed compares the same walks. Walks dropped in all: 0.

| kind | tier | speed k | walks left out at this speed | names |
|---|---|---:|---:|---|
| smooth | T100k | 1 | 0 | - |
| smooth | T100k | 2 | 0 | - |
| smooth | T100k | 4 | 0 | - |
| smooth | T100k | 8 | 0 | - |
| smooth | T100k | 16 | 0 | - |
| sudden_turns | T100k | 1 | 0 | - |
| sudden_turns | T100k | 2 | 0 | - |
| sudden_turns | T100k | 4 | 0 | - |
| sudden_turns | T100k | 8 | 0 | - |
| sudden_turns | T100k | 16 | 0 | - |
| stop_and_go | T100k | 1 | 0 | - |
| stop_and_go | T100k | 2 | 0 | - |
| stop_and_go | T100k | 4 | 0 | - |
| stop_and_go | T100k | 8 | 0 | - |
| stop_and_go | T100k | 16 | 0 | - |
| reversals | T100k | 1 | 0 | - |
| reversals | T100k | 2 | 0 | - |
| reversals | T100k | 4 | 0 | - |
| reversals | T100k | 8 | 0 | - |
| reversals | T100k | 16 | 0 | - |

## Motion kind: smooth

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 4.466 | 2.316 | 1.735 | 7.599 | 1.133 | 0.575 |
| T100k | 2 | 2.260 | 1.386 | 0.378 | 2.433 | 0.469 | 0.939 |
| T100k | 4 | 1.119 | 0.666 | 0.114 | 0.715 | 0.119 | 0.998 |
| T100k | 8 | 0.564 | 0.339 | 0.029 | 0.176 | 0.033 | 1.000 |
| T100k | 16 | 0.283 | 0.170 | 0.007 | 0.044 | 0.009 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.469 | 0.821 | 1.141 | 0.918 | 1.002 | 0.000 | 13.58 | 12.47 | 0.082 |
| T100k | 2 | 1.340 | 0.561 | 1.342 | 0.599 | 1.000 | 0.000 | 7.55 | 4.53 | 0.401 |
| T100k | 4 | 1.019 | 0.287 | 1.019 | 0.287 | 1.000 | 0.000 | 4.70 | 1.35 | 0.713 |
| T100k | 8 | 0.999 | 0.083 | 0.999 | 0.083 | 0.999 | 0.000 | 2.48 | 0.21 | 0.917 |
| T100k | 16 | 1.001 | 0.016 | 1.001 | 0.016 | 1.000 | 0.000 | 1.25 | 0.02 | 0.984 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 7.41 | 4.19 | 3.22 | 30.85 |
| T100k | 1 | oracle | 7.43 | 0.00 | 7.43 | 30.85 |
| T100k | 1 | guess | 10.89 | 3.44 | 7.45 | 30.85 |
| T100k | 1 | gated_guess | 8.46 | 3.85 | 4.62 | 30.85 |
| T100k | 2 | feedback | 8.22 | 4.70 | 3.51 | 62.27 |
| T100k | 2 | oracle | 8.22 | 0.00 | 8.22 | 62.27 |
| T100k | 2 | guess | 11.01 | 2.64 | 8.37 | 62.27 |
| T100k | 2 | gated_guess | 11.03 | 2.82 | 8.21 | 62.27 |
| T100k | 4 | feedback | 10.55 | 5.93 | 4.62 | 126.22 |
| T100k | 4 | oracle | 10.55 | 0.00 | 10.55 | 126.22 |
| T100k | 4 | guess | 10.75 | 1.70 | 9.05 | 126.22 |
| T100k | 4 | gated_guess | 10.75 | 1.70 | 9.05 | 126.22 |
| T100k | 8 | feedback | 11.30 | 6.29 | 5.01 | 253.64 |
| T100k | 8 | oracle | 11.29 | 0.00 | 11.29 | 253.64 |
| T100k | 8 | guess | 11.29 | 0.52 | 10.76 | 253.64 |
| T100k | 8 | gated_guess | 11.29 | 0.52 | 10.76 | 253.64 |
| T100k | 16 | feedback | 11.40 | 6.31 | 5.09 | 506.34 |
| T100k | 16 | oracle | 11.40 | 0.00 | 11.40 | 506.34 |
| T100k | 16 | guess | 11.41 | 0.10 | 11.31 | 506.34 |
| T100k | 16 | gated_guess | 11.41 | 0.10 | 11.31 | 506.34 |

## Motion kind: sudden_turns

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 13.629 | 13.662 | 3.881 | 11.213 | 6.382 | 0.292 |
| T100k | 2 | 6.806 | 5.936 | 1.652 | 5.141 | 1.597 | 0.587 |
| T100k | 4 | 3.399 | 1.620 | 0.881 | 2.509 | 0.448 | 0.864 |
| T100k | 8 | 1.716 | 1.189 | 0.413 | 1.248 | 0.292 | 0.995 |
| T100k | 16 | 0.861 | 0.677 | 0.212 | 0.630 | 0.159 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.622 | 0.809 | 1.079 | 0.944 | 1.004 | 0.123 | 17.58 | 16.45 | 0.064 |
| T100k | 2 | 1.013 | 0.160 | 0.952 | 0.689 | 1.000 | 0.000 | 10.54 | 7.26 | 0.311 |
| T100k | 4 | 1.434 | 0.234 | 1.452 | 0.299 | 0.998 | 0.000 | 4.09 | 1.22 | 0.701 |
| T100k | 8 | 1.290 | 0.550 | 1.290 | 0.550 | 1.000 | 0.000 | 2.26 | 1.25 | 0.450 |
| T100k | 16 | 1.195 | 0.612 | 1.195 | 0.612 | 1.000 | 0.000 | 1.59 | 0.98 | 0.388 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 13.11 | 8.49 | 4.62 | 42.34 |
| T100k | 1 | oracle | 13.16 | 1.05 | 12.11 | 42.34 |
| T100k | 1 | guess | 21.27 | 6.87 | 14.40 | 42.34 |
| T100k | 1 | gated_guess | 14.14 | 8.02 | 6.13 | 42.34 |
| T100k | 2 | feedback | 12.03 | 6.90 | 5.13 | 65.46 |
| T100k | 2 | oracle | 12.03 | 0.00 | 12.03 | 65.46 |
| T100k | 2 | guess | 12.18 | 1.10 | 11.08 | 65.46 |
| T100k | 2 | gated_guess | 11.45 | 4.75 | 6.70 | 65.46 |
| T100k | 4 | feedback | 7.30 | 4.49 | 2.81 | 109.84 |
| T100k | 4 | oracle | 7.28 | 0.00 | 7.28 | 109.84 |
| T100k | 4 | guess | 10.47 | 1.05 | 9.42 | 109.84 |
| T100k | 4 | gated_guess | 10.60 | 1.34 | 9.26 | 109.84 |
| T100k | 8 | feedback | 9.14 | 5.69 | 3.45 | 251.34 |
| T100k | 8 | oracle | 9.14 | 0.00 | 9.14 | 251.34 |
| T100k | 8 | guess | 11.79 | 3.13 | 8.66 | 251.34 |
| T100k | 8 | gated_guess | 11.79 | 3.13 | 8.66 | 251.34 |
| T100k | 16 | feedback | 13.45 | 8.36 | 5.09 | 524.29 |
| T100k | 16 | oracle | 13.45 | 0.00 | 13.45 | 524.29 |
| T100k | 16 | guess | 16.07 | 5.11 | 10.96 | 524.29 |
| T100k | 16 | gated_guess | 16.07 | 5.11 | 10.96 | 524.29 |

## Motion kind: stop_and_go

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 12.205 | 6.942 | 3.171 | 10.683 | 3.764 | 0.358 |
| T100k | 2 | 6.246 | 6.152 | 1.364 | 4.796 | 2.085 | 0.638 |
| T100k | 4 | 3.140 | 3.670 | 0.619 | 2.333 | 0.868 | 0.902 |
| T100k | 8 | 1.579 | 1.224 | 0.302 | 1.158 | 0.247 | 0.995 |
| T100k | 16 | 0.799 | 0.811 | 0.159 | 0.587 | 0.178 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.267 | 0.908 | 1.060 | 0.957 | 1.000 | 0.000 | 16.42 | 15.71 | 0.043 |
| T100k | 2 | 1.151 | 0.907 | 1.066 | 0.869 | 1.000 | 0.000 | 9.49 | 8.24 | 0.131 |
| T100k | 4 | 1.157 | 0.463 | 1.126 | 0.448 | 1.000 | 0.215 | 3.98 | 1.18 | 0.703 |
| T100k | 8 | 1.071 | 0.505 | 1.071 | 0.505 | 1.000 | 0.332 | 1.68 | 0.44 | 0.740 |
| T100k | 16 | 1.127 | 0.300 | 1.127 | 0.300 | 1.000 | 0.000 | 1.02 | 0.31 | 0.700 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 10.11 | 6.05 | 4.06 | 36.82 |
| T100k | 1 | oracle | 10.11 | 0.00 | 10.11 | 36.82 |
| T100k | 1 | guess | 12.81 | 5.49 | 7.32 | 36.82 |
| T100k | 1 | gated_guess | 10.72 | 5.78 | 4.93 | 36.82 |
| T100k | 2 | feedback | 14.09 | 8.36 | 5.73 | 88.14 |
| T100k | 2 | oracle | 14.09 | 0.00 | 14.09 | 88.14 |
| T100k | 2 | guess | 16.22 | 7.59 | 8.63 | 88.14 |
| T100k | 2 | gated_guess | 15.02 | 7.26 | 7.76 | 88.14 |
| T100k | 4 | feedback | 14.45 | 9.76 | 4.68 | 192.63 |
| T100k | 4 | oracle | 14.45 | 2.10 | 12.35 | 192.63 |
| T100k | 4 | guess | 16.72 | 4.52 | 12.20 | 192.63 |
| T100k | 4 | gated_guess | 16.27 | 4.37 | 11.90 | 192.63 |
| T100k | 8 | feedback | 9.27 | 6.32 | 2.95 | 251.32 |
| T100k | 8 | oracle | 9.27 | 2.10 | 7.17 | 251.32 |
| T100k | 8 | guess | 9.93 | 3.19 | 6.73 | 251.32 |
| T100k | 8 | gated_guess | 9.93 | 3.19 | 6.73 | 251.32 |
| T100k | 16 | feedback | 11.19 | 6.39 | 4.80 | 625.30 |
| T100k | 16 | oracle | 11.19 | 0.00 | 11.19 | 625.30 |
| T100k | 16 | guess | 12.61 | 1.92 | 10.70 | 625.30 |
| T100k | 16 | gated_guess | 12.61 | 1.92 | 10.70 | 625.30 |

## Motion kind: reversals

### Guess error and the gate (median over meshes; views from the first scored view)

The gate reads only the previous view's angle error (causal). Texture level also follows distance, so an open gate does not by itself keep a plan fixed.

| tier | speed k | turn (deg, median) | move (% of radius, median) | guess error (deg, median) | guess error (deg, p95) | guess error (% of radius, median) | gate open share |
|---|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 13.551 | 18.895 | 3.702 | 11.018 | 6.603 | 0.264 |
| T100k | 2 | 6.748 | 9.568 | 1.788 | 5.375 | 2.728 | 0.559 |
| T100k | 4 | 3.404 | 3.724 | 0.874 | 2.466 | 0.873 | 0.871 |
| T100k | 8 | 1.722 | 2.906 | 0.423 | 1.230 | 0.670 | 0.996 |
| T100k | 16 | 0.860 | 0.556 | 0.207 | 0.623 | 0.145 | 1.000 |

### Bytes beside stalls (ratio to feedback; the loss beside the gain)

| tier | speed k | guess bytes / fb | guess stall / fb | gated bytes / fb | gated stall / fb | oracle bytes / fb | oracle stall / fb | feedback gap to oracle (% of needed) | gated gap to oracle (% of needed) | gap closed by gated (0 fb, 1 oracle) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T100k | 1 | 1.559 | 0.907 | 1.161 | 0.989 | 1.002 | 0.000 | 17.44 | 17.25 | 0.011 |
| T100k | 2 | 1.281 | 0.573 | 1.192 | 0.757 | 1.001 | 0.000 | 10.84 | 8.20 | 0.243 |
| T100k | 4 | 1.374 | 0.556 | 1.377 | 0.630 | 1.001 | 0.000 | 6.22 | 3.92 | 0.370 |
| T100k | 8 | 1.091 | 0.285 | 1.091 | 0.285 | 0.999 | 0.000 | 3.35 | 0.96 | 0.715 |
| T100k | 16 | 1.102 | 0.300 | 1.102 | 0.300 | 1.000 | 0.000 | 1.47 | 0.44 | 0.700 |

### Absolute bytes per arm (MB, summed over the walks of the tier and speed)

| tier | speed k | arm | charged MB | stall MB | prefetch MB | needed MB |
|---|---:|---|---:|---:|---:|---:|
| T100k | 1 | feedback | 10.78 | 7.39 | 3.39 | 42.37 |
| T100k | 1 | oracle | 10.79 | 0.00 | 10.79 | 42.37 |
| T100k | 1 | guess | 16.80 | 6.70 | 10.10 | 42.37 |
| T100k | 1 | gated_guess | 12.51 | 7.31 | 5.20 | 42.37 |
| T100k | 2 | feedback | 17.29 | 10.84 | 6.45 | 100.01 |
| T100k | 2 | oracle | 17.31 | 0.00 | 17.31 | 100.01 |
| T100k | 2 | guess | 22.16 | 6.21 | 15.94 | 100.01 |
| T100k | 2 | gated_guess | 20.61 | 8.20 | 12.41 | 100.01 |
| T100k | 4 | feedback | 15.71 | 10.11 | 5.60 | 162.64 |
| T100k | 4 | oracle | 15.73 | 0.00 | 15.73 | 162.64 |
| T100k | 4 | guess | 21.58 | 5.62 | 15.96 | 162.64 |
| T100k | 4 | gated_guess | 21.63 | 6.37 | 15.26 | 162.64 |
| T100k | 8 | feedback | 24.08 | 14.27 | 9.81 | 425.37 |
| T100k | 8 | oracle | 24.07 | 0.00 | 24.07 | 425.37 |
| T100k | 8 | guess | 26.28 | 4.07 | 22.21 | 425.37 |
| T100k | 8 | gated_guess | 26.28 | 4.07 | 22.21 | 425.37 |
| T100k | 16 | feedback | 13.83 | 8.41 | 5.41 | 570.86 |
| T100k | 16 | oracle | 13.83 | 0.00 | 13.83 | 570.86 |
| T100k | 16 | guess | 15.24 | 2.53 | 12.71 | 570.86 |
| T100k | 16 | gated_guess | 15.24 | 2.53 | 12.71 | 570.86 |

## Room in time: idea 196's recorded per-view times (microseconds per view)

| tier | stall time, feedback_fast | network part (feature + forward), learned | network part / stall |
|---|---:|---:|---:|
| T100k | 3.02 | 6.53 | 2.17 |

- T100k: the network part is 2.17 times the stall time per view (6.53 us against 3.02 us, idea 196's recorded times). Time is shown, not measured here.

## Elapsed seconds per stage

Read from the run's state.json (a resumed stage keeps the seconds of the run that made it):

- source: 0.0 s
- labels: 2.2 s
- count: 5.4 s

## What this does not say

- Bytes, stalls and recorded per-view times only. No frame time is measured (the timed step is not built).
- How the walks are made: smooth is idea 113's coarse walk (split_camera_path), with its speeds 2 to 16 as Catmull-Rom curves through the coarse poses. The abrupt kinds are seeded walks built at each speed's fine step: between changes they move like the smooth kind (the same step law, divided by k); an abrupt change is one sharp corner at its fine frame, not smoothed by a curve.
- The velocity guess is one step ahead with constant velocity; no learned model is in this count.
- The gate threshold (2 degrees) is a stand-in choice fixed before the count, not tuned.
- The oracle is idea 187's oracle rule (true need, the same greedy step and budget), not an optimal plan, so a gap can be negative.
- The abrupt kinds are synthetic, not recorded camera motion.
- A valid count is never a win.
