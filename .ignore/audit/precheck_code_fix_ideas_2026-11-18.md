# Pre-check: code-overhead fixes (topic 4), 2026-11-18

Read-only. Nothing was run. Numbers come from the stored outputs in `playground/_output/<idea>/` (verdict.json, summary files, scores.json). The fairness audit `.ignore/audit/fairness_implementation_audit_2026-11-13.md` gives the "suspected overhead" lines. Scratch helper: `.ignore/audit/scratch_precheck_code_fix_ideas/dump.py`.

Rule applied (owner, topic 4): room above about 2 % of whole frame time (or the cost model's total) against the strongest baseline means a new variant. Under 2 % means close. Room is the most any removal of the suspected overhead could gain, bounded by a stored oracle where one exists.

## Part 1. The 8 named ideas

### 13 algorithm_depth (FAIL, stopped at Gate D)
- Measured: whole-view collection, bunny, 6144 poses, 6 radius levels x 1024 cells each, 11 pair slots. Cost model `cn + co x visible` (counted, not timed). Two workloads: W_ray and W_cull.
- Failed by: Gate D said fixed per-algorithm rungs suffice. W_ray: 0 of 6 levels reach 1 %. W_cull: 1 of 6 reach 1 %, pooled 1.06 %.
- Suspected overhead: ladders saturate (d12 is the deepest tree at leaf 8, so lower rungs are truncations); W_cull floor from no fully-inside shortcut (audit line 36).
- Room: pair oracle vs best fixed rungs, pooled W_cull 1.058 % (`gate_d_summary.md`). W_ray 0.000 %. Best single level 6.35 % (radius 0.4 only). Removing the shortcut lowers both arms, so the net effect is not stored.
- Verdict: room 1.1 % (pooled). Close. Unknown: the effect of a fully-inside shortcut on both arms (one counted re-run of the audit would settle it).

### 16 view_conditioned_parameter_predictor (FAIL 0/1)
- Measured: bunny, 600 test views, cost model (`nosp_pred_eval`), 21 snapped normals. Inference 28 us.
- Failed by: NOSP / AA-SAH = 1.016 (gate <= 1.00). NOSP / PCA = 0.9855 (passes).
- Suspected overhead: loss mismatch. Training is label imitation, not expected cost (audit line 51). Audit estimate: about 1.6 % at stake.
- Room: stored exhaustive oracle (24 normals x offsets, README:54) costs 54003 vs AA-SAH 54627, so it beats AA-SAH by 1.14 %. A perfect choice bounds the gain at 1.1 %. Net room against AA-SAH: 1.1 %.
- Verdict: room 1.1 %. Close. One mesh only, 600 views.

### 39 recursive_node_wise_adaptive_depth (FAIL at pre-check)
- Measured: bunny, oracle stop policy at node caps 7 and 15, cost model (node count at equal total).
- Failed by: oracle stop gain 0.566 % (cap 15), 0.382 % (cap 7). Bar 2 %.
- Suspected overhead: SAH completion below every predicted node (README:319). Owner note (README:36): SAH completion caps the oracle at 1.94 % below SAH.
- Room: the owner note gives a ceiling of 1.94 % below SAH with the overhead removed. Not re-measured in stored data. Measured room is 0.57 %.
- Verdict: room at most 1.9 %, under 2 %. Close. A cheap re-count (the pre-check oracle with SAH completion removed) would confirm the ceiling.

### 40 per_view_selection_with_knn_fallback (FAIL 0/6)
- Measured: bunny sidecar, 6000 poses, 3 seeds, 2 splits (interleaved, cap_holdout), plus 4 other meshes (reported only).
- Failed by: policy / global best = 1.00000 on interleaved (policy fell to the default), 1.164 on cap_holdout. Gate needs <= 0.985 on every seed and split.
- Suspected overhead: tiers infeasible on 11 of 12 fits (fit rule precision 0.97 at CP 0.95). Default entrant picked on train views is 16 % worse than global best on cap_holdout.
- Room: interleaved selector alone = 0.9436 of global best, so 5.6 % (oracle 5.7 %). On cap_holdout the oracle is 0.99997 of global best (no room), and the selector is 1.000-1.007.
- Verdict: room 0 % on the gated held-out split (cap_holdout). Close. The 5.6 % interleaved gain cannot pass the gate, which needs every split.

### 55 speed_quality_pareto_policy (FAIL 0/3 budgets)
- Measured: bunny sidecar, 3 budgets (0.1x, 1x, 10x trace), 3 residencies (1, 200, 3600 frames), 3 seeds, 2 splits. Time = trace plus amortised build, from C++ timing (hardware run VALID).
- Failed by: worst ratio policy / best single = 1.00045, on cap_holdout at residency 3600.
- Suspected overhead: cost exchange rate lambda (audit line 80) and the hindsight nested baseline (audit line 169).
- Room: on cap_holdout, oracle / best single = 0.99993 (tinybvh). Room 0.007 %. The train-best pick is 16 % worse (1.163). Interleaved already passes (0.94).
- Verdict: room 0 % on the failing split. Close. One mesh only (bunny).

### 78 root_bvh_wider_meshes (FAIL 20/25)
- Measured: 25 meshes (24 Objaverse plus one generated), cap_holdout directions, timed tinybvh BVH8 pick vs SAH (`gate_summary.md`).
- Failed by: 5 meshes, all narrow. lowpoly_100ca (vs best fixed 1.0024), lowpoly_08f (1.0011), thin_de (1.0013), uneven_detail (rejected 100 % of picks, ratio vs best fixed 1.000), interior_645 (1.0029).
- Suspected overhead: picker rejection rule and kNN fallback (audit line 253); best fixed plane chosen with hindsight.
- Room: the stored oracle over SAH trees, against the constant SAH tree, is 1.96 % (lowpoly_100ca), 0.56 % (lowpoly_08f), 1.12 % (thin_de), 0.22 % (uneven), 3.68 % (interior_645). Median over all 25 meshes about 2.1 %. The stored oracle is against the constant SAH arm, not against the best fixed arm, so the room over the gate's own baseline is not stored.
- Verdict: cannot tell from stored data. Ceiling about 2 % (borderline). One cheap read-only step would settle it: compute the oracle over SAH trees against the best fixed arm from `04_score` data.

### 82 root_bvh_time_robust (FAIL 17/20)
- Measured: 4 meshes x 3 arm-order seeds, plus 32, 64 and 128 rays. Timed traversal, cap_holdout directions.
- Failed by: 3 configurations, all at 32 rays on single objects. bunny ratio vs SAH 0.9989 (CI upper 1.0022), dragon_res3 1.000 (CI 1.0035), dragon_res4 0.9968 (CI 1.0005).
- Suspected overhead: one-twin arm order replays the SAH tree twice (audit line 269). Idea 84 measured this at 1.8-2.8 % against a 2 % margin.
- Room: idea 84 (symmetric two-copy design) already gives bunny 0.979 (2.1 % vs SAH), dragon_res4 0.972 (2.8 %), dragon_res3 0.981 (2.0 %). Gate PASS 3/3 (`84/full/verdict.json`).
- Verdict: room 2.0-2.8 % on three meshes, at the bar. The fix is already done as idea 84, which passed. Close 82 as superseded by 84. Only a wider test of 84's design remains (line `multi-mesh-rerun-84`, keep C). Any variant must use the 9 merged meshes at three sizes.

### 90 root_split_wide_tree (INCOMPLETE, A/A BLOCKED)
- Measured: 9 meshes of idea 72, 64 rays, 216 views, cap_holdout, BVH8 timed (scores.json).
- Failed by: split8 / plain8 = 1.06 to 1.66 on all 9 (gate needs < 1 on 8 of 9). Also the A/A control failed on two meshes (elongated, dragon_res3). Hardware run: PREFLIGHT_FAILED and LOAD_INVALID records.
- Suspected overhead: second `Intersect` on every ray with no ray-plane early-out (x90_tinybvh.cpp:172-173). Audit: on elongated view 204, the 12 ns gap equals one extra BVH8 call; 79 % of rays miss.
- Room: removing the whole second call (about 29 % of split8 time on that view, from the audit's ns figures) moves elongated from 1.66 to about 1.19, still above 1. Crytek (1.057) would need about 5 % removed. Best case is parity with plain8, not a win.
- Verdict: room under 2 % on most meshes (0 to 3 % on at most one or two). Close. A counted measurement of second-call share on the stored `02_picks` would settle it.

## Part 2. The 26 remaining `impl-maybes` ideas (brief)

(Dropped with the six: 14, 41, 42, 58, 65, 66.)

- 02 view_depth_shift: G1 headroom -2.24 %. Oracle has no room. Close.
- 03 camera_frame_split_family: headroom -0.81 %. Close.
- 05 pca_split_family: headroom -2.05 %. Close.
- 06 multi_level_mixed_family_labels: 0/6; model 1.02 vs interleaved, 1.05 vs cap_holdout; best fixed tree is cheaper. Close.
- 10 partitioner_gradient_whole_view: pooled net gain W_cull 0.84 %, W_ray 0. Close.
- 11 partitioner_gradient_mesh_chunks: pooled net gain 0.83 % (k2 W_cull). Close.
- 17 cross_mesh_generalization: LOMO cost ratio 1.19. A generalisation failure, not overhead. Close.
- 25 partitioner_gradient_frustum_cells_exact_depth: 0/24, no config clears 1 %. Close.
- 26 path_segment_swap_scheduler: gain vs whole-path tree 1.72 % at lambda 0 only; Gate 1 fails at the headline lambda. Close (under 2 %).
- 27 svm_curved_occlusion_split: bunny fails the 10 pp curve-vs-plane bar; nothing to learn over a plane. Close.
- 28 knn_warm_start_split_search: fixed part 22 ms gives 3.45x vs 4x. Removing it clears only the speed criterion; evaluated fraction (0.23 vs 0.15) and non-flat pass (0.91 vs 0.95) fail independently. Close.
- 29 knn_confidence_gate: minimum coverage gain 0.0 pp. Close.
- 32 onion_knn_prototype_solver: path-skip gain -80 pp. Close.
- 34 directional_scene_buckets: Gate 0 gain 1.05 % < 5 %. Close.
- 36 onion_kmedoids_prototype_solver: path-skip gain -80 pp. Close.
- 37 per_instance_view_bucket: ceiling gain -0.67 %. Close.
- 44 per_view_selection_top_k_rerank: cap_holdout, no arm reaches 0.985 even with a perfect choice. Close.
- 49 mesh_embedding_conditioning: conditioned arm is 23.6 % worse than no-descriptor; seed spread 21.5 %. Close.
- 50 leave_one_mesh_out_protocol: 3/15 pass; seed spread larger than the 3 % room on bunny seed 1337. Close.
- 54 uncertainty_ensemble_vote: vs members 0.993 (0.7 % room); vs SAH 1.014 (loses). Close.
- 57 bucket_table_vs_sah: bucket vs SAH 0.7-1.7 %. Close.
- 63 hdc_3bands_fresh_seeds: verdict key metric audit oracle over constant 3.35 %. Above the bar on paper. But the hdc series was closed as interleaved-only (todo.md:611-613) and sibling 21 was DROP (owner item 117). Flag to owner; not built.
- 77 root_bvh_timing: PASS 4/4. Nothing lost. Close.
- 86 wide_bvh_cpu: PASS 9/9. Nothing lost. Close.
- 88 scene_type_pooled_control: category statistic 0.95 (architecture, CI 1.002), 0.98 (interior, CI 1.008), 1.012 (clutter). Gap about 1 %. Close.
- 92 gpu_draw_batched: A/A BLOCKED; ratio vs backface 0.998-0.999. Superseded by idea 93 (PASS at N = 512). Close.

## Part 3. Summary table

| idea | failed by | suspected overhead | room in % | verdict |
|---|---|---|---:|---|
| 13 | W_cull pooled 1.06 % < 2 %; W_ray 0 | ladder saturation; no fully-inside shortcut | 1.1 | close |
| 16 | NOSP/AA 1.016 vs 1.00 | loss mismatch (imitation, not cost) | 1.1 | close |
| 39 | oracle stop 0.57 % vs 2 % | SAH completion below nodes | <= 1.9 (owner note) | close |
| 40 | cap_holdout 1.16 vs 0.985 | tier fit infeasible, default fallback | 0 (gated split) | close |
| 55 | cap_holdout 1.00045 vs 0.985 | rate lambda, nested baseline | 0.007 | close |
| 78 | 5 meshes lose by 0.1-0.3 % | picker rejection, fallback | ~2 (ceiling vs const SAH) | cannot tell: check vs best fixed |
| 82 | 3 configs at 32 rays, CI > 1 | one-twin arm order | 2.0-2.8 (84 PASS) | close as superseded by 84 |
| 90 | split8/plain8 1.06-1.66 | second Intersect, no early-out | ~0-3 | close |
| 02, 03, 05 | headroom negative | none | 0 | close |
| 06, 17, 49, 50 | model or generalisation | not overhead | 0-3 | close |
| 10, 11 | pooled net 0.8 % | none | 0.8 | close |
| 25, 27, 29, 32, 36, 37, 44 | no room / negative gain | none | 0 | close |
| 26 | 1.72 % at lambda 0 only | none | 1.7 | close |
| 28, 34, 54, 57, 88 | gaps 0.7-1.2 % | none | <= 1.2 | close |
| 63 | oracle 3.35 % over constant | series closed by owner | 3.3 (oracle) | flag to owner |
| 77, 86 | PASS | none | 0 | close |
| 92 | A/A BLOCKED | superseded by 93 | 0.2 | close |

## Part 4. Ranked variants worth building

Only ideas 63, 78 and 82 reach the 2 % bar on paper (82 at 2.0-2.8 % on three meshes, already fixed by 84). None is clean, so the owner decides.

1. Idea 63 (flag, owner decision): oracle 3.35 % over constant. The hdc series is closed as interleaved-only, so reopening it is an owner call.
2. Idea 78 (cannot tell yet): a picker variant with the rejection rule removed, against the best fixed arm. First a read-only oracle check against the best fixed arm (ceiling about 2 %). The new folder would need the 9 merged meshes at three sizes, the standard gate, and GPU-free inference where the answer is used.
3. Idea 82 (borderline, not a new method): idea 84's symmetric design on the 9 merged meshes. Room 2.0-2.8 % on three meshes. This is the existing `multi-mesh-rerun-84` line, not a new idea.

Nothing else reaches 2 %. Close the remaining entries of the 34 checked. Idea 91 closes (idea 94 answered it).

## Notes
- No flow, timed run, training or git change was made.
- Ideas 90 and 92 stored A/A controls failed, so their numbers are lower-confidence.
- Ideas 13, 39 and 40 use stored cost-model numbers, not wall time.
