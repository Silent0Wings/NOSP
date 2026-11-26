# 188_root_bvh_network_picker - summary (quick run)

gate: idea 188, gate A (plan section 8; the owner's choice of 2026-11-25): on high_depth_complexity, cap_holdout, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. Every one of the three seeds of the learned picker must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight. Counted cost only for the gate; traversal is not timed. Inference is timed in native code (CPU) and reported, not gated.

## Breakdown per pick (native CPU, batch 1; p50 us)

The kNN is charged only the 4-feature build it needs. The table charges no feature build: it reads the network's picks at the 1440 rig poses, not a picker for new poses.

| mesh | arm | feature build | inference | total | counted cost per view | SAH per view | ratio vs SAH | share of traversal estimate |
|---|---|---:|---:|---:|---:|---:|---:|---|
| high_depth_complexity | knn_refit | 0.00 | 6.74 | 6.74 | 34036.8 | 35501.1 | 0.95876 | 0.023 |
| high_depth_complexity | picker_mlp | 0.00 | 5.90 | 5.91 | 34965.9 | 35501.1 | 0.98492 | 0.020 |
| high_depth_complexity | linear | 0.00 | 0.29 | 0.30 | 35524.8 | 35501.1 | 1.00067 | 0.001 |
| high_depth_complexity | table | 0.00 | 0.00 | 0.00 | 34965.9 | 35501.1 | 0.98492 | 0.000 |

- high_depth_complexity: neither pick quality nor pick time decides the result at this size.
| elongated_diagonal | knn_refit | 0.00 | 7.47 | 7.47 | 19210.0 | 19464.9 | 0.98690 | no timed traversal on record |
| elongated_diagonal | picker_mlp | 0.00 | 5.50 | 5.50 | 19193.8 | 19464.9 | 0.98607 | no timed traversal on record |
| elongated_diagonal | linear | 0.00 | 0.26 | 0.26 | 19610.7 | 19464.9 | 1.00749 | no timed traversal on record |
| elongated_diagonal | table | 0.00 | 0.00 | 0.00 | 19193.8 | 19464.9 | 0.98607 | no timed traversal on record |

- elongated_diagonal: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.
| ellipsoid_cluster | knn_refit | 0.00 | 7.07 | 7.07 | 34817.0 | 35317.1 | 0.98584 | no timed traversal on record |
| ellipsoid_cluster | picker_mlp | 0.00 | 5.45 | 5.46 | 34586.9 | 35317.1 | 0.97933 | no timed traversal on record |
| ellipsoid_cluster | linear | 0.00 | 0.25 | 0.26 | 35002.4 | 35317.1 | 0.99109 | no timed traversal on record |
| ellipsoid_cluster | table | 0.00 | 0.00 | 0.00 | 34586.9 | 35317.1 | 0.97933 | no timed traversal on record |

- ellipsoid_cluster: neither pick quality nor pick time decides the result at this size. No timed traversal on record for this mesh, so the share is not stated.

Traversal is counted (composite of node and triangle tests); it is not timed by this flow. The share column divides pick time by an estimate of per-view traversal time from idea 81's record, which covers only the meshes in that record.

## GPU inference (reported, never gated)

| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native MLP p50 us | faster at batch 1 |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 395.3 | 430.8 | 2.06 | 5.90 | CPU native |
| elongated_diagonal | 387.8 | 417.0 | 1.92 | 5.50 | CPU native |
| ellipsoid_cluster | 388.9 | 415.4 | 1.89 | 5.45 | CPU native |

## Gate

Quick run: wiring only, never a verdict.