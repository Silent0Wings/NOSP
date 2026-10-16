# Plan: SVM curved occlusion split (curved front/occluded surface → partition pruning → occluder selection → baked envelopes)

| Field | Value |
|---|---|
| Feature Name | `svm-curved-occlusion-split` |
| Plan Status | 🟠 Paused — partially implemented (2026-10-11; code + unit tests for U1–U4 landed, no gate run at full scale). **2026-10-16:** playground flow stages 06–10 wired (verdict = G2c only; U2–U4 as context), envelope fidelity on S_ff in cluster units, `nosp_svm_surface` CMake dependency explicit, U4 CTest built; full build 817/817 with 0 warnings, all 12 idea 27 CTests green; still **not run** (owner: concurrent sessions, no CPU for collection) — next step `svm-idea27-full-run` in `todo.md`. Findings, bugs and open decisions: [`session_2026-10-11_svm_curved_occlusion_split_findings.md`](session_2026-10-11_svm_curved_occlusion_split_findings.md) |
| Playground | `playground/27_svm_curved_occlusion_split/` (next free number: 26 is claimed by `path-segment-swap-scheduler`; see §3 note on the idea-19 folder collision) |
| Domain backlogs | `todo_spatial_splitting.md` (field, clusters, pruned query, Hi-Z, envelopes), `todo_models_ml.md` (SVM trainer + ONNX), mirrored in `todo.md` Phase 5 |
| Sibling plan (hard dependency on its Phase I code only) | [`plan_occlusion_aware_near_far_split.md`](plan_occlusion_aware_near_far_split.md) (idea "19": planar near/far cut) |
| Target Files (new, C++) | `include/nosp/spatial/TriangleClusterSet.hpp`, `src/spatial/TriangleClusterSet.cpp`, `include/nosp/spatial/VisibilityLabelFile.hpp`, `src/spatial/VisibilityLabelFile.cpp`, `include/nosp/spatial/ConditionalSurfaceField.hpp`, `src/spatial/ConditionalSurfaceField.cpp`, `include/nosp/spatial/SurfacePrunedQuery.hpp`, `src/spatial/SurfacePrunedQuery.cpp`, `include/nosp/spatial/CpuHiZ.hpp`, `src/spatial/CpuHiZ.cpp`, `include/nosp/spatial/OccluderSelection.hpp`, `src/spatial/OccluderSelection.cpp`, `include/nosp/spatial/DirectionalVisibilityEnvelope.hpp`, `src/spatial/DirectionalVisibilityEnvelope.cpp`, `include/nosp/neural/SurfaceCoefficientPredictor.hpp`, `src/neural/SurfaceCoefficientPredictor.cpp`, `src/tools/SvmSurfaceMain.cpp` (`nosp_svm_surface`), `src/benchmark/SurfaceCullRenderBench.cpp` |
| Target Files (new, Python) | `tools/training/svm_surface_dataset.py`, `tools/training/train_svm_surface.py`, `tools/training/export_svm_surface_onnx.py`, `tools/training/tests/test_svm_surface.py` |
| Target Files (new, tests) | `tests/spatial/test_triangle_cluster_set.cpp`, `tests/spatial/test_conditional_surface_field.cpp`, `tests/spatial/test_surface_pruned_query.cpp`, `tests/spatial/test_cpu_hiz.cpp`, `tests/spatial/test_occluder_selection.cpp`, `tests/spatial/test_directional_visibility_envelope.cpp`, `tests/neural/test_surface_coefficient_predictor.cpp` |
| Target Files (new, playground) | `playground/27_svm_curved_occlusion_split/{run_all.bat, README.md, scripts/run_flow.py, configs/gate.yaml, configs/field.yaml}` |
| Target Files (edited) | `CMakeLists.txt` (targets + CTest), `include/nosp/spatial/DatasetProvenance.hpp` + `tools/training/nosp_schema.py` (new dataset kind `vis_labels` only; v3 key set unchanged), `include/nosp/spatial/OcclusionSplitOracle.hpp` (idea 19, add the `ExactKeyCut` overload of §4.4 if idea 19 has not already exposed it) |
| Architectural References | `architectural_solution.md` §1 item 2 ("occlusion, overdraw" are named view metrics), §3.1 (7-D pose; cost extraction per view), §3.2 (centroid classification rule), §3.3 (pose → split interface, ONNX), §3.4 (`BruteForceIndex` oracle, shared frustum test); `design_intent.md` §1.2 (fair compare, per-view measured GT, non-unique optima), §1.3 (view-aligned **planar** root retired on traversal cost; "front-to-back ordering, early-Z" left unmeasured), §3 (bunny); `.agents/AGENTS.md` code standards 1–4; `playground/PLAYGROUND_RULES.md` |

---

## 0. Owner decisions (2026-10-11)

| # | Question | Decision |
|---|---|---|
| D1 | How does the SVM produce the surface for a pose? | **One conditional SVM f(x, p)** over the joint input (surface point x, camera position p), trained on measured visible/occluded labels from all training views. For the live camera, the zero set `{x : f(x,p) = τ}` is the curved surface. Implemented with random Fourier features (RFF) plus a linear hinge, so it exports to ONNX and evaluates in C++. SVMs fitted per view are used only as diagnostics and upper bounds. |
| D2 | Lossy or lossless? | **Lossy with pixel budget B** for ideas 1–2, using the same `S_ff` / `P` definitions and gate shape as idea 19, so curved and planar results are directly comparable. The lossless variant is idea 3. |
| D3 | Relation to `occlusion-aware-near-far-split` | **New feature, shared Phase I.** This plan depends on idea 19's Phase I modules (`VisibilityIdBuffer`, `NearFarSplitScore`, `MeshWindingCheck`, `OcclusionSplitOracle`). It does **not** depend on idea 19's G1 result: the case "plane fails, curve passes" is exactly what this plan exists to detect. |
| D4 | Which query does idea 2 speed up? | **The render culling query** (frustum + occlusion over clusters / BVH nodes). Ray closest-hit traversal is out of scope; `design_intent.md` §1.3 already measured planar view-aligned roots losing 5–12 % there. |

**Ideas, as delivered:**

| ID | Owner text → plan form | Loss | Runtime cost per frame |
|---|---|---|---|
| **U1** (idea 1) | The SVM predicts a curved surface that splits the mesh into front-facing + occluded parts; draw the front part only | ≤ B | O(D) coefficients + one GEMV over clusters |
| **U2** (idea 2) | Use the surface to split the spatial partition: the static cluster BVH prunes whole subtrees on the occluded side | ≤ B (identical set to U1 in conservative mode) | O(D) + visited nodes × 2D |
| **U3** (idea 3, proposed) | **Lossless.** f stops deciding *what is dropped* and only decides *what is drawn first*: f-ranked clusters are pass-1 occluders, and everything else is Hi-Z tested in pass 2. SVM errors cost time, never pixels. | **0** | U1 + Hi-Z build + pass-2 tests |
| **U4** (idea 4, proposed) | **Bake the field into the hierarchy.** Each BVH node stores a spherical-harmonic upper envelope of its max f over view direction. Traversal prunes top-down with 16 MACs per node and needs no SVM or ONNX at runtime. Serves U2 (lossy prune) and U3 (occluder ranking) | ≤ B or 0 | visited nodes × 16 |

Why U3 and U4 follow from U1 and U2:
- U1's open risk is that early-Z, back-face culling and lossless cluster + Hi-Z culling already save most of what a lossy cut would. U3 answers that directly: instead of competing with Hi-Z, the SVM *feeds* it. It is only useful where the standard source of occluders (the previous frame's visible set) is missing: camera cuts, the first frame, fast motion, and many independent views.
- U2's open risk is that a Lipschitz bound in x is loose high in the tree, so the hierarchy prunes little and U2 degenerates to U1's flat GEMV. U4 replaces that analytic bound with a measured, baked per-node envelope over view direction, which makes high-level pruning cheap and tight. It also removes the per-frame SVM evaluation entirely.

---

## 1. Problem statement and scope

**Problem.** For a mesh M and a camera at p, split the triangles into a *front* group (what the camera sees) and an *occluded* group (what M hides from itself). The split should **minimise the occluded geometry that is still drawn** and **maximise the visible, camera-facing area kept in the front group**. A plane (idea 19) cannot follow a concave silhouette: the bunny's ears and body interleave in depth, so any depth plane either cuts visible ear triangles or keeps occluded body triangles. A curved surface can follow the visibility boundary. The question is whether a *smooth, low-complexity, pose-conditioned* curved surface captures enough of that boundary to beat (a) the best plane, (b) a lookup of stored visible sets, and (c) lossless culling, at a runtime cost smaller than the raster time it saves.

**Performance goals** (precise values are frozen in Stage 0):
- U1: on held-out poses, the deployed field skips ≥ 15 % of front-facing frustum survivors (`S_ff`, median) at median pixel loss P ≤ B, **and** beats the planar per-view oracle at equal P.
- U2: the pruned BVH query returns exactly U1's cluster set (conservative mode), with a lower CPU query time than flat evaluation on the primary workload.
- U3: on cold-start and camera-cut workloads, the drawn-cluster efficiency is ≥ 5 pp better than the depth-sort and planar occluder heuristics, with 0 pixel loss (exact).
- U4: query cost ≤ 0.25× U2 and decisions within 0.5 pp (P and S) of the field it was baked from.
- Every phase: net frame time is measured against a back-face-culled, front-to-back-sorted, early-Z baseline (the idea-19 G3 arm (b)).

**Non-goals.**
- No cross-mesh generalisation. As in idea 19 D2, there is one field per mesh, so the result is a feasibility claim.
- No ray closest-hit traversal claim (D4); C/C_SAH is not reported.
- No change to the axis / view-depth / camera-frame / free-oriented / PCA families, their datasets or CRC pins, or to idea 19's own gates.
- No GPU-side label generation; labels come from the headless CPU ID buffer.
- No mesh clipping along the surface. Classification stays at the triangle or cluster centroid (arch §3.2).

---

## 2. Golden rules

1. **One module per file.** Namespaces: `nosp::spatial` (clusters, labels, field, pruned query, CPU Hi-Z, occluder selection, envelopes), `nosp::neural` (coefficient predictor), `nosp::benchmark` (timing).
2. **Zero allocation** in `ConditionalSurfaceField::Coefficients`, `ConditionalSurfaceField::EvaluateClusters`, `SurfacePrunedQuery::Query`, `CpuHiZ::Build/Test`, `OccluderSelection::Select`, `DirectionalVisibilityEnvelope::Query` and `SurfaceCoefficientPredictor::Predict`. All scratch is caller-owned `std::span`, sized at load, and checked with `NOSP_EXPECT_NO_ALLOC` (`tests/NoAllocTestHarness.hpp`).
3. **Oracle validation.**
   - The frustum part of every culling query matches `BruteForceIndex` exactly; the surface part is an extra filter on top of it.
   - U2 conservative mode returns the identical set to U1's flat evaluation.
   - U3 output is pixel-identical to the full render, by the ID-buffer diff.
   - Labels inherit idea 19's 100 % ID-buffer / ray-cast parity.
4. **RAII** for Raylib resources in the bench (`Mesh`, `Model`, `Shader`, FBO) and for the ONNX session (existing `OnnxRuntimeBridge`).
5. **No fake data (playground rule 9).** Every gate number traces to C++ counters on real meshes, or to the deployed field's own outputs replayed through the C++ scorer, never to PyTorch-side numbers.
6. **Gates frozen before the first full run** (Stage 0). Thresholds never move after a result is seen.
7. **Timing only on AC power** (`BatteryStatus == 2` recorded). **Runs longer than about 1 min need owner approval**, and the length measured in smoke is announced first.
8. **Phased with hard stops** (§5). No file of a later phase is created before the earlier phase's gate PASS and the owner's go. The one exception is U3, whose prerequisite is the field's ranking quality, not U1's lossy gate.

---

## 3. Baseline state (audited 2026-10-11)

| Exists / planned | Where | Use here |
|---|---|---|
| **Planned, not built:** `VisibilityIdBuffer`, `NearFarSplitScore`, `MeshWindingCheck`, `OcclusionSplitOracle` (idea 19 Phase I) | `plan_occlusion_aware_near_far_split.md` Stage 1 Items 1–3b; grep 2026-10-11: no such files in `include/` or `src/` | **Hard prerequisite (U0).** Labels, `S_ff`, P, J, the exact monotone cut search, and winding repair. |
| `SplitPlane` sign convention `n = −viewForward`, h ≥ 0 = near | `include/nosp/spatial/MeshSplitter.hpp:24` | the planar comparison row |
| `CameraBasis` / `ComputeCameraBasis`, `ViewDepthFamily::CameraToFar` | `include/nosp/spatial/SplitFamily.hpp` | normalised depth η for the linear term |
| `IcosphereNormals(level)` | `SplitFamily.hpp` | **Not used by U4:** it returns forward-hemisphere normals only. U4 uses the full-sphere `IcosphereDirections(level)` (`DirectionalVisibilityEnvelope.hpp`, §4.8). The repo now has three icosphere generators (findings F9). |
| `FlatBVH`, `BvhNode` (32 B, preorder), `BinnedSAHSplitter`, `SplitConstrainedBuilder` | `TraversalKernel.hpp`, `BinnedSAHSplitter.hpp` | static BVH **over clusters** for U2/U4 (built once at load) |
| `MeshChunkLayout` (K³ centroid chunks, tight boxes) | `MeshChunkLayout.hpp` | Not reused: its chunks are too coarse (≤ 64 cells). The 64-triangle clusters are a new module, shared with idea 19 Item 7b. |
| `OnnxRuntimeBridge` zero-alloc binding cache | `src/neural/OnnxRuntimeBridge.cpp` | `SurfaceCoefficientPredictor` |
| Provenance v3 + Python mirror | `DatasetProvenance.hpp`, `tools/training/nosp_schema.py` | new kind `vis_labels` |
| Fibonacci + repulsion sampler, `cap_holdout` split | camera rig, `tools/training/dataset_preprocessor.py:354` | poses + region holdout |
| Meshes | `external/3d/bunny.obj.txt` (4,968 tris); `dragon_res4` (11,102), `dragon_res3` (47,794), `dragon_res2` (202,520), `dragon_res1` (**871,414, real scan**) per `external/3d/DRAGON.md` | bunny + dragon_res4 for labels and gates; **dragon_res1 is the pre-registered G3 primary workload** (real geometry, so no midpoint subdivision is needed) |
| Python deps | `tools/training/requirements.lock`: torch, numpy, onnx, onnxruntime; **no scikit-learn** | The SVM is RFF + linear hinge in PyTorch, which avoids a new dependency and exports as MatMul/Cos/MatMul. |

**Note for the owner (found during the audit, not changed by this plan):** idea 19 claims `playground/19_occlusion_aware_near_far_split/`, but `playground/19_axis_split_model1_hdc_lowfreq/` already exists. Idea 19 needs a new number at execute time. Its "dragon subdivided to ≥ 500k tris" G3 workload could also use the real `dragon_res1` instead. Both points are flagged on idea 19's backlog entry.

---

## 4. Definitions (exact)

### 4.1 Inherited from idea 19 (unchanged, cited)
`id(p)`, `covered`, frustum survivors `T_F`, front-facing survivors `T_FF` (after winding repair), `pixels(t)`, `S_ff`, `S_all`, P (exact from one full-mesh ID buffer), strict P, J, `R_cut` and `S_lossless`: `plan_occlusion_aware_near_far_split.md` §4. **S means S_ff** throughout.

### 4.2 Units, labels, normalisation
- **Unit** u: a triangle (U1 analysis) or a **cluster** of 64 triangles (U1 deployable, U2–U4). For a cluster, `pixels(u) = Σ pixels(t)`, and u ∈ T_FF if any member is.
- **Label** (per view v): among u ∈ T_FF, `y_u = +1` if `pixels(u) > 0` (visible) and `−1` otherwise (occluded). Back-facing and out-of-frustum units are **not training samples**; their fate is already decided by culling, so they cannot inflate S (idea 19 D5).
- **Normalised inputs:** `x̃ = (x − c)/R_b` (c, R_b = mesh bounding-sphere centre and radius); `ω = (p − c)/‖p − c‖`; `ρ = log(‖p − c‖/R_b)`; nearness `η(x̃, ω) = x̃·ω` (larger = closer to the camera).
- **Orientation invariance:** whether a point is occluded from an eye at p depends only on p, not on camera rotation. So the field takes position only. Roll, FOV and quaternion sign play no part in f; frustum membership is handled separately by the shared frustum test. The 7-D pose contract is kept at the ONNX boundary (§4.5) and q is ignored inside.

### 4.3 The conditional surface field (U1)
```
f(x̃, p) = a·η(x̃, ω) + b₀ + Σ_{k=1..D} w_k · cos(g_kᵀ x̃ + h_kᵀ ω + s_k ρ + φ_k)
          g_k ~ N(0, σ_x⁻² I₃),  h_k ~ N(0, σ_ω⁻² I₃),  s_k ~ N(0, σ_ρ⁻²),  φ_k ~ U[0, 2π)   (fixed seed)
front(u, p, τ) ⇔ f(x̃_u, p) ≥ τ          M⁺_f(τ) = {u : front},  M⁻_f(τ) = rest
```
- The RFF sum approximates a kernel SVM with an anisotropic Gaussian kernel on (x̃, ω, ρ) (Rahimi & Recht 2007). D, σ_x, σ_ω and σ_ρ are the **complexity knobs**. σ_x has a frozen **floor** (proposed σ_x ≥ 0.15) so the surface stays a smooth surface rather than a per-triangle memoriser.
- **Planar nesting:** w = 0 gives `front ⇔ η ≥ (τ − b₀)/a`, which is exactly idea 19's Stage A depth cut. The curved family contains the planar one, so a curved result below the planar oracle is a *fitting* failure and is reported as such.
- **Training objective** (weighted soft-margin hinge, L2): `min ½‖w‖² + ½a² + C Σ_i c_i · max(0, 1 − y_i f(z_i))`, with `c_i = max(1, pixels(u_i)/mean_pixels)` for y = +1 (missing a large visible unit costs more pixels) and `c_i = κ` for y = −1. The hinge is a surrogate; the budget is enforced by τ (§4.4).
- **Exact per-frame factorisation** (what makes it cheap):
  `A_jk = g_kᵀ x̃_j` is static per unit j. With `u_k(p) = h_kᵀω + s_kρ + φ_k`,
  `cos(A_jk + u_k) = cos A_jk cos u_k − sin A_jk sin u_k`, so
  `f_j(p) = a·η_j + b₀ + Cos_j·α(p) − Sin_j·β(p)`, with `α_k = w_k cos u_k`, `β_k = w_k sin u_k`.
  The **surface coefficients** `θ(p) = [a, b₀, α(p), β(p)] ∈ ℝ^{2D+2}` are computed once per frame (2D trig calls). Evaluating every unit is then one GEMV against the static `[Cos | Sin]` matrix (N_units × 2D, float32). This is the "pose → curved plane" interface: the model emits θ(p), and the renderer applies it.

### 4.4 Thresholds, oracles, ceilings
- **Monotone key cut.** For any per-unit scalar key k_u, the sets `{u : k_u ≥ τ}` are nested in τ, so S(τ) and P(τ) are monotone step functions. `ExactKeyCut(keys, pixels, ff, B)` returns `τ*(B) = max{τ : P(τ) ≤ B}` in O(N log N) using idea 19's prefix-sum search with key k instead of depth. Idea 19's depth cut is `k = η`.
- **Rows reported per view** (all at budget B, on the same views):

| Row | Key / rule | Role |
|---|---|---|
| `S_plane*` | η, per-view τ* | idea 19 Stage A oracle (planar upper bound) |
| `S_tilt*` | idea 19 tilted audit | planar-tilted upper bound (when available) |
| `S_curve_view` | f fitted on **this view only** (ω, ρ fixed), per-view τ* | best curved surface *of the frozen complexity* that the fitting finds; a lower bound on that class's optimum |
| `S_cond_train*` | conditional f evaluated on its training views, per-view τ* | fit capacity of the conditional model |
| `S_cond` | **deployed** conditional f, held-out views, **global τ** from validation | the gated number |
| `S_ceil(B)` | drop all zero-pixel units, then the fewest-pixel visible units until P = B | ceiling of *any* per-unit rule, no surface needed |
| `S_lossless` | idea 19 cluster + Hi-Z (P = 0) | lossless competitor |
| `S_knn` | **visibility lookup**: per-unit majority vote of the stored `y_u` from the k nearest training views by (ω, ρ), k ∈ {1, 8}, vote threshold tuned to P ≤ B on val | the "PVS lookup" baseline the field must beat |

- **Complexity curve** (context): `S_curve_view` and `S_cond` against σ_x ∈ {0.05, 0.1, 0.15, 0.3, 0.6} and D ∈ {64, 128, 256, 512}. It shows where curvature stops paying and where memorisation begins.

### 4.5 ONNX contract `nosp_svm_surface.onnx`
| Tensor | Shape | Notes |
|---|---|---|
| in `pose` | [N,7] f32, dynamic N | `[p, q]` per arch §3.1. Only p is used (§4.2), and q is ignored by construction. |
| out `surface_coeffs` | [N, 2D+2] f32 | θ(p) = [a, b₀, α, β] |

Metadata: mesh SHA-256, D, σ's, RFF seed, the frozen τ, the `vis_labels` dataset CRC (`OnnxMetadata.hpp` keys). The static `[Cos | Sin]` matrix is **not** in the ONNX file. C++ builds it at load from the RFF seed and the mesh, and a test checks it against a Python-written reference.

### 4.6 U2: surface-pruned query (conservative)
- Static BVH over clusters, built once by `BinnedSAHSplitter`. Each node n has a centre `c̃_n` and radius `r_n` (bounding sphere of its box, in x̃ units).
- **Lipschitz bound in x:** `‖∇_x̃ f‖ ≤ L := |a|·1 + Σ_k |w_k|·‖g_k‖` (pose-independent, computed once).
- Per node, after the shared frustum test: `f(c̃_n) + L·r_n < τ` → **prune the subtree** (all of it is occluded-side). `f(c̃_n) − L·r_n ≥ τ` → **accept the subtree** with no further surface tests (frustum tests continue). Otherwise descend. Leaves (clusters) use `f(x̃_j) ≥ τ` exactly as U1.
- Node rows are appended to the static `[Cos | Sin]` matrix (≈ 2 N_c rows in total).
- **Tighter conservative bound (deviation, `BoundKind::NodeDeviation`, `SurfacePrunedQuery.hpp`):** per node n, precompute d_n = max over the centroids j under n of the normalised distance |xn_j − xn_n|, and per feature k, dCos_nk and dSin_nk = max_j |cos A_jk − cos A_nk| and max_j |sin A_jk − sin A_nk|. Then `|f_j − f(c̃_n)| ≤ |a|·d_n + Σ_k (|α_k|·dCos_nk + |β_k|·dSin_nk)`, one extra 2D dot product per node. On the synthetic U2 smoke field it is about 5.3× tighter than the Lipschitz bound and returns the identical set (findings F2). It is **context only**: G-Q still uses the Lipschitz bound above. Whether G-Q gates on `NodeDeviation` is open decision A4 (findings §6), not decided here.
- **Property:** the returned set equals U1's flat set at cluster granularity (the bound is conservative), so P and S are identical and only the cost differs.
- **Split-partition arm U2b (owner's literal reading):** offline, for each of 162 direction bins (icosphere level 2) × the dataset's distance band, partition the clusters by `f(·, p_bin)` at τ into a front set, and store it as a bitset (N_c bits per bin; 162 × 13,616 bits ≈ 276 KB for dragon_res1). At runtime the static BVH is traversed with the bin's front mask (no field evaluation). Binning error is measured as P and S against U1 on the same views.

### 4.7 U3: SVM-ranked two-pass occlusion culling (lossless)
- **Pass 1:** draw the clusters in `O = {j ∈ frustum ∩ front-facing-cone : f_j ≥ τ_occ}`. Build a Hi-Z max-depth pyramid from the resulting depth buffer.
- **Pass 2:** for each remaining frustum cluster, in descending f order, test its screen-space AABB's nearest depth against Hi-Z. Draw it if it is not provably hidden.
- **Exactness:** the Hi-Z test is conservative, so the final image equals the full render (P = 0). This is checked by the ID-buffer diff, not assumed.
- **Counts per frame:** `N1 = |O|`; `W1` = wasted occluders (j ∈ O with pixels(j) = 0); `N2t` = pass-2 tests; `N2d` = pass-2 draws; drawn = N1 + N2d; `V` = |visible clusters|; **efficiency `E = V / drawn` ∈ (0, 1]** (1 = only visible clusters drawn).
- **Occluder sources (arms):** (a) none, i.e. full draw; (b) **temporal**: the previous frame's visible set, the industry two-phase baseline, falling back to (c) on a cut or the first frame; (c) **depth heuristic**: the nearest q % of front-facing clusters by η, with q tuned on val; (d) planar: idea 19 M⁺; (e) **curved: U1 field**; (f) kNN visibility lookup; (g) oracle: the true visible set (upper bound); (h) hybrid (b) ∪ (e).
- **Workloads:** `W_cold` (independent held-out poses, no previous frame), `W_jump` (held-out rings with a 15° jump every 30 frames), `W_ring` (held-out rings at 1° steps, coherent).

### 4.8 U4: directional visibility envelopes (baked)
- For each BVH node n and each direction ω_i of icosphere level 4 (2,562 directions) at the band's distance ρ_b: `g_n(ω_i) = max_{j ∈ clusters(n)} f(x̃_j, p(ω_i, ρ_b))`.
- Fit real spherical harmonics of order ≤ 3 (16 coefficients) by least squares to get `ĝ_n`. Margin `ε_n = max_i (g_n(ω_i) − ĝ_n(ω_i)) ≥ 0`, so `ĝ_n + ε_n ≥ g_n` on every bake direction.
- **Held-out direction check:** the violation rate `ĝ_n + ε_n < g_n` on icosphere level 5 (10,242 directions). It is reported, and gated ≤ 0.1 % of (node, direction) pairs. A violation can only cause a lossy prune, and that loss is counted in P anyway.
- **Runtime:** the SH basis Y(ω) is computed once per frame. At node n: `ĝ_n·Y + ε_n < τ` → prune (lossy, U2 semantics), or, in U3 mode, the value is the occluder-ranking key. There is no field evaluation, no ONNX and no GEMV.
- **Distance:** one envelope per distance band (1 band if the dataset uses one orbit radius; otherwise 3 bands). The error from collapsing the bands is reported.
- **Memory:** nodes × 17 floats, about 1.9 MB for dragon_res1 (≈ 27k nodes).
- **Directions (deviation, findings F9):** the bake grid is the full-sphere `IcosphereDirections(bakeLevel)` (level 4 by default) and the held-out grid is `IcosphereDirections(heldOutLevel)` (level 5), both in `DirectionalVisibilityEnvelope.hpp`. `IcosphereNormals` is not used because it covers only a hemisphere (§3).
- **Classic competitor:** meshlet **normal-cone** culling (lossless back-facing cluster rejection). U4 must report how much more it culls than cone culling, at P ≤ B (lossy) or as better occluder ranking (lossless).
  - **Corrected formula (deviation, findings F8):** the textbook sphere-corrected test `axis·(c − eye) ≥ cutoff·|c − eye| + r` is not strictly conservative: it can reject a cluster that has a front-facing triangle. The implemented test (`NormalConeBackfacing` in `src/spatial/DirectionalVisibilityEnvelope.cpp`) is `axis·(c − eye) ≥ cutoff·|c − eye| + r·(1 + cutoff)`, with `cutoff = sqrt(1 − minDp²)` (minDp shrunk by 1e-5) and `r` inflated by (1 + 1e-6) + 1e-12. The unit test checks 0 unsafe triangles. A grep on 2026-10-11 found no other normal-cone use in `src/`, `include/` or `tests/`.

---

## 5. Staged implementation

### Phase map (each phase ends at a stop point and needs the owner's go)

| Phase | Builds | Ends with | Continue only if |
|---|---|---|---|
| **U0: shared prerequisites** | idea 19 Phase I modules (built under idea 19's own plan and tests); this plan's Stage 1 Items 1–2 (`TriangleClusterSet`, `VisibilityLabelFile`) | labels for bunny + dragon_res4 | the idea-19 Phase I CTests are green |
| **U1a: curvature headroom (no conditional model)** | Stage 1 Item 3 (field, fit-per-view mode), Stage 2 Items 1–3, Stage 3 Items 1–4 | **G1c** report | G1c PASS → U1b. FAIL → exit 4 for U1/U2/U4-lossy; U3 may still start if G3c-pre passes |
| **U1b: conditional field** | Stage 1 Items 4–5, Stage 2 Items 4–6, Stage 3 Items 5–8 | **G2c** verdict | G2c PASS → U2 |
| **U2: pruned partition query** | Stage 1 Item 6, Stage 2 Items 7–8, Stage 3 Items 9–10 | **G-Q** + **G3c** verdicts | — |
| **U3: lossless occluders** | Stage 1 Items 7–8, Stage 2 Items 9–10, Stage 3 Items 11–12 | **G-U3** verdict | needs **G3c-pre** (field AUC) only |
| **U4: baked envelopes** | Stage 1 Item 9, Stage 2 Items 11–12, Stage 3 Items 13–14 | **G-U4** verdict | needs a G2c PASS **or** a G-U3 PASS |

### Stage 0: Gate freeze (before any full run)

- **Stage 0, Item 1:** Write `configs/gate.yaml` and `configs/field.yaml`, plus the README gate section, marked **proposed**:

| Gate | Criterion (held-out poses, bunny **and** dragon_res4 both required, pooled over 3 seeds) | Proposed |
|---|---|---|
| **G1c** curvature headroom | median over views of `S_curve_view − S_plane*` ≥ Δ_c, **and** `S_curve_view` meets idea 19 G2-1/G2-2 (median P ≤ B, p95 ≤ 2 %, p99 ≤ 5 %, S_ff ≥ 15 %) at the frozen complexity | Δ_c = 10 pp; B from idea 19's frozen value (0.25 % proposed); σ_x = 0.15, D = 256 |
| **G2c-1** loss | deployed `S_cond` with global τ: median P ≤ B, p95 ≤ 2 %, p99 ≤ 5 % | as G1c |
| **G2c-2** skip | median S_ff ≥ floor | 15 % |
| **G2c-3** beats the plane | median `S_cond ≥ S_plane*` (the **planar oracle**, not a planar model) at equal P | — |
| **G2c-4** beats lookup | median `S_cond ≥ max(S_knn,k=1, S_knn,k=8)` at equal P; otherwise the outcome is **"lookup sufficient"** | — |
| **G2c-5** temporal | on 4 held-out ring trajectories (1°): p95 fraction of clusters changing side per step ≤ 2 %, and ring P meets G2c-1 | 2 % |
| **G-Q** query | conservative U2 set == U1 flat set on 100 % of views; median CPU query time (coeffs + traversal) < flat (coeffs + GEMV + frustum) on dragon_res1 | — |
| **G3c** net time | primary workload **dragon_res1 on 4 held-out rings** (pre-registered): `(b) − (d) > 0` with the 95 % bootstrap CI excluding 0, where (b) = full draw, cluster-sorted front-to-back, early-Z, back-face culled, and (d) = U2 M⁺ including θ + query time; also report (c) planar, (e) kNN lookup, (f) oracle | CI > 0 |
| **G3c-pre** ranking | held-out ROC-AUC of f on the `y_u` labels (clusters, T_FF) | ≥ 0.90 |
| **G-U3** lossless | P = 0 on 100 % of frames (exact); on **W_cold and W_jump**: median `E(e) ≥ max(E(c), E(d)) + 5 pp`; on W_ring: `E(h) ≥ E(b) − 1 pp`; GPU time of (e) or (h) < (b) on W_jump with CI excluding 0 | 5 pp, 1 pp |
| **G-U4** baked | held-out direction violation ≤ 0.1 %; P and S within 0.5 pp (median) of the field it was baked from; query time ≤ 0.25× U2 (G-Q mode); ≥ 30 % of pruned clusters pruned at internal nodes; culls more than normal-cone culling at P ≤ B | as stated |

- **Stage 0, Item 2: complexity smoke** (after U1a code exists, before sign-off): `S_curve_view` and `S_plane*` on **256 views from the disjoint seed 9101** for the σ_x × D grid of §4.4, bunny + dragon_res4. The owner confirms or edits σ_x, D and Δ_c, and then the gate is **frozen**. This is the only look at data before the freeze.

The verdict always names the criterion that failed: no curvature headroom, budget violated, beaten by the plane, beaten by lookup, temporal popping, query slower, or net time negative. A win only against an unsorted, no-early-Z or no-back-face-cull baseline counts as FAIL.

### Stage 1: Header contracts

- **Stage 1, Item 1: `TriangleClusterSet.hpp`** (`nosp::spatial`, U0, shared with idea 19 Item 7b)
  ```cpp
  struct ClusterConfig { std::uint32_t trianglesPerCluster = 64; };
  struct Cluster { std::uint32_t firstTri, triCount; BoundingBox box; Vector3 centroid; float radius; };
  class TriangleClusterSet {
  public:
      // Load time only: Morton sort of triangle centroids, contiguous runs of <= 64,
      // tight boxes. Produces a permutation; source triangles are never modified.
      static TriangleClusterSet Build(std::span<const Triangle> tris, const ClusterConfig&);
      [[nodiscard]] std::span<const Cluster> Clusters() const noexcept;
      [[nodiscard]] std::span<const std::uint32_t> TrianglePermutation() const noexcept;
      [[nodiscard]] const FlatBVH& ClusterBvh() const noexcept;   // SAH over cluster boxes, built once
  };
  ```
- **Stage 1, Item 2: `VisibilityLabelFile.hpp`** (`.nospvis` v1 + `tools/training/svm_surface_dataset.py` mirror). The header holds magic `NOSPVIS1`, a provenance v3 block (`dataset_kind = vis_labels`, mesh SHA-256, cluster config, ID-buffer resolution R, seed, view count, `pose_quat_convention`) and a CRC32 trailer. Each per-view record is `{pose[7], unitCount, then per unit: pixels u32, flags u8 (bit0 frustum, bit1 front-facing)}`, written at both triangle and cluster granularity. The record size is fixed per file, and the C++ and Python readers are checked byte for byte.
- **Stage 1, Item 3: `ConditionalSurfaceField.hpp`** (`nosp::spatial`)
  ```cpp
  struct FieldParams {            // loaded from configs/field.yaml + trained weights
      std::uint32_t D = 256; float sigmaX = 0.15f, sigmaOmega = 0.35f, sigmaRho = 0.5f;
      std::uint64_t rffSeed = 0; float a = 0, b0 = 0, tau = 0;
      std::vector<float> w;       // size D (load time)
  };
  struct FieldFrame { Vector3 center; float radius; };               // c, R_b
  class ConditionalSurfaceField {
  public:
      ConditionalSurfaceField(const FieldParams&, const FieldFrame&,
                              std::span<const Vector3> unitPoints);   // builds [Cos|Sin] (load time)
      [[nodiscard]] std::size_t CoeffCount() const noexcept;          // 2D + 2
      // theta(p): 2D trig calls, zero alloc.
      void Coefficients(Vector3 eye, std::span<float> theta) const noexcept;
      // f_j for every unit: one GEMV; zero alloc.
      void EvaluateUnits(std::span<const float> theta, Vector3 eye, std::span<float> fOut) const noexcept;
      [[nodiscard]] float Evaluate(std::span<const float> theta, Vector3 eye, Vector3 x) const noexcept; // single point
      [[nodiscard]] float LipschitzX() const noexcept;                // L of §4.6
  };
  ```
- **Stage 1, Item 4: ONNX contract** `nosp_svm_surface.onnx` per §4.5.
- **Stage 1, Item 5: `SurfaceCoefficientPredictor.hpp`** (`nosp::neural`): `PredictBatch(std::span<const CameraPoseRecord>, std::span<float> thetaOut /* N × (2D+2) */)` through `OnnxRuntimeBridge`, with fixed tensors sized for the maximum batch. A single-pose `Predict` wraps it.
- **Stage 1, Item 6: `SurfacePrunedQuery.hpp`** (`nosp::spatial`, U2) ✅ done 2026-10-11 (header + row-source seam `MakeRowSource(field)`; added `BoundKind::NodeDeviation`, a tighter conservative bound, as context — see Stage 3 Item 10; as built, `SetBoundKind(BoundKind)` selects the bound and `QueryFlat(...)` is the flat reference used by the parity checks)
  ```cpp
  enum class PruneMode : std::uint8_t { Conservative, BinnedMask /* U2b */ };
  // 2026-10-16: U2 and U4 share one stats type, `nosp::spatial::CullQueryStats` (include/nosp/spatial/CullQueryStats.hpp): nodesVisited, nodeEvals, unitEvals, boundEvals, subtreesPruned, subtreesAccepted, unitsPrunedInternal, unitsAcceptedInternal, unitsPrunedLeaf, unitsPrunedAtUnit, unitsOut, stackOverflows, truncated; UnitsResolvedAbove() = unitsPrunedInternal + unitsAcceptedInternal (was clustersResolvedAbove), nodeEvals + unitEvals = the old surfaceEvals / envelopeEvals. PrunedQueryStats and EnvelopeQueryStats were removed.
  class SurfacePrunedQuery {
  public:
      SurfacePrunedQuery(const TriangleClusterSet&, const ConditionalSurfaceField&);
      void Query(const Frustum&, Vector3 eye, std::span<const float> theta, float tau,
                 std::span<std::uint32_t> clustersOut, std::uint32_t& count, CullQueryStats&) const noexcept;
      void QueryMasked(const Frustum&, std::span<const std::uint64_t> frontMask,
                       std::span<std::uint32_t> clustersOut, std::uint32_t& count, CullQueryStats&) const noexcept;
  };
  ```
- **Stage 1, Item 7: `CpuHiZ.hpp`** (`nosp::spatial`, U3): builds a max-depth mip pyramid from a row-major R×R depth span, the view frame and an `HiZGrid` into caller-owned levels (as built: `Build(depth, frame, grid, levels)`), and `[[nodiscard]] bool MayBeVisible(const BoundingBox&, HiZProbe* probe = nullptr) const noexcept` (as built; conservative: projected rect plus nearest depth against the covering level). ✅ done 2026-10-11 (`include/nosp/spatial/CpuHiZ.hpp`; deviation: `Build(depth span, ViewFrame, HiZGrid, levels)` takes the frame once at build, and `MayBeVisible(box)` needs no frame argument; also `MayBeVisibleExact` (level 0) for the oracle arm; CTest `cpu_hiz` 822 checks, 0 failures; evidence .ignore/benchmark_results/svm_curved_occlusion_split/u3_occluders_smoke.md)
- **Stage 1, Item 8: `OccluderSelection.hpp`** (`nosp::spatial`, U3): `enum class OccluderSource { None, Temporal, DepthHeuristic, Planar, Curved, KnnLookup, Oracle, HybridTemporalCurved }`; `Select(source, …, std::span<std::uint32_t> occluders)`; and `RunTwoPass(…) → TwoPassCounts{N1, W1, N2t, N2d, V, E}` on the CPU raster (counts are deterministic; GPU timing is in the bench). ✅ done 2026-10-11 (`include/nosp/spatial/OccluderSelection.hpp`; deviation: clusters are passed as a generic `ClusterView` (clusterOf + boxes) so hand-built scenes can be tested, and `ClusterBoxes(TriangleClusterSet)` adapts the real set; CTest `occluder_selection` 2154 checks, 0 failures)
- ✅ done 2026-10-11 (header + `.nospenv` v1; full-sphere `IcosphereDirections` added because `IcosphereNormals` is a hemisphere; provenance is a flat key=value v3-style block, not the `.nospds` JSON sidecar; evidence `.ignore/benchmark_results/svm_curved_occlusion_split/u4_envelope_smoke.md`) **Stage 1, Item 9: `DirectionalVisibilityEnvelope.hpp`** (`nosp::spatial`, U4): `struct NodeEnvelope { std::array<float,16> sh; float eps; }`; `Bake(const TriangleClusterSet&, const ConditionalSurfaceField&, std::span<const float> distanceBands)` (offline); `ShBasis(Vector3 omega, std::array<float,16>&)`; and `Query(const Frustum&, Vector3 eye, float tau, …)` filling the shared `CullQueryStats` (since 2026-10-16; originally its own `EnvelopeQueryStats`, findings B4, now resolved). On-disk format `.nospenv` v1 (provenance v3 + CRC), keyed to the field's ONNX CRC.

### Stage 2: Core algorithms

- **Stage 2, Item 1: labels** (`nosp_svm_surface labels`). For each pose (Fibonacci + repulsion), render the idea-19 ID buffer, gather `pixels`, frustum and front-facing flags, and write `.nospvis` at both granularities. Default: 2,048 views per mesh, plus 4 held-out rings × 360 steps. **Run length is measured in smoke and announced before full.**
- **Stage 2, Item 2: `ExactKeyCut`** (an overload added to idea 19's `OcclusionSplitOracle`): sort by key (caller scratch), prefix-sum pixels and counts, and binary-search τ*(B). Planar = key η. Ceiling `S_ceil(B)`: sort by pixels ascending.
- **Stage 2, Item 3: U1a audit** (`nosp_svm_surface audit`, G1c). For each view, fit the field in **fit-per-view mode**: ω and ρ are fixed, so only the x part varies (`train_svm_surface.py --per-view`, full-batch L-BFGS on the weighted hinge, deterministic). Replay the fitted weights through the **C++** field (rule 5), then compute `ExactKeyCut` for curve and plane, plus `S_ceil` and `S_lossless`, and write the complexity curve. **Exit 4 on G1c FAIL** with the failing sub-criterion.
- **Stage 2, Item 4: conditional trainer** (`train_svm_surface.py`). Samples are (view, unit) pairs from training views with the weights of §4.3: about 5 M pairs for the bunny at triangle level and fewer at cluster level. Minibatch SGD on the hinge with L2, deterministic (`torch.use_deterministic_algorithms(True)`), early stop on val hinge. Splits: `cap_holdout` and a 60° azimuth wedge, 3 seeds each. **Global τ** = the largest τ whose val p95 P ≤ the p95 cap and median ≤ B. Ablations (reported, not gating): no linear term (a = 0), unweighted positives, σ_x and D sweeps, κ ∈ {0.5, 1, 2}.
- **Stage 2, Item 5: export** (`export_svm_surface_onnx.py`). Graph: `pose[:, :3]` → (ω, ρ) → `u = Hω + sρ + φ` → `[a, b₀, w∘cos u, w∘sin u]`. Opset matches the existing exporters. Parity: ONNX against PyTorch within 1e-5 on 1,000 poses.
- **Stage 2, Item 6: U1b eval** (`nosp_svm_surface eval`, G2c). Run the deployed ONNX through `SurfaceCoefficientPredictor` and the C++ field → `S_cond`, P, J and `R_cut` on held-out views. Baselines on the same views: `S_plane*`, `S_tilt*` (if idea 19 produced it), `S_knn` (k = 1, 8), the best constant planar t, and the oracle rows of §4.4. The flip-region P is reported separately (as idea 19 Stage 3 Item 10).
- **Stage 2, Item 7: U2 query** (Conservative and BinnedMask modes) ✅ done 2026-10-11 (`src/spatial/SurfacePrunedQuery.cpp`; CLI `nosp_svm_surface query` in `src/tools/svm_surface/ModeQuery.cpp` with U2b mask bake `u2b_masks_<mesh>.bin`; smoke only, trained field not yet available, evidence `.ignore/benchmark_results/svm_curved_occlusion_split/u2_smoke/`): iterative traversal with a fixed stack (`kMaxStackDepth`), a frustum test first (shared), then the §4.6 surface bound. The U2b masks are baked offline from the deployed field. **Flags and τ syntax (as built, `ModeQuery.cpp`):** `--cluster N` sets the cluster size (default 64). `--smoke-synthetic-field` is accepted only with `--smoke` (and not together with a field), uses a deterministic analytic stand-in field, and writes `"field_source": "smoke_synthetic"` into the report; no stage gates on it. The τ list takes `frozen` (the field's frozen τ), `qNN` (the NN-th percentile of the field values over all clusters of the mesh) or a literal number; the default list is `frozen,q25,q75`.
- **Stage 2, Item 8: `SurfaceCullRenderBench`** ⏸ built + smoke-run 2026-10-11, G3c NOT reached (needs a trained field, the full ~9 min run needs owner approval; dispatched as the `nosp_svm_surface bench` mode (registered in `src/tools/svm_surface/ModeQuery.cpp`; the body is `SurfaceCullRenderBench.cpp`, attached to the tool by CMake) because the core glob forbids a second `main()` (deviation; the only `main()` is `src/tools/SvmSurfaceMain.cpp`); finding: on dragon_res1 arm (a) ~2.0 ms beats baseline (b) ~5.0 ms, so owner should decide whether G3c compares against min(a, b); evidence `.ignore/benchmark_results/svm_curved_occlusion_split/u2_smoke/`) (Raylib, offscreen FBO, vsync off, back-face culling on in every arm, AC power only). Arms of G3c on the pre-registered primary workload. Secondary workloads (bunny, dragon_res3, a 16×16 instanced bunny field with batched θ) are reported but cannot rescue a primary FAIL. GPU timer queries (reuse `gpu-timer-queries-demo` evidence conventions), ≥ 30 trials, median + bootstrap 95 % CI.
- **Stage 2, Item 9: U3 counts** (`nosp_svm_surface occluders`): run `RunTwoPass` on the CPU raster for all arms of §4.7 on W_cold, W_jump and W_ring. τ_occ for (e) and q for (c) are tuned on val views to maximise median E. Check P = 0 by a full ID-buffer diff on every frame. ✅ implemented 2026-10-11 (`src/tools/svm_surface/ModeOccluders.cpp`, `nosp_svm_surface occluders`; stage `playground/27_svm_curved_occlusion_split/scripts/stage_occluders.py`). **Smoke only, G-U3 not reached** (no trained field / labels yet; curved, hybrid and kNN arms `not_reached`). Smoke headroom finding: the ORACLE occluder set beats max(depth, planar) by ≤ 1 pp on bunny / dragon_res4 and 5.1 / 3.9 pp (W_cold / W_jump) on dragon_res3 at R = 256, so the +5 pp count criterion is unreachable at 64-tri clusters on the required meshes; owner decision before the gate freeze. Evidence .ignore/benchmark_results/svm_curved_occlusion_split/u3_occluders_smoke.md
- **Stage 2, Item 10: U3 GPU timing** (in `SurfaceCullRenderBench`): a two-pass GPU path for arms (b), (c), (e) and (h): pass-1 draw, Hi-Z build by a compute or fragment downsample, pass-2 AABB tests, then draw. Same AC, trial and CI rules. ✅ implemented 2026-10-11 as a SEPARATE file `src/benchmark/TwoPassOcclusionBench.cpp` (mode `nosp_svm_surface bench_twopass`), not inside U2's `SurfaceCullRenderBench`. **Deviation:** pass 2 = hardware occlusion queries + conditional rendering against the full-resolution pass-1 depth, not a downsample-shader Hi-Z; boxes crossing the near plane are drawn unconditionally; every image-check frame is read back and diffed with per-triangle ID colours (0 mismatching px on bunny and dragon_res1 smoke). Smoke on AC: two-pass is submission-bound on dragon_res1 (temporal 19.9 ms, depth 75 ms vs full 2.2 ms); G-U3 GPU not reached. Evidence .ignore/benchmark_results/svm_curved_occlusion_split/u3_occluders_smoke.md
- ✅ done 2026-10-11 (bake streams the field 3× per band, O(slots×16) memory; `ModeEnvelope.cpp` implemented + compiles /W4 /WX and -Wall -Wextra; **not run: no trained field (U1b) and disk full**; `.ignore/benchmark_results/svm_curved_occlusion_split/u4_envelope_smoke.md`) **Stage 2, Item 11: U4 bake** (`nosp_svm_surface envelope`): evaluate g_n on icosphere level 4 per band using the field's `EvaluateUnits` plus a bottom-up max over the BVH, fit SH by least squares (normal equations, 16×16, offline), compute ε_n, and check violations on level 5. **Flags (as built, `ModeEnvelope.cpp`):** `--bake-level` (default 4; smoke 3), `--held-out-level` (default 5; smoke 4), `--cluster N` (default 64, the ModeLabels cluster size), and `--expected-units N` (optional; the run refuses with a usage error when the mesh builds a different cluster count, so a wrong mesh or field is not scored silently).
- ✅ partial 2026-10-11 (`Query` + `playground/27_.../scripts/stage_envelope.py` with the G-U4 GateSpec and NOT_REACHED handling done; wiring 09 into `run_flow.py`: done 2026-10-16, see the last sentence of this item) **Stage 2, Item 12: U4 query + playground flow.** `Query` reuses `SurfacePrunedQuery`'s traversal skeleton with the SH test. The flow `run_flow.py` is a `Pipeline` with stages `01_labels`, `02_audit` (G1c, exit 4), `03_train`, `04_export`, `05_eval` (G2c), `06_query` (G-Q), `07_bench` (G3c), `08_occluders` (G-U3), `09_envelope` (G-U4) and `10_summary`. Stages of a phase whose prerequisite gate failed are recorded as `not reached` with the evidence; they are not skipped silently. **2026-10-16 (as built):** `run_flow.py` (`PIPE`) wires stages 06 `query` (G-Q), 07 `bench` (G3c), 08 `occluders` (G-U3, counts and `bench_twopass`), 09 `envelope` (G-U4) and 10 `summary`; no stage is declared `not_implemented`. **The flow verdict is decided by G2c alone**, in stage 10 (the README gate). G-Q, G3c, G-U3 and G-U4 are written into the summary as context and never change that verdict. The gate text of §5 and criterion 3 of §6 is not edited here; whether it should say "G2c alone" is open decision O1 (see the list at the end of §5). The `nosp_svm_surface` base target includes `src/tools/PowerStatusWin.cpp` (CMakeLists.txt), so the AC-power check of `query`, `occluders`, `bench_twopass` and `envelope` no longer depends on the U2 CMake block (findings B6).

### Stage 3: Verification, parity and benchmarking

- **Stage 3, Item 1:** `tests/spatial/test_triangle_cluster_set.cpp`: every triangle is in exactly one cluster; the permutation is a bijection; boxes are tight; the cluster BVH passes `FlatBvhValidate`; the build is deterministic.
- **Stage 3, Item 2:** `.nospvis` round trip (C++ writer → Python reader → C++ reader byte-identical; CRC; provenance keys; the mixed `pose_quat_convention` refusal).
- **Stage 3, Item 3:** `tests/spatial/test_conditional_surface_field.cpp`:
  - The factorised GEMV equals direct `cos(·)` evaluation in double within 1e-4 on 3 meshes × 64 poses.
  - w = 0 reproduces the planar depth cut's set exactly (planar nesting).
  - f is invariant to the quaternion (bit-identical θ for any q at the same p).
  - L bounds the finite-difference gradient at 10k random points.
  - `NOSP_EXPECT_NO_ALLOC` on `Coefficients` and `EvaluateUnits`.
- **Stage 3, Item 4:** `ExactKeyCut` equals a brute-force sweep over every distinct key (all meshes, 64 poses); with key η it equals idea 19's `ExactDepthCut`; `S_ceil(B)` equals its brute-force definition; no allocation.
- **Stage 3, Item 5:** `tests/neural/test_surface_coefficient_predictor.cpp`: ONNX θ equals the C++ closed form (from the same weights) within 1e-5; `PredictBatch` with N = 256 equals 256 single calls bit for bit; zero alloc; median latency < 0.05 ms for N = 1 on AC (perf label).
- **Stage 3, Item 6:** `tools/training/tests/test_svm_surface.py`: the RFF kernel approximation error falls as D grows; the weighted hinge gradient matches finite differences; the global-τ selector respects the val caps. **These are unit tests only and never gate inputs (rule 9).**
- **Stage 3, Item 7:** cluster-versus-triangle consistency: report P and S of the cluster-level field next to the triangle-level field on the same views (granularity cost).
- **Stage 3, Item 8:** the render-near-only equivalence for the curved cut: render M⁺_f only (include mask) and diff it against the full buffer; the diff count must equal P·|covered| exactly (as idea 19 Stage 3 Item 4, with key f).
- **Stage 3, Item 9:** `tests/spatial/test_surface_pruned_query.cpp` ✅ done 2026-10-11 (CTest `surface_pruned_query`: 93 checks, 0 failures, both bound kinds, bunny / dragon_res4 / dragon_res3 x 64 poses x 3 tau; synthetic field weights as a unit-test fixture):
  - Conservative mode returns the **identical sorted set** as flat `EvaluateUnits` + frustum on 3 meshes × 256 poses × 3 τ values.
  - With τ = −∞, the result equals the `BruteForceIndex` frustum set at cluster granularity.
  - BinnedMask at a bin centre equals the conservative set from the field.
  - Zero alloc.
- **Stage 3, Item 10:** ✅ done 2026-10-11 on a SYNTHETIC field (re-run on the trained field pending U1b): Lipschitz root half-width 82.0 vs actual 1.45 (56x loose), 0 % resolved above leaves on bunny / dragon_res4 / dragon_res3; NodeDeviation 5.3x tighter, 11.8-74.5 % resolved; flat GEMV still faster on CPU (dragon_res1 0.79 ms vs 3.1 / 2.3 ms); evidence `.ignore/benchmark_results/svm_curved_occlusion_split/u2_smoke/README.md`. U2 bound tightness report: the fraction of clusters resolved at internal nodes, the mean resolve depth, and L·r_n against the actual f range per level.
- **Stage 3, Item 11:** `tests/spatial/test_cpu_hiz.cpp`: `MayBeVisible` never returns false for a box with any visible pixel (property test against the ID buffer, 3 meshes × 64 poses × all clusters); a box fully behind a quad is rejected; zero alloc. ✅ done 2026-10-11 (`tests/spatial/test_cpu_hiz.cpp`; uses a test-local exact reference raster with CpuHiZ's own pixel/depth convention, independent of VisibilityIdBuffer; bunny + dragon_res4 + stacked plates × 64 poses, triangle AND cluster boxes; 0 false rejects)
- **Stage 3, Item 12:** `tests/spatial/test_occluder_selection.cpp`: P = 0 for **every** source arm on every test frame (pixel-identical ID buffers); the oracle arm gives E = 1 when Hi-Z is exact on hand-built scenes; the counts are deterministic across thread counts. ✅ done 2026-10-11 (`tests/spatial/test_occluder_selection.cpp`; the CPU two-pass is single-threaded, so determinism is checked by an identical repeated run per frame; the curved / kNN arms use an arbitrary deterministic key here — losslessness must hold for any key, and this is not gate evidence)
- ✅ done 2026-10-11 (783/783 checks, 0 bake/parent violations, 0 allocations, round trip byte-identical; compiled with cl /W4 /WX directly because the CMake tree could not be configured, disk full; `.ignore/benchmark_results/svm_curved_occlusion_split/u4_envelope_smoke.md`) **Stage 3, Item 13:** `tests/spatial/test_directional_visibility_envelope.cpp`: `ĝ_n + ε_n ≥ g_n` on every bake direction (exact by construction); the SH basis matches a reference to 1e-6; a node's envelope bounds its children's at bake directions; zero-alloc query; `.nospenv` round trip and CRC key check.
- ⏸ blocked 2026-10-11 (analytic-field smoke only: held-out violations 0.0155 %, internal-prune share 54.5 %, kept/true-front 1.63; the real fidelity report needs U1b's trained field) **Stage 3, Item 14:** U4 fidelity report: P and S deltas against the field, the held-out violation rate, the share of internal-node prunes, and the normal-cone comparison. **As built (2026-10-16):** S is **S_ff in cluster units**: `NearFarSplitScore::EvaluateKey` / `EvaluateMask` over cluster stats built as ModeLabels builds them, on the winding-repaired mesh (`MeshWindingCheck::CheckAndRepair`). It is reported as `fidelity_dS_pp` (the same S_ff as §4.1). S_all is reported as context only (`fidelity_dS_all_pp`) and is no longer the fidelity metric (findings B5, A6). The G-U4 gate text in §5 Stage 0 is unchanged.
- **Stage 3, Item 15:** CTest registration (`triangle_cluster_set`, `vis_label_file`, `conditional_surface_field`, `exact_key_cut`, `surface_coefficient_predictor`, `surface_pruned_query`, `cpu_hiz`, `occluder_selection`, `directional_visibility_envelope`); 0 warnings under MSVC `/W4` and GCC `-Wall -Wextra`. **2026-10-16:** the U4 test is registered in `CMakeLists.txt` (`add_test(NAME directional_visibility_envelope ...)`, U4 block, around line 3800). Before 2026-10-16 it had never been built in a CMake tree (findings B3).

### Deviations folded in (2026-10-16)

Each line gives the code fact and the place in this plan where it is now recorded. Sources: findings §5 and the 2026-10-16 changes. No gate threshold, criterion or decision text was changed.

- Bench runs as the `nosp_svm_surface bench` mode, not a second executable (the core glob forbids a second `main()`). → Stage 2, Item 8.
- `TwoPassOcclusionBench.cpp` pass 2 uses hardware occlusion queries with conditional rendering, not a Hi-Z shader (mode `bench_twopass`). → Stage 2, Item 10 (already recorded; confirmed in the file header).
- `CpuHiZ::Build(depth, frame, grid, levels)` takes the frame once; `MayBeVisible(box, probe)` takes no frame. The generic cluster list is `ClusterView` in `OccluderSelection`, not in `CpuHiZ`. → Stage 1, Items 7 and 8.
- `BoundKind::NodeDeviation` is a context bound; G-Q still uses the Lipschitz bound. Which bound G-Q gates on is open decision A4. → §4.6 and Stage 1, Item 6.
- `--smoke-synthetic-field` (only with `--smoke`, `query` mode only) and the τ syntax `frozen` / `qNN` / number. → Stage 2, Item 7.
- Full-sphere `IcosphereDirections` replaces `IcosphereNormals` (hemisphere) for U4. → §3 table, §4.8, Stage 1, Item 9.
- Corrected normal-cone test `axis·(c − eye) ≥ cutoff·|c − eye| + r·(1 + cutoff)`. → §4.8.
- `.nospenv` provenance is a flat key=value block, not the `.nospds` JSON sidecar. → Stage 1, Item 9 (already recorded; open decision A7).
- Flow stages 06–10 are wired; the verdict is G2c alone, with U2–U4 as context. → Stage 2, Item 12. Open decision O1.
- Envelope fidelity is S_ff in cluster units; S_all is context only. → Stage 3, Item 14 (and Stage 2, Item 11).
- `--cluster N` on `query` and `envelope`; `--expected-units N` on `envelope`. → Stage 2, Items 7, 11.
- `src/tools/PowerStatusWin.cpp` is in the `nosp_svm_surface` base target, not in the U2 block. → Stage 2, Item 12.
- The U4 CTest is registered in CMake. Whether it builds and passes is recorded in the plan header, not verified here. → Stage 3, Item 15.
- Findings B4 resolved 2026-10-16: U2 and U4 now fill the same `CullQueryStats`, and `query_report.json` / `envelope_report.json` emit the same 15 shared counter keys, so the G-U4 "≤ 0.25× U2 query time" comparison can be read field by field. → Stage 1, Items 6 and 9.

**Open owner decisions (not decided in this plan):**
- **O1:** Should the §5 gate text and §6 criterion 3 say that the flow verdict is G2c alone? The code does this (`10_summary`); the gate text does not say so yet.
- **A4:** Which bound G-Q gates on, Lipschitz or `NodeDeviation` (findings §6).

---

## 6. Definite acceptance criteria

1. Every CTest suite of Stage 3 Item 15 that belongs to a **reached** phase is green in `ctest --test-dir build -C Release -LE perf -j8 --output-on-failure`, with 0 `/W4` warnings.
2. The exact-equality checks hold at 100 %: the factorised field against direct evaluation (≤ 1e-4), planar nesting, conservative U2 against flat U1 (identical sets), U3 P = 0 on every frame, U4 bound on bake directions, and the render-near-only equivalence.
3. `playground/27_svm_curved_occlusion_split/run_all.bat` (full) ends with exit **0 or 4** and writes `reports/verdict.json`, **never 3**. Each phase's verdict names its failing criterion, or `not reached` with the blocking gate.
4. Every gate number traces to C++ counters or deployed-ONNX / baked-envelope outputs. All cited evidence (reports, CSVs, logs, complexity curves, timing tables) is stored under `.ignore/benchmark_results/svm_curved_occlusion_split/`, never under `build/`.
5. The G1c report always contains, per mesh, the row ladder `S_plane* ≤? S_curve_view ≤ S_ceil(B)` plus `S_lossless`, so "how much can a curve add over a plane" is answered even if the idea stops at U1a.
6. Timing reports (G3c, G-U3, perf labels) record AC power (`BatteryStatus = 2`), CPU clock, trial count, the CI and all arms.
7. Phase transitions follow §5. No later-phase file exists without the earlier gate PASS and an owner go, except U3 on G3c-pre.

---

## 7. Risks and caveats

- **It may just be a PVS lookup.** With one mesh and the camera on an orbit, visibility depends on about three degrees of freedom. `S_knn` is a gate (G2c-4), and "lookup sufficient" is a recorded outcome. U2b and U4 are themselves baked lookups; the honest comparison is their memory and query cost against the kNN bitsets.
- **The RBF can memorise.** Without the σ_x floor, a per-view fit approaches `S_ceil` trivially and the "surface" stops being a surface. The complexity curve makes this visible, and the gate is frozen at one complexity before the full run.
- **The hinge is not S/P.** The budget is enforced by τ, but the ranking quality is what matters. AUC (G3c-pre) and the per-view τ* rows separate "bad ranking" from "bad global threshold".
- **The Lipschitz bound may be loose** (L grows with Σ|w_k|‖g_k‖). Then U2 prunes little above the leaves, and G-Q fails honestly. U4 is the planned fix.
- **Early-Z and back-face culling already take most of the gain** (idea 19 §7). G3c uses the strong baseline, and U3 exists because the lossless pipeline is the real competitor.
- **Temporal two-phase culling is the industry standard** (previous-frame occluders). U3 claims nothing on coherent rings beyond "does not hurt" (hybrid arm). Its claim is limited to W_cold and W_jump.
- **The CPU Hi-Z is a reference, not a GPU implementation.** U3 gating counts come from the CPU raster (deterministic). GPU timing is a separate gate with its own CI.
- **Cluster granularity.** A cluster that straddles the surface follows its centroid. Stage 3 Item 7 reports the granularity cost, and P counts any loss.
- **Dependency risk.** Nothing here can run before idea 19 Phase I exists. If idea 19 is cancelled, U0 adopts those four modules unchanged under this plan.
- **Long runs.** Label generation (3 meshes × 2,048 views plus rings at R from idea 19's resolution sweep), 2,048 per-view fits, and the dragon_res1 bench are expected to take minutes to tens of minutes. Smoke measures each first, and the owner approves the full runs.

## 8. Follow-ups (not in scope)
- Recursive curved peeling: a second level set of f gives ordered depth layers for multi-pass Hi-Z.
- Point-cloud-conditioned field for cross-mesh use (idea-17 style).
- Sharing the U3 two-pass harness with `gaussian-splat-view-culling` (idea 18).
- GPU compute evaluation of the θ GEMV for instanced fields (N poses × N_c clusters as one GEMM).
