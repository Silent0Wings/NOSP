# Idea 230: splat cells and a per-view stop level (quick run)

## Deciding numbers (arm both, the idea)

- **bonsai_trimmed**: best constant stop 0.2 (rung 7); both is -1.67 % faster than it (median per-view ratio 1.0167, 95 % range 1.0052 to 1.0292; gate at or below 1.015); 6 of 6 judged views at 30 dB or more (worst 34.47 dB)

Validity: pins and decode hashes equal winner 220's and idea 219's yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % of their baselines yes, const_best at 30 dB or more on every judged view (else no fair constant: INCOMPLETE for the owner) yes, oracle_both at rung 0 equal to base_t03 on calib views yes, Turbo before and after each timed stage yes, every stage ran (renders, parity, counts, C++ against the flat reference) yes.

## Three judged arms (own verdict each, same function)
- cells: reported verdict fail (bonsai_trimmed -6.70 % faster, worst 49.42 dB)
- level: reported verdict fail (bonsai_trimmed -1.21 % faster, worst 34.47 dB)
- both: reported verdict fail (bonsai_trimmed -1.67 % faster, worst 34.47 dB)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)

Memory in MB (1 MB = 1,000,000 bytes): file sizes on disk and the cache entry count times the entry size of 520 bytes. All judged arms read the same policy and cells files.
- bonsai_trimmed cells: worst view 49.42 dB (base_t03 49.42 dB), median view 53.17 dB (base_t03 53.17 dB); policy file 0.07 MB, cells file 0.02 MB, cache 0 entries = 0.00 MB
- bonsai_trimmed level: worst view 34.47 dB (base_t03 49.42 dB), median view 38.58 dB (base_t03 53.17 dB); policy file 0.07 MB, cells file 0.02 MB, cache 0 entries = 0.00 MB
- bonsai_trimmed both: worst view 34.47 dB (base_t03 49.42 dB), median view 38.58 dB (base_t03 53.17 dB); policy file 0.07 MB, cells file 0.02 MB, cache 0 entries = 0.00 MB

## Benefit over the best constant (counted and stated, not criteria)

Best constant per scene: bonsai_trimmed stop 0.2 (rung 7). Do the scenes need different constants? no.
- bonsai_trimmed cells: rungs used [6, 0, 0, 0, 0, 0, 0, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- bonsai_trimmed level: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views
- bonsai_trimmed both: rungs used [0, 0, 0, 0, 0, 0, 6, 0] (1 distinct); looser than const_best on 0 of 6 judged views, equal on 0, tighter on 6; 0 views where const_best is under 30 dB and the arm is at 30 dB or more; const_best under the floor on 0 views

## Arms (per scene)

### bonsai_trimmed
| arm | spec | time ratio vs const_best | 95 % range | time ratio vs base_t03 | saving | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|---|
| full | none | 1.2804 | 1.2098 to 1.5628 | 1.1886 | -28.04 % | 6/6 | 200.00 |
| base_t03 | stop:0.03 | 1.0772 | 1.0617 to 1.1306 | 1.0000 | -7.72 % | 6/6 | 49.42 |
| base_twin | stop:0.03 | 1.0718 | 1.0580 to 1.1421 | 0.9965 | -7.18 % | 6/6 | 49.42 |
| const_best | stop:0.2 | 1.0000 | 1.0000 to 1.0000 | 0.9283 | 0.00 % | 6/6 | 31.78 |
| const_twin | stop:0.2 | 1.0016 | 0.9894 to 1.0134 | 0.9185 | -0.16 % | 6/6 | 31.78 |
| frustum_t03 | frustum:0.03 | 1.1251 | 1.0707 to 1.2934 | 0.9951 | -12.51 % | 6/6 | 49.42 |
| cells | cells:0.03 | 1.0670 | 1.0587 to 1.1330 | 0.9972 | -6.70 % | 6/6 | 49.42 |
| level | level | 1.0121 | 1.0096 to 1.0550 | 0.9396 | -1.21 % | 6/6 | 34.47 |
| both | both | 1.0167 | 1.0052 to 1.0292 | 0.9468 | -1.67 % | 6/6 | 34.47 |
| both_model | both_model | 1.0127 | 1.0087 to 1.0231 | 0.9364 | -1.27 % | 6/6 | 34.47 |
| oracle_both | oracle_both | 0.9391 | 0.9236 to 0.9583 | 0.8845 | 6.09 % | 6/6 | 31.78 |


## Time by part (ms per frame and share, decide included; measured, reported)

### bonsai_trimmed
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 140.36 | 0.00 % | 3.05 % | 8.77 % | 3.67 % | 84.51 % | 0.00 % |
| base_t03 | 114.21 | 0.00 % | 3.40 % | 10.58 % | 4.27 % | 81.75 % | 0.00 % |
| base_twin | 114.21 | 0.00 % | 3.42 % | 10.55 % | 4.22 % | 81.82 % | 0.00 % |
| const_best | 105.08 | 0.00 % | 3.74 % | 11.58 % | 4.71 % | 79.96 % | 0.00 % |
| const_twin | 105.15 | 0.00 % | 3.74 % | 11.54 % | 4.79 % | 79.93 % | 0.00 % |
| frustum_t03 | 122.63 | 0.00 % | 2.98 % | 10.30 % | 4.17 % | 82.54 % | 0.00 % |
| cells | 113.79 | 0.01 % | 3.04 % | 10.71 % | 4.26 % | 81.98 % | 0.00 % |
| level | 107.91 | 0.00 % | 4.15 % | 11.31 % | 5.28 % | 79.25 % | 0.00 % |
| both | 106.86 | 0.01 % | 3.22 % | 11.33 % | 4.53 % | 80.91 % | 0.00 % |
| both_model | 106.58 | 0.01 % | 3.22 % | 11.37 % | 4.49 % | 80.92 % | 0.00 % |
| oracle_both | 98.92 | 0.00 % | 3.04 % | 10.63 % | 4.31 % | 82.01 % | 0.00 % |

## Hit rate and rung histogram (timed views)
- bonsai_trimmed cells: rungs [0, 0, 0, 0, 0, 0, 0, 0], hit share 0.00 %
- bonsai_trimmed level: rungs [0, 0, 0, 0, 0, 0, 3, 0], hit share 0.00 %
- bonsai_trimmed both: rungs [0, 0, 0, 0, 0, 0, 3, 0], hit share 0.00 %

## Inference per part (CPU, microseconds, median)
- bonsai_trimmed: key_lookup 0.00, frustum_cells 3.20, mask_rf 0.30, mask_gbt 47.30, level 0.00

## Calibration picks (calib views only) and calibration_clean
- bonsai_trimmed: {"const_rung": 7, "const_level": 0.2, "cache_setting": {"zone_ring": 0, "cell_ring": 0}, "cache_clean": true, "cache_extra_rungs": 0, "cache_entries": 0, "rf_setting": {"leaf_size": 4, "cell_ring": 0}, "rf_clean": true, "gbt_tau": 0.025, "gbt_clean": true, "mask_family": "rf_union", "level_family": "forest", "level_margin": 0.02, "both_extra_rungs": 0}; calibration_clean True

## Parity (C++ scorer against the flat reference, calib views)
- bonsai_trimmed: {"keys_equal": true, "level_max_abs_diff": 1.1881735229035684e-07, "rung_rule_equal": true, "rf_bits_equal": true}

## Offline cost
- truth and policy stages together: 0.4 minutes (not in any frame)

## Lost parts (reported only, never a criterion)
- bonsai_trimmed: cells median lost share 0.00 %, largest 0.00 %; level median lost share 0.02 %, largest 0.04 %; both median lost share 0.02 %, largest 0.04 %

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\230_splat_cells_view_stop\quick\11_quality_bonsai\review_bonsai_trimmed.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).
- No flicker test between frames; the cache covers the orbit zones only; one colour per splat.
- No GPU, no multi-thread renderer; nothing trains on a GPU; trees are fitted on the CPU.
- Not claimed: a new technique; views from inside the scene; that the model is needed; that the saving carries to other scenes.

