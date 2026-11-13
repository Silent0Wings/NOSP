# Fairness and implementation audit (2026-11-13)

Read-only, 14 fable auditors over ideas 01-98. A: decided on too few meshes (UNFAIR-NARROW). B: failed from code overhead or a wrong implementation rather than the idea (IMPL-OVERHEAD, MAYBE).

---

**01 axis_split_model1** — A: one mesh (bunny, 4968 tris), 6000 views = 1000 dirs x 6 shells (`verdict.json` dataset `bunny_v1000_r64_...`). Sweeping FAIL on one mesh; oracle headroom is only 1.23 % and 52.7 % of held-out views have < 1 % headroom (`07_summary/m2_gate_summary.md`), so the gate is decided on near-tie labels of one mesh. UNFAIR-NARROW. Rerun on idea 72's 9-mesh panel (M2 per mesh). B: training is torch/numpy off the timed path; cost is a C++ traced metric (`nosp_eval`), not wall-clock. Model costRatio 1.007 vs best constant 1.0003: a label-ceiling problem (kNN hits the same 0.74 axis accuracy), not code. NONE.

**02 view_depth_shift** — A: bunny only, 6000 views, stopped at G1 (−2.24 %). UNFAIR-NARROW (a camera-facing plane should matter most on elongated/high-depth meshes; idea 07's `elongated_diagonal`, `high_depth_complexity` and idea 72's panel exist). B: 77.8 % of the 64 stations are one-sided and scored +inf (`03_audit/view_depth_audit.md`), so only ~14 usable stations per view; and an oriented child is bounded by the tight AABB of its triangles with no clipping (`SplitConstrainedBuilder.hpp:363-364`), so both children of an oblique plane overlap and rays visit both. That penalty is structural to the evaluator, not to the idea. MAYBE.

**03 camera_frame** — A: bunny only, 6000 views, G1 −0.81 %. UNFAIR-NARROW; same rerun set. B: same overlapping-AABB child penalty plus approximate near-first ordering by the dominant axis (`SplitConstrainedBuilder.hpp:230-251`). The family oracle landing *below* SAH on 5 of 6 shells while the camera axes contain near-axis planes points at the evaluator. MAYBE.

**04 free_oriented** — A: bunny only; FAIL by 0.031 points (0.969 vs 1.0 %, pooled 1.215 % passes). UNFAIR-NARROW. B: a 21-normal family that contains the 3 world axes scores lower than the 3-axis family (0.969 vs 1.231 %), which is impossible for a true superset; the README pins the cause: the sweep families take t over the triangle-centroid range while family 0 uses the vertex AABB, so `d` differs on all 75 axis pairs (V3 false), and ordering is approximate (mean 1 % of rays far-first, max 71 %, 225/6000 views > 5 %, `03_audit/free_oriented_audit.md`). Either fix exceeds the 0.031-point margin. IMPL-OVERHEAD.

**05 pca** — A: bunny only; G1 −2.05 %. UNFAIR-NARROW (PCA needs anisotropic meshes). B: same oblique-plane AABB-overlap and ordering penalty; PCA axes 0.1751 stable. MAYBE.

**06 multi_level_mixed** — A: bunny only, 1000 fixed-radius views (one shell), 600-900 training views per split. The one-shot 7-slot MLP (hidden 256, `model.py:129`) is costlier than the per-view label root alone (1.020 vs 0.993). UNFAIR-NARROW. B: labeling 7957 s is off the gate path; the G2 failure is a model-capacity/data-size problem on 1000 samples (an implementation choice, not big-O). Also `02_audit/hierarchical_mixed_family_audit.md` is a stale fake-era file beside the real `03_audit`. MAYBE.

**07 asymmetric_split_depth** — A: 3 meshes (bunny + 2 synthetic contrasts), 6 shells x 256 dirs; gains 0.69/0.89/0.15 % vs 1 % gate. Borderline but not one-mesh; add idea 98's real model and idea 72's panel to confirm. B: C++ sweep, build-time +0.65-1.4 %; equal-budget rows in mode A exist only where a symmetric total matches (`REPORT.md` "-" cells), so some asymmetric settings are never compared. NONE.

UNFAIR-NARROW: 01, 02, 03, 04, 05, 06
IMPL-OVERHEAD: 04 (MAYBE: 02, 03, 05, 06)

---

**08 depth_and_plane_predictor** — FAIL, Stanford Bunny only, 6000 views (1000 dir × 6 shells, `run_flow.py:355-358`). Plan §7 says "results stated per mesh", yet one mesh decides NOTHING TO LEARN. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel. Impl: audit is a pure count oracle (`DepthPlaneLabeler.cpp:234-266`), no timing; "best fixed depth" baseline also gets per-view greedy planes, so the 0.318 % gap isolates depth choice. NONE.

**09 recursive_node_wise_predictor** — PASS 3 seeds, bunny only, 240 views (<256 min, integrity REVIEW). Sweeping PASS on 1 mesh: UNFAIR-NARROW; rerun on 72's panel or 78/85/89 Objaverse set. Impl: the unmet latency sub-task (p99 988.9 µs vs 200 µs budget) comes from 4 separate ORT `Run()` calls per prediction (`RecursivePredictor.cpp:1017,1086,1116`) although the README promises an unrolled static graph; ORT per-Run overhead (~100-200 µs ×4) is the whole margin, and the README blames "machine load". IMPL-OVERHEAD for that sub-task (gate itself unaffected).

**10 whole_view** — FAIL, bunny, 6144 poses. UNFAIR-NARROW (1 mesh, FAIL). Impl: `CountedFrustumQuery.hpp:17` has no fully-inside shortcut (plan §177 "v1 rule"), so every tree costs ≥ cn+co×visible; at far shells all structures tie (flat share 0.90, pooled W_cull 0.84 % vs best level 5.0 %). A standard shortcut would separate structures on 4 of 6 levels; margin to 1 % is 0.16 %. MAYBE.

**11 mesh_chunks** — FAIL 2/6, bunny, only 384 poses × 32² rays (`run_flow.py:230`), 16× less than siblings. UNFAIR-NARROW. Impl: same cull kernel as 10; gross≈net so chunk-box overhead is not the cause. MAYBE (shared cull rule).

**12 frustum_cells** — FAIL 0/24, bunny, 6144 poses. UNFAIR-NARROW on mesh only; but margins (−14 %, −77 % pooled, gross also negative) are far beyond any kernel fix. Restart booking at `PartitionerGradientLabeler.cpp:396-406` refunds one root test per segment, which is generous, not punitive. NONE.

**13 algorithm_depth** — FAIL, bunny, 6144 poses. UNFAIR-NARROW. Impl: ladders saturate (`gate_d_summary.md:12,58`; README:95): d12 is already the deepest tree at leaf 8, so lower rungs are truncations and W_ray oracle = best fixed exactly (0.000 %). The depth question was never actually posed. W_cull floor cn+co×visible again stems from the missing fully-inside shortcut; pooled 1.058 % with 1/6 levels, 2 needed. IMPL-OVERHEAD.

**14 per_view_structure_selection** — PASS (coverage gate), bunny, 6000 poses; VDI 0.40 is a finding only. Grid entrant uses a counted DDA with mailbox (`GridDdaTraversal.cpp:96`), tree entrants a common kernel ("not native traversal", report rows 1,7), so rtree/bvh-index costs are not their native cost. Single mesh: UNFAIR-NARROW for the finding. Impl: MAYBE (non-native kernels inflate some entrants' costs).

UNFAIR-NARROW: 08, 09, 10, 11, 12, 13, 14
IMPL-OVERHEAD: 09 (latency sub-task), 13 (MAYBE: 10, 11, 14)

---

**15_model2_learned_lut** (FAIL, probe)
A. Bunny only, `views=40` (run_flow.py:383): the LUT is trained on 40 poses and probed on 40 anchors x 9 shells. Bunny root headroom is ~1.5 % (probe.md oracle C/SAH 0.985), so pooled eta > 0 on every shell asks the LUT to beat SAH inside noise. UNFAIR-NARROW. Rerun on the hdc dataset (3.3 % headroom, already cached) and idea 72's 9-mesh panel, >= 200 anchors.
B. Probe fails on cost, not time; nothing in the timed path decides it. Latency (passing) is onnxruntime batch-1 via Python binding (model2_learned_lut.py:640-652), ~10 us of the 15 us is binding overhead; 3/5 runs exceed budget. NONE for the verdict.

**16_view_conditioned_parameter_predictor** (FAIL, 1.016 vs <= 1.00)
A. Bunny only, 1 seed, 600 held-out views. The exhaustive family-3 oracle itself is only 0.9886 x SAH, so the entire learnable margin is 1.1 %. UNFAIR-NARROW. Rerun on idea 72's 9 meshes with `--families free_oriented`, 3 seeds.
B. Training is pure label imitation (oriented_bunny.py:229-239: sign-symmetric normal loss + SmoothL1 on bestT, no cost term) while the baselines are cost-scored; snapped-normal accuracy 62 %. The expected-cost loss used by Model 1 exists in the repo and would plausibly close 1.6 %. IMPL-OVERHEAD (loss mismatch, not big-O).

**17_cross_mesh_generalization** (FAIL, mean eta -13.8)
A. 5 meshes but 80 views each (run_flow.py:304), rays=32, 20 epochs; four are procedural meshes of 192-768 triangles. Training set per fold = 320 rows. The gate statistic is per-view mean eta, which hdc blows up to -44 (lomo_summary). Pooled eta is also negative, so the verdict holds. Narrow by data size rather than mesh count: rerun with 1000 views per mesh (hdc cache exists) plus idea 78/85/89 Objaverse sets.
B. Hard CE + SmoothL1 on bestT (cross_mesh_model.py:240-243), no cost-aware loss, no validation/early stopping, no feature normalisation of the 14D input, offset snapped to a 51-step grid at eval (line 297). Each is cheap to fix. MAYBE.

**18_axis_split_model1_hdc** (FAIL 3/6; cap_holdout)
A. One mesh, high_depth_complexity, 192 triangles; 6000 records. cap_holdout test is 900 views. Oracle gain only 3.3 %, and on cap_holdout the best constant (0.857) already beats the model (0.92-0.998). UNFAIR-NARROW for the "largest opportunity" claim. Rerun on idea 72's 9-mesh panel and idea 98's real model.
B. Training is tools/training train_model1 (C++ scoring, no timing). The cap_holdout config stops on val_expected_cost_ratio with val drawn from the training hemisphere, so extrapolation is unmonitored; interleaved axis label is constant (knn_baseline.md: majority axis = 100 %), so only the offset head matters. NONE on complexity; the failure is extrapolation.

**19 / 20 / 21_axis_split_model1_hdc_{lowfreq,4bands,3bands_8seeds}** (FAIL 2/3, 1/3, 7/8)
A. Same single 192-triangle mesh, same dataset, gate on every seed. Idea 21's single failing seed (1337: interleaved 0.846 vs 0.85) is a 0.004 miss; 7/8 seeds clear both. All three UNFAIR-NARROW on mesh; idea 21 is also an every-seed gate on a 0.4 % margin. Rerun 3-band config on idea 72's 9 meshes, 3 seeds each, pooled gate.
B. Same code path as 18; no timed loops. NONE.

UNFAIR-NARROW: 15, 16, 17, 18, 19, 20, 21
IMPL-OVERHEAD: 16 (MAYBE: 17)

---

**22 / 23 / 24 (Model 1 axis split, hdc, 4 bands 8 seeds / 3 bands confirm / 3-band ensembles)**
A. One synthetic scene only: `hdc_v1000_r64_seed1337` (6000 records, 600 test). Headroom audit `_output/22_.../full/02_audit/headroom_audit.md:17,31`: oracle beats the best constant cell by 3.35 % and the axis label is constant (constant majority axis = 1.0000 accuracy, `08_knn_baseline/knn_baseline.md`). The whole family is decided on a 3 % margin where cap_holdout per-seed eta swings 0.3 and the 23/24 PASSes did not reproduce (ideas 63, 64). UNFAIR-NARROW for all three. Rerun: idea 72's 9-mesh panel plus idea 98's real model, with the same both-splits gate, requiring oracle-vs-constant headroom >= 5 % per mesh before a seed counts.
B. No timed path; training/eval are in `tools/training`. NONE.

**25 (frustum cells, exact depth)**
A. Bunny only, 6144 poses, bucket of 6 slots (`README.md` "Parameters"). All 24 rows negative; the gross gain (overhead removed) is also negative on every row (`04_gate1_decision/gate1_summary.md:11-24`, best −7.6 %). A single-mesh FAIL, but the margin is so large it is unlikely to flip; still flag UNFAIR-NARROW (weak): rerun on idea 72's 9 meshes, 2-3 configurations only (T2_S2, T4_S2).
B. Each cell query restarts at every slot's root and re-walks the upper tree (`src/spatial/PartitionerGradientLabeler.cpp:403-409, 451-463`; 20-63 M ray restarts per configuration). A shared upper-tree traversal that branches per cell would remove the booked overhead, which is the net−gross gap (6-18 pp), yet gross is still −7.6 % at best. IMPL-OVERHEAD: MAYBE (cost model counts tests; a fused traversal could narrow but not plausibly cross +1 %).

**26 (path-segment swap scheduler)**
A. One mesh (bunny), one path (great_circle, 720 frames, N = 64, K = 5); front_arc never ran. UNFAIR-NARROW: rerun on 3-4 meshes of idea 72's panel with 2 paths each.
B. Load time is measured correctly (31 warm reps, `src/tools/SwapSchedulerMain.cpp:768-792`; 0.36 ms median). The exchange rate, not the code, is the issue: `lambdaUnit = median segment cost / median load ms` (`SwapSchedulerMain.cpp:1134-1137`), so λ = 1 charges a 0.36 ms load as one full segment (~11 frames, ~187 ms) of traversal, roughly 500x its wall cost. But even at λ = 0 the oracle beats the whole-path tree by only 1.72 % (R1) / 0.90 % (R2) (`verdict.json` key_metrics). IMPL-OVERHEAD: MAYBE (cost-model pessimism; headroom still ≈ 1 %).

**27 (SVM curved occlusion split)**
A. Two meshes (bunny, dragon_res4). Bunny 6.93 pp, dragon 21.09 pp against a 10 pp bar (`02_audit/g1c_summary.md`). An "every mesh" gate on 2 meshes, failing by one, does not generalise: UNFAIR-NARROW. Rerun G1c on idea 72's 9 meshes with a majority or median rule.
B. Fit config `configs/field.yaml` is `status: proposed`, D = 256, sigma_x = 0.15; the declared complexity sweep (D 64-512, sigma_x 0.05-0.6) was never run before freezing, so the bunny fit may be under-capacity. Not big-O. IMPL-OVERHEAD: MAYBE.

**28 (kNN warm-start split search)**
A. Bunny only (`bunny_v1000_r64_seed1337_shells0.4-1-4`), 3 seeds that give identical rows (`warm_start_summary.md` per-unit table). UNFAIR-NARROW: rerun on idea 72's 9 meshes.
B. The timed masked call includes `ScoreDefaultSah` (full SAH build + trace, candidate-independent) every call (`src/spatial/OptimalSliceEvaluator.cpp:479`). From t_masked 82 ms at 23.1 % evaluated and t_full 282 ms: fixed part ≈ 22 ms, so speedup 3.45x vs 4.33x without it, which would clear the 4x criterion. The other three criteria (evaluated 0.23 > 0.15, non-flat pass 0.91 < 0.95, beats-global 8.2 pp < 10) fail independently, so the verdict holds. IMPL-OVERHEAD: MAYBE (one of four criteria).

UNFAIR-NARROW: 22, 23, 24, 25, 26, 27, 28
IMPL-OVERHEAD: none (MAYBE: 25, 26, 27, 28)

---

**36 onion k-medoids prototype solver** — FAIL 0/6. Decided on one mesh: bunny, multi-shell 1000-pose dataset (`verdict.json` dataset `bunny_v1000_r64_...nospds`), 3 seeds x 2 splits. A: UNFAIR-NARROW (single mesh; idea 32's reference arm shows the same 0 % hit rate, so the bunny's plane-bin landscape may simply be unclusterable). Rerun on idea 72's 9-mesh panel. B: not a timing idea; the loss is quality. One implementation choice drives it: the pose-connected component split (`cpp/src/*.cpp:104-118`, 8-NN union-find per cluster) turns K=8 into 350-390 prototypes and K=64 into ~840, and `nearest_proto` precision is 0.14-0.21 vs 0.20-0.37 for idea 32's condensed set (`06_gate/reports/kmedoids_prototype_summary.md`). Medoids chosen on cost-vector dissimilarity, then prototypes re-picked per pose component, so the chosen anchor is not the medoid. MAYBE.

**37 per-instance view bucket** — FAIL 0/6. A: 3 meshes x 2 layouts (bunny, high_depth_complexity, curved_torus; `configs/scenes.json`), 256 instances. Moderately narrow; two of three meshes have a view-table ceiling < 1 %, so the gate's 5 % was unreachable on 4/6 scenes. Rerun on idea 72's 9-mesh panel or idea 96's merged size tiers to find view-dependent geometry. B: cost is a box/triangle test count, no timers. Baseline E0 is `BuildDefaultSAH` (`cpp/src/BucketBuilder.cpp:56`); the 12 variants come from idea 10's `dsb` search space (`BucketBuilder.cpp:77+`), and the best single variant C1 is 9 % worse than E0 on bunny, 3.5 % on torus, 1 % on hdc (`03_gate/reports/summary.md`). So the learned arm ran on a weaker tree builder than the baseline; E1 beats C1 by 1.95 %. Building variants as view-biased refinements of the SAH tree would remove the ~2-9 % handicap but the 5 % bar still needs view dependence the meshes lack. MAYBE.

**38 recursive node-wise with view selection** — FAIL at pre-check, oracle gain 0.011 % on bunny `v240` fixed dataset, 1 mesh, 240 views. A: UNFAIR-NARROW; rerun pre-check on idea 72's 9 meshes (cheap: label trees only). B: NONE; the oracle is a label-tree comparison, no timing.

**39 recursive node-wise adaptive depth** — FAIL at pre-check (0.566 % vs 2 %), same single bunny dataset. A: UNFAIR-NARROW, same rerun. B: IMPL-OVERHEAD. Scoring builds SAH below every predicted node (`README.md:319`), so stopping a node hands it to SAH rather than reallocating budget; owner note (`README.md:36`) states SAH completion caps the oracle at 1.94 %, under the 2 % bar, so the pre-check could not pass as built.

**40 per-view selection with kNN fallback** — FAIL 0/6. A: bunny sidecar 6000 poses; 4 other meshes reported only. Narrow but secondary. B: IMPL-OVERHEAD. Both tiers were infeasible on 11/12 fits (`gate_summary.md` Tiers), so the policy always fell to the default. The selector alone scores 0.9436 of global best on interleaved (meets 0.985) and policy/selector would be 1.0; the fit rule (precision 0.97 at CP 0.95 on non-flat views, `scripts/run_flow.py:433`) is stricter than the gate and suppresses a selector that already passes. On cap_holdout the default entrant picked on train views (`uniform-grid`) is 16 % worse than the global best (`tinybvh`), a fold-choice error. 3/6 units would flip; verdict stays FAIL under "every".

**41 recursive node-wise with memory** — FAIL at pre-check, upper bound 0.9951-0.9996 vs 0.99, bunny 240 views. A: UNFAIR-NARROW. B: MAYBE. 60 epochs split 15 per scheduled-sampling round (`configs/arms.json:11`, README "Choices") under-trains M3; margin missed by 0.5 %.

**42 recursive node-wise beam search** — FAIL 0/3, ratios 0.9848-0.9905 vs 0.98, bunny 240 views. A: UNFAIR-NARROW. B: MAYBE. The beam varies only the axis at one predicted `t` (README "A split here is an axis"), so k=3 is the whole space; and SAH completion below 2 levels compresses differences. A beam over `t` offsets could plausibly close 0.5-1 %.

UNFAIR-NARROW: 36, 38, 39, 41, 42 (37 and 40 borderline)
IMPL-OVERHEAD: 39, 40 (MAYBE: 36, 37, 41, 42)

---

**43_recursive_node_wise_rollback** (PASS 3/3)
A. One mesh: bunny, `bunny_v240_r64_seed1337_fixed.nospds`, 60 held-out views x 3 seeds (`playground/_output/43_recursive_node_wise_rollback/full/09_summary/gate_summary.md`). Margin 0.976-0.979 vs 0.99, and learned rollback produces 51-58 of 60 "degenerate" views. A sweeping PASS on a single mesh: UNFAIR-NARROW. Rerun on idea 50's 5-mesh set (`playground/50_*/configs/meshes.json`) plus idea 72's 9-mesh panel.
B. Costs are counted (Ct/Ci cost model via `nosp_pred_eval`), not wall-clock, so code speed cannot move the ratio. NONE.

**44_per_view_selection_top_k_rerank** (FAIL, pre-check)
A. Bunny only, idea 46's 6000-pose sidecar, 2 folds. Stopped on `cap_holdout`, where the per-view oracle itself is 0.99997 of the global best (gate_summary of 46), so no rerank arm can reach 0.985 whatever its cost. The FAIL is a fold with zero view-dependence, not the idea. UNFAIR-NARROW; rerun on idea 78/85/89 Objaverse sets with sidecars.
B. Charged estimate is 4x too large: `src/camera/ViewpointMetricProfiler.cpp:206` clamps M to >= 16, so `--rays 8` traces 256 rays (6.25 %/candidate vs plan's 1.56 %). Real implementation bug, but on the interleaved fold the charged oracle already passes (0.944) and on cap_holdout the room is 0.003 %, so fixing the clamp does not flip it. MAYBE (verdict on a fold with room could change).

**45_per_view_selection_temporal_coherence** (FAIL, pre-check)
A. Bunny, 3 synthetic paths (`configs/paths.json: "mesh": "bunny"`). Raw selector switches on 0.25 % of frames, so nothing to smooth. Single mesh, but the pre-check result is structural; rerun on 2-3 Objaverse meshes to confirm. UNFAIR-NARROW (mild).
B. `encode_poses` ignores lateral offset (README line 60), a representation limit, not an overhead. NONE.

**46_per_view_selection_regret_loss** (FAIL 0/6)
A. Bunny only, 6000 poses. Regret/CE 1.0015-1.0024 (0.2 % behind), and `cap_holdout` fails by construction (oracle 0.99997 vs 0.985 threshold). UNFAIR-NARROW; rerun on Objaverse sets, drop or recalibrate the cap fold.
B. Costs counted; latency reported only (`run_flow.py:251`). NONE.

**47_hybrid_global_local_split** (PASS 3/3, graduated)
A. Bunny only, 60 held-out views; H1/H0 0.989-0.992 vs 1.0, a 1 % margin on one mesh, and H1/SAH is 1.008-1.011 (worse than plain SAH). UNFAIR-NARROW; rerun on idea 50's 5 meshes and idea 72's panel.
B. Counted costs. NONE.

**48_failure_mining_curriculum** (FAIL 0/3)
A. Bunny only, 180 training / 60 held-out views; "worst decile" is 6 views. Ratios 0.99999-1.003 vs 0.99: a 1 % gate on 6 views cannot resolve. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel.
B. Counted costs; 5-fold out-of-fold training is offline. NONE.

**49_mesh_embedding_conditioning** (FAIL 0/5)
A. 5 meshes, but bunny plus 4 tiny synthetic shapes (idea 50's set) in leave-one-out; bunny carries 71 % of the pooled cost. UNFAIR-NARROW; rerun with Objaverse sets (78/85/89) so the descriptor space is populated.
B. Z-score fitted on 4 meshes, unclipped (`train_conditioned.py:84`, `run_flow.py:562`): held-out bunny sits at |z| 14.2, elongated 4.5. The descriptor arm extrapolates far outside training; the loss is a normalisation/data-count artefact rather than the idea. MAYBE (more meshes or clipping could plausibly change 2-3 units).

UNFAIR-NARROW: 43, 44, 45, 46, 47, 48, 49
IMPL-OVERHEAD: none (MAYBE: 44, 49)

---

**50_leave_one_mesh_out_protocol** (FAIL 3/15)
A. 5 meshes (bunny + 4 synthetic: elongated_diagonal, high_depth_complexity, curved_torus, ellipsoid_cluster; `configs/meshes.json`), 240 views each, 3 seeds. Broadest set in this batch; not narrow. Rerun on idea 72's 9-mesh panel would only confirm.
B. Pose-only model cannot see the held-out mesh, so 1.4-5.6x misses are the idea's. One non-optimal choice: `scripts/run_flow.py:409` keeps 60 full-batch epochs on 4x data, i.e. same optimizer steps (README "Choices"), so each fold is under-trained relative to idea 09. Would not close a 5x gap on elongated_diagonal; might move bunny seed 42 (1.008) and high_depth seed 7 (1.15). MAYBE.

**51_cost_model_distillation** (FAIL 2/6)
A. Bunny only, idea 01's 1000 views (`configs/surrogate.json` "Views and shells: idea 01's"). Eta on cap_holdout -0.24..0.10 vs interleaved ~0.5: FAIL rests on one mesh and one holdout geometry. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel (needs per-mesh 153-cell cost vectors).
B. Speedup side passed at 5,300x, timed one-thread ORT per view (`scripts/rank_candidates.py:31-44`, `run_flow.py:445`). Eta is a traversal-cost ratio, no timing. NONE.

**52_frustum_cell_node_wise** (FAIL at pre-check)
A. Bunny, idea 09's 240 views; 12 configurations x 4 workloads. One mesh only. UNFAIR-NARROW (idea 96's merged size tiers would test whether larger scenes amortise the restart cost).
B. Overhead model in `cpp/src/CellDepth.cpp:118-123, 150-160` charges one extra node test per ray-segment restart and per active cell, and subtracts duplicate object tests, i.e. the cheapest plausible charge. The oracle still lost 11 %, so the margin is not implementation. NONE.

**53_path_segment_swap_with_selector** (FAIL, inherited)
A. Nothing measured: pre-check reads idea 26's great_circle gate1.json (bunny, one path). Verdict is not this idea's; no mesh conclusion possible. UNFAIR-NARROW by inheritance; a rerun needs idea 26 passing on more paths/meshes first.
B. No code ran past the pre-check. NONE (untested).

**54_uncertainty_ensemble_vote** (FAIL 0/3)
A. Bunny, idea 09's 240 views, 3 ensembles of 3 seeds. Misses were 0.0008-0.0069 against member spread 0.0023-0.0071 (verdict detail): one mesh, margin inside noise. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel.
B. Costs are counted traversal costs (`nosp_pred_eval`), no timing. Threshold chosen on a 1-in-3 calibration fold from a 5-value grid (`configs/ensembles.json`, `run_flow.py:229-237`), levels fixed at 2; a finer threshold grid or depth-3 vote could plausibly cross 0.99 given the 0.0008 miss on E2. MAYBE.

**55_speed_quality_pareto_policy** (FAIL 0/3)
A. Bunny only (`cpp/src/spp_build_timer.cpp:171` hard-checks `kBunnyAssetSha256`), 1000 views, 32 timed views. UNFAIR-NARROW; rerun on idea 96's size tiers, where build-vs-trace trade-offs actually differ.
B. Build and trace timed one thread, medians of 15/5 repeats (`spp_build_timer.cpp:224-293`); both arms share the same measured times, fair. The decisive issue is the baseline: `scripts/pareto_policy.py:100` picks the best single structure on the held-out views themselves (nested baseline, flagged by the integrity check); owner note records a train-best baseline at ~0.92 vs the 0.985 bar. Baseline advantage, not big-O. IMPL-OVERHEAD (baseline-fairness class).

**56_classifier_vs_sah** (PASS 3/3, graduated)
A. Bunny only, 1080 views, one new direction lattice; margins 0.2-0.5 % under SAH. A graduated PASS on one mesh. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel and idea 98's real model.
B. Cost ratios from `nosp_pred_eval`, no timing; classifier inference untimed. NONE.

UNFAIR-NARROW: 51, 52, 53, 54, 55, 56
IMPL-OVERHEAD: 55 (MAYBE: 50, 54)

---

**57_bucket_table_vs_sah** (FAIL 2/3). A: 3 gated meshes (dragon_res4 11k, dragon_res3 48k, suzane 3.9k tris) + bunny reported; 6 paths x 300 frames each. Bucket/SAH passed on all four (0.983-0.993); the FAIL is bucket/single-tree on Suzanne alone, 1.0016 [CI upper 1.0032]. Set is small/single-object but not one mesh; the "every mesh" quantifier lets the smallest mesh decide by 0.3 %. Not UNFAIR-NARROW, but a rerun on idea 72's 9-mesh panel plus idea 96's size tiers (12+ meshes) would settle it. B: proxy cost only, no timed path. The loss comes from `static` and `jitter` paths (0 flips, 1 bucket used, bucket/single 1.011 and 1.007: `_output/57.../06_summary/gate_summary.md` Suzanne table): the direction-to-cell map chose a worse bucket than candidate 130 (which is slot 0 of the table) and K=3 hysteresis never corrected it. That is a selection-policy weakness (cell picked from 64-ray dataset samples vs 32x32 replay), not big-O. MAYBE.

**58_classifier_wall_clock** (FAIL 0/3). A: bunny only, 972 views, 3 seeds. The proxy gain being tested is 0.2-0.5 %; a one-mesh wall-clock test cannot generalise either way. UNFAIR-NARROW; rerun on idea 72's 9-mesh panel. B: `cpp/src/cwc_arm_timer.cpp:375-397` times `TraverseRay<false>` single-thread, same kernel for all arms, trees built outside the loop (fair). But the order-effect table (gate_summary "Timing order": seed 42 0.992/1.005/1.017 by slot) shows a 2.5 % position drift, 5x the effect size; the CI only covers direction sampling, not run noise. Inference is timed per call through Python onnxruntime (15.9-16.9 us, "call overhead is in it"), reported not gated; a C++ in-process MLP would be ~1-2 us, which matters if a later gate charges inference. Verdict is a noise-floor failure, not an asymmetry. MAYBE.

**59_recursive_node_wise_confirm** (PASS 3/3). A: bunny only, 1024 views/256 held out, 3 seeds, baseline is midpoint heuristic (not SAH). Sweeping PASS on 1 mesh and a weak baseline. UNFAIR-NARROW; rerun on 72's panel or 78/85/89 Objaverse sets. B: counted cost; NONE.

**60_rollback_vs_sah** (FAIL 0/3). A: bunny only, 1024 views. Ratios 1.0000/0.9997/0.9999 vs SAH: rollback collapses to the SAH tree. UNFAIR-NARROW only formally; result is structural (SAH is inside the choice set, flagged "baseline nested" in the README). B: NONE.

**61_hybrid_root_confirm** (PASS 3/3). A: bunny only; H1/SAH is 1.010-1.011 (reported), so the PASS is vs node-wise and the midpoint heuristic, both worse than SAH. UNFAIR-NARROW; rerun on 72's panel. B: NONE.

**62_classifier_rejittered_rays** (PASS 3/3). A: bunny only, 972 views, 4 jitter seeds; margins 0.2-0.5 % with CI upper 0.995-0.999. UNFAIR-NARROW; rerun on 72's panel (idea 58 already shows this margin vanishes in wall clock). B: counted by `rjr_scorer`; NONE.

**63_hdc_3bands_fresh_seeds** (FAIL 6/8). A: one dataset (hdc mesh), 1000 views, 8 seeds. FAIL comes from seed 1303 (interleaved eta 0.836 < 0.85) and seed 1606 (cap eta -0.365, a training collapse). Single mesh with an "every seed" gate on a known flaky metric. UNFAIR-NARROW; rerun on 2-3 further meshes (72 panel subset) with a majority-of-seeds quantifier. B: no timed path. The -0.365 seed suggests no best-checkpoint-on-validation selection in idea 23's unchanged flow (`configs/model1_cost_aware.yaml`: 200 epochs, patience 30); a robustness fix could flip 1606 but not 1303. MAYBE.

UNFAIR-NARROW: 58, 59, 60, 61, 62, 63
IMPL-OVERHEAD: none (MAYBE: 57, 58, 63)

---

**64_hdc_ensemble_fresh_seeds** (FAIL 7/8). A: one dataset, `hdc_v1000_r64_seed1337` (`playground/64_hdc_ensemble_fresh_seeds/scripts/run_flow.py`, verdict `dataset`). "hdc" is the project's single default mesh. 8 ensembles x 4 seeds is wide in seeds but 1 mesh. UNFAIR-NARROW: the FAIL is a seed-stability finding on one mesh; it does not say ensembles fail on other meshes. Rerun: idea 72's 9-mesh panel or 78/85/89 Objaverse sets, 8 ensembles each. B: NONE. The gate is eta (accuracy), no timing. Combining rule is mean softmax (run_flow.py:24).

**65_structure_bucket_table** (FAIL 2/6). A: bunny, dragon_res4, dragon_res3, 6000 views each. Passes only on the bunny; dragons fail. Three meshes of one family (two are the same dragon at two resolutions). UNFAIR-NARROW, mild. B: MAYBE, two baseline issues: (1) `configs/table.json` fixes depth 12, bucket 8; plan line 54 notes 2^12 x 8 = 32768 < dragon_res3's 47794 triangles, so flatbvh-sah cannot reach its leaf size and the `table_vs_sah_dragon_res3` 0.811 is inflated (favours the idea, not the gate's best-single baseline). (2) Counted cost flatters the uniform grid: `time_priced_vs_best_single_bunny_interleaved` 1.18 vs counted 0.948. A time-priced rerun could flip the bunny pass, not rescue the dragons.

**66_classifier_bucket_table** (FAIL 2/3). A: same 3 meshes, 900-972 held-out views, 3 seeds. Bunny fails by CI upper 1.00007. B: MAYBE. Costs counted, inference not charged, no timed path. Cell fill rule in `scripts/classifier_table_core.py:51-52` picks the candidate with the largest summed SAH cost among views that picked it, not the pick with lowest pooled cost over the cell's views (idea 65's `table_core.py:71-72` does the latter). Margin 0.00007; a cost-minimising fill plausibly flips the bunny.

**67_model_tree_bucket_table** (FAIL 1/3). A: 3 meshes, 1024 views, 64 rays, 3 seeds. B: NONE. Counted by `nosp_pred_eval`; the loss comes from idea 09's depth-2 trees (own_vs_sah 1.02 on bunny), a design limit, not code. Note the learned arm is depth-2 + SAH below vs a full SAH tree, per plan.

**68_model_tree_onion_cache** (FAIL 0/3). A: same 3 meshes. B: NONE. merged / SAH 1.020, 1.0007, 1.0069 equals model-only 1.0202, 1.0005, 1.0070; the cache reproduces the model's trees exactly. Brute-force `argsort` kNN (`onion_tree_core.py:84`) is untimed and uncharged.

**69_classifier_onion_cache** (PASS 3/3). A: 3 meshes of one family; hit rate 0-14 %, merged / classifier 1.000, so the PASS is idea 56's classifier confirmed, not the cache. Fixed plane (0.98529) beats the classifier on dragon_res3 and bunny margin is 0.9977. UNFAIR-NARROW as a sweeping PASS. Rerun on idea 72's 9-mesh panel. B: NONE (untimed; cache lookup uncharged).

**70_onion_kmeans_fallback** (FAIL 2/3). A: same 3 cached v1000 datasets; bunny fails at 1.00054 vs <= 0.99. B: NONE. Reads recorded costs, no timing; k-means (`combo_core.py:109`, 64 clusters, 25 rounds) and brute-force kNN (`combo_core.py:65-76`) only affect which plane is chosen, and k-means alone was worse than the onion on every mesh.

UNFAIR-NARROW: 64, 65, 69
IMPL-OVERHEAD: none (MAYBE: 65, 66)

---

**71_structure_kmeans_swap** (FAIL 1/3)
A. 3 meshes: bunny, dragon_res4, dragon_res3 (`configs/swap.json`), all SAH-friendly organic scans; two are the same model at two resolutions. The gate_summary's own per-view ceiling is 0.99898 (dragon_res4) and 0.99993 (dragon_res3) on cap_holdout, so two of three units had no room by construction; dragon_res3 "fails" at exactly 1.00000 against a strict `< 1`. UNFAIR-NARROW. Rerun on idea 72's 9-mesh panel (high_depth_complexity, suzane, crytek_sponza have 5-18 % room per idea 73/76 oracles).
B. Counted cost from idea 65's recorded sidecars, no timed path; k-means key is unit direction + log radius (`scripts/swap_core.py:44`). Only odd point: costs are priced by idea 55's ms-per-unit (`swap_core.py:142`), a timing from another machine state. NONE.

**72_baseline_panel** (PASS 9/9)
A. 9 meshes, 192 to 262 k triangles, 5 synthetic + 4 scans; rungholt skipped (projected 117 k s). Measurement check only, no performance claim. Fair.
B. Counted cost only. NONE.

**73_direction_distance_table** (FAIL 8/9)
A. 9 meshes of idea 72, 216 cap views / 36 cap directions each. The single failure, curved_torus 1.0045, has oracle_vs_sah 0.9959 (gate_summary column), i.e. the best possible per-view choice gains 0.4 %; the "every mesh" rule turns a no-room mesh into FAIL. Not narrow, but the verdict is driven by one mesh where no selector can pass. Suggest reporting the pass as 8/9 with curved_torus excluded as "no headroom" or adding Objaverse sets (78/85/89) to dilute it.
B. Counted cost; Python table fit is offline. NONE.

**74_averaged_soft_classifier** (FAIL 8/9)
A. Same 9 meshes; same curved_torus failure (1.0037, oracle 0.9959; elongated_diagonal oracle 0.9928 passes only by 0.5 %). Same remark as 73.
B. Counted cost; inference not timed. NONE.

**75_root_split_bvh_index** (PASS 9/9)
A. 9 meshes, 0.845-0.985 vs SAH, CI < 1 everywhere. Fair; the README itself notes most gain is bvh-index, not the root split (plain bvh-index 0.883-0.996).
B. Counted cost; 153 prebuilt trees per mesh not charged (README). NONE for the verdict.

**76_fair_knn_lookup** (FAIL 8/9)
A. 9 meshes; failure again only curved_torus (1.0020, CI upper 1.0052, oracle 0.9959). Tuned k=1 on that mesh. Same remark as 73.
B. Brute-force kNN in Python is offline, not timed. NONE.

**77_root_bvh_timing** (PASS 4/4)
A. 4 meshes (bunny, 2 dragons, crytek_sponza), all scans; no synthetic panel mesh. dragon_res3 margin is 0.4-0.6 %. Suggest timing the 5 remaining idea 72 meshes plus idea 96's size tiers.
B. Release /O2 build, single thread, steady_clock, 4096 rays/view (~0.6 ms per pass, timer overhead negligible), trees built outside loops (`cpp/src/nosp_x77_timer.cpp:18-21,46`). Flaw in the other direction: the "rotation" `ArmAt(n,r,k) = (k+r) mod n` (`:165`, `scripts/timing_core.py:21`) keeps adjacency fixed, so `pick` always follows `plain` and `sah` always follows `pick`; the A/A ratio sah_b/sah = 0.989-0.994 shows a ~1 % warm-cache effect that the gate does not bound. dragon_res3's 0.4-0.6 % margin is inside that bias, so that unit's PASS is not established. MAYBE (bias favours the idea, not against it). Fix: a per-round random permutation.

UNFAIR-NARROW: 71 (73, 74, 76 decided by one no-headroom mesh, curved_torus; 77 four scans only)
IMPL-OVERHEAD: none (MAYBE: 77)

---

**78_root_bvh_wider_meshes (FAIL 20/25)**
A. 25 units: 24 Objaverse meshes in 6 categories plus one generated scene (`configs/meshes.json`, plan §Meshes). Representative. Not narrow. The 5 failures are all under 0.3 % (gate_summary.md rows 14-22: 1.0023, 1.0011, 1.0013, 1.0029 vs best-fixed; uneven_detail_scene ties bvh-index at 1.0000 because every pick was rejected, "rejected picks 1.000000" row 49).
B. Counted cost, so no timer effects. The "best fixed plane" arm is chosen with hindsight over all 153 planes on training views (`scripts/wider_core.py:301-327`), while the learned arm is a kNN with a rejection rule charging plain bvh-index for a rejected pick (plan §27). On uneven_detail_scene the picker rejected 100 % of picks though the oracle over SAH trees reads 0.9997 and the constant-plane 1.0020; a less aggressive rejection threshold or a fallback to the best training plane would plausibly flip that unit and the three 0.1-0.3 % misses. IMPL-OVERHEAD (picker policy, not big-O).

**79_view_culled_imposter_buckets (INCOMPLETE)**
A. Decided on idea 72's 9-mesh panel, of which only 3 (curved_torus, elongated_diagonal, high_depth_complexity, all generated) are at least 50 % closed; gate needs 5 (plan line 175, verdict `detail`). Quick PASS 1/1 is curved_torus only (768 tris). UNFAIR-NARROW: the mesh pool, not the idea, ended it. Rerun on closed meshes: idea 96's merged size tiers, idea 98's real model, and the closed subset of idea 78's 24 Objaverse meshes (closed share must be read by `--mode prepare` first).
B. Nothing was measured, so no overhead could decide it. `x79_groups.cpp:74-76` triple loop is over 12 icosahedron vertices, constant. NONE.

**80_root_bvh_retime (PASS 4/4)**
A. bunny, dragon_res4, dragon_res3, crytek_sponza (`configs/timing.json`); three single organic objects plus one architecture scene, margins 1.7-2.2 % on the three objects. UNFAIR-NARROW for a sweeping claim; idea 81 already is the 26-mesh rerun and confirms it.
B. Timing is in the C++ `nosp_x80_timer` with warmup 20 and 50 repeats; Python `perf_counter` only times the kNN fit (`run_flow.py:233-237`), reported not gated. NONE.

**81_root_bvh_time_wider (PASS 26/26)**
A. 26 meshes, 6 scene types, 3-4 per type. Fair.
B. Same harness as 80. NONE.

**82_root_bvh_time_robust (FAIL 17/20)**
A. Same 4 meshes x (3 order seeds, 32/64/128 rays). The 3 failures are all at 32 rays on the 3 single objects, CI uppers 1.0005-1.0035. Narrow by design but it is a robustness probe of 80, not a new claim.
B. Confirmed measurement artifact: the one-twin arm order (`sah`, `sah_b`, `plain`, `pick`) replays the SAH tree twice but the pick once, a cache/warm asymmetry that idea 84 measured at 1.8-2.8 % against a 2 % margin (84 README Outcome; plan_root_bvh_low_ray_twins.md:17,35). IMPL-OVERHEAD, already shown by 84; the FAIL stands only as recorded history.

**83_root_bvh_tree_library (PASS 4/4)**
A. Gated on idea 80's 4 meshes; the 26 others are reported only and 3 of them have a failed A/A control (README Outcome). UNFAIR-NARROW for a "8 trees are as good as 153" claim; rerun gated on idea 81's 26.
B. Same timer harness; memory counted. NONE.

**84_root_bvh_low_ray_twins (PASS 3/3)**
A. bunny and the two dragons only, 32 rays; 3 reported units have failed controls. UNFAIR-NARROW; rerun the symmetric design on idea 81's 26 at 32 rays.
B. It is the fix for 82's harness. NONE.

UNFAIR-NARROW: 79, 80, 83, 84
IMPL-OVERHEAD: 78, 82 (MAYBE: none)

---

**85_root_bvh_scene_type** (INCOMPLETE x4). A: 48 new Objaverse meshes, 8 per type; broad, fair. B: no verdict because the per-mesh A/A control (0.25 % ratio, 0.5 % half-width) failed on 2-11 of 48 meshes, different ones each run (plan log). 48 independent controls at that tolerance fail by chance; a statistics defect, not big-O. NONE.

**86_wide_bvh_cpu** (PASS 9/9, 0.23-0.40 x SAH). A: idea 72's 9-mesh panel, mixed types; fair. B: baseline is the scalar `TraverseCountedTree<false>` (nosp_x86_wide_timer.cpp:258) against AVX2 tinybvh; tb_bvh/SAH 0.53-0.72 shows about half the gain is code, not layout (plan log). On bunny, 81 % of cap rays miss the mesh (772 hits of 4096, `02_time/bunny`), so per-call kernel overhead is a large share of the timed work. Conclusion holds directionally; headline overstated. MAYBE.

**87_gpu_draw_culled_buckets** (INCOMPLETE). A: 35 meshes; fair. B: one `DrawMesh` per `GL_TIME_ELAPSED` query (nosp_x87_gpu_draw.cpp:594-597), a few microseconds per draw; A/A half-widths up to 5.6 % against a 0.5 % limit; 33 of 35 controls failed. Timer noise dominates a tiny workload. Fix: batch N draws per query or draw many views per query. IMPL-OVERHEAD.

**88_scene_type_pooled_control** (FAIL 0/3). A: same 48 meshes, but each category's statistic is a median over 8 meshes with a bootstrap CI that must sit below 1; architecture misses at CI upper 1.002 with point 0.952. n=8 per category makes the CI criterion nearly unpassable for 2-7 % effects. UNFAIR-NARROW (per-category n). B: shares idea 85's tool; cap views are ~80 % root-box misses, which compress every ratio toward 1 and widen the relative CI. MAYBE.

**89_view_culled_closed_meshes** (FAIL 24/35). A: 81 meshes, 39 closed, 35 gated; fair. B: counted cost, no timing; failures are 5 meshes where a fixed plane is cheaper, 4 over the 10 % hole limit. NONE.

**90_root_split_wide_tree** (INCOMPLETE, split8/plain8 1.06-1.66). A: idea 72's 9 meshes; fair. B: `SplitPair::TracePass` calls `second.Intersect(ray)` unconditionally for every ray (x90_tinybvh.cpp:172-173), with no ray-plane early-out (near hit closer than the plane crossing, or ray never reaching the far half-space). On elongated_diagonal view 204, plain8 30 ns/ray, split8 42 ns/ray; the 12 ns gap equals one extra BVH8 `Intersect` fixed cost (idea 91 measures ~13 ns per miss-ray), and 79 % of rays miss. The whole slowdown on small meshes is the second call. A/A also failed twice by 0.0025. IMPL-OVERHEAD.

**91_culled_buckets_wide_tree** (INCOMPLETE, net8/full8 0.993). A: 35 meshes; fair. B: `run_time.csv` shows full8 at 51-65 µs per view for every mesh from 192 to 86 k triangles (~13 ns/ray), with ~333 hits of 4096 rays: 92 % of the timed work is root-box misses that culling cannot touch. high_depth_complexity keeps 32 of 192 triangles yet reads 0.975. The available margin is capped near the hit fraction. Fix: time hit rays only, or aim a tight frustum at the mesh. Also 35 per-mesh A/A controls fail by chance (plan log). IMPL-OVERHEAD.

Multi-mesh reruns: none needed for breadth; for 88, rerun on idea 89's 35-mesh closed set plus idea 85's 48 (83 meshes) with a pooled, not per-category-of-8, CI.

UNFAIR-NARROW: 88
IMPL-OVERHEAD: 87, 90, 91 (MAYBE: 86, 88)

---

**Idea 92 (gpu_draw_batched) — INCOMPLETE/BLOCKED.** 35 meshes (idea 89's set, 192–86k tris, half under 9k), per-mesh A/A gate. Failed only because 3 lowpoly meshes of 576–2276 tris broke the 0.25 %/0.5 % A/A tolerance (verdict.json detail). Per-draw timing: `cpp/src/nosp_x92_gpu_batched.cpp:602` loops raylib `DrawMesh` 512x per `GL_TIME_ELAPSED` query; on a 576-tri mesh each draw is a few µs, so per-query noise and upload placement (a steady 0.3 % between two copies, README:80) dominate. Reported net/back-face 0.986, 32/35 below 1 but CI<1 on only 25/35. A: not narrow. B: **MAYBE** — a larger N or dropping sub-2k meshes would clear the A/A, but tiny meshes have ratios ~1.00 regardless, so the 31/35 bar would likely still miss; idea 93 already re-posed it pooled.

**Idea 93 (pooled_gpu_draw) — PASS 0.982.** Same 35 meshes, pooled median. 18 of 35 under 9k tris sit at 0.99–1.01; the gain is carried by the >10k meshes (0.15–0.93). A: fair in count and type mix, but a pooled PASS of 1.8 % hides 7 meshes ≥1. B: NONE (same tool as 92; CPU submission time reported, no mesh submission-bound).

**Idea 94 (pooled_culled_wide_tree) — PASS 0.9935.** 35 meshes, margin 0.65 %. Tool `91_culled_buckets_wide_tree/cpp/src/nosp_x91_culled_wide_timer.cpp`: single thread, rays prepared and trees rebuilt outside timing (lines 732–749). A: fair. B: NONE — overhead would only shrink the gain, not create it; the small margin reflects BVH8 cost being weakly tied to triangle count.

**Idea 95 (occlusion_mesh_size_tiers) — INCOMPLETE/BLOCKED.** 9 merged grid scenes, 3 per tier; 2 demoted by idea 89's 0.1 % back-face-hole rule (0.38–0.40 % holes), nothing drawn. All 7 kept meshes beat back-face on counted cost (0.975–0.994). A: not a mesh-count issue; a rule-inheritance block, resolved by 96. B: NONE.

**Idea 96 (size_tiers_all_meshes) — PASS 0.48/0.69/0.66.** Same 9 merged scenes. A: **UNFAIR-NARROW (sweeping)** — every mesh is one construction (unit-sized separate objects on a 10 %-gap grid, 2–16 members), so the per-tier claim rests on 3 same-type scenes per tier; separate objects on a grid are the ideal case for group culling. Rerun: idea 98's single real models — `98/configs/model_pool.json` holds 22 candidates of 200k–300k tris; take 5–9, plus idea 72's 9-mesh panel for small tiers. B: NONE.

**Idea 97 (occlusion_pick_cost) — PASS 0.41/0.55/0.55.** Same 9 meshes. Pick = `FindEntry` linear scan over all bucket entries (`79/cpp/src/x79_bucket.cpp:142-156`, ~96 entries) plus a VAO bind, single thread; pick/full GPU is 0.2–1.0 %, so even a 10x worse pick would not move the verdict. A: inherits 96's narrowness. B: NONE.

**Idea 98 (occlusion_real_model) — not run** (quick run reached stage 17_draw, no verdict). Gate is on 1 model by design (uid 1ff792…, 290k tris, closed share 1.0). A: **UNFAIR-NARROW by construction** — any PASS/FAIL on one scan does not generalise; extend to the first 5–9 of the pool in `configs/model_pool.json`. B: NONE (same tools as 96/97).

UNFAIR-NARROW: 96, 97, 98
IMPL-OVERHEAD: none (MAYBE: 92)

---

**Idea 29 (kNN confidence gate), FAIL 0/6.**
A. One mesh: bunny, 3 seeds x 3 shells x 1000 views (`configs/gate.yaml` data block; `verdict.json` dataset = `bunny_v1000_r64_seed*_shells0.4-1-4`). Seeds do not change poses (idea 30 D6), so the 6 "units" are resplits of one bunny. UNFAIR-NARROW. Rerun on idea 72's 9-mesh panel (datasets already cached for curved_torus, ellipsoid_cluster, elongated_diagonal, high_depth_complexity, dragon_res3/4).
B. Not a timed gate; `PoseKnnIndex` brute force (README deviation) is irrelevant to precision/coverage. Every arm, including distance-only, is `feasible: false` (`04_calibrate/*/thresholds.json`), so the fail is the calibration rule: a one-sided CP-95 % bound ≥ 0.97 needs ≥ 99 accepted calib rows with 0 misses out of ~330 non-flat rows, while 5-NN vote precision on this multi-shell data is 0.2–0.34 (idea 32 `nearest_proto`), against the single-radius probe's 66 %. The pose key `(u_hat, log r/R)` (`include/nosp/neural/PoseKnnIndex.hpp:18`) mixes shells 0.4–4 into one metric; that drop from 66 % to ~30 % may be a feature-scaling problem. MAYBE.

**Idea 30 (kNN active labelling), FAIL 0/5.**
A. Bunny only (20010-pose multi-shell master, 5 disjoint subsets). UNFAIR-NARROW. Rerun on 72's panel or 78's Objaverse set.
B. Numpy blocked kNN (`active_common.py:265-323`), no timing in the gate. Gap 10–15 pp and lead −4 to −7 pp are outcome numbers; no overhead path. NONE (same shell-mixing caveat as 29).

**Idea 31 (kNN cross-mesh), FAIL 0/5.**
A. 5 LOMO meshes, 80 views each, one mesh per "type", k_mesh=2 over a 4-mesh pool; the dragon group (near-duplicates) passes (eta 0.248). A nearest-mesh method with 4 candidates cannot work by construction. UNFAIR-NARROW. Rerun with 78/85/89 Objaverse sets (thin_*, organic_* families, ~20+ meshes) so a target has a genuine neighbour.
B. Costs are measured by the evaluator; no timing. NONE.

**Idea 32 (onion kNN prototypes), FAIL 0/6.**
A. Same bunny-only dataset as 29. UNFAIR-NARROW; same rerun set.
B. Hit rule never fires (`calibrate_stats.json` feasible 0 at every target 0.90–0.99), so skip gain is −80 pp against radius_map by definition. Same calibration/feature-scaling issue as 29. MAYBE.

**Idea 33 (splat view culling), FAIL G2/G3.**
A. One scene: bunny splats, 50k splats, 256^2, 3 distance shells (`run_flow.py:475`). UNFAIR-NARROW. Rerun on 72's 9-mesh panel and 98's real model as splat sources.
B. Counted, not timed. Misses: 0.986 vs 0.99 views ≥ 40 dB, eta 0.52 vs 0.70, and "fewer keys than b1_teleport", where teleport only reaches 40 dB on 51 % of views (`reports/summary.md`), so that criterion compares against an arm not held to the PSNR floor. Gate design, not code. NONE.

**Idea 34 (directional buckets), FAIL at Gate 0 (E1 +1.05 % vs 5 %).**
A. 7 train scenes, bunny/torus/ellipsoid instances; reasonable breadth. Not narrow.
B. Cost is `CompositeTraversalCost` counted per pose (`DsbScorer.cpp:37`), no timing. E1 is a 72-of-870 coordinate search (`DsbCollect.hpp:5-9`), so the oracle headroom is a lower bound; a full 870 sweep could raise 1.05 % but five-fold is unlikely. MAYBE.

**Idea 35 (k-means bucket gate), INCOMPLETE.** No fit, bench or result; blocked on 34. Nothing to assess.

UNFAIR-NARROW: 29, 30, 31, 32, 33
IMPL-OVERHEAD: none (MAYBE: 29, 32, 34)

