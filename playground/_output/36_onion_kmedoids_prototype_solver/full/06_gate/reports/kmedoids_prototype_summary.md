# 36_onion_kmedoids_prototype_solver -- onion k-medoids prototype solver summary (full run)

**Gate (declared):** for every seed x split of the multi-shell dataset, the k-medoids prototype solver's hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

**Verdict: FAIL -- 0/6 units pass (expected 6 units)**

## Gate table (chosen K, per seed x split)

| unit | K | prototypes | precision_nonflat | hit_rate_nonflat | path skip gain pp (min over paths) | path % frames >= radius map | passes gate |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 8 | 350 | n/a | 0.0000 | -80.33 | yes | no |
| seed1337_cap_holdout | 8 | 389 | n/a | 0.0000 | -80.33 | yes | no |
| seed2027_interleaved | 8 | 381 | n/a | 0.0000 | -80.33 | yes | no |
| seed2027_cap_holdout | 8 | 352 | n/a | 0.0000 | -80.33 | yes | no |
| seed4242_interleaved | 8 | 385 | n/a | 0.0000 | -80.33 | yes | no |
| seed4242_cap_holdout | 8 | 354 | n/a | 0.0000 | -80.33 | yes | no |

## Cluster sweep (train size and coverage, calibration hit rule; reported)

| unit | K | clusters used | prototypes | reduction ratio | train served | feasible | calib hit rate |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | 8 | 8 | 350 | 0.1667 | 0.3786 | no | 0.0000 |
| seed1337_interleaved | 16 | 16 | 543 | 0.2586 | 0.4429 | no | 0.0000 |
| seed1337_interleaved | 32 | 32 | 677 | 0.3224 | 0.5133 | no | 0.0000 |
| seed1337_interleaved | 64 | 64 | 792 | 0.3771 | 0.5567 | no | 0.0000 |
| seed1337_cap_holdout | 8 | 8 | 389 | 0.1852 | 0.4381 | no | 0.0000 |
| seed1337_cap_holdout | 16 | 16 | 570 | 0.2714 | 0.4671 | no | 0.0000 |
| seed1337_cap_holdout | 32 | 32 | 717 | 0.3414 | 0.5110 | no | 0.0000 |
| seed1337_cap_holdout | 64 | 64 | 832 | 0.3962 | 0.5676 | no | 0.0000 |
| seed2027_interleaved | 8 | 8 | 381 | 0.1814 | 0.3643 | no | 0.0000 |
| seed2027_interleaved | 16 | 16 | 556 | 0.2648 | 0.4500 | no | 0.0000 |
| seed2027_interleaved | 32 | 32 | 722 | 0.3438 | 0.5124 | no | 0.0000 |
| seed2027_interleaved | 64 | 64 | 842 | 0.4010 | 0.5529 | no | 0.0000 |
| seed2027_cap_holdout | 8 | 8 | 352 | 0.1676 | 0.3643 | no | 0.0000 |
| seed2027_cap_holdout | 16 | 16 | 522 | 0.2486 | 0.4186 | no | 0.0000 |
| seed2027_cap_holdout | 32 | 32 | 685 | 0.3262 | 0.4719 | no | 0.0000 |
| seed2027_cap_holdout | 64 | 64 | 838 | 0.3990 | 0.5467 | no | 0.0000 |
| seed4242_interleaved | 8 | 8 | 385 | 0.1833 | 0.3938 | no | 0.0000 |
| seed4242_interleaved | 16 | 16 | 580 | 0.2762 | 0.4629 | no | 0.0000 |
| seed4242_interleaved | 32 | 32 | 722 | 0.3438 | 0.5133 | no | 0.0000 |
| seed4242_interleaved | 64 | 64 | 866 | 0.4124 | 0.5724 | no | 0.0000 |
| seed4242_cap_holdout | 8 | 8 | 354 | 0.1686 | 0.3957 | no | 0.0000 |
| seed4242_cap_holdout | 16 | 16 | 524 | 0.2495 | 0.4348 | no | 0.0000 |
| seed4242_cap_holdout | 32 | 32 | 682 | 0.3248 | 0.4914 | no | 0.0000 |
| seed4242_cap_holdout | 64 | 64 | 839 | 0.3995 | 0.5519 | no | 0.0000 |

## Held-out live arms against idea 32's condensed set (test fold; reported)

| unit | prototype set | arm | n_nonflat | hits (non-flat) | precision (non-flat) | hit rate (non-flat) | parity mismatches |
|---|---|---|---|---|---|---|---|
| seed1337_interleaved | K=8 | knn_proto | 319 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | K=8 | nearest_proto | 319 | 319 | 0.1912 | 1.0000 | 0 |
| seed1337_interleaved | K=8 | constant | 319 | 319 | 0.0157 | 1.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (1152) | knn_proto | 319 | 0 | n/a | 0.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (1152) | nearest_proto | 319 | 319 | 0.3448 | 1.0000 | 0 |
| seed1337_interleaved | idea 32 condensed (1152) | constant | 319 | 319 | 0.0157 | 1.0000 | 0 |
| seed1337_cap_holdout | K=8 | knn_proto | 347 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | K=8 | nearest_proto | 347 | 347 | 0.1643 | 1.0000 | 0 |
| seed1337_cap_holdout | K=8 | constant | 347 | 347 | 0.0086 | 1.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (1120) | knn_proto | 347 | 0 | n/a | 0.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (1120) | nearest_proto | 347 | 347 | 0.2017 | 1.0000 | 0 |
| seed1337_cap_holdout | idea 32 condensed (1120) | constant | 347 | 347 | 0.0086 | 1.0000 | 0 |
| seed2027_interleaved | K=8 | knn_proto | 314 | 0 | n/a | 0.0000 | 0 |
| seed2027_interleaved | K=8 | nearest_proto | 314 | 314 | 0.1401 | 1.0000 | 0 |
| seed2027_interleaved | K=8 | constant | 314 | 314 | 0.0287 | 1.0000 | 0 |
| seed2027_interleaved | idea 32 condensed (1148) | knn_proto | 314 | 0 | n/a | 0.0000 | 0 |
| seed2027_interleaved | idea 32 condensed (1148) | nearest_proto | 314 | 314 | 0.3217 | 1.0000 | 0 |
| seed2027_interleaved | idea 32 condensed (1148) | constant | 314 | 314 | 0.0287 | 1.0000 | 0 |
| seed2027_cap_holdout | K=8 | knn_proto | 234 | 0 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | K=8 | nearest_proto | 234 | 234 | 0.2094 | 1.0000 | 0 |
| seed2027_cap_holdout | K=8 | constant | 234 | 234 | 0.0085 | 1.0000 | 0 |
| seed2027_cap_holdout | idea 32 condensed (1136) | knn_proto | 234 | 0 | n/a | 0.0000 | 0 |
| seed2027_cap_holdout | idea 32 condensed (1136) | nearest_proto | 234 | 234 | 0.2009 | 1.0000 | 0 |
| seed2027_cap_holdout | idea 32 condensed (1136) | constant | 234 | 234 | 0.0085 | 1.0000 | 0 |
| seed4242_interleaved | K=8 | knn_proto | 321 | 0 | n/a | 0.0000 | 0 |
| seed4242_interleaved | K=8 | nearest_proto | 321 | 321 | 0.1838 | 1.0000 | 0 |
| seed4242_interleaved | K=8 | constant | 321 | 321 | 0.0218 | 1.0000 | 0 |
| seed4242_interleaved | idea 32 condensed (1167) | knn_proto | 321 | 0 | n/a | 0.0000 | 0 |
| seed4242_interleaved | idea 32 condensed (1167) | nearest_proto | 321 | 321 | 0.3738 | 1.0000 | 0 |
| seed4242_interleaved | idea 32 condensed (1167) | constant | 321 | 321 | 0.0218 | 1.0000 | 0 |
| seed4242_cap_holdout | K=8 | knn_proto | 226 | 0 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | K=8 | nearest_proto | 226 | 226 | 0.1416 | 1.0000 | 0 |
| seed4242_cap_holdout | K=8 | constant | 226 | 226 | 0.0088 | 1.0000 | 0 |
| seed4242_cap_holdout | idea 32 condensed (1150) | knn_proto | 226 | 0 | n/a | 0.0000 | 0 |
| seed4242_cap_holdout | idea 32 condensed (1150) | nearest_proto | 226 | 226 | 0.2035 | 1.0000 | 0 |
| seed4242_cap_holdout | idea 32 condensed (1150) | constant | 226 | 226 | 0.0088 | 1.0000 | 0 |

## Path replay (chosen K; gated through path skip gain and % frames)

| unit | path | arm | frames | skip rate | mean rho (non-flat) | % frames rho >= 0.97 |
|---|---|---|---|---|---|---|
| seed1337_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed1337_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed1337_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed1337_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed1337_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed1337_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed1337_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed1337_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed1337_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed1337_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed1337_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed1337_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed1337_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed1337_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |
| seed2027_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed2027_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed2027_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed2027_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed2027_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed2027_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed2027_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |
| seed2027_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed2027_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed2027_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed2027_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed2027_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed2027_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed2027_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed2027_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |
| seed4242_interleaved | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed4242_interleaved | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed4242_interleaved | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed4242_interleaved | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed4242_interleaved | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed4242_interleaved | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_interleaved | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed4242_interleaved | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |
| seed4242_cap_holdout | slow_orbit | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | slow_orbit | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | slow_orbit | constant | 600 | 0.9983 | 0.0360 | 24.17 |
| seed4242_cap_holdout | slow_orbit | radius_map | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fly_through | constant | 600 | 0.9983 | 0.0532 | 8.00 |
| seed4242_cap_holdout | fly_through | radius_map | 600 | 0.2883 | 0.9650 | 86.00 |
| seed4242_cap_holdout | subpixel_jitter | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | subpixel_jitter | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | subpixel_jitter | constant | 600 | 0.9983 | -0.1339 | 56.50 |
| seed4242_cap_holdout | subpixel_jitter | radius_map | 600 | 0.0733 | 0.9982 | 99.67 |
| seed4242_cap_holdout | fast_flick | every_frame | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fast_flick | knn_proto | 600 | 0.0000 | 1.0000 | 100.00 |
| seed4242_cap_holdout | fast_flick | constant | 600 | 0.9983 | 0.1147 | 22.67 |
| seed4242_cap_holdout | fast_flick | radius_map | 600 | 0.8033 | 1.0000 | 100.00 |

Units: 6 (expected 6). Sweep [8, 16, 32, 64], vote k 5, graph neighbours 8.

