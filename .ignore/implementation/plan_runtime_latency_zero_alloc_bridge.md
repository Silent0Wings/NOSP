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
