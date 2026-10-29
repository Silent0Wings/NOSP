#pragma once

// E06 -- the full per-pose collection loop (plan_pipeline_stage_examples.md 1.2,
// row `nosp_ex_collection_loop`, which absorbs `collection-flow-viewer`).
//
// Window-free half of the example. Two REAL code paths are cross-checked against
// each other:
//   * the collector path: `BatchDataCollector::Collect` runs the whole per-pose
//     pipeline (orbit -> rays -> SAH baseline -> candidate sweep -> record) and
//     writes a real `.nospds` file, which is then read back with
//     `DatasetFile::Read` (which validates the payload CRC);
//   * the live path: `OrbitRig::Generate` + `ViewpointMetricProfiler::GenerateRayGrid`
//     + `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays` -- the same
//     functions `Collect` calls -- assembled into a `DatasetRecord`.
//
// The live record's authority is the criterion, not the assembly: the model
// asserts `memcmp(live, collector) == 0` for every pose (the plan's HTP row
// `e06_live_equals_collector`, 8 poses), so a mirror that drifted from the
// collector would be a red invariant, never a silent pass.
//
// STEP LEVELS
//   * level 0 "per-sub-step": rays -> SAH baseline -> candidates -> record, for
//     each pose. This is the level `--verify` walks.
//   * level 1 "per-pose": one step per pose.
//
// LIVE INVARIANTS (the same ones `--verify` evaluates)
//   * the live record memcmp-equals the record the real collector produced;
//   * the pose reconstruction round-trips to within 1e-6;
//   * the running CRC at the end equals the file's payload CRC.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class CollectionLoopModel final : public IStepModel, public IExampleHost {
public:
    static constexpr std::uint32_t kLevelPerSubStep = 0;
    static constexpr std::uint32_t kLevelPerPose = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    /// Poses compared live against the collector (HTP `e06_live_equals_collector`).
    static constexpr std::size_t kPoseCount = 8;
    static constexpr std::size_t kSubStepsPerPose = 4;
    static constexpr std::uint32_t kRayGrid = 64;
    static constexpr std::uint32_t kGridSteps = 50;

    /// The four sub-steps the plan names: rays -> SAH baseline -> candidates -> record.
    static constexpr std::size_t kSubRays = 0;
    static constexpr std::size_t kSubSahBaseline = 1;
    static constexpr std::size_t kSubCandidates = 2;
    static constexpr std::size_t kSubRecord = 3;

    // --- IStepModel -------------------------------------------------------
    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;
    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }
    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // --- IExampleHost -----------------------------------------------------
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // --- accessors used by the view and the unit test ---------------------
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] Box3 SplitBox() const noexcept;
    [[nodiscard]] const std::string& MeshFile() const noexcept { return meshFile_; }

    [[nodiscard]] std::size_t PoseIndex() const noexcept { return pose_; }
    [[nodiscard]] std::size_t PoseCount() const noexcept { return kPoseCount; }
    [[nodiscard]] std::size_t SubStepIndex() const noexcept { return subStep_; }
    [[nodiscard]] const camera::OrbitPose& Pose(std::size_t index) const noexcept {
        return poses_[index < poses_.size() ? index : poses_.size() - 1];
    }
    [[nodiscard]] const Camera3D& PoseCamera(std::size_t index) const noexcept {
        return Pose(index).camera;
    }

    [[nodiscard]] std::size_t CurrentRayCount() const noexcept { return currentRays_.size(); }
    [[nodiscard]] std::span<const Ray> CurrentRays() const noexcept { return currentRays_; }
    [[nodiscard]] std::size_t PoseRayCount(std::size_t index) const noexcept {
        return rayCounts_[index < rayCounts_.size() ? index : rayCounts_.size() - 1];
    }

    // --- collector path ---------------------------------------------------
    [[nodiscard]] bool CollectorOk() const noexcept { return collectorOk_; }
    [[nodiscard]] const std::string& CollectorError() const noexcept { return collectorError_; }
    [[nodiscard]] const std::string& OutputPath() const noexcept { return outputPath_; }
    [[nodiscard]] std::uint32_t FilePayloadCrc() const noexcept { return filePayloadCrc_; }
    [[nodiscard]] std::size_t CollectorRecordCount() const noexcept {
        return collectorRecords_.size();
    }

    // --- live path --------------------------------------------------------
    [[nodiscard]] bool PoseEvaluated(std::size_t index) const noexcept {
        return index < poseEvaluated_.size() && poseEvaluated_[index] != 0;
    }
    [[nodiscard]] bool PoseAssembled(std::size_t index) const noexcept {
        return index < poseAssembled_.size() && poseAssembled_[index] != 0;
    }
    [[nodiscard]] bool PoseByteIdentical(std::size_t index) const noexcept {
        return index < poseIdentical_.size() && poseIdentical_[index] != 0;
    }
    [[nodiscard]] const nosp::spatial::DatasetRecord* LiveRecord(std::size_t index) const noexcept {
        if (index >= liveRecords_.size()) return nullptr;
        return PoseWritten(index) ? &liveRecords_[index] : nullptr; // written at THIS step
    }
    [[nodiscard]] const nosp::spatial::DatasetRecord* ReplayRecord(
        std::size_t index) const noexcept {
        if (index >= collectorRecords_.size()) return nullptr;
        return &collectorRecords_[index];
    }
    [[nodiscard]] float PoseSahCost(std::size_t index) const noexcept;
    [[nodiscard]] std::size_t PoseValidCandidates(std::size_t index) const noexcept;
    /// Candidates actually scored per pose: the axis grid (153) plus the
    /// view-depth family (19) = 172. `PoseValidCandidates` counts over these.
    [[nodiscard]] std::size_t PoseScoredCandidates() const noexcept {
        return nosp::spatial::kCandidateCount + nosp::spatial::kDefaultViewDepthSteps;
    }
    /// The pose's best axis plane (the record's bestAxis/bestT/bestCost), once
    /// this step has reached the candidate scoring; false before that.
    [[nodiscard]] bool PoseBest(std::size_t index, int& axis, float& t, float& cost) const noexcept;
    /// E06 table `depth` column for one written record: "dep" when the
    /// view-depth family's best plane saves more vs SAH than the axis plane,
    /// "axi" when it saves less, "tie" when exactly equal, and "n/a" when the
    /// record carries no view-depth label (the schema's default values). Three
    /// characters, because the table's 960 px width fits no more.
    [[nodiscard]] static std::string_view DepthVerdict(
        const nosp::spatial::DatasetRecord& rec) noexcept {
        const bool labelled = rec.viewDepthBestDistance != 0.0f || rec.viewDepthBestT != 0.5f;
        if (!labelled) return "n/a";
        if (rec.viewDepthHeadroomPct > rec.headroomPct) return "dep";
        if (rec.viewDepthHeadroomPct < rec.headroomPct) return "axi";
        return "tie";
    }
    [[nodiscard]] std::size_t PoseCandidateCount() const noexcept {
        return nosp::spatial::kCandidateCount;
    }

    [[nodiscard]] std::size_t PosesCompleted() const noexcept { return posesCompleted_; }
    /// Pose `index`'s record has been written AT THE CURRENT STEP (a function of
    /// the step, unlike the PoseAssembled cache, which remembers history).
    [[nodiscard]] bool PoseWritten(std::size_t index) const noexcept {
        return index < posesCompleted_;
    }
    [[nodiscard]] std::size_t RecordsCompared() const noexcept { return recordsCompared_; }
    [[nodiscard]] std::size_t RecordsIdentical() const noexcept { return recordsIdentical_; }
    [[nodiscard]] std::uint32_t RunningCrc() const noexcept { return runningCrc_; }
    [[nodiscard]] bool CrcComplete() const noexcept { return posesCompleted_ == kPoseCount; }
    [[nodiscard]] bool CrcMatchesFile() const noexcept { return runningCrc_ == filePayloadCrc_; }
    [[nodiscard]] float MaxReconstructionError() const noexcept { return maxReconstructionError_; }
    [[nodiscard]] std::size_t PoseReconstructionsChecked() const noexcept {
        return reconstructionsChecked_;
    }

    // --- replay of a pre-existing dataset (the "parity badge" source) ------
    /// `--dataset PATH`: replay (read back, payload CRC checked) THIS .nospds
    /// instead of the default `.ignore/benchmark_results/bunny_dataset_5000.nospds`
    /// (section-i-examples-closure-gate, artifact-overrides). Call before
    /// `SetMesh`. With an override, a missing / unreadable / CRC-bad file makes
    /// `SetMesh` return false (the shell exits 2, kExitMeshUnavailable) and never
    /// falls back to the default; without one nothing changes.
    void SetDatasetOverride(std::string path) { datasetOverride_ = std::move(path); }
    [[nodiscard]] const std::string& DatasetOverride() const noexcept { return datasetOverride_; }
    [[nodiscard]] const std::string& ReplayDatasetPath() const noexcept {
        return replayDatasetPath_;
    }
    [[nodiscard]] bool ReplayDatasetLoaded() const noexcept { return replayDatasetLoaded_; }
    [[nodiscard]] std::size_t ReplayDatasetRecords() const noexcept {
        return replayDatasetRecords_;
    }
    [[nodiscard]] std::uint32_t ReplayDatasetCrc() const noexcept { return replayDatasetCrc_; }
    [[nodiscard]] const std::string& ReplayDatasetStatus() const noexcept {
        return replayDatasetStatus_;
    }

private:
    void EnsureRays(std::size_t pose);
    void EnsurePoseEvaluated(std::size_t pose);
    void EnsurePoseAssembled(std::size_t pose);
    void RefreshWritten(std::size_t written);
    [[nodiscard]] bool ReachedAtThisStep(std::size_t index, std::size_t sub) const noexcept;
    bool RunCollector(std::string_view resolvedMeshPath);
    void LoadReplayDataset();

    nosp::render::MeshData mesh_{};
    std::vector<nosp::spatial::Triangle> triangles_{};
    std::string meshFile_{};
    std::string meshPathResolved_{};
    BoundingBox bounds_{};
    std::uint64_t seed_ = 0;

    std::vector<camera::OrbitPose> poses_{};
    std::vector<std::size_t> rayCounts_{};

    // Collector path.
    bool collectorOk_ = false;
    std::string collectorError_{};
    std::string outputPath_{};
    std::uint32_t filePayloadCrc_ = 0;
    std::vector<nosp::spatial::DatasetRecord> collectorRecords_{};

    // Live path.
    std::vector<nosp::spatial::DatasetRecord> liveRecords_{};
    std::vector<std::uint8_t> poseEvaluated_{};
    std::vector<std::uint8_t> poseAssembled_{};
    std::vector<std::uint8_t> poseIdentical_{};
    std::vector<nosp::spatial::EvaluationResult> evalCache_{};
    std::vector<Ray> currentRays_{};
    std::size_t raysPose_ = static_cast<std::size_t>(-1);
    std::vector<nosp::spatial::RayHit> hits_{};
    std::vector<std::uint32_t> scratchIndices_{};
    nosp::spatial::BuildArena arena_{};

    std::size_t posesCompleted_ = 0;
    std::size_t recordsCompared_ = 0;
    std::size_t recordsIdentical_ = 0;
    std::uint32_t runningCrc_ = 0;
    float maxReconstructionError_ = 0.0f;
    std::size_t reconstructionsChecked_ = 0;

    // Replayed pre-existing dataset.
    std::string datasetOverride_{};
    std::string replayDatasetPath_{};
    std::string replayDatasetStatus_{ "not checked"};
    bool replayDatasetLoaded_ = false;
    std::size_t replayDatasetRecords_ = 0;
    std::uint32_t replayDatasetCrc_ = 0;

    std::uint32_t level_ = kLevelPerSubStep;
    std::size_t step_ = 0;
    std::size_t pose_ = 0;
    std::size_t subStep_ = 0;
};

} // namespace nosp::render::example
