# Idea 238: winner 232's rule with a 28 dB floor (quick run)

## Deciding numbers (arm frustum_level, the idea)

- **bonsai_trimmed**: best constant stop 0.2 (rung 7); frustum_level is -1.06 % faster than it (median per-view ratio 1.0106, 95 % range 1.0075 to 1.0122; gate at or below 1.015); 6 of 6 judged views at 28 dB or more (worst 34.37 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 28 dB or more on every judged view yes, all-1s mask policy verified and frustum_level equals level on every calib and judged view yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Against the best constant of the 30 dB floor (winner 232's baseline; reported, not a criterion)

- **bonsai_trimmed**: frustum_level at the 28 dB floor is 4.69 % faster than fixed_t065 (median per-view ratio 0.9531, 3 views; faster on 3); worst judged view 34.37 dB against 42.12 dB, median 39.58 dB against 47.18 dB

## Judged arms (own verdict each, same function)
- level: reported verdict fail (bonsai_trimmed -0.84 % faster, worst 34.37 dB)
- frustum_level: reported verdict fail (bonsai_trimmed -1.06 % faster, worst 34.37 dB)

## Quality given up and memory used (stated, not a criterion beyond the 28 dB floor)

- bonsai_trimmed level: worst view 34.37 dB (base_t03 49.27 dB), median view 39.58 dB (base_t03 54.19 dB); policy file 0.00 MB, cells file 0.02 MB, level cache 3 entries = 0.02 KB
- bonsai_trimmed frustum_level: worst view 34.37 dB (base_t03 49.27 dB), median view 39.58 dB (base_t03 54.19 dB); policy file 0.00 MB, cells file 0.02 MB, level cache 3 entries = 0.02 KB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai_trimmed stop 0.2 (rung 7). Do the scenes need different constants? no.
- bonsai_trimmed level: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 28 dB and the arm is at 28 dB or more
- bonsai_trimmed frustum_level: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 28 dB and the arm is at 28 dB or more

## Arms (per scene)

### bonsai_trimmed
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 28 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.3545 | 1.2556 to 1.3690 | 1.1704 | -35.45 % | 6/6 | 200.00 |
| base_t03 | stop:0.03 | 1.0988 | 1.0728 to 1.1583 | 1.0000 | -9.88 % | 6/6 | 49.27 |
| base_twin | stop:0.03 | 1.0867 | 1.0637 to 1.1052 | 0.9915 | -8.67 % | 6/6 | 49.27 |
| const_best | stop:0.2 | 1.0000 | 1.0000 to 1.0000 | 0.9101 | 0.00 % | 6/6 | 31.67 |
| const_twin | stop:0.2 | 1.0050 | 0.9959 to 1.0096 | 0.9188 | -0.50 % | 6/6 | 31.67 |
| frustum_t03 | frustum:0.03 | 1.0921 | 1.0716 to 1.1014 | 0.9988 | -9.21 % | 6/6 | 49.27 |
| level | level | 1.0084 | 0.9869 to 1.0166 | 0.9252 | -0.84 % | 6/6 | 34.37 |
| frustum_level | both | 1.0106 | 1.0075 to 1.0122 | 0.9197 | -1.06 % | 6/6 | 34.37 |
| frustum_level_model | both_model | 1.0122 | 1.0114 to 1.0141 | 0.9229 | -1.22 % | 6/6 | 34.37 |
| oracle_frustum_level | oracle_both | 0.9864 | 0.9860 to 1.0046 | 0.9142 | 1.36 % | 6/6 | 31.67 |
| fixed_t05 | stop:0.05 | 1.0673 | 1.0437 to 1.0728 | 0.9729 | -6.73 % | 6/6 | 44.53 |
| fixed_t065 | stop:0.065 | 1.0571 | 1.0485 to 1.0700 | 0.9738 | -5.71 % | 6/6 | 42.12 |
| fixed_t08 | stop:0.08 | 1.0350 | 1.0292 to 1.0558 | 0.9594 | -3.50 % | 6/6 | 40.20 |
| fixed_t10 | stop:0.1 | 1.0322 | 1.0270 to 1.0404 | 0.9469 | -3.22 % | 6/6 | 38.16 |

## Time by part (ms per frame and share, decide included)

### bonsai_trimmed
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 141.41 | 0.00 % | 2.82 % | 8.71 % | 3.62 % | 84.84 % | 0.00 % |
| base_t03 | 118.63 | 0.00 % | 3.36 % | 10.32 % | 4.54 % | 81.78 % | 0.00 % |
| base_twin | 115.61 | 0.00 % | 3.46 % | 10.73 % | 4.36 % | 81.45 % | 0.00 % |
| const_best | 106.59 | 0.00 % | 3.73 % | 11.48 % | 4.78 % | 80.01 % | 0.00 % |
| const_twin | 106.95 | 0.00 % | 3.77 % | 11.50 % | 5.21 % | 79.52 % | 0.00 % |
| frustum_t03 | 115.99 | 0.00 % | 3.01 % | 10.56 % | 4.35 % | 82.08 % | 0.00 % |
| level | 106.87 | 0.00 % | 3.72 % | 11.36 % | 4.69 % | 80.23 % | 0.00 % |
| frustum_level | 107.67 | 0.01 % | 3.25 % | 11.45 % | 4.69 % | 80.60 % | 0.00 % |
| frustum_level_model | 107.91 | 0.01 % | 3.26 % | 11.33 % | 4.68 % | 80.71 % | 0.00 % |
| oracle_frustum_level | 105.70 | 0.00 % | 3.30 % | 11.67 % | 4.85 % | 80.18 % | 0.00 % |
| fixed_t05 | 113.12 | 0.00 % | 3.54 % | 10.88 % | 4.46 % | 81.12 % | 0.00 % |
| fixed_t065 | 112.73 | 0.00 % | 3.57 % | 10.82 % | 4.46 % | 81.15 % | 0.00 % |
| fixed_t08 | 110.77 | 0.00 % | 3.55 % | 10.95 % | 4.52 % | 80.98 % | 0.00 % |
| fixed_t10 | 110.10 | 0.00 % | 3.60 % | 11.16 % | 4.71 % | 80.53 % | 0.00 % |

## Offline cost
- truth and policy stages together: 0.3 minutes (not in any frame)

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\238_splat_view_stop_floor_28\quick\11_quality_bonsai\review_bonsai_trimmed.png`; 12 screenshots

