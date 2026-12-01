# Idea 238: winner 232's rule with a 28 dB floor (full run)

## Deciding numbers (arm frustum_level, the idea)

- **bonsai**: best constant stop 0.08 (rung 4); frustum_level is 4.99 % faster than it (median per-view ratio 0.9501, 95 % range 0.9427 to 0.9556; gate at or below 1.015); 96 of 96 judged views at 28 dB or more (worst 28.44 dB)
- **truck**: best constant stop 0.065 (rung 3); frustum_level is 3.80 % faster than it (median per-view ratio 0.9620, 95 % range 0.9536 to 0.9678; gate at or below 1.015); 96 of 96 judged views at 28 dB or more (worst 29.17 dB)
- **garden**: best constant stop 0.1 (rung 5); frustum_level is 4.94 % faster than it (median per-view ratio 0.9506, 95 % range 0.9413 to 0.9604; gate at or below 1.015); 96 of 96 judged views at 28 dB or more (worst 28.41 dB)
- **stump**: best constant stop 0.15 (rung 6); frustum_level is 7.08 % faster than it (median per-view ratio 0.9292, 95 % range 0.9201 to 0.9338; gate at or below 1.015); 96 of 96 judged views at 28 dB or more (worst 28.19 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 28 dB or more on every judged view yes, all-1s mask policy verified and frustum_level equals level on every calib and judged view yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Against the best constant of the 30 dB floor (winner 232's baseline; reported, not a criterion)

- **bonsai**: frustum_level at the 28 dB floor is 7.70 % faster than fixed_t065 (median per-view ratio 0.9230, 32 views; faster on 32); worst judged view 28.44 dB against 32.55 dB, median 31.18 dB against 36.00 dB
- **truck**: frustum_level at the 28 dB floor is 6.67 % faster than fixed_t05 (median per-view ratio 0.9333, 32 views; faster on 32); worst judged view 29.17 dB against 32.10 dB, median 32.04 dB against 34.21 dB
- **garden**: frustum_level at the 28 dB floor is 7.30 % faster than fixed_t08 (median per-view ratio 0.9270, 32 views; faster on 32); worst judged view 28.41 dB against 30.45 dB, median 29.51 dB against 31.59 dB
- **stump**: frustum_level at the 28 dB floor is 12.43 % faster than fixed_t10 (median per-view ratio 0.8757, 32 views; faster on 30); worst judged view 28.19 dB against 32.03 dB, median 30.36 dB against 34.41 dB

## Judged arms (own verdict each, same function)
- level: reported verdict pass (bonsai 3.15 % faster, worst 28.44 dB; truck 0.18 % faster, worst 29.17 dB; garden 0.17 % faster, worst 28.41 dB; stump 0.01 % faster, worst 28.19 dB)
- frustum_level: reported verdict pass (bonsai 4.99 % faster, worst 28.44 dB; truck 3.80 % faster, worst 29.17 dB; garden 4.94 % faster, worst 28.41 dB; stump 7.08 % faster, worst 28.19 dB)

## Quality given up and memory used (stated, not a criterion beyond the 28 dB floor)

- bonsai level: worst view 28.44 dB (base_t03 39.80 dB), median view 31.18 dB (base_t03 43.47 dB); policy file 0.21 MB, cells file 0.49 MB, level cache 162 entries = 1.30 KB
- bonsai frustum_level: worst view 28.44 dB (base_t03 39.80 dB), median view 31.18 dB (base_t03 43.47 dB); policy file 0.21 MB, cells file 0.49 MB, level cache 162 entries = 1.30 KB
- truck level: worst view 29.17 dB (base_t03 36.82 dB), median view 32.04 dB (base_t03 38.98 dB); policy file 0.21 MB, cells file 0.48 MB, level cache 142 entries = 1.14 KB
- truck frustum_level: worst view 29.17 dB (base_t03 36.82 dB), median view 32.04 dB (base_t03 38.98 dB); policy file 0.21 MB, cells file 0.48 MB, level cache 142 entries = 1.14 KB
- garden level: worst view 28.41 dB (base_t03 39.30 dB), median view 29.51 dB (base_t03 40.70 dB); policy file 1.02 MB, cells file 0.48 MB, level cache 163 entries = 1.30 KB
- garden frustum_level: worst view 28.41 dB (base_t03 39.30 dB), median view 29.51 dB (base_t03 40.70 dB); policy file 1.02 MB, cells file 0.48 MB, level cache 163 entries = 1.30 KB
- stump level: worst view 28.19 dB (base_t03 43.52 dB), median view 30.36 dB (base_t03 46.12 dB); policy file 1.03 MB, cells file 0.49 MB, level cache 149 entries = 1.19 KB
- stump frustum_level: worst view 28.19 dB (base_t03 43.52 dB), median view 30.36 dB (base_t03 46.12 dB); policy file 1.03 MB, cells file 0.49 MB, level cache 149 entries = 1.19 KB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai stop 0.08 (rung 4); truck stop 0.065 (rung 3); garden stop 0.1 (rung 5); stump stop 0.15 (rung 6). Do the scenes need different constants? yes.
- bonsai level: rungs used [0, 0, 0, 0, 2, 79, 15, 0] (3 distinct); looser than const_best on 94 of 96 judged views, equal on 2, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- bonsai frustum_level: rungs used [0, 0, 0, 0, 2, 79, 15, 0] (3 distinct); looser than const_best on 94 of 96 judged views, equal on 2, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- truck level: rungs used [0, 0, 17, 60, 13, 6, 0, 0] (4 distinct); looser than const_best on 19 of 96 judged views, equal on 60, tighter on 17; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- truck frustum_level: rungs used [0, 0, 17, 60, 13, 6, 0, 0] (4 distinct); looser than const_best on 19 of 96 judged views, equal on 60, tighter on 17; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- garden level: rungs used [0, 0, 0, 0, 0, 96, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 96, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- garden frustum_level: rungs used [0, 0, 0, 0, 0, 96, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 96, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- stump level: rungs used [0, 0, 0, 0, 0, 0, 89, 7] (2 distinct); looser than const_best on 7 of 96 judged views, equal on 89, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- stump frustum_level: rungs used [0, 0, 0, 0, 0, 0, 89, 7] (2 distinct); looser than const_best on 7 of 96 judged views, equal on 89, tighter on 0; 0 views where const_best is under 28 dB and the arm is at 28 dB or more

## Arms (per scene)

### bonsai
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 28 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.4962 | 1.4737 to 1.5169 | 1.3317 | -49.62 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1189 | 1.1119 to 1.1241 | 1.0000 | -11.89 % | 96/96 | 39.80 |
| base_twin | stop:0.03 | 1.1205 | 1.1156 to 1.1251 | 1.0012 | -12.05 % | 96/96 | 39.80 |
| const_best | stop:0.08 | 1.0000 | 1.0000 to 1.0000 | 0.8937 | 0.00 % | 96/96 | 30.64 |
| const_twin | stop:0.08 | 1.0010 | 0.9982 to 1.0037 | 0.8947 | -0.10 % | 96/96 | 30.64 |
| frustum_t03 | frustum:0.03 | 1.0981 | 1.0950 to 1.1009 | 0.9830 | -9.81 % | 96/96 | 39.80 |
| level | level | 0.9685 | 0.9661 to 0.9726 | 0.8678 | 3.15 % | 96/96 | 28.44 |
| frustum_level | both | 0.9501 | 0.9427 to 0.9556 | 0.8463 | 4.99 % | 96/96 | 28.44 |
| frustum_level_model | both_model | 0.9478 | 0.9440 to 0.9539 | 0.8454 | 5.22 % | 96/96 | 28.43 |
| oracle_frustum_level | oracle_both | 0.9538 | 0.9152 to 0.9656 | 0.8502 | 4.62 % | 96/96 | 28.26 |
| fixed_t05 | stop:0.05 | 1.0602 | 1.0576 to 1.0632 | 0.9481 | -6.02 % | 96/96 | 34.96 |
| fixed_t065 | stop:0.065 | 1.0262 | 1.0241 to 1.0299 | 0.9180 | -2.62 % | 96/96 | 32.55 |
| fixed_t08 | stop:0.08 | 1.0018 | 1.0007 to 1.0048 | 0.8944 | -0.18 % | 96/96 | 30.64 |
| fixed_t10 | stop:0.1 | 0.9712 | 0.9687 to 0.9747 | 0.8704 | 2.88 % | 96/96 | 28.60 |

### truck
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 28 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5977 | 1.5693 to 1.6351 | 1.4724 | -59.77 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.0887 | 1.0854 to 1.0928 | 1.0000 | -8.87 % | 96/96 | 36.82 |
| base_twin | stop:0.03 | 1.0893 | 1.0834 to 1.0919 | 1.0007 | -8.93 % | 96/96 | 36.82 |
| const_best | stop:0.065 | 1.0000 | 1.0000 to 1.0000 | 0.9185 | 0.00 % | 96/96 | 29.69 |
| const_twin | stop:0.065 | 0.9992 | 0.9967 to 1.0019 | 0.9171 | 0.08 % | 96/96 | 29.69 |
| frustum_t03 | frustum:0.03 | 1.0520 | 1.0447 to 1.0588 | 0.9684 | -5.20 % | 96/96 | 36.82 |
| level | level | 0.9982 | 0.9954 to 1.0008 | 0.9137 | 0.18 % | 96/96 | 29.17 |
| frustum_level | both | 0.9620 | 0.9536 to 0.9678 | 0.8843 | 3.80 % | 96/96 | 29.17 |
| frustum_level_model | both_model | 0.9412 | 0.9274 to 0.9472 | 0.8636 | 5.88 % | 96/96 | 28.59 |
| oracle_frustum_level | oracle_both | 0.9650 | 0.9465 to 0.9698 | 0.8821 | 3.50 % | 96/96 | 28.26 |
| fixed_t05 | stop:0.05 | 1.0314 | 1.0283 to 1.0332 | 0.9465 | -3.14 % | 96/96 | 32.10 |
| fixed_t065 | stop:0.065 | 0.9990 | 0.9955 to 1.0006 | 0.9177 | 0.10 % | 96/96 | 29.69 |
| fixed_t08 | stop:0.08 | 0.9724 | 0.9699 to 0.9756 | 0.8962 | 2.76 % | 93/96 | 27.76 |
| fixed_t10 | stop:0.1 | 0.9453 | 0.9418 to 0.9478 | 0.8690 | 5.47 % | 45/96 | 25.71 |

### garden
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 28 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.6494 | 1.6238 to 1.6767 | 1.4354 | -64.94 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1553 | 1.1469 to 1.1638 | 1.0000 | -15.53 % | 96/96 | 39.30 |
| base_twin | stop:0.03 | 1.1573 | 1.1489 to 1.1622 | 0.9986 | -15.73 % | 96/96 | 39.30 |
| const_best | stop:0.1 | 1.0000 | 1.0000 to 1.0000 | 0.8656 | 0.00 % | 96/96 | 28.41 |
| const_twin | stop:0.1 | 0.9985 | 0.9964 to 1.0022 | 0.8671 | 0.15 % | 96/96 | 28.41 |
| frustum_t03 | frustum:0.03 | 1.1048 | 1.0999 to 1.1095 | 0.9576 | -10.48 % | 96/96 | 39.30 |
| level | level | 0.9983 | 0.9955 to 1.0015 | 0.8671 | 0.17 % | 96/96 | 28.41 |
| frustum_level | both | 0.9506 | 0.9413 to 0.9604 | 0.8236 | 4.94 % | 96/96 | 28.41 |
| frustum_level_model | both_model | 0.9505 | 0.9425 to 0.9625 | 0.8224 | 4.95 % | 96/96 | 28.64 |
| oracle_frustum_level | oracle_both | 0.9924 | 0.9904 to 0.9951 | 0.8627 | 0.76 % | 96/96 | 28.34 |
| fixed_t05 | stop:0.05 | 1.0922 | 1.0862 to 1.0950 | 0.9452 | -9.22 % | 96/96 | 34.72 |
| fixed_t065 | stop:0.065 | 1.0569 | 1.0547 to 1.0612 | 0.9166 | -5.69 % | 96/96 | 32.34 |
| fixed_t08 | stop:0.08 | 1.0305 | 1.0265 to 1.0333 | 0.8912 | -3.05 % | 96/96 | 30.45 |
| fixed_t10 | stop:0.1 | 1.0003 | 0.9983 to 1.0028 | 0.8707 | -0.03 % | 96/96 | 28.41 |

### stump
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 28 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.6723 | 1.6510 to 1.7316 | 1.3825 | -67.23 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.2171 | 1.2068 to 1.2256 | 1.0000 | -21.71 % | 96/96 | 43.52 |
| base_twin | stop:0.03 | 1.2162 | 1.2103 to 1.2287 | 1.0035 | -21.62 % | 96/96 | 43.52 |
| const_best | stop:0.15 | 1.0000 | 1.0000 to 1.0000 | 0.8216 | 0.00 % | 96/96 | 28.19 |
| const_twin | stop:0.15 | 0.9985 | 0.9945 to 1.0026 | 0.8236 | 0.15 % | 96/96 | 28.19 |
| frustum_t03 | frustum:0.03 | 1.1508 | 1.1353 to 1.1565 | 0.9432 | -15.08 % | 96/96 | 43.52 |
| level | level | 0.9999 | 0.9947 to 1.0036 | 0.8255 | 0.01 % | 96/96 | 28.19 |
| frustum_level | both | 0.9292 | 0.9201 to 0.9338 | 0.7598 | 7.08 % | 96/96 | 28.19 |
| frustum_level_model | both_model | 0.9282 | 0.9174 to 0.9373 | 0.7580 | 7.18 % | 96/96 | 28.19 |
| oracle_frustum_level | oracle_both | 0.9910 | 0.9876 to 0.9947 | 0.8096 | 0.90 % | 96/96 | 28.27 |
| fixed_t05 | stop:0.05 | 1.1487 | 1.1418 to 1.1566 | 0.9466 | -14.87 % | 96/96 | 38.64 |
| fixed_t065 | stop:0.065 | 1.1179 | 1.1122 to 1.1261 | 0.9196 | -11.79 % | 96/96 | 36.14 |
| fixed_t08 | stop:0.08 | 1.0933 | 1.0836 to 1.0975 | 0.8996 | -9.33 % | 96/96 | 34.16 |
| fixed_t10 | stop:0.1 | 1.0611 | 1.0535 to 1.0652 | 0.8694 | -6.11 % | 96/96 | 32.03 |

## Time by part (ms per frame and share, decide included)

### bonsai
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 676.97 | 0.00 % | 2.38 % | 3.57 % | 2.65 % | 91.40 % | 0.00 % |
| base_t03 | 503.17 | 0.00 % | 3.18 % | 4.79 % | 3.57 % | 88.46 % | 0.00 % |
| base_twin | 503.15 | 0.00 % | 3.18 % | 4.79 % | 3.52 % | 88.51 % | 0.00 % |
| const_best | 451.90 | 0.00 % | 3.54 % | 5.33 % | 3.94 % | 87.19 % | 0.00 % |
| const_twin | 452.97 | 0.00 % | 3.55 % | 5.33 % | 3.95 % | 87.17 % | 0.00 % |
| frustum_t03 | 494.58 | 0.01 % | 1.56 % | 4.89 % | 3.62 % | 89.93 % | 0.00 % |
| level | 432.17 | 0.00 % | 3.69 % | 5.58 % | 4.12 % | 86.60 % | 81.25 % |
| frustum_level | 423.82 | 0.01 % | 1.81 % | 5.68 % | 4.21 % | 88.29 % | 81.25 % |
| frustum_level_model | 422.77 | 0.01 % | 1.83 % | 5.75 % | 4.27 % | 88.14 % | 0.00 % |
| oracle_frustum_level | 421.60 | 0.00 % | 3.45 % | 5.70 % | 4.23 % | 86.62 % | 0.00 % |
| fixed_t05 | 477.16 | 0.00 % | 3.35 % | 5.05 % | 3.75 % | 87.85 % | 0.00 % |
| fixed_t065 | 466.53 | 0.00 % | 3.49 % | 5.21 % | 3.86 % | 87.43 % | 0.00 % |
| fixed_t08 | 450.34 | 0.00 % | 3.57 % | 5.37 % | 3.95 % | 87.11 % | 0.00 % |
| fixed_t10 | 439.28 | 0.00 % | 3.66 % | 5.50 % | 4.08 % | 86.76 % | 0.00 % |

### truck
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 696.31 | 0.00 % | 3.00 % | 2.55 % | 3.60 % | 90.85 % | 0.00 % |
| base_t03 | 471.08 | 0.00 % | 4.40 % | 3.73 % | 5.28 % | 86.58 % | 0.00 % |
| base_twin | 472.68 | 0.00 % | 4.41 % | 3.75 % | 5.32 % | 86.53 % | 0.00 % |
| const_best | 436.03 | 0.00 % | 4.79 % | 4.05 % | 5.80 % | 85.37 % | 0.00 % |
| const_twin | 433.05 | 0.00 % | 4.82 % | 4.07 % | 5.78 % | 85.33 % | 0.00 % |
| frustum_t03 | 458.48 | 0.01 % | 1.38 % | 3.85 % | 5.44 % | 89.33 % | 0.00 % |
| level | 432.73 | 0.00 % | 4.80 % | 4.06 % | 5.74 % | 85.40 % | 87.50 % |
| frustum_level | 417.80 | 0.01 % | 1.51 % | 4.21 % | 5.96 % | 88.31 % | 87.50 % |
| frustum_level_model | 409.23 | 0.01 % | 1.54 % | 4.31 % | 6.06 % | 88.08 % | 0.00 % |
| oracle_frustum_level | 419.22 | 0.00 % | 4.58 % | 4.21 % | 5.97 % | 85.24 % | 0.00 % |
| fixed_t05 | 446.32 | 0.00 % | 4.66 % | 3.94 % | 5.59 % | 85.81 % | 0.00 % |
| fixed_t065 | 432.53 | 0.00 % | 4.79 % | 4.07 % | 5.75 % | 85.39 % | 0.00 % |
| fixed_t08 | 420.98 | 0.00 % | 4.92 % | 4.18 % | 5.90 % | 85.00 % | 0.00 % |
| fixed_t10 | 408.65 | 0.00 % | 5.07 % | 4.30 % | 6.09 % | 84.54 % | 0.00 % |

### garden
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 1302.12 | 0.00 % | 4.24 % | 4.05 % | 3.14 % | 88.57 % | 0.00 % |
| base_t03 | 905.82 | 0.00 % | 6.15 % | 5.84 % | 4.53 % | 83.48 % | 0.00 % |
| base_twin | 900.80 | 0.00 % | 6.13 % | 5.81 % | 4.51 % | 83.54 % | 0.00 % |
| const_best | 782.91 | 0.00 % | 7.02 % | 6.65 % | 5.17 % | 81.15 % | 0.00 % |
| const_twin | 781.31 | 0.00 % | 7.01 % | 6.65 % | 5.17 % | 81.18 % | 0.00 % |
| frustum_t03 | 863.15 | 0.00 % | 2.21 % | 6.03 % | 4.68 % | 87.07 % | 0.00 % |
| level | 782.31 | 0.00 % | 7.02 % | 6.68 % | 5.20 % | 81.10 % | 84.38 % |
| frustum_level | 744.13 | 0.01 % | 2.58 % | 6.99 % | 5.44 % | 84.98 % | 84.38 % |
| frustum_level_model | 746.88 | 0.01 % | 2.55 % | 6.93 % | 5.39 % | 85.11 % | 0.00 % |
| oracle_frustum_level | 782.39 | 0.00 % | 6.45 % | 6.65 % | 5.21 % | 81.69 % | 0.00 % |
| fixed_t05 | 853.57 | 0.00 % | 6.42 % | 6.11 % | 4.74 % | 82.73 % | 0.00 % |
| fixed_t065 | 831.14 | 0.00 % | 6.61 % | 6.29 % | 4.96 % | 82.14 % | 0.00 % |
| fixed_t08 | 805.66 | 0.00 % | 6.86 % | 6.47 % | 5.03 % | 81.64 % | 0.00 % |
| fixed_t10 | 781.19 | 0.00 % | 7.00 % | 6.64 % | 5.19 % | 81.17 % | 0.00 % |

### stump
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 947.50 | 0.00 % | 5.57 % | 3.67 % | 2.94 % | 87.82 % | 0.00 % |
| base_t03 | 685.33 | 0.00 % | 7.71 % | 5.09 % | 4.12 % | 83.08 % | 0.00 % |
| base_twin | 686.39 | 0.00 % | 7.69 % | 5.14 % | 4.03 % | 83.14 % | 0.00 % |
| const_best | 558.36 | 0.00 % | 9.45 % | 6.26 % | 4.93 % | 79.35 % | 0.00 % |
| const_twin | 559.85 | 0.00 % | 9.42 % | 6.19 % | 4.95 % | 79.44 % | 0.00 % |
| frustum_t03 | 640.87 | 0.00 % | 2.07 % | 5.44 % | 4.26 % | 88.23 % | 0.00 % |
| level | 559.02 | 0.00 % | 9.40 % | 6.22 % | 4.91 % | 79.46 % | 84.38 % |
| frustum_level | 526.33 | 0.01 % | 2.60 % | 6.72 % | 5.34 % | 85.33 % | 84.38 % |
| frustum_level_model | 522.02 | 0.02 % | 2.55 % | 6.67 % | 5.31 % | 85.45 % | 0.00 % |
| oracle_frustum_level | 556.74 | 0.00 % | 8.75 % | 6.19 % | 5.02 % | 80.04 % | 0.00 % |
| fixed_t05 | 645.56 | 0.00 % | 8.19 % | 5.36 % | 4.23 % | 82.22 % | 0.00 % |
| fixed_t065 | 629.66 | 0.00 % | 8.43 % | 5.59 % | 4.49 % | 81.49 % | 0.00 % |
| fixed_t08 | 613.45 | 0.00 % | 8.57 % | 5.73 % | 4.56 % | 81.13 % | 0.00 % |
| fixed_t10 | 590.64 | 0.00 % | 8.93 % | 5.86 % | 4.62 % | 80.58 % | 0.00 % |

## Offline cost
- truth and policy stages together: 57.1 minutes (not in any frame)

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\238_splat_view_stop_floor_28\full\11_quality_bonsai\review_bonsai.png`; 12 screenshots
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\238_splat_view_stop_floor_28\full\12_quality_truck\review_truck.png`; 12 screenshots
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\238_splat_view_stop_floor_28\full\13_quality_garden\review_garden.png`; 12 screenshots
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\238_splat_view_stop_floor_28\full\14_quality_stump\review_stump.png`; 12 screenshots

