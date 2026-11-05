#pragma once

// Walks a family-parameterised tree (playground idea 38) and reports, per node, what the
// recursive step model reads: the frozen 24 + 12 feature lanes of idea 09's CONTRACT.md
// section 3.3, plus the node's triangle and ray counts.
//
// Python needs this because a child's features depend on its parent's plane, and only
// the engine's ISplitFamily::PlaneFromParams can resolve a camera_frame, pca or view_depth
// plane. A node resolves exactly as nosp_pred_eval's tree mode resolves it
// (ResolveFamilyTree): the same plane, the same split guard, the same child order, so the
// tree the model sees is the tree that gets scored.

#include "nosp/neural/RecursivePredictor.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::x38 {

/// The mesh in world space and in the scene-centred frame the feature lanes are defined in.
class SceneFrame {
public:
    explicit SceneFrame(std::span<const spatial::Triangle> world);

    [[nodiscard]] std::span<const spatial::Triangle> World() const noexcept { return world_; }
    [[nodiscard]] const BoundingBox& WorldBounds() const noexcept { return worldBounds_; }
    [[nodiscard]] const BoundingBox& CentredBounds() const noexcept { return centredBounds_; }
    [[nodiscard]] Vector3 ToOrigin() const noexcept { return toOrigin_; }
    [[nodiscard]] float Radius() const noexcept { return radius_; }
    [[nodiscard]] float Volume() const noexcept { return volume_; }

private:
    std::span<const spatial::Triangle> world_;
    BoundingBox worldBounds_{};
    BoundingBox centredBounds_{};
    Vector3 toOrigin_{};
    float radius_ = 0.0f;
    float volume_ = 0.0f;
};

/// One node of a walked tree. Rows are breadth first, so a parent always precedes its
/// children, which is the order the recursive graph needs.
struct WalkNode {
    std::uint32_t slot = 0;      ///< label heap index: root 0, children 2s+1 (h >= 0) and 2s+2 (h < 0)
    std::int32_t parentRow = -1; ///< row of the parent in this view's rows, -1 for the root
    std::uint32_t depth = 0;
    std::uint32_t triCount = 0;
    std::uint32_t rayCount = 0;  ///< rays penetrating this node, filtered down from its parent
    bool refused = false;        ///< the node has a split row that could not split: no children, SAH below
    std::array<float, neural::kNodeFeatureCount> features{};
    std::array<float, neural::kCameraFeatureCount> camera{};
};

/// All the rows of one view's tree, root first. A node without a present entry in `nodes`
/// is a leaf of the walk, and it is still reported: its features are the model's input for
/// the next decision, and a label leaf is a training row.
[[nodiscard]] std::vector<WalkNode> WalkTree(const SceneFrame& scene, const Camera3D& camera,
                                             std::span<const Ray> rays,
                                             std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes,
                                             float minTriangleRatio);

/// Result of the ray-sample check of a built tree against an all-triangles loop.
struct TraceParity {
    std::uint64_t rays = 0;
    std::uint64_t hits = 0;       ///< rays that hit something in the all-triangles loop
    std::uint64_t mismatches = 0; ///< rays whose closest hit differs (miss vs hit, or another t)
};

/// Build the tree the way OptimalSliceEvaluator::ScoreTree does and compare every
/// `stride`-th ray's closest hit with a loop over all triangles. `stride` 0 counts as 1.
[[nodiscard]] TraceParity CheckTraceParity(std::span<const spatial::Triangle> tris,
                                           std::span<const spatial::SplitConstrainedBuilder::PlaneNode> planes,
                                           std::span<const Ray> rays, std::uint32_t stride,
                                           const spatial::BuildConfig& build, spatial::BuildArena& arena);

} // namespace nosp::x38
