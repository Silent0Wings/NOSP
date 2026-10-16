#pragma once

// Path-weighted BVH builder (plan_path_specialized_partition.md Stage 1 Item 2,
// Stage 2 Items 1-3). A top-down binned builder with the SAH recursion of
// SplitConstrainedBuilder::BuildDefaultSAH, except the child probability is
//   p(child) = alpha * p_ray(child | parent) + (1 - alpha) * SA(child) / SA(parent)
// where p_ray is the share of the parent's training rays whose clipped segment
// [0, t_hit_ref] enters the child box (slab test). t_hit_ref is each ray's first
// hit in the SAH reference tree (BuildDefaultSAH on the same triangles), or
// +infinity for a miss. A node with fewer than kMin rays stops splitting by cost
// and only splits while it holds more than leafSizeCold primitives: by plain SAH,
// or by a forced object-median split when SAH declines (so the cap holds unless
// maxDepth is reached first).
//
// alpha == 0 must give exactly BuildDefaultSAH's tree (node for node, bit for
// bit) for any ray set, and kMin is then ignored.

#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstdint>
#include <span>
#include <string>

namespace nosp::spatial {

struct PathBuildConfig {
    BuildConfig base{};               ///< Same SAH parameters as the baseline
    float alpha = 0.75f;              ///< [0, 1]; outside -> refused
    std::uint32_t kMin = 1;           ///< Nodes with fewer training rays are "cold"
    std::uint16_t leafSizeCold = 64;  ///< Max primitives in a cold leaf, [base.leafSize, 64]
};

struct PathBuildStats {
    std::uint32_t coldLeaves = 0;      ///< Leaves emitted by the cold rule
    std::uint32_t hotLeaves = 0;       ///< All other leaves
    std::uint64_t coldPrimitives = 0;  ///< Primitives in cold leaves
    std::uint64_t referenceHits = 0;   ///< Rays that hit the mesh in the reference tree
};

class PathWeightedBuilder {
public:
    /// Builds into `out` (cleared first). Offline: may allocate. Deterministic
    /// and single-threaded (same inputs -> byte-identical tree). False with `err`
    /// for alpha outside [0, 1], leafSizeCold outside [base.leafSize, 64], or
    /// empty triangles. An empty ray span is allowed (every node is cold, unless
    /// alpha == 0).
    [[nodiscard]] static bool Build(std::span<const Triangle> tris, std::span<const Ray> trainingRays,
                                    const PathBuildConfig& cfg, BuildArena& arena, FlatBVH& out,
                                    std::string& err, PathBuildStats* stats = nullptr);

    /// The clipped-segment entry test used for p_ray: true when the ray segment
    /// [0, tMax] intersects `box` (closed slab test; tMax may be +infinity).
    [[nodiscard]] static bool SegmentEntersBox(const Ray& ray, float tMax, const BoundingBox& box) noexcept;
};

} // namespace nosp::spatial
