// ForcedBuildTraverseModel -- see
// include/nosp/render/example/models/ForcedBuildTraverseModel.hpp.
//
// Everything measured here is production output:
//   * the two trees come from `SplitConstrainedBuilder::BuildDefaultSAH` and
//     `SplitConstrainedBuilder::BuildWithSplit`;
//   * the ray set comes from `ViewpointMetricProfiler::GenerateRayGrid`;
//   * the reference counters and closest hit come from `TraverseRay<true>` (the
//     instrumented production traversal);
//   * the walkthrough uses the production `detail::SlabTestInv` /
//     `detail::TriIntersect`, and its counters are checked against
//     `TraverseRay<true>` at every step, so a divergent mirror is a red
//     invariant rather than a silent visual.
//
// `BruteForceIndex` is a frustum-visibility oracle over boxes -- it has no
// ray-closest-hit API -- so the ray oracle is the linear scan over every
// triangle using the SAME production primitive test the kernel uses
// (`detail::TriIntersect`), which is the only brute force that can disagree with
// the traversal about a closest hit.

#include "nosp/render/example/models/ForcedBuildTraverseModel.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <limits>
#include <ostream>
#include <string_view>

namespace nosp::render::example {
namespace {

using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::Triangle;

/// Fixed-precision float formatting for the snapshot JSON.
std::string FormatFloat(float value) {
    if (!std::isfinite(value)) return "null";
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

/// Same double-then-cast centroid the builder and the splitter use, so the
/// derived root plane reasons about the very points `ClassifyTriangles` partitions.
Vector3 Centroid(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

float Component(const Vector3& v, int axis) {
    return axis == 0 ? v.x : (axis == 1 ? v.y : v.z);
}

bool SameBits(float a, float b) {
    std::uint32_t ua = 0;
    std::uint32_t ub = 0;
    std::memcpy(&ua, &a, sizeof(float));
    std::memcpy(&ub, &b, sizeof(float));
    return ua == ub;
}

/// The evaluator configuration E04 scores with -- E05 must score identically.
nosp::spatial::EvaluatorConfig ScorerConfig() {
    nosp::spatial::EvaluatorConfig config{};
    config.stepCount = ForcedBuildTraverseModel::kGridSteps;
    config.viewDepthSteps = ForcedBuildTraverseModel::kDepthSteps;
    config.rayGridResolution = ForcedBuildTraverseModel::kViewGrid;
    config.aspectRatio = 1.0f;
    return config;
}

bool SameBox(const BoundingBox& a, const BoundingBox& b) {
    return std::memcmp(&a.min, &b.min, sizeof(Vector3)) == 0 &&
           std::memcmp(&a.max, &b.max, sizeof(Vector3)) == 0;
}

/// Collect the primitive indices owned by the subtree rooted at `node`.
void GatherLeafPrims(const FlatBVH& tree, std::uint32_t node,
                     std::vector<std::uint32_t>& out) {
    std::array<std::uint32_t, nosp::spatial::kMaxStackDepth> stack{};
    std::uint32_t sp = 0;
    if (node >= tree.nodes.size()) return;
    stack[sp++] = node;
    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const BvhNode& n = tree.nodes[idx];
        if (n.count > 0) {
            for (std::uint16_t k = 0; k < n.count; ++k) {
                const std::uint32_t p = n.leftOrFirst + k;
                if (p < tree.primIndices.size()) out.push_back(tree.primIndices[p]);
            }
        } else {
            const std::uint32_t left = n.leftOrFirst;
            const std::uint32_t right = left + 1;
            if (right < tree.nodes.size() && sp + 2 <= stack.size()) {
                stack[sp++] = right;
                stack[sp++] = left;
            }
        }
    }
}

} // namespace

// ---------------------------------------------------------------------------
// IStepModel
// ---------------------------------------------------------------------------

std::size_t ForcedBuildTraverseModel::StepCount(std::uint32_t level) const {
    switch (level) {
        case kLevelWholeView: return kPoseCount * kViewGrid;
        case kLevelSahVsBest: return kPoseCount;
        case kLevelPerBuildLevel: return std::max<std::size_t>(buildLevelCount_, 1);
        default: return std::max<std::size_t>(visits_.size(), 1);
    }
}

std::string_view ForcedBuildTraverseModel::LevelName(std::uint32_t level) const {
    switch (level) {
        case kLevelWholeView: return "whole-view";
        case kLevelSahVsBest: return "sah-vs-best";
        case kLevelPerBuildLevel: return "per-build-level";
        default: return "per-traversal-step";
    }
}

void ForcedBuildTraverseModel::Reset() {
    level_ = kLevelWholeView;
    step_ = 0;
    pose_ = 0;
    revealedRows_ = 1;
    UpdateRevealedSums();
    UpdateBuildLevelState(buildLevelCount_ > 0 ? buildLevelCount_ - 1 : 0);
}

void ForcedBuildTraverseModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    if (level == kLevelWholeView || level == kLevelSahVsBest) {
        pose_ = (level == kLevelWholeView) ? std::min<std::size_t>(k / kViewGrid, kPoseCount - 1)
                                           : std::min<std::size_t>(k, kPoseCount - 1);
        revealedRows_ = (level == kLevelWholeView) ? (k % kViewGrid) + 1 : kViewGrid;
        EnsurePoseSah(pose_);
        if (level == kLevelSahVsBest) EnsurePoseBest(pose_);
        UpdateRevealedSums();
        UpdateBuildLevelState(buildLevelCount_ > 0 ? buildLevelCount_ - 1 : 0);
    } else if (level == kLevelPerBuildLevel) {
        pose_ = 0;
        UpdateBuildLevelState(k);
    } else {
        pose_ = 0;
        // The walk runs on the FINISHED tree, so the build-level state is the
        // whole tree. It used to follow the current visit's depth, so the drawn
        // tree grew and collapsed with the walk and ended near the root (3
        // nodes): the owner saw it "clear and stop" (2026-10-17). The view now
        // draws the walk's path; the visit's own depth is in the narration.
        UpdateBuildLevelState(buildLevelCount_ > 0 ? buildLevelCount_ - 1 : 0);
    }
}

StepInfo ForcedBuildTraverseModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelWholeView) {
        return StepInfo{ "traversal", "ViewpointMetricProfiler: 64 rays of one image row", level };
    }
    if (level == kLevelSahVsBest) {
        return StepInfo{ "forced build",
                         "OptimalSliceEvaluator best plane -> BuildWithSplit vs SAH", level };
    }
    if (level == kLevelPerBuildLevel) {
        return StepInfo{ "forced build",
                         "SplitConstrainedBuilder::BuildWithSplit (one tree level)", level };
    }
    return StepInfo{ "traversal", "spatial::TraverseRay<true> (one visited node)", level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

Box3 ForcedBuildTraverseModel::SplitBox() const noexcept {
    return Box3{ Vec3{ bounds_.min.x, bounds_.min.y, bounds_.min.z },
                 Vec3{ bounds_.max.x, bounds_.max.y, bounds_.max.z } };
}

bool ForcedBuildTraverseModel::SetMesh(nosp::render::MeshData&& mesh,
                                       std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    triangles_ = mesh_.triangles;
    bounds_ = mesh_.bounds;
    arena_.Reserve(static_cast<std::uint32_t>(triangles_.size()));
    if (!BuildEverything()) return false;
    Reset();
    return true;
}

void ForcedBuildTraverseModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

bool ForcedBuildTraverseModel::BuildEverything() {
    if (triangles_.empty()) return false;

    const nosp::spatial::BuildConfig cfg{};
    defaultTree_ = nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(triangles_, cfg, arena_);
    if (defaultTree_.nodes.empty()) return false;

    if (!DeriveSahRootPlane()) {
        // Cannot name SAH's own root partition: keep the default tree as the
        // forced tree so the counters still agree (and the invariant reports the
        // derived-plane failure through `SahRootPlaneNote`).
        forcedTree_ = defaultTree_;
    } else {
        forcedTree_ =
            nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(triangles_, sahRootPlane_, cfg,
                                                                   arena_);
    }
    if (forcedTree_.nodes.empty()) return false;

    // E04's view set: the collector's 5000-pose orbit (auto-fit radius, fovy 45,
    // default relaxation), first 16 poses -- exactly CandidateSweepModel::SetMesh,
    // so pose p here is E04's pose p and the costs are E04's costs.
    nosp::camera::OrbitParams params{};
    params.count = kOrbitPoseCount;
    params.radius = 0.0f;
    params.fovyDeg = 45.0f;
    orbit_ = nosp::camera::OrbitRig::Generate(bounds_, params);
    if (orbit_.size() < kPoseCount) return false;
    poses_.assign(kPoseCount, PoseView{});
    scratchHits_.assign(kViewRays, nosp::spatial::RayHit{});
    scratchIndices_.resize(triangles_.size());

    // Pose 1 (index 0) feeds the walk and the parity check.
    EnsurePoseSah(0);
    camera_ = poses_[0].camera;
    rays_ = poses_[0].rays;
    if (rays_.empty()) return false;

    ComputeNodeDepths();
    ComputeSlotContract();
    BuildWalkthrough();
    ComputeParityAndCosts();
    return true;
}

bool ForcedBuildTraverseModel::DeriveSahRootPlane() {
    sahRootPlaneDerived_ = false;
    sahRootPlaneNote_ = "not derived";
    if (defaultTree_.nodes.empty()) {
        sahRootPlaneNote_ = "default tree is empty";
        return false;
    }
    const BvhNode& root = defaultTree_.nodes[0];
    if (root.count != 0) {
        sahRootPlaneNote_ = "default tree is a single leaf (no root split to force)";
        return false;
    }
    const std::uint32_t leftChild = root.leftOrFirst;
    const std::uint32_t rightChild = leftChild + 1;
    if (rightChild >= defaultTree_.nodes.size()) {
        sahRootPlaneNote_ = "malformed default tree (missing children)";
        return false;
    }
    int axis = static_cast<int>(root.axis & 3u);
    if (axis > 2) axis = 2;

    std::vector<std::uint32_t> leftPrims;
    std::vector<std::uint32_t> rightPrims;
    GatherLeafPrims(defaultTree_, leftChild, leftPrims);
    GatherLeafPrims(defaultTree_, rightChild, rightPrims);
    if (leftPrims.empty() || rightPrims.empty()) {
        sahRootPlaneNote_ = "default root partition has an empty side";
        return false;
    }

    double maxLeft = -std::numeric_limits<double>::infinity();
    for (std::uint32_t p : leftPrims) {
        if (p < triangles_.size()) {
            maxLeft = std::max(maxLeft, double(Component(Centroid(triangles_[p]), axis)));
        }
    }
    double minRight = std::numeric_limits<double>::infinity();
    for (std::uint32_t p : rightPrims) {
        if (p < triangles_.size()) {
            minRight = std::min(minRight, double(Component(Centroid(triangles_[p]), axis)));
        }
    }
    if (!(maxLeft < minRight)) {
        sahRootPlaneNote_ = "SAH child centroid ranges overlap on the root axis";
        return false;
    }

    // A plane strictly between the two centroid extremes reproduces exactly the
    // partition SAH chose (its left child holds every centroid below `d`, its
    // right child every centroid above). The float cast is nudged with
    // nextafterf so the strict inequality survives it.
    float d = static_cast<float>(0.5 * (maxLeft + minRight));
    if (!(double(d) > maxLeft)) d = std::nextafterf(static_cast<float>(maxLeft),
                                                    std::numeric_limits<float>::infinity());
    if (!(double(d) < minRight)) d = std::nextafterf(static_cast<float>(minRight),
                                                     -std::numeric_limits<float>::infinity());

    Vector3 normal{ 0.0f, 0.0f, 0.0f };
    if (axis == 0) normal.x = 1.0f;
    else if (axis == 1) normal.y = 1.0f;
    else normal.z = 1.0f;
    sahRootPlane_ = nosp::spatial::SplitPlane::Oriented(normal, d);
    sahRootPlaneDerived_ = true;
    // Kept short: the narration sink truncates a line above 96 characters and
    // reports Truncated(), so the note must fit one narration line.
    char note[96];
    std::snprintf(note, sizeof(note), "axis %d at d=%.9g", axis, double(d));
    sahRootPlaneNote_ = note;
    return true;
}

void ForcedBuildTraverseModel::ComputeNodeDepths() {
    const std::size_t n = forcedTree_.nodes.size();
    nodeDepths_.assign(n, 0);
    buildLevelCount_ = 1;
    for (std::size_t i = 0; i < n; ++i) {
        const BvhNode& node = forcedTree_.nodes[i];
        if (node.count == 0) {
            const std::uint32_t left = node.leftOrFirst;
            const std::uint32_t right = left + 1;
            if (right < n) {
                // Children always have a larger index than the parent (the
                // emitter pushes both child slots before recursing), so one
                // forward pass suffices.
                nodeDepths_[left] = nodeDepths_[i] + 1;
                nodeDepths_[right] = nodeDepths_[i] + 1;
                buildLevelCount_ = std::max<std::size_t>(
                    buildLevelCount_, static_cast<std::size_t>(nodeDepths_[left]) + 1);
            }
        }
    }
}

void ForcedBuildTraverseModel::ComputeSlotContract() {
    slotContractViolations_ = 0;
    slotContractNodesChecked_ = 0;
    const std::size_t n = forcedTree_.nodes.size();
    for (std::size_t i = 0; i < n; ++i) {
        const BvhNode& node = forcedTree_.nodes[i];
        if (node.count != 0) continue;
        const std::uint32_t left = node.leftOrFirst;
        const std::uint32_t right = left + 1;
        if (right >= n) {
            ++slotContractViolations_;
            continue;
        }
        ++slotContractNodesChecked_;
        const int axis = static_cast<int>(node.axis & 3u);
        const float leftMin = Component(forcedTree_.nodes[left].box.min, axis > 2 ? 2 : axis);
        const float rightMin = Component(forcedTree_.nodes[right].box.min, axis > 2 ? 2 : axis);
        if (!(leftMin <= rightMin)) ++slotContractViolations_;
    }
}

void ForcedBuildTraverseModel::BuildWalkthrough() {
    visits_.clear();
    walkBoxTests_ = 0;
    walkTriTests_ = 0;
    walkHitT_ = -1.0f;
    walkHitPrim_ = 0;
    bruteHitT_ = -1.0f;
    bruteHitPrim_ = 0;
    kernelHit_ = nosp::spatial::RayHit{};

    // The walk ray: the MOST EXPENSIVE ray of pose 1's grid through the SAH
    // tree (first one on a tie) -- the red pixel of level 0's heat map. It used
    // to be the first ray that hit at all, which only grazed an ear.
    std::size_t chosen = 0;
    const PoseView& pose0 = poses_[0];
    float worst = -1.0f;
    for (std::size_t r = 0; r < pose0.sah.size(); ++r) {
        const float c = RayCostOf(pose0.sah[r]);
        if (c > worst) {
            worst = c;
            chosen = r;
        }
    }
    // Brute-force oracle for that ray: every triangle, the kernel's own test.
    float bestT = -1.0f;
    std::uint32_t bestPrim = 0;
    for (std::size_t p = 0; p < triangles_.size(); ++p) {
        const float t = nosp::spatial::detail::TriIntersect(triangles_[p], rays_[chosen]);
        if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
            bestT = t;
            bestPrim = static_cast<std::uint32_t>(p);
        }
    }
    chosenRayIndex_ = chosen;
    chosenRay_ = rays_[chosen];
    bruteHitT_ = bestT;
    bruteHitPrim_ = bestPrim;

    // Production kernel result for the same ray (the reference counters).
    kernelHit_ = nosp::spatial::TraverseRay<true>(forcedTree_, triangles_, chosenRay_, nullptr);

    // Instrumented mirror of `TraverseRay<true>`, one `Visit` per popped node.
    if (forcedTree_.nodes.empty()) return;
    const Vector3 invDir{ 1.0f / chosenRay_.direction.x, 1.0f / chosenRay_.direction.y,
                          1.0f / chosenRay_.direction.z };
    std::array<std::uint32_t, nosp::spatial::kMaxStackDepth> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0;
    float best = -1.0f;
    std::uint32_t bestPrimLocal = 0;

    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const BvhNode& node = forcedTree_.nodes[idx];
        Visit visit{};
        visit.node = idx;
        visit.leaf = (node.count > 0);
        ++walkBoxTests_;

        const float tMax = (best >= 0.0f) ? best : 1e30f;
        const float tnear =
            nosp::spatial::detail::SlabTestInv(node.box, chosenRay_, invDir, tMax);
        visit.tNear = tnear;
        visit.boxPassed = (tnear >= 0.0f);

        if (tnear >= 0.0f) {
            if (node.count > 0) {
                for (std::uint16_t k = 0; k < node.count; ++k) {
                    const std::uint32_t primIdx = node.leftOrFirst + k;
                    if (primIdx >= forcedTree_.primIndices.size()) break;
                    const std::uint32_t prim = forcedTree_.primIndices[primIdx];
                    if (prim >= triangles_.size()) continue;
                    ++walkTriTests_;
                    ++visit.triTests;
                    const float t = nosp::spatial::detail::TriIntersect(triangles_[prim],
                                                                       chosenRay_);
                    if (t >= 0.0f && (best < 0.0f || t < best)) {
                        best = t;
                        bestPrimLocal = prim;
                    }
                }
            } else {
                const std::uint32_t left = node.leftOrFirst;
                const std::uint32_t right = left + 1;
                if (right >= forcedTree_.nodes.size()) {
                    visit.bestTAfter = best;
                    visits_.push_back(visit);
                    continue;
                }
                const int axis = static_cast<int>(node.axis & 3u);
                bool nearIsLeft;
                switch (axis) {
                    case 0: nearIsLeft = chosenRay_.direction.x >= 0.0f; break;
                    case 1: nearIsLeft = chosenRay_.direction.y >= 0.0f; break;
                    default: nearIsLeft = chosenRay_.direction.z >= 0.0f; break;
                }
                visit.nearChild = nearIsLeft ? left : right;
                visit.farChild = nearIsLeft ? right : left;
                if (sp + 2 <= stack.size()) {
                    stack[sp++] = visit.farChild;
                    stack[sp++] = visit.nearChild;
                } else {
                    stack[sp++] = visit.nearChild;
                }
            }
        }
        visit.bestTAfter = best;
        visits_.push_back(visit);
    }

    walkHitT_ = best;
    walkHitPrim_ = bestPrimLocal;
}

void ForcedBuildTraverseModel::ComputeParityAndCosts() {
    // Node-for-node equality of the two trees (the strongest form of "the forced
    // SAH-root partition reproduces the SAH build").
    parityNodesMatched_ = 0;
    parityNodesTotal_ = std::max(defaultTree_.nodes.size(), forcedTree_.nodes.size());
    const std::size_t common = std::min(defaultTree_.nodes.size(), forcedTree_.nodes.size());
    for (std::size_t i = 0; i < common; ++i) {
        const BvhNode& a = defaultTree_.nodes[i];
        const BvhNode& b = forcedTree_.nodes[i];
        if (SameBox(a.box, b.box) && a.leftOrFirst == b.leftOrFirst && a.count == b.count &&
            (a.axis & 3u) == (b.axis & 3u)) {
            ++parityNodesMatched_;
        }
    }

    // Ray-by-ray counters and closest hit: forcing SAH's own root partition must
    // reproduce the SAH cost exactly.
    raysCompared_ = 0;
    raysIdentical_ = 0;
    for (const Ray& ray : rays_) {
        const nosp::spatial::RayHit a =
            nosp::spatial::TraverseRay<true>(defaultTree_, triangles_, ray, nullptr);
        const nosp::spatial::RayHit b =
            nosp::spatial::TraverseRay<true>(forcedTree_, triangles_, ray, nullptr);
        ++raysCompared_;
        const bool sameT = (a.t < 0.0f && b.t < 0.0f) ||
                           (std::fabs(a.t - b.t) <= 1e-6f && (a.t < 0.0f) == (b.t < 0.0f));
        if (a.boxTests == b.boxTests && a.triTests == b.triTests && sameT &&
            (a.t < 0.0f || a.prim == b.prim)) {
            ++raysIdentical_;
        }
    }
}

void ForcedBuildTraverseModel::EnsurePoseSah(std::size_t pose) {
    if (pose >= poses_.size() || poses_[pose].sahReady) return;
    PoseView& v = poses_[pose];
    v.camera = orbit_[pose].camera;
    camera::ViewpointMetricProfiler::GenerateRayGrid(v.camera, kViewGrid, 1.0f, v.rays, 0);
    v.sah.assign(v.rays.size(), RayCost{});
    v.sahBox = 0;
    v.sahTri = 0;
    v.sahMaxRayCost = 0.0f;
    for (std::size_t r = 0; r < v.rays.size(); ++r) {
        const nosp::spatial::RayHit hit =
            nosp::spatial::TraverseRay<true>(defaultTree_, triangles_, v.rays[r], nullptr);
        v.sah[r] = RayCost{ hit.boxTests, hit.triTests, hit.t };
        v.sahBox += hit.boxTests;
        v.sahTri += hit.triTests;
        v.sahMaxRayCost = std::max(v.sahMaxRayCost, RayCostOf(v.sah[r]));
    }
    v.sahCost = Cost(v.sahBox, v.sahTri);
    // The scorer's own number, computed independently (it builds its own SAH
    // tree and traces with the profiler): level 0's check compares the two.
    if (scratchHits_.size() < v.rays.size()) scratchHits_.assign(v.rays.size(), {});
    v.scorerSahCost = nosp::spatial::OptimalSliceEvaluator::ScoreDefaultSah(
        triangles_, v.rays, std::span<nosp::spatial::RayHit>(scratchHits_.data(), v.rays.size()),
        arena_, ScorerConfig());
    v.sahReady = true;
}

void ForcedBuildTraverseModel::EnsurePoseBest(std::size_t pose) {
    if (pose >= poses_.size() || poses_[pose].bestReady) return;
    EnsurePoseSah(pose);
    PoseView& v = poses_[pose];
    const nosp::spatial::EvaluatorConfig config = ScorerConfig();

    // E04's full scoring pass for this pose (same call, same configuration).
    const nosp::spatial::EvaluationResult eval =
        nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            triangles_, v.camera, bounds_, v.rays,
            std::span<nosp::spatial::RayHit>(scratchHits_.data(), v.rays.size()),
            scratchIndices_, arena_, config);
    v.scorerSahAgain = eval.sahCost;

    // E04's winner: the first strict minimum over axis (153) then view-depth (19).
    const std::size_t axisCount = 3u * (kGridSteps + 1u);
    float best = std::numeric_limits<float>::infinity();
    std::size_t bestIndex = 0;
    for (std::size_t c = 0; c < kCandidates; ++c) {
        const float cost = (c < axisCount)
                               ? (c < eval.costVector.size() ? eval.costVector[c]
                                                             : std::numeric_limits<float>::infinity())
                               : ((c - axisCount) < eval.viewDepthCostVector.size()
                                      ? eval.viewDepthCostVector[c - axisCount]
                                      : std::numeric_limits<float>::infinity());
        if (cost < best) {
            best = cost;
            bestIndex = c;
        }
    }
    v.bestIndex = bestIndex;
    v.scorerBestCost = best;

    // The winning plane, generated by the registry's default families (bit-
    // identical to what the scorer scored, see E04's registry check).
    const nosp::spatial::SplitFamilyRegistry registry =
        nosp::spatial::SplitFamilyRegistry::CreateDefault(kGridSteps, kDepthSteps);
    const nosp::spatial::FamilyContext ctx{ v.camera, bounds_,
                                            std::span<const Triangle>(triangles_), nullptr,
                                            config.minTriangleRatio };
    std::vector<nosp::spatial::FamilyCandidate> candidates;
    std::size_t base = 0;
    for (const auto& family : registry.Families()) {
        const std::size_t n = family->CandidateCount();
        if (bestIndex < base + n) {
            candidates.assign(n, nosp::spatial::FamilyCandidate{});
            family->Generate(ctx, candidates);
            const nosp::spatial::FamilyCandidate& c = candidates[bestIndex - base];
            v.bestPlane = c.plane;
            v.bestAxis = (family->Id() == nosp::spatial::kFamilyIdAxis)
                             ? static_cast<int>(c.params[0])
                             : -1;
            v.bestT = c.params[(family->Id() == nosp::spatial::kFamilyIdAxis) ? 1 : 0];
            break;
        }
        base += n;
    }

    // The best-plane tree, built exactly as the scorer builds a candidate's
    // tree, and the same 4096 rays through it.
    const FlatBVH bestTree = nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(
        triangles_, v.bestPlane, config.buildConfig, arena_);
    v.best.assign(v.rays.size(), RayCost{});
    v.bestBox = 0;
    v.bestTri = 0;
    v.raysCheaper = 0;
    v.raysCostlier = 0;
    v.maxAbsDelta = 0.0f;
    for (std::size_t r = 0; r < v.rays.size(); ++r) {
        const nosp::spatial::RayHit hit =
            nosp::spatial::TraverseRay<true>(bestTree, triangles_, v.rays[r], nullptr);
        v.best[r] = RayCost{ hit.boxTests, hit.triTests, hit.t };
        v.bestBox += hit.boxTests;
        v.bestTri += hit.triTests;
        const float delta = RayCostOf(v.best[r]) - RayCostOf(v.sah[r]);
        if (delta < 0.0f) ++v.raysCheaper;
        if (delta > 0.0f) ++v.raysCostlier;
        v.maxAbsDelta = std::max(v.maxAbsDelta, std::fabs(delta));
    }
    v.bestCost = Cost(v.bestBox, v.bestTri);
    v.bestReady = true;
}

void ForcedBuildTraverseModel::UpdateRevealedSums() {
    revealedBox_ = 0;
    revealedTri_ = 0;
    revealedHits_ = 0;
    const PoseView& v = poses_[pose_];
    if (!v.sahReady) return;
    const std::size_t rays = std::min(revealedRows_ * kViewGrid, v.sah.size());
    for (std::size_t r = 0; r < rays; ++r) {
        revealedBox_ += v.sah[r].box;
        revealedTri_ += v.sah[r].tri;
        if (v.sah[r].t >= 0.0f) ++revealedHits_;
    }
}

void ForcedBuildTraverseModel::UpdateBuildLevelState(std::size_t level) {
    currentDepth_ = level;
    revealedNodes_ = 0;
    cumulativeArea_ = 0.0f;
    cumulativeSahCost_ = 0.0f;
    const float ct = 1.0f;
    const float ci = 1.2f;
    for (std::size_t i = 0; i < forcedTree_.nodes.size(); ++i) {
        const std::uint32_t depth = (i < nodeDepths_.size()) ? nodeDepths_[i] : 0u;
        if (static_cast<std::size_t>(depth) > level) continue;
        ++revealedNodes_;
        const BvhNode& node = forcedTree_.nodes[i];
        cumulativeArea_ += nosp::spatial::MeshSplitter::SurfaceArea(node.box);
        if (node.count == 0) {
            cumulativeSahCost_ += ct;
        } else {
            cumulativeSahCost_ += ci * static_cast<float>(node.count);
        }
    }
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void ForcedBuildTraverseModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    if (level_ == kLevelWholeView || level_ == kLevelSahVsBest) {
        const PoseView& v = poses_[pose_];
        out.FieldF("pose", "%zu / %zu (E04's poses)", pose_ + 1, kPoseCount);
        out.FieldF("rays", "%u x %u = %zu (E04's grid)", kViewGrid, kViewGrid, v.rays.size());
        out.FieldF("cost of a ray", "box tests x %.1f + triangle tests x %.1f",
                   static_cast<double>(kCt), static_cast<double>(kCi));
        if (level_ == kLevelWholeView) {
            out.FieldF("rows revealed", "%zu / %u", revealedRows_, kViewGrid);
            out.FieldF("hits so far", "%zu of %zu rays", revealedHits_,
                       revealedRows_ * std::size_t{ kViewGrid });
            out.FieldF("SAH so far", "box %llu + tri %llu -> %.1f",
                       static_cast<unsigned long long>(revealedBox_),
                       static_cast<unsigned long long>(revealedTri_),
                       static_cast<double>(Cost(revealedBox_, revealedTri_)));
            out.FieldF("whole view (SAH)", "%.1f (scorer %.1f)", static_cast<double>(v.sahCost),
                       static_cast<double>(v.scorerSahCost));
        } else {
            const double pct = (v.sahCost > 0.0f)
                                   ? (double(v.sahCost) - double(v.bestCost)) / double(v.sahCost) * 100.0
                                   : 0.0;
            if (v.bestAxis >= 0) {
                out.FieldF("best plane", "#%zu axis %c t=%.2f", v.bestIndex + 1,
                           "XYZ"[v.bestAxis % 3], static_cast<double>(v.bestT));
            } else {
                out.FieldF("best plane", "#%zu view-depth t=%.3f", v.bestIndex + 1,
                           static_cast<double>(v.bestT));
            }
            out.FieldF("SAH cost", "%.1f", static_cast<double>(v.sahCost));
            out.FieldF("best-plane cost", "%.1f (scorer %.1f)", static_cast<double>(v.bestCost),
                       static_cast<double>(v.scorerBestCost));
            out.FieldF("saving", "%.2f%% of SAH", pct);
            out.FieldF("rays cheaper / costlier", "%zu / %zu of %zu", v.raysCheaper,
                       v.raysCostlier, v.rays.size());
        }
        return;
    }
    out.FieldF("forced nodes", "%zu", forcedTree_.nodes.size());
    out.FieldF("sah nodes", "%zu", defaultTree_.nodes.size());
    out.Field("sah root plane", sahRootPlaneNote_);
    out.FieldF("parity (nodes)", "%zu / %zu", parityNodesMatched_, parityNodesTotal_);
    out.FieldF("parity (rays)", "%zu / %zu identical counters", raysIdentical_, raysCompared_);
    out.FieldF("slot contract", "%zu violations over %zu internal nodes",
               slotContractViolations_, slotContractNodesChecked_);
    out.FieldF("walk ray", "#%zu of %zu (pose 1's most expensive)", chosenRayIndex_ + 1,
               rays_.size());
    out.FieldF("walk visits", "%zu", visits_.size());
    out.FieldF("walk box / tri tests", "%u / %u", walkBoxTests_, walkTriTests_);
    out.FieldF("kernel box / tri tests", "%u / %u", kernelHit_.boxTests, kernelHit_.triTests);
    out.FieldF("walk hit t / prim", "%s / %u",
               (walkHitT_ < 0.0f) ? "miss" : "hit", walkHitPrim_);
    out.FieldF("brute-force hit t / prim", "%s / %u",
               (bruteHitT_ < 0.0f) ? "miss" : "hit", bruteHitPrim_);
    // The revealed depth, 1-based like the status panel. It printed `step_`,
    // which on the traversal level is the walk step, not a build level (found
    // 2026-10-17: narration "15 / 15" while the panel said "7 / 15").
    out.FieldF("build level", "%zu / %zu", currentDepth_ + 1, buildLevelCount_);
    out.FieldF("revealed nodes", "%zu", revealedNodes_);
    out.FieldF("cumulative node area", "%.6f", static_cast<double>(cumulativeArea_));
    out.FieldF("cumulative sah cost", "%.3f", static_cast<double>(cumulativeSahCost_));
    out.FieldF("mesh triangles", "%zu", triangles_.size());
    if (!visits_.empty()) {
        const std::size_t visit = std::min(step_, visits_.size() - 1);
        const Visit& v = visits_[visit];
        out.FieldF("current node", "#%u depth %u %s", v.node,
                   (v.node < nodeDepths_.size()) ? nodeDepths_[v.node] : 0u,
                   v.leaf ? "leaf" : "internal");
        if (!v.leaf) {
            out.FieldF("near / far slot", "%u / %u", v.nearChild, v.farChild);
        }
        out.FieldF("box test", "%s (tnear %.6f)", v.boxPassed ? "pass" : "pruned",
                   static_cast<double>(v.tNear));
    }
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void ForcedBuildTraverseModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("forced SAH-root reproduces SAH cost",
            [this]() -> CheckResult {
                char detail[192];
                if (!sahRootPlaneDerived_) {
                    std::snprintf(detail, sizeof(detail), "root plane not derived: %s",
                                  sahRootPlaneNote_.c_str());
                    return CheckResult::Fail(detail);
                }
                if (raysIdentical_ != raysCompared_ || parityNodesMatched_ != parityNodesTotal_) {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu/%zu rays identical, %zu/%zu nodes identical",
                                  raysIdentical_, raysCompared_, parityNodesMatched_,
                                  parityNodesTotal_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "%zu/%zu rays identical counters, %zu/%zu nodes",
                              raysIdentical_, raysCompared_, parityNodesMatched_, parityNodesTotal_);
                return CheckResult::Pass(detail);
            });

    reg.Add("near child is the lower side on the node axis",
            [this]() -> CheckResult {
                char detail[192];
                if (slotContractViolations_ != 0) {
                    std::snprintf(detail, sizeof(detail), "%zu violations over %zu internal nodes",
                                  slotContractViolations_, slotContractNodesChecked_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "0 violations over %zu internal nodes",
                              slotContractNodesChecked_);
                return CheckResult::Pass(detail);
            });

    reg.Add("closest hit equals brute force",
            [this]() -> CheckResult {
                const bool walkMiss = (walkHitT_ < 0.0f);
                const bool bruteMiss = (bruteHitT_ < 0.0f);
                char detail[192];
                if (walkMiss != bruteMiss) {
                    std::snprintf(detail, sizeof(detail), "walk t=%.6f, brute force t=%.6f",
                                  static_cast<double>(walkHitT_),
                                  static_cast<double>(bruteHitT_));
                    return CheckResult::Fail(detail);
                }
                if (!walkMiss &&
                    (std::fabs(walkHitT_ - bruteHitT_) > 1e-5f ||
                     walkHitPrim_ != bruteHitPrim_)) {
                    std::snprintf(detail, sizeof(detail),
                                  "walk prim %u t=%.6f vs brute prim %u t=%.6f", walkHitPrim_,
                                  static_cast<double>(walkHitT_), bruteHitPrim_,
                                  static_cast<double>(bruteHitT_));
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "walk and brute force agree (prim %u, t=%.6f)",
                              bruteHitPrim_, static_cast<double>(bruteHitT_));
                return CheckResult::Pass(detail);
            });

    reg.Add("counters match the production kernel",
            [this]() -> CheckResult {
                char detail[192];
                if (walkBoxTests_ != kernelHit_.boxTests || walkTriTests_ != kernelHit_.triTests) {
                    std::snprintf(detail, sizeof(detail),
                                  "walk %u/%u vs kernel %u/%u box/tri tests", walkBoxTests_,
                                  walkTriTests_, kernelHit_.boxTests, kernelHit_.triTests);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "%zu visits, %u box + %u tri tests match kernel",
                              visits_.size(), walkBoxTests_, walkTriTests_);
                return CheckResult::Pass(detail);
            });

    // The per-ray costs on screen add up to the scorer's number for the view --
    // the link between one ray's walk and the cost E04 ranks planes by.
    reg.Add("view cost == scorer",
            [this]() -> CheckResult {
                char detail[192];
                if (level_ != kLevelWholeView && level_ != kLevelSahVsBest) {
                    std::snprintf(detail, sizeof(detail), "checked on levels 1-2 only");
                    return CheckResult::NotApplicable(detail);
                }
                const PoseView& v = poses_[pose_];
                if (!v.sahReady || !SameBits(v.sahCost, v.scorerSahCost)) {
                    std::snprintf(detail, sizeof(detail),
                                  "pose %zu: sum of %zu rays %.3f != scorer %.3f", pose_ + 1,
                                  v.rays.size(), static_cast<double>(v.sahCost),
                                  static_cast<double>(v.scorerSahCost));
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail),
                              "pose %zu: %zu rays sum to %.1f, bit-equal to the scorer", pose_ + 1,
                              v.rays.size(), static_cast<double>(v.sahCost));
                return CheckResult::Pass(detail);
            });

    reg.Add("best plane == E04 winner, rays sum to its cost",
            [this]() -> CheckResult {
                char detail[192];
                if (level_ != kLevelSahVsBest) {
                    std::snprintf(detail, sizeof(detail), "checked on level 2 only");
                    return CheckResult::NotApplicable(detail);
                }
                const PoseView& v = poses_[pose_];
                if (!v.bestReady || !SameBits(v.bestCost, v.scorerBestCost) ||
                    !SameBits(v.scorerSahAgain, v.scorerSahCost)) {
                    std::snprintf(detail, sizeof(detail),
                                  "pose %zu: best #%zu rays sum %.3f vs scorer %.3f", pose_ + 1,
                                  v.bestIndex + 1, static_cast<double>(v.bestCost),
                                  static_cast<double>(v.scorerBestCost));
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail),
                              "pose %zu: #%zu, %zu rays sum to %.1f == scorer", pose_ + 1,
                              v.bestIndex + 1, v.rays.size(), static_cast<double>(v.bestCost));
                return CheckResult::Pass(detail);
            });
}

// ---------------------------------------------------------------------------
// Snapshot JSON
// ---------------------------------------------------------------------------

void ForcedBuildTraverseModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"forced_nodes\": " << forcedTree_.nodes.size() << ", ";
    os << "\"sah_nodes\": " << defaultTree_.nodes.size() << ", ";
    os << "\"sah_root_plane_derived\": " << (sahRootPlaneDerived_ ? "true" : "false") << ", ";
    os << "\"sah_root_axis\": "
       << static_cast<int>(sahRootPlane_.normal.x != 0.0f
                               ? 0
                               : (sahRootPlane_.normal.y != 0.0f ? 1 : 2))
       << ", ";
    os << "\"sah_root_d\": " << FormatFloat(sahRootPlane_.d) << ", ";
    os << "\"parity_nodes_matched\": " << parityNodesMatched_ << ", ";
    os << "\"parity_nodes_total\": " << parityNodesTotal_ << ", ";
    os << "\"rays_identical\": " << raysIdentical_ << ", ";
    os << "\"rays_compared\": " << raysCompared_ << ", ";
    os << "\"slot_contract_violations\": " << slotContractViolations_ << ", ";
    os << "\"slot_contract_nodes\": " << slotContractNodesChecked_ << ", ";
    os << "\"chosen_ray\": " << chosenRayIndex_ << ", ";
    os << "\"visits\": " << visits_.size() << ", ";
    os << "\"walk_box_tests\": " << walkBoxTests_ << ", ";
    os << "\"walk_tri_tests\": " << walkTriTests_ << ", ";
    os << "\"kernel_box_tests\": " << kernelHit_.boxTests << ", ";
    os << "\"kernel_tri_tests\": " << kernelHit_.triTests << ", ";
    os << "\"walk_hit_t\": " << FormatFloat(walkHitT_) << ", ";
    os << "\"walk_hit_prim\": " << walkHitPrim_ << ", ";
    os << "\"brute_hit_t\": " << FormatFloat(bruteHitT_) << ", ";
    os << "\"brute_hit_prim\": " << bruteHitPrim_ << ", ";
    os << "\"pose\": " << pose_ << ", ";
    os << "\"revealed_rows\": " << revealedRows_ << ", ";
    os << "\"view_sah_cost\": " << FormatFloat(poses_[pose_].sahCost) << ", ";
    os << "\"view_scorer_sah_cost\": " << FormatFloat(poses_[pose_].scorerSahCost) << ", ";
    os << "\"view_best_ready\": " << (poses_[pose_].bestReady ? "true" : "false") << ", ";
    os << "\"view_best_index\": " << poses_[pose_].bestIndex << ", ";
    os << "\"view_best_cost\": " << FormatFloat(poses_[pose_].bestCost) << ", ";
    os << "\"build_level_count\": " << buildLevelCount_ << ", ";
    os << "\"revealed_nodes\": " << revealedNodes_;
    os << "}";
}

} // namespace nosp::render::example
