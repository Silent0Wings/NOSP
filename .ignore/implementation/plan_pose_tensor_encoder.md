# Implementation Plan: Pose Tensor Encoder
> **Component:** `pose-tensor-encoder` | **Difficulty:** Low | **Effort:** Low  
> **Source Target:** `src/neural/PoseTensorEncoder.cpp`, `include/nosp/neural/PoseTensorEncoder.hpp`  
> **Traceability:**  
> - **Todo Item:** [pose-tensor-encoder](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§4)  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Transform real-time Raylib `Camera3D` transform state into normalized input tensors matching Python `feature_encoder.py`.
- Guarantee zero memory allocations during per-frame encoding.

---

## 2. Staged Implementation Plan

### Stage 1: Transform Extraction & Direction Conversion
- [x] **Item 1:** Compute continuous spherical coordinates $(\theta, \phi)$ and normalized unit direction from Raylib camera position and target.
- [x] **Item 2:** Compute trigonometric sine and cosine encodings for azimuth and elevation.

### Stage 2: Feature Normalization & Buffer Writing
- [x] **Item 3:** Normalize position by bounding sphere radius: $\hat{\mathbf{p}} = (\mathbf{p} - \mathbf{c}) / R$ and $r / R$.
- [x] **Item 4:** Write directly into persistent 12-element base or 28-element Fourier float array buffer.

---

## 3. Acceptance Criteria & Verification
- [x] Output buffer matches expected schema with cross-language float parity to `feature_encoder.py`.
- [x] Execution completes in $< 1\,\mu\text{s}$ per frame (measured ~0.03 us).
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
