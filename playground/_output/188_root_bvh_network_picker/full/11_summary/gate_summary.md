# 188_root_bvh_network_picker - summary (full run)

gate: idea 188, gate A (plan section 8; the owner's choice of 2026-11-25): on high_depth_complexity, cap_holdout, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. Every one of the three seeds of the learned picker must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.

## Breakdown per pick (native CPU, batch 1; p50 us)

The kNN is charged only the 4-feature build it needs. The table charges no feature build: it reads the network's picks at the 1440 rig poses, not a picker for new poses.

| mesh | arm | feature build | inference | total | counted cost per view | SAH per view | ratio vs SAH | share of traversal estimate |
|---|---|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | knn_refit | 0.00 | 6.84 | 6.84 | 34036.8 | 35501.1 | 0.95876 | 0.023 |
| high_depth_complexity | picker_mlp | 0.00 | 5.88 | 5.89 | 36367.8 | 35501.1 | 1.02442 | 0.020 |
| high_depth_complexity | linear | 0.00 | 0.30 | 0.30 | 35524.8 | 35501.1 | 1.00067 | 0.001 |
| high_depth_complexity | table | 0.00 | 0.00 | 0.00 | 35414.5 | 35501.1 | 0.99756 | 0.000 |

- high_depth_complexity: neither pick quality nor pick time decides the result at this size.
| elongated_diagonal | knn_refit | 0.00 | 7.52 | 7.53 | 19210.0 | 19464.9 | 0.98690 | no timed traversal on record |
| elongated_diagonal | picker_mlp | 0.00 | 5.54 | 5.54 | 19239.3 | 19464.9 | 0.98841 | no timed traversal on record |
| elongated_diagonal | linear | 0.00 | 0.28 | 0.28 | 19610.7 | 19464.9 | 1.00749 | no timed traversal on record |
| elongated_diagonal | table | 0.00 | 0.00 | 0.00 | 19167.5 | 19464.9 | 0.98472 | no timed traversal on record |

- elongated_diagonal: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| ellipsoid_cluster | knn_refit | 0.00 | 6.98 | 6.99 | 34817.0 | 35317.1 | 0.98584 | no timed traversal on record |
| ellipsoid_cluster | picker_mlp | 0.00 | 5.48 | 5.48 | 34575.2 | 35317.1 | 0.97900 | no timed traversal on record |
| ellipsoid_cluster | linear | 0.00 | 0.25 | 0.26 | 35002.4 | 35317.1 | 0.99109 | no timed traversal on record |
| ellipsoid_cluster | table | 0.00 | 0.00 | 0.00 | 34575.2 | 35317.1 | 0.97900 | no timed traversal on record |

- ellipsoid_cluster: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| curved_torus | knn_refit | 0.00 | 7.26 | 7.26 | 42741.7 | 44628.7 | 0.95772 | 0.017 |
| curved_torus | picker_mlp | 0.00 | 5.41 | 5.42 | 43807.1 | 44628.7 | 0.98159 | 0.013 |
| curved_torus | linear | 0.00 | 0.26 | 0.26 | 45296.7 | 44628.7 | 1.01497 | 0.001 |
| curved_torus | table | 0.00 | 0.00 | 0.00 | 43807.1 | 44628.7 | 0.98159 | 0.000 |

- curved_torus: neither pick quality nor pick time decides the result at this size.
| suzane_lvl_1 | knn_refit | 0.00 | 7.36 | 7.36 | 44950.8 | 47288.0 | 0.95058 | 0.016 |
| suzane_lvl_1 | picker_mlp | 0.00 | 4.92 | 4.93 | 44691.3 | 47288.0 | 0.94509 | 0.010 |
| suzane_lvl_1 | linear | 0.00 | 0.23 | 0.23 | 45680.6 | 47288.0 | 0.96601 | 0.001 |
| suzane_lvl_1 | table | 0.00 | 0.00 | 0.00 | 44423.3 | 47288.0 | 0.93942 | 0.000 |

- suzane_lvl_1: neither pick quality nor pick time decides the result at this size.
| bunny | knn_refit | 0.00 | 7.74 | 7.74 | 50772.3 | 52070.7 | 0.97506 | no timed traversal on record |
| bunny | picker_mlp | 0.00 | 5.06 | 5.06 | 51120.7 | 52070.7 | 0.98176 | no timed traversal on record |
| bunny | linear | 0.00 | 0.23 | 0.24 | 51237.2 | 52070.7 | 0.98399 | no timed traversal on record |
| bunny | table | 0.00 | 0.00 | 0.00 | 51055.1 | 52070.7 | 0.98049 | no timed traversal on record |

- bunny: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| dragon_res4 | knn_refit | 0.00 | 7.45 | 7.45 | 44728.2 | 46283.3 | 0.96640 | no timed traversal on record |
| dragon_res4 | picker_mlp | 0.00 | 4.84 | 4.84 | 44985.9 | 46283.3 | 0.97197 | no timed traversal on record |
| dragon_res4 | linear | 0.00 | 0.21 | 0.22 | 45128.5 | 46283.3 | 0.97505 | no timed traversal on record |
| dragon_res4 | table | 0.00 | 0.00 | 0.00 | 44867.6 | 46283.3 | 0.96941 | no timed traversal on record |

- dragon_res4: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| dragon_res3 | knn_refit | 0.00 | 10.75 | 10.75 | 50023.0 | 51242.8 | 0.97620 | no timed traversal on record |
| dragon_res3 | picker_mlp | 0.00 | 4.82 | 4.82 | 50133.0 | 51242.8 | 0.97834 | no timed traversal on record |
| dragon_res3 | linear | 0.00 | 0.22 | 0.22 | 50385.4 | 51242.8 | 0.98327 | no timed traversal on record |
| dragon_res3 | table | 0.00 | 0.00 | 0.00 | 50133.0 | 51242.8 | 0.97834 | no timed traversal on record |

- dragon_res3: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| crytek_sponza | knn_refit | 0.00 | 7.27 | 7.27 | 89019.5 | 105648.7 | 0.84260 | no timed traversal on record |
| crytek_sponza | picker_mlp | 0.00 | 3.96 | 3.96 | 94072.8 | 105648.7 | 0.89043 | no timed traversal on record |
| crytek_sponza | linear | 0.00 | 0.16 | 0.16 | 101736.7 | 105648.7 | 0.96297 | no timed traversal on record |
| crytek_sponza | table | 0.00 | 0.00 | 0.00 | 94072.8 | 105648.7 | 0.89043 | no timed traversal on record |

- crytek_sponza: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.

Traversal is counted (composite of node and triangle tests); it is not timed by this flow. The share column divides pick time by an estimate of per-view traversal time from idea 81's record, which covers only the meshes in that record.

## GPU inference (reported, never gated)

| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native MLP p50 us | faster at batch 1 |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 395.5 | 432.9 | 1.96 | 5.88 | CPU native |
| elongated_diagonal | 393.2 | 421.3 | 1.83 | 5.54 | CPU native |
| ellipsoid_cluster | 392.1 | 416.4 | 2.06 | 5.48 | CPU native |
| curved_torus | 393.6 | 441.8 | 1.85 | 5.41 | CPU native |
| suzane_lvl_1 | 386.5 | 420.9 | 1.89 | 4.92 | CPU native |
| bunny | 383.7 | 414.5 | 2.01 | 5.06 | CPU native |
| dragon_res4 | 385.8 | 437.8 | 1.96 | 4.84 | CPU native |
| dragon_res3 | 384.4 | 409.7 | 1.80 | 4.82 | CPU native |
| crytek_sponza | 380.7 | 404.4 | 1.69 | 3.96 | CPU native |

## Gate

Decision: FAIL. One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.