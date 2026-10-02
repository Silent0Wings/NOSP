# Implementation Plan: Viewpoint Metric Profiler

> **Component:** `viewpoint-metric-profiler` | **Difficulty:** Hard | **Effort:** High  
> **Source Target:** `src/camera/ViewpointMetricProfiler.cpp`, `include/nosp/camera/ViewpointMetricProfiler.hpp`, `tests/camera/test_viewpoint_metric_profiler.cpp`  
> **Traceability Root:** [todo.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md#L336-L347), [todo_camera_rig.md](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo_camera_rig.md#L47), [architectural_solution.md](file:///c:/Users/silent/Github/NOSP-/.ignore/architectural_solution.md) (§3.1)  
> **Status:** 🟢 Approved Plan  

---

## 1. Executive Summary & Design Intent

The `viewpoint-metric-profiler` module quantifies the spatial partitioning quality of candidate bounding volume hierarchies (BVHs) from the exact perspective of a camera pose. It produces deterministic, zero-allocation metrics—including primary traversal cost $C = C_t \cdot N_{\text{box}} + C_i \cdot N_{\text{tri}}$, ray overdraw, max depth, hit coverage, and child AABB view-overlap—used to evaluate ground-truth split choices for dataset generation.

---

## 2. API Contract & Data Structures

```cpp
// include/nosp/camera/ViewpointMetricProfiler.hpp
#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::camera {

/// Profiler parameters and scoring configuration.
struct ViewpointProfilerConfig {
    std::uint32_t gridResolution = 64;   ///< M x M ray grid density (default 64x64 = 4096 rays)
    float         aspectRatio    = 1.0f;  ///< Viewport aspect ratio (width / height)
    float         ct             = 1.0f;  ///< Cost weight per box test
    float         ci             = 1.2f;  ///< Cost weight per triangle test
    std::uint32_t jitterSeed     = 0;     ///< 0 = pixel center; >0 = deterministic sub-pixel jitter
};

/// Ground-truth viewpoint rendering and spatial metric profile.
struct ViewpointMetrics {
    double        primaryCost      = 0.0;  ///< C = Ct * boxTests + Ci * triTests
    std::uint64_t boxTests         = 0;    ///< Total AABB box intersection evaluations
    std::uint64_t triTests         = 0;    ///< Total triangle intersection evaluations
    std::uint32_t maxDepth         = 0;    ///< Maximum traversal stack depth reached
    std::uint32_t hitCount         = 0;    ///< Number of rays hitting at least one primitive
    float         hitCoverage      = 0.0f; ///< Fraction of total rays hitting scene geometry
    std::uint32_t childOverlapRays = 0;    ///< Rays intersecting both left and right child AABBs of root split
    float         childAreaRatio   = 0.0f; ///< Surface area ratio of child bounding boxes
};

class ViewpointMetricProfiler {
public:
    /// Headless ray grid generation: unprojects an M x M grid of pixel-center camera rays
    /// using inverse View-Projection matrix math (zero Raylib windowing call dependencies).
    static void GenerateRayGrid(const Camera3D& camera,
                                std::uint32_t gridResolution,
                                float aspectRatio,
                                std::vector<Ray>& outRays,
                                std::uint32_t jitterSeed = 0);

    /// Profile a candidate FlatBVH over a pre-generated ray grid.
    /// Operates with zero heap allocations during execution:
    /// \p outHits is caller-owned scratch with rays.size() entries (rules
    /// L1-L4 in section 2.2) — TraceRaySet fills it per ray, and hit
    /// coverage / child-overlap derive from it without any profiler-side
    /// allocation.
    [[nodiscard]] static ViewpointMetrics ProfileViewpoint(
        const nosp::spatial::FlatBVH& bvh,
        std::span<const nosp::spatial::Triangle> tris,
        std::span<const Ray> rays,
        std::span<nosp::spatial::RayHit> outHits,
        const ViewpointProfilerConfig& config = {});
};

} // namespace nosp::camera
```

### 2.1 Delegation contract (audit R3)

`ProfileViewpoint` performs NO traversal of its own: it forwards `rays` +
`tris` + `bvh` to the audited `nosp::spatial::TraceRaySet`
(TraversalKernel.hpp) with a per-ray `RayHit` output span, then folds the
returned `TraversalStats` {boxTests, triTests, maxDepth} into
`ViewpointMetrics` and computes `primaryCost = ct*boxTests + ci*triTests`
(frozen contract, arch §3.1 / todo L345). Auxiliary terms derive from the
same per-ray `RayHit` array (hit coverage) plus one root-child box-pair
pass (overlap, area ratio).

### 2.2 Ray-cache lifetime & zero-allocation rules (audit R2)

| Rule | Contract |
|------|----------|
| L1 | `GenerateRayGrid` writes into a **caller-owned** `std::vector<Ray>&`; the profiler never allocates, resizes, or owns the grid. The caller `reserve()`s once per view (M² entries). |
| L2 | The grid is generated **once per camera view** and reused across ALL candidate BVH evaluations, passed as `std::span<const Ray>` (non-owning, no copy). |
| L3 | The backing vector must outlive every `ProfileViewpoint` call that borrows it and must not be mutated in between; the span is valid only for the duration of one call (call does not retain it). |
| L4 | `ProfileViewpoint` performs **zero heap allocations**: the `RayHit` scratch span is caller-provided (M² entries), `TraversalStats` and `ViewpointMetrics` are return/POD values, and `TraceRaySet` itself is allocation-free (audited kernel). |
| L5 | Determinism: identical (`bvh`, `tris`, `rays`, `config`) → bit-identical `ViewpointMetrics`; jitter uses only its own seed, never global RNG state. |

Config validation: `gridResolution` clamped to [16, 128] (audit
assumption M ∈ [16,128], default 64); `aspectRatio`/weights must be finite;
invalid input → logged + empty-grid return (repo validation style).

---

## 3. Headless Unproject Matrix Math

To operate headlessly without active OpenGL context or Raylib window calls (`GetScreenToWorldRay` prohibited):

1. **View Matrix $V$:**
   $$\text{Forward} = \text{Normalize}(T - C)$$
   $$\text{Right} = \text{Normalize}(\text{Forward} \times U)$$
   $$\text{Up} = \text{Right} \times \text{Forward}$$
   Construct $4 \times 4$ LookAt matrix $V$ from camera `position` $C$, `target` $T$, and `up` $U$.

2. **Projection Matrix $P$:**
   Perspective matrix with $\theta_{\text{fovy}}$, aspect ratio $A$, $z_{\text{near}} = 0.01$, $z_{\text{far}} = 1000.0$.

3. **Inverse View-Projection Matrix:**
   $$M_{\text{inv}} = (P \times V)^{-1}$$
   **Convention (frozen):** Raylib matrices are **column-major** with
   column-vector convention, i.e. $P \times V$ means apply $V$ first, then
   $P$. $M_{\text{inv}}$ is computed by closed-form 4×4 inversion in
   `double` (no Raylib `MatrixInvert` call — repo R6: math core stays
   raylib-function-free), then applied in `float` at the end.

4. **Ray Generation ($i, j \in [0, M)$):**
   $$\text{sub}_x = \text{jitter}_x(i, j, \text{seed}), \quad \text{sub}_y = \text{jitter}_y(i, j, \text{seed})$$
   $$u = \frac{i + 0.5 + \text{sub}_x}{M} \cdot 2.0 - 1.0$$
   $$v = 1.0 - \frac{j + 0.5 + \text{sub}_y}{M} \cdot 2.0$$
   Unproject the near-plane point $P_n = M_{\text{inv}} \cdot (u, v, -1, 1)$
   and far-plane point $P_f = M_{\text{inv}} \cdot (u, v, 1, 1)$
   (w-divide after the transform):
   $$O = \frac{P_n.xyz}{P_n.w}, \qquad D = \operatorname{normalize}\!\left(\frac{P_f.xyz}{P_f.w} - O\right)$$
   $O$ sits on the near plane ($z_{\text{near}} = 0.01$); rays are
   direction-normalized (the kernel's slab test is parameterized on $D$
   itself). Row $j$ runs top→bottom ($v$ starts at +1) so the grid matches
   image-space orientation.

---

### 3.1 Auxiliary metric definitions (todo L344 — precise, logged not optimized)

- **`hitCount` / `hitCoverage`**: count of per-ray `RayHit.t >= 0` from the
  `TraceRaySet` output; `hitCoverage = hitCount / M²`.
- **`childOverlapRays`**: rays whose OBB/slab test intersects BOTH root
  child boxes. Root children are `bvh.nodes[root.leftOrFirst]` and
  `[root.leftOrFirst + 1]` (kernel adjacency contract); tested directly
  with the kernel's `detail::SlabTestInv` on the same `rays` — a second
  O(M²) pass, no traversal, no allocation. Trees with < 2 nodes report 0.
- **`childAreaRatio`**: `SA(left) / (SA(left) + SA(right))` with
  `MeshSplitter::SurfaceArea`; 0.0 for degenerate/single-node trees.
  (Ratio form is frozen here because §3.1 arch keeps overlap terms as
  logged auxiliaries — the value feeds the evaluator, not the minimizer.)

---

## 4. Normative Test Matrix

| ID | Test Case | Target / Condition | Verification Method |
|---|---|---|---|
| T1 | `single-leaf-anchor` | Unsplit single-leaf BVH ($N_{\text{tri}}=100$, 4096 rays). **Precondition:** the leaf box must enclose the whole ray set (e.g. AABB up to $z_{far}$ covering the frustum) — assert `hitCount == 4096` FIRST; exact counts only hold when every ray enters the box | `boxTests == 4096` (root popped once per ray, miss still counts), `hitCount == 4096`, `triTests == 409600` (= hitCount×100 — kernel tests the full leaf, no per-prim early-out), `cost == 4096*1.0 + 409600*1.2` |
| T2 | `headless-unproject-accuracy` | Center ray points directly from camera position to target | Angle between center ray direction and $(T-C)$ vector $< 10^{-5}$ rad |
| T3 | `jitter-determinism` | Seeded jitter grid generation | Byte-identical `outRays` across repeated calls with same seed |
| T4 | `zero-allocation-guarantee` | `ProfileViewpoint` execution loop | Zero heap allocations (`new`/`malloc`) during profiling pass |
| T5 | `performance-budget` | 150 candidate BVHs evaluated against $64 \times 64$ grid | Total runtime $< 1.0$ s per view per core |
| T6 | `metric-determinism` (tracker done-when) | Same (bvh, tris, rays, config) profiled twice; also across two freshly generated identical ray grids | `memcmp`-equal `ViewpointMetrics` (all fields bit-identical) |
| T7 | `auxiliary-metrics` | Hand-built 3-node BVH (root + 2 leaf children) under a known ray set | `hitCount`/`hitCoverage` match manual per-ray oracle; `childOverlapRays` equals manual double-slab count; `childAreaRatio` in [0,1] and equals SA formula on a hand-computed box pair; single-node tree → overlap 0, ratio 0 |
| T8 | `ray-cache-contract` (L2/L4) | One `GenerateRayGrid` call reused for 150 `ProfileViewpoint` calls | Grid vector capacity unchanged after generation; allocation counter flat across all 150 profiling calls (caller-side `RayHit` span reused too) |

---

## 5. Execution Steps

1. [ ] Implement `include/nosp/camera/ViewpointMetricProfiler.hpp` (structs + lifetime rules from §2).
2. [ ] Implement `src/camera/ViewpointMetricProfiler.cpp`: headless unproject (§3, closed-form inverse, no Raylib matrix calls), aux metrics (§3.1), `ProfileViewpoint` delegating to `TraceRaySet` (§2.1).
3. [ ] Add `tests/camera/test_viewpoint_metric_profiler.cpp` (T1–T8) and wire `nosp_profiler_tests` + CTest in `CMakeLists.txt` (own `main()`, house pattern).
4. [ ] Run full `ctest` — all suites green; verify budget T5 in Release.
5. [ ] Tick tracker sub-tasks (`camera-ray-grid-generator`, `ray-grid-cache`, `ray-box-traversal-counter`, `auxiliary-metrics`, `viewpoint-cost-scoring`, `profiler-tests`) and plan checkboxes.

**Gate (audit action item 2):** re-audit this plan to 100% BEFORE writing any C++ source.
