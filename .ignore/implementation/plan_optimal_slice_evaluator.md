# Implementation Plan: Optimal Slice Evaluator
> **Component:** `optimal-slice-evaluator` | **Difficulty:** Hard | **Effort:** Medium  
> **Source Target:** `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`  
> **Traceability:**  
> - **Todo Item:** [optimal-slice-evaluator](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1, §3.2)  
> - **Pipeline Reference:** [supervised_brute_force_search_pipeline.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/supervised_brute_force_search_pipeline.md)  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Perform systematic brute-force parameter sweeps over candidate axes $\{X, Y, Z\}$ and offsets $t \in [0.0, 1.0]$.
- Cache view rays per camera pose to evaluate ~150 split candidates efficiently without redundant ray generation.
- Select the split configuration that minimizes viewpoint traversal cost ($\text{Cost} = C_t \cdot \text{boxTests} + C_i \cdot \text{triTests}$) and record headroom delta over static SAH.

---

## 2. Staged Implementation Plan

### Stage 1: Candidate Search Space Discretization & Ray Caching
- [x] **Item 1:** Generate candidate tuples $(\text{axis}, t)$ with offset step $\Delta t = 0.02$ (~150 candidates).
- [x] **Item 2:** Cache camera ray grid per viewpoint once, reusing it across all candidates.

### Stage 2: Batch Metric Evaluation, SAH Baseline & Winner Selection
- [x] **Item 3:** Measure default static SAH baseline traversal cost for headroom tracking ($\Delta_{\text{headroom}}$).
- [x] **Item 4:** Evaluate candidate splits using cached rays, recording box tests, triangle tests, and trace time.
- [x] **Item 5:** Record winner split $slice^* = (\text{axis}^*, \text{offset}^*)$ with ground-truth label output.

---

## 3. Acceptance Criteria & Verification
- [x] Sweeps cover all orthogonal axes deterministically.
- [x] Optimal split consistently achieves lower cost than static geometric median split.
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
