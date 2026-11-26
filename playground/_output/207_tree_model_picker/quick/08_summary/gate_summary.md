# 207_tree_model_picker - summary (quick run)

gate: idea 207, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new directions in the cap, not the views idea 188 or idea 201 read): on high_depth_complexity, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. The gated arm is the one tree arm chosen on inner-cap rows before any fresh view is scored. Every one of the three seeds of that arm must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated. Tree models: CPU, fitted in the tabular environment.

Gated arm (chosen on inner-cap rows before any fresh view was scored): **gbt_rerank**. Mean inner ratio by arm: rf_pick 0.97979, rf_cost 0.98231, gbt_pick 0.98008, gbt_rerank 0.97952.

## Pick time, model size and training time per arm (native CPU, batch 1; p50 us)

Feature build = the 8 view features (for gbt_rerank also the 8-nearest search and the pair features). Model evaluation = the tree walks and the reduction; the p50 of the model part is the full pick minus the build (a difference of two p50s, reported as such).

| mesh | arm | build p50 us | pick p50 us | pick p95 us | build share | model share | ratio vs SAH (worst seed) | model bytes | knn-table bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | rf_pick | 0.041 | 1.264 | 1.514 | 0.03 | 0.97 | 0.94580 | 607124 | 1566732 |
| high_depth_complexity | rf_cost | 0.041 | 3.482 | 5.402 | 0.01 | 0.99 | 1.01241 | 31284680 | 1566732 |
| high_depth_complexity | gbt_pick | 0.041 | 0.766 | 0.859 | 0.05 | 0.95 | 0.94580 | 44576 | 1566732 |
| high_depth_complexity | gbt_rerank | 5.032 | 7.479 | 9.829 | 0.67 | 0.33 | 0.94882 | 47436 | 1566732 |
| high_depth_complexity | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 6.996 | - | - | - | 0.94977 | - | 1566732 |

- high_depth_complexity: the gated arm gbt_rerank is -1.67 points against the reference knn75; the part that decides here is the quality of the pick.
| elongated_diagonal | rf_pick | 0.040 | 5.443 | 7.605 | 0.01 | 0.99 | 0.99643 | 12923304 | 1566732 |
| elongated_diagonal | rf_cost | 0.041 | 2.485 | 2.993 | 0.02 | 0.98 | 0.99106 | 28243460 | 1566732 |
| elongated_diagonal | gbt_pick | 0.041 | 45.435 | 52.064 | 0.00 | 1.00 | 0.99418 | 842664 | 1566732 |
| elongated_diagonal | gbt_rerank | 4.975 | 9.604 | 10.835 | 0.52 | 0.48 | 0.98923 | 47436 | 1566732 |
| elongated_diagonal | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.814 | - | - | - | 0.98915 | - | 1566732 |

- elongated_diagonal: the gated arm gbt_rerank is -0.27 points against the reference knn75; the part that decides here is the pick time share.
| ellipsoid_cluster | rf_pick | 0.041 | 2.735 | 3.129 | 0.01 | 0.99 | 0.98122 | 3052624 | 1566732 |
| ellipsoid_cluster | rf_cost | 0.041 | 3.366 | 4.727 | 0.01 | 0.99 | 0.99602 | 28477064 | 1566732 |
| ellipsoid_cluster | gbt_pick | 0.041 | 2.603 | 3.802 | 0.02 | 0.98 | 0.98028 | 131758 | 1566732 |
| ellipsoid_cluster | gbt_rerank | 4.985 | 8.429 | 9.718 | 0.59 | 0.41 | 0.99193 | 47436 | 1566732 |
| ellipsoid_cluster | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.591 | - | - | - | 0.99139 | - | 1566732 |

- ellipsoid_cluster: the gated arm gbt_rerank is -1.18 points against the reference knn75; the part that decides here is the quality of the pick.

## Training (CPU seconds, grid plus refit, per arm and mesh)

- rf_pick: 68.2 s in total over 3 meshes
- rf_cost: 74.2 s in total over 3 meshes
- gbt_pick: 53.1 s in total over 3 meshes
- gbt_rerank: 12.4 s in total over 3 meshes

## Gate

Quick run: wiring only, never a verdict.