# Implementation Plan: Automated Report Exporter
> **Component:** `automated-report-exporter` | **Difficulty:** Low | **Effort:** Low  
> **Source Target:** `src/benchmark/ReportExporter.cpp`, `include/nosp/benchmark/ReportExporter.hpp`  
> **Traceability:**  
> - **Todo Item:** [automated-report-exporter](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_benchmarking.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.4)  
> **Status:** 🟢 Completed (implemented as `AutomatedReportExporter`; the stricter tracker sub-tasks remain open — see todo.md)  

`AutomatedReportExporter` lives in `include/nosp/benchmark/AutomatedReportExporter.hpp` + `src/benchmark/AutomatedReportExporter.cpp`, now covered by `tests/benchmark/test_report_exporter.cpp` and registered with `ctest` as `report_exporter` (`Checks: 190, Failures: 0`). The suite is the plan's test target; the class keeps its name rather than the todo's `ReportExporter.hpp`, since the implementation already existed and a second exporter would be a duplicate.

---

## 1. Abstracted Goals
- Export publication-ready CSV and Markdown performance comparison reports to `.ignore/benchmark_results/`.
- Compute speedup factors, statistical percentiles (p50, p95), and parity confirmation.

---

## 2. Staged Implementation Plan

### Stage 1: Statistics Aggregator & Speedup Calculation
- [x] **Item 1:** Compute mean, median, 95th percentile, and standard deviation for each backend. — Now pinned by known-answer tests including an even-length median (averages the two middle samples) and a symmetric set whose P95 is checkable by hand.
- [x] **Item 2:** Calculate speedup multipliers: NOSP vs Brute Force, Uniform Grid, Octree, BVH. — `CalculateSpeedupFactor(baseline, test)`; its header comment claimed the inverse of what the implementation does and was corrected to match the code, because the Markdown "× faster than" rows and the `> 1.0` recommendations depend on that direction.

### Stage 2: CSV & Markdown Formatting
- [x] **Item 3:** Output structured CSV file with raw per-viewpoint records. — The `CullingRatio` column had been hardcoded to `0.0`; it is now computed per viewpoint. New `NeuralInferenceLatencyUs` and `SAHHeadroomPercent` columns are appended (headroom is higher-is-better and max-highlighted; neural latency is lowest-among-positive-reporters because `0` means "not neural"), and `ExportTimingBreakdown()` emits nanosecond rows through `std::to_chars` into a once-reserved buffer. `ExportCSV("summary")` previously wrote a bare `./summary` with no directory or extension, contradicting its own doc; bare names now resolve to `<outputDirectory>/<name>.csv` and create the directory, while `ExportAll`'s paths stay byte-identical.
- [x] **Item 4:** Output clean Markdown summary tables with bold performance highlights.

---

## 3. Acceptance Criteria & Verification
- [x] Generates valid Markdown tables and parseable CSV files. — CSV fields are parsed back with `std::strtod` and compared to hand-computed inputs.
- [x] Reports highlight speedups, memory footprints, and oracle validation results.
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion. — Annotated as **partial**: the tracker's long-format `(scenario, backend, metric, rep, value)` CSV, bootstrap CIs, speedups-with-CI and the provenance header are not implemented, and reports are generated from in-memory metrics rather than re-derived from a raw CSV.
