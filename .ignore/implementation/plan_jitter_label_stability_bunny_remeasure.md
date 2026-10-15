# Implementation Plan: Jitter Label Stability — Bunny Re-measurement and Regret Correction

**Feature Name:** `jitter-label-stability-bunny-remeasure`
**Plan Status:** 🔵 In Progress (2026-10-14: Stages 1-3 executed; results in `.ignore/benchmark_results/jitter_label_stability.md`; mitigation measured (artifact §5); open: the owner's policy decision only)
**Target Files:**
- `tests/spatial/test_optimal_slice_evaluator.cpp` (`TestArgminFlipRate`: regret formula, flip definition, bunny stage)
- `.ignore/benchmark_results/jitter_label_stability.md` (rewritten on measured bunny data)
- `src/spatial/BatchDataCollector.cpp` (the seed-0 policy comment at the `GenerateRayGrid(..., 0)` call cites synthetic numbers)
- `.ignore/implementation/plan_jitter_label_stability.md` (status note: Stage 2 not executed as written)
- `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md`
**Architectural References:**
- Original entry and plan: `jitter-label-stability`, `.ignore/implementation/plan_jitter_label_stability.md` (Stage 2 "Bunny Dataset Poses"; Stage 1 Item 2 defines regret as "the cost of the seed-0 winner plane re-scored under the seed-s ray set")
- Scoring primitive that implements that definition: `OptimalSliceEvaluator::ScoreFixedPlane` (`include/nosp/spatial/OptimalSliceEvaluator.hpp`, "runs the same scorer … so `float(composite)` equals the cost that sweep would record")
- Design intent on non-unique optima: `.ignore/design_intent.md` §1.2 (near-ties are expected; training must tolerate them)
- Fake-data rule: `playground/PLAYGROUND_RULES.md` rule 9 (numbers reaching a report or `todo.md` must be measured on real data)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The master tracker ticked `jitter-label-stability` on 2026-10-08 and the artefact `jitter_label_stability.md` records "16 orbit camera poses × 9 seeds, axis flips 41.4 %, mean regret 1.63 %" and derives three policy claims from it. The shipped measurement does not satisfy the entry's Done-when ("a measured flip-rate figure exists (bunny dataset poses)") and its regret number is not the quantity the plan defined:
- **Synthetic scene.** `TestArgminFlipRate` runs on `MakeVolumetricScene()` with a hand-built orbit (`radius = 6`, 16 poses), not on the bunny dataset poses. The plan's Stage 2 (bunny via `LoadBunnyMesh` + `OrbitRig::Generate`) was never executed, yet the artefact does not say so, and `BatchDataCollector.cpp` now cites "negligible cost regret" from it as the justification of the dataset policy.
- **Wrong regret formula.** The test computes `(base.bestCost − jitter.bestCost) / jitter.bestCost`, i.e. it compares the seed-0 optimum measured on seed-0 rays with the seed-s optimum measured on seed-s rays. That is the difference of two minima over two ray sets, not the regret of applying the seed-0 label under seed-s rays. Negative values (which the correct regret cannot produce) are clamped to zero, hiding the bias instead of flagging it.
- **Flip definition disconnected from the sweep.** `|Δ viewDepthBestT| > 0.06` is used for "one sweep step", but candidates are generated inside a per-pose geometry-derived band, so the step is pose-dependent; the index distance `|viewDepthBestIndex_s − viewDepthBestIndex_0|` is the correct unit (the band is camera-derived, so it is identical across seeds for one pose).
- **Inference not supported by the measurement.** A 41 % axis flip rate with ~1.6 % regret says the flips happen among near-ties (which `design_intent.md` §1.2 expects). The artefact does not condition on `nearTie`, so it cannot distinguish "label is noise-sensitive" from "optimum is non-unique", and the ">= 85 % headroom recovery is robust" claim was never computed as a recovery ratio.

### 1.2 Goals
- The bunny figure the Done-when asks for: N = 48 dataset poses (fixed radius, the canonical orbit) plus the multi-distance shells set, K = 8 seeds, with a correctly defined regret.
- The three policy claims re-derived from measured numbers, or withdrawn.
- The collector comment cites the bunny artefact, not synthetic numbers.

### 1.3 Non-Goals
- No change to evaluator selection logic, sweep construction or dataset generation; `jitterSeed = 0` stays the policy unless the measurement overturns it.
- No dataset regeneration or retraining in this entry (if the mitigation branch is triggered, it becomes its own entry with a playground gate).

## 2. Architectural Principles & Golden Rules
- **Regret is measured on one ray set.** $\text{regret}_s = \dfrac{C_s(\pi_0) - C_s(\pi_s^\*)}{C_s(\pi_s^\*)}$ where $C_s(\cdot)$ scores a plane on seed-$s$ rays via `ScoreFixedPlane`, $\pi_0$ is the seed-0 winner plane and $\pi_s^\*$ the seed-$s$ winner. By definition of the argmin, $\text{regret}_s \ge 0$ up to float tolerance; a negative value is a **bug**, asserted, never clamped.
- **Headroom recovery is a ratio of measured costs:** $\rho_s = \dfrac{\text{sah}_s - C_s(\pi_0)}{\text{sah}_s - C_s(\pi_s^\*)}$, the fraction of seed-$s$ headroom the seed-0 label retains; this is the quantity the ">= 85 %" goal speaks about.
- **Flips are counted in candidate-index units**, separately for the axis family (axis change, and offset index change ≥ 1) and the depth family (index change ≥ 1 and ≥ 2), each also conditioned on `nearTie == false`.
- **Report, do not gate, the magnitudes;** gate only invariants (valid label per pair, regret ≥ −1e-4, $\rho_s$ finite when headroom > 0).
- **Real data only for reported numbers;** the synthetic scene remains as a fast wiring check whose output is labelled "synthetic, not reportable".

## 3. Already-Implemented / Baseline State
- `tests/spatial/test_optimal_slice_evaluator.cpp:678-745` `TestArgminFlipRate` (synthetic, wrong regret, 0.06 threshold, clamped negatives); `nosp_evaluator_tests` already links `src/camera/OrbitRig.cpp` and `${NOSP_MESH_ASSET_SOURCES}` (`CMakeLists.txt:589-598`), so the bunny stage needs **no** link-line change.
- `OptimalSliceEvaluator::ScoreFixedPlane(tris, plane, rays, scratchHits, scratchIndices, arena, config)` exists and is the same scorer as the sweep.
- Axis plane reconstruction for $\pi_0$: `SplitPlane` axis-aligned with $d = b_{\min,a} + t\,(b_{\max,a} - b_{\min,a})$ over the scene bounds (the same formula `GenerateCandidateGrid` + the evaluator use); depth plane: `BuildViewDepthSplit(ComputeViewDepthInterval(camera, bounds), viewDepthBestT)`.
- Bunny loading pattern in a test: `tests/spatial/test_hierarchical_labeler.cpp:486-500` (`nosp::render::LoadBunnyMesh()`, 48-pose `OrbitRig` at r = 0.30, rayGrid 64).
- The artefact and the `BatchDataCollector.cpp:452-453` comment both quote the synthetic figures as if they were the bunny figures.

## 4. Staged Implementation Breakdown

### Stage 1: Correct the Measurement Routine
- **Stage 1, Item 1:** Refactor `TestArgminFlipRate` into `MeasureJitterStability(tris, bounds, poses, seeds, cfg) -> JitterStats` returning per-pair records: pose, seed, axis0/axis_s, offsetIndex0/offsetIndex_s, depthIndex0/depthIndex_s, `nearTie0`, $C_s(\pi_0)$, $C_s(\pi_s^\*)$, $\text{sah}_s$, regret, $\rho_s$ for both families.
- **Stage 1, Item 2:** Implement the regret via `ScoreFixedPlane` on the seed-$s$ ray set for the seed-0 axis plane and the seed-0 depth plane; assert `regret >= -1e-4` (relative) instead of clamping; assert `float(composite)` of re-scoring $\pi_s^\*$ itself equals `jRes.bestSplit.cost` bit-exactly (the scorer-equivalence contract the header promises — a cheap self-check that the reconstruction of the plane is right).
- **Stage 1, Item 3:** Flip definitions in index units (axis: `axis` differs OR offset index differs; depth: `viewDepthBestIndex` differs; report the ≥ 2-step subset separately); every rate reported both unconditioned and restricted to `nearTie0 == false`.
- **Stage 1, Item 4:** Keep a synthetic call (`MakeVolumetricScene`, 16 poses) as a wiring check; its printout is prefixed `[synthetic, not reportable]`.

### Stage 2: Bunny Dataset Poses
- **Stage 2, Item 1:** Load `external/3d/bunny.obj.txt` through `nosp::render::LoadBunnyMesh()`; poses = `camera::OrbitRig::Generate` with the dataset's fixed-radius parameters (48 poses, r = 0.30, fovy 45°, rayGrid 64, `EvaluatorConfig` defaults = the collector's `evalCfg`), seeds `{0, 1, …, 7}` (K = 8; `0xC0FFEE` kept as a 9th for continuity with `TestViewDepthJitteredGridExactness`).
- **Stage 2, Item 2:** Second pose set: the shells configuration of `bunny_dataset_multidist` (same `radiusScales`), so the figure covers the distances the trained models see; report the two sets separately.
- **Stage 2, Item 3:** Runtime budget: 48 × 9 full evaluations ≈ 432 sweeps; at ~26 ms per 19-candidate depth sweep plus 153 axis candidates this is minutes, not seconds — run as a CTest with a generous timeout and a `NOSP_JITTER_FULL=1` environment switch, with the default suite run limited to 8 poses × 3 seeds so `optimal_slice_evaluator` stays fast; the artefact is produced by the full run.

### Stage 3: Artefact, Policy, Inference
- **Stage 3, Item 1:** Rewrite `.ignore/benchmark_results/jitter_label_stability.md`: tables per pose set and family — flip rates (all / non-tie), regret (mean, p95, max), $\rho_s$ (mean, min, fraction of pairs ≥ 0.85); N, K and runtime conditions; the synthetic run demoted to a labelled appendix.
- **Stage 3, Item 2:** Re-derive the policy claims from the bunny numbers: (a) `jitterSeed = 0` retained iff mean regret and p95 regret are stated and judged acceptable against a threshold written **before** the run (proposed: p95 regret ≤ 3 %, min $\rho_s$ ≥ 0.85 on non-tie pairs); (b) the soft-target training recommendation is kept only if the non-tie flip rate is material (> 5 %), otherwise withdrawn as unsupported; (c) the "headroom recovery robust" claim is replaced by the measured $\rho_s$ distribution.
- **Stage 3, Item 3:** `mitigation-evaluation`: if (a) fails, measure a K-seed cost-vector average (`costVector` averaged over seeds before the argmin) on the same poses and report its regret against the per-seed optimum; this becomes a new entry with a playground gate if adopted; it does not change the dataset in this entry.
- **Stage 3, Item 4:** Fix the `BatchDataCollector.cpp` policy comment to cite the bunny artefact and its p95 regret; fix the `plan_jitter_label_stability.md` status to state that Stage 2 was first executed here.

### Stage 4: Verification
- **Stage 4, Item 1:** `ctest -R optimal_slice_evaluator` green in default mode; the full run (`NOSP_JITTER_FULL=1`) completes and two consecutive full runs print identical numbers.
- **Stage 4, Item 2:** Both `.ignore/scripts` reference checkers at 0; the artefact names only existing paths.

## 5. Definite Acceptance Criteria
1. The artefact's headline tables are measured on the Stanford Bunny over the 48 fixed-radius dataset poses and the shells set, K ≥ 8 seeds, and state N, K and conditions; no synthetic number appears outside the labelled appendix.
2. Regret is $\dfrac{C_s(\pi_0) - C_s(\pi_s^\*)}{C_s(\pi_s^\*)}$ via `ScoreFixedPlane`; the suite asserts it is never below −1e-4 and that re-scoring $\pi_s^\*$ reproduces `bestSplit.cost` bit-exactly.
3. Flip rates are in candidate-index units and reported both for all pairs and for non-tie pairs, for the axis and depth families separately.
4. Each policy claim in the artefact is either backed by a number from the tables against a threshold recorded before the run, or withdrawn; the collector comment cites the artefact.
5. The original entry's Done-when ("bunny dataset poses") is satisfied and the master tracker's three sub-task boxes under `jitter-label-stability` can be ticked on this evidence.

---

## Thresholds frozen BEFORE the bunny run (2026-10-14, recorded before any bunny number was produced)

These are the plan's proposed values, adopted unchanged. No bunny jitter measurement existed in the repository when they were written.

| Decision | Rule | Population |
|---|---|---|
| Keep `jitterSeed = 0` for dataset labels | **p95 regret ≤ 3 %** AND **min ρ_s ≥ 0.85** | non-tie pairs (`nearTie == false` for both seed-0 and seed-s), per family (axis, view-depth), per pose set |
| Keep the soft-target training recommendation | non-tie flip rate **> 5 %** | same |
| Pairs with no headroom (`sah_s − C_s(π_s*) ≤ 0`) | ρ_s undefined; counted and reported separately, never dropped silently | all pairs |

Definitions (fixed): regret_s = (C_s(π_0) − C_s(π_s*)) / C_s(π_s*), both from `ScoreFixedPlane` on the seed-s rays; ρ_s = (sah_s − C_s(π_0)) / (sah_s − C_s(π_s*)). Negative regret is a defect (asserted ≥ −1e-4), never clamped. Scorer self-check: re-scoring π_s* must reproduce `bestSplit.cost` (axis) or `viewDepthBestCost` (depth) bit-exactly.

## Execution log (2026-10-14)

- **Smoke finding (before the full run):** 16/16 pairs near-tie in both families → the frozen non-tie population was empty. The user chose (2026-10-14) to run the full study **plus** a post-hoc all-pairs evaluation, labelled as post-hoc.
- **Full runs:** `NOSP_JITTER_FULL=1 build/tests/nosp_evaluator_tests.exe`, twice; output identical except timing (fixed48 150.7 s, shells8x6 159.7 s).
- **Results and verdicts:** see `.ignore/benchmark_results/jitter_label_stability.md` §2-3. Frozen rule: UNDECIDABLE (fixed48 axis, fixed48 depth, shells depth), NOT SUPPORTED (shells axis: p95 1.69 % ok, min ρ 0.541 < 0.85, n = 10). Post-hoc all-pairs: FAIL ×4, all from min ρ.
- **Conditioning finding:** ρ's denominator (per-seed headroom over SAH) is ≤ 0 on 72-417 of 432 pairs and tiny on others. ρ is not a usable gate statistic here, the same defect as `eta-gate-conditioning`. Recommendation for that entry: use a pooled or bounded statistic.
- **Mitigation step run 2026-10-14** (user-approved): artifact §5; averaging lowers regret in all rows. Earlier note: the plan says to evaluate K-seed cost averaging "if the thresholds fail". They did not pass, so this is the next step. It needs a new run (~5 min per set) and was not started without approval.
