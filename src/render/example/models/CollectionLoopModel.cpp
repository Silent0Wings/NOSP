// CollectionLoopModel -- see
// include/nosp/render/example/models/CollectionLoopModel.hpp.
//
// The collector path and the live path are BOTH real:
//   * `BatchDataCollector::Collect` runs the production per-pose loop and writes
//     a `.nospds` file, which `DatasetFile::Read` reads back (validating the
//     payload CRC);
//   * the live record is rebuilt from `OrbitRig::Generate` +
//     `ViewpointMetricProfiler::GenerateRayGrid` +
//     `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`.
// The pose encoder below mirrors the collector's own `MakePoseRecord` byte for
// byte; the `memcmp` invariant is what holds it to that, so a drifted mirror can
// only ever fail loudly.

#include "nosp/render/example/models/CollectionLoopModel.hpp"
#include "nosp/camera/CameraQuaternion.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/spatial/BatchDataCollector.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <system_error>
#include <limits>
#include <ostream>
#include <string_view>

namespace nosp::render::example {
namespace {

using nosp::spatial::DatasetGenConfig;
using nosp::spatial::DatasetHeader;
using nosp::spatial::DatasetRecord;
using nosp::spatial::EvaluationResult;
using nosp::spatial::EvaluatorConfig;
using nosp::spatial::Triangle;

/// Byte-for-byte mirror of `BatchDataCollector.cpp`'s `MakePoseRecord` (the
/// collector's frozen datagen pose convention): dir = normalize(target -
/// position), yaw = atan2(dir.z, dir.x), pitch = asin(dir.y),
/// q = Ry(yaw) * Rx(pitch) canonicalised to qw >= 0. Pure double math.
CameraPoseRecord MakePoseRecord(const Camera3D& camera, std::uint32_t id) {
    return nosp::camera::MakePoseRecordWith(camera, id,
                                           nosp::camera::PoseQuatConvention::DirectionYawPitch);
}

/// Largest absolute component difference of two world points.
float PointError(const Vector3& a, const Vector3& b) {
    return std::max({ std::fabs(a.x - b.x), std::fabs(a.y - b.y), std::fabs(a.z - b.z) });
}

/// Reconstruct position and view direction from the record's own fields and
/// report the worst component error of the round trip (position, quaternion
/// re-encode, direction). The tolerances the invariant uses are on this value.
float ReconstructionError(const CameraPoseRecord& rec, const Camera3D& camera) {
    float error = PointError(Vector3{ rec.posX, rec.posY, rec.posZ }, camera.position);

    // Decode: q = (w, x, y, z) with w = cy*cp, x = cy*sp, y = wy*cp, z = -wy*sp,
    // so y/w = tan(yaw/2) and x/w = tan(pitch/2). `z` is redundant with (w, x, y)
    // under this encoding (it is the canonicalised product), so it is not decoded.
    const double w = double(rec.rotW);
    const double x = double(rec.rotX);
    const double y = double(rec.rotY);
    const double yaw = 2.0 * std::atan2(y, w);
    const double pitch = 2.0 * std::atan2(x, w);

    const double cy = std::cos(yaw * 0.5);
    const double sy = std::sin(yaw * 0.5);
    const double cp = std::cos(pitch * 0.5);
    const double sp = std::sin(pitch * 0.5);
    double qw = cy * cp;
    double qx = cy * sp;
    double qy = sy * cp;
    double qz = -sy * sp;
    if (qw < 0.0) {
        qw = -qw;
        qx = -qx;
        qy = -qy;
        qz = -qz;
    }
    error = std::max({ error, std::fabs(float(qw) - rec.rotW), std::fabs(float(qx) - rec.rotX),
                       std::fabs(float(qy) - rec.rotY), std::fabs(float(qz) - rec.rotZ) });

    // Direction from the decoded angles versus the camera's actual forward.
    const Vector3 decoded{ float(std::cos(pitch) * std::cos(yaw)), float(std::sin(pitch)),
                           float(std::cos(pitch) * std::sin(yaw)) };
    const double ax = double(camera.target.x) - double(camera.position.x);
    const double ay = double(camera.target.y) - double(camera.position.y);
    const double az = double(camera.target.z) - double(camera.position.z);
    const double aLen = std::sqrt(ax * ax + ay * ay + az * az);
    const Vector3 actual{ (aLen > 1e-12) ? float(ax / aLen) : 0.0f,
                          (aLen > 1e-12) ? float(ay / aLen) : 0.0f,
                          (aLen > 1e-12) ? float(az / aLen) : -1.0f };
    error = std::max(error, PointError(decoded, actual));
    return error;
}

/// Fixed-precision float formatting for the snapshot JSON.
std::string FormatFloat(float value) {
    if (!std::isfinite(value)) return "null";
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", static_cast<double>(value));
    return buffer;
}

std::string ResolveOutputPath() {
    const char* env = std::getenv("NOSP_COLLECTION_LOOP_OUT");
    if (env != nullptr && *env != '\0') return env;
    // Inside the canonical build tree. The old default, "build-d/...", recreated
    // a root build-* folder on every run from the repository root (AGENTS.md
    // rule 6; found by dispatch-debris-cleanup `re-inventory`, 2026-10-15).
    return "build/e06_live/collection_loop.nospds";
}

} // namespace

// ---------------------------------------------------------------------------
// IStepModel
// ---------------------------------------------------------------------------

std::size_t CollectionLoopModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerPose) return kPoseCount;
    if (level == kLevelPerSubStep) return kPoseCount * kSubStepsPerPose;
    return 0;
}

std::string_view CollectionLoopModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerPose) ? std::string_view("per-pose")
                                    : std::string_view("per-sub-step");
}

void CollectionLoopModel::Reset() {
    level_ = kLevelPerSubStep;
    step_ = 0;
    pose_ = 0;
    subStep_ = 0;
    raysPose_ = static_cast<std::size_t>(-1);
    // The per-pose evaluations and assembled records survive a Reset: they are
    // deterministic functions of the (mesh, poses, collector config), so keeping
    // them cannot make a replay from here differ, and re-running the collector
    // would be pointless and slow.
}

void CollectionLoopModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    std::size_t pose = 0;
    std::size_t sub = kSubRecord;
    if (level == kLevelPerSubStep) {
        pose = k / kSubStepsPerPose;
        sub = k % kSubStepsPerPose;
    } else {
        pose = k;
    }
    if (pose >= kPoseCount) pose = kPoseCount - 1;
    pose_ = pose;
    subStep_ = sub;

    EnsureRays(pose);
    if (sub >= kSubSahBaseline) EnsurePoseEvaluated(pose);

    // Records written at this step: every earlier pose, plus this one once its
    // record sub-step is reached. A function of (level, k) only -- the model is
    // Rewindable, so the player jumps here directly. The counters and the CRC
    // chain used to grow with whatever had been visited: a jump (End, a level
    // switch, --start-step) showed "0/8 records chained" at the last step, and
    // stepping back kept "8/8" while showing pose 3 (found 2026-10-17).
    const std::size_t written = pose + (sub >= kSubRecord ? 1u : 0u);
    for (std::size_t p = 0; p < written; ++p) EnsurePoseAssembled(p);
    RefreshWritten(written);
}

std::int64_t CollectionLoopModel::CanonicalIndexOf(std::uint32_t level,
                                                   std::size_t k) const noexcept {
    if (level == kLevelPerPose) return static_cast<std::int64_t>(k);
    return static_cast<std::int64_t>(k / kSubStepsPerPose);
}

StepInfo CollectionLoopModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerPose) {
        return StepInfo{ "collection loop", "BatchDataCollector::Collect (one pose)", level };
    }
    return StepInfo{ "collection loop",
                     "BatchDataCollector::Collect <-> EvaluateViewpointWithCachedRays", level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

Box3 CollectionLoopModel::SplitBox() const noexcept {
    return Box3{ Vec3{ bounds_.min.x, bounds_.min.y, bounds_.min.z },
                 Vec3{ bounds_.max.x, bounds_.max.y, bounds_.max.z } };
}

bool CollectionLoopModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    if (mesh.Empty()) return false;
    mesh_ = std::move(mesh);
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    meshPathResolved_ = std::string(resolvedPath);
    triangles_ = mesh_.triangles;
    bounds_ = mesh_.bounds;

    camera::OrbitParams params{};
    params.count = static_cast<int>(kPoseCount);
    params.radius = 0.0f;
    params.fovyDeg = 45.0f;
    poses_ = camera::OrbitRig::Generate(bounds_, params);
    if (poses_.size() != kPoseCount) return false;

    rayCounts_.assign(kPoseCount, 0);
    poseEvaluated_.assign(kPoseCount, 0);
    poseAssembled_.assign(kPoseCount, 0);
    poseIdentical_.assign(kPoseCount, 0);
    liveRecords_.assign(kPoseCount, DatasetRecord{});
    evalCache_.assign(kPoseCount, EvaluationResult{});
    scratchIndices_.resize(triangles_.size());
    arena_.Reserve(static_cast<std::uint32_t>(triangles_.size()));

    posesCompleted_ = 0;
    recordsCompared_ = 0;
    recordsIdentical_ = 0;
    runningCrc_ = 0;
    maxReconstructionError_ = 0.0f;
    reconstructionsChecked_ = 0;

    collectorOk_ = RunCollector(resolvedPath);
    LoadReplayDataset();
    if (!datasetOverride_.empty() && !replayDatasetLoaded_) {
        // An explicit --dataset is never replaced by the default (exit 2 via the shell).
        std::fprintf(stderr, "collection_loop: --dataset '%s': %s (no fallback to the default dataset)\n",
                     datasetOverride_.c_str(), replayDatasetStatus_.c_str());
        return false;
    }
    Reset();
    return true;
}

void CollectionLoopModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    Reset();
}

// ---------------------------------------------------------------------------
// Collector path
// ---------------------------------------------------------------------------

bool CollectionLoopModel::RunCollector(std::string_view resolvedMeshPath) {
    collectorOk_ = false;
    collectorError_.clear();
    collectorRecords_.clear();
    filePayloadCrc_ = 0;
    outputPath_ = ResolveOutputPath();

    DatasetGenConfig config{};
    config.viewCount = static_cast<std::uint32_t>(kPoseCount);
    config.gridSteps = kGridSteps; // schema v2 requires exactly 50
    config.orbitRadius = 0.0f;
    config.fovyDeg = 45.0f;
    config.aspectRatio = 1.0f;
    config.rayGrid = kRayGrid;
    config.threadCount = 0; // hardware concurrency; output is thread-count independent
    config.checkpointEvery = 16;
    config.outputPath = outputPath_;
    config.resume = false;
    config.seed = 1337;
    config.tool = "nosp_ex_collection_loop";
    config.meshPath = std::string(resolvedMeshPath);
    std::string shaError;
    std::string sha;
    if (!resolvedMeshPath.empty() &&
        nosp::spatial::ComputeFileSha256Hex(config.meshPath, sha, &shaError)) {
        config.meshSha256 = sha;
    }

    const nosp::spatial::CollectStats stats =
        nosp::spatial::BatchDataCollector::Collect(config, triangles_, nullptr);
    if (!stats.ok) {
        collectorError_ = stats.errorMessage;
        return false;
    }

    DatasetHeader header{};
    std::string readError;
    if (!nosp::spatial::DatasetFile::Read(outputPath_, header, collectorRecords_, &readError)) {
        collectorError_ = "read back failed: " + readError;
        return false;
    }
    filePayloadCrc_ = header.payloadCrc32;
    if (header.payloadCrc32 != stats.crc32) {
        collectorError_ = "file CRC 0x" + std::to_string(header.payloadCrc32) +
                          " != CollectStats CRC 0x" + std::to_string(stats.crc32);
        return false;
    }
    if (collectorRecords_.size() != kPoseCount) {
        collectorError_ = "collector wrote " + std::to_string(collectorRecords_.size()) +
                          " records, expected " + std::to_string(kPoseCount);
        return false;
    }

    // Pose reconstruction round trip on the collector's own records.
    for (std::size_t p = 0; p < kPoseCount; ++p) {
        const float error = ReconstructionError(collectorRecords_[p].pose, poses_[p].camera);
        maxReconstructionError_ = std::max(maxReconstructionError_, error);
        ++reconstructionsChecked_;
    }

    collectorOk_ = true;
    return true;
}

// ---------------------------------------------------------------------------
// Live path
// ---------------------------------------------------------------------------

void CollectionLoopModel::EnsureRays(std::size_t pose) {
    if (raysPose_ == pose && !currentRays_.empty()) return;
    const camera::OrbitPose& orbitPose = poses_[pose];
    camera::ViewpointMetricProfiler::GenerateRayGrid(orbitPose.camera, kRayGrid, 1.0f,
                                                     currentRays_, 0);
    raysPose_ = pose;
    rayCounts_[pose] = currentRays_.size();
}

void CollectionLoopModel::EnsurePoseEvaluated(std::size_t pose) {
    if (poseEvaluated_[pose] != 0) return;
    EnsureRays(pose);
    hits_.assign(currentRays_.size(), nosp::spatial::RayHit{});

    EvaluatorConfig config{};
    config.stepCount = kGridSteps;
    config.rayGridResolution = kRayGrid;
    config.aspectRatio = 1.0f;

    evalCache_[pose] = nosp::spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
        triangles_, poses_[pose].camera, bounds_, currentRays_, hits_, scratchIndices_, arena_,
        config);
    poseEvaluated_[pose] = 1;
}

void CollectionLoopModel::EnsurePoseAssembled(std::size_t pose) {
    if (poseAssembled_[pose] != 0) return;
    EnsurePoseEvaluated(pose);

    EvaluationResult& result = evalCache_[pose];
    DatasetRecord rec{};
    rec.pose = MakePoseRecord(poses_[pose].camera, static_cast<std::uint32_t>(pose));
    rec.bestAxis = static_cast<std::uint32_t>(result.bestSplit.axis);
    rec.bestT = result.bestSplit.offset;
    rec.bestCost = result.bestSplit.cost;
    rec.sahCost = result.sahCost;
    rec.headroomPct = result.headroomPct;
    rec.nearTie = result.nearTie ? 1u : 0u;
    if (result.costVector.size() == nosp::spatial::kCandidateCount) {
        std::memcpy(rec.costVector, result.costVector.data(),
                    nosp::spatial::kCandidateCount * sizeof(float));
    }
    if (result.viewDepthValid) {
        rec.viewDepthBestT = result.viewDepthBestT;
        rec.viewDepthBestDistance = result.viewDepthBestDistance;
        rec.viewDepthHeadroomPct = result.viewDepthHeadroomPct;
    }
    liveRecords_[pose] = rec;
    poseAssembled_[pose] = 1;
    // Byte parity with the collector's record is a property of the record, so
    // it is cached with it; the COUNTS are derived per step (RefreshWritten).
    poseIdentical_[pose] =
        (pose < collectorRecords_.size() &&
         std::memcmp(&liveRecords_[pose], &collectorRecords_[pose], sizeof(DatasetRecord)) == 0)
            ? 1u
            : 0u;
}

void CollectionLoopModel::RefreshWritten(std::size_t written) {
    // The collector chains CRC32 over the records in ascending viewId order, so
    // the running CRC is the chain over the records written so far.
    written = std::min(written, kPoseCount);
    runningCrc_ = 0;
    recordsIdentical_ = 0;
    for (std::size_t p = 0; p < written; ++p) {
        runningCrc_ = nosp::spatial::ComputeCRC32(&liveRecords_[p], sizeof(DatasetRecord),
                                                  runningCrc_);
        if (poseIdentical_[p] != 0) ++recordsIdentical_;
    }
    recordsCompared_ = written;
    posesCompleted_ = written;
}

bool CollectionLoopModel::ReachedAtThisStep(std::size_t index, std::size_t sub) const noexcept {
    // Earlier poses are complete; the current pose has reached `sub` iff the
    // step's sub-step has. A function of the step, not of the visit history.
    return index < pose_ || (index == pose_ && subStep_ >= sub);
}

float CollectionLoopModel::PoseSahCost(std::size_t index) const noexcept {
    if (index >= evalCache_.size() || poseEvaluated_[index] == 0) return 0.0f;
    if (!ReachedAtThisStep(index, kSubSahBaseline)) return 0.0f;
    return evalCache_[index].sahCost;
}

bool CollectionLoopModel::PoseBest(std::size_t index, int& axis, float& t,
                                   float& cost) const noexcept {
    if (index >= evalCache_.size() || poseEvaluated_[index] == 0) return false;
    if (!ReachedAtThisStep(index, kSubCandidates)) return false;
    const auto& best = evalCache_[index].bestSplit;
    if (!std::isfinite(best.cost)) return false;
    axis = best.axis;
    t = best.offset;
    cost = best.cost;
    return true;
}

std::size_t CollectionLoopModel::PoseValidCandidates(std::size_t index) const noexcept {
    if (index >= evalCache_.size() || poseEvaluated_[index] == 0) return 0;
    if (!ReachedAtThisStep(index, kSubCandidates)) return 0;
    std::size_t valid = 0;
    for (float cost : evalCache_[index].costVector) {
        if (std::isfinite(cost)) ++valid;
    }
    for (float cost : evalCache_[index].viewDepthCostVector) {
        if (std::isfinite(cost)) ++valid;
    }
    return valid;
}

// ---------------------------------------------------------------------------
// Replay of a pre-existing dataset
// ---------------------------------------------------------------------------

void CollectionLoopModel::LoadReplayDataset() {
    replayDatasetLoaded_ = false;
    replayDatasetRecords_ = 0;
    replayDatasetCrc_ = 0;
    if (!datasetOverride_.empty()) {
        replayDatasetPath_ = datasetOverride_;
        std::error_code ec;
        if (!std::filesystem::is_regular_file(replayDatasetPath_, ec)) {
            replayDatasetStatus_ = "file not found";
            return;
        }
    } else {
        replayDatasetPath_ = nosp::render::ResolveAssetPath(
            ".ignore/benchmark_results/bunny_dataset_5000.nospds");
    }
    if (replayDatasetPath_.empty()) {
        replayDatasetStatus_ = "not present";
        return;
    }
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string error;
    if (!nosp::spatial::DatasetFile::Read(replayDatasetPath_, header, records, &error)) {
        replayDatasetStatus_ = "unreadable: " + error;
        return;
    }
    replayDatasetLoaded_ = true;
    replayDatasetRecords_ = records.size();
    replayDatasetCrc_ = header.payloadCrc32;
    char status[192];
    // Short enough for one status row (it ended in "..." at 52 chars).
    std::snprintf(status, sizeof(status), "replay: %zu records, CRC 0x%08X ok",
                  records.size(), header.payloadCrc32);
    replayDatasetStatus_ = status;
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void CollectionLoopModel::Narrate(NarrationSink& out) const {
    static const char* kSubNames[kSubStepsPerPose] = { "rays", "sah baseline", "candidates",
                                                       "record" };
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.FieldF("pose", "%zu / %zu", pose_ + 1, kPoseCount); // 1-based, like the panel
    out.FieldF("sub-step", "%s (%zu/%zu)", kSubNames[subStep_ < kSubStepsPerPose ? subStep_ : 0],
               subStep_ + 1, kSubStepsPerPose);
    out.FieldF("rays", "%zu (%ux%u)", CurrentRayCount(), kRayGrid, kRayGrid);
    out.Field("state", ReachedAtThisStep(pose_, kSubRecord)
                           ? "record written"
                           : (ReachedAtThisStep(pose_, kSubSahBaseline) ? "evaluated" : "rays only"));
    out.FieldF("sah cost", "%.3f", static_cast<double>(PoseSahCost(pose_)));
    // Over the 172 candidates scored (153 axis + 19 view-depth); it printed
    // "/ 153", the axis grid alone, while counting both families.
    out.FieldF("valid candidates", "%zu / %zu", PoseValidCandidates(pose_),
               PoseScoredCandidates());
    if (const DatasetRecord* live = LiveRecord(pose_)) {
        out.FieldF("record pose id", "%u", live->pose.viewpointId);
        out.FieldF("record best axis / t", "%u / %.4f", live->bestAxis,
                   static_cast<double>(live->bestT));
        out.FieldF("record best cost", "%.4f", static_cast<double>(live->bestCost));
        out.FieldF("record sah cost", "%.4f", static_cast<double>(live->sahCost));
        out.FieldF("record near tie", "%s", live->nearTie ? "yes" : "no");
        out.FieldF("record depth valid", "%s",
                   (live->viewDepthBestDistance != 0.0f || live->viewDepthBestT != 0.5f) ? "yes"
                                                                                         : "no");
        out.Field("record depth vs axis", DepthVerdict(*live));
    } else {
        out.Field("record fields", "not written yet");
    }
    out.FieldF("record parity", "%zu / %zu byte-identical", RecordsIdentical(), recordsCompared_);
    out.FieldF("running crc", "0x%08X", RunningCrc());
    out.FieldF("file payload crc", "0x%08X", FilePayloadCrc());
    out.FieldF("poses completed", "%zu / %zu", posesCompleted_, kPoseCount);
    out.FieldF("pose reconstruction error", "%.3g", static_cast<double>(maxReconstructionError_));
    out.Field("collector", collectorOk_ ? "ok (BatchDataCollector::Collect)" : "FAILED");
    out.Field("output", outputPath_);
    out.Field("replay source", replayDatasetStatus_);
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void CollectionLoopModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("collector produced the records",
            [this]() -> CheckResult {
                if (!collectorOk_) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "BatchDataCollector::Collect failed: %s",
                                  collectorError_.c_str());
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%zu records, payload CRC 0x%08X",
                              collectorRecords_.size(), filePayloadCrc_);
                return CheckResult::Pass(detail);
            });

    reg.Add("live record memcmp-equals collector record",
            [this]() -> CheckResult {
                char detail[192];
                if (recordsIdentical_ != recordsCompared_) {
                    std::snprintf(detail, sizeof(detail), "%zu/%zu poses byte-identical",
                                  recordsIdentical_, recordsCompared_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "%zu/%zu poses byte-identical (%zu bytes each)",
                              recordsIdentical_, recordsCompared_, sizeof(DatasetRecord));
                return CheckResult::Pass(detail);
            });

    reg.Add("pose reconstruction round-trips within 1e-6",
            [this]() -> CheckResult {
                char detail[192];
                if (reconstructionsChecked_ == 0) {
                    std::snprintf(detail, sizeof(detail), "no pose was reconstructable");
                    return CheckResult::Fail(detail);
                }
                if (!(maxReconstructionError_ <= 1e-6f)) {
                    std::snprintf(detail, sizeof(detail),
                                  "max error %.9g over %zu poses exceeds 1e-6",
                                  static_cast<double>(maxReconstructionError_),
                                  reconstructionsChecked_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "max error %.3g over %zu poses <= 1e-6",
                              static_cast<double>(maxReconstructionError_),
                              reconstructionsChecked_);
                return CheckResult::Pass(detail);
            });

    reg.Add("running CRC equals the file CRC",
            [this]() -> CheckResult {
                char detail[192];
                if (!CrcComplete()) {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu/%zu records chained, running CRC 0x%08X (file 0x%08X)",
                                  posesCompleted_, kPoseCount, runningCrc_, filePayloadCrc_);
                    return CheckResult::NotApplicable(detail);
                }
                if (runningCrc_ != filePayloadCrc_) {
                    std::snprintf(detail, sizeof(detail), "running 0x%08X != file 0x%08X",
                                  runningCrc_, filePayloadCrc_);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "0x%08X over all %zu records", runningCrc_,
                              kPoseCount);
                return CheckResult::Pass(detail);
            });

    reg.Add("existing dataset verifies",
            [this]() -> CheckResult {
                char detail[192];
                if (!replayDatasetLoaded_) {
                    std::snprintf(detail, sizeof(detail), "bunny_dataset_5000.nospds: %s",
                                  replayDatasetStatus_.c_str());
                    if (replayDatasetStatus_ == "not present") return CheckResult::Pass(detail);
                    return CheckResult::Fail(detail);
                }
                std::snprintf(detail, sizeof(detail), "%s", replayDatasetStatus_.c_str());
                return CheckResult::Pass(detail);
            });
}

// ---------------------------------------------------------------------------
// Snapshot JSON
// ---------------------------------------------------------------------------

void CollectionLoopModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"mesh_file\": \"" << meshFile_ << "\", ";
    os << "\"mesh_triangles\": " << triangles_.size() << ", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"pose\": " << pose_ << ", ";
    os << "\"pose_count\": " << kPoseCount << ", ";
    os << "\"sub_step\": " << subStep_ << ", ";
    os << "\"rays\": " << CurrentRayCount() << ", ";
    os << "\"sah_cost\": " << FormatFloat(PoseSahCost(pose_)) << ", ";
    os << "\"valid_candidates\": " << PoseValidCandidates(pose_) << ", ";
    os << "\"candidate_count\": " << PoseCandidateCount() << ", ";
    os << "\"collector_ok\": " << (collectorOk_ ? "true" : "false") << ", ";
    os << "\"records_compared\": " << recordsCompared_ << ", ";
    os << "\"records_identical\": " << recordsIdentical_ << ", ";
    os << "\"poses_completed\": " << posesCompleted_ << ", ";
    os << "\"running_crc\": " << runningCrc_ << ", ";
    os << "\"file_payload_crc\": " << filePayloadCrc_ << ", ";
    os << "\"max_reconstruction_error\": ";
    {
        char buffer[64];
        std::snprintf(buffer, sizeof(buffer), "%.9g",
                      static_cast<double>(maxReconstructionError_));
        os << buffer;
    }
    os << ", ";
    os << "\"replay_dataset_loaded\": " << (replayDatasetLoaded_ ? "true" : "false") << ", ";
    os << "\"replay_dataset_records\": " << replayDatasetRecords_ << ", ";
    os << "\"replay_dataset_crc\": " << replayDatasetCrc_ << ", ";
    os << "\"pose_parity\": [";
    for (std::size_t p = 0; p < kPoseCount; ++p) {
        if (p != 0) os << ", ";
        os << (PoseByteIdentical(p) ? "true" : "false");
    }
    os << "]";
    os << "}";
}

} // namespace nosp::render::example
