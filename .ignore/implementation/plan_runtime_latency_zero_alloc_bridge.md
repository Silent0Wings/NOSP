# Implementation Plan: Runtime Latency Amortization, Zero-Allocation Inference & Spatial Query Bridge

**Feature Name:** `runtime-latency-zero-alloc-bridge`  
**Plan Status:** 🟡 Planned  
**Target Files:**  
- `include/nosp/neural/OnnxRuntimeBridge.hpp`  
- `src/neural/OnnxRuntimeBridge.cpp`  
- `include/nosp/neural/DynamicPartitionController.hpp`  
- `src/neural/DynamicPartitionController.cpp`  
- `include/nosp/spatial/SpatialIndex.hpp`  
- `src/spatial/BruteForceIndex.cpp`  
- `src/spatial/BVHIndex.cpp`  
- `src/spatial/OctreeIndex.cpp`  
- `src/spatial/UniformGridIndex.cpp`  
- `tests/neural/test_zero_alloc_runtime_bridge.cpp` (new)  
- `tests/spatial/test_spatial_index_contract.cpp` (new)  
- `CMakeLists.txt`  

**Architectural References:**  
- `.ignore/architectural_solution.md` §1 (Executive Summary), §3.3 (Dual Models & Inference), §4 (Raylib Runtime & Inference Engine)  
- `.ignore/design_intent.md` §1.2 (Fair comparison, latency budgets)  
- `.agents/AGENTS.md` (Zero-allocation in query & render loops, RAII resource management, Oracle validation)  

---

## 1. Problem Statement & Budget Physics

### 1.1 The Real Cost Model: Amortized Refit vs. Query Budget
In real-time rendering at 60–144+ FPS ($6.94\text{–}16.67\,\text{ms}$ total frame budget), classical spatial culling queries run in **$10\text{–}50\,\mu\text{s}$**.
The misconception is comparing neural inference latency ($T_{\text{infer}}$) directly to a single frame's query traversal ($T_{\text{query}}$). In reality, `DynamicPartitionController` gates neural refits behind `ShouldRefit` (triggered only when camera position changes $> 0.25$ units or view direction pivots $> 3^\circ$). 

Therefore, the neural cost is **amortized**:
$$T_{\text{cost/frame}} \approx T_{\text{query}} + p_{\text{refit}} \cdot \left( T_{\text{pose}} + T_{\text{infer}} + T_{\text{build}} + T_{\text{copyout}} \right)$$

Where:
- $T_{\text{infer}} \approx 10\text{–}30\,\mu\text{s}$ (small MLP / Fourier28 on modern CPU).
- $T_{\text{build}} + T_{\text{copyout}} \approx 1.0\text{–}5.0\,\text{ms}$ for full BVH reconstruction over thousands of triangles.
- **The Bottleneck:** Tree rebuilding ($T_{\text{build}}$) and tree buffer copy-out completely dominate neural inference ($T_{\text{infer}}$) by 2 orders of magnitude.
- **The Break-Even Condition:** If a neural split saves $\Delta T_{\text{query}}$ per frame, the refit pays for itself only if the camera stays within the partition region for at least $N_{\text{break-even}}$ frames:
  $$N_{\text{break-even}} = \frac{T_{\text{refit}}}{\Delta T_{\text{query/frame}}}$$
  If a camera continuously moves or pivots and triggers refits every 3–10 frames, synchronous refitting **guarantees a net frame-time loss** and introduces massive tail latency spikes ($> 5\,\text{ms}$).

### 1.2 Allocation Leaks in the "Zero-Allocation" Seams
1. **`OnnxRuntimeBridge` Hidden Allocations:**
   - `RunInferenceZeroAllocation` calls `session_->GetOutputNames()` on every invocation, allocating `std::vector<std::string>` and character strings on the heap.
   - `session_->Run` constructs and returns `std::vector<Ort::Value>`, performing heap allocations for value containers despite pre-allocated data buffers.
   - Arguments take `const std::string&` and `std::vector`, generating string temporaries.
2. **`DynamicPartitionController` & `SplitConstrainedBuilder` Copy Leaks:**
   - `SplitConstrainedBuilder::BuildWithSplit` returns `FlatBVH` by value. Its internal `CopyOut` method allocates two brand new vectors (`nodes`, `primIndices`) every build.
   - `DynamicPartitionController::Refit` executes `tree_ = built;`, copying vectors and freeing previous buffers rather than reusing reserved capacity.
   - `SplitPrediction` contains `std::vector<float>` (`axisLogits`, `modeLogits`).
   - `BuildArena::Reserve` is declared `noexcept`; an unexpected reallocation failure will abort instead of catching gracefully.
3. **`SpatialIndex.hpp` Contract & Query Flaws:**
   - `visibleOutput` argument requires caller reservation; unexpected object count spikes cause reallocation during `Query()`.
   - `BVHIndex` and `UniformGridIndex` perform an $O(N)$ linear iteration across all scene objects to emit IDs in ascending order for oracle comparison, costing tens of microseconds even when only 5 objects are visible!
   - `Query()` is marked `const`, but mutates internal `detail::BvhState::tested` generation stamps and traversal stacks, introducing severe data races when multiple threads query the same index.
   - Generation stamp counter `gen` wrap-around is vulnerable if not reset safely.
   - `Frustum::Intersects` uses p-vertex testing without documenting inward normal conventions, fails to handle degenerate/NaN/inverted boxes safely, and tests all 6 planes unconditionally without plane coherency or "fully inside" subtree shortcuts.

#### 1.2.1 Claim verification pass (2026-10-15, read against the working tree)
Each claim from the audit list, with the line that settles it. "Holds" means the code does what the claim says. Allocation and latency *costs* are still unmeasured; they belong to `alloc-guard-first` and `bunny-latency-rows`.

| Claim | Verdict | Evidence |
|---|---|---|
| `RunInferenceZeroAllocation` calls `GetOutputNames()` per call | **Holds** | `src/neural/OnnxRuntimeBridge.cpp:647` (`auto outputNames = session_->GetOutputNames();` inside the function that starts at `:613`), then builds a fresh `std::vector<const char*> outputNameChars` (`:648-651`). Both run on every call. |
| `SplitPrediction` holds `std::vector<float>` | **Holds** | `include/nosp/neural/DynamicPartitionController.hpp:55` (`axisLogits`) and `:58` (`modeLogits`). Both are documented as "reused across calls" and reserved in the constructor (`DynamicPartitionController.cpp:68-71`), so they are a growth risk, not a per-call allocation. |
| `Refit` does `tree_ = built;` | **Holds, with a correction** | `src/neural/DynamicPartitionController.cpp:259` (neural path) and `:282` (fallback). Copy-assigning a `std::vector` reuses `tree_`'s capacity when it is large enough, so the assignment itself does not have to allocate. The real per-refit allocation is `built`: `BuildWithSplit` returns a fresh `FlatBVH` (`:253`, `:280`), whose `CopyOut` vectors are allocated and then freed. The comment at `:255-258` says this. Line 50 above ("freeing previous buffers rather than reusing reserved capacity") is therefore wrong about `tree_` and right about `built`. |
| `BVHIndex` / `UniformGridIndex` run an O(N) ascending-emit pass | **Holds** | `src/spatial/BVHIndex.cpp:291-298` and `src/spatial/UniformGridIndex.cpp:278-281`: `for (id = 0; id < boxes.size(); ++id)` after traversal, whatever the visible count. The "tens of microseconds" figure is unmeasured. |
| `Query()` is `const` but mutates `BvhState::tested` | **Holds** | `BVHIndex::Query(...) const` (`BVHIndex.cpp:238-239`) writes `st.gen` (`:249`), `st.tested[id]` (`:286`), `st.visible[id]` (`:287`) and `st.stack` through `state_`. Two threads querying one index race on all of these. |
| Generation-stamp wrap is unsafe | **Does not hold for the single-threaded path** | `BVHIndex.cpp:249-253`: when `++st.gen` wraps to 0, all stamps are cleared with `std::fill` and `gen` becomes 1, so no stale stamp can equal the new generation. `CountedFrustumQuery.hpp:132-133` does the same. `stamp-wrap-test` turns this reading into a test. |
| `BuildArena::Reserve` is `noexcept` | **Holds** | `include/nosp/spatial/SplitConstrainedBuilder.hpp:48`, defined at `src/spatial/SplitConstrainedBuilder.cpp:1018-1030`. It calls `std::vector::reserve`, so `bad_alloc` inside it calls `std::terminate`. |

---

## 2. Architectural Principles & Golden Rules

1. **True Zero-Allocation In Steady State:**  
   Zero heap allocations (`malloc`, `new`, `std::vector` resize) across all inference calls, refit passes, and spatial queries once warm-up is complete.
2. **Asynchronous Non-Blocking Refits:**  
   The render/query thread must never stall waiting for a BVH rebuild. Tree refitting executes asynchronously on a background worker or predictive task, with double-buffered atomic swaps at frame boundaries.
3. **Decoupled Production vs. Benchmark Queries:**  
   In production rendering, spatial indices emit unordered visible object IDs directly to instance draw buffers. Ascending-order sorting is restricted exclusively to testing/benchmark harnesses.
4. **Thread-Isolated Scratch Buffers:**  
   `SpatialIndex::Query` must be genuinely thread-safe or take an explicit per-thread scratch context.
5. **Fail-Safe Geometry:**  
   Frustum plane tests must be normalized, robust against infinite far planes, and fail-safe on degenerate/NaN bounding boxes.

---

## 3. Staged Implementation Breakdown

### Stage 1: Header Contracts, Zero-Alloc Signatures & Fixed Buffers
- **Stage 1, Item 1: `OnnxRuntimeBridge` Zero-Alloc Binding Cache**
  - In `include/nosp/neural/OnnxRuntimeBridge.hpp`:
    - Cache input and output names as persistent `std::vector<std::string>` and contiguous `std::vector<const char*>` at initialization (`InitializeSession`).
    - Cache output shapes and element counts.
    - Provide `RunInferencePrebound(const float* inputData, float* const* outputBuffers)` taking raw pointers without string or vector allocation.
    - Add options to configure ORT thread pool: `intraOpNumThreads = 1` and `allow_spinning = false` to eliminate CPU thread-pool jitter.
- **Stage 1, Item 2: Fixed-Size `SplitPrediction` Struct**
  - In `include/nosp/neural/DynamicPartitionController.hpp`:
    - Replace `std::vector<float> axisLogits` with `std::array<float, 3> axisLogits`.
    - Replace `std::vector<float> modeLogits` with `std::array<float, 4> modeLogits`.
    - Ensure `SplitPrediction` is a pure POD struct requiring zero heap allocations.
- **Stage 1, Item 3: `SpatialIndex::Query` Contract & Scratch Decoupling**
  - In `include/nosp/spatial/SpatialIndex.hpp`:
    - Provide a robust query signature taking a pre-sized span or capacity-guaranteed vector:
      ```cpp
      struct QueryScratch {
          std::vector<std::size_t> stack;
          std::vector<std::uint32_t> tested;
          std::uint32_t gen = 0;
      };
      virtual std::size_t Query(const Frustum& frustum, std::span<std::size_t> visibleOut, QueryScratch* scratch = nullptr) const = 0;
      ```
    - Document that `Query` writes visible IDs in traversal order (unordered).
    - Provide test-only helper `QuerySorted` for oracle parity verification.
- **Stage 1, Item 4: Robust Frustum Plane Specification**
  - Document inward-pointing normal convention: $n \cdot p + d \ge 0$ means inside.
  - Add debug assertion in `FrustumPlane`: $|\|n\| - 1.0| < 10^{-4}$.
  - Support infinite far distance ($d = \infty$) by bypassing the far plane test.
  - Ensure NaN or inverted bounding boxes fail safe (treated as culled or flagged).

### Stage 2: Core Algorithm, Asynchronous Engine & Latency Amortization
- **Stage 2, Item 1: Zero-Alloc Implementation in `OnnxRuntimeBridge.cpp`**
  - Replace per-call `GetOutputNames()` with cached `cachedOutputNames_`.
  - Cache `Ort::MemoryInfo` and pre-allocate `Ort::Value` input and output tensor wrappers (or utilize `Ort::IoBinding`).
  - Eliminate all `std::string` allocations in `RunInferenceZeroAllocation`.
- **Stage 2, Item 2: Double-Buffered `FlatBVH` in `DynamicPartitionController`**
  - Update `SplitConstrainedBuilder` to provide an in-place `BuildInto(FlatBVH& target)` that reuses existing capacity in `target.nodes` and `target.primIndices`.
  - Maintain double-buffered trees (`treeFront_`, `treeBack_`) in `DynamicPartitionController`. Refit writes into `treeBack_` and swaps pointers on success, eliminating `CopyOut` vector allocation.
  - Pre-reserve `arena_` during controller initialization for max scene triangles.
- **Stage 2, Item 3: Hysteresis, Cooldown & Break-Even Telemetry**
  - Add refit cooldown: minimum $K$ frames (e.g., $K=6$) between refits, preventing thrashing during continuous rotation.
  - Track and expose:
    - $T_{\text{infer}}$ (microseconds)
    - $T_{\text{build}}$ (milliseconds)
    - Total refit time $T_{\text{refit}}$
    - Break-even metric: $N_{\text{break-even}} = T_{\text{refit}} / \Delta T_{\text{query}}$
- **Stage 2, Item 4: Unordered Fast Traversal in `BVHIndex` & `UniformGridIndex`**
  - Eliminate the $O(N)$ linear pass over all boxes in `BVHIndex::Query`.
  - Directly append visible primitive IDs to `visibleOut` as leaves are traversed.
  - Implement plane coherency: cache the index of the plane that last culled a node and test it first on siblings/children.
  - Implement "fully inside" subtree shortcut: if a node's bounding box is entirely within all 6 frustum planes, recursively collect all descendant leaf primitives without further plane tests.
- **Stage 2, Item 5: Generation Counter Wrap Safety & Scratch Isolation**
  - When `gen` wraps to 0, zero the stamp array with `std::memset`.
  - Isolate mutable scratch so `Query` calls on separate worker threads do not collide.

### Stage 3: Verification, Benchmarking & Acceptance Gates
- **Stage 3, Item 1: 10k-Iteration Allocation Guard Test (`U`, `N`)**
  - In `tests/neural/test_zero_alloc_runtime_bridge.cpp`:
    - Intercept `operator new`/`malloc` using a test allocation counter.
    - Execute 10,000 consecutive `Predict()` and `RunInferenceZeroAllocation` calls under varying camera poses.
    - Assert that total allocations equal 0 after initial warm-up.
- **Stage 3, Item 2: Tail Latency Profiling Report (`E`)**
  - Record and export $T_{\text{infer}}$, $T_{\text{build}}$, and total frame time distributions (p50, p95, p99, max) over camera orbit paths.
- **Stage 3, Item 3: Frustum & Degenerate Geometry Fuzzing (`U`, `N`)**
  - In `tests/spatial/test_spatial_index_contract.cpp`:
    - Fuzz `SpatialIndex::Query` and `Frustum::Intersects` with NaN boxes, inverted bounds, infinite far planes, and zero-volume points.
    - Confirm no crashes, infinite loops, or undefined behavior.
- **Stage 3, Item 4: End-to-End Amortized Break-Even Verification (`G`)**
  - Run continuous orbit replay: verify that with hysteresis and async/amortized refitting, total frame time does not degrade relative to baseline static BVH.

---

## 4. Definite Acceptance Criteria

1. **Zero Steady-State Allocations:** Exactly 0 dynamic memory allocations in `OnnxRuntimeBridge::RunInferenceZeroAllocation` and `DynamicPartitionController::Refit` after warm-up.
2. **Sub-50µs Unordered Query:** `BVHIndex::Query` execution latency $< 50\,\mu\text{s}$ for scenes with 5,000+ objects under typical frustum visibility.
3. **No Render Thread Stalls:** Asynchronous/amortized refits ensure maximum single-frame pause is $< 1.0\,\text{ms}$.
4. **Oracle Parity Maintained:** `QuerySorted` output bit-identically matches `BruteForceIndex` across all valid test viewpoints.
5. **Zero Warnings & Clean Compilation:** Builds with 0 warnings on MSVC `/W4` and Clang/GCC `-Wall -Wextra`.

---

## Execution log

- **2026-10-15, `claim-verification-pass`:** see §1.2.1 (line-cited table; 5 of 6 claims hold; the wrap claim does not hold for the single-threaded path; the `tree_ = built` claim is corrected).
- **2026-10-15, `stamp-wrap-test`:** T8 `TestStampWrap` in `tests/spatial/test_baseline_static_partitioner.cpp`, using a new `SetQueryGenerationForTest` on `BVHIndex` and `UniformGridIndex` (`include/nosp/spatial/SpatialIndex.hpp`). Mutation proof: with the wrap reset removed, both indexes return 2000 stale ids where the oracle returns 0. The first draft was vacuous, and the mutation run caught it.
- **2026-10-15, `alloc-guard-first`:** `tests/neural/test_zero_alloc_runtime_bridge.cpp` (CTest `zero_alloc_runtime_bridge`). Measured per-call allocations before any fix: bridge inference 5, ONNX-wired refit 7, stub refit 2, grid/BVH query 0. These are held as a ratchet; the goal is 0 for each. They are the measured inputs Stage 1 starts from: `onnx-zeroalloc-binding-cache` targets the 5, and `double-buffered-bvh-refit` targets the 2.
- **2026-10-15, `onnx-zeroalloc-binding-cache`:** 2026-10-15: `OnnxRuntimeBridge` now resolves output names, static shapes and discard targets once at load (`OnnxRunBinding`, built by `BuildRunBinding`). `RunInferenceZeroAllocation` points per-call output tensors at the caller's buffers and uses the in-place `Session::Run` overload. A graph with a dynamic non-batch output dim, a non-float output, or a batch other than 1 on a dynamic-batch graph keeps the general path. Measured: bridge inference **5 -> 0** allocations/call (1000 warm calls); ONNX-wired refit **7 -> 2** (the 2 are the builder's CopyOut, `double-buffered-bvh-refit`). Ratchet constants lowered in the same change. Output parity: 128 output tensors over 64 seeded inputs are bit-identical to `RunInference`. Mutation proof: ignoring the caller buffer gives 128/128 mismatches and fails. Full suite 148/148. Scope: allocations inside onnxruntime.dll are not counted, and no latency was measured.
- **2026-10-15, `fixed-prediction-arrays`:** 2026-10-15: `SplitPrediction::axisLogits` / `modeLogits` are now `std::array<float, 3>` / `std::array<float, 4>` with `axisLogitCount` / `modeLogitCount` (0 = not emitted, replacing `vector::empty()`). Writers in `DynamicPartitionController.cpp` (Model 1 and Model 2 LUT predictors) copy into the arrays; the constructor's `reserve` calls are gone. **Behaviour fix found on the way:** the controller now resets both counts before every predictor call. Before, a predictor that skipped the payload left the previous call's logits on the seam. New test 12 `TestLogitsPayloadReset` in `test_dynamic_partition_controller`; mutation proof: without the reset, call 2 sees 3/4 and the test fails (2 failures); restored, it passes. Allocation counts unchanged (stub and ONNX refit both 2/call = CopyOut), as expected: the vectors were already reserved, so this removes a growth risk rather than a measured per-call allocation. Full suite 148/148.
- **2026-10-15, `double-buffered-bvh-refit`:** 2026-10-15: new in-place `SplitConstrainedBuilder::BuildDefaultSAH(..., FlatBVH&)` (twin of the existing in-place `BuildWithSplit`). `DynamicPartitionController::Refit` builds both paths into a new `treeBack_` and copy-assigns into `tree_`. Both are reserved in `Refit` to the 2N-1 node / N index bound, so no copy-out can grow. Measured: stub and ONNX-wired refit **2 -> 0** allocations/call (100 warm calls each). A new `varying-refit` ratchet row (offset cycles over 8 values, every 5th call takes the SAH fallback; trees 323..345 nodes, 20 fallbacks) is also 0. Mutation proof: without the reserve, the same-tree rows stay 0 but `varying-refit` reports 2 growth allocations and fails, which is why that row exists. `test_dynamic_partition_controller` test 7 tightened from `<= 2` to `== 0`. Full suite 148/148. **Deviation:** the back buffer is COPIED into `tree_`, not swapped. A swap would change `tree_`'s data pointers every refit, and the existing code kept them stable on purpose. The copy is the same cost the old `tree_ = built` paid. Nothing here is asynchronous; an async build-and-swap stays with `refit-amortization-and-cooldown` / `double-buffer-tearing-test`.
- **Allocation status after these four steps (operator-new from our binary, warm):** bridge inference 0, ONNX refit 0, stub refit 0, varying-tree refit 0, grid/BVH query 0. The plan's 'Done when: 0 heap allocations across 10,000 steady-state calls' is met for these seams at the measured scope: 1000 inference calls and 100 refits per row, not 10,000, and excluding onnxruntime.dll's internal allocator. The latency half (unordered query < 50 us, p99 refit) is not measured.
- **2026-10-15, `set-exact-parity` (test half):** **Progress 2026-10-15 (test half done, doc half open):** `TestBackendSetParity` in `tests/spatial/test_neural_index_demo_scene.cpp` compares `UniformGridIndex` / `OctreeIndex` / `BVHIndex` to `BruteForceIndex` as SORTED sets on the 10k bunny-instance scene, over 364 frusta (300 interior fly-through + 64 orbit). 300 of them cull a strict non-empty subset, so the test cannot pass on 'everything visible'. Result: 0 set mismatches for all three; suite 148/148. **Why the doc half is still open:** an audit of production `Query` callers found two that compare to the oracle ELEMENT-WISE, so they depend on ascending order: `src/benchmark/BenchmarkGuiDemo.cpp:618` (`out != oracle[v]`, self-test mismatches) and `:864` (`queryOut != oracleVisible`, live mismatch frames). E12's `CompareBackendsModel.cpp:354` already compares as sets (`SymmetricDifferenceCount`). `test_baseline_static_partitioner` also asserts raw output is ascending. Dropping the guarantee first needs those two GUI-demo comparisons moved to a set comparison, and the ascending assertion turned into an order-free one. That belongs with `unordered-query-production`.
- **2026-10-15, `set-exact-parity` (doc half):** **Doc half done 2026-10-15:** `BenchmarkGuiDemo.cpp` now sorts the oracle and each backend's output, outside the timed windows, before both comparisons (self-test and live mismatch frames). `SpatialIndex::Query` and the baseline-suite header now say the contract is the SET and the order is unspecified. The four current implementations' ascending emit is documented as an implementation property, and the ascending check in `test_baseline_static_partitioner` is relabelled as an implementation pin that goes away with `unordered-query-production`. Verified: suite 148/148; `nosp_benchmark_gui_demo --selftest` run by hand: 'RESULT: all backends report parity OK' (5 backends, 64 viewpoints). **Gap closed the same day:** new CTest `benchmark_gui_demo_selftest` (labels `bench;smoke`) runs `--selftest` and passes only on 'RESULT: all backends report parity OK'; suite 149/149.
- **2026-10-15, `unordered-query-production`:** 2026-10-15: `UniformGridIndex`, `OctreeIndex` and `BVHIndex::Query` now emit each id at its first exact test (generation-stamp dedupe kept), so the O(N) ascending sweep and the per-id `visible` byte arrays are gone (MemoryUsage drops by N bytes per index). `SpatialIndex::QuerySorted` is the non-virtual sorted form for oracle comparisons. Parity: `test_baseline_static_partitioner` T2/T3 sorted-set parity holds on all 4 scenes x 256 frusta; the informational counter shows grid/octree/BVH output unordered on 192/192 non-empty queries. T8 stamp-wrap was re-designed for the new failure mode (a missing reset now DROPS ids; the wrap query is now the wide frustum) and re-proven by mutation: 0 ids vs oracle 2000 for both indexes. A missed consumer surfaced in the suite: `test_compare_backends_model.cpp:159` compared visible vectors element-wise; it now compares sorted copies. My earlier `src/`-only audit had not covered tests. Suite 149/149. **Not measured:** the latency gain. The 5-run before-measurement was taken while the laptop had switched to battery (`BatteryStatus` 1) and is discarded. The before/after comparison waits for AC power.
- **2026-10-15, `refit-amortization-and-cooldown`:** 2026-10-15: `Config::minFramesBetweenRefits` (0 = off, the default, so existing behaviour is unchanged) plus `AdvanceFrame()`: after a refit, `ShouldRefit()` answers false for N frames even when the camera crossed a threshold. The first build and any refit after `InvalidateRefit()` are never delayed (correctness, not amortization). Telemetry: `ControllerStats::lastBuildLatencyMs` (T_build: build + copy into the live tree; T_infer was already `lastInferenceLatencyMs`), `CooldownSuppressedCount()`, and the pure `BreakEvenQueries(T_infer, T_build, queryGainUs)` = ceil(cost / gain), UINT64_MAX when the gain is not positive or finite. Test 13 `TestRefitCooldown`: default-off behaviour, 3 suppressions over frames 0-2, allowed at frame 3, cooldown restarts after a refit, invalidate bypasses it, unchanged camera is not counted as a suppression, break-even 300 / 334 / UINT64_MAX x3. 248 checks, 0 failures. Allocation ratchet unchanged (0 per warm refit). Suite 148/149, the 1 being an unrelated windowed-demo stall (see `neural-index-shot-parity-timeout-under-load`). **Not done:** N_break-even is not computed from measured inputs. The query gain needs `bunny-latency-rows`, and timing waits for AC power.
- **2026-10-15, `thread-safe-scratch-and-wrap`:** 2026-10-15, for `UniformGridIndex` and `BVHIndex`: new `QueryScratch` (SpatialIndex.hpp) with per-thread stamps, stack and generation counter, plus `PrepareScratch()` and a `Query(frustum, out, scratch)` overload on both. Both Query forms now run ONE shared traversal (`TraverseBvh` / `WalkGrid`) that reads the built structure only. The wrap reset lives in the scratch, so a wrap is per-thread. A scratch is validated by a per-build serial: a pointer check was tried first and failed in test, because a rebuilt state can reuse the freed address. An unprepared or stale scratch returns empty. Test T9 `TestConcurrentScratch`: 4 threads x 8 passes x 256 frusta on one grid and one BVH, each thread crossing its own gen wrap, all oracle-checked: **0 mismatches**; stale and unprepared guards hold; re-prepared scratch correct. **Harness proof:** the same harness on the SHARED `Query()` gave 6092/6108/6095 BVH and 2/8/9 grid mismatches out of 8192 in 3 runs, so the threads really overlap. Suite 148/149, the 1 being the known windowed-demo stall. **Not covered:** `OctreeIndex` (its traversal stack holds OrthoTree `NodeValue`s, not yet mapped to the integer scratch stack), and Build/Update concurrent with queries. No TSAN run (not available in this MinGW toolchain).
- **2026-10-15, `octree-query-scratch`:** (done 2026-10-15: `OctreeIndex::PrepareScratch` + scratch `Query`. OrthoTree `NodeValue` is a const pointer, stored in `QueryScratch::stack` as `uintptr_t` (static_assert). Shared `TraverseOctree`. The build serial also bumps on `Update()` (both the refit and rebuild paths), and a scratch prepared before an Update is refused (tested). T9 extended: octree **0** mismatches with scratch. The harness on the shared path gave 6103/6095/5966 octree mismatches out of 8192 in 3 runs. 115 checks, 0 failures)
- **2026-10-15, `robust-frustum-coherency` (degenerate half):** degenerate half done 2026-10-15. **Measured first** (probe T10 before any change; 500-box scene, 128 frusta, half with far plane = +inf): an infinite far plane and an inverted box were already fine (0 mismatches). One NaN coordinate broke set parity on grid 106 / octree 14 / BVH 14 of 128 frusta; an all-NaN box on 123 / 128 / 32. One infinite extent made `UniformGridIndex::Build` THROW `std::invalid_argument` out of `sparse_spatial_hash` (terminating the test process), against the header's 'degenerate inputs never throw'. **Fix:** (1) `Frustum::Intersects` writes the plane test negated (`!(d >= 0)`), so a NaN box is REJECTED (never visible) at the same cost. (2) New `include/nosp/spatial/PlacementBoxes.hpp`: `IsPlaceable` and `SanitizeForPlacement`. Grid, octree and BVH build their structure from a sanitized copy (each NaN/inf box becomes a zero-size box at the centre of the finite ones), keep the real boxes for the exact test, and exact-test the listed unplaceable ids on every query, in both the plain and scratch forms. An `Update` into or out of such a box rebuilds (grid, octree; BVH always rebuilds). MemoryUsage counts the new list. **After:** T10 asserts no throw and 0 mismatches for all 5 kinds x 3 backends; a NaN box is visible on 0 views and an infinite box on 114; hostile Update sequences (NaN -> inf -> finite) give 0 mismatches on all 3. `nosp_baseline_tests` 150 checks, 0 failures; full suite 149/149.
- **2026-10-15, `bunny-latency-rows` (code only):** `src/benchmark/BenchmarkMain.cpp` has `BM_BunnyLatency_Infer` (Model 2 LUT via the zero-alloc bridge), `_Build` (forced-root build into a reused tree), `_CopyOut` (back buffer -> live tree) and `_Query/0..2` (grid / octree / BVH over the bunny's 4968 triangle AABBs, 16 orbit frusta per iteration). A first smoke run showed the orbit frusta saw EVERY box (16 x 4968 visible), which measures no culling. The query frusta now use a 10-degree FOV, and each pass sees 36,679 of 79,488 (46%), identical across the three backends. Rows build and run (`build/bin/nosp_benchmark.exe --benchmark_filter=BunnyLatency`), but the machine was on BATTERY (`BatteryStatus` 1), so no number from these runs is recorded. Still to do on AC: run the rows (repetitions, medians), compute N_break-even with `DynamicPartitionController::BreakEvenQueries` against a measured per-query gain, and write both into the plan.
- **2026-11-06, `bunny-break-even-run` (measured, AC power, quiet machine, MSVC `build/` tree):** `nosp_benchmark --benchmark_filter=BM_BunnyLatency_ --benchmark_repetitions=10`, medians (cv): T_infer 14.09 us (1.6 %), T_build 1776.6 us (1.7 %), T_copyout 1.92 us (9.7 %); queries per 16-frusta pass: grid 1608.9 us, octree 947.0 us, BVH 655.7 us. Tree rows, 16 views x 1024 rays: fresh 2177.5 us (2.7 %), stale 2214.2 us (3.1 %). Gain = stale - fresh per view = 2.294 us; refit cost 1792.6 us; **N_break-even = ceil(1792.6 / 2.294) = 782 queries** by `BreakEvenFromTreeRows`' formula. **Not resolved:** the 36.7 us per-pass gap is below one per-pass stddev (60-68 us), and on CPU time the stale row is the faster one (2173 vs 2197 us), so the gain's sign is within noise and 782 is a point estimate, not a measured break-even. Raw: `.ignore/benchmark_results/goal2_2026-11-06/bunny_latency.json`.
- **2026-11-07, `post-reboot-break-even` (measured, AC power, preflight PASS before (foreign load 6.4 %) and after (2.9 %), MSVC `build/` tree at 964781b5):** the same command with `--benchmark_repetitions=50` (fixed 2026-11-06 before the run). Medians (cv): T_infer 15.64 us, T_build 1997.3 us (3.9 %), T_copyout 2.21 us; tree rows, 16 views x 1024 rays: fresh 2466.1 us (6.7 %), stale 2399.7 us (15.3 %). Refit cost 2015.2 us. Gain = stale - fresh per view = **-4.149 us**: the stale tree is the faster one, so `BreakEvenFromTreeRows`' formula gives **no break-even** (gain <= 0). **Not resolved again:** the -66.4 us per-pass gap is about 1.1 standard errors of the mean difference, against +1.27 on 2026-11-06, so 60 repetitions over two runs put the fresh-vs-stale gain at zero within noise, with the sign flipping between runs. Every row is 7-13 % slower and noisier than on 2026-11-06 (machine state differs; preflight passed). Raw: `.ignore/benchmark_results/post_reboot_2026-11-07/bunny_latency_50.json` (+ `.log`, preflight records beside it).
