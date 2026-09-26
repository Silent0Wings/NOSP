# Implementation Plan: PCA-Oriented Partitioner
> **Component:** `pca-oriented-partitioner` | **Difficulty:** Medium | **Effort:** Medium  
> **Source Target:** `src/spatial/PCAOrientedIndex.cpp`, `include/nosp/spatial/PCAOrientedIndex.hpp`  
> **Traceability:**  
> - **Todo Item:** [pca-oriented-partitioner](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_spatial_splitting.md)  
> - **Architecture Reference:** [parametric_splits_and_bsp_trees.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/parametric_splits_and_bsp_trees.md) (§3.2)  
> - **Proposal Paradigm:** [view_conditioned_parameter_predictor.md](file:///c:/Users/silent/Github/NOSP-/.ignore/Spatial%20partitioning/view_conditioned_parameter_predictor.md)  
> **Status:** 🟡 Planned  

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
