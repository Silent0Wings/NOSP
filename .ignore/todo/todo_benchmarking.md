# NOSP Sub-Task: Comparative Benchmarking & Telemetry (`todo_benchmarking.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.4](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#34-spatial-partitioning-comparison-suite)

---

## Features & Task Specifications

- [ ] **comparison-harness**: Unified test harness executing side-by-side benchmarking across all spatial partition backends (Difficulty: Medium, Effort: Medium — `src/benchmark/ComparisonHarness.cpp`, `include/nosp/benchmark/ComparisonHarness.hpp`) — plan: `.ignore/implementation/plan_comparison_harness.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide automated, repeatable comparative runs across all 5 backends: `BruteForceIndex`, `UniformGridIndex`, `OctreeIndex`, `BVHIndex`, and `NOSPNeuralIndex`.
    - Ensure zero bias: enforce identical camera paths, identical candidate objects, and shared frustum intersection functions.
  - **Behaviors to Implement:**
    - Feed identical camera orbit sequences to each spatial structure.
    - Validate query parity: verify that every backend returns the exact same visible object set as the `BruteForceIndex` oracle.
    - Measure build time, update time, query time, and memory usage.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `backend-registry`: Register all spatial backend instances under `SpatialIndex` interface.
    - [ ] `orbit-playback-runner`: Replay recorded camera trajectories through all registered backends.
    - [ ] `oracle-parity-checker`: Assert set equivalence against `BruteForceIndex` output for every viewpoint.

- [ ] **metrics-telemetry-collector**: Collect isolated CPU/GPU timings using Google Benchmark and Tracy profiler zones (Difficulty: Medium, Effort: Medium — `src/benchmark/MetricsCollector.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`) — plan: `.ignore/implementation/plan_metrics_telemetry_collector.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide microsecond-precision timing for partition operations isolated from rendering overhead.
    - Instrument whole-frame interactive visualization with Tracy CPU/GPU zones.
  - **Behaviors to Implement:**
    - Implement headless Google Benchmark cases for `Build()`, `Update()`, and `Query()`.
    - Add Tracy profiling zones: `ZoneScopedN("Partition Query")`, `ZoneScopedN("Neural Inference")`, `ZoneScopedN("Instance Submission")`.
    - Record peak memory footprint and node allocation counts per backend.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `google-benchmark-cases`: Define `BENCHMARK_F` fixtures for each spatial index.
    - [ ] `tracy-profiler-instrumentation`: Decorate critical execution sections with Tracy macros.
    - [ ] `memory-usage-tracker`: Query and record heap usage of each data structure.

- [ ] **automated-report-exporter**: Generate publication-ready CSV and Markdown performance comparison reports (Difficulty: Low, Effort: Low — `src/benchmark/ReportExporter.cpp`, `include/nosp/benchmark/ReportExporter.hpp`) — plan: `.ignore/implementation/plan_automated_report_exporter.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Export comprehensive benchmark summaries to `.ignore/benchmark_results/` in Markdown and CSV formats.
  - **Behaviors to Implement:**
    - Generate summary tables: Build Time (ms), Query Latency (µs), Visible Instances Count, Memory Footprint (KB), Parity with Oracle (%).
    - Calculate speedup factors: NOSP vs Brute Force, NOSP vs Uniform Grid, NOSP vs Octree, NOSP vs BVH.
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `csv-table-generator`: Output structured machine-readable CSV.
    - [ ] `markdown-report-formatter`: Output publication-grade formatted markdown tables.
    - [ ] `summary-statistics-calculator`: Compute mean, median, 95th percentile, and standard deviation.
