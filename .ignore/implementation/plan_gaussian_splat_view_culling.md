# Implementation Plan: Gaussian Splat View-Conditioned Depth Culling (NOSP-GS)

**Feature Name:** `gaussian-splat-view-culling`
**Plan Status:** 🟢 Implemented 2026-10-16 (build + audit + unit tests; session 08cd5678). **Not yet run:** the G1/G2/G3 flow is the high-priority todo `splat-idea33-full-run`. Revision 2 (2026-10-14): two MIT donor repositories audited (§2.3, §3.1), PLY loader specified (Stage 4), projection-convention test added (Stage 3).
**Playground:** `playground/33_gaussian_splat_view_culling/` (renumbered from 18, which is taken) (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Target Files:**
- `include/nosp/render/SplatCloud.hpp`, `src/render/SplatCloud.cpp` (new: splat storage + mesh-derived splat builder)
- `include/nosp/render/SplatRasterizerRef.hpp`, `src/render/SplatRasterizerRef.cpp` (new: headless CPU reference rasterizer with work counters)
- `include/nosp/spatial/SplatCutoffOracle.hpp`, `src/spatial/SplatCutoffOracle.cpp` (new: per-view oracle cutoff sweep, two families)
- `src/spatial/SplatDatagenMain.cpp` → executable `nosp_splat_datagen` (new)
- `src/render/SplatViewerDemo.cpp` → executable `nosp_splat_viewer_demo` (new), `assets/shaders/splat_ewa.vs`, `assets/shaders/splat_ewa.fs` (new)
- `include/nosp/render/SplatPly.hpp`, `src/render/SplatPly.cpp` (new, Stage 4: INRIA `.ply` loader adapted from the Maya plugin's `PlyLoader.cpp`, MIT)
- `tests/render/test_splat_ply.cpp` (new, Stage 4)
- `tools/training/train_splat_cutoff.py` (new; reuses `nosp_train` encoders, losses and ONNX export)
- `tests/render/test_splat_cloud.cpp`, `tests/render/test_splat_rasterizer_ref.cpp`, `tests/spatial/test_splat_cutoff_oracle.cpp` (new)
- `CMakeLists.txt` (three test targets, two executables; touched only in the execute pass)
- `playground/18_gaussian_splat_view_culling/{run_all.bat, README.md, scripts/run_flow.py, configs/}` (new)

**Architectural References:**
- `.ignore/design_intent.md` §1.2 (one label per viewpoint, by measurement; non-unique optima), §1.3 (view-aligned **root** split retired on traversal cost; explicitly leaves open "front-to-back ordering, early-Z", which is what this plan measures), §2 (Fibonacci + relaxation sampling), §3 (bunny asset, scale R ≈ 0.125)
- `.ignore/architectural_solution.md` §3.1 (orbit rig + ground-truth collector), §3.3 (Model 1 / Model 2 interface), §3.4 (fair comparison suite), §3.5 (Raylib submission pipeline)
- Reused code: `include/nosp/render/MeshAsset.hpp` (`LoadBunnyMesh`, `ParseObjMesh`), `include/nosp/camera/OrbitRig.hpp` (Fibonacci + repulsion), `include/nosp/render/FrustumExtractor.hpp`, `include/nosp/spatial/ViewAlignedSplitter.hpp` (`ComputeViewDepthInterval`), `include/nosp/spatial/BruteForceIndex` (oracle), `tests/NoAllocTestHarness.hpp`, `playground/_shared/pipeline.py`
- External references (licences and roles in §2.3):
  - `external/splatview-master/` (MIT): may be adapted with attribution.
  - `external/maya-gaussian-splatting-viewport-plugin-master/` (MIT): may be adapted with attribution.
  - `external/Raylib-Gaussian-Splat-Demo-main/` (no licence): read only.
- Operating protocol: `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Idea
3D Gaussian Splatting renders a scene as N anisotropic Gaussians: frustum cull → project each Gaussian to a 2D conic → bin into 16×16 tiles (one key per covered tile) → global sort by (tile, depth) → front-to-back alpha compositing with early termination when transmittance T < 10⁻⁴. Behind solid content, many splats are projected, duplicated into tiles and sorted, then skipped because the pixels in front of them already saturated.

**NOSP-GS hypothesis:** for a static splat scene, the camera pose determines a view-aligned depth cutoff (scalar, or one per coarse screen tile) beyond which splats do not change the image. If a lightweight pose → cutoff predictor is accurate, the culled splats never enter projection, tile duplication or the sort.

This is the first NOSP workload where a view-aligned cut is judged on front-to-back ordering rather than on traversal cost, so it tests exactly the case `design_intent.md` §1.3 left open. It does **not** reopen the retired root-split claim.

### 1.2 Questions this plan answers, in order (each gate stops the flow on failure)
1. **G0 Correctness:** is the CPU reference rasterizer right? (analytic and ordering tests)
2. **G1 Headroom:** for each view, how much work does the **oracle** cutoff remove while keeping the image within tolerance? If the oracle cannot remove much, no predictor can, and the idea ends with a measured FAIL (exit 4) before any training.
3. **G2 Predictability:** can a model from pose alone recover most of the oracle's savings on held-out views without breaking the image tolerance?
4. **G3 Net benefit:** does it beat the honest non-neural competitors (frustum only, and reusing the previous pose's cutoff)?

### 1.3 Performance and quality goals (proposed thresholds; user may retune before the full run)
- Image tolerance: PSNR(culled, unculled) ≥ 40 dB per view, at 256×256 for labels.
- G1: oracle cutoff removes ≥ 25% of frustum-surviving splats **and** ≥ 25% of sorted tile keys, mean over 512 views.
- G2: on held-out views, predictor (with its calibrated safety margin) keeps ≥ 99% of views at ≥ 40 dB, none below 35 dB, and captures η ≥ 0.70 of the oracle's removed keys (mean).
- G3: inference < 0.1 ms (existing runtime budget); counted-work reduction ≥ 15% over frustum-only; beats previous-pose reuse on random-pair ("teleport") views.

### 1.4 Non-goals
- Training or optimizing Gaussians (no 3DGS trainer). Viewer only.
- Spherical harmonics beyond degree 0 in v1 (colour = DC term). Higher bands only matter for real captures (Stage 5).
- GPU sorting, compute shaders, CUDA, OpenGL 4.3. The gate measures counted CPU work; the raylib demo stays on raylib's default GL 3.3.
- LoD, streaming, mesh/splat hybrid depth, ray-traced splats, editing/picking.
- Depth slabs (sorting only within non-overlapping slabs) are recorded as a follow-up in §6. They are only worth planning once G1 shows the depth structure exists.

---

## 2. Architectural Principles & Golden Rules

1. **One module per file**, namespaces `nosp::render` (cloud, rasterizer, viewer) and `nosp::spatial` (oracle, datagen).
2. **Zero allocation in the render loop.** `SplatRasterizerRef::Init(maxSplats, width, height, maxTileKeys)` reserves everything; `Render(...)` is checked with `NOSP_EXPECT_NO_ALLOC`. Overflowing `maxTileKeys` is a reported error, never a resize.
3. **Oracle validation.**
   - Frustum cull of splat 3σ AABBs uses the shared `FrustumExtractor` and must return exactly the `BruteForceIndex` set.
   - Every culled render is scored against the unculled render of the same view; the unculled image is the oracle.
4. **Counted cost, not wall clock**, for every gate number, in line with the repo's counted-kernel convention: splats after frustum, tile keys (duplications), sorted keys, per-pixel blend operations, early-terminated pixels. Wall clock is reported, never gated.
5. **No sliced primitives.** Gaussians are never split. A splat is beyond a cutoff only if its whole 3σ extent along the view axis is beyond it: `zNear_i = μ_i·v̂ − 3·sqrt(v̂ᵀ Σ_i v̂) > z_cut`.
6. **RAII** for the viewer's `Shader` and any `Mesh`; no ONNX session in the headless path.
7. **Rule 9 (playground):** every gate number traces to a C++ measurement or to the deployed model's own predictions. No synthetic "model cost" formulas.

### 2.1 Why a scalar cutoff alone can fail (planned for, not assumed away)
A single depth cutoff is unsafe wherever the foreground does not cover the pixel: near silhouettes and through holes, back splats stay visible. The oracle therefore scores two families under the same tolerance:
- **F-scalar:** one `z_cut` per view.
- **F-grid:** an 8×8 screen grid of cutoffs, each grid cell culling only splats whose projected 3σ bounding rectangle lies entirely inside that cell's influence (conservative: a splat covering several cells uses the max cutoff of those cells).
If F-scalar headroom is near zero but F-grid is not, the predictor target becomes the 64-value grid.

### 2.2 The competitor that must be beaten
On a smooth camera path, last frame's oracle cutoff is nearly correct for this frame, with no model at all. **B1 = previous-pose reuse** is therefore a baseline in G3. The neural predictor justifies itself only on discontinuous views (teleports, cuts, first frame) or when it beats B1 on smooth paths. Model 2 (pose-keyed LUT) and the `inference-cache` layer are the cheaper variants to try first if B1 nearly wins.

### 2.3 External code and licences (audited 2026-10-14 from the vendored copies)

| Repository (local path) | Licence (file checked) | May we adapt code? | What we take |
|---|---|---|---|
| `external/maya-gaussian-splatting-viewport-plugin-master/` | MIT, © 2026 chordee (`LICENSE`) | **Yes, with attribution** | PLY field semantics and loader structure (`src/PlyLoader.cpp`); SH basis constants and evaluation order (`src/shaders/gaussian.vert`); later, the GPU depth-key and bitonic sort layout (`depth.comp`, `sort.comp`) |
| `.../third_party/tinyply/` (inside the Maya plugin) | Public domain (header lines 2–6) | Yes | Not used. We write our own minimal parser (Stage 4), so no new dependency is added |
| `external/splatview-master/` | MIT, "Copyright 2023" with no named holder (`LICENSE`) | **Yes, with attribution**, for its own code | Projection convention used as the second cross-check (`viewer/shaders/shader.vs`); 16-bit counting-sort design (`viewer/dataset.cc:12-46`); asynchronous sort worker (`viewer/render.cc:232`) |
| ↳ splatview's shaders and sort | README: "taken from Kevin Kwok's WebGL implementation" (`antimatter15/splat`) | **Check that upstream licence first** | Until it is checked, the shader text is a reading reference only. The math is reimplemented and verified by tests |
| `external/Raylib-Gaussian-Splat-Demo-main/` | **No licence** (no `LICENSE`; README silent) | **No** | Reading reference for the rlgl quad and blend setup only. `DEPENDENCIES.md` lists it as MIT, which is wrong |
| `graphdeco-inria/gaussian-splatting` (not vendored) | Non-commercial | No | Paper math only (Kerbl et al. 2023, eq. 5–6) |

**Attribution rule:** a file adapted from an MIT donor carries a header comment naming the source repository, its file and the MIT notice. A licence-notice block is added to `DEPENDENCIES.md` when the code lands.

**The donors are references, not oracles.** Our CPU reference rasterizer is validated by closed-form tests (Stage 3). Where the donors disagree with each other (§3.1), the tests decide.

---

## 3. Already-Implemented / Baseline State (audited 2026-10-14)

| Need | Existing | Status |
|---|---|---|
| Bunny geometry | `LoadBunnyMesh` / `ParseObjMesh` (`MeshAsset.hpp:106-143`) | ✅ reuse |
| View sampling | `OrbitRig` Fibonacci + repulsion (`OrbitRig.hpp:31-82`) | ✅ reuse |
| View depth interval | `ComputeViewDepthInterval` (`ViewAlignedSplitter.hpp:196`) | ✅ reuse for `[z_min, z_max]` |
| Frustum planes | `FrustumExtractor` | ✅ reuse |
| Oracle set | `BruteForceIndex` | ✅ reuse |
| No-alloc harness | `tests/NoAllocTestHarness.hpp` | ✅ reuse |
| Playground engine | `playground/_shared/pipeline.py`, `stages.py`, `flow_common.write_verdict` | ✅ reuse |
| Splat data, rasterizer, oracle, viewer | none (`grep -ri splat` over `include/ src/ .ignore/todo/`: no hits) | ❌ new |
| Real 3DGS `.ply` asset | none in repo | ❌ Stage 5, needs user-supplied asset |
| raylib per-vertex extra attributes | rlgl batch carries normals per vertex (`external/raylib/src/rlgl.h:391,1544`, raylib `6.1-dev`) | ✅ the conic is passed through `rlNormal3f`, so no custom VBO is needed for the demo |
| INRIA PLY semantics | Maya `PlyLoader.cpp:9-150`; splatview `dataset.cc:84-132` | ✅ both agree, adapt (Stage 4) |
| SH degree 0–3 evaluation | Maya `gaussian.vert:31-122`; splatview `shader.vs:39-97` (same constants and signs) | ✅ reference for the Stage 4 colour path |
| GPU depth keys + sort | Maya `depth.comp` + `sort.comp` (bitonic, GL 4.5); splatview async CPU counting sort | ⏸ follow-up only (GL 4.3+) |

### 3.1 Donor audit findings (read from source, not executed)

1. **The two projection conventions disagree on paper.**
   - splatview (`shader.vs:122-130`) builds `T = transpose(mat3(view)) * J_glsl` and `cov = transpose(T) * Σ * T`. With GLSL's column-major constructor this is the standard `J W Σ Wᵀ Jᵀ`.
   - The Maya shader (`gaussian.vert:146-157`) builds `T = J_glsl * mat3(u_wvm)` and `cov = T * Σ * transpose(T)`. By the same reading this is `Jᵀ W Σ Wᵀ J`, i.e. transposed.
   - This may be a bug in the Maya plugin, or a convention detail I have misread (for example, how Maya uploads matrices). **Not asserted. Stage 3 Item "projection convention" settles it.** Until then, the Maya projection block is not ported.
2. **Fixed near clip in the Maya shader.** It culls when `viewPos.z > -0.1` (`gaussian.vert:66`), an absolute distance. At bunny scale (R ≈ 0.125, `design_intent.md` §3.1) that would cull valid splats. Our near test is scaled by R.
3. **Quad extents differ but are equivalent.** splatview uses a quad of `sqrt(2λ)` with an `exp(-|p|²)` falloff, discarded at `|p|² > 4` (≈ 2.83σ). Maya uses `3·sqrt(λ)` with `exp(-4.5|uv|²)` (3σ). Both match `exp(-½ dᵀ Σ'⁻¹ d)`. We use 3σ to match the tile-rectangle bound.
4. **Both add a 0.3 px² low-pass to the 2D covariance diagonal**, matching the reference renderer. We keep it.
5. **The sort key is the splat centre's view depth in both**, with no per-tile key. Our CPU reference uses (tile, depth) keys as in the paper, so counted tile keys stay meaningful. splatview's "fast" path quantises depth to a 16-bit counting sort (`dataset.cc:20-44`). This is noted as a cheaper key option. It is not used for labels, because quantisation can reorder near-equal depths.
6. **splatview sorts on a background thread** with the last submitted camera (`render.cc:232-245`). This is the stale-camera latency the original analysis warned about, and it behaves like baseline B1 (§2.2). The G3 comparison covers it.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1 — `SplatCloud.hpp`** (`nosp::render`)
```cpp
struct SplatCloud {                 // structure of arrays, sized once
    std::vector<Vector3>    mean;
    std::vector<Vector3>    scale;      // per-axis sigma (world units)
    std::vector<Quaternion> rotation;   // unit, (x,y,z,w)
    std::vector<float>      opacity;    // [0,1], already sigmoid-activated
    std::vector<Vector3>    rgb;        // SH degree 0, linear [0,1]
    std::vector<float>      cov3;       // 6 floats/splat, upper triangle of Σ = R S Sᵀ Rᵀ, precomputed
    BoundingBox             bounds;     // union of 3σ AABBs
    [[nodiscard]] std::size_t Size() const noexcept;
};

struct MeshSplatParams {
    std::uint32_t splatsPerUnitArea;  // density; total = Σ round(area · density), min 1 per triangle
    float normalSigmaFrac  = 0.01f;   // σ_n = frac · R (thin disc)
    float tangentSigmaScale = 0.5f;   // σ_t = scale · sqrt(triangleArea / k_tri)
    float opacity          = 0.95f;
    std::uint64_t seed     = 0x5EED;  // deterministic area-weighted sampling
};

[[nodiscard]] SplatCloud BuildSplatsFromMesh(const MeshData& mesh, const MeshSplatParams& p);
void ComputeCovariances(SplatCloud& cloud);  // fills cov3 from scale + rotation
```
Colour: deterministic Lambert shade of the face normal under a fixed world light, so images have real depth cues. Splat counts for the sweep: ~5k (one per triangle), 50k, 200k.

**Stage 1, Item 2 — `SplatRasterizerRef.hpp`** (`nosp::render`)
```cpp
struct SplatRenderCounters {
    std::uint32_t splatsInput, splatsAfterFrustum, splatsAfterCutoff;
    std::uint64_t tileKeys;           // Σ tiles covered = sort size
    std::uint64_t blendOps;           // per-pixel α evaluations that passed α ≥ 1/255
    std::uint32_t pixelsSaturated;    // T < 1e-4 reached
};

struct SplatView { Camera3D cam; int width, height; };

struct DepthCutoff {                  // the predicted / oracle control
    enum class Kind : std::uint8_t { None, Scalar, Grid8x8 } kind = Kind::None;
    float scalar = INFINITY;
    std::array<float, 64> grid{};     // row-major, view-depth units
};

class SplatRasterizerRef {
public:
    void Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys);
    // Renders into the internal RGBA float image; returns false on key overflow.
    [[nodiscard]] bool Render(const SplatCloud&, const SplatView&, const DepthCutoff&,
                              SplatRenderCounters& out);
    [[nodiscard]] std::span<const float> Image() const noexcept;   // w*h*3
    // Per-splat max contribution max_px(α_i·T_i), from the last Render (oracle input).
    [[nodiscard]] std::span<const float> MaxContribution() const noexcept;
};

[[nodiscard]] double Psnr(std::span<const float> a, std::span<const float> b);
```

**Stage 1, Item 3 — `SplatCutoffOracle.hpp`** (`nosp::spatial`)
```cpp
struct SplatOracleParams {
    float psnrFloorDb = 40.0f;
    int   scalarStations = 64;   // quantiles of zNear over the frustum-surviving splats
};
struct SplatOracleResult {
    DepthCutoff scalar, grid;               // tightest passing cutoff per family
    SplatRenderCounters full, atScalar, atGrid;
    double psnrScalar, psnrGrid;
    float  zMin, zMax;                      // view-depth interval of the cloud
};
[[nodiscard]] SplatOracleResult FindOracleCutoffs(SplatRasterizerRef&, const SplatCloud&,
                                                  const SplatView&, const SplatOracleParams&);
```

**Stage 1, Item 4 — dataset record** (`nosp_splat_datagen` output, CSV + JSON sidecar with fingerprint chain like existing datasets): `viewId, pose (pos, target, up), zMin, zMax, tScalar = (z_cut − zMin)/(zMax − zMin), tGrid[64], counters for full/scalar/grid, psnrScalar, psnrGrid, splatCount, meshSha`. Normalised `t` keeps the target scale-free across distances, as `view-aligned-depth-slicing` did.

### Stage 2: Core Algorithms

**Stage 2, Item 1 — Mesh → splats.** Area-weighted sampling with a seeded PCG; barycentric point; rotation from the orthonormal frame (tangent = longest edge, normal = face normal); `scale = (σ_t, σ_t, σ_n)`. Deterministic: same params give a bit-identical cloud (tested by hash).

**Stage 2, Item 2 — EWA projection** (per splat, after frustum cull):
- View transform `W` (3×3 of the view matrix), `t = W μ + c`.
- Jacobian of the perspective map at `t`: `J = [[f_x/t_z, 0, −f_x t_x/t_z²], [0, f_y/t_z, −f_y t_y/t_z²]]`.
- `Σ' = J W Σ Wᵀ Jᵀ + 0.3·I₂` (low-pass dilation, as in the reference renderer).
- Conic = `Σ'⁻¹`; radius = `ceil(3·sqrt(λ_max(Σ')))`; tile rectangle from it.
- Known limitation (documented, not fixed): the local affine approximation distorts splats at wide FOV and screen edges. The labels use fov 45°, so this matches the renderer the model would deploy with.
- Written in plain row-major C++ math, with no GLSL column-major constructors, so the convention question in §3.1 finding 1 cannot recur here.
- Near rejection: drop a splat if `t_z < nearFrac · R` (default `nearFrac = 0.01`), never the Maya plugin's absolute 0.1 (§3.1 finding 2).
- Eigen decomposition for the radius uses the closed form both donors use: `mid = (a+c)/2`, `λ₁ = mid + sqrt(max(0.1, mid² − det))`.

**Stage 2, Item 3 — Binning, sort, composite.**
- Key = `(tileId << 32) | floatBitsAsOrderedUint(depth)`, written into the pre-reserved key buffer; `std::sort` (or an LSD radix pass) on the span.
- Per tile, walk keys front to back: `α = min(0.99, o·exp(−½ dᵀ Conic d))`, skip if `α < 1/255`, `C += c·α·T`, `T *= 1 − α`, stop at `T < 1e-4`.
- Track `maxContribution[i] = max(α·T)` per splat for the oracle.

**Stage 2, Item 4 — Applying a cutoff.** Before projection, drop splat i if `zNear_i > cutoff` (scalar). For the grid, project the 3σ rectangle first (a cheap bound with no conic), then drop if `zNear_i > max over covered cells`. Projection-before-cull costs a little for the grid family; that cost is counted.

**Stage 2, Item 5 — Oracle sweep.**
- Scalar: compute `zNear` for the frustum-surviving splats, sort once, and try the 64 quantile stations from far to near. The oracle is the nearest station such that it **and every farther station** pass PSNR ≥ floor. This makes it conservative and order-independent.
- Grid: per cell, start at the scalar oracle and greedily tighten each cell over the same stations, keeping the whole-image PSNR ≥ floor. Cells are visited in a fixed order, so the result is deterministic.
- Near-ties are expected (`design_intent.md` §1.2): the record stores PSNR and counters at every station so training can use a cost-aware loss.

**Stage 2, Item 6 — `nosp_splat_datagen`.** CLI: `--mesh`, `--density`, `--views N` (OrbitRig), `--distances` (multiples of R), `--res 256`, `--out`. Smoke mode: 16 views, 5k splats. Full mode: 512 views × 3 distances × 3 densities. **The full run is long; ask the user before starting it.**

**Stage 2, Item 7 — Predictor.** `train_splat_cutoff.py` reuses `nosp_train` pose encoding and the Model 1 ResMLP trunk.
- Heads: `t_scalar` (sigmoid) and `t_grid[64]` (sigmoid).
- Loss: SmoothL1 plus an asymmetric penalty (over-cutting costs 4× under-cutting, because a too-near cutoff breaks the image).
- Calibration: a conformal margin δ on validation, so that `t − δ` keeps ≥ 99% of views passing.
- Export to ONNX through the existing exporter/validator. Held-out views use a disjoint Fibonacci subset (interleaved, plus a polar-cap hold-out, matching idea 01's splits).

**Stage 2, Item 8 — `nosp_splat_viewer_demo`** (visual check, not gated).
- Loads `BuildSplatsFromMesh(bunny)`, sorts on the CPU every frame into a reserved index buffer, and emits screen-aligned quads through rlgl immediate mode.
- The conic `(a, b, c)` goes through `rlNormal3f`, and the quad half-extent through texcoords. Call `rlDrawRenderBatchActive()` before any raw GL state change. Use premultiplied blending (`rlSetBlendFactors(GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_FUNC_ADD)` with `BLEND_CUSTOM`), back to front.
- HUD (reuse `TelemetryOverlayHUD`): splat count, counters, cutoff mode (none / oracle / predicted / previous pose), and the PSNR of the current frame versus unculled, computed by the CPU reference at 128×128 every N frames.
- A key toggles a depth-cutoff plane gizmo (reuse `PartitionGizmo`). Supports `--smoke` like the other demos.
- rlgl's default batch is 8192 quads per flush. At 200k splats that is ~25 flushes per frame, which is acceptable for a demo. A custom VBO path is a follow-up only if the demo is too slow to inspect.
- The viewer stays on raylib's GL 3.3 path. Both donors need GL 4.3+ (SSBOs), so their GPU layout is not used here. For the fragment shader, use the Maya form: a 3σ quad and `α = o·exp(−4.5·|uv|²)`, discarding when `|uv|² > 1` or `α < 1/255`, with premultiplied output (`gaussian.frag`, MIT, attributed). It matches the CPU reference's 3σ bound.
- If per-frame CPU sorting becomes the bottleneck, adapt splatview's 16-bit counting sort (`dataset.cc:12-46`, MIT) for display only. Labels keep the exact float sort (§3.1 finding 5).

### Stage 3: Verification, Parity & Benchmarking

| Test | File | Checks |
|---|---|---|
| Determinism | `tests/render/test_splat_cloud.cpp` | Same params → identical hash; total count = Σ round(area·density); every rotation unit-length; Σ symmetric positive definite |
| Covariance | same | `cov3` equals `R S Sᵀ Rᵀ` within 1e-6 for random quaternions/scales |
| Single splat analytic | `tests/render/test_splat_rasterizer_ref.cpp` | Isotropic splat at the image centre: rendered α per pixel matches the closed form `o·exp(−½ r²/σ'²)` within 1e-4 |
| Anisotropic projection | same | Rotated elongated splat: the projected conic's major-axis angle matches the analytic value within 0.5° |
| **Projection convention** (settles §3.1 finding 1) | same | Ground truth is a finite-difference Jacobian of the actual perspective map at the splat mean (central differences, h = 1e-4·R), giving `Σ'_fd = J_fd W Σ Wᵀ J_fdᵀ`. Over 10,000 seeded random splats (random poses, quaternions, scales spanning 1:100 anisotropy), the shipped projection matches `Σ'_fd` within 1e-3 relative Frobenius error. The test also evaluates both donor formulas, transcribed into C++ with their column-major constructors made explicit, and **reports** (does not fail on) which one matches. The result is recorded in this plan's execution log, and a Maya-plugin issue is filed with the user's approval only if its form fails. |
| Ordering | same | Two overlapping opaque splats: the nearer colour wins regardless of input order |
| Early termination | same | A stack of 20 opaque splats: `blendOps` per pixel stops after saturation; `pixelsSaturated` equals the covered pixels |
| No alloc | same | `NOSP_EXPECT_NO_ALLOC` around 100 `Render` calls at 50k splats |
| Key overflow | same | A tiny `maxTileKeys` returns false and leaves no partial image |
| Frustum parity | same | Frustum-surviving splat set equals the `BruteForceIndex` query on the 3σ AABBs, over 256 poses (100%) |
| Cutoff safety | `tests/spatial/test_splat_cutoff_oracle.cpp` | `Kind::None` and a cutoff of +∞ produce bit-identical images and counters |
| Oracle monotonicity | same | The returned scalar cutoff passes the floor, and every farther station passes too |
| Grid ⊇ scalar | same | The grid family never removes fewer keys than the scalar family on the same view |
| Oracle determinism | same | Two runs give identical records |

CTest registration: `nosp_splat_cloud_tests`, `nosp_splat_rasterizer_tests`, `nosp_splat_oracle_tests` (plus `nosp_splat_ply_tests` in Stage 4), each with `RUN_SERIAL` because of the alloc harness.

**Playground flow (`playground/18_gaussian_splat_view_culling/`), as a `Pipeline` declaration:**
1. `01_dataset`: `nosp_splat_datagen` (smoke or full).
2. `02_headroom`: G1 computed from the dataset. **FAIL → exit 4 with a report; stages 3–5 are not run.**
3. `03_train`: `train_splat_cutoff.py`.
4. `04_export`: ONNX export and validation.
5. `05_eval`: the C++ evaluator renders held-out views with the **deployed model's own predictions** (`predict_onnx.py`) and with baselines B0 (frustum only) and B1 (previous pose on a ring path; random previous view for teleports). It scores PSNR and counters, which gives G2 and G3.
6. `06_summary`: `verdict.json` and `reports/summary.md`.

Missing build or venv → exit 2; missing torch → INCOMPLETE (exit 3), never random predictions.

### Stage 4: Real-capture validation (gated on G1 PASS on the bunny)
- Bunny-derived surface splats are a clean stand-in: opaque, thin and surface-bound. Real 3DGS captures carry semi-transparent fuzz and floaters, so saturation comes later and the headroom will likely be smaller. **A G1 PASS on the bunny alone does not support a claim about real 3DGS scenes.**
**Stage 4, Item 1 — `SplatPly.hpp/.cpp`: `LoadSplatPly(path) → SplatLoadResult { SplatCloud cloud; int shDegree; std::vector<float> shRest; std::string error; }`.** The field semantics are adapted from the Maya plugin's `PlyLoader.cpp:9-150` (MIT, attributed) and cross-checked against splatview's `dataset.cc:84-132` (they agree):
- Header: accept only `ply\nformat binary_little_endian 1.0` with a single `vertex` element of `float` properties. Any other layout is refused with a named error. The parser is our own (~100 lines, in the style of splatview `ply.cc`, without `std::regex`), so tinyply is not added as a dependency.
- `x, y, z` → mean.
- `rot_0..3` → quaternion with **w first**. Normalise it; if the result is non-finite or its length is below 1e-8, use identity and count the splat in `SplatLoadResult::repairedQuats` (from Maya lines 102-116).
- `scale_0..2` → `exp(·)`.
- `opacity` → `1/(1+exp(−x))`.
- `f_dc_0..2` → base colour `clamp(0.5 + SH_C0·f_dc, 0, 1)`, with `SH_C0 = 0.28209479177387814`.
- `f_rest_*`: probe 45, then 24, then 9 coefficients (degree 3, 2, 1). The PLY stores them **channel-major** (all R, then G, then B); reorder to interleaved per-basis RGB, as Maya does (lines 132-140).
- v1 renders degree 0 only. `shRest` is kept for the colour path and the viewer.
- Memory: the per-splat footprint is reported. At degree 3 this is 59 floats (≈ 236 B), against 14 for degree 0, which matters at the multi-million-splat scale noted in the original analysis.

**Stage 4, Item 2 — `tests/render/test_splat_ply.cpp`:**
- Write tiny synthetic PLYs in the test (3 splats; degrees 0, 1 and 3) with known values, then round-trip: activations, quaternion order, channel-major → interleaved reordering, and refusal of ASCII or big-endian files.
- A NaN quaternion is repaired and counted.

**Stage 4, Item 3 — degree 1–3 colour (optional, needed only if a real capture is used).** Evaluate SH from the viewing direction `normalize(μ − camPos)` with the constants and sign pattern shared by both donors (`gaussian.vert:31-122`, `shader.vs:39-97`). Test: degree-0 output equals the DC path bit-for-bit, and each band's basis is checked against a direct formula at 6 axis directions.

**Stage 4, Item 4 — real-capture run.** Re-run G1 (and G2 if it passes) on one user-supplied capture. **The asset choice and its licence are the user's decision; nothing is downloaded automatically.**

### Stage 5: Report
`reports/summary.md` covers:
- Headroom per family × distance × density.
- η and PSNR distributions.
- B0 / B1 / model comparison.
- An explicit scope statement, e.g. "measured on bunny-derived splats at 256² and fov 45°".

---

## 5. Definite Acceptance Criteria

1. **Build:** 0 warnings under `/W4` (`nosp_warnings`); all three CTest suites green (four once Stage 4 lands) in the canonical `build/` (`cmake --preset release`).
2. **G0:** every Stage 3 test passes, including 100% frustum parity with `BruteForceIndex` and 0 allocations in `Render`.
3. **G1 decision recorded:** the playground flow ends in exit 0 or exit 4 (never 3) with `verdict.json`. A FAIL with a measured headroom report is an acceptable outcome of this plan.
4. **If G1 passes:** G2 and G3 measured as in §1.3 on held-out and teleport views. The verdict uses the deployed ONNX model's own predictions (rule 9 lint passes).
5. **Viewer:** `nosp_splat_viewer_demo --smoke` exits 0. The interactive run shows the bunny, toggles cutoff modes, and displays the per-frame PSNR readout.
6. **Traceability:** all numbers in the report trace to dataset rows (fingerprinted) or to C++ evaluator output.

---

## 6. Open Decisions & Follow-ups

- **`DEPENDENCIES.md` / `REFERENCES.md` (outside planning write scope, do in the execute pass):**
  - Change the Raylib-Gaussian-Splat-Demo licence from MIT to "none published (read-only reference)".
  - Add `splatview-master` (MIT) and `maya-gaussian-splatting-viewport-plugin-master` (MIT, © 2026 chordee; bundles tinyply, public domain) with their roles from §2.3.
- **Upstream check:** confirm the licence of `antimatter15/splat`, which splatview's shaders and sort derive from. Until then those shader texts are read-only.
- **Projection convention:** the Stage 3 test result decides whether §3.1 finding 1 is a Maya-plugin bug. Record the outcome; do not file anything upstream without the user's approval.
- **Real asset (blocks Stage 4):** the user picks a 3DGS `.ply` and confirms its licence.
- **Thresholds:** the 40 dB floor, 25% headroom and η ≥ 0.70 are proposals. Confirm them before the full run.
- **Follow-up if G1 passes:** `gaussian-splat-depth-slabs`. Predict view-dependent non-overlapping depth slabs; sort within slabs only; measure the reduction in sort work (counted radix passes). Slab overlap from 3σ extents must be resolved by assigning each splat to its zNear slab and proving composite equivalence against the global sort.
- **Follow-up if G2 passes:** GPU path (GL 4.3 SSBO plus compute; rules out macOS), with the cutoff applied in a compute pre-pass. The starting layout is the Maya plugin's `depth.comp` + `sort.comp` (bitonic, MIT). The cutoff becomes a compaction step between depth-key generation and the sort, so culled splats never reach the sort. The donor pads to a power of two (`GaussianRenderer.cpp:63-64, 89-90`; padding indices point at splat 0). Before reuse, verify that the padding depth keys always sort behind real splats and are never drawn.

---

## 7. Execution Log

### 2026-10-16: implementation pass (session 08cd5678; build-only, nothing collected or trained)

- **Landed:** every target file in the header list, plus `include/nosp/render/SplatPly.hpp`. The playground is `playground/33_gaussian_splat_view_culling/`. CMake gained four CTest suites (`splat_cloud`, `splat_rasterizer`, `splat_oracle`, `splat_ply`, all `RUN_SERIAL`), the tool `nosp_splat_datagen` (in `bin/`), and the example `nosp_splat_viewer_demo` (Render Engine). `DEPENDENCIES.md` / `REFERENCES.md` were corrected per §6: the Raylib demo is marked "no licence", and both MIT donors are listed.
- **Verification:**
  - Release build in `build-variants/splat33` is `/W4` clean.
  - `splat_cloud`: 81/81 checks.
  - `splat_ply`: 251/251 checks.
  - `splat_rasterizer`: 10066/10066 checks, 17.7 s. Includes 0 allocations over 100 renders at 50k splats, and 100 % `BruteForceIndex` parity over 256 poses (1,256 splats near-rejected).
  - `splat_oracle`: 40321/40321 checks, 2.9 s.
  - Smoke runs: datagen generate and `--eval` on 2 views; `nosp_splat_viewer_demo --smoke 30` → SMOKE OK.
  - The rule-9 lint is clean, and the integrity lint shows no idea-33 findings.
- **Projection convention (§3.1 finding 1, settled):**
  - The shipped `detail::ProjectSplatCov2D` matches the finite-difference `J W Σ Wᵀ Jᵀ` on 10,000/10,000 seeded splats (worst relative Frobenius error 8.7e-9).
  - The splatview form matches on 10,000/10,000.
  - The Maya plugin form, transcribed literally, matches on only 66/10,000. Its 2×2 block has no perspective term, so this is a transposition in `gaussian.vert`, not a misreading.
  - Nothing was filed upstream (owner decision).
- **Deviations from this plan (from the opus conformity audit, REVISE: 3 major + 9 minor, all fixed):**
  1. `splat_dataset.csv` also stores the absolute cutoffs `z_scalar` and `z_grid_00..63`. Eval replays the oracle from these, and `DenormalizeCutoff` is conservative (never below the `z` that produced `t`). The reason: the `t` round trip could land a few ULPs nearer than the station and drop that station's own splat.
  2. **Grid oracle.** Cells with no visible content in the full render keep the scalar cutoff, so grid ⊇ scalar still holds and no render is spent on them. Covered cells are found by bisection over the stations, which assumes PSNR is monotone in one cell's cutoff. If the final whole-image check fails, the grid falls back to the scalar (`SplatOracleResult::gridFellBackToScalar`). The plan's "greedy over the same stations" walk was up to 64×64 renders per view.
  3. **Viewer.** The conic is drawn as a screen-space quad from the CPU eigen-axes (rlgl `RL_QUADS` + texcoords) instead of through `rlNormal3f`. The oracle runs only at startup and on `O`, the one allocating action; the per-frame path does not allocate.
  4. **B1.** `b1_ring` in `--eval` is the previous held-out prediction row. Fibonacci-adjacent view ids are not spatial neighbours, so this baseline is teleport-like and G3 is gated on `b1_teleport` only. A smooth ring-path B1 is a recorded follow-up.
  5. **Trainer margin.** The trainer adds the conformal margin, giving `clamp(sigmoid + δ, 0, 1)`, because a larger `t` is a farther and therefore safer cutoff. Stage 2 Item 7 wrote this as `t − δ`; that matches the safety intent only under the opposite sign convention.
- **Next:** `splat-idea33-full-run` (high priority): run `--quick`, then `--full` with owner approval and threshold confirmation.
