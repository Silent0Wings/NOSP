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
    if (level == kLevelPerBuildLevel) return std::max<std::size_t>(buildLevelCount_, 1);
    return std::max<std::size_t>(visits_.size(), 1);
}

std::string_view ForcedBuildTraverseModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerBuildLevel) ? std::string_view("per-build-level")
                                          : std::string_view("per-traversal-step");
}

void ForcedBuildTraverseModel::Reset() {
    level_ = kLevelPerTraversalStep;
    step_ = 0;
    UpdateBuildLevelState(0);
}

void ForcedBuildTraverseModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    if (level == kLevelPerBuildLevel) {
        UpdateBuildLevelState(k);
    } else {
        // A traversal step reveals the whole tree (the build is already done);
        // the "build level" state tracks the CURRENT VISIT's depth so the two
        // levels stay visually consistent.
        const std::size_t visit = std::min(k, visits_.empty() ? 0 : visits_.size() - 1);
        const std::uint32_t node = visits_.empty() ? 0u : visits_[visit].node;
        const std::uint32_t depth =
            (node < nodeDepths_.size()) ? nodeDepths_[node] : 0u;
        UpdateBuildLevelState(static_cast<std::size_t>(depth));
    }
}

StepInfo ForcedBuildTraverseModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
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

    // Deterministic camera framing the mesh; the collector's convention is not
    // needed here, only a repeatable ray set over the real geometry.
    const Vector3 center{ (bounds_.min.x + bounds_.max.x) * 0.5f,
                          (bounds_.min.y + bounds_.max.y) * 0.5f,
                          (bounds_.min.z + bounds_.max.z) * 0.5f };
    const double dx = double(bounds_.max.x) - bounds_.min.x;
    const double dy = double(bounds_.max.y) - bounds_.min.y;
    const double dz = double(bounds_.max.z) - bounds_.min.z;
    const double diag = std::sqrt(dx * dx + dy * dy + dz * dz);
    const float radius = float(0.5 * diag);
    const nosp::render::example::Vec3 unit = nosp::render::example::Normalize(
        nosp::render::example::Vec3{ 1.0f, 0.7f, 1.0f });
    const Vector3 direction{ unit.x, unit.y, unit.z };
    const float distance = (radius > 0.0f ? radius : 1.0f) * 2.6f;

    camera_ = Camera3D{};
    camera_.position = Vector3{ center.x + direction.x * distance,
                                center.y + direction.y * distance,
                                center.z + direction.z * distance };
    camera_.target = center;
    camera_.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera_.fovy = 45.0f;
    camera_.projection = CAMERA_PERSPECTIVE;

    camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kRayGrid, 1.0f, rays_, 0);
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

    // The chosen ray: the first grid ray with a brute-force hit, so the
    // walkthrough shows a real pruning sequence instead of a miss.
    std::size_t chosen = 0;
    float bestT = -1.0f;
    std::uint32_t bestPrim = 0;
    bool found = false;
    for (std::size_t r = 0; r < rays_.size() && !found; ++r) {
        for (std::size_t p = 0; p < triangles_.size(); ++p) {
            const float t = nosp::spatial::detail::TriIntersect(triangles_[p], rays_[r]);
            if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                bestT = t;
                bestPrim = static_cast<std::uint32_t>(p);
            }
        }
        if (bestT >= 0.0f) {
            chosen = r;
            found = true;
        }
    }
    if (!found) {
        // No grid ray hits: fall back to ray 0 and an honest "both miss" oracle.
        chosen = 0;
        bestT = -1.0f;
        bestPrim = 0;
        for (std::size_t p = 0; p < triangles_.size(); ++p) {
            const float t = nosp::spatial::detail::TriIntersect(triangles_[p], rays_[chosen]);
            if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                bestT = t;
                bestPrim = static_cast<std::uint32_t>(p);
            }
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
    out.FieldF("forced nodes", "%zu", forcedTree_.nodes.size());
    out.FieldF("sah nodes", "%zu", defaultTree_.nodes.size());
    out.Field("sah root plane", sahRootPlaneNote_);
    out.FieldF("parity (nodes)", "%zu / %zu", parityNodesMatched_, parityNodesTotal_);
    out.FieldF("parity (rays)", "%zu / %zu identical counters", raysIdentical_, raysCompared_);
    out.FieldF("slot contract", "%zu violations over %zu internal nodes",
               slotContractViolations_, slotContractNodesChecked_);
    out.FieldF("choosing ray", "#%zu of %zu", chosenRayIndex_, rays_.size());
    out.FieldF("walk visits", "%zu", visits_.size());
    out.FieldF("walk box / tri tests", "%u / %u", walkBoxTests_, walkTriTests_);
    out.FieldF("kernel box / tri tests", "%u / %u", kernelHit_.boxTests, kernelHit_.triTests);
    out.FieldF("walk hit t / prim", "%s / %u",
               (walkHitT_ < 0.0f) ? "miss" : "hit", walkHitPrim_);
    out.FieldF("brute-force hit t / prim", "%s / %u",
               (bruteHitT_ < 0.0f) ? "miss" : "hit", bruteHitPrim_);
    out.FieldF("build level", "%zu / %zu", step_, buildLevelCount_);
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
    os << "\"build_level_count\": " << buildLevelCount_ << ", ";
    os << "\"revealed_nodes\": " << revealedNodes_;
    os << "}";
}

} // namespace nosp::render::example
