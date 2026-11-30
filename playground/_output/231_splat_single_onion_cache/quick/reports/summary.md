# Idea 231: splats behind one onion cache (quick run)

## Deciding numbers (arm onion, the idea)

- **bonsai_trimmed** against const_best (the gated baseline, stop 0.2): 1.89 % faster (median per-view ratio 0.9811, 95 % range 0.9758 to 0.9917; gate limit 1.015).
- **bonsai_trimmed** against base_t03 (winner 220's arm, reported, no criterion): 8.92 % faster (median per-view ratio 0.9108, 95 % range 0.8349 to 0.9191).
- **bonsai_trimmed** at 30 dB: 6 of 6 judged views; worst 34.24 dB, median 35.32 dB (base_t03 worst 49.10 dB, const_best worst 31.55 dB).

Validity: pins and decode hashes equal winner 220's and idea 219's, idea 230's files pinned yes, new views at least 2 degrees from every reference view and between sets yes, reorder check (cell order against file order) at 60 dB or more yes, base_twin and const_twin: picture equal and time within 1.5 % yes, oracle_both at rung 0 equal to base_t03 on calib views (policy230.bin) yes, layer 2 route equal to base_t03 on calib views yes, onion_cold picture equal to onion on every judged view yes, Turbo before and after each timed stage yes, const_best holds 30 dB on every judged view (validity note) yes, every stage ran (renders, parity, counts, C++ against the flat reference and numpy) yes.

## Twins (picture equal, time within the tolerance)
- bonsai_trimmed: base_twin ratio 0.9942; const_twin ratio 0.9934 (tolerance 1.5 %)

## Quality given up and memory used (stated, not a criterion beyond the 30 dB floor)
- bonsai_trimmed: contrib_eps 0.02; cells hidden that had a contribution, per onion median 0.0 and largest 1 (largest hidden contribution 0.0074); onion_net median 0.0 and largest 0 (largest hidden contribution 0.0000); frustum_t03 median 0.0 and largest 0 (largest hidden contribution 0.0000)
- bonsai_trimmed memory (MB): cells file 0.024, onion file 0.087, onion table 0.537, model 0.106, network 0.045, policy230 0.418, total 1.216
- bonsai_trimmed onion: worst view 34.24 dB (base_t03 49.10 dB), median 35.32 dB (base_t03 52.57 dB)
- bonsai_trimmed onion_cold: worst view 34.24 dB (base_t03 49.10 dB), median 35.32 dB (base_t03 52.57 dB)

## Arms (per scene)

### bonsai_trimmed
| arm | spec | ratio vs base_t03 (reported) | ratio vs const_best (gated) | saving vs const_best | at 30 dB | worst view dB |
|---|---|---|---|---|---|---|
| full | none | 1.1604 | 1.2520 | -25.20 % | 6/6 | 200.00 |
| base_t03 | stop:0.03 | nan | 1.0790 | -7.90 % | 6/6 | 49.10 |
| base_twin | stop:0.03 | 0.9942 | 1.0798 | -7.98 % | 6/6 | 49.10 |
| const_best | const_best | 0.9268 | nan | n/a | 6/6 | 31.55 |
| const_twin | const_best | 0.9222 | 0.9934 | 0.66 % | 6/6 | 31.55 |
| frustum_t03 | frustum:0.03 | nan | nan | n/a | 6/6 | 49.10 |
| both | both | 0.9540 | 1.0293 | -2.93 % | 6/6 | 34.24 |
| onion | onion | 0.9108 | 0.9811 | 1.89 % | 6/6 | 34.24 |
| onion_cold | onion_cold | 0.9265 | 0.9997 | 0.03 % | 6/6 | 34.24 |
| onion_net | onion_net | 0.9273 | 1.0006 | -0.06 % | 6/6 | 34.28 |
| no_layers | no_layers | nan | nan | n/a | 6/6 | 34.24 |

## Time by part (ms per frame and share; measured, reported)

### bonsai_trimmed
| arm | ms per frame | decide | frustum | projection and emit | sort | blend | cache hits |
|---|---|---|---|---|---|---|---|
| full | 163.74 | 0.00 % | 2.76 % | 10.93 % | 7.08 % | 79.24 % | 0.00 % |
| base_t03 | 114.43 | 0.00 % | 3.43 % | 10.47 % | 4.43 % | 81.67 % | 0.00 % |
| base_twin | 112.90 | 0.00 % | 3.54 % | 10.60 % | 4.36 % | 81.51 % | 0.00 % |
| const_best | 103.70 | 0.00 % | 3.81 % | 11.50 % | 4.56 % | 80.13 % | 0.00 % |
| const_twin | 102.56 | 0.00 % | 3.84 % | 11.56 % | 4.61 % | 79.98 % | 0.00 % |
| both | 116.62 | 0.01 % | 3.21 % | 10.38 % | 4.35 % | 82.04 % | 0.00 % |
| onion | 101.98 | 0.00 % | 3.52 % | 11.34 % | 4.87 % | 80.27 % | 100.00 % |
| onion_cold | 102.82 | 0.00 % | 4.16 % | 11.16 % | 4.64 % | 80.04 % | 100.00 % |
| onion_net | 103.33 | 0.00 % | 3.44 % | 11.15 % | 4.82 % | 80.59 % | 100.00 % |
- onion against base_t03, ms per frame by part: decide +0.003; frustum -0.333; emit -0.417; sort -0.101; blend -11.603 (negative = gained)

## Routes and rungs (timed views, onion)
- bonsai_trimmed: routes {'l0': 2, 'l1': 1}; hit share 100.00 %; rungs [0, 0, 0, 0, 0, 0, 0, 3]; write-backs seen 0

## Benefit over the constant (counted and stated, no criterion)
- bonsai_trimmed: const_best is rung 7 (stop 0.2); onion rungs on the judged views [0, 0, 0, 0, 0, 0, 1, 5]; distinct rungs 2; onion looser than const_best on 0 of 6 views (0.00 %), equal 5 (83.33 %), tighter 1 (16.67 %); const_best under 30 dB on 0 judged views where onion holds 30 dB or more.
- const_best level of each scene: bonsai_trimmed stop 0.2; the scenes share one constant.

## Inference per part (CPU, microseconds, median; GPU forward reported)
- bonsai_trimmed: onion_lookup 0.00, zone_rf 8.80, zone_gbt 862.40, zone_net 73.00, net_forward 3.80, store 0.00; network forward on the GPU (batch 1, transfer included) 364.6500000002994 us (reported only)

## Calibration picks and calibration_clean
- bonsai_trimmed: const_best stop 0.2 (rung 7); contrib_eps tried {"chosen": 0.02, "tried": {"0p02": {"median_db": 36.07897545, "worst_db": 31.4172696, "views_at_calib_db": 12}}}; mask rf_union; level forest (margin 0.02); net tau 1.00; extras [0, 0, 0, 0]; layers {'drop_l0': False, 'drop_l1': False, 'l2_all': 0}; model_ok 1; net_ok 1; calibration_clean True
  route checks: l0 (onion) tries 0 passed True switched off False; l1 (onion) tries 0 passed True switched off False; l2 (onion) tries 0 passed True switched off False; model (onion) tries 0 passed True switched off False; model (onion_net) tries 0 passed True switched off False

## Parity
- bonsai_trimmed: trees {"keys_equal": true, "level_max_abs_diff": 1.1881735229035684e-07, "rung_rule_equal": true, "rf_bits_equal": true, "lib_worst_parity": 2.124199176556374e-07}; net {"logit_max_abs_diff": 3.814697265625e-06, "level_max_abs_diff": 3.5762786865234375e-07}; torch against numpy 3.814697265625e-06

## Offline cost
- truth and policy stages together: 1.4 minutes (not in any frame)

## Lost parts (reported only, never a criterion)
- bonsai_trimmed: onion median lost share 0.62 %, largest 0.84 %; const_best median 0.73 %

## Pictures to read before any result is accepted
- bonsai_trimmed: review sheet `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\231_splat_single_onion_cache\quick\11_quality_bonsai\review_bonsai_trimmed.png`; 18 screenshots

## Limits
- One CPU thread, reference renderer; orbit views only (three distance bands, all looking at the scene centre).
- A camera that looks elsewhere gets the plain baseline frame; no flicker test.
- The renderer's own per-splat frustum test stays (winner 220's frame); no per-cell box test in the decision.
- Not claimed: a new technique; a GPU or multi-thread renderer; views from inside the scene; that 231 is faster than 230; that the cache or the network is needed; that the saving carries to other scenes.

