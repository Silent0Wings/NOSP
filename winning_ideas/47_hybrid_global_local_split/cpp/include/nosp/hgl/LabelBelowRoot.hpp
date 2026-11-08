#pragma once

// Label trees below one fixed root (playground idea 47). The root plane is the same on every
// view and is never re-chosen; each root child is labelled by the engine's own
// HierarchicalLabeler, given that child's triangles, tight box and penetrating rays. So a node
// below the root gets exactly what it would get in a label tree that had picked this root.
//
// The output is an ordinary axis-family NOSPHIE v1 file: preorder, h >= 0 child first, read by
// nosp_pred_eval --hier, nosp_hier_schema and train_recursive_predictor.py.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"

#include <cstdint>
#include <optional>
#include <span>
#include <vector>

namespace nosp::spatial::hgl {

/// One root plane: axis 0..2 and a normalized offset in the scene bounds.
struct FixedRoot {
    std::uint8_t axis;
    float t;
};

using HierDataset = std::vector<HierarchicalExportView>;

/// The root's index in the frozen sweep grid (OptimalSliceEvaluator::GenerateCandidateGrid), or
/// nothing when it is not one of the grid's candidates. The root comes from pooled sweep costs,
/// so anything off the grid is a caller error, and it would have no measured cost to record.
[[nodiscard]] std::optional<std::uint32_t> RootCandidateIndex(FixedRoot root, std::uint32_t stepCount);

/// One view's label. The root's cost is measured here, for its one candidate. valid == false
/// (no nodes) when the root is off the grid, cannot split the mesh (the labeler's own guard),
/// the mesh or the rays are empty, or `cfg` asks for side budgets or extra families.
[[nodiscard]] HierarchicalLabel LabelViewBelowRoot(std::span<const Triangle> mesh, const BoundingBox& meshBounds,
                                                   FixedRoot root, const Camera3D& camera,
                                                   std::span<const Ray> rays, const HierarchicalLabelerConfig& cfg);

/// Labels each view's greedy tree below root; root is never re-chosen. One view per pose, on the
/// labeler's ray grid for that pose. Each view gets its own slot, so the output does not depend
/// on `threads`. pose.viewpointId is the pose's index; the rest of `pose` is the caller's.
[[nodiscard]] HierDataset LabelBelowRoot(std::span<const Triangle> mesh, FixedRoot root,
                                         std::span<const camera::OrbitPose> poses,
                                         const HierarchicalLabelerConfig& cfg, std::uint32_t threads = 1);

} // namespace nosp::spatial::hgl
