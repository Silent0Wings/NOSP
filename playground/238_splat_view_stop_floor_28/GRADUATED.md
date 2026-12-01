# Graduated: 238_splat_view_stop_floor_28

This idea graduated to the winning ideas on 2026-11-30 (commit `65104a766aff36c3b0ac14882d5de316a0acb723`).

- **Frozen copy:** [`winning_ideas/238_splat_view_stop_floor_28/`](../../winning_ideas/238_splat_view_stop_floor_28/GRADUATION.md), with its full-run data in `winning_ideas/_output/238_splat_view_stop_floor_28/full/`
- **Verdict:** PASS 4/4; integrity REVIEW
- **Evidence:** Full run 2026-11-30 (Turbo, 512 x 512 CPU reference renderer, decision 407 gate: winner 232's gate at a 28 dB floor): PASS 4/4. Deciding arm frustum_level beat const_best of the same floor on all four scenes (4.99 %, 3.80 %, 4.94 %, 7.08 % faster; ratios 0.9292 to 0.9620, worst CI upper 0.9678) with 96/96 judged views >= 28 dB everywhere (worst 28.19 to 29.17 dB, all 4 review sheets visually confirmed, no holes seen). Reported: 7.70 %, 6.67 %, 7.30 %, 12.43 % faster than the best constant of the 30 dB floor. Notes: the stop level alone (arm level) gives 3.15 % on bonsai and 0.01 to 0.18 % on the other three, where the gain is the cell frustum culling; frustum_level_model (cache off) is as fast or faster on all four scenes (5.22 %, 5.88 %, 4.95 %, 7.18 %). The clean-pass check was NOT CLEAN on two lines (no full/hardware_run.json; reported arms faster than const_best, which is the idea's own claim); graduated on the owner's word (decision 411, multiple choice 'Graduate it'), although the idea is outside the project topic by decision 408 (no model does inference on the spatial partition).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
