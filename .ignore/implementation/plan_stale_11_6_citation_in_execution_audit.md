# Implementation Plan: Annotate the Stale 11.6% Citation in the Execution Audit

**Feature Name:** `stale-11-6-citation-in-execution-audit`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `audits/audit_20261005-224709_View_Aligned_Depth_Slicing_Execution.md` (annotation of the R19 row and the Gap bullet)
**Architectural References:**
- Backlog entry `stale-11-6-citation-in-execution-audit`: `.ignore/todo/todo.md` (line 1678)
- Provenance source for the retired instrument: GROUP 5 HISTORY note in `tests/spatial/test_view_aligned_splitter.cpp`
- Plan Prompt STEP 2 (backlog linking & traceability): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The timestamped audit records R19 ("Traversal Efficiency >= 15%") as `PARTIAL` with the evidence "Synthetic test mesh yields 11.6%" (line 65), and repeats "$11.6\%$ in-suite" in its Gap bullet (line 77). That figure was produced by the retired test-local BVH instrument — it pushed a node's right child at the wrong offset, skipped subtrees, and undercounted box tests ~20x; nothing else in the repository shares the instrument. The shared kernel on the same pose and ray set measures -0.5% (19142 vs 19050 box tests; triTests 5016 vs 4839), consistent with the real-bunny benchmark's -4.13%. A reader today can easily mistake 11.6% for a production-kernel measurement.

### 1.2 Goals
- Annotate (never rewrite) the audit so 11.6% reads unambiguously as a retired-instrument figure, superseded by shared-kernel numbers.
- Point readers at the surviving production measurement.

### 1.3 Non-Goals
- No rewriting of the original rows, evidence cells, verdicts, or timestamps — the audit is a timestamped record; R19's `PARTIAL` status is not re-evaluated here.
- No edits to other audits, no test or source changes (retiring the instrument itself is `superseded-informational-box-test-comparison`).
- No edits to any backlog file.

## 2. Architectural Principles & Golden Rules
- **Record integrity first:** original wording and numbers stay byte-identical; annotations are additive, visually distinct, and dated.
- **Evidence carries provenance:** every occurrence of 11.6% is immediately adjacent to its retired-instrument qualifier.
- **Quote, don't recompute:** superseding figures are copied from their sources, not re-derived.
- **Reference hygiene and English only.**

## 3. Already-Implemented / Baseline State
- `audits/audit_20261005-224709_View_Aligned_Depth_Slicing_Execution.md` exists; grep `11.6` finds exactly 2 hits: the R19 table row (line 65) and the Gap bullet (line 77).
- The R19 row cites `todo_spatial_splitting.md:107` and `test_view_aligned_splitter.cpp:35-38` as evidence — the latter is the GROUP 5 HISTORY note, which already documents the retired instrument's "+11.6%" and the -4.13% production figure (`bunny_view_depth_headroom`).
- The superseding evidence exists and is quotable: shared-kernel same-pose measurement -0.5% (19142 vs 19050 box tests; triTests 5016 vs 4839) from the entry's own record, and -4.13% mean box-test reduction in `.ignore/benchmark_results/bunny_view_depth_headroom.md` (line 56).
- No annotation mechanism exists in the audit yet — it carries no post-audit annotation section today.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Evidence Pack
- **Stage 1, Item 1:** Grep the audit for `11.6` and record every occurrence (line 65 R19 row, line 77 Gap bullet) in the plan's Execution Status; re-run the grep after annotation to prove full coverage.
- **Stage 1, Item 2:** Assemble the superseding evidence verbatim: the shared-kernel figure with counts (-0.5%, 19142 vs 19050 box tests; triTests 5016 vs 4839, same pose, same ray set), the real-bunny criterion figure (-4.13% in `bunny_view_depth_headroom.md`), and the instrument provenance (test-local BVH skipped subtrees, undercounted ~20x; retired by the shared-kernel switch).

### Stage 2: Annotation
- **Stage 2, Item 1:** Append a clearly headed, dated "Post-audit annotation" blockquote right after the requirements table (and a second one under the Gap bullet) stating: 11.6% came from a retired test-local instrument that no other code shares; it is superseded by the shared-kernel measurement (-0.5% on the same pose and ray set, counts above) and must not be read as a production-kernel measurement; the production figure on the real bunny is -4.13% per `.ignore/benchmark_results/bunny_view_depth_headroom.md`.
- **Stage 2, Item 2:** Add a minimal marker (e.g. a dagger) at each original 11.6% occurrence pointing to the annotation; the original sentence, numbers, and `PARTIAL` verdict remain verbatim — the diff may contain additions only.
- **Stage 2, Item 3:** State inside the annotation that it does not re-grade R19: the `PARTIAL` status and the row's original evidence text stand as recorded; only the figure's provenance is corrected for readers.

### Stage 3: Verification
- **Stage 3, Item 1:** Human read-through of the R19 row and the Gap bullet: each 11.6% occurrence is adjacent to its marker/qualifier, and the annotation names both superseding figures with their sources.
- **Stage 3, Item 2:** `grep 11.6 audits/audit_20261005-224709_View_Aligned_Depth_Slicing_Execution.md` -> every hit sits inside an annotated span; a diff of the file shows additions only (original rows untouched).
- **Stage 3, Item 3:** Cross-check each quoted number against its source (entry evidence, `bunny_view_depth_headroom.md`); `node .ignore/scripts/check-orphan-references.js` and `node .ignore/scripts/check-orphaned-plans.js` report 0 after the path citations are added.

## 5. Definite Acceptance Criteria
1. A reader of the audit cannot mistake 11.6% for a production-kernel measurement (`Done when` of the entry): both occurrences carry a marker to a dated annotation that names the figure retired-instrument and superseded.
2. The annotation quotes the superseding evidence: -0.5% shared kernel (19142 vs 19050 box tests; triTests 5016 vs 4839) and -4.13% real-bunny figure with its artifact path.
3. The original record is preserved verbatim — diff shows additions only; R19's `PARTIAL` verdict unchanged.
4. Diff surface is exactly the one audit file; English only.
