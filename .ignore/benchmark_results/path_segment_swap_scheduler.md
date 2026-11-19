# Path-segment swap scheduler: measurement

Date: 2026-11-04. Tool: `build/bin/nosp_swap_scheduler.exe` as built, mesh bunny, 720 requested frames, N = 64 segments, K = 5, alpha 0.75, 64 x 64 rays, 64 train / 8 val / 32 held-out perturbed runs, lambda multipliers 0, 0.25, 1, 4, 16, disk store. J and gains are deterministic counters except that lambda is scaled by the measured load time.

## Machine and timing validity

- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| path | stage | wrapper status | command exit | wall s | peak foreign load % (limit 15) |
|---|---|---|---|---|---|
| front_arc | build | VALID | 0 | 38 | 7.3 |
| front_arc | label | VALID | 0 | 249 | 6.3 |
| great_circle | build | VALID | 0 | 40 | 6.9 |
| great_circle | label | VALID | 0 | 284 | 10.3 |
| helix | build | VALID | 0 | 44 | 6.9 |
| helix | label | VALID | 0 | 248 | 13.3 |
| revisit | build | VALID | 0 | 76 | 11.3 |
| revisit | label | VALID | 0 | 483 | 11.0 |

`write-path`, `gate1` and `eval` read no clock that enters a result and ran outside the wrapper. Records: `path_segment_swap_scheduler_runs/N64/<path>/measured_*.md`.

## Not measured

- **Network and inference p99:** no Model 5 exists. Training stays closed by idea 26's Gate 1 rule (needs a pass at lambda x1) and the owner-marked `train` step, so the plan's network column and inference p99 are absent.
- **N = 32 and N = 128:** only the headline N = 64 ran. The plan's per-N rows are not filled.
- Async replay stall frames: the lookup replay here is the tool's own `eval`, simulated.

## Reading `gate1`

The tool's PASS rule is: some regime and lambda has pooled oracle J at least 1 % below both the best single tree and the whole-path tree (D8). Idea 26's flow adds that training needs a pass at lambda x1, so a tool PASS at lambda 0 only does not authorize training. See the cell tables.

## Checks

- All four paths: the tool says PASS, but only at lambda x0 (no swap charge). No path passes at lambda x1.
- great_circle reproduces idea 26's full run of 2026-11-03 at lambda x1: oracle vs best single R1 10.91 %, R2 9.96 %; vs whole path R1 -4.59 % here vs -4.60 % then, R2 -5.00 % vs -5.01 %. The small gap fits lambda being scaled by freshly measured load times.
- Zero stall frames at every lambda is not a stuck counter: tree loads take about 0.3 to 0.4 ms against a 16.67 ms frame, and swaps do change with lambda (for example 160, 160, 64, 32, 0 over the R2 runs on great_circle).
- R2 swap counts are exact multiples of 32 because the lookup replays one nominal schedule on every run.
- Realized lookup J equals the dataset's lookup J (largest difference about 1e-6).
- Negative oracle gains vs best single on R2 at high lambda (for example -0.38 % on front_arc) are expected from the code: the best single tree is picked per run in hindsight, while the oracle starts on the nominal path's best tree.
- No threshold beyond the tool's D8 rule is applied in this report.

## front_arc (expected to need few swaps)

`gate1` tool verdict: PASS; passing lambda multipliers: [0.0]. N = 64, K = 5, H = 8.

Gains are the tool's: fraction of pooled J below the baseline. J values are totals over the regime's held-out runs.

| regime | lambda x | runs | oracle J | lookup J | greedy J | best single J | whole path J | oracle vs best single | oracle vs whole path | lookup vs best single | greedy vs best single | cell pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.656e+07 | 2.656e+07 | 2.658e+07 | 2.895e+07 | 2.702e+07 | 8.28 % | 1.71 % | 8.28 % | 8.20 % | yes |
| R2 | 0 | 32 | 8.198e+08 | 8.205e+08 | 8.204e+08 | 8.736e+08 | 8.172e+08 | 6.17 % | -0.32 % | 6.08 % | 6.10 % | no |
| R1 | 0.25 | 1 | 2.712e+07 | 2.712e+07 | 2.714e+07 | 2.895e+07 | 2.702e+07 | 6.33 % | -0.38 % | 6.33 % | 6.25 % | no |
| R2 | 0.25 | 32 | 8.352e+08 | 8.386e+08 | 8.514e+08 | 8.736e+08 | 8.172e+08 | 4.40 % | -2.20 % | 4.02 % | 2.54 % | no |
| R1 | 1 | 1 | 2.812e+07 | 2.812e+07 | 2.884e+07 | 2.895e+07 | 2.702e+07 | 2.89 % | -4.06 % | 2.89 % | 0.40 % | no |
| R2 | 1 | 32 | 8.594e+08 | 8.614e+08 | 9.446e+08 | 8.736e+08 | 8.172e+08 | 1.63 % | -5.17 % | 1.41 % | -8.12 % | no |
| R1 | 4 | 1 | 2.895e+07 | 2.895e+07 | 3.561e+07 | 2.895e+07 | 2.702e+07 | 0.00 % | -7.16 % | 0.00 % | -23.01 % | no |
| R2 | 4 | 32 | 8.77e+08 | 8.77e+08 | 1.317e+09 | 8.736e+08 | 8.172e+08 | -0.38 % | -7.32 % | -0.38 % | -50.77 % | no |
| R1 | 16 | 1 | 2.895e+07 | 2.895e+07 | 6.273e+07 | 2.895e+07 | 2.702e+07 | 0.00 % | -7.16 % | 0.00 % | -116.66 % | no |
| R2 | 16 | 32 | 8.77e+08 | 8.77e+08 | 2.808e+09 | 8.736e+08 | 8.172e+08 | -0.38 % | -7.32 % | -0.38 % | -221.37 % | no |

Lookup replay through `SwapScheduler` (`eval --policy lookup`, no model):

| regime | lambda x | runs | realized J | mean regret vs oracle | max abs(realized - lookup J) | stall frames | frames | stall % | swaps | dropped events |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.656e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 5 | 0 |
| R2 | 0 | 32 | 8.205e+08 | 0.088 % | 0 | 0 | 21232 | 0.000 % | 160 | 0 |
| R1 | 0.25 | 1 | 2.712e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 5 | 0 |
| R2 | 0.25 | 32 | 8.386e+08 | 0.413 % | 1.002e-06 | 0 | 21232 | 0.000 % | 160 | 0 |
| R1 | 1 | 1 | 2.812e+07 | 0.001 % | 0 | 0 | 719 | 0.000 % | 2 | 0 |
| R2 | 1 | 32 | 8.614e+08 | 0.227 % | 0 | 0 | 21232 | 0.000 % | 64 | 0 |
| R1 | 4 | 1 | 2.895e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 4 | 32 | 8.77e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |
| R1 | 16 | 1 | 2.895e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 16 | 32 | 8.77e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |

Load times (31 reps, disk store, AC):

| tree | role | bytes | median ms | p99 ms |
|---|---|---|---|---|
| 0 | schedulable | 86744 | 0.327 | 0.337 |
| 1 | schedulable | 89112 | 0.337 | 0.359 |
| 2 | schedulable | 88536 | 0.333 | 0.344 |
| 3 | schedulable | 87512 | 0.329 | 0.346 |
| 4 | schedulable | 93400 | 0.350 | 0.364 |
| 5 | whole_path | 112664 | 0.423 | 0.435 |

Memory from `eval_summary.json`: 2 slots 225,280 bytes, all K resident 563,200 bytes (sum of the 5 schedulable serialized trees in `load_times.csv`: 445,304 bytes).

## great_circle (full orbit)

`gate1` tool verdict: PASS; passing lambda multipliers: [0.0]. N = 64, K = 5, H = 8.

Gains are the tool's: fraction of pooled J below the baseline. J values are totals over the regime's held-out runs.

| regime | lambda x | runs | oracle J | lookup J | greedy J | best single J | whole path J | oracle vs best single | oracle vs whole path | lookup vs best single | greedy vs best single | cell pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.632e+07 | 2.632e+07 | 2.635e+07 | 3.144e+07 | 2.678e+07 | 16.29 % | 1.72 % | 16.29 % | 16.19 % | yes |
| R2 | 0 | 32 | 8.002e+08 | 8.003e+08 | 8.009e+08 | 9.418e+08 | 8.075e+08 | 15.03 % | 0.90 % | 15.02 % | 14.96 % | no |
| R1 | 0.25 | 1 | 2.691e+07 | 2.691e+07 | 2.694e+07 | 3.144e+07 | 2.678e+07 | 14.40 % | -0.49 % | 14.40 % | 14.30 % | no |
| R2 | 0.25 | 32 | 8.192e+08 | 8.193e+08 | 8.213e+08 | 9.418e+08 | 8.075e+08 | 13.01 % | -1.45 % | 13.00 % | 12.79 % | no |
| R1 | 1 | 1 | 2.801e+07 | 2.801e+07 | 2.872e+07 | 3.144e+07 | 2.678e+07 | 10.91 % | -4.59 % | 10.91 % | 8.64 % | no |
| R2 | 1 | 32 | 8.479e+08 | 8.484e+08 | 8.824e+08 | 9.418e+08 | 8.075e+08 | 9.96 % | -5.00 % | 9.91 % | 6.30 % | no |
| R1 | 4 | 1 | 2.969e+07 | 2.969e+07 | 3.584e+07 | 3.144e+07 | 2.678e+07 | 5.56 % | -10.87 % | 5.56 % | -14.00 % | no |
| R2 | 4 | 32 | 8.974e+08 | 8.982e+08 | 1.127e+09 | 9.418e+08 | 8.075e+08 | 4.71 % | -11.13 % | 4.63 % | -19.67 % | no |
| R1 | 16 | 1 | 3.144e+07 | 3.144e+07 | 6.432e+07 | 3.144e+07 | 2.678e+07 | -0.00 % | -17.40 % | -0.00 % | -104.59 % | no |
| R2 | 16 | 32 | 9.418e+08 | 9.418e+08 | 2.105e+09 | 9.418e+08 | 8.075e+08 | 0.00 % | -16.62 % | 0.00 % | -123.56 % | no |

Lookup replay through `SwapScheduler` (`eval --policy lookup`, no model):

| regime | lambda x | runs | realized J | mean regret vs oracle | max abs(realized - lookup J) | stall frames | frames | stall % | swaps | dropped events |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.632e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 5 | 0 |
| R2 | 0 | 32 | 8.003e+08 | 0.013 % | 0 | 0 | 21232 | 0.000 % | 160 | 0 |
| R1 | 0.25 | 1 | 2.691e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 5 | 0 |
| R2 | 0.25 | 32 | 8.193e+08 | 0.013 % | 0 | 0 | 21232 | 0.000 % | 160 | 0 |
| R1 | 1 | 1 | 2.801e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 2 | 0 |
| R2 | 1 | 32 | 8.484e+08 | 0.059 % | 0 | 0 | 21232 | 0.000 % | 64 | 0 |
| R1 | 4 | 1 | 2.969e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 1 | 0 |
| R2 | 4 | 32 | 8.982e+08 | 0.077 % | 0 | 0 | 21232 | 0.000 % | 32 | 0 |
| R1 | 16 | 1 | 3.144e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 16 | 32 | 9.418e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |

Load times (31 reps, disk store, AC):

| tree | role | bytes | median ms | p99 ms |
|---|---|---|---|---|
| 0 | schedulable | 99800 | 0.381 | 0.389 |
| 1 | schedulable | 106456 | 0.406 | 0.413 |
| 2 | schedulable | 97880 | 0.372 | 0.380 |
| 3 | schedulable | 97304 | 0.370 | 0.375 |
| 4 | schedulable | 96664 | 0.368 | 0.375 |
| 5 | whole_path | 122904 | 0.466 | 0.474 |

Memory from `eval_summary.json`: 2 slots 245,760 bytes, all K resident 614,400 bytes (sum of the 5 schedulable serialized trees in `load_times.csv`: 498,104 bytes).

## helix (both hemispheres)

`gate1` tool verdict: PASS; passing lambda multipliers: [0.0]. N = 64, K = 5, H = 8.

Gains are the tool's: fraction of pooled J below the baseline. J values are totals over the regime's held-out runs.

| regime | lambda x | runs | oracle J | lookup J | greedy J | best single J | whole path J | oracle vs best single | oracle vs whole path | lookup vs best single | greedy vs best single | cell pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.78e+07 | 2.78e+07 | 2.786e+07 | 2.842e+07 | 2.814e+07 | 2.18 % | 1.19 % | 2.18 % | 1.99 % | yes |
| R2 | 0 | 32 | 8.283e+08 | 8.284e+08 | 8.3e+08 | 8.46e+08 | 8.378e+08 | 2.09 % | 1.13 % | 2.08 % | 1.89 % | yes |
| R1 | 0.25 | 1 | 2.831e+07 | 2.831e+07 | 2.92e+07 | 2.842e+07 | 2.814e+07 | 0.40 % | -0.61 % | 0.40 % | -2.75 % | no |
| R2 | 0.25 | 32 | 8.427e+08 | 8.428e+08 | 8.733e+08 | 8.46e+08 | 8.378e+08 | 0.39 % | -0.59 % | 0.37 % | -3.23 % | no |
| R1 | 1 | 1 | 2.842e+07 | 2.842e+07 | 3.325e+07 | 2.842e+07 | 2.814e+07 | -0.00 % | -1.02 % | -0.00 % | -16.97 % | no |
| R2 | 1 | 32 | 8.46e+08 | 8.46e+08 | 1.003e+09 | 8.46e+08 | 8.378e+08 | 0.00 % | -0.98 % | 0.00 % | -18.59 % | no |
| R1 | 4 | 1 | 2.842e+07 | 2.842e+07 | 4.942e+07 | 2.842e+07 | 2.814e+07 | -0.00 % | -1.02 % | -0.00 % | -73.86 % | no |
| R2 | 4 | 32 | 8.46e+08 | 8.46e+08 | 1.523e+09 | 8.46e+08 | 8.378e+08 | 0.00 % | -0.98 % | 0.00 % | -80.02 % | no |
| R1 | 16 | 1 | 2.842e+07 | 2.842e+07 | 1.141e+08 | 2.842e+07 | 2.814e+07 | -0.00 % | -1.02 % | -0.00 % | -301.40 % | no |
| R2 | 16 | 32 | 8.46e+08 | 8.46e+08 | 3.602e+09 | 8.46e+08 | 8.378e+08 | 0.00 % | -0.98 % | 0.00 % | -325.75 % | no |

Lookup replay through `SwapScheduler` (`eval --policy lookup`, no model):

| regime | lambda x | runs | realized J | mean regret vs oracle | max abs(realized - lookup J) | stall frames | frames | stall % | swaps | dropped events |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 2.78e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 14 | 0 |
| R2 | 0 | 32 | 8.284e+08 | 0.009 % | 0 | 0 | 21232 | 0.000 % | 448 | 0 |
| R1 | 0.25 | 1 | 2.831e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 1 | 0 |
| R2 | 0.25 | 32 | 8.428e+08 | 0.015 % | 0 | 0 | 21232 | 0.000 % | 32 | 0 |
| R1 | 1 | 1 | 2.842e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 1 | 32 | 8.46e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |
| R1 | 4 | 1 | 2.842e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 4 | 32 | 8.46e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |
| R1 | 16 | 1 | 2.842e+07 | 0.000 % | 0 | 0 | 719 | 0.000 % | 0 | 0 |
| R2 | 16 | 32 | 8.46e+08 | 0.000 % | 0 | 0 | 21232 | 0.000 % | 0 | 0 |

Load times (31 reps, disk store, AC):

| tree | role | bytes | median ms | p99 ms |
|---|---|---|---|---|
| 0 | schedulable | 126360 | 0.476 | 0.492 |
| 1 | schedulable | 121112 | 0.455 | 0.471 |
| 2 | schedulable | 120536 | 0.452 | 0.469 |
| 3 | schedulable | 114008 | 0.426 | 0.442 |
| 4 | schedulable | 115864 | 0.434 | 0.448 |
| 5 | whole_path | 124888 | 0.467 | 0.489 |

Memory from `eval_summary.json`: 2 slots 252,672 bytes, all K resident 631,680 bytes (sum of the 5 schedulable serialized trees in `load_times.csv`: 597,880 bytes).

## revisit (fly-through with revisit, 1,439 frames)

`gate1` tool verdict: PASS; passing lambda multipliers: [0.0]. N = 64, K = 5, H = 8.

Gains are the tool's: fraction of pooled J below the baseline. J values are totals over the regime's held-out runs.

| regime | lambda x | runs | oracle J | lookup J | greedy J | best single J | whole path J | oracle vs best single | oracle vs whole path | lookup vs best single | greedy vs best single | cell pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 5.306e+07 | 5.306e+07 | 5.316e+07 | 5.808e+07 | 5.404e+07 | 8.63 % | 1.80 % | 8.63 % | 8.47 % | yes |
| R2 | 0 | 32 | 1.632e+09 | 1.634e+09 | 1.634e+09 | 1.747e+09 | 1.631e+09 | 6.58 % | -0.04 % | 6.44 % | 6.47 % | no |
| R1 | 0.25 | 1 | 5.468e+07 | 5.468e+07 | 5.523e+07 | 5.808e+07 | 5.404e+07 | 5.84 % | -1.20 % | 5.84 % | 4.89 % | no |
| R2 | 0.25 | 32 | 1.668e+09 | 1.68e+09 | 1.714e+09 | 1.747e+09 | 1.631e+09 | 4.52 % | -2.25 % | 3.85 % | 1.89 % | no |
| R1 | 1 | 1 | 5.62e+07 | 5.62e+07 | 6.147e+07 | 5.808e+07 | 5.404e+07 | 3.24 % | -4.00 % | 3.24 % | -5.84 % | no |
| R2 | 1 | 32 | 1.713e+09 | 1.713e+09 | 1.954e+09 | 1.747e+09 | 1.631e+09 | 1.95 % | -5.00 % | 1.91 % | -11.86 % | no |
| R1 | 4 | 1 | 5.808e+07 | 5.808e+07 | 8.641e+07 | 5.808e+07 | 5.404e+07 | 0.00 % | -7.48 % | 0.00 % | -48.79 % | no |
| R2 | 4 | 32 | 1.751e+09 | 1.751e+09 | 2.915e+09 | 1.747e+09 | 1.631e+09 | -0.25 % | -7.36 % | -0.25 % | -66.86 % | no |
| R1 | 16 | 1 | 5.808e+07 | 5.808e+07 | 1.862e+08 | 5.808e+07 | 5.404e+07 | 0.00 % | -7.48 % | 0.00 % | -220.59 % | no |
| R2 | 16 | 32 | 1.751e+09 | 1.751e+09 | 6.757e+09 | 1.747e+09 | 1.631e+09 | -0.25 % | -7.36 % | -0.25 % | -286.84 % | no |

Lookup replay through `SwapScheduler` (`eval --policy lookup`, no model):

| regime | lambda x | runs | realized J | mean regret vs oracle | max abs(realized - lookup J) | stall frames | frames | stall % | swaps | dropped events |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 0 | 1 | 5.306e+07 | 0.000 % | 0 | 0 | 1438 | 0.000 % | 9 | 0 |
| R2 | 0 | 32 | 1.634e+09 | 0.153 % | 0 | 0 | 42450 | 0.000 % | 288 | 0 |
| R1 | 0.25 | 1 | 5.468e+07 | 0.000 % | 0 | 0 | 1438 | 0.000 % | 5 | 0 |
| R2 | 0.25 | 32 | 1.68e+09 | 0.720 % | 0 | 0 | 42450 | 0.000 % | 160 | 0 |
| R1 | 1 | 1 | 5.62e+07 | 0.000 % | 0 | 0 | 1438 | 0.000 % | 2 | 0 |
| R2 | 1 | 32 | 1.713e+09 | 0.041 % | 0 | 0 | 42450 | 0.000 % | 64 | 0 |
| R1 | 4 | 1 | 5.808e+07 | 0.000 % | 0 | 0 | 1438 | 0.000 % | 0 | 0 |
| R2 | 4 | 32 | 1.751e+09 | 0.000 % | 0 | 0 | 42450 | 0.000 % | 0 | 0 |
| R1 | 16 | 1 | 5.808e+07 | 0.000 % | 0 | 0 | 1438 | 0.000 % | 0 | 0 |
| R2 | 16 | 32 | 1.751e+09 | 0.000 % | 0 | 0 | 42450 | 0.000 % | 0 | 0 |

Load times (31 reps, disk store, AC):

| tree | role | bytes | median ms | p99 ms |
|---|---|---|---|---|
| 0 | schedulable | 89304 | 0.336 | 0.355 |
| 1 | schedulable | 88920 | 0.334 | 0.364 |
| 2 | schedulable | 87192 | 0.326 | 0.331 |
| 3 | schedulable | 88344 | 0.331 | 0.352 |
| 4 | schedulable | 92696 | 0.345 | 0.367 |
| 5 | whole_path | 112664 | 0.415 | 0.456 |

Memory from `eval_summary.json`: 2 slots 225,280 bytes, all K resident 563,200 bytes (sum of the 5 schedulable serialized trees in `load_times.csv`: 446,456 bytes).

