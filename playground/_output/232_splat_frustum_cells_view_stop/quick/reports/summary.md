# Idea 232: exact splat cell frustum culling and a per-view stop level (quick run)

## Deciding numbers (arm frustum_level, the idea)

- **bonsai_trimmed**: best constant stop 0.2 (rung 7); frustum_level is -0.50 % faster than it (median per-view ratio 1.0050, 95 % range 0.9773 to 1.0176; gate at or below 1.015); 6 of 6 judged views at 30 dB or more (worst 34.37 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 30 dB or more on every judged view yes, all-1s mask policy verified and frustum_level equals level on every calib and judged view yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Judged arms (own verdict each, same function)
- level: reported verdict fail (bonsai_trimmed -2.36 % faster, worst 34.37 dB)
- frustum_level: reported verdict fail (bonsai_trimmed -0.50 % faster, worst 34.37 dB)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)

- bonsai_trimmed level: worst view 34.37 dB (base_t03 49.27 dB), median view 39.58 dB (base_t03 54.19 dB); policy file 0.00 MB, cells file 0.02 MB, level cache 3 entries = 0.02 KB
- bonsai_trimmed frustum_level: worst view 34.37 dB (base_t03 49.27 dB), median view 39.58 dB (base_t03 54.19 dB); policy file 0.00 MB, cells file 0.02 MB, level cache 3 entries = 0.02 KB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai_trimmed stop 0.2 (rung 7). Do the scenes need different constants? no.
- bonsai_trimmed level: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 30 dB and the arm is at 30 dB or more
- bonsai_trimmed frustum_level: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 30 dB and the arm is at 30 dB or more

## Arms (per scene)

### bonsai_trimmed
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.3090 | 1.2299 to 1.3985 | 1.2258 | -30.90 % | 6/6 | 200.00 |
| base_t03 | stop:0.03 | 1.0679 | 1.0674 to 1.1045 | 1.0000 | -6.79 % | 6/6 | 49.27 |
| base_twin | stop:0.03 | 1.0895 | 1.0625 to 1.1908 | 0.9954 | -8.95 % | 6/6 | 49.27 |
| const_best | stop:0.2 | 1.0000 | 1.0000 to 1.0000 | 0.9364 | 0.00 % | 6/6 | 31.67 |
| const_twin | stop:0.2 | 0.9978 | 0.9926 to 1.2101 | 0.9347 | 0.22 % | 6/6 | 31.67 |
| frustum_t03 | frustum:0.03 | 1.0982 | 1.0632 to 1.2157 | 0.9960 | -9.82 % | 6/6 | 49.27 |
| level | level | 1.0236 | 0.9826 to 1.0347 | 0.9268 | -2.36 % | 6/6 | 34.37 |
| frustum_level | both | 1.0050 | 0.9773 to 1.0176 | 0.9213 | -0.50 % | 6/6 | 34.37 |
| frustum_level_model | both_model | 1.0021 | 0.9865 to 1.0070 | 0.9238 | -0.21 % | 6/6 | 34.37 |
| oracle_frustum_level | oracle_both | 1.0003 | 0.9989 to 1.0226 | 0.9358 | -0.03 % | 6/6 | 31.67 |

## Time by part (ms per frame and share, decide included)

### bonsai_trimmed
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 139.22 | 0.00 % | 2.85 % | 8.79 % | 3.67 % | 84.68 % | 0.00 % |
| base_t03 | 114.59 | 0.00 % | 3.45 % | 10.59 % | 4.54 % | 81.41 % | 0.00 % |
| base_twin | 119.10 | 0.00 % | 3.27 % | 9.88 % | 4.25 % | 82.59 % | 0.00 % |
| const_best | 106.26 | 0.00 % | 3.68 % | 11.61 % | 4.93 % | 79.78 % | 0.00 % |
| const_twin | 114.73 | 0.00 % | 3.54 % | 11.26 % | 4.84 % | 80.36 % | 0.00 % |
| frustum_t03 | 120.43 | 0.00 % | 2.86 % | 10.03 % | 4.23 % | 82.88 % | 0.00 % |
| level | 107.43 | 0.00 % | 3.75 % | 11.14 % | 4.85 % | 80.25 % | 0.00 % |
| frustum_level | 106.03 | 0.01 % | 3.26 % | 11.21 % | 4.78 % | 80.75 % | 0.00 % |
| frustum_level_model | 105.99 | 0.01 % | 3.30 % | 11.14 % | 4.68 % | 80.88 % | 0.00 % |
| oracle_frustum_level | 107.18 | 0.00 % | 3.39 % | 11.84 % | 5.60 % | 79.16 % | 0.00 % |

## Offline cost
- truth and policy stages together: 0.3 minutes (not in any frame)

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\232_splat_frustum_cells_view_stop\quick\11_quality_bonsai\review_bonsai_trimmed.png`; 12 screenshots

