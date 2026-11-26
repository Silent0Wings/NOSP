# 201_rbf_tree_picker - summary (quick run)

gate: idea 201, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new directions in the cap, not the views idea 188 read twice): on high_depth_complexity, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. Every one of the three seeds of the radial basis network must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated.

Chosen K (inner cap only): 32. Capped fits (reported only): {'high_depth_complexity': 0, 'elongated_diagonal': 0, 'ellipsoid_cluster': 0}.

## Pick time and model size per mesh (native CPU, batch 1; p50 us)

The radial basis pick is timed as one unit (feature build, blend, argmin); its parts are not timed separately. The kNN is idea 188's native tool on the same queries, or recorded, as stated.

| mesh | arm | pick p50 us | pick p95 us | counted cost per view | ratio vs SAH | model bytes | share of traversal estimate |
|---|---|---:|---:|---:|---:|---:|---|
| high_depth_complexity | rbf_full | 1.170 | 1.188 | 36324.9 | 1.02556 | 20444 | 0.0040 |
| high_depth_complexity | rbf_top8 | 0.888 | 0.905 | 36324.9 | 1.02556 | 20444 | 0.0030 |
| high_depth_complexity | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 6.708 | 6.960 | 33791.2 | 0.95403 | 1566732 | 0.0228 |

- high_depth_complexity: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| elongated_diagonal | rbf_full | 1.168 | 1.189 | 19294.7 | 0.98656 | 18728 | no timed traversal on record |
| elongated_diagonal | rbf_top8 | 0.798 | 0.827 | 19294.7 | 0.98656 | 18728 | no timed traversal on record |
| elongated_diagonal | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.438 | 8.208 | 19317.1 | 0.98770 | 1566732 | no timed traversal on record |

- elongated_diagonal: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| ellipsoid_cluster | rbf_full | 1.111 | 1.139 | 34110.4 | 0.96821 | 18596 | no timed traversal on record |
| ellipsoid_cluster | rbf_top8 | 0.804 | 0.833 | 34105.7 | 0.96807 | 18596 | no timed traversal on record |
| ellipsoid_cluster | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.069 | 7.942 | 34846.1 | 0.98909 | 1566732 | no timed traversal on record |

- ellipsoid_cluster: pick quality decides the result. Top-8 shortcut agrees with the full blend on 0.9907 of views.

## GPU inference (reported, never gated)

| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native rbf_full p50 us | faster at batch 1 |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 573.5 | 630.9 | 2.62 | 1.170 | CPU native |
| elongated_diagonal | 572.6 | 630.5 | 2.64 | 1.168 | CPU native |
| ellipsoid_cluster | 545.9 | 608.7 | 2.55 | 1.111 | CPU native |

## Gate

Quick run: wiring only, never a verdict.