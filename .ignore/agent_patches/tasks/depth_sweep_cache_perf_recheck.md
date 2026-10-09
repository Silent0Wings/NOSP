# Task Directive: depth-sweep-cache-perf-recheck

Feature Name: `depth-sweep-cache-perf-recheck`
Backlog Target: `todo.md:L725` and `todo_spatial_splitting.md:L317`
Plan: `.ignore/implementation/plan_depth_sweep_cache_perf_recheck.md`
General Directives: Follow `.agents/execute_prompt.md` strictly (no mutating git commands, English only, zero-allocation).

## Scope & Objective
1. Stage 1 & Stage 2:
   - Build and run the depth sweep measurement harness (`build/agent_latency/bench_sweep.cpp` or a dedicated benchmark tool) with N >= 10 samples per variant:
     (a) Shipped exact-compare scheme as-is.
     (b) Cache-ineligible reference produced harness-side by alternating two distinct triangle spans each iteration so the single-slot cache misses every build.
     (c) Isolate and measure `std::memcmp` cost on the hit-path at 4968-triangle bunny scale and at a synthetic ~70k-triangle span, reporting absolute microseconds, percentage share, N, and spread (min/max).
   - Record triangle count, compiler flags, and environment details.
   - Update `.ignore/benchmark_results/depth_sweep_latency.md`: replace single-sample figures with N, median, and spread (min..max) per variant, and publish the verdict (confirmed vs corrected).
2. Stage 3:
   - Update `.ignore/todo/todo.md` and `.ignore/todo/todo_spatial_splitting.md` under `prim-rec-cache-fingerprint-robustness` and `depth-sweep-cache-perf-recheck`:
     Mark `depth-sweep-cache-perf-recheck` completed `- [x]`, quote N and median/spread, and restate the exact-compare overhead measurement.
   - Update `.ignore/implementation/plan_depth_sweep_cache_perf_recheck.md` status to `🟢 Completed` and check all sub-items.
   - Run verification: `ctest -R "^view_aligned_depth_slicing$"` and `ctest -R "^bunny_view_depth_headroom$"`.

When done, output a summary starting with `AGENT RESULT: depth_sweep_cache_perf_recheck`.
