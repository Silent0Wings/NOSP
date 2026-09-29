#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"   // SplitPlane (Triangle via TraversalKernel)
#include "nosp/spatial/TraversalKernel.hpp" // FlatBVH, BvhNode, kMaxStackDepth

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Minimal build configuration.
///
/// FROZEN LOCAL COPY pending the `partition-config-schema` task (tracker
/// Depends-on edge deferred; same pattern as `Triangle` in
/// TraversalKernel.hpp). When PartitionConfig.hpp lands this becomes an
/// alias and the fields map 1:1. See
/// plan_split_constrained_bvh_builder.md section 4.1.
struct BuildConfig {
    std::uint16_t leafSize = 4;    ///< Max primitives per leaf [1, 64]
    std::uint16_t binCount = 16;   ///< Centroid buckets per axis [2, 64]
    std::uint16_t maxDepth = 48;   ///< Hard depth cap (clamped to kMaxStackDepth-1)
    float traversalCost = 1.0f;    ///< Ct: node traversal cost (spec default 1.0)
    float intersectionCost = 1.2f; ///< Ci: primitive intersection cost (1.2)
};

/// Reusable build arena: capacities survive across builds, contents do not.
/// Reserve once per worker; every Build*() clears and reuses storage, so a
/// warm arena performs zero heap allocations for its own scratch (R3) — but
/// see the CopyOut note on the Build*() entry points: the returned FlatBVH
/// owns its two vectors, so each build still allocates them.
struct BuildArena {
    std::vector<BvhNode> nodes;                ///< Emission buffer (preorder)
    std::vector<std::uint32_t> indices;        ///< Scratch: current primitive set
    std::vector<std::uint32_t> centroidsOrder; ///< Scratch: binning order
    std::vector<float> centroids;              ///< Scratch: 3N centroid coords

    /// Idempotent growth: reserves enough for a build over \p triangleCount
    /// triangles. Called once at Build* entry; mid-build growth is a bug
    /// (asserted in debug).
    void Reserve(std::uint32_t triangleCount) noexcept;

    /// Drop contents, keep capacity.
    void Reset() noexcept;
};

/// Binned-SAH BVH builder with a forced-root-split overload.
///
/// One builder, two entry points (spec: supervised_brute_force_search_pipeline
/// section 2): BuildDefaultSAH is the unconstrained baseline; BuildWithSplit
/// forces the ROOT plane to a candidate and recurses with identical SAH, so
/// only the root decision varies between candidates.
///
/// Determinism (R6): identical inputs + config produce bit-identical output.
/// SAH ties break by (axis, binBoundary) ascending; no unordered containers,
/// no timing, no parallelism.
///
/// Output contract (R5): preorder `FlatBVH` consumable by
/// instrumented-traversal-kernel's TraverseRay/TraceRaySet directly.
/// Every input triangle appears exactly once across leaf ranges (R7).
///
/// Triangle-span contract: callers MAY mutate the triangle span in place
/// between builds. The internal per-primitive record cache validates span
/// content byte-exactly against a snapshot, so any change — in place or via a
/// fresh span — invalidates it and the records are recomputed.
/// There is no silent wrong-tree path for any caller. Cost: one O(N) byte
/// comparison per build. Memory: one extra 36-byte-per-triangle thread_local
/// snapshot.
class SplitConstrainedBuilder {
public:
    /// Unconstrained binned-SAH baseline.
    /// Returns a FlatBVH BY VALUE: the arena supplies only the scratch, while
    /// the result's nodes/primIndices vectors are copied out per call
    /// (SplitConstrainedBuilder.cpp CopyOut — two allocations per build, the
    /// documented trade-off for a value-returning API). Both Build*() entry
    /// points have that cost, so callers measuring per-refit allocations
    /// should budget for it rather than expect an arena-backed view.
    ///
    /// Precondition: MUST NOT be called re-entrantly on the same thread. A nested
    /// call would resize the shared thread_local prim-record buffers and dangle
    /// the outer BuildCtx::recs alias (asserted in debug builds).
    [[nodiscard]] static FlatBVH BuildDefaultSAH(std::span<const Triangle> tris,
                                                 const BuildConfig& cfg,
                                                 BuildArena& arena);

    /// Root split FORCED to \p rootPlane (axis-aligned OR oriented, R2/R4);
    /// both children recurse with standard binned SAH.
    ///
    /// Precondition: MUST NOT be called re-entrantly on the same thread. A nested
    /// call would resize the shared thread_local prim-record buffers and dangle
    /// the outer BuildCtx::recs alias (asserted in debug builds).
    ///
    /// Child-slot contract (forced-root-child-order, 2026-10-06): the root's
    /// axis field is the dominant axis of the plane normal, and its LEFT slot
    /// holds the side with the smaller coordinate along that axis -- the same
    /// layout every SAH node has, which the kernel's near-first ordering
    /// assumes. Which side of the plane is h >= 0 therefore does NOT decide
    /// the slot. Consequence: forcing SAH's own root partition reproduces
    /// BuildDefaultSAH's traversal cost exactly (pinned by a regression test).
    /// Degenerate roots (one side empty, e.g. t=0/1 candidates) fall back to
    /// a single-leaf tree with a one-shot stderr log — never a childless
    /// internal node, never a silent empty tree.
    [[nodiscard]] static FlatBVH BuildWithSplit(std::span<const Triangle> tris,
                                                const SplitPlane& rootPlane,
                                                const BuildConfig& cfg,
                                                BuildArena& arena);

    /// In-place overload writing into caller-owned FlatBVH to reuse capacity.
    static void BuildWithSplit(std::span<const Triangle> tris,
                               const SplitPlane& rootPlane,
                               const BuildConfig& cfg,
                               BuildArena& arena,
                               FlatBVH& outBvh);
};

} // namespace nosp::spatial
