#pragma once

// SidedSplitBuilder — per-side build budgets under one forced root plane
// (asymmetric-split-depth-experiment, plan Stage 1 Items 1-2).
//
// Composes the EXISTING public builder API only (SplitConstrainedBuilder::
// BuildDefaultSAH / BuildWithSplitTree and MeshSplitter::ClassifyTriangles);
// SplitConstrainedBuilder.cpp and OptimalSliceEvaluator.cpp are untouched.
//
// Layout contract (unchanged from SplitConstrainedBuilder):
//   * node 0 is the forced root; its two children are nodes 1 and 2, the
//     LEFT slot (1) holding the LOWER side along the root's ordering axis;
//   * a child's subtree is emitted DFS right after its slot pair is pushed,
//     so the result is bit-identical to BuildWithSplit when both sides use
//     the same configuration (see BuildWithSplitSided).
//
// Near / far: the root child whose box is nearer the camera (NearIsFirst)
// receives SideBuildConfig::nearCfg, the other receives farCfg. The slot a
// side occupies is still decided by geometry (lower = left), never by
// near/far; SideInfo reports both.
//
// Depth semantics: BuildConfig::maxDepth is ABSOLUTE, exactly as in
// BuildWithSplit (a node at depth d on a side may split iff d < maxDepth).
// So maxDepth = 1 makes that side a single leaf (its child sits at depth 1),
// and nearCfg == farCfg == cfg reproduces BuildWithSplit(cfg) byte for byte.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"          // SplitPlane
#include "nosp/spatial/SplitConstrainedBuilder.hpp" // BuildConfig, BuildArena, PlaneNode
#include "nosp/spatial/TraversalKernel.hpp"        // FlatBVH, Triangle, detail::SlabTestInv

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct HierarchicalLabel; // HierarchicalLabeler.hpp (kept out of this header)

/// Per-side build configuration. The sides are the root's two children,
/// assigned by NearIsFirst; the slot order is not affected by this choice.
struct SideBuildConfig {
    BuildConfig nearCfg{}; ///< Budget (leafSize, maxDepth, ...) of the near child's subtree
    BuildConfig farCfg{};  ///< Budget of the far child's subtree
};

/// Outcome of one sided build (optional out-parameter).
struct SideInfo {
    std::uint32_t nearChildSlot = 0; ///< Global node index of the near child: 1 or 2
    bool nearIsLeft = true;          ///< true when the near child is the LEFT slot (lower side)
    std::uint32_t leftCount = 0;     ///< Primitives under the left (lower) child
    std::uint32_t rightCount = 0;    ///< Primitives under the right (upper) child
    std::uint32_t leftNodes = 0;     ///< Nodes in the left subtree (root included)
    std::uint32_t rightNodes = 0;    ///< Nodes in the right subtree (root included)
    bool degenerateRoot = false;     ///< Root plane one-sided: single-leaf fallback (never score it)
};

/// Far-share diagnostic (asymmetric-split-depth-experiment, far-share-diagnostic).
///
/// Every counted box and triangle test of a closest-hit traversal is attributed
/// to: the root node itself (kRoot), the camera-near root child (near), or the
/// camera-far root child (far). Attribution follows the subtree a node belongs
/// to, the traversal order and pruning are those of TraverseRay<true>, so the
/// sums equal TraceRaySet's counters for the same tree and rays.
///
/// f = far cost / total cost, with total = Ct*boxTests + Ci*triTests over all
/// three buckets (the root's own box test is in the denominator).
struct FarShareStats {
    bool nearIsLeft = true;          ///< camera-near root child is the LEFT slot
    std::uint64_t boxRoot = 0;       ///< box tests on the root node (one per ray)
    std::uint64_t boxNear = 0;
    std::uint64_t boxFar = 0;
    std::uint64_t triNear = 0;
    std::uint64_t triFar = 0;
    double rootCost = 0.0;           ///< Ct * boxRoot
    double nearCost = 0.0;           ///< Ct * boxNear + Ci * triNear
    double farCost = 0.0;            ///< Ct * boxFar + Ci * triFar
    double totalCost = 0.0;          ///< rootCost + nearCost + farCost
    double farShare = 0.0;           ///< farCost / totalCost, 0 when totalCost == 0
};

/// Entry depth of a box along the camera forward axis: the smallest
/// (corner - eye) . forward over the 8 corners. Smaller = nearer.
[[nodiscard]] inline float EntryDepthAlongForward(const BoundingBox& box,
                                                  const Vector3& eye,
                                                  const Vector3& fwd) noexcept {
    float best = std::numeric_limits<float>::infinity();
    for (int c = 0; c < 8; ++c) {
        const float x = (c & 1) ? box.max.x : box.min.x;
        const float y = (c & 2) ? box.max.y : box.min.y;
        const float z = (c & 4) ? box.max.z : box.min.z;
        const float d = (x - eye.x) * fwd.x + (y - eye.y) * fwd.y + (z - eye.z) * fwd.z;
        if (d < best) best = d;
    }
    return best;
}

/// The shared near/far rule (used by the labeler's per-side budgets and by the
/// sided builder). Returns true when \p first is the NEARER box.
///   1. smaller EntryDepthAlongForward wins;
///   2. on an exact tie, the box the camera's centre ray enters first wins
///      (a box hit by the centre ray beats one it misses);
///   3. otherwise \p first wins (lower / h >= 0 side by caller convention).
/// A camera with a degenerate forward vector returns true.
[[nodiscard]] inline bool NearIsFirst(const BoundingBox& first, const BoundingBox& second,
                                      const Camera3D& camera) noexcept {
    const Vector3 eye = camera.position;
    Vector3 fwd{ camera.target.x - eye.x, camera.target.y - eye.y, camera.target.z - eye.z };
    const float len = std::sqrt(fwd.x * fwd.x + fwd.y * fwd.y + fwd.z * fwd.z);
    if (!(len > 0.0f) || !std::isfinite(len)) return true;
    fwd = { fwd.x / len, fwd.y / len, fwd.z / len };

    const float d1 = EntryDepthAlongForward(first, eye, fwd);
    const float d2 = EntryDepthAlongForward(second, eye, fwd);
    if (d1 != d2) return d1 < d2;

    const Ray centre{ eye, fwd };
    const Vector3 invDir{ 1.0f / fwd.x, 1.0f / fwd.y, 1.0f / fwd.z };
    const float t1 = detail::SlabTestInv(first, centre, invDir, 1e30f);
    const float t2 = detail::SlabTestInv(second, centre, invDir, 1e30f);
    const bool hit1 = t1 >= 0.0f;
    const bool hit2 = t2 >= 0.0f;
    if (hit1 != hit2) return hit1;
    if (hit1 && t1 != t2) return t1 < t2;
    return true;
}

class SidedSplitBuilder {
public:
    /// Plane-table length used by PlaneTableFromLabel: heap indices of a
    /// depth-4 binary tree (root plus up to three labelled levels per side).
    static constexpr std::size_t kPlaneTableSize = 31;

    /// Config sanity for the sweep: leafSize in [1, 64], binCount in [2, 64],
    /// maxDepth <= kMaxStackDepth - 1, and finite positive costs. False with
    /// \p err naming the first violation (both sides are checked).
    [[nodiscard]] static bool ValidateSideConfig(const SideBuildConfig& cfg, std::string& err);

    /// Forced root \p rootPlane, then each side built by BuildWithSplitTree with
    /// its own BuildConfig. \p planes is an optional heap-ordered PlaneNode table
    /// (SplitConstrainedBuilder::BuildWithSplitTree layout, root = index 0): its
    /// entries at heap indices >= 1 force the labelled planes INSIDE each side
    /// (the side's own subtree is re-indexed); index 0 is ignored, the root plane
    /// argument is authoritative. Empty or all-inactive = pure per-side SAH.
    ///
    /// Degenerate root (one side empty): returns BuildWithSplit's single-leaf
    /// fallback, sets SideInfo::degenerateRoot; never score it as a candidate.
    ///
    /// Equality contract: with nearCfg == farCfg == cfg and planes empty, the result
    /// equals SplitConstrainedBuilder::BuildWithSplit(tris, rootPlane, cfg, arena)
    /// node for node and primIndex for primIndex (pinned by test_sided_split_builder).
    /// Caveat: a side with more than 65535 primitives at the uint16 halving path
    /// uses subtree-relative depth there (unreachable for the sweep's meshes).
    [[nodiscard]] static FlatBVH BuildWithSplitSided(std::span<const Triangle> tris,
                                                     const SplitPlane& rootPlane,
                                                     const Camera3D& camera,
                                                     const SideBuildConfig& cfg,
                                                     std::span<const SplitConstrainedBuilder::PlaneNode> planes,
                                                     BuildArena& arena,
                                                     SideInfo* out = nullptr);

    /// Heap-ordered PlaneNode table (kPlaneTableSize entries, index 0 inactive)
    /// from a labeller tree built with the axis family. Labelled node n at heap
    /// index h yields table[h] = {axis, t}; its child[1] (the h < 0 side, lower
    /// along the +axis normal) goes to 2h+1 and child[0] (h >= 0, upper) to 2h+2.
    /// Non-axis (oriented) labels and unlabelled nodes stay inactive.
    [[nodiscard]] static std::vector<SplitConstrainedBuilder::PlaneNode>
    PlaneTableFromLabel(const HierarchicalLabel& label);

    /// Far-share diagnostic on a finished tree (any tree whose root is internal;
    /// otherwise an all-zero result). Near child = NearIsFirst on the root's two
    /// child boxes. Counters mirror TraverseRay<true> exactly (checked by tests).
    [[nodiscard]] static FarShareStats MeasureFarShare(const FlatBVH& bvh,
                                                       std::span<const Triangle> tris,
                                                       std::span<const Ray> rays,
                                                       const Camera3D& camera,
                                                       double ct = 1.0,
                                                       double ci = 1.2);
};

} // namespace nosp::spatial
