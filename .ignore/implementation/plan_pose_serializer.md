# Implementation Plan: Pose Serializer
> **Component:** `pose-serializer` | **Difficulty:** Low | **Effort:** Low  
> **Source Target:** `src/camera/PoseSerializer.cpp`, `include/nosp/camera/PoseSerializer.hpp`  
> **Traceability:**  
> - **Todo Item:** [pose-serializer](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_camera_rig.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1)  
> **Status:** ✅ Implemented (2026-10-01)  

---

## 1. Abstracted Goals
- Serialize camera viewpoints to CSV, JSON, and contiguous binary POD buffers for ML training.
- Guarantee bit-exact reconstruction of 7D camera poses between C++ Raylib and Python PyTorch.

---

## 2. Staged Implementation Plan

### Stage 1: Binary POD Format & Fast Streaming
- [x] **Item 1:** Define fixed 36-byte POD record structure `CameraPoseRecord` (reconciliation decision: keep the existing `Core.hpp` 36-byte layout with `viewpointId`; the 32-byte variant in `todo_camera_rig.md` is superseded).
- [x] **Item 2:** Implement zero-copy binary streaming via `std::ofstream::write`.

### Stage 2: CSV & JSON Exporters
- [x] **Item 3:** Implement CSV export with headers `pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov`.
- [x] **Item 4:** Implement JSON serialization with viewpoint indices and bounding sphere metadata.

---

## 3. Acceptance Criteria & Verification
- [x] Binary serialization throughput exceeds 1,000,000 poses/second. (measured: write 54M, read 12M poses/s)
- [x] Python importer reads exported files without numeric divergence ($< 10^{-6}$). (`scripts/verify_pose_import.py`: max 2.378e-07)
- [x] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
