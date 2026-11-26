# 201_rbf_tree_picker - summary (full run)

gate: idea 201, gate A (idea 188's gate A, plan section 8; rule unchanged), on FRESH held-out cap views (new directions in the cap, not the views idea 188 read twice): on high_depth_complexity, the reference is the lowest cap ratio of three kNNs: idea 75's frozen kNN, the kNN refitted on the same views (train minus inner cap, plus dense), and the kNN fitted on all training rows plus dense, each with the same tuned k, beta and lam. Every one of the three seeds of the radial basis network must have pooled cost / pooled default SAH cost below that reference, the 95 % paired bootstrap upper end of (picker minus reference) over whole directions below 0, and at least 30 % of the reference-to-oracle gap closed. On each of the other eight meshes every seed must be no more than 0.2 points above that reference. This must hold for every mesh of the nine.

One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated.

Chosen K (inner cap only): 256. Capped fits (reported only): {'high_depth_complexity': 0, 'elongated_diagonal': 0, 'ellipsoid_cluster': 0, 'curved_torus': 0, 'suzane_lvl_1': 0, 'bunny': 0, 'dragon_res4': 0, 'dragon_res3': 0, 'crytek_sponza': 0}.

## Pick time and model size per mesh (native CPU, batch 1; p50 us)

The radial basis pick is timed as one unit (feature build, blend, argmin); its parts are not timed separately. The kNN is idea 188's native tool on the same queries, or recorded, as stated.

| mesh | arm | pick p50 us | pick p95 us | counted cost per view | ratio vs SAH | model bytes | share of traversal estimate |
|---|---|---:|---:|---:|---:|---:|---|
| high_depth_complexity | rbf_full | 10.470 | 10.684 | 35287.1 | 0.99626 | 159324 | 0.0356 |
| high_depth_complexity | rbf_top8 | 4.743 | 4.894 | 34187.5 | 0.96521 | 159324 | 0.0162 |
| high_depth_complexity | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 6.850 | 7.105 | 33791.2 | 0.95403 | 1566732 | 0.0233 |

- high_depth_complexity: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| elongated_diagonal | rbf_full | 10.043 | 10.352 | 19602.7 | 1.00231 | 145960 | no timed traversal on record |
| elongated_diagonal | rbf_top8 | 4.750 | 4.871 | 19602.7 | 1.00231 | 145960 | no timed traversal on record |
| elongated_diagonal | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 6.971 | 7.653 | 19317.1 | 0.98770 | 1566732 | no timed traversal on record |

- elongated_diagonal: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| ellipsoid_cluster | rbf_full | 10.366 | 10.721 | 34335.5 | 0.97460 | 144932 | no timed traversal on record |
| ellipsoid_cluster | rbf_top8 | 4.532 | 4.624 | 34219.5 | 0.97130 | 144932 | no timed traversal on record |
| ellipsoid_cluster | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.444 | 8.252 | 34846.1 | 0.98909 | 1566732 | no timed traversal on record |

- ellipsoid_cluster: pick quality decides the result. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| curved_torus | rbf_full | 10.377 | 10.570 | 44739.3 | 1.00391 | 144932 | 0.0242 |
| curved_torus | rbf_top8 | 4.819 | 4.930 | 44740.0 | 1.00393 | 144932 | 0.0112 |
| curved_torus | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.000 | 7.643 | 42649.3 | 0.95701 | 1566732 | 0.0163 |

- curved_torus: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 0.9676 of views.
| suzane_lvl_1 | rbf_full | 9.772 | 10.106 | 44366.9 | 0.95956 | 125400 | 0.0208 |
| suzane_lvl_1 | rbf_top8 | 4.473 | 4.591 | 43370.0 | 0.93800 | 125400 | 0.0095 |
| suzane_lvl_1 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 6.992 | 7.368 | 44243.9 | 0.95690 | 1566732 | 0.0149 |

- suzane_lvl_1: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.
| bunny | rbf_full | 9.783 | 9.938 | 50441.7 | 0.97714 | 130540 | no timed traversal on record |
| bunny | rbf_top8 | 4.510 | 4.621 | 50347.0 | 0.97530 | 130540 | no timed traversal on record |
| bunny | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.414 | 8.215 | 50282.2 | 0.97405 | 1566732 | no timed traversal on record |

- bunny: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 0.9907 of views.
| dragon_res4 | rbf_full | 9.240 | 9.675 | 44378.8 | 0.97848 | 121288 | no timed traversal on record |
| dragon_res4 | rbf_top8 | 4.534 | 4.697 | 44243.6 | 0.97550 | 121288 | no timed traversal on record |
| dragon_res4 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 6.907 | 7.775 | 43994.4 | 0.97001 | 1566732 | no timed traversal on record |

- dragon_res4: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 0.9861 of views.
| dragon_res3 | rbf_full | 10.223 | 10.537 | 49160.0 | 0.98110 | 120260 | no timed traversal on record |
| dragon_res3 | rbf_top8 | 4.493 | 4.671 | 49153.4 | 0.98097 | 120260 | no timed traversal on record |
| dragon_res3 | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 10.683 | 14.562 | 49002.5 | 0.97796 | 1566732 | no timed traversal on record |

- dragon_res3: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 0.9907 of views.
| crytek_sponza | rbf_full | 8.518 | 8.921 | 90496.0 | 0.84836 | 88392 | no timed traversal on record |
| crytek_sponza | rbf_top8 | 4.594 | 4.728 | 90089.2 | 0.84455 | 88392 | no timed traversal on record |
| crytek_sponza | knn_refit (feature build + lookup; measured here, by idea 188's native tool on these queries) | 7.003 | 7.396 | 89990.0 | 0.84362 | 1566732 | no timed traversal on record |

- crytek_sponza: neither pick quality nor pick time decides the result at this size. Top-8 shortcut agrees with the full blend on 1.0000 of views.

## GPU inference (reported, never gated)

| mesh | GPU batch 1 p50 us | GPU batch 1 p95 us | GPU batched us per view | CPU native rbf_full p50 us | faster at batch 1 |
|---|---:|---:|---:|---:|---|
| high_depth_complexity | 835.0 | 921.7 | 4.70 | 10.470 | CPU native |
| elongated_diagonal | 836.0 | 932.0 | 4.07 | 10.043 | CPU native |
| ellipsoid_cluster | 834.0 | 918.7 | 3.81 | 10.366 | CPU native |
| curved_torus | 834.6 | 915.6 | 3.88 | 10.377 | CPU native |
| suzane_lvl_1 | 553.9 | 613.5 | 2.81 | 9.772 | CPU native |
| bunny | 560.7 | 649.4 | 2.72 | 9.783 | CPU native |
| dragon_res4 | 540.2 | 606.4 | 2.62 | 9.240 | CPU native |
| dragon_res3 | 830.0 | 905.8 | 3.80 | 10.223 | CPU native |
| crytek_sponza | 542.1 | 605.5 | 2.58 | 8.518 | CPU native |

## Gate

Decision: FAIL. One-mesh claim on a 192-triangle synthetic mesh, with a no-harm guard on the other eight, on fresh cap views counted by idea 188's tool. Counted cost only for the gate; traversal is not timed. Pick time is measured in native code (CPU) and reported, not gated.