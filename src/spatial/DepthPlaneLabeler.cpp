#include "nosp/spatial/DepthPlaneLabeler.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <utility>
#include <vector>

namespace nosp::spatial {
namespace {

/// Clamp bounds for a node-local normalized offset. Shared by contract with the
/// .nospdp writer and the ONNX decoder; a t outside this band would describe a
/// plane outside the node it belongs to.
inline constexpr float kNodeTOffsetMin = 0.05f;
inline constexpr float kNodeTOffsetMax = 0.95f;

/// Copy the labeler's preorder tree into the fixed full-binary-tree slot table.
///
/// THE MAPPING IS THE WHOLE POINT: `HierarchicalLabel::nodes` is preorder in the
/// DFS sense (a node's whole left subtree sits between it and its right child),
/// so its index i is NOT the full-binary-tree index used by the budget
/// contract. A node whose left subtree is short would otherwise land in the
/// wrong slot and budget D's forced set would stop being the prefix {0 .. 2^D-2}.
/// Here a node at slot `s` places its children at exactly 2s+1 and 2s+2, which
/// makes the budget sets prefixes by construction.
///
/// Ancestor closure is automatic: children are only pushed from a parent that
/// actually has them, so `Present(s) => Present(parent(s))` holds without an
/// extra check, and a forced plane is therefore always resolved under the same
/// forced ancestors the labeler saw (which is what makes its node-local `t`
/// land on the same world plane at build time).
void CopyTreeToSlots(const HierarchicalLabel& src, DepthPlaneLabel& out) {
    if (src.nodes.empty()) return;

    // Explicit stack (no recursion): pairs of (labeler index, target slot).
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack;
    stack.reserve(kDepthPlaneMaxNodes);
    stack.emplace_back(0u, 0u);

    while (!stack.empty()) {
        const auto [srcIdx, slot] = stack.back();
        stack.pop_back();
        if (srcIdx >= src.nodes.size() || slot >= kDepthPlaneMaxNodes) continue;

        const LabelNode& n = src.nodes[srcIdx];
        DepthPlaneNode& dst = out.nodes[slot];
        dst.bounds = n.bounds;
        dst.triCount = n.triCount;
        dst.rayCount = n.rayCount;
        dst.axis = n.axis;
        dst.t = std::clamp(n.t, kNodeTOffsetMin, kNodeTOffsetMax);
        dst.cost = n.cost;
        dst.sahCost = n.sahCost;
        dst.headroomPct = n.headroomPct;
        dst.nearTie = n.nearTie;
        // Rejected candidates stay +infinity because the source vector already
        // holds them; copy the overlap and leave the tail zeroed.
        const std::size_t copyCount = std::min<std::size_t>(n.costVector.size(), kCandidateCount);
        std::copy_n(n.costVector.begin(), copyCount, dst.costVector.begin());

        // SIDE, not labeler order, decides the slot. HierarchicalLabeler stores
        // child[0] = the h >= 0 side, which for an axis plane (normal +axis) is
        // the UPPER side; BuildWithSplitTree puts the LOWER side in slot 2s+1.
        // Mapping child[0] -> 2s+1 replayed every child plane on its sibling.
        if (n.child[1] != kInvalidLabelNode) {
            stack.emplace_back(n.child[1], slot * 2u + 1u); // h < 0  = lower
        }
        if (n.child[0] != kInvalidLabelNode) {
            stack.emplace_back(n.child[0], slot * 2u + 2u); // h >= 0 = upper
        }
    }
}

/// Count the labelled slots. `nodeCount` is a COUNT, not a prefix length: a
/// slot may legitimately be absent while its sibling is present (the labeler
/// demoted one side to a leaf), so `nodes[i].Present()` stays the per-slot
/// truth and this is only the summary number the file format stores.
[[nodiscard]] std::uint8_t CountPresentSlots(const DepthPlaneLabel& label) noexcept {
    std::uint8_t count = 0;
    for (std::uint32_t i = 0; i < kDepthPlaneMaxNodes; ++i) {
        if (label.nodes[i].Present()) ++count;
    }
    return count;
}

/// Score one built tree over the view's rays: C = Ct*boxTests + Ci*triTests,
/// through the SAME profiler the evaluator and the collector use, so every
/// budget in one label is measured with one instrument.
[[nodiscard]] float ScoreCost(const FlatBVH& bvh, std::span<const Triangle> scene,
                             std::span<const Ray> rays, const DepthPlaneConfig& cfg) {
    camera::ViewpointProfilerConfig prof{};
    prof.ct = cfg.build.traversalCost;
    prof.ci = cfg.build.intersectionCost;
    return static_cast<float>(
        camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, scene, rays, prof).primaryCost);
}

} // namespace

std::uint32_t DepthPlaneLabeler::BestBudget(const DepthPlaneLabel& label,
                                            float lambda) noexcept {
    if (!label.valid) return 0u;
    const float sah = label.sahCost;
    // An unmeasurable baseline makes every ratio meaningless: report budget 0
    // (pure SAH) rather than a ratio built on a division by ~0.
    if (!(std::isfinite(sah) && sah > 0.0f)) return 0u;

    const float lam = (std::isfinite(lambda) && lambda > 0.0f) ? lambda : 0.0f;

    std::uint32_t best = 0u;
    float bestObjective = std::numeric_limits<float>::infinity();
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        const float cost = label.costByBudget[d];
        if (!std::isfinite(cost)) continue; // unmeasured budget never wins
        // Ties resolve to the LOWEST budget: a shallower tree with the same
        // measured objective is strictly cheaper to rebuild, and the ordering
        // must not depend on which float happened to compare equal.
        const float objective =
            cost / sah + lam * static_cast<float>(PlaneCountForBudget(d));
        if (objective < bestObjective) {
            bestObjective = objective;
            best = d;
        }
    }
    return best;
}

void DepthPlaneLabeler::RecomputeBestBudgets(DepthPlaneLabel& label,
                                             std::span<const float> lambdas) noexcept {
    const std::size_t n = std::min<std::size_t>(lambdas.size(), kDepthPlaneLambdaCount);
    for (std::size_t i = 0; i < n; ++i) {
        label.bestBudgetByLambda[i] = static_cast<std::uint8_t>(BestBudget(label, lambdas[i]));
    }
    for (std::size_t i = n; i < kDepthPlaneLambdaCount; ++i) {
        label.bestBudgetByLambda[i] = 0u;
    }
}

std::uint32_t DepthPlaneLabeler::PlanesForBudget(const DepthPlaneLabel& label,
                                                 std::uint32_t budget,
                                                 std::span<SplitPlane> outPlanes) noexcept {
    if (budget >= kDepthPlaneBudgetCount) return 0u;
    const std::uint32_t want = PlaneCountForBudget(budget); // 0, 1, 3, 7
    if (outPlanes.size() < want) return 0u;

    std::uint32_t written = 0;
    for (std::uint32_t slot = 0; slot < want && slot < kDepthPlaneMaxNodes; ++slot) {
        const DepthPlaneNode& node = label.nodes[slot];
        if (!node.Present()) continue; // absent: the builder recurses with SAH here
        // The plane is stored node-locally at build time; here the label's own
        // bounds are the reference, which is the same box the builder re-derives
        // for a slot whose ancestors were all forced.
        outPlanes[written] = SplitPlane::AxisAligned(
            node.axis, node.bounds, std::clamp(node.t, kNodeTOffsetMin, kNodeTOffsetMax));
        ++written;
    }
    return written;
}

DepthPlaneLabel DepthPlaneLabeler::LabelViewpoint(std::span<const Triangle> scene,
                                                  const Camera3D& camera,
                                                  const DepthPlaneConfig& cfg) {
    DepthPlaneLabel out;
    if (scene.empty()) return out; // empty scene: valid == false, no nodes

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(cfg.evaluator.rayGridResolution) *
                 cfg.evaluator.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, cfg.evaluator.rayGridResolution, cfg.evaluator.aspectRatio, rays, 0);
    // jitterSeed 0 = pixel centres, the un-jittered grid the flat pipeline and
    // OptimalSliceEvaluator also generate; that is what makes the D = 1
    // root-only parity assertion bit-for-bit comparable.

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(scene);
    return LabelViewpointWithCachedRays(scene, camera, bounds, rays, cfg);
}

DepthPlaneLabel DepthPlaneLabeler::LabelViewpointWithCachedRays(
    std::span<const Triangle> scene, const Camera3D& camera,
    const BoundingBox& sceneBounds, std::span<const Ray> rays,
    const DepthPlaneConfig& cfg) {
    DepthPlaneLabel out;
    if (scene.empty() || rays.empty()) return out;

    out.pose = CameraPoseRecord{};
    out.costByBudget.fill(std::numeric_limits<float>::infinity());
    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        out.planesByBudget[d] = static_cast<std::uint8_t>(PlaneCountForBudget(d));
    }

    // --- The single greedy labelling pass ---------------------------------
    // The tree is expanded to the MAX budget unconditionally (min = max =
    // maxBudget). The footprint clamp and the [1, 3] spec window exist to make
    // a ONE-SHOT root model's tree choice; Model 3's entire purpose is to make
    // that choice itself, so clamping here would decide the label before the
    // model could learn it. The degenerate-split guard and the
    // minLeafTriangles termination still apply and are what legitimately stop
    // the recursion.
    const std::uint32_t maxBudget = std::min(cfg.maxBudget, kDepthPlaneMaxNodes / 2u + 1u);
    if (maxBudget == 0u) {
        // Budget 0 is pure SAH: no labelling pass, no planes, one build. The
        // label is still valid and fully measured.
        BuildArena arena;
        const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg.build, arena);
        out.sahCost = ScoreCost(sah, scene, rays, cfg);
        out.costByBudget[0] = out.sahCost;
        out.valid = true;
        return out;
    }

    HierarchicalLabelerConfig labelCfg = cfg.labeler;
    labelCfg.minDepth = std::clamp(maxBudget, kHierMinDepth, kHierMaxDepth);
    labelCfg.maxDepth = std::clamp(maxBudget, labelCfg.minDepth, kHierMaxDepth);
    // The depth family stays off: this labeler exports the AXIS family per node,
    // exactly as HierarchicalLabeler does, so the two agree on every node.
    labelCfg.evaluator.viewDepthSteps = 0;
    labelCfg.evaluator.minTriangleRatio = labelCfg.minTriangleRatio;

    const HierarchicalLabel tree =
        HierarchicalLabeler::LabelViewpointWithCachedRays(scene, camera, sceneBounds, rays, labelCfg);
    if (!tree.valid) return out;

    out.footprint = tree.footprint;
    out.appliedDepth = tree.appliedDepth;
    CopyTreeToSlots(tree, out);
    out.nodeCount = CountPresentSlots(out);

    // --- K builds, one per budget ----------------------------------------
    // A build per budget is mandatory, not an optimization to skip: a depth-3
    // tree with a forced prefix is NOT guaranteed to cost the same as a tree
    // whose levels above D are untouched pure SAH, because the two partition
    // the same triangles differently and the recursion below the forced prefix
    // sees different boxes. This is the `budget_prefix_property` assertion.
    BuildArena arena;
    std::array<SplitConstrainedBuilder::PlaneNode, kDepthPlaneMaxNodes> planeNodes{};

    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        if (d > maxBudget) {
            // Beyond the configured budget the cost is the max-budget cost:
            // budgets are nested by construction, so this is a real
            // measurement repeated, never a fabricated interpolation.
            out.costByBudget[d] = out.costByBudget[maxBudget];
            continue;
        }
        if (d == 0u) {
            const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(scene, cfg.build, arena);
            out.costByBudget[0] = ScoreCost(sah, scene, rays, cfg);
            continue;
        }
        const std::uint32_t slotCount = PlaneCountForBudget(d);
        for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
            const DepthPlaneNode& node = out.nodes[s];
            planeNodes[s] = SplitConstrainedBuilder::PlaneNode{
                node.axis,
                std::clamp(node.t, kNodeTOffsetMin, kNodeTOffsetMax),
                s < slotCount && node.Present()};
        }
        const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplitTree(
            scene, std::span<const SplitConstrainedBuilder::PlaneNode>(planeNodes), cfg.build, arena);
        out.costByBudget[d] = ScoreCost(bvh, scene, rays, cfg);
    }

    // C_SAH is budget 0 by definition, so this assignment is what makes the
    // depth0_equals_sah assertion true by construction rather than by luck.
    out.sahCost = out.costByBudget[0];
    // `valid` MUST be set before the lambda grid is derived: BestBudget refuses
    // to compute on an unlabelled view (there is nothing to take an argmin over),
    // so deriving first would silently stamp every lambda with budget 0. That is
    // a real bug this ordering fixes, not a defensive nicety.
    out.valid = true;
    RecomputeBestBudgets(out, cfg.lambdas);
    return out;
}

} // namespace nosp::spatial
