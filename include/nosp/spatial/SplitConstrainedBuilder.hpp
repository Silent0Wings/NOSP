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
    /// Degenerate-split threshold shared with MeshSplitter::ValidateSplit. Only
    /// consulted by BuildWithSplitTree's forced nodes, which must reject the
    /// same skewed planes the labeler rejected; the SAH cascade has its own
    /// profitability guard and never reads it. Defaults to the frozen 0.05 the
    /// labeler uses, so a default-configured label and build always agree.
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio;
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

    /// In-place overload writing into caller-owned FlatBVH to reuse capacity
    /// (the SAH twin of the in-place BuildWithSplit below): once \p outBvh has
    /// held a tree at least this large, the copy-out allocates nothing.
    static void BuildDefaultSAH(std::span<const Triangle> tris,
                                const BuildConfig& cfg,
                                BuildArena& arena,
                                FlatBVH& outBvh);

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

    /// One forced internal node of a depth-`D` tree, addressed by PREORDER index
    /// of a full binary tree: node \p i has children 2i+1 (the LOWER side of
    /// node i's plane along its axis) and 2i+2 (the UPPER side). Budget `D`
    /// forces nodes [0, 2^D - 1); budget 3 forces [0, 7).
    ///
    /// The plane is NODE-LOCAL: `(axis, t)` is resolved against the node's own
    /// tight AABB by the builder (`SplitPlane::AxisAligned(axis, nodeBox, t)`),
    /// which is the same convention `DatasetRecord::bestT` and
    /// `DepthPlaneNode::t` use. Storing (axis, t) rather than a world-space
    /// `SplitPlane` is what makes a label replayable at runtime without
    /// shipping world-space bounds: the builder re-derives the node's box by
    /// walking the same forced splits, and the plane follows.
    struct PlaneNode {
        int axis = -1;          ///< -1 => absent; else 0/1/2
        float t = 0.5f;         ///< normalized offset within the node's own AABB, clamped [0.05, 0.95]
        bool present = false;   ///< false => this subtree recurses with pure binned SAH

        [[nodiscard]] bool Active() const noexcept { return present && axis >= 0; }
    };

    /// Multi-level forced-split build (backlog `depth-and-plane-predictor`,
    /// idea 08, plan Stage 1 Item 5).
    ///
    /// For every preorder node i in \p preorderPlanes with `Active()`, the split
    /// at that node is FORCED to `SplitPlane::AxisAligned(axis, nodeBox, t)`
    /// where `nodeBox` is that node's own tight AABB; every subtree below an
    /// absent node, and every node past the end of the span, recurses with
    /// standard binned SAH.
    ///
    /// CONTRACT (pinned by `build_with_split_tree_contract`):
    ///   * `preorderPlanes.empty()` or all-inactive   -> identical to BuildDefaultSAH.
    ///   * exactly node 0 active                      -> identical to BuildWithSplit
    ///                                                   with that root plane.
    ///   * A forced node whose triangle set cannot host a two-sided split
    ///     (one side empty, or below minTriangleRatio) falls back to the
    ///     standard SAH cascade AT THAT NODE -- never a childless internal
    ///     node, never a silently deleted hierarchy. This is deliberate and
    ///     differs from BuildWithSplit's root-only fallback (a single leaf),
    ///     because a mid-tree leaf would delete the whole subtree beneath it.
    ///   * `t` is clamped to [0.05, 0.95] before derivation.
    ///
    /// Determinism (R6) and the child-slot / near-first ordering contract are
    /// inherited unchanged from BuildWithSplit.
    ///
    /// Precondition: MUST NOT be called re-entrantly on the same thread (same
    /// thread_local prim-record cache as the other Build*() entries).
    [[nodiscard]] static FlatBVH BuildWithSplitTree(std::span<const Triangle> tris,
                                                    std::span<const PlaneNode> preorderPlanes,
                                                    const BuildConfig& cfg,
                                                    BuildArena& arena);
};

} // namespace nosp::spatial
