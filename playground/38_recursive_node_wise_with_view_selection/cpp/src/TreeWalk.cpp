#include "nosp/x38/TreeWalk.hpp"

#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <deque>
#include <limits>
#include <numeric>
#include <utility>

namespace nosp::x38 {

using spatial::FamilyTreeNode;
using spatial::HierarchicalLabeler;
using spatial::MeshSplitter;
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

/// One node waiting to be reported and split.
struct Pending {
    std::vector<Triangle> tris;
    std::vector<Ray> rays;
    BoundingBox box{};
    std::uint32_t slot = 0;
    std::int32_t parentRow = -1;
    std::uint32_t depth = 0;
};

/// Resolve `node`'s plane exactly as PredictionEvaluator's ResolveNode does. On success
/// `order` holds the h >= 0 triangles first and `left` counts them.
bool ResolvePlane(const FamilyTreeNode& node, const Pending& at, const Camera3D& camera, float minTriangleRatio,
                  std::vector<std::uint32_t>& order, std::uint32_t& left) {
    const auto family = spatial::MakeSplitFamilyById(node.familyId);
    const spatial::PcaFrame pca = node.familyId == spatial::kFamilyIdPca ? spatial::ComputePcaFrame(at.tris) : spatial::PcaFrame{};
    const spatial::FamilyContext ctx{ camera, at.box, at.tris, &pca, minTriangleRatio };
    spatial::SplitPlane plane{};
    if (!family || !family->PlaneFromParams(ctx, std::span<const float, 4>(node.params.data(), 4), plane)) return false;
    order.resize(at.tris.size());
    std::iota(order.begin(), order.end(), 0u);
    MeshSplitter::ClassifyTriangles(plane, at.tris, order, left);
    const auto right = static_cast<std::uint32_t>(at.tris.size()) - left;
    return left != 0u && right != 0u &&
           MeshSplitter::ValidateSplit(left, right, minTriangleRatio) == spatial::SplitReject::None;
}

std::vector<Ray> FilterRays(const std::vector<Ray>& rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

} // namespace

SceneFrame::SceneFrame(std::span<const Triangle> world)
    : world_(world), worldBounds_(spatial::OptimalSliceEvaluator::ComputeSceneBounds(world)) {
    toOrigin_ = { -(worldBounds_.min.x + worldBounds_.max.x) * 0.5f, -(worldBounds_.min.y + worldBounds_.max.y) * 0.5f,
                  -(worldBounds_.min.z + worldBounds_.max.z) * 0.5f };
    centredBounds_ = Translate(worldBounds_, toOrigin_);
    const double dx = double(centredBounds_.max.x) - double(centredBounds_.min.x);
    const double dy = double(centredBounds_.max.y) - double(centredBounds_.min.y);
    const double dz = double(centredBounds_.max.z) - double(centredBounds_.min.z);
    radius_ = float(0.5 * std::sqrt(dx * dx + dy * dy + dz * dz));
    volume_ = BoxVolume(centredBounds_);
}

std::vector<WalkNode> WalkTree(const SceneFrame& scene, const Camera3D& camera, std::span<const Ray> rays,
                               std::span<const FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes,
                               float minTriangleRatio) {
    std::vector<WalkNode> out;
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

        WalkNode row;
        row.slot = at.slot;
        row.parentRow = at.parentRow;
        row.depth = at.depth;
        row.triCount = static_cast<std::uint32_t>(at.tris.size());
        row.rayCount = static_cast<std::uint32_t>(at.rays.size());
        std::copy(std::begin(features.values), std::end(features.values), row.features.begin());
        std::copy(std::begin(cameraFeatures.values), std::end(cameraFeatures.values), row.camera.begin());

        const auto rowIndex = static_cast<std::int32_t>(out.size());
        if (at.slot < spatial::kFamilyTreeInternalNodes && nodes[at.slot].present) {
            std::uint32_t left = 0;
            if (ResolvePlane(nodes[at.slot], at, camera, minTriangleRatio, order, left)) {
                const spatial::SplitStats stats = MeshSplitter::ComputeStats(at.tris, order, left);
                Pending near;
                Pending far;
                near.tris.reserve(left);
                far.tris.reserve(at.tris.size() - left);
                for (std::size_t i = 0; i < order.size(); ++i) {
                    (i < left ? near : far).tris.push_back(at.tris[order[i]]);
                }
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

TraceParity CheckTraceParity(std::span<const Triangle> tris,
                             std::span<const spatial::SplitConstrainedBuilder::PlaneNode> planes,
                             std::span<const Ray> rays, std::uint32_t stride, const spatial::BuildConfig& build,
                             spatial::BuildArena& arena) {
    TraceParity out;
    const spatial::FlatBVH bvh = spatial::SplitConstrainedBuilder::BuildWithSplitTree(tris, planes, build, arena);
    const std::size_t step = std::max<std::size_t>(stride, 1u);
    for (std::size_t r = 0; r < rays.size(); r += step) {
        float best = -1.0f;
        for (const Triangle& tri : tris) {
            const float t = spatial::detail::TriIntersect(tri, rays[r]);
            if (t >= 0.0f && (best < 0.0f || t < best)) best = t;
        }
        const spatial::RayHit hit = spatial::TraverseRay<false>(bvh, tris, rays[r], nullptr);
        ++out.rays;
        if (best >= 0.0f) ++out.hits;
        // Both paths run the same TriIntersect on the same ray, so a hit agrees to the bit.
        const bool same = (best < 0.0f) ? hit.t < 0.0f : hit.t == best;
        if (!same) ++out.mismatches;
    }
    return out;
}

} // namespace nosp::x38
