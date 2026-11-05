# 36_onion_kmedoids_prototype_solver -- onion k-medoids prototype solver summary (quick run)

**Gate (declared):** for every seed x split of the multi-shell dataset, the k-medoids prototype solver's hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

**Verdict: FAIL -- 0/2 units pass (expected 2 units)**

Quick mode: wiring only, never a verdict (PLAYGROUND_RULES rule 5).

## Gate table (chosen K, per seed x split)

| unit | K | prototypes | precision_nonflat | hit_rate_nonflat | path skip gain pp (min over paths) | path % frames >= radius map | passes gate |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 8 | 62 | n/a | 0.0000 | -98.33 | yes | no |
| seed1337_cap_holdout | 8 | 83 | n/a | 0.0000 | -98.33 | yes | no |

## Cluster sweep (train size and coverage, calibration hit rule; reported)

| unit | K | clusters used | prototypes | reduction ratio | train served | feasible | calib hit rate |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 8 | 8 | 62 | 0.0886 | 0.4243 | no | 0.0000 |
| seed1337_interleaved | 16 | 16 | 103 | 0.1471 | 0.4314 | no | 0.0000 |
| seed1337_cap_holdout | 8 | 8 | 83 | 0.1186 | 0.5029 | no | 0.0000 |
| seed1337_cap_holdout | 16 | 16 | 148 | 0.2114 | 0.4986 | no | 0.0000 |

## Held-out live arms against idea 32's condensed set (test fold; reported)

| unit | prototype set | arm | n_nonflat | hits (non-flat) | precision (non-flat) | hit rate (non-flat) | parity mismatches |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | K=8 | knn_proto | 73 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | K=8 | nearest_proto | 73 | 73 | 0.2055 | 1.0000 | 0 |
| seed1337_interleaved | K=8 | constant | 73 | 73 | 0.0274 | 1.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (276) | knn_proto | 73 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (276) | nearest_proto | 73 | 73 | 0.4384 | 1.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (276) | constant | 73 | 73 | 0.0274 | 1.0000 | 0 |
| seed1337_cap_holdout | K=8 | knn_proto | 97 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | K=8 | nearest_proto | 97 | 97 | 0.2474 | 1.0000 | 0 |
| seed1337_cap_holdout | K=8 | constant | 97 | 97 | 0.0000 | 1.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (262) | knn_proto | 97 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (262) | nearest_proto | 97 | 97 | 0.2474 | 1.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (262) | constant | 97 | 97 | 0.0000 | 1.0000 | 0 |

## Path replay (chosen K; gated through path skip gain and % frames)

| unit | path | arm | frames | skip rate | mean rho (non-flat) | % frames rho >= 0.97 |
|---|---|---|---|---|---|---|
| seed1337_interleaved | slow_orbit | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | constant | 60 | 0.9833 | -0.0756 | 8.33 |
| seed1337_interleaved | slow_orbit | radius_map | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | constant | 60 | 0.9833 | 0.0800 | 10.00 |
| seed1337_interleaved | fly_through | radius_map | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | constant | 60 | 0.9833 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | radius_map | 60 | 0.9833 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | constant | 60 | 0.9833 | 0.0663 | 0.00 |
| seed1337_interleaved | fast_flick | radius_map | 60 | 0.8333 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | constant | 60 | 0.9833 | -0.0756 | 8.33 |
| seed1337_cap_holdout | slow_orbit | radius_map | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | constant | 60 | 0.9833 | 0.0800 | 10.00 |
| seed1337_cap_holdout | fly_through | radius_map | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | constant | 60 | 0.9833 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | radius_map | 60 | 0.9833 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | every_frame | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | knn_proto | 60 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | constant | 60 | 0.9833 | 0.0663 | 0.00 |
| seed1337_cap_holdout | fast_flick | radius_map | 60 | 0.8333 | 1.0000 | 100.00 |

Units: 2 (expected 2). Sweep [8, 16], vote k 5, graph neighbours 8.

