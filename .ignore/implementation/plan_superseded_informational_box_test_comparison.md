# Implementation Plan: Retire the Superseded Informational Box-Test Comparison (Group 5)

**Feature Name:** `superseded-informational-box-test-comparison`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `tests/spatial/test_view_aligned_splitter.cpp` (`TestDepthFamilyVsAxisFamily` definition + call, suite-header bullet 5, GROUP 5 HISTORY note)
**Architectural References:**
- Backlog entry `superseded-informational-box-test-comparison`: `.ignore/todo/todo.md` (line 1484)
- Companion entry whose audit citation depends on this suite's provenance note: `stale-11-6-citation-in-execution-audit`, `.ignore/todo/todo.md` (line 1678)
- Plan Prompt STEP 2 (backlog linking & traceability): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`TestDepthFamilyVsAxisFamily` (lines 1086-1208 of `tests/spatial/test_view_aligned_splitter.cpp`) prints an informational depth-vs-axis box-test delta for ONE synthetic pose. Its `NOSP_VIEW_DEPTH_WITH_REPO_BUILDER` conditional is already gone and the block now scores through the shared kernel (`SplitConstrainedBuilder::BuildWithSplit` + `TraceRaySet`), but it asserts nothing, measures a single synthetic pose, and its weaker number invites quotation — the "+11.6%" figure the backlog quoted for months against the 15% target originated from this comparison's retired test-local instrument. The real measurement is `bunny_view_depth_headroom` (real Stanford Bunny, 48 poses). The entry's second sub-task (`point-readers-at-the-real-benchmark`) is already closed: the rewritten GROUP 5 HISTORY note names `bunny_view_depth_headroom` as the criterion home.

### 1.2 Goals
- Delete the comparison block so exactly one traversal-reduction measurement remains in the repository, and it runs on the real bunny.
- Preserve the retired-instrument provenance story that the execution audit's R19 row still cites via this suite (lines 35-38).

### 1.3 Non-Goals
- No changes to `tests/spatial/test_bunny_view_depth_headroom.cpp` or its artifacts — they are the surviving measurement.
- No dedup of the `usableRoot` predicate (separate entry `usable-root-gate-duplicated-across-suites`).
- No CMake changes: the suite's link line already covers the remaining tests.

## 2. Architectural Principles & Golden Rules
- **Single source of criterion truth:** the 15% traversal-reduction number lives only in `bunny_view_depth_headroom`.
- **Timestamped records stay intact:** where an external record (the execution audit) cites this file, annotate/condense — never silently delete the explanation.
- **Delete definition and call together:** one change, no orphaned call and no unused-function warning.
- **Minimal diff:** only `tests/spatial/test_view_aligned_splitter.cpp` changes; English only.

## 3. Already-Implemented / Baseline State
- Repo-wide grep: `TestDepthFamilyVsAxisFamily` has exactly 3 hits, all in the target file — definition (line 1086), the `depth-vs-axis` printf (line 1198), the `main()` call (line 1218). No other translation unit or document references it.
- Suite header still advertises the comparison as bullet 5 (lines 27-28) and carries the GROUP 5 HISTORY note (lines 30-57) documenting why the link line grew and that the retired test-local BVH undercounted box tests ~20x, producing the "+11.6%" figure while production measures -4.13% (`bunny_view_depth_headroom`).
- The execution audit's R19 row cites `test_view_aligned_splitter.cpp:35-38` as its evidence trail, so lines 30-57 must keep explaining the retired instrument after the function is gone.
- The function-local `usableRoot` lambda (line 1141) leaves with the function; other suites keep their own copies (untouched, tracked by the duplicate-predicate entry).
- CTest target `view_aligned_depth_slicing` (`nosp_view_depth_tests`) is registered in `CMakeLists.txt` (lines 542-558).

## 4. Staged Implementation Breakdown

### Stage 1: Pre-Removal Provenance Preservation
- **Stage 1, Item 1:** Record the provenance facts to survive the deletion (Execution Status): retired test-local instrument undercounted ~20x; shared kernel on the same synthetic pose measures about -0.5%; the criterion figure on the real bunny is -4.13% in `.ignore/benchmark_results/bunny_view_depth_headroom.md`.
- **Stage 1, Item 2:** Condense the GROUP 5 HISTORY note (lines 30-57) into a short provenance comment keeping: why the two extra TUs sit on the link line, the retired instrument's +11.6% provenance and its ~20x undercount, and `bunny_view_depth_headroom` as the criterion home — so the audit's citation of lines 35-38 still lands on an explanation.

### Stage 2: Removal
- **Stage 2, Item 1:** Delete the `TestDepthFamilyVsAxisFamily` definition (lines 1086-1208) and its `main()` call (line 1218) in the same change.
- **Stage 2, Item 2:** Delete suite-header bullet 5 (lines 27-28) and renumber the remaining bullets; adjust the condensed history comment so nothing describes a Group 5 that no longer exists.
- **Stage 2, Item 3:** Leave the `bunny_view_depth_headroom` criterion-home reference in the header intact (the already-closed `point-readers-at-the-real-benchmark` sub-task).

### Stage 3: Verification
- **Stage 3, Item 1:** Build `nosp_view_depth_tests` and run `ctest -R view_aligned_depth_slicing` — all remaining checks (interval math, degenerate handling, conservation/parity/determinism, trajectory parity, zero-alloc) green, warning-clean.
- **Stage 3, Item 2:** Repo-wide grep `TestDepthFamilyVsAxisFamily` and `depth-vs-axis` -> 0 hits outside the condensed provenance comment; no printed synthetic traversal-reduction number remains in `tests/`.
- **Stage 3, Item 3:** `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` both report 0; confirm the surviving traversal-reduction measurement runs on `external/3d/bunny.obj.txt`.
- **Stage 3, Item 4:** Cross-entry gate with `group5-candidate-budget-asymmetry`: if that plan's budget labeling landed first, it is removed together with the block (no conflict); if this removal lands first, that entry closes as satisfied because no asymmetric output is printed at all. Record the observed order in Execution Status.

## 5. Definite Acceptance Criteria
1. Exactly one traversal-reduction measurement remains in the repository and it runs on the real bunny (`Done when` of the entry).
2. `TestDepthFamilyVsAxisFamily` has 0 references; `nosp_view_depth_tests` builds without warnings and `ctest -R view_aligned_depth_slicing` passes.
3. The retired-instrument provenance (+11.6% from the test-local BVH, ~20x undercount, -4.13% production figure) remains readable at the audit's cited location.
4. Diff surface is exactly `tests/spatial/test_view_aligned_splitter.cpp`; no CMake, no artifact, no backlog edits; English only.
