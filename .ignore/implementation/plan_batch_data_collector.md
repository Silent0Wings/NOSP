# Implementation Plan: Batch Data Collector
> **Component:** `batch-data-collector` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/spatial/BatchDataCollector.cpp`, `include/nosp/spatial/BatchDataCollector.hpp`  
> **Traceability:**  
> - **Todo Item:** [batch-data-collector](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1)  
> - **Pipeline Reference:** [supervised_brute_force_search_pipeline.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/supervised_brute_force_search_pipeline.md)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Automate offline dataset collection across thousands of camera poses.
- Produce structured CSV and binary dataset files ready for PyTorch model training containing `(cam_pose, best_split, sah_cost, headroom_pct)`.

---

## 2. Staged Implementation Plan

### Stage 1: Pipeline Orchestration & Multithreading
- [ ] **Item 1:** Initialize target mesh and instantiate `OrbitRig` with $N$ viewpoints.
- [ ] **Item 2:** Distribute candidate evaluations across CPU cores using `std::jthread`.

### Stage 2: Streaming Dataset Output & Telemetry
- [ ] **Item 3:** Stream `(pose, optimal_split, sah_cost, headroom)` pairs into CSV and binary files.
- [ ] **Item 4:** Display terminal progress bar and throughput stats (samples/sec).

---

## 3. Acceptance Criteria & Verification
- [ ] Collects $> 5,000$ validated samples without memory leaks or race conditions.
- [ ] Exported files pass integrity validation checks.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
