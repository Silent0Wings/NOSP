#include "nosp/x39/DeepTree.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <deque>
#include <numeric>
#include <stdexcept>
#include <string>
#include <utility>

namespace nosp::x39 {

using spatial::FamilyTreeNode;
using spatial::HierarchicalLabeler;
using spatial::MeshSplitter;
using spatial::SplitConstrainedBuilder;
using spatial::Triangle;

namespace {

BoundingBox Translate(const BoundingBox& box, Vector3 by) {
    return BoundingBox{ { box.min.x + by.x, box.min.y + by.y, box.min.z + by.z },
                        { box.max.x + by.x, box.max.y + by.y, box.max.z + by.z } };
}

Vector3 Translate(Vector3 p, Vector3 by) {
    return { p.x + by.x, p.y + by.y, p.z + by.z };
}

float BoxVolume(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (!(dx > 0.0) || !(dy > 0.0) || !(dz > 0.0)) return 0.0f;
    return float(dx * dy * dz);
}

/// A node's split as PredictionEvaluator's ResolveNode makes it. On success `order` holds
/// the h >= 0 triangles first, `left` counts them and `plane` is the plane.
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

void Partition(std::span<const Triangle> tris, const std::vector<std::uint32_t>& order, std::uint32_t left,
               std::vector<Triangle>& near, std::vector<Triangle>& far) {
    near.reserve(left);
    far.reserve(tris.size() - left);
    for (std::size_t i = 0; i < order.size(); ++i) (i < left ? near : far).push_back(tris[order[i]]);
}

std::vector<Ray> FilterRays(std::span<const Ray> rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

void ResolveNode(std::span<const Triangle> tris, const BoundingBox& box, const Camera3D& camera, DeepSpan nodes,
                 float minTriangleRatio, std::uint32_t heap, std::uint32_t slot, ResolvedDeepTree& out) {
    if (heap >= kDeepNodes || !nodes[heap].present || tris.empty()) return;
    spatial::SplitPlane plane{};
    std::vector<std::uint32_t> order;
    std::uint32_t left = 0;
    if (!ResolvePlane(nodes[heap], tris, box, camera, minTriangleRatio, plane, order, left)) {
        ++out.refusedNodes;
        return;
    }
    out.builder[slot] = SplitConstrainedBuilder::PlaneNode{ SplitConstrainedBuilder::kOrientedAxis, 0.5f, true, plane.normal, plane.d };
    out.builderSlot[heap] = slot;
    ++out.forcedNodes;
    const spatial::SplitStats stats = MeshSplitter::ComputeStats(tris, order, left);
    std::vector<Triangle> near, far; // h >= 0 side, h < 0 side
    Partition(tris, order, left, near, far);
    // The builder puts the LOWER side along OrderingAxis in the left slot: the h >= 0 side
    // is the upper one when the normal points toward +axis.
    const int axis = spatial::OrderingAxis(plane);
    const float na = axis == 0 ? plane.normal.x : (axis == 1 ? plane.normal.y : plane.normal.z);
    const std::uint32_t nearSlot = na > 0.0f ? 2u * slot + 2u : 2u * slot + 1u;
    const std::uint32_t farSlot = na > 0.0f ? 2u * slot + 1u : 2u * slot + 2u;
    ResolveNode(near, stats.leftBox, camera, nodes, minTriangleRatio, 2u * heap + 1u, nearSlot, out);
    ResolveNode(far, stats.rightBox, camera, nodes, minTriangleRatio, 2u * heap + 2u, farSlot, out);
}

void LabelDown(std::vector<Triangle> tris, std::vector<Ray> rays, const BoundingBox& box, const Camera3D& camera,
               std::uint32_t heap, std::uint32_t depth, std::uint32_t levels, const spatial::HierarchicalLabelerConfig& oneLevel,
               DeepNodes& out) {
    if (depth >= levels || heap >= kDeepNodes) return;
    const spatial::HierarchicalLabel label = HierarchicalLabeler::LabelViewpointWithCachedRays(tris, camera, box, rays, oneLevel);
    if (!label.valid || label.nodes.empty() || label.nodes[0].isLeaf) return;
    const spatial::LabelNode& split = label.nodes[0];
    const FamilyTreeNode node{ true, spatial::kFamilyIdAxis, { float(split.axis), split.t, 0.0f, 0.0f } };
    spatial::SplitPlane plane{};
    std::vector<std::uint32_t> order;
    std::uint32_t left = 0;
    if (!ResolvePlane(node, tris, box, camera, oneLevel.minTriangleRatio, plane, order, left) ||
        left != label.nodes[split.child[0]].triCount) {
        throw std::runtime_error("the labeler's split at heap node " + std::to_string(heap) + " does not resolve to its own children");
    }
    out[heap] = node;
    const spatial::SplitStats stats = MeshSplitter::ComputeStats(tris, order, left);
    std::vector<Triangle> near, far;
    Partition(tris, order, left, near, far);
    std::vector<Ray> nearRays = FilterRays(rays, stats.leftBox);
    std::vector<Ray> farRays = FilterRays(rays, stats.rightBox);
    LabelDown(std::move(near), std::move(nearRays), stats.leftBox, camera, 2u * heap + 1u, depth + 1u, levels, oneLevel, out);
    LabelDown(std::move(far), std::move(farRays), stats.rightBox, camera, 2u * heap + 2u, depth + 1u, levels, oneLevel, out);
}

/// One node waiting to be reported and split.
struct Pending {
    std::vector<Triangle> tris;
    std::vector<Ray> rays;
    BoundingBox box{};
    std::uint32_t slot = 0;
    std::int32_t parentRow = -1;
    std::uint32_t depth = 0;
};

} // namespace

ResolvedDeepTree ResolveDeepTree(std::span<const Triangle> tris, const Camera3D& camera, DeepSpan nodes, float minTriangleRatio) {
    ResolvedDeepTree out;
    out.builderSlot.fill(kNoSlot);
    ResolveNode(tris, spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris), camera, nodes, minTriangleRatio, 0u, 0u, out);
    return out;
}

PlaneTable MaskedBuilder(const ResolvedDeepTree& tree, std::uint32_t heapMask) {
    PlaneTable out{};
    for (std::uint32_t heap = 0; heap < kDeepNodes; ++heap) {
        const std::uint32_t slot = tree.builderSlot[heap];
        if (((heapMask >> heap) & 1u) != 0u && slot != kNoSlot) out[slot] = tree.builder[slot];
    }
    return out;
}

std::uint32_t PresentMask(DeepSpan nodes) noexcept {
    std::uint32_t mask = nodes[0].present ? 1u : 0u;
    for (std::uint32_t heap = 1; heap < kDeepNodes; ++heap) {
        if (nodes[heap].present && ((mask >> ((heap - 1u) / 2u)) & 1u) != 0u) mask |= 1u << heap;
    }
    return mask;
}

DeepNodes LabelDeepAxisTree(std::span<const Triangle> scene, const Camera3D& camera, const BoundingBox& sceneBounds,
                            std::span<const Ray> rays, std::uint32_t levels, const spatial::HierarchicalLabelerConfig& config) {
    spatial::HierarchicalLabelerConfig oneLevel = config;
    oneLevel.minDepth = 1u;
    oneLevel.maxDepth = 1u;
    DeepNodes out{};
    LabelDown(std::vector<Triangle>(scene.begin(), scene.end()), std::vector<Ray>(rays.begin(), rays.end()), sceneBounds, camera, 0u,
              0u, std::min(levels, kMaxLevels), oneLevel, out);
    return out;
}

std::vector<x38::WalkNode> WalkDeepTree(const x38::SceneFrame& scene, const Camera3D& camera, std::span<const Ray> rays,
                                        DeepSpan nodes, float minTriangleRatio) {
    std::vector<x38::WalkNode> out;
    if (scene.World().empty()) return out;

    Camera3D centred = camera;
    centred.position = Translate(camera.position, scene.ToOrigin());
    centred.target = Translate(camera.target, scene.ToOrigin());
    neural::CameraFeatures cameraFeatures;
    cameraFeatures.Fill(centred, scene.CentredBounds());
    // Lane 11 is the view's footprint, measured in the world frame the labeler filters in.
    cameraFeatures.values[11] = rays.empty() ? 0.0f
                                             : static_cast<float>(HierarchicalLabeler::FilterRaysToBox(rays, scene.WorldBounds()).size()) /
                                                   static_cast<float>(rays.size());
    const auto rootRays = static_cast<float>(rays.size());

    std::deque<Pending> queue;
    Pending root;
    root.tris.assign(scene.World().begin(), scene.World().end());
    root.rays.assign(rays.begin(), rays.end()); // the labeler hands the root every ray
    root.box = scene.WorldBounds();
    queue.push_back(std::move(root));

    std::vector<Triangle> subset;
    std::vector<std::uint32_t> order;
    while (!queue.empty()) {
        Pending at = std::move(queue.front());
        queue.pop_front();

        subset = at.tris;
        for (Triangle& tri : subset) {
            tri.v0 = Translate(tri.v0, scene.ToOrigin());
            tri.v1 = Translate(tri.v1, scene.ToOrigin());
            tri.v2 = Translate(tri.v2, scene.ToOrigin());
        }
        neural::NodeFeatures features;
        const BoundingBox centredBox = Translate(at.box, scene.ToOrigin());
        features.Fill(subset, centredBox, centred, scene.Radius());
        // The three caller-patched lanes, with nosp_recursive_eval's formulas.
        features.values[20] = static_cast<float>(at.depth) / static_cast<float>(neural::PartitionTree::kMaxDepth);
        features.values[22] = rootRays > 0.0f ? static_cast<float>(at.rays.size()) / rootRays : 0.0f;
        features.values[23] = scene.Volume() > 0.0f ? BoxVolume(centredBox) / scene.Volume() : 0.0f;

        x38::WalkNode row;
        row.slot = at.slot;
        row.parentRow = at.parentRow;
        row.depth = at.depth;
        row.triCount = static_cast<std::uint32_t>(at.tris.size());
        row.rayCount = static_cast<std::uint32_t>(at.rays.size());
        std::copy(std::begin(features.values), std::end(features.values), row.features.begin());
        std::copy(std::begin(cameraFeatures.values), std::end(cameraFeatures.values), row.camera.begin());

        const auto rowIndex = static_cast<std::int32_t>(out.size());
        if (at.slot < kDeepNodes && nodes[at.slot].present) {
            spatial::SplitPlane plane{};
            std::uint32_t left = 0;
            if (ResolvePlane(nodes[at.slot], at.tris, at.box, camera, minTriangleRatio, plane, order, left)) {
                const spatial::SplitStats stats = MeshSplitter::ComputeStats(at.tris, order, left);
                Pending near;
                Pending far;
                Partition(at.tris, order, left, near.tris, far.tris);
                near.box = stats.leftBox;
                far.box = stats.rightBox;
                near.rays = FilterRays(at.rays, near.box);
                far.rays = FilterRays(at.rays, far.box);
                near.slot = 2u * at.slot + 1u;
                far.slot = 2u * at.slot + 2u;
                near.parentRow = far.parentRow = rowIndex;
                near.depth = far.depth = at.depth + 1u;
                queue.push_back(std::move(near));
                queue.push_back(std::move(far));
            } else {
                row.refused = true;
            }
        }
        out.push_back(row);
    }
    return out;
}

} // namespace nosp::x39
