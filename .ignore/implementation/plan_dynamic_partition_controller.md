# Implementation Plan: Dynamic Partition Controller
> **Component:** `dynamic-partition-controller` | **Difficulty:** Hard | **Effort:** High  
> **Source Target:** `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`  
> **Traceability:**  
> - **Todo Item:** [dynamic-partition-controller](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§4)  
> **Status:** 🟢 Completed (Stage 1–2 as written; the stricter tracker sub-tasks are only partly satisfied — see todo.md)  

`DynamicPartitionController` lives in `include/nosp/neural/DynamicPartitionController.hpp` + `src/neural/DynamicPartitionController.cpp`, registered with `ctest` as `dynamic_partition_controller` (`tests/neural/test_dynamic_partition_controller.cpp`, `Checks: 183, Failures: 0`). The predictor seam (`SplitPredictor` / `SplitPrediction`) keeps ONNX Runtime out of the test binary: the suite injects stub predictors and the guarded `OnnxSplitPredictor` is compiled out, so a runtime error can only ever degrade to SAH.

---

## 1. Abstracted Goals
- Bridge ONNX predictions to real-time spatial partition bounds and sub-volume selection.
- Reconstruct child bounding boxes in real time based on inferred split parameters.

---

## 2. Staged Implementation Plan

### Stage 1: Tensor Decoding & Parameter Clamping
- [x] **Item 1:** Decode axis index via $\arg\max$ of logits and clamp offset to $[0.05, 0.95]$. — Out-of-range axes are **rejected** into the SAH fallback rather than clamped: an `argmax` over three logits cannot legitimately produce anything else, so a bad axis means the decoder is broken; `clampCount` therefore counts only offsets that reached the builder.
- [x] **Item 2:** Support live runtime toggling between Model 1, Model 2, and static baseline. — `ModelSource` + `SetPredictor`; asserted through the refit/fallback counters. Installing a predictor targets the selected slot, so two models can be held at once.

### Stage 2: Runtime AABB Rebuilding & State Publishing
- [x] **Item 3:** Dynamically recompute child bounding boxes $\mathbf{B}_1$ and $\mathbf{B}_2$ from parent bounds. — `RebuildChildBounds(parent, split, child0, child1)` is allocation-free and clamps the cut into the parent extent, so the two children always partition the parent; a cached `ChildBounds()` span is refreshed at each refit.
- [ ] **Item 4:** Expose updated bounding volumes to Raylib instanced renderer and gizmo visualizers. — **partial:** the volumes are exposed through `ChildBounds()`/`CurrentTree()`, but no renderer consumes them yet, and wiring one would couple this module to `nosp/render/` for no current consumer.

---

## 3. Acceptance Criteria & Verification
- [x] Child bounding boxes recomputed deterministically without allocations.
- [x] Seamless runtime switching between neural backends and baseline heuristics.
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion. — Annotated as **partial**: the tracker's `runtime-aabb-rebuilder` (per-axis prefix/suffix tables), margin-based `low-confidence-fallback`, oracle-split debug source and the "< 10 µs per split update" gate remain open, and a warm refit costs 2 heap allocations because `SplitConstrainedBuilder` returns its `FlatBVH` by value.
