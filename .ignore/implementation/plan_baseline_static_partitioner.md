# Implementation Plan: Baseline Static Partitioner

> **Component:** `baseline-static-partitioner` | **Difficulty:** Medium | **Effort:** Medium
> **Source Target:** `include/nosp/spatial/SpatialIndex.hpp` (adapter declarations), `src/spatial/BruteForceIndex.cpp`, `src/spatial/UniformGridIndex.cpp`, `src/spatial/OctreeIndex.cpp`, `src/spatial/BVHIndex.cpp`, `tests/spatial/test_baseline_static_partitioner.cpp`
> **Traceability:**
> - **Todo Item:** baseline-static-partitioner (todo.md L410-424)
> - **Architecture Reference:** architectural_solution.md §3.4 (unified SpatialIndex interface)
> - **Status:** 🟢 Completed

> **Completion evidence:** all four backends implemented and registered with `ctest` as `baseline_static_partitioner` — `Checks: 133, Failures: 0`: 4 backends × 4 scene presets × 256 frusta exact oracle match, 100-update parity, `MemoryUsage() == 0` on empty build and unchanged across queries, 0 heap allocations per query loop after warm-up, `Update(id >= N)` ignored. Two documented deviations: Octree and BVH traverse with hand-rolled explicit stacks (the vendored traversal helpers allocate a `std::vector` per call, which the zero-allocation contract forbids); `cfg.maxDepth` cannot be enforced by madmann91/bvh v2, whose builder config has no depth cap and whose inner nodes store no primitive ranges. The `indexicon-adapter` sub-task remains deferred, as this plan's scope note already states.

---

## 1. Goals

Four spatial-index backends behind the ONE existing `SpatialIndex` interface
(SpatialIndex.hpp: Build / Update / Query / MemoryUsage / Name), so every
backend returns **exactly the oracle's visible set** and only performance
differs (todo L413).

Scope note (this milestone = the user's spec): **4 backends** —
BruteForceIndex (oracle), UniformGridIndex (queelius/sparse_spatial_hash),
OctreeIndex (attcs/OrthoTree), BVHIndex (madmann91/bvh). The tracker's
`indexicon-adapter` sub-task is **deferred** (left unticked) — it is not in
this milestone's file list.

## 2. Non-goals

- No frustum extraction (shared-frustum-extractor is unbuilt): tests synthesize
  frusta locally (§5 T1). No scene generator dependency: tests synthesize scenes.
- No GoogleTest (unit-test-framework never landed): house CHECK harness, one
  executable per the repo's test pattern.
- No oriented/rotated splits (oriented-coordinate-transform is a later task).

---

## 3. API contract (declarations appended to SpatialIndex.hpp)

```cpp
// All four model the SAME interface already declared above; each adds only
// a constructor plus the required overrides. No new virtuals.

/// Linear Frustum::Intersects over every box; ground-truth oracle (todo L415).
/// Output written to visibleOutput in ASCENDING id order (sorted for set
/// comparison — L415). Query allocates nothing.
class BruteForceIndex final : public SpatialIndex {
public:
    BruteForceIndex() = default;
    explicit BruteForceIndex(const PartitionConfig& cfg); // cfg accepted, unused (uniform ctor signature)
    // SpatialIndex overrides: Build/Update/Query/MemoryUsage/Name
};

/// sparse_spatial_hash uniform grid.
/// Build derives cell size from mean object extent (cells ~ object-sized).
/// Query: gather cells overlapping the frustum AABB, dedupe with a
/// generation-stamp vector (uint32 stamp per id, NO std::set — L416), then
/// run the exact Frustum::Intersects on candidates; sort output ascending.
class UniformGridIndex final : public SpatialIndex {
public:
    UniformGridIndex();
    explicit UniformGridIndex(const PartitionConfig& cfg);
};

/// OrthoTree (attcs/Octree) box octree.
/// Query: octree frustum traversal — plane test at node level (the shared
/// Frustum::Intersects p-vertex test), exact test at leaves (L417);
/// outputs sorted ascending.
class OctreeIndex final : public SpatialIndex {
public:
    OctreeIndex();
    explicit OctreeIndex(const PartitionConfig& cfg); // cfg.maxDepth -> tree depth, bucketSize -> leaf capacity
};

/// madmann91/bvh v2: binned-SAH builder over box centers + custom iterative
/// frustum-vs-node visitor using the shared plane test (L418).
class BVHIndex final : public SpatialIndex {
public:
    BVHIndex();
    explicit BVHIndex(const PartitionConfig& cfg); // cfg.binCount -> SAH bins, bucketSize/maxDepth -> leaf/depth caps
};
```

Contract details (frozen):

| Topic | Rule |
|-------|------|
| Output | `visibleOutput` is `clear()`ed then filled with **ascending** ids; identical to oracle set for identical inputs |
| Query zero-alloc | After one warm-up `Query` per index, subsequent queries perform ZERO heap allocations (all scratch reserved in `Build`/ctor). Stamp arrays sized to object count at Build |
| Update semantics | Documented per adapter in `Name()` (todo L420): BruteForce = "direct" (array swap); UniformGrid = "refit" (cell re-place on dirty); Octree = "refit" (leaf update, node boxes refit upward); BVH = "rebuild-on-dirty" (rebuild BVH of affected... simpler: full rebuild — KISS: document honestly) |
| MemoryUsage | Reports **reserved capacity** (bytes) of every owned buffer; documented in a comment (todo L421) |
| Degenerate inputs | `Build({})` -> empty index, `Query` returns empty; `Update` on unknown id is ignored (documented); never throws |
| Threads | Single-threaded (per-index); no shared mutable state |

## 4. Algorithms

1. **BruteForceIndex**: `for id: if (frustum.Intersects(boxes[id])) push`; sort.
2. **UniformGridIndex**: multimap-style open grid (sparse_spatial_hash
   `spatial::sparse_spatial_hash<BoundingBox/uint32>`); Build inserts id by
   box; Query computes frustum-AABB from the 6 planes' p-vertex trick,
   iterates overlapped cells, stamps candidates, exact-tests unstamped,
   sorts.
3. **OctreeIndex**: OrthoTree `GeneralOctree` over box centroids with box
   extents (or its AABB node type); Query via its frustum/traverse facility
   falling back to plane test at nodes; leaves exact-test. Depth from cfg.
4. **BVHIndex**: madmann91 `bvh::v2::BVH` + `binned_sah_builder` over box
   centers with box-size bounds; visitor walks nodes iteratively (explicit
   stack, no recursion — matches kernel style), plane-test per node,
   exact-test leaves.

CMake: target-scoped include dirs for the three test targets that need them
(`external/sparse_spatial_hash/include`, `external/Octree/include`,
`external/bvh/src`), marked SYSTEM to keep our warnings clean. Sources under
`src/spatial/` are picked up by the existing GLOB automatically.

## 5. Test matrix (tests/spatial/test_baseline_static_partitioner.cpp)

House CHECK harness, own main, registered as `nosp_baseline_tests` + CTest.

| ID | Test | Assertion |
|----|------|-----------|
| T1 | `frustum-builder` (helper) | Local camera->6-plane builder produces normalized planes; a box fully inside the view intersects, one fully behind the camera does not (sanity of the test's own oracle input) |
| T2 | `parity-random-scenes` | For 4 scene presets (uniform 1k, clustered 1k, grid 2k, degenerate 10) x 256 seeded frusta: every backend's sorted output == BruteForceIndex output (set equality, 100%) |
| T3 | `update-parity` | After Build: 100 random `Update(id, newBox)` calls on every backend -> re-query all 256 frusta -> still oracle-equal (each backend's documented update semantics) |
| T4 | `zero-alloc-query` | operator-new counter (pattern from profiler T4): 1 warm-up Query per backend, then 256 queries per backend -> counter delta == 0 |
| T5 | `memory-accounting` | `MemoryUsage()` > 0 for non-empty indexes, == 0 for empty, and unchanged after queries |
| T6 | `name-metadata` | Every `Name()` non-empty and contains its update-semantics tag (§3 table) |
| T7 | `degenerate` | Build empty -> all queries empty; frustum far from scene -> empty; Update unknown id -> no crash, parity preserved |

## 6. Implementation steps

1. [x] Append the four adapter declarations to SpatialIndex.hpp (contract above).
2. [x] BruteForceIndex.cpp (oracle + sorted output).
3. [x] UniformGridIndex.cpp (hash grid + generation-stamp dedupe).
4. [x] OctreeIndex.cpp (OrthoTree traversal).
5. [x] BVHIndex.cpp (SAH build + iterative visitor).
6. [x] CMake: SYSTEM include dirs for external libs.
7. [x] tests/spatial/test_baseline_static_partitioner.cpp (T1-T7) + `nosp_baseline_tests` target + CTest.
8. [x] Full suite green; tick tracker sub-tasks (indexicon stays open) + plan boxes.

## 7. Acceptance (todo L424)

- [x] All backends 100% parity with the oracle on all scene presets x 256 frusta.
- [x] 0 allocations in `Query()` after warm-up, per backend.
- [x] Update semantics + memory policy documented in `Name()`/comments.
- [x] Full CTest green; tracker sub-tasks ticked (except `indexicon-adapter`).
