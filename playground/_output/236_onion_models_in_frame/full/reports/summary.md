# Idea 236: winner 231's onion models timed inside a frame (full run)

In force (owner, 2026-11-30): the speed ratios are reported only. The verdict is PASS when every validity line holds on all four scenes. No arm passes or fails a speed criterion here.

## Lead: miss_trees against const_best (reported, no criterion)
- **bonsai**: median per-view ratio 0.9446 (95 % range 0.9383 to 0.9524); at or below 1.015: yes (reported, no criterion). Worst view 31.26 dB, at 30 dB or more on 32 of 32 views.
- **truck**: median per-view ratio 0.9829 (95 % range 0.9771 to 0.9947); at or below 1.015: yes (reported, no criterion). Worst view 32.94 dB, at 30 dB or more on 32 of 32 views.
- **garden**: median per-view ratio 0.9803 (95 % range 0.9745 to 0.9822); at or below 1.015: yes (reported, no criterion). Worst view 30.84 dB, at 30 dB or more on 32 of 32 views.
- **stump**: median per-view ratio 0.9503 (95 % range 0.9359 to 0.9535); at or below 1.015: yes (reported, no criterion). Worst view 31.02 dB, at 30 dB or more on 32 of 32 views.

## Cost of the miss and of the network (miss against read, same picture)
- **bonsai** trees: miss against read ratio 0.9993 (95 % range 0.9972 to 1.0020); difference -0.2730 ms per frame; model inference median 0.2613 ms per frame; at or below 1.015: yes (reported, no criterion).
- **bonsai** net: miss against read ratio 1.0035 (95 % range 1.0012 to 1.0047); difference 1.5631 ms per frame; model inference median 1.0428 ms per frame; at or below 1.015: yes (reported, no criterion).
- **truck** trees: miss against read ratio 0.9991 (95 % range 0.9974 to 1.0012); difference -0.3370 ms per frame; model inference median 0.1024 ms per frame; at or below 1.015: yes (reported, no criterion).
- **truck** net: miss against read ratio 1.0054 (95 % range 1.0032 to 1.0068); difference 2.3910 ms per frame; model inference median 1.9924 ms per frame; at or below 1.015: yes (reported, no criterion).
- **garden** trees: miss against read ratio 0.9995 (95 % range 0.9974 to 1.0016); difference -0.4671 ms per frame; model inference median 0.1226 ms per frame; at or below 1.015: yes (reported, no criterion).
- **garden** net: miss against read ratio 1.0061 (95 % range 1.0003 to 1.0080); difference 4.8354 ms per frame; model inference median 1.8256 ms per frame; at or below 1.015: yes (reported, no criterion).
- **stump** trees: miss against read ratio 0.9983 (95 % range 0.9963 to 1.0010); difference -0.7774 ms per frame; model inference median 0.1114 ms per frame; at or below 1.015: yes (reported, no criterion).
- **stump** net: miss against read ratio 1.0034 (95 % range 1.0016 to 1.0061); difference 1.6172 ms per frame; model inference median 1.7292 ms per frame; at or below 1.015: yes (reported, no criterion).

## Reference points from winner 231's record (onion against const_best)
- bonsai: winner 231 recorded 0.9669 (warm onion); this run's warm onion 0.9662; recorded onion_cold 0.9646.
- truck: winner 231 recorded 0.9803 (warm onion); this run's warm onion 0.9803; recorded onion_cold 0.9848.
- garden: winner 231 recorded 1.0027 (warm onion); this run's warm onion 1.0016; recorded onion_cold 1.0004.
- stump: winner 231 recorded 0.9765 (warm onion); this run's warm onion 0.9786; recorded onion_cold 0.9721.

## Validity lines (plan section 1.6)
- bonsai: 1 tool and winner 231's sources pinned and equal to the MANIFEST yes; 2 every reused output equals its pin and the sha256 its state recorded yes; 3 rebuilt cells file has the sha256 of winner 231's stored one yes; 4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal) yes; 5 twins: picture equal and time within 1.5 % yes; 6 routes: every miss frame model, every read frame written, counts and order right yes; 7 miss and read pictures equal on every view yes; 8 miss file: 672 bytes, 0 entries, header equal to onion.bin yes; 9 model_ok 1 and net_ok 1 in the onion file yes; 10 Turbo before and after; every frame ok; tile keys equal the quality pass yes
- truck: 1 tool and winner 231's sources pinned and equal to the MANIFEST yes; 2 every reused output equals its pin and the sha256 its state recorded yes; 3 rebuilt cells file has the sha256 of winner 231's stored one yes; 4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal) yes; 5 twins: picture equal and time within 1.5 % yes; 6 routes: every miss frame model, every read frame written, counts and order right yes; 7 miss and read pictures equal on every view yes; 8 miss file: 672 bytes, 0 entries, header equal to onion.bin yes; 9 model_ok 1 and net_ok 1 in the onion file yes; 10 Turbo before and after; every frame ok; tile keys equal the quality pass yes
- garden: 1 tool and winner 231's sources pinned and equal to the MANIFEST yes; 2 every reused output equals its pin and the sha256 its state recorded yes; 3 rebuilt cells file has the sha256 of winner 231's stored one yes; 4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal) yes; 5 twins: picture equal and time within 1.5 % yes; 6 routes: every miss frame model, every read frame written, counts and order right yes; 7 miss and read pictures equal on every view yes; 8 miss file: 672 bytes, 0 entries, header equal to onion.bin yes; 9 model_ok 1 and net_ok 1 in the onion file yes; 10 Turbo before and after; every frame ok; tile keys equal the quality pass yes
- stump: 1 tool and winner 231's sources pinned and equal to the MANIFEST yes; 2 every reused output equals its pin and the sha256 its state recorded yes; 3 rebuilt cells file has the sha256 of winner 231's stored one yes; 4 replay: base_t03, const_best and onion equal winner 231's rows (1e-6 dB; onion route and rung equal) yes; 5 twins: picture equal and time within 1.5 % yes; 6 routes: every miss frame model, every read frame written, counts and order right yes; 7 miss and read pictures equal on every view yes; 8 miss file: 672 bytes, 0 entries, header equal to onion.bin yes; 9 model_ok 1 and net_ok 1 in the onion file yes; 10 Turbo before and after; every frame ok; tile keys equal the quality pass yes

## Twins (picture equal, time within the tolerance)
- bonsai: base_twin ratio 0.9997; const_twin ratio 0.9981 (tolerance 1.5 %)
- truck: base_twin ratio 1.0025; const_twin ratio 1.0005 (tolerance 1.5 %)
- garden: base_twin ratio 0.9992; const_twin ratio 1.0039 (tolerance 1.5 %)
- stump: base_twin ratio 0.9998; const_twin ratio 0.9992 (tolerance 1.5 %)

## Arms (per scene)

### bonsai
| arm | spec | ratio vs const_best | ratio vs base_t03 | ms per frame | worst view dB | median dB |
|---|---|---|---|---|---|---|
| full | none | 1.4635 | 1.3454 | 680.42 | 200.00 | 200.00 |
| base_t03 | stop:0.03 | 1.0874 | n/a | 502.51 | 39.67 | 43.66 |
| base_twin | stop:0.03 | 1.0865 | 0.9997 | 501.77 | 39.67 | 43.66 |
| const_best | const_best | n/a | 0.9196 | 464.90 | 32.36 | 36.20 |
| const_twin | const_best | 0.9981 | 0.9199 | 460.98 | 32.36 | 36.20 |
| onion | onion | 0.9662 | 0.8900 | 445.56 | 32.36 | 34.38 |
| miss_trees | miss_trees | 0.9446 | 0.8685 | 437.73 | 31.26 | 32.85 |
| read_trees | read_trees | 0.9456 | 0.8690 | 437.91 | 31.26 | 32.85 |
| miss_net | miss_net | 1.0115 | 0.9335 | 465.40 | 32.33 | 38.43 |
| read_net | read_net | 1.0058 | 0.9288 | 463.49 | 32.33 | 38.43 |

### truck
| arm | spec | ratio vs const_best | ratio vs base_t03 | ms per frame | worst view dB | median dB |
|---|---|---|---|---|---|---|
| full | none | 1.5426 | 1.4612 | 675.94 | 200.00 | 200.00 |
| base_t03 | stop:0.03 | 1.0561 | n/a | 461.30 | 37.08 | 38.61 |
| base_twin | stop:0.03 | 1.0575 | 1.0025 | 461.86 | 37.08 | 38.61 |
| const_best | const_best | n/a | 0.9468 | 436.88 | 32.32 | 33.84 |
| const_twin | const_best | 1.0005 | 0.9469 | 436.90 | 32.32 | 33.84 |
| onion | onion | 0.9803 | 0.9257 | 430.50 | 32.94 | 34.76 |
| miss_trees | miss_trees | 0.9829 | 0.9277 | 430.58 | 32.94 | 34.76 |
| read_trees | read_trees | 0.9824 | 0.9280 | 430.64 | 32.94 | 34.76 |
| miss_net | miss_net | 1.0280 | 0.9735 | 447.63 | 33.76 | 37.81 |
| read_net | read_net | 1.0202 | 0.9649 | 445.43 | 33.76 | 37.81 |

### garden
| arm | spec | ratio vs const_best | ratio vs base_t03 | ms per frame | worst view dB | median dB |
|---|---|---|---|---|---|---|
| full | none | 1.5976 | 1.4215 | 1280.75 | 200.00 | 200.00 |
| base_t03 | stop:0.03 | 1.1244 | n/a | 888.99 | 40.01 | 40.65 |
| base_twin | stop:0.03 | 1.1249 | 0.9992 | 887.69 | 40.01 | 40.65 |
| const_best | const_best | n/a | 0.8894 | 793.36 | 30.83 | 31.61 |
| const_twin | const_best | 1.0039 | 0.8915 | 795.13 | 30.83 | 31.61 |
| onion | onion | 1.0016 | 0.8866 | 793.07 | 32.39 | 33.30 |
| miss_trees | miss_trees | 0.9803 | 0.8677 | 777.04 | 30.84 | 31.61 |
| read_trees | read_trees | 0.9796 | 0.8699 | 776.90 | 30.84 | 31.61 |
| miss_net | miss_net | 1.0575 | 0.9415 | 834.04 | 32.87 | 37.97 |
| read_net | read_net | 1.0498 | 0.9390 | 831.40 | 32.87 | 37.97 |

### stump
| arm | spec | ratio vs const_best | ratio vs base_t03 | ms per frame | worst view dB | median dB |
|---|---|---|---|---|---|---|
| full | none | 1.5805 | 1.3767 | 893.99 | 200.00 | 200.00 |
| base_t03 | stop:0.03 | 1.1448 | n/a | 646.21 | 44.04 | 45.92 |
| base_twin | stop:0.03 | 1.1461 | 0.9998 | 645.64 | 44.04 | 45.92 |
| const_best | const_best | n/a | 0.8735 | 563.34 | 32.46 | 34.37 |
| const_twin | const_best | 0.9992 | 0.8715 | 563.29 | 32.46 | 34.37 |
| onion | onion | 0.9786 | 0.8470 | 545.88 | 34.61 | 35.98 |
| miss_trees | miss_trees | 0.9503 | 0.8267 | 527.19 | 31.02 | 33.77 |
| read_trees | read_trees | 0.9475 | 0.8274 | 527.34 | 31.02 | 33.77 |
| miss_net | miss_net | 0.9588 | 0.8417 | 545.29 | 33.78 | 35.76 |
| read_net | read_net | 0.9574 | 0.8415 | 543.92 | 33.78 | 35.76 |

## Time by part (ms per frame, measured, reported)

### bonsai
| arm | ms per frame | decide | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|---|
| full | 680.42 | 0.00 % | 2.37 % | 3.65 % | 2.70 % | 91.28 % |
| base_t03 | 502.51 | 0.00 % | 3.23 % | 4.97 % | 3.55 % | 88.25 % |
| base_twin | 501.77 | 0.00 % | 3.20 % | 4.97 % | 3.54 % | 88.28 % |
| const_best | 464.90 | 0.00 % | 3.46 % | 5.34 % | 3.81 % | 87.40 % |
| const_twin | 460.98 | 0.00 % | 3.48 % | 5.38 % | 3.83 % | 87.30 % |
| onion | 445.56 | 0.00 % | 2.58 % | 5.55 % | 3.98 % | 87.89 % |
| miss_trees | 437.73 | 0.06 % | 2.65 % | 5.66 % | 4.05 % | 87.57 % |
| read_trees | 437.91 | 0.00 % | 2.67 % | 5.68 % | 4.06 % | 87.59 % |
| miss_net | 465.40 | 0.23 % | 2.30 % | 5.32 % | 3.80 % | 88.35 % |
| read_net | 463.49 | 0.00 % | 2.31 % | 5.34 % | 3.80 % | 88.56 % |

### truck
| arm | ms per frame | decide | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|---|
| full | 675.94 | 0.00 % | 3.05 % | 2.55 % | 3.51 % | 90.89 % |
| base_t03 | 461.30 | 0.00 % | 4.47 % | 3.73 % | 5.15 % | 86.65 % |
| base_twin | 461.86 | 0.00 % | 4.48 % | 3.73 % | 5.12 % | 86.67 % |
| const_best | 436.88 | 0.00 % | 4.73 % | 3.94 % | 5.43 % | 85.89 % |
| const_twin | 436.90 | 0.00 % | 4.72 % | 3.95 % | 5.43 % | 85.89 % |
| onion | 430.50 | 0.00 % | 2.58 % | 4.00 % | 5.52 % | 87.91 % |
| miss_trees | 430.58 | 0.02 % | 2.58 % | 4.00 % | 5.51 % | 87.88 % |
| read_trees | 430.64 | 0.00 % | 2.58 % | 4.00 % | 5.49 % | 87.93 % |
| miss_net | 447.63 | 0.45 % | 2.21 % | 3.82 % | 5.28 % | 88.24 % |
| read_net | 445.43 | 0.00 % | 2.22 % | 3.84 % | 5.31 % | 88.62 % |

### garden
| arm | ms per frame | decide | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|---|
| full | 1280.75 | 0.00 % | 4.26 % | 4.08 % | 3.07 % | 88.59 % |
| base_t03 | 888.99 | 0.00 % | 6.14 % | 5.87 % | 4.42 % | 83.57 % |
| base_twin | 887.69 | 0.00 % | 6.14 % | 5.89 % | 4.42 % | 83.55 % |
| const_best | 793.36 | 0.00 % | 6.86 % | 6.59 % | 4.94 % | 81.61 % |
| const_twin | 795.13 | 0.00 % | 6.87 % | 6.57 % | 4.93 % | 81.63 % |
| onion | 793.07 | 0.00 % | 4.58 % | 6.59 % | 4.96 % | 83.87 % |
| miss_trees | 777.04 | 0.02 % | 4.85 % | 6.73 % | 5.06 % | 83.35 % |
| read_trees | 776.90 | 0.00 % | 4.85 % | 6.72 % | 5.05 % | 83.37 % |
| miss_net | 834.04 | 0.23 % | 3.67 % | 6.27 % | 4.70 % | 85.12 % |
| read_net | 831.40 | 0.00 % | 3.68 % | 6.28 % | 4.72 % | 85.32 % |

### stump
| arm | ms per frame | decide | frustum | projection and emit | sort | blend |
|---|---|---|---|---|---|---|
| full | 893.99 | 0.00 % | 5.73 % | 3.76 % | 2.89 % | 87.63 % |
| base_t03 | 646.21 | 0.00 % | 7.93 % | 5.20 % | 3.99 % | 82.89 % |
| base_twin | 645.64 | 0.00 % | 7.92 % | 5.21 % | 3.99 % | 82.89 % |
| const_best | 563.34 | 0.00 % | 9.06 % | 5.96 % | 4.59 % | 80.38 % |
| const_twin | 563.29 | 0.00 % | 9.07 % | 5.97 % | 4.58 % | 80.37 % |
| onion | 545.88 | 0.00 % | 3.91 % | 6.17 % | 4.72 % | 85.20 % |
| miss_trees | 527.19 | 0.02 % | 4.19 % | 6.37 % | 4.89 % | 84.52 % |
| read_trees | 527.34 | 0.00 % | 4.20 % | 6.38 % | 4.92 % | 84.51 % |
| miss_net | 545.29 | 0.33 % | 3.75 % | 6.16 % | 4.74 % | 85.02 % |
| read_net | 543.92 | 0.00 % | 3.76 % | 6.17 % | 4.75 % | 85.32 % |

## Zones: model then written (timed frames)
- bonsai zone 2289961738: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2289961745: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- bonsai zone 2289961991: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.
- bonsai zone 2289961993: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2289961994: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2289962000: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- bonsai zone 2289962004: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.
- bonsai zone 2289962242: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2289962259: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290092801: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290092802: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290092823: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290093056: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290093057: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.
- bonsai zone 2290093062: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290093071: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- bonsai zone 2290093073: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- bonsai zone 2290093075: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290093316: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290223877: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290223882: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290223884: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290223893: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290224129: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290224136: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290224140: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- bonsai zone 2290224148: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- bonsai zone 2290224149: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.
- truck zone 2289961477: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2289961479: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 2 to 2, model then written 1.
- truck zone 2289961488: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2289961489: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2289961492: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 1 to 1, model then written 1.
- truck zone 2289961730: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2289961737: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2289961744: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2289961747: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290092546: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092550: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092559: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092563: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290092567: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290092800: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290092801: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290092804: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092809: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092815: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290092817: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- truck zone 2290223617: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290223621: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290223624: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290223626: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 2 to 2, model then written 1.
- truck zone 2290223628: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 3 to 3, model then written 1.
- truck zone 2290223637: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 1 to 1, model then written 1.
- truck zone 2290223884: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- truck zone 2290223893: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 1 to 1, model then written 1.
- garden zone 2289961733: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289961741: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289961745: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- garden zone 2289961748: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289961991: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 4 to 4, model then written 1.
- garden zone 2289961993: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289962000: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289962004: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289962242: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2289962259: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290092802: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290092823: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290093056: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 3 to 3, model then written 1.
- garden zone 2290093057: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 4 to 4, model then written 1.
- garden zone 2290093062: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290093071: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 4 to 4, model then written 1.
- garden zone 2290093073: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290093075: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290093316: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290223877: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290223882: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- garden zone 2290223893: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290224129: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290224130: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290224136: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290224148: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- garden zone 2290224149: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 4 to 4, model then written 1.
- garden zone 2290224394: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 4 to 4, model then written 1.
- stump zone 2289961477: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2289961479: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.
- stump zone 2289961484: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961488: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961489: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961492: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961730: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2289961737: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961744: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2289961747: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2290092546: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092550: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092559: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2290092563: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092567: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092800: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092801: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092804: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290092815: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 6 to 6, model then written 1.
- stump zone 2290092817: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290093065: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223621: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223624: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223626: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223628: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223637: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223873: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223884: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223892: timed views 1, counted pairs 3, miss frames on route model 3, read frames on route written 3, rung 5 to 5, model then written 1.
- stump zone 2290223893: timed views 2, counted pairs 6, miss frames on route model 6, read frames on route written 6, rung 5 to 5, model then written 1.

## Pictures to read before any result is accepted
- bonsai: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\236_onion_models_in_frame\full\03_quality_bonsai\review_bonsai.png`; 18 screenshots
- truck: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\236_onion_models_in_frame\full\04_quality_truck\review_truck.png`; 18 screenshots
- garden: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\236_onion_models_in_frame\full\05_quality_garden\review_garden.png`; 18 screenshots
- stump: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\236_onion_models_in_frame\full\06_quality_stump\review_stump.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only, the 32 timed views of winner 231.
- Every miss frame is forced: the stored layers are removed from the onion file. Winner 231's hit share on new views was 100 %.
- The network and the trees are measured on every scene here; nothing is trained, fitted or re-chosen.
- Not claimed: a new method or a new winner; a free camera; a GPU renderer; a miss rate of real use.

