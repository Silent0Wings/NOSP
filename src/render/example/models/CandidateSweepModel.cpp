// CandidateSweepModel -- see include/nosp/render/example/models/CandidateSweepModel.hpp.
//
// REAL CODE PATH: every cost this model shows or checks comes from
// `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`, the exact entry point
// `BatchDataCollector::Collect` calls for each orbit pose. The model never scores
// a plane itself: it only reads the evaluator's `costVector` (153 axis-aligned
// candidates) and `viewDepthCostVector` (19 view-depth candidates), and applies
// the production degenerate-split guard (`MeshSplitter::ClassifyTriangles` +
// `MeshSplitter::ValidateSplit`) to decide whether a candidate was rejected --
// which is the quantity the `+infinity <=> guard rejects` invariant compares.

#include "nosp/render/example/models/CandidateSweepModel.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <limits>
#include <numeric>
#include <ostream>
#include <string_view>

namespace nosp::render::example {
namespace {

using nosp::spatial::BuildArena;
using nosp::spatial::CandidateSplit;
using nosp::spatial::DatasetRecord;
using nosp::spatial::EvaluationResult;
using nosp::spatial::EvaluatorConfig;
using nosp::spatial::MeshSplitter;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitReject;
using nosp::spatial::Triangle;
using nosp::spatial::ViewDepthBand;
using nosp::spatial::ViewDepthInterval;

/// Fixed-precision float formatting for the snapshot JSON: default `operator<<`
/// would depend on stream state, and `%g` alone is stable but ambiguous. `null`
/// is emitted for a non-finite value because JSON has no infinity literal.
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

/// Bit-exact float comparison (NOT `==`): the dataset check is specified as
/// "bit-for-bit", and `-0.0 == 0.0` would hide a disagreement.
bool SameBits(float a, float b) {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

/// The dataset the plan's HTP row compares against. `NOSP_CANDIDATE_SWEEP_DATASET`
/// overrides it; otherwise the repository-relative default is resolved by walking
/// up from the working directory, so the example works from the repository root
/// and from a build directory alike.
std::string ResolveDatasetPath() {
    const char* env = std::getenv("NOSP_CANDIDATE_SWEEP_DATASET");
    if (env != nullptr && *env != '\0') return env;
    return nosp::render::ResolveAssetPath(".ignore/benchmark_results/bunny_dataset_5000.nospds");
}

} // namespace

// ---------------------------------------------------------------------------
// IStepModel -- levels and navigation
// ---------------------------------------------------------------------------

std::size_t CandidateSweepModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerPose) return poseCount_;
    if (level == kLevelPerCandidate) return poseCount_ * kCandidatesPerPose;
    return 0;
}

std::string_view CandidateSweepModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerPose) ? std::string_view("per-pose")
                                    : std::string_view("per-candidate");
}

void CandidateSweepModel::Reset() {
    level_ = kLevelPerCandidate;
    step_ = 0;
    pose_ = 0;
    appliedCandidates_ = 0;
    bestSeenIndex_ = kNoCandidate;
    cachedPose_ = kNoCandidate;
    camera_ = Camera3D{};
    // Dropping the cached evaluation is what makes a replay from here
    // deterministic: Apply recomputes it from the same (mesh, orbit, config).
    eval_ = EvaluationResult{};
    guardRejected_.clear();
    depthRejected_.clear();
    depthT_.clear();
    depthFamilyRan_ = false;
    depthInterval_ = ViewDepthInterval{};
    sahCost_ = 0.0f;
    headroomPct_ = 0.0f;
    validCount_ = 0;
    rejectedCount_ = 0;
}

void CandidateSweepModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;

    std::size_t pose = 0;
    std::size_t applied = 0;
    if (level == kLevelPerPose) {
        pose = k;
        applied = kCandidatesPerPose;
    } else {
        pose = k / kCandidatesPerPose;
        applied = (k % kCandidatesPerPose) + 1;
    }
    if (pose >= poseCount_) pose = (poseCount_ == 0) ? 0 : poseCount_ - 1;

    pose_ = pose;
    appliedCandidates_ = applied;
    EnsurePoseEvaluated(pose);
    RecomputeBestSeen();
}

std::int64_t CandidateSweepModel::CanonicalIndexOf(std::uint32_t level,
                                                   std::size_t k) const noexcept {
    // The underlying object both levels agree on is the POSE: a per-candidate
    // step belongs to pose k / kCandidatesPerPose.
    if (level == kLevelPerPose) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / kCandidatesPerPose);
}

StepInfo CandidateSweepModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerPose) {
        return StepInfo{ "candidate scoring",
                         "EvaluateViewpointWithCachedRays (all candidates)", level };
    }
    return StepInfo{ "candidate scoring", "EvaluateViewpointWithCachedRays (one candidate)",
                     level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool CandidateSweepModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    triangles_ = mesh_.triangles;
    bounds_ = mesh_.bounds;

    // The orbit the dataset was collected on: 5000 poses, auto-fit radius,
    // fovy 45, the collector's default relaxation (50 steps, seed 1337). The
    // annealed relaxation is a function of the whole point set, so the count
    // matters: record `i` can only be reproduced by pose `i` of the 5000-pose
    // orbit. These are exactly the parameters DatagenMain leaves at their
    // OrbitParams defaults.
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

    // A new mesh is a new comparison: the registry counts start over.
    registryPoseCompared_.clear();
    registryCount_ = 0;
    registryCompared_ = 0;
    registryMismatches_ = 0;

    poseCount_ = kPoseCount;
    Reset();

    TryLoadDataset(resolvedPath);
    return true;
}

void CandidateSweepModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

// ---------------------------------------------------------------------------
// Per-pose evaluation -- the real scorer, called once per pose
// ---------------------------------------------------------------------------

void CandidateSweepModel::EnsurePoseEvaluated(std::size_t pose) {
    if (cachedPose_ == pose) return;
    cachedPose_ = pose;

    const camera::OrbitPose& orbitPose = orbit_[pose];
    camera_ = orbitPose.camera;

    camera::ViewpointMetricProfiler::GenerateRayGrid(camera_, kRayGrid, 1.0f, rays_, 0);
    hits_.assign(rays_.size(), nosp::spatial::RayHit{});
    if (scratchIndices_.size() != triangles_.size()) scratchIndices_.resize(triangles_.size());

    EvaluatorConfig config{};
    config.stepCount = kGridSteps;
    config.rayGridResolution = kRayGrid;
    config.aspectRatio = 1.0f;

    eval_ = nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        triangles_, camera_, bounds_, rays_, hits_, scratchIndices_, arena_, config);

    sahCost_ = eval_.sahCost;
    headroomPct_ = eval_.headroomPct;
    ComputeGuardVerdicts();
    CompareWithRegistry();

    // The dataset comparison is per pose, so it accumulates as poses are visited;
    // a pose is only compared once, however often the player re-applies it.
    if (datasetActive_ && pose < records_.size() && pose < poseCompared_.size() &&
        poseCompared_[pose] == 0) {
        poseCompared_[pose] = 1;
        ++datasetPosesCompared_;
        bool poseMatches = true;
        const std::size_t axisCount =
            std::min<std::size_t>(kAxisCandidates, eval_.costVector.size());
        for (std::size_t c = 0; c < axisCount; ++c) {
            ++datasetCostsCompared_;
            if (!SameBits(eval_.costVector[c], records_[pose].costVector[c])) {
                ++datasetCostMismatches_;
                poseMatches = false;
                if (datasetFirstMismatch_ == 0) {
                    datasetFirstMismatch_ =
                        static_cast<std::uint64_t>(pose) * kAxisCandidates + c;
                }
            }
        }
        if (poseMatches) ++datasetCostMatchedPoses_;
    }
}

void CandidateSweepModel::ComputeGuardVerdicts() {
    // Axis-aligned family: rebuild the exact production plane for each candidate
    // and ask the production guard. The plane construction is identical to the
    // evaluator's (`SplitPlane::AxisAligned(axis, sceneBounds, offset)`), so the
    // verdict is the same decision the scorer made before it built the tree.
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

    // View-depth family: the evaluator generates its candidates inside the pose's
    // geometry-derived band, so the guard verdict must be derived the same way
    // (`ComputeViewDepthInterval` -> `ComputeViewDepthBand` ->
    // `BuildViewDepthSweep` -> `BuildViewDepthSplit`), all production functions.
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

void CandidateSweepModel::CompareWithRegistry() {
    // Once per pose, like the dataset comparison: re-applying a pose must not
    // double-count it.
    const std::size_t pose = cachedPose_;
    if (registryPoseCompared_.size() != poseCount_) registryPoseCompared_.assign(poseCount_, 0);
    if (pose >= registryPoseCompared_.size() || registryPoseCompared_[pose] != 0) return;
    registryPoseCompared_[pose] = 1;

    const nosp::spatial::SplitFamilyRegistry registry =
        nosp::spatial::SplitFamilyRegistry::CreateDefault(
            kGridSteps, static_cast<std::uint32_t>(kDepthCandidates));
    const nosp::spatial::FamilyContext ctx{ camera_, bounds_,
                                            std::span<const nosp::spatial::Triangle>(triangles_),
                                            nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    std::size_t count = 0;
    for (const auto& family : registry.Families()) count += family->CandidateCount();
    registryCount_ = count;
    registryCandidates_.assign(count, nosp::spatial::FamilyCandidate{});
    std::size_t index = 0;
    for (const auto& family : registry.Families()) {
        const std::size_t n = family->CandidateCount();
        family->Generate(ctx, std::span<nosp::spatial::FamilyCandidate>(
                                  registryCandidates_.data() + index, n));
        index += n;
    }

    // Plane i of the registry (axis family first, then view-depth) against
    // E04's candidate i. A count mismatch counts every missing plane.
    const std::size_t shared = std::min(count, kCandidatesPerPose);
    for (std::size_t i = 0; i < shared; ++i) {
        const SplitPlane mine = CandidatePlane(i);
        const SplitPlane& theirs = registryCandidates_[i].plane;
        ++registryCompared_;
        if (!SameBits(mine.normal.x, theirs.normal.x) || !SameBits(mine.normal.y, theirs.normal.y) ||
            !SameBits(mine.normal.z, theirs.normal.z) || !SameBits(mine.d, theirs.d)) {
            ++registryMismatches_;
        }
    }
    const std::size_t larger = std::max(count, kCandidatesPerPose);
    registryMismatches_ += larger - shared;
    registryCompared_ += larger - shared;
}

void CandidateSweepModel::RecomputeBestSeen() {
    bestSeenIndex_ = kNoCandidate;
    float best = std::numeric_limits<float>::infinity();
    for (std::size_t c = 0; c < appliedCandidates_; ++c) {
        const float cost = CandidateCost(c);
        if (cost < best) { // strict '<': the FIRST minimum wins, matching the evaluator
            best = cost;
            bestSeenIndex_ = c;
        }
    }
}

// ---------------------------------------------------------------------------
// Candidate geometry / values
// ---------------------------------------------------------------------------

Box3 CandidateSweepModel::SplitBox() const noexcept {
    return Box3{ Vec3{ bounds_.min.x, bounds_.min.y, bounds_.min.z },
                 Vec3{ bounds_.max.x, bounds_.max.y, bounds_.max.z } };
}

SplitPlane CandidateSweepModel::CandidatePlane(std::size_t index) const noexcept {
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

Plane3 CandidateSweepModel::CandidatePlane3(std::size_t index) const noexcept {
    const SplitPlane plane = CandidatePlane(index);
    return Plane3{ Vec3{ plane.normal.x, plane.normal.y, plane.normal.z }, plane.d };
}

float CandidateSweepModel::CandidateCost(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        if (index >= eval_.costVector.size()) return std::numeric_limits<float>::infinity();
        return eval_.costVector[index];
    }
    const std::size_t d = index - kAxisCandidates;
    if (d >= eval_.viewDepthCostVector.size()) return std::numeric_limits<float>::infinity();
    return eval_.viewDepthCostVector[d];
}

bool CandidateSweepModel::CandidateGuardRejected(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        return index < guardRejected_.size() && guardRejected_[index] != 0;
    }
    const std::size_t d = index - kAxisCandidates;
    if (d >= depthRejected_.size()) return true;
    return depthRejected_[d] != 0;
}

int CandidateSweepModel::CandidateAxis(std::size_t index) const noexcept {
    if (index >= kAxisCandidates) return -1;
    return static_cast<int>(index / (kGridSteps + 1u));
}

float CandidateSweepModel::CandidateOffset(std::size_t index) const noexcept {
    if (index < kAxisCandidates) {
        const std::size_t sample = index % (kGridSteps + 1u);
        return static_cast<float>(sample) / static_cast<float>(kGridSteps);
    }
    const std::size_t d = index - kAxisCandidates;
    return (d < depthT_.size()) ? depthT_[d] : 0.0f;
}

// ---------------------------------------------------------------------------
// Dataset cross-check
// ---------------------------------------------------------------------------

bool CandidateSweepModel::TryLoadDataset(std::string_view resolvedMeshPath) {
    (void)resolvedMeshPath;
    datasetLoaded_ = false;
    datasetActive_ = false;
    records_.clear();
    poseCompared_.clear();
    datasetPosesCompared_ = 0;
    datasetPosesMatched_ = 0;
    datasetCostMatchedPoses_ = 0;
    datasetCostsCompared_ = 0;
    datasetCostMismatches_ = 0;
    datasetFirstMismatch_ = 0;

    datasetPath_ = ResolveDatasetPath();
    if (datasetPath_.empty()) {
        datasetStatus_ = "not found";
        return false;
    }

    nosp::spatial::DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string readError;
    if (!nosp::spatial::DatasetFile::Read(datasetPath_, header, records, &readError)) {
        datasetStatus_ = "unreadable: " + readError;
        return false;
    }
    datasetLoaded_ = true;

    // Scene identity: prove the dataset was collected on THIS geometry before
    // claiming any cost comparison.
    const std::string geometrySha = nosp::spatial::ComputeSha256Hex(
        std::span<const std::uint8_t>(
            reinterpret_cast<const std::uint8_t*>(triangles_.data()),
            triangles_.size() * sizeof(Triangle)));
    nosp::spatial::DatasetProvenance prov;
    std::string provError;
    const bool haveProv = nosp::spatial::ReadProvenance(
        nosp::spatial::ProvenancePathFor(datasetPath_), prov, &provError);
    const bool geometryMatches =
        haveProv && prov.sceneGeometrySha256 == geometrySha &&
        prov.triangleCount == static_cast<std::uint32_t>(triangles_.size());
    if (!geometryMatches) {
        datasetStatus_ = haveProv
                             ? "scene geometry mismatch (dataset was collected on other bytes)"
                             : "provenance unreadable: " + provError;
        records_ = std::move(records);
        return true;
    }

    // Pose identity: record `i` must be pose `i` of the reproduced orbit. The
    // position is copied verbatim by the collector, so this is a bit-exact check.
    if (records.size() < poseCount_) poseCount_ = records.size();
    std::size_t matched = 0;
    for (std::size_t p = 0; p < poseCount_; ++p) {
        const CameraPoseRecord& rec = records[p].pose;
        const Vector3& pos = orbit_[p].position;
        if (SameBits(rec.posX, pos.x) && SameBits(rec.posY, pos.y) && SameBits(rec.posZ, pos.z)) {
            ++matched;
        }
    }
    datasetPosesMatched_ = matched;
    if (matched != poseCount_) {
        datasetStatus_ = "pose mismatch (" + std::to_string(matched) + "/" +
                         std::to_string(poseCount_) + " poses reproduce)";
        records_ = std::move(records);
        return true;
    }

    datasetStatus_ = "matched";
    datasetActive_ = true;
    records_ = std::move(records);
    poseCompared_.assign(poseCount_, 0);
    return true;
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void CandidateSweepModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("pose", "%zu / %zu", pose_, poseCount_);
    out.FieldF("candidate", "%zu / %zu", appliedCandidates_, kCandidatesPerPose);
    out.FieldF("axis", "%d", CandidateAxis(CandidateIndex()));
    out.FieldF("offset t", "%.4f", static_cast<double>(CandidateOffset(CandidateIndex())));
    out.Field("family", CandidateIsDepth(CandidateIndex()) ? "view-depth" : "axis-aligned");
    out.FieldF("guard rejected", "%s",
               CandidateGuardRejected(CandidateIndex()) ? "yes (+inf)" : "no");
    out.FieldF("cost", "%s", FormatFloat(CandidateCost(CandidateIndex())).c_str());
    out.FieldF("sah cost", "%.2f", static_cast<double>(sahCost_));
    out.FieldF("valid / rejected", "%zu / %zu", validCount_, rejectedCount_);
    if (BestSeenValid()) {
        // 1-based, like "candidate = k / 172" (it was 0-based: "#58" was the 59th).
        out.FieldF("best so far", "#%zu cost %s", bestSeenIndex_ + 1,
                   FormatFloat(CandidateCost(bestSeenIndex_)).c_str());
    } else {
        out.Field("best so far", "none (no finite cost yet)");
    }
    out.FieldF("camera", "(%.4f, %.4f, %.4f)", static_cast<double>(camera_.position.x),
               static_cast<double>(camera_.position.y),
               static_cast<double>(camera_.position.z));
    out.FieldF("mesh triangles", "%zu", triangles_.size());
    out.Field("split families", SweptFamilies());
    out.FieldF("registry planes", "%zu compared, %zu differ", registryCompared_,
               registryMismatches_);
    if (datasetLoaded_) {
        out.FieldF("dataset poses", "%zu / %zu reproduce", datasetPosesMatched_, poseCount_);
        out.FieldF("dataset cost poses", "%zu / %zu fully bit-equal", datasetCostMatchedPoses_,
                   datasetPosesCompared_);
        out.FieldF("dataset costs", "%zu compared, %zu mismatched", datasetCostsCompared_,
                   datasetCostMismatches_);
        out.Field("dataset status", datasetStatus_);
    } else {
        out.Field("dataset", datasetStatus_);
    }
}

// ---------------------------------------------------------------------------
// Invariants -- the on-screen rows are the `--verify` rows
// ---------------------------------------------------------------------------

void CandidateSweepModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("candidate count matches provider",
            [this]() -> CheckResult {
                std::size_t expected = 0;
                if (level_ == kLevelPerPose) {
                    expected = kCandidatesPerPose;
                } else {
                    expected = (step_ % kCandidatesPerPose) + 1;
                }
                char detail[192];
                const bool providerShapes =
                    eval_.costVector.size() == kAxisCandidates &&
                    eval_.viewDepthCostVector.size() == kDepthCandidates;
                if (!providerShapes) {
                    std::snprintf(detail, sizeof(detail),
                                  "provider shapes %zu axis + %zu depth, expected %zu + %zu",
                                  eval_.costVector.size(), eval_.viewDepthCostVector.size(),
                                  kAxisCandidates, kDepthCandidates);
                    return CheckResult::Fail(detail);
                }
                if (appliedCandidates_ != expected) {
                    std::snprintf(detail, sizeof(detail),
                                  "applied %zu, step %zu of level %u requires %zu",
                                  appliedCandidates_, step_, level_, expected);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "%zu applied of %zu provider candidates",
                              appliedCandidates_, kCandidatesPerPose);
                return CheckResult::Pass(detail);
            });

    reg.Add("infinity exactly when the guard rejects",
            [this]() -> CheckResult {
                std::size_t mismatches = 0;
                std::size_t firstBad = 0;
                for (std::size_t c = 0; c < appliedCandidates_; ++c) {
                    const bool rejected = CandidateGuardRejected(c);
                    const bool infinite = !std::isfinite(CandidateCost(c));
                    if (rejected != infinite) {
                        if (mismatches == 0) firstBad = c;
                        ++mismatches;
                    }
                }
                char detail[192];
                if (mismatches != 0) {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu of %zu disagree (first candidate %zu): guard=%s cost=%s",
                                  mismatches, appliedCandidates_, firstBad,
                                  CandidateGuardRejected(firstBad) ? "reject" : "accept",
                                  FormatFloat(CandidateCost(firstBad)).c_str());
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail),
                              "all %zu applied candidates: +inf <=> guard rejects",
                              appliedCandidates_);
                return CheckResult::Pass(detail);
            });

    reg.Add("best is the argmin so far",
            [this]() -> CheckResult {
                std::size_t argmin = kNoCandidate;
                float best = std::numeric_limits<float>::infinity();
                for (std::size_t c = 0; c < appliedCandidates_; ++c) {
                    const float cost = CandidateCost(c);
                    if (cost < best) {
                        best = cost;
                        argmin = c;
                    }
                }
                if (argmin != bestSeenIndex_) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "marked #%zu, argmin is #%zu",
                                  bestSeenIndex_ + 1, argmin + 1);
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                if (argmin == kNoCandidate) {
                    std::snprintf(detail, sizeof(detail), "no finite cost among %zu candidates",
                                  appliedCandidates_);
                } else {
                    std::snprintf(detail, sizeof(detail), "best #%zu of %zu at cost %s",
                                  argmin + 1, appliedCandidates_, FormatFloat(best).c_str());
                }
                return CheckResult::Pass(detail);
            });

    if (datasetActive_) {
        reg.Add("recomputed cost == dataset costVector[k]",
                [this]() -> CheckResult {
                    const std::size_t applied =
                        std::min<std::size_t>(appliedCandidates_, kAxisCandidates);
                    std::size_t mismatches = 0;
                    std::size_t firstBad = 0;
                    for (std::size_t c = 0; c < applied; ++c) {
                        if (!SameBits(eval_.costVector[c], records_[pose_].costVector[c])) {
                            if (mismatches == 0) firstBad = c;
                            ++mismatches;
                        }
                    }
                    char detail[192];
                    if (mismatches != 0) {
                        std::snprintf(detail, sizeof(detail),
                                      "pose %zu: %zu of %zu costs differ (first k=%zu: %s vs %s)",
                                      pose_, mismatches, applied, firstBad,
                                      FormatFloat(eval_.costVector[firstBad]).c_str(),
                                      FormatFloat(records_[pose_].costVector[firstBad]).c_str());
                        return CheckResult::Fail(detail);
                    }
                    std::snprintf(detail, sizeof(detail),
                                  "pose %zu: %zu axis costs bit-equal (%zu poses, %zu costs total, "
                                  "%zu mismatches)",
                                  pose_, applied, datasetPosesCompared_, datasetCostsCompared_,
                                  datasetCostMismatches_);
                    return CheckResult::Pass(detail);
                });
    } else {
        reg.Add("dataset cost comparison not claimed",
                [this]() -> CheckResult {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "%s", datasetStatus_.c_str());
                    return CheckResult::Pass(detail);
                });
    }

    // Replaces "split-family-registry is unavailable" (2026-10-16): that check
    // passed unconditionally, and the registry had long since landed. This one
    // fails if any scored plane differs from the registry's default families.
    reg.Add("candidates == split-family registry planes",
            [this]() -> CheckResult {
                char detail[192];
                if (registryCount_ != kCandidatesPerPose) {
                    std::snprintf(detail, sizeof(detail),
                                  "registry default declares %zu candidates, E04 scores %zu",
                                  registryCount_, kCandidatesPerPose);
                    return CheckResult::Fail(detail);
                }
                if (registryMismatches_ != 0) {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu of %zu planes differ from the registry's axis + "
                                  "view_depth families",
                                  registryMismatches_, registryCompared_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail),
                              "%zu pose(s) x %zu planes bit-identical (axis %zu + view_depth %zu)",
                              registryCompared_ / kCandidatesPerPose, kCandidatesPerPose,
                              kAxisCandidates, kDepthCandidates);
                return CheckResult::Pass(detail);
            });
}

// ---------------------------------------------------------------------------
// Snapshot JSON -- deterministic: fixed key order, no timestamp, no pointer
// ---------------------------------------------------------------------------

void CandidateSweepModel::WriteSnapshotJson(std::ostream& os) const {
    const std::size_t index = CandidateIndex();
    os << "{";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"pose\": " << pose_ << ", ";
    os << "\"pose_count\": " << poseCount_ << ", ";
    os << "\"applied_candidates\": " << appliedCandidates_ << ", ";
    os << "\"candidate_index\": " << index << ", ";
    os << "\"candidate_axis\": " << CandidateAxis(index) << ", ";
    os << "\"candidate_offset\": ";
    WriteJsonFloat(os, CandidateOffset(index));
    os << ", ";
    os << "\"candidate_is_depth\": " << (CandidateIsDepth(index) ? "true" : "false") << ", ";
    os << "\"guard_rejected\": " << (CandidateGuardRejected(index) ? "true" : "false") << ", ";
    os << "\"cost\": ";
    WriteJsonFloat(os, CandidateCost(index));
    os << ", ";
    os << "\"sah_cost\": ";
    WriteJsonFloat(os, sahCost_);
    os << ", ";
    os << "\"headroom_pct\": ";
    WriteJsonFloat(os, headroomPct_);
    os << ", ";
    os << "\"valid_candidates\": " << validCount_ << ", ";
    os << "\"rejected_candidates\": " << rejectedCount_ << ", ";
    os << "\"best_seen_index\": "
       << (BestSeenValid() ? static_cast<long long>(bestSeenIndex_) : -1LL) << ", ";
    os << "\"best_seen_cost\": ";
    if (BestSeenValid()) {
        WriteJsonFloat(os, CandidateCost(bestSeenIndex_));
    } else {
        os << "null";
    }
    os << ", ";
    os << "\"dataset_loaded\": " << (datasetLoaded_ ? "true" : "false") << ", ";
    os << "\"dataset_active\": " << (datasetActive_ ? "true" : "false") << ", ";
    os << "\"dataset_poses_compared\": " << datasetPosesCompared_ << ", ";
    os << "\"dataset_poses_matched\": " << datasetPosesMatched_ << ", ";
    os << "\"dataset_cost_matched_poses\": " << datasetCostMatchedPoses_ << ", ";
    os << "\"dataset_costs_compared\": " << datasetCostsCompared_ << ", ";
    os << "\"dataset_cost_mismatches\": " << datasetCostMismatches_ << ", ";
    os << "\"split_families\": \"" << SweptFamilies() << "\", ";
    os << "\"registry_planes_compared\": " << registryCompared_ << ", ";
    os << "\"registry_plane_mismatches\": " << registryMismatches_;
    os << "}";
}

} // namespace nosp::render::example
