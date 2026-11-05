#pragma once

// What idea 41's training and its upper-bound arm need to know about a node of a tree that a
// model built (playground idea 41): the labeler's own answer on that node, and the measured cost
// of the split that was applied there. Both depend on the node's actual triangles, box and rays,
// which is why no tool that labels from the root can supply them. A node resolves exactly as
// nosp_pred_eval's tree mode resolves it (ResolveFamilyTree), and the tool checks every node's
// triangle and ray counts against x38::WalkTree.

#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"

#include <array>
#include <cstdint>
#include <span>

namespace nosp::x41 {

/// A depth-3 tree's nodes: heap 0..6 can split, and heap 7..14 are their children.
inline constexpr std::uint32_t kTreeNodes = 15;
/// Passed as a depth: annotate no node.
inline constexpr std::int32_t kNoDepth = -1;
/// `labelAxis` of a node that was not asked for, and of one the labeler leaves unsplit.
inline constexpr std::int32_t kLabelNotAsked = -2;
inline constexpr std::int32_t kLabelNoSplit = -1;

struct NodeAnnotation {
    bool reached = false;                ///< the walk got here
    std::uint32_t triCount = 0;
    std::uint32_t rayCount = 0;
    bool refused = false;                ///< the node's row could not split
    std::int32_t labelAxis = kLabelNotAsked;
    float labelT = 0.0f;
    float appliedCost = -1.0f;           ///< the applied split's cost on this node's rays, -1 when not measured
    float referenceCost = -1.0f;         ///< the labeler's split's cost there, or SAH's when it would not split
};

using Annotations = std::array<NodeAnnotation, kTreeNodes>;

struct AnnotateRequest {
    std::int32_t labelDepth = kNoDepth;    ///< label the rowless nodes at this depth
    std::int32_t measureDepth = kNoDepth;  ///< measure the applied splits at this depth
};

/// Walk one view's tree and annotate the nodes `request` names. `labeler` gives the sweep's
/// settings and `evaluator` the settings of a measured cost.
[[nodiscard]] Annotations AnnotateTree(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays,
                                       std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes,
                                       float minTriangleRatio, const spatial::HierarchicalLabelerConfig& labeler,
                                       const spatial::EvaluatorConfig& evaluator, const AnnotateRequest& request);

} // namespace nosp::x41
