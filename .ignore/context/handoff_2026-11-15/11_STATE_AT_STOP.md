# State at stop (2026-11-16 about 00:50) and tomorrow's order: READ THIS FIRST

The owner stopped the runs for the night ("for the run we stop here ... restart tomorrow"). This file supersedes the "first actions" in 01_START_HERE.md.

## State

- Nothing is running. All work is committed and pushed (master = origin/master).
- Done since the first handoff:
  - 119 PASS, earned (item 49): 10-14 % lower image error than the best constant probe, same GPU time.
  - 120 FAIL 1/3 (item 50): the gain is the early stop itself; inference makes it ~5 x slower.
  - 134 PASS 3/3 (3-18 % faster than back-face, as idea 100) but its retry rule never fired (item 51): it tested on the network's own validation views.
  - 135 coded (idea 134 + the usable test on far TRAINING views, item 52), pinned, quick run OK (wiring); its full run was STOPPED by the owner for high temperature during training (item 54). Not an INCOMPLETE: its one re-run is unused. Partial output set aside outside the repo.
- 123: another session ran its full run at 23:40 and wrote a BLOCKED record (idea 100's network, stopped before the draw) that was discarded before commit. Its quick run and pins ARE committed and valid (90 pins match, 51 tests). 123 needs its full run again (on 135's networks once they exist).
- Push: 6 run outputs over 100 MB (102 `labels_train_sse.bin` x3, 118 `motion.bin` x3) were removed from the unpushed history and are ignored in `.gitignore`; they are on disk. The pre-rewrite history is in branch `backup/pre-bigfile-strip-2026-11-15`. Pushing ~1 GB needed steps of 10 commits (`git push origin <sha>:refs/heads/master`).
- Another session was active in this repo around 23:40-00:45 (it wrote `.plan/winning_ideas_ios_page.puml` and a `.dsh/` folder, both untracked, left alone). The owner chose this line of work to continue: make sure only one session runs heavy jobs.
- New skill, groundwork only: `C:\Users\Gica\.claude\skills\asus-mode\` (AsusMode CLI wrapper: status, -Install clone + cargo build, silent / balanced / turbo). Do NOT install or run it; the owner finishes the implementation and dependencies.

## Tomorrow, in order

1. Temperature first: read the GPU (hw-temps skill). The launcher's cooldown ends early below 47 C. The owner stopped 135 because it ran hot: start on a cool machine.
2. Re-create the scratchpad tools from `tools/` (fix the SP / S paths at the top of each) and add a line to `heavy_mark.log` in the new scratchpad so the first cooldown counts.
3. Idea 135 full run from the start: `timed_gpu.sh f135 'playground\run_measured.bat 135_occlusion_node_pruning_far_usable'` with `watch_c.sh f135`. Then read `playground/_output/135_occlusion_node_pruning_far_usable/full/05_train/train_summary.md`: was T100k_1 seed 1337 retrained?
   - Yes: re-run 114, then 103 -> 115, 121, 122, 123, 124, 125 on 135's networks (point each config at `_output/135_...` instead of `_output/100_...`, a logged fix inside each idea).
   - No: ask the owner before using held-out views for the test (item 52).
4. Idea 126 (independent of 135): checklist done (its CPU check reads the CPUID brand string, so the product name is right; guard before timing; GPU exports present). Launch `chain_quick.bat 126_free_view_predictive_masks 126` behind the cooldown, then the full run.
5. Then the 109 re-run, then 128, 129, 130, 127, 131, 132, 133 (files 03 and 08).
6. Open owner questions: file 10 (now 10 items).

## Update 2026-11-16 (main session)

Idea 135's full run: PASS 3/3 (node pruning / back-face 0.9688 (CI upper 0.9722) at T100k, 0.9007 (0.9035) at T250k, 0.8196 (0.8305) at T500k, i.e. 3-18 % faster; pooled A/A 0.9997-0.9999, half-width 0.046-0.050 %), record INVALID on one early load sample. T100k_1 seed 1337 was NOT retrained, so the family re-runs wait on the owner's answer (owner_decisions item 55).

Idea 136's full run (2026-11-16): PASS 3/3 (node pruning / back-face 0.9691 (CI upper 0.9725) at T100k, 0.9009 (0.9037) at T250k, 0.8193 (0.8302) at T500k, i.e. 3-18 % faster; pooled A/A 0.9996-1.0003, half-width 0.049-0.071 %); T100k_1 seed 1337 retrained (train seed 1340 kept after 3 retries). Next: the family re-runs on idea 136's networks (owner_decisions item 57).

Idea 114's full run (2026-11-16): INCOMPLETE, BLOCKED (T500k: pooled A/A control failed, median 1.0011, half-width 0.526 % (limits 0.25 % from 1, 0.50 %)); median_ratio_vs_baseline 1.0490 at T100k, 1.0230 at T250k, 1.0105 at T500k; ci_upper_vs_baseline 1.0741 at T100k, 1.0352 at T250k, 1.0190 at T500k; pooled A/A ratio 0.9993-1.0015, half-width 0.0025-0.0053; hardware record VALID (owner_decisions item 63).

Idea 115's full run (2026-11-16): INCOMPLETE, BLOCKED (degenerate (before timing): T100k_1 gameplay_seed1337: the same removal on every view (the network's output does not depend on the view)); numbers unknown; hardware record PREFLIGHT FAIL (P3 power), ran anyway (owner_decisions item 77).

Idea 141's full run (2026-11-17): FAIL 4/6; pins_filled 5.0000, poses 6000, view_dependence_index 0.3955, oracle_gain_pct 5.6930, ratio_vs_global_best_interleaved_seed1337 0.9435, ratio_vs_selector_interleaved_seed1337 0.9999; hardware record PREFLIGHT FAIL (P3 power), ran anyway (owner_decisions item 78).

Idea 144's full run (2026-11-17): FAIL 1/3; eye_gap_bunny 4.994e-09, eye_gap_dragon_res4 4.998e-09, eye_gap_dragon_res3 4.999e-09, views_per_mesh 6000, ceiling_vs_single_train_bunny_interleaved 0.9418, ceiling_vs_single_heldout_bunny_interleaved 0.9416; hardware record VALID (owner_decisions item 79).

Idea 130's full run (2026-11-17): FAIL 0/1; pca_lambda_max 0.0024, val_top1_grid_classifier 0.6867, train_seconds_grid_classifier 31.9, val_top1_grid_21x25 0.3533, train_seconds_grid_21x25 26.87, onnx_size_bytes_grid_classifier 105575; hardware record VALID (owner_decisions item 83).

Idea 132's full run (2026-11-17): INCOMPLETE (timed metrics missing or out of limits: idea100/T100k_1/seed1337: A/A ratio 0.98833 outside 1 +- 0.0025); numbers unknown; hardware record VALID (owner_decisions item 85).

Idea 145's full run (2026-11-17): PASS 3/3; median_ratio_vs_live 0.0105 at T100k, 0.0102 at T250k, 0.0097 at T500k; ci_upper_vs_live 0.0111 at T100k, 0.0107 at T250k, 0.0103 at T500k; pooled A/A ratio 0.9998-1.0001, half-width 6.656e-05-0.0006624; hardware record VALID (owner_decisions item 90).

Idea 127's full run (2026-11-17): INCOMPLETE (degenerate envelopes, timing not run: node_100|T100k_3|1337 DEGENERATE_NEVER_REUSES); numbers unknown; hardware record VALID (owner_decisions item 92).

Idea 139's full run (2026-11-17): PASS 3/3; numbers unknown; hardware record VALID (owner_decisions item 94).

Idea 140's full run (2026-11-17): PASS 3/3; median_ratio_vs_full 0.3860 at T100k, 0.3986 at T250k, 0.4026 at T500k; ci_upper_vs_full 0.3869 at T100k, 0.3998 at T250k, 0.4038 at T500k; pooled A/A ratio 0.9997-1.0002, half-width 0.0005561-0.0007402; hardware record VALID (owner_decisions item 95).

Idea 121's full run (2026-11-17): FAIL 0/3; median_ratio_vs_backface 1.0897 at T100k, 1.1764 at T250k, 1.1213 at T500k; ci_upper_vs_backface 1.0946 at T100k, 1.1880 at T250k, 1.1407 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001033-0.0002256; hardware record VALID (owner_decisions item 98).

Idea 125's full run (2026-11-17): PASS 3/3; median_ratio_vs_full 0.8431 at T100k, 0.8708 at T250k, 0.7471 at T500k; ci_upper_vs_full 0.8588 at T100k, 0.8843 at T250k, 0.7580 at T500k; pooled A/A ratio 1.0000-1.0002, half-width 1.911e-05-0.0001273; hardware record VALID (owner_decisions item 101).

Idea 109's full run (2026-11-17): FAIL 0/3; median_ratio_vs_lightfrustum 1.3346 at T100k, 0.9884 at T250k, 1.1852 at T500k; ci_upper_vs_lightfrustum 1.3898 at T100k, 1.0224 at T250k, 1.2424 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001149-0.0002238; hardware record VALID (owner_decisions item 108).

Idea 122's full run (2026-11-17): FAIL 0/3; median_ratio_vs_backface 1.6292 at T100k, 1.2885 at T250k, 1.1682 at T500k; ci_upper_vs_backface 1.7437 at T100k, 1.3851 at T250k, 1.2006 at T500k; pooled A/A ratio 0.9999-1.0002, half-width 2.86e-05-6.984e-05; hardware record VALID (owner_decisions item 110).

Idea 124's full run (2026-11-18): FAIL 1/3; median_ratio_vs_distance 0.8071 at T100k, 1.0065 at T250k, 1.0948 at T500k; ci_upper_vs_distance 0.8649 at T100k, 1.0326 at T250k, 1.1014 at T500k; pooled A/A ratio 1.0000-1.0003, half-width 0.0003518-0.0007128; hardware record INVALID (load samples #42, 55, 69 over the 8 % limit (8.4-17.3 %, during stage train)) (owner_decisions item 120).

Idea 157's full run (2026-11-18): PASS 1/1; pca_lambda_max 0.0024, estimate_rows_train_bins 2.16e+06, estimate_rows_export_onnx 600, estimate_rows_guard 1200, estimate_rows_predict 1200, estimate_seconds_train_bins 602.4; hardware record VALID (owner_decisions item 126).

Idea 129's full run (2026-11-18): FAIL 0/2; knn_offset_cap_holdout_eta_min_seed 0.4148, knn_offset_interleaved_pass_all_seeds 1, gbdt_offset_cap_holdout_eta_min_seed nan, gbdt_offset_interleaved_pass_all_seeds 0, const_train_cap_holdout_eta_min_seed -0.4136, const_train_interleaved_pass_all_seeds 0; hardware record VALID (owner_decisions item 127).

Idea 147's full run (2026-11-18): PASS 3/3; median_ratio_vs_full 0.8180 at T100k, 0.7760 at T250k, 0.6664 at T500k; ci_upper_vs_full 0.8318 at T100k, 0.7877 at T250k, 0.6710 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001944-0.0002935; hardware record VALID (owner_decisions item 128).

Idea 156's full run (2026-11-18): FAIL 3/4; structures_not_timed 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; views_missing 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; hit_mismatch 0 at bunny_A, 0 at bunny_B, 0 at dragon_res4_B, 0 at dragon_res3_B; aa_abs_error 0.0008413 at bunny_A, 0.0004505 at bunny_B, 0.0003515 at dragon_res4_B, 0.0195 at dragon_res3_B; hardware record VALID (owner_decisions item 131).

Idea 148's full run (2026-11-18): INCOMPLETE, BLOCKED (T100k: the table serves 33.02 % of the held-out views, under 50 % (it does not cover the views)); room 0.7336 at T100k, 1.9815 at us_T100k, 0.7344 at T250k, 2.0090 at us_T250k, 0.7332 at T500k, 2.0256 at us_T500k; brute_vs_binned 22.94 at T100k, 22.63 at T250k, 22.88 at T500k; pooled A/A ratio 1.0002-1.0004, half-width 0.0011-0.0013; hardware record VALID (owner_decisions item 132).

Idea 149's full run (2026-11-18): PASS 3/3; pooled A/A ratio 0.9997-1.0003; hardware record VALID (owner_decisions item 134).

Idea 160's full run (2026-11-18): PASS 3/3; pooled A/A ratio 0.9995-1.0002; hardware record VALID (owner_decisions item 135).

Idea 146's full run (2026-11-18): PASS 3/3; median_ratio_vs_frustum 0.5133 at T100k, 0.3268 at tree_T100k, 0.4931 at T250k, 0.2919 at tree_T250k, 0.4535 at T500k, 0.1901 at tree_T500k; ci_upper_vs_frustum 0.5478 at T100k, 0.3462 at tree_T100k, 0.5195 at T250k, 0.3069 at tree_T250k, 0.4672 at T500k, 0.1966 at tree_T500k; median_ratio_vs_frustum_tree 0.3268 at T100k, 0.2919 at T250k, 0.1901 at T500k; ci_upper_vs_frustum_tree 0.3462 at T100k, 0.3069 at T250k, 0.1966 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001266-0.0001552; hardware record VALID (owner_decisions item 136).

Idea 149's full run (2026-11-18): PASS 3/3; pooled A/A ratio 0.9997-1.0002; hardware record INVALID (load samples #19, 35 over the 8 % limit (8.4-38.1 %, during stage timing)) (owner_decisions item 141).

Idea 165's full run (2026-11-19): PASS 3/3; numbers unknown; hardware record INVALID (load samples #26 over the 8 % limit (8.5 %, during stage timing)) (owner_decisions item 144).

Idea 162's full run (2026-11-19): PASS 3/3; median_ratio_vs_frustum_tuned 0.6726 at T100k, 0.6132 at T250k, 0.5368 at T500k; ci_upper_vs_frustum_tuned 0.7066 at T100k, 0.6414 at T250k, 0.5536 at T500k; median_ratio_vs_full 0.5419 at T100k, 0.4936 at T250k, 0.4167 at T500k; ci_upper_vs_full 0.5681 at T100k, 0.5235 at T250k, 0.4387 at T500k; pooled A/A ratio 0.9994-1.0000, half-width 0.0001633-0.000402; hardware record VALID (owner_decisions item 146).

Idea 163's full run (2026-11-19): PASS 3/3; aa_abs_error 0.0014 at T100k, 0.0012 at T250k, 0.000438 at T500k; hardware record VALID (owner_decisions item 147).

Idea 157's full run (2026-11-19): PASS 3/3; pca_lambda_max 0.0024, estimate_rows_train_bins 6.48e+06, estimate_rows_export_onnx 1800, estimate_rows_guard 3600, estimate_rows_predict 3600, estimate_seconds_train_bins 190.3; hardware record VALID (owner_decisions item 150).

Idea 149's full run (2026-11-19): PASS 3/3; pooled A/A ratio 0.9996-0.9999; hardware record VALID (owner_decisions item 152).

Idea 155's full run (2026-11-19): FAIL 0/3; median_ratio_vs_full 0.8506 at T100k, 0.8612 at T250k, 0.7362 at T500k; ci_upper_vs_full 0.8575 at T100k, 0.8738 at T250k, 0.7435 at T500k; median_ratio_vs_fixed_mask 3.3336 at T100k, 8.6398 at T250k, 4.2899 at T500k; ci_upper_vs_fixed_mask 3.4703 at T100k, 8.9017 at T250k, 4.3187 at T500k; median_ratio_vs_gpu_cull 0.4178 at T100k, 0.5866 at T250k, 0.7130 at T500k; ci_upper_vs_gpu_cull 0.4251 at T100k, 0.5917 at T250k, 0.7233 at T500k; pooled A/A ratio 1.0001-1.0003, half-width 3.142e-05-6.992e-05; hardware record VALID (owner_decisions item 158).

Idea 159's full run (2026-11-19): FAIL; best_case_vs_distance 0.7267 at T100k, 0.7848 at T250k, 0.8668 at T500k; best_case_floored_share 0.2546 at T100k, 0.5509 at T250k, 0.4660 at T500k; hardware record VALID (owner_decisions item 161).

Idea 164's full run (2026-11-19): PASS 3/3; median_ratio_vs_binned 0.5620 at T100k, 0.5754 at T250k, 0.5798 at T500k; ci_upper_vs_binned 0.6098 at T100k, 0.6213 at T250k, 0.6317 at T500k; median_ratio_vs_plain 0.1300 at T100k, 0.1333 at T250k, 0.1351 at T500k; ci_upper_vs_plain 0.1410 at T100k, 0.1443 at T250k, 0.1470 at T500k; missed_pairs 0 at T100k, 0 at T250k, 0 at T500k; pooled A/A ratio 0.9997-1.0005, half-width 0.0005653-0.000726; hardware record VALID (owner_decisions item 164).

Idea 166's full run (2026-11-19): PASS 3/3; aa_abs_error 0.000727 at S10, 0.000672 at S40, 0.0013 at S160; aa_halfwidth 0.0027 at S10, 0.0015 at S40, 0.0018 at S160; hardware record VALID (owner_decisions item 166).

Idea 167's full run (2026-11-19): PASS 3/3; aa_abs_error_max 0.000603, aa_halfwidth_max 0.0025, v3_med_draw_all 0.4163, v3_med_obj_frustum 0.6086, v2_med_draw_all 0.4196, v2_med_obj_frustum 0.6401; hardware record VALID (owner_decisions item 170).

Idea 171's full run (2026-11-19): PASS 3/3; aa_abs_error_max 0.000627, aa_halfwidth_max 0.0018, v3_med_draw_all 0.4484, v3_med_obj_frustum 0.6675, v2_med_draw_all 0.4569, v2_med_obj_frustum 0.6864; hardware record VALID (owner_decisions item 181).

Idea 168's full run (2026-11-19): PASS 1/2; aa_abs_error_max 0.000245, aa_halfwidth_max 0.0018, gated_arm t145, t145_med_draw_all 0.5307, t145_med_obj_frustum 0.8242, t147_med_draw_all 1.0660; hardware record VALID (owner_decisions item 183).

Idea 173's full run (2026-11-19): INCOMPLETE 3/3 (usable); oracle_vs_t145_median 0.8968 at S10, 0.9020 at S40, 0.9009 at S160; oracle_vs_t145_upper 0.9051 at S10, 0.9214 at S40, 0.9071 at S160; hardware record VALID (owner_decisions item 195).

Idea 169's full run (2026-11-19): PASS 3/3; aa_abs_error_max 0.0018, aa_halfwidth_max 0.0034, S10_med_shadow_all 0.7148, S10_med_grp_frustum_tuned 0.5667, S40_med_shadow_all 0.7330, S40_med_grp_frustum_tuned 0.5802; hardware record VALID (owner_decisions item 197).

Idea 174's full run (2026-11-20): PASS 3/3; aa_abs_error_max 0.0021, aa_halfwidth_max 0.0032, gate_units_passed 3, gpu_vs_draw_all_median_S10 0.5857, gpu_vs_obj_frustum_median_S10 0.8995, gpu_vs_draw_all_median_S40 0.4252; hardware record VALID (owner_decisions item 202).

Idea 175's full run (2026-11-20): PASS 2/2; aa_abs_error_max 0.000356, aa_halfwidth_max 0.000696, comb_a_med_plain 0.6998, comb_a_med_all_all 0.6065, comb_b_med_plain 0.7629, comb_b_med_all_all 0.6516; hardware record VALID (owner_decisions item 218).
