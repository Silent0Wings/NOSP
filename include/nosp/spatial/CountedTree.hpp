#pragma once

// CountedTree — the one common counted traversal form every spatial backend is
// exported to, plus the single counted ray kernel that walks it
// (plan_per_view_structure_selection.md Stage 1 Item 1; consumed by
// plan_partitioner_gradient.md Stage 1 Item 2 and by layout variant A's
// `equals_structure_selector` / `equals_plain_query` gates).
//
// Rules this header exists to enforce:
//   * ONE kernel counts. Exporters only translate structure; they never
//     increment a counter. `TraverseCountedTree` is the only ray-side
//     increment site (`single_counter_enforced`).
//   * Bit-parity with the existing label kernel. A FlatBVH exported to a
//     CountedTree must give bit-identical `t`, `prim`, `boxTests` and
//     `triTests` to `TraverseRay<true>` (`TraversalKernel.hpp`), which is why
//     the traversal order, the slab test and the tmax-shrink rule below are
//     copied verbatim rather than "improved".
//   * Exact ray segments. A layout splits a ray into front-to-back segments;
//     the kernel honours `[tMin, tMax]` without touching raylib's `Ray`
//     (which carries no parameter range). With the default `tMin = 0.0f` the
//     float path is byte-for-byte the one `TraverseRay` takes.
//   * Zero allocation per query. The stack and the child ordering buffer are
//     sized once by `CountedScratch::Reserve` and then only written through.

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>
#include <utility>
#include <vector>

namespace nosp::spatial {

/// One node of the common counted form. Nodes are stored in preorder;
/// `nodes[0]` is the root.
///
/// `childCount > 0` -> internal: children occupy
///   `nodes[firstChild .. firstChild + childCount)`.
/// `childCount == 0` -> leaf: primitives occupy
///   `primIndices[firstPrim .. firstPrim + primCount)`.
///
/// `axis` is the split axis hint used ONLY to reproduce the binary
/// near-child-first ordering of `TraverseRay` exactly (0/1/2 = X/Y/Z, low two
/// bits are read). It is meaningful for two-child nodes and ignored for wider
/// ones, which order children by slab entry distance instead.
struct CountedNode {
    BoundingBox box{};
    std::uint32_t firstChild = 0;
    std::uint16_t childCount = 0;
    std::uint8_t axis = 0;
    std::uint8_t pad = 0;
    std::uint32_t firstPrim = 0;
    std::uint32_t primCount = 0;
};

static_assert(sizeof(CountedNode) == 40,
              "CountedNode is a 40-byte POD: BoundingBox(24) + 4 + 2 + 1 + 1 + 4 + 4. "
              "Changing it changes the exported-tree memory report.");

struct CountedTree {
    std::vector<CountedNode> nodes;             ///< Preorder; nodes[0] is the root
    std::vector<std::uint32_t> primIndices;     ///< Caller-space triangle ids
    std::uint16_t maxChildren = 0;              ///< 2 (BVH/kd), 8 (octree), M (R-tree)
    std::uint32_t maxDepth = 0;                 ///< Longest root-to-leaf path
};

/// Per-worker traversal scratch, sized once and never resized inside a query.
struct CountedScratch {
    std::vector<std::uint32_t> stack;
    std::vector<std::pair<float, std::uint32_t>> childOrder;

    /// Allocate for \p tree. Call once at build time; every later traversal
    /// only writes into the reserved storage, so `TraverseCountedTree` never
    /// allocates. Sizing is an upper bound (`nodes.size() + 2` slots), never a
    /// guess that can be exceeded by a malformed tree.
    void Reserve(const CountedTree& tree);

    /// True when this scratch can traverse \p tree without hitting the
    /// reservation guard.
    ///
    /// This exists because the guard's behaviour is SAFE BUT WRONG: a traversal
    /// whose stack is too small descends the near child only, so it neither
    /// crashes nor overflows, it simply reports fewer node tests than the tree
    /// really costs. A silent undercount is the one failure mode a measurement
    /// kernel must not have, so a caller that shares one scratch across several
    /// trees (a bucket) can assert this per tree instead of trusting arithmetic.
    [[nodiscard]] bool IsReservedFor(const CountedTree& tree) const noexcept;
};

namespace detail {

/// Near-child-first ordering rule for a two-child node — a verbatim copy of
/// `TraverseRay`'s `node.axis & 3u` switch (case 2 and 3 both mean Z). Keeping
/// it identical is what makes the FlatBVH export bit-comparable with the label
/// kernel; do not "simplify" it into a generic sort for binary nodes.
[[nodiscard]] inline bool NearIsFirstChild(std::uint8_t axis, const Ray& ray) noexcept {
    switch (axis & 3u) {
        case 0:  return ray.direction.x >= 0.0f;
        case 1:  return ray.direction.y >= 0.0f;
        default: return ray.direction.z >= 0.0f;
    }
}

} // namespace detail

/// Iterative closest-hit traversal of a CountedTree.
///
/// Only the ray interval `[tMin, tMax]` is considered: the ray origin is moved
/// to `tMin` (a no-op for the default `tMin == 0.0f`, so the whole-view layout
/// keeps the label kernel's exact float path) and a hit is accepted only while
/// `t <= tMax`. Returned `t` is always in the caller's ray parameter space.
///
/// \tparam Count  true = count box/triangle tests (ground-truth labels);
///                false = `if constexpr`-eliminated counters, for timing.
/// \param  scratch must have been `Reserve`d for \p tree. A tree deeper than
///                the reserved stack is descended near-child-only instead of
///                overrunning the buffer (same policy as `TraverseRay`).
template <bool Count>
[[nodiscard]] RayHit TraverseCountedTree(const CountedTree& tree,
                                         std::span<const Triangle> tris,
                                         const Ray& ray,
                                         CountedScratch& scratch,
                                         TraversalStats* stats = nullptr,
                                         float tMin = 0.0f,
                                         float tMax = 1e30f) noexcept {
    RayHit hit;
    if (tree.nodes.empty()) return hit;

    // Segment support without touching raylib's Ray: shift the origin forward
    // by tMin. tMin == 0.0f keeps the origin bit-identical (x + d*0 == x).
    Ray local{};
    local.position = ray.position;
    local.direction = ray.direction;
    if (tMin != 0.0f) {
        local.position.x = ray.position.x + ray.direction.x * tMin;
        local.position.y = ray.position.y + ray.direction.y * tMin;
        local.position.z = ray.position.z + ray.direction.z * tMin;
    }
    const float localMax = (tMin != 0.0f) ? (tMax - tMin) : tMax;

    auto& stack = scratch.stack;
    const std::size_t stackCap = stack.size();
    if (stackCap == 0) return hit; // Reserve() was never called: caller bug

    std::uint32_t sp = 0;
    stack[sp++] = 0;

    // Reciprocal direction computed once; the shared slab test reuses it.
    const Vector3 invDir = {
        1.0f / local.direction.x,
        1.0f / local.direction.y,
        1.0f / local.direction.z
    };

    float bestT = -1.0f;
    std::uint32_t depthPeak = 1;

    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        if (idx >= tree.nodes.size()) continue; // malformed tree guard
        const CountedNode& node = tree.nodes[idx];

        if constexpr (Count) ++hit.boxTests;

        // tmax shrink: boxes entering beyond the closest hit so far miss.
        const float nodeMax = (bestT >= 0.0f) ? bestT : localMax;
        const float tnear = detail::SlabTestInv(node.box, local, invDir, nodeMax);
        if (tnear < 0.0f) continue;

        if (node.childCount == 0) {
            // Leaf: primitives tested in index order (deterministic).
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t primIdx = node.firstPrim + k;
                if (primIdx >= tree.primIndices.size()) break; // caller bug guard
                const std::uint32_t prim = tree.primIndices[primIdx];
                if (prim >= tris.size()) continue;
                if constexpr (Count) ++hit.triTests;
                const float t = detail::TriIntersect(tris[prim], local);
                if (t >= 0.0f && t <= localMax && (bestT < 0.0f || t < bestT)) {
                    bestT = t;
                    hit.t = t;
                    hit.prim = prim;
                }
            }
            continue;
        }

        const std::uint32_t first = node.firstChild;
        const std::uint32_t count = node.childCount;
        if (first >= tree.nodes.size()) continue;      // malformed tree guard
        const std::uint32_t avail = static_cast<std::uint32_t>(tree.nodes.size() - first);
        const std::uint32_t n = (count < avail) ? count : avail;

        if (sp + n > stackCap) {
            // Reserved stack too small: descend the first child only, never
            // write past the buffer (mirrors TraverseRay's depth cap).
            stack[sp++] = first;
            depthPeak = static_cast<std::uint32_t>(stackCap);
            continue;
        }

        if (n == 2) {
            // Binary node: the label kernel's sign-based rule, verbatim.
            const std::uint32_t nearIdx = detail::NearIsFirstChild(node.axis, local) ? first : (first + 1);
            const std::uint32_t farIdx = (nearIdx == first) ? (first + 1) : first;
            stack[sp++] = farIdx;
            stack[sp++] = nearIdx;
            if (sp > depthPeak) depthPeak = sp;
            continue;
        }

        // Wider node: near-first by slab entry distance, stable on ties.
        auto& order = scratch.childOrder;
        if (order.size() < n) {
            // Reserve() was undersized for this node: keep the raw index order
            // rather than allocating inside a query.
            for (std::uint32_t k = 0; k < n; ++k) stack[sp++] = first + k;
            if (sp > depthPeak) depthPeak = sp;
            continue;
        }
        for (std::uint32_t k = 0; k < n; ++k) {
            const CountedNode& child = tree.nodes[first + k];
            order[k] = { detail::SlabTestInv(child.box, local, invDir, localMax), first + k };
        }
        // Insertion sort: n is small (<= maxChildren) and this keeps the order
        // deterministic and allocation-free.
        for (std::uint32_t a = 1; a < n; ++a) {
            const auto key = order[a];
            std::uint32_t b = a;
            while (b > 0 && order[b - 1].first > key.first) {
                order[b] = order[b - 1];
                --b;
            }
            order[b] = key;
        }
        // LIFO: push farthest last so the nearest is popped first.
        for (std::uint32_t k = n; k > 0; --k) stack[sp++] = order[k - 1].second;
        if (sp > depthPeak) depthPeak = sp;
    }

    if (hit.t >= 0.0f && tMin != 0.0f) hit.t += tMin; // back to caller space

    if (stats) {
        stats->boxTests += hit.boxTests;
        stats->triTests += hit.triTests;
        if (depthPeak > stats->maxDepth) stats->maxDepth = depthPeak;
    }
    return hit;
}

} // namespace nosp::spatial
