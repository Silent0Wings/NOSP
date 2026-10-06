# NOSP Sub-Task: Comparative Benchmarking & Telemetry (`todo_benchmarking.md`)
> Part of [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) | Spec reference: [architectural_solution.md §3.4](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md#34-spatial-partitioning-comparison-suite)

---

## Features & Task Specifications

- [x] **comparison-harness**: Unified test harness executing side-by-side benchmarking across all spatial partition backends (Difficulty: Medium, Effort: Medium — `src/benchmark/ComparisonHarness.cpp`, `include/nosp/benchmark/ComparisonHarness.hpp`) — plan: `.ignore/implementation/plan_comparison_harness.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide automated, repeatable comparative runs across all 6 backends: `BruteForceIndex`, `UniformGridIndex`, `OctreeIndex`, `BVHIndex`, `IndexiconAdapters`, and `NOSPNeuralIndex`.
    - Ensure zero bias: enforce identical camera paths, identical candidate objects, and shared frustum intersection functions.
  - **Behaviors Implemented:**
    - Feed identical camera orbit sequences to each spatial structure.
    - Validate query parity: verify that every backend returns the exact same visible object set as the `BruteForceIndex` oracle.
    - Measure build time, update time, query time, and memory usage.

- [ ] **metrics-telemetry-collector**: Collect isolated CPU/GPU timings using Google Benchmark and Tracy profiler zones (Difficulty: Medium, Effort: Medium — `src/benchmark/MetricsCollector.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`) — plan: `.ignore/implementation/plan_metrics_telemetry_collector.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Provide microsecond-precision timing for partition operations isolated from rendering overhead.
    - Instrument whole-frame interactive visualization with Tracy CPU/GPU zones.
  - **Behaviors to Implement:**
    - Implement headless Google Benchmark cases for `Build()`, `Update()`, and `Query()`.
    - Add Tracy profiling zones: `ZoneScopedN("Partition Query")`, `ZoneScopedN("Neural Inference")`, `ZoneScopedN("Instance Submission")`.
    - Record peak memory footprint and node allocation counts per backend.
    - Track off-trajectory efficiency ratio $C_{\text{pred}} / C_{\text{best}}$ against the $\le 1.20$ threshold ([ambiguity_model2_lut_generalization.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/ambiguity/ambiguity_model2_lut_generalization.md)).
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `google-benchmark-cases`: Define `BENCHMARK_F` fixtures for each spatial index.
    - [ ] `tracy-profiler-instrumentation`: Decorate critical execution sections with Tracy macros.
    - [ ] `memory-usage-tracker`: Query and record heap usage of each data structure.

- [x] **automated-report-exporter**: Generate publication-ready CSV and Markdown performance comparison reports (Difficulty: Low, Effort: Low — `src/benchmark/ReportExporter.cpp`, `include/nosp/benchmark/ReportExporter.hpp`) — plan: `.ignore/implementation/plan_automated_report_exporter.md` (Stage 1, Item 1)
  - **Targeted Goals:**
    - Export comprehensive benchmark summaries to `.ignore/benchmark_results/` in Markdown and CSV formats.
  - **Behaviors Implemented:**
    - Generate summary tables: Build Time (ms), Query Latency (µs), Visible Instances Count, Memory Footprint (KB), Parity with Oracle (%).
    - Calculate speedup factors: NOSP vs Brute Force, NOSP vs Uniform Grid, NOSP vs Octree, NOSP vs BVH.
    - Output structured CSV and formatted Markdown report.
    - Verified by `tests/benchmark/test_report_exporter.cpp`.

- [ ] **benchmark-build-path-verification**: Verify the `NOSP_BUILD_BENCHMARKS=ON` build path — `src/benchmark/BenchmarkMain.cpp` was globbed into the core sources and broke `nosp_app` even with benchmarks off (Difficulty: Low, Effort: Low — `CMakeLists.txt`, `src/benchmark/BenchmarkMain.cpp`)
  - **Targeted Goals:**
    - `NOSP_BUILD_BENCHMARKS=ON` configures, builds and runs on a clean checkout.
    - The core source glob can no longer swallow a CLI entry point unnoticed.
  - **Behaviors to Implement:**
    - [ ] `benchmark-on-build-verification`: Configure and build with `NOSP_BUILD_BENCHMARKS=ON`, run the benchmark target headlessly, and record the result.
    - [ ] `glob-entrypoint-guard`: Add a CMake check so a future `main()`-bearing source file cannot re-enter the core glob and break `nosp_app` again.
  - **Done when:** a benchmarks-ON build is green and either wired into CI or documented as verified, and the core glob has a guard against entry-point files.
  - **Note:** the immediate break is ALREADY fixed — `BenchmarkMain.cpp` is now excluded from `NOSP_CORE_SOURCES` alongside `DatagenMain.cpp`, because it both defines its own `main()` and includes `<benchmark/benchmark.h>`, which only the optional `nosp_benchmark` target provides (FetchContent, google/benchmark v1.8.3). What remains unverified is the ON path itself.
