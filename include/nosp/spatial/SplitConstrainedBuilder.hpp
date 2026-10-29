#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"   // SplitPlane (Triangle via TraversalKernel)
#include "nosp/spatial/TraversalKernel.hpp" // FlatBVH, BvhNode, kMaxStackDepth

#include <cmath>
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

namespace detail {

/// Padded 4-lane box for the SAH sweep's SSE fold (lane 3 is scratch and is
/// never read as geometry). Defined here, not in the .cpp, because
/// PrimRecord is stored by value in BuildArena and must be a complete type.
struct PadBox {
    float mn[4]; ///< min.x, min.y, min.z, scratch
    float mx[4]; ///< max.x, max.y, max.z, scratch
};

/// Per-primitive build record, filled and read only by SplitConstrainedBuilder.cpp
/// (its PrimRec alias): centroid plus the tight AABB of the finite vertices.
struct PrimRecord {
    Vector3 centroid;
    PadBox box;
    bool seen;
};

} // namespace detail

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

    /// Per-primitive record cache and the byte snapshot of the triangle span it
    /// was derived from (SplitConstrainedBuilder.cpp). Arena-owned, not
    /// thread_local: a thread_local std::vector is destroyed at thread exit,
    /// which crashed MinGW g++ 14 worker threads (backlog
    /// mingw-thread-exit-heap-corruption). A hit is validated by an exact byte
    /// comparison in PrepareArena, so the cache can only ever be content-correct.
    /// Reset() leaves both members alone so the cache survives across builds.
    std::vector<detail::PrimRecord> primRecs;
    std::vector<Triangle> primRecsSrc;

    /// Scratch for OptimalSliceEvaluator's debug-only camera coherence probe
    /// (five probe rays regenerated per call). Arena-owned for the same reason.
    std::vector<Ray> coherenceProbe;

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
/// comparison per build. Memory: one extra 36-byte-per-triangle snapshot, owned
/// by the arena (BuildArena::primRecsSrc).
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
    /// call would resize the prim-record cache (BuildArena::primRecs) and dangle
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
    /// call would resize the prim-record cache (BuildArena::primRecs) and dangle
    /// the outer BuildCtx::recs alias (asserted in debug builds).
    ///
    /// Child-slot contract (forced-root-child-order, 2026-10-06): the root's
    /// axis field is the dominant axis of the plane normal, and its LEFT slot
    /// holds the side with the smaller coordinate along that axis -- the same
    /// layout every SAH node has, which the kernel's near-first ordering
    /// assumes. Which side of the plane is h >= 0 therefore does NOT decide
    /// the slot. Consequence: forcing SAH's own root partition reproduces
    /// BuildDefaultSAH's traversal cost exactly (pinned by a regression test).
    /// Degenerate roots (one side empty, e.g. t=0/1) fall back to a single-leaf tree (one stderr log). That
    /// tree's box tests equal the ray count, so it wins any box-test sweep: NEVER score it as a candidate --
    /// gate every result with HasUsableRoot() (TraversalKernel.hpp), which is false for this fallback.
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
    /// Explicit-plane node kind (multi-level-mixed-family-labels): `axis ==
    /// kOrientedAxis` forces exactly SplitPlane::Oriented(normal, d), resolved by
    /// the caller (a family's PlaneFromParams on that node's own triangles; see
    /// nosp_pred_eval's tree mode); `t` is unused. Same advisory fallback as
    /// axis nodes (one-sided / below minTriangleRatio -> SAH at that node).
    static constexpr int kOrientedAxis = 3;

    struct PlaneNode {
        int axis = -1;          ///< -1 => absent; 0/1/2 axis-aligned; kOrientedAxis (3) explicit plane
        float t = 0.5f;         ///< axis nodes: normalized offset within the node's own AABB, clamped [0.05, 0.95]
        bool present = false;   ///< false => this subtree recurses with pure binned SAH
        Vector3 normal{ 0.0f, 0.0f, 0.0f }; ///< explicit-plane nodes only: unit plane normal
        float d = 0.0f;         ///< explicit-plane nodes only: plane offset (h = n.x - d)

        [[nodiscard]] bool Active() const noexcept {
            if (!present || axis < 0 || axis > kOrientedAxis) return false;
            if (axis < kOrientedAxis) return true;
            return normal.x * normal.x + normal.y * normal.y + normal.z * normal.z > 0.0f;
        }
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
    /// prim-record cache, BuildArena::primRecs, as the other Build*() entries).
    [[nodiscard]] static FlatBVH BuildWithSplitTree(std::span<const Triangle> tris,
                                                    std::span<const PlaneNode> preorderPlanes,
                                                    const BuildConfig& cfg,
                                                    BuildArena& arena);
};

/// Ordering axis for a FORCED root node: the dominant component of the plane
/// normal (ties resolve to the lowest axis). Exactly the plane's axis for an
/// axis-aligned plane; for an oriented root it is the axis along which the
/// kernel orders the two children (see SplitConstrainedBuilder.cpp).
[[nodiscard]] inline int OrderingAxis(const SplitPlane& plane) noexcept {
    const float ax = std::fabs(plane.normal.x);
    const float ay = std::fabs(plane.normal.y);
    const float az = std::fabs(plane.normal.z);
    if (ax >= ay && ax >= az) return 0;
    if (ay >= az) return 1;
    return 2;
}

/// Ordering residual of an oriented root (`oriented-root-ordering-is-approximate`):
/// the fraction of rays whose direction sign on OrderingAxis(plane), times the
/// normal's sign there, disagrees with sign(dot(dir, n)). Those rays visit the
/// far child first. 0 for an axis-aligned plane by construction; rays with
/// dot(dir, n) == 0 or dir[axis] == 0 count as agreeing. No allocation.
[[nodiscard]] inline double OrderingMismatchFraction(const SplitPlane& plane,
                                                     std::span<const Ray> rays) noexcept {
    if (rays.empty()) return 0.0;
    const int a = OrderingAxis(plane);
    const float na = a == 0 ? plane.normal.x : (a == 1 ? plane.normal.y : plane.normal.z);
    std::size_t bad = 0;
    for (const Ray& r : rays) {
        const float da = a == 0 ? r.direction.x : (a == 1 ? r.direction.y : r.direction.z);
        const float dn = r.direction.x * plane.normal.x + r.direction.y * plane.normal.y +
                         r.direction.z * plane.normal.z;
        const float byAxis = da * na;
        if ((byAxis > 0.0f && dn < 0.0f) || (byAxis < 0.0f && dn > 0.0f)) ++bad;
    }
    return double(bad) / double(rays.size());
}

} // namespace nosp::spatial
