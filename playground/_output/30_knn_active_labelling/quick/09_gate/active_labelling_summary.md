# Idea 30 - kNN active labelling: gate summary

mode: `quick`  
gate: for at least 4 of 5 pool subsets, knn-outcome at B = 30 % keeps rho >= 0.97 on non-flat test views within 2 pp of full-pool and >= 5 pp above fibonacci-uniform at the same budget

**Verdict: FAIL** (0/1 units pass). at least 4 pool subset must satisfy gap_to_full_pp <= 2 and lead_over_fib_pp >= 5: 0/1 pass

## Units (D6: disjoint seeded subsets of one master pool; D7: all multi-shell)

| item | value |
|---|---|
| master pool poses | 240 |
| unit_size (poses per pool subset) | 120 |
| partition_seed | 20261016 |
| unit seeds | 1337 |
| disjointness of pool subsets | OK |
| test / master exact-position overlap | 0 (of 60 test positions vs 240 master) |

## Per unit

| unit | gap_to_full_pp (<= 2) | lead_over_fib_pp (>= 5) | unit passes |
|---|---|---|---|
| 1337/fixed | 1.82 | 3.64 | no |

## Learning curves (all arms; serve_nonflat and serve_all per budget)

### 1337/fixed

| arm | budget_pct | labels | serve_all | serve_nonflat | n_test | n_test_nonflat |
|---|---|---|---|---|---|---|
| random | 10 | 12 | 0.03333333333333333 | 0.03636363636363636 | 60 | 55 |
| random | 30 | 36 | 0.03333333333333333 | 0.03636363636363636 | 60 | 55 |
| fibonacci-uniform | 10 | 12 | 0.016666666666666666 | 0.01818181818181818 | 60 | 55 |
| fibonacci-uniform | 30 | 36 | 0.05 | 0.03636363636363636 | 60 | 55 |
| farthest-first | 10 | 12 | 0.03333333333333333 | 0.03636363636363636 | 60 | 55 |
| farthest-first | 30 | 36 | 0.016666666666666666 | 0.0 | 60 | 55 |
| knn-vote | 10 | 12 | 0.1 | 0.10909090909090909 | 60 | 55 |
| knn-vote | 30 | 36 | 0.06666666666666667 | 0.07272727272727272 | 60 | 55 |
| knn-outcome | 10 | 12 | 0.1 | 0.10909090909090909 | 60 | 55 |
| knn-outcome | 30 | 36 | 0.06666666666666667 | 0.07272727272727272 | 60 | 55 |
| full-pool | 100 | 120 | 0.08333333333333333 | 0.09090909090909091 | 60 | 55 |

## Condensing (Hart CNN + reduced NN, 2 shuffles)

lossless = every servable training pose stays served; kept_frac = kept / n_train; the denominator of the lossless claim is n_servable.

| set | runs | mean n_train | mean n_servable | mean kept_frac | min kept_frac | max kept_frac | mean test serve_nonflat |
|---|---|---|---|---|---|---|---|
| full | 2 | 120.0000 | 98.0000 | 0.8125 | 0.8083 | 0.8167 | 0.0727 |
| knn-outcome | 2 | 36.0000 | 28.0000 | 0.7778 | 0.7778 | 0.7778 | 0.0182 |

## Relabel check (reveal honesty)

| unit | matches / ids | ms_per_label |
|---|---|---|
| 1337/fixed | 36 / 36 | 35.482 |

## Model 1 arms (report, not gated; nosp_pred_eval exit 6 = forensic, binding checked by the flow; ONNX exports: 2)

| subset | seed | meanEta | etaPooled | costRatio |
|---|---|---|---|---|
| knn-outcome | 1337 | -2.3956 | -0.6910 | 1.02692 |
| random | 1337 | -1.7556 | -0.7003 | 1.02729 |
