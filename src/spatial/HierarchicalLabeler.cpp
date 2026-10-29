#include "nosp/spatial/HierarchicalLabeler.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/SidedSplitBuilder.hpp" // NearIsFirst (shared near/far rule)
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <numeric>
#include <string>
#include <utility>
#include <vector>

namespace nosp::spatial {
namespace {

/// Does `ray` penetrate `box`? Slab test over the ray's FORWARD half only
/// (t in [0, 1e30f]), sharing detail::SlabTestInv's conventions so the
/// filter and the traversal kernel can never disagree about what
/// "penetrates" means:
///   * IEEE-safe reciprocal direction — a zero component becomes a
///     membership test on that axis instead of 0 * inf = NaN;
///   * tMax = 1e30f, the kernel's "no shrink yet" value;
///   * tmin starts at 0, so a box entirely BEHIND the ray origin misses
///     while an origin INSIDE the box hits (the interval contains 0) —
///     the explicit inside-origin guarantee FilterRaysToBox documents.
/// NaN directions classify as penetrating (every comparison fails open);
/// ray grids never contain them, and failing open keeps a malformed ray
/// from silently dropping a whole child's label.
[[nodiscard]] bool RayPenetratesBox(const BoundingBox& box, const Ray& ray) noexcept {
    const float origin[3]   = { ray.position.x,    ray.position.y,    ray.position.z };
    const float dir[3]      = { ray.direction.x,   ray.direction.y,   ray.direction.z };
    const float boxMin[3]   = { box.min.x, box.min.y, box.min.z };
    const float boxMax[3]   = { box.max.x, box.max.y, box.max.z };

    float tMin = 0.0f;
    float tMax = 1e30f;
    for (int a = 0; a < 3; ++a) {
        if (dir[a] == 0.0f) {
            // Parallel to this slab: the ray never enters or leaves it, so
            // the origin must already lie inside (inclusive bounds).
            if (origin[a] < boxMin[a] || origin[a] > boxMax[a]) return false;
            continue;
        }
        const float inv = 1.0f / dir[a];
        float t1 = (boxMin[a] - origin[a]) * inv;
        float t2 = (boxMax[a] - origin[a]) * inv;
        if (t1 > t2) std::swap(t1, t2);
        if (t1 > tMin) tMin = t1;
        if (t2 < tMax) tMax = t2;
        if (tMin > tMax) return false;
    }
    return true;
}

/// Recursive worker for the greedy top-down labeling (spec: ambiguity_
/// hierarchical_recursion.md — "Greedy Recursive Ray Filtering").
///
/// PRECONDITIONS: `nodeIdx` is already in `label.nodes` with depth, bounds,
/// parent and initial tri/ray counts set; the node's triangles live in
/// `tris` and its penetrating rays in `nodeRays`.
///
/// POSTCONDITIONS: the node is either
///   * a labelled internal node (axis >= 0) with exactly two children
///     pushed AFTER it in preorder — left (h >= 0 side) first — each owning
///     a contiguous triangle subset and only the rays penetrating its tight
///     box, or
///   * an unlabelled leaf (axis = -1, isLeaf = true, empty costVector).
///
/// Termination (ANY one -> leaf), per the resolved spec:
///   1. depth >= D (the clamped budget for this viewpoint);
///   2. triCount <= minLeafTriangles (N_Delta = 64);
///   3. zero penetrating rays — no local evidence, no label;
///   4. no valid candidate among the sweep (or a belt-and-braces
///      degenerate-guard failure at partition time).
///
/// PERFORMANCE: O(rays x candidates) per level by construction — each level
/// only ever traces its own penetrating subset, never re-traces the parent's
/// full frustum, and levels are never jointly optimized (exponential, and
/// explicitly rejected by the spec decision).
/// Absolute depth limits of the two root children under per-side budgets
/// (asymmetric-split-depth-experiment). Only the root split reads them.
struct SideLimits {
    std::uint32_t nearLimit; ///< nearDepth + 1: nodes on the near side split iff depth < nearLimit
    std::uint32_t farLimit;  ///< farDepth + 1
};

void BuildSubtree(HierarchicalLabel& label,
                  std::uint32_t nodeIdx,
                  std::uint32_t depthLimit,
                  std::vector<Triangle> tris,
                  std::vector<Ray> nodeRays,
                  const Camera3D& camera,
                  const HierarchicalLabelerConfig& cfg,
                  const EvaluatorConfig& eval,
                  const SplitFamilyRegistry* families,
                  const SideLimits* sides) {
    LabelNode& node = label.nodes[nodeIdx];
    node.triCount = static_cast<std::uint32_t>(tris.size());
    node.rayCount = static_cast<std::uint32_t>(nodeRays.size());
    // Copy out everything needed AFTER the first push_back below: pushing
    // children reallocates label.nodes, which invalidates `node`, so every
    // use of a node field past that point must go through a local copy or
    // through label.nodes[nodeIdx] (indices, not references).
    const std::uint32_t parentDepth = node.depth;

    // Termination rules 1 and 2 (rule 3 is the empty-rays guard below).
    if (parentDepth >= depthLimit) return;
    if (tris.size() <= cfg.minLeafTriangles) return;
    if (nodeRays.empty()) return;

    // --- Sub-task `child-slice-evaluator` ---------------------------------
    // Evaluate this node locally: its own triangles, its own penetrating
    // rays, its own tight bounds as the candidate-offset domain. The SAME
    // engine scores every level (root included), so per-node labels are
    // directly comparable to the flat pipeline's root label — see the D=1
    // parity test. viewDepthSteps is 0 in `eval` (see header): this entry
    // exports the axis family only, the flat pipeline owns the depth label.
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<RayHit> hits(nodeRays.size());
    std::vector<std::uint32_t> indices(tris.size());

    const EvaluationResult result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        tris, camera, node.bounds, nodeRays, hits, indices, arena, eval);
    // `camera` is the pose that framed the grid these rays were filtered
    // from — the evaluator's own contract for its cached entry point. It
    // only reaches the depth interval machinery, which viewDepthSteps = 0
    // keeps disabled, but we pass the REAL pose rather than rely on that.

    // --- Mixed families (multi-level-mixed-family-labels) --------------------
    // The axis result above is the axis family; every extra family is scored
    // on the SAME node-local inputs by the shared scorer, and the cheapest
    // candidate wins (strict less-than: ties keep the axis family, then the
    // registry order). Without extra families this block only copies the axis
    // result, so the default labels are unchanged.
    constexpr float kInf = std::numeric_limits<float>::infinity();
    std::uint16_t winFamily = kFamilyIdAxis;
    std::array<float, 4> winParams{};
    float winCost = kInf;
    std::array<float, 5> perFamily{ kInf, kInf, kInf, kInf, kInf };
    if (result.bestSplit.valid) {
        winCost = result.bestSplit.cost;
        winParams = { static_cast<float>(result.bestSplit.axis), result.bestSplit.offset, 0.0f, 0.0f };
        perFamily[kFamilyIdAxis] = winCost;
    }
    if (families != nullptr) {
        const std::vector<FamilyResult> extra = OptimalSliceEvaluator::EvaluateFamilies(
            tris, camera, node.bounds, nodeRays, hits, indices, arena, eval, *families, result.sahCost);
        for (const FamilyResult& fr : extra) {
            if (!fr.valid) continue;
            if (fr.familyId < perFamily.size()) perFamily[fr.familyId] = fr.bestCost;
            if (fr.bestCost < winCost) {
                winCost = fr.bestCost;
                winFamily = fr.familyId;
                winParams = fr.bestParams;
            }
        }
    }

    // Termination rule 4: every candidate rejected (all children would be
    // degenerate) -> unlabelled leaf rather than a fabricated split.
    if (!std::isfinite(winCost)) return;
    const bool axisWins = winFamily == kFamilyIdAxis;

    // Record the label BEFORE partitioning: pushing child nodes reallocates
    // `label.nodes`, which would invalidate `node`, so everything after the
    // first push_back must go through label.nodes[nodeIdx] (indices, not
    // references) — the children-pushing code below respects that.
    node.axis = axisWins ? result.bestSplit.axis : SplitConstrainedBuilder::kOrientedAxis;
    // t stays a normalized slider: view_depth's is params[0] (params[1] is a
    // distance), the sweep families' is params[1].
    node.t = axisWins ? result.bestSplit.offset
                      : (winFamily == kFamilyIdViewDepth ? winParams[0] : winParams[1]);
    node.cost = winCost;
    node.sahCost = result.sahCost;
    node.headroomPct = axisWins ? result.headroomPct
                                : (result.sahCost > 0.0f ? (result.sahCost - winCost) / result.sahCost * 100.0f
                                                         : 0.0f);
    node.nearTie = axisWins ? result.nearTie : false; // the 1 % tie flag is the axis sweep's
    node.costVector = result.costVector;              // the axis family's 153 costs, always
    node.isLeaf = false;
    node.familyId = winFamily;
    node.params = winParams;
    node.perFamilyBestCost = perFamily;

    // --- Partition the node's triangles and recompute tight child boxes ---
    SplitPlane plane{};
    bool planeOk = true;
    if (axisWins) {
        plane = SplitPlane::AxisAligned(result.bestSplit.axis, node.bounds, result.bestSplit.offset);
    } else {
        // The winner's plane, rebuilt from its params on this node's inputs
        // (PlaneFromParams grid identity is pinned in split_families_ext).
        const ISplitFamily* fam = families->FindById(winFamily);
        const PcaFrame pca = winFamily == kFamilyIdPca ? ComputePcaFrame(tris) : PcaFrame{};
        const FamilyContext ctx{ camera, node.bounds, tris, &pca, cfg.minTriangleRatio };
        planeOk = fam != nullptr &&
                  fam->PlaneFromParams(ctx, std::span<const float, 4>(winParams.data(), 4), plane);
    }
    std::vector<std::uint32_t> order(tris.size());
    std::iota(order.begin(), order.end(), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, order, leftCount);
    const auto rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;

    // Belt-and-braces: the evaluator validated this candidate when it chose
    // it, and the node-count guard cannot trip for depthLimit <= 3 — but if
    // either ever fails we demote to an unlabelled leaf instead of emitting
    // a structurally broken tree (fail-safe, not fail-silent: the node
    // simply carries no label).
    if (!planeOk ||
        MeshSplitter::ValidateSplit(leftCount, rightCount, cfg.minTriangleRatio) !=
            SplitReject::None ||
        label.nodes.size() + 2 > ((1u << (label.appliedDepth + 1u)) - 1u)) {
        LabelNode& demoted = label.nodes[nodeIdx];
        demoted.axis = -1;
        demoted.t = 0.5f;
        demoted.cost = std::numeric_limits<float>::infinity();
        demoted.sahCost = 0.0f;
        demoted.headroomPct = 0.0f;
        demoted.nearTie = false;
        demoted.costVector.clear();
        demoted.isLeaf = true;
        demoted.familyId = kFamilyIdAxis;
        demoted.params = {};
        demoted.perFamilyBestCost = { kInf, kInf, kInf, kInf, kInf };
        return;
    }

    const SplitStats stats = MeshSplitter::ComputeStats(tris, order, leftCount);

    // Contiguous per-child triangle subsets (the evaluator takes a span of
    // Triangle, so children are gathered rather than index-indirected —
    // offline labeling, allocation is fine).
    std::vector<Triangle> leftTris;
    std::vector<Triangle> rightTris;
    leftTris.reserve(leftCount);
    rightTris.reserve(rightCount);
    for (std::size_t i = 0; i < order.size(); ++i) {
        if (i < leftCount) leftTris.push_back(tris[order[i]]);
        else               rightTris.push_back(tris[order[i]]);
    }

    // --- Sub-task `recursive-ray-filter` ----------------------------------
    // Partition the PENETRATING rays of this node into the subsets its two
    // children may actually be scored against. Child boxes are disjoint in
    // general only up to AABB overlap — a ray may penetrate both, which is
    // exactly right: it is traced in whichever child's local evaluation
    // that child runs.
    auto filterTo = [&nodeRays](const BoundingBox& box) {
        const std::vector<std::uint32_t> keep =
            HierarchicalLabeler::FilterRaysToBox(nodeRays, box);
        std::vector<Ray> out;
        out.reserve(keep.size());
        for (const std::uint32_t idx : keep) out.push_back(nodeRays[idx]);
        return out;
    };
    std::vector<Ray> leftRays  = filterTo(stats.leftBox);
    std::vector<Ray> rightRays = filterTo(stats.rightBox);

    // Push children in PREORDER (left subtree fully before the right child
    // is created), so every child index exceeds its parent and the right
    // child's index also exceeds every index inside the left subtree.
    // Per-side budgets (root split only): child[0] is the h >= 0 side (the
    // left box here), child[1] the h < 0 side. The nearer root child takes the
    // near budget, the other the far budget; deeper nodes inherit their side's
    // limit through depthLimit. Without sides both children keep depthLimit.
    std::uint32_t childLimit[2] = { depthLimit, depthLimit };
    if (sides != nullptr) {
        const bool firstIsNear = NearIsFirst(stats.leftBox, stats.rightBox, camera);
        childLimit[0] = firstIsNear ? sides->nearLimit : sides->farLimit;
        childLimit[1] = firstIsNear ? sides->farLimit : sides->nearLimit;
    }

    LabelNode leftChild{};
    leftChild.bounds = stats.leftBox;
    leftChild.depth = parentDepth + 1;
    leftChild.parent = nodeIdx;
    leftChild.triCount = static_cast<std::uint32_t>(leftTris.size());
    leftChild.rayCount = static_cast<std::uint32_t>(leftRays.size());
    const auto leftIdx = static_cast<std::uint32_t>(label.nodes.size());
    label.nodes.push_back(std::move(leftChild));

    BuildSubtree(label, leftIdx, childLimit[0], std::move(leftTris),
                 std::move(leftRays), camera, cfg, eval, families, nullptr);

    LabelNode rightChild{};
    rightChild.bounds = stats.rightBox;
    rightChild.depth = parentDepth + 1;
    rightChild.parent = nodeIdx;
    rightChild.triCount = static_cast<std::uint32_t>(rightTris.size());
    rightChild.rayCount = static_cast<std::uint32_t>(rightRays.size());
    const auto rightIdx = static_cast<std::uint32_t>(label.nodes.size());
    label.nodes.push_back(std::move(rightChild));

    BuildSubtree(label, rightIdx, childLimit[1], std::move(rightTris),
                 std::move(rightRays), camera, cfg, eval, families, nullptr);

    // Index-based, NOT reference-based: the recursive pushes above reallocated
    // the vector, so `node` (and any other LabelNode&) has been dangling
    // since the first push_back.
    label.nodes[nodeIdx].child[0] = leftIdx;
    label.nodes[nodeIdx].child[1] = rightIdx;
}

} // namespace

bool HierarchicalLabeler::ValidateLabelerFamilies(const std::vector<std::string>& families, std::string& err) {
    for (std::size_t i = 0; i < families.size(); ++i) {
        if (MakeSplitFamilyByName(families[i]) == nullptr) {
            err = "unknown split family '" + families[i] + "'";
            return false;
        }
        for (std::size_t j = 0; j < i; ++j) {
            if (families[j] == families[i]) {
                err = "split family '" + families[i] + "' given twice";
                return false;
            }
        }
    }
    return true;
}

bool HierarchicalLabeler::ValidateSideBudgets(const HierarchicalLabelerConfig& cfg, std::string& err) {
    const bool nearSet = cfg.nearDepth != kHierUseFootprint;
    const bool farSet = cfg.farDepth != kHierUseFootprint;
    if (!nearSet && !farSet) return true;
    if (nearSet != farSet) {
        err = "per-side budgets must be set together (nearDepth and farDepth)";
        return false;
    }
    if (cfg.nearDepth > kHierMaxDepth || cfg.farDepth > kHierMaxDepth) {
        err = "per-side budget must be in [0, " + std::to_string(kHierMaxDepth) + "] levels below the root";
        return false;
    }
    return true;
}

std::uint32_t HierarchicalLabeler::ClampDepth(float footprint,
                                              const HierarchicalLabelerConfig& cfg) {
    // Depth window: [minDepth, maxDepth] intersected with the spec's
    // hard [1, 3] range, sanitized so a misconfigured window (min > max)
    // can never produce an out-of-range D.
    const std::uint32_t lo = std::clamp(cfg.minDepth, kHierMinDepth, kHierMaxDepth);
    const std::uint32_t hi = std::clamp(cfg.maxDepth, lo, kHierMaxDepth);

    float fp = footprint;
    if (!std::isfinite(fp) || fp < 0.0f) fp = 0.0f; // NaN/negative -> smallest instance
    if (fp > 1.0f) fp = 1.0f;

    std::uint32_t depth = lo;
    if (fp >= cfg.footprintSmallMax) {
        depth = (lo + 1u <= hi) ? lo + 1u : hi;
        if (fp >= cfg.footprintMediumMax) depth = hi;
    }
    return std::clamp(depth, lo, hi);
}

std::vector<std::uint32_t> HierarchicalLabeler::FilterRaysToBox(
    std::span<const Ray> rays, const BoundingBox& box) {
    std::vector<std::uint32_t> out;
    out.reserve(rays.size()); // upper bound; offline tool, no hot-path rule here
    for (std::size_t i = 0; i < rays.size(); ++i) {
        if (RayPenetratesBox(box, rays[i])) {
            out.push_back(static_cast<std::uint32_t>(i));
        }
    }
    return out; // input order preserved -> deterministic for identical inputs
}

HierarchicalLabel HierarchicalLabeler::LabelViewpoint(
    std::span<const Triangle> scene, const Camera3D& camera,
    const HierarchicalLabelerConfig& cfg) {
    HierarchicalLabel out;
    if (scene.empty()) return out; // empty scene: valid == false, no nodes

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(cfg.evaluator.rayGridResolution) *
                 cfg.evaluator.rayGridResolution);
    camera::ViewpointMetricProfiler::GenerateRayGrid(
        camera, cfg.evaluator.rayGridResolution, cfg.evaluator.aspectRatio, rays, 0);
    // jitterSeed 0 = pixel centres, the same un-jittered grid the flat
    // pipeline and OptimalSliceEvaluator::EvaluateViewpoint generate, which
    // is what makes the D=1 parity test bit-for-bit comparable.

    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(scene);
    return LabelViewpointWithCachedRays(scene, camera, bounds, rays, cfg);
}

HierarchicalLabel HierarchicalLabeler::LabelViewpointWithCachedRays(
    std::span<const Triangle> scene, const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> rays, const HierarchicalLabelerConfig& cfg) {
    HierarchicalLabel out;
    if (scene.empty() || rays.empty()) return out;

    // Screen-space footprint: the fraction of the frustum that actually
    // reaches the instance's root AABB. This is the spec's "screen-space
    // instance size" — small/distant instances touch few rays (clamp to
    // D_min), large near-camera instances fill the frustum (expand to
    // D_max). Computed with the SAME filter the recursion uses, so the
    // clamp and the root's ray bookkeeping can never disagree.
    const auto touchingRoot = FilterRaysToBox(rays, sceneBounds).size();
    out.footprint = static_cast<float>(touchingRoot) / static_cast<float>(rays.size());

    HierarchicalLabelerConfig config = cfg;
    config.minDepth = std::clamp(config.minDepth, kHierMinDepth, kHierMaxDepth);
    config.maxDepth = std::clamp(config.maxDepth, config.minDepth, kHierMaxDepth);
    std::string budgetErr;
    if (!ValidateSideBudgets(cfg, budgetErr)) return out; // invalid per-side budgets: valid == false

    // Single footprint budget (default) or per-side budgets. Per-side: the root
    // is always split; the near and far sides get nearDepth / farDepth further
    // levels, i.e. absolute depth limits nearDepth + 1 and farDepth + 1.
    const bool sided = cfg.nearDepth != kHierUseFootprint;
    SideLimits sideLimits{};
    std::uint32_t depthLimit = ClampDepth(out.footprint, config);
    if (sided) {
        sideLimits = { cfg.nearDepth + 1u, cfg.farDepth + 1u };
        depthLimit = std::max(sideLimits.nearLimit, sideLimits.farLimit);
    }
    out.appliedDepth = depthLimit; // the budget this viewpoint actually got
    out.valid = true;

    // Freeze the sweep grid the labels are trained against (153 axis
    // candidates) and disable the view-depth family by construction — see
    // the header's file comment for both rationales.
    EvaluatorConfig eval = config.evaluator;
    eval.viewDepthSteps = 0;
    eval.minTriangleRatio = config.minTriangleRatio;

    LabelNode root{};
    root.bounds = sceneBounds;
    root.depth = 0;
    root.triCount = static_cast<std::uint32_t>(scene.size());
    root.rayCount = static_cast<std::uint32_t>(rays.size());
    out.nodes.push_back(root);

    // Extra families (empty = axis-only labels). "axis" is the built-in sweep
    // above and is skipped here; unknown names are a caller error
    // (ValidateLabelerFamilies) and are skipped rather than guessed.
    SplitFamilyRegistry registry;
    for (const std::string& name : config.families) {
        if (name == "axis") continue;
        if (auto fam = MakeSplitFamilyByName(name)) (void)registry.Register(std::move(fam));
    }

    std::vector<Triangle> rootTris(scene.begin(), scene.end());
    std::vector<Ray> rootRays(rays.begin(), rays.end());
    BuildSubtree(out, 0u, depthLimit, std::move(rootTris), std::move(rootRays),
                 camera, config, eval, registry.Count() > 0 ? &registry : nullptr,
                 sided ? &sideLimits : nullptr);
    return out;
}

} // namespace nosp::spatial
