#include "nosp/hgl/LabelBelowRoot.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <exception>
#include <mutex>
#include <numeric>
#include <thread>
#include <utility>

namespace nosp::spatial::hgl {

namespace {

std::vector<Ray> FilterRays(std::span<const Ray> rays, const BoundingBox& box) {
    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    std::vector<Ray> out;
    out.reserve(keep.size());
    for (const std::uint32_t idx : keep) out.push_back(rays[idx]);
    return out;
}

/// `sub`, labelled as its own tree, becomes the subtree of `parent`'s child `side`.
void Graft(HierarchicalLabel& label, std::uint32_t parent, std::uint32_t side, HierarchicalLabel sub) {
    const auto offset = static_cast<std::uint32_t>(label.nodes.size());
    for (LabelNode& node : sub.nodes) {
        node.depth += 1u;
        node.parent = node.parent == kInvalidLabelNode ? parent : node.parent + offset;
        for (std::uint32_t& child : node.child) {
            if (child != kInvalidLabelNode) child += offset;
        }
        label.nodes.push_back(std::move(node));
    }
    label.nodes[parent].child[side] = offset;
}

/// One root child: the labeler's tree on its inputs, or a leaf where the labeler has no tree to
/// give. It returns no node for an empty ray set, and depth 0 is below its lowest clamp.
HierarchicalLabel LabelChild(std::vector<Triangle> tris, const BoundingBox& box, std::span<const Ray> rootRays,
                             const Camera3D& camera, std::uint32_t levels, const HierarchicalLabelerConfig& cfg) {
    const std::vector<Ray> rays = FilterRays(rootRays, box);
    HierarchicalLabel sub;
    if (levels > 0u && !rays.empty()) {
        HierarchicalLabelerConfig below = cfg;
        below.minDepth = levels;
        below.maxDepth = levels;
        sub = HierarchicalLabeler::LabelViewpointWithCachedRays(tris, camera, box, rays, below);
    }
    if (sub.nodes.empty()) {
        LabelNode leaf{};
        leaf.bounds = box;
        leaf.triCount = static_cast<std::uint32_t>(tris.size());
        leaf.rayCount = static_cast<std::uint32_t>(rays.size());
        sub.nodes.push_back(std::move(leaf));
    }
    return sub;
}

} // namespace

std::optional<std::uint32_t> RootCandidateIndex(FixedRoot root, std::uint32_t stepCount) {
    if (root.axis > 2u || stepCount == 0u) return std::nullopt;
    const std::vector<CandidateSplit> grid = OptimalSliceEvaluator::GenerateCandidateGrid(stepCount);
    for (std::uint32_t i = 0; i < grid.size(); ++i) {
        if (grid[i].axis == static_cast<int>(root.axis) && grid[i].offset == root.t) return i;
    }
    return std::nullopt;
}

HierarchicalLabel LabelViewBelowRoot(std::span<const Triangle> mesh, const BoundingBox& meshBounds, FixedRoot root,
                                     const Camera3D& camera, std::span<const Ray> rays,
                                     const HierarchicalLabelerConfig& cfg) {
    HierarchicalLabel out;
    if (mesh.empty() || rays.empty() || !cfg.families.empty() || cfg.nearDepth != kHierUseFootprint ||
        cfg.farDepth != kHierUseFootprint) {
        return out;
    }
    const std::optional<std::uint32_t> candidate = RootCandidateIndex(root, cfg.evaluator.stepCount);
    if (!candidate) return out;

    const SplitPlane plane = SplitPlane::AxisAligned(root.axis, meshBounds, root.t);
    std::vector<std::uint32_t> order(mesh.size());
    std::iota(order.begin(), order.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, mesh, order, leftCount);
    const auto rightCount = static_cast<std::uint32_t>(mesh.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount, cfg.minTriangleRatio) != SplitReject::None) return out;

    // The root's measured cost: the sweep's scorer, on this one candidate.
    EvaluatorConfig eval = cfg.evaluator;
    eval.viewDepthSteps = 0;
    eval.minTriangleRatio = cfg.minTriangleRatio;
    std::vector<std::uint8_t> mask(3u * (std::size_t(eval.stepCount) + 1u), 0u);
    mask[*candidate] = 1u;
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(mesh.size()));
    std::vector<RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(mesh.size());
    const EvaluationResult scored =
        OptimalSliceEvaluator::EvaluateMasked(mesh, camera, meshBounds, rays, hits, indices, arena, mask, eval);
    if (!scored.bestSplit.valid || !std::isfinite(scored.bestSplit.cost)) return out;

    // The footprint and the depth budget, as LabelViewpointWithCachedRays works them out.
    HierarchicalLabelerConfig clamped = cfg;
    clamped.minDepth = std::clamp(clamped.minDepth, kHierMinDepth, kHierMaxDepth);
    clamped.maxDepth = std::clamp(clamped.maxDepth, clamped.minDepth, kHierMaxDepth);
    out.footprint = static_cast<float>(HierarchicalLabeler::FilterRaysToBox(rays, meshBounds).size()) /
                    static_cast<float>(rays.size());
    out.appliedDepth = HierarchicalLabeler::ClampDepth(out.footprint, clamped);
    out.valid = true;

    LabelNode node{};
    node.bounds = meshBounds;
    node.axis = root.axis;
    node.t = root.t;
    node.cost = scored.bestSplit.cost;
    node.sahCost = scored.sahCost;
    node.headroomPct = scored.sahCost > 0.0f ? (scored.sahCost - node.cost) / scored.sahCost * 100.0f : 0.0f;
    node.nearTie = false; // the tie flag compares candidates, and this root has one
    node.costVector = scored.costVector;
    node.triCount = static_cast<std::uint32_t>(mesh.size());
    node.rayCount = static_cast<std::uint32_t>(rays.size());
    node.isLeaf = false;
    node.params = { static_cast<float>(root.axis), root.t, 0.0f, 0.0f };
    node.perFamilyBestCost[kFamilyIdAxis] = node.cost;
    out.nodes.push_back(std::move(node));

    const SplitStats stats = MeshSplitter::ComputeStats(mesh, order, leftCount);
    std::vector<Triangle> leftTris;
    std::vector<Triangle> rightTris;
    leftTris.reserve(leftCount);
    rightTris.reserve(rightCount);
    for (std::size_t i = 0; i < order.size(); ++i) {
        (i < leftCount ? leftTris : rightTris).push_back(mesh[order[i]]);
    }
    const std::uint32_t levels = out.appliedDepth - 1u;
    Graft(out, 0u, 0u, LabelChild(std::move(leftTris), stats.leftBox, rays, camera, levels, cfg));
    Graft(out, 0u, 1u, LabelChild(std::move(rightTris), stats.rightBox, rays, camera, levels, cfg));
    return out;
}

HierDataset LabelBelowRoot(std::span<const Triangle> mesh, FixedRoot root, std::span<const camera::OrbitPose> poses,
                           const HierarchicalLabelerConfig& cfg, std::uint32_t threads) {
    HierDataset views(poses.size());
    if (mesh.empty()) return views;
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(mesh);

    std::atomic<std::size_t> next{ 0 };
    std::exception_ptr failure;
    std::mutex failureMutex;
    const auto worker = [&]() {
        std::vector<Ray> rays;
        for (;;) {
            const std::size_t v = next.fetch_add(1);
            if (v >= views.size()) return;
            try {
                rays.clear();
                camera::ViewpointMetricProfiler::GenerateRayGrid(poses[v].camera, cfg.evaluator.rayGridResolution,
                                                                 cfg.evaluator.aspectRatio, rays, 0);
                views[v].label = LabelViewBelowRoot(mesh, bounds, root, poses[v].camera, rays, cfg);
                views[v].pose.viewpointId = static_cast<std::uint32_t>(v);
            } catch (...) {
                const std::lock_guard<std::mutex> lock(failureMutex);
                if (!failure) failure = std::current_exception();
                next.store(views.size());
                return;
            }
        }
    };
    const std::size_t workers = std::clamp<std::size_t>(threads, 1u, std::max<std::size_t>(views.size(), 1u));
    std::vector<std::thread> pool;
    pool.reserve(workers);
    for (std::size_t w = 0; w < workers; ++w) pool.emplace_back(worker);
    for (std::thread& t : pool) t.join();
    if (failure) std::rethrow_exception(failure);
    return views;
}

} // namespace nosp::spatial::hgl
