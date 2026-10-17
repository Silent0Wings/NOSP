# Implementation Plan: Split-Family Comparison Report ("which orientation is best")

**Feature Name:** `family-comparison-report`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C12
**Depends on:** `split-family-registry`; consumes families 2–4 as they land; `headroom-ceiling-precheck` (shares the audit library)
**Target Files:**
- `src/tools/FamilyCompare.cpp` (new `nosp_family_compare` executable), `CMakeLists.txt`
- `src/spatial/HeadroomEvaluator.cpp` (reuse the audit functions)
- `tests/spatial/test_family_compare.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user's requirement: "try multiple and see which one is best — all are valid". There is no tool that compares families on equal terms. The existing view-depth comparisons are scattered across tests and reports, use different selection conventions (`winner-selection-convention-diverges-from-labeler`), mix guard-refused winners in (`benchmark-gate-weaker-than-production-guard`), and compare unequal candidate budgets (`group5-candidate-budget-asymmetry`).

### 1.2 Scope
`nosp_family_compare --dataset X.nospds [--hier X.hier] --out report` reads `.nospds` + `.nospfam` and writes markdown + CSV:
1. **Per family:** oracle C/C_SAH (mean, median, p10, p90), the % of views beating SAH by ≥ 1%, the best constant candidate, candidate count, degenerate fraction.
2. **Head-to-head:** for each view, which family holds the overall best candidate. Report win counts and win share, with ties within 0.1% marked as ties.
3. **Equal-budget view:** subsample every family to the same number of candidates (the smallest family's count, uniformly over its offset/normal grid; deterministic) and repeat 1–2. This answers "is the win just a bigger search budget?"
4. **Orientation diagnostics** (from the free family): histograms of the angle from the best free normal to the nearest world axis, camera forward, camera right/up, and PCA e0.
5. **View-dependence index** per family: the oracle's gain over the family's best constant candidate. This is the number that says whether a *view-conditioned model* could help, as opposed to just picking the best fixed plane.
6. **Hierarchical section** (if `--hier`): per-level family wins.
7. **Verdict lines**, generated from the numbers, never hand-written: e.g. "camera_frame beats axis on 64% of views at equal budget; view-dependence index 3.1% → learnable".

### 1.3 Non-Goals
- No models. This is a pure label analysis.

## 2. Golden Rules
1. **Selection by composite cost** (`Ct·box + Ci·tri`), the labeler's rule, stated in the report's methodology header.
2. **Only guard-respecting candidates** (≥ 5% per side). Since every family uses the shared scorer this holds by construction; the report asserts it and prints the count.
3. **The equal-budget table is mandatory** in every report.
4. **Verdicts are computed.** The generator never emits a sentence whose number is not in a table above it.

## 3. Baseline State (verified 2026-10-06)
- No family-comparison tool exists. The closest are `test_bunny_view_depth_headroom.cpp` (test-only, axis vs depth, box-test winner) and `view_depth_root_plane_report.md` (hand-assembled).

## 4. Implementation Stages
1. Library `CompareFamilies(DatasetView, FamilyView, cfg) -> ComparisonReport`.
2. Equal-budget subsampler (deterministic index stride).
3. Markdown/CSV writers with the verdict generator.
4. CLI; a `compare-families` stage in the orchestrator.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_family_compare.cpp :: winner_by_composite_cost` | fixture where box-test and composite winners differ → the composite winner is reported |
| U | `... :: ties_marked` | two families within 0.1% → reported as a tie, not a win |
| U | `... :: equal_budget_subsample_deterministic` | the same indices on rerun; the subsample size equals the min family count |
| G | `... :: budget_bias_detected` | fixture: family A = family B's candidates + 10× random extras → A wins at full budget, and the equal-budget table shows no significant win |
| G | `... :: verdict_numbers_traceable` | every number in a verdict line appears verbatim in a table in the same report |
| G | `... :: guard_assertion` | an injected sliver candidate (< 5% side) → the tool exits non-zero ("non-guard candidate in family sidecar") |
| N | `... :: missing_family_sidecar` | exit 2 with a clear message |
| D | `... :: deterministic_report` | identical md/csv on rerun (except the timestamp line) |
| I | `... :: bunny_all_families_smoke` | 16-view bunny dataset with families 0–4 → the report has all sections |
| E | `.ignore/benchmark_results/family_comparison_bunny.md` | the canonical full-dataset report; cited from `design_intent.md` §1.3 follow-up and `goal_execution_tracker.md` |

## 6. Risks & Mitigations
- **Conclusions on 1 mesh.** The report header states "single mesh: bunny" and adds the two contrasting meshes when run with `--mesh-set`; cross-mesh claims belong to `cross-mesh-generalization`.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R family_compare --output-on-failure
build\bin\nosp_family_compare.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --out .ignore\benchmark_results\family_comparison_bunny
```

## 8. Done When
- A single command answers "which split family is best on the bunny, per view and overall, at equal budget", and the canonical report exists.

## 9. Plan Review (2026-10-10, planning pass; no code changed)
- **RESOLVED 2026-10-16** (probe: `ls include/nosp/spatial/SplitFamily.hpp src/tools/FamilyCompareMain.cpp` -> both exist; `split-family-registry` is done; the CLI is `nosp_family_compare`, file `FamilyCompareMain.cpp`). Was: **Blocked:** `split-family-registry` is open; no `.nospfam` / `FamilyView` / `SplitFamily` symbol exists in `include/`, `src/` or `tools/`; `src/tools/FamilyCompare.cpp` does not exist. A `precondition-gate` sub-task now guards the start.
- **Statistics to fix before Stage 1:** stratify the equal-budget subsample per normal direction (a flat index stride over a normal × offset grid can alias onto one normal); use pooled `sum(C)/sum(C_SAH)` for every verdict so this report agrees with `HeadroomEvaluator` (`HeadroomEvaluator.hpp:36`), keeping per-view ratio quantiles descriptive; define the tie band as `|C_a − C_b| / min(C_a, C_b) ≤ 0.001` and "beats SAH" as `(C_SAH − C_fam)/C_SAH ≥ 0.01`; the learnability threshold in verdicts is the headroom audit's constant, cited by name; the view-dependence index uses an in-sample best constant and is therefore a lower bound, stated in the report.
- **Fixtures:** the budget-bias and sliver fixtures are built from real bunny rows (another real family's block as "extras"; one real row with its side fraction edited and the CRC recomputed), never generated numbers.
- The nested sub-tasks live in `todo_benchmarking.md`.

## Execution log 2026-10-16
- Angle histograms: `ComputeFreeOrientedAngleStats` (`FamilyAngleReport.cpp`), via `--mesh` when free_oriented is present.
- Guard assertion: `CheckFamilyWinnersGuard` (`FamilyCompareChecks.cpp`) re-classifies each family's per-view winner at the regenerated pose (only winners: re-classifying every finite candidate is one classification per candidate per view); exit 4 on a violation. HTP G 'injected sliver -> non-zero exit' covered in `family_compare_checks` and on a copy of the full pca dataset (exit 4, 1 violation listed).
- Per-level hierarchical wins: `ComputeHierLevelWins` via `--hier` (v1 = axis only).
- Measured: 0 violations on 4 full datasets x 12000 winners; idea-06 1000-view depth-3 labels: axis wins 82.6 % / 64.4 % / 64.1 % at depth 0 / 1 / 2. Report: `.ignore/benchmark_results/family_comparison_guard_levels_bunny.md`.
- Closed: the orchestrator stage `compare-families` exists (`tools/pipeline/stages.py`) and runs in CTest `pipeline_orchestrator`.
