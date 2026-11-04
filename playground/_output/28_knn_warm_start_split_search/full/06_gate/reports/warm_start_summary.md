# Idea 28 - kNN warm-start split search: gate summary

mode: `full`  
gate: for every seed x split, the 3-NN window at the frozen W evaluates <= 15 % of candidates on average, keeps rho >= 0.97 on >= 95 % of non-flat held-out poses, beats global-top-m at the same budget by >= 10 pp, and the masked C++ labeller is >= 4x faster (p50 wall time per pose) than the full sweep

**Verdict: FAIL** (0/6 units pass; expected 6). every seed x split must satisfy mean_evaluated_frac <= 0.15 and pass_nonflat_frac >= 0.95 and beats_global_pp >= 10 and speedup_p50 >= 4: 0/6 pass

Frozen W = 10 (k = 3, smallest W with the training-fold leave-one-out non-flat share >= 95 % on every seed; `03_freeze_w/freeze_w.json`; reached: False).

Units: interleaved = pool minus id % 10 == 0, queries = those records; cap = poses within 30.0 deg of axis (0,0,1) are the queries, excluded from the index (full only). The Pareto table covers all-view and non-flat shares; the gate uses non-flat (D4).

## Pareto: evaluated fraction vs rho >= 0.97 fraction (offline sweep, mean over seeds)

| k | W | evaluated % | rho>=0.97 non-flat % (mean) | non-flat % (worst seed) | rho>=0.97 all-view % | global-top-m non-flat % | stride non-flat % |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 2.0 | 40.6 | 40.6 | 50.0 | 17.9 | 0.0 |
| 1 | 2 | 3.3 | 46.4 | 46.4 | 55.7 | 30.0 | 1.4 |
| 1 | 3 | 4.6 | 50.7 | 50.7 | 60.0 | 38.2 | 4.3 |
| 1 | 5 | 7.2 | 58.0 | 58.0 | 65.7 | 49.3 | 7.7 |
| 1 | 8 | 11.0 | 64.7 | 64.7 | 71.0 | 60.9 | 15.9 |
| 1 | 10 | 13.6 | 68.1 | 68.1 | 74.3 | 68.1 | 22.7 |
| 3 | 1 | 4.3 | 62.3 | 62.3 | 72.0 | 38.2 | 4.3 |
| 3 | 2 | 6.8 | 72.9 | 72.9 | 79.7 | 46.9 | 10.6 |
| 3 | 3 | 9.1 | 78.3 | 78.3 | 83.3 | 53.1 | 13.5 |
| 3 | 5 | 13.3 | 81.6 | 81.6 | 85.7 | 66.7 | 22.7 |
| 3 | 8 | 19.3 | 85.5 | 85.5 | 88.3 | 78.3 | 22.2 |
| 3 | 10 | 23.1 | 90.8 | 90.8 | 92.7 | 82.6 | 16.9 |
| 5 | 1 | 5.9 | 71.0 | 71.0 | 78.7 | 44.9 | 4.3 |
| 5 | 2 | 9.1 | 79.7 | 79.7 | 84.7 | 53.1 | 13.5 |
| 5 | 3 | 12.0 | 83.6 | 83.6 | 87.7 | 62.3 | 15.9 |
| 5 | 5 | 17.1 | 88.9 | 88.9 | 91.3 | 74.9 | 22.2 |
| 5 | 8 | 23.8 | 90.3 | 90.3 | 92.3 | 83.1 | 16.9 |
| 5 | 10 | 28.1 | 94.2 | 94.2 | 95.0 | 87.9 | 38.6 |

## Per unit (masked C++, frozen W; baselines at M = round(mean evaluated))

| unit | evaluated / 153 | non-flat rho>=0.97 (window) | global-top-m (M) | stride (M) | beats global (pp, >= 10) | speed-up p50 (>= 4) | n non-flat |
|---|---|---|---|---|---|---|---|
| 1337/interleaved | 0.2312 | 0.9082 | 0.8261 | 0.1691 | 8.21 | 3.49 | 207 |
| 1337/cap | 0.2514 | 0.8521 | 0.8803 | 0.1268 | -2.82 | 3.08 | 142 |
| 7331/interleaved | 0.2312 | 0.9082 | 0.8261 | 0.1691 | 8.21 | 3.44 | 207 |
| 7331/cap | 0.2514 | 0.8521 | 0.8803 | 0.1268 | -2.82 | 3.11 | 142 |
| 9101/interleaved | 0.2312 | 0.9082 | 0.8261 | 0.1691 | 8.21 | 3.46 | 207 |
| 9101/cap | 0.2514 | 0.8521 | 0.8803 | 0.1268 | -2.82 | 3.05 | 142 |

## Timing (masked_cpp, per pose, microseconds; p50 / p95 nearest rank)

| unit | masked p50 | masked p95 | full p50 | full p95 | speed-up p50 |
|---|---|---|---|---|---|
| 1337/interleaved | 85249.9 | 157966.6 | 297720.3 | 449272.7 | 3.49 |
| 1337/cap | 101989.3 | 156408.3 | 314014.8 | 441421.5 | 3.08 |
| 7331/interleaved | 85583.1 | 150111.8 | 294765.7 | 433351.6 | 3.44 |
| 7331/cap | 99485.6 | 155182.7 | 309576.8 | 437051.0 | 3.11 |
| 9101/interleaved | 84557.9 | 147123.9 | 292484.2 | 425529.3 | 3.46 |
| 9101/cap | 96575.2 | 151140.6 | 294839.8 | 429315.8 | 3.05 |
