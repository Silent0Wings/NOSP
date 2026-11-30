# Graduated: 231_splat_single_onion_cache

This idea graduated to the winning ideas on 2026-11-30 (commit `cab4681a412e5474a2ee7fa057074bc468b99e7d`).

- **Frozen copy:** [`winning_ideas/231_splat_single_onion_cache/`](../../winning_ideas/231_splat_single_onion_cache/GRADUATION.md), with its full-run data in `winning_ideas/_output/231_splat_single_onion_cache/full/`
- **Verdict:** PASS 4/4; integrity REVIEW
- **Evidence:** Full run 2026-11-30 (Turbo, 512 x 512 CPU reference renderer, decisions 394 to 397 gate): PASS 4/4. Deciding arm onion (warm) met <= 1.015 x const_best on all four scenes (3.31 %, 1.97 %, -0.27 %, 2.35 % faster; ratios 0.9669 to 1.0027, worst CI upper 1.0045; 6.84 % to 15.58 % faster than winner 220) with 96/96 judged views >= 30 dB everywhere (worst 32.29 to 34.49 dB, 0.00 % lost parts, all 4 review sheets visually confirmed). Reported-arm note (owner approved graduation): reported arm both (idea 230 cache + exact frustum box test) beat onion on all 4 scenes by 1.18 % to 3.20 % (0.9349, 0.9685, 0.9803, 0.9616), onion_cold and onion_net edged onion by 0.2 % to 0.4 % on 3/4 scenes, garden passed within the 1.5 % tolerance (-0.27 %), contrib_eps fell back to 0, and calibration_clean was False on all 4 scenes.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
