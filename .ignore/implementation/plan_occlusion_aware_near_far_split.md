# Plan: Occlusion-aware near/far split (render-near-only)

| Field | Value |
|---|---|
| Feature Name | `occlusion-aware-near-far-split` |
| Plan Status | 🟡 Planned (2026-10-16) |
| Document set | **Implementation plan (this file)** · [Architecture](plan_occlusion_aware_near_far_split_architecture.md) · [Model](plan_occlusion_aware_near_far_split_model.md) · [Validation](plan_occlusion_aware_near_far_split_validation.md) |
| Playground | `playground/19_occlusion_aware_near_far_split/` (idea 18 is taken by `gaussian-splat-view-culling`) |
| Domain backlogs | `todo_spatial_splitting.md` (oracle, scorer, labels), `todo_models_ml.md` (predictor), mirrored in `todo.md` Phase 5 |
| Target Files (new) | `include/nosp/spatial/VisibilityIdBuffer.hpp`, `src/spatial/VisibilityIdBuffer.cpp`, `include/nosp/spatial/NearFarSplitScore.hpp`, `src/spatial/NearFarSplitScore.cpp`, `include/nosp/spatial/OcclusionSplitOracle.hpp`, `src/spatial/OcclusionSplitOracle.cpp`, `include/nosp/spatial/MeshWindingCheck.hpp`, `src/spatial/MeshWindingCheck.cpp`, `tests/spatial/test_mesh_winding_check.cpp`, `include/nosp/spatial/OcclusionSplitDatasetFile.hpp`, `src/spatial/OcclusionSplitDatasetFile.cpp`, `src/tools/OcclusionSplitMain.cpp` (`nosp_occ_split`), `include/nosp/neural/OcclusionSplitPredictor.hpp`, `src/neural/OcclusionSplitPredictor.cpp`, `src/benchmark/NearOnlyRenderBench.cpp`, `tools/training/train_occ_split.py`, `tools/training/occ_split_dataset.py`, `tools/training/export_occ_split_onnx.py`, `tools/training/tests/test_occ_split.py`, `tests/spatial/test_visibility_id_buffer.cpp`, `tests/spatial/test_near_far_split_score.cpp`, `tests/spatial/test_occlusion_split_oracle.cpp`, `tests/neural/test_occlusion_split_predictor.cpp`, `playground/19_occlusion_aware_near_far_split/{run_all.bat,README.md,scripts/run_flow.py,configs/gate.yaml,configs/model.yaml}` |
| Target Files (edited) | `CMakeLists.txt` (targets + CTest), `include/nosp/spatial/DatasetProvenance.hpp` + `tools/training/nosp_schema.py` (new dataset kind only; v3 key set unchanged), `playground/_shared/stages.py` (only if a reusable stage is missing) |
| Architectural References | `architectural_solution.md` §1 (item 2: "occlusion, overdraw" are named view metrics), §3.1 (7-D pose `[p, q]`, cost metric extraction), §3.2 (plane `n·x − d = 0`, centroid classification), §3.3 (ResMLP generalizer, ONNX); `design_intent.md` §1.3 (view-aligned cut retired on traversal cost; "front-to-back ordering, early-Z" left unmeasured), §3 (bunny asset); `.agents/AGENTS.md` code standards 1–4; `playground/PLAYGROUND_RULES.md` rules 2, 3, 5, 8, 9 |

---

## 0. Decisions (owner, 2026-10-16)

| # | Question | Decision |
|---|---|---|
| D1 | What decides PASS/FAIL? | **Render-near-only.** Draw only the near part M⁺ from the camera that produced the cut and compare with drawing the full mesh M. The visibility objective and C/C_SAH are **reported as context only**. |
| D2 | Model input | **7-D pose only** (`[p_x, p_y, p_z, q_w, q_x, q_y, q_z]`, frozen contract §3.1, one model per mesh). Point-cloud conditioning is out of scope (deferred to idea-17-style cross-mesh work). |
| D3 | Plane form | **Staged (confirmed 2026-10-16** with the critique adoption). Stage A uses normal = camera forward and predicts only d. Stage B (tilted) is trained after a Stage A G2 PASS, **or** after the tilted-oracle audit passes G1 when Stage A's G1 fails (R5). |
| D4 | Quaternion convention | The pose is position + unit quaternion. Per the 2026-10-15 decision (`basis-default-for-new-datasets`), new datasets write the legacy convention and basis when roll ≠ 0, recorded in provenance v3 `pose_quat_convention`. Sign ambiguity (q ≡ −q) is canonicalised to `q_w ≥ 0` in the encoder (existing `PoseTensorEncoder` behaviour; verify in Stage 3). |
| D5 | Back faces | Meshes are **winding-checked and repaired** (R2). The gating S counts only **front-facing** frustum survivors (`S_ff`), so savings that back-face culling already gives are not claimed. The G3 baseline culls back faces. |
| D6 | Pose redundancy (Stage A) | A depth-only cut does not depend on roll. The C++ encoder **canonicalises roll to 0** before inference (the contract stays 7-D, see R4), and a test proves exact roll invariance. FOV and aspect are **fixed** per dataset and recorded in provenance. They are not model inputs. |
| D7 | Mesh set | **Required** for G1/G2: bunny (4,968 tris) **and dragon** (`external/3d/dragon.obj.txt`, 11,102 tris, real, concave). Context only (never enough alone to pass): beam, plates, torus, ellipsoid cluster. |

### 0.1 Revision 2026-10-16: critique adopted

| # | Critique point | Change in this plan |
|---|---|---|
| R1 | G1 can end the idea before any model exists, and B = 0.25 % may make the oracle trivial | **Phase I hard stop**: only the ID buffer, scorer, oracle, winding check and `audit` are built, then G1 is read. No dataset format, provenance change, trainer, exporter or predictor before that. Stage 0 adds a **B-sensitivity smoke audit** on a separate pose seed before the gate is frozen (§5 Stage 0). |
| R2 | S double-counts back-face culling | Winding check/repair, `S_ff` gating, a back-face-culled G3 baseline, and the back-facing fraction of M⁻ reported (D5). |
| R3 | G3 fails for structural reasons (256 unbatched inferences, O(N) CPU index rebuild, 5k tris not vertex-bound) | Batched `[N,7]` contract; presorted **cluster buckets** so M⁺ is a draw range, not a rebuilt list; a **vertex-heavy primary workload**; a single pre-registered G3 workload. |
| R4 | No kNN / lookup baseline | kNN (k = 1 and k = 8 IDW over direction + distance) added to G2-3. If kNN matches the model, the verdict records "lookup sufficient, ONNX unnecessary". |
| R5 | Stage B blocked exactly when it matters | When Stage A G1 fails, the **tilted-oracle audit** runs automatically (no model) and reports the tilt gain. |
| R6 | Tail risk and temporal popping | G2-1 adds a **p99 cap** and reports the max. A **temporal gate** (G2-4) runs on ring trajectories. |
| R7 | No lossless competitor | A CPU reference **cluster + Hi-Z occlusion count** (S at P = 0) is reported as context. The verdict states where the plane wins, if anywhere. |
| R8 | Easy meshes can satisfy "2 of 3" | Bunny and dragon are both required (D7). |
| R9 | ID diff is stricter than image diff | Flat-shaded image diff (PSNR, max per-pixel error) added as context. |
| R10 | Scope reads as one commitment | Work is split into Phases I–III with explicit stop points (§5). |

---

## 1. Problem statement and scope

**Idea.** For a mesh M and camera pose, predict a plane Π = (n, d) that splits M into a near part M⁺ (h ≥ 0) and a far part M⁻. Most of the surface the camera sees should land in M⁺, and most of the surface that M hides from itself should land in M⁻. If the split is good, **drawing only M⁺ gives almost the same image** while skipping every triangle in M⁻.

**Why it is not already covered.** Idea 02 (`view_depth_shift`) slides the same forward-facing plane but scores it by ray-traversal cost C/C_SAH, and failed G1 on 2026-10-15. `design_intent.md` §1.3 says a view-aligned cut must be justified on other grounds (front-to-back ordering, early-Z), which no current harness measures. This idea is that measurement. `gaussian-splat-view-culling` (idea 18) applies the same near-only logic to splats with PSNR; this idea applies it to triangle meshes with an exact pixel-ID diff.

**Performance goal.** Over held-out poses, the deployed model's cut skips ≥ 15 % of front-facing frustum-surviving triangles (median, S_ff) and loses ≤ 0.25 % of covered pixels (median), and the inference + split cost is smaller than the raster time saved on at least one realistic workload, measured against an early-Z, front-to-back-sorted baseline.

**Non-goals.**
- No cross-mesh generalization and no point-cloud encoder (D2).
- No change to the axis/view-depth/camera-frame/free-oriented/PCA families, their datasets or CRC pins.
- No BVH construction from the cut and no traversal-cost claim (C/C_SAH reported only).
- No multi-plane recursion (peeling M⁻ again) unless G2 passes. It is listed as a follow-up only.
- No GPU visibility path. Labels come from a headless CPU ID buffer.

---

## 2. Golden rules

1. **One module per file**, namespaces `nosp::spatial` (ID buffer, scorer, oracle, dataset file), `nosp::neural` (predictor), `nosp::benchmark` (timing).
2. **Zero allocation** in `VisibilityIdBuffer::Render`, `NearFarSplitScore::Evaluate`, the Stage A oracle and `OcclusionSplitPredictor::Predict`. All scratch is caller-owned `std::span`, sized once (`NOSP_EXPECT_NO_ALLOC`).
3. **Oracle validation.** The ID buffer must match a brute-force per-pixel ray cast (every triangle, Möller–Trumbore in double) at 100 % of pixels with the same tie rule. This is this module's equivalent of `BruteForceIndex` parity. The final instance-culling path (if any) keeps `BruteForceIndex` parity.
4. **RAII** for the Raylib resources in the timing bench (`Mesh`, `Model`, `Shader`) and the ONNX session (existing `OnnxRuntimeBridge`).
5. **No fake data (rule 9).** Every gate number traces to C++ counters from the real meshes or to the deployed ONNX model's own predictions.
6. **Gate frozen before the first full run** (Stage 0). Thresholds never move after a result is seen.
7. **Timing only on AC power** (`BatteryStatus == 2` recorded in the report). **Long runs (> ~1 min) need owner approval**, and the run length is announced first.

---

## 3. Baseline state (audited 2026-10-16)

| Exists | Where | Reuse |
|---|---|---|
| `SplitPlane` with the authoritative view-aligned sign convention `n = −viewForward`, `h(x) = d_split − z(x)`; h ≥ 0 = near = left child | `include/nosp/spatial/MeshSplitter.hpp:24` | M⁺ = {h ≥ 0}, unchanged |
| `ViewDepthFamily` `CameraToFar` range, `ProfileViewDepthSlide` (64 stations, explicit degenerate reasons), CSV export | `SplitFamily.hpp:116-167`, `ViewDepthSlideProfile.hpp` | Stage A candidate range and station layout |
| `CameraBasis` / `ComputeCameraBasis` (pole-safe up) | `SplitFamily.hpp:188` | camera-space frame |
| `IcosphereNormals(level)`, `FreeOrientedFamily`, `NormalAngleDiagnostics` | `SplitFamily.hpp:198-250` | Stage B normal grid + diagnostics |
| `ComputePcaFrame`, `PcaFamily` | `SplitFamily.hpp:26-37, 255` | PCA baseline |
| Headless rasterizer (fragment counts, **no z-test, no IDs**) | `ViewpointMetricProfiler.hpp:100` (`ProfileOverdraw`) | Frame recovery (`RecoverViewFrame`) only. A z-buffered ID rasterizer **does not exist** (grep 2026-10-16: no z-buffer / ID-buffer code in `include/` or `src/`). |
| Provenance v3 (C++ + Python mirror), preprocessor guard on mixed conventions | `DatasetProvenance.hpp`, `tools/training/nosp_schema.py`, `dataset_preprocessor.py` | new dataset kind `occ_split` |
| `cap_holdout` split (top-down cap, y > 0.7) | `tools/training/dataset_preprocessor.py:354` | pose-region holdout (owner: hold out by region, not random) |
| `OnnxRuntimeBridge` zero-alloc binding cache (5 → 0 allocations) | `src/neural/OnnxRuntimeBridge.cpp` | predictor runtime |
| Measured fact: view-aligned roots lose 5–12 % C/C_SAH on bunny, beam and plates | `design_intent.md` §1.3 | reported context, not a gate |
| Meshes: bunny (4,968 tris), elongated beam, stacked plates | `external/3d/bunny.obj.txt`, scene generator | all three meshes |

---

## 4. Definitions (exact; every metric comes from these)

Per view v with frustum F and ID-buffer resolution R × R:

- **ID buffer** `id(p)`: index of the nearest triangle whose surface covers pixel center p (z-test, no back-face culling, because the bunny has no normals and its winding is not trusted). Ties at equal depth go to the smaller triangle index. `covered = {p : id(p) ≠ none}`.
- **Frustum survivors** T_F: triangles whose AABB intersects F (shared frustum test, the same as the profiler's).
- **Split**: triangle t ∈ M⁺ iff `h(c_t) ≥ 0` at its centroid c_t (arch §3.2 classification, unchanged). Straddling triangles follow their centroid; drawing M⁺ only drops far-centroid straddlers, and P counts that loss.
- **Front-facing survivors** T_FF ⊆ T_F: triangles with `n_t · (eye − c_t) > 0` after winding repair (R2).
- **Skipped triangles (gating)** `S_ff = |T_FF ∩ M⁻| / |T_FF|`. This counts frustum survivors that are also front-facing, so savings from frustum culling and back-face culling are not claimed. `S_all = |T_F ∩ M⁻| / |T_F|` and the back-facing fraction of M⁻ `|M⁻ ∩ (T_F \ T_FF)| / |M⁻ ∩ T_F|` are reported as context. Below, **S means S_ff** unless stated otherwise.
- **Lossless reference S_lossless** (context, R7): clusters of 64 triangles (built once per mesh by a spatial sort). A cluster counts as skipped iff its screen-space bounds are fully covered and its nearest depth is behind the max ID-buffer depth over that footprint (a Hi-Z test against the full-mesh buffer). This gives S at P = 0.
- **Shaded diff** (context, R9): flat Lambert shading from face normals over the same raster, giving PSNR and the max per-pixel error between the full and M⁺-only images.
- **Pixel loss** `P = |{p ∈ covered : id(p) ∈ M⁻}| / |covered|`. Drawing M⁺ alone with a z-test changes exactly the pixels whose front-most triangle is in M⁻, so P is computed exactly from **one** full-mesh ID buffer. Stage 3 Item 4 proves this equality by rendering M⁺ separately.
- **Strict P** uses tolerance 0 (any ID or depth difference is a loss).
- **Visibility objective** (paste's loss, context only): `A_v` = area of triangles with ≥ 1 ID pixel, `A_o` = area of the remaining frustum survivors. `J = [Σ_{t∈A_v} a_t·[t∈M⁺] + Σ_{t∈A_o} a_t·[t∈M⁻]] / A_total`. Optional pixel weight `w_t = pixels(t)` reported as `J_px`.
- **Regularisers** (reported): `R_balance = (area(M⁺)/A_total − 0.5)²`, `R_cut = area of triangles the plane intersects / A_total`.

**Stage A monotonicity (used by the exact oracle).** With n = −forward fixed, raising d moves triangles from M⁻ to M⁺ only (nested sets). So S(d) and P(d) are both non-increasing step functions whose steps sit at the sorted centroid depths. The constrained oracle is therefore exact and O(N log N): `d*(B) = min{d : P(d) ≤ B}`, which maximises S under pixel budget B.

**Stage B oracle** (only if Stage A passes): `IcosphereNormals(1)` (21 normals) ∪ {−forward}, restricted to normals with `n·(−forward) > 0` so "near" stays meaningful, each with the exact 1-D constrained search along that normal (monotonicity holds per fixed normal). It reports the best (n, d) and the angle to forward (`NormalAngleDiagnostics`).

---

## 5. Staged implementation

### Stage 0: Gate freeze (before any full run)

**Phase map (R10). Each phase ends at a stop point and needs owner approval to continue.**

| Phase | Builds | Ends with | Continue only if |
|---|---|---|---|
| **I: G1 probe** | Stage 1 Items 1–3 + `MeshWindingCheck`; Stage 2 Items 1–3, 4a (tilted-oracle audit), 5 (`audit` mode only); Stage 3 Items 1–5, 11 | G1 report (Stage A, plus tilted when A fails) | G1 PASS for Stage A **or** tilted. **HARD STOP otherwise: exit 4, no Phase II files are created.** |
| **II: model** | Stage 1 Items 4–5; Stage 2 Items 5 (`datagen`), 6, 7, 9; Stage 3 Items 6–8, 10, 12 | G2 verdict | G2 PASS |
| **III: net time** | Stage 2 Item 8 (bench + cluster buckets) | G3 verdict | — |

- **Stage 0, Item 1:** Write `playground/19_.../configs/gate.yaml` and the README gate section with the values below, marked **proposed**.
- **Stage 0, Item 2: B-sensitivity smoke (R1)**, after Phase I code exists and before sign-off. Oracle S_ff, P and S_lossless for B ∈ {0.1, 0.25, 0.5, 1.0} % on **256 views from a separate pose seed** (`--seed 9001`, never reused by the full run), bunny + dragon. Report the S*-versus-B curve. The owner then confirms or edits B, after which the gate is **frozen**. This is the only look at data before the freeze, and its pose set is disjoint from the gated set.

| Gate | Criterion (held-out poses, per required mesh, pooled over seeds) | Proposed value |
|---|---|---|
| **G1** pre-training headroom | the **oracle** cut at budget B meets G2-1 and G2-2 on **bunny and dragon** (both required, D7); otherwise run the tilted-oracle audit (Stage 2 Item 4a); if that also fails → NOTHING TO LEARN, exit 4 | B = 0.25 % (confirmed after Stage 0 Item 2) |
| **G2-1** pixel loss | median P ≤ B, p95 P ≤ cap95, **p99 P ≤ cap99** (max reported) | B, 2 %, 5 % |
| **G2-2** skipped triangles | median **S_ff** ≥ floor | 15 % |
| **G2-3** beats baselines at equal P | median S_model ≥ max over non-oracle baselines **including kNN (k = 1, k = 8 IDW)**, each held to P ≤ B, **and** ≥ 0.8 × median S_oracle | 0.8 |
| **G2-4** temporal stability (R6) | on 4 held-out ring trajectories (1° steps): p95 \|Δt\| per step ≤ 0.05, and ring P meets G2-1 | 0.05 |
| **G3** net time | on the **single pre-registered primary workload** (Stage 2 Item 8), (b) − (c) > 0 with a 95 % CI excluding 0, where (b) = full draw, front-to-back sorted, early-Z, **back-face culled** | CI > 0 |

The verdict reports **which** criterion failed (loose P means bad loss weighting, low S means a weak use case, losing to baselines means the model adds nothing, losing to kNN specifically means "lookup sufficient, ONNX unnecessary", negative G3 means the cost outweighs the savings). A win only against an unsorted, no-early-Z or no-back-face-cull pipeline counts as FAIL. Secondary workloads are reported but cannot rescue a primary-workload G3 FAIL.

### Stage 1: Header contracts

- **Stage 1, Item 1: `VisibilityIdBuffer.hpp`** (`nosp::spatial`)
  ```cpp
  struct IdBufferConfig { std::uint32_t resolution = 512; };          // chosen by Stage 3 Item 3 sweep
  struct IdBufferView { std::span<std::uint32_t> ids;                   // R*R, kNoTriangle = 0xFFFFFFFF
                        std::span<float> depth; std::uint32_t resolution = 0; };
  inline constexpr std::uint32_t kNoTriangle = 0xFFFFFFFFu;
  class VisibilityIdBuffer {
  public:
      [[nodiscard]] static std::size_t RequiredPixels(const IdBufferConfig&) noexcept;
      // Zero-alloc; returns false (buffers cleared) on an unrecoverable frame or short spans.
      [[nodiscard]] static bool Render(std::span<const Triangle> tris, const Frustum& f,
                                       const IdBufferConfig& cfg, IdBufferView out) noexcept;
      // Optional subset mask (render-M⁺-only check, Stage 3 Item 4).
      [[nodiscard]] static bool Render(std::span<const Triangle> tris, std::span<const std::uint8_t> include,
                                       const Frustum& f, const IdBufferConfig& cfg, IdBufferView out) noexcept;
  };
  ```
  Pixel-center sampling, edge functions in double, top-left fill rule, depth = view-space z (perspective-correct), tie → smaller id. The frame comes from `ViewpointMetricProfiler::RecoverViewFrame`.

- **Stage 1, Item 2: `NearFarSplitScore.hpp`**
  ```cpp
  struct TriangleViewStats { float centroidDepth; float area; std::uint32_t pixels; bool frustumSurvivor; };
  struct NearFarScore { float skipped /*S*/, pixelLoss /*P*/, visObjective /*J*/, visObjectivePx,
                        balancePenalty, cutAreaFraction; std::uint32_t nearTris, farTris; bool degenerate; };
  class NearFarSplitScore {
  public:
      // One pass over the ID buffer -> per-triangle stats (caller-owned span, size = tris.size()).
      static void Gather(std::span<const Triangle>, const IdBufferView&, const Frustum&,
                         const SplitPlane& depthAxis, std::span<TriangleViewStats> out) noexcept;
      [[nodiscard]] static NearFarScore Evaluate(std::span<const Triangle>, std::span<const TriangleViewStats>,
                                                 const SplitPlane& plane) noexcept;
  };
  ```
- **Stage 1, Item 3: `OcclusionSplitOracle.hpp`**
  ```cpp
  struct NearFarCurve { std::array<float, 64> tStation; std::array<float, 64> S, P, J; };  // ViewDepthSlide stations
  struct OracleCut { SplitPlane plane; float tNorm; NearFarScore score; bool feasible; };    // feasible: P <= B reachable with S > 0
  class OcclusionSplitOracle {
  public:
      [[nodiscard]] static OracleCut ExactDepthCut(std::span<const TriangleViewStats>, const CameraBasis&,
                                                   float pixelBudget, std::span<std::uint32_t> sortScratch) noexcept;
      static void Curve(std::span<const TriangleViewStats>, const CameraBasis&, NearFarCurve& out) noexcept;
      [[nodiscard]] static OracleCut ExactTiltedCut(/* Stage B */ std::span<const Triangle>, std::span<const TriangleViewStats>,
                                                    std::span<const Vector3> normals, float pixelBudget,
                                                    std::span<std::uint32_t> sortScratch) noexcept;
  };
  ```
  `tNorm` uses the existing `CameraToFar` normalisation (0 = camera, 1 = far side of the mesh's projected extent), so idea 02's station layout and viewers can render these curves.
- **Stage 1, Item 4: dataset `.nospocc` v1** (`OcclusionSplitDatasetFile.hpp` + `tools/training/occ_split_dataset.py` mirror): header magic `NOSPOCC1`, provenance v3 block (`dataset_kind = occ_split`, `pose_quat_convention`, mesh SHA-256, resolution R, budget B, seed), per-view record `{pose[7], tStar, S*, P*, J*, curve S/P/J[64], feasible}`, CRC32 trailer. Fixed record size, so the C++ and Python readers can be tested against each other byte for byte.
- **Stage 1, Item 3b: `MeshWindingCheck.hpp`** (`nosp::spatial`, Phase I): an edge-adjacency consistency check (each manifold edge used once in each direction), BFS orientation repair, and an outward test by the sign of the enclosed volume. It returns `{consistent, flippedCount, nonManifoldEdges, boundaryEdges, outward}`. Meshes with boundary or non-manifold edges are flagged. For them `S_ff` uses the repaired orientation, and the flag goes into the report. The repaired mesh is cached in memory only; source assets are never rewritten.
- **Stage 1, Item 5: ONNX contract** `nosp_occ_split.onnx`: input `pose [N,7]` float32 with a **dynamic batch N** (R3; N = 1 for single-camera use, N = instances for an instanced field), roll canonicalised by the encoder (D6), output `t_norm [N,1]` (sigmoid, Stage A). Stage B adds `normal_cam [1,3]` (unit, camera space, constrained to the forward hemisphere). Metadata keys follow `OnnxMetadata.hpp`. The Model 1/2/3 contracts are untouched.

### Stage 2: Core algorithm

- **Stage 2, Item 1:** `VisibilityIdBuffer::Render`: project, clip against near (triangles crossing near are clipped in view space and up to 2 outputs are rasterised from a fixed 8-vertex scratch), then bounding-box raster with edge functions. Memory: `ids` and `depth` from the caller, nothing else.
- **Stage 2, Item 2:** `NearFarSplitScore::Gather` + `Evaluate` in one O(R² + N) pass. P counts pixels via `pixels[t]` for t ∈ M⁻, so evaluating a new plane is O(N) with no re-raster.
- **Stage 2, Item 3:** Stage A exact oracle: sort the frustum survivors by centroid depth (caller-owned index scratch, `std::sort` on spans with no allocation), compute prefix sums of pixels and counts, and binary-search the smallest d with P ≤ B. `Curve` samples the same prefix sums at the 64 stations.
- **Stage 2, Item 4a: tilted-oracle audit (Phase I, R5, no model):** runs automatically when Stage A's G1 fails, and as context when it passes. Same views, same B, the per-normal exact search over the allowed normals. It reports the oracle tilt gain `S*_tilted − S*_depth` and its own G1 result. If the tilted oracle passes G1, Phase II trains Stage B directly.
- **Stage 2, Item 4b (Stage B training):** after a Stage A G2 PASS, or after Item 4a passes G1. Report the best plane, its angle to forward, and `R_cut`.
- **Stage 2, Item 5:** CLI `nosp_occ_split`, with modes `audit` (G1: oracle S/P per view, per mesh), `datagen` (writes `.nospocc`), `curve` (CSV for one view) and `--smoke`. Poses come from the existing Fibonacci + repulsion sampler. Default 2,048 views per mesh at R = the Stage 3 Item 3 choice. **Run length is measured in smoke and announced before full.**
- **Stage 2, Item 6:** `train_occ_split.py` (reuses the Model 1 ResMLP block: 4 layers, 128 hidden, GELU). Loss, differentiable through linear interpolation of the stored per-view curves at the predicted t:
  `L = (1 − S(t̂)) + λ_P · relu(P(t̂) − B)/B + λ_J · (1 − J(t̂)) + λ_sup · |t̂ − t*|`, with `λ_P` large (holes are visible) and `λ_J` default 0 (J is context).
  Splits: `cap_holdout` plus a second region holdout (an azimuth wedge of 60°). 3 seeds. The config lives in `configs/model.yaml`.
- **Stage 2, Item 7:** export plus `OcclusionSplitPredictor` (`nosp::neural`): `PredictBatch(std::span<const CameraPoseRecord>, std::span<SplitPlane>)` through `OnnxRuntimeBridge` (one batched call per frame, fixed tensors sized for the max batch, zero alloc). Single-pose `Predict` wraps it.
- **Stage 2, Item 7b: cluster depth buckets (R3).** At load, partition the mesh into clusters of 64 triangles. For each of 162 direction bins (icosphere level 2), store the cluster order sorted by centroid depth along that direction (memory: clusters × 162 × 4 B, e.g. 0.3 MB for the dragon and about 4 MB for a 500k-tri mesh). At runtime, M⁺ = a **prefix range** of the nearest bin's order, cut at the first cluster whose depth exceeds d, so it is one draw range with no index rebuild. Binning and cluster granularity add error, which is measured: P and S of the bucketed cut against the exact cut on all held-out views, reported and used for G3 arms (c)/(d).
- **Stage 2, Item 8:** `NearOnlyRenderBench` (Raylib, offscreen FBO, vsync off, back-face culling on in every arm).
  - **Pre-registered primary workload** (written in `gate.yaml` before any timing): the **dragon subdivided by deterministic midpoint subdivision to ≥ 500k triangles** (vertex-heavy, real geometry, made reproducibly from the in-repo asset) on 4 held-out ring trajectories. Alternative if the owner approves a download plus licence check: the full-resolution Stanford dragon or bunny scan.
  - Secondary workloads (reported, cannot rescue a primary FAIL): bunny alone, a 16×16 instanced bunny field with batched inference (N = 256), and stacked plates.
  - Arms: (a) full, unsorted; (b) **full, cluster-sorted front-to-back, early-Z, back-face culled (G3 baseline)**; (c) model M⁺ via cluster buckets, including batched inference + range lookup time; (d) oracle M⁺ via buckets (upper bound).
  - Reports GPU time (timer query) and CPU time, the median of ≥ 30 trials, and a bootstrap 95 % CI. **AC power required and recorded.**
- **Stage 2, Item 9:** Playground flow `run_flow.py` as a `Pipeline` declaration with stages `01_dataset` (datagen), `02_audit` (G1, exit 4 on FAIL), `03_train`, `04_export`, `05_eval` (G2 from **deployed-ONNX** predictions replayed through the C++ scorer), `06_bench` (G3) and `07_summary`. Baselines in `05_eval`, each held to P ≤ B on the same views: **kNN lookup** of training t* by (view direction, distance), k = 1 and k = 8 inverse-distance-weighted (R4); the best **constant** t over training views; the best **world-axis** depth cut (axis plane facing the camera's dominant axis, constrained search); the **PCA** axis most aligned with forward (constrained search); previous-pose reuse on ring trajectories; and the **oracle** (upper bound).

### Stage 3: Verification, parity and benchmarking

- **Stage 3, Item 1:** `tests/spatial/test_visibility_id_buffer.cpp` (CTest `visibility_id_buffer`): 100 % pixel parity with the brute-force double-precision ray cast on 3 meshes × 64 poses × R ∈ {128, 512}, any mismatch fails and is printed; a near-plane-crossing triangle case; tie rule; determinism (byte-identical buffers across repeated runs and thread counts); `NOSP_EXPECT_NO_ALLOC` on `Render`.
- **Stage 3, Item 2:** `tests/spatial/test_near_far_split_score.cpp`: S, P and J on hand-built scenes with known answers (two parallel quads at different depths; a closed box whose back faces are fully hidden); P = 0 when d is behind every triangle; S = 0 when d is beyond every centroid; no allocation.
- **Stage 3, Item 3: resolution sweep (measured, not assumed):** P*, S* and t* for 3 meshes × 256 views at R ∈ {128, 256, 512, 1024}. R is chosen as the smallest value whose median |ΔP*| versus R = 1024 is ≤ 0.05 percentage points. The table goes to `.ignore/benchmark_results/occ_split_resolution_sweep.md`.
- **Stage 3, Item 4: render-near-only equivalence.** For 3 meshes × 64 poses × 5 planes, render M⁺ only with the include mask, diff it against the full buffer, and check that the diff count equals P·|covered| exactly. This proves the single-buffer P formula.
- **Stage 3, Item 5:** `tests/spatial/test_occlusion_split_oracle.cpp`: the exact Stage A oracle equals a brute-force sweep over every distinct centroid depth (all 3 meshes, 64 poses); the monotonicity property holds for S(d) and P(d); `Curve` agrees with `Evaluate` at every station; no allocation.
- **Stage 3, Item 6:** dataset round trip: C++ writer → Python reader → C++ reader byte-identical; CRC; provenance v3 keys present; the preprocessor refuses a mixed `pose_quat_convention`.
- **Stage 3, Item 7:** `tests/neural/test_occlusion_split_predictor.cpp`: ONNX output equals PyTorch within 1e-5 on 1,000 poses; `q` and `−q` give the same plane (D4); `Predict` + classify is zero-alloc; inference latency < 0.1 ms median on AC (perf label, excluded from the correctness run).
- **Stage 3, Item 8:** `tools/training/tests/test_occ_split.py`: curve interpolation gradients by finite differences; the loss is minimal at the oracle t on a synthetic curve (**unit test only; never a gate input, rule 9**).
- **Stage 3, Item 9:** CTest registration (`visibility_id_buffer`, `near_far_split_score`, `occlusion_split_oracle`, `occlusion_split_predictor`, `occ_split_dataset`) and 0 warnings under MSVC `/W4` and GCC `-Wall -Wextra`.
- **Stage 3, Item 10:** flip-region check (owner caveat). Report P separately for held-out views whose oracle t* jumps by > 0.2 between nearest training neighbours, because holes appear first where the best cut flips.
- **Stage 3, Item 11: winding check** (`tests/spatial/test_mesh_winding_check.cpp`, Phase I): a cube with 3 flipped faces is repaired to consistent and outward; an open quad is flagged as boundary; bunny and dragon results (consistent? flipped count, boundary edges) are recorded in the G1 report.
- **Stage 3, Item 12: roll invariance and batching** (in `test_occlusion_split_predictor.cpp`): poses differing only in roll give a bit-identical t (D6); `PredictBatch` with N = 256 equals 256 single calls bit for bit and is zero-alloc.
- **Stage 3, Item 13: bucket fidelity** (Phase III): the bucket order for a direction exactly at a bin centre equals a fresh sort; the P and S deltas of the bucketed cut against the exact cut are reported over all held-out views (no superset guarantee is claimed, because a cluster can straddle d).

---

## 6. Definite acceptance criteria

1. The five CTest suites are green in the full run (`ctest --test-dir build -C Release -LE perf -j8 --output-on-failure`) with 0 `/W4` warnings.
2. ID-buffer parity with the brute-force ray cast is 100 % on 3 meshes × 64 poses at both resolutions, and the render-near-only equivalence is exact.
3. The resolution choice is backed by the Stage 3 Item 3 table.
4. `playground/19_.../run_all.bat` (full) ends with exit **0 or 4** and writes `verdict.json`, **never 3**. Every gate number traces to C++ counters or deployed-ONNX predictions. The verdict names the failing criterion when exit = 4.
5. The G3 report records AC power (`BatteryStatus = 2`), trial count, CI and all four arms.
6. Stage B training starts only after a Stage A G2 PASS or a tilted-oracle G1 PASS. Otherwise it is closed as "not reached" with the evidence. The tilted-oracle audit result is always in the G1 report.
7. Context rows are present in the summary: J against the oracle and baselines; C/C_SAH of the cut versus SAH next to the known 5–12 % §1.3 regression; S_all and the back-facing fraction of M⁻; S_lossless; shaded PSNR and max error; the winding report.
8. Phase I ends with a written G1 report and an owner go/no-go before any Phase II file exists.

---

## 7. Risks and caveats

- **A single plane has a ceiling on concave shapes.** Visible and occluded surface interleave in depth (bunny ears versus body). G1 measures this ceiling first, so the idea can fail cheaply before training.
- **Early-Z already removes most hidden shading.** M⁺-only mostly saves vertex and setup work, so G3 compares against the sorted, early-Z, back-face-culled arm (b), not arm (a), and the primary workload is vertex-heavy (≥ 500k tris). The bunny alone (4,968 tris) is too small to time and is secondary only.
- **Frustum and back-face double counting** are avoided by gating on S_ff (D5).
- **B = 0.25 % may be too tight** (a handful of visible triangles on the bunny at R = 512, with rim triangles at mid-depth). Stage 0 Item 2 measures the S*-versus-B curve on a disjoint pose seed before the freeze. A G1 FAIL found in Phase I costs only the Phase I files.
- **Lossless competitors** (meshlet/cluster culling with Hi-Z) skip occluded triangles at P = 0. S_lossless is reported next to S_model, and the verdict states plainly whether the plane wins on anything (cost per frame, simplicity) or loses outright.
- **Pose-only per-mesh model may be beaten by a lookup.** kNN is in G2-3; "lookup sufficient" is a recorded outcome, not hidden.
- **Subdivided dragon is not a new shape.** It increases the vertex load without adding occlusion structure, so its S and P match the dragon's. It tests G3 only, never G1/G2.
- **Pose-only means one model per mesh.** The result is a feasibility claim, not a product claim, and the README says so.
- **Straddling triangles** follow their centroid. `R_cut` is reported so a plane that slices many triangles is visible in the summary.
- **Long runs:** datagen at 3 meshes × 2,048 views × R = 512 is expected to take minutes. Smoke measures it first and the owner approves the full run.

## 8. Follow-ups (not in scope)
- Recursive peeling of M⁻ (ordered depth layers) if G2 passes.
- Point-cloud-conditioned model for cross-mesh use (idea-17 style, D2).
- Sharing the near-only cutoff evaluator with `gaussian-splat-view-culling` (idea 18) once both exist.
