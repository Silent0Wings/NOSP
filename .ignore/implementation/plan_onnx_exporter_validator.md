# Implementation Plan: ONNX Exporter & Validator
> **Component:** `onnx-exporter-validator` | **Difficulty:** Low | **Effort:** Low  
> **Source Target:** `tools/training/export_onnx.py`  
> **Traceability:**  
> - **Todo Item:** [onnx-exporter-validator](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_models_ml.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.3)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Export trained PyTorch models to ONNX (opset 17) targeting ONNX Runtime C++.
- Validate layer compatibility, input/output tensor shapes, and numerical parity against PyTorch eager execution.

---

## 2. Staged Implementation Plan

### Stage 1: ONNX Model Export
- [ ] **Item 1:** Export models with input node `"camera_pose"` `(1, 7)` and outputs `"axis_logits"` `(1, 3)` and `"split_offset"` `(1, 1)`.
- [ ] **Item 2:** Run `onnx.checker.check_model` to verify graph topology and node validity.

### Stage 2: Cross-Framework Parity Testing
- [ ] **Item 3:** Compare inference outputs between PyTorch and `onnxruntime.InferenceSession`.
- [ ] **Item 4:** Copy verified models to `assets/neural/nosp_model1.onnx` and `assets/neural/nosp_model2.onnx`.

---

## 3. Acceptance Criteria & Verification
- [ ] Numerical divergence between PyTorch and ONNX Runtime is $< 10^{-5}$.
- [ ] ONNX models load without warnings in ONNX Runtime C++ API.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
