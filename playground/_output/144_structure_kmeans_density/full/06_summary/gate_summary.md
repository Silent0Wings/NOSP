# 144_structure_kmeans_density - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: a mesh with headroom (per-view ceiling at least 0.5 % under the best single on its interleaved training views) must have, on the seen directions (interleaved), pooled table-pick cost / pooled best-single-structure cost < 1 with the upper bound of its 95 % bootstrap CI < 1, and on the unseen directions (cap_holdout) a ratio <= 1.0 (do no harm); a mesh without headroom must have both ratios <= 1.0 and is reported as 'no headroom'

gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 71's original gate is printed beside it as a reported reading and decides nothing.

Gated row per mesh: the worst of the k-means seeds on each split, for the table pick. A mesh with headroom must win on the seen directions (interleaved: ratio < 1 and CI upper < 1) and do no harm on the unseen ones (cap_holdout: ratio <= 1.0; the cap has no training view by design, so an abstaining view takes the best single). A mesh without headroom must do no harm on both.

| mesh | rule | worst seen ratio (interleaved) | worst seen CI upper | worst unseen ratio (cap_holdout) | row ok |
|---|---|---:|---:|---:|---|
| bunny | win on seen directions, do no harm on unseen | 0.95731 | 0.96802 | 0.97731 | pass |
| dragon_res4 | win on seen directions, do no harm on unseen | 0.97680 | 0.98351 | 1.00565 | fail |
| dragon_res3 | win on seen directions, do no harm on unseen | 0.99950 | 1.00002 | 1.00000 | fail |

## Original gate (original gate reading (idea 71's, not the verdict))

> for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled table-pick cost / pooled best-single-structure cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1

Would pass 1/3 meshes. Reported only: where the abstain rule sends every cap view to the best single, the ratio is exactly 1 and its strict `< 1` fails by construction.

| mesh | worst table pick / best single (cap_holdout) | worst CI upper | reading |
|---|---:|---:|---|
| bunny | 0.97731 | 0.98513 | pass |
| dragon_res4 | 1.00565 | 1.01055 | fail |
| dragon_res3 | 1.00000 | 1.00000 | fail |

## Headroom (measured first)

Per-view ceiling / best single. A unit whose training headroom is under 0.005 is marked `no headroom`: no pick can win there, and it is reported, not hidden.

| mesh | split | best single | ceiling / single, training views | ceiling / single, held-out views | mark |
|---|---|---|---:|---:|---|
| bunny | interleaved | `tinybvh` | 0.94176 | 0.94165 |  |
| bunny | cap_holdout | `uniform-grid` | 0.94712 | 0.85800 |  |
| dragon_res4 | interleaved | `default-sah` | 0.96762 | 0.96708 |  |
| dragon_res4 | cap_holdout | `default-sah` | 0.96267 | 0.99898 |  |
| dragon_res3 | interleaved | `default-sah` | 0.99344 | 0.99311 |  |
| dragon_res3 | cap_holdout | `default-sah` | 0.99237 | 0.99993 |  |

## Data density (measured first)

| mesh | split | training views | cells with training views | training views per seen cell min / median / max | held-out views | held-out views in cells with no training view |
|---|---|---:|---:|---|---:|---:|
| bunny | interleaved | 4800 | 96 of 96 | 24 / 48.0 / 90 | 1200 | 0 |
| bunny | cap_holdout | 5100 | 84 of 96 | 18 / 54.0 / 108 | 900 | 828 |
| dragon_res4 | interleaved | 4800 | 96 of 96 | 24 / 48.0 / 90 | 1200 | 0 |
| dragon_res4 | cap_holdout | 5100 | 84 of 96 | 18 / 54.0 / 108 | 900 | 828 |
| dragon_res3 | interleaved | 4800 | 96 of 96 | 24 / 48.0 / 90 | 1200 | 0 |
| dragon_res3 | cap_holdout | 5100 | 84 of 96 | 18 / 54.0 / 108 | 900 | 828 |

Training views per cluster, for idea 71's k = 64 and for the k chosen from the density (largest candidate with at least the configured views in every cluster):

| mesh | split | seed | k = 64: min / median / mean / max (empty) | chosen k | chosen k: min / median / mean / max | distances skipped by Hamerly |
|---|---|---:|---|---:|---|---:|
| bunny | interleaved | 1 | 59 / 73.5 / 75.0 / 112 (0) | 64 | 59 / 73.5 / 75.0 / 112 (0) | 0.654 |
| bunny | interleaved | 2 | 54 / 72.0 / 75.0 / 112 (0) | 64 | 54 / 72.0 / 75.0 / 112 (0) | 0.703 |
| bunny | interleaved | 3 | 51 / 75.5 / 75.0 / 112 (0) | 64 | 51 / 75.5 / 75.0 / 112 (0) | 0.669 |
| bunny | cap_holdout | 1 | 51 / 79.5 / 79.7 / 99 (0) | 64 | 51 / 79.5 / 79.7 / 99 (0) | 0.663 |
| bunny | cap_holdout | 2 | 59 / 77.0 / 79.7 / 110 (0) | 64 | 59 / 77.0 / 79.7 / 110 (0) | 0.700 |
| bunny | cap_holdout | 3 | 58 / 77.0 / 79.7 / 115 (0) | 64 | 58 / 77.0 / 79.7 / 115 (0) | 0.718 |
| dragon_res4 | interleaved | 1 | 58 / 72.5 / 75.0 / 113 (0) | 64 | 58 / 72.5 / 75.0 / 113 (0) | 0.650 |
| dragon_res4 | interleaved | 2 | 54 / 72.0 / 75.0 / 112 (0) | 64 | 54 / 72.0 / 75.0 / 112 (0) | 0.703 |
| dragon_res4 | interleaved | 3 | 51 / 75.5 / 75.0 / 112 (0) | 64 | 51 / 75.5 / 75.0 / 112 (0) | 0.669 |
| dragon_res4 | cap_holdout | 1 | 51 / 79.5 / 79.7 / 99 (0) | 64 | 51 / 79.5 / 79.7 / 99 (0) | 0.663 |
| dragon_res4 | cap_holdout | 2 | 59 / 77.0 / 79.7 / 110 (0) | 64 | 59 / 77.0 / 79.7 / 110 (0) | 0.700 |
| dragon_res4 | cap_holdout | 3 | 58 / 77.0 / 79.7 / 115 (0) | 64 | 58 / 77.0 / 79.7 / 115 (0) | 0.718 |
| dragon_res3 | interleaved | 1 | 58 / 72.5 / 75.0 / 113 (0) | 64 | 58 / 72.5 / 75.0 / 113 (0) | 0.646 |
| dragon_res3 | interleaved | 2 | 54 / 72.0 / 75.0 / 112 (0) | 64 | 54 / 72.0 / 75.0 / 112 (0) | 0.703 |
| dragon_res3 | interleaved | 3 | 51 / 75.5 / 75.0 / 112 (0) | 64 | 51 / 75.5 / 75.0 / 112 (0) | 0.669 |
| dragon_res3 | cap_holdout | 1 | 51 / 79.5 / 79.7 / 99 (0) | 64 | 51 / 79.5 / 79.7 / 99 (0) | 0.663 |
| dragon_res3 | cap_holdout | 2 | 59 / 77.0 / 79.7 / 110 (0) | 64 | 59 / 77.0 / 79.7 / 110 (0) | 0.700 |
| dragon_res3 | cap_holdout | 3 | 58 / 77.0 / 79.7 / 115 (0) | 64 | 58 / 77.0 / 79.7 / 115 (0) | 0.718 |

## Per split, seed (reported)

table = the shipped lookup (gated). exact = nearest centre per view with the same abstain rule. kmeans71 = idea 71's arm (k = 64, no abstain). Shares are of the held-out views.

| mesh | split | seed | table / best single [95 % CI] | exact / best single | kmeans71 / best single | per-view ceiling / best single | share served by a cluster | share sent to the best single | abstain share in unseen cells | abstain share in seen cells | table = exact on | table / default SAH |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 1 | 0.95428 [0.94242, 0.96533] | 0.95543 | 0.95279 | 0.94165 | 0.9733 | 0.0267 | n/a | 0.0267 | 0.9683 | 0.95177 |
| bunny | interleaved | 2 | 0.95388 [0.94143, 0.96538] | 0.95300 | 0.95285 | 0.94165 | 0.9800 | 0.0200 | n/a | 0.0200 | 0.9658 | 0.95136 |
| bunny | interleaved | 3 | 0.95731 [0.94544, 0.96802] | 0.95692 | 0.95178 | 0.94165 | 0.9517 | 0.0483 | n/a | 0.0483 | 0.9550 | 0.95479 |
| bunny | cap_holdout | 1 | 0.96950 [0.95813, 0.97974] | 0.97389 | 0.88587 | 0.85800 | 0.2211 | 0.7789 | 0.8128 | 0.3889 | 0.9544 | 1.11653 |
| bunny | cap_holdout | 2 | 0.97731 [0.96839, 0.98513] | 0.97741 | 0.87787 | 0.85800 | 0.2033 | 0.7967 | 0.8225 | 0.5000 | 0.9689 | 1.12552 |
| bunny | cap_holdout | 3 | 0.96331 [0.95156, 0.97421] | 0.96652 | 0.87155 | 0.85800 | 0.2767 | 0.7233 | 0.7657 | 0.2361 | 0.9556 | 1.10940 |
| dragon_res4 | interleaved | 1 | 0.97657 [0.96954, 0.98318] | 0.97610 | 0.97455 | 0.96708 | 0.9642 | 0.0358 | n/a | 0.0358 | 0.9725 | 0.97657 |
| dragon_res4 | interleaved | 2 | 0.97594 [0.96859, 0.98296] | 0.97598 | 0.97602 | 0.96708 | 0.9800 | 0.0200 | n/a | 0.0200 | 0.9842 | 0.97594 |
| dragon_res4 | interleaved | 3 | 0.97680 [0.96967, 0.98351] | 0.97639 | 0.97492 | 0.96708 | 0.9517 | 0.0483 | n/a | 0.0483 | 0.9775 | 0.97680 |
| dragon_res4 | cap_holdout | 1 | 1.00450 [1.00087, 1.00932] | 1.00305 | 1.02783 | 0.99898 | 0.2211 | 0.7789 | 0.8128 | 0.3889 | 0.9944 | 1.00450 |
| dragon_res4 | cap_holdout | 2 | 1.00565 [1.00170, 1.01055] | 1.00465 | 1.03146 | 0.99898 | 0.2033 | 0.7967 | 0.8225 | 0.5000 | 0.9933 | 1.00565 |
| dragon_res4 | cap_holdout | 3 | 1.00366 [1.00059, 1.00769] | 1.00336 | 1.03266 | 0.99898 | 0.2767 | 0.7233 | 0.7657 | 0.2361 | 0.9878 | 1.00366 |
| dragon_res3 | interleaved | 1 | 0.99915 [0.99853, 0.99969] | 0.99928 | 0.99928 | 0.99311 | 0.9692 | 0.0308 | n/a | 0.0308 | 0.9942 | 0.99915 |
| dragon_res3 | interleaved | 2 | 0.99918 [0.99852, 0.99976] | 0.99912 | 0.99919 | 0.99311 | 0.9800 | 0.0200 | n/a | 0.0200 | 0.9900 | 0.99918 |
| dragon_res3 | interleaved | 3 | 0.99950 [0.99892, 1.00002] | 0.99954 | 0.99951 | 0.99311 | 0.9517 | 0.0483 | n/a | 0.0483 | 0.9900 | 0.99950 |
| dragon_res3 | cap_holdout | 1 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0.2211 | 0.7789 | 0.8128 | 0.3889 | 1.0000 | 1.00000 |
| dragon_res3 | cap_holdout | 2 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0.2033 | 0.7967 | 0.8225 | 0.5000 | 1.0000 | 1.00000 |
| dragon_res3 | cap_holdout | 3 | 1.00000 [1.00000, 1.00000] | 1.00000 | 1.00000 | 0.99993 | 0.2767 | 0.7233 | 0.7657 | 0.2361 | 1.0000 | 1.00000 |

## Lookup timed and counted (reported beside the gate)

Median ns per view from idea 141's tool (`nosp_x141_decision_timing`), on the held-out views, at seed 1. `centre loop` is the nearest-centre distance loop the table replaces (knn:1 over the centres; it has no abstain test, so it is a lower bound of the exact arm's decision). The counted ratio is (walk + decision) / (best single's walk + the constant arm's time), with each view's counted cost priced at its structure's recorded time per unit (idea 55, bunny only; the default SAH priced as flatbvh-sah).

| mesh | split | table lookup ns | centre loop ns | constant ns | walk ratio (time-priced) | counted ratio, table | decision share of the frame | counted ratio, centre loop | float32 picks that differ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | interleaved | 22.5 | 238.4 | 0.9 | 1.15527 | 1.15531 | 0.000031 | 1.15518 | 0 |
| bunny | cap_holdout | 22.6 | 228.8 | 1.0 | 0.91880 | 0.91882 | 0.000023 | 0.92869 | 0 |
| dragon_res4 | interleaved | 22.2 | 237.0 | 0.9 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res4 | cap_holdout | 22.6 | 228.1 | 1.1 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res3 | interleaved | 22.4 | 238.2 | 1.0 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |
| dragon_res3 | cap_holdout | 22.4 | 228.9 | 1.0 | not timed: no recorded time per unit | n/a | n/a | n/a | 0 |

## What this does not say

- The memory of the eight structures and their one-time builds are **not counted**. The table itself is 9216 int32 entries.
- Costs are counted composites from idea 65's recorded per-view costs, not timed. Only the bunny has a time-priced reading; the dragons' lookup time is measured but their walk is not priced.
- The per-view ceiling is found by trying every column on the same views. No pick can beat it.
- The baseline is the best single column, chosen on the training views; it is one of the table's own answers.
- k, the abstain factor and the table size are fixed in the config before any run and never tuned on held-out views.
