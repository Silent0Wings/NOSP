# Idea 28 - kNN warm-start split search: gate summary

mode: `quick`  
gate: for every seed x split, the 3-NN window at the frozen W evaluates <= 15 % of candidates on average, keeps rho >= 0.97 on >= 95 % of non-flat held-out poses, beats global-top-m at the same budget by >= 10 pp, and the masked C++ labeller is >= 4x faster (p50 wall time per pose) than the full sweep

**Verdict: FAIL** (0/1 units pass; expected 1). every seed x split must satisfy mean_evaluated_frac <= 0.15 and pass_nonflat_frac >= 0.95 and beats_global_pp >= 10 and speedup_p50 >= 4: 0/1 pass

Frozen W = 10 (k = 3, smallest W with the training-fold leave-one-out non-flat share >= 95 % on every seed; `03_freeze_w/freeze_w.json`; reached: True).

Units: interleaved = pool minus id % 10 == 0, queries = those records; cap = poses within 30.0 deg of axis (0,0,1) are the queries, excluded from the index (full only). The Pareto table covers all-view and non-flat shares; the gate uses non-flat (D4).

## Pareto: evaluated fraction vs rho >= 0.97 fraction (offline sweep, mean over seeds)

| k | W | evaluated % | rho>=0.97 non-flat % (mean) | non-flat % (worst seed) | rho>=0.97 all-view % | global-top-m non-flat % | stride non-flat % |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 2.0 | 42.3 | 42.3 | 61.0 | 36.5 | 0.0 |
| 1 | 2 | 3.3 | 48.1 | 48.1 | 66.0 | 57.7 | 0.0 |
| 1 | 3 | 4.6 | 50.0 | 50.0 | 70.0 | 69.2 | 3.8 |
| 1 | 5 | 7.2 | 61.5 | 61.5 | 78.0 | 84.6 | 9.6 |
| 1 | 8 | 11.1 | 73.1 | 73.1 | 85.0 | 96.2 | 23.1 |
| 1 | 10 | 13.7 | 76.9 | 76.9 | 87.0 | 96.2 | 28.8 |
| 3 | 1 | 3.8 | 69.2 | 69.2 | 84.0 | 59.6 | 0.0 |
| 3 | 2 | 6.0 | 78.8 | 78.8 | 89.0 | 76.9 | 5.8 |
| 3 | 3 | 8.0 | 80.8 | 80.8 | 90.0 | 86.5 | 0.0 |
| 3 | 5 | 11.7 | 88.5 | 88.5 | 94.0 | 96.2 | 23.1 |
| 3 | 8 | 16.9 | 92.3 | 92.3 | 96.0 | 98.1 | 26.9 |
| 3 | 10 | 20.3 | 94.2 | 94.2 | 97.0 | 98.1 | 17.3 |
| 5 | 1 | 5.1 | 82.7 | 82.7 | 91.0 | 75.0 | 15.4 |
| 5 | 2 | 7.8 | 88.5 | 88.5 | 94.0 | 86.5 | 0.0 |
| 5 | 3 | 10.2 | 88.5 | 88.5 | 94.0 | 94.2 | 15.4 |
| 5 | 5 | 14.5 | 96.2 | 96.2 | 98.0 | 96.2 | 9.6 |
| 5 | 8 | 20.3 | 96.2 | 96.2 | 98.0 | 98.1 | 17.3 |
| 5 | 10 | 24.0 | 98.1 | 98.1 | 99.0 | 98.1 | 17.3 |

## Per unit (masked C++, frozen W; baselines at M = round(mean evaluated))

| unit | evaluated / 153 | non-flat rho>=0.97 (window) | global-top-m (M) | stride (M) | beats global (pp, >= 10) | speed-up p50 (>= 4) | n non-flat |
|---|---|---|---|---|---|---|---|
| 1337/interleaved | 0.2033 | 0.9423 | 0.9808 | 0.1731 | -3.85 | 4.55 | 52 |

## Timing (masked_cpp, per pose, microseconds; p50 / p95 nearest rank)

| unit | masked p50 | masked p95 | full p50 | full p95 | speed-up p50 |
|---|---|---|---|---|---|
| 1337/interleaved | 65258.7 | 116133.0 | 297200.9 | 345036.0 | 4.55 |
