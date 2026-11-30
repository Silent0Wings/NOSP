# Graduated: 232_splat_frustum_cells_view_stop

This idea graduated to the winning ideas on 2026-11-30 (commit `cab4681a412e5474a2ee7fa057074bc468b99e7d`).

- **Frozen copy:** [`winning_ideas/232_splat_frustum_cells_view_stop/`](../../winning_ideas/232_splat_frustum_cells_view_stop/GRADUATION.md), with its full-run data in `winning_ideas/_output/232_splat_frustum_cells_view_stop/full/`
- **Verdict:** PASS 4/4; integrity REVIEW
- **Evidence:** Full run 2026-11-30 (Turbo, 512 x 512 CPU reference renderer, decision 400 / 397 gate): PASS 4/4. Deciding arm frustum_level beat const_best on all four scenes (6.30 %, 6.38 %, 4.14 %, 6.85 % faster; ratios 0.9315 to 0.9586, worst CI upper 0.9611; 11.38 % to 19.10 % faster than winner 220) with 96/96 judged views >= 30 dB everywhere (worst 30.36 to 30.64 dB, zero holes, all 4 review sheets visually confirmed). Reported-arm note (owner approved graduation): frustum_level_model (cache off) edged frustum_level by 0.13 % to 0.45 % on 3/4 scenes (0.9337, 0.9349, 0.9541, 0.9318) with slightly lower worst-view PSNR on 3/4 scenes (30.07 to 30.60 dB).

This folder stays the runnable one: re-run the idea here. Nothing was removed.
