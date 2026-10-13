# Implementation Plan: Name the Candidate-Budget Asymmetry in the Group 5 Output

**Feature Name:** `group5-candidate-budget-asymmetry`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `tests/spatial/test_view_aligned_splitter.cpp` (`TestDepthFamilyVsAxisFamily` output line, suite-header bullet 5)
**Architectural References:**
- Backlog entry `group5-candidate-budget-asymmetry`: `.ignore/todo/todo.md` (line 1683)
- Fair comparison (identical views and identical metrics): `.ignore/design_intent.md` §1.2
- Interaction entry that may retire the same block: `superseded-informational-box-test-comparison`, `.ignore/todo/todo.md` (line 1484)

---

## 1. Problem Statement & Scope

### 1.1 Problem
Group 5 (`TestDepthFamilyVsAxisFamily`, lines 1086-1208 of `tests/spatial/test_view_aligned_splitter.cpp`) compares "forced view-depth root vs best axis-aligned root" as the plan asks, but the minima are taken over unequal budgets: the view-depth family scans 19 `kViewDepthSweep` candidates (line 1157) while the axis family scans 3 axes x 19 t values = 57 candidates (lines 1176-1191). The printed delta (lines 1198-1207) never says so, so a reader can easily mistake the 19-vs-57 minima for an equal-budget comparison. `test_bunny_view_depth_headroom` labels its equivalent baseline "best-tuned (3 axes x 19 offsets)" precisely to avoid this misreading.

### 1.2 Goals
- The Group 5 output names the candidate budget per family and flags the comparison as budget-asymmetric.
- Optionally expose per-axis minima so the axis family can be read three ways before the cross-axis minimum.

### 1.3 Non-Goals
- No change to the selection rule (box tests), the degenerate-root gate, or the ray set — the comparison stays byte-for-byte comparable.
- No new assertions: Group 5 stays informational (the 15% criterion belongs to `bunny_view_depth_headroom`).
- No removal of the block (that is `superseded-informational-box-test-comparison`); no CMake or production changes.

## 2. Architectural Principles & Golden Rules
- **Fairness means honest labels:** a harder baseline is fine (`.ignore/design_intent.md` §1.2) as long as the output states the budget difference.
- **Informational stays informational:** printf-only change; zero effect on pass/fail.
- **Minimal diff:** wording and bookkeeping only; deterministic output preserved.
- **Reference hygiene and English only.**

## 3. Already-Implemented / Baseline State
- `TestDepthFamilyVsAxisFamily`: view loop over `kViewDepthSweep` (19 t values, line 1157); axis loop 3 x 19 (lines 1176-1191); both families select by box tests with the shared `usableRoot` rejection (comment at lines 1149-1152).
- The printf at lines 1198-1207 prints counts, delta and rejected-root tallies but names no candidate budgets.
- Suite header bullet 5 (lines 27-28) advertises the comparison without mentioning the asymmetry.
- Precedent: `.ignore/benchmark_results/bunny_view_depth_headroom.md` Methodology (line 31) reads "Tuned baseline: 3 axes x 19 offsets (a HARDER baseline than the criterion asks for)".
- CTest target `view_aligned_depth_slicing` (`nosp_view_depth_tests`) is registered in `CMakeLists.txt` (lines 542-558).

## 4. Staged Implementation Breakdown

### Stage 1: Output Semantics
- **Stage 1, Item 1:** Extend the Group 5 printf (lines 1198-1207) to name both budgets: "view-depth family: 19 candidates (kViewDepthSweep)" vs "axis family: 57 candidates (3 axes x 19 t)", and tag the delta "[informational; UNEQUAL search budget 19 vs 57]".
- **Stage 1, Item 2:** Print the per-axis minima (best box tests per axis before the cross-axis minimum) alongside the global axis winner, mirroring the "best-tuned" naming precedent of `test_bunny_view_depth_headroom`.
- **Stage 1, Item 3:** Update suite-header bullet 5 (lines 27-28) to state the unequal budget where the comparison is advertised.

### Stage 2: Consistency
- **Stage 2, Item 1:** Leave selection (box tests), `usableRoot` rejection, the ray set, and every CHECK untouched — the suite remains informational and its numbers stay comparable to previous runs.
- **Stage 2, Item 2:** Wording pass: all budget mentions agree (19 / 57 / 3 x 19), and the counts printed match the actual loop bounds.

### Stage 3: Verification
- **Stage 3, Item 1:** Build `nosp_view_depth_tests` and run `ctest -R view_aligned_depth_slicing` — green; capture stdout and confirm the Group 5 line carries both budgets and the unequal-budget marker.
- **Stage 3, Item 2:** Grep the suite for `57` and `UNEQUAL` (present, only in the intended output/comment sites); `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` report 0.
- **Stage 3, Item 3:** Cross-entry gate with `superseded-informational-box-test-comparison`: if that removal has already landed, the block no longer exists, this entry's `Done when` is met vacuously (no asymmetric output is printed at all), and the entry closes without code changes; if this labeling lands first, the removal deletes it together with the block — no conflict. Record the observed order in Execution Status.

## 5. Definite Acceptance Criteria
1. The Group 5 output names the 19-vs-57 candidate budgets and flags the comparison as unequal-budget (`Done when` of the entry: no reader can mistake the minima for an equal-budget comparison).
2. Per-axis minima appear in the output (per-axis view of the 57-candidate family).
3. `ctest -R view_aligned_depth_slicing` passes with no new assertions; the delta figure itself is unchanged by this entry.
4. Diff surface is exactly `tests/spatial/test_view_aligned_splitter.cpp`; no CMake, production, artifact, or backlog edits; English only.
