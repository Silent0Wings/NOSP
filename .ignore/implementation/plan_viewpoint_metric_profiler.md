# Implementation Plan: Viewpoint Metric Profiler
> **Component:** `viewpoint-metric-profiler` | **Difficulty:** Hard | **Effort:** High  
> **Source Target:** `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`  
> **Traceability:**  
> - **Todo Item:** [viewpoint-metric-profiler](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_camera_rig.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Quantify spatial partition efficiency of candidate split planes from the exact viewpoint of a camera.
- Measure ray traversal steps, overdraw, and triangle intersection evaluations.

---

## 2. Staged Implementation Plan

### Stage 1: Frustum Ray Grid Generation
- [ ] **Item 1:** Generate $M 	imes M$ grid of camera rays through the view frustum.
- [ ] **Item 2:** Unproject rays using Raylib `GetScreenToWorldRay` or view-projection matrix inverse.

### Stage 2: Ray-AABB Traversal & Compound Cost Scoring
- [ ] **Item 3:** Count ray-box intersections against Sub-AABB 1 and Sub-AABB 2.
- [ ] **Item 4:** Calculate compound objective score $C = w_1 N_{	ext{box}} + w_2 N_{	ext{tri}} + w_3 A_{	ext{overlap}}$.

---

## 3. Acceptance Criteria & Verification
- [ ] Traversal count correlates directly with visual occlusion and bounding box surface area.
- [ ] Ray generation and traversal operate with zero dynamic allocations during evaluation.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
