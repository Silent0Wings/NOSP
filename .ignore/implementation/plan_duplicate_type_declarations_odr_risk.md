# Implementation Plan: Duplicate Type Declarations and ODR Risk

**Feature Name:** `duplicate-type-declarations-odr-risk`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `include/nosp/benchmark/ReportExporter.hpp` (include AutomatedReportExporter.hpp, eliminate duplicate structs & inline functions)
- `include/nosp/camera/ViewpointMetricProfiler.hpp` (cross-reference to nosp::spatial::ViewpointMetricProfiler)
- `include/nosp/neural/PoseTensorEncoder.hpp` (distinction doc comment vs nosp::camera::PoseSerializer)
- `include/nosp/benchmark/ProfilingHooks.hpp` (ScopedZone preprocessor pair comment)

**Architectural References:**
- Backlog entry: `duplicate-type-declarations-odr-risk` in `.ignore/todo/todo.md` line 1741

---

## 1. Problem Statement & Scope

### 1.1 Problem
Identical type names were declared in multiple headers:
- `nosp::benchmark::BenchmarkMetrics`, `ViewpointMetrics`, `BackendDataset`, `ReportConfig`, `BackendTypeToString`, and `CalculateSpeedupFactor` were declared in BOTH `ReportExporter.hpp` and `AutomatedReportExporter.hpp`.
- `ViewpointMetricProfiler` exists in both `nosp::camera` and `nosp::spatial` with asymmetric doc comments.
- `PoseTensorEncoder` exists in `nosp::neural` while `PoseSerializer` exists in `nosp::camera`.
- `ProfilingHooks.hpp` declares `ScopedZone` twice (conditional on `NOSP_TRACY_ACTIVE`).

### 1.2 Solution
1. `ReportExporter.hpp` now includes `nosp/benchmark/AutomatedReportExporter.hpp` directly and reuses the canonical benchmark metric types and functions, eliminating redundant declarations and inline/extern ODR conflicts.
2. `nosp::camera::ViewpointMetricProfiler.hpp` now contains explicit cross-referencing to `nosp::spatial::ViewpointMetricProfiler`.
3. `nosp::neural::PoseTensorEncoder.hpp` explicitly documents the boundary distinction from `nosp::camera::PoseSerializer`.
4. `ProfilingHooks.hpp` clarifies the mutually exclusive `#if NOSP_TRACY_ACTIVE` compilation branches for `ScopedZone`.

## 2. Verification
- Built full test suite and binaries with zero ODR conflicts or compilation errors.
- Verified all benchmark and spatial tests pass.
