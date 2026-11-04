# 29_knn_confidence_gate -- kNN confidence gate summary (full run)

**Gate (declared):** for every seed x split of the multi-shell dataset, the calibrated G1 gate keeps rho >= 0.97 on >= 97 % of accepted non-flat test poses with non-flat coverage >= 35 %, and its coverage is >= 10 pp above the distance-only gate calibrated to the same precision

**Verdict: FAIL -- 0/6 units pass (expected 6 units)**

Detail: every seed x split must satisfy precision_nonflat >= 0.97 and coverage_nonflat >= 0.35 and coverage_gain_pp >= 10: 0/6 pass

## Gate table (G1 arm, per seed x split)

| unit | precision_nonflat (G1) | coverage_nonflat (G1) | coverage_nonflat (distance-only) | coverage_gain_pp | passes gate |
|---|---|---|---|---|---|
| seed1337_interleaved | n/a | 0.0000 | 0.0000 | 0.00 | no |
| seed1337_cap_holdout | n/a | 0.0000 | 0.0000 | 0.00 | no |
| seed2027_interleaved | n/a | 0.0000 | 0.0000 | 0.00 | no |
| seed2027_cap_holdout | n/a | 0.0000 | 0.0000 | 0.00 | no |
| seed4242_interleaved | n/a | 0.0000 | 0.0000 | 0.00 | no |
| seed4242_cap_holdout | n/a | 0.0000 | 0.0000 | 0.00 | no |

## Precision-coverage per arm per unit (held-out test, live measurement)

| unit | arm | accepted (non-flat) | precision (non-flat) | coverage (non-flat) | precision (all) | coverage (all) | parity mismatches |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_interleaved | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_interleaved | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_interleaved | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | g1 | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | distance_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | agree_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | margin_only | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | agree_margin | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | agree_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | margin_dist | 0 | n/a | 0.0000 | n/a | 0.0000 | 0 |

## Signal ablation (test, non-flat precision / coverage per unit)

| arm | signals | seed1337_interleaved | seed1337_cap_holdout | seed2027_interleaved | seed2027_cap_holdout | seed4242_interleaved | seed4242_cap_holdout |
|---|---|---|---|---|---|---|---|
| g1 | agree + margin + dist | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| distance_only | dist | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| agree_only | agree | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| margin_only | margin | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| agree_margin | agree + margin | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| agree_dist | agree + dist | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |
| margin_dist | margin + dist | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 | n/a / 0.0000 |

## Calibrated thresholds (k = gate k, calibration fold)

| unit | arm | agree_min | margin_min | dist_max | feasible | calib precision | calib CP lower | calib coverage |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | g1 | None | None | None | False | n/a | n/a | n/a |
| seed1337_interleaved | distance_only | None | None | None | False | n/a | n/a | n/a |
| seed1337_cap_holdout | g1 | None | None | None | False | n/a | n/a | n/a |
| seed1337_cap_holdout | distance_only | None | None | None | False | n/a | n/a | n/a |
| seed2027_interleaved | g1 | None | None | None | False | n/a | n/a | n/a |
| seed2027_interleaved | distance_only | None | None | None | False | n/a | n/a | n/a |
| seed2027_cap_holdout | g1 | None | None | None | False | n/a | n/a | n/a |
| seed2027_cap_holdout | distance_only | None | None | None | False | n/a | n/a | n/a |
| seed4242_interleaved | g1 | None | None | None | False | n/a | n/a | n/a |
| seed4242_interleaved | distance_only | None | None | None | False | n/a | n/a | n/a |
| seed4242_cap_holdout | g1 | None | None | None | False | n/a | n/a | n/a |
| seed4242_cap_holdout | distance_only | None | None | None | False | n/a | n/a | n/a |

## Conformal check (random resplits of calib + test, g1; reported, not gated)

| unit | resplits | with acceptance | precision >= target | fraction (of accepting) | no acceptance | infeasible fit | median precision |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 200 | 0 | 0 | n/a | 200 | 200 | n/a |
| seed1337_cap_holdout | 200 | 0 | 0 | n/a | 200 | 200 | n/a |
| seed2027_interleaved | 200 | 0 | 0 | n/a | 200 | 200 | n/a |
| seed2027_cap_holdout | 200 | 0 | 0 | n/a | 200 | 200 | n/a |
| seed4242_interleaved | 200 | 0 | 0 | n/a | 200 | 200 | n/a |
| seed4242_cap_holdout | 200 | 0 | 0 | n/a | 200 | 200 | n/a |

## k sweep (calibration fold, g1 arm; reported, not gated)

| unit | k | feasible | agree_min | margin_min | dist_max | calib precision | calib CP lower | calib coverage |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 3 | False | None | None | None | n/a | n/a | n/a |
| seed1337_interleaved | 5 | False | None | None | None | n/a | n/a | n/a |
| seed1337_interleaved | 8 | False | None | None | None | n/a | n/a | n/a |
| seed1337_cap_holdout | 3 | False | None | None | None | n/a | n/a | n/a |
| seed1337_cap_holdout | 5 | False | None | None | None | n/a | n/a | n/a |
| seed1337_cap_holdout | 8 | False | None | None | None | n/a | n/a | n/a |
| seed2027_interleaved | 3 | False | None | None | None | n/a | n/a | n/a |
| seed2027_interleaved | 5 | False | None | None | None | n/a | n/a | n/a |
| seed2027_interleaved | 8 | False | None | None | None | n/a | n/a | n/a |
| seed2027_cap_holdout | 3 | False | None | None | None | n/a | n/a | n/a |
| seed2027_cap_holdout | 5 | False | None | None | None | n/a | n/a | n/a |
| seed2027_cap_holdout | 8 | False | None | None | None | n/a | n/a | n/a |
| seed4242_interleaved | 3 | False | None | None | None | n/a | n/a | n/a |
| seed4242_interleaved | 5 | False | None | None | None | n/a | n/a | n/a |
| seed4242_interleaved | 8 | False | None | None | None | n/a | n/a | n/a |
| seed4242_cap_holdout | 3 | False | None | None | None | n/a | n/a | n/a |
| seed4242_cap_holdout | 5 | False | None | None | None | n/a | n/a | n/a |
| seed4242_cap_holdout | 8 | False | None | None | None | n/a | n/a | n/a |

## Path replay (first unit's thresholds; reported, not gated)

| path | arm | frames | skip rate | mean rho (non-flat) | min rho (non-flat) | % frames rho >= 0.97 |
|---|---|---|---|---|---|---|
| fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fast_flick | g1_lookup | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fast_flick | g2_hold | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fast_flick | distance_only | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fly_through | g1_lookup | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fly_through | g2_hold | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fly_through | distance_only | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| slow_orbit | g1_lookup | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| slow_orbit | g2_hold | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| slow_orbit | distance_only | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| subpixel_jitter | g1_lookup | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| subpixel_jitter | g2_hold | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| subpixel_jitter | distance_only | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |

Units: 6 (expected 6). Configuration: k_values [3, 5, 8], k_gate 5, precision 0.97, confidence 0.95.

