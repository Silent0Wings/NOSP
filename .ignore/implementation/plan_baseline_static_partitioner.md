# Implementation Plan: Baseline Static Partitioner
> **Component:** `baseline-static-partitioner` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/spatial/BruteForceIndex.cpp`, `src/spatial/UniformGridIndex.cpp`, `src/spatial/OctreeIndex.cpp`, `src/spatial/BVHIndex.cpp`  
> **Traceability:**  
> - **Todo Item:** [baseline-static-partitioner](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.4)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Integrate reputable C++20 header-only spatial partition libraries behind the unified `SpatialIndex` interface.
- Implement `BruteForceIndex` as the ground truth correctness oracle for all query validation.

---

## 2. Staged Implementation Plan

### Stage 1: Brute Force Baseline & Interface Verification
- [ ] **Item 1:** Implement `BruteForceIndex` testing all objects against 6 frustum planes.
- [ ] **Item 2:** Implement `UniformGridIndex` wrapping `queelius/sparse_spatial_hash`.

### Stage 2: Octree, BVH, and Indexicon Adapters
- [ ] **Item 3:** Implement `OctreeIndex` wrapping `attcs/Octree` (OrthoTree) with frustum traversal.
- [ ] **Item 4:** Implement `BVHIndex` wrapping `madmann91/bvh` with custom node-AABB frustum visitor.
- [ ] **Item 5:** Implement `IndexiconIndex` adapter wrapping single-file header templates from `external/Indexicon-Spatial-Library-main/indexes/`.

---

## 3. Acceptance Criteria & Verification
- [ ] All backends compile cleanly with standard C++20.
- [ ] Query outputs match `BruteForceIndex` visible set with 100% parity.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
