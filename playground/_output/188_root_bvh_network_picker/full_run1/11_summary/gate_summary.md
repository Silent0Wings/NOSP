# 188_root_bvh_network_picker - summary (full run)

gate: idea 188, gate A (plan section 8; the owner's choice of 2026-11-25): on high_depth_complexity, cap_holdout, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. Every one of the three seeds of the learned picker must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.

## Breakdown per pick (native CPU, batch 1; p50 us)

The kNN is charged only the 4-feature build it needs. The table charges no feature build: it reads the network's picks at the 1440 rig poses, not a picker for new poses.

| mesh | arm | feature build | inference | total | counted cost per view | SAH per view | ratio vs SAH | share of traversal estimate |
|---|---|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | knn_refit | 0.00 | 6.78 | 6.78 | 34036.8 | 35501.1 | 0.95876 | 0.023 |
| high_depth_complexity | picker_mlp | 0.00 | 5.84 | 5.85 | 36588.6 | 35501.1 | 1.03063 | 0.020 |
| high_depth_complexity | linear | 0.00 | 0.43 | 0.43 | 37791.5 | 35501.1 | 1.06452 | 0.001 |
| high_depth_complexity | table | 0.00 | 0.00 | 0.00 | 35378.0 | 35501.1 | 0.99653 | 0.000 |

- high_depth_complexity: neither pick quality nor pick time decides the result at this size.
| elongated_diagonal | knn_refit | 0.00 | 7.43 | 7.43 | 19210.0 | 19464.9 | 0.98690 | no timed traversal on record |
| elongated_diagonal | picker_mlp | 0.00 | 5.58 | 5.58 | 19351.8 | 19464.9 | 0.99419 | no timed traversal on record |
| elongated_diagonal | linear | 0.00 | 0.40 | 0.41 | 19129.8 | 19464.9 | 0.98278 | no timed traversal on record |
| elongated_diagonal | table | 0.00 | 0.00 | 0.00 | 19225.1 | 19464.9 | 0.98768 | no timed traversal on record |

- elongated_diagonal: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| ellipsoid_cluster | knn_refit | 0.00 | 7.32 | 7.33 | 34817.0 | 35317.1 | 0.98584 | no timed traversal on record |
| ellipsoid_cluster | picker_mlp | 0.00 | 5.47 | 5.48 | 35729.4 | 35317.1 | 1.01168 | no timed traversal on record |
| ellipsoid_cluster | linear | 0.00 | 0.40 | 0.40 | 34692.2 | 35317.1 | 0.98231 | no timed traversal on record |
| ellipsoid_cluster | table | 0.00 | 0.00 | 0.00 | 34605.3 | 35317.1 | 0.97985 | no timed traversal on record |

- ellipsoid_cluster: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| curved_torus | knn_refit | 0.00 | 7.18 | 7.19 | 42741.7 | 44628.7 | 0.95772 | 0.017 |
| curved_torus | picker_mlp | 0.00 | 5.45 | 5.46 | 44702.3 | 44628.7 | 1.00165 | 0.013 |
| curved_torus | linear | 0.00 | 0.39 | 0.40 | 42636.1 | 44628.7 | 0.95535 | 0.001 |
| curved_torus | table | 0.00 | 0.00 | 0.00 | 44026.4 | 44628.7 | 0.98651 | 0.000 |

- curved_torus: neither pick quality nor pick time decides the result at this size.
| suzane_lvl_1 | knn_refit | 0.00 | 7.57 | 7.58 | 44950.8 | 47288.0 | 0.95058 | 0.016 |
| suzane_lvl_1 | picker_mlp | 0.00 | 5.03 | 5.03 | 45665.4 | 47288.0 | 0.96569 | 0.011 |
| suzane_lvl_1 | linear | 0.00 | 0.36 | 0.36 | 45798.1 | 47288.0 | 0.96849 | 0.001 |
| suzane_lvl_1 | table | 0.00 | 0.00 | 0.00 | 45665.4 | 47288.0 | 0.96569 | 0.000 |

- suzane_lvl_1: neither pick quality nor pick time decides the result at this size.
| bunny | knn_refit | 0.00 | 7.63 | 7.63 | 50772.3 | 52070.7 | 0.97506 | no timed traversal on record |
| bunny | picker_mlp | 0.00 | 5.15 | 5.16 | 51618.0 | 52070.7 | 0.99131 | no timed traversal on record |
| bunny | linear | 0.00 | 0.36 | 0.37 | 50857.3 | 52070.7 | 0.97670 | no timed traversal on record |
| bunny | table | 0.00 | 0.00 | 0.00 | 51618.0 | 52070.7 | 0.99131 | no timed traversal on record |

- bunny: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| dragon_res4 | knn_refit | 0.00 | 7.70 | 7.71 | 44728.2 | 46283.3 | 0.96640 | no timed traversal on record |
| dragon_res4 | picker_mlp | 0.00 | 4.86 | 4.86 | 45374.7 | 46283.3 | 0.98037 | no timed traversal on record |
| dragon_res4 | linear | 0.00 | 0.34 | 0.34 | 44904.9 | 46283.3 | 0.97022 | no timed traversal on record |
| dragon_res4 | table | 0.00 | 0.00 | 0.00 | 45088.6 | 46283.3 | 0.97419 | no timed traversal on record |

- dragon_res4: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| dragon_res3 | knn_refit | 0.00 | 10.96 | 10.96 | 50023.0 | 51242.8 | 0.97620 | no timed traversal on record |
| dragon_res3 | picker_mlp | 0.00 | 4.93 | 4.94 | 50505.9 | 51242.8 | 0.98562 | no timed traversal on record |
| dragon_res3 | linear | 0.00 | 0.33 | 0.34 | 50028.4 | 51242.8 | 0.97630 | no timed traversal on record |
| dragon_res3 | table | 0.00 | 0.00 | 0.00 | 50505.9 | 51242.8 | 0.98562 | no timed traversal on record |

- dragon_res3: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| crytek_sponza | knn_refit | 0.00 | 7.43 | 7.43 | 89019.5 | 105648.7 | 0.84260 | no timed traversal on record |
| crytek_sponza | picker_mlp | 0.01 | 4.04 | 4.04 | 99571.2 | 105648.7 | 0.94247 | no timed traversal on record |
| crytek_sponza | linear | 0.01 | 0.24 | 0.25 | 98620.8 | 105648.7 | 0.93348 | no timed traversal on record |
| crytek_sponza | table | 0.00 | 0.00 | 0.00 | 90374.7 | 105648.7 | 0.85543 | no timed traversal on record |

- crytek_sponza: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.

Traversal is counted (composite of node and triangle tests); it is not timed by this flow. The share column divides pick time by an estimate of per-view traversal time from idea 81's record, which covers only the meshes in that record.

## GPU inference (reported, never gated)

| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native MLP p50 us | faster at batch 1 |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 392.4 | 422.2 | 2.06 | 5.84 | CPU native |
| elongated_diagonal | 383.5 | 417.7 | 1.87 | 5.58 | CPU native |
| ellipsoid_cluster | 385.8 | 432.7 | 2.06 | 5.47 | CPU native |
| curved_torus | 388.8 | 420.8 | 1.91 | 5.45 | CPU native |
| suzane_lvl_1 | 383.3 | 409.0 | 1.90 | 5.03 | CPU native |
| bunny | 384.4 | 421.6 | 1.97 | 5.15 | CPU native |
| dragon_res4 | 383.7 | 405.7 | 1.93 | 4.86 | CPU native |
| dragon_res3 | 387.3 | 434.4 | 1.73 | 4.93 | CPU native |
| crytek_sponza | 381.0 | 424.6 | 1.82 | 4.04 | CPU native |

## Gate

Decision: FAIL. One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.