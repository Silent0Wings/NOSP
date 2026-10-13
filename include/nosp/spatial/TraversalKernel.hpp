#pragma once

#include "nosp/Core.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Triangle as a plain value POD. Lives here (not in core-geometry-math) until
/// that item lands; see plan_instrumented_traversal_kernel.md section 2.
struct Triangle {
    Vector3 v0, v1, v2;
};

/// One BVH node in flattened preorder layout.
///
/// count > 0  -> leaf: primitives [leftOrFirst, leftOrFirst + count)
/// count == 0 -> internal: left child at leftOrFirst, right at leftOrFirst + 1
struct alignas(32) BvhNode {
    BoundingBox box;
    std::uint32_t leftOrFirst;
    std::uint16_t count;
    std::uint8_t  axis;      ///< Split axis of the box (0/1/2), hint for child ordering
    std::uint8_t  pad = 0;
};
static_assert(sizeof(BvhNode) == 32, "BvhNode must be exactly 32 bytes.");
static_assert(alignof(BvhNode) == 32, "BvhNode must be 32-byte aligned.");

/// Flattened BVH: node array in preorder plus a primitive index array.
/// Built by tests or (later) split-constrained-bvh-builder; the kernel only reads.
struct FlatBVH {
    std::vector<BvhNode> nodes;             ///< Preorder; nodes[0] is the root
    std::vector<std::uint32_t> primIndices; ///< Indices into the caller's triangle array
};

/// Returns true if the FlatBVH has a valid, usable root with at least two sides (an internal node root).
/// A single-leaf fallback has one node (or malformed output) and is excluded from scored comparisons:
/// it minimises box tests by removing the hierarchy entirely (box tests == ray count).
[[nodiscard]] inline bool HasUsableRoot(const FlatBVH& bvh) noexcept {
    return bvh.nodes.size() > 1 && bvh.nodes[0].count == 0;
}

/// Result of one ray traversal.
struct RayHit {
    float t = -1.0f;             ///< Closest-hit ray parameter (< 0 = miss)
    std::uint32_t prim = 0;      ///< Hit primitive (caller-space index)
    std::uint32_t triTests = 0;  ///< Triangle tests for THIS ray (0 when uncounted)
    std::uint32_t boxTests = 0;  ///< Box tests for THIS ray (0 when uncounted)
};

/// Deterministic traversal counters — the measurement instrument for every
/// ground-truth label (spec section 2: Ct*boxTests + Ci*triTests).
struct TraversalStats {
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    std::uint32_t maxDepth = 0; ///< Peak stack depth reached by any ray
};

/// Composite traversal cost C = Ct*boxTests + Ci*triTests (spec section 2) —
/// the ground-truth quality figure for EVERY traversal comparison. Box tests
/// alone are gameable: a single-leaf tree performs exactly ONE box test per
/// ray (the global minimum) while still testing every triangle, so a
/// box-test-only reduction can reward deleting the hierarchy instead of
/// improving it. Any published box-test figure must carry its triTests and
/// this composite beside it (backlog `box-test-metric-is-gameable`).
///
/// Defaults match PartitionConfigSchema: Ct = 1.0, Ci = 1.2.
[[nodiscard]] inline double CompositeTraversalCost(std::uint64_t boxTests,
                                                   std::uint64_t triTests,
                                                   double ct = 1.0,
                                                   double ci = 1.2) {
    return ct * static_cast<double>(boxTests) + ci * static_cast<double>(triTests);
}

/// Convenience overload for accumulated counters (same formula, same defaults).
[[nodiscard]] inline double CompositeTraversalCost(const TraversalStats& stats,
                                                   double ct = 1.0,
                                                   double ci = 1.2) {
    return CompositeTraversalCost(stats.boxTests, stats.triTests, ct, ci);
}

/// Maximum traversal stack depth. Builders must emit BVHs no deeper than this;
/// the kernel stops descending at the cap and never writes past the array.
inline constexpr std::uint32_t kMaxStackDepth = 64;

namespace detail {

/// Slab test with IEEE-safe reciprocal direction (precomputed): parallel axes
/// yield +-inf, never NaN. Returns the entry distance tnear, or -1 on miss
/// (including when the box starts beyond \p tMax).
[[nodiscard]] float SlabTestInv(const BoundingBox& box, const Ray& ray,
                                const Vector3& invDir, float tMax);

/// Moller-Trumbore, double-sided (epsilon policy in the .cpp).
/// Returns t >= 0 on hit, -1 on miss.
[[nodiscard]] float TriIntersect(const Triangle& tri, const Ray& ray);

} // namespace detail

/// Iterative closest-hit traversal (spec: near-child-first ordering, tmax
/// shrinking on hit, fixed stack).
///
/// \tparam Count  true = count box/triangle tests (ground-truth labels);
///                false = uncounted path for benchmarking — the increments
///                are \c if constexpr -eliminated, so no counter code exists
///                in that instantiation (plan requirement R4).
///
/// Deterministic: child ordering depends only on the ray sign, never on
/// timing. No heap allocation: the stack is a value type.
template <bool Count>
[[nodiscard]] RayHit TraverseRay(const FlatBVH& bvh, std::span<const Triangle> tris,
                                 Ray ray, TraversalStats* stats) {
    RayHit hit;
    if (bvh.nodes.empty()) return hit;

    std::array<std::uint32_t, kMaxStackDepth> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0;

    float bestT = -1.0f;
    std::uint32_t depthPeak = 1;

    // Reciprocal direction computed once; slab tests reuse it (inf-safe).
    const Vector3 invDir = {
        1.0f / ray.direction.x,
        1.0f / ray.direction.y,
        1.0f / ray.direction.z
    };

    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const BvhNode& node = bvh.nodes[idx];

        if constexpr (Count) ++hit.boxTests;

        // tmax shrink (R2): boxes entering beyond the closest hit so far miss.
        const float tMax = (bestT >= 0.0f) ? bestT : 1e30f;
        const float tnear = detail::SlabTestInv(node.box, ray, invDir, tMax);
        if (tnear < 0.0f) continue;

        if (node.count > 0) {
            // Leaf: primitives tested in index order (deterministic).
            for (std::uint16_t k = 0; k < node.count; ++k) {
                const std::uint32_t primIdx = node.leftOrFirst + k;
                if (primIdx >= bvh.primIndices.size()) break; // caller bug guard
                const std::uint32_t prim = bvh.primIndices[primIdx];
                if (prim >= tris.size()) continue;
                if constexpr (Count) ++hit.triTests;
                const float t = detail::TriIntersect(tris[prim], ray);
                if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                    bestT = t;
                    hit.t = t;
                    hit.prim = prim;
                }
            }
        } else {
            // Internal: near child first by ray sign (LIFO: push far first).
            const std::uint32_t left = node.leftOrFirst;
            const std::uint32_t right = left + 1;
            if (right >= bvh.nodes.size()) break; // malformed tree guard

            bool nearIsLeft;
            switch (node.axis & 3u) {
                case 0:  nearIsLeft = ray.direction.x >= 0.0f; break;
                case 1:  nearIsLeft = ray.direction.y >= 0.0f; break;
                default: nearIsLeft = ray.direction.z >= 0.0f; break;
            }
            const std::uint32_t nearIdx = nearIsLeft ? left : right;
            const std::uint32_t farIdx = nearIsLeft ? right : left;

            if (sp + 2 <= kMaxStackDepth) {
                stack[sp++] = farIdx;
                stack[sp++] = nearIdx;
                if (sp > depthPeak) depthPeak = sp;
            } else {
                // Depth cap: descend the near child only, never overflow.
                stack[sp++] = nearIdx;
                depthPeak = kMaxStackDepth;
            }
        }
    }

    if (stats) {
        stats->boxTests += hit.boxTests;
        stats->triTests += hit.triTests;
        if (depthPeak > stats->maxDepth) stats->maxDepth = depthPeak;
    }
    return hit;
}

/// Trace a ray set: \p stats receives summed counters; \p outHits (when
/// non-empty) receives per-ray results for heatmaps. Uses the counted path —
/// this is the ground-truth label generator.
[[nodiscard]] TraversalStats TraceRaySet(const FlatBVH& bvh,
                                         std::span<const Triangle> tris,
                                         std::span<const Ray> rays,
                                         std::span<RayHit> outHits = {});

} // namespace nosp::spatial
