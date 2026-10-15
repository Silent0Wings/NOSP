# Implementation Plan: Re-scope the 50 µs Depth-Sweep Latency Budget

**Feature Name:** `depth-sweep-latency-budget` (re-scope pass)
**Plan Status:** 🟢 Completed (2026-10-14): see `depth_sweep_latency.md` "Real-bunny throughput"
**Target Files:**
- `.ignore/implementation/plan_view_aligned_depth_slicing.md` (§1.2 performance goal — the misplaced budget)
- `.ignore/benchmark_results/depth_sweep_latency.md` (re-measured on the real bunny, N and spread)
- `tests/spatial/test_optimal_slice_evaluator.cpp` (`TestViewDepthSweepBudget` — wording of what the 2.0 ms gate protects)
- `build/agent_latency/bench_sweep.cpp` (existing harness; shared with `depth-sweep-cache-perf-recheck`)
- `.ignore/todo/todo.md`, `.ignore/todo/todo_spatial_splitting.md` (entry closure wording)
**Architectural References:**
- Backlog entry: `depth-sweep-latency-budget` — `.ignore/todo/todo.md` line 826, mirror `.ignore/todo/todo_spatial_splitting.md`
- Evidence of the unmet verdict: `.ignore/benchmark_results/depth_sweep_latency.md` (15.8 ms warm, 317x over budget)
- Runtime path that actually carries a latency budget: `.ignore/implementation/plan_runtime_latency_zero_alloc_bridge.md`, `.ignore/architectural_solution.md` §4 (inference flow: one predicted split, one refit, no sweep)
- Fake-data rule for any estimator idea: `playground/PLAYGROUND_RULES.md` rule 9 (formula labels are forbidden)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry is open against a criterion that cannot be met by the thing it measures. The sweep is *defined* as "build the tree each candidate forces, trace the ray set against it" for 19 candidates, so its cost is structurally 19 × (one binned-SAH build + one 4096-ray trace) ≈ 26 ms of real work on a 1,500-triangle scene. The 50 µs figure in `plan_view_aligned_depth_slicing.md` §1.2 is a *runtime* order of magnitude (sub-frame), but the sweep is an *offline labelling* step: at runtime the predictor emits one slider value and `DynamicPartitionController` refits one tree. No runtime code path sweeps. The budget was attached to the wrong stage of the pipeline, and leaving the entry open "as written is not actionable" (the entry's own verdict).

Two secondary defects ride on the same entry:
- The artefact's headline measurement was taken on a "synthetic bunny stand-in, 1500 triangles" and labelled "bunny-scale", although the real bunny (4,968 triangles) has been loadable from tests since `mesh-asset-pipeline`. A number presented as bunny-scale must be measured on the bunny.
- The in-suite 2.0 ms gate on a 64-triangle fixture is described in places as "the budget". It is a scaling guard (catches accidental quadratic behaviour or per-candidate allocation), not a budget, and the wording must say so or a future reader will tighten it toward 50 µs and get a permanently red suite.

### 1.2 Goals
- The offline sweep carries **no** sub-frame latency budget; the plan §1.2 goal is reworded to the quantity that is actually constrained (dataset-generation throughput, reported as views/s with N and spread).
- The sub-frame budget is re-homed on the runtime path that exists (`DynamicPartitionController::Refit` after one prediction), under the entry that already owns runtime latency.
- The latency artefact is re-measured on the real bunny with N ≥ 10 samples and median/spread, sharing the harness of `depth-sweep-cache-perf-recheck` so both artefacts quote one instrument.
- An optional analytic cost estimator is recorded as a *research idea with a fixed gate*, explicitly forbidden from producing labels.

### 1.3 Non-Goals
- No change to how candidates are scored (build + trace stays the ground-truth definition; anything else invalidates every existing label).
- No attempt to optimise the sweep toward 50 µs; the per-candidate floor is documented and accepted.
- No new runtime code in this entry: the runtime budget is re-homed as a *criterion* on `runtime-latency-zero-alloc-bridge`, not implemented here.

## 2. Architectural Principles & Golden Rules
- **A gate must be satisfiable by the thing it gates.** A permanently red gate protects nothing and trains readers to ignore reds.
- **Budgets attach to the stage that runs under the constraint.** Offline labelling is throughput-bound; runtime refit is latency-bound.
- **Numbers carry mesh, N and spread.** "Bunny-scale" means the bunny.
- **Formula labels are forbidden** (rule 9): an estimator may pre-filter or rank at runtime; it may never replace a measured label.
- **Reference hygiene:** cite only existing paths; the two `.ignore/scripts` checkers must stay at 0.

## 3. Already-Implemented / Baseline State
- `.ignore/benchmark_results/depth_sweep_latency.md`: verdict NOT MET, per-candidate breakdown (16.5 µs classify / 718 µs build / 655 µs trace), the -24% record-cache win (single-sample; re-sampled under `depth-sweep-cache-perf-recheck`), and the reproduce command for `build/agent_latency/bench_verdict.cpp`.
- `tests/spatial/test_optimal_slice_evaluator.cpp` `TestViewDepthSweepBudget`: 2.0 ms bound on the 64-triangle fixture, verified non-flaky across 8 runs (0.373–0.479 ms).
- `tests/spatial/test_hierarchical_labeler.cpp` and `tests/spatial/test_bunny_view_depth_headroom.cpp` already load the real bunny headless via `nosp::render::LoadBunnyMesh()` — the loader the latency harness needs exists.
- `plan_view_aligned_depth_slicing.md` §1.2 still states the 50 µs sweep goal; its Stage-5 acceptance text was corrected for criterion 3 but not for this goal.
- Runtime: `DynamicPartitionController` (plan `plan_dynamic_partition_controller.md`) refits one tree per prediction; `runtime-latency-zero-alloc-bridge` is the open entry that owns refit latency and already names a frame-boundary swap design.

## 4. Staged Implementation Breakdown

### Stage 1: Decide and Record the Re-scope
- **Stage 1, Item 1:** In `plan_view_aligned_depth_slicing.md` §1.2, replace the "full 20-position depth sweep in under 50 microseconds" goal with: (a) offline sweep throughput reported as views/s on the bunny at the dataset ray grid (64²), N ≥ 10, median and spread, no pass/fail threshold; (b) a pointer that the sub-frame budget lives on the runtime refit path. Keep the original sentence quoted in a "superseded" note so the history is auditable.
- **Stage 1, Item 2:** Re-home the budget: add to the `runtime-latency-zero-alloc-bridge` entry (both todo files) one measurable criterion — "predicted-plane partition + child-box recompute + frame-boundary swap ≤ 50 µs p99 on the bunny-instances scene, N ≥ 1,000 frames" — and name the counted kernel it must be measured with. This entry does not implement it.
- **Stage 1, Item 3:** Reword the comment and printed label of `TestViewDepthSweepBudget` so the 2.0 ms bound is described as a *scaling guard on a 64-triangle fixture*, never as the budget; keep the value unchanged.

### Stage 2: Re-measure on the Real Bunny
- **Stage 2, Item 1:** Extend the shared harness (`build/agent_latency/bench_sweep.cpp`, the same binary `depth-sweep-cache-perf-recheck` upgrades to median/spread) to load `external/3d/bunny.obj.txt` through `nosp::render::LoadBunnyMesh()` and sweep the 19 depth candidates at 64² rays for the 48 orbit poses the dataset uses.
- **Stage 2, Item 2:** Report per-pose sweep time (median and min/max over N ≥ 10 repetitions per pose), the per-phase split (classify / build / trace) at bunny scale, and derived throughput in views/s for the flat pipeline (153 axis + 19 depth candidates) so the dataset-generation cost is the stated number.
- **Stage 2, Item 3:** Rewrite `.ignore/benchmark_results/depth_sweep_latency.md`: real-bunny figures replace the synthetic stand-in as the headline; the 1,500-triangle synthetic figures stay in a clearly labelled "historical, synthetic fixture" section; the verdict line changes from "NOT MET" to "RE-SCOPED — budget re-homed to runtime refit; offline sweep reported as throughput".

### Stage 3: Optional Analytic Pre-filter — Recorded Idea, Fixed Gate
- **Stage 3, Item 1:** Record (do not build) a playground idea `partition-cost-estimator`: an allocation-free estimator of traversal cost from partition statistics (child surface areas, counts, overlap — the SAH-style quantities `SplitStats` already carries) intended as a *runtime pre-filter* over candidate sliders. Its README gate is fixed now: on the bunny dataset poses, Spearman correlation ≥ 0.8 between estimator rank and measured cost over the 19 depth candidates, AND the measured regret of the estimator's argmin ≤ 2 % of the measured optimum on ≥ 90 % of poses. Below that it is FAIL.
- **Stage 3, Item 2:** State in the idea's README and in this plan that the estimator may never write a dataset label, a `.nospds`/`.hier` record, or a gate number (rule 9: formula labels); the only measured quantities that reach a verdict are the correlation and the regret, both computed against build-and-trace costs.

### Stage 4: Close the Entry Honestly
- **Stage 4, Item 1:** Update the entry in both todo files: `Done when` becomes "plan §1.2 reworded, runtime criterion re-homed, bunny re-measurement published with N and spread, scaling-guard wording corrected". Tick only when all four exist.
- **Stage 4, Item 2:** Run `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` (0 each) and `ctest -R optimal_slice_evaluator` (green, wording-only change).

## 5. Definite Acceptance Criteria
1. `plan_view_aligned_depth_slicing.md` §1.2 no longer states a 50 µs sweep budget; the superseded sentence is quoted in a note.
2. `runtime-latency-zero-alloc-bridge` carries the ≤ 50 µs p99 refit criterion with the measurement kernel named.
3. `.ignore/benchmark_results/depth_sweep_latency.md` headline figures are measured on `external/3d/bunny.obj.txt` with N ≥ 10, median and spread, and the synthetic figures are labelled historical.
4. `TestViewDepthSweepBudget` output and comment call the 2.0 ms bound a scaling guard; the value is unchanged and the suite stays green.
5. The estimator idea, if recorded, carries its gate before any code exists and the rule-9 prohibition in its README.
