# Implementation Plan: Raylib Instanced Renderer
> **Component:** `raylib-instanced-renderer` | **Difficulty:** Hard | **Effort:** Medium  
> **Source Target:** `src/render/InstancedRenderer.cpp`, `include/nosp/render/InstancedRenderer.hpp`  
> **Traceability:**  
> - **Todo Item:** [raylib-instanced-renderer](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_raylib_integration.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.5)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Render partitioned geometry and visible instances via Raylib `DrawMeshInstanced()`.
- Provide transparent, controlled submission with zero hidden engine culling.

---

## 2. Staged Implementation Plan

### Stage 1: Frustum Extraction & Exact AABB Intersection
- [ ] **Item 1:** Implement Gribb-Hartmann 6-plane frustum extraction from Raylib Camera view & projection matrices.
- [ ] **Item 2:** Implement shared AABB-Frustum intersection test to eliminate comparison bias.

### Stage 2: Instanced Transform Gathering & Drawing
- [ ] **Item 3:** Collect visible instance transform matrices into contiguous pre-allocated buffer.
- [ ] **Item 4:** Execute single `DrawMeshInstanced()` call per mesh group.

---

## 3. Acceptance Criteria & Verification
- [ ] Draw call count remains constant regardless of instance count.
- [ ] Culled instances are completely omitted from rendering submission.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
