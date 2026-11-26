# 207_tree_model_picker - summary (full run)

gate: idea 207, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new directions in the cap, not the views idea 188 or idea 201 read): on high_depth_complexity, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. The gated arm is the one tree arm chosen on inner-cap rows before any fresh view is scored. Every one of the three seeds of that arm must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated. Tree models: CPU, fitted in the tabular environment.

Gated arm (chosen on inner-cap rows before any fresh view was scored): **gbt_rerank**. Mean inner ratio by arm: rf_pick 0.95850, rf_cost 0.95928, gbt_pick 0.95957, gbt_rerank 0.95813.

## Pick time, model size and training time per arm (native CPU, batch 1; p50 us)

Feature build = the 8 view features (for gbt_rerank also the 8-nearest search and the pair features). Model evaluation = the tree walks and the reduction; the p50 of the model part is the full pick minus the build (a difference of two p50s, reported as such).

| mesh | arm | build p50 us | pick p50 us | pick p95 us | build share | model share | ratio vs SAH (worst seed) | model bytes | knn-table bytes |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| high_depth_complexity | rf_pick | 0.061 | 1.274 | 1.650 | 0.05 | 0.95 | 0.94580 | 607124 | 1566732 |
| high_depth_complexity | rf_cost | 0.041 | 3.892 | 6.074 | 0.01 | 0.99 | 1.01241 | 31284680 | 1566732 |
| high_depth_complexity | gbt_pick | 0.041 | 0.745 | 0.855 | 0.06 | 0.94 | 0.94580 | 44576 | 1566732 |
| high_depth_complexity | gbt_rerank | 5.102 | 7.409 | 8.949 | 0.69 | 0.31 | 0.94882 | 47436 | 1566732 |
| high_depth_complexity | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 6.705 | - | - | - | 0.94977 | - | 1566732 |

- high_depth_complexity: the gated arm gbt_rerank is -1.67 points against the reference knn75; the part that decides here is the quality of the pick.
| elongated_diagonal | rf_pick | 0.040 | 5.568 | 8.027 | 0.01 | 0.99 | 0.99643 | 12923304 | 1566732 |
| elongated_diagonal | rf_cost | 0.040 | 2.475 | 2.785 | 0.02 | 0.98 | 0.99106 | 28243460 | 1566732 |
| elongated_diagonal | gbt_pick | 0.041 | 44.531 | 47.368 | 0.00 | 1.00 | 0.99418 | 842664 | 1566732 |
| elongated_diagonal | gbt_rerank | 4.996 | 9.510 | 10.472 | 0.53 | 0.47 | 0.98923 | 47436 | 1566732 |
| elongated_diagonal | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.711 | - | - | - | 0.98915 | - | 1566732 |

- elongated_diagonal: the gated arm gbt_rerank is -0.27 points against the reference knn75; the part that decides here is the pick time share.
| ellipsoid_cluster | rf_pick | 0.041 | 2.725 | 2.936 | 0.01 | 0.99 | 0.98122 | 3052624 | 1566732 |
| ellipsoid_cluster | rf_cost | 0.041 | 3.559 | 5.278 | 0.01 | 0.99 | 0.99602 | 28477064 | 1566732 |
| ellipsoid_cluster | gbt_pick | 0.041 | 2.637 | 3.085 | 0.02 | 0.98 | 0.98028 | 131758 | 1566732 |
| ellipsoid_cluster | gbt_rerank | 5.122 | 8.673 | 11.412 | 0.59 | 0.41 | 0.99193 | 47436 | 1566732 |
| ellipsoid_cluster | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.765 | - | - | - | 0.99139 | - | 1566732 |

- ellipsoid_cluster: the gated arm gbt_rerank is -1.18 points against the reference knn75; the part that decides here is the quality of the pick.
| curved_torus | rf_pick | 0.041 | 3.152 | 4.241 | 0.01 | 0.99 | 0.97890 | 8300660 | 1566732 |
| curved_torus | rf_cost | 0.041 | 2.911 | 3.831 | 0.01 | 0.99 | 0.98147 | 28477064 | 1566732 |
| curved_torus | gbt_pick | 0.045 | 14.177 | 16.368 | 0.00 | 1.00 | 0.97850 | 473962 | 1566732 |
| curved_torus | gbt_rerank | 4.939 | 12.254 | 13.794 | 0.40 | 0.60 | 0.96734 | 94836 | 1566732 |
| curved_torus | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.468 | - | - | - | 0.95679 | - | 1566732 |

- curved_torus: the gated arm gbt_rerank is -1.52 points against the reference knn75; the part that decides here is the quality of the pick.
| suzane_lvl_1 | rf_pick | 0.041 | 4.914 | 6.465 | 0.01 | 0.99 | 0.97541 | 13635344 | 1566732 |
| suzane_lvl_1 | rf_cost | 0.041 | 3.069 | 3.870 | 0.01 | 0.99 | 0.95402 | 24666728 | 1566732 |
| suzane_lvl_1 | gbt_pick | 0.041 | 1.202 | 1.419 | 0.03 | 0.97 | 0.95291 | 124172 | 1566732 |
| suzane_lvl_1 | gbt_rerank | 4.875 | 10.171 | 14.753 | 0.48 | 0.52 | 0.94621 | 47436 | 1566732 |
| suzane_lvl_1 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.822 | - | - | - | 0.94837 | - | 1566732 |

- suzane_lvl_1: the gated arm gbt_rerank is -0.50 points against the reference knn75; the part that decides here is the pick time share.
| bunny | rf_pick | 0.041 | 3.932 | 5.302 | 0.01 | 0.99 | 0.97706 | 4863112 | 1566732 |
| bunny | rf_cost | 0.041 | 3.381 | 4.553 | 0.01 | 0.99 | 0.97282 | 25669448 | 1566732 |
| bunny | gbt_pick | 0.043 | 58.302 | 64.789 | 0.00 | 1.00 | 0.97783 | 2624324 | 1566732 |
| bunny | gbt_rerank | 4.946 | 10.366 | 12.924 | 0.48 | 0.52 | 0.97133 | 47436 | 1566732 |
| bunny | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.758 | - | - | - | 0.97176 | - | 1566732 |

- bunny: the gated arm gbt_rerank is +0.04 points against the reference knn_refit; the part that decides here is the pick time share.
| dragon_res4 | rf_pick | 0.041 | 3.661 | 4.230 | 0.01 | 0.99 | 0.96702 | 3804768 | 1566732 |
| dragon_res4 | rf_cost | 0.042 | 2.382 | 2.858 | 0.02 | 0.98 | 0.96716 | 4819792 | 1566732 |
| dragon_res4 | gbt_pick | 0.041 | 4.699 | 5.838 | 0.01 | 0.99 | 0.97439 | 179124 | 1566732 |
| dragon_res4 | gbt_rerank | 4.952 | 9.708 | 10.539 | 0.51 | 0.49 | 0.96608 | 47436 | 1566732 |
| dragon_res4 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.796 | - | - | - | 0.96549 | - | 1566732 |

- dragon_res4: the gated arm gbt_rerank is -0.13 points against the reference knn_refit_all; the part that decides here is the pick time share.
| dragon_res3 | rf_pick | 0.041 | 3.873 | 4.806 | 0.01 | 0.99 | 0.98402 | 3968688 | 1566732 |
| dragon_res3 | rf_cost | 0.041 | 3.353 | 4.438 | 0.01 | 0.99 | 0.97770 | 23664008 | 1566732 |
| dragon_res3 | gbt_pick | 0.041 | 42.511 | 45.613 | 0.00 | 1.00 | 0.97661 | 740058 | 1566732 |
| dragon_res3 | gbt_rerank | 5.018 | 10.041 | 11.327 | 0.50 | 0.50 | 0.97718 | 47436 | 1566732 |
| dragon_res3 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 11.717 | - | - | - | 0.97671 | - | 1566732 |

- dragon_res3: the gated arm gbt_rerank is -0.12 points against the reference knn_refit_all; the part that decides here is the pick time share.
| crytek_sponza | rf_pick | 0.041 | 1.688 | 2.841 | 0.02 | 0.98 | 0.84659 | 1096544 | 1566732 |
| crytek_sponza | rf_cost | 0.066 | 1.424 | 2.381 | 0.05 | 0.95 | 0.84659 | 1933652 | 1566732 |
| crytek_sponza | gbt_pick | 0.042 | 9.103 | 12.507 | 0.00 | 1.00 | 0.84663 | 369036 | 1566732 |
| crytek_sponza | gbt_rerank | 5.071 | 6.664 | 8.534 | 0.76 | 0.24 | 0.84660 | 47436 | 1566732 |
| crytek_sponza | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | - | 7.570 | - | - | - | 0.84714 | - | 1566732 |

- crytek_sponza: the gated arm gbt_rerank is +0.00 points against the reference knn_refit_all; the part that decides here is the pick time share.

## Training (CPU seconds, grid plus refit, per arm and mesh)

- rf_pick: 216.5 s in total over 9 meshes
- rf_cost: 167.6 s in total over 9 meshes
- gbt_pick: 161.5 s in total over 9 meshes
- gbt_rerank: 38.0 s in total over 9 meshes

## Gate

Decision: FAIL. One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated. Tree models: CPU, fitted in the tabular environment.