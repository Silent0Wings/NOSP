# Idea 232: exact splat cell frustum culling and a per-view stop level (full run)

## Deciding numbers (arm frustum_level, the idea)

- **bonsai**: best constant stop 0.065 (rung 3); frustum_level is 6.30 % faster than it (median per-view ratio 0.9370, 95 % range 0.9321 to 0.9480; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.64 dB)
- **truck**: best constant stop 0.05 (rung 2); frustum_level is 6.38 % faster than it (median per-view ratio 0.9362, 95 % range 0.9224 to 0.9434; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.36 dB)
- **garden**: best constant stop 0.08 (rung 4); frustum_level is 4.14 % faster than it (median per-view ratio 0.9586, 95 % range 0.9523 to 0.9611; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.45 dB)
- **stump**: best constant stop 0.1 (rung 5); frustum_level is 6.85 % faster than it (median per-view ratio 0.9315, 95 % range 0.8984 to 0.9383; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.63 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 30 dB or more on every judged view yes, all-1s mask policy verified and frustum_level equals level on every calib and judged view yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Judged arms (own verdict each, same function)
- level: reported verdict pass (bonsai 4.91 % faster, worst 30.64 dB; truck 3.33 % faster, worst 30.36 dB; garden -0.05 % faster, worst 30.45 dB; stump 0.77 % faster, worst 30.63 dB)
- frustum_level: reported verdict pass (bonsai 6.30 % faster, worst 30.64 dB; truck 6.38 % faster, worst 30.36 dB; garden 4.14 % faster, worst 30.45 dB; stump 6.85 % faster, worst 30.63 dB)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)

- bonsai level: worst view 30.64 dB (base_t03 39.80 dB), median view 32.45 dB (base_t03 43.47 dB); policy file 0.22 MB, cells file 0.49 MB, level cache 162 entries = 1.30 KB
- bonsai frustum_level: worst view 30.64 dB (base_t03 39.80 dB), median view 32.45 dB (base_t03 43.47 dB); policy file 0.22 MB, cells file 0.49 MB, level cache 162 entries = 1.30 KB
- truck level: worst view 30.36 dB (base_t03 36.82 dB), median view 32.25 dB (base_t03 38.98 dB); policy file 1.08 MB, cells file 0.48 MB, level cache 142 entries = 1.14 KB
- truck frustum_level: worst view 30.36 dB (base_t03 36.82 dB), median view 32.25 dB (base_t03 38.98 dB); policy file 1.08 MB, cells file 0.48 MB, level cache 142 entries = 1.14 KB
- garden level: worst view 30.45 dB (base_t03 39.30 dB), median view 31.51 dB (base_t03 40.70 dB); policy file 1.03 MB, cells file 0.48 MB, level cache 163 entries = 1.30 KB
- garden frustum_level: worst view 30.45 dB (base_t03 39.30 dB), median view 31.51 dB (base_t03 40.70 dB); policy file 1.03 MB, cells file 0.48 MB, level cache 163 entries = 1.30 KB
- stump level: worst view 30.63 dB (base_t03 43.52 dB), median view 33.32 dB (base_t03 46.12 dB); policy file 1.17 MB, cells file 0.49 MB, level cache 149 entries = 1.19 KB
- stump frustum_level: worst view 30.63 dB (base_t03 43.52 dB), median view 33.32 dB (base_t03 46.12 dB); policy file 1.17 MB, cells file 0.49 MB, level cache 149 entries = 1.19 KB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai stop 0.065 (rung 3); truck stop 0.05 (rung 2); garden stop 0.08 (rung 4); stump stop 0.1 (rung 5). Do the scenes need different constants? yes.
- bonsai level: rungs used [0, 0, 0, 3, 33, 60, 0, 0] (3 distinct); looser than const_best on 93 of 96 judged views, equal on 3, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- bonsai frustum_level: rungs used [0, 0, 0, 3, 33, 60, 0, 0] (3 distinct); looser than const_best on 93 of 96 judged views, equal on 3, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- truck level: rungs used [0, 0, 24, 45, 27, 0, 0, 0] (3 distinct); looser than const_best on 72 of 96 judged views, equal on 24, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- truck frustum_level: rungs used [0, 0, 24, 45, 27, 0, 0, 0] (3 distinct); looser than const_best on 72 of 96 judged views, equal on 24, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- garden level: rungs used [0, 0, 0, 0, 93, 3, 0, 0] (2 distinct); looser than const_best on 3 of 96 judged views, equal on 93, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- garden frustum_level: rungs used [0, 0, 0, 0, 93, 3, 0, 0] (2 distinct); looser than const_best on 3 of 96 judged views, equal on 93, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- stump level: rungs used [0, 0, 0, 0, 0, 62, 34, 0] (2 distinct); looser than const_best on 34 of 96 judged views, equal on 62, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- stump frustum_level: rungs used [0, 0, 0, 0, 0, 62, 34, 0] (2 distinct); looser than const_best on 34 of 96 judged views, equal on 62, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more

## Arms (per scene)

### bonsai
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.4592 | 1.4360 to 1.4878 | 1.3416 | -45.92 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.0888 | 1.0857 to 1.0918 | 1.0000 | -8.88 % | 96/96 | 39.80 |
| base_twin | stop:0.03 | 1.0861 | 1.0827 to 1.0923 | 0.9992 | -8.61 % | 96/96 | 39.80 |
| const_best | stop:0.065 | 1.0000 | 1.0000 to 1.0000 | 0.9184 | 0.00 % | 96/96 | 32.55 |
| const_twin | stop:0.065 | 0.9982 | 0.9969 to 0.9999 | 0.9158 | 0.18 % | 96/96 | 32.55 |
| frustum_t03 | frustum:0.03 | 1.0682 | 1.0660 to 1.0750 | 0.9842 | -6.82 % | 96/96 | 39.80 |
| level | level | 0.9509 | 0.9464 to 0.9719 | 0.8820 | 4.91 % | 96/96 | 30.64 |
| frustum_level | both | 0.9370 | 0.9321 to 0.9480 | 0.8623 | 6.30 % | 96/96 | 30.64 |
| frustum_level_model | both_model | 0.9337 | 0.9319 to 0.9388 | 0.8578 | 6.63 % | 96/96 | 30.24 |
| oracle_frustum_level | oracle_both | 0.9445 | 0.9417 to 0.9480 | 0.8680 | 5.55 % | 96/96 | 30.25 |

### truck
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5617 | 1.5251 to 1.5701 | 1.4798 | -56.17 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.0547 | 1.0525 to 1.0572 | 1.0000 | -5.47 % | 96/96 | 36.82 |
| base_twin | stop:0.03 | 1.0561 | 1.0547 to 1.0591 | 1.0009 | -5.61 % | 96/96 | 36.82 |
| const_best | stop:0.05 | 1.0000 | 1.0000 to 1.0000 | 0.9481 | 0.00 % | 96/96 | 32.10 |
| const_twin | stop:0.05 | 0.9985 | 0.9962 to 1.0014 | 0.9468 | 0.15 % | 96/96 | 32.10 |
| frustum_t03 | frustum:0.03 | 1.0205 | 1.0161 to 1.0262 | 0.9700 | -2.05 % | 96/96 | 36.82 |
| level | level | 0.9667 | 0.9603 to 0.9745 | 0.9178 | 3.33 % | 96/96 | 30.36 |
| frustum_level | both | 0.9362 | 0.9224 to 0.9434 | 0.8862 | 6.38 % | 96/96 | 30.36 |
| frustum_level_model | both_model | 0.9349 | 0.9227 to 0.9387 | 0.8861 | 6.51 % | 96/96 | 30.07 |
| oracle_frustum_level | oracle_both | 0.9615 | 0.9481 to 0.9702 | 0.9140 | 3.85 % | 96/96 | 30.30 |

### garden
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5996 | 1.5888 to 1.6145 | 1.4267 | -59.96 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1221 | 1.1133 to 1.1295 | 1.0000 | -12.21 % | 96/96 | 39.30 |
| base_twin | stop:0.03 | 1.1207 | 1.1162 to 1.1289 | 0.9998 | -12.07 % | 96/96 | 39.30 |
| const_best | stop:0.08 | 1.0000 | 1.0000 to 1.0000 | 0.8911 | 0.00 % | 96/96 | 30.45 |
| const_twin | stop:0.08 | 1.0011 | 0.9987 to 1.0022 | 0.8931 | -0.11 % | 96/96 | 30.45 |
| frustum_t03 | frustum:0.03 | 1.0719 | 1.0690 to 1.0765 | 0.9579 | -7.19 % | 96/96 | 39.30 |
| level | level | 1.0005 | 0.9981 to 1.0022 | 0.8909 | -0.05 % | 96/96 | 30.45 |
| frustum_level | both | 0.9586 | 0.9523 to 0.9611 | 0.8509 | 4.14 % | 96/96 | 30.45 |
| frustum_level_model | both_model | 0.9541 | 0.9460 to 0.9592 | 0.8485 | 4.59 % | 96/96 | 30.60 |
| oracle_frustum_level | oracle_both | 0.9952 | 0.9879 to 0.9972 | 0.8858 | 0.48 % | 96/96 | 30.29 |

### stump
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5789 | 1.5442 to 1.6139 | 1.3748 | -57.89 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1486 | 1.1458 to 1.1557 | 1.0000 | -14.86 % | 96/96 | 43.52 |
| base_twin | stop:0.03 | 1.1478 | 1.1439 to 1.1533 | 0.9991 | -14.78 % | 96/96 | 43.52 |
| const_best | stop:0.1 | 1.0000 | 1.0000 to 1.0000 | 0.8706 | 0.00 % | 96/96 | 32.03 |
| const_twin | stop:0.1 | 1.0004 | 0.9973 to 1.0041 | 0.8723 | -0.04 % | 96/96 | 32.03 |
| frustum_t03 | frustum:0.03 | 1.0807 | 1.0719 to 1.0867 | 0.9398 | -8.07 % | 96/96 | 43.52 |
| level | level | 0.9923 | 0.9698 to 1.0005 | 0.8636 | 0.77 % | 96/96 | 30.63 |
| frustum_level | both | 0.9315 | 0.8984 to 0.9383 | 0.8090 | 6.85 % | 96/96 | 30.63 |
| frustum_level_model | both_model | 0.9318 | 0.8782 to 0.9352 | 0.8079 | 6.82 % | 96/96 | 30.47 |
| oracle_frustum_level | oracle_both | 0.9476 | 0.9402 to 0.9852 | 0.8315 | 5.24 % | 96/96 | 30.32 |

## Time by part (ms per frame and share, decide included)

### bonsai
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 666.83 | 0.00 % | 2.37 % | 3.51 % | 2.59 % | 91.53 % | 0.00 % |
| base_t03 | 496.06 | 0.00 % | 3.20 % | 4.71 % | 3.52 % | 88.57 % | 0.00 % |
| base_twin | 495.41 | 0.00 % | 3.20 % | 4.72 % | 3.49 % | 88.59 % | 0.00 % |
| const_best | 455.59 | 0.00 % | 3.48 % | 5.13 % | 3.79 % | 87.59 % | 0.00 % |
| const_twin | 455.09 | 0.00 % | 3.47 % | 5.13 % | 3.81 % | 87.59 % | 0.00 % |
| frustum_t03 | 487.91 | 0.01 % | 1.55 % | 4.79 % | 3.56 % | 90.09 % | 0.00 % |
| level | 435.48 | 0.00 % | 3.62 % | 5.36 % | 3.96 % | 87.05 % | 81.25 % |
| frustum_level | 428.21 | 0.01 % | 1.77 % | 5.47 % | 4.06 % | 88.69 % | 81.25 % |
| frustum_level_model | 426.41 | 0.01 % | 1.77 % | 5.48 % | 4.06 % | 88.67 % | 0.00 % |
| oracle_frustum_level | 431.54 | 0.00 % | 3.33 % | 5.42 % | 4.03 % | 87.21 % | 0.00 % |

### truck
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 686.86 | 0.00 % | 2.98 % | 2.53 % | 3.56 % | 90.92 % | 0.00 % |
| base_t03 | 466.06 | 0.00 % | 4.40 % | 3.73 % | 5.24 % | 86.62 % | 0.00 % |
| base_twin | 466.60 | 0.00 % | 4.39 % | 3.73 % | 5.26 % | 86.62 % | 0.00 % |
| const_best | 442.19 | 0.00 % | 4.65 % | 3.94 % | 5.54 % | 85.88 % | 0.00 % |
| const_twin | 441.58 | 0.00 % | 4.66 % | 3.96 % | 5.54 % | 85.85 % | 0.00 % |
| frustum_t03 | 452.77 | 0.01 % | 1.37 % | 3.85 % | 5.45 % | 89.32 % | 0.00 % |
| level | 429.51 | 0.00 % | 4.78 % | 4.06 % | 5.73 % | 85.43 % | 87.50 % |
| frustum_level | 415.50 | 0.01 % | 1.50 % | 4.20 % | 5.92 % | 88.37 % | 87.50 % |
| frustum_level_model | 414.30 | 0.02 % | 1.50 % | 4.19 % | 5.90 % | 88.39 % | 0.00 % |
| oracle_frustum_level | 425.15 | 0.00 % | 4.45 % | 4.09 % | 5.78 % | 85.67 % | 0.00 % |

### garden
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 1282.34 | 0.00 % | 4.20 % | 4.09 % | 3.11 % | 88.59 % | 0.00 % |
| base_t03 | 889.88 | 0.00 % | 6.06 % | 5.88 % | 4.45 % | 83.62 % | 0.00 % |
| base_twin | 892.22 | 0.00 % | 6.05 % | 5.88 % | 4.48 % | 83.60 % | 0.00 % |
| const_best | 793.81 | 0.00 % | 6.78 % | 6.60 % | 5.00 % | 81.63 % | 0.00 % |
| const_twin | 792.95 | 0.00 % | 6.78 % | 6.59 % | 5.01 % | 81.61 % | 0.00 % |
| frustum_t03 | 852.62 | 0.00 % | 2.21 % | 6.14 % | 4.65 % | 87.00 % | 0.00 % |
| level | 793.04 | 0.00 % | 6.79 % | 6.61 % | 5.02 % | 81.57 % | 84.38 % |
| frustum_level | 760.54 | 0.01 % | 2.47 % | 6.91 % | 5.23 % | 85.39 % | 84.38 % |
| frustum_level_model | 757.78 | 0.01 % | 2.49 % | 6.93 % | 5.26 % | 85.31 % | 0.00 % |
| oracle_frustum_level | 787.66 | 0.00 % | 6.31 % | 6.64 % | 5.05 % | 81.99 % | 0.00 % |

### stump
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 897.83 | 0.00 % | 5.65 % | 3.73 % | 2.88 % | 87.73 % | 0.00 % |
| base_t03 | 651.77 | 0.00 % | 7.78 % | 5.14 % | 3.96 % | 83.12 % | 0.00 % |
| base_twin | 651.12 | 0.00 % | 7.79 % | 5.14 % | 3.97 % | 83.09 % | 0.00 % |
| const_best | 568.05 | 0.00 % | 8.93 % | 5.89 % | 4.54 % | 80.63 % | 0.00 % |
| const_twin | 568.38 | 0.00 % | 8.92 % | 5.89 % | 4.57 % | 80.62 % | 0.00 % |
| frustum_t03 | 613.19 | 0.00 % | 2.06 % | 5.47 % | 4.21 % | 88.27 % | 0.00 % |
| level | 559.08 | 0.00 % | 9.10 % | 6.00 % | 4.62 % | 80.28 % | 84.38 % |
| frustum_level | 520.49 | 0.01 % | 2.43 % | 6.44 % | 4.95 % | 86.17 % | 84.38 % |
| frustum_level_model | 520.07 | 0.02 % | 2.43 % | 6.44 % | 4.95 % | 86.16 % | 0.00 % |
| oracle_frustum_level | 547.62 | 0.00 % | 8.58 % | 6.13 % | 4.72 % | 80.57 % | 0.00 % |

## Offline cost
- truth and policy stages together: 49.8 minutes (not in any frame)

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\232_splat_frustum_cells_view_stop\full\11_quality_bonsai\review_bonsai.png`; 12 screenshots
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\232_splat_frustum_cells_view_stop\full\12_quality_truck\review_truck.png`; 12 screenshots
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\232_splat_frustum_cells_view_stop\full\13_quality_garden\review_garden.png`; 12 screenshots
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\232_splat_frustum_cells_view_stop\full\14_quality_stump\review_stump.png`; 12 screenshots

