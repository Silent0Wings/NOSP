# Implementation Plan: Batch Data Collector

> **Component:** `batch-data-collector` | **Difficulty:** Medium | **Effort:** Medium
> **Source Target:** `include/nosp/spatial/BatchDataCollector.hpp`, `src/spatial/BatchDataCollector.cpp`, `src/spatial/DatagenMain.cpp` (CLI entry), `tests/spatial/test_batch_data_collector.cpp`
> **Traceability:**
> - **Todo Item:** batch-data-collector (todo.md L375-384)
> - **Architecture Reference:** architectural_solution.md §3.1 (ground-truth collection), supervised_brute_force_search_pipeline.md (cached ray sweeps)
> - **Status:** 🟢 Completed

---

## 1. Goals

Headless multi-threaded pipeline producing >= 5,000 validated
`(CameraPose, OptimalSplit)` records (M1) where output bytes are
**identical regardless of thread count** (todo L380/L383), with resume via
CRC32 checkpoints (L381) and progress telemetry (L382).

## 2. Non-goals

- No window/GL anywhere (datagen-cli L378). No JSON config file
  (run-config-and-determinism is a later task — CLI flags only).
- No plot/analysis of headroom (offline-headroom-evaluator's job).

---

## 3. API contract (BatchDataCollector.hpp)

```cpp
namespace nosp::spatial {

/// Everything one collection run needs. Flags map 1:1 onto CLI options.
struct DatasetGenConfig {
    // Scene & orbit
    std::uint32_t viewCount        = 64;    ///< OrbitRig pose count
    std::uint32_t gridSteps        = 50;    ///< candidates = 3*(gridSteps+1) = 153
    float         orbitRadius      = 0.0f;  ///< 0 = OrbitRig auto-fit
    float         fovyDeg          = 45.0f;
    // Evaluation
    float         aspectRatio      = 1.0f;
    std::uint32_t rayGrid          = 64;    ///< M x M rays per view (clamped [16,128] by profiler)
    // Execution
    std::uint32_t threadCount      = 0;     ///< 0 = hardware_concurrency (min 1)
    std::uint32_t checkpointEvery  = 16;    ///< views per checkpoint flush
    // Output
    std::filesystem::path outputPath = "out/dataset.nospds";
    bool          resume           = false; ///< skip viewIds already checkpointed
    std::uint64_t seed             = 1337; ///< scene/orbit determinism seed
};

/// Aggregate result of one Collect() run.
struct CollectStats {
    std::uint32_t viewsCompleted = 0;
    std::uint32_t viewsSkipped   = 0;   ///< resume skips
    std::uint64_t recordsWritten = 0;
    double        elapsedMs      = 0.0;
    std::uint32_t crc32          = 0;   ///< CRC32 of the written record stream
};

/// Multi-threaded dataset collector (std::jthread pool, todo L379-L382).
class BatchDataCollector {
public:
    /// Runs the full pipeline. Deterministic: same config -> byte-identical
    /// file, independent of threadCount (ordered writer, L380).
    /// progress may be nullptr; otherwise called with (done, total) from the
    /// writer thread only (no data races on the callback).
    [[nodiscard]] static CollectStats Collect(
        const DatasetGenConfig& config,
        std::span<const Triangle> scene,
        void (*progress)(std::uint32_t done, std::uint32_t total) = nullptr);
};

} // namespace nosp::spatial
```

CLI (`src/spatial/DatagenMain.cpp`, target `nosp_datagen`):

```
nosp_datagen --out PATH [--views N] [--threads N] [--rays M] [--steps K]
             [--radius R] [--seed S] [--checkpoint K] [--resume]
```
- Scene: deterministic synthetic cluster (same generator style as the test
  fixtures, seed-driven) — mesh-asset-pipeline not required for M1 counts.
- Prints CollectStats + progress (views/s, ETA, mean headroom) to stderr;
  exit 0 on success, nonzero + message on validation failure.

**CMake warning (proven failure mode):** `DatagenMain.cpp` defines `main` and
lives under `src/spatial/`, which the core GLOB sweeps into `nosp_app` — it
MUST be excluded exactly like demos:
`list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*DatagenMain\\.cpp$")`.
`nosp_datagen = DatagenMain.cpp + BatchDataCollector.cpp + deps`.

## 4. Execution design (todo L379-L382)

### 4.1 Work partitioning (L379)
- `std::jthread` pool, N = threadCount (default hardware_concurrency, min 1).
- `std::atomic<std::uint32_t> nextView` — workers fetch_add and claim viewIds
  (claim order is NON-deterministic; output order is fixed by §4.2, not here).
- **Per-worker owns its arenas**: `BuildArena`, ray vector, RayHit scratch,
  indices scratch — created once per worker, reused for every claimed view
  (the zero-alloc-per-view pattern from viewpoint-metric-profiler L1-L4).
- Each view: OrbitRig pose i (regenerated from seed — deterministic) ->
  GenerateRayGrid once -> EvaluateViewpointWithCachedRays over the 153
  candidate grid -> `DatasetRecord` (schema v1) for the best split + viewId.
- Worker publishes (viewId, record) into its OWN completion slot; no shared
  queue contention (see 4.2).

### 4.2 Ordered streaming writer (L380) — the determinism linchpin
- Fixed-slot completion buffer: `std::optional<DatasetRecord> slots[viewCount]`
  is too big for 64... use a small reorder window: `std::array<Slot, W>` with
  W = 4*threadCount, indexed by viewId mod W with a generation tag; the
  WRITER thread (the Collect caller loop or a dedicated jthread) only emits
  the record with `nextToWrite == viewId`, advancing contiguously.
- Simpler equivalent is acceptable if byte-identity holds: writer polls a
  per-view `std::atomic<uint8_t> state[viewCount]` (empty/done) and writes
  strictly in ascending viewId order, spinning/sleeping 100us on gaps.
  **Frozen choice: the state-array variant** (KISS: viewCount is small,
  64-512 entries).
- Serialization via `DatasetSchema::Write`-compatible stream: records
  appended to the file in ascending order; header count patched at close.

### 4.3 Resume + CRC32 checkpointing (L381)
- After every `checkpointEvery` CONTIGUOUS written views: flush file,
  compute CRC32 (IEEE 802.3, table-driven, own 20-line implementation — no
  dependency) over all record bytes written so far, write sidecar
  `PATH.ckpt` = { lastContiguousViewId, recordsWritten, crc32 }.
- `--resume`: read sidecar (validate crc by re-reading the file records);
  start `nextToWrite = lastContiguousViewId + 1`; workers skip claimed
  viewIds < that (viewsSkipped++). Missing/corrupt sidecar -> refuse with
  error unless file absent (fresh start).
- Final close: rewrite sidecar with total + final CRC (the CollectStats crc).

### 4.4 Telemetry (L382)
- Writer prints every 16 views: `[datagen] 128/4096 views, 133 views/s, ETA 29s, mean headroom 12.4%` (stderr, single-threaded, no locks needed).

## 5. Test matrix (tests/spatial/test_batch_data_collector.cpp, house CHECK harness)

| ID | Test | Assertion |
|----|------|-----------|
| T1 | `thread-count-invariance` (L383) | Same config with threadCount=1 vs 2 vs 7 -> output files byte-identical (`memcmp` of full file bytes); CRC equal |
| T2 | `record-count-and-validity` | >= 5,000 records (M1); `DatasetSchema::Read` parses all; every record viewId strictly ascending, unique, in [0, totalViews) |
| T3 | `determinism-across-runs` | Two same-config runs (any threadCount) -> byte-identical files |
| T4 | `checkpoint-resume` | Run with checkpointEvery=8; truncate run via config limited... simulate: run full once -> rebuild with resume=true and a sidecar trimmed to viewId K -> final file == uninterrupted run, viewsSkipped == K+1 |
| T5 | `crc-detection` | Corrupt one byte of the .nospds file -> resume validation refuses (returns false/exit nonzero), never silently proceeds |
| T6 | `progress-callback` | Callback invoked monotonically done=1..total exactly once each, from writer thread only (single-thread assertion via thread::id capture) |
| T7 | `cli-smoke` | nosp_datagen --views 4 --threads 2 --out tmp -> exit 0, file exists, schema-valid; unknown flag -> nonzero exit (run via std::system in test or as a ctest shell step) |

## 6. Implementation steps

1. [x] BatchDataCollector.hpp (contract §3 + CheckpointSidecar/GenerateSyntheticScene extensions).
2. [x] CRC32 + checkpoint sidecar helpers (chunked file CRC, PATH.ckpt read/write).
3. [x] BatchDataCollector.cpp: jthread pool + per-worker arenas + ordered state-array writer + telemetry.
4. [x] DatagenMain.cpp CLI + **CMake `.*DatagenMain\\.cpp$` glob exclusion** + `nosp_datagen` target.
5. [x] tests + `nosp_collector_tests` target + CTest (T1-T7 all pass; add_dependencies nosp_datagen).
6. [x] Full suite green; M1 evidence: `.ignore/benchmark_results/m1_dataset_5000.nospds` (5,000 records, crc32=0x3A9793EA, Python loader validates field-exact); tracker + plan boxes ticked.

## 7. Acceptance (todo L384)

- [x] >= 5,000 records collected and schema-validated (M1). [T2 + evidence file + Python cross-validation]
- [x] T1 thread-count invariance passes (byte-identical outputs).
- [x] Resume + CRC refusal path verified (T4/T5).
- [x] nosp_datagen builds, runs headless, and never links into nosp_app.
- [x] Full CTest green (12/13; sole failure `baseline_static_partitioner` is another worker's in-flight task); tracker sub-tasks ticked.
