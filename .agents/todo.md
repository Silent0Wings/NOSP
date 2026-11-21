# NOSP Agent Backlog & Operating Directives (`.agents/todo.md`)

> **CRITICAL ARCHITECTURAL DIRECTIVE: C++20 ZERO-ALLOCATION & ORACLE PARITY**
> All agents working on the NOSP repository must adhere to the zero-allocation hot path invariant and 100% oracle parity requirement against `BruteForceIndex`. Under no circumstances should an agent create loose source files at the repo root or outside sanctioned directory roles (`src/`, `include/nosp/`, `tools/training/`, `assets/`, `tests/`).
> All documentation, task breakdowns, implementation plans, and commit messages must be authored in English only.

---

## Active Operational Directives

1. **Four-Way Traceability Lifecycle**:
   `architectural_solution.md` $\to$ `.ignore/todo/todo_*.md` $\to$ `.ignore/implementation/plan_*.md` $\to$ `src/` & `include/nosp/`.
   Never implement a feature without an approved plan or a tracked todo entry.

2. **Domain File Ownership**:
   Always assign new tasks to their designated subcategory backlog file:
   - [todo_camera_rig.md](../.ignore/todo/todo_camera_rig.md): Viewpoint sampling, Fibonacci spiral, pose serialization.
   - [todo_spatial_splitting.md](../.ignore/todo/todo_spatial_splitting.md): Mesh slicing, BVH builders, spatial baselines, tree compression.
   - [todo_models_ml.md](../.ignore/todo/todo_models_ml.md): PyTorch models, ONNX export, training pipelines, ablations.
   - [todo_raylib_integration.md](../.ignore/todo/todo_raylib_integration.md): Instanced rendering, ONNX runtime bridge, HUD, gizmos, interactive demos.
   - [todo_benchmarking.md](../.ignore/todo/todo_benchmarking.md): Google Benchmark, comparison harness, Tracy hooks, RenderDoc validation, reports.

3. **Multi-Agent Disjoint Partitioning**:
   When dispatching parallel tasks to multiple agents, strictly partition file ownership so no two agents edit the same header, source, or test file concurrently.

---

## Active Open Task Tracking (Modular Parallel Slices)

### 🔥 Failed-Idea Audit Follow-ups (opened 2026-11-07, HIGH PRIORITY)
Source: [`.ignore/audit/audit_2026-11-07_032828.md`](../.ignore/audit/audit_2026-11-07_032828.md). Finding ids, file:line evidence and the verification status of each item are in that file. Its "Severity corrections" section overrides the appendices. Nothing below has been fixed or run yet. Under the build-only rule, every run listed here needs the owner's go-ahead.

**Fixes for S0 defects (the recorded verdicts are invalid)**
- [ ] 🔥 **audit-11-per-domain-buckets** `[CPP-11-01]`: `PartitionerGradientLabeler.cpp:162` builds one bucket for the whole mesh, and `cellDomain_` is never read. So idea 11 (mesh chunks) never gave each chunk its own bucket. Fix: build one bucket per domain. Also pass `--baseline` (`[CPP-11-03]`, `11/run_flow.py:123`) and stop counting DROPPED as failing (`[CODE-11-02]`, `run_flow.py:159-160`). Then re-run idea 11.
- [ ] 🔥 **audit-30-acquisition-tie-break** `[CODE-30-01]`: `30/scripts/acquire.py:113,164-167`. The score saturates at the clip of 2.0, and `lexsort` then breaks ties by pool index. Acquisition degenerates into filling picks in id order (1094/1120 steps increase), and knn-vote does the same (`[CODE-30-02]`). Fix: a continuous score, a seeded tie-break, and a per-shell quota. Then re-run from the acquire stage.
- [ ] 🔥 **audit-family-grid-superset** `[CPP-CX-01]`: `SplitFamily.cpp:289-290,364-366`. The sweep families sample the world axes on a coarser offset grid (25 offsets over the centroid range) than `AxisFamily` (51 steps over the AABB, `:100-108`). As a result family 3 (0.969 %) loses to its own axis subset (1.231 %). Fix: give the axis members the axis grid, add a superset unit test (plan V3 was never implemented, `[CPP-04-03]`), and report incremental headroom. Then re-audit G1 for 04, and re-score 03, 05, 06 and 38.
- [ ] 🔥 **audit-cull-fully-inside-rule** `[CPP-CX-02]`: `CountedFrustumQuery.hpp:17-20` has no fully-inside shortcut, so brute force can never be beaten when the mesh is fully visible. Add a separately named rule, test it for oracle parity, and re-run W_cull for 10, 11, 12, 13, 25 and 52.
- [ ] 🔥 **audit-noise-aware-labels** `[DATA-CX-02]` `[DATA-29-01]`: labels are chosen and scored on the same jitter-0 ray grid (`BatchDataCollector.cpp:374-380`). Re-measuring the same pose gives a median noise-floor ρ of −0.44, so the ρ ≥ 0.97 pass sits below the noise. Use K-seed-averaged labels plus scoring on held-out rays, or a noise-aware pass rule in `EffectiveRetention` / `ComputeRetentionVerdict` (`PlaneRetentionProbe.cpp:114-144` already computes `noiseFloorRho`). Re-score 28, 29, 32 and 36 offline from the existing signal CSVs. This changes a gate, so it needs an owner decision (rule 4).

**S1 fixes in shared code**
- [ ] 🔥 **audit-recursive-trainer-epochs** `[TRAIN-TR-01]`: `train_recursive_predictor.py:313-318` does one full-batch step per epoch, with no schedule, no early stop and no validation selection. Idea 09 moved to 120 epochs (`bb392c21`), but 41, 42, 47, 48, 49, 50 and 54 are still at 60 (seed std 0.0187 vs 0.0023). Make them inherit 09's epochs and add a carved, spatially blocked validation set. Also zero-initialise idea 41's extra lanes over M0's weights so its arms are paired (`[MODEL-41-02]`, `train_memory.py:58-66`).
- [ ] 🔥 **audit-model1-cap-early-stop** `[TRAIN-18-03]` `[TRAIN-22-1]` `[TRAIN-18-01]`: cap_holdout early stopping selects on interleaved views outside the cap (`dataset_preprocessor.py:398`). The monitor caps degenerate cells at 10x while the loss masks them (`losses.py:414,486-494`), and `train.py:149` has no minimum-epoch guard. Some seeds keep their epoch-1 or epoch-11 checkpoint (18 s2024; 20 s7 and s1337). Fix: a validation band next to the cap, `min_epochs`, an EMA or grid-rounded monitor, and restore the best weights before `evaluate_test` (`[CODE-TR-06]`). Also set `lambda_mode: 0` / `lambda_depth: 0` in idea 01's configs (`[TRAIN-01-01]`, `model1.py:865`).
- [ ] 🔥 **audit-builder-cold-leaf-overfit** `[CPP-34/37-03]` `[CPP-37-01]`: with kMin=1, any node that no build ray reaches becomes a cold leaf of 16–64 triangles (`PathWeightedBuilder.cpp:441,446,452`; `34/DirectionalTreeBuilder.cpp:62-64`). Candidates are also built and selected on the same rays (`DsbCollect.hpp:209-219`). Fix: separate build and selection rays, `leafSizeCold = leafSize`, and kMin ≈ 16–64. Build each idea-37 variant from rays sampled over its whole cell. Affects 26, 34, 35 and 37.
- [ ] 🔥 **audit-57-cube-map-shells** `[CPP-57-1]` `[CPP-57-2]`: `BucketPartitionCache.cpp:146-168` labels each cell with the nearest direction taken across all 6 shells, ignoring distance, and ties are broken by float rounding. Suzanne's static and jitter paths therefore get the shell-0.6 bucket (estimated bucket/single ≈ 0.9985 once fixed). Fix: labelling matched to the shell, or summed cost per cell. Do it in a new idea folder and re-run the replay.
- [ ] 🔥 **audit-46-regret-arm** `[TRAIN-46-01]` `[TRAIN-46-03]` `[TRAIN-46-04]`: the expected-regret loss saturates (`selector_core.py:184-186`), both arms reuse lr and epochs tuned for CE, and per-view relative regret does not match the pooled gate. Use a soft-target CE on regret with per-arm tuning on an inner validation fold. Re-check the CE-arm choices in 40, 44, 45 and 53 afterwards.
- [ ] 🔥 **audit-54-threshold-grid** `[CODE-54-01]` `[TRAIN-54-01]` `[MODEL-54-01]`: with 3 members, dissent ∈ {0, 0.5, 1}, so thresholds 0.3 and 0.5 tie and part of the 0.2 sweep budget goes unused. E2 misses by only 0.0008. Pick the threshold by quantile to target a rate of about 0.18–0.20, train members bagged, and add a random-sweep control arm.
- [ ] 🔥 **audit-16-loss** `[TRAIN-16-1]` `[TRAIN-16-2]`: `oriented_bunny.py:201-239`. SmoothL1 with beta=1 leaves the offset term at 2.45 % of the loss, and the 525-entry cost vector goes unused. Switch to a 525-way expected-cost classifier with an abstain-to-SAH head, selected on validation pooled cost, over 3 seeds.
- [ ] 🔥 **audit-33-calibration** `[TRAIN-33-02]` `[DATA-33-03]` `[DATA-33-04]`: the conformal margin is pooled over cells, but coverage is judged per view. Grid labels depend on cell order (`SplatCutoffOracle.cpp:200-236`), and every scalar failure is at the poles (`feature_encoder.py:87`). Fix: per-view CQR with a pinball loss, an oracle with a budget per cell, and pole-safe features.
- [ ] 🔥 **audit-58-timing-power** `[INFER-58-01/02/03]` `[CPP-58-01]`: the same tree timed against itself drifts up to 0.38 %, and SAH timing moves 10.5 % between runs. The effect being tested is only 0.2–0.5 %. Fix: one interleaved multi-seed pass, `--schedule rounds`, a pinned thread, the A/A noise floor reported, and a power check before any gate. Also mark 58's FAIL as "unresolved".
- [ ] 🔥 **audit-evaluator-guards** `[CODE-EV-01]` `[CODE-EV-02]` `[DATA-EV-04]` `[CPP-SH-07]`:
  - nosp_eval turns a single rejected cell into etaPooled = −inf (`HeadroomEvaluator.cpp:45-47`).
  - Degenerate predictions are scored as SAH and are never gated.
  - Tree mode drops views silently.
  - family_root gates on `meanEta`, which uses an absolute epsilon of 1e-6.

  Fix: an SAH fallback for rejected cells plus a count, a `degenerateFrac` criterion, an `--expected-views` argument, and gating on etaPooled.
- [ ] 🔥 **audit-datagen-defaults-and-seed** `[DATA-DG-1]` `[DATA-DG-2]` `[DATA-PV-1]`:
  - An unlabelled view-depth record is written with finite defaults, while Python detects unlabelled rows with `isfinite` (`DatasetSchema.hpp:74,76`).
  - The `direction_yaw_pitch` quaternion has a ±q seam at yaw=±π (`CameraQuaternion.hpp:134,146`).
  - `--seed` is ignored, so all 5 seed datasets share one sha256. The READMEs of 28, 29, 32 and 36 still claim 3 independent datasets.

  Fix: write NaN for unlabelled records, use rot6d features, and either wire the seed through or relabel these as split seeds. Add an integrity check for identical dataset hashes across seeds.
- [ ] 🔥 **audit-pipeline-provenance** `[CODE-SH-03]` `[DATA-PV-4]` `[CODE-SH-05]` `[DATA-PV-2]`:
  - Stale stage folders are never cleared. This already misled one auditor.
  - `git_dirty` is always true, because the pathspec includes tracked `_output`.
  - Configs are not part of the code hash.
  - 08, 17 and 31 are not in the ledger. 17 and 31 use unstamped datasets from 2026-09-29.

  Fix: clear or archive stage dirs, narrow the pathspec, hash `configs/**`, and ledger every dataset.

**Gate design (owner decisions, rule 4)**
- [ ] 🔥 **audit-owner-55-baseline** `[CODE-55-02]`: idea 55's best-single baseline is chosen in hindsight on the held-out views. The deployable train-best baseline gives about 0.92 on the cap, which would pass. Decide which baseline gates. The result can be re-scored from `scores.json` with no run.
- [ ] 🔥 **audit-owner-26-53-lambda** `[CODE-26-02]` `[CODE-53-01]`: the flow requires a pass at λ=1, while plan :91 says no single λ decides. 53's tool verdict is PASS, so a literal reading makes 53 INCOMPLETE. Decide, then calibrate a physical λ (about 0.06x) and an N ∈ {32, 128} sweep for 26.
- [ ] 🔥 **audit-owner-45-precheck** `[CODE-45-01]`: the plan's rule of 5 % switches per frame depends on frame density, and 117–190 switches per seed were available. Redefine the rule per radian of view travel, or as a minimum count.
- [ ] 🔥 **audit-owner-39-leaf-semantics** `[CODE-39-01]`: SAH completion caps the oracle at 1.94 % below SAH, under the 2 % bar. Add a `--stop-as-leaf` pre-check, which is cheap.
- [ ] 🔥 **audit-owner-multiseed-gates** `[CODE-21-01]` `[DATA-21-01]` `[MODEL-18-04]`: "every seed" gates on a margin per seed. Idea 21's mean is 0.693 with CI [0.574, 0.812], and even 23's PASS was about a 60 % event. `CAP_ETA_MIN` 0.514 is stale, and every model loses to a constant on the cap. Decide whether to use a mean with CI, or a paired gate, for future ideas.
- [ ] 🔥 **audit-owner-10-lookoffsets** `[DATA-10-02]` `[DATA-10-01]`: the plan's sweep `{0,5,10}` never ran, so 5/6 W_cull levels are flat by construction. Run the sweep plus radii below 0.6 R, and add a counted uniform grid to the bucket.

**Tuning runs, ranked by chance of flipping (plans in the audit's "Model-Fit" section)**
- [ ] 🔥 **audit-tune-ranked**: in order: 54, 21/19, 20/22, 27 (κ/reg sweep, `[TRAIN-27-04]`), 46, 16, 33, then the recursive family at 120+ epochs. No failed idea ever called `nosp_train/sweep.py`.

**Docs and housekeeping**
- [ ] **audit-docs-stale**:
  - Idea 58's card says "Not run", but its verdict is FAIL (2026-11-07).
  - `build_ideas_docs.py --check` crashed on 09 with an empty stderr. Most likely the environment killed it. Make the message include the return code (`:82`).
  - Stale README bodies: 13, 16, 25, 26, 35, 40 and 52.
  - The 27 configs still say `status: proposed`, and the full results live under `build/fixtures/t17_18/s9101/`, which a clean build wipes.
- [ ] **audit-side-benefit-07-pareto** `[CODE-07-3]`: pooled across meshes, idea 07's Pareto result (coarse far side, same cost, ≥ 20 % fewer nodes) would PASS. Record it in `.ignore/implementation/secondary_benefits_findings.md`. The audit was read-only, so this was not done.

### Research-Idea Docs & Verdict Follow-ups (opened 2026-11-02)
- [x] 🔥 **rerun-broken-verdicts** (DONE 2026-11-02, session c226c6d8: all re-run, `integrity.py` exits 0 with none BROKEN; PASS 09, 14, 23, 24; the rest FAIL; details under `rerun-kept-verdicts` in `.ignore/todo/todo.md`. Any later relink of a recorded binary makes them stale again): 18 of the 23 recorded full verdicts did not count under rule 10, because the code or a binary changed after the run: ideas 01, 08, 09, 10, 11, 12, 14, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 31. This includes both PASS verdicts (09, 14), so no idea currently has a PASS that counts; treat these verdicts as what was measured then, not as standing results. Re-run on a quiet machine after the owner agrees, then run `tools/docs/build_ideas_docs.py --refresh-integrity`. Reasons per idea: `doc/ideas/integrity_snapshot.json`. Older entry for the same work: `rerun-kept-verdicts` in `.ignore/todo/todo.md`. Re-run 14 only after the last planned `nosp_core` change, because `nosp_structsel` relinks on every one.
- [x] 🔥 **onion-kmedoids-run** (RAN 2026-11-04: FAIL, 0/6; see `.ignore/todo/todo.md`): idea 36 has no real run and `nosp_onion_kmedoids.exe` is not in `build/bin`. Build it into the canonical tree, then run `--quick`, then the full flow. Full entry: `.ignore/todo/todo.md` section Q.
- [x] **idea-32-launcher-missing-flow**: DONE 2026-11-02, owner approved: added the `:stub` fallback to `run_all.bat`. The flow, gate and results were not touched.
- [ ] **idea-32-gate-confirmation**: idea 32's two path readings (every path, every seed x split) are still open. The owner confirmed them for idea 36 only. Tracked by `knn-proto-run-and-validate` in `.ignore/todo/todo.md`.
- [ ] **idea-13-gate-undeclared**: idea 13 has no flow and no declared gate. The plan only describes a future Gate D. Declare it before the first full run (rule 4). Depends on the Phase 1 result of the partitioner gradient.
- [ ] **integrity-review-ideas**: ideas 02, 03, 04, 05, 06, 16, 30 and 33 are REVIEW, from grandfathered rule-9 hits in imported tool modules (for example, `np.random` permutation). Decide per hit whether it is a legitimate split or a real problem. Evidence: `playground/_shared/integrity.py`.
- [x] **idea-readme-body-stale**: DONE 2026-11-02: corrected status text from `verdict.json` in ideas 02-12, 14, 15 and 31. Idea 01 (frozen) already stated its FAIL and was left alone.
- [ ] **idea-23-readme-cites-superseded-idea-21-result**: `playground/23_axis_split_model1_hdc_3bands_confirm/README.md:40` says idea 21 "passed 8/8". That was true of its 2026-10-18 re-run, but idea 21's latest full verdict (2026-10-28) is FAIL 7/8 (seed 1337 failed both criteria), and both verdicts are older than today's code. Keep the sentence as the reason idea 23 was declared, and add that later result beside it. README text outside the card does not stale a verdict.
- [ ] **idea-plans-missing-18-25**: ideas 18-25 have no dedicated plan. Their cards link the parent plan with a note saying so, and their decisions are in the flow docstrings and backlog entries. Decide whether each needs its own plan.
- [ ] **idea-project-code-paths**: the "What Idea Means" rule in `AGENTS.md` lists each idea's playground path, but not the engine files each one uses in `src/`, `include/nosp/` and `tools/training/`. Those are only named in each plan or README. Add per-idea lists to `doc/ideas/catalog.json` if the owner wants them.
- [x] **wining-ideas-doc-contradicts-verdicts**: DONE 2026-11-02, owner decision: deleted `doc/wining_ideas.md` and its references. `doc/ideas/README.md` gives status for every idea.
- [x] **knowledge-graph-wrong-project**: DONE 2026-11-02, owner decision: deleted `knowledge-graph.md`, which described a TypeScript DSL code generator, and its `root_allowlist.txt` row.
- [ ] **backlog-dead-references**: `check-orphan-references.js` reports 4 dead references in `.ignore/todo/todo.md`, and none can be fixed by editing a link. Three name `.ignore/training_runs/UNBOUND_RUNS.md`, which is git-ignored and not on this machine, so it must come from the machine that produced it. The fourth (`families.md`, line 3271) names a generated output, so it looks like a false positive of the script. Owner decision: find the file or retire the references.
- [x] **agent-prompts-wrong-repo-path**: DONE 2026-11-02: `plan_prompt`, `bugfix_prompt` and `grade_prompt` now name this checkout, and `parallel_prompt`'s `dsh-ctl` example points at `Github_Clones`. The prompts still hard-code one machine's path, as all of them did before.
- [ ] **agent-prompts-untracked**: `.agents/audit_prompt.md` and `.agents/parallel_prompt.md` are not in git, because the global gitignore has a `/.agents` rule and they were never force-added, unlike the other prompts. Their content, including the docs footer, exists on this machine only. Owner decision: track them, or leave them local.
- [x] **absolute-file-links**: DONE 2026-11-02 for live docs (this file, `notebooks/README.md`). `audits/` reports keep theirs as historical records.

### Suspicious Findings To Investigate (opened 2026-11-02)
These are observations from reading verdicts, READMEs and flow code. Nothing was re-run to produce them. **Seen** is checked in the files; **Unverified** is the open question.

**Results and gates**
- [ ] 🔥 **sus-idea-15-latency-best-of-five**: idea 15's latency criterion looks cherry-picked. **Seen:** `playground/15_model2_learned_lut/scripts/run_flow.py:298-309` keeps the run with the lowest `mean_latency_ms` as `budget_result`. The 5 recorded runs are 0.0152, 0.0256, 0.0178, 0.0207 and 0.0234 ms, so 3 of 5 exceed the 0.02 ms budget and their mean is 0.0205 ms. The verdict counts latency among the 4/5 criteria cleared, and the README's 15.19 µs PASS row is that best run. **Unverified:** whether best-of-N is intended, or machine load explains the spread. Fixing the rule changes a gate, so it needs an owner decision (rule 4).
- [ ] **sus-idea-15-onnx-size-tenfold**: **Seen:** the 2026-10-17 verdict records `onnx_size_mb` 0.0048, while the README and the deleted `doc/wining_ideas.md` said 0.045 MB (45 KB). The README now uses the verdict's number. **Unverified:** which is right; check the size of the exported ONNX file, including any external weights file. A 4.8 KB model may be missing weights, or the older number may be wrong.
- [ ] **sus-idea-15-mae-by-construction**: **Seen:** the README says training stops at the first epoch reaching the MAE target, so the MAE criterion lands just under 0.005 by construction. It cannot fail independently of accuracy convergence. **Unverified:** whether it should stay a gate criterion or become a report-only check.
- [ ] 🔥 **sus-idea-09-gate-moved**: the gate behind one of the two PASS verdicts appears to have changed. **Seen:** the README's section "Gate (fixed before the first full run)" says depth-2 recursive cost < single-split root model cost; the verdict's gate is depth-2 model cost / depth-2 heuristic cost < 1.0 per seed. **Unverified:** whether the owner approved the change (rule 4). The new test is much closer (0.94-0.98 against the old 0.61 ratio), and the README's gate section still describes the old one.
- [ ] 🔥 **sus-idea-10-gate-moved**: **Seen:** the README's "Gate (declared before results)" says >= 1 % on at least one depth level, and says that text does not move, while the verdict's gate says POOLED net gain >= 1 %. That change turned the earlier PASS into FAIL, because the best level is 5.02 % and pooled is 0.84 %. **Unverified:** whether the owner approved it; the README had called re-declaring it an owner decision. The FAIL may be right, but the README's declared gate and the flow now disagree.
- [ ] **sus-idea-17-gate-mismatch**: **Seen:** the README's gate requires eta >= 0.20 and cost ratio <= 1.05; the flow's gate checks mean LOMO eta and the fold count, with no cost-ratio criterion. **Unverified:** which was intended. The verdict is FAIL under either, but a future PASS could differ.
- [ ] **sus-idea-16-unmeasured-gate-term**: **Seen:** the gate includes "view-smoothness regularized", and the README calls it a "training property, not measured". A gate sentence should not contain a term nothing checks. **Unverified:** whether it is enforced anywhere in the flow.
- [ ] **sus-idea-14-entrant-count**: **Seen:** the verdict says 9/11 units and `applicable_entrants_ok` is 8, while the README says "9 of 11 entrants Ok" and the gate is "at least 7 of the 10 applicable". The likely reading is 8 entrants plus the `report` unit. If so, the README's wording, and the status line added on 2026-11-02, overstate the entrant count. **Unverified:** the exact unit list. The README also notes that the report prints no explicit brute-force parity count, although parity is a repository invariant.
- [ ] 🔥 **sus-idea-21-result-not-reproduced**: **Seen:** idea 23's README says idea 21 passed 8/8 on its re-run, but idea 21's current verdict (2026-10-28) is FAIL 7/8, with seed 1337 failing both checks (interleaved eta 0.846, cap eta 0.3892). **Unverified:** what changed between runs. Same-seed results moving this far would undercut the HDC series (18-24), including the reason idea 23 exists.
- [ ] **sus-idea-11-deterministic-result-moved**: **Seen:** the 2026-10-09 table shows k2/W_ray surviving (best level 1.83 %), but the 2026-10-18 verdict lists only k2/W_cull and k4/W_cull. These are counted costs, which should not drift between runs. **Unverified:** whether a code fix explains it (for example, the 2026-10-17 SAH flat-box fix) or the counters are not deterministic.
- [ ] **sus-eta-extreme-values**: **Seen:** idea 31's zero-shot pooled eta is -160.8 on `elongated_diagonal` and -14.4 on `high_depth_complexity`, with a mean of -36.1; idea 17's mean eta is -13.76. Idea 31's README table also has no cost ratio for `ellipsoid_cluster` ("see report"). **Unverified:** whether near-zero oracle headroom in eta's denominator makes these numbers meaningless. If so, gates and comparisons built on eta may say little on those meshes.
- [ ] **sus-idea-36-weak-smoke**: **Seen:** a smoke test (single-radius data, one split, K = 16) had a hit rule with no feasible setting at the 0.97 target, on 80 non-flat calibration rows, and served 43 % of training anchors. **Unverified:** whether multi-shell data or another K changes this. It is a warning about the design, and not a result; settle it with `onion-kmedoids-run`.

**Provenance and process**
- [ ] 🔥 **sus-commits-not-made-by-the-agent**: **Seen:** 8 commits authored `Silent0Wings` between 13:09 and 14:16 on 2026-11-02 (`7a2e5d7`, `683ddaf`, `0886102`, `040369e`, `f5a16eb`, `0c14b3d`, `9de24c5`, `14842ca`) include agent work from running sessions, and `master` matches `origin/master`, so they look pushed. Their messages do not match their content: `9de24c5` "initialize project structure" contains the `knowledge-graph.md` deletion. **Unverified:** what creates them. The agent prompts ban git mutation, and `wip-auto-commits-under-owner-identity` in `.ignore/todo/todo.md` tracks earlier cases.
- [ ] 🔥 **sus-flows-rerun-during-sessions**: **Seen:** ideas 02-06 have full verdicts finished 18:07-19:03 UTC on 2026-11-02, while other sessions were editing the same tree, and the rules ask for a quiet machine. **Unverified:** which session ran them and why; idea 06's integrity changed as a result. They could be valid, but their timing may have been affected if they recorded timings.
- [ ] **sus-workflow-changes-unattributed**: **Seen:** `.github/workflows/build.yml` and `benchmarks.yml` changed during this session and landed in `14842ca` (14 insertions, 4 deletions). No session reported them here. **Unverified:** who changed them and whether the change is intended. CI files affect every build.
- [ ] **sus-verdicts-from-another-machine**: **Seen:** many `verdict.json` files contain `silent` paths from another machine: full verdicts of 01, 08, 09, 10, 11, 12, 15, 17, 18, 19, 20, 22, 23, 24 and 25, and quick verdicts of 15+ ideas. **Unverified:** whether every match is a machine path and whether copying outputs between machines contributes to the BROKEN integrity results. Hardware differences also matter for any timing criterion. Take this into account in `rerun-broken-verdicts`.
- [ ] **sus-stale-stage-folders**: **Seen:** idea 03's README says `04_train` .. `06_summary` under its `_output/.../full/` are leftovers of voided 2026-10-10 runs, and the flow now stops before them. Voided outputs beside a current verdict can be mistaken for results. **Unverified:** whether other ideas have the same leftovers.
- [ ] **sus-generator-ignores-occupied-ideas**: **Seen:** `tools/docs/build_ideas_docs.py` writes a card into every idea README unless `card_deferred` is set by hand, so it wrote into idea 37's README while another session was building that idea. **Unverified:** whether any edit collided. Consider reading the backlog's occupied markers.
- [ ] **sus-ideas-docs-lint-ctest-unconfirmed**: **Seen:** the only `ideas_docs_lint` run through CTest failed, most likely because idea 35's README had no card yet. It has since passed when run directly with CTest's Python, but not through CTest. **Unverified:** a passing CTest run, which is the next canonical configure's first check.
- [ ] **sus-root-pdf-file**: **Seen:** a 51-byte file named `PDF` at the repo root contains only `NOSP Architectural Report Generator: PlantUML - -`, and it is allowlisted in `tests/lint/root_allowlist.txt`. It looks accidental. **Unverified:** whether anything reads it. Decide whether to delete it.

### Series x_1 to x_18: ideas 38-55 (opened 2026-11-02)
- [ ] **x-series-ideas-38-55**: 18 ideas planned, each with a folder, README, stub launcher, plan and catalog entry, and no code. Order and findings: `.ignore/implementation/plan_x_series_ideas_38_55.md`. Entries: `.ignore/todo/todo.md` §S.
- [ ] **x-series-gate-confirmation**: every gate threshold in ideas 38-55 is an agent proposal. The owner confirms or changes them before each first full run (rule 4).
- [ ] **cross-idea-import-not-hashed**: the flow hash covers an idea's `scripts/` and `_shared/*.py`, so a flow importing from another idea's folder does not stale when that file changes. Ideas 40, 44, 45, 49 and 53 will import this way, and their plans pin a sha256 in `Params`. Decide whether `integrity.py` should also detect it.
- [ ] **lomo-as-binding-rule**: idea 50 provides a reusable leave-one-mesh-out harness for new ideas only. Making it binding for all ideas needs an owner decision, and changing `_shared/` would stale recorded verdicts.

### Benchmark & Telemetry
- [x] **metrics-telemetry-collector**: Google Benchmark headless suite (`src/benchmark/BenchmarkMain.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`)
- [x] **benchmark-scenario-suite**: Matrix of scenes × scales × trajectories (`include/nosp/benchmark/Scenario.hpp`, `src/benchmark/Scenario.cpp`)
- [x] **renderdoc-capture-validation** (CLOSED 2026-11-20: parked on the owner's personal checklist, item 224; mirrors .ignore/todo/todo.md): In-engine RenderDoc API integration (`include/nosp/benchmark/RenderDocHook.hpp`, `src/benchmark/RenderDocHook.cpp`) (REOPENED 2026-11-04: mirror of todo.md: no capture exists, so the claim is unverified. Hook code exists)
- [x] **performance-acceptance-gate**: Automated CI/CD gate enforcing performance thresholds (`include/nosp/benchmark/AcceptanceGate.hpp`, `src/benchmark/AcceptanceGate.cpp`)

### Raylib Engine Integration & Runtime
- [x] **split-temporal-stabilizer**: Hysteresis and offset smoothing (`include/nosp/neural/SplitStabilizer.hpp`, `src/neural/SplitStabilizer.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work) (CLOSED 2026-11-04, session c226c6d8: mirror of todo.md `split-temporal-stabilizer`, evidence there)
- [x] **prediction-cache**: Quantized pose spatial hash memoization ring cache (`include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work) (OWNER DECIDED 2026-11-05; see `todo.md`)
- [x] **model-hot-reload**: Background file-watcher and atomic model swapping (`include/nosp/neural/ModelHotReload.hpp`, `src/neural/ModelHotReload.cpp`)
- [x] **viewpoint-coverage-radar**: 2D Lambert projection HUD overlay (`include/nosp/render/ViewpointRadar.hpp`, `src/render/ViewpointRadar.cpp`)
- [x] **raylib-instanced-renderer**: High-performance `DrawMeshInstanced` pipeline (`include/nosp/render/InstancedRenderer.hpp`, `src/render/InstancedRenderer.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work) [ambigious] [need revision] (CPU/GPU timing open per todo.md) (2026-11-04 batch B: closed, see the entry in todo.md: CTest instanced_100k_backends and the demo's backend-checked --smoke at 100k.)
- [x] **interactive-viewer-templates**: Specialized visualizer preset templates (`include/nosp/render/ViewerPresets.hpp`, `src/render/ViewerPresets.cpp`)
- [x] **run-app-launcher-path-defect**: Fix `scripts/run_app.bat` and `run_app.ps1` binary path from `build/nosp_app.exe` to `build/bin/nosp_app.exe` (`scripts/run_app.bat`, `scripts/run_app.ps1`) — DONE 2026-10-06 (master todo.md:1551); `.agents/todo.md` tick synced 2026-10-15

### Spatial Splitting & Baselines
- [x] **nosp-neural-index**: View-conditioned `SpatialIndex` adapter for instance culling (`include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp`) (REOPENED 2026-10-28 batch 30 by the mirror-consistency pass: the master todo.md entry records open work) (OWNER DECIDED 2026-11-05; see `todo.md`)
- [x] **tinybvh-backend**: Integration of `tinybvh` (binned SAH / SBVH) baseline (`include/nosp/spatial/TinyBVHIndex.hpp`, `src/spatial/TinyBVHIndex.cpp`)
- [x] **hierarchical-split-recursion**: Multi-level greedy top-down labels (`include/nosp/spatial/HierarchicalSplitter.hpp`, `src/spatial/HierarchicalSplitter.cpp`)
- [x] **view-aligned-depth-slicing**: Camera-aligned slicing plane sliding forward/backward to optimize split distance from viewpoint (Difficulty: Medium, Effort: Medium — `include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp`) — plan: [`.ignore/implementation/plan_view_aligned_depth_slicing.md`](../.ignore/implementation/plan_view_aligned_depth_slicing.md) (Stage 1, Item 1) — plan 🟢 Completed, all five stages in, 36/36 CTest suites and 121/121 Python tests green. The plan's ≥15% traversal-reduction acceptance measurement is deferred to `mesh-asset-pipeline` (no loadable bunny mesh here); see `.ignore/todo/todo.md`.
- [x] **oriented-split-plane-contract**: Formalize `SplitPlane::Oriented` with $\mathbf{n} = -\hat{\mathbf{v}}$ ($h \ge 0$ NEAR side) and synchronize plan docs (`include/nosp/Core.hpp`, `include/nosp/spatial/MeshSplitter.hpp`) — DONE (master todo.md:798); `.agents/todo.md` tick synced 2026-10-15
- [x] **measure-view-depth-traversal-headroom** (synced 2026-10-28: closed in todo_spatial_splitting.md:198, see evidence there): Measure $\ge 15\%$ traversal reduction on the Stanford Bunny once `mesh-asset-pipeline` lands (`tests/spatial/test_view_aligned_splitter.cpp`)
  - **Evidence (2026-10-28, session c226c6d8, run queue T14 (same run as T5)):** MEASURED, criterion UNMET: `bunny_view_depth_headroom` (MSVC and MinGW agree) gives top-quartile box tests, view-depth vs median axis, mean -1.48 % (MinGW -1.481 %, n = 14) against the >= 15 % target; VERDICT UNMET. Left open: the target is not met, so this is not a completed item. The measuring test is `tests/spatial/test_bunny_view_depth_headroom.cpp`, not `test_view_aligned_splitter.cpp`.
- [x] **shared-no-alloc-test-harness** (synced 2026-10-28: closed in todo_spatial_splitting.md:211, see evidence there): Extract shared zero-allocation test harness header replacing duplicated `operator new` counters across suites (`tests/`)
- [x] **oracle-parity-trajectory-families**: Validate 100% oracle parity separately on equatorial, helical, and polar trajectories across 1,024 poses (`tests/spatial/test_view_aligned_splitter.cpp`)
  - **Evidence (2026-10-28, session c226c6d8, run queue T15):** `ctest -R view_aligned_depth_slicing -V` (MSVC `build/`, Passed 5.7 s): trajectory[equatorial], [helical], [polar] each 1024 poses x 19 candidates, oracle parity 100 % (leaks 0, duplicates 0, 19456/19456 candidates matched); the 1024-pose orbit conservation/containment/determinism group also holds.
- [x] **depth-sweep-latency-budget** (synced 2026-10-28: closed in todo_spatial_splitting.md:243, see evidence there): Optimize 19-candidate depth sweep to achieve $< 50\,\mu\text{s}$ target (`src/spatial/OptimalSliceEvaluator.cpp`)

### Machine Learning & Training Pipeline
- [x] **model1-generalizer-trainer**: Standalone PyTorch training script with hybrid loss (`tools/training/train_model1.py`, `tools/training/nosp_train/loss.py`)
- [x] **offline-headroom-evaluator**: Headless CLI tool re-scoring predicted splits vs brute-force optimum (`include/nosp/spatial/HeadroomEvaluator.hpp`, `src/spatial/HeadroomEvaluator.cpp`)
- [x] **ablation-study-matrix**: Systematic ablation matrix runner (`tools/training/nosp_train/ablations.py`, `tools/training/run_ablations.py`)
- [x] **view-aligned-depth-training**: Multi-head model architecture and loss training for camera-relative split distance (`tools/training/nosp_train/model1.py`, `tools/training/train_model1.py`)
- [x] **regenerate-dataset-schema-v2**: Re-run `DatagenMain.cpp` to emit 5,000-record v2 dataset with populated `viewDepthBestT`/`Distance`/`HeadroomPct` (`src/spatial/DatagenMain.cpp`) — DONE (master todo.md:1274); `.agents/todo.md` tick synced 2026-10-15
- [x] **view-depth-mode-classification-head**: Add 4-way learned split mode classification head alongside 3-wide axis head (`tools/training/nosp_train/model1.py`) (synced 2026-10-28 batch 30: done; the mirror-consistency evidence pass found it implemented, see the other tracker copy)
- [x] **model2-lut-view-depth-output**: Extend Model 2's learned LUT with continuous camera-relative view-aligned split distance (`tools/training/export_model2_onnx.py`) (synced 2026-10-28 batch 30: done; the mirror-consistency evidence pass found it implemented, see the other tracker copy)
- [x] **train-model1-dataset-branch-fix**: Fix non-synthetic dataset tuple unpacking in `train_model1.py` (`tools/training/train_model1.py`) — DONE (master todo.md:1264); `.agents/todo.md` tick synced 2026-10-15

### Interactive Feature Examples (`build/examples/`)
- [x] **feature-example-demos**: Standalone interactive Raylib executables for new engine features (Difficulty: Medium, Effort: Medium — `src/render/*Demo.cpp`, `src/spatial/*Demo.cpp`, `CMakeLists.txt`) — plan: [`.ignore/implementation/plan_feature_example_demos.md`](../.ignore/implementation/plan_feature_example_demos.md) (Stage 1, Item 1) — DONE (master todo.md:1536); `.agents/todo.md` tick synced 2026-10-15
  - [x] `nosp_viewpoint_radar_demo` (`src/render/ViewpointRadarDemo.cpp` $\to$ `build/examples/nosp_viewpoint_radar_demo.exe`)
  - [x] `nosp_instanced_renderer_demo` (`src/render/InstancedRendererDemo.cpp` $\to$ `build/examples/nosp_instanced_renderer_demo.exe`)
  - [x] `nosp_viewer_presets_demo` (`src/render/ViewerPresetsDemo.cpp` $\to$ `build/examples/nosp_viewer_presets_demo.exe`)
  - [x] `nosp_neural_index_demo` (`src/spatial/NOSPNeuralIndexDemo.cpp` $\to$ `build/examples/nosp_neural_index_demo.exe`)
  - [x] `nosp_tinybvh_demo` (`src/spatial/TinyBVHDemo.cpp` $\to$ `build/examples/nosp_tinybvh_demo.exe`)
  - [x] `nosp_headroom_evaluator_demo` (`src/spatial/HeadroomEvaluatorDemo.cpp` $\to$ `build/examples/nosp_headroom_evaluator_demo.exe`)

### Scripts & Developer Tooling Scaffolding
- [x] **scripts-modular-folder-restructure** (synced 2026-10-28: done in batch 18, see .ignore/todo/todo.md): Restructure loose root scripts in `scripts/` into specialized focused sub-directories (`build/`, `setup/`, `run/`, `dashboard/`, `ml/`) with root delegation wrappers (`scripts/`)
- [x] **root-directory-hygiene-cleanup**: Relocate loose scratch scripts, third-party vendor zips/installers, and misplaced task docs out of repository root (`tools/training/scratch/`, `external/archive/`, `.ignore/todo/ambiguity/`, `scripts/`) (OWNER DECIDED 2026-11-05; see `todo.md`)

---

## Completed Milestones

- [x] **M0: Buildable Skeleton & Foundations** (CMake targets, core geometry math, frustum extractor, headless mesh pipeline)
- [x] **M1: Ground-Truth Dataset Pipeline** (Stanford Bunny dataset generation, Fibonacci viewpoint sampler, optimal slice evaluator, batch data collector)
- [x] **Phase 1B Classical Spatial Baselines** (Brute Force oracle, Uniform Grid, Octree, BVH, Indexicon KDTree/Quadtree/RTree, PCA-oriented index)
