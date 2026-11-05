#include "nosp/x41/NodeMemory.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x39/DeepTree.hpp"

#include <numeric>
#include <utility>
#include <vector>

namespace nosp::x41 {

using spatial::FamilyTreeNode;
using spatial::HierarchicalLabeler;
using spatial::MeshSplitter;
using spatial::SplitConstrainedBuilder;
using spatial::Triangle;

namespace {

struct Walker {
    const Camera3D& camera;
    std::span<const FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes;
    float minTriangleRatio;
    const spatial::HierarchicalLabelerConfig& labeler;
    const spatial::EvaluatorConfig& evaluator;
    const AnnotateRequest& request;
    Annotations& out;
    spatial::BuildArena arena;
};

/// A node's split as PredictionEvaluator's ResolveNode makes it. On success `order` holds the
/// h >= 0 triangles first, `left` counts them and `plane` is the plane.
bool ResolvePlane(const FamilyTreeNode& node, std::span<const Triangle> tris, const BoundingBox& box, const Camera3D& camera,
                  float minTriangleRatio, spatial::SplitPlane& plane, std::vector<std::uint32_t>& order, std::uint32_t& left) {
    const auto family = spatial::MakeSplitFamilyById(node.familyId);
    const spatial::PcaFrame pca = node.familyId == spatial::kFamilyIdPca ? spatial::ComputePcaFrame(tris) : spatial::PcaFrame{};
    const spatial::FamilyContext ctx{ camera, box, tris, &pca, minTriangleRatio };
    if (!family || !family->PlaneFromParams(ctx, std::span<const float, 4>(node.params.data(), 4), plane)) return false;
    order.resize(tris.size());
    std::iota(order.begin(), order.end(), 0u);
    MeshSplitter::ClassifyTriangles(plane, tris, order, left);
    const auto right = static_cast<std::uint32_t>(tris.size()) - left;
    return left != 0u && right != 0u && MeshSplitter::ValidateSplit(left, right, minTriangleRatio) == spatial::SplitReject::None;
}

std::vector<Ray> FilterRays(std::span<const Ray> rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

/// The labeler's one-level answer on this node's triangles, box and rays.
FamilyTreeNode LabelNode(const Walker& w, std::span<const Triangle> tris, const BoundingBox& box, std::span<const Ray> rays) {
    return x39::LabelDeepAxisTree(tris, w.camera, box, rays, 1u, w.labeler)[0];
}

/// One forced plane at the top of this node (or none: SAH all the way), traced on this node's rays.
float TableCost(Walker& w, std::span<const Triangle> tris, std::span<const Ray> rays, const x39::PlaneTable& table) {
    std::vector<spatial::RayHit> hits(rays.size());
    return spatial::OptimalSliceEvaluator::ScoreTree(tris, table, rays, hits, w.arena, w.evaluator);
}

float PlaneCost(Walker& w, std::span<const Triangle> tris, std::span<const Ray> rays, const spatial::SplitPlane& plane) {
    x39::PlaneTable table{};
    table[0] = SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true, plane.normal, plane.d };
    return TableCost(w, tris, rays, table);
}

float ReferenceCost(Walker& w, std::span<const Triangle> tris, const BoundingBox& box, std::span<const Ray> rays) {
    const FamilyTreeNode label = LabelNode(w, tris, box, rays);
    spatial::SplitPlane plane{};
    std::vector<std::uint32_t> order;
    std::uint32_t left = 0;
    if (label.present && ResolvePlane(label, tris, box, w.camera, w.minTriangleRatio, plane, order, left)) {
        return PlaneCost(w, tris, rays, plane);
    }
    return TableCost(w, tris, rays, x39::PlaneTable{});
}

void Visit(Walker& w, std::vector<Triangle> tris, std::vector<Ray> rays, const BoundingBox& box, std::uint32_t heap, std::int32_t depth) {
    if (heap >= kTreeNodes) return;
    NodeAnnotation& at = w.out[heap];
    at.reached = true;
    at.triCount = static_cast<std::uint32_t>(tris.size());
    at.rayCount = static_cast<std::uint32_t>(rays.size());
    const bool hasRow = heap < spatial::kFamilyTreeInternalNodes && w.nodes[heap].present;
    if (!hasRow) {
        if (depth == w.request.labelDepth) {
            const FamilyTreeNode label = LabelNode(w, tris, box, rays);
            at.labelAxis = label.present ? static_cast<std::int32_t>(label.params[0]) : kLabelNoSplit;
            at.labelT = label.present ? label.params[1] : 0.0f;
        }
        return;
    }
    spatial::SplitPlane plane{};
    std::vector<std::uint32_t> order;
    std::uint32_t left = 0;
    if (!ResolvePlane(w.nodes[heap], tris, box, w.camera, w.minTriangleRatio, plane, order, left)) {
        at.refused = true;
        return;
    }
    if (depth == w.request.measureDepth) {
        at.appliedCost = PlaneCost(w, tris, rays, plane);
        at.referenceCost = ReferenceCost(w, tris, box, rays);
    }
    const spatial::SplitStats stats = MeshSplitter::ComputeStats(tris, order, left);
    std::vector<Triangle> near, far; // h >= 0 side, h < 0 side
    near.reserve(left);
    far.reserve(tris.size() - left);
    for (std::size_t i = 0; i < order.size(); ++i) (i < left ? near : far).push_back(tris[order[i]]);
    std::vector<Ray> nearRays = FilterRays(rays, stats.leftBox);
    std::vector<Ray> farRays = FilterRays(rays, stats.rightBox);
    Visit(w, std::move(near), std::move(nearRays), stats.leftBox, 2u * heap + 1u, depth + 1);
    Visit(w, std::move(far), std::move(farRays), stats.rightBox, 2u * heap + 2u, depth + 1);
}

} // namespace

Annotations AnnotateTree(std::span<const Triangle> tris, const Camera3D& camera, std::span<const Ray> rays,
                         std::span<const FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes, float minTriangleRatio,
                         const spatial::HierarchicalLabelerConfig& labeler, const spatial::EvaluatorConfig& evaluator,
                         const AnnotateRequest& request) {
    Annotations out{};
    if (tris.empty()) return out;
    Walker walker{ camera, nodes, minTriangleRatio, labeler, evaluator, request, out, {} };
    walker.arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    Visit(walker, std::vector<Triangle>(tris.begin(), tris.end()), std::vector<Ray>(rays.begin(), rays.end()),
          spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris), 0u, 0);
    return out;
}

} // namespace nosp::x41
