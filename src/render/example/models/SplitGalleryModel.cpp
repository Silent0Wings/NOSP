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
#include <future>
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
    if (level == kLevelPerPose || level == kLevelFamilies) return poseCount_;
    return 0;
}

std::string_view SplitGalleryModel::LevelName(std::uint32_t level) const {
    return (level == kLevelFamilies) ? std::string_view("families")
                                     : std::string_view("candidates");
}

void SplitGalleryModel::Reset() {
    level_ = kLevelFamilies;
    familySah_ = 0.0f;
    scoreboard_ = FamilyScoreboard{};
    step_ = 0;
    pose_ = 0;
    orbitIndex_ = 0;
    elevationDeg_ = 0.0f;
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
    depthInterval_ = ViewDepthInterval{};
    sahCost_ = 0.0f;
    headroomPct_ = 0.0f;
    validCount_ = 0;
    rejectedCount_ = 0;
}

void SplitGalleryModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;

    // Both levels step through the cameras.
    const std::size_t pose = std::min(k, poseCount_ == 0 ? 0 : poseCount_ - 1);
    pose_ = pose;

    EnsurePoseEvaluated(pose);
    BuildRanking();
    if (level == kLevelFamilies) {
        const PoseFamilies& f = FamiliesFor(pose);
        tiles_ = f.tiles;
        familySah_ = f.sahCost;
        RankTiles();
        UpdateScoreboard(pose);
    } else {
        tiles_.clear();
        tileRanking_.clear();
        familySah_ = 0.0f;
        scoreboard_ = FamilyScoreboard{};
    }

    // The scrubber starts on the pose's real best candidate, so the snapshot of a
    // step is fully determined by the step.
    scrubIndex_ = BestValid() ? bestIndex_ : 0;
}

std::int64_t SplitGalleryModel::CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept {
    // The underlying object both levels agree on is the POSE: its index in
    // the canonical orbit.
    (void)level;
    return static_cast<std::int64_t>(OrbitIndexOf(k));
}

StepInfo SplitGalleryModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelFamilies) {
        return StepInfo{ "split families",
                         "OptimalSliceEvaluator::EvaluateFamilies (5 families, one camera)",
                         level };
    }
    return StepInfo{ "split families",
                     "OptimalSliceEvaluator::EvaluateViewpointWithCachedRays (one pose)",
                     level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

SplitGalleryModel::~SplitGalleryModel() { StopFamilyWorkers(); }

bool SplitGalleryModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    StopFamilyWorkers(); // never change the triangles under a running worker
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

    poseCount_ = (orbit_.size() == static_cast<std::size_t>(kOrbitPoseCount)) ? kPoseCount : 0;
    if (poseCount_ == 0) return false;
    Reset();
    StartFamilyWorkers();
    return true;
}

void SplitGalleryModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

// ---------------------------------------------------------------------------
// Per-pose evaluation -- the real scorer, called once per pose
// ---------------------------------------------------------------------------

const camera::OrbitPose& SplitGalleryModel::OrbitPoseFor(std::size_t pose) const noexcept {
    return orbit_[std::min(OrbitIndexOf(pose), orbit_.size() - 1)];
}

void SplitGalleryModel::EnsurePoseEvaluated(std::size_t pose) {
    if (cachedPose_ == pose) return;
    cachedPose_ = pose;

    const camera::OrbitPose& orbitPose = OrbitPoseFor(pose);
    camera_ = orbitPose.camera;
    orbitIndex_ = static_cast<std::size_t>(orbitPose.index);
    elevationDeg_ = orbitPose.elevationDeg;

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

namespace {

/// One camera's 5-family pass with its own buffers (safe on a worker thread):
/// the SAH baseline, then every registry family through the real scorer, and
/// each family's best plane rebuilt from its parameters.
SplitGalleryModel::PoseFamilies ComputePoseFamilies(std::span<const Triangle> tris,
                                                    BoundingBox bounds, Camera3D camera,
                                                    nosp::spatial::PcaFrame pca) {
    SplitGalleryModel::PoseFamilies out{};
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, SplitGalleryModel::kRayGrid, 1.0f,
                                                     rays, 0);
    std::vector<nosp::spatial::RayHit> hits(rays.size());
    std::vector<std::uint32_t> scratch(tris.size());
    nosp::spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    nosp::spatial::EvaluatorConfig config{};
    config.stepCount = SplitGalleryModel::kGridSteps;
    config.rayGridResolution = SplitGalleryModel::kRayGrid;
    config.aspectRatio = 1.0f;
    out.sahCost = nosp::spatial::OptimalSliceEvaluator::ScoreDefaultSah(tris, rays, hits, arena, config);

    nosp::spatial::SplitFamilyRegistry registry;
    for (std::uint16_t id = 0; id < SplitGalleryModel::kSplitFamilyCount; ++id) {
        (void)registry.Register(nosp::spatial::MakeSplitFamilyById(id));
    }
    const std::vector<nosp::spatial::FamilyResult> results =
        nosp::spatial::OptimalSliceEvaluator::EvaluateFamilies(tris, camera, bounds, rays, hits,
                                                               scratch, arena, config, registry,
                                                               out.sahCost);
    const nosp::spatial::FamilyContext ctx{ camera, bounds, tris, &pca, config.minTriangleRatio };
    for (const nosp::spatial::FamilyResult& r : results) {
        SplitGalleryModel::FamilyTile t;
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
        out.tiles.push_back(std::move(t));
    }
    return out;
}

} // namespace

void SplitGalleryModel::StartFamilyWorkers() {
    StopFamilyWorkers();
    pca_ = nosp::spatial::ComputePcaFrame(triangles_);
    poseFamilies_.assign(poseCount_, PoseFamilies{});
    poseFamiliesReady_.assign(poseCount_, 0);
    familyWorkers_.reserve(poseCount_);
    const std::span<const Triangle> tris(triangles_);
    for (std::size_t p = 0; p < poseCount_; ++p) {
        familyWorkers_.push_back(std::async(std::launch::async, ComputePoseFamilies, tris, bounds_,
                                            OrbitPoseFor(p).camera, pca_));
    }
}

void SplitGalleryModel::StopFamilyWorkers() {
    for (auto& worker : familyWorkers_) {
        if (worker.valid()) worker.wait();
    }
    familyWorkers_.clear();
}

const SplitGalleryModel::PoseFamilies& SplitGalleryModel::FamiliesFor(std::size_t pose) {
    if (pose < poseFamiliesReady_.size() && poseFamiliesReady_[pose] == 0 &&
        pose < familyWorkers_.size() && familyWorkers_[pose].valid()) {
        poseFamilies_[pose] = familyWorkers_[pose].get(); // waits if still running
        poseFamiliesReady_[pose] = 1;
    }
    static const PoseFamilies kEmpty{};
    return (pose < poseFamilies_.size()) ? poseFamilies_[pose] : kEmpty;
}

void SplitGalleryModel::RankTiles() {
    tileRanking_.resize(tiles_.size());
    std::iota(tileRanking_.begin(), tileRanking_.end(), std::size_t{ 0 });
    std::stable_sort(tileRanking_.begin(), tileRanking_.end(), [this](std::size_t a, std::size_t b) {
        if (tiles_[a].valid != tiles_[b].valid) return tiles_[a].valid;
        if (!tiles_[a].valid) return a < b;
        return tiles_[a].cost < tiles_[b].cost;
    });
}

void SplitGalleryModel::UpdateScoreboard(std::size_t pose) {
    // Over cameras 0..pose: a function of the step, not of the visit history.
    scoreboard_ = FamilyScoreboard{};
    std::array<std::size_t, kSplitFamilyCount> counted{};
    for (std::size_t p = 0; p <= pose && p < poseCount_; ++p) {
        const PoseFamilies& f = FamiliesFor(p);
        if (f.tiles.size() != kSplitFamilyCount || !(f.sahCost > 0.0f)) continue;
        ++scoreboard_.cameras;
        std::size_t winner = kSplitFamilyCount;
        for (std::size_t i = 0; i < kSplitFamilyCount; ++i) {
            const FamilyTile& t = f.tiles[i];
            if (!t.valid) continue;
            scoreboard_.meanSavingPct[i] +=
                (double(f.sahCost) - double(t.cost)) / double(f.sahCost) * 100.0;
            ++counted[i];
            if (winner == kSplitFamilyCount || t.cost < f.tiles[winner].cost) winner = i;
        }
        if (winner < kSplitFamilyCount) {
            // Exact ties are their own column, not a win for the lower id.
            const float cheapest = f.tiles[winner].cost;
            std::size_t sharing = 0;
            for (std::size_t i = 0; i < kSplitFamilyCount; ++i) {
                if (f.tiles[i].valid && f.tiles[i].cost == cheapest) ++sharing;
            }
            if (sharing == 1) {
                ++scoreboard_.wins[winner];
            } else {
                ++scoreboard_.tiedCameras;
                for (std::size_t i = 0; i < kSplitFamilyCount; ++i) {
                    if (f.tiles[i].valid && f.tiles[i].cost == cheapest) ++scoreboard_.ties[i];
                }
            }
        }
    }
    for (std::size_t i = 0; i < kSplitFamilyCount; ++i) {
        if (counted[i] > 0) scoreboard_.meanSavingPct[i] /= static_cast<double>(counted[i]);
    }
}

const char* SplitGalleryModel::FamilyDescription(std::uint16_t id) noexcept {
    switch (id) {
        case 0: return "world X/Y/Z";
        case 1: return "facing the camera";
        case 2: return "camera right/up/fwd";
        case 3: return "21 tilted directions";
        case 4: return "bunny's own axes";
        default: return "?";
    }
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
    if (level_ == kLevelFamilies) {
        // The absolute numbers behind the on-screen table (which shows the
        // savings), short enough for the narration column.
        out.FieldF("camera", "%zu / %zu (orbit pose %zu)", pose_ + 1, poseCount_, orbitIndex_);
        out.FieldF("camera height", "%+.0f deg (%s the mesh)", static_cast<double>(elevationDeg_),
                   elevationDeg_ >= 0.0f ? "above" : "below");
        out.FieldF("SAH tree cost", "%s", FormatFloat(familySah_).c_str());
        for (const FamilyTile& t : tiles_) {
            if (t.valid) {
                out.FieldF(t.name, "%s (plane %u/%u)", FormatFloat(t.cost).c_str(), t.bestIndex + 1, t.candidates);
            } else {
                out.FieldF(t.name, "n/a (0 valid of %u)", t.candidates);
            }
        }
        for (const FamilyTile& t : tiles_) {
            char label[48];
            std::snprintf(label, sizeof(label), "%s is", t.name.c_str());
            out.Field(label, FamilyDescription(t.familyId));
        }
        out.FieldF("ties so far", "%zu (shared cheapest, no win)", scoreboard_.tiedCameras);
        out.FieldF("mesh triangles", "%zu", triangles_.size());
        out.Field("mesh file", meshFile_);
        return;
    }
    out.FieldF("pose", "%zu / %zu (orbit pose %zu)", pose_ + 1, poseCount_, orbitIndex_); // 1-based
    out.FieldF("camera height", "%+.0f deg", static_cast<double>(elevationDeg_));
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
    out.FieldF("mesh triangles", "%zu", triangles_.size());
    out.Field("mesh file", meshFile_);
}

// ---------------------------------------------------------------------------
// Invariants -- the on-screen rows are the `--verify` rows
// ---------------------------------------------------------------------------

void SplitGalleryModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("family tiles are the registry's results",
            [this]() -> CheckResult {
                // Level 1, every camera: one tile per registry family in id order;
                // the family pass measured the same SAH as the per-camera
                // evaluation; the axis tile is bit-equal to the per-camera best
                // (two paths, one scorer); EVERY valid tile's plane, rebuilt from
                // its parameters, scores exactly its cost; an unavailable tile
                // carries no cost.
                if (level_ != kLevelFamilies) {
                    return CheckResult::NotApplicable("checked on level 1/2 'families' only");
                }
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
                if (std::memcmp(&familySah_, &eval_.sahCost, sizeof(float)) != 0) {
                    char detail[160];
                    std::snprintf(detail, sizeof(detail), "family pass SAH %s != per-camera SAH %s",
                                  FormatFloat(familySah_).c_str(), FormatFloat(eval_.sahCost).c_str());
                    return CheckResult::Fail(detail);
                }
                const FamilyTile& axis = tiles_[0];
                const bool evalValid = eval_.bestSplit.valid;
                if (axis.valid != evalValid ||
                    (evalValid && std::memcmp(&axis.cost, &eval_.bestSplit.cost, sizeof(float)) != 0)) {
                    char detail[160];
                    std::snprintf(detail, sizeof(detail), "axis tile %s != per-camera best %s",
                                  FormatFloat(axis.cost).c_str(), FormatFloat(eval_.bestSplit.cost).c_str());
                    return CheckResult::Fail(detail);
                }
                nosp::spatial::EvaluatorConfig config{};
                config.stepCount = kGridSteps;
                config.rayGridResolution = kRayGrid;
                config.aspectRatio = 1.0f;
                std::size_t rebuilt = 0;
                for (const FamilyTile& f : tiles_) {
                    if (!f.valid) continue;
                    if (!f.planeOk) {
                        char detail[160];
                        std::snprintf(detail, sizeof(detail), "%s: params do not rebuild a plane", f.name.c_str());
                        return CheckResult::Fail(detail);
                    }
                    hits_.assign(rays_.size(), nosp::spatial::RayHit{});
                    const auto score = nosp::spatial::OptimalSliceEvaluator::ScoreFixedPlane(
                        triangles_, f.plane, rays_, hits_, scratchIndices_, arena_, config);
                    const float cost = static_cast<float>(score.composite);
                    if (!score.valid || std::memcmp(&cost, &f.cost, sizeof(float)) != 0) {
                        char detail[160];
                        std::snprintf(detail, sizeof(detail), "%s: rebuilt plane scores %s, tile says %s",
                                      f.name.c_str(), FormatFloat(cost).c_str(), FormatFloat(f.cost).c_str());
                        return CheckResult::Fail(detail);
                    }
                    ++rebuilt;
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail),
                              "camera %zu: %zu tiles, same SAH, axis == per-camera best, %zu planes rebuild to their costs",
                              pose_ + 1, tiles_.size(), rebuilt);
                return CheckResult::Pass(detail);
            });

    reg.Add("family ranking is sorted, unavailable last",
            [this]() -> CheckResult {
                if (level_ != kLevelFamilies) {
                    return CheckResult::NotApplicable("checked on level 1/2 'families' only");
                }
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
    os << "\"orbit_index\": " << orbitIndex_ << ", ";
    os << "\"elevation_deg\": ";
    WriteJsonFloat(os, elevationDeg_);
    os << ", ";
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
    os << "\"scoreboard\": {\"cameras\": " << scoreboard_.cameras
       << ", \"tied_cameras\": " << scoreboard_.tiedCameras << ", \"wins\": [";
    for (std::size_t i = 0; i < kSplitFamilyCount; ++i) os << (i ? ", " : "") << scoreboard_.wins[i];
    os << "], \"ties\": [";
    for (std::size_t i = 0; i < kSplitFamilyCount; ++i) os << (i ? ", " : "") << scoreboard_.ties[i];
    os << "], \"mean_saving_pct\": [";
    for (std::size_t i = 0; i < kSplitFamilyCount; ++i) {
        if (i) os << ", ";
        WriteJsonFloat(os, static_cast<float>(scoreboard_.meanSavingPct[i]));
    }
    os << "]}, ";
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
