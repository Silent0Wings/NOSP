# Idea 231: splats behind one onion cache (full run)

## Deciding numbers (arm onion, the idea)

- **bonsai** against const_best (the gated baseline, stop 0.065): 3.31 % faster (median per-view ratio 0.9669, 95 % range 0.9656 to 0.9709; gate limit 1.015).
- **bonsai** against base_t03 (winner 220's arm, reported, no criterion): 10.96 % faster (median per-view ratio 0.8904, 95 % range 0.8867 to 0.8943).
- **bonsai** at 30 dB: 96 of 96 judged views; worst 32.36 dB, median 34.53 dB (base_t03 worst 39.47 dB, const_best worst 32.33 dB).
- **truck** against const_best (the gated baseline, stop 0.05): 1.97 % faster (median per-view ratio 0.9803, 95 % range 0.9763 to 0.9908; gate limit 1.015).
- **truck** against base_t03 (winner 220's arm, reported, no criterion): 6.84 % faster (median per-view ratio 0.9316, 95 % range 0.9261 to 0.9411).
- **truck** at 30 dB: 96 of 96 judged views; worst 32.94 dB, median 34.78 dB (base_t03 worst 37.04 dB, const_best worst 32.32 dB).
- **garden** against const_best (the gated baseline, stop 0.08): -0.27 % faster (median per-view ratio 1.0027, 95 % range 0.9980 to 1.0045; gate limit 1.015).
- **garden** against base_t03 (winner 220's arm, reported, no criterion): 10.91 % faster (median per-view ratio 0.8909, 95 % range 0.8845 to 0.9042).
- **garden** at 30 dB: 96 of 96 judged views; worst 32.29 dB, median 33.33 dB (base_t03 worst 39.29 dB, const_best worst 30.47 dB).
- **stump** against const_best (the gated baseline, stop 0.1): 2.35 % faster (median per-view ratio 0.9765, 95 % range 0.9507 to 0.9788; gate limit 1.015).
- **stump** against base_t03 (winner 220's arm, reported, no criterion): 15.58 % faster (median per-view ratio 0.8442, 95 % range 0.8289 to 0.8580).
- **stump** at 30 dB: 96 of 96 judged views; worst 34.49 dB, median 35.86 dB (base_t03 worst 44.04 dB, const_best worst 32.46 dB).

Validity: pins and decode hashes equal winner 220's and idea 219's, idea 230's files pinned yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % yes, oracle_both at rung 0 equal to base_t03 on calib views (policy230.bin) yes, layer 2 route equal to base_t03 on calib views yes, onion_cold picture equal to onion on every judged view yes, Turbo before and after each timed stage yes, const_best holds 30 dB on every judged view (validity note) yes, every stage ran (renders, parity, counts, C++ against the flat reference and numpy) yes.

## Twins (picture equal, time within the tolerance)
- bonsai: base_twin ratio 1.0010; const_twin ratio 1.0014 (tolerance 1.5 %)
- truck: base_twin ratio 0.9992; const_twin ratio 1.0005 (tolerance 1.5 %)
- garden: base_twin ratio 1.0017; const_twin ratio 0.9997 (tolerance 1.5 %)
- stump: base_twin ratio 1.0002; const_twin ratio 1.0004 (tolerance 1.5 %)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)
- bonsai: contrib_eps 0; cells hidden that had a contribution, per onion median 0.0 and largest 1 (largest hidden contribution 0.0429); onion_net median 0.0 and largest 1 (largest hidden contribution 0.0429); frustum_t03 median 0.0 and largest 0 (largest hidden contribution 0.0000)
- truck: contrib_eps 0; cells hidden that had a contribution, per onion median 0.0 and largest 0 (largest hidden contribution 0.0000); onion_net median 0.0 and largest 0 (largest hidden contribution 0.0000); frustum_t03 median 0.0 and largest 0 (largest hidden contribution 0.0000)
- garden: contrib_eps 0; cells hidden that had a contribution, per onion median 0.0 and largest 0 (largest hidden contribution 0.0000); onion_net median 0.0 and largest 0 (largest hidden contribution 0.0000); frustum_t03 median 0.0 and largest 0 (largest hidden contribution 0.0000)
- stump: contrib_eps 0; cells hidden that had a contribution, per onion median 0.0 and largest 6 (largest hidden contribution 0.0128); onion_net median 0.0 and largest 6 (largest hidden contribution 0.0128); frustum_t03 median 0.0 and largest 0 (largest hidden contribution 0.0000)
- bonsai memory (MB): cells file 0.493, onion file 0.114, onion table 0.537, model 2.651, network 0.552, policy230 1.938, total 6.284
- truck memory (MB): cells file 0.480, onion file 0.001, onion table 0.537, model 0.891, network 0.552, policy230 1.751, total 4.211
- garden memory (MB): cells file 0.476, onion file 0.111, onion table 0.537, model 1.651, network 0.552, policy230 1.685, total 5.011
- stump memory (MB): cells file 0.494, onion file 0.114, onion table 0.537, model 1.654, network 0.552, policy230 1.734, total 5.084
- bonsai onion: worst view 32.36 dB (base_t03 39.47 dB), median 34.53 dB (base_t03 43.54 dB)
- bonsai onion_cold: worst view 32.36 dB (base_t03 39.47 dB), median 34.53 dB (base_t03 43.54 dB)
- truck onion: worst view 32.94 dB (base_t03 37.04 dB), median 34.78 dB (base_t03 38.81 dB)
- truck onion_cold: worst view 32.94 dB (base_t03 37.04 dB), median 34.78 dB (base_t03 38.81 dB)
- garden onion: worst view 32.29 dB (base_t03 39.29 dB), median 33.33 dB (base_t03 40.71 dB)
- garden onion_cold: worst view 32.29 dB (base_t03 39.29 dB), median 33.33 dB (base_t03 40.71 dB)
- stump onion: worst view 34.49 dB (base_t03 44.04 dB), median 35.86 dB (base_t03 46.07 dB)
- stump onion_cold: worst view 34.49 dB (base_t03 44.04 dB), median 35.86 dB (base_t03 46.07 dB)

## Arms (per scene)

### bonsai
| arm | spec | ratio vs base_t03 (reported) | ratio vs const_best (gated) | saving vs const_best | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|
| full | none | 1.3427 | 1.4680 | -46.80 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | nan | 1.0878 | -8.78 % | 96/96 | 39.47 |
| base_twin | stop:0.03 | 1.0010 | 1.0891 | -8.91 % | 96/96 | 39.47 |
| const_best | const_best | 0.9193 | nan | n/a | 96/96 | 32.33 |
| const_twin | const_best | 0.9176 | 1.0014 | -0.14 % | 96/96 | 32.33 |
| frustum_t03 | frustum:0.03 | nan | nan | n/a | 96/96 | 39.47 |
| both | both | 0.8601 | 0.9349 | 6.51 % | 96/96 | 30.46 |
| onion | onion | 0.8904 | 0.9669 | 3.31 % | 96/96 | 32.36 |
| onion_cold | onion_cold | 0.8862 | 0.9646 | 3.54 % | 96/96 | 32.36 |
| onion_net | onion_net | 0.8871 | 0.9653 | 3.47 % | 96/96 | 32.36 |
| no_layers | no_layers | nan | nan | n/a | 96/96 | 31.53 |

### truck
| arm | spec | ratio vs base_t03 (reported) | ratio vs const_best (gated) | saving vs const_best | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|
| full | none | 1.4574 | 1.5429 | -54.29 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | nan | 1.0562 | -5.62 % | 96/96 | 37.04 |
| base_twin | stop:0.03 | 0.9992 | 1.0534 | -5.34 % | 96/96 | 37.04 |
| const_best | const_best | 0.9468 | nan | n/a | 96/96 | 32.32 |
| const_twin | const_best | 0.9483 | 1.0005 | -0.05 % | 96/96 | 32.32 |
| frustum_t03 | frustum:0.03 | nan | nan | n/a | 96/96 | 37.04 |
| both | both | 0.9140 | 0.9685 | 3.15 % | 96/96 | 32.50 |
| onion | onion | 0.9316 | 0.9803 | 1.97 % | 96/96 | 32.94 |
| onion_cold | onion_cold | 0.9320 | 0.9848 | 1.52 % | 96/96 | 32.94 |
| onion_net | onion_net | 0.9696 | 1.0219 | -2.19 % | 96/96 | 33.76 |
| no_layers | no_layers | nan | nan | n/a | 96/96 | 32.94 |

### garden
| arm | spec | ratio vs base_t03 (reported) | ratio vs const_best (gated) | saving vs const_best | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|
| full | none | 1.4226 | 1.5955 | -59.55 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | nan | 1.1244 | -12.44 % | 96/96 | 39.29 |
| base_twin | stop:0.03 | 1.0017 | 1.1239 | -12.39 % | 96/96 | 39.29 |
| const_best | const_best | 0.8894 | nan | n/a | 96/96 | 30.47 |
| const_twin | const_best | 0.8919 | 0.9997 | 0.03 % | 96/96 | 30.47 |
| frustum_t03 | frustum:0.03 | nan | nan | n/a | 96/96 | 39.29 |
| both | both | 0.8697 | 0.9803 | 1.97 % | 96/96 | 32.29 |
| onion | onion | 0.8909 | 1.0027 | -0.27 % | 96/96 | 32.29 |
| onion_cold | onion_cold | 0.8881 | 1.0004 | -0.04 % | 96/96 | 32.29 |
| onion_net | onion_net | 0.8886 | 1.0008 | -0.08 % | 96/96 | 32.29 |
| no_layers | no_layers | nan | nan | n/a | 96/96 | 30.77 |

### stump
| arm | spec | ratio vs base_t03 (reported) | ratio vs const_best (gated) | saving vs const_best | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|
| full | none | 1.3775 | 1.5822 | -58.22 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | nan | 1.1463 | -14.63 % | 96/96 | 44.04 |
| base_twin | stop:0.03 | 1.0002 | 1.1437 | -14.37 % | 96/96 | 44.04 |
| const_best | const_best | 0.8723 | nan | n/a | 96/96 | 32.46 |
| const_twin | const_best | 0.8712 | 1.0004 | -0.04 % | 96/96 | 32.46 |
| frustum_t03 | frustum:0.03 | nan | nan | n/a | 96/96 | 44.04 |
| both | both | 0.8357 | 0.9616 | 3.84 % | 96/96 | 34.49 |
| onion | onion | 0.8442 | 0.9765 | 2.35 % | 96/96 | 34.49 |
| onion_cold | onion_cold | 0.8464 | 0.9721 | 2.79 % | 96/96 | 34.49 |
| onion_net | onion_net | 0.8452 | 0.9756 | 2.44 % | 96/96 | 34.49 |
| no_layers | no_layers | nan | nan | n/a | 96/96 | 30.86 |

## Time by part (ms per frame and share; measured, reported)

### bonsai
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 676.23 | 0.00 % | 2.38 % | 3.60 % | 2.66 % | 91.36 % | 0.00 % |
| base_t03 | 500.53 | 0.00 % | 3.22 % | 4.86 % | 3.57 % | 88.35 % | 0.00 % |
| base_twin | 500.61 | 0.00 % | 3.22 % | 4.85 % | 3.57 % | 88.36 % | 0.00 % |
| const_best | 459.35 | 0.00 % | 3.50 % | 5.29 % | 3.87 % | 87.33 % | 0.00 % |
| const_twin | 459.58 | 0.00 % | 3.50 % | 5.29 % | 3.89 % | 87.32 % | 0.00 % |
| both | 430.65 | 0.01 % | 1.93 % | 5.64 % | 4.12 % | 88.30 % | 90.62 % |
| onion | 444.77 | 0.00 % | 2.50 % | 5.46 % | 4.01 % | 88.03 % | 100.00 % |
| onion_cold | 444.34 | 0.00 % | 2.51 % | 5.47 % | 4.01 % | 88.01 % | 100.00 % |
| onion_net | 444.75 | 0.00 % | 2.50 % | 5.46 % | 4.00 % | 88.04 % | 100.00 % |
- onion against base_t03, ms per frame by part: decide +0.003; frustum -4.989; emit -0.044; sort -0.051; blend -50.676 (negative = gained)

### truck
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 679.40 | 0.00 % | 3.06 % | 2.55 % | 3.51 % | 90.88 % | 0.00 % |
| base_t03 | 463.96 | 0.00 % | 4.48 % | 3.73 % | 5.15 % | 86.64 % | 0.00 % |
| base_twin | 463.54 | 0.00 % | 4.48 % | 3.73 % | 5.13 % | 86.65 % | 0.00 % |
| const_best | 439.26 | 0.00 % | 4.73 % | 3.94 % | 5.45 % | 85.89 % | 0.00 % |
| const_twin | 439.29 | 0.00 % | 4.72 % | 3.94 % | 5.44 % | 85.91 % | 0.00 % |
| both | 426.58 | 0.01 % | 1.51 % | 4.04 % | 5.58 % | 88.86 % | 100.00 % |
| onion | 433.04 | 0.00 % | 2.49 % | 3.99 % | 5.50 % | 88.01 % | 100.00 % |
| onion_cold | 432.78 | 0.02 % | 2.50 % | 3.99 % | 5.51 % | 87.97 % | 0.00 % |
| onion_net | 448.00 | 0.00 % | 2.15 % | 3.84 % | 5.30 % | 88.71 % | 100.00 % |
- onion against base_t03, ms per frame by part: decide +0.003; frustum -9.988; emit -0.040; sort -0.071; blend -20.824 (negative = gained)

### garden
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 1283.46 | 0.00 % | 4.23 % | 4.15 % | 3.07 % | 88.55 % | 0.00 % |
| base_t03 | 889.25 | 0.00 % | 6.10 % | 5.99 % | 4.44 % | 83.46 % | 0.00 % |
| base_twin | 890.17 | 0.00 % | 6.11 % | 5.99 % | 4.44 % | 83.46 % | 0.00 % |
| const_best | 795.48 | 0.00 % | 6.83 % | 6.70 % | 4.94 % | 81.53 % | 0.00 % |
| const_twin | 795.93 | 0.00 % | 6.83 % | 6.70 % | 4.95 % | 81.52 % | 0.00 % |
| both | 779.02 | 0.01 % | 2.56 % | 6.84 % | 5.06 % | 85.53 % | 37.50 % |
| onion | 794.28 | 0.00 % | 4.51 % | 6.71 % | 4.95 % | 83.83 % | 100.00 % |
| onion_cold | 793.81 | 0.00 % | 4.50 % | 6.71 % | 4.97 % | 83.81 % | 100.00 % |
| onion_net | 794.31 | 0.00 % | 4.50 % | 6.71 % | 4.96 % | 83.82 % | 100.00 % |
- onion against base_t03, ms per frame by part: decide +0.003; frustum -18.503; emit +0.025; sort -0.116; blend -76.375 (negative = gained)

### stump
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 895.80 | 0.00 % | 5.69 % | 3.82 % | 2.89 % | 87.59 % | 0.00 % |
| base_t03 | 647.47 | 0.00 % | 7.88 % | 5.30 % | 4.01 % | 82.82 % | 0.00 % |
| base_twin | 647.34 | 0.00 % | 7.88 % | 5.29 % | 4.01 % | 82.82 % | 0.00 % |
| const_best | 564.43 | 0.00 % | 9.04 % | 6.07 % | 4.57 % | 80.32 % | 0.00 % |
| const_twin | 564.61 | 0.00 % | 9.02 % | 6.07 % | 4.58 % | 80.34 % | 0.00 % |
| both | 538.07 | 0.01 % | 2.44 % | 6.37 % | 4.80 % | 86.39 % | 90.62 % |
| onion | 545.75 | 0.00 % | 3.78 % | 6.27 % | 4.73 % | 85.21 % | 100.00 % |
| onion_cold | 546.06 | 0.00 % | 3.79 % | 6.27 % | 4.76 % | 85.18 % | 100.00 % |
| onion_net | 546.17 | 0.00 % | 3.79 % | 6.27 % | 4.74 % | 85.19 % | 100.00 % |
- onion against base_t03, ms per frame by part: decide +0.003; frustum -30.358; emit -0.074; sort -0.114; blend -71.178 (negative = gained)

## Routes and rungs (timed views, onion)
- bonsai: routes {'l1': 48, 'l0': 48}; hit share 100.00 %; rungs [0, 0, 3, 18, 66, 9, 0, 0]; write-backs seen 0
- truck: routes {'written': 96}; hit share 100.00 %; rungs [0, 36, 51, 9, 0, 0, 0, 0]; write-backs seen 0
- garden: routes {'l0': 51, 'l1': 45}; hit share 100.00 %; rungs [0, 0, 0, 81, 15, 0, 0, 0]; write-backs seen 0
- stump: routes {'l1': 96}; hit share 100.00 %; rungs [0, 0, 0, 0, 63, 33, 0, 0]; write-backs seen 0

## Benefit over the constant (counted and stated, no criterion)
- bonsai: const_best is rung 3 (stop 0.065); onion rungs on the judged views [0, 0, 4, 23, 62, 7, 0, 0]; distinct rungs 4; onion looser than const_best on 69 of 96 views (71.88 %), equal 23 (23.96 %), tighter 4 (4.17 %); const_best under 30 dB on 0 judged views where onion holds 30 dB or more.
- truck: const_best is rung 2 (stop 0.05); onion rungs on the judged views [0, 37, 50, 9, 0, 0, 0, 0]; distinct rungs 3; onion looser than const_best on 9 of 96 views (9.38 %), equal 50 (52.08 %), tighter 37 (38.54 %); const_best under 30 dB on 0 judged views where onion holds 30 dB or more.
- garden: const_best is rung 4 (stop 0.08); onion rungs on the judged views [0, 0, 0, 81, 15, 0, 0, 0]; distinct rungs 2; onion looser than const_best on 0 of 96 views (0.00 %), equal 15 (15.62 %), tighter 81 (84.38 %); const_best under 30 dB on 0 judged views where onion holds 30 dB or more.
- stump: const_best is rung 5 (stop 0.1); onion rungs on the judged views [0, 0, 0, 0, 57, 39, 0, 0]; distinct rungs 2; onion looser than const_best on 0 of 96 views (0.00 %), equal 39 (40.62 %), tighter 57 (59.38 %); const_best under 30 dB on 0 judged views where onion holds 30 dB or more.
- const_best level of each scene: bonsai stop 0.065, truck stop 0.05, garden stop 0.08, stump stop 0.1; the scenes need different constants.

## Inference per part (CPU, microseconds, median; GPU forward reported)
- bonsai: onion_lookup 0.00, zone_rf 19.10, zone_gbt 49741.50, zone_net 1034.10, net_forward 53.90, store 0.00; network forward on the GPU (batch 1, transfer included) 381.45000000078255 us (reported only)
- truck: onion_lookup 0.00, zone_rf 17.10, zone_gbt 39207.90, zone_net 1959.80, net_forward 105.60, store 0.00; network forward on the GPU (batch 1, transfer included) 554.7999999997444 us (reported only)
- garden: onion_lookup 0.00, zone_rf 18.60, zone_gbt 45314.70, zone_net 1874.50, net_forward 102.20, store 0.00; network forward on the GPU (batch 1, transfer included) 404.3500000001643 us (reported only)
- stump: onion_lookup 0.00, zone_rf 19.10, zone_gbt 35237.50, zone_net 1720.80, net_forward 91.70, store 0.00; network forward on the GPU (batch 1, transfer included) 389.00000000019475 us (reported only)

## Calibration picks and calibration_clean
- bonsai: const_best stop 0.065 (rung 3); contrib_eps tried {"chosen": 0.0, "tried": {"0p02": {"median_db": 32.5875094, "worst_db": 30.4328315, "views_at_calib_db": 47}, "0p01": {"median_db": 32.58756865, "worst_db": 30.4322582, "views_at_calib_db": 47}, "0p005": {"median_db": 32.5874072, "worst_db": 30.4318562, "views_at_calib_db": 47}, "0p002": {"median_db": 32.5874694, "worst_db": 30.4318666, "views_at_calib_db": 47}, "0": {"median_db": 32.58745145, "worst_db": 30.4318663, "views_at_calib_db": 47}}}; mask rf_union; level forest (margin 0.04); net tau 1.00; extras [1, 1, 0, 0]; layers {'drop_l0': False, 'drop_l1': False, 'l2_all': 0}; model_ok 1; net_ok 1; calibration_clean False
  route checks: l0 (onion) tries 1 passed True switched off False; l1 (onion) tries 1 passed True switched off False; l2 (onion) tries 0 passed True switched off False; model (onion) tries 0 passed True switched off False; model (onion_net) tries 0 passed True switched off False
- truck: const_best stop 0.05 (rung 2); contrib_eps tried {"chosen": 0.0, "tried": {"0p02": {"median_db": 31.972376750000002, "worst_db": 30.3868714, "views_at_calib_db": 47}, "0p01": {"median_db": 32.0790865, "worst_db": 30.3983101, "views_at_calib_db": 47}, "0p005": {"median_db": 32.078058, "worst_db": 30.3977314, "views_at_calib_db": 47}, "0p002": {"median_db": 32.0775058, "worst_db": 30.3974717, "views_at_calib_db": 47}, "0": {"median_db": 32.077464, "worst_db": 30.3974747, "views_at_calib_db": 47}}}; mask rf_union; level boosted (margin 0.02); net tau 0.00; extras [1, 0, 1, 0]; layers {'drop_l0': True, 'drop_l1': True, 'l2_all': 0}; model_ok 1; net_ok 1; calibration_clean False
  route checks: l0 (onion) tries 0 passed True switched off False; l1 (onion) tries 0 passed True switched off False; l2 (onion) tries 0 passed True switched off False; model (onion) tries 1 passed True switched off False; model (onion_net) tries 0 passed True switched off False
- garden: const_best stop 0.08 (rung 4); contrib_eps tried {"chosen": 0.0, "tried": {"0p02": {"median_db": 31.7805039, "worst_db": 29.9763312, "views_at_calib_db": 47}, "0p01": {"median_db": 31.7670089, "worst_db": 29.9678676, "views_at_calib_db": 47}, "0p005": {"median_db": 31.76645255, "worst_db": 29.9646277, "views_at_calib_db": 47}, "0p002": {"median_db": 31.7664336, "worst_db": 29.9642545, "views_at_calib_db": 47}, "0": {"median_db": 31.7664322, "worst_db": 29.9642222, "views_at_calib_db": 47}}}; mask rf_union; level boosted (margin 0.02); net tau -1.00; extras [1, 1, 0, 0]; layers {'drop_l0': False, 'drop_l1': False, 'l2_all': 0}; model_ok 1; net_ok 1; calibration_clean False
  route checks: l0 (onion) tries 1 passed True switched off False; l1 (onion) tries 0 passed True switched off False; l2 (onion) tries 0 passed True switched off False; model (onion) tries 0 passed True switched off False; model (onion_net) tries 0 passed True switched off False
- stump: const_best stop 0.1 (rung 5); contrib_eps tried {"chosen": 0.0, "tried": {"0p02": {"median_db": 32.76317865, "worst_db": 30.387205, "views_at_calib_db": 47}, "0p01": {"median_db": 32.760428250000004, "worst_db": 30.3848521, "views_at_calib_db": 47}, "0p005": {"median_db": 32.759772850000004, "worst_db": 30.379767, "views_at_calib_db": 47}, "0p002": {"median_db": 32.759723699999995, "worst_db": 30.3797573, "views_at_calib_db": 47}, "0": {"median_db": 32.75971875, "worst_db": 30.3797552, "views_at_calib_db": 47}}}; mask rf_union; level boosted (margin 0.02); net tau 1.00; extras [0, 1, 0, 0]; layers {'drop_l0': True, 'drop_l1': False, 'l2_all': 0}; model_ok 1; net_ok 1; calibration_clean False
  route checks: l0 (onion) tries 0 passed True switched off False; l1 (onion) tries 1 passed True switched off False; l2 (onion) tries 0 passed True switched off False; model (onion) tries 0 passed True switched off False; model (onion_net) tries 0 passed True switched off False

## Parity
- bonsai: trees {"keys_equal": true, "level_max_abs_diff": 1.010338199658456e-06, "rung_rule_equal": true, "rf_bits_equal": true, "lib_worst_parity": 1.0092768225611337e-06}; net {"logit_max_abs_diff": 1.52587890625e-05, "level_max_abs_diff": 1.9073486328125e-06}; torch against numpy 1.52587890625e-05
- truck: trees {"keys_equal": true, "level_max_abs_diff": 1.054886302531699e-06, "rung_rule_equal": true, "rf_bits_equal": true, "lib_worst_parity": 1.0606643368049617e-06}; net {"logit_max_abs_diff": 1.52587890625e-05, "level_max_abs_diff": 1.6689300537109375e-06}; torch against numpy 1.71661376953125e-05
- garden: trees {"keys_equal": true, "level_max_abs_diff": 1.302486136944836e-06, "rung_rule_equal": true, "rf_bits_equal": true, "lib_worst_parity": 1.2618182594348326e-06}; net {"logit_max_abs_diff": 1.1444091796875e-05, "level_max_abs_diff": 1.5497207641601562e-06}; torch against numpy 1.1444091796875e-05
- stump: trees {"keys_equal": true, "level_max_abs_diff": 7.188078879893922e-07, "rung_rule_equal": true, "rf_bits_equal": true, "lib_worst_parity": 7.094990897016373e-07}; net {"logit_max_abs_diff": 1.33514404296875e-05, "level_max_abs_diff": 2.205371856689453e-06}; torch against numpy 1.52587890625e-05

## Offline cost
- truth and policy stages together: 212.4 minutes (not in any frame)

## Lost parts (reported only, never a criterion)
- bonsai: onion median lost share 0.00 %, largest 0.00 %; const_best median 0.00 %
- truck: onion median lost share 0.00 %, largest 0.00 %; const_best median 0.00 %
- garden: onion median lost share 0.00 %, largest 0.00 %; const_best median 0.00 %
- stump: onion median lost share 0.00 %, largest 0.00 %; const_best median 0.00 %

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\231_splat_single_onion_cache\full\11_quality_bonsai\review_bonsai.png`; 18 screenshots
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\231_splat_single_onion_cache\full\12_quality_truck\review_truck.png`; 18 screenshots
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\231_splat_single_onion_cache\full\13_quality_garden\review_garden.png`; 18 screenshots
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\231_splat_single_onion_cache\full\14_quality_stump\review_stump.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).
- A camera that looks elsewhere gets the plain baseline frame; no flicker test.
- The renderer's own per-splat frustum test stays (winner 220's frame); no per-cell box test in the decision.
- Not claimed: a new technique; a GPU or multi-thread renderer; views from inside the scene; that 231 is faster than 230; that the cache or the network is needed; that the saving carries to other scenes.

