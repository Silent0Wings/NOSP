# Implementation Plan: Cross-Mesh Generalization

**Playground folder:** `playground/17_cross_mesh_generalization/`  
> **Component:** `cross-mesh-generalization` | **Difficulty:** Hard | **Effort:** High  
> **Target Paths:** `playground/17_cross_mesh_generalization/`, `scripts/generate_test_meshes.py`, `tools/training/`  
> **Traceability:**  
> - **Todo Item:** `cross-mesh-generalization` in `.ignore/todo/todo.md` (§Phase 5)  
> - **Playground Rules:** `playground/PLAYGROUND_RULES.md`  
> **Status:** 🟢 Completed  

---

## 1. Abstracted Goals
- Expand the mesh suite to $\ge 5$ distinct, verified 3D meshes with contrasting geometries.
- Extract invariant geometry descriptors $\mathbf{g} \in \mathbb{R}^k$ (aspect ratios, surface area proxy, vertex density, PCA covariance eigenvalues).
- Condition the neural spatial partition predictor on $(\mathbf{v}, \mathbf{g})$ (camera viewpoint $\mathbf{v}$ concatenated with geometry descriptors $\mathbf{g}$).
- Execute a Leave-One-Mesh-Out (LOMO) cross-validation pipeline: train on 4 meshes, evaluate partition efficiency on the 5th unseen mesh.
- Report the leave-one-out efficiency ratio $\eta_{\text{LOMO}}$ in `reports/lomo_summary.md` and record the gate decision in `reports/verdict.json`.

---

## 2. Staged Implementation Plan

### Stage 1: Multi-Mesh Asset Suite & Geometric Descriptors
- [x] **Item 1:** Extend `scripts/generate_test_meshes.py` to generate $\ge 4$ procedural meshes + canonical bunny, yielding 5 verified manifold meshes:
  1. `bunny` (`external/3d/bunny.obj.txt`)
  2. `elongated_diagonal` (`assets/models/elongated_diagonal.obj.txt`)
  3. `high_depth_complexity` (`assets/models/high_depth_complexity.obj.txt`)
  4. `curved_torus` (`assets/models/curved_torus.obj.txt`)
  5. `ellipsoid_cluster` (`assets/models/ellipsoid_cluster.obj.txt`)
- [x] **Item 2:** Implement `scripts/geometry_descriptors.py` to extract 8-dimensional normalized geometry features:
  - Extent aspect ratios: $\frac{\Delta y}{\Delta x}, \frac{\Delta z}{\Delta x}$
  - Compactness: $\frac{\text{AABB Volume}}{\text{Bounding Sphere Volume}}$
  - Normalized PCA eigenvalues $(\lambda_1, \lambda_2, \lambda_3)$ of vertex distribution
  - Log triangle count & density factor

### Stage 2: Multi-Mesh Dataset Collection
- [x] **Item 3:** Implement multi-mesh dataset generation via `nosp_datagen.exe` with shared schema across all 5 meshes.
- [x] **Item 4:** Cache datasets under `playground/_cache/datasets/` to avoid redundant generation across runs.

### Stage 3: Conditioned Model Training & Leave-One-Out Evaluation
- [x] **Item 5:** Implement `scripts/cross_mesh_model.py`: PyTorch MLP taking `[viewpoint_tensor (6D), geometry_descriptor (8D)]` to predict optimal partition split parameters.
- [x] **Item 6:** Implement Leave-One-Mesh-Out (LOMO) evaluator:
  - For each test fold $m \in \{1 \dots 5\}$: train on remaining 4 meshes, evaluate on held-out mesh $m$.
  - Compute efficiency ratio $\eta = \frac{\text{Cost}(\text{NOSP predicted})}{\text{Cost}(\text{Oracle})}$.
- [x] **Item 7:** Implement `scripts/run_flow.py` as a `pipeline.Pipeline` declaration obeying `playground/PLAYGROUND_RULES.md`.
  - Supports `--quick` (smoke test) and full evaluation.
  - Generates `reports/lomo_summary.md` and writes `reports/verdict.json`.

---

## 3. Acceptance Criteria & Verification
- [x] `run_all.bat --quick` exits 0 (PASS) or 4 (FAIL) with valid `reports/verdict.json` in `< 60` seconds.
- [x] `run_all.bat` executes full Leave-One-Out evaluation across all 5 meshes.
- [x] Leave-One-Mesh-Out efficiency ratio $\eta_{\text{LOMO}}$ is reported in `reports/lomo_summary.md`.
- [x] Todo entry `cross-mesh-generalization` checked off upon completion.
