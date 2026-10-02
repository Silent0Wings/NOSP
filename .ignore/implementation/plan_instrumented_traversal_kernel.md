# Plan: instrumented-traversal-kernel

Stage 1 · Item (Phase 1) · Difficulty: Hard · Effort: Medium

Files:
- include/nosp/spatial/TraversalKernel.hpp (new)
- src/spatial/TraversalKernel.cpp (new)
- tests/spatial/test_traversal_kernel.cpp (new)

Source of truth:
- Tracker: `.ignore/todo/todo.md` `instrumented-traversal-kernel`
- Spec: `.ignore/Spatial partitioning/supervised_brute_force_search_pipeline.md` §2 (`TraceRaySet`)

## 1. Goal

A flattened BVH node array plus an iterative ray-traversal routine that counts
`boxTests` / `triTests` deterministically. This is the measurement instrument
for every ground-truth label: counts must be identical across runs and
independent of wall-clock time.

## 2. Non-goals

- No BVH *building* (that is `split-constrained-bvh-builder`); tests construct
  tiny BVHs by hand.
- No wall-clock timing here (`traceTimeMs` belongs to
  `viewpoint-metric-profiler`).
- No `core-geometry-math` dependency: that item has no plan yet, so the two
  primitives this kernel needs (slab test, Möller–Trumbore) live in the
  kernel's private namespace and migrate when `core-geometry-math` lands.
  Keeping the dependency edge honest: the tracker's `Depends on` is noted as
  deferred, not silently ignored.

## 3. Requirements

| ID | Requirement |
|----|-------------|
| R1 | Flattened node array: `struct Node { BoundingBox box; uint32_t leftOrFirst; uint16_t count; uint8_t axis; }` with `static_assert` on size/alignment |
| R2 | Iterative traversal, fixed stack `std::array<uint32_t, 64>`, near-child-first by ray sign, `tmax` shrinks on hit |
| R3 | `TraversalStats { uint64_t boxTests, triTests; uint32_t maxDepth; }` summed over a ray set |
| R4 | Counters gated by template flag `<bool Count>`: uncounted path compiles to no counter code |
| R5 | `TraceRaySet(const FlatBVH&, std::span<const Ray>, RayHit* out = nullptr)` |
| R6 | Closest-hit parity with brute-force triangle iteration = 100% on 10k random rays |
| R7 | Identical inputs → identical counters (bit-exact across runs) |

## 4. Public API (TraversalKernel.hpp)

```cpp
namespace nosp::spatial {

/// One BVH node in flattened preorder layout.
/// count > 0  -> leaf: primitives [leftOrFirst, leftOrFirst + count)
/// count == 0 -> internal: left child at leftOrFirst, right at leftOrFirst + 1
struct alignas(32) BvhNode {
    BoundingBox box;
    std::uint32_t leftOrFirst;
    std::uint16_t count;
    std::uint8_t  axis;      ///< Split axis of the box (0/1/2), hint for ordering
    // 1 byte padding -> 32 bytes total
};
static_assert(sizeof(BvhNode) == 32);
static_assert(alignof(BvhNode) == 32);

struct FlatBVH {
    std::vector<BvhNode> nodes;            ///< Preorder; nodes[0] is the root
    std::vector<std::uint32_t> primIndices; ///< Indices into the caller's triangles
    std::vector<std::uint32_t> primOffsets; ///< Offsets into a caller triangle array
    std::vector<std::uint32_t> primCounts;  ///< Per-mesh offsets/counts (optional single-mesh shortcut)
};

struct RayHit {
    float t = -1.0f;           ///< Ray parameter of closest hit (< 0 = miss)
    std::uint32_t prim = 0;    ///< Hit primitive index (caller space)
    std::uint32_t triTests = 0;///< Triangle tests for THIS ray (heatmaps)
};

struct TraversalStats {
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    std::uint32_t maxDepth = 0; ///< Max stack depth reached by any ray
};

/// Counted traversal (R4): counters compiled in.
template <bool Count>
RayHit TraverseRay(const FlatBVH& bvh, std::span<const Triangle> tris, Ray ray,
                   TraversalStats* stats);

/// Summed stats over a ray set; optional per-ray output for heatmaps (R5).
TraversalStats TraceRaySet(const FlatBVH& bvh, std::span<const Triangle> tris,
                           std::span<const Ray> rays,
                           std::span<RayHit> outHits = {});

} // namespace nosp::spatial
```

Notes:
- `Triangle` is a local POD `{ Vector3 v0, v1, v2; }` defined in this header
  (deferred to `core-geometry-math` per §2).
- `Ray` is raylib's `Ray` (types only — same convention as OrbitRig: no
  raylib function calls in the math core).
- `RayHit` gains `triTests` (beyond the tracker sketch) so heatmaps work
  without a second instrumented pass; `TraversalStats.maxDepth` counts peak
  stack usage per ray, maxed across the set.

## 5. Algorithm

```
TraverseRay<Count>(bvh, tris, ray):
    stack = [0]; stats-local: boxTests, triTests, maxDepth
    best.t = -1; tmin = 0; tmax = +inf (via slab-entered box t)
    while stack not empty:
        idx = pop
        node = nodes[idx]
        maxDepth = max(maxDepth, depth)
        if Count: boxTests++
        hit, tnear = SlabTest(node.box, ray)     # IEEE inf-safe, no div by 0
        if not hit or tnear > best.t (or > tmax): continue   # prune (R2 tmax shrink)
        if node.count > 0:                        # leaf
            for p in [node.leftOrFirst, +node.count):
                if Count: triTests++
                thit = MöllerTrumbore(tris[primIndices[p]], ray)
                if 0 < thit < best.t (or best.t < 0): best = (thit, p)
        else:
            near, far = OrderChildren(node, ray.sign)  # near-child-first (R2)
            push far; push near                       # LIFO => near pops first
    return best
```

- `tmax` shrink: after a hit, prune boxes with `tnear > best.t`.
- Traversal order is a pure function of (node, ray sign) ⇒ counters are
  deterministic (R7) with no sorting or timing involved.
- Stack overflow guard: depth 64 exceeded → stop descending (count
  `maxDepth = 64`), never write past the array. Documented in the header.

## 6. Implementation steps

1. [x] Header: `BvhNode`, `FlatBVH`, `RayHit`, `TraversalStats`, local `Triangle`, `static_assert`s (compiles standalone).
2. [x] `SlabTest` + `MöllerTrumbore` in the private namespace (double-free epsilon policy documented).
3. [x] `TraverseRay<true>`: iterative stack, near-first ordering, tmax shrink, counters.
4. [x] `TraverseRay<false>`: same path via the template flag; `static_assert`/size check that counter code is absent (compile the uncounted variant and assert no counter increments via a trait or by construction).
5. [x] `TraceRaySet`: loop, sum stats, optional per-ray `RayHit` output.
6. [x] Test helper: hand-build a 2–3 level `FlatBVH` over a known triangle set (unit box + diagonal quad).
7. [x] CMake: add `tests/spatial/test_traversal_kernel.cpp` + `src/spatial/TraversalKernel.cpp` to a `nosp_traversal_tests` target (own `main()`).
8. [x] Tests (section 7).
9. [x] Review: `const`, no per-ray allocations (stack is value-type), `reserve` in builders, naming.

## 7. Tests

| Test | Assertion |
|------|-----------|
| layout | `sizeof(BvhNode) == 32`, `alignof == 32` (compile-time; runtime echo) |
| parity | 10,000 seeded random rays: `TraverseRay<true>` closest hit == brute-force over all triangles (t within 1e-5, same prim; both-miss counts equal) — 100% match required |
| determinism | Run the 10k set twice: `memcmp`-equal per-ray hits AND identical summed counters |
| counters-are-real | Rays that hit: `triTests > 0`; empty-set rays contribute 0; manual count on a 1-triangle scene equals 1 |
| counted-vs-uncounted | `TraverseRay<false>` produces identical hits to `<true>` (counters don't perturb the path) |
| max-depth | Deep chain (64+ levels attempted) never overflows: survives, `maxDepth <= 64` |
| degenerate rays | Ray parallel to a slab axis (division by zero → ±inf) still classifies correctly; zero-length direction doesn't hang |
| batch | `TraceRaySet` sums equal the per-ray loop sum; `outHits` populated when span given, untouched when empty |

## 8. Edge cases & risks

| Risk | Mitigation |
|------|------------|
| Float division by zero in slab test | Precompute `1/d` with IEEE inf; parallel slab handled by standard min/max ordering |
| Stack overflow (deep BVH) | Fixed 64-entry guard; document that builders must cap depth ≤ 64 (the future BVH builder inherits this) |
| Counter overhead skewing "uncounted" benchmarks | `<bool Count>` template: false branch emits no increments (verified by test + inspection) |
| Hit-at-ray-origin (`t == 0`) ambiguity | Accept `t >= 0` with epsilon 1e-6f documented; brute-force reference uses the same epsilon so parity is well-defined |
| `primIndices` out of range (caller bug) | Debug `assert`; release trusts the container (KISS: builders are in-repo) |

## 9. Acceptance criteria

- [x] All tests pass (`nosp_traversal_tests`, registered in CTest).
- [x] 10k-ray closest-hit parity with brute force = 100%.
- [x] Identical inputs → identical counters across runs.
- [x] No heap allocation in the traversal hot path (stack/value types only).
- [x] Tracker sub-tasks `flat-node-layout`, `iterative-traversal`,
      `counter-instrumentation`, `batch-trace`, `kernel-tests` ticked.

## 10. Future extensions

- Migrate `Triangle`/slab/Möller–Trumbore into `core-geometry-math` when that item lands.
- `span<const Triangle>` → indexed vertex buffer (mesh-wide) for bunny-scale scenes.
- Per-ray `maxDepth` histogram for the heatmap consumer.
