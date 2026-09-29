# Implementation Plan: Model 2: Learned Lookup Table (LUT)
**Playground folder:** `playground/15_model2_learned_lut/`
> **Component:** `model2-learned-lut` | **Difficulty:** Medium | **Effort:** Low  
> **Source Target:** `tools/training/model2_learned_lut.py`  
> **Traceability:**  
> - **Todo Item:** [model2-learned-lut](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_models_ml.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.3)  
> **Status:** 🔵 In Progress  

---

## 1. Abstracted Goals
- Implement Model 2 as a high-capacity memorized lookup table for discrete camera trajectories.
- Achieve exact memorization ($> 99.5\%$ accuracy) with minimal forward inference latency.

> **Update (2026-10-06 — backlog `model2-lut-view-depth-output`, plan status unchanged):** The reference `Model2LUT` in `tools/training/export_model2_onnx.py` now carries the camera-relative view-aligned split distance: `assets/neural/nosp_model2_lut.onnx` exports `{axis_offset, view_depth_distance}` and the C++ runtime (`CreateModel2Bridge`/`RunModel2Inference`, `DynamicPartitionController::Model2LUTPredictor`) reads it (previously a 0.5 fallback). The training objective `Model2LUTLoss` (`nosp_train/loss.py`) uses the shared masked SmoothL1 depth term — unlabelled viewpoints contribute zero gradient. The full learned-LUT trainer (`model2_learned_lut.py`) and its memorization targets remain to be implemented.

---

## 2. Staged Implementation Plan

### Stage 1: High-Capacity Architecture Definition
- [ ] **Item 1:** Build high-capacity feedforward network with positional encoding / learned embeddings.
- [ ] **Item 2:** Configure overfit training regime targeting zero training loss.

### Stage 2: Exact Memorization & LUT Validation
- [ ] **Item 3:** Train network to convergence on target orbital viewpoint sequences.
- [ ] **Item 4:** Assert zero misclassifications on recorded training poses.

---

## 3. Acceptance Criteria & Verification
- [ ] Axis classification accuracy $> 99.5\%$ on training trajectory.
- [ ] Offset error $< 0.005$.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
