# Implementation Plan: Oracle Integrity, Code Robustness & Headroom Verification

**Feature Name:** `oracle-integrity-and-headroom-verification`  
**Plan Status:** 🟡 Planned  
**Target Files:**  
- `include/nosp/spatial/PartitionerGradientLabeler.hpp`  
- `src/spatial/PartitionerGradientLabeler.cpp`  
- `include/nosp/spatial/OptimalSliceEvaluator.hpp`  
- `src/spatial/OptimalSliceEvaluator.cpp`  
- `include/nosp/spatial/SplitConstrainedBuilder.hpp`  
- `src/spatial/SplitConstrainedBuilder.cpp`  
- `tests/spatial/test_partitioner_gradient_labeler.cpp`  
- `tests/spatial/test_oracle_integrity.cpp` (new)  
- `CMakeLists.txt`  

**Architectural References:**  
- `.ignore/design_intent.md` §1.2 (Fair comparison, measurement ground truth, non-unique optima), §1.3 (Measured view-depth headroom status)  
- `.ignore/architectural_solution.md` §3.1 (Optimal split metric extraction, cost objective function $C(slice \mid pose)$)  
- `.agents/AGENTS.md` (Zero-allocation in query loops, fairness & oracle parity, strict RAII, `nosp::spatial` namespace)  

---

## 1. Problem Statement & Scope

### 1.1 Problem Statement
The NOSP spatial partition oracle measures headroom over static baselines and provides ground-truth labels for downstream machine learning models (Model 1, Model 2, Model 4, Model 5). An audit of `PartitionerGradientLabeler` and `OptimalSliceEvaluator` revealed several critical vulnerabilities:
1. **Unsigned Integer Underflow:** In repeat-query bookkeeping (`bookRepeats`), decrements on unsigned `uint64_t` counters (`--out.cullNodeTests`, `out.cullObjectTests -= duplicates`, `--out.rayNodeTests`) can wrap to $\approx 1.84 \times 10^{19}$ if a tree is a leaf, has early-outs, or does not execute the assumed root/object tests.
2. **Brittle Exact Float Equality:** Comparing ray segment hits (`hit.t != segmentHitT`) using exact floating-point equality triggers false `rayHitMismatches` due to 1-ULP arithmetic drift across disparate tree layouts.
3. **Planar Degeneracy in `ApplyLookOffset`:** View orientation offset tilts the view vector using chained rotations about the same axis, restricting samples to a 1D great circle rather than sweeping a 2D azimuth cone, and suffers from pole flipping.
4. **Loose Slice Range Intervals:** Relying on bounding-sphere projections causes overly wide depth intervals on elongated geometry, diluting candidate density and introducing degenerate one-sided planes when the camera penetrates the sphere.
5. **Winner's Curse & Selection Bias:** Taking the argmin over dozens or hundreds of candidate splits scored on noisy ray samples induces an optimistic bias.
6. **Hardware-Uncalibrated Proxy Cost:** The linear cost model $C = C_t \cdot N_{\text{box}} + C_i \cdot N_{\text{tri}}$ with static weights ($C_t=1.0, C_i=1.2$) ignores branch divergence, cache misses, and SIMD effects, and has not been verified via $C_i/C_t$ sensitivity sweeps.
7. **Potential Builder Asymmetry:** If the forced-root builder (`SplitConstrainedBuilder`) has different partitioning heuristics or leaf binning than the unconstrained SAH baseline, reported headroom could be an artifact of the builder rather than view-dependent spatial partitioning.

### 1.2 Goals & Non-Goals
- **Goals:**
  - Eliminate all unsigned underflow risks via checked subtractions, clamping, and debug assertions.
  - Fix `hit.t` comparisons using relative epsilon tolerances.
  - Implement genuine cone-based azimuth rotations in `ApplyLookOffset` with robust pole handling.
  - Implement tight OBB-projected view-depth interval calculation.
  - Add an automated SAH-root control check verifying 0.00% headroom when forcing the SAH's own split.
  - Add held-out ray evaluation to measure and report winner's-curse optimistic bias.
  - Add $C_i/C_t$ sensitivity sweeps and hardware nanosecond calibration benchmarks.
- **Non-Goals:**
  - Replacing the entire BVH traversal kernel with GPU hardware ray tracing (this audit focuses on CPU traversal oracle integrity).
  - Mutating frozen schema binary formats on disk (all fixes preserve backwards binary compatibility).

---

## 2. Architectural Principles & Invariants

1. **Zero Heap Allocations in Per-Pose Queries:**  
   All scratch buffers, temporary arrays, and ray sets are allocated during `ReserveScratch` and reused across poses.
2. **Defensive Arithmetic:**  
   Never perform raw decrements or subtractions on unsigned metrics without either prior branch assertions or checked saturation/clamping:
   $$\text{val} = (\text{val} \ge \Delta) ? (\text{val} - \Delta) : 0$$
3. **Epsilon-Tolerant Float Comparisons:**  
   Float hit distances are compared with relative tolerance:
   $$|t_1 - t_2| \le \epsilon_{\text{rel}} \cdot \max(1.0, |t_1|, |t_2|), \quad \epsilon_{\text{rel}} = 10^{-4}$$
4. **Oracle Parity Verification:**  
   All structural candidates must yield identical visible sets or closest ray hits within tolerance. Any mismatch invalidates dataset export.

---

## 3. Baseline & Audit State

- `src/spatial/PartitionerGradientLabeler.cpp:386`: `--record.counts[...].rayNodeTests` runs without underflow assertion.
- `src/spatial/PartitionerGradientLabeler.cpp:436-437`: `--out.cullNodeTests` and `out.cullObjectTests -= duplicates` perform unchecked subtractions on `std::uint64_t`.
- `src/spatial/PartitionerGradientLabeler.cpp:374`: `else if (hit.t != segmentHitT)` uses exact `!=` comparison.
- `src/spatial/PartitionerGradientLabeler.cpp:137-138`: Rotations in `ApplyLookOffset` rotate about `axis` twice instead of sweeping about `forward`.
- `src/spatial/PartitionerGradientLabeler.cpp:203-206`: `centerDepth ± sceneRadius_` uses bounding sphere rather than exact projected oriented interval.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Robust Arithmetic Interfaces
- **Stage 1, Item 1: Checked Subtraction & Saturation Helpers**
  In `include/nosp/Core.hpp` or internal namespace in `PartitionerGradientLabeler.hpp`:
  ```cpp
  [[nodiscard]] constexpr std::uint64_t SaturatingSub(std::uint64_t val, std::uint64_t sub) noexcept {
      return (val >= sub) ? (val - sub) : 0ULL;
  }
  ```
  Ensure all counter arithmetic utilizes saturating logic accompanied by debug assertions (`NOSP_ASSERT(val >= sub)`).
- **Stage 1, Item 2: Float Tolerance & Parity Contract**
  Define `kRayHitDistanceEpsilon = 1e-4f` for closest hit verification across tree variants.
- **Stage 1, Item 3: Look Offset Frame Specification**
  Update `ApplyLookOffset` contract to specify true spherical cone rotation:
  $$\vec{d}_{\text{tilted}} = \cos(\theta)\vec{f} + \sin(\theta)\left(\cos(\phi)\vec{r} + \sin(\phi)\vec{u}\right)$$
  where $\vec{f}$ is forward, and $\{\vec{r}, \vec{u}\}$ forms an orthonormal basis in the plane perpendicular to $\vec{f}$.
- **Stage 1, Item 4: OBB Depth Range Interval Helper**
  Add `ComputeProjectedDepthInterval(const BoundingBox& box, Vector3 eye, Vector3 forward, float& nearDepth, float& farDepth)` to project the 8 AABB/OBB corners onto the forward axis.

### Stage 2: Core Algorithm & Arithmetic Hardening
- **Stage 2, Item 1: Counter Underflow Hardening in `LabelPose`**
  In `PartitionerGradientLabeler.cpp`:
  - Protect `bookRepeats` ray node tests:
    ```cpp
    for (std::uint32_t slot = 0; slot < slots; ++slot) {
        auto& c = record.counts[segment.cell * slots + slot];
        NOSP_ASSERT(c.rayNodeTests > 0);
        c.rayNodeTests = SaturatingSub(c.rayNodeTests, 1);
    }
    ```
  - Protect `cullNodeTests` and `cullObjectTests`:
    ```cpp
    if (activeSeen > 0) {
        NOSP_ASSERT(out.cullNodeTests > 0);
        out.cullNodeTests = SaturatingSub(out.cullNodeTests, 1);
    }
    NOSP_ASSERT(out.cullObjectTests >= duplicates);
    out.cullObjectTests = SaturatingSub(out.cullObjectTests, duplicates);
    ```
- **Stage 2, Item 2: Float Tolerance & Mismatch Filtering**
  Replace exact float comparison with:
  ```cpp
  const float diff = std::abs(hit.t - segmentHitT);
  const float tol = kRayHitDistanceEpsilon * std::max(1.0f, std::max(hit.t, segmentHitT));
  if (diff > tol) {
      ++record.rayHitMismatches;
  }
  ```
  In dataset export routines, assert `record.rayHitMismatches == 0`.
- **Stage 2, Item 3: Correct Azimuth Cone Rotation in `ApplyLookOffset`**
  Reconstruct the orthogonal frame $\{\vec{f}, \vec{r}, \vec{u}\}$ from `forward` and `camera.up`. If collinear with up, use fallback basis. Apply tilt $\theta = \text{offsetDeg}$ and roll azimuth $\phi = 2\pi \cdot (\text{azimuthIdx} / \text{azimuths})$ to generate the cone view vector.
- **Stage 2, Item 4: Tight Projected Depth Range & Camera-in-Mesh Filter**
  Use corner projection on `bucket_.DomainBounds()` to compute tight $[\text{sliceNear}, \text{sliceFar}]$. If eye is within the mesh bounds or $t_{\text{near}} \le 0$, flag pose as `insideMesh` or degenerate, bypassing training label generation.
- **Stage 2, Item 5: SAH-Root-Forced 0% Headroom Control**
  Implement validation check in `tests/spatial/test_oracle_integrity.cpp`: extract the root split plane chosen by standard unconstrained SAH BVH, pass that plane to `SplitConstrainedBuilder::BuildWithSplit`, and verify that the resulting tree yields exactly 0.00% headroom delta (within $\pm 0.01\%$) compared to the unconstrained SAH tree.
- **Stage 2, Item 6: Winner's Curse & Held-Out Ray Evaluation**
  Provide an evaluation routine `EvaluateWinnerOnHeldOutRays`:
  1. Determine winning split candidate using primary $M \times M$ grid with seed $S_1$.
  2. Re-traverse the winning candidate and the baseline on an independent jittered ray set with seed $S_2$.
  3. Compute and report the optimistic bias gap: $\Delta_{\text{bias}} = C_{\text{heldout}}(winner) - C_{\text{train}}(winner)$.
- **Stage 2, Item 7: $C_i/C_t$ Sensitivity Sweep & Nanosecond Calibration**
  1. Add CLI/test utility to sweep $C_i/C_t \in [0.5, 3.0]$ in steps of 0.25 and count label flip percentage.
  2. Microbenchmark average traversal ns for `boxTests` vs `triTests` on the target CPU architecture to calibrate the effective cost ratio.

### Stage 3: Verification, Unit Testing & Acceptance Gates
- **Stage 3, Item 1: Underflow Adversarial Test (`U`, `N`)**
  In `test_oracle_integrity.cpp`, construct a mock tree with a single leaf and early-outs; verify that `bookRepeats` never underflows `uint64_t` counters and asserts or saturates gracefully.
- **Stage 3, Item 2: Float Tolerance Parity Test (`U`)**
  Generate synthetic rays that hit near triangle edges where bounding boxes differ by $10^{-6}$; verify that `rayHitMismatches` stays 0 under epsilon comparison.
- **Stage 3, Item 3: Azimuth Cone Coverage Test (`U`)**
  Verify that for a fixed non-zero `offsetDeg`, sweeping `azimuthIdx` from $0$ to $N-1$ yields camera targets forming an exact circle on the sphere with constant radius and uniform angular spacing.
- **Stage 3, Item 4: SAH Control Zero Headroom Parity (`G`)**
  Run unconstrained SAH vs SAH-forced root on Stanford Bunny across 64 poses; verify mean headroom difference is $< 0.05\%$.
- **Stage 3, Item 5: Winner's Curse Gap Report (`E`)**
  Run held-out ray evaluation across the 512-pose canonical Stanford Bunny dataset; log the median and 95th percentile selection bias gap.
- **Stage 3, Item 6: Zero-Allocation Guard (`NOSP_EXPECT_NO_ALLOC`)**
  Verify that after scratch reservation, `LabelPose` performs zero dynamic memory allocations.

---

## 5. Definite Acceptance Criteria

1. **Zero Unsigned Underflow:** No combination of leaf tree layouts, empty cells, or duplicate frustum queries triggers counter wrap under debug or release builds.
2. **Deterministic Parity:** `rayHitMismatches` equals 0 across all valid structure entrants on the Stanford Bunny test suite.
3. **Accurate Geometry:** `ApplyLookOffset` covers a symmetric cone with angular error $< 10^{-5}$ radians.
4. **Control Parity Gate:** SAH-forced root matches unconstrained SAH within $\pm 0.05\%$ traversal cost.
5. **Winner's Curse Quantified:** Optimistic selection bias is measured and recorded in benchmark telemetry.
6. **Compiler Quality:** 0 warnings under MSVC `/W4` and GCC/Clang `-Wall -Wextra -Wpedantic`.
