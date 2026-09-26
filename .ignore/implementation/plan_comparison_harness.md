# Implementation Plan: Comparison Harness (`compare`)
> **Component:** `comparison-harness` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/benchmark/ComparisonHarness.cpp`, `include/nosp/benchmark/ComparisonHarness.hpp`  
> **Traceability:**  
> - **Todo Item:** [comparison-harness](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_benchmarking.md)  
> - **Architecture Reference:** [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.4)  
> **Status:** 🟡 Planned  

---

## 1. Abstracted Goals
- Execute automated side-by-side benchmarking across all 5 spatial backends.
- Enforce scientific fairness and verify 100% parity against `BruteForceIndex` oracle.

---

## 2. Staged Implementation Plan

### Stage 1: Multi-Backend Registration & Playback Runner
- [ ] **Item 1:** Register `BruteForceIndex`, `UniformGridIndex`, `OctreeIndex`, `BVHIndex`, and `NOSPNeuralIndex`.
- [ ] **Item 2:** Play back recorded camera orbits through each backend using identical parameters.

### Stage 2: Oracle Parity Verification & Result Aggregation
- [ ] **Item 3:** Assert set equivalence between backend output and `BruteForceIndex` visible IDs.
- [ ] **Item 4:** Aggregate execution latencies and memory consumption metrics.

---

## 3. Acceptance Criteria & Verification
- [ ] Runs all backends across 1,000 viewpoints deterministically.
- [ ] Flags any parity mismatches or false negatives immediately.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
