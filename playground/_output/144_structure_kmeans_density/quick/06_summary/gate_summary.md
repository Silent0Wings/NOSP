# 144_structure_kmeans_density - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: a mesh with headroom (per-view ceiling at least 0.5 % under the best single on its interleaved training views) must have, on the seen directions (interleaved), pooled table-pick cost / pooled best-single-structure cost < 1 with the upper bound of its 95 % bootstrap CI < 1, and on the unseen directions (cap_holdout) a ratio <= 1.0 (do no harm); a mesh without headroom must have both ratios <= 1.0 and is reported as 'no headroom'

gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 71's original gate is printed beside it as a reported reading and decides nothing.

Gated row per mesh: the worst of the k-means seeds on each split, for the table pick. A mesh with headroom must win on the seen directions (interleaved: ratio < 1 and CI upper < 1) and do no harm on the unseen ones (cap_holdout: ratio <= 1.0; the cap has no training view by design, so an abstaining view takes the best single). A mesh without headroom must do no harm on both.

| mesh | rule | worst seen ratio (interleaved) | worst seen CI upper | worst unseen ratio (cap_holdout) | row ok |
|---|---|---:|---:|---:|---|
| bunny | win on seen directions, do no harm on unseen | 0.98933 | 1.02332 | 0.95771 | fail |
| dragon_res4 | win on seen directions, do no harm on unseen | 0.99978 | 1.00102 | 1.03431 | fail |
| dragon_res3 | win on seen directions, do no harm on unseen | 1.00060 | 1.00251 | 1.00000 | fail |

## Original gate (original gate reading (idea 71's, not the verdict))

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled table-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Would pass 1/3 meshes. Reported only: where the abstain rule sends every cap view to the best single, the ratio is exactly 1 and its strict `< 1` fails by construction.

| mesh | worst table pick / best single (cap_holdout) | worst CI upper | reading |
|---|---:|---:|---|
| bunny | 0.95771 | 0.98027 | pass |
| dragon_res4 | 1.03431 | 1.06835 | fail |
| dragon_res3 | 1.00000 | 1.00000 | fail |

## Headroom (measured first)

Per-view ceiling / best single. A unit whose training headroom is under 0.005 is marked `no headroom`: no pick can win there, and it is reported, not hidden.

| mesh | split | best single | ceiling / single, training views | ceiling / single, held-out views | mark |
|---|---|---|---:|---:|---|
| bunny | interleaved | `tinybvh` | 0.94252 | 0.93816 |  |
| bunny | cap_holdout | `uniform-grid` | 0.94662 | 0.86144 |  |
| dragon_res4 | interleaved | `default-sah` | 0.96705 | 0.96722 |  |
| dragon_res4 | cap_holdout | `default-sah` | 0.96217 | 0.99885 |  |
| dragon_res3 | interleaved | `default-sah` | 0.99312 | 0.99308 |  |
| dragon_res3 | cap_holdout | `default-sah` | 0.99206 | 0.99995 |  |

## Data density (measured first)

| mesh | split | training views | cells with training views | training views per seen cell min / median / max | held-out views | held-out views in cells with no training view |
|---|---|---:|---:|---|---:|---:|
| bunny | interleaved | 960 | 81 of 96 | 6 / 12.0 / 24 | 240 | 30 |
| bunny | cap_holdout | 1020 | 73 of 96 | 6 / 12.0 / 24 | 180 | 168 |
| dragon_res4 | interleaved | 960 | 81 of 96 | 6 / 12.0 / 24 | 240 | 30 |
| dragon_res4 | cap_holdout | 1020 | 73 of 96 | 6 / 12.0 / 24 | 180 | 168 |
| dragon_res3 | interleaved | 960 | 81 of 96 | 6 / 12.0 / 24 | 240 | 30 |
| dragon_res3 | cap_holdout | 1020 | 73 of 96 | 6 / 12.0 / 24 | 180 | 168 |

Training views per cluster, for idea 71's k = 8 and for the k chosen from the density (largest candidate with at least the configured views in every cluster):

| mesh | split | seed | k = 8: min / median / mean / max (empty) | chosen k | chosen k: min / median / mean / max | distances skipped by Hamerly |
|---|---|---:|---|---:|---|---:|
| bunny | interleaved | 1 | 98 / 112.0 / 120.0 / 145 (0) | 8 | 98 / 112.0 / 120.0 / 145 (0) | 0.715 |
| bunny | interleaved | 2 | 111 / 118.5 / 120.0 / 129 (0) | 8 | 111 / 118.5 / 120.0 / 129 (0) | 0.708 |
| bunny | interleaved | 3 | 100 / 121.5 / 120.0 / 135 (0) | 8 | 100 / 121.5 / 120.0 / 135 (0) | 0.757 |
| bunny | cap_holdout | 1 | 108 / 127.0 / 127.5 / 164 (0) | 8 | 108 / 127.0 / 127.5 / 164 (0) | 0.661 |
| bunny | cap_holdout | 2 | 109 / 127.0 / 127.5 / 151 (0) | 8 | 109 / 127.0 / 127.5 / 151 (0) | 0.779 |
| bunny | cap_holdout | 3 | 98 / 127.5 / 127.5 / 152 (0) | 8 | 98 / 127.5 / 127.5 / 152 (0) | 0.829 |
| dragon_res4 | interleaved | 1 | 98 / 112.0 / 120.0 / 145 (0) | 8 | 98 / 112.0 / 120.0 / 145 (0) | 0.715 |
| dragon_res4 | interleaved | 2 | 111 / 118.5 / 120.0 / 129 (0) | 8 | 111 / 118.5 / 120.0 / 129 (0) | 0.708 |
| dragon_res4 | interleaved | 3 | 100 / 121.5 / 120.0 / 135 (0) | 8 | 100 / 121.5 / 120.0 / 135 (0) | 0.757 |
| dragon_res4 | cap_holdout | 1 | 108 / 127.0 / 127.5 / 164 (0) | 8 | 108 / 127.0 / 127.5 / 164 (0) | 0.661 |
| dragon_res4 | cap_holdout | 2 | 109 / 127.0 / 127.5 / 151 (0) | 8 | 109 / 127.0 / 127.5 / 151 (0) | 0.779 |
| dragon_res4 | cap_holdout | 3 | 98 / 127.5 / 127.5 / 152 (0) | 8 | 98 / 127.5 / 127.5 / 152 (0) | 0.829 |
| dragon_res3 | interleaved | 1 | 98 / 112.0 / 120.0 / 145 (0) | 8 | 98 / 112.0 / 120.0 / 145 (0) | 0.715 |
| dragon_res3 | interleaved | 2 | 111 / 118.5 / 120.0 / 129 (0) | 8 | 111 / 118.5 / 120.0 / 129 (0) | 0.708 |
| dragon_res3 | interleaved | 3 | 100 / 121.5 / 120.0 / 135 (0) | 8 | 100 / 121.5 / 120.0 / 135 (0) | 0.757 |
| dragon_res3 | cap_holdout | 1 | 108 / 127.0 / 127.5 / 164 (0) | 8 | 108 / 127.0 / 127.5 / 164 (0) | 0.661 |
| dragon_res3 | cap_holdout | 2 | 109 / 127.0 / 127.5 / 151 (0) | 8 | 109 / 127.0 / 127.5 / 151 (0) | 0.779 |
| dragon_res3 | cap_holdout | 3 | 98 / 127.5 / 127.5 / 152 (0) | 8 | 98 / 127.5 / 127.5 / 152 (0) | 0.829 |

## Per split, seed (reported)

table = the shipped lookup (gated). exact = nearest centre per view with the same abstain rule. kmeans71 = idea 71's arm (k = 8, no abstain). Shares are of the held-out views.

| mesh | split | seed | table / best single [95 % CI] | exact / best single | kmeans71 / best single | per-view ceiling / best single | share served by a cluster | share sent to the best single | abstain share in unseen cells | abstain share in seen cells | table = exact on | table / default SAH |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 1 | 0.98933 [0.95621, 1.02332] | 0.98954 | 0.98976 | 0.93816 | 0.9708 | 0.0292 | 0.1000 | 0.0190 | 0.9958 | 0.98689 |
| bunny | interleaved | 2 | 0.97668 [0.95597, 0.99182] | 0.97468 | 0.97468 | 0.93816 | 0.9875 | 0.0125 | 0.0667 | 0.0048 | 0.9958 | 0.97427 |
| bunny | interleaved | 3 | 0.95469 [0.92758, 0.98146] | 0.95634 | 0.95634 | 0.93816 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.9875 | 0.95234 |
| bunny | cap_holdout | 1 | 0.95771 [0.93040, 0.98027] | 0.95354 | 0.93348 | 0.86144 | 0.7222 | 0.2778 | 0.2976 | 0.0000 | 0.9778 | 1.09772 |
| bunny | cap_holdout | 2 | 0.94501 [0.91467, 0.97219] | 0.94371 | 0.91296 | 0.86144 | 0.5500 | 0.4500 | 0.4702 | 0.1667 | 0.9778 | 1.08317 |
| bunny | cap_holdout | 3 | 0.94377 [0.91683, 0.96646] | 0.94117 | 0.89999 | 0.86144 | 0.5833 | 0.4167 | 0.4226 | 0.3333 | 0.9611 | 1.08174 |
| dragon_res4 | interleaved | 1 | 0.99978 [0.99957, 0.99997] | 0.99978 | 0.99982 | 0.96722 | 0.9708 | 0.0292 | 0.1000 | 0.0190 | 0.9958 | 0.99978 |
| dragon_res4 | interleaved | 2 | 0.99798 [0.99449, 1.00102] | 0.99784 | 0.99784 | 0.96722 | 0.9875 | 0.0125 | 0.0667 | 0.0048 | 0.9958 | 0.99798 |
| dragon_res4 | interleaved | 3 | 0.97916 [0.96117, 0.99490] | 0.97941 | 0.97941 | 0.96722 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 0.9917 | 0.97916 |
| dragon_res4 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99885 | 0.7222 | 0.2778 | 0.2976 | 0.0000 | 1.0000 | 1.00000 |
| dragon_res4 | cap_holdout | 2 | 1.03431 [1.00935, 1.06835] | 1.03048 | 1.05280 | 0.99885 | 0.5500 | 0.4500 | 0.4702 | 0.1667 | 0.9944 | 1.03431 |
| dragon_res4 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99885 | 0.5833 | 0.4167 | 0.4226 | 0.3333 | 1.0000 | 1.00000 |
| dragon_res3 | interleaved | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99308 | 0.9708 | 0.0292 | 0.1000 | 0.0190 | 1.0000 | 1.00000 |
| dragon_res3 | interleaved | 2 | 1.00060 [0.99856, 1.00251] | 1.00058 | 1.00058 | 0.99308 | 0.9875 | 0.0125 | 0.0667 | 0.0048 | 0.9958 | 1.00060 |
| dragon_res3 | interleaved | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99308 | 1.0000 | 0.0000 | 0.0000 | 0.0000 | 1.0000 | 1.00000 |
| dragon_res3 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0.7222 | 0.2778 | 0.2976 | 0.0000 | 1.0000 | 1.00000 |
| dragon_res3 | cap_holdout | 2 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0.5500 | 0.4500 | 0.4702 | 0.1667 | 1.0000 | 1.00000 |
| dragon_res3 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99995 | 0.5833 | 0.4167 | 0.4226 | 0.3333 | 1.0000 | 1.00000 |

## Lookup timed and counted (reported beside the gate)

Median ns per view from idea 141's tool (`nosp_x141_decision_timing`), on the held-out views, at seed 1. `centre loop` is the nearest-centre distance loop the table replaces (knn:1 over the centres; it has no abstain test, so it is a lower bound of the exact arm's decision). The counted ratio is (walk + decision) / (best single's walk + the constant arm's time), with each view's counted cost priced at its structure's recorded time per unit (idea 55, bunny only; the default SAH priced as flatbvh-sah).

| mesh | split | table lookup ns | centre loop ns | constant ns | walk ratio (time-priced) | counted ratio, table | decision share of the frame | counted ratio, centre loop | float32 picks that differ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 22.1 | 62.9 | 1.2 | 1.17009 | 1.17012 | 0.000030 | 1.16879 | 0 |
| bunny | cap_holdout | 22.2 | 60.6 | 1.7 | 0.88263 | 0.88265 | 0.000023 | 0.87102 | 0 |
| dragon_res4 | interleaved | 22.5 | 62.9 | 0.0 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res4 | cap_holdout | 22.8 | 60.0 | 1.7 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res3 | interleaved | 23.3 | 63.3 | 0.8 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res3 | cap_holdout | 23.3 | 61.7 | 1.7 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |

## What this does not say

- The memory of the eight structures and their one-time builds are **not counted**. The table itself is 9216 int32 entries.
- Costs are counted composites from idea 65's recorded per-view costs, not timed. Only the bunny has a time-priced reading; the dragons' lookup time is measured but their walk is not priced.
- The per-view ceiling is found by trying every column on the same views. No pick can beat it.
- The baseline is the best single column, chosen on the training views; it is one of the table's own answers.
- k, the abstain factor and the table size are fixed in the config before any run and never tuned on held-out views.
