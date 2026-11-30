# Idea 230: splat cells and a per-view stop level (full run)

## Deciding numbers (arm both, the idea)

- **bonsai**: best constant stop 0.08 (rung 4); both is 3.97 % faster than it (median per-view ratio 0.9603, 95 % range 0.9547 to 0.9753; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.10 dB)
- **truck**: best constant stop 0.05 (rung 2); both is 2.10 % faster than it (median per-view ratio 0.9790, 95 % range 0.9649 to 0.9916; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 32.47 dB)
- **garden**: best constant stop 0.065 (rung 3); both is 4.30 % faster than it (median per-view ratio 0.9570, 95 % range 0.9501 to 0.9601; gate at or below 1.015); 95 of 96 judged views at 30 dB or more (worst 27.18 dB)
- **stump**: best constant stop 0.1 (rung 5); both is 7.00 % faster than it (median per-view ratio 0.9300, 95 % range 0.9210 to 0.9398; gate at or below 1.015); 96 of 96 judged views at 30 dB or more (worst 30.56 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 30 dB or more on every judged view (else no fair constant: INCOMPLETE for the owner) yes, oracle_both at rung 0 equal to base_t03 on calib views yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Three judged arms (own verdict each, same function)
- cells: reported verdict fail (bonsai -9.69 % faster, worst 39.08 dB; truck -2.20 % faster, worst 36.90 dB; garden -4.76 % faster, worst 28.10 dB; stump -8.10 % faster, worst 44.19 dB)
- level: reported verdict pass (bonsai 2.14 % faster, worst 30.10 dB; truck 2.70 % faster, worst 30.52 dB; garden 2.62 % faster, worst 30.74 dB; stump 0.29 % faster, worst 30.56 dB)
- both: reported verdict fail (bonsai 3.97 % faster, worst 30.10 dB; truck 2.10 % faster, worst 32.47 dB; garden 4.30 % faster, worst 27.18 dB; stump 7.00 % faster, worst 30.56 dB)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)

Memory in MB (1 MB = 1,000,000 bytes): file sizes on disk and the cache entry count times the entry size of 520 bytes. All judged arms read the same policy and cells files.
- bonsai cells: worst view 39.08 dB (base_t03 39.08 dB), median view 43.12 dB (base_t03 43.12 dB); policy file 1.89 MB, cells file 0.49 MB, cache 171 entries = 0.09 MB
- bonsai level: worst view 30.10 dB (base_t03 39.08 dB), median view 32.42 dB (base_t03 43.12 dB); policy file 1.89 MB, cells file 0.49 MB, cache 171 entries = 0.09 MB
- bonsai both: worst view 30.10 dB (base_t03 39.08 dB), median view 32.42 dB (base_t03 43.12 dB); policy file 1.89 MB, cells file 0.49 MB, cache 171 entries = 0.09 MB
- truck cells: worst view 36.90 dB (base_t03 36.90 dB), median view 38.84 dB (base_t03 38.84 dB); policy file 1.87 MB, cells file 0.48 MB, cache 132 entries = 0.07 MB
- truck level: worst view 30.52 dB (base_t03 36.90 dB), median view 32.26 dB (base_t03 38.84 dB); policy file 1.87 MB, cells file 0.48 MB, cache 132 entries = 0.07 MB
- truck both: worst view 32.47 dB (base_t03 36.90 dB), median view 34.47 dB (base_t03 38.84 dB); policy file 1.87 MB, cells file 0.48 MB, cache 132 entries = 0.07 MB
- garden cells: worst view 28.10 dB (base_t03 39.55 dB), median view 40.76 dB (base_t03 40.76 dB); policy file 1.73 MB, cells file 0.48 MB, cache 58 entries = 0.03 MB
- garden level: worst view 30.74 dB (base_t03 39.55 dB), median view 31.53 dB (base_t03 40.76 dB); policy file 1.73 MB, cells file 0.48 MB, cache 58 entries = 0.03 MB
- garden both: worst view 27.18 dB (base_t03 39.55 dB), median view 33.45 dB (base_t03 40.76 dB); policy file 1.73 MB, cells file 0.48 MB, cache 58 entries = 0.03 MB
- stump cells: worst view 44.19 dB (base_t03 44.19 dB), median view 46.21 dB (base_t03 46.21 dB); policy file 0.93 MB, cells file 0.49 MB, cache 65 entries = 0.03 MB
- stump level: worst view 30.56 dB (base_t03 44.19 dB), median view 33.64 dB (base_t03 46.21 dB); policy file 0.93 MB, cells file 0.49 MB, cache 65 entries = 0.03 MB
- stump both: worst view 30.56 dB (base_t03 44.19 dB), median view 33.64 dB (base_t03 46.21 dB); policy file 0.93 MB, cells file 0.49 MB, cache 65 entries = 0.03 MB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai stop 0.08 (rung 4); truck stop 0.05 (rung 2); garden stop 0.065 (rung 3); stump stop 0.1 (rung 5). Do the scenes need different constants? yes.
- bonsai cells: rungs used [96, 0, 0, 0, 0, 0, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 0, tighter on 96; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- bonsai level: rungs used [0, 0, 0, 4, 43, 49, 0, 0] (3 distinct); looser than const_best on 49 of 96 judged views, equal on 43, tighter on 4; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- bonsai both: rungs used [0, 0, 0, 4, 43, 49, 0, 0] (3 distinct); looser than const_best on 49 of 96 judged views, equal on 43, tighter on 4; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- truck cells: rungs used [96, 0, 0, 0, 0, 0, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 0, tighter on 96; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- truck level: rungs used [0, 0, 30, 46, 20, 0, 0, 0] (3 distinct); looser than const_best on 66 of 96 judged views, equal on 30, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- truck both: rungs used [0, 30, 46, 20, 0, 0, 0, 0] (3 distinct); looser than const_best on 20 of 96 judged views, equal on 46, tighter on 30; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- garden cells: rungs used [96, 0, 0, 0, 0, 0, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 0, tighter on 96; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- garden level: rungs used [0, 0, 0, 0, 89, 7, 0, 0] (2 distinct); looser than const_best on 96 of 96 judged views, equal on 0, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- garden both: rungs used [0, 0, 0, 89, 7, 0, 0, 0] (2 distinct); looser than const_best on 7 of 96 judged views, equal on 89, tighter on 0; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- stump cells: rungs used [96, 0, 0, 0, 0, 0, 0, 0] (1 distinct); looser than const_best on 0 of 96 judged views, equal on 0, tighter on 96; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- stump level: rungs used [0, 0, 0, 0, 11, 48, 37, 0] (3 distinct); looser than const_best on 37 of 96 judged views, equal on 48, tighter on 11; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- stump both: rungs used [0, 0, 0, 0, 11, 48, 37, 0] (3 distinct); looser than const_best on 37 of 96 judged views, equal on 48, tighter on 11; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views

## Arms (per scene)

### bonsai
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5041 | 1.4654 to 1.5293 | 1.3467 | -50.41 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1176 | 1.1125 to 1.1227 | 1.0000 | -11.76 % | 96/96 | 39.08 |
| base_twin | stop:0.03 | 1.1168 | 1.1132 to 1.1213 | 1.0003 | -11.68 % | 96/96 | 39.08 |
| const_best | stop:0.08 | 1.0000 | 1.0000 to 1.0000 | 0.8948 | 0.00 % | 96/96 | 30.03 |
| const_twin | stop:0.08 | 1.0011 | 1.0002 to 1.0019 | 0.8959 | -0.11 % | 96/96 | 30.03 |
| frustum_t03 | frustum:0.03 | 1.0951 | 1.0927 to 1.0995 | 0.9816 | -9.51 % | 96/96 | 39.08 |
| cells | cells:0.03 | 1.0969 | 1.0928 to 1.0999 | 0.9842 | -9.69 % | 96/96 | 39.08 |
| level | level | 0.9786 | 0.9730 to 0.9999 | 0.8804 | 2.14 % | 96/96 | 30.10 |
| both | both | 0.9603 | 0.9547 to 0.9753 | 0.8617 | 3.97 % | 96/96 | 30.10 |
| both_model | both_model | 0.9585 | 0.9560 to 0.9651 | 0.8605 | 4.15 % | 96/96 | 30.72 |
| oracle_both | oracle_both | 0.9361 | 0.9248 to 0.9506 | 0.8384 | 6.39 % | 96/96 | 30.26 |


### truck
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5475 | 1.5312 to 1.5674 | 1.4680 | -54.75 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.0549 | 1.0527 to 1.0580 | 1.0000 | -5.49 % | 96/96 | 36.90 |
| base_twin | stop:0.03 | 1.0548 | 1.0523 to 1.0585 | 1.0004 | -5.48 % | 96/96 | 36.90 |
| const_best | stop:0.05 | 1.0000 | 1.0000 to 1.0000 | 0.9480 | 0.00 % | 96/96 | 32.17 |
| const_twin | stop:0.05 | 0.9988 | 0.9972 to 1.0016 | 0.9476 | 0.12 % | 96/96 | 32.17 |
| frustum_t03 | frustum:0.03 | 1.0222 | 1.0185 to 1.0289 | 0.9710 | -2.22 % | 96/96 | 36.90 |
| cells | cells:0.03 | 1.0220 | 1.0158 to 1.0316 | 0.9720 | -2.20 % | 96/96 | 36.90 |
| level | level | 0.9730 | 0.9701 to 0.9929 | 0.9248 | 2.70 % | 96/96 | 30.52 |
| both | both | 0.9790 | 0.9649 to 0.9916 | 0.9262 | 2.10 % | 96/96 | 32.47 |
| both_model | both_model | 0.9804 | 0.9576 to 0.9963 | 0.9263 | 1.96 % | 96/96 | 32.47 |
| oracle_both | oracle_both | 0.9041 | 0.8962 to 0.9132 | 0.8600 | 9.59 % | 96/96 | 30.27 |


### garden
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5506 | 1.5323 to 1.5679 | 1.4202 | -55.06 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.0928 | 1.0884 to 1.0967 | 1.0000 | -9.28 % | 96/96 | 39.55 |
| base_twin | stop:0.03 | 1.0905 | 1.0885 to 1.0958 | 1.0003 | -9.05 % | 96/96 | 39.55 |
| const_best | stop:0.065 | 1.0000 | 1.0000 to 1.0000 | 0.9151 | 0.00 % | 96/96 | 32.62 |
| const_twin | stop:0.065 | 0.9989 | 0.9966 to 1.0007 | 0.9148 | 0.11 % | 96/96 | 32.62 |
| frustum_t03 | frustum:0.03 | 1.0470 | 1.0425 to 1.0494 | 0.9588 | -4.70 % | 96/96 | 39.55 |
| cells | cells:0.03 | 1.0476 | 1.0435 to 1.0509 | 0.9570 | -4.76 % | 95/96 | 28.10 |
| level | level | 0.9738 | 0.9722 to 0.9778 | 0.8921 | 2.62 % | 96/96 | 30.74 |
| both | both | 0.9570 | 0.9501 to 0.9601 | 0.8732 | 4.30 % | 95/96 | 27.18 |
| both_model | both_model | 0.9563 | 0.9519 to 0.9598 | 0.8756 | 4.37 % | 96/96 | 32.62 |
| oracle_both | oracle_both | 0.9093 | 0.8966 to 0.9173 | 0.8295 | 9.07 % | 96/96 | 30.34 |


### stump
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.5830 | 1.5502 to 1.6054 | 1.3783 | -58.30 % | 96/96 | 200.00 |
| base_t03 | stop:0.03 | 1.1468 | 1.1409 to 1.1534 | 1.0000 | -14.68 % | 96/96 | 44.19 |
| base_twin | stop:0.03 | 1.1462 | 1.1386 to 1.1499 | 0.9990 | -14.62 % | 96/96 | 44.19 |
| const_best | stop:0.1 | 1.0000 | 1.0000 to 1.0000 | 0.8720 | 0.00 % | 96/96 | 32.61 |
| const_twin | stop:0.1 | 0.9990 | 0.9966 to 1.0003 | 0.8698 | 0.10 % | 96/96 | 32.61 |
| frustum_t03 | frustum:0.03 | 1.0790 | 1.0737 to 1.0832 | 0.9398 | -7.90 % | 96/96 | 44.19 |
| cells | cells:0.03 | 1.0810 | 1.0745 to 1.0882 | 0.9439 | -8.10 % | 96/96 | 44.19 |
| level | level | 0.9971 | 0.9937 to 1.0003 | 0.8668 | 0.29 % | 96/96 | 30.56 |
| both | both | 0.9300 | 0.9210 to 0.9398 | 0.8077 | 7.00 % | 96/96 | 30.56 |
| both_model | both_model | 0.9328 | 0.8976 to 0.9368 | 0.8069 | 6.72 % | 96/96 | 30.56 |
| oracle_both | oracle_both | 0.8599 | 0.8526 to 0.8699 | 0.7580 | 14.01 % | 96/96 | 30.27 |


## Time by part (ms per frame and share, decide included; measured, reported)

### bonsai
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 664.53 | 0.00 % | 2.43 % | 3.59 % | 2.84 % | 91.14 % | 0.00 % |
| base_t03 | 493.74 | 0.00 % | 3.28 % | 4.84 % | 3.83 % | 88.06 % | 0.00 % |
| base_twin | 493.21 | 0.00 % | 3.28 % | 4.84 % | 3.84 % | 88.04 % | 0.00 % |
| const_best | 442.42 | 0.00 % | 3.66 % | 5.40 % | 4.29 % | 86.66 % | 0.00 % |
| const_twin | 442.41 | 0.00 % | 3.66 % | 5.40 % | 4.29 % | 86.65 % | 0.00 % |
| frustum_t03 | 485.37 | 0.01 % | 1.58 % | 4.92 % | 3.89 % | 89.60 % | 0.00 % |
| cells | 485.11 | 0.01 % | 1.59 % | 4.92 % | 3.90 % | 89.58 % | 71.88 % |
| level | 435.08 | 0.00 % | 3.72 % | 5.49 % | 4.32 % | 86.46 % | 71.88 % |
| both | 427.17 | 0.01 % | 1.80 % | 5.60 % | 4.43 % | 88.15 % | 71.88 % |
| both_model | 425.85 | 0.03 % | 1.80 % | 5.61 % | 4.44 % | 88.13 % | 0.00 % |
| oracle_both | 413.59 | 0.00 % | 1.61 % | 5.08 % | 4.07 % | 89.23 % | 0.00 % |

### truck
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 735.46 | 0.00 % | 2.88 % | 2.63 % | 3.77 % | 90.72 % | 0.00 % |
| base_t03 | 501.80 | 0.00 % | 4.21 % | 3.86 % | 5.53 % | 86.40 % | 0.00 % |
| base_twin | 501.99 | 0.00 % | 4.21 % | 3.86 % | 5.52 % | 86.40 % | 0.00 % |
| const_best | 475.20 | 0.00 % | 4.45 % | 4.08 % | 5.83 % | 85.63 % | 0.00 % |
| const_twin | 474.99 | 0.00 % | 4.45 % | 4.08 % | 5.84 % | 85.63 % | 0.00 % |
| frustum_t03 | 487.45 | 0.01 % | 1.41 % | 3.98 % | 5.69 % | 88.92 % | 0.00 % |
| cells | 487.17 | 0.01 % | 1.41 % | 3.98 % | 5.68 % | 88.93 % | 84.38 % |
| level | 466.46 | 0.00 % | 4.53 % | 4.16 % | 5.93 % | 85.37 % | 84.38 % |
| both | 464.93 | 0.01 % | 1.48 % | 4.17 % | 5.98 % | 88.36 % | 84.38 % |
| both_model | 465.84 | 0.02 % | 1.47 % | 4.16 % | 5.95 % | 88.40 % | 0.00 % |
| oracle_both | 432.24 | 0.00 % | 1.21 % | 3.42 % | 5.14 % | 90.24 % | 0.00 % |

### garden
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 1297.78 | 0.00 % | 4.23 % | 3.99 % | 3.13 % | 88.64 % | 0.00 % |
| base_t03 | 910.21 | 0.00 % | 6.02 % | 5.69 % | 4.46 % | 83.83 % | 0.00 % |
| base_twin | 910.07 | 0.00 % | 6.03 % | 5.70 % | 4.45 % | 83.82 % | 0.00 % |
| const_best | 835.15 | 0.00 % | 6.56 % | 6.20 % | 4.87 % | 82.37 % | 0.00 % |
| const_twin | 834.46 | 0.00 % | 6.58 % | 6.21 % | 4.87 % | 82.35 % | 0.00 % |
| frustum_t03 | 873.04 | 0.00 % | 2.15 % | 5.93 % | 4.66 % | 87.26 % | 0.00 % |
| cells | 872.66 | 0.00 % | 2.14 % | 5.91 % | 4.64 % | 87.30 % | 28.12 % |
| level | 813.19 | 0.01 % | 6.74 % | 6.37 % | 4.98 % | 81.90 % | 28.12 % |
| both | 797.41 | 0.01 % | 2.35 % | 6.48 % | 5.08 % | 86.08 % | 28.12 % |
| both_model | 798.68 | 0.01 % | 2.35 % | 6.49 % | 5.08 % | 86.06 % | 0.00 % |
| oracle_both | 755.90 | 0.00 % | 1.97 % | 5.65 % | 4.59 % | 87.78 % | 0.00 % |

### stump
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 921.61 | 0.00 % | 5.61 % | 3.70 % | 3.01 % | 87.67 % | 0.00 % |
| base_t03 | 670.26 | 0.00 % | 7.72 % | 5.09 % | 4.14 % | 83.05 % | 0.00 % |
| base_twin | 669.76 | 0.00 % | 7.74 % | 5.09 % | 4.13 % | 83.04 % | 0.00 % |
| const_best | 584.71 | 0.00 % | 8.86 % | 5.84 % | 4.75 % | 80.56 % | 0.00 % |
| const_twin | 584.47 | 0.00 % | 8.87 % | 5.83 % | 4.74 % | 80.56 % | 0.00 % |
| frustum_t03 | 631.14 | 0.00 % | 2.05 % | 5.40 % | 4.39 % | 88.16 % | 0.00 % |
| cells | 631.58 | 0.01 % | 2.04 % | 5.40 % | 4.38 % | 88.17 % | 31.25 % |
| level | 579.41 | 0.00 % | 8.94 % | 5.89 % | 4.78 % | 80.40 % | 31.25 % |
| both | 540.06 | 0.01 % | 2.39 % | 6.31 % | 5.14 % | 86.15 % | 31.25 % |
| both_model | 536.46 | 0.01 % | 2.41 % | 6.36 % | 5.17 % | 86.05 % | 0.00 % |
| oracle_both | 514.19 | 0.00 % | 2.14 % | 5.89 % | 4.88 % | 87.10 % | 0.00 % |

## Hit rate and rung histogram (timed views)
- bonsai cells: rungs [0, 0, 0, 0, 0, 0, 0, 0], hit share 71.88 %
- bonsai level: rungs [0, 0, 0, 9, 30, 57, 0, 0], hit share 71.88 %
- bonsai both: rungs [0, 0, 0, 9, 30, 57, 0, 0], hit share 71.88 %
- truck cells: rungs [0, 0, 0, 0, 0, 0, 0, 0], hit share 84.38 %
- truck level: rungs [0, 0, 42, 42, 12, 0, 0, 0], hit share 84.38 %
- truck both: rungs [0, 42, 42, 12, 0, 0, 0, 0], hit share 84.38 %
- garden cells: rungs [0, 0, 0, 0, 0, 0, 0, 0], hit share 28.12 %
- garden level: rungs [0, 0, 0, 0, 93, 3, 0, 0], hit share 28.12 %
- garden both: rungs [0, 0, 0, 93, 3, 0, 0, 0], hit share 28.12 %
- stump cells: rungs [0, 0, 0, 0, 0, 0, 0, 0], hit share 31.25 %
- stump level: rungs [0, 0, 0, 0, 12, 57, 27, 0], hit share 31.25 %
- stump both: rungs [0, 0, 0, 0, 12, 57, 27, 0], hit share 31.25 %

## Inference per part (CPU, microseconds, median)
- bonsai: key_lookup 0.00, frustum_cells 24.90, mask_rf 0.70, mask_gbt 2514.10, level 4.50
- truck: key_lookup 0.00, frustum_cells 21.40, mask_rf 0.80, mask_gbt 965.90, level 4.90
- garden: key_lookup 0.00, frustum_cells 22.10, mask_rf 0.80, mask_gbt 1288.30, level 4.90
- stump: key_lookup 0.00, frustum_cells 19.60, mask_rf 0.70, mask_gbt 820.60, level 1.70

## Calibration picks (calib views only) and calibration_clean
- bonsai: {"const_rung": 4, "const_level": 0.08, "cache_setting": {"zone_ring": 1, "cell_ring": 1}, "cache_clean": true, "cache_extra_rungs": 0, "cache_entries": 171, "rf_setting": {"leaf_size": 4, "cell_ring": 1}, "rf_clean": true, "gbt_tau": 0.01, "gbt_clean": false, "mask_family": "rf_union", "level_family": "forest", "level_margin": 0.03, "both_extra_rungs": 0}; calibration_clean False
- truck: {"const_rung": 2, "const_level": 0.05, "cache_setting": {"zone_ring": 1, "cell_ring": 2}, "cache_clean": true, "cache_extra_rungs": 0, "cache_entries": 132, "rf_setting": {"leaf_size": 4, "cell_ring": 2}, "rf_clean": true, "gbt_tau": 0.01, "gbt_clean": false, "mask_family": "rf_union", "level_family": "forest", "level_margin": 0.03, "both_extra_rungs": 1}; calibration_clean False
- garden: {"const_rung": 3, "const_level": 0.065, "cache_setting": {"zone_ring": 0, "cell_ring": 2}, "cache_clean": true, "cache_extra_rungs": 0, "cache_entries": 58, "rf_setting": {"leaf_size": 4, "cell_ring": 2}, "rf_clean": true, "gbt_tau": 0.01, "gbt_clean": false, "mask_family": "rf_union", "level_family": "forest", "level_margin": 0.02, "both_extra_rungs": 1}; calibration_clean False
- stump: {"const_rung": 5, "const_level": 0.1, "cache_setting": {"zone_ring": 0, "cell_ring": 2}, "cache_clean": true, "cache_extra_rungs": 1, "cache_entries": 65, "rf_setting": {"leaf_size": 4, "cell_ring": 1}, "rf_clean": true, "gbt_tau": 0.01, "gbt_clean": false, "mask_family": "rf_union", "level_family": "boosted", "level_margin": 0.02, "both_extra_rungs": 0}; calibration_clean False

## Parity (C++ scorer against the flat reference, calib views)
- bonsai: {"keys_equal": true, "level_max_abs_diff": 1.041238994581306e-06, "rung_rule_equal": true, "rf_bits_equal": true}
- truck: {"keys_equal": true, "level_max_abs_diff": 9.6329080578883e-07, "rung_rule_equal": true, "rf_bits_equal": true}
- garden: {"keys_equal": true, "level_max_abs_diff": 7.517945481705368e-07, "rung_rule_equal": true, "rf_bits_equal": true}
- stump: {"keys_equal": true, "level_max_abs_diff": 8.910283976204525e-07, "rung_rule_equal": true, "rf_bits_equal": true}

## Offline cost
- truth and policy stages together: 65.5 minutes (not in any frame)

## Lost parts (reported only, never a criterion)
- bonsai: cells median lost share 0.00 %, largest 0.07 %; level median lost share 0.00 %, largest 0.00 %; both median lost share 0.00 %, largest 0.07 %
- truck: cells median lost share 0.00 %, largest 0.00 %; level median lost share 0.00 %, largest 0.00 %; both median lost share 0.00 %, largest 0.00 %
- garden: cells median lost share 0.00 %, largest 0.63 %; level median lost share 0.00 %, largest 0.00 %; both median lost share 0.00 %, largest 0.63 %
- stump: cells median lost share 0.00 %, largest 0.00 %; level median lost share 0.00 %, largest 0.09 %; both median lost share 0.00 %, largest 0.09 %

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\230_splat_cells_view_stop\full\11_quality_bonsai\review_bonsai.png`; 18 screenshots
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\230_splat_cells_view_stop\full\12_quality_truck\review_truck.png`; 18 screenshots
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\230_splat_cells_view_stop\full\13_quality_garden\review_garden.png`; 18 screenshots
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\230_splat_cells_view_stop\full\14_quality_stump\review_stump.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).
- No flicker test between frames; the cache covers the orbit zones only; one colour per splat.
- No GPU, no multi-thread renderer; nothing trains on a GPU; trees are fitted on the CPU.
- Not claimed: a new technique; views from inside the scene; that the model is needed; that the saving carries to other scenes.

