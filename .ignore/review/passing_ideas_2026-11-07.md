# Review of the 7 ideas whose full run passed (2026-11-07)

Owner goal of 2026-11-07, round 7 (`.ignore/owner_decisions.md`). Ideas: 09, 14, 23, 24, 43, 47, 56.

**Method.**
- Each idea was read against its gate sentence, plan, flow code, full `verdict.json`, stage outputs and integrity result, and against every finding that applies to it in `.ignore/audit/audit_2026-11-07_032828.md`. That audit skipped the PASS ideas, so only its cross-cutting `-CX-` and "Shared" findings apply.
- Five read-only reviewers did the first pass, one per idea group. Every number below was recomputed from the run outputs; the scripts are named where used.
- Every issue is rated **bug** (the code does something other than intended), **gate-design flaw** (the code is right, but the gate cannot fail, is too weak, or the sample is too small for the claim) or **harmless** (with the reason).
- The old verdicts are kept in `.ignore/review/old_verdicts_2026-11-07/`.

## Final table

Integrity is `playground/_shared/integrity.py` after the last run (2026-11-08): no idea is BROKEN (48 REVIEW, 16 OK of 64). Every REVIEW here is one already rated in its section. Confirmation verdict paths: `playground/_output/<59-64 folder>/full/verdict.json`.

**Summary.** 09, 47 and 56 hold up under their confirmations (59, 61, 62); 14 still passes after its fix. 43 does not: idea 60 shows that its margin is the fixed collapse-to-SAH rule, learned / SAH 0.9997-1.0000. 23 and 24 do not reproduce on fresh seeds (63 FAIL 6/8, 64 FAIL 7/8). Their recorded PASSes stand as flow-written verdicts, but the claims they support are not confirmed.

| idea | old verdict | new verdict | integrity | verdict.json | what ran |
|---|---|---|---|---|---|
| 09 | PASS 3/3 | PASS 3/3 (not re-run, no bug); confirmation **59 PASS 3/3** | REVIEW (240 views < 256); 59 OK | `playground/_output/09_recursive_node_wise_predictor/full/verdict.json` | not re-run (no bug); confirmation idea 59 |
| 14 | PASS 9/11 | **PASS 9/11** (VDI 0.4962 → 0.3955, oracle gain 4.369 → 5.693 %) | OK | `playground/_output/14_per_view_structure_selection/full/verdict.json` | re-run after the exporter fix |
| 23 | PASS 8/8 | PASS 8/8 (not re-run, no bug); confirmation **63 FAIL 6/8** | REVIEW (grandfathered rule 9); 63 REVIEW (same) | `playground/_output/23_axis_split_model1_hdc_3bands_confirm/full/verdict.json` | not re-run (no bug); confirmation idea 63 |
| 24 | PASS 4/4 | PASS 4/4 (not re-run, no bug); confirmation **64 FAIL 7/8** | REVIEW (grandfathered rule 9); 64 REVIEW (same) | `playground/_output/24_axis_split_model1_hdc_3bands_ensemble/full/verdict.json` | not re-run (no bug); confirmation idea 64 |
| 43 | PASS 3/3 | **PASS 3/3** after the epochs fix; confirmation **60 FAIL 0/3** | REVIEW (baseline nested); 60 REVIEW (baseline nested) | `playground/_output/43_recursive_node_wise_rollback/full/verdict.json` | re-run after the epochs fix; confirmation idea 60 |
| 47 | PASS 3/3 | **PASS 3/3** after the epochs fix; confirmation **61 PASS 3/3** | REVIEW (240 views < 256); 61 OK | `playground/_output/47_hybrid_global_local_split/full/verdict.json` | re-run after the epochs fix; confirmation idea 61 |
| 56 | PASS 3/3 | PASS 3/3 (not re-run, no bug); confirmation **62 PASS 3/3** | REVIEW (grandfathered rule 9); 62 REVIEW (same) | `playground/_output/56_classifier_vs_sah/full/verdict.json` | not re-run (no bug); confirmation idea 62 |

Ideas re-run only because they share the fixed `nosp_structsel` (all FAIL before): 40, 44, 45, 46, 55.

| idea | old verdict | new verdict | verdict.json |
|---|---|---|---|
| 40 | FAIL 0/6 | FAIL 0/6 | `playground/_output/40_per_view_selection_with_knn_fallback/full/verdict.json` |
| 44 | FAIL 0/6 | FAIL (stopped early at its pre-check: no arm reaches 0.985 of the global best on cap_holdout, even with a perfect choice) | `playground/_output/44_per_view_selection_top_k_rerank/full/verdict.json` |
| 45 | FAIL (pre-check: switch rate 0.00516 < 0.05) | FAIL (pre-check: switch rate 0.00245 < 0.05) | `playground/_output/45_per_view_selection_temporal_coherence/full/verdict.json` |
| 46 | FAIL 0/6 | FAIL 0/6 | `playground/_output/46_per_view_selection_regret_loss/full/verdict.json` |
| 55 | FAIL 0/3 | **FAIL 0/3** (attempt 5, valid timing; attempts 1-4 left no verdict: ERROR, INCOMPLETE, BLOCKED, BLOCKED) | `playground/_output/55_speed_quality_pareto_policy/full/verdict.json` |

## Shared findings (more than one idea)

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| S1 | The tinybvh and madmann91 exports leave `CountedNode::axis` at 0 and keep the library's child order, so the kernel's sign rule picks the near child from the sign of the ray's x whatever the split axis. The same structure's counted cost swings with the view's octant: tinybvh wins 45.5 % (+++) and 73.8 % (−−−) of views, against 0.4-5.6 % elsewhere (median tinybvh / sah 0.963-0.968 vs 1.238-1.255). This contradicts the plan's near-first rule (plan_per_view_structure_selection.md line 96). | `src/spatial/TinyBVHIndex.cpp:261`, `src/spatial/BVHIndex.cpp:521`, `include/nosp/spatial/CountedTree.hpp:97-103,203-209`; the correct rule already exists in `src/spatial/TinyBVHFlat.cpp:66-80` | bug (shared C++) | **Fixed** in commit 60b58b2e: `AssignNearFirstHints` (`src/spatial/StructureExporters.cpp`) gives every binary node the axis of widest child-centre separation and puts the low child first. The boxes and leaf sets are unchanged. Test `near_first_hints` in `tests/spatial/test_export_tinybvh.cpp` and `test_export_bvh_index.cpp`. Only `nosp_structsel` and the test executables were rebuilt. Every idea that recorded `nosp_structsel` is re-run: 14, 40, 44, 45, 46, 55. Other tools that call the exporters (ideas 34, 35, 37 and 52, and idea 55's `spp_build_timer` until it was rebuilt) were not rebuilt. Each recorded verdict matches the binary that produced it, so integrity stays OK, but the next rebuild of one of them changes its sha256 and flags that idea for a re-run. [ambigious] [need revision]: the header had documented axis 0 as a known caveat ("can only default to 0"), so the owner may want to confirm that this counts as a bug. |
| S2 | The nosp-oracle entrant row is set to Ok unconditionally, whatever its per-view statuses are. | `src/tools/StructSelectMain.cpp:352-356` | bug (latent: 6000/6000 view rows were Ok) | **Fixed** in commit 12c603fc: the row is Ok only when every view row is. |
| S3 | `summarize` can pick nosp-oracle as the global best, though it is never a per-view winner (it would give VDI 1 and a negative gain). | `tools/training/nosp_struct_schema.py:360-366` vs `src/spatial/StructureSelector.cpp:187-190` | bug (latent: 56930.8 > 55004.2) | **Fixed** in commit 12c603fc, test `test_global_best_never_nosp_oracle`. Same importers as S1, so no extra re-run. |
| S4 | The integrity check reads `units.views` as the generated view count (240), not the scored held-out count (60, the same 60 for every seed). It also stops at the first REVIEW reason, so idea 43's "240 views < 256" is hidden behind "baseline nested". | `playground/_shared/pipeline.py:340`, `playground/_shared/integrity.py:442-448` | bug (shared Python, reporting only) | **BLOCKED for the owner.** Any edit to `playground/_shared/*.py` changes `shared_sha256` (`pipeline.py:83-95`) and turns all 58 recorded verdicts BROKEN, which would mean re-running every idea. That is not a small fix in effect. |
| S5 | Python run as a subprocess (`model1_generalizer.py`, `export_predictions.py`, `nosp_train/*`) is never hashed into provenance, and the torch version is not recorded. | `playground/_shared/flow_common.py:100-104,145-149`, `pipeline.py:91-95` | bug (shared, provenance gap; did not change any PASS) | **BLOCKED for the owner** for the same reason as S4 (`flow_common.py` is in `_shared`). |
| S6 | `acceptance.json` and the seed-sweep "test" metrics come from the last-epoch weights, not `best.npz` (the gate scores `best.npz`). | `tools/training/model1_generalizer.py:118-122`, `train.py:126-150` | bug (shared, diagnostics only) | Not fixed: `model1_generalizer.py` runs as a subprocess, so the fix changes no verdict and no gate. It is recorded for a planned change to that module. [ambigious] [need revision] |
| S7 | DATA-CX-02: oracle labels are chosen and scored on the same jitter-0 ray grid. | audit `:278-284`, `:913` | applies to every idea here; its effect is rated per idea below | 56: confirmation idea 62 re-scores on fresh rays. 14: `--jitter-seed` would be needed (ungated, see 14). |
| S8 | CPP-CX-03: the cost proxy is not validated against wall clock at decision margins. | audit `:304`, `:909` | every PASS here is a proxy-cost statement | Recorded. No PASS here claims time. Idea 58 already tested 56 in wall clock and failed. |

## 09 recursive_node_wise_predictor

- **Gate** (`scripts/run_flow.py:46-47`, `README.md:15`): for every seed, pooled depth-2 model cost / pooled depth-2 heuristic cost (longest axis, t = 0.5) on the held-out views < 1.0. GateSpec `run_flow.py:51-56`, `baseline_nested=False`. They match.
- **Results** (60 held-out views per seed). The CIs are a paired view bootstrap with 20,000 resamples (reviewer script `scratchpad/ci09.py`).

| seed | pooled ratio | 95 % CI | views where model < heuristic |
|---|---|---|---|
| 1337 | 0.93673 | [0.9191, 0.9536] | 55/60 |
| 7 | 0.93216 | [0.9157, 0.9482] | 51/60 |
| 42 | 0.93441 | [0.9156, 0.9523] | 51/60 |

- **Does the margin hold at 60 views?** Yes. Each seed sits 6.3-6.8 points under 1.0, and the joint worst-seed 99.9th percentile is 0.963. A 256-view sample would narrow the CI by about ×0.48, so it would not plausibly flip.
- **Baseline and leakage:** the heuristic is model-free and outside the model's choices (the model loses to it on 5-9 views). The held-out views are a fixed `SPLIT_SEED` permutation; training never reads them, and there is no early stopping. The 120-epoch setting was tuned on views carved from training.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 09-1 | The integrity view count is 240, but 60 views are scored | S4 | bug (shared) | BLOCKED (S4) |
| 09-2 | 60 held-out views < 256 | CIs above | gate-design flaw (owner round 7 item 1) | Confirmation idea **59**: 1024 views, 256 held out, same gate |
| 09-3 | Held-out views sit between training views on one orbit of one mesh; seeds change only the initialisation | `tools/training/train_recursive_predictor.py:174` | gate-design flaw (scope) | Recorded. A spatially blocked split was not added to 59, because the owner's rule changes only the view count. [ambigious] [need revision] |
| 09-4 | Weak baseline: the midpoint rule loses about 2 % to a constant root, so the PASS does not show that view conditioning helps | `03_audit/headroom_audit.md` | gate-design flaw (too weak for the idea's claim) | 59 reports a training-chosen best constant tree (reported only) |
| 09-5 | True-leaf depth-2 cost, not a deployable tree; with SAH completion it is 1.017-1.021 × SAH | `tools/bench/recursive_eval.cpp:605-614` | gate-design flaw (metric) | Corrected 2026-11-08: 59 does not report this ratio. The figure is H0 / SAH from ideas 47 and 61 (idea 09's recipe, SAH below), 1.017-1.021 in their verdicts. Neither 09 nor 59 records a ratio to SAH. |
| 09-6 | Stale docs: README body, plan and `configs/flow.yaml` still state the old depth-1 gate, 48 views and 60 epochs | `README.md:55-58,104`, `configs/flow.yaml:11-16` | harmless (the code and verdict follow the new gate) | README note added |

**Bottom line: the PASS stands, with caveats.** The model robustly beats a weak midpoint heuristic, in proxy cost, on true-leaf depth-2 trees, within one orbit.

## 14 per_view_structure_selection

- **Gate** (`scripts/stage_report.py:46-50`): G1, at least 7 of the 10 applicable entrants are Ok; G2, the report is written with a view-dependence index (VDI). GateSpec `stage_report.py:52-61`; the test `test_declared_gate_text_matches_spec` checks that they match.
- **Result:** 8 of 10 entrants Ok plus the report. Octree and kdtree are refused at export (`src/spatial/StructureExporters.cpp:69,87`). The margin is one entrant, and it counts the reference rows bruteforce and nosp-oracle.
- **Claim:** coverage only (`README.md:25`). The VDI 0.4962, oracle gain 4.369 % and uniform-grid's 50.38 % share are ungated findings.
- **In-sample noise:**
  - Winners are chosen and scored on the jitter-0 grid (`src/tools/StructSelectMain.cpp:296`), and the tool has no jitter flag.
  - With a dead band the VDI is 0.455 at 0.5 % and 0.346 at 2 %.
  - 4.312 of the 4.369 pp of gain comes from views with a gap of at least 2 %, so the winner's curse costs about 0.1 pp or less.
- **Time pricing:** re-pricing the 6000 views with idea 55's per-entrant ns per composite unit makes flatbvh-sah the global best. Uniform-grid's share then drops from 50.38 % to 0.9 %, the gain to 1.90 % and the VDI to 0.445. Time and proxy winners agree on 45.7 % of views.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 14-1 | The vendored axis hint (S1): tinybvh supplies 0.072 of the VDI and 0.70 pp of the gain through the octant artifact | S1 | bug | Fixed; 14 re-run (Results) |
| 14-2 | The proxy charges a grid cell step as one box test; time pricing flips the global best | `include/nosp/spatial/GridDdaTraversal.hpp:16-25`; `playground/_output/55_speed_quality_pareto_policy/full/verdict.json:25-37` | gate-design flaw (ungated finding not supported by the metric) | Recorded; no confirmation idea (round 7 gates, item 7) |
| 14-3 | Winners are chosen and scored on the same rays | `src/tools/StructSelectMain.cpp:296,117-119` | gate-design flaw (in-sample; bounded, see above) | Recorded; needs an owner-declared VDI gate (item 7) |
| 14-4 | G1 is coverage only, fixed by exporter code; its margin of 1 depends on the reference rows | `stage_report.py:197-204` | gate-design flaw (disclosed in the README) | Recorded |
| 14-5 | nosp-oracle row hard-coded Ok | S2 | bug (latent) | Fixed |
| 14-6 | `summarize` may choose nosp-oracle as global best | S3 | bug (latent) | Fixed |
| 14-7 | Vendored builds ignore the shared leaf and bin config; no equal-leaf table | `entrants.csv` | harmless (declared; none is the global best) | none |
| 14-8 | README says "9 of 11 entrants Ok" (it is 8 of 10 plus the report); the ray-clamp comment says [8,128] (it is [16,128]) | `README.md:36,102`; `run_flow.py:35` vs `StructSelectMain.cpp:135` | harmless | README note added; the `run_flow.py` comment is left alone, because editing the script would stale the verdict for a comment |

**Bottom line: the coverage PASS stands.** Its headline numbers are proxy-unit, in-sample, and were partly distorted by S1. The re-run gives the corrected numbers.

## 23 axis_split_model1_hdc_3bands_confirm

- **Gate** (`scripts/run_flow.py:111-112`): for every seed, interleaved passes `nosp_eval` (in the code: etaPooled ≥ 0.85 and costRatio < 1; the text says "mean eta") and cap_holdout pooled eta > 0.514. GateSpec `run_flow.py:42-47`, min 8 units.
- **Results:** 8/8. Interleaved mean 0.877 (seed 303 is +0.003 over the bar, seed 505 +0.004). Cap mean 0.730, every seed worse than the test-picked constant cell by 1.06-2.02 % of C_SAH.
- **The finding that changes the reading:**
  - The same declared run **failed 7/8 on the other machine on 2026-10-18**: seed 303's cap was 0.446 (`.ignore/implementation/session_2026-10-16_findings.md:654-656`; `todo.md:153`).
  - The current PASS is the 2026-11-02/03/05 re-run on `amd-5900hs-laptop`. Same dataset sha, configs and seeds; the epoch-1 losses agree to 1e-8, and the runs diverge after about epoch 20 (floating-point rounding).
  - Within one machine, training is deterministic.
  - The per-seed pass rate is 28/32 on each machine, so P(8/8) ≈ 0.34. Idea 21, which 23 confirms, now fails 7/8.
- **Seeded permutation (`tools/training/dataset_preprocessor.py:552`):** it never runs here. `NumpyDataLoader` and `make_dataloader` are called only from `tools/training/tests/test_preprocessor.py`. Training uses a torch DataLoader that shuffles the training split only (`nosp_train/model1.py:259-266,855-857`). Export is sequential under `eval()` and `no_grad` (`export_predictions.py:235-268`). `nosp_eval` looks views up by id. No evaluated number depends on order.
- **Seeds are fresh vs 21** (disjoint sets). The diff with 21 is the docstring, the seed list and a launcher comment only.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 23-1 | The declared run failed 7/8 on the original machine; the PASS is a re-run on new hardware. Each seed's cap result is chaotic in rounding, and P(8/8) ≈ 0.34 | above | gate-design flaw (sample too small for a per-seed "every" gate under this variance) | Confirmation idea **63**: 8 fresh seeds, same gate. The other machine's side is the owner's. The owner should revisit `owner_decisions.md:52` ("idea 23's valid PASS settles it"). [ambigious] [need revision] |
| 23-2 | A zero-parameter 1-NN reaches interleaved 0.9265, above every seed | reviewer script `scratchpad/knn_eta2.py` | gate-design flaw (no baseline outside the model on eta) | Recorded; a kNN eta baseline is not part of the owner's round 7 rule, so 63 keeps the gate |
| 23-3 | The cap labels are almost one value (Y on 900/900, t = 0.94 on 847/900); every seed loses to the test-picked constant | `06_eval/seed*_cap_holdout.md` | gate-design flaw | Recorded |
| 23-4 | The gate text says "mean eta"; the code uses etaPooled plus costRatio < 1 | `run_flow.py:20,111`; `src/spatial/HeadroomEvaluator.cpp:146-151` | bug (gate wording; the decision follows "passes nosp_eval") | README erratum added; the scripts are not edited (that would stale the verdict) |
| 23-5 | Provenance gap for subprocess Python | S5 | bug (shared) | BLOCKED (S5) |
| 23-6 | Last-epoch acceptance metrics | S6 | bug (shared, diagnostics) | S6 |
| 23-7 | All seeds share one dataset and one test set | `03_train/*.log` | gate-design flaw (pseudo-replication, minor) | Recorded |
| 23-8 | `CAP_ETA_MIN = 0.514` is stale; idea 18's current mean is 0.371 | `run_flow.py:40` | harmless (stricter) | none |

**Bottom line: the PASS does not mean what it claims.** The run is legitimate and has no leakage, but it is about a 1-in-3 draw that failed on the other machine.

## 24 axis_split_model1_hdc_3bands_ensemble

- **Gate** (`scripts/run_flow.py:183-184`): for every ensemble of 4, the same two criteria as 23. GateSpec `run_flow.py:43-49`, min 4 units. Members, seeds, K and the combining rule were declared before the first run.
- **Results:**
  - 4/4. Interleaved: E3 is +0.006 over the bar. Cap: 0.631-0.767.
  - On cap, each ensemble scores **below its members' mean, 4/4**. On interleaved the ensembles rescue 2 failing members.
  - On the other machine, 2026-10-18: **FAIL 3/4** (E4 cap 0.390).
- **Seeded permutation:** never runs here (same reasoning as 23). The ensemble offset equals the members' mean to within 7.5e-7.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 24-1 | The declared run failed 3/4 on the original machine; P(4/4) ≈ 0.59 at the pooled rate | findings `:679-681`; `todo.md:154` | gate-design flaw (sample too small; machine-dependent) | Confirmation idea **64**: 8 fresh ensembles, same gate. The other machine's side is the owner's. [ambigious] [need revision] |
| 24-2 | The gate does not test the claim ("averaging targets the seed failures"): on cap the ensembles are below their members | `10_member_comparison/member_comparison.md` | gate-design flaw | 64 reports the member comparison |
| 24-3 | Rows 23-2 to 23-7 apply unchanged | as 23 | as 23 | as 23 |
| 24-4 | Stale baseline description in the GateSpec docstring | `run_flow.py:5-6,48-49` | harmless (the criteria are absolute) | README note added |

**Bottom line: the PASS does not mean what it claims.** Ensembling makes interleaved more robust (8/8 ensembles pass on both machines), but "every ensemble also clears cap" failed on the original machine.

## 43 recursive_node_wise_rollback

- **Gate** (`README.md:15`, `run_flow.py:50`, `configs/rollback.json:11`): for every seed, pooled learned-rollback cost / pooled no-rollback cost at depth 3 on the held-out views ≤ 0.99. GateSpec `run_flow.py:52-59`, `baseline_nested=True`. They match.
- **Results** (60 held-out views; view bootstrap, reviewer script `scratchpad/r43.py`):

| seed | learned / no-rollback | 95 % CI | learned / SAH (95 % CI) | views worse than no-rollback | learned tree = SAH tree |
|---|---|---|---|---|---|
| 1337 | 0.97009 | 0.9660-0.9741 | 0.99929 (0.9986-0.9998) | 0/60 | 51/60 |
| 7 | 0.97272 | 0.9691-0.9765 | 0.99944 (0.9988-0.9999) | 4/60 | 53/60 |
| 42 | 0.97074 | 0.9665-0.9748 | 0.99959 (0.9985-1.0005) | 0/60 | 54/60 |

- **Can rollback do worse than its baseline at all?** Yes; it is not guaranteed by construction.
  - The gated arm's decision comes from a learned head on step-graph features. The docstring of `learned_rollback` says "No ray is traced" (`scripts/train_rollback.py:243-252,118-127`).
  - The head is trained on training views only (`run_flow.py:210-221,261-266`) and scored on held-out views (`run_flow.py:285,291-292`). Seed 7 loses on 4 views.
  - Only the oracle arm uses the scored rays' cost table (`run_flow.py:288-289`), and it is reported, not gated.
- **But the baseline is weak:**
  - The no-rollback tree costs 1.027-1.030 × SAH.
  - Collapsing the root gives the SAH tree, so a fixed "always collapse the root" rule passes too (0.971 / 0.973 / 0.971). The head learned close to that rule (51-54 root collapses of 60).
  - Against SAH the learned arm gains 0.04-0.07 %, and seed 42's CI includes 1.0.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 43-1 | The baseline is a tree worse than SAH, and SAH is one of the arm's own choices, so a fixed rule passes | `README.md:58`; `scripts/rollback_oracle.py:5-8`; `07_score_arms/seed1337_learned.md` (costRatio 0.999294) | gate-design flaw (passable with no learning) | Confirmation idea **60**: the same ≤ 0.99 every-seed gate against SAH, 1024 / 256 views, 120 epochs |
| 43-2 | The base model trained 60 epochs while idea 09 (the declared "control") moved to 120 on 2026-11-05, before 43's run; an undertrained base widens the deficit that rollback recovers | `run_flow.py:390-391` (before the fix); `09/scripts/run_flow.py:76`; audit TRAIN-41-01, CHAIN-02 (`:548`) | bug (the code does not do what its own comment declares) | **Fixed** in commit 65042951 (epochs 120, test `test_the_base_model_trains_with_the_controls_settings`); 43 re-run. [ambigious] [need revision]: changed after the results, but it restores the flow's declared intent and strengthens the baseline, which makes the gate harder |
| 43-3 | The oracle arm is in-sample and cannot lose | `run_flow.py:288-289` | harmless (declared, not gated) | none |
| 43-4 | Head labels are in-sample on a 64-ray grid (DATA-CX-02, DATA-46-01) | `run_flow.py:210-221` | harmless (the 2.7 % gap is far above the label noise) | none |
| 43-5 | The seeds share one dataset and split (60 distinct views); the split is not blocked | `run_flow.py:164-169` | harmless (CI upper bound 0.9765) | none |
| 43-6 | "Head fired" counts nodes inside subtrees that were already collapsed | `train_rollback.py:251` | harmless (reporting) | none |
| 43-7 | The integrity check hides "240 views < 256" behind "baseline nested" | S4 | bug (shared) | BLOCKED (S4) |
| 43-8 | Stale README: "no full run", "Results: None", "the control's" epochs | `README.md:36,100,128-130` | harmless | README updated with the results |

**Bottom line: the PASS stands only in the literal sense.** The gate was met and could have failed. But the gain is the base tree's deficit to SAH; it says nothing in favour of learned rollback.

## 47 hybrid_global_local_split

- **Gate** (`README.md:85`, `run_flow.py:47-48`): for every seed, pooled H1 / H0 on held-out views ≤ 1.0 and pooled H1 / depth-2 heuristic < 1.0. GateSpec `run_flow.py:50-59`. They match.
- **Results** (60 held-out views; fixed root Y, t = 0.44; reviewer scripts `scratchpad/ci47.py`, `ci47b.py`):

| seed | H1/H0 | 95 % CI | H1/heuristic | 95 % CI | H1/SAH | H2/H1 (oracle root) |
|---|---|---|---|---|---|---|
| 1337 | 0.99292 | [0.98776, 0.99792] | 0.98632 | [0.9823, 0.9903] | 1.0132 | 0.99628 |
| 7 | 0.99346 | [0.99021, 0.99672] | 0.98397 | [0.9799, 0.9879] | 1.0108 | 1.00052 |
| 42 | 0.99331 | [0.98998, 0.99660] | 0.98691 | [0.9835, 0.9902] | 1.0138 | 0.99410 |

- **Margin at 60 views:**
  - Joint bootstrap P(fail) is 0.0019, so view sampling would not plausibly flip it.
  - But the 0.7 % margin is the same size as the effect of the H0 training bug (47-1).
- **Baseline:** H1 cannot fall back to H0 or to the heuristic, and the root is chosen from training views only (`run_flow.py:166`).

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 47-1 | H0 is declared "idea 09's recipe, unchanged" but trained 60 epochs, while 09 uses 120. Axis accuracy is 0.593-0.621 vs 09's 0.643-0.650; under-training hurts H0 (which must also learn the root) more than H1 | `run_flow.py:371-372` (before the fix); `09/scripts/run_flow.py:76`; `03_train_control/train_seed1337.log` | bug | **Fixed** in commit 65042951 (epochs 120, test `test_h0_trains_with_the_controls_settings`); 47 re-run. [ambigious] [need revision] as 43-2 |
| 47-2 | The gate cannot separate "the root needs no view dependence" from "H0's learned root is poor"; the oracle per-view root H2 beats H1 on 2/3 seeds | table above | gate-design flaw | Confirmation idea **61**: 1024 / 256 views, H0 at 120 epochs, same gate, H2 reported |
| 47-3 | Pseudo-replication: all seeds share the root, views and labels (H1/H0 seed range 0.0005) | `run_flow.py:162-172` | gate-design flaw (minor) | Recorded |
| 47-4 | 60 held-out views < 256 | joint P(fail) 0.0019 | gate-design flaw (owner round 7 item 1) | 61 |
| 47-5 | A 0.7 % proxy margin with no timing check (CPP-CX-03) | S8 | gate-design flaw for any runtime reading | Recorded |
| 47-6 | SAH is not part of the gate; H1 costs 1.011-1.014 × SAH | `10_summary/gate_summary.md` | harmless (declared; owner recorded "not adopted") | none |
| 47-7 | Stale docs ("no full run", PROVISIONAL) | `README.md:37,105-107`; `run_flow.py:18,61` | harmless | README updated with the results |
| 47-8 | The audit's DATA-38-02 premise ("control 09 passed on 6 shells") is wrong: 09's gate uses the single-radius `trees.hier`, byte-identical to 47's (sha256 `474db98c…`) | both `trees.hier` | harmless (audit text error) | Noted here |

**Bottom line:** in the narrow reading ("a fixed root is no worse than 09's 60-epoch learned root"), the PASS stands. The catalog claim needs the 120-epoch re-run and confirmation idea 61.

## 56 classifier_vs_sah

- **Gate** (`README.md:15`, `run_flow.py:73-75`): for every seed, on the held-out unseen directions, three criteria:
  - pooled classifier / SAH < 1;
  - the upper bound of its 95 % direction-bootstrap CI < 1;
  - the CI upper bound of classifier / best-constant < 1.
- GateSpec `run_flow.py:77-88`; it matches one-to-one.
- **Results** (cap_holdout: 972 views, 162 directions; reviewer scripts `scratchpad/decomp56.py`, `extra56.py`, `const56.py`):

| seed | clf/SAH [CI] | clf/const 73 [CI] | picks = SAH | saving from non-SAH picks: gain / loss / net (% of SAH) | clf / cell 18 (best fixed plane in hindsight) |
|---|---|---|---|---|---|
| 1337 | 0.99459 [0.99370, 0.99543] | 0.99501 [0.99398, 0.99598] | 0.2 % | 0.637 / 0.097 / 0.541 | 1.00056 |
| 7 | 0.99641 [0.99549, 0.99730] | 0.99683 [0.99578, 0.99782] | 0.1 % | 0.553 / 0.194 / 0.359 | 1.00239 |
| 42 | 0.99773 [0.99664, 0.99890] | 0.99814 [0.99696, 0.99937] | 0.2 % | 0.497 / 0.270 / 0.227 | 1.00371 |

- **How much of the margin comes from picks equal to SAH?** None. 1-2 views per seed reproduce SAH's partition, and they contribute 0.0000 %. The whole saving comes from non-SAH picks that beat SAH.
- **Is SAH being a candidate a problem?** No.
  - SAH's root is centroid-binned, while the cells sit on a 51-step lattice, so SAH is reproduced on 11.8 % of views at most and never as the oracle.
  - The "nested" flag rests only on the rejected-pick fallback, which fired 0 times.
  - The gate can fail: 31-37 % of picks are worse than SAH, and seed 42 clears criterion 3 by only 0.0006.
- **Held out:**
  - Cap directions satisfy y > 0.7, and a training direction inside the cap would refuse the run (`run_flow.py:216-219`).
  - There is no checkpoint selection (`train_surrogate.py:100-121`).
  - The constant cell and pose normalisation come from training rows.
- **Seeded permutation:** `dataset_preprocessor.py:552` is never executed by 56. The shuffles that do run (`train_surrogate.py:165-176`) order training minibatches only. Picks are a deterministic argmax.

| # | issue | evidence | rating | action |
|---|---|---|---|---|
| 56-1 | Picks are scored on the same jitter-0 grid the labels came from, and the gain (0.23-0.54 %) is smaller than the per-view re-jitter regret (p95 1.05-2.39 %) | `src/spatial/PredictionEvaluator.cpp:484`; `BatchDataCollector.cpp:374-380`; audit DATA-CX-02 | gate-design flaw | Confirmation idea **62**: idea 56's recorded picks re-scored on 4 fresh jitter grids, same three criteria |
| 56-2 | Criterion 3's constant is one training-chosen cell; the classifier does not beat cell 18 (best fixed plane in hindsight) | `extra56.py` | gate-design flaw | Recorded; 62 reports cell 18 (reported only, since it is chosen in hindsight) |
| 56-3 | Thin margin on seed 42 (criterion 3 cleared by 0.0006) | `verdict.json` | gate-design flaw (sample) | Covered by 62 |
| 56-4 | The arm and cap were chosen after idea 51's cap result; the gate directions are 1-3° from 51's | `plan:19,36,43-45` | gate-design flaw (not an independent test) | Recorded; a different region or mesh would be a new owner gate. [ambigious] [need revision] |
| 56-5 | Proxy-only; idea 58's wall-clock test failed, and inference costs more than the gain | S8; idea 58 | harmless for the declared claim | Recorded (56 = proxy-only PASS, round 4) |
| 56-6 | The "baseline nested" REVIEW | `run_flow.py:84`; `PredictionEvaluator.cpp:504-509` | harmless (0 rejected picks; SAH-equal picks contribute nothing) | none |
| 56-7 | The rule-9 hit at `dataset_preprocessor.py:552` | above | harmless (never called) | none |
| 56-8 | Stale README and plan text ("no full run", "Results: None") | `README.md:38,99-101`; `plan:4` | harmless | README updated with the results |

**Bottom line: the PASS stands, with caveats.** It is a proxy-cost result on the label rays' own grid, it does not beat the best fixed plane in hindsight, and it is thin on seed 42. Confirmation idea 62 tests it on fresh rays.

## Results

Logs: `.ignore/review/reruns_2026-11-07/<idea>.log`. They are on this machine only: `*.log` is in the owner's global gitignore. The verdicts, preflight records and saved verdict copies in that folder are committed. Every re-run is `run_all.bat --force` (full), one at a time.

**Batch 1: the `nosp_structsel` ideas after the S1, S2 and S3 fixes (2026-11-07, 20:25-21:56Z).**
- **14: PASS → PASS (9/11).** 8 of 10 applicable entrants Ok plus the report, as before. The ungated findings moved: VDI 0.4962 → 0.3955, oracle gain 4.369 → 5.693 %; tinybvh now wins 60.45 % of views and uniform-grid 35.48 %. The tinybvh octant artifact (S1) is gone, so the VDI no longer carries it.
- **40: FAIL → FAIL (0/6). 46: FAIL → FAIL (0/6).**
- **44: FAIL 0/6 → FAIL**, now at its pre-check: on the three cap_holdout units no arm can reach 0.985 of the global best even with a perfect choice.
- **45: FAIL → FAIL** at its pre-check (switch rate 0.00516 → 0.00245, both below 0.05).
- **55: the first re-run stopped with ERROR** (`.ignore/review/reruns_2026-11-07/55.stale_timer.verdict.json`, log `55_speed_quality_pareto_policy.stale_timer.log`): "bvh-index: the timer's composite differs from the sidecar's by 1.15e+00". The idea's own timer `spp_build_timer.exe` was built on 2026-11-05, before the S1 fix, so it traced the old child order while the rebuilt `nosp_structsel` traced the new one. The flow's own consistency check caught it. That is a stale binary, not a verdict. Only `spp_build_timer` was rebuilt: sha256 bc31659d… → 6c16535a…, and no other binary changed. 55 then ran again behind the preflight retry (below).
- **55, second re-run: INCOMPLETE** (exit 3, `playground/_output/55_speed_quality_pareto_policy/full/verdict.json`, 22:06Z). The preflight passed before the timing, but the flow's load check during the timing found 25.5 % foreign load (limit 8 %; node 111.4 %, grep 93.6 % and node 47.2 % of a core) and kept no number. The load was most likely this agent's own session working while 55 timed. The flow's own instruction is "Re-run on a quiet machine: only the timing and what follows it run again", so it runs a third time alone after batch 2, with no other work during the timing. INVALID timing is not a verdict, so this is not a retry for a different result.
- **Link fix (commit d9cfb700).** CI run 42413332095 on b75ee450 failed in the GCC job: 9 targets compile `BVHIndex.cpp` or `TinyBVHIndex.cpp` on their own source lists, without `StructureExporters.cpp`, and could not link `AssignNearFirstHints`. The function is now `inline` in `StructureExporters.hpp`, with the same body. The local MSVC binaries recorded by the re-runs (`nosp_structsel`, `spp_build_timer`) were linked from the out-of-line definition at 60b58b2e. Their code is the same function, so they were not rebuilt; rebuilding them would change their sha256 and flag every structsel idea again for no change in behaviour.

**Batch 2: the epochs re-runs and the confirmation ideas (sequential, from 22:06Z).**

| idea | old verdict | new verdict | key numbers (old → new) | verdict.json |
|---|---|---|---|---|
| 43 | PASS 3/3 | **PASS 3/3** | learned / no-rollback 0.97009, 0.97272, 0.97074 → 0.97557, 0.97659, 0.97911 (seeds 1337, 7, 42; gate ≤ 0.99) | `playground/_output/43_recursive_node_wise_rollback/full/verdict.json` |
| 47 | PASS 3/3 | **PASS 3/3** | H1 / H0 0.99292, 0.99346, 0.99331 → 0.99001, 0.99198, 0.98935; H1 / heuristic 0.98632, 0.98397, 0.98691 → 0.98431, 0.98224, 0.98170; H1 / SAH (reported) 1.0132, 1.0108, 1.0138 → 1.0111, 1.0090, 1.0084 | `playground/_output/47_hybrid_global_local_split/full/verdict.json` |
| 62 (confirms 56) | idea 56: PASS 3/3 | **PASS 3/3** | re-jittered clf / SAH 0.99467 [CI upper 0.99549], 0.99637 [0.99723], 0.99777 [0.99893]; clf / constant CI upper 0.99605, 0.99777, 0.99943; label grid 0.99459, 0.99641, 0.99773 (972 views) | `playground/_output/62_classifier_rejittered_rays/full/verdict.json` |
| 59 (confirms 09) | idea 09: PASS 3/3 | **PASS 3/3** | model / heuristic at 256 held-out views: 0.93939, 0.93248, 0.93856 (idea 09 at 60 views: 0.93673, 0.93216, 0.93441) | `playground/_output/59_recursive_node_wise_confirm/full/verdict.json` |
| 61 (confirms 47) | idea 47: PASS 3/3 | **PASS 3/3** | H1 / H0 0.98987, 0.99177, 0.99081; H1 / heuristic 0.98103, 0.98193, 0.98197 (256 held-out views); H1 / SAH (reported) 1.0102, 1.0111, 1.0112 | `playground/_output/61_hybrid_root_confirm/full/verdict.json` |
| 60 (confirms 43) | idea 43: PASS 3/3 (vs no-rollback) | **FAIL 0/3** | learned rollback / SAH 1.00000, 0.99969, 0.99986 (gate ≤ 0.99). Learned / no-rollback 0.97502, 0.97662, 0.97326 would still pass idea 43's gate, but SAH / no-rollback alone is 0.97502, 0.97692, 0.97339: the fixed collapse-to-SAH rule gives all of it. **Idea 43's PASS does not survive a baseline outside the model's choices.** | `playground/_output/60_rollback_vs_sah/full/verdict.json` |
| 63 (confirms 23) | idea 23: PASS 8/8 | **FAIL 6/8** | seed 1303 fails nosp_eval on interleaved (cap eta 0.5553); seed 1606 cap eta −0.3652; the other six pass (cap eta 0.545-0.776). **Idea 23's PASS does not reproduce on fresh seeds**, as the other machine's 7/8 already suggested. | `playground/_output/63_hdc_3bands_fresh_seeds/full/verdict.json` |
| 64 (confirms 24) | idea 24: PASS 4/4 | **FAIL 7/8** | second full run (after the `[Errno 22]` ERROR): ensemble E7 cap pooled eta 0.3959 (gate > 0.514); E1-E6 and E8 have cap eta 0.5628-0.7983; every ensemble passes interleaved nosp_eval. **Idea 24's PASS does not reproduce on fresh seeds.** | `playground/_output/64_hdc_ensemble_fresh_seeds/full/verdict.json` |

**55, third attempt: BLOCKED** (2026-11-08, 01:35-02:05Z). This was a timing-only resume, with no other work by this agent during it. All 40 preflight tries in 30 min were refused: P4 foreign CPU load was 10.6-63.8 % against the limit of 8 %, from chrome, node and Antigravity IDE, none of them part of this run. As the goal requires, the step is recorded **BLOCKED**, with the preflight records in `.ignore/review/reruns_2026-11-07/55_speed_quality_pareto_policy.log` and `rerun55_preflight.{json,md}` (the last try). The verdict on disk stays the second attempt's flow-written **INCOMPLETE** (timing INVALID, exit 3). The old verdict was FAIL 0/3, and no new verdict replaces it. To finish, the owner runs `playground\55_speed_quality_pareto_policy\run_all.bat` on a quiet machine; it resumes at the timing.

**64, first full run: ERROR** (exit 1; `.ignore/review/reruns_2026-11-07/64.errno22.verdict.json`, log `64_hdc_ensemble_fresh_seeds.full.errno22.log`). The interleaved half finished (32 seeds, 78 min). Then the first cap_holdout seed died with `[Errno 22] Invalid argument` when it overwrote `checkpoints/best.npz`, a file it had already written several times (`np.savez`, `tools/training/nosp_train/experiment.py:408`). This is a transient Windows write error, most likely another process holding the file. It is an environment failure, not a verdict, so the flow ran once more from the train stage. [ambigious] [need revision]: one re-run after an ERROR is the conservative reading of "never retry a run hoping for a different result", which is about verdicts.

**64, second full run: FAIL 7/8** (exit 4, 2026-11-08 04:27Z, log `.ignore/review/reruns_2026-11-07/64_hdc_ensemble_fresh_seeds.full.log`). The run resumed at the train stage and finished without error. E7 (seeds 2025-2028) has cap pooled eta 0.3959.

**55, fourth attempt: BLOCKED, no verdict written** (2026-11-08, 07:47-07:50Z, commit 390bb604, one run as the owner's goal set it, on a machine the owner had cleared). Old verdict FAIL 0/3; on disk INCOMPLETE (timing INVALID, 2026-11-07 22:06Z); new verdict: none. The preflight was refused twice (10.7 %, chrome; 14.7 %, Taskmgr) and passed on try 3 at 1.9 %. The flow skipped stages 1-6, entered the timing stage and exited 1 within 2 minutes, with no traceback and nothing written: `verdict.json` and `state.json` keep their 2026-11-07 content, and `07_timing/preflight.json`, the stage's first write, was not rewritten, so `spp_build_timer` never started. Every failure path of the flow writes a verdict (`playground/_shared/pipeline.py:295-302`) or prints a traceback, and `hardware_check` has no exit call (`playground/51_cost_model_distillation/scripts/quiet_timing.py:47-62`). The evidence fits the process being ended from outside: Task Manager's End task exits with 1, and the owner was closing programs in that window. That is unproved. There is no code cause to fix, so under the goal it is recorded BLOCKED and was not re-run. Records in `.ignore/review/reruns_2026-11-07/`: `rerun55_preflight.{json,md}` and `rerun55_preflight_after.{json,md}` (both PASS, this attempt), `blocked_rerun55_preflight.{json,md}` (attempt 3), `55.blocked_incomplete.verdict.json`; the log is local only. The `rc=0` on the launcher script's last line is wrong (it reads `$?` after `$(date)`); the wrapper's `DONE rc=1` is the real exit code. [ambigious] [need revision]

**55, fifth attempt: FAIL 0/3** (exit 4, 2026-11-08 08:13Z, commit 506964b2, `playground/_output/55_speed_quality_pareto_policy/full/verdict.json`). Attempt 4 never reached a measurement, so the owner approved one more run (multiple choice, 2026-11-08). Old verdict FAIL 0/3; INCOMPLETE on disk before this run; new verdict **FAIL 0/3**. The preflight passed on the first try. The pooled policy time / best single structure was 1.00045 at each of the 3 budgets (worst scored cell; the gate needs <= 0.985), so 0/3 budgets pass. The timing was valid: load 1.8 % before and 0.4 % after. A per-view build-versus-trace policy does not beat the best single structure inside any budget. Records: `rerun55_preflight.{json,md}`, `rerun55_preflight_after.{json,md}` (this attempt), `attempt4_rerun55_preflight*.{json,md}` (attempt 4). This is final and will not be re-run.

## Graduation (2026-11-08, owner round 8)

The confirmed winners and their confirmation ideas were copied, frozen, into `winning_ideas/` with all of their full-run data: 09 with 59, 14, 47 with 61, and 56 with 62. Each copy has a `GRADUATION.md` with its source commit, verdict, integrity and evidence, and a `MANIFEST.sha256` that `tests/lint/test_winning_ideas.py` checks. Each playground source keeps a `GRADUATED.md`. Index: `winning_ideas/README.md`. 23, 24 and 43 did not graduate.
