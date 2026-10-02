# Audit: Viewpoint_Metric_Profiler_Plan

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 3: Verdict NEEDS WORK (Gaps Present in Plan Specification)**
>   - *Action*: Functional gaps exist in the 33-line draft plan (`plan_viewpoint_metric_profiler.md`). Execute the numbered steps in **Prioritized Action List** to expand the plan with explicit C++ struct contracts, matrix unprojection formulas, zero-allocation ray cache lifetime rules, and the normative test matrix before implementing C++ code.

- **Date:** 2026-10-02 12:25:34
- **Scope:** [.ignore/implementation/plan_viewpoint_metric_profiler.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md)
- **Target/Oracle:** [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L336-L347), [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1), and [TraversalKernel.hpp](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/TraversalKernel.hpp).
- **Method:** Plan audit, architectural contract mapping, matrix math verification.
- **Overall verdict:** NEEDS WORK
- **Alignment score:** 67% (4 met, 2 partial, 0 missed of 6 requirements)

## Summary
The draft plan for `viewpoint-metric-profiler` ([`plan_viewpoint_metric_profiler.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md)) correctly outlines the high-level goals of camera frustum ray grid generation, traversal counting via `TraceRaySet`, and compound cost scoring. However, as a 33-line high-level outline, it lacks the detailed architectural specification required by NOSP standards: explicit C++ type contracts (`ViewpointProfilerConfig`, `ViewpointMetrics`), exact headless matrix unprojection formulas ($V^{-1} P^{-1}$), zero-allocation memory model rules, and a normative test matrix.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Headless $M \times M$ Camera Ray Grid Generation | Explicit `todo.md` L339-L341 | PARTIAL | [plan_viewpoint_metric_profiler.md:19-21](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L19-L21) | Mentions $M \times M$ grid and unprojecting, but permits `GetScreenToWorldRay` which violates headless requirement (L340). |
| R2 | Ray Grid Caching (`std::span<const Ray>`) | Explicit `todo.md` L342 | PARTIAL | [plan_viewpoint_metric_profiler.md:31](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L31) | Mentions zero allocation during evaluation, but lacks pre-allocated ray buffer contract and lifetime specification. |
| R3 | Ray-Box & Traversal Counting (`TraceRaySet`) | Explicit `todo.md` L343 | GOOD | [plan_viewpoint_metric_profiler.md:24](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L24) | Directly delegates to `TraceRaySet` instrumented counter path. |
| R4 | Auxiliary Metrics (Overlap, Area Ratio, Hits) | Explicit `todo.md` L344 | GOOD | [plan_viewpoint_metric_profiler.md:25](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L25) | Includes overdraw, overlap area, and ray-box counters. |
| R5 | Frozen Cost Contract ($C = C_t \cdot \text{boxTests} + C_i \cdot \text{triTests}$) | Explicit `todo.md` L345 | GOOD | [plan_viewpoint_metric_profiler.md:25](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L25) | Scoring matches frozen cost formula. |
| R6 | Normative Test Matrix & Sanity Anchors | Explicit `todo.md` L346-L347 | GOOD | [plan_viewpoint_metric_profiler.md:30](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L30) | Single-leaf sanity anchor ($C = C_i \cdot \text{rays} \cdot N_{\text{tri}}$) and budget test criteria specified. |

## Findings

### Bugs
None found in draft.

### Needs Work

#### W1 [Medium] Unproject math permits window-dependent `GetScreenToWorldRay` — `plan_viewpoint_metric_profiler.md:21`
- **Gap:** Item 2 states "Unproject rays using Raylib `GetScreenToWorldRay` or view-projection matrix inverse". `GetScreenToWorldRay` relies on active window dimensions (`GetScreenWidth()`, `GetScreenHeight()`) and breaks headless test execution.
- **Work required:** Specify explicit matrix math using `MatrixInvert(MatrixMultiply(view, proj))` on pure Raylib `Matrix`/`Vector3` structures without calling Raylib GUI window functions.

#### W2 [Medium] Missing explicit C++ type definitions and module layout — `plan_viewpoint_metric_profiler.md:1-33`
- **Gap:** Lacks explicit C++ struct definitions for `ViewpointProfilerConfig`, `ViewpointMetrics`, `RayGridCache`, and `ViewpointMetricProfiler` class methods.
- **Work required:** Define exact struct layouts in `nosp::camera` namespace, including `std::span` views for zero-allocation ray evaluation.

#### W3 [Low] Missing detailed normative test matrix breakdown — `plan_viewpoint_metric_profiler.md:29-32`
- **Gap:** Acceptance criteria list general properties, but lack concrete test matrix rows (e.g. `single-leaf-anchor`, `headless-unproject-accuracy`, `jitter-determinism`, `budget-evaluation`).
- **Work required:** Add normative test table matching `todo.md` L339-L347 requirements.

### Out of Scope / Misaligned
None.

### Good
- **Traceability:** References `todo_camera_rig.md` and `architectural_solution.md` §3.1.
- **Cost Formula Alignment:** Aligns with frozen cost specification ($C = C_t \cdot N_{\text{box}} + C_i \cdot N_{\text{tri}}$).

## Prioritized Action List
1. Expand `.ignore/implementation/plan_viewpoint_metric_profiler.md` to include explicit C++ API declarations, pure matrix unproject equations, and normative test specifications.
2. Re-audit updated plan to verify 100% alignment before initiating C++ source implementation.

## Assumptions & Limits
- Camera ray grid uses standard pinhole perspective model with $M \times M$ pixel-center sampling ($M \in [16, 128]$, default 64).
