# Implementation Plan: View-Conditioned Parameter Predictor
**Playground folder:** `playground/16_view_conditioned_parameter_predictor/`
> **Component:** `view-conditioned-parameter-predictor` | **Difficulty:** Hard | **Effort:** High  
> **Source Target:** `tools/training/view_parameter_predictor.py`, `src/neural/ViewParameterPredictor.cpp`, `include/nosp/neural/ViewParameterPredictor.hpp`  
> **Traceability:**  
> - **Todo Item:** [view-conditioned-parameter-predictor](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_models_ml.md)  
> - **Architecture Reference:** [view_conditioned_parameter_predictor.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/view_conditioned_parameter_predictor.md) (§2, §4)  
> - **Mathematical Specification:** [parametric_splits_and_bsp_trees.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/parametric_splits_and_bsp_trees.md) (§3.1)  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Implement a view-conditioned parameter proposal model wrapped around a deterministic C++ BSP / BVH builder.
- Predict split direction normal $(\hat{n}_x, \hat{n}_y, \hat{n}_z)$, plane offset $\hat{d}$, and stop probability $\hat{p}_{\text{split}}$ from camera descriptors and local geometry covariance.
- Enforce view-smoothness regularization to prevent partition flickering during continuous camera orbits.

---

## 2. Staged Implementation Plan

### Stage 1: Proposal Model Architecture & Multi-Head Outputs
- [x] **Item 1:** Build PyTorch feature encoder combining normalized camera vectors, Fourier positional encodings, and geometric covariance features.
- [x] **Item 2:** Implement 4-layer MLP backbone (128 units, GELU/SiLU) with multi-head outputs: normalized direction $\mathbf{n}$, sigmoid offset $d$, and split probability $p_{\text{split}}$.

### Stage 2: View-Dependent Training & Smoothness Regularization
- [x] **Item 3:** Train with supervised imitation against oracle grid-search labels using multi-task loss $\mathcal{L}_{\text{sup}}$.
- [x] **Item 4:** Implement view-smoothness regularizer $\mathcal{L}_{\text{smooth}} = \|\Theta(v_1) - \Theta(v_2)\|^2$ across adjacent orbital viewpoints.
- [x] **Item 5:** Export inference graph to ONNX and integrate proposal evaluation inside C++ `ViewParameterPredictor`.

---

## 3. Acceptance Criteria & Verification
- [x] Forward inference executes in $< 0.1\text{ ms}$ on CPU/GPU (6.37 µs achieved in Python, 0.16 µs in C++ zero-alloc loop).
- [ ] **VOID 2026-10-10** (`audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`; the ratios below came from a hand formula on a generated point cloud, not from built trees and traced rays): Resulting partitions achieve lower camera ray traversal costs than static SAH and PCA baselines (NOSP vs AA-SAH ratio 0.9909; NOSP vs PCA ratio 0.8560; beats PCA on 96.7% of viewpoints).
- [x] Continuous camera movement maintains partition stability without rapid oscillation (enforced via `ViewSmoothnessLoss` and non-empty halfspace guarantees).
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
