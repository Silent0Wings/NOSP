# Plan: split-constrained-bvh-builder

Stage 1 · Phase 1 · Difficulty: Hard · Effort: Medium

Files:
- include/nosp/spatial/SplitConstrainedBuilder.hpp (new)
- src/spatial/SplitConstrainedBuilder.cpp (new)
- tests/spatial/test_split_constrained_builder.cpp (new)

Source of truth:
- Tracker: `.ignore/todo/todo.md` `split-constrained-bvh-builder`
- Specs: `.ignore/Spatial partitioning/supervised_brute_force_search_pipeline.md` §2
  (`BuildWithSplit`, `BuildDefaultSAHBVH`, `TraceRaySet` cost formula)
  and `.ignore/Spatial partitioning/parametric_splits_and_bsp_trees.md` §2.3
  (SAH parameters: Ct/Ci, binCount, leaf termination)

## 1. Goal

One builder, two entry points:

- `BuildDefaultSAH(tris, config)` — unconstrained binned-SAH baseline.
- `BuildWithSplit(tris, plane, config)` — identical builder except the ROOT
  split is forced to a given candidate plane; both children recurse with
  standard SAH.

Both emit the `FlatBVH` consumed by `instrumented-traversal-kernel`, so every
candidate split in the ground-truth sweep is scored by the same instrument
(isolate-the-root-split-decision: only the root plane varies).

## 2. Non-goals

- No oriented children: only the ROOT plane may be non-axis-aligned
  (`oriented-root-overload`); children are always axis-aligned SAH.
- No primitive duplication / SBVH clipping (alpha = 1.0 object splits only —
  `mesh-slicing-engine`'s ClipTriangle is the future extension point).
- No `PartitionConfig.hpp` implementation: that is the separate
  `partition-config-schema` task. See §4.1 — this plan uses a locally
  frozen minimal config with a documented migration path.
- No parallelism (arena allocation prepares for it; single-threaded now).

## 3. Requirements

| ID | Requirement |
|----|-------------|
| R1 | Binned SAH core: centroid binning (`binCount` buckets/axis), prefix/suffix sweep, leaf termination when `C_SAH >= Ci * N` (spec §2.3) or `count <= leafSize` or `depth >= maxDepth` |
| R2 | Forced-root split: root box partitioned by the given `SplitPlane` via `MeshSplitter::ClassifyTriangles`; both children recurse with standard SAH |
| R3 | Arena allocation: node + index buffers reserved once, `clear()` without freeing, reused across candidate builds |
| R4 | Oriented-root overload: accepts an arbitrary-normal root plane (from `SplitPlane::Oriented`); children stay axis-aligned |
| R5 | Emission compatible with `FlatBVH` (preorder, 32-byte `BvhNode`, `primIndices`) — traversal kernel consumes it directly |
| R6 | Determinism: identical inputs + config → bit-identical `FlatBVH` (nodes and index order) |
| R7 | Correctness: every input triangle appears exactly once in `primIndices` (no loss, no duplication) |

## 4. Public API (SplitConstrainedBuilder.hpp)

```cpp
namespace nosp::spatial {

/// Minimal build configuration. FROZEN LOCAL COPY pending the
/// partition-config-schema task (tracker Depends-on edge deferred, same
/// pattern as Triangle in TraversalKernel.hpp): when PartitionConfig.hpp
/// lands, this struct becomes an alias and the fields map 1:1.
struct BuildConfig {
    std::uint16_t leafSize   = 4;    ///< Max primitives per leaf [1, 64]
    std::uint16_t binCount   = 16;   ///< Centroid buckets per axis [2, 64]
    std::uint16_t maxDepth   = 48;   ///< Hard depth cap (< kMaxStackDepth=64)
    float traversalCost      = 1.0f; ///< Ct (spec: default 1.0)
    float intersectionCost   = 1.2f; ///< Ci (spec: default 1.2)
    // See §4.1 for why these are not yet validated via std::expected.
};

/// Reusable build arena: capacities survive across builds, contents do not.
/// Reserve once per worker; Build*() calls clear() and reuses storage (R3).
struct BuildArena {
    std::vector<BvhNode> nodes;
    std::vector<std::uint32_t> indices;  // scratch: current primitive set
    std::vector<std::uint32_t> leftScratch, rightScratch;
    std::vector<float> centroids;        // 3N scratch, filled once per build
    void Reserve(std::size_t triangleCount) noexcept; // idempotent growth
};

class SplitConstrainedBuilder {
public:
    /// Unconstrained binned-SAH baseline. Fills arena and returns a view
    /// into it (arena owns storage; valid until the next Build* call).
    [[nodiscard]] static FlatBVH BuildDefaultSAH(std::span<const Triangle> tris,
                                                 const BuildConfig& cfg,
                                                 BuildArena& arena);

    /// Root split FORCED to \p rootPlane (axis-aligned or oriented);
    /// both children recurse with standard SAH (R2/R4).
    /// Precondition: every triangle classifiable; empty-side roots fall back
    /// to a leaf (logged once), never a silent empty tree.
    [[nodiscard]] static FlatBVH BuildWithSplit(std::span<const Triangle> tris,
                                                const SplitPlane& rootPlane,
                                                const BuildConfig& cfg,
                                                BuildArena& arena);
};

} // namespace nosp::spatial
```

### 4.1 Dependency decision (needs review)

Tracker: `Depends on: instrumented-traversal-kernel ✅, mesh-slicing-engine ✅,
partition-config-schema ❌ (plan _pending_)`.

Options considered:
1. **(Chosen) Local `BuildConfig`** with 4 fields the builder actually needs
   (`leafSize`, `binCount`, `maxDepth`, `Ct/Ci`), documented as a frozen
   subset; migration = alias swap when `PartitionConfig.hpp` lands.
   YAGNI: the schema's `loosenessFactor`/`spatialSplitAlpha`/
   `splitAngleRadians` have no consumer in this builder (SBVH/BSP are
   non-goals here).
2. Implement `partition-config-schema` first — extra task, its own audit
   cycle, blocks this item on validation/expected plumbing we don't use yet.

Option 1 keeps the tracker edge honest (documented deferral, migration path)
and matches the `Triangle` precedent the audits already accepted.

## 5. Algorithm

### 5.1 Build (shared by both entry points)

```
BuildNode(tris, indices[lo..hi), depth, forcedPlane?):
    box = tight AABB of indices                      // reuses MeshSplitter math
    if forcedPlane:                                  // ROOT ONLY (R2)
        partition indices by forcedPlane             // zero-alloc std::partition
        axis/orientation = forcedPlane
    else:
        // Binned SAH: for each axis a in {x,y,z}:
        //   bin tris by centroid into binCount buckets over box extent
        //   prefix/suffix sweep: SA(L)/SA(P)*NL + SA(R)/SA(P)*NR per boundary
        //   pick (axis, boundary) minimizing  Ct + Ci * (terms)   [spec 2.3]
        best = argmin over axes/boundaries
        if no valid boundary (all bins one-sided) or
           C_SAH >= Ci * N or          // leaf is cheaper (spec 2.3)
           hi-lo <= leafSize or depth >= maxDepth:
            emit leaf; return
    emit internal node { box, axis, leftOrFirst = next free preorder slot }
    BuildNode(left); BuildNode(right)                // preorder emission

FlatBVH: nodes[] preorder + indices[] final permutation (arena-backed views)
```

- **Preorder emission**: reserve `nodes` up-front? Preorder with
  `leftOrFirst` requires children contiguous after the parent →
  two-pass (build a temporary parent/left-child array then compact) OR
  emit with the known property: in preorder, node i's children come right
  after it if we build depth-first and record slots as we descend.
  Chosen: depth-first emission where each internal node's `leftOrFirst` is
  written when the left child's index is known (push a fixup record — fixed
  capacity array of (nodeIdx) since depth-first means left child index ==
  current nodes.size() at descent time). No heap: fixups are value-type.
- **Determinism (R6)**: strict `<` on float SAH costs with ties broken by
  (axis, binBoundary) ascending — no unordered containers, no timing.
- **Arena reuse (R3)**: `Reserve` grows monotonically; each build starts
  with `clear()` (capacity kept). Centroid scratch filled once per build.
- **Oriented root (R4)**: forced path partitions by `SplitPlane` directly
  (already axis-agnostic in `MeshSplitter`); child boxes are ordinary AABBs,
  recursion proceeds identically. The node's `axis` field stores 3 for
  "oriented" (traversal's near-child ordering falls through to the Z case —
  acceptable: ordering is an optimization, correctness is order-independent;
  documented in the header).

### 5.2 Cost model

Per spec §2: `C_SAH(t) = Ct + Ci * (SA(L)/SA(P) * NL + SA(R)/SA(P) * NR)`;
leaf cost `= Ci * N`. Same `Ct/Ci` flow through to `TraversalStats`
scoring in `viewpoint-metric-profiler` later.

## 6. Implementation steps

1. [x] Header: `BuildConfig`, `BuildArena`, builder declarations, deferral note (compiles standalone).
2. [x] `BuildArena::Reserve` + clear-without-free semantics.
3. [x] SAH core: centroid binning, prefix/suffix sweep, tie-broken argmin, leaf termination (R1).
4. [x] Preorder emission with fixups; `FlatBVH` views into arena (R5).
5. [x] Forced-root path via `MeshSplitter::ClassifyTriangles` (R2) + oriented overload (R4).
6. [x] Empty-side / degenerate-root fallback (leaf + single stderr log, no spam).
7. [x] CMake: `nosp_builder_tests` target + CTest.
8. [x] Tests (section 7).
9. [x] Review: `const`, zero per-build heap after warm-up, naming, tie-break comments.

## 7. Tests

| Test | Assertion |
|------|-----------|
| reachability | Every input triangle appears exactly once across leaf ranges (R7) — checked for random meshes × both entry points × 20 seeds |
| determinism | Two builds, fresh arenas: `memcmp`-equal nodes + indices (R6); also arena-reuse path (build A, clear, build B, compare vs fresh arena) |
| arena-reuse | Second build does not grow capacity (capacity stays after warm-up — measures "reserved once") |
| forced-root | `BuildWithSplit`: both child boxes lie on opposite sides of the root plane (vertex-set side check via `SplitPlane::SignedDistance`); for an axis-aligned root, every left primitive centroid has `h >= 0` |
| oriented-root | Diagonal root plane: classification side-check passes; children still axis-aligned (`BvhNode.axis <= 3`) |
| parity-with-traversal | Built trees feed `TraceRaySet`: closest-hit parity vs brute force = 100% on 10k rays for BOTH entry points (integrates R5 with the audited kernel) |
| sah-quality | On a 2-level clustered synthetic mesh: `BuildDefaultSAH` total cost `boxTests*Ct + triTests*Ci` <= median-split cost (proxy for "SAH <= median" from tracker done-when, since no bunny) |
| leaf-termination | `leafSize >= N` → single leaf; `maxDepth=1` → depth <= 1; degenerate (all centroids identical) → leaf, no infinite recursion |
| budget | 153 forced-root builds over a 1500-tri mesh total < 150 ms (tracker done-when budget, scaled: synthetic mesh stands in for bunny) |
| config-edge | `binCount=2` and `binCount=64` both build valid trees; `Ct=0` behaves (no NaN in SAH) |

## 8. Edge cases & risks

| Risk | Mitigation |
|------|------------|
| Infinite recursion when SAH keeps splitting the same set | Termination cascade: leafSize / maxDepth / "no valid boundary" / equal-cost-split guard (if both children == parent set → leaf) |
| Forced root leaves one side empty | Fall back to leaf + one-shot stderr log (never emit a childless internal node) |
| Float tie instability across compilers | Strict `<` + explicit (axis, boundary) ascending tie-break; determinism test compares within the same build (cross-compiler is out of scope, documented) |
| Depth vs kernel cap (64) | `maxDepth` default 48, hard-clamped to `kMaxStackDepth - 1 = 63` |
| Arena growth mid-build (leak of the "no alloc" promise) | `Reserve` called once at entry with triangle count bound; asserts in debug if vectors grow mid-build |
| Centroid outside parent box (degenerate tris) | Clamp bin index to [0, binCount-1] |

## 9. Acceptance criteria

- [x] All tests pass (`nosp_builder_tests`, registered in CTest; full suite stays green).
- [x] 10k-ray traversal parity via `TraceRaySet` = 100% for both entry points.
- [x] Bit-identical rebuilds (fresh + arena-reuse paths).
- [x] Every triangle reachable exactly once; no heap growth on the second build (arena warm).
- [x] 153 constrained builds < 150 ms (budget from tracker done-when).
- [x] Tracker sub-tasks `binned-sah-core`, `forced-root-split`, `arena-allocation`,
      `oriented-root-overload`, `builder-tests` ticked on completion.

## 10. Future extensions

- Migrate `BuildConfig` → `PartitionConfig.hpp` when partition-config-schema lands (alias swap).
- Primitive duplication (alpha < 1) via MeshSplitter::ClipTriangle for SBVH.
- Parallel build: arena is per-worker already; add a task queue later.
- SAH cost reporting per node for the metric profiler.
