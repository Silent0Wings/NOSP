# Implementation Plan: Extent-Aware View-Depth Classification in `NOSPNeuralIndex`

**Feature Name:** `neural-index-center-proxy-classification`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp` (new `ClassifyViewDepthBox`, allocation-free)
- `include/nosp/spatial/NOSPNeuralIndex.hpp`, `src/spatial/NOSPNeuralIndex.cpp` (`RecomputeViewDepth`: box-based partition replaces the center proxy; `depthProxies_` retired)
- `tests/spatial/test_nosp_neural_index.cpp` (straddle policy, parity, zero-alloc, tightness)
- `tests/spatial/test_view_aligned_splitter.cpp` (box classifier unit tests)
- `.ignore/benchmark_results/neural_index_extent_classification.md` (new: measured tightness and query cost on the bunny-instances scene)
**Architectural References:**
- Backlog entry: `neural-index-center-proxy-classification` — `.ignore/todo/todo_spatial_splitting.md` (no master line until this plan; mirror added with it)
- Sign convention authority: `include/nosp/spatial/MeshSplitter.hpp` `SplitPlane::Oriented` block ($\mathbf{n} = -\hat{\mathbf{v}}$, $h(x) = d_{\text{split}} - z(x)$, $h \ge 0$ is NEAR)
- `.ignore/architectural_solution.md` §3.4 (`NOSPNeuralIndex` prunes sub-trees by camera pose) and §3.5 (shared exact AABB–frustum test, visible-set parity)
- Measured status of view-aligned root splits: `.ignore/design_intent.md` §1.3 (root-level traversal reduction is NOT supported; a view-aligned cut must be justified on ordering/early-Z grounds, which is what this entry's near/far split is for)
- Gameable metric warning: `box-test-metric-is-gameable` in `.ignore/todo/todo.md`
- Concurrent plan on the same class: `.ignore/implementation/plan_neural_index_real_predictor.md` (injected predictor; sequence after it or rebase on it)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`NOSPNeuralIndex::RecomputeViewDepth()` feeds `PartitionTrianglesViewDepth` one degenerate triangle per object placed at the object's box **center** (`MakeCenterProxy`), so an object is assigned NEAR or FAR by a single point. An object whose box straddles the plane lands wholly on the side its center falls. Oracle parity is unaffected (the cull boxes are recomputed tight from the real boxes and both children are tested), but the partition quality is: a straddler on the FAR side is ordered after objects that lie entirely behind its front face, which defeats the front-to-back / early-Z purpose of the near/far split, and the NEAR and FAR child boxes overlap more than they must.

### 1.2 Goals
- Classify each instance by where its **box** lies relative to the plane: fully NEAR, fully FAR, or straddling.
- Decide and document one straddle policy, with the reason stated in the sign-convention terms of `MeshSplitter.hpp`.
- Keep 100 % visible-set parity with `BruteForceIndex`, zero allocations in `Query()`, and the constant buffer set after `Build()`.
- Measure, on real data, whether the extent-aware split tightens the child boxes and reduces counted frustum work, with the gate fixed before the run.

### 1.3 Non-Goals
- No change to `PartitionTrianglesViewDepth` or `ClassifyViewDepthPoint` (frozen triangle partitioner; the labeler and dataset depend on them).
- No duplication of an instance into both children (keeps `nearCount + farCount == N`, the conservation fact every parity argument rests on).
- No claim about root-level traversal reduction (retired by `design_intent.md` §1.3); the measured quantity here is child-box tightness and counted frustum tests of the *index*, not ray traversal.

## 2. Architectural Principles & Golden Rules
- **One sign convention:** every inequality below is written in $h(x) = d_{\text{split}} - z(x)$ terms and cross-references `SplitPlane::Oriented`; no second formula is introduced.
- **Conservation:** every instance lands in exactly one child; the union of the children is the full object set.
- **Zero allocation after `Build()`:** the box classifier is a pure function over an AABB; `depthIndices_` is the only scratch, sized in `Build()`.
- **Parity is a hard gate, box tests are informational:** box-test counts are gameable (`box-test-metric-is-gameable`); the hard gates are parity, conservation and zero allocation. Tightness and counted tests are reported with N and median, never used to pass/fail silently.
- **Real data for every reported number:** the bunny-instances scene already benchmarked by `neural_index_demo_bunny_instances` and the dataset pose set; synthetic boxes only for unit tests of the classifier's arithmetic.

## 3. Already-Implemented / Baseline State
- `src/spatial/NOSPNeuralIndex.cpp:48-60` `MakeCenterProxy` and the comment stating the center-only limitation; `RecomputeViewDepth()` (around line 235-290) partitions proxies, then rebuilds `boundsNear_`/`boundsFar_` tight from the real boxes and publishes them as `viewPartition_.stats.leftBox/rightBox`.
- `include/nosp/spatial/NOSPNeuralIndex.hpp:120-140` members: `depthProxies_` (one `Triangle` per object), `depthIndices_`, `viewInterval_`, `viewPartition_`, `boundsNear_`, `boundsFar_`.
- `include/nosp/spatial/ViewAlignedSplitter.hpp`: `ComputeViewDepthInterval(camera, bounds)` projects the 8 corners of a box onto the view axis (the exact operation a box classifier needs), `ClassifyViewDepthPoint(interval, t, point)`, `BuildViewDepthSplit(interval, t)`, `ClampViewDepthT`, `ViewDepthSide {Near, Far}`.
- `tests/spatial/test_nosp_neural_index.cpp`: `TestViewDepthSetParityWithOracle`, `TestViewDepthNearFirstOrdering`, `TestViewDepthSliderAndDegeneratePaths`, `TestViewDepthDynamicUpdate`, `TestViewDepthZeroAllocationQuery` — the invariants that must survive unchanged; no test today constructs a straddling box and asserts its side.
- Real-data scene and benchmark: `.ignore/benchmark_results/neural_index_demo_bunny_instances.md` (bunny instances, counted queries); `CountedFrustumQuery.hpp` provides the counted kernel.

## 4. Staged Implementation Breakdown

### Stage 1: Box Classifier Contract
- **Stage 1, Item 1:** Add to `ViewAlignedSplitter.hpp`:
  ```cpp
  enum class ViewDepthBoxSide : std::uint8_t { Near = 0, Far = 1, Straddle = 2 };
  struct ViewDepthBoxExtent { float zMin; float zMax; }; // depth of the box along the view axis
  [[nodiscard]] ViewDepthBoxExtent ProjectBoxDepth(const ViewDepthInterval& interval, const BoundingBox& box) noexcept;
  [[nodiscard]] ViewDepthBoxSide ClassifyViewDepthBox(const ViewDepthInterval& interval, float tDepth, const BoundingBox& box) noexcept;
  ```
  Math: with $\hat{\mathbf{v}}$ the view forward, $\mathbf{c}$ the box center and $\mathbf{e}$ its half-extents, $z(\mathbf{x}) = (\mathbf{x} - \mathbf{p}_{\text{cam}}) \cdot \hat{\mathbf{v}}$ and
  $$z_{\min} = z(\mathbf{c}) - \sum_j |\hat{v}_j| e_j, \qquad z_{\max} = z(\mathbf{c}) + \sum_j |\hat{v}_j| e_j,$$
  which equals the min/max over the 8 corners (same identity the shared AABB–frustum test uses). With $d_{\text{split}} = \text{interval.DepthAt}(t)$: fully NEAR iff $h(z_{\max}) = d_{\text{split}} - z_{\max} \ge 0$; fully FAR iff $h(z_{\min}) < 0$; otherwise Straddle. A point box ($\mathbf{e} = 0$) must reproduce `ClassifyViewDepthPoint` exactly (ties on the plane are NEAR) — this is the unit-test identity that pins the two functions together.
- **Stage 1, Item 2:** Degenerate interval (`interval.degenerate`) or non-finite box → `Near` (mirrors `PartitionTrianglesViewDepth`'s "all NEAR, nothing dropped" contract); NaN `tDepth` goes through `ClampViewDepthT` first.
- **Stage 1, Item 3:** Document the straddle policy decision on `ClassifyViewDepthBox` (Stage 2 decides it) so the header is the single source.

### Stage 2: Straddle Policy (decide, then implement)
- **Stage 2, Item 1:** Options, each with its consequence written out:
  - **(A) Straddle → NEAR (recommended):** a straddler's front part is at depth $z_{\min} < d_{\text{split}}$, i.e. in front of every fully-FAR object, so visiting it in the NEAR pass preserves a valid front-to-back order of *whole objects*; the NEAR box grows by the straddler's far part, the FAR box is as tight as possible. Deterministic, conservation holds.
  - **(B) Straddle → larger-overlap side:** tighter on average but orders a mostly-far straddler after objects entirely behind its front face; breaks the early-Z argument.
  - **(C) Straddle → both children with stamp dedup:** `stamps_` already dedups, but `nearCount + farCount == N` breaks and every parity/conservation test and `GetNearCount/GetFarCount` semantics change; rejected.
  Record (A) as the decision unless the Stage 3 measurement shows (B) tightens the FAR box by a margin that matters and the ordering loss is acceptable — the decision and its evidence go in this plan's Execution Status.
- **Stage 2, Item 2:** Implement in `RecomputeViewDepth()`: build the identity permutation in `depthIndices_`, partition it in place by `ClassifyViewDepthBox` (Near or Straddle → NEAR range, Far → FAR range; `std::partition` semantics as the triangle partitioner, deterministic), compute `boundsNear_`/`boundsFar_` tight from the real boxes in one pass, fill `viewPartition_` (`stats.leftCount/rightCount`, `leftBox/rightBox`, `plane = BuildViewDepthSplit`, `tDepth`, `splitDistance`, `degenerate`). Retire `depthProxies_` and `MakeCenterProxy`; keep the buffer set constant (only `depthIndices_` remains, sized in `Build()`).
- **Stage 2, Item 3:** Expose `GetStraddleCount()` (count of instances classified Straddle, placed per policy) so tests and the benchmark can report how often the policy mattered; it is computed in the same pass, no extra buffer.

### Stage 3: Verification, Parity & Measurement
- **Stage 3, Item 1:** Unit tests in `test_view_aligned_splitter.cpp`: (a) point-box identity with `ClassifyViewDepthPoint` over a grid of depths including the exact plane; (b) a box with $z_{\min} < d_{\text{split}} < z_{\max}$ is Straddle, shifting it by $\pm(z_{\max}-z_{\min})$ makes it fully Far/Near; (c) rotated cameras (the $\sum |\hat v_j| e_j$ term) against brute-force 8-corner projection, bit-exact.
- **Stage 3, Item 2:** `test_nosp_neural_index.cpp`: add `TestViewDepthStraddlePolicy` — a scene with boxes fully near, fully far and straddling; assert the side per policy, `nearCount + farCount == N`, `GetStraddleCount()`, and that `boundsFar_` excludes every straddler under (A). Keep every existing view-depth test green unchanged; `TestViewDepthZeroAllocationQuery` stays delta-based and must report 0.
- **Stage 3, Item 3:** Oracle parity (`tight-child-box-audit`): the existing `TestViewDepthSetParityWithOracle` plus the 1,024-pose sweep pattern of `oracle-parity-trajectory-families` over the bunny-instances scene, asserting 100 % visible-set parity with `BruteForceIndex`, zero leaks, zero duplicates, at sliders $t \in \{0.05, 0.25, 0.5, 0.75, 0.95\}$.
- **Stage 3, Item 4:** Measurement (gate fixed here, before any run): on the bunny-instances scene used by `neural_index_demo_bunny_instances`, over the dataset pose set (48 orbit poses, plus the multi-distance shells if the scene config supports them), for center-proxy vs extent-aware under policy (A): report per pose the NEAR∩FAR overlap volume divided by scene volume, the straddle count, and counted frustum tests via `CountedFrustumQuery`. Gate: overlap ratio **median non-increasing** and parity 100 % on every pose; counted tests are reported with N and median only. Artefact: `.ignore/benchmark_results/neural_index_extent_classification.md` with N, median, min/max.
- **Stage 3, Item 5:** Non-vacuity: assert in the benchmark that straddle count > 0 on at least one pose; if the bunny-instances layout never straddles, the measurement cannot distinguish the two schemes and the artefact must say so instead of reporting a tie as a result.

## 5. Definite Acceptance Criteria
1. Instance classification is extent-aware (`ClassifyViewDepthBox`) and `MakeCenterProxy`/`depthProxies_` no longer exist; the point-box identity with `ClassifyViewDepthPoint` is test-pinned.
2. The straddle policy is documented in `ViewAlignedSplitter.hpp` and in this plan's Execution Status with the reason; `TestViewDepthStraddlePolicy` enforces it.
3. 100 % oracle parity, zero leaks/duplicates over the bunny-instances scene at 1,024 poses × 5 sliders; `nearCount + farCount == N` on every pose.
4. `Query()` allocates nothing (existing delta gate at 0) and the post-`Build()` buffer set is unchanged in count.
5. The artefact reports overlap ratio, straddle count and counted frustum tests for both schemes with N and median on real data; the overlap-ratio gate holds or the artefact records a FAIL with the numbers; the straddle non-vacuity check is satisfied or the tie is declared uninformative.

## Execution Status (2026-10-15)

Done. Box classifier + retired proxies + straddle count. Policy A (recommended here) was measured and FAILED this plan's own pre-set tightness gate (median overlap/scene volume 0.1997 vs centre rule 0.1915, 1k bunny instances, 48 poses, t = 0.5); B equals the centre rule by geometry; the owner chose straddler -> centre side. Parity sweep 1,024 poses x 5 sliders: 0 mismatches. Evidence: `.ignore/benchmark_results/neural_index_extent_classification.md`.
