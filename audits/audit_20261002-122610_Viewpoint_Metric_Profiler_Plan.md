# Audit: Viewpoint_Metric_Profiler_Plan

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Plan Alignment, 0 Open Design Flaws)**
>   - *Action*: The expanded implementation plan (`plan_viewpoint_metric_profiler.md`) is fully sound, mathematically explicit, and compliant with all NOSP quality standards. Proceed to implement `ViewpointMetricProfiler.hpp`, `ViewpointMetricProfiler.cpp`, and `test_viewpoint_metric_profiler.cpp`.

- **Date:** 2026-10-02 12:26:10
- **Scope:** [.ignore/implementation/plan_viewpoint_metric_profiler.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md)
- **Target/Oracle:** [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L336-L347), [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1), and [TraversalKernel.hpp](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/TraversalKernel.hpp).
- **Method:** Plan audit, architectural contract verification, matrix unprojection math verification.
- **Overall verdict:** GOOD
- **Alignment score:** 100% (6 met, 0 partial, 0 missed of 6 requirements)

## Summary
The expanded implementation plan for `viewpoint-metric-profiler` ([`plan_viewpoint_metric_profiler.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md)) is complete, mathematically explicit, and fully aligned with NOSP requirements. It specifies a headless $M \times M$ camera ray grid generator using pure inverse View-Projection matrix math ($M_{\text{inv}} = (P \times V)^{-1}$), eliminating Raylib windowing dependencies. The zero-allocation execution model (`std::span<const Ray>`), primary cost formula ($C = C_t \cdot N_{\text{box}} + C_i \cdot N_{\text{tri}}$), auxiliary metrics collection, and normative test matrix (including the single-leaf sanity anchor) are fully detailed.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Headless $M \times M$ Ray Grid Generation | Explicit `todo.md` L339-L341 | GOOD | [plan_viewpoint_metric_profiler.md:57-73](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L57-L73) | Uses pure $M_{\text{inv}} = (P \times V)^{-1}$ unprojection with optional seeded sub-pixel jitter. |
| R2 | Ray Grid Caching (`std::span<const Ray>`) | Explicit `todo.md` L342 | GOOD | [plan_viewpoint_metric_profiler.md:46-51](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L46-L51) | Accepts pre-generated `std::span<const Ray>` to evaluate candidate BVHs without per-candidate allocation. |
| R3 | Ray-Box & Traversal Counting (`TraceRaySet`) | Explicit `todo.md` L343 | GOOD | [plan_viewpoint_metric_profiler.md:47-51](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L47-L51) | Directly leverages `nosp::spatial::TraceRaySet` instrumented counter path. |
| R4 | Auxiliary Metrics (Overlap, Area Ratio, Hits) | Explicit `todo.md` L344 | GOOD | [plan_viewpoint_metric_profiler.md:30-38](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L30-L38) | Captures hit count, coverage, child AABB overlap rays, and child surface area ratio. |
| R5 | Frozen Cost Contract ($C = C_t \cdot \text{boxTests} + C_i \cdot \text{triTests}$) | Explicit `todo.md` L345 | GOOD | [plan_viewpoint_metric_profiler.md:30](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L30) | Primary cost calculated as $C = C_t \cdot \text{boxTests} + C_i \cdot \text{triTests}$ ($C_t = 1.0, C_i = 1.2$). |
| R6 | Normative Test Matrix & Sanity Anchors | Explicit `todo.md` L346-L347 | GOOD | [plan_viewpoint_metric_profiler.md:77-85](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_viewpoint_metric_profiler.md#L77-L85) | Includes single-leaf anchor ($C_i \cdot \text{rays} \cdot N_{\text{tri}}$), headless accuracy, jitter determinism, and budget tests. |

## Findings

### Bugs
None found.

### Needs Work
None found.

### Out of Scope / Misaligned
None found.

### Good
- **Headless Guarantee:** Completely eliminates dependency on OpenGL / Raylib window functions (`GetScreenToWorldRay`), allowing full CTest execution in headless build pipelines.
- **Zero Allocation:** Reuses pre-allocated ray grid vectors across split evaluations.

## Prioritized Action List
1. Proceed to C++ implementation of `include/nosp/camera/ViewpointMetricProfiler.hpp` and `src/camera/ViewpointMetricProfiler.cpp`.
2. Add `tests/camera/test_viewpoint_metric_profiler.cpp` and update `CMakeLists.txt`.
3. Verify test suite with `ctest`.

## Assumptions & Limits
- $M \times M$ default ray grid is $64 \times 64 = 4096$ rays per camera pose.
