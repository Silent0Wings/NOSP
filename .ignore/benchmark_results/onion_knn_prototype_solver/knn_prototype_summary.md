# 32_onion_knn_prototype_solver -- onion kNN prototype solver summary (full run)

**Gate (declared):** for every seed x split of the multi-shell dataset, the condensed kNN prototype solver satisfies the lossless invariant on all training anchors, its hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

**Verdict: FAIL -- 0/6 units pass (expected 6 units)**

Status: declared, flow written, NOT RUN; gate pending owner confirmation.

## Gate table (knn_proto arm, per seed x split)

| unit | precision_nonflat | hit_rate_nonflat | invariant_ok (gate k, all order seeds) | path skip gain pp (min over paths) | path % frames >= radius map | passes gate |
|---|---|---|---|---|---|---|
| seed1337_interleaved | n/a | 0.0000 | yes | -80.33 | yes | no |
| seed1337_cap_holdout | n/a | 0.0000 | yes | -80.33 | yes | no |
| seed2027_interleaved | n/a | 0.0000 | yes | -80.33 | yes | no |
| seed2027_cap_holdout | n/a | 0.0000 | yes | -80.33 | yes | no |
| seed4242_interleaved | n/a | 0.0000 | yes | -80.33 | yes | no |
| seed4242_cap_holdout | n/a | 0.0000 | yes | -80.33 | yes | no |

## Reduction ratio and unremovable prototypes (condense, min..max over order seeds)

| unit | k | order seeds | n_train | n_kept | reduction ratio | unremovable | unserved | invariant_ok (all seeds) |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 3 | 5 | 2100 | 1220..1232 | 0.5810..0.5867 | 11..11 | 124..124 | yes |
| seed1337_interleaved | 5 | 5 | 2100 | 1128..1152 | 0.5371..0.5486 | 11..11 | 328..328 | yes |
| seed1337_interleaved | 8 | 5 | 2100 | 1129..1140 | 0.5376..0.5429 | 11..11 | 565..565 | yes |
| seed1337_cap_holdout | 3 | 5 | 2100 | 1210..1252 | 0.5762..0.5962 | 9..9 | 100..100 | yes |
| seed1337_cap_holdout | 5 | 5 | 2100 | 1116..1129 | 0.5314..0.5376 | 9..9 | 309..309 | yes |
| seed1337_cap_holdout | 8 | 5 | 2100 | 1095..1130 | 0.5214..0.5381 | 9..9 | 522..522 | yes |
| seed2027_interleaved | 3 | 5 | 2100 | 1209..1226 | 0.5757..0.5838 | 9..9 | 136..136 | yes |
| seed2027_interleaved | 5 | 5 | 2100 | 1148..1176 | 0.5467..0.5600 | 9..9 | 322..322 | yes |
| seed2027_interleaved | 8 | 5 | 2100 | 1152..1192 | 0.5486..0.5676 | 9..9 | 543..543 | yes |
| seed2027_cap_holdout | 3 | 5 | 2100 | 1253..1283 | 0.5967..0.6110 | 7..7 | 116..116 | yes |
| seed2027_cap_holdout | 5 | 5 | 2100 | 1126..1160 | 0.5362..0.5524 | 7..7 | 343..343 | yes |
| seed2027_cap_holdout | 8 | 5 | 2100 | 1181..1201 | 0.5624..0.5719 | 7..7 | 538..538 | yes |
| seed4242_interleaved | 3 | 5 | 2100 | 1258..1275 | 0.5990..0.6071 | 7..7 | 123..123 | yes |
| seed4242_interleaved | 5 | 5 | 2100 | 1166..1191 | 0.5552..0.5671 | 7..7 | 335..335 | yes |
| seed4242_interleaved | 8 | 5 | 2100 | 1174..1199 | 0.5590..0.5710 | 7..7 | 550..550 | yes |
| seed4242_cap_holdout | 3 | 5 | 2100 | 1259..1279 | 0.5995..0.6090 | 8..8 | 111..111 | yes |
| seed4242_cap_holdout | 5 | 5 | 2100 | 1147..1166 | 0.5462..0.5552 | 8..8 | 341..341 | yes |
| seed4242_cap_holdout | 8 | 5 | 2100 | 1176..1207 | 0.5600..0.5748 | 8..8 | 530..530 | yes |

## Held-out live arms (test fold, every arm; reported)

| unit | arm | n_test | n_nonflat | hits | hits (non-flat) | precision (non-flat) | hit rate (non-flat) | parity mismatches |
|---|---|---|---|---|---|---|---|---|
| seed1337_interleaved | knn_proto | 450 | 319 | 0 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | nearest_proto | 450 | 319 | 450 | 319 | 0.3448 | 1.0000 | 0 |
| seed1337_interleaved | constant | 450 | 319 | 450 | 319 | 0.0157 | 1.0000 | 0 |
| seed1337_cap_holdout | knn_proto | 450 | 347 | 0 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | nearest_proto | 450 | 347 | 450 | 347 | 0.2017 | 1.0000 | 0 |
| seed1337_cap_holdout | constant | 450 | 347 | 450 | 347 | 0.0086 | 1.0000 | 0 |
| seed2027_interleaved | knn_proto | 450 | 314 | 0 | 0 | n/a | 0.0000 | 0 |
| seed2027_interleaved | nearest_proto | 450 | 314 | 450 | 314 | 0.3217 | 1.0000 | 0 |
| seed2027_interleaved | constant | 450 | 314 | 450 | 314 | 0.0287 | 1.0000 | 0 |
| seed2027_cap_holdout | knn_proto | 450 | 234 | 0 | 0 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | nearest_proto | 450 | 234 | 450 | 234 | 0.2009 | 1.0000 | 0 |
| seed2027_cap_holdout | constant | 450 | 234 | 450 | 234 | 0.0085 | 1.0000 | 0 |
| seed4242_interleaved | knn_proto | 450 | 321 | 0 | 0 | n/a | 0.0000 | 0 |
| seed4242_interleaved | nearest_proto | 450 | 321 | 450 | 321 | 0.3738 | 1.0000 | 0 |
| seed4242_interleaved | constant | 450 | 321 | 450 | 321 | 0.0218 | 1.0000 | 0 |
| seed4242_cap_holdout | knn_proto | 450 | 226 | 0 | 0 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | nearest_proto | 450 | 226 | 450 | 226 | 0.2035 | 1.0000 | 0 |
| seed4242_cap_holdout | constant | 450 | 226 | 450 | 226 | 0.0088 | 1.0000 | 0 |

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
| seed2027_interleaved | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_interleaved | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_interleaved | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_interleaved | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_interleaved | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_cap_holdout | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_cap_holdout | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_cap_holdout | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_cap_holdout | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed2027_cap_holdout | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_interleaved | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_interleaved | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_interleaved | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_interleaved | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_interleaved | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_cap_holdout | 0.90 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_cap_holdout | 0.95 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_cap_holdout | 0.97 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_cap_holdout | 0.98 | no | n/a | n/a | n/a | n/a | n/a | n/a |
| seed4242_cap_holdout | 0.99 | no | n/a | n/a | n/a | n/a | n/a | n/a |

## Path replay (per seed x split; reported, gated through path skip gain and % frames)

| unit | path | arm | frames | skip rate | mean rho (non-flat) | min rho (non-flat) | % frames rho >= 0.97 |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed1337_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed1337_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed1337_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed1337_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed1337_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |
| seed1337_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed1337_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed1337_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed1337_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed1337_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed1337_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |
| seed2027_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed2027_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed2027_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed2027_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed2027_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed2027_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |
| seed2027_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed2027_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed2027_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed2027_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed2027_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed2027_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |
| seed4242_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed4242_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed4242_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed4242_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed4242_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed4242_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |
| seed4242_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | -2.0904 | 22.67 |
| seed4242_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | -1.1379 | 8.00 |
| seed4242_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 0.0829 | 86.00 |
| seed4242_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | -3.1741 | 24.17 |
| seed4242_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | -0.6291 | 56.50 |
| seed4242_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 0.8516 | 99.67 |

Units: 6 (expected 6). Configuration: k_values [3, 5, 8], order_seeds [0, 1, 2, 3, 4], gate k 5, order seed 0, precision 0.97, confidence 0.95.

