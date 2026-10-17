#pragma once

// E04 -- candidate scoring for ONE pose (plan_pipeline_stage_examples.md 1.2,
// row `nosp_ex_candidate_sweep`).
//
// This model is the window-free half of the example. It drives the REAL scoring
// path -- `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays`, the same
// entry point `BatchDataCollector` calls -- once per pose, and exposes the
// resulting candidate sweep one candidate at a time, so the view can slide the
// plane, colour the triangles by side, flash on a guard rejection and grow the
// cost curve point by point.
//
// STEP LEVELS
//   * level 0 "per-candidate": one step per candidate of the current pose
//     (153 axis-aligned, then 19 view-depth), across the 16 poses shown. This is
//     the level `--verify` walks, so every candidate of every pose is checked.
//   * level 1 "per-pose": one step per pose, all candidates applied at once.
//
// LIVE INVARIANTS (the same ones `--verify` evaluates)
//   * the candidate count matches what the real provider enumerates;
//   * a cost of +infinity occurs EXACTLY when the production degenerate-split
//     guard (`MeshSplitter::ValidateSplit`) rejects the candidate;
//   * the marked best candidate is the argmin over the costs computed so far;
//   * when a `.nospds` dataset whose poses match is present, every recomputed
//     cost equals that pose's record `costVector[k]` bit-for-bit;
//   * `split-family-registry` has not landed, so the model states
//     "unavailable: split-family-registry" and scores no substitute family.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::render::example {

class CandidateSweepModel final : public IStepModel, public IExampleHost {
public:
    // --- declared step levels ---------------------------------------------
    static constexpr std::uint32_t kLevelPerCandidate = 0;
    static constexpr std::uint32_t kLevelPerPose = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    // --- frozen evaluator geometry ----------------------------------------
    static constexpr std::uint32_t kGridSteps = 50;                          ///< 3 * 51 = 153 axis candidates
    static constexpr std::size_t kAxisCandidates = 3u * (kGridSteps + 1u);   ///< 153
    static constexpr std::size_t kDepthCandidates =
        static_cast<std::size_t>(nosp::spatial::kDefaultViewDepthSteps);     ///< 19
    static constexpr std::size_t kCandidatesPerPose = kAxisCandidates + kDepthCandidates;

    /// Poses compared against the dataset (plan HTP row `e04_cost_equals_dataset`).
    static constexpr std::size_t kPoseCount = 16;

    /// The dataset in `.ignore/benchmark_results/` was collected on a 5000-pose
    /// orbit; reproducing its pose `i` requires the same orbit count, because the
    /// annealed relaxation is a function of the whole point set.
    static constexpr int kOrbitPoseCount = 5000;

    /// M x M ray grid per pose: the collector's frozen default.
    static constexpr std::uint32_t kRayGrid = 64;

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
    [[nodiscard]] std::size_t PoseCount() const noexcept { return poseCount_; }
    [[nodiscard]] std::size_t AppliedCandidates() const noexcept { return appliedCandidates_; }
    [[nodiscard]] std::size_t CandidateIndex() const noexcept {
        return appliedCandidates_ == 0 ? 0 : appliedCandidates_ - 1;
    }
    [[nodiscard]] std::size_t BestSeenIndex() const noexcept { return bestSeenIndex_; }
    [[nodiscard]] bool BestSeenValid() const noexcept { return bestSeenIndex_ != kNoCandidate; }
    [[nodiscard]] const Camera3D& PoseCamera() const noexcept { return camera_; }

    /// The production plane of candidate `index` of the current pose.
    [[nodiscard]] nosp::spatial::SplitPlane CandidatePlane(std::size_t index) const noexcept;
    /// The same plane as pure drawing geometry.
    [[nodiscard]] Plane3 CandidatePlane3(std::size_t index) const noexcept;

    [[nodiscard]] float CandidateCost(std::size_t index) const noexcept;
    [[nodiscard]] bool CandidateGuardRejected(std::size_t index) const noexcept;
    [[nodiscard]] bool CandidateIsDepth(std::size_t index) const noexcept {
        return index >= kAxisCandidates;
    }
    [[nodiscard]] int CandidateAxis(std::size_t index) const noexcept;
    [[nodiscard]] float CandidateOffset(std::size_t index) const noexcept;

    [[nodiscard]] float SahCost() const noexcept { return sahCost_; }
    [[nodiscard]] float HeadroomPct() const noexcept { return headroomPct_; }
    [[nodiscard]] std::size_t ValidCandidateCount() const noexcept { return validCount_; }
    [[nodiscard]] std::size_t RejectedCandidateCount() const noexcept { return rejectedCount_; }

    // --- dataset cross-check (plan HTP row `e04_cost_equals_dataset`) ------
    [[nodiscard]] bool DatasetLoaded() const noexcept { return datasetLoaded_; }
    [[nodiscard]] bool DatasetComparisonActive() const noexcept { return datasetActive_; }
    [[nodiscard]] const std::string& DatasetPath() const noexcept { return datasetPath_; }
    [[nodiscard]] const std::string& DatasetStatus() const noexcept { return datasetStatus_; }
    [[nodiscard]] std::size_t DatasetPosesCompared() const noexcept { return datasetPosesCompared_; }
    /// Records whose POSE reproduces the reproduced orbit (checked once, at load).
    [[nodiscard]] std::size_t DatasetPosesMatched() const noexcept { return datasetPosesMatched_; }
    /// Evaluated poses whose whole 153-entry cost vector matched bit-for-bit.
    [[nodiscard]] std::size_t DatasetCostMatchedPoses() const noexcept {
        return datasetCostMatchedPoses_;
    }
    [[nodiscard]] std::size_t DatasetCostsCompared() const noexcept { return datasetCostsCompared_; }
    [[nodiscard]] std::size_t DatasetCostMismatches() const noexcept {
        return datasetCostMismatches_;
    }
    [[nodiscard]] std::uint64_t DatasetFirstMismatch() const noexcept {
        return datasetFirstMismatch_;
    }

    /// The families E04 sweeps: the split-family registry's default set
    /// (`SplitFamilyRegistry::CreateDefault`). The registry's other families
    /// (camera_frame, free_oriented, pca) are E07's.
    [[nodiscard]] static std::string_view SweptFamilies() noexcept {
        return "axis + view_depth (registry default)";
    }

    /// Registry cross-check, per evaluated pose: every candidate plane E04
    /// scores is compared bit-for-bit (normal and d) with the plane the
    /// registry's default families generate for the same camera, bounds and
    /// triangles. Counts accumulate over the poses evaluated so far.
    [[nodiscard]] std::size_t RegistryPlanesCompared() const noexcept { return registryCompared_; }
    [[nodiscard]] std::size_t RegistryPlaneMismatches() const noexcept {
        return registryMismatches_;
    }
    /// Total candidates the registry's default families declare (must be 172).
    [[nodiscard]] std::size_t RegistryCandidateCount() const noexcept { return registryCount_; }

private:
    static constexpr std::size_t kNoCandidate = static_cast<std::size_t>(-1);

    void EnsurePoseEvaluated(std::size_t pose);
    void ComputeGuardVerdicts();
    void RecomputeBestSeen();
    bool TryLoadDataset(std::string_view resolvedMeshPath);

    nosp::render::MeshData mesh_{};
    std::vector<nosp::spatial::Triangle> triangles_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    std::uint64_t seed_ = 0;

    std::vector<camera::OrbitPose> orbit_{};
    std::size_t poseCount_ = kPoseCount;

    // Current state.
    std::uint32_t level_ = kLevelPerCandidate;
    std::size_t step_ = 0;
    std::size_t pose_ = 0;
    std::size_t appliedCandidates_ = 0;
    std::size_t bestSeenIndex_ = kNoCandidate;
    Camera3D camera_{};

    // Cached evaluation of `cachedPose_` (the real evaluator's output).
    mutable std::size_t cachedPose_ = kNoCandidate;
    nosp::spatial::EvaluationResult eval_{};
    std::vector<std::uint8_t> guardRejected_{};
    std::vector<float> depthT_{};
    std::vector<std::uint8_t> depthRejected_{};
    bool depthFamilyRan_ = false;
    float sahCost_ = 0.0f;
    float headroomPct_ = 0.0f;
    std::size_t validCount_ = 0;
    std::size_t rejectedCount_ = 0;

    // Per-pose scratch, sized once in SetMesh: the per-step path allocates
    // nothing new after warm-up.
    std::vector<Ray> rays_{};
    std::vector<nosp::spatial::RayHit> hits_{};
    std::vector<std::uint32_t> scratchIndices_{};
    nosp::spatial::BuildArena arena_{};
    nosp::spatial::ViewDepthInterval depthInterval_{};

    // Dataset cross-check.
    bool datasetLoaded_ = false;
    bool datasetActive_ = false;
    std::string datasetPath_{};
    std::string datasetStatus_{};
    std::vector<nosp::spatial::DatasetRecord> records_{};
    std::vector<std::uint8_t> poseCompared_{};
    std::size_t datasetPosesCompared_ = 0;
    std::size_t datasetPosesMatched_ = 0;
    std::size_t datasetCostMatchedPoses_ = 0;
    std::size_t datasetCostsCompared_ = 0;
    std::size_t datasetCostMismatches_ = 0;
    std::uint64_t datasetFirstMismatch_ = 0;

    // Registry cross-check (see RegistryPlanesCompared).
    void CompareWithRegistry();
    std::vector<nosp::spatial::FamilyCandidate> registryCandidates_{};
    std::vector<std::uint8_t> registryPoseCompared_{};
    std::size_t registryCount_ = 0;
    std::size_t registryCompared_ = 0;
    std::size_t registryMismatches_ = 0;
};

} // namespace nosp::render::example
