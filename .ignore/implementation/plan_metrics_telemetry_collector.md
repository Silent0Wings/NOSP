# Implementation Plan: Metrics Telemetry Collector
> **Component:** `metrics-telemetry-collector` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/benchmark/MetricsCollector.cpp`, `include/nosp/benchmark/MetricsCollector.hpp`  
> **Traceability:**  
> - **Todo Item:** [metrics-telemetry-collector](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_benchmarking.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.4)  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Provide microsecond-precision timing for partition operations isolated from rendering overhead.
- Instrument interactive visualization with Tracy CPU/GPU zones and Google Benchmark microbenchmarks.

---

## 2. Staged Implementation Plan

### Stage 1: Google Benchmark Headless Test Suite
- [x] **Item 1:** Implement Google Benchmark fixtures for `Build()`, `Update()`, and `Query()`. — `SpatialIndexFixture<Tag>` in `src/benchmark/BenchmarkMain.cpp`: backend chosen at compile time via tag structs, scale via `state.range(0)`; all setup (scene, build, frustum, reserved `visibleIds`, pre-computed mutate+restore Update workload) in `SetUp()`, outside every timed region. 9 backends × {Build, Update, Query} × {1000, 10000} = 54 registered cases with `benchmark::DoNotOptimize` on outputs.
- [x] **Item 2:** Run benchmarks headless without windowing or GPU presentation overhead. — No `InitWindow`/GPU calls in the suite; verified: `cmake --build build-bench --config Release --target nosp_benchmark` → `build-bench\bin\nosp_benchmark.exe`, `--benchmark_list_tests` → 54 cases, full run `--benchmark_min_time=0.01s` exits 0 with counters printed.

### Stage 2: Tracy Profiler Zones & Memory Tracking
- [x] **Item 3:** Decorate critical sections with `ZoneScopedN` macros. — Implemented with the repo's `NOSP_PROFILE_ZONE` wrapper (TracyC RAII equivalent of `ZoneScopedN`) at 6 call sites / 5 phase names, no two phases nested: `"Partition Query"` (`BenchmarkGuiDemo.cpp` `RunGui()`, one zone spanning the oracle + per-backend query phase), `"Neural Inference"` (×3: both `RunInference` overloads + `RunInferenceZeroAllocation`), `"Instance Submission"` (`InstancedRenderer::Submit`), `"Split Rebuild"` (`DynamicPartitionController::RebuildChildBounds`). CMake wiring added: `NOSP_ENABLE_TRACY=ON` fetches Tracy v0.11.1, defines `TRACY_ENABLE NOSP_ENABLE_TRACY=1` at directory scope and links `Tracy::TracyClient`; OFF runs nothing (offline-safe). Pre-existing bug fixed: `ProfilingHooks.hpp` called `TracyCZone(ctx,name,active)` (3 args) — the C API is `TracyCZoneN` for named zones; the ON path could never have compiled before.
- [x] **Item 4:** Query and record peak memory footprint per spatial data structure. — `BackendMemoryRecord { backendName, memoryUsageBytes, peakWorkingSetBytes, nodeAllocationCount }` + `RecordBackendMemory()`/`BackendMemoryRecords()` on `MetricsCollector` (process peak via existing `QueryMemoryFootprint()` / K32 `GetProcessMemoryInfo`); benchmark counters report `MemoryMB`, `BytesPerObject`, `NodeCount` (PCA), TinyBVH traversal stats per backend. Off-trajectory efficiency ratio `C_pred / C_best` tracked via `RecordEfficiencyRatio()` against `kMaxOffTrajectoryRatio = 1.20` (exactly 1.20 passes; violations counted).

---

## 3. Acceptance Criteria & Verification
- [x] Profiling strictly separates inference time, query time, and render submission time. — Distinct zone names, placed in disjoint enclosing scopes (query phase / inference entry / submission entry / split rebuild); verified live: `nm` on ON-build objects shows `___tracy_emit_zone_begin` + one `__tracy_source_location` per call site.
- [x] Google Benchmark produces statistically repeatable iteration timings. — Update workload re-applied verbatim each iteration (mutate+restore, no early-out possible); scene generation deterministic (fixed seed 1337); cross-backend `VisibleCount` identical (419 @1000, 4128 @10000) confirms all fixtures drive the same scene.
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.

## 4. Verification Log (2026-06 session)
- Full Release build: `cmake -B build -S . -DCMAKE_BUILD_TYPE=Release` + `cmake --build build --config Release` → exit 0 (all zoned TUs recompiled, zero warnings).
- Full test suite: `ctest --test-dir build -C Release --output-on-failure` → **100% tests passed out of 38** (includes `metrics_collector`: 68 checks, 0 failures).
- Benchmark suite: 54 headless cases run to completion, exit 0 (`build-bench`, `NOSP_BUILD_BENCHMARKS=ON` — incidentally exercises the `benchmark-build-path-verification` ON path).
- Tracy both directions: OFF → no `_deps`, zero Tracy defines in `compile_commands.json`, `nosp_app` + `nosp_benchmark_gui_demo` build clean; ON (`build-tracy`) → Tracy v0.11.1 fetched, both targets link the client, instrumentation proven live via `nm`.
