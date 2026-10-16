# Plan: kNN cross-mesh transfer (borrow labelled poses from geometrically similar meshes)

**Feature Name:** `knn-cross-mesh-transfer`
**Plan Status:** 🟡 Implemented, not run (2026-10-16: code + audit + `/Zs` compile check; build/CTest/flow pending, todo `knn-xm-run-and-validate`)
**Playground:** `playground/31_knn_cross_mesh_transfer/` (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Family:** kNN variant E (A lookup · B warm-start · C confidence gate · D active labelling · **E cross-mesh transfer**). Independent entry.
**Target Files:**
- `include/nosp/neural/PoseKnnIndex.hpp`, `src/neural/PoseKnnIndex.cpp` (shared contract)
- `include/nosp/spatial/MeshDescriptor.hpp`, `src/spatial/MeshDescriptor.cpp` (as built: `ComputeMeshDescriptor(positions, tris)` takes the OBJ positions too, because idea 17's PCA runs over `v` records; 8D descriptor of idea 17 promoted to C++, plus a 16-bin view-silhouette signature)
- `src/tools/KnnCrossMeshMain.cpp` → `build/bin/nosp_knn_cross_mesh.exe`
- `tests/spatial/test_mesh_descriptor.cpp`
- `playground/31_knn_cross_mesh_transfer/{run_all.bat, README.md, scripts/run_flow.py, scripts/transfer.py, configs/gate.yaml}`
- `CMakeLists.txt` (1 tool, 1 CTest)

**Architectural References:** `architectural_solution.md` §3.3 (Model 1 generalizer), §3.4 (comparison suite); `design_intent.md` §1.2 (fair comparison, same harness), §3 (canonical bunny).

---

## 0. Owner decisions (2026-10-11)

| # | Decision |
|---|---|
| D1 | kNN is used **for transfer**: two-level kNN. First the nearest training meshes by descriptor, then the nearest poses inside those meshes. The winning plane bin is borrowed in **AABB-normalised coordinates** (axis, t ∈ [0,1]) and re-measured on the target mesh. |
| D2 | Comparability with idea 17: same 5-mesh LOMO protocol and the same η gate (mean LOMO η ≥ 0.20, cost ratio ≤ 1.05), so the result reads directly against idea 17's FAIL (mean η = −13.76, cost ratio 1.19). |
| D3 | A few-shot arm (m measured views of the held-out mesh added to the index) is reported next to zero-shot. |
| D4 | Independent backlog entry and playground idea 31. |
| D5 | (2026-10-11, confirmed) Keep idea 17's strict gate even though a FAIL is the likely outcome with 5 meshes: comparability matters more than a pass. |

## 1. Problem statement and scope

Idea 17 (ResMLP on [view ⊕ 8D descriptor]) failed LOMO badly: an 81.75 % regression rate. A non-parametric transfer cannot extrapolate wildly. At worst it repeats a neighbour mesh's measured winners. This idea measures whether "similar mesh ⇒ similar per-view winner" holds well enough to beat SAH on unseen meshes, zero-shot and with m ∈ {8, 16, 32} measured views.

**Non-goals.** No neural training. No new meshes beyond the repository's 5 LOMO meshes; the 4 dragon resolutions are a *same-shape tessellation* sanity group only, never LOMO folds (they are near-duplicates).

## 2. Golden rules
- Rule 9: every reported cost on the held-out mesh is measured by `OptimalSliceEvaluator` on that mesh (the borrowed bin is evaluated, not assumed).
- LOMO: the held-out mesh's labels are never in the index, except the m few-shot views (whose ids are logged).
- Fairness: same rays, poses and cost weights as idea 17's datasets (reuse its cached datasets when the hashes match).

## 3. Baseline state (audited 2026-10-11)
- Idea 17 `playground/17_cross_mesh_generalization/`: CLOSED, FAIL (exit 4), provenance present. Meshes: bunny, elongated_diagonal, high_depth_complexity, curved_torus, ellipsoid_cluster (`assets/models/*.obj.txt`). 8D descriptor computed in Python (extent ratios, compactness, PCA eigenvalues, log tri count, density).
- `external/3d/dragon_res1..4.obj.txt` (res1 = 871,414 tris).
- `OptimalSliceEvaluator` labels axis candidates (axis, t) relative to the root AABB, so labels are already AABB-normalised and transfer without rotation.

## 4. Definitions

### 4.1 Mesh descriptor
`g = [8D idea-17 descriptor ‖ 16-bin silhouette-area signature]`. The signature is the projected AABB-normalised silhouette area from 16 Fibonacci directions, sorted (rotation-insensitive), z-scored over the training meshes.

```cpp
namespace nosp::spatial {
struct MeshDescriptor { std::array<float, 24> g; };
[[nodiscard]] MeshDescriptor ComputeMeshDescriptor(std::span<const Triangle> tris);   // deterministic
}
```

### 4.2 Transfer rule
For target mesh m* and pose q: take the k_m = 2 nearest training meshes by ‖g − g*‖. Pool their labelled poses (weight w_m = 1/(ε + d_m)), find the k = 5 nearest poses in the pooled index, and take a weighted vote over plane bins (axis, offsetIndex) → b̂. Measure cost_m*(b̂) with the evaluator. Report η = (C_SAH − C_b̂)/(C_SAH − C_opt) per view (the idea-17 definition).

### 4.3 Arms
`zero-shot` · `few-shot m ∈ {8,16,32}` (Fibonacci-chosen views of m* added with weight 1) · `self` (m* own index, leave-one-pose-out: the upper reference) · `constant` (training majority bin) · `idea17` (cited from its verdict, not rerun).

## 5. Staged implementation

### Stage 0: Gate freeze
- **Item 1:** Proposed gate (copied from idea 17 for comparability): *"for every held-out mesh of the 5 LOMO folds, zero-shot kNN transfer reaches pooled η ≥ 0.20 with cost ratio C_pred/C_opt ≤ 1.05."* A secondary few-shot m = 16 result is reported, not gated.
- **Item 2:** `GateSpec(quantifier="every", unit="held-out mesh", min_units=5, baseline="training-majority constant bin")`.

### Stage 1: Header contracts
- **Item 1:** `MeshDescriptor` (§4.1).
- **Item 2:** `PoseKnnIndex` (shared).
- **Item 3:** `nosp_knn_cross_mesh` CLI: `--target mesh --pool a.nospds,b.nospds… --k-mesh 2 --k 5 --few-shot m --out preds.csv`, which measures each predicted bin on the target.

### Stage 2: Core algorithms and flow
- **Item 1:** Flow: `01_assets` (verify mesh SHA, like idea 17) → `02_datasets` (reuse idea 17 caches, regenerate on hash mismatch) → `03_descriptors` (C++ descriptor; parity with the idea-17 Python 8D within 1e-5) → `04_lomo` (5 folds × arms through `nosp_knn_cross_mesh`) → `05_dragon_sanity` (index on res2–4, target res1: expect η close to `self`) → `06_gate`.
- **Item 2:** Report `reports/knn_lomo_summary.md`: the per-fold table in idea 17's column layout plus arms; a descriptor-distance matrix; which training meshes each fold borrowed from.

### Stage 3: Verification
- **Item 1:** `test_mesh_descriptor.cpp`: invariance to translation and uniform scale; triangle-order invariance; a known box gives analytic extents; deterministic output.
- **Item 2:** Flow test: the target mesh's poses never appear in the zero-shot index (id audit).

## 6. Acceptance criteria
- CTest green, 0 `/W4` warnings; descriptor parity with idea 17 within 1e-5.
- Idea 31 full ends with exit 0 or 4, and integrity is OK.
- Evidence: `.ignore/benchmark_results/knn_cross_mesh_transfer/`.

## 7. Risks
- **Five meshes is a tiny mesh-level training set.** Nearest-mesh choice is coarse, and a FAIL is likely. Even so, the measured η distribution (and how it compares with idea 17's −13.76) is the result.
- **AABB-normalised t transfers only between meshes with similar occupancy.** The report must include per-fold occupancy similarity.

## 8. Follow-ups
- Add more meshes (dragon variants as distinct shapes after remeshing, Thingi10K subset) once a FAIL is understood.
- Combine with `knn-confidence-gate`: accept a transferred bin only when outcome agreement is high, and otherwise label (few-shot on demand).
