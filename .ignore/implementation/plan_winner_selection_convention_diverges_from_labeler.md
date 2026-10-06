# Implementation Plan: Align the Criterion Benchmark's Winner Selection With the Production Labeler

**Feature Name:** `winner-selection-convention-diverges-from-labeler`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tests/spatial/test_bunny_view_depth_headroom.cpp` (`SweepFamily` selection rule, report/CSV writer)
- `.ignore/benchmark_results/bunny_view_depth_headroom.md` (regenerated artifact)
- `.ignore/benchmark_results/view_depth_root_plane_report.md` (methodology reconciliation note)
**Architectural References:**
- Backlog entry `winner-selection-convention-diverges-from-labeler`: `.ignore/todo/todo.md` (line 1631)
- Fair comparison (identical metrics across pipelines): `.ignore/design_intent.md` §1.2
- Fairness & Oracle Validation in Benchmarks (one shared metric, brute-force parity): `.agents/AGENTS.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`SweepFamily` tracks two winners per family: the box-test winner (line 634, the "ORIGINAL selection rule") and the composite-cost winner (line 645), while the production labeler — `OptimalSliceEvaluator`'s `scorePlane` — keeps only the minimum `Ct*boxTests + Ci*triTests`. The published artifacts then disagree: `bunny_view_depth_headroom.md` reports composite cost -2.92839% for the high-depth-complexity subset (the price of the BOX winner), while `view_depth_root_plane_report.md` reports -2.951% for the same subset (each family's COST winner), and its §1 note (lines 57-60) admits this is a selection-convention difference. Two conventions two decimals apart invites "which number is real?".

### 1.2 Goals
- One selection rule everywhere — minimum composite cost, the labeler's rule — for the benchmark's winner, the evaluator's label, and both reports' cost columns.
- Each artifact names the rule explicitly in its methodology section.

### 1.3 Non-Goals
- No change to `OptimalSliceEvaluator::scorePlane` or any production C++ (the labeler is the reference rule, not the thing being changed).
- No change to candidate families, the view-depth band, or the 15% threshold (separate backlog work).
- No CMake changes; no new files.

## 2. Architectural Principles & Golden Rules
- **Production is the oracle for conventions:** benchmarks conform to the labeler's `Ct*box + Ci*tri` argmin; the labeler never conforms to a benchmark.
- **One number, one rule, named:** every published figure can be traced to a selection rule the artifact itself states (`.ignore/design_intent.md` §1.2, identical metrics).
- **Regenerate, not hand-edit:** report figures come from re-running the suite; markdown tables are never patched by hand.
- **Soundness gates untouched:** usable-root rejection, determinism checks, and brute-force oracle parity stay exactly as they are (`.agents/AGENTS.md` fairness rules).
- **Reference hygiene:** only existing artifact paths are cited.

## 3. Already-Implemented / Baseline State
- `tests/spatial/test_bunny_view_depth_headroom.cpp` — `SweepFamily` (lines 598-659) computes both winners: box winner drives `tOut`/`axisOut` (lines 634-641, 655-658); cost winner is tracked separately (lines 645-652). Composite cost uses `cfg.traversalCost`/`cfg.intersectionCost` (lines 626-627), the same `BuildConfig` knobs the evaluator scores with.
- The report writer (lines 1685-1790) emits methodology including "Composite cost: Ct*boxTests + Ci*triTests, Ct=1, Ci=1.2" (lines 1725-1726) but never states which winner the published reductions are computed from.
- `.ignore/benchmark_results/bunny_view_depth_headroom.md` — Methodology (lines 23-34) lists families and baselines but not the selection rule; headline cost figure -2.92839% (line 58) prices the box winner; box-test verdict -4.13164% (line 56), UNMET vs 15% (lines 73-74).
- `.ignore/benchmark_results/view_depth_root_plane_report.md` — uses each family's cost winner (lines 57-60, -2.951% at line 92) and documents the discrepancy rather than resolving it.
- `src/spatial/OptimalSliceEvaluator.cpp` — `scorePlane` (line 136) records `metrics.primaryCost` (`Ct*box + Ci*tri`) per candidate and the argmin is taken over it (line 300): production selects by composite cost.

## 4. Staged Implementation Breakdown

### Stage 1: One Selection Rule in the Benchmark
- **Stage 1, Item 1:** Make `SweepFamily`'s reported winner the minimum-composite-cost candidate: `tOut`/`axisOut` and every reported box/tri/cost figure come from the cost winner; retain the box winner only as a clearly labeled diagnostic field, dropped from all published reductions.
- **Stage 1, Item 2:** Update the report/CSV writer so every emitted reduction (box tests and composite cost, per subset) is computed from the cost-selected winners, and add one explicit Methodology line: winner selection = minimum composite cost `Ct*boxTests + Ci*triTests`, the same rule `OptimalSliceEvaluator` uses for dataset labels.
- **Stage 1, Item 3:** Keep soundness gates byte-for-byte: usable-root rejection, determinism `CHECK`s, brute-force oracle agreement.

### Stage 2: Reconcile the Two Artifacts
- **Stage 2, Item 1:** Re-run `nosp_bunny_headroom_tests` to regenerate `bunny_view_depth_headroom.md` and its CSV; record the old-vs-new figures (box -4.13164% class, cost -2.92839% class) in Execution Status.
- **Stage 2, Item 2:** Update the §1 note of `view_depth_root_plane_report.md` (lines 57-60): replace the "selection-convention difference" explanation with the now-shared rule; label the previous -2.93% figure as the historical box-winner price so the old number stays quotable only as history.
- **Stage 2, Item 3:** Re-derive the criterion verdict from the regenerated numbers (expected unchanged in substance: UNMET, far below 15%) and state in both artifacts that their cost columns follow one selection rule.

### Stage 3: Verification
- **Stage 3, Item 1:** Numeric cross-check: the top-quartile composite-cost reduction agrees between `bunny_view_depth_headroom.md` and `view_depth_root_plane_report.md` within +-0.01 percentage points, and both name the same selection rule in their methodology sections.
- **Stage 3, Item 2:** `ctest -R bunny_view_depth_headroom` green; grep both artifacts for the selection-rule statement (present in both) and for an unlabeled -2.92839% (0 hits — retained only where explicitly marked historical).
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` report 0; diff surface contains no `src/`, `include/`, or `CMakeLists.txt` changes.
- **Stage 3, Item 4:** Walk the `Done when`: benchmark winner (cost argmin), evaluator label (cost argmin, unchanged), both reports' cost columns (cost winners) — one rule, each artifact names it.

## 5. Definite Acceptance Criteria
1. The benchmark's reported winner, the evaluator's label, and both reports' cost columns all follow the minimum-composite-cost rule (`Done when` of the entry).
2. Both artifacts' methodology sections explicitly name that rule; the -2.93% vs -2.951% discrepancy is gone — one number for the same subset, with the superseded figure labeled historical.
3. Same-subset cost reduction agrees across the two artifacts within +-0.01 pp after regeneration.
4. `ctest -R bunny_view_depth_headroom` passes; soundness and oracle-parity gates unchanged; both checker scripts report 0.
5. No production source, header, or CMake change; artifacts regenerated by running the suite, not hand-edited; English only.
