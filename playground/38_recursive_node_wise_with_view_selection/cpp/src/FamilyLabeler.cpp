#include "nosp/x38/FamilyLabeler.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <utility>
#include <vector>

namespace nosp::x38 {

using spatial::HierarchicalLabel;
using spatial::HierarchicalLabeler;
using spatial::HierarchicalLabelerConfig;
using spatial::LabelNode;
using spatial::MeshSplitter;
using spatial::Triangle;

namespace {

/// What every node of one view's recursion shares.
struct LabelContext {
    const Camera3D& camera;
    const HierarchicalLabelerConfig& config;
    const spatial::EvaluatorConfig& eval;
    const spatial::SplitFamilyRegistry& registry;
    const spatial::ISplitFamily& family;
    std::uint32_t depthLimit;
};

std::vector<Ray> FilterRays(const std::vector<Ray>& rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

/// HierarchicalLabeler's BuildSubtree with one difference: only `ctx.family` can win.
/// The axis sweep still runs, because it gives the node its SAH baseline and the
/// 153-entry cost vector the .hier format stores on every internal node.
void BuildSubtree(HierarchicalLabel& label, std::uint32_t nodeIdx, std::vector<Triangle> tris,
                  std::vector<Ray> nodeRays, const LabelContext& ctx) {
    LabelNode& node = label.nodes[nodeIdx];
    node.triCount = static_cast<std::uint32_t>(tris.size());
    node.rayCount = static_cast<std::uint32_t>(nodeRays.size());
    const std::uint32_t parentDepth = node.depth;
    const BoundingBox bounds = node.bounds;

    if (parentDepth >= ctx.depthLimit) return;
    if (tris.size() <= ctx.config.minLeafTriangles) return;
    if (nodeRays.empty()) return;

    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<spatial::RayHit> hits(nodeRays.size());
    std::vector<std::uint32_t> indices(tris.size());

    const spatial::EvaluationResult axis = spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, ctx.camera, bounds, nodeRays, hits, indices, arena, ctx.eval);
    const std::vector<spatial::FamilyResult> results = spatial::OptimalSliceEvaluator::EvaluateFamilies(
        tris, ctx.camera, bounds, nodeRays, hits, indices, arena, ctx.eval, ctx.registry, axis.sahCost);
    if (results.size() != 1u || !results[0].valid || !std::isfinite(results[0].bestCost)) return;
    const spatial::FamilyResult& won = results[0];

    const bool isDepth = won.familyId == spatial::kFamilyIdViewDepth;
    spatial::SplitPlane plane{};
    const spatial::PcaFrame pca = won.familyId == spatial::kFamilyIdPca ? spatial::ComputePcaFrame(tris) : spatial::PcaFrame{};
    const spatial::FamilyContext familyCtx{ ctx.camera, bounds, tris, &pca, ctx.config.minTriangleRatio };
    const bool planeOk =
        ctx.family.PlaneFromParams(familyCtx, std::span<const float, 4>(won.bestParams.data(), 4), plane);

    std::vector<std::uint32_t> order(tris.size());
    std::iota(order.begin(), order.end(), 0u);
    std::uint32_t leftCount = 0;
    if (planeOk) MeshSplitter::ClassifyTriangles(plane, tris, order, leftCount);
    const auto rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

    // Fail-safe, as in the labeler: a split that cannot be applied stays an unlabelled leaf.
    if (!planeOk ||
        MeshSplitter::ValidateSplit(leftCount, rightCount, ctx.config.minTriangleRatio) != spatial::SplitReject::None ||
        label.nodes.size() + 2u > ((1u << (label.appliedDepth + 1u)) - 1u)) {
        return;
    }

    node.axis = spatial::SplitConstrainedBuilder::kOrientedAxis;
    node.t = isDepth ? won.bestParams[0] : won.bestParams[1];
    node.cost = won.bestCost;
    node.sahCost = axis.sahCost;
    node.headroomPct = axis.sahCost > 0.0f ? (axis.sahCost - won.bestCost) / axis.sahCost * 100.0f : 0.0f;
    node.nearTie = false; // the 1 % tie flag belongs to the axis sweep
    node.costVector = axis.costVector;
    node.isLeaf = false;
    node.familyId = won.familyId;
    node.params = won.bestParams;
    node.perFamilyBestCost[won.familyId] = won.bestCost;

    const spatial::SplitStats stats = MeshSplitter::ComputeStats(tris, order, leftCount);
    std::vector<Triangle> leftTris;
    std::vector<Triangle> rightTris;
    leftTris.reserve(leftCount);
    rightTris.reserve(rightCount);
    for (std::size_t i = 0; i < order.size(); ++i) {
        (i < leftCount ? leftTris : rightTris).push_back(tris[order[i]]);
    }
    std::vector<Ray> leftRays = FilterRays(nodeRays, stats.leftBox);
    std::vector<Ray> rightRays = FilterRays(nodeRays, stats.rightBox);

    // Preorder, left (h >= 0) subtree first. `node` dangles after the first push.
    LabelNode leftChild{};
    leftChild.bounds = stats.leftBox;
    leftChild.depth = parentDepth + 1u;
    leftChild.parent = nodeIdx;
    const auto leftIdx = static_cast<std::uint32_t>(label.nodes.size());
    label.nodes.push_back(std::move(leftChild));
    BuildSubtree(label, leftIdx, std::move(leftTris), std::move(leftRays), ctx);

    LabelNode rightChild{};
    rightChild.bounds = stats.rightBox;
    rightChild.depth = parentDepth + 1u;
    rightChild.parent = nodeIdx;
    const auto rightIdx = static_cast<std::uint32_t>(label.nodes.size());
    label.nodes.push_back(std::move(rightChild));
    BuildSubtree(label, rightIdx, std::move(rightTris), std::move(rightRays), ctx);

    label.nodes[nodeIdx].child[0] = leftIdx;
    label.nodes[nodeIdx].child[1] = rightIdx;
}

} // namespace

HierarchicalLabel LabelSingleFamily(std::span<const Triangle> scene, const Camera3D& camera,
                                    const BoundingBox& sceneBounds, std::span<const Ray> rays,
                                    std::string_view family, const HierarchicalLabelerConfig& config) {
    HierarchicalLabel out;
    if (scene.empty() || rays.empty()) return out;
    const auto split = spatial::MakeSplitFamilyByName(family);
    if (!split || split->Id() == spatial::kFamilyIdAxis) return out;
    spatial::SplitFamilyRegistry registry;
    if (!registry.Register(split)) return out;

    out.footprint = static_cast<float>(HierarchicalLabeler::FilterRaysToBox(rays, sceneBounds).size()) /
                    static_cast<float>(rays.size());
    HierarchicalLabelerConfig clamped = config;
    clamped.minDepth = std::clamp(clamped.minDepth, spatial::kHierMinDepth, spatial::kHierMaxDepth);
    clamped.maxDepth = std::clamp(clamped.maxDepth, clamped.minDepth, spatial::kHierMaxDepth);
    const std::uint32_t depthLimit = HierarchicalLabeler::ClampDepth(out.footprint, clamped);
    out.appliedDepth = depthLimit;
    out.valid = true;

    spatial::EvaluatorConfig eval = clamped.evaluator;
    eval.viewDepthSteps = 0;
    eval.minTriangleRatio = clamped.minTriangleRatio;

    LabelNode root{};
    root.bounds = sceneBounds;
    out.nodes.push_back(root);

    const LabelContext ctx{ camera, clamped, eval, registry, *split, depthLimit };
    BuildSubtree(out, 0u, std::vector<Triangle>(scene.begin(), scene.end()), std::vector<Ray>(rays.begin(), rays.end()),
                 ctx);
    return out;
}

} // namespace nosp::x38
