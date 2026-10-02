# Implementation Plan: PCA-Oriented Partitioner
> **Component:** `pca-oriented-partitioner` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/spatial/PCAOrientedIndex.cpp`, `include/nosp/spatial/PCAOrientedIndex.hpp`  
> **Traceability:**  
> - **Todo Item:** [pca-oriented-partitioner](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md)  
> - **Architecture Reference:** [parametric_splits_and_bsp_trees.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/parametric_splits_and_bsp_trees.md) (§3.2)  
> - **Proposal Paradigm:** [view_conditioned_parameter_predictor.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/view_conditioned_parameter_predictor.md)  
> **Status:** 🟢 Implemented (parity + structure verified; ray-cost clause of the todo item still open)  

> **Completion evidence:** `PCAOrientedIndex` lives in `include/nosp/spatial/PCAOrientedIndex.hpp` + `src/spatial/PCAOrientedIndex.cpp`, registered with `ctest` as `pca_oriented_index` (`tests/spatial/test_pca_oriented_index.cpp`, `Checks: 200, Failures: 0`). Item 1 → centroid mean + 3×3 covariance in double; Item 2 → self-contained cyclic Jacobi (no Eigen), fallback to the largest-extent axis when `λ1 − λ2 ≤ 1e-3·|λ1|`; Item 3 → **split at the projected MEDIAN** (`std::nth_element`), deliberately not `n·p̄` as this plan's Item 3 words it — the mean does not balance a skewed projection, and the todo item mandates the median; Item 4 → preallocated node pool with `bucketSize`/`maxDepth` termination (clamped ≥1 / [1,64]). Acceptance: degenerate splits are covered (identical-centre and coplanar scenes force the fallback path; collinear asserted as a tripwire), 100% oracle parity over 3 scenes × 256 frusta, but "performance matches or exceeds an axis-aligned KD-tree" is **not demonstrated** — an axis-aligned median split on the diagonal band logged ≈1.000 ratio (PCA 82098 vs 82175 object tests on narrow frusta), i.e. no measurable win on that correlated scene.

---

## 1. Abstracted Goals
- Implement a fast $\mathcal{O}(N \log N)$ non-neural oriented spatial partitioner using Principal Component Analysis (PCA).
- Calculate covariance matrices of contained geometric primitives and split along dominant eigenvectors.
- Serve as the strong non-axis-aligned benchmark baseline against which neural predictions are evaluated.

---

## 2. Staged Implementation Plan

### Stage 1: Centroid Covariance & Eigen-Decomposition
- [ ] **Item 1:** Compute centroid mean vector $\bar{\mathbf{p}}$ and $3 \times 3$ covariance matrix $\mathbf{C} = \frac{1}{N}\sum (\mathbf{p}_k - \bar{\mathbf{p}})(\mathbf{p}_k - \bar{\mathbf{p}})^T$ for primitive clusters.
- [ ] **Item 2:** Implement closed-form or iterative QR/Jacobi eigen-decomposition to extract dominant eigenvector $\mathbf{v}_1$.

### Stage 2: Oriented Half-Space Partitioning & Tree Assembly
- [ ] **Item 3:** Define split plane normal $\mathbf{n} = \mathbf{v}_1$ and calculate projected median offset $d = \mathbf{n} \cdot \bar{\mathbf{p}}$.
- [ ] **Item 4:** Partition primitives into front/back half-spaces and recursively build fixed-depth oriented tree.

---

## 3. Acceptance Criteria & Verification
- [ ] Partitioner handles rotated and diagonal geometry without degenerate splits.
- [ ] Traversal performance matches or exceeds axis-aligned KD-tree on non-axis-aligned benchmark meshes.
- [ ] Corresponding checkbox in [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) updated upon completion.
