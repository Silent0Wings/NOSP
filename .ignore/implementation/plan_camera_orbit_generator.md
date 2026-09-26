# Implementation Plan: Camera Orbit Generator
> **Component:** `camera-orbit-generator` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/camera/OrbitRig.cpp`, `include/nosp/camera/OrbitRig.hpp`  
> **Traceability:**  
> - **Todo Item:** [camera-orbit-generator](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_camera_rig.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1)  
> - **Sampling Specification:** [camera_viewpoint_sampling.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Camera%20sampling/camera_viewpoint_sampling.md)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Generate spherical camera orbit poses around target 3D meshes using Fibonacci spiral and spherical coordinates.
- Support electrostatic repulsion relaxation (Thomson/Tammes optimization) for maximal max-min viewpoint distance.
- Produce Raylib `Camera3D` instances oriented toward the mesh centroid with stable Up vectors.

---

## 2. Staged Implementation Plan

### Stage 1: Geometry Bounding & Spherical Parameterization
- [ ] **Item 1:** Calculate tight enclosing bounding sphere (center $\mathbf{c}$, radius $R$) from input mesh extents.
- [ ] **Item 2:** Implement Fibonacci lattice sampling on $S^2$ sphere generating $N \in [64, 4096]$ points.
- [ ] **Item 2b:** Implement optional electrostatic repulsion relaxation (50–100 annealed steps) for optimal max-min point spacing.

### Stage 2: Raylib Camera3D Generation & Orientation
- [ ] **Item 3:** Compute camera position and look-at target vector pointing to mesh centroid.
- [ ] **Item 4:** Compute view rotation quaternion $\mathbf{q} = (q_w, q_x, q_y, q_z)$ from view matrix, handling pole singularities.

---

## 3. Acceptance Criteria & Verification
- [ ] Generated viewpoints cover the entire sphere with uniform nearest-neighbor distances.
- [ ] Camera target is guaranteed to intersect the bounding sphere center.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
