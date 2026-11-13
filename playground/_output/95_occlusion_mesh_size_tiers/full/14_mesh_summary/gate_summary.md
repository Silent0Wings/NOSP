# 95_occlusion_mesh_size_tiers - gate summary (full run)

gate: for every gated mesh among idea 72's 9 meshes and the 72 Objaverse meshes of ideas 78 and 85, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions (cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost below bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the run INCOMPLETE.

Idea 89's per-mesh gate on idea 95's merged meshes, reported only; idea 95 decides per size tier in its own summary (plan_occlusion_mesh_size_tiers.md section 2).

Decision: PASS, 7/7 meshes pass (every mesh must satisfy ratio_vs_sah < 1 and ci_upper < 1 and ratio_vs_bvh_index < 1 and ratio_vs_best_fixed < 1 and ratio_vs_backface < 1 and worst_view_hole_share <= 0.1: 7/7 pass).

## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)

| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed | ratio vs back-face | worst hole share | gate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| T100k_1 | 92507 | 0.737069 | 0.950266 | 0.952264 | 1.000000 | 0.956624 | 0.956624 | 0.975984 | 0.010165 | pass |
| T100k_2 | 120414 | 0.890760 | 0.957396 | 0.960208 | 1.000000 | 0.946893 | 0.957396 | 0.988688 | 0.031421 | pass |
| T100k_3 | 86431 | 0.781247 | 0.872147 | 0.880822 | 1.000000 | 0.956636 | 0.966031 | 0.975167 | 0.015639 | pass |
| T250k_1 | 210815 | 0.911757 | 0.959410 | 0.962653 | 1.000000 | 0.968570 | 0.967192 | 0.986601 | 0.015106 | demoted (not gated) |
| T250k_2 | 208739 | 0.849022 | 0.957661 | 0.959392 | 1.000000 | 0.960590 | 0.972576 | 0.981853 | 0.019090 | pass |
| T250k_3 | 202027 | 0.932262 | 0.969921 | 0.971899 | 1.000000 | 0.981668 | 0.994052 | 0.992038 | 0.020537 | pass |
| T500k_1 | 403068 | 0.841585 | 0.948853 | 0.951556 | 1.000000 | 0.959913 | 0.961362 | 0.981737 | 0.012448 | pass |
| T500k_2 | 439678 | 0.801955 | 0.959627 | 0.962448 | 1.000000 | 0.969952 | 0.975958 | 0.985272 | 0.010417 | pass |
| T500k_3 | 402375 | 0.723648 | 0.935536 | 0.939366 | 1.000000 | 0.982228 | 0.993738 | 0.989386 | 0.014768 | demoted (not gated) |

## Beside the gate and demoted meshes, with reasons

| mesh | status | reason |
|---|---|---|
| T250k_1 | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.003781); treated as open, reported beside the gate |
| T500k_3 | demoted, gated mesh treated as open | backface arm holes above the larger of 0.001 of the hit rays and one ray on a view (worst share 0.003992); treated as open, reported beside the gate |

## Beside the gate (reported, not gated; cap_holdout far views)

| mesh | closed share | plain vs SAH | backface vs SAH | view_exact vs SAH | backface worst hole share |
|---|---:|---:|---:|---:|---:|

## Reported arms per mesh (not gated; cap_holdout)

| mesh | plain vs SAH | backface vs SAH | view_exact vs SAH | measured vs SAH | lookup vs SAH | margin vs SAH | measured vs plain | constant plane vs SAH | static root vs bvh-index | net vs SAH per seed | closed triangle share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| T100k_1 | 0.993354 | 0.973649 | 0.953654 | 0.931327 | 0.934105 | 0.946890 | 0.937558 | 1.000000 | 1.000000 | 1337: 0.949836; 2024: 0.949427; 7: 0.950266 | 0.737069 |
| T100k_2 | 1.011092 | 0.968350 | 0.949384 | 0.952107 | 0.954040 | 0.961993 | 0.941662 | 1.000000 | 1.000099 | 1337: 0.955295; 2024: 0.957396; 7: 0.956076 | 0.890760 |
| T100k_3 | 0.911681 | 0.894357 | 0.876975 | 0.868749 | 0.869912 | 0.887316 | 0.952908 | 0.981158 | 0.990274 | 1337: 0.872147; 2024: 0.871705; 7: 0.870376 | 0.781247 |
| T250k_1 | 0.990543 | 0.972440 | 0.944524 | 0.940353 | 0.941165 | 0.964471 | 0.949331 | 0.995415 | 1.001425 | 1337: 0.959410; 2024: 0.957483; 7: 0.958535 | 0.911757 |
| T250k_2 | 0.996951 | 0.975361 | 0.953647 | 0.943986 | 0.943764 | 0.964561 | 0.946873 | 0.985412 | 0.987677 | 1337: 0.954736; 2024: 0.957661; 7: 0.956580 | 0.849022 |
| T250k_3 | 0.988033 | 0.977705 | 0.965595 | 0.962612 | 0.957286 | 0.973402 | 0.974271 | 0.988031 | 0.987542 | 1337: 0.963596; 2024: 0.962311; 7: 0.969921 | 0.932262 |
| T500k_1 | 0.988479 | 0.966505 | 0.944310 | 0.936372 | 0.938903 | 0.960378 | 0.947286 | 0.998808 | 0.998493 | 1337: 0.948853; 2024: 0.945808; 7: 0.947380 | 0.841585 |
| T500k_2 | 0.989354 | 0.973971 | 0.959512 | 0.941498 | 0.943821 | 0.967538 | 0.951629 | 0.993823 | 0.993847 | 1337: 0.958455; 2024: 0.959627; 7: 0.957334 | 0.801955 |
| T500k_3 | 0.952463 | 0.945572 | 0.933569 | 0.925564 | 0.926966 | 0.940411 | 0.971758 | 0.985943 | 0.988417 | 1337: 0.934185; 2024: 0.935536; 7: 0.935248 | 0.723648 |

## Precheck and parity (training views)

| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |
|---|---:|---:|---:|
| T100k_1 | 0.967538 | 0.000e+00 | 0.000e+00 |
| T100k_2 | 0.959339 | 0.000e+00 | 0.000e+00 |
| T100k_3 | 0.957883 | 0.000e+00 | 0.000e+00 |
| T250k_1 | 0.977667 | 0.000e+00 | 0.000e+00 |
| T250k_2 | 0.968783 | 0.000e+00 | 0.000e+00 |
| T250k_3 | 0.978476 | 0.000e+00 | 0.000e+00 |
| T500k_1 | 0.965597 | 0.000e+00 | 0.000e+00 |
| T500k_2 | 0.968420 | 0.000e+00 | 0.000e+00 |
| T500k_3 | 0.977738 | 0.000e+00 | 0.000e+00 |

## Calibration ring per seed (reported, not gated)

| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |
|---|---:|---:|---:|---:|---:|---|
| T100k_1 | 1337 | 0.912131 | 0.804523 | 500 | 1000 | no |
| T100k_1 | 2024 | 0.926897 | 0.812887 | 1500 | 2000 | no |
| T100k_1 | 7 | 0.917789 | 0.777158 | 700 | 1200 | no |
| T100k_2 | 1337 | 0.944704 | 0.380124 | 2500 | 3000 | no |
| T100k_2 | 2024 | 0.945035 | 0.374984 | 2400 | 2900 | no |
| T100k_2 | 7 | 0.945096 | 0.373336 | 2900 | 3000 | no |
| T100k_3 | 1337 | 0.966020 | 0.894105 | 1400 | 1900 | no |
| T100k_3 | 2024 | 0.967410 | 0.889932 | 1200 | 1700 | no |
| T100k_3 | 7 | 0.966685 | 0.892749 | 1200 | 1700 | no |
| T250k_1 | 1337 | 0.963423 | 0.453403 | 1200 | 1700 | no |
| T250k_1 | 2024 | 0.964040 | 0.459301 | 1800 | 2300 | no |
| T250k_1 | 7 | 0.963916 | 0.469623 | 1200 | 1700 | no |
| T250k_2 | 1337 | 0.961911 | 0.571868 | 2600 | 3000 | no |
| T250k_2 | 2024 | 0.962447 | 0.567390 | 1400 | 1900 | no |
| T250k_2 | 7 | 0.963601 | 0.576906 | 2800 | 3000 | no |
| T250k_3 | 1337 | 0.932640 | 0.463283 | 2300 | 2800 | no |
| T250k_3 | 2024 | 0.934081 | 0.462493 | 2800 | 3000 | no |
| T250k_3 | 7 | 0.901681 | 0.398571 | 600 | 1100 | no |
| T500k_1 | 1337 | 0.949895 | 0.568275 | 1700 | 2200 | no |
| T500k_1 | 2024 | 0.950863 | 0.577502 | 2000 | 2500 | no |
| T500k_1 | 7 | 0.951208 | 0.588088 | 2500 | 3000 | no |
| T500k_2 | 1337 | 0.917735 | 0.444525 | 1800 | 2300 | no |
| T500k_2 | 2024 | 0.919424 | 0.430291 | 3000 | 3000 | no |
| T500k_2 | 7 | 0.917821 | 0.451209 | 2200 | 2700 | no |
| T500k_3 | 1337 | 0.930225 | 0.604546 | 3000 | 3000 | no |
| T500k_3 | 2024 | 0.929118 | 0.602037 | 3000 | 3000 | no |
| T500k_3 | 7 | 0.927764 | 0.605155 | 1800 | 2300 | no |

## Views left out and rank among the panel (reported, not gated)

| mesh | seed | views left out (no hit ray) | rank among panel |
|---|---:|---:|---:|
| T100k_1 | 1337 | 0 | 1 |
| T100k_1 | 2024 | 0 | 1 |
| T100k_1 | 7 | 0 | 1 |
| T100k_2 | 1337 | 0 | 1 |
| T100k_2 | 2024 | 0 | 1 |
| T100k_2 | 7 | 0 | 1 |
| T100k_3 | 1337 | 0 | 1 |
| T100k_3 | 2024 | 0 | 1 |
| T100k_3 | 7 | 0 | 1 |
| T250k_1 | 1337 | 0 | 1 |
| T250k_1 | 2024 | 0 | 1 |
| T250k_1 | 7 | 0 | 1 |
| T250k_2 | 1337 | 0 | 1 |
| T250k_2 | 2024 | 0 | 1 |
| T250k_2 | 7 | 0 | 1 |
| T250k_3 | 1337 | 0 | 1 |
| T250k_3 | 2024 | 0 | 1 |
| T250k_3 | 7 | 0 | 1 |
| T500k_1 | 1337 | 0 | 1 |
| T500k_1 | 2024 | 0 | 1 |
| T500k_1 | 7 | 0 | 1 |
| T500k_2 | 1337 | 0 | 1 |
| T500k_2 | 2024 | 0 | 1 |
| T500k_2 | 7 | 0 | 1 |
| T500k_3 | 1337 | 0 | 1 |
| T500k_3 | 2024 | 0 | 1 |
| T500k_3 | 7 | 0 | 1 |

## Label stage (reported, not gated; wall-clock under the machine's load)

| mesh | label seconds | threads |
|---|---:|---:|
| T100k_1 | 0.700000 | 16 |
| T100k_2 | 0.800000 | 16 |
| T100k_3 | 0.600000 | 16 |
| T250k_1 | 1.100000 | 16 |
| T250k_2 | 1.000000 | 16 |
| T250k_3 | 1.000000 | 16 |
| T500k_1 | 1.500000 | 16 |
| T500k_2 | 1.600000 | 16 |
| T500k_3 | 1.400000 | 16 |

## Interleaved split, far held rows (reported, not gated)

| mesh | rows | net vs SAH per seed |
|---|---:|---|
| T100k_1 | 72 | 1337: 0.960991; 2024: 0.960437; 7: 0.961555 |
| T100k_2 | 72 | 1337: 0.969956; 2024: 0.970245; 7: 0.969819 |
| T100k_3 | 72 | 1337: 0.909492; 2024: 0.909783; 7: 0.907918 |
| T250k_1 | 72 | 1337: 0.974119; 2024: 0.974287; 7: 0.974746 |
| T250k_2 | 72 | 1337: 0.962488; 2024: 0.963781; 7: 0.963501 |
| T250k_3 | 72 | 1337: 0.967494; 2024: 0.968449; 7: 0.974916 |
| T500k_1 | 72 | 1337: 0.968970; 2024: 0.967952; 7: 0.967610 |
| T500k_2 | 72 | 1337: 0.965988; 2024: 0.967586; 7: 0.966103 |
| T500k_3 | 72 | 1337: 0.957358; 2024: 0.958307; 7: 0.957713 |

## Tree size and holes (reported, not gated; cap_holdout, far shells)

Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. The normal-cone row uses the exact eye (radius 0) and reports no hole share.

| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share | fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| T100k_1 | backface | 0.821913 | 0.821696 | 0.000012 | 0.001252 | 0 | 17564.833333 | 0.108092 |
| T100k_1 | lookup | 0.320378 | 0.328809 | 0.010309 | 0.026471 | 0 | 65105.822917 | 0.034972 |
| T100k_1 | margin | 0.574813 | 0.577611 | 0.002989 | 0.009091 | 0 | 39981.635417 | 0.072331 |
| T100k_1 | measured | 0.399705 | 0.406137 | 0.011200 | 0.044118 | 0 | 63680.604167 | 0.039346 |
| T100k_1 | net_seed1337 | 0.345977 | 0.354395 | 0.002778 | 0.008963 | 0 | 60830.239583 | 0.041713 |
| T100k_1 | net_seed2024 | 0.347213 | 0.356461 | 0.002451 | 0.007624 | 0 | 60958.197917 | 0.041810 |
| T100k_1 | net_seed7 | 0.347586 | 0.356425 | 0.002986 | 0.010165 | 0 | 60275.708333 | 0.040626 |
| T100k_1 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T100k_1 | view_exact | 0.644205 | 0.643464 | 0.000047 | 0.001282 | 0 | n/a | n/a |
| T100k_1 | per-view normal cones (exact eye, radius 0) | 0.848666 | n/a | n/a | n/a | n/a | n/a | n/a |
| T100k_2 | backface | 0.754879 | 0.762565 | 0.000050 | 0.001377 | 0 | 27880.770833 | 0.137075 |
| T100k_2 | lookup | 0.520086 | 0.524398 | 0.066508 | 0.163842 | 0 | 56266.572917 | 0.090957 |
| T100k_2 | margin | 0.687569 | 0.694154 | 0.001182 | 0.008917 | 0 | 36324.572917 | 0.119425 |
| T100k_2 | measured | 0.530192 | 0.533586 | 0.033847 | 0.186178 | 0 | 55867.989583 | 0.092081 |
| T100k_2 | net_seed1337 | 0.549418 | 0.551725 | 0.010541 | 0.031421 | 0 | 46897.406250 | 0.098209 |
| T100k_2 | net_seed2024 | 0.566277 | 0.569117 | 0.008310 | 0.026063 | 0 | 45333.385417 | 0.102355 |
| T100k_2 | net_seed7 | 0.563912 | 0.566953 | 0.008217 | 0.027322 | 0 | 46274.864583 | 0.099779 |
| T100k_2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T100k_2 | view_exact | 0.560828 | 0.564301 | 0.000088 | 0.001577 | 0 | n/a | n/a |
| T100k_2 | per-view normal cones (exact eye, radius 0) | 0.755357 | n/a | n/a | n/a | n/a | n/a | n/a |
| T100k_3 | backface | 0.794972 | 0.802316 | 0.000000 | 0.000000 | 0 | 17460.750000 | 0.101694 |
| T100k_3 | lookup | 0.268527 | 0.274224 | 0.017128 | 0.130010 | 0 | 63028.895833 | 0.029515 |
| T100k_3 | margin | 0.710084 | 0.719961 | 0.000287 | 0.003910 | 0 | 24277.666667 | 0.092541 |
| T100k_3 | measured | 0.361365 | 0.367755 | 0.025248 | 0.194444 | 0 | 61901.718750 | 0.032194 |
| T100k_3 | net_seed1337 | 0.280135 | 0.284516 | 0.003402 | 0.011140 | 0 | 61141.958333 | 0.034718 |
| T100k_3 | net_seed2024 | 0.282637 | 0.286839 | 0.002927 | 0.008333 | 0 | 60904.406250 | 0.032279 |
| T100k_3 | net_seed7 | 0.275126 | 0.279981 | 0.004526 | 0.015639 | 0 | 61277.770833 | 0.032225 |
| T100k_3 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T100k_3 | view_exact | 0.602516 | 0.611929 | 0.000031 | 0.001647 | 0 | n/a | n/a |
| T100k_3 | per-view normal cones (exact eye, radius 0) | 0.817403 | n/a | n/a | n/a | n/a | n/a | n/a |
| T250k_1 | backface | 0.779896 | 0.781059 | 0.000069 | 0.002941 | 0 | 49859.531250 | 0.246439 |
| T250k_1 | lookup | 0.416321 | 0.421531 | 0.051060 | 0.143722 | 0 | 121045.333333 | 0.126383 |
| T250k_1 | margin | 0.689380 | 0.691063 | 0.000833 | 0.007123 | 0 | 68720.156250 | 0.215878 |
| T250k_1 | measured | 0.448024 | 0.452559 | 0.040001 | 0.177885 | 0 | 119454.541667 | 0.132147 |
| T250k_1 | net_seed1337 | 0.517186 | 0.524236 | 0.002523 | 0.015106 | 0 | 96389.697917 | 0.163899 |
| T250k_1 | net_seed2024 | 0.507599 | 0.514325 | 0.002991 | 0.015106 | 0 | 97547.677083 | 0.162178 |
| T250k_1 | net_seed7 | 0.507112 | 0.514014 | 0.002844 | 0.015106 | 0 | 98268.145833 | 0.163041 |
| T250k_1 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T250k_1 | view_exact | 0.551545 | 0.551251 | 0.000125 | 0.002941 | 0 | n/a | n/a |
| T250k_1 | per-view normal cones (exact eye, radius 0) | 0.789512 | n/a | n/a | n/a | n/a | n/a | n/a |
| T250k_2 | backface | 0.815028 | 0.815609 | 0.000077 | 0.001495 | 0 | 46037.989583 | 0.255191 |
| T250k_2 | lookup | 0.402991 | 0.405492 | 0.024510 | 0.084919 | 0 | 124881.520833 | 0.118946 |
| T250k_2 | margin | 0.709744 | 0.710423 | 0.001190 | 0.014164 | 0 | 65110.520833 | 0.214496 |
| T250k_2 | measured | 0.436633 | 0.437778 | 0.022460 | 0.091377 | 0 | 123455.052083 | 0.116473 |
| T250k_2 | net_seed1337 | 0.432106 | 0.433516 | 0.004554 | 0.019090 | 0 | 108784.437500 | 0.140094 |
| T250k_2 | net_seed2024 | 0.469387 | 0.472063 | 0.002586 | 0.011747 | 0 | 106221.375000 | 0.144836 |
| T250k_2 | net_seed7 | 0.448214 | 0.450517 | 0.003655 | 0.019090 | 0 | 108446.583333 | 0.142161 |
| T250k_2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T250k_2 | view_exact | 0.574568 | 0.572782 | 0.000140 | 0.001495 | 0 | n/a | n/a |
| T250k_2 | per-view normal cones (exact eye, radius 0) | 0.806285 | n/a | n/a | n/a | n/a | n/a | n/a |
| T250k_3 | backface | 0.796911 | 0.797429 | 0.000014 | 0.001486 | 0 | 48586.843750 | 0.242162 |
| T250k_3 | lookup | 0.382203 | 0.383932 | 0.039202 | 0.120066 | 0 | 126791.500000 | 0.108237 |
| T250k_3 | margin | 0.703013 | 0.702291 | 0.001403 | 0.009331 | 0 | 66238.572917 | 0.202652 |
| T250k_3 | measured | 0.406094 | 0.407363 | 0.030292 | 0.154110 | 0 | 125397.020833 | 0.109552 |
| T250k_3 | net_seed1337 | 0.497703 | 0.498751 | 0.002742 | 0.013699 | 0 | 95247.604167 | 0.153729 |
| T250k_3 | net_seed2024 | 0.459589 | 0.460201 | 0.004693 | 0.020537 | 0 | 95775.177083 | 0.153134 |
| T250k_3 | net_seed7 | 0.552887 | 0.551188 | 0.002682 | 0.017378 | 0 | 81852.989583 | 0.178953 |
| T250k_3 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T250k_3 | view_exact | 0.533203 | 0.527693 | 0.000028 | 0.001572 | 0 | n/a | n/a |
| T250k_3 | per-view normal cones (exact eye, radius 0) | 0.775878 | n/a | n/a | n/a | n/a | n/a | n/a |
| T500k_1 | backface | 0.782800 | 0.784128 | 0.000063 | 0.001399 | 0 | 86725.218750 | 0.501223 |
| T500k_1 | lookup | 0.342814 | 0.343010 | 0.070396 | 0.163121 | 0 | 270331.520833 | 0.192037 |
| T500k_1 | margin | 0.703424 | 0.703396 | 0.000894 | 0.008380 | 0 | 119023.239583 | 0.439822 |
| T500k_1 | measured | 0.407190 | 0.406687 | 0.045122 | 0.212587 | 0 | 264931.364583 | 0.197294 |
| T500k_1 | net_seed1337 | 0.447555 | 0.447663 | 0.002425 | 0.008299 | 0 | 210845.260417 | 0.289654 |
| T500k_1 | net_seed2024 | 0.433643 | 0.433213 | 0.003093 | 0.012448 | 0 | 214491.489583 | 0.276148 |
| T500k_1 | net_seed7 | 0.440612 | 0.440476 | 0.002788 | 0.009682 | 0 | 217179.895833 | 0.282483 |
| T500k_1 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T500k_1 | view_exact | 0.577006 | 0.572001 | 0.000075 | 0.001399 | 0 | n/a | n/a |
| T500k_1 | per-view normal cones (exact eye, radius 0) | 0.750689 | n/a | n/a | n/a | n/a | n/a | n/a |
| T500k_2 | backface | 0.795847 | 0.793507 | 0.000040 | 0.001473 | 0 | 90799.333333 | 0.537095 |
| T500k_2 | lookup | 0.414981 | 0.414417 | 0.059558 | 0.126562 | 0 | 258943.864583 | 0.272008 |
| T500k_2 | margin | 0.720800 | 0.716918 | 0.001012 | 0.011696 | 0 | 123918.333333 | 0.503819 |
| T500k_2 | measured | 0.450105 | 0.448173 | 0.045636 | 0.176036 | 0 | 255345.604167 | 0.271297 |
| T500k_2 | net_seed1337 | 0.560571 | 0.556757 | 0.002866 | 0.010264 | 0 | 177738.520833 | 0.394154 |
| T500k_2 | net_seed2024 | 0.562131 | 0.557651 | 0.002683 | 0.007530 | 0 | 172982.031250 | 0.395107 |
| T500k_2 | net_seed7 | 0.544965 | 0.540491 | 0.003553 | 0.010417 | 0 | 178591.000000 | 0.391400 |
| T500k_2 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T500k_2 | view_exact | 0.602949 | 0.593493 | 0.000052 | 0.001473 | 0 | n/a | n/a |
| T500k_2 | per-view normal cones (exact eye, radius 0) | 0.804013 | n/a | n/a | n/a | n/a | n/a | n/a |
| T500k_3 | backface | 0.814697 | 0.811384 | 0.000093 | 0.003992 | 0 | 75144.812500 | 0.509581 |
| T500k_3 | lookup | 0.408792 | 0.408932 | 0.053648 | 0.150655 | 0 | 235099.968750 | 0.243597 |
| T500k_3 | margin | 0.737654 | 0.733907 | 0.000931 | 0.008403 | 0 | 105643.760417 | 0.460045 |
| T500k_3 | measured | 0.463975 | 0.463183 | 0.039959 | 0.151844 | 0 | 231165.166667 | 0.251183 |
| T500k_3 | net_seed1337 | 0.519945 | 0.514771 | 0.003074 | 0.011605 | 0 | 183248.302083 | 0.328877 |
| T500k_3 | net_seed2024 | 0.529369 | 0.524686 | 0.002530 | 0.011742 | 0 | 182729.166667 | 0.325110 |
| T500k_3 | net_seed7 | 0.516715 | 0.511899 | 0.004080 | 0.014768 | 0 | 184262.302083 | 0.322685 |
| T500k_3 | plain | 1.000000 | 1.000000 | 0.000000 | 0.000000 | n/a | n/a | n/a |
| T500k_3 | view_exact | 0.642772 | 0.636704 | 0.000130 | 0.003992 | 0 | n/a | n/a |
| T500k_3 | per-view normal cones (exact eye, radius 0) | 0.821468 | n/a | n/a | n/a | n/a | n/a | n/a |

## Stress poses and scripted paths (reported, not gated)

| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share | path cost (raw sum; no full-tree baseline) |
|---|---|---:|---:|---:|---:|---:|
| T100k_1 | backface | 0.001560 | 39 | 0 | 0.001852 | 4809921.611675 |
| T100k_1 | lookup | 0.043668 | 39 | 0 | 0.018727 | 4693269.610364 |
| T100k_1 | margin | 0.017060 | 39 | 0 | 0.015759 | 4765398.010919 |
| T100k_1 | measured | 0.047346 | 39 | 0 | 0.015873 | 4693679.210350 |
| T100k_1 | net_seed1337 | 0.014436 | 39 | 0 | 0.007788 | 4738298.010786 |
| T100k_1 | net_seed2024 | 0.011876 | 39 | 0 | 0.009671 | 4725021.210599 |
| T100k_1 | net_seed7 | 0.014436 | 39 | 0 | 0.007257 | 4732414.010681 |
| T100k_2 | backface | 0.003854 | 39 | 0 | 0.002033 | 4829194.009691 |
| T100k_2 | lookup | 0.196379 | 39 | 0 | 0.058537 | 4733308.409209 |
| T100k_2 | margin | 0.019139 | 39 | 0 | 0.019031 | 4785342.809404 |
| T100k_2 | measured | 0.208696 | 39 | 0 | 0.039936 | 4731559.209199 |
| T100k_2 | net_seed1337 | 0.045056 | 39 | 0 | 0.019031 | 4754296.409329 |
| T100k_2 | net_seed2024 | 0.045802 | 39 | 0 | 0.020761 | 4761549.609366 |
| T100k_2 | net_seed7 | 0.036896 | 39 | 0 | 0.024221 | 4757463.609339 |
| T100k_3 | backface | 0.001037 | 39 | 0 | 0.001183 | 4969108.013837 |
| T100k_3 | lookup | 0.161290 | 39 | 0 | 0.164859 | 4901563.214783 |
| T100k_3 | margin | 0.068618 | 39 | 0 | 0.086313 | 4950888.413368 |
| T100k_3 | measured | 0.220884 | 39 | 0 | 0.031250 | 4891080.414941 |
| T100k_3 | net_seed1337 | 0.021390 | 39 | 0 | 0.024438 | 4869638.813414 |
| T100k_3 | net_seed2024 | 0.021390 | 39 | 0 | 0.023460 | 4873765.213336 |
| T100k_3 | net_seed7 | 0.022137 | 39 | 0 | 0.026393 | 4871110.813401 |
| T250k_1 | backface | 0.003781 | 39 | 0 | 0.002268 | 4864860.409364 |
| T250k_1 | lookup | 0.172859 | 39 | 0 | 0.092664 | 4794193.608900 |
| T250k_1 | margin | 0.019787 | 39 | 0 | 0.022965 | 4839834.809155 |
| T250k_1 | measured | 0.215334 | 39 | 0 | 0.038117 | 4796215.608926 |
| T250k_1 | net_seed1337 | 0.014241 | 39 | 0 | 0.014028 | 4832291.209227 |
| T250k_1 | net_seed2024 | 0.015823 | 39 | 0 | 0.014028 | 4833060.409231 |
| T250k_1 | net_seed7 | 0.014241 | 39 | 0 | 0.014028 | 4835748.409214 |
| T250k_2 | backface | 0.003571 | 39 | 0 | 0.002155 | 4754136.409849 |
| T250k_2 | lookup | 0.140808 | 39 | 0 | 0.085399 | 4680481.209273 |
| T250k_2 | margin | 0.077348 | 39 | 0 | 0.032023 | 4720120.809368 |
| T250k_2 | measured | 0.098814 | 39 | 0 | 0.032394 | 4678924.009271 |
| T250k_2 | net_seed1337 | 0.023077 | 39 | 0 | 0.014572 | 4695732.409446 |
| T250k_2 | net_seed2024 | 0.013986 | 39 | 0 | 0.009634 | 4699747.209562 |
| T250k_2 | net_seed7 | 0.022222 | 39 | 0 | 0.009634 | 4695576.009532 |
| T250k_3 | backface | 0.002392 | 39 | 0 | 0.001898 | 4548266.408176 |
| T250k_3 | lookup | 0.132988 | 39 | 0 | 0.111296 | 4504560.407877 |
| T250k_3 | margin | 0.035491 | 39 | 0 | 0.029126 | 4532918.808054 |
| T250k_3 | measured | 0.158895 | 39 | 0 | 0.047970 | 4503854.007911 |
| T250k_3 | net_seed1337 | 0.016913 | 39 | 0 | 0.009579 | 4517152.007997 |
| T250k_3 | net_seed2024 | 0.030159 | 39 | 0 | 0.014286 | 4521278.808005 |
| T250k_3 | net_seed7 | 0.019757 | 39 | 0 | 0.014563 | 4534474.808101 |
| T500k_1 | backface | 0.002410 | 39 | 0 | 0.002375 | 4600557.207998 |
| T500k_1 | lookup | 0.182944 | 39 | 0 | 0.095506 | 4555248.007396 |
| T500k_1 | margin | 0.069307 | 39 | 0 | 0.031519 | 4582530.807806 |
| T500k_1 | measured | 0.213873 | 39 | 0 | 0.044397 | 4547844.407337 |
| T500k_1 | net_seed1337 | 0.016949 | 39 | 0 | 0.012626 | 4578080.007599 |
| T500k_1 | net_seed2024 | 0.016949 | 39 | 0 | 0.012626 | 4569728.407477 |
| T500k_1 | net_seed7 | 0.016949 | 39 | 0 | 0.010101 | 4570859.607521 |
| T500k_2 | backface | 0.003012 | 39 | 0 | 0.003145 | 4675234.008318 |
| T500k_2 | lookup | 0.166929 | 39 | 0 | 0.101289 | 4594350.807619 |
| T500k_2 | margin | 0.037406 | 39 | 0 | 0.028424 | 4656831.208144 |
| T500k_2 | measured | 0.203150 | 39 | 0 | 0.064394 | 4591903.207618 |
| T500k_2 | net_seed1337 | 0.016304 | 39 | 0 | 0.009592 | 4646727.608130 |
| T500k_2 | net_seed2024 | 0.023845 | 39 | 0 | 0.011364 | 4654226.808158 |
| T500k_2 | net_seed7 | 0.025335 | 39 | 0 | 0.011710 | 4645549.208125 |
| T500k_3 | backface | 0.003049 | 39 | 0 | 0.003413 | 4481824.007676 |
| T500k_3 | lookup | 0.161826 | 39 | 0 | 0.121212 | 4402468.807245 |
| T500k_3 | margin | 0.033088 | 39 | 0 | 0.038288 | 4467714.007649 |
| T500k_3 | measured | 0.156109 | 39 | 0 | 0.041190 | 4404330.007270 |
| T500k_3 | net_seed1337 | 0.020921 | 39 | 0 | 0.014888 | 4446458.407597 |
| T500k_3 | net_seed2024 | 0.016949 | 39 | 0 | 0.012308 | 4447391.607613 |
| T500k_3 | net_seed7 | 0.023305 | 39 | 0 | 0.012407 | 4446256.807593 |

## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full tree is not counted)

| mesh | entry-tree bytes by arm |
|---|---|
| T100k_1 | backface 208631872, lookup 77915812, margin 146297420, measured 81827016, net_seed1337 89804756, net_seed2024 89532740, net_seed7 91361456 |
| T100k_2 | backface 259035720, lookup 180620612, margin 235420820, measured 181656468, net_seed1337 206318772, net_seed2024 210700476, net_seed7 207994708 |
| T100k_3 | backface 192192496, lookup 65886328, margin 173528640, measured 69041244, net_seed1337 70789712, net_seed2024 71427172, net_seed7 70442920 |
| T250k_1 | backface 458771940, lookup 258460272, margin 404884660, measured 262947296, net_seed1337 328926116, net_seed2024 325533532, net_seed7 323543032 |
| T250k_2 | backface 453238388, lookup 234717032, margin 399867416, measured 238598956, net_seed1337 279171032, net_seed2024 286819648, net_seed7 280560288 |
| T250k_3 | backface 437795340, lookup 215443152, margin 386682516, measured 219368552, net_seed1337 305004728, net_seed2024 303364860, net_seed7 342048500 |
| T500k_1 | backface 887144028, lookup 373452968, margin 795586548, measured 388306868, net_seed1337 539671772, net_seed2024 529362820, net_seed7 522157672 |
| T500k_2 | backface 981161888, lookup 509163188, margin 885810032, measured 518848920, net_seed1337 735668360, net_seed2024 748506612, net_seed7 732973648 |
| T500k_3 | backface 917829432, lookup 470209292, margin 831313916, measured 481106176, net_seed1337 612882892, net_seed2024 614611920, net_seed7 610292396 |

## What this does not say

- Counted cost only. Nothing is timed. The label seconds are wall-clock under the machine's load and feed the skip rule alone.
- Camera rays only. Shadow and reflection rays start outside the balls and are not covered.
- The 96 trees per mesh and their fallback tree are not charged; the arm bytes count the entry trees that built a tree, not the shared full tree, and are reported only.
- Tree size, not culling: at shells 2, 4 and 8 the frustum clips nothing. The normal-cone row uses the exact eye and reports no hole share.
- The network's interleaved rows were part of its training.
- Not measured: break-even rays against default SAH, near shells 0.4, 0.6 and 1 (served by the fallback), and a full-tree baseline for the path cost, which is a raw sum.
- The entry lookup and the swap of a tree on leaving a ball are not timed (no per-exit cost).
- Stress poses sit at 0.9 x the ball radius only; rim poses between 0.9 and 1.0 are not sampled.
- A demoted gated mesh is treated as open and reported beside the gate; a mesh beside the gate has no labels and no network.
- Quick runs measure curved_torus only, with 16 directions per shell, and are never a verdict.
