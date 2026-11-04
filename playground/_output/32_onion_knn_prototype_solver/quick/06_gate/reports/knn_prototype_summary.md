# 32_onion_knn_prototype_solver -- onion kNN prototype solver summary (quick run)

**Gate (declared):** for every seed x split of the multi-shell dataset, the condensed kNN prototype solver satisfies the lossless invariant on all training anchors, its hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

**Verdict: FAIL -- 0/2 units pass (expected 2 units)**

Status: declared, flow written, NOT RUN; gate pending owner confirmation.

Quick mode: wiring only, never a verdict (PLAYGROUND_RULES rule 5).

## Gate table (knn_proto arm, per seed x split)

| unit | precision_nonflat | hit_rate_nonflat | invariant_ok (gate k, all order seeds) | path skip gain pp (min over paths) | path % frames >= radius map | passes gate |
|---|---|---|---|---|---|---|
| seed1337_interleaved | n/a | 0.0000 | yes | -98.33 | yes | no |
| seed1337_cap_holdout | n/a | 0.0000 | yes | -98.33 | yes | no |

## Reduction ratio and unremovable prototypes (condense, min..max over order seeds)

| unit | k | order seeds | n_train | n_kept | reduction ratio | unremovable | unserved | invariant_ok (all seeds) |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 5 | 1 | 700 | 276..276 | 0.3943..0.3943 | 4..4 | 129..129 | yes |
| seed1337_cap_holdout | 5 | 1 | 700 | 262..262 | 0.3743..0.3743 | 4..4 | 132..132 | yes |

## Held-out live arms (test fold, every arm; reported)

| unit | arm | n_test | n_nonflat | hits | hits (non-flat) | precision (non-flat) | hit rate (non-flat) | parity mismatches |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | knn_proto | 150 | 73 | 0 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | nearest_proto | 150 | 73 | 150 | 73 | 0.4384 | 1.0000 | 0 |
| seed1337_interleaved | constant | 150 | 73 | 150 | 73 | 0.0274 | 1.0000 | 0 |
| seed1337_cap_holdout | knn_proto | 150 | 97 | 0 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | nearest_proto | 150 | 97 | 150 | 97 | 0.2474 | 1.0000 | 0 |
| seed1337_cap_holdout | constant | 150 | 97 | 150 | 97 | 0.0000 | 1.0000 | 0 |

## Precision-hit-rate curve (calibration fold, gate k; reported)

| unit | target precision | feasible | agree_min | margin_min | dist_max | calib precision | calib CP lower | calib hit rate (non-flat) |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_interleaved | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_interleaved | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_interleaved | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_interleaved | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_cap_holdout | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_cap_holdout | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_cap_holdout | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_cap_holdout | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed1337_cap_holdout | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |

## Path replay (per seed x split; reported, gated through path skip gain and % frames)

| unit | path | arm | frames | skip rate | mean rho (non-flat) | min rho (non-flat) | % frames rho >= 0.97 |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | fast_flick | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | constant | 60 | 0.9833 | 0.0663 | -0.0292 | 0.00 |
| seed1337_interleaved | fast_flick | radius_map | 60 | 0.8333 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | constant | 60 | 0.9833 | 0.0800 | -0.1875 | 10.00 |
| seed1337_interleaved | fly_through | radius_map | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | constant | 60 | 0.9833 | -0.0756 | -1.7714 | 8.33 |
| seed1337_interleaved | slow_orbit | radius_map | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | constant | 60 | 0.9833 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | radius_map | 60 | 0.9833 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | constant | 60 | 0.9833 | 0.0663 | -0.0292 | 0.00 |
| seed1337_cap_holdout | fast_flick | radius_map | 60 | 0.8333 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | constant | 60 | 0.9833 | 0.0800 | -0.1875 | 10.00 |
| seed1337_cap_holdout | fly_through | radius_map | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | constant | 60 | 0.9833 | -0.0756 | -1.7714 | 8.33 |
| seed1337_cap_holdout | slow_orbit | radius_map | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | every_frame | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | knn_proto | 60 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | constant | 60 | 0.9833 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | radius_map | 60 | 0.9833 | 1.0000 | 1.0000 | 100.00 |

Units: 2 (expected 2). Configuration: k_values [5], order_seeds [0], gate k 5, order seed 0, precision 0.97, confidence 0.95.

