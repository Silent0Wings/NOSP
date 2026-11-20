# Proposed fail classes (2026-11-20): proposals only, nothing applied

Scope: every idea whose catalog gate note says FAIL, AT REST after a fail, INCOMPLETE or INVALID and that has a run verdict, plus idea 167 (its verdict file still says PASS). Read-only: the catalog, the decisions file and the run folders were not changed. The main session applies the high-confidence rows to the catalog.

Classes: `idea` = no room even if built perfectly; `model` = the learned part was wrong or under-trained while the idea had room; `implementation` = avoidable code cost (CPU inference, read-back, per-object host work); `measurement` = the run could not decide; `gate_rule` = lost only against a rule the owner later changed (none found); `invalid` = tool fault.

## Counts by class and confidence

| class | high | medium | low | total |
|---|---:|---:|---:|---:|
| idea | 3 | 6 | 5 | 14 |
| model | 3 | 5 | 2 | 10 |
| implementation | 2 | 1 | 1 | 4 |
| measurement | 4 | 2 | 1 | 7 |
| gate_rule | 0 | 0 | 0 | 0 |
| invalid | 1 | 0 | 0 | 1 |
| total | 13 | 14 | 9 | 36 |

breakdown.json exists for 2 of 36 rows (ideas 167 and 173). failure_audit exists for 21 of 36 rows.

## Proposals

| idea | verdict | class | confidence | evidence | owner decision record |
|---|---|---|---|---|---|
| 58_classifier_wall_clock | FAIL | idea | low | 0 of 3 seeds pass; wall-clock ratio 0.994-1.005 against SAH, every CI upper above 1; no oracle arm; the gain is gone once inference is counted | owner decisions: "Idea 58: FAIL 0/3" (round 2 gate, items 1-2) |
| 41_recursive_node_wise_with_memory | FAIL | idea | low | stopped early: the measured-residual upper bound (0.9951-0.9996) does not reach 0.99; little room shown, no oracle arm | no owner line found; verdict detail (stopped early) |
| 50_leave_one_mesh_out_protocol | FAIL | model | medium | 3 of 15 held-out mesh x seed pairs pass; model/SAH 1.02-1.47 on held-out meshes: the learned part does not carry to new meshes | owner: "idea 50 measured cross-mesh ... idea 17's FAIL stands" (close) |
| 44_per_view_selection_top_k_rerank | FAIL | idea | high | pre-check: no arm reaches 0.985 of the global best even with a perfect choice (estimate charged); the limit is the method's own headroom | no owner line found; verdict detail (stopped early) |
| 45_per_view_selection_temporal_coherence | FAIL | idea | medium | stopped early: the raw selector switches on 0.245 % of held-out frames (limit 5 %), so there is nothing for hysteresis to fix | no owner line found; verdict detail (stopped early) |
| 55_speed_quality_pareto_policy | FAIL | idea | medium | 0 of 3 budgets pass (limit 0.985 against the best single structure); policy/SAH 0.89-0.94; owner notes a train-best baseline gives about 0.92 on the cap | owner: "Idea 55: the FAIL stands" (item 13) |
| 95_occlusion_mesh_size_tiers | INCOMPLETE | measurement | medium | BLOCKED: a tier has fewer than 3 merged meshes kept (T250k 2 of 3, T500k 2 of 3); the run could not decide | owner: "Result: idea 95 BLOCKED" (item 4, 2026-11-12/13) |
| 99_occlusion_live_onion_cache | FAIL | implementation | high | 0 of 3 tiers; the pooled CPU cache work plus live network GPU draw is 17.0-17.5 times the full GPU draw; the lost cost is avoidable CPU and read-back work; the owner moved the idea into variant 125 | owner: "Result, idea 99 (2026-11-13)" (item 4), "re-time (2026-11-14)" (item 13), follow-up variant 125 (item 18) |
| 102_occlusion_node_lod | FAIL | model | medium | 0 of 3 tiers; learned levels equal the fitted distance rule (ratio 1.0000 at T100k and T500k): the network makes no choice on most views; a tie cannot pass the strict below-1 rule | owner: "Result, idea 102 (2026-11-13)" (item 7) and its re-audit note |
| 103_occlusion_ray_subtree_skip | INCOMPLETE | model | high | BLOCKED by the network-must-decide guard: idea 100's seed-1337 network removes nothing on T100k_1; the child cannot decide because its parent network is degenerate | owner: "Result, idea 103 (2026-11-13): BLOCKED" (item 8) |
| 104_occlusion_draw_order | FAIL | idea | high | learned order against front-to-back 1.0001-1.0005 with the CI crossing 1 on every tier; the plan names 104 as a vertex-bound draw where order cannot matter | owner: "Result, idea 104 (2026-11-13)" (item 9); plan_failure_breakdown_standard.md section 1 |
| 105_occlusion_streaming_prefetch | INCOMPLETE | measurement | medium | pooled A/A control failed (T250k median 1.0051, half-width 0.463 %; T100k and T500k also failed); the learned order is 1-5 % slower on every tier; the run could not decide cleanly | owner: "Result, idea 105 (2026-11-13): BLOCKED" (item 10) and the reading note |
| 109_shadow_caster_culling | FAIL | implementation | medium | 0 of 3 tiers; T100k ratio 1.3346 against light-frustum culling; owner audit calls the cause a harness design omission (training data second) and drops it as a runtime win; a summary crash was fixed; this maps the avoidable code to implementation, the main session may choose invalid | owner: "Audit of idea 109's FAIL 0/3" (item 109, 2026-11-17) |
| 112_state_sort_order | FAIL | idea | medium | 13-36 % slower than the state sort; the plan says this order family triples the state runs, so it cannot win by construction | owner: "Result, idea 112 (2026-11-15): FAIL" (item 35); plan_failure_breakdown_standard.md section 1 |
| 113_mip_residency_prefetch | INCOMPLETE | measurement | high | degenerate test: T100k_3's byte budget holds every mip the scored views need, so no arm has a choice; the run could not decide | owner: "Result, idea 113 (2026-11-15): BLOCKED" (item 42) |
| 114_pick_ray_first_node | INCOMPLETE | model | medium | BLOCKED: idea 100's degenerate network (through idea 103) stops it at the hints stage; the later run on idea 136's networks failed the A/A control at T500k (median 1.0011, half-width 0.526 %) | owner: "Result, idea 114 (2026-11-15)" (item 43) and "on idea 136's networks (2026-11-16)" (item 58) |
| 115_gameplay_ray_skip | INCOMPLETE | model | high | degenerate: idea 103's seed-1337 network gives the same removal on every view; stopped before timing | owner: "Result, idea 115 (2026-11-15)" (item 44) and "(2026-11-16)" (item 77) |
| 116_broadphase_pair_pruning | FAIL | implementation | low | learned / sort-and-sweep CPU is 57-72 % slower; the loss is most likely CPU inference that replaces a cheap sort; not measured per phase | owner: "Result, idea 116 (2026-11-15): FAIL" (item 45) |
| 117_proximity_query_radius | INCOMPLETE | model | high | BLOCKED: the learned network keeps everything on 18 of 27 mesh-seed pairs; no decision to test | owner: "Result, idea 117 (2026-11-15): BLOCKED, the network keeps everything" (item 46) |
| 118_refit_or_rebuild | INCOMPLETE | measurement | high | pooled A/A control failed at T100k (median 1.0041, half-width 0.537 %) after a 150-round re-run; the run could not decide | owner: "Result, idea 118 (2026-11-15): BLOCKED, the A/A control at T100k" (item 48) |
| 120_frustum_early_stop | FAIL | model | low | 1 of 3 tiers: learned walk against exact early stop 0.9221 at T100k, but 1.0129 at T250k and 0.9848 (CI upper 1.0077) at T500k; the win shrinks with mesh size | owner: "Result, idea 120 (2026-11-15): FAIL 1/3" (item 50) |
| 121_occlusion_cell_mask_one_mesh | FAIL | idea | low | 0 of 3 tiers: 1.09-1.18 times the back-face draw; the cell mask costs more than the draw it could save; the earlier network-must-decide block is a separate, parent-side fault | owner: "Result, idea 121 (2026-11-17): FAIL 0/3" (item 98) |
| 122_occlusion_pooled_masks_async | FAIL | implementation | high | 0 of 3 tiers: 1.17-1.63 times the back-face draw; the plan (section 1) names 122 as ranges rebuilt every frame and a mutex hand-over inside the timed decision: avoidable host work | owner: "Result, idea 122 (2026-11-17): FAIL 0/3" (item 110); plan_failure_breakdown_standard.md section 1 |
| 124_occlusion_visible_part_lod | FAIL | model | medium | 1 of 3 tiers: 0.8071 at T100k passes, 1.0065 at T250k and 1.0948 at T500k fail; the owner's read-only audit gives cause training_data and says to reiterate only the training | owner: "Reading, idea 124 (2026-11-18)" (item 121) |
| 127_onion_inference_hysteresis | INCOMPLETE | idea | medium | degenerate envelopes: the cell answers never reuse (DEGENERATE_NEVER_REUSES); the owner's audit gives cause no_headroom and decision DROP; the automatic first guess (training_data) is wrong | owner: "Audit of idea 127's INCOMPLETE (2026-11-17)" (item 93) |
| 129_hdc_offset_nonparametric | FAIL | idea | medium | 0 of 2 arms pass (kNN cap-holdout eta minimum 0.4148 against the 0.514 limit); rested for the whole family, with at most 0.34 % to gain in structure selection (idea 156) | owner: "Result, idea 129 (2026-11-18): FAIL 0/2" (item 127) and "AT REST 2026-11-18" (item 138) |
| 130_view_param_grid_classifier | FAIL | model | medium | gated grid classifier 1.0019 against AA (fails by 0.19 %), 0.9718 against PCA; inference is solved (2.37 us); the agent audit says reiterate, cause training_data (the offset head) | owner: "Agent audit, idea 130 (2026-11-17): REITERATE (training_data)" (item 84) |
| 132_bucket_answer_table | INCOMPLETE | measurement | high | timed metrics out of limits: A/A ratios 0.988-1.005 outside 1 +- 0.25 %, and timing-input, mask-timing and mask-CI gaps; the run could not decide | owner: "Result, idea 132 (2026-11-17): INCOMPLETE" (item 85) |
| 141_selection_calibrated_fallback | FAIL | idea | low | 4 of 6 seed x split pass; the owner's audit: DROP unless counted work is the target | owner: "Result, idea 141 (2026-11-17): FAIL 4/6" (item 78) and the DROP rule (item 80) |
| 144_structure_kmeans_density | FAIL | model | low | 1 of 3 meshes pass; the audit says reiterate with a tighter abstain rule (the learned decision rule is the failing part) | owner: "Result, idea 144 (2026-11-17): FAIL 1/3" (item 79) and item 80 |
| 148_tiled_lights_binned_baseline | INCOMPLETE | idea | low | BLOCKED: the table serves 32-34 % of held-out views against the 50 % the gate needs; low coverage is a property of the method | owner: "Result, idea 148 (2026-11-18): INCOMPLETE, BLOCKED" (item 132) |
| 155_pooled_mask_vs_whole_mesh | FAIL | idea | medium | 0 of 3 tiers: 14.9-26.4 % faster than the whole mesh but 3.3-8.6 times slower than winner 125's fixed mask; the pooled mask loses to the fixed mask it reads | owner: "Reading of idea 155's full run (item 158)" (item 160); "AT REST 2026-11-19 ... record as is" |
| 156_structure_walk_time_check | FAIL | measurement | high | measurement gate, not model-scored: 3 of 4 pass; the one failing unit fails its own A/A control; the fault is in the measurement | owner: "Result, idea 156 (2026-11-18): FAIL 3/4" (item 131) and item 133 |
| 159_part_lod_table | FAIL | idea | high | stopped early: even the best possible labels leave 25 / 55 / 47 % of held-out views under the 40 dB floor (limit 10 %); the GPU pass (3.3 us) costs more than the 2 us the table saves | owner: "AT REST 2026-11-19: Rest the level-of-detail line" (items 161-163) |
| 167_scene_visibility_caches | PASS-INVALID | invalid | high | tool fault: the cull pass read another mesh's part table for every object (a buffer never bound per object); the PASS is not a result, the verdict file still says PASS | owner: "IDEA 167's PASS IS INVALID" (item 176); corrected tool is idea 171 |
| 173_scene_table_gpu_bins | INCOMPLETE | measurement | low | measurement-only gate: the control is usable and the oracle is about 10 % faster than t145 (median 0.897-0.902); the INCOMPLETE is the gate's design, not a failed method | owner: "Result, idea 173 (2026-11-19): INCOMPLETE 3/3" (item 195) |

## Not proposed

- PASS verdicts with an INVALID or INCOMPLETE note in the catalog: 135, 136, 149, 157, 165. Their verdicts stand; only the hardware record was affected.
- Not run, or AT REST by count or pre-check with nothing timed: 107, 110, 126, 131, 133, 143, 150, 153, 154, 158, 161, 176. No failed run to classify.
- 77, 80, 83: PASS verdicts; their INCOMPLETE words are gate rules for a quiet machine, not outcomes.

## Notes

- Confidence is high only where the record names the cause or an oracle shows no room. Most automatic first guesses in `failure_audit.md` read `other` or `none`, so they were not used as evidence.
- The TSV holds the same rows with the breakdown and audit columns: `.ignore/audit/fail_class_proposals_2026-11-20.tsv`.
- No row is `gate_rule`: no owner rule changed after a fail in the records read.
