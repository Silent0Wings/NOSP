# Implementation Plan: Oriented BSP Builder (parameter-driven, guarantee-enforcing)

**Feature Name:** `oriented-bsp-builder`
**Plan Status:** 🟡 Planned
**Written:** 2026-10-28
**Backlog entry:** `.ignore/todo/todo.md` (`oriented-bsp-builder`, Difficulty: Hard, Effort: High, line ~1277, Phase 1)
**Depends on:** `pca-oriented-partitioner` (done: `src/spatial/PCAOrientedIndex.cpp`), `split-constrained-bvh-builder` (code present: `include/nosp/spatial/SplitConstrainedBuilder.hpp`; tracker status to confirm at execution time).
**Upstream producer of the parameters:** `view-conditioned-parameter-predictor` (todo line ~1508, still `[ ]`). Its runtime shell exists as `ViewParameterPredictor` (`include/nosp/neural/ViewParameterPredictor.hpp`). See Q5.
**Spec decision:** `.ignore/todo/ambiguity/ambiguity_oriented_split_strategy.md` (status RESOLVED): default to **OBVH mode** (primitive splitting, zero duplication, zero heap allocation in queries); AABB-inflation trigger at `V_inflated / V_tight <= 1.20`; refit when orientation drift exceeds 15 degrees.
**Spec reference:** `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md` §1 (guarantees), §2 (parameterization `Theta = (n, d, t, p_split)`, stop rule `p_split < tau_stop`, e.g. 0.5), §3 (BSP vs OBVH table).

**Target Files (all new unless noted):**
- `include/nosp/spatial/OrientedBSPBuilder.hpp` (new): parameter structs, build limits, node layout, builder API.
- `src/spatial/OrientedBSPBuilder.cpp` (new): sanitizer, iterative build loop, empty-child recovery, invariant checker.
- `tests/spatial/test_oriented_bsp_builder.cpp` (new): invariant, fuzz (reduced in CI, full run deferred, see Stage 3) and parity tests.
- `CMakeLists.txt` (edit): one `add_executable(nosp_oriented_bsp_builder_tests ...)` + `add_test` block, placed beside the other `nosp_*_tests` blocks (pattern at `CMakeLists.txt` ~L795-872, e.g. `nosp_pca_oriented_tests`). The new test file must be listed in the explicit source list; do not rely on a glob.
- Optional, only if Q3 chooses a mode of the existing builder: `include/nosp/spatial/SplitConstrainedBuilder.hpp`, `src/spatial/SplitConstrainedBuilder.cpp`.

**Architectural References:**
- `.agents/AGENTS.md`: C++20, RAII, zero allocation in query and per-frame paths.
- `tests/NoAllocTestHarness.hpp` (exists): the zero-allocation check used by the other spatial suites.
- `include/nosp/spatial/PCAOrientedIndex.hpp` / `src/spatial/PCAOrientedIndex.cpp`: the closest existing implementation (see §3).

---

## 1. Problem Statement & Scope

### 1.1 Problem
The neural side will propose oriented split parameters per node: a normal `n`, an offset `d`, and a split/stop probability `p_split` (plus a leaf capacity `t` in the spec, not in the entry). The builder must turn any such proposal, including NaN, Inf, zero, out-of-range or adversarial values, into a tree that is valid by construction. The predictor is never trusted to be well-formed. The entry's stated goal is "the builder never produces an invalid structure, however bad the network output is."

### 1.2 What already exists (read-only evidence)
| Need in the entry | Existing code | Gap |
|---|---|---|
| Oriented, zero-duplication tree with a fixed depth cap | `PCAOrientedIndex::RebuildTree` (`src/spatial/PCAOrientedIndex.cpp` ~L151-340): iterative stack, `std::nth_element` split at the projected **median** (~L303), `maxDepth` clamped to `[1, kMaxTreeDepth]`, `bucketSize >= 1`, degenerate-axis fallback (`degenerateAxisFallbacks`, ~L266). | Normal is computed from PCA, not supplied. No `p_split` stop rule. The offset `d` is never read (median only). |
| Sign and normalization of a normal | `NormalizeSafe` (`src/neural/ViewParameterPredictor.cpp` ~L40-43: `lenSq < 1e-12f` or non-finite -> fallback). | Local to the predictor; not reusable by a builder with no neural dependency. |
| Offset clamp and rejection of bad predictions | `DynamicPartitionController` rejects non-finite offsets and clamps to `[kMinOffset, kMaxOffset]` (`include/nosp/neural/DynamicPartitionController.hpp`, `rejectedPredictionCount`). `ViewParameterPredictor.cpp` ~L557-601 clamps to `[0.01, 0.99]` and writes a split probability on the ONNX path. | Two different clamp ranges (`[0.05, 0.95]` vs `[0.01, 0.99]`). Owner must pick one (Q7). |
| Forced-plane multi-level build with SAH fallback | `SplitConstrainedBuilder::BuildWithSplitTree` (`include/nosp/spatial/SplitConstrainedBuilder.hpp` ~L131-193): `PlaneNode{axis, t, present, normal, d}`, preorder-indexed, `kOrientedAxis = 3` for an explicit plane, one-sided plane falls back to SAH at that node. | Works on triangles with SAH fallback, not on the entry's primitive-set OBVH contract. Its preorder-indexed plane array is the pattern this plan reuses for parameter input (Item 1). |
| Conservative bounds for rotated frames | `OrientedTreeWrapper` (`include/nosp/spatial/OrientedTreeWrapper.hpp`): `ToLocalAabb`, `IsInflatedAabb`, `WrapperStats::inflatedObjects`. | Inflation is measured for the wrapper only. No `1.20` volume-ratio trigger exists. |
| Parameter-driven runtime shell | `ViewParameterPredictor::Predict` returns `PredictedSplitPlane{normal, offset}` and `PartitionPrimitives` (`include/nosp/neural/ViewParameterPredictor.hpp` ~L18-22, L90-112). | No builder consumes it recursively; no `p_split` field in the struct header read (the ONNX path writes a probability; Q5). |

### 1.3 Scope
- A deterministic builder that accepts a preorder-indexed array of proposed parameters and always returns a valid OBVH tree (Stages 1-3).
- Invariant checker and fuzz harness, so the guarantees are testable and not only documented.
- Parity against `PCAOrientedIndex` when the proposals are the PCA frames (the oracle baseline).

### 1.4 Non-Goals
- No neural training or ONNX export (owned by `view-conditioned-parameter-predictor`).
- No clipping-based BSP (triangle or polygon splitting). Rejected by the ambiguity decision (zero-allocation rule). Stage 2, Item 7 only reserves the mode switch (Q2).
- No change to `PCAOrientedIndex`, `OrientedTreeWrapper` or `SplitConstrainedBuilder` results.
- No run of the 100k-case fuzz or any dataset-scale build inside this plan's build stages. See Stage 3, Item 11 (deferred run item).

---

## 2. Architectural Principles & Golden Rules
- **Guarantees by construction, then tested.** Every invariant in §5 is enforced in the builder code path (sanitize, clamp, fallback), not by asserting on predictor output.
- **Preorder parameter array, no callbacks.** Parameters are passed as `std::span<const OrientedSplitParams>` indexed by preorder node id, exactly like `SplitConstrainedBuilder::PlaneNode`. A `std::function` callback would allocate.
- **One sanitizer definition.** The sanitizer lives in `OrientedBSPBuilder.cpp`. `NormalizeSafe` and the controller clamps are forwarded to it or left as they are, with the duplication recorded (Q7).
- **Zero allocation after `Reserve`.** The node pool and scratch are sized in `Build` setup (as `PCAOrientedIndex::RebuildTree` does), not in the per-query path. `Query` is not part of this entry; it reuses the `SpatialIndex` contract.

---

## 3. Verified Baseline (what the entry's sub-tasks already have)
- `include/nosp/spatial/OrientedBSPBuilder.hpp` and `src/spatial/OrientedBSPBuilder.cpp` do not exist (verified by search 2026-10-28). No `OrientedBSP` symbol exists anywhere in `include/`, `src/`, `tests/`.
- Sub-task status against the entry:
  - `parameter-sanitizer`: partial elsewhere (`NormalizeSafe`, controller clamps). Builder-side version is new.
  - `fixed-node-pool`: not present. `PCAOrientedIndex` reserves `objectCount * 2` nodes; the `2^D - 1` pool exists only as a comment-level idea in `SplitConstrainedBuilder` (budget `D` forces `[0, 2^D - 1)`).
  - `empty-child-recovery`: **vacuous in OBVH mode.** A median split over `count >= 2` objects never produces an empty child. The recovery rule only matters if the offset `d` is used to split (Q1) or in BSP mode.
  - `bsp-vs-obvh-mode`: decision recorded (OBVH default); no mode switch in code.
  - `fuzz-tests`: not present.
- `OrientedTreeWrapper` supplies `IsInflatedAabb` and `WrapperStats`, which the conservative-bounds check can reuse for test assertions.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Parameter Layout
- [ ] **Stage 1, Item 1:** Write `include/nosp/spatial/OrientedBSPBuilder.hpp` (namespace `nosp::spatial`):
  - `struct OrientedSplitParams { Vector3 normal; float offset; float splitProbability; };` (unit normal expected but not trusted; `offset` in normalized node extent `[0, 1]`; `splitProbability` in `[0, 1]`).
  - `struct OrientedBuildLimits { std::size_t maxDepth = 12; float stopThreshold = 0.5f; std::size_t bucketSize = 8; std::size_t nodeCap; };` with the clamp ranges documented (`maxDepth` in `[1, 64]`, matching `PCAOrientedIndex`).
  - `enum class OrientedBuildMode : std::uint8_t { Obvh, Bsp };` (Bsp reserved; see Q2).
  - `struct OrientedBSPNode { BoundingBox bounds; std::uint32_t childOrFirst; std::uint32_t count; std::uint8_t axisHint; };` mirroring `PCAOrientedIndex::Node` so existing traversal code can read it.
  - `struct OrientedBuildReport { std::size_t sanitizedCount; std::size_t pcaFallbackCount; std::size_t emptyChildRecoveries; std::size_t depthCapHits; bool valid; };`
  - Class `OrientedBSPBuilder` with `Reserve(std::size_t primitiveCount, const OrientedBuildLimits&)` and `Build(std::span<const BoundingBox> prims, std::span<const OrientedSplitParams> preorderParams, OrientedBuildMode mode)`, returning `OrientedBuildReport`. The `Nodes()` and `PrimIndices()` accessors follow `PCAOrientedIndex`.
- [ ] **Stage 1, Item 2:** Decide the node-pool size and record it in Section 6 (Q4). Candidate: `min(2^maxDepth - 1, 2 * primitiveCount)`, because OBVH leaves hold at least one primitive.
- [ ] **Stage 1, Item 3:** Record the precision policy: parameters and bounds in `float`, PCA covariance in `double` (as `PCAOrientedIndex` does), sanitizer epsilon `1e-12f` on squared length (as `NormalizeSafe`).

### Stage 2: Sanitizer, Build Loop & Mode Switch
- [ ] **Stage 2, Item 4 (`parameter-sanitizer`):** `SanitizeParams(const OrientedSplitParams& in, const BoundingBox& nodeBounds, const Vector3& pcaFallbackNormal) noexcept` in `OrientedBSPBuilder.cpp`:
  - non-finite or `|n|^2 < 1e-12` -> replace `normal` with `pcaFallbackNormal` (the node's PCA axis, counted in `pcaFallbackCount`);
  - canonical sign: flip so the first non-zero component is positive (`n` and `-n` describe the same plane);
  - renormalize: `n / sqrt(|n|^2 + eps)`;
  - non-finite `offset` -> `0.5`; `offset` clamped to the projected extent of `nodeBounds` along `n` (mapped from `[0, 1]`);
  - non-finite or out-of-range `splitProbability` -> clamped to `[0, 1]`; NaN -> `0` (stop, the conservative choice).
- [ ] **Stage 2, Item 5 (`fixed-node-pool` and build loop):** iterative stack build modeled on `PCAOrientedIndex::RebuildTree`:
  - leaf if `count <= bucketSize`, `depth >= maxDepth`, or `splitProbability < stopThreshold` (the predicted stop rule, spec §2);
  - otherwise split along the sanitized `n` (see Q1 for the split position);
  - node ids are preorder; the pool is reserved in Stage 1 and never grows (`depthCapHits` counted when the cap forces a leaf).
- [ ] **Stage 2, Item 6 (`empty-child-recovery`):** after the split position is applied, if either child is empty, re-split at the object median along `n` (`std::nth_element`, same as `PCAOrientedIndex` ~L303). Counted in `emptyChildRecoveries`. In pure median mode (Q1 option B) this path can never fire, and the test records that.
- [ ] **Stage 2, Item 7 (`bsp-vs-obvh-mode`):** `OrientedBuildMode::Obvh` is the only implemented mode. `Bsp` returns `valid = false` with a report reason, not a silent OBVH build, until Q2 is decided.
- [ ] **Stage 2, Item 8 (conservative bounds):** every node box is the union of its primitives' world AABBs (OBVH). No oriented box is stored, so the `1.20` inflation trigger is not needed for the default mode. The inflation measurement from `OrientedTreeWrapper::IsInflatedAabb` is used only in tests (Q6).

### Stage 3: Verification & Parity
- [ ] **Stage 3, Item 9:** `tests/spatial/test_oriented_bsp_builder.cpp` invariant suite: every primitive appears exactly once in `PrimIndices()`; every internal node has two non-empty children; node box contains all of its primitives' AABBs; leaf count `<= bucketSize` unless `depthCapHits > 0`; depth `<= maxDepth`; node count `<= pool size`; NaN, Inf, zero and non-unit normals; offset outside `[0, 1]`; `splitProbability` NaN/Inf; empty input; one primitive; all primitives identical.
- [ ] **Stage 3, Item 10 (parity oracle):** with proposals equal to the PCA frame and the median offset, `OrientedBSPBuilder` (OBVH mode) must reproduce the leaf membership of `PCAOrientedIndex::Build` on the same boxes (same tie-break), and the frustum query result must match the oracle (`SpatialIndex` set-exact parity).
- [ ] **Stage 3, Item 11 (fuzz, split into build-now and deferred run):**
  - Build now (CI size): 1000 seeded random parameter vectors (including NaN/Inf/extremes) per test run, zero invariant violations. Small enough to run as a normal CTest entry.
  - Deferred run: the entry's full 100k-case fuzz is NOT run by this plan. Per the build-only rule in `MEMORY.md`, it is recorded as a `🔥 HIGH PRIORITY` run sub-entry under `oriented-bsp-builder` in `.ignore/todo/todo.md`, to be added by the owner or the orchestrator.
- [ ] **Stage 3, Item 12 (zero allocation):** wrap `Build` (after `Reserve`) and any query-side accessor in the `NoAllocTestHarness` scope; zero counted allocations.
- [ ] **Stage 3, Item 13 (CMake):** register `nosp_oriented_bsp_builder_tests` with explicit sources and `add_test(NAME oriented_bsp_builder ...)` in `CMakeLists.txt`, beside `nosp_pca_oriented_tests`. Build with the default warning gate (`nosp_warnings`, `NOSP_WARNINGS_AS_ERRORS` ON).

---

## 5. Definite Acceptance Criteria
1. `include/nosp/spatial/OrientedBSPBuilder.hpp` and `src/spatial/OrientedBSPBuilder.cpp` exist; every entry sub-task maps to a named function or is recorded as out of scope with an owner decision (Q1, Q2).
2. The invariant suite (Stage 3, Item 9) passes with zero failures.
3. The reduced fuzz (Stage 3, Item 11, build-now part) passes with zero invariant violations; the full 100k run is tracked as a separate HIGH PRIORITY run sub-entry, not claimed here.
4. Parity with `PCAOrientedIndex` holds on the PCA-proposal input (Stage 3, Item 10).
5. Zero heap allocations after `Reserve` (Stage 3, Item 12).
6. The new suite is registered in `CMakeLists.txt` and builds with zero warnings under the default gate.

---

## 6. Open Questions (for owner decision)

- **Q1 Does the offset `d` decide the split?** Options:
  (a) **Predicted-offset split** (recommended): split the primitives by projected centroid against the sanitized `d` mapped to the node's extent, with median fallback when a child is empty. The predictor's offset is then used, and the empty-child rule has work to do.
  (b) **Median only**: `d` is ignored in OBVH mode (as `PCAOrientedIndex` does today). The predictor's offset head is then dead weight in the default mode.
- **Q2 Is BSP mode in scope?** The ambiguity decision rejects clipping BSP for the zero-allocation rule. Options: (a) reserve the enum value and return `valid = false` (current plan); (b) remove `Bsp` from the header; (c) implement a non-clipping space-split BSP (primitives assigned by centroid side, duplication forbidden), which would make "empty child" and "valid split position" real constraints.
- **Q3 Home of the builder.** Options: (a) new class `OrientedBSPBuilder` (current plan); (b) a new `kOrientedObvh` mode on `SplitConstrainedBuilder`, reusing its `PlaneNode` input. Option (b) couples a triangle-level builder to a primitive-level contract, so (a) is recommended.
- **Q4 Node pool size.** Fixed `2^D - 1` (full forced depth, matches the spec wording "preallocate `2^D - 1`") or `min(2^D - 1, 2N)` (variable, as OBVH leaves are data-dependent). The fixed pool wastes memory on sparse trees; the variable pool needs the `p_split` stop rule to be tested for overflow.
- **Q5 Producer of `p_split`.** The entry's `(n, d, p_split)` and the spec's `Theta` (with `t`) differ. Does `PredictedSplitPlane` (`ViewParameterPredictor.hpp` ~L18-22) gain a `splitProbability` field, or does the builder take a separate parameter array? And must `view-conditioned-parameter-predictor` (todo line ~1508, open) land first, or can the builder be tested with synthetic and PCA proposals only? This plan assumes the latter.
- **Q6 AABB refit trigger.** The ambiguity doc's `1.20` volume ratio and 15-degree rebuild rule apply to stored oriented boxes. Under OBVH default they are not reached. Keep them as a follow-up entry (recommended) or implement the measurement in this plan?
- **Q7 Clamp range.** `DynamicPartitionController` clamps offsets to `[0.05, 0.95]`; `ViewParameterPredictor` to `[0.01, 0.99]`. Which range is the builder's contract, and should the two existing sites forward to the builder's sanitizer?

---

## 7. Execution Status
- Stage 1: not started (plan only).
- Stage 2: not started.
- Stage 3: not started. The full 100k fuzz is a deferred run item, not part of this plan's build stages.
