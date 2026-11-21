# Verdicts recorded 2026-11-14 / 15

All recorded in catalog gate_note, `.ignore/todo/todo.md` (ticked), `doc/RESUME_CONTEXT.md`, the plan's execution log and `.ignore/owner_decisions.md`. Ratios are learned / baseline (below 1 = faster).

| Idea | Verdict | Numbers | Record | Cause / note | owner_decisions |
|---|---|---|---|---|---|
| 102 per-node LOD | FAIL | ties the distance rule | VALID | five re-times | earlier |
| 104 learned draw order | FAIL | 0.01-0.03 % slower than front-to-back | VALID | | earlier |
| 106 tiled light lists | PASS, earned | 0.38-0.41 (59-62 % faster) | VALID | the only earned PASS of the round | 30 |
| 108 adaptive froxels | PASS, unearned | 0.80 (20 % faster); constant and distance rules 3 % faster still | VALID | | 31 |
| 109 shadow caster culling | FAIL 0/3 | 1.3346 / 0.9884 / 1.1852 | VALID | median_ratio_vs_lightfrustum at T100k / T250k / T500k | 108 |
| 109 shadow caster culling | BLOCKED (re-run set up) | baseline keeps 94.5 % at light shell 1.75 | VALID | guard loosened to 95 % at shell 1.75, fresh seeds 4242/9001/31337 (item 40e); RE-RUN NOT DONE | 33, 40 |
| 110 learned node batching | BLOCKED before any run | | - | owner | earlier |
| 111 instance culling | PASS, unearned as a saving | cull 61 % faster; inference about 14 x the saving | VALID | | 34 |
| 112 state sort order | FAIL | 1.33 / 1.36 / 1.13 (13-36 % slower); A/A passed on the 25-round re-run | INVALID (2 load samples, owner's chat) | 3 depth buckets triple the state switches | 35 |
| 113 mip residency prefetch | BLOCKED | needed mips 1.24-3.71 % of all mip bytes; 5 of 9 meshes fit the 2 % budget | (no timing) | budget too generous at far shells; option: 1 % budget | 41, 42 |
| 114 pick ray first node | INCOMPLETE, BLOCKED | 1.0490 / 1.0230 / 1.0105 | VALID | BLOCKED: T500k: pooled A/A control failed, median 1.0011, half-width 0.526 % (limits 0.25 % from 1, 0.50 %); median_ratio_vs_baseline at T100k / T250k / T500k | 63 |
| 114 pick ray first node | BLOCKED | | VALID | idea 100's seed-1337 network constant on T100k_1 (tau 2.59e-06) | 43 |
| 115 gameplay ray skip | INCOMPLETE, BLOCKED | numbers unknown | PREFLIGHT FAIL (P3 power), ran anyway | BLOCKED: degenerate (before timing): T100k_1 gameplay_seed1337: the same removal on every view (the network's output does not depend on the view) | 77 |
| 115 gameplay ray skip | BLOCKED (before timing) | quick: 0.9988, CI 1.0007 | INVALID (no timing) | idea 103's seed-1337 network (from idea 100) removes nothing on T100k_1 | 44 |
| 116 broadphase pair pruning | FAIL | 1.57 / 1.64 / 1.72 (57-72 % slower); A/A passed | INVALID (one 9.3 % sample) | halves candidate pairs but region bookkeeping costs more | 45 |
| 117 proximity query radius | BLOCKED | 18 of 27 mesh-seed pairs "keep everything" | VALID | coverage target needs the full radius on the full meshes (constant and quantile ablations too); quick had room (0.76) | 46 |
| 118 refit or rebuild | BLOCKED | reported 2.25 / 2.08 / 1.84 (84-125 % slower) | VALID | A/A at T100k 1.0041 (limit 0.25 %) even with 150 rounds; offset looks systematic | 47, 48 |
| 119 reflection probe choice | PASS, earned | 0.90 / 0.86 / 0.90 (10-14 % lower image error than the best constant probe); same GPU time | VALID | first PASS of the queue | 49 |
| 120 frustum early stop | FAIL 1/3 | vs exact early stop 0.92 / 1.01 / 0.98; inference makes it ~5 x slower | VALID | the gain is the early stop, not the network | 50 |
| 121 occlusion cell mask one mesh | FAIL 0/3 | 1.0897 / 1.1764 / 1.1213 | VALID | median_ratio_vs_backface at T100k / T250k / T500k | 98 |
| 134 node pruning usable (100b) | PASS 3/3 | 0.97 / 0.90 / 0.82 vs back-face (as idea 100) | VALID | the retry rule never fired: its test uses the network's own validation views, not the far cap views where seed 1337 keeps everything | 51 |
| 135 node pruning far usable (134b) | PASS 3/3 | 0.97 / 0.90 / 0.82 vs back-face | INVALID (one early sample, before timing) | the far-training-view test did not fire either: T100k_1 seed 1337 kept (tau 2.59e-06) | 55 |
| 136 node pruning cap usable (135b) | PASS 3/3 | 0.97 / 0.90 / 0.82 vs back-face | INVALID (load during training, before timing) | T100k_1 seed 1337 retrained: train seed 1340 kept after 3 retries; the family re-runs now point at 136 | 57 |
| 139 instance culling table | PASS 3/3 | numbers unknown | VALID |  | 94 |
| 140 tiled light lists counted | PASS 3/3 | 0.3860 / 0.3986 / 0.4026 | VALID | median_ratio_vs_full at T100k / T250k / T500k | 95 |
| 141 selection calibrated fallback | FAIL 4/6 | pins_filled 5.0000, poses 6000, view_dependence_index 0.3955, oracle_gain_pct 5.6930, ratio_vs_global_best_interleaved_seed1337 0.9435, ratio_vs_selector_interleaved_seed1337 0.9999 | PREFLIGHT FAIL (P3 power), ran anyway |  | 78 |
| 144 structure kmeans density | FAIL 1/3 | eye_gap_bunny 4.994e-09, eye_gap_dragon_res4 4.998e-09, eye_gap_dragon_res3 4.999e-09, views_per_mesh 6000, ceiling_vs_single_train_bunny_interleaved 0.9418, ceiling_vs_single_heldout_bunny_interleaved 0.9416 | VALID |  | 79 |
| 145 table vs live occlusion | PASS 3/3 | 0.0105 / 0.0102 / 0.0097 | VALID | median_ratio_vs_live at T100k / T250k / T500k | 90 |
| 146 shadow caster table frustum | PASS 3/3 | 0.5133 / 0.3268 / 0.4931 / 0.2919 / 0.4535 / 0.1901 | VALID | median_ratio_vs_frustum at T100k / tree_T100k / T250k / tree_T250k / T500k / tree_T500k | 136 |
| 147 one mesh table normal bins | PASS 3/3 | 0.8180 / 0.7760 / 0.6664 | VALID | median_ratio_vs_full at T100k / T250k / T500k | 128 |
| 148 tiled lights binned baseline | INCOMPLETE, BLOCKED | 0.7336 / 1.9815 / 0.7344 / 2.0090 / 0.7332 / 2.0256 | VALID | BLOCKED: T100k: the table serves 33.02 % of the held-out views, under 50 % (it does not cover the views); room at T100k / us_T100k / T250k / us_T250k / T500k / us_T500k | 132 |
| 149 gpu resident visibility | PASS 3/3 | v1_vs_live_T100k 0.9797, v2_vs_live_T100k 0.2272, v3_vs_live_T100k 0.1714, v4_vs_live_T100k 0.7568, whole_vs_live_T100k 0.3065, aa_pooled_ratio_T100k 0.9997 | INVALID (load samples #19, 35 over the 8 % limit (8.4-38.1 %, during stage timing)) |  | 141 |
| 149 gpu resident visibility | PASS 3/3 | v1_vs_live_T100k 0.9755, v2_vs_live_T100k 0.2273, v3_vs_live_T100k 0.1702, v4_vs_live_T100k 0.7142, whole_vs_live_T100k 0.3072, aa_pooled_ratio_T100k 1.0003 | VALID |  | 134 |
| 155 pooled mask vs whole mesh | FAIL 0/3 | 0.8506 / 0.8612 / 0.7362 | VALID | median_ratio_vs_full at T100k / T250k / T500k | 158 |
| 156 structure walk time check | FAIL 3/4 | 0 / 0 / 0 / 0 | VALID | structures_not_timed at bunny_A / bunny_B / dragon_res4_B / dragon_res3_B | 131 |
| 157 grid classifier offset bins | PASS 3/3 | pca_lambda_max 0.0024, estimate_rows_train_bins 6.48e+06, estimate_rows_export_onnx 1800, estimate_rows_guard 3600, estimate_rows_predict 3600, estimate_seconds_train_bins 190.3 | VALID |  | 150 |
| 157 grid classifier offset bins | PASS 1/1 | pca_lambda_max 0.0024, estimate_rows_train_bins 2.16e+06, estimate_rows_export_onnx 600, estimate_rows_guard 1200, estimate_rows_predict 1200, estimate_seconds_train_bins 602.4 | VALID |  | 126 |
| 159 part lod table | FAIL | 0.7267 / 0.7848 / 0.8668 | VALID | best_case_vs_distance at T100k / T250k / T500k | 161 |
| 160 gpu visibility onion cache | PASS 3/3 | v1_vs_live_T100k 0.9713, v2_vs_live_T100k 0.2268, v3_vs_live_T100k 0.1696, v4_vs_live_T100k 0.7151, whole_vs_live_T100k 0.3080, aa_pooled_ratio_T100k 1.0002 | VALID |  | 135 |
| 162 shadow caster table tuned baseline | PASS 3/3 | 0.6726 / 0.6132 / 0.5368 | VALID | median_ratio_vs_frustum_tuned at T100k / T250k / T500k | 146 |
| 163 gpu visibility jumpy camera | PASS 3/3 | 0.0014 / 0.0012 / 0.000438 | VALID | aa_abs_error at T100k / T250k / T500k | 147 |
| 164 tiled lights wide pose table | PASS 3/3 | 0.5620 / 0.5754 / 0.5798 | VALID | median_ratio_vs_binned at T100k / T250k / T500k | 164 |
| 165 configurable onion cache | PASS 3/3 | numbers unknown | INVALID (load samples #26 over the 8 % limit (8.5 %, during stage timing)) |  | 144 |
| 166 real scene harness | PASS 3/3 | 0.000727 / 0.000672 / 0.0013 | VALID | aa_abs_error at S10 / S40 / S160 | 166 |
| 167 scene visibility caches | PASS 3/3 | aa_abs_error_max 0.000603, aa_halfwidth_max 0.0025, v3_med_draw_all 0.4163, v3_med_obj_frustum 0.6086, v2_med_draw_all 0.4196, v2_med_obj_frustum 0.6401 | VALID |  | 170 |
| 168 scene stored tables | PASS 1/2 | aa_abs_error_max 0.000245, aa_halfwidth_max 0.0018, gated_arm t145, t145_med_draw_all 0.5307, t145_med_obj_frustum 0.8242, t147_med_draw_all 1.0660 | VALID |  | 183 |
| 169 scene shadow tables | PASS 3/3 | aa_abs_error_max 0.0018, aa_halfwidth_max 0.0034, S10_med_shadow_all 0.7148, S10_med_grp_frustum_tuned 0.5667, S40_med_shadow_all 0.7330, S40_med_grp_frustum_tuned 0.5802 | VALID |  | 197 |
| 171 scene visibility caches fixed | PASS 3/3 | aa_abs_error_max 0.000627, aa_halfwidth_max 0.0018, v3_med_draw_all 0.4484, v3_med_obj_frustum 0.6675, v2_med_draw_all 0.4569, v2_med_obj_frustum 0.6864 | VALID |  | 181 |
| 173 scene table gpu bins | INCOMPLETE 3/3 | 0.8968 / 0.9020 / 0.9009 | VALID | usable; oracle_vs_t145_median at S10 / S40 / S160 | 195 |
| 174 scene table gpu bins pass | PASS 3/3 | aa_abs_error_max 0.0021, aa_halfwidth_max 0.0032, gate_units_passed 3, gpu_vs_draw_all_median_S10 0.5857, gpu_vs_obj_frustum_median_S10 0.8995, gpu_vs_draw_all_median_S40 0.4252 | VALID |  | 202 |
| 175 scene combined | PASS 2/2 | aa_abs_error_max 0.000356, aa_halfwidth_max 0.000696, comb_a_med_plain 0.6998, comb_a_med_all_all 0.6065, comb_b_med_plain 0.7629, comb_b_med_all_all 0.6516 | VALID |  | 218 |
| 121 cell mask one mesh | BLOCKED | | VALID | idea 100's seed-1337 network | earlier |
| 122 occlusion pooled masks async | FAIL 0/3 | 1.6292 / 1.2885 / 1.1682 | VALID | median_ratio_vs_backface at T100k / T250k / T500k | 110 |
| 122 pooled masks async | BLOCKED | | INVALID end sample | same network | earlier |
| 124 occlusion visible part lod | FAIL 1/3 | 0.8071 / 1.0065 / 1.0948 | INVALID (load samples #42, 55, 69 over the 8 % limit (8.4-17.3 %, during stage train)) | median_ratio_vs_distance at T100k / T250k / T500k | 120 |
| 125 occlusion live cache rebuilt | PASS 3/3 | 0.8431 / 0.8708 / 0.7471 | VALID | median_ratio_vs_full at T100k / T250k / T500k | 101 |
| 127 onion inference hysteresis | INCOMPLETE | numbers unknown | VALID | degenerate envelopes, timing not run: node_100|T100k_3|1337 DEGENERATE_NEVER_REUSES | 92 |
| 129 hdc offset nonparametric | FAIL 0/2 | knn_offset_cap_holdout_eta_min_seed 0.4148, knn_offset_interleaved_pass_all_seeds 1, gbdt_offset_cap_holdout_eta_min_seed nan, gbdt_offset_interleaved_pass_all_seeds 0, const_train_cap_holdout_eta_min_seed -0.4136, const_train_interleaved_pass_all_seeds 0 | VALID |  | 127 |
| 130 view param grid classifier | FAIL 0/1 | pca_lambda_max 0.0024, val_top1_grid_classifier 0.6867, train_seconds_grid_classifier 31.9, val_top1_grid_21x25 0.3533, train_seconds_grid_21x25 26.87, onnx_size_bytes_grid_classifier 105575 | VALID |  | 83 |
| 132 bucket answer table | INCOMPLETE | numbers unknown | VALID | timed metrics missing or out of limits: idea100/T100k_1/seed1337: A/A ratio 0.98833 outside 1 +- 0.0025 | 85 |

Not yet run in the step-2 queue: 123, 124, 125 (gate declared, speeds cut, about 2.2 h), 126 (gate declared, A/A 1 %).
