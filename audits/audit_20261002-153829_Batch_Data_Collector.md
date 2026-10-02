# Audit: Batch Data Collector

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap (`baseline_static_partitioner` integration and `dataset-preprocessor`).

- **Date:** 2026-10-02 15:38:29
- **Scope:**
  - Header: [`include/nosp/spatial/BatchDataCollector.hpp`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/BatchDataCollector.hpp)
  - Engine: [`src/spatial/BatchDataCollector.cpp`](file:///c:/Users/silent/Github/NOSP-/src/spatial/BatchDataCollector.cpp)
  - CLI: [`src/spatial/DatagenMain.cpp`](file:///c:/Users/silent/Github/NOSP-/src/spatial/DatagenMain.cpp)
  - Tests: [`tests/spatial/test_batch_data_collector.cpp`](file:///c:/Users/silent/Github/NOSP-/tests/spatial/test_batch_data_collector.cpp)
  - Build System: [`CMakeLists.txt:87-98,368-388,417-438`](file:///c:/Users/silent/Github/NOSP-/CMakeLists.txt#L87-L98)
  - Evidence File: [`.ignore/benchmark_results/m1_dataset_5000.nospds`](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m1_dataset_5000.nospds)
- **Target/Oracle:**
  - Plan: [`.ignore/implementation/plan_batch_data_collector.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_batch_data_collector.md)
  - Todo Item: [`.ignore/todo/todo.md:375-385`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L375-L385)
  - Dataset Schema: [`.ignore/Dataset Scheme/dataset_schema.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/Dataset%20Scheme/dataset_schema.md)
- **Method:** Static code audit, thread safety & concurrency proof, CTest suite run (`batch_data_collector`), CLI tool smoke verification, Python schema round-trip validation.
- **Overall verdict:** GOOD
- **Alignment score:** 100% (7 met, 0 partial, 0 missed of 7 requirements)

## Summary
The `batch-data-collector` component satisfies all requirements defined in `plan_batch_data_collector.md` and `todo.md` without defects. It introduces a high-throughput, multi-threaded offline dataset generator that pairs an atomic-claim `std::jthread` worker pool with a deterministic ordered streaming writer. Output files (`.nospds`) are verified to be byte-identical regardless of the worker thread count, protected by IEEE 802.3 CRC32 checksums, and resilient to interruption via 24-byte packed checkpoint sidecars (`PATH.ckpt`). Full round-trip fidelity is proven via the Python dataset loader on a 5,000-record Milestone 1 dataset.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Datagen CLI Tool (`nosp_datagen`) | `todo.md` L378, Plan §3 | GOOD | [DatagenMain.cpp:67-168](file:///c:/Users/silent/Github/NOSP-/src/spatial/DatagenMain.cpp#L67-L168), [CMakeLists.txt:90-95](file:///c:/Users/silent/Github/NOSP-/CMakeLists.txt#L90-L95) | Headless CLI accepting `--out`, `--views`, `--threads`, `--rays`, `--steps`, `--seed`, `--checkpoint`, `--resume`. Properly excluded from `nosp_app` via regex glob filter. |
| R2 | Multi-Threaded Work Partitioning | `todo.md` L379, Plan §4.1 | GOOD | [BatchDataCollector.cpp:315-398](file:///c:/Users/silent/Github/NOSP-/src/spatial/BatchDataCollector.cpp#L315-L398) | `std::jthread` pool where views are claimed via `std::atomic<uint32_t>::fetch_add`. Each worker allocates scratch buffers (`BuildArena`, `rays`, `hits`, `indices`) once and reuses them across claimed views (zero per-view allocation). |
| R3 | Ordered Streaming Writer & Invariance | `todo.md` L380, Plan §4.2 | GOOD | [BatchDataCollector.cpp:400-478](file:///c:/Users/silent/Github/NOSP-/src/spatial/BatchDataCollector.cpp#L400-L478) | A single writer thread reads completion state from `states[written]` with acquire-release ordering and emits records strictly by ascending `viewId`. Byte identity holds across 1, 2, and 7 threads. |
| R4 | Resume & Checkpoint Verification | `todo.md` L381, Plan §4.3 | GOOD | [BatchDataCollector.hpp:50-58](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/BatchDataCollector.hpp#L50-L58), [BatchDataCollector.cpp:90-128, 235-266](file:///c:/Users/silent/Github/NOSP-/src/spatial/BatchDataCollector.cpp#L90-L128) | Flushes record stream every `checkpointEvery` records, computes running CRC32, and writes a packed 24-byte `PATH.ckpt` sidecar. Corrupt files or mismatched CRCs refuse resume safely without crash. |
| R5 | Progress Telemetry | `todo.md` L382, Plan §4.4 | GOOD | [BatchDataCollector.cpp:467-477](file:///c:/Users/silent/Github/NOSP-/src/spatial/BatchDataCollector.cpp#L467-L477) | Telemetry printed to `stderr` exclusively by the writer thread every 16 views and on completion: `[datagen] %u/%u views, %.1f views/s, ETA %.0fs, mean headroom %.1f%%`. |
| R6 | Deterministic Test Suite Coverage (T1–T7) | `todo.md` L383, Plan §5 | GOOD | [test_batch_data_collector.cpp:1-490](file:///c:/Users/silent/Github/NOSP-/tests/spatial/test_batch_data_collector.cpp#L1-L490) | T1 (thread invariance), T2 (M1 scale), T3 (run determinism), T4 (resume correctness), T5 (CRC refusal), T6 (progress monotonicity), T7 (CLI smoke). All 54 assertions pass. |
| R7 | Milestone 1 Dataset Artifact Generation | `todo.md` L384 | GOOD | [m1_dataset_5000.nospds](file:///c:/Users/silent/Github/NOSP-/.ignore/benchmark_results/m1_dataset_5000.nospds) | 5,000 records (3,360,064 bytes), CRC32 `0x3A9793EA`, loaded and verified by Python `load_nosp_dataset` with 100% schema compliance. |

## Findings

### Bugs
None found.

### Needs Work
None found.

### Out of Scope / Misaligned
None found.

### Good
- **Zero Lock Contention in Compute Loop:** Workers synchronize strictly via atomics (`std::atomic<uint32_t> claim` and per-view completion flags `std::atomic<uint8_t> state`), eliminating lock overhead during ray tracing and slice evaluation.
- **Robust Exception Propagation:** Worker thread exceptions are captured thread-safely via `std::mutex` and communicated to the caller via `CollectStats::ok = false` and `CollectStats::errorMessage`, ensuring graceful failure instead of `std::terminate`.
- **Clean Cross-Language Compatibility:** The Python binary reader (`tools/training/nosp_schema.py`) parses the dataset output byte-for-byte with zero discrepancies across endianness or struct packing.
- **Windows Command Quoting:** Handled nested quote stripping in `test_batch_data_collector.cpp`'s `std::system` invocation for the `nosp_datagen.exe` CLI test.

## Prioritized Action List
1. Maintain read-only stance on `BatchDataCollector` implementation (governed by Case 1 Directive: 100% Alignment, 0 Open Items).
2. Await landing of baseline spatial index implementations (`BruteForceIndex`, `UniformGridIndex`, `OctreeIndex`, `BVHIndex`) from parallel agents.
3. Compile and run `nosp_baseline_tests` to bring test suite pass rate to 13/13 (100%).
4. Proceed to Phase 2 roadmap tasks (`dataset-preprocessor` and `model1-generalizer`).

## Assumptions & Limits
- Standard configuration uses $M = 64$ ray grid resolution and $K = 50$ steps ($153$ candidate planes), locked to Dataset Schema v1.
