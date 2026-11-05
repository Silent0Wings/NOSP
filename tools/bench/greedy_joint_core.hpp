#pragma once

// Greedy versus exhaustive joint search for a depth-2 label tree (backlog
// `greedy-vs-joint-check`). Shared by the nosp_greedy_joint_check tool and its test.
//
// A depth-2 tree has three forced planes (root, lower child, upper child). The
// literal search over a grid of G candidates is G^3 tree builds, but the search is
// exact at far lower cost because, for a fixed root, the two children contribute
// independently: a ray's visit order at the root and its closest hit inside either
// child do not depend on how the other child is split, so
//     C(root, l, u) = C(root, l, SAH) + C(root, SAH, u) - C(root, SAH, SAH).
// That takes 2 * G + 1 trees per root. The identity is checked two ways: the test
// compares against the literal triple loop on a small scene, and EvaluateView rebuilds
// the winning tree and records any difference from the sum in decompositionError.
//
// Every cost here is a full tree built by BuildWithSplitTree and traced over the same
// rays with the frozen metric, so the greedy tree and the joint tree are priced alike.
// The node-local costs stored in the labels are not used to compare them.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::bench {

using spatial::SplitConstrainedBuilder;
using PlaneNode = SplitConstrainedBuilder::PlaneNode;

/// Forced plane on an axis at a normalized offset; absent (pure SAH) when axis < 0.
[[nodiscard]] inline PlaneNode MakePlane(int axis, float t) {
    PlaneNode p;
    if (axis >= 0) {
        p.axis = axis;
        p.t = t;
        p.present = true;
    }
    return p;
}

/// Prices one tree. Owns its scratch, so one instance per thread.
class TreePricer {
public:
    TreePricer(std::span<const spatial::Triangle> tris, std::span<const Ray> rays,
               const spatial::EvaluatorConfig& eval)
        : tris_(tris), rays_(rays), hits_(rays.size()) {
        build_ = eval.buildConfig;
        build_.minTriangleRatio = eval.minTriangleRatio;
        prof_.gridResolution = eval.rayGridResolution;
        prof_.aspectRatio = eval.aspectRatio;
        prof_.ct = eval.ct;
        prof_.ci = eval.ci;
        arena_.Reserve(static_cast<std::uint32_t>(tris.size()));
    }

    [[nodiscard]] double Cost(const PlaneNode& root, const PlaneNode& lower, const PlaneNode& upper) {
        const std::array<PlaneNode, 3> table{ root, lower, upper };
        const spatial::FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplitTree(tris_, table, build_, arena_);
        ++trees_;
        return camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, tris_, rays_, hits_, prof_).primaryCost;
    }

    [[nodiscard]] std::uint64_t Trees() const noexcept { return trees_; }

private:
    std::span<const spatial::Triangle> tris_;
    std::span<const Ray> rays_;
    std::vector<spatial::RayHit> hits_;
    spatial::BuildConfig build_{};
    spatial::BuildArena arena_{};
    camera::ViewpointProfilerConfig prof_{};
    std::uint64_t trees_ = 0;
};

/// One view's comparison. Costs are the frozen metric, per the profiler's contract.
struct GreedyJointView {
    bool valid = false;           ///< false: empty scene or no valid root candidate
    double sahCost = 0.0;         ///< pure binned SAH tree
    double greedyCost = 0.0;      ///< the labeler's depth-2 tree
    double jointCost = 0.0;       ///< the joint optimum, rebuilt and measured
    double decompositionError = 0.0; ///< |measured - sum of the three terms| of the winner
    std::array<int, 3> greedyAxis{ -1, -1, -1 };  ///< root, lower, upper; -1 = absent
    std::array<float, 3> greedyT{ 0.0f, 0.0f, 0.0f };
    std::array<int, 3> jointAxis{ -1, -1, -1 };
    std::array<float, 3> jointT{ 0.0f, 0.0f, 0.0f };
    std::uint32_t rootsSearched = 0;
    std::uint64_t treesBuilt = 0;

    /// Share of the greedy cost that the joint optimum saves, in percent.
    [[nodiscard]] double GapPct() const noexcept {
        return greedyCost > 0.0 ? (greedyCost - jointCost) / greedyCost * 100.0 : 0.0;
    }
    [[nodiscard]] bool SameRoot() const noexcept {
        return greedyAxis[0] == jointAxis[0] && greedyT[0] == jointT[0];
    }
};

/// The labeler's depth-2 label for this view.
[[nodiscard]] inline spatial::HierarchicalLabel GreedyDepth2Label(std::span<const spatial::Triangle> tris,
                                                                  const Camera3D& camera,
                                                                  const BoundingBox& bounds,
                                                                  std::span<const Ray> rays,
                                                                  const spatial::EvaluatorConfig& eval) {
    spatial::HierarchicalLabelerConfig cfg;
    cfg.minDepth = 2u;
    cfg.maxDepth = 2u;
    cfg.evaluator = eval;
    cfg.minTriangleRatio = eval.minTriangleRatio;
    return spatial::HierarchicalLabeler::LabelViewpointWithCachedRays(tris, camera, bounds, rays, cfg);
}

/// Exact joint search through the decomposition described at the top of this file.
/// Root candidates are the ones the labeler accepts (finite entry in its root cost
/// vector), so both searches share one root set. Each child may be split by any
/// candidate or left to SAH, which contains every choice the labeler can make there.
[[nodiscard]] inline GreedyJointView EvaluateView(std::span<const spatial::Triangle> tris, const Camera3D& camera,
                                                  const BoundingBox& bounds, std::span<const Ray> rays,
                                                  const spatial::EvaluatorConfig& eval) {
    GreedyJointView out;
    const spatial::HierarchicalLabel label = GreedyDepth2Label(tris, camera, bounds, rays, eval);
    if (!label.valid || label.nodes.empty() || label.nodes[0].isLeaf) return out;
    const spatial::LabelNode& gRoot = label.nodes[0];

    const std::vector<spatial::CandidateSplit> grid =
        spatial::OptimalSliceEvaluator::GenerateCandidateGrid(eval.stepCount);
    if (gRoot.costVector.size() != grid.size()) return out;

    TreePricer pricer(tris, rays, eval);
    const PlaneNode sah{};
    out.sahCost = pricer.Cost(sah, sah, sah);

    // The lower side (h < 0) is child[1] and goes to slot 1; the upper side is
    // child[0] and goes to slot 2 (SidedSplitBuilder::PlaneTableFromLabel's layout).
    const auto childPlane = [&label](std::uint32_t idx) {
        if (idx == spatial::kInvalidLabelNode || idx >= label.nodes.size()) return PlaneNode{};
        const spatial::LabelNode& n = label.nodes[idx];
        return (n.isLeaf || n.axis < 0 || n.axis > 2) ? PlaneNode{} : MakePlane(n.axis, n.t);
    };
    const PlaneNode gLower = childPlane(gRoot.child[1]);
    const PlaneNode gUpper = childPlane(gRoot.child[0]);
    const PlaneNode gRootPlane = MakePlane(gRoot.axis, gRoot.t);
    out.greedyCost = pricer.Cost(gRootPlane, gLower, gUpper);
    out.greedyAxis = { gRootPlane.axis, gLower.axis, gUpper.axis };
    out.greedyT = { gRootPlane.t, gLower.t, gUpper.t };

    double bestSum = std::numeric_limits<double>::infinity();
    PlaneNode bestRoot{};
    PlaneNode bestLower{};
    PlaneNode bestUpper{};
    for (std::size_t r = 0; r < grid.size(); ++r) {
        if (!std::isfinite(gRoot.costVector[r])) continue;
        ++out.rootsSearched;
        const PlaneNode root = MakePlane(grid[r].axis, grid[r].offset);
        const double base = pricer.Cost(root, sah, sah);
        double lowerCost = base;
        double upperCost = base;
        PlaneNode lower{};
        PlaneNode upper{};
        for (const spatial::CandidateSplit& c : grid) {
            const PlaneNode child = MakePlane(c.axis, c.offset);
            const double l = pricer.Cost(root, child, sah);
            if (l < lowerCost) {
                lowerCost = l;
                lower = child;
            }
            const double u = pricer.Cost(root, sah, child);
            if (u < upperCost) {
                upperCost = u;
                upper = child;
            }
        }
        const double sum = lowerCost + upperCost - base;
        if (sum < bestSum) {
            bestSum = sum;
            bestRoot = root;
            bestLower = lower;
            bestUpper = upper;
        }
    }
    if (out.rootsSearched == 0u) return out;

    out.jointCost = pricer.Cost(bestRoot, bestLower, bestUpper);
    out.decompositionError = std::fabs(out.jointCost - bestSum);
    out.jointAxis = { bestRoot.axis, bestLower.axis, bestUpper.axis };
    out.jointT = { bestRoot.t, bestLower.t, bestUpper.t };
    out.treesBuilt = pricer.Trees();
    out.valid = true;
    return out;
}

/// The literal triple loop, for the test only: G^3 trees.
[[nodiscard]] inline double LiteralJointCost(std::span<const spatial::Triangle> tris, std::span<const Ray> rays,
                                             const std::vector<float>& rootCosts, const spatial::EvaluatorConfig& eval) {
    const std::vector<spatial::CandidateSplit> grid =
        spatial::OptimalSliceEvaluator::GenerateCandidateGrid(eval.stepCount);
    std::vector<PlaneNode> children;
    children.reserve(grid.size() + 1u);
    children.push_back(PlaneNode{});
    for (const spatial::CandidateSplit& c : grid) children.push_back(MakePlane(c.axis, c.offset));

    TreePricer pricer(tris, rays, eval);
    double best = std::numeric_limits<double>::infinity();
    for (std::size_t r = 0; r < grid.size(); ++r) {
        if (!std::isfinite(rootCosts[r])) continue;
        const PlaneNode root = MakePlane(grid[r].axis, grid[r].offset);
        for (const PlaneNode& l : children) {
            for (const PlaneNode& u : children) best = std::min(best, pricer.Cost(root, l, u));
        }
    }
    return best;
}

} // namespace nosp::bench
