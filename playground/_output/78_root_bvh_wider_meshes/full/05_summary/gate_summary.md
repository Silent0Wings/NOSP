# 78_root_bvh_wider_meshes - gate summary (full run)

gate: for every mesh measured, at least 20 meshes, on the held-out unseen directions (cap_holdout): pooled cost / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below more than half of the measured panel members, and pooled cost below both bvh-index and the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only), on the same views and rays.

Gate declared before any code or run (plan_root_bvh_wider_meshes.md section 2).

Decision: FAIL, 20/25 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and panel_beaten_fraction > 0.5 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1: 20/25 pass).

## Gate criteria per mesh

| mesh | category | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | gate |
|---|---|---:|---:|---:|---:|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | lowpoly | 0.937248 | 0.946282 | 1.000000 | 0.962078 | 0.960826 | pass |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | lowpoly | 1.002303 | 1.010737 | 0.625000 | 0.813434 | 1.002398 | fail |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | lowpoly | 0.973102 | 0.979504 | 1.000000 | 0.997633 | 1.001073 | fail |
| thin_de99909c8ede482dbd0e081936c97247 | thin | 0.889679 | 0.898061 | 1.000000 | 0.898937 | 1.001286 | fail |
| lowpoly_c789ae2785584256873929f3fd2621a2 | lowpoly | 0.965102 | 0.968072 | 1.000000 | 0.979750 | 0.979750 | pass |
| clutter_1060361948a049489e30ecfd98d0fcb0 | clutter | 0.861837 | 0.871117 | 1.000000 | 0.885453 | 0.920234 | pass |
| uneven_detail_scene | generated | 0.933051 | 0.935266 | 0.625000 | 1.000000 | 1.000000 | fail |
| thin_718f759b61924936997ef0dc0ba0d7a2 | thin | 0.961298 | 0.963087 | 1.000000 | 0.991099 | 0.995239 | pass |
| architecture_d541383370f147bfbbd4930152b15c14 | architecture | 0.781801 | 0.785223 | 0.875000 | 0.984449 | 0.995001 | pass |
| interior_64566aa3646e4b5e87ec45e7e2775def | interior | 0.940348 | 0.948479 | 0.875000 | 0.974769 | 1.002884 | fail |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | organic | 0.941511 | 0.944616 | 1.000000 | 0.990638 | 0.987268 | pass |
| interior_e6113364a9ce4495876a15af3e021606 | interior | 0.941644 | 0.946049 | 1.000000 | 0.956468 | 0.999062 | pass |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | clutter | 0.965321 | 0.967225 | 1.000000 | 0.997468 | 0.993918 | pass |
| clutter_ddc4513b011945ca996952bd1ff3204a | clutter | 0.737955 | 0.742077 | 1.000000 | 0.986716 | 0.986716 | pass |
| organic_fa01dd548d3e4164bce483005d5c1f49 | organic | 0.919585 | 0.925695 | 1.000000 | 0.963180 | 0.988685 | pass |
| interior_8160094ef724462d80ad46660461f5d1 | interior | 0.780875 | 0.793792 | 1.000000 | 0.847860 | 0.946998 | pass |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | architecture | 0.954815 | 0.956722 | 1.000000 | 0.995282 | 0.995282 | pass |
| architecture_870f1367c3bd4f5fb2256513cd40402f | architecture | 0.888510 | 0.894855 | 1.000000 | 0.965107 | 0.977913 | pass |
| thin_5c833c5c09034a46b928f6fbef3f9999 | thin | 0.955458 | 0.959940 | 1.000000 | 0.971445 | 0.978960 | pass |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | interior | 0.890179 | 0.901931 | 0.875000 | 0.913278 | 0.945601 | pass |
| clutter_17364d5099134979b6e54df14195d851 | clutter | 0.812342 | 0.831808 | 1.000000 | 0.968528 | 0.998584 | pass |
| thin_84d49dc0a9214b17ad48eda985f80dea | thin | 0.978045 | 0.979305 | 1.000000 | 0.993133 | 0.993133 | pass |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | architecture | 0.118541 | 0.123726 | 0.875000 | 0.944264 | 0.993525 | pass |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | organic | 0.955658 | 0.958861 | 1.000000 | 0.981006 | 0.954465 | pass |
| organic_8a41705977b44e3f9fe3393b9dccc226 | organic | 0.983085 | 0.984032 | 1.000000 | 0.998595 | 0.998278 | pass |

## Reported arms per mesh (not gated; cap_holdout)

| mesh | constant vs SAH | oracle over SAH trees vs SAH | oracle over joined trees vs plain | rank among panel | gated vs best member | ratio vs bvh-index | kNN (k, beta, lam) | rejected picks | not charged |
|---|---:|---:|---:|---|---:|---:|---|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.975461 | 0.925996 | 0.959495 | 1 | 0.962078 | 0.962078 | (3, 1.0, 0.5) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1.000000 | 0.980407 | 0.805247 | 4 | 1.317246 | 0.813434 | (3, 1.0, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.984858 | 0.979235 | 0.992692 | 1 | 0.997633 | 0.997633 | (3, 0.5, 0.5) | 0.032407 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| thin_de99909c8ede482dbd0e081936c97247 | 0.909099 | 0.897926 | 0.887197 | 1 | 0.918918 | 0.898937 | (5, 0.5, 0.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.996267 | 0.970058 | 0.972762 | 1 | 0.979750 | 0.979750 | (1, 0.5, 0.0) | 0.250000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.963419 | 0.866848 | 0.882176 | 1 | 0.900399 | 0.885453 | (3, 1.0, 0.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| uneven_detail_scene | 1.001956 | 0.999725 | 1.089801 | 3 | 1.859641 | 1.000000 | (1, 0.5, 8.0) | 1.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.995386 | 0.988873 | 0.990452 | 1 | 0.991099 | 0.991099 | (3, 1.0, 0.5) | 0.212963 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.976267 | 0.963237 | 0.981212 | 2 | 1.000318 | 0.984449 | (5, 0.5, 0.0) | 0.356481 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.937644 | 0.900825 | 0.968344 | 2 | 1.012340 | 0.974769 | (3, 1.0, 8.0) | 0.476852 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.987900 | 0.967452 | 0.983662 | 1 | 0.990638 | 0.990638 | (5, 1.0, 0.0) | 0.300926 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| interior_e6113364a9ce4495876a15af3e021606 | 0.963818 | 0.952219 | 0.943270 | 1 | 0.968243 | 0.956468 | (1, 0.5, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 1.007647 | 0.997243 | 0.995551 | 1 | 0.997468 | 0.997468 | (5, 0.5, 8.0) | 0.194444 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.996442 | 0.954412 | 0.983762 | 1 | 0.986716 | 0.986716 | (3, 1.0, 2.0) | 0.236111 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.991920 | 0.958350 | 0.957758 | 1 | 0.963180 | 0.963180 | (5, 1.0, 0.5) | 0.037037 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| interior_8160094ef724462d80ad46660461f5d1 | 0.824579 | 0.817896 | 0.841339 | 1 | 0.890014 | 0.847860 | (5, 1.0, 2.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 1.000000 | 0.977540 | 0.989740 | 1 | 0.995282 | 0.995282 | (3, 1.0, 0.5) | 0.393519 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.974801 | 0.928282 | 0.959005 | 1 | 0.981375 | 0.965107 | (1, 0.5, 0.0) | 0.013889 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.991697 | 0.960630 | 0.961808 | 1 | 0.971445 | 0.971445 | (1, 0.5, 0.0) | 0.009259 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.985064 | 0.851396 | 0.868909 | 2 | 2.396286 | 0.913278 | (3, 0.5, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| clutter_17364d5099134979b6e54df14195d851 | 0.971462 | 0.970455 | 0.966030 | 1 | 0.981812 | 0.968528 | (5, 0.5, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| thin_84d49dc0a9214b17ad48eda985f80dea | 1.000000 | 0.977283 | 0.977855 | 1 | 0.993133 | 0.993133 | (15, 1.0, 0.5) | 0.023148 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.250009 | 0.246448 | 0.931543 | 2 | 1.039909 | 0.944264 | (3, 1.0, 8.0) | 0.000000 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 1.028380 | 0.973585 | 0.974081 | 1 | 0.981006 | 0.981006 | (3, 1.0, 0.0) | 0.023148 | inference of the kNN lookup, rebuild of 153 joined trees, memory |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.999149 | 0.992203 | 0.993221 | 1 | 0.998595 | 0.998595 | (5, 1.0, 8.0) | 0.282407 | inference of the kNN lookup, rebuild of 153 joined trees, memory |

## Per-shell ratio to the default SAH, gated arm (reported)

| mesh | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.915721 | 0.940917 | 0.952923 | 0.976237 | 0.995090 | 0.998013 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 1.002388 | 1.004291 | 0.999111 | 1.000061 | 0.999551 | 1.000230 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.965626 | 0.973599 | 0.978924 | 0.989455 | 0.997061 | 0.998364 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.865851 | 0.876943 | 0.908439 | 0.946858 | 0.976017 | 0.994352 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.960333 | 0.963649 | 0.971889 | 0.986049 | 0.996639 | 0.999160 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.818588 | 0.866386 | 0.906631 | 0.943536 | 0.980099 | 0.993148 |
| uneven_detail_scene | 0.924518 | 0.931559 | 0.942469 | 0.956567 | 0.977782 | 0.993456 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.955526 | 0.963542 | 0.966059 | 0.977081 | 0.991317 | 0.998178 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.800156 | 0.762025 | 0.756344 | 0.786343 | 0.857277 | 0.938906 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.951104 | 0.925888 | 0.927854 | 0.948713 | 0.977075 | 0.991781 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.932184 | 0.942521 | 0.956378 | 0.971579 | 0.988438 | 0.996520 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.931094 | 0.950671 | 0.949868 | 0.963546 | 0.977969 | 0.994150 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.963213 | 0.963351 | 0.967604 | 0.975982 | 0.988866 | 0.996636 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.735331 | 0.729731 | 0.743346 | 0.766826 | 0.825923 | 0.917332 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.913752 | 0.910778 | 0.929798 | 0.961911 | 0.985927 | 0.997711 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.733822 | 0.802160 | 0.812855 | 0.847871 | 0.921310 | 0.973433 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.949279 | 0.954805 | 0.962125 | 0.975181 | 0.992651 | 0.998970 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.886094 | 0.882148 | 0.889439 | 0.910986 | 0.950165 | 0.983114 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.944781 | 0.961412 | 0.966593 | 0.980874 | 0.991359 | 0.997690 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.834152 | 0.915097 | 0.933964 | 0.949305 | 0.973358 | 0.994514 |
| clutter_17364d5099134979b6e54df14195d851 | 0.788416 | 0.826301 | 0.835585 | 0.852897 | 0.901275 | 0.955933 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.975565 | 0.976997 | 0.982322 | 0.989908 | 0.995025 | 0.999544 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.171204 | 0.085495 | 0.074885 | 0.079941 | 0.113933 | 0.236812 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.950206 | 0.955230 | 0.966862 | 0.978810 | 0.990196 | 0.995124 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.981970 | 0.982542 | 0.983844 | 0.989292 | 0.991385 | 0.999097 |

## Interleaved split (reported, not gated)

| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |
|---|---:|---:|---|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.962915 | 0.972454 | (5, 1.0, 0.5) |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.974089 | 0.859806 | (1, 0.5, 8.0) |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.972150 | 0.991120 | (9, 2.0, 8.0) |
| thin_de99909c8ede482dbd0e081936c97247 | 0.870942 | 0.903895 | (1, 0.5, 8.0) |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.964734 | 0.993364 | (5, 0.5, 0.0) |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.915294 | 0.921542 | (9, 1.0, 0.0) |
| uneven_detail_scene | 0.962861 | 1.001556 | (1, 0.5, 2.0) |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.961296 | 0.991084 | (3, 2.0, 0.5) |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.777649 | 0.951919 | (1, 0.5, 0.0) |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.909545 | 0.950596 | (3, 1.0, 2.0) |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.947190 | 0.996146 | (1, 0.5, 0.0) |
| interior_e6113364a9ce4495876a15af3e021606 | 0.936915 | 0.930518 | (3, 2.0, 0.0) |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.949817 | 0.986443 | (1, 0.5, 2.0) |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.761355 | 0.973286 | (5, 1.0, 0.5) |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.932114 | 0.979906 | (3, 2.0, 0.5) |
| interior_8160094ef724462d80ad46660461f5d1 | 0.806224 | 0.844892 | (3, 0.5, 8.0) |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.954057 | 0.988907 | (3, 0.5, 0.5) |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.846760 | 0.949527 | (3, 2.0, 2.0) |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.964596 | 0.972779 | (3, 2.0, 0.0) |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.868977 | 0.902242 | (3, 0.5, 0.0) |
| clutter_17364d5099134979b6e54df14195d851 | 0.803086 | 0.966729 | (1, 0.5, 0.5) |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.980324 | 0.994844 | (3, 1.0, 0.0) |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.067213 | 0.896136 | (1, 0.5, 0.5) |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.949540 | 0.959586 | (3, 2.0, 0.0) |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.974970 | 0.991379 | (3, 1.0, 8.0) |

## Fixed-plane arms (chosen on training views only)

| mesh | constant plane | static root plane | constant vs SAH | static root vs bvh-index |
|---|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 136 | 134 | 0.975461 | 1.017438 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0 | 38 | 1.000000 | 0.811488 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 74 | 74 | 0.984858 | 0.996563 |
| thin_de99909c8ede482dbd0e081936c97247 | 110 | 110 | 0.909099 | 0.897782 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 75 | 0 | 0.996267 | 1.000000 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 68 | 68 | 0.963419 | 0.962204 |
| uneven_detail_scene | 52 | 0 | 1.001956 | 1.000000 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 22 | 24 | 0.995386 | 0.995840 |
| architecture_d541383370f147bfbbd4930152b15c14 | 112 | 42 | 0.976267 | 0.989396 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 123 | 0 | 0.937644 | 1.000000 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 82 | 82 | 0.987900 | 1.003413 |
| interior_e6113364a9ce4495876a15af3e021606 | 72 | 72 | 0.963818 | 0.957366 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 121 | 27 | 1.007647 | 1.003572 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 43 | 0 | 0.996442 | 1.000000 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 77 | 32 | 0.991920 | 0.974203 |
| interior_8160094ef724462d80ad46660461f5d1 | 119 | 52 | 0.824579 | 0.911253 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0 | 0 | 1.000000 | 1.000000 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 53 | 53 | 0.974801 | 0.986905 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 81 | 81 | 0.991697 | 0.992323 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 73 | 134 | 0.985064 | 0.965818 |
| clutter_17364d5099134979b6e54df14195d851 | 86 | 86 | 0.971462 | 0.969902 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0 | 0 | 1.000000 | 1.000000 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 135 | 54 | 0.250009 | 0.950418 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 72 | 72 | 1.028380 | 1.027807 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 130 | 130 | 0.999149 | 1.000317 |

## Parity and rejected planes

| mesh | plain vs panel bvh-index (|ratio-1|) | default SAH vs sahCost (|ratio-1|) | rejected cells | rejected cells differing from the dataset |
|---|---:|---:|---:|---:|
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.000e+00 | 1.938e-09 | 48960 | 0 |
| lowpoly_100ca2e9ec8143f5aebaa95f4feee42b | 0.000e+00 | 5.102e-10 | 66240 | 0 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.000e+00 | 5.049e-09 | 69120 | 0 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.000e+00 | 3.861e-09 | 54720 | 0 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.000e+00 | 2.328e-09 | 41760 | 0 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.000e+00 | 2.177e-09 | 31680 | 0 |
| uneven_detail_scene | 0.000e+00 | 1.781e-10 | 164160 | 0 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.000e+00 | 6.725e-09 | 47520 | 0 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.000e+00 | 1.465e-09 | 72000 | 0 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.000e+00 | 5.188e-09 | 103680 | 0 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.000e+00 | 3.742e-09 | 57600 | 0 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.000e+00 | 4.806e-09 | 59040 | 0 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.000e+00 | 1.856e-09 | 87840 | 0 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.000e+00 | 1.155e-09 | 59040 | 0 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.000e+00 | 1.405e-09 | 47520 | 0 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.000e+00 | 5.076e-09 | 109440 | 0 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.000e+00 | 3.574e-09 | 51840 | 0 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.000e+00 | 4.668e-09 | 76320 | 0 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.000e+00 | 4.673e-09 | 54720 | 0 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.000e+00 | 3.355e-09 | 74880 | 0 |
| clutter_17364d5099134979b6e54df14195d851 | 0.000e+00 | 3.429e-10 | 14400 | 0 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.000e+00 | 4.679e-09 | 38880 | 0 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.000e+00 | 3.048e-11 | 126720 | 0 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.000e+00 | 5.492e-09 | 63360 | 0 |
| organic_8a41705977b44e3f9fe3393b9dccc226 | 0.000e+00 | 3.461e-09 | 46080 | 0 |

## Category roll-up (approximate labels; means over the category's meshes)

| category | meshes | passed | ratio_vs_sah | ci_upper | panel_beaten_fraction | ratio_vs_bvh_index | ratio_vs_best_fixed | constant_vs_sah | oracle_sah_vs_sah | oracle_joined_vs_plain | rank_among_panel | ratio_vs_best_member | interleaved_ratio_vs_sah | interleaved_ratio_vs_plain | shell_0 | shell_1 | shell_2 | shell_3 | shell_4 | shell_5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| lowpoly | 4 | 2 | 0.969439 | 0.976149 | 0.906250 | 0.938224 | 0.986012 | 0.989147 | 0.963924 | 0.932549 | 1.750000 | 1.064177 | 0.968472 | 0.954186 | 0.961017 | 0.970614 | 0.975712 | 0.987950 | 0.997085 | 0.998942 |
| interior | 4 | 3 | 0.888262 | 0.897563 | 0.937500 | 0.923094 | 0.973636 | 0.927777 | 0.880584 | 0.905465 | 1.500000 | 1.316721 | 0.880415 | 0.907062 | 0.862543 | 0.898454 | 0.906136 | 0.927359 | 0.962428 | 0.988470 |
| clutter | 4 | 4 | 0.844364 | 0.853057 | 1.000000 | 0.959541 | 0.974863 | 0.984743 | 0.947239 | 0.956880 | 1.000000 | 0.966598 | 0.857388 | 0.962000 | 0.826387 | 0.846442 | 0.863292 | 0.884810 | 0.924041 | 0.965762 |
| thin | 4 | 3 | 0.946120 | 0.950098 | 1.000000 | 0.963654 | 0.992155 | 0.974045 | 0.956178 | 0.954328 | 1.000000 | 0.968649 | 0.944290 | 0.965650 | 0.935431 | 0.944723 | 0.955853 | 0.973680 | 0.988430 | 0.997441 |
| architecture | 4 | 4 | 0.685917 | 0.690132 | 0.937500 | 0.972276 | 0.990430 | 0.800269 | 0.778877 | 0.965375 | 1.500000 | 1.004221 | 0.661420 | 0.946622 | 0.701683 | 0.671118 | 0.670698 | 0.688113 | 0.728506 | 0.789451 |
| organic | 4 | 4 | 0.949960 | 0.953301 | 1.000000 | 0.983355 | 0.982174 | 1.001837 | 0.972898 | 0.977180 | 1.000000 | 0.983355 | 0.950954 | 0.981754 | 0.944528 | 0.947768 | 0.959221 | 0.975398 | 0.988986 | 0.997113 |
| generated | 1 | 0 | 0.933051 | 0.935266 | 0.625000 | 1.000000 | 1.000000 | 1.001956 | 0.999725 | 1.089801 | 3.000000 | 1.859641 | 0.962861 | 1.001556 | 0.924518 | 0.931559 | 0.942469 | 0.956567 | 0.977782 | 0.993456 |

## Skipped meshes

- none

## What this does not say

- Counted cost only. Nothing is timed; the seconds in the measure stage feed the skip rule alone.
- Category labels are approximate: the tags select the categories roughly.
- All views are exterior.
- Panel ratios are counted cost against the default SAH. They are not speed.
- Quick runs measure the three cheapest meshes and are never a verdict.
