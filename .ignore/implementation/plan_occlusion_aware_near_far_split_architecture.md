# Idea Architecture: Occlusion-aware near/far split

| Field | Value |
|---|---|
| Feature | `occlusion-aware-near-far-split` |
| Status | 🟡 Planned (2026-10-16) |
| Document set | **Architecture (this file)** · [Model](plan_occlusion_aware_near_far_split_model.md) · [Validation](plan_occlusion_aware_near_far_split_validation.md) · [Implementation plan](plan_occlusion_aware_near_far_split.md) |
| Backlog | `todo.md` Phase 5 → `occlusion-aware-near-far-split`; `todo_spatial_splitting.md`; `todo_models_ml.md` → `occ-split-predictor` |
| Playground | `playground/19_occlusion_aware_near_far_split/` |
| Spec refs | `architectural_solution.md` §1, §3.1, §3.2, §3.3; `design_intent.md` §1.3 |

---

## 1. Idea in one paragraph

Given one mesh M and a camera pose, a network predicts a plane Π = (n, d). Triangles whose centroid lies on the camera side (h ≥ 0, sign convention `n = −viewForward`, `MeshSplitter.hpp:24`) form the **near part M⁺**, and the rest form the **far part M⁻**. A good plane puts what the camera sees into M⁺ and what the mesh hides from itself into M⁻. The renderer then draws **only M⁺** and skips M⁻ with almost no change in the image. This is the "front-to-back / early-Z" justification that `design_intent.md` §1.3 left unmeasured after view-aligned roots lost 5–12 % on traversal cost.

## 2. Position among existing ideas

| Idea | Plane | Scored by | Relation |
|---|---|---|---|
| 02 `view_depth_shift` | forward-facing, slide d | ray-traversal C/C_SAH | Same plane family, different objective. Failed G1 on 2026-10-15. |
| 03–05 split families | camera frame / icosphere / PCA | C/C_SAH | Stage B reuses the icosphere normals. PCA is a baseline. |
| 08 depth-and-plane | per-node planes | C/C_SAH | Independent. |
| 18 `gaussian-splat-view-culling` | view-aligned depth cutoff | splat PSNR | The same near-only logic on splats. A shared evaluator is a later follow-up. |
| **19 (this)** | forward-facing (A), tilted (B) | **pixels lost against triangles skipped** | The first idea scored by occlusion. |

## 3. System decomposition

```
            ┌──────────────── offline (C++ headless) ────────────────┐
 mesh ─┐    │ VisibilityIdBuffer ─► NearFarSplitScore ─► OcclusionSplit│
 poses ┴──► │   (z-buffer + ids)    (per-tri stats,      Oracle        │──► .nospocc v1
            │                        S, P, J)           (exact d*, curve)│    (prov v3)
            └──────────────────────────────────────────────────────────┘
                                                           │
            ┌──────────── offline (Python) ────────────┐   ▼
            │ occ_split_dataset ─► train_occ_split ─► export_occ_split_onnx │──► nosp_occ_split.onnx
            └──────────────────────────────────────────┘
                                                           │
            ┌──────────── runtime (C++) ───────────────────▼──────────┐
 pose ────► │ PoseTensorEncoder ─► OcclusionSplitPredictor ─► classify │──► draw M⁺ only
            │                       (OnnxRuntimeBridge)      by centroid│    (NearOnlyRenderBench)
            └──────────────────────────────────────────────────────────┘
```

| Component | Namespace / location | Responsibility | Allocation |
|---|---|---|---|
| `MeshWindingCheck` (Phase I) | `nosp::spatial` | Edge-consistency check, BFS orientation repair, outward test by signed volume; flags boundary and non-manifold edges | load time only |
| `VisibilityIdBuffer` (Phase I) | `nosp::spatial`, `include/nosp/spatial/VisibilityIdBuffer.hpp` | Headless z-buffered triangle-ID raster, pixel-center sampling, near clipping | none (caller spans) |
| `NearFarSplitScore` | `nosp::spatial` | Per-triangle stats (centroid depth, area, pixel count, frustum survivor) and S, P, J, regularisers for any plane in O(N) | none |
| `OcclusionSplitOracle` | `nosp::spatial` | Exact constrained cut `d*(B)` and the 64-station curve (Stage A); per-normal search (Stage B) | none |
| `OcclusionSplitDatasetFile` | `nosp::spatial` + `tools/training/occ_split_dataset.py` | `.nospocc` v1 writer/reader, provenance v3, CRC | writer only (offline) |
| `nosp_occ_split` | `src/tools/OcclusionSplitMain.cpp` | CLI: `audit`, `datagen`, `curve`, `--smoke` | offline |
| Model | `tools/training/train_occ_split.py` | ResMLP pose → t (A) / (t, n) (B). See the [Model](plan_occlusion_aware_near_far_split_model.md) doc. | — |
| `OcclusionSplitPredictor` (Phase II) | `nosp::neural` | Batched ONNX inference `[N,7]` → `SplitPlane`s, one call per frame | none |
| Cluster depth buckets (Phase III) | `nosp::spatial` | Clusters of 64 tris; per icosphere-level-2 direction bin (162), clusters presorted by depth; M⁺ = prefix **draw range**, no per-frame index rebuild | load time only |
| `NearOnlyRenderBench` (Phase III) | `nosp::benchmark`, `src/benchmark/NearOnlyRenderBench.cpp` | GPU/CPU timing of the four arms (unsorted; sorted + early-Z + back-face cull = baseline; model M⁺; oracle M⁺) on the pre-registered primary workload | init only |
| Flow | `playground/19_.../scripts/run_flow.py` | `Pipeline` stages 01–07, verdict.json | — |

## 4. Data contracts

### 4.1 Frames and conventions
- World frame Y-up (Raylib). Camera frame from `ComputeCameraBasis` (pole-safe up).
- Pose `[p_x, p_y, p_z, q_w, q_x, q_y, q_z]` (arch §3.1). Convention recorded in provenance v3 `pose_quat_convention` (legacy default, basis when roll ≠ 0). Canonical `q_w ≥ 0`.
- Normalised depth `t ∈ [0, 1]`: the `ViewDepthFamily::CameraToFar` range (0 = camera, 1 = far side of the mesh along forward).
- Plane: `SplitPlane{normal, d}`, `h(x) = n·x − d`, near = h ≥ 0.

### 4.2 `.nospocc` v1 record (fixed size)

| Field | Type | Meaning |
|---|---|---|
| `pose` | f32[7] | encoder input |
| `t_star` | f32 | oracle cut at budget B |
| `S_star, P_star, J_star` | f32×3 | oracle metrics |
| `curve_S, curve_P, curve_J` | f32[64]×3 | metrics at the 64 stations (training-loss support) |
| `feasible` | u8 | P ≤ B reachable with S > 0 |
| `n_star_cam` | f32[3] | Stage B only (zero in A) |

Header: magic `NOSPOCC1`, provenance v3 (`dataset_kind=occ_split`, mesh SHA-256, R, B, seed, view count), CRC32 trailer.

### 4.3 ONNX contract `nosp_occ_split.onnx`

| Tensor | Shape | Notes |
|---|---|---|
| in `pose` | [N,7] f32, dynamic N | `PoseTensorEncoder` normalisation, roll canonicalised to 0 for Stage A (D6) |
| out `t_norm` | [N,1] f32 | sigmoid |
| out `normal_cam` | [N,3] f32 | Stage B only, unit, forward hemisphere |

Model 1/2/3 contracts are untouched.

## 5. Runtime flow and cost budget

1. Encode the pose(s): one per camera, or one per instance (instance-relative) for instanced fields (existing encoder, zero-alloc).
2. One **batched** `Infer` per frame (target < 0.1 ms median for N = 1 on AC; the N = 256 time is measured and reported).
3. Build each plane from t (and n) in its camera basis.
4. Look up the nearest direction bin and find the cluster prefix cut by binary search (O(log clusters)). There is **no O(N) triangle classification and no index-buffer upload** per frame.
5. Submit M⁺ as one draw range (already front-to-back by construction), with back-face culling on.

G3 compares (raster time saved) against steps 1–4. The baseline is a full draw, cluster-sorted front-to-back, early-Z, back-face culled, on the single pre-registered primary workload.

## 5a. Competitors the result must be placed against

| Competitor | Pixel loss | Where it appears |
|---|---|---|
| Back-face culling | 0 | removed from S by S_ff; on in every G3 arm |
| Early-Z + front-to-back sort | 0 | G3 baseline arm (b) |
| Cluster/meshlet culling with Hi-Z | 0 | CPU reference count S_lossless (context) |
| kNN lookup of the oracle cut | > 0 | G2-3 baseline |
| Exact oracle cut | ≤ B | G2-3 upper bound, G3 arm (d) |

## 6. Design decisions

| ID | Decision | Source |
|---|---|---|
| D1 | PASS/FAIL on render-near-only. J and C/C_SAH are context. | owner, 2026-10-16 |
| D2 | 7-D pose only, one model per mesh | owner, 2026-10-16 |
| D3 | Staged: Stage A depth-only. Stage B is trained after an A G2 PASS, or after the tilted-oracle audit passes G1 when A's G1 fails | owner, confirmed 2026-10-16 (critique R5) |
| D4 | Centroid classification (arch §3.2), no triangle clipping | existing convention |
| D5 | The ID buffer uses no back-face culling (the z-test already picks the nearest face). Meshes are **winding-checked and repaired** (`MeshWindingCheck`) so front-facing is defined, and the gating S is **S_ff** (front-facing frustum survivors) | critique R2 |
| D6 | Roll canonicalised to 0 by the encoder for Stage A; FOV and aspect fixed per dataset (provenance), not inputs | critique (pose redundancy) |
| D7 | Required meshes: bunny + dragon (real, concave). Synthetic meshes are context only. The G3 primary workload is a subdivided dragon (≥ 500k tris) | critique R8, R3 |
| D8 | Work runs in Phases I (G1 probe, hard stop) → II (model) → III (net time) | critique R1, R10 |

## 7. Out of scope
Cross-mesh generalization, point-cloud encoders, recursive peeling, GPU-side label generation, and any change to existing families or datasets.
