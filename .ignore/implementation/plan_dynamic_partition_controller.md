# Implementation Plan: Dynamic Partition Controller
> **Component:** `dynamic-partition-controller` | **Difficulty:** Hard | **Effort:** High  
> **Source Target:** `src/neural/DynamicPartitionController.cpp`, `include/nosp/neural/DynamicPartitionController.hpp`  
> **Traceability:**  
> - **Todo Item:** [dynamic-partition-controller](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§4)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Bridge ONNX predictions to real-time spatial partition bounds and sub-volume selection.
- Reconstruct child bounding boxes in real time based on inferred split parameters.

---

## 2. Staged Implementation Plan

### Stage 1: Tensor Decoding & Parameter Clamping
- [ ] **Item 1:** Decode axis index via $\arg\max$ of logits and clamp offset to $[0.05, 0.95]$.
- [ ] **Item 2:** Support live runtime toggling between Model 1, Model 2, and static baseline.

### Stage 2: Runtime AABB Rebuilding & State Publishing
- [ ] **Item 3:** Dynamically recompute child bounding boxes $\mathbf{B}_1$ and $\mathbf{B}_2$ from parent bounds.
- [ ] **Item 4:** Expose updated bounding volumes to Raylib instanced renderer and gizmo visualizers.

---

## 3. Acceptance Criteria & Verification
- [ ] Child bounding boxes recomputed deterministically without allocations.
- [ ] Seamless runtime switching between neural backends and baseline heuristics.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
