// SplitGalleryModel -- see include/nosp/render/example/models/SplitGalleryModel.hpp.
//
// REAL CODE PATH: every cost this model shows or checks comes from
// `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`, the exact entry point
// `BatchDataCollector::Collect` calls for each orbit pose. The model never scores
// a plane itself: it reads the evaluator's `costVector` (153 axis-aligned
// candidates) and `viewDepthCostVector` (19 view-depth candidates), and asks the
// production degenerate-split guard (`MeshSplitter::ClassifyTriangles` +
// `MeshSplitter::ValidateSplit`) whether a candidate was rejected.
//
// FAMILY GALLERY: one tile per registry family for pose 0, each the registry's
// own result (EvaluateFamilies on the same rays); a family with no valid
// candidate is a tile marked unavailable, never a substitute.

#include "nosp/render/example/models/SplitGalleryModel.hpp"

#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include <algorithm>
#include <cstring>
#include <array>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <numeric>
#include <ostream>
#include <string_view>

namespace nosp::render::example {
namespace {

using nosp::spatial::MeshSplitter;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitReject;
using nosp::spatial::Triangle;
using nosp::spatial::ViewDepthBand;
using nosp::spatial::ViewDepthInterval;

void WriteJsonFloat(std::ostream& os, float value) {
    if (!std::isfinite(value)) {
        os << "null";
        return;
    }
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    os << buffer;
}

std::string FormatFloat(float value) {
    if (!std::isfinite(value)) return "inf";
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.6g", static_cast<double>(value));
    return buffer;
}

const char* AxisName(int axis) {
    switch (axis) {
        case 0: return "X";
        case 1: return "Y";
        case 2: return "Z";
        default: return "view-depth";
    }
}

} // namespace

// ---------------------------------------------------------------------------
// IStepModel -- levels and navigation
// ---------------------------------------------------------------------------

std::size_t SplitGalleryModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerPose) return poseCount_;
    if (level == kLevelPerFamily) return kSplitFamilyCount; // one step per registry family
    return 0;
}

std::string_view SplitGalleryModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerFamily) ? std::string_view("per-family")
                                      : std::string_view("per-pose");
}

void SplitGalleryModel::Reset() {
    level_ = kLevelPerPose;
    step_ = 0;
    pose_ = 0;
    bestIndex_ = kNoCandidate;
    scrubIndex_ = 0;
    cachedPose_ = kNoCandidate;
    camera_ = Camera3D{};
    eval_ = nosp::spatial::EvaluationResult{};
    guardRejected_.clear();
    depthRejected_.clear();
    depthT_.clear();
    ranking_.clear();
    depthFamilyRan_ = false;
    tiles_.clear();
    tileRanking_.clear();
    tilesPose_ = kNoCandidate;
    focusTile_ = kSplitFamilyCount;
    depthInterval_ = ViewDepthInterval{};
    sahCost_ = 0.0f;
    headroomPct_ = 0.0f;
    validCount_ = 0;
    rejectedCount_ = 0;
}

void SplitGalleryModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;

    // Level 1 is the gallery itself, anchored to the first pose, so both levels
    // agree on the pose the gallery shows.
    const std::size_t pose =
        (level == kLevelPerFamily) ? 0 : std::min(k, poseCount_ == 0 ? 0 : poseCount_ - 1);
    pose_ = pose;

    EnsurePoseEvaluated(pose);
    BuildRanking();
    if (level == kLevelPerFamily) {
        EnsureTilesEvaluated();
        focusTile_ = std::min(k, tiles_.empty() ? std::size_t{ 0 } : tiles_.size() - 1);
    } else {
        focusTile_ = kSplitFamilyCount;
    }

    // The scrubber starts on the pose's real best candidate, so the snapshot of a
    // step is fully determined by the step.
    scrubIndex_ = BestValid() ? bestIndex_ : 0;
}

std::int64_t SplitGalleryModel::CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept {
    // The underlying object both levels agree on is the POSE.
    if (level == kLevelPerPose) return static_cast<std::int64_t>(k);
    return 0;
}

StepInfo SplitGalleryModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerFamily) {
        return StepInfo{ "split families",
                         "OptimalSliceEvaluator::EvaluateFamilies (registry, one tile per family)",
                         level };
    }
    return StepInfo{ "split families",
                     "OptimalSliceEvaluator::EvaluateViewpointWithCachedRays (one pose)",
                     level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool SplitGalleryModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    triangles_ = mesh_.triangles;
    bounds_ = mesh_.bounds;

    // The orbit the canonical dataset was collected on, byte-identical to the
    // collector's parameters (5000 poses, auto-fit radius, fovy 45, the default
    // 50-step annealed relaxation with seed 1337).
    camera::OrbitParams params{};
    params.count = kOrbitPoseCount;
    params.radius = 0.0f;
    params.fovyDeg = 45.0f;
    orbit_ = camera::OrbitRig::Generate(bounds_, params);
    if (orbit_.empty()) return false;

    scratchIndices_.resize(triangles_.size());
    rays_.clear();
    hits_.clear();
    arena_.Reserve(static_cast<std::uint32_t>(triangles_.size()));

    poseCount_ = std::min<std::size_t>(kPoseCount, orbit_.size());
    Reset();
    return true;
}

void SplitGalleryModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

// ---------------------------------------------------------------------------
// Per-pose evaluation -- the real scorer, called once per pose
// ---------------------------------------------------------------------------

void SplitGalleryModel::EnsurePoseEvaluated(std::size_t pose) {
    if (cachedPose_ == pose) return;
    cachedPose_ = pose;

    const camera::OrbitPose& orbitPose = orbit_[pose];
    camera_ = orbitPose.camera;

    camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kRayGrid, 1.0f, rays_, 0);
    hits_.assign(rays_.size(), nosp::spatial::RayHit{});
    if (scratchIndices_.size() != triangles_.size()) scratchIndices_.resize(triangles_.size());

    nosp::spatial::EvaluatorConfig config{};
    config.stepCount = kGridSteps;
    config.rayGridResolution = kRayGrid;
    config.aspectRatio = 1.0f;

    eval_ = nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        triangles_, camera_, bounds_, rays_, hits_, scratchIndices_, arena_, config);

    sahCost_ = eval_.sahCost;
    headroomPct_ = eval_.headroomPct;
    ComputeGuardVerdicts();
}

void SplitGalleryModel::EnsureTilesEvaluated() {
    if (tilesPose_ == pose_ && tiles_.size() == kSplitFamilyCount) return;
    tilesPose_ = pose_;
    nosp::spatial::SplitFamilyRegistry registry;
    for (std::uint16_t id = 0; id < kSplitFamilyCount; ++id) {
        (void)registry.Register(nosp::spatial::MakeSplitFamilyById(id));
    }
    nosp::spatial::EvaluatorConfig config{};
    config.stepCount = kGridSteps;
    config.rayGridResolution = kRayGrid;
    config.aspectRatio = 1.0f;
    hits_.assign(rays_.size(), nosp::spatial::RayHit{});
    const std::vector<nosp::spatial::FamilyResult> results = nosp::spatial::OptimalSliceEvaluator::EvaluateFamilies(
        triangles_, camera_, bounds_, rays_, hits_, scratchIndices_, arena_, config, registry, sahCost_);
    const nosp::spatial::PcaFrame pca = nosp::spatial::ComputePcaFrame(triangles_);
    const nosp::spatial::FamilyContext ctx{ camera_, bounds_, triangles_, &pca, config.minTriangleRatio };
    tiles_.clear();
    for (const nosp::spatial::FamilyResult& r : results) {
        FamilyTile t;
        t.familyId = r.familyId;
        t.name = r.familyName;
        t.valid = r.valid;
        t.cost = r.valid ? r.bestCost : std::numeric_limits<float>::infinity();
        t.bestIndex = r.bestIndex;
        t.params = r.bestParams;
        t.candidates = static_cast<std::uint32_t>(r.costs.size());
        t.degenerate = r.degenerateCount;
        if (r.valid) {
            const nosp::spatial::ISplitFamily* fam = registry.FindById(r.familyId);
            t.planeOk = fam != nullptr &&
                        fam->PlaneFromParams(ctx, std::span<const float, 4>(t.params.data(), 4), t.plane);
        }
        tiles_.push_back(std::move(t));
    }
    tileRanking_.resize(tiles_.size());
    std::iota(tileRanking_.begin(), tileRanking_.end(), std::size_t{ 0 });
    std::stable_sort(tileRanking_.begin(), tileRanking_.end(), [this](std::size_t a, std::size_t b) {
        if (tiles_[a].valid != tiles_[b].valid) return tiles_[a].valid;
        if (!tiles_[a].valid) return a < b;
        return tiles_[a].cost < tiles_[b].cost;
    });
}

Plane3 SplitGalleryModel::FocusTilePlane3() const noexcept {
    if (!FocusTileHasPlane()) return Plane3{};
    const SplitPlane& p = tiles_[focusTile_].plane;
    return Plane3{ Vec3{ p.normal.x, p.normal.y, p.normal.z }, p.d };
}

void SplitGalleryModel::ComputeGuardVerdicts() {
    guardRejected_.assign(kAxisCandidates, 0);
    validCount_ = 0;
    rejectedCount_ = 0;

    for (std::size_t c = 0; c < kAxisCandidates; ++c) {
        std::iota(scratchIndices_.begin(), scratchIndices_.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(CandidatePlane(c), triangles_, scratchIndices_, leftCount);
        const std::uint32_t rightCount =
            static_cast<std::uint32_t>(triangles_.size()) - leftCount;
        const SplitReject reject = MeshSplitter::ValidateSplit(
            leftCount, rightCount, MeshSplitter::kDefaultMinTriangleRatio);
        const bool rejected = (reject != SplitReject::None);
        guardRejected_[c] = rejected ? 1u : 0u;
        if (rejected) {
            ++rejectedCount_;
        } else {
            ++validCount_;
        }
    }

    depthRejected_.assign(kDepthCandidates, 1);
    depthT_.assign(kDepthCandidates, 0.0f);
    depthFamilyRan_ = false;
    depthInterval_ = nosp::spatial::ComputeViewDepthInterval(camera_, bounds_);
    if (!depthInterval_.degenerate) {
        const ViewDepthBand band = nosp::spatial::ComputeViewDepthBand(
            depthInterval_, triangles_, MeshSplitter::kDefaultMinTriangleRatio);
        if (!band.degenerate) {
            std::array<float, kDepthCandidates> sweep{};
            const std::uint32_t written = nosp::spatial::BuildViewDepthSweep(
                std::span<float>(sweep.data(), sweep.size()),
                static_cast<std::uint32_t>(kDepthCandidates), band);
            depthFamilyRan_ = true;
            for (std::size_t d = 0; d < kDepthCandidates; ++d) {
                const float t = (d < written) ? nosp::spatial::ClampViewDepthT(sweep[d])
                                              : nosp::spatial::kMinViewDepthT;
                depthT_[d] = t;
                std::iota(scratchIndices_.begin(), scratchIndices_.end(), 0u);
                std::uint32_t leftCount = 0;
                MeshSplitter::ClassifyTriangles(
                    nosp::spatial::BuildViewDepthSplit(depthInterval_, t), triangles_,
                    scratchIndices_, leftCount);
                const std::uint32_t rightCount =
                    static_cast<std::uint32_t>(triangles_.size()) - leftCount;
                const SplitReject reject = MeshSplitter::ValidateSplit(
                    leftCount, rightCount, MeshSplitter::kDefaultMinTriangleRatio);
                const bool rejected = (reject != SplitReject::None);
                depthRejected_[d] = rejected ? 1u : 0u;
                if (rejected) {
                    ++rejectedCount_;
                } else {
                    ++validCount_;
                }
            }
        }
    }
}

void SplitGalleryModel::BuildRanking() {
    ranking_.resize(kCandidatesPerPose);
    std::iota(ranking_.begin(), ranking_.end(), std::size_t{ 0 });

    // Ascending by finite cost first (ties keep the lower candidate index), then
    // the rejected (+infinity) candidates in index order. Sorting the ranking
    // once per applied step -- never per frame -- keeps the frame loop free of
    // allocation and of O(n log n) work.
    std::stable_sort(ranking_.begin(), ranking_.end(), [this](std::size_t a, std::size_t b) {
        const float ca = CandidateCost(a);
        const float cb = CandidateCost(b);
        const bool fa = std::isfinite(ca);
        const bool fb = std::isfinite(cb);
        if (fa != fb) return fa;
        if (!fa) return a < b;
        return ca < cb;
    });

    bestIndex_ = kNoCandidate;
    float best = std::numeric_limits<float>::infinity();
    for (std::size_t c = 0; c < kCandidatesPerPose; ++c) {
        const float cost = CandidateCost(c);
        if (std::isfinite(cost) && cost < best) { // first minimum wins, as in the evaluator
            best = cost;
            bestIndex_ = c;
        }
    }
}

// ---------------------------------------------------------------------------
// Candidate geometry / values
// ---------------------------------------------------------------------------

Box3 SplitGalleryModel::SceneBox() const noexcept {
    return Box3{ Vec3{ bounds_.min.x, bounds_.min.y, bounds_.min.z },
                 Vec3{ bounds_.max.x, bounds_.max.y, bounds_.max.z } };
}

std::size_t SplitGalleryModel::RankedCandidate(std::size_t rank) const noexcept {
    if (rank >= ranking_.size()) return kNoCandidate;
    return ranking_[rank];
}

void SplitGalleryModel::SetScrubIndex(std::size_t index) noexcept {
    if (index < kCandidatesPerPose) scrubIndex_ = index;
}

SplitPlane SplitGalleryModel::CandidatePlane(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        const int axis = static_cast<int>(index / (kGridSteps + 1u));
        const std::size_t sample = index % (kGridSteps + 1u);
        const float t = static_cast<float>(sample) / static_cast<float>(kGridSteps);
        return SplitPlane::AxisAligned(axis, bounds_, t);
    }
    const std::size_t d = std::min(index - kAxisCandidates, kDepthCandidates - 1u);
    const float t = (d < depthT_.size()) ? depthT_[d] : nosp::spatial::kMinViewDepthT;
    return nosp::spatial::BuildViewDepthSplit(depthInterval_, t);
}

Plane3 SplitGalleryModel::CandidatePlane3(std::size_t index) const noexcept {
    const SplitPlane plane = CandidatePlane(index);
    return Plane3{ Vec3{ plane.normal.x, plane.normal.y, plane.normal.z }, plane.d };
}

float SplitGalleryModel::CandidateCost(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        if (index >= eval_.costVector.size()) return std::numeric_limits<float>::infinity();
        return eval_.costVector[index];
    }
    const std::size_t d = index - kAxisCandidates;
    if (d >= eval_.viewDepthCostVector.size()) return std::numeric_limits<float>::infinity();
    return eval_.viewDepthCostVector[d];
}

bool SplitGalleryModel::CandidateGuardRejected(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        return index < guardRejected_.size() && guardRejected_[index] != 0;
    }
    const std::size_t d = index - kAxisCandidates;
    if (d >= depthRejected_.size()) return true;
    return depthRejected_[d] != 0;
}

int SplitGalleryModel::CandidateAxis(std::size_t index) const noexcept {
    if (index >= kAxisCandidates) return -1;
    return static_cast<int>(index / (kGridSteps + 1u));
}

float SplitGalleryModel::CandidateOffsetT(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        const std::size_t sample = index % (kGridSteps + 1u);
        return static_cast<float>(sample) / static_cast<float>(kGridSteps);
    }
    const std::size_t d = index - kAxisCandidates;
    return (d < depthT_.size()) ? depthT_[d] : 0.0f;
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void SplitGalleryModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("pose", "%zu / %zu", pose_ + 1, poseCount_); // 1-based, like the status line
    out.FieldF("ray grid", "%ux%u", kRayGrid, kRayGrid);
    out.FieldF("candidates", "%zu (153 axis + %zu view-depth)", kCandidatesPerPose,
               kDepthCandidates);
    out.FieldF("valid / rejected", "%zu / %zu", validCount_, rejectedCount_);
    out.FieldF("sah cost", "%.2f", static_cast<double>(sahCost_));
    out.FieldF("headroom", "%.4f %%", static_cast<double>(headroomPct_));
    if (BestValid()) {
        out.FieldF("best candidate", "#%zu %s t=%.4f cost %s", bestIndex_ + 1,
                   AxisName(CandidateAxis(bestIndex_)),
                   static_cast<double>(CandidateOffsetT(bestIndex_)),
                   FormatFloat(CandidateCost(bestIndex_)).c_str());
    } else {
        out.Field("best candidate", "none (no finite cost)");
    }
    out.FieldF("scrubber", "#%zu of %zu", scrubIndex_ + 1, ranking_.size());
    if (scrubIndex_ < kCandidatesPerPose) {
        out.FieldF("scrubber plane", "%s t=%.4f cost %s",
                   AxisName(CandidateAxis(scrubIndex_)),
                   static_cast<double>(CandidateOffsetT(scrubIndex_)),
                   FormatFloat(CandidateCost(scrubIndex_)).c_str());
    }
    out.FieldF("view-depth family", "%s (%zu slides)", depthFamilyRan_ ? "scored" : "degenerate",
               kDepthCandidates);
    out.FieldF("view-depth t range", "%.4f .. %.4f",
               static_cast<double>(depthT_.empty() ? 0.0f : depthT_.front()),
               static_cast<double>(depthT_.empty() ? 0.0f : depthT_.back()));
    out.FieldF("families registered", "%zu", SplitFamilyCount());
    out.FieldF("family tiles drawn", "%zu", DrawnTileCount());
    for (std::size_t r = 0; r < tileRanking_.size(); ++r) {
        const FamilyTile& t = tiles_[tileRanking_[r]];
        char label[48];
        std::snprintf(label, sizeof(label), "family rank %zu", r + 1);
        if (t.valid) {
            out.FieldF(label, "%s best %s (#%u of %u)%s", t.name.c_str(), FormatFloat(t.cost).c_str(),
                       t.bestIndex + 1, t.candidates, tileRanking_[r] == focusTile_ ? "  <- focus" : "");
        } else {
            out.FieldF(label, "%s unavailable (no valid candidate of %u)", t.name.c_str(), t.candidates);
        }
    }
    out.FieldF("mesh triangles", "%zu", triangles_.size());
    out.Field("mesh file", meshFile_);
}

// ---------------------------------------------------------------------------
// Invariants -- the on-screen rows are the `--verify` rows
// ---------------------------------------------------------------------------

void SplitGalleryModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("family tiles are the registry's results",
            [this]() -> CheckResult {
                // Level 1 only: one tile per registry family in id order; the axis
                // tile is bit-equal to the per-pose evaluator's best (two paths, one
                // scorer); the focused tile's plane rebuilt from its params scores
                // to its cost; an unavailable tile carries no cost.
                if (level_ != kLevelPerFamily) return CheckResult::NotApplicable("checked on level 2/2 'per-family' only");
                if (tiles_.size() != kSplitFamilyCount) {
                    char detail[96];
                    std::snprintf(detail, sizeof(detail), "%zu tiles for %zu families", tiles_.size(), kSplitFamilyCount);
                    return CheckResult::Fail(detail);
                }
                for (std::size_t i = 0; i < tiles_.size(); ++i) {
                    if (tiles_[i].familyId != i) return CheckResult::Fail("tiles are not in registry id order");
                    if (!tiles_[i].valid && std::isfinite(tiles_[i].cost)) {
                        return CheckResult::Fail("an unavailable tile carries a finite cost");
                    }
                }
                const FamilyTile& axis = tiles_[0];
                const bool evalValid = eval_.bestSplit.valid;
                if (axis.valid != evalValid ||
                    (evalValid && std::memcmp(&axis.cost, &eval_.bestSplit.cost, sizeof(float)) != 0)) {
                    char detail[160];
                    std::snprintf(detail, sizeof(detail), "axis tile %s != per-pose best %s",
                                  FormatFloat(axis.cost).c_str(), FormatFloat(eval_.bestSplit.cost).c_str());
                    return CheckResult::Fail(detail);
                }
                const FamilyTile& f = tiles_[focusTile_];
                if (f.valid) {
                    if (!f.planeOk) return CheckResult::Fail("the focused tile's params do not rebuild a plane");
                    nosp::spatial::EvaluatorConfig config{};
                    config.stepCount = kGridSteps;
                    config.rayGridResolution = kRayGrid;
                    config.aspectRatio = 1.0f;
                    hits_.assign(rays_.size(), nosp::spatial::RayHit{});
                    const auto score = nosp::spatial::OptimalSliceEvaluator::ScoreFixedPlane(
                        triangles_, f.plane, rays_, hits_, scratchIndices_, arena_, config);
                    const float rebuilt = static_cast<float>(score.composite);
                    if (!score.valid || std::memcmp(&rebuilt, &f.cost, sizeof(float)) != 0) {
                        char detail[160];
                        std::snprintf(detail, sizeof(detail), "%s: rebuilt plane scores %s, tile says %s",
                                      f.name.c_str(), FormatFloat(rebuilt).c_str(), FormatFloat(f.cost).c_str());
                        return CheckResult::Fail(detail);
                    }
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%zu tiles; axis == per-pose best %s; %s %s", tiles_.size(),
                              FormatFloat(axis.cost).c_str(), f.name.c_str(),
                              f.valid ? ("rebuilt plane == " + FormatFloat(f.cost)).c_str() : "unavailable");
                return CheckResult::Pass(detail);
            });

    reg.Add("family ranking is sorted, unavailable last",
            [this]() -> CheckResult {
                if (level_ != kLevelPerFamily) return CheckResult::NotApplicable("checked on level 2/2 'per-family' only");
                if (tileRanking_.size() != tiles_.size()) return CheckResult::Fail("ranking size != tile count");
                for (std::size_t r = 1; r < tileRanking_.size(); ++r) {
                    const FamilyTile& a = tiles_[tileRanking_[r - 1]];
                    const FamilyTile& b = tiles_[tileRanking_[r]];
                    if ((!a.valid && b.valid) || (a.valid && b.valid && b.cost < a.cost)) {
                        char detail[160];
                        std::snprintf(detail, sizeof(detail), "rank %zu (%s) before rank %zu (%s) out of order", r - 1,
                                      a.name.c_str(), r, b.name.c_str());
                        return CheckResult::Fail(detail);
                    }
                }
                const FamilyTile& top = tiles_[tileRanking_[0]];
                char detail[160];
                std::snprintf(detail, sizeof(detail), "best family %s %s", top.name.c_str(), FormatFloat(top.cost).c_str());
                return CheckResult::Pass(detail);
            });

    reg.Add("candidate ranking is sorted ascending",
            [this]() -> CheckResult {
                if (ranking_.size() != kCandidatesPerPose) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "ranking holds %zu of %zu candidates",
                                  ranking_.size(), kCandidatesPerPose);
                    return CheckResult::Fail(detail);
                }
                for (std::size_t r = 1; r < ranking_.size(); ++r) {
                    const std::size_t prev = ranking_[r - 1];
                    const std::size_t cur = ranking_[r];
                    const float cp = CandidateCost(prev);
                    const float cc = CandidateCost(cur);
                    const bool fp = std::isfinite(cp);
                    const bool fc = std::isfinite(cc);
                    if (fp && fc && cc < cp) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "rank %zu cost %s > rank %zu cost %s", r - 1,
                                      FormatFloat(cp).c_str(), r, FormatFloat(cc).c_str());
                        return CheckResult::Fail(detail);
                    }
                    if (!fp && fc) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "rejected candidate #%zu ranked before finite cost %s (#%zu)",
                                      prev + 1, FormatFloat(cc).c_str(), cur + 1);
                        return CheckResult::Fail(detail);
                    }
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%zu candidates sorted, best #%zu cost %s",
                              ranking_.size(), bestIndex_ + 1,
                              BestValid() ? FormatFloat(CandidateCost(bestIndex_)).c_str()
                                          : "none");
                return CheckResult::Pass(detail);
            });

    reg.Add("best candidate is the argmin",
            [this]() -> CheckResult {
                std::size_t argmin = kNoCandidate;
                float best = std::numeric_limits<float>::infinity();
                for (std::size_t c = 0; c < kCandidatesPerPose; ++c) {
                    const float cost = CandidateCost(c);
                    if (cost < best) {
                        best = cost;
                        argmin = c;
                    }
                }
                if (argmin != bestIndex_) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "marked #%zu but argmin is #%zu (%s)", bestIndex_ + 1, argmin + 1,
                                  FormatFloat(best).c_str());
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "#%zu %s t=%.4f cost %s", bestIndex_ + 1,
                              AxisName(CandidateAxis(bestIndex_)),
                              static_cast<double>(CandidateOffsetT(bestIndex_)),
                              FormatFloat(best).c_str());
                return CheckResult::Pass(detail);
            });

    reg.Add("candidate quad vertices lie on the plane",
            [this]() -> CheckResult {
                if (!BestValid()) {
                    return CheckResult::Fail("no finite candidate to build a plane quad from");
                }
                const Plane3 plane = CandidatePlane3(bestIndex_);
                const Box3 box = SceneBox();
                std::array<Vec3, kMaxPlaneQuadVertices> quad{};
                const std::size_t count =
                    ClipPlaneQuadToAabb(plane, box, std::span<Vec3>(quad.data(), quad.size()));
                if (count < 3) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "best candidate #%zu gives a %zu-vertex cross-section", bestIndex_ + 1,
                                  count);
                    return CheckResult::Fail(detail);
                }
                const float tolerance = 1e-5f * std::max(BoxRadius(box), 1e-6f);
                for (std::size_t v = 0; v < count; ++v) {
                    if (std::fabs(SignedDistance(plane, quad[v])) > tolerance) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "vertex %zu off the plane by %.3e (tolerance %.3e)", v,
                                      static_cast<double>(std::fabs(SignedDistance(plane, quad[v]))),
                                      static_cast<double>(tolerance));
                        return CheckResult::Fail(detail);
                    }
                    const Vec3& p = quad[v];
                    if (p.x < box.min.x - tolerance || p.x > box.max.x + tolerance ||
                        p.y < box.min.y - tolerance || p.y > box.max.y + tolerance ||
                        p.z < box.min.z - tolerance || p.z > box.max.z + tolerance) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "vertex %zu (%.4f, %.4f, %.4f) outside the scene box", v,
                                      static_cast<double>(p.x), static_cast<double>(p.y),
                                      static_cast<double>(p.z));
                        return CheckResult::Fail(detail);
                    }
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail),
                              "best #%zu -> %zu vertices on the plane and inside the box",
                              bestIndex_ + 1, count);
                return CheckResult::Pass(detail);
            });
}

void SplitGalleryModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"pose\": " << pose_ << ", ";
    os << "\"pose_count\": " << poseCount_ << ", ";
    os << "\"candidate_count\": " << kCandidatesPerPose << ", ";
    os << "\"best_candidate\": " << (BestValid() ? std::to_string(bestIndex_) : "null") << ", ";
    os << "\"best_axis\": " << (BestValid() ? CandidateAxis(bestIndex_) : -1) << ", ";
    os << "\"best_t\": ";
    WriteJsonFloat(os, BestValid() ? CandidateOffsetT(bestIndex_) : 0.0f);
    os << ", ";
    os << "\"best_cost\": ";
    WriteJsonFloat(os, BestValid() ? CandidateCost(bestIndex_) : 0.0f);
    os << ", ";
    os << "\"scrub_candidate\": " << scrubIndex_ << ", ";
    os << "\"sah_cost\": ";
    WriteJsonFloat(os, sahCost_);
    os << ", ";
    os << "\"headroom_pct\": ";
    WriteJsonFloat(os, headroomPct_);
    os << ", ";
    os << "\"valid_candidates\": " << validCount_ << ", ";
    os << "\"rejected_candidates\": " << rejectedCount_ << ", ";
    os << "\"view_depth_family_scored\": " << (depthFamilyRan_ ? "true" : "false") << ", ";
    os << "\"families_registered\": " << SplitFamilyCount() << ", ";
    os << "\"family_tiles_drawn\": " << DrawnTileCount() << ", ";
    os << "\"focus_tile\": " << (focusTile_ < tiles_.size() ? std::to_string(focusTile_) : "null") << ", ";
    os << "\"tiles\": [";
    for (std::size_t i = 0; i < tiles_.size(); ++i) {
        const FamilyTile& t = tiles_[i];
        if (i != 0) os << ", ";
        os << "{\"family_id\": " << t.familyId << ", \"name\": \"" << t.name << "\", \"valid\": "
           << (t.valid ? "true" : "false") << ", \"cost\": ";
        WriteJsonFloat(os, t.valid ? t.cost : 0.0f);
        os << ", \"best_index\": " << t.bestIndex << ", \"candidates\": " << t.candidates
           << ", \"degenerate\": " << t.degenerate << "}";
    }
    os << "], ";
    os << "\"camera_position\": [";
    WriteJsonFloat(os, camera_.position.x);
    os << ", ";
    WriteJsonFloat(os, camera_.position.y);
    os << ", ";
    WriteJsonFloat(os, camera_.position.z);
    os << "], ";
    os << "\"candidates\": [";
    for (std::size_t c = 0; c < kCandidatesPerPose; ++c) {
        if (c != 0) os << ", ";
        WriteJsonFloat(os, CandidateCost(c));
    }
    os << "]}";
}

} // namespace nosp::render::example
