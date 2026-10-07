#pragma once

// E07 -- split families side by side (plan_pipeline_stage_examples.md 1.2, row
// `nosp_ex_split_gallery`, which absorbs the planned `split-gallery-viewer`).
//
// This model is the window-free half of the example. It drives the REAL scoring
// path for one orbit pose at a time -- `OptimalSliceEvaluator::
// EvaluateViewpointWithCachedRays`, the same entry point `BatchDataCollector`
// calls -- and exposes the resulting candidate sweep so the view can draw a
// ranking bar, a candidate scrubber and the view-depth forward-slide panel.
//
// THE FAMILY GALLERY IS HONESTLY UNAVAILABLE. The `split-family-registry`
// backlog entry (`.ignore/todo/todo.md`) has not landed: there is no
// `ISplitFamily` interface and no registry to enumerate, so this example
// registers ZERO families, draws ZERO tiles and states
// "unavailable: split-family-registry" instead of substituting a stand-in
// family. `SplitFamilyCount()` is 0 and `Tiles()` is empty by construction --
// there is no code path that could fabricate a tile.
//
// STEP LEVELS
//   * level 0 "per-pose": one step per shown orbit pose (16), each step scoring
//     all 153 axis-aligned + 19 view-depth candidates of that pose with the real
//     evaluator. This is the level `--verify` walks.
//   * level 1 "per-family": the family gallery level. With no registry there is
//     exactly ONE thing to show -- that there are no families -- so this level
//     has exactly one step and it reports the unavailable state.
//
// LIVE INVARIANTS (the same ones `--verify` evaluates)
//   * no substitute family is drawn: the registry reports 0 families and 0 tiles;
//   * the candidate ranking is sorted ascending by cost;
//   * the marked best candidate is the argmin over the pose's candidates;
//   * the best candidate's plane quad has every vertex on the plane and inside
//     the scene box (`ClipPlaneQuadToAabb`).

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class SplitGalleryModel final : public IStepModel, public IExampleHost {
public:
    // --- declared step levels ---------------------------------------------
    static constexpr std::uint32_t kLevelPerPose = 0;
    static constexpr std::uint32_t kLevelPerFamily = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    // --- frozen evaluator geometry (the collector's defaults) -------------
    static constexpr std::uint32_t kGridSteps = 50;                        ///< 3 * 51 = 153 axis candidates
    static constexpr std::size_t kAxisCandidates = 3u * (kGridSteps + 1u);  ///< 153
    static constexpr std::size_t kDepthCandidates =
        static_cast<std::size_t>(nosp::spatial::kDefaultViewDepthSteps);    ///< 19
    static constexpr std::size_t kCandidatesPerPose = kAxisCandidates + kDepthCandidates;

    /// Poses shown as gallery steps. The orbit is the real relaxed 5000-pose
    /// orbit the canonical dataset was collected on; the first 16 poses are the
    /// steps, so the example does not need a second orbit parameterisation.
    static constexpr std::size_t kPoseCount = 16;
    static constexpr int kOrbitPoseCount = 5000;

    /// M x M ray grid per pose: the collector's frozen default.
    static constexpr std::uint32_t kRayGrid = 64;

    /// Families the `split-family-registry` entry would register. Zero because
    /// the entry has not landed; the number is a property, never a choice.
    static constexpr std::size_t kSplitFamilyCount = 0;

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

    // --- the honest dependency state --------------------------------------
    /// False: `split-family-registry` has not landed, so there is no family to
    /// enumerate. The view draws the unavailable panel, never a stand-in.
    [[nodiscard]] static constexpr bool SplitFamiliesAvailable() noexcept { return false; }
    /// "unavailable: split-family-registry" -- the real backlog entry slug.
    [[nodiscard]] static std::string_view UnavailableFeature() noexcept {
        return "unavailable: split-family-registry";
    }
    /// Number of registry entries. Always 0 while the entry is unlanded.
    [[nodiscard]] std::size_t SplitFamilyCount() const noexcept { return kSplitFamilyCount; }
    /// Number of real family tiles this model can draw. Always 0.
    [[nodiscard]] std::size_t TileCount() const noexcept { return 0; }

    // --- accessors used by the view and the unit test ---------------------
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] Box3 SceneBox() const noexcept;
    [[nodiscard]] const std::string& MeshFile() const noexcept { return meshFile_; }

    [[nodiscard]] std::size_t PoseIndex() const noexcept { return pose_; }
    [[nodiscard]] std::size_t PoseCount() const noexcept { return poseCount_; }
    [[nodiscard]] const Camera3D& PoseCamera() const noexcept { return camera_; }

    /// The ranking of the current pose's genuine candidates: candidate indices,
    /// ascending by finite cost, then the rejected (+infinity) ones in index
    /// order. Rebuilt once per applied step, never per frame.
    [[nodiscard]] std::span<const std::size_t> Ranking() const noexcept { return ranking_; }
    [[nodiscard]] std::size_t RankingSize() const noexcept { return ranking_.size(); }
    [[nodiscard]] std::size_t RankedCandidate(std::size_t rank) const noexcept;

    /// The candidate the scrubber points at (defaults to the pose's best).
    [[nodiscard]] std::size_t ScrubIndex() const noexcept { return scrubIndex_; }
    void SetScrubIndex(std::size_t index) noexcept;

    [[nodiscard]] std::size_t BestIndex() const noexcept { return bestIndex_; }
    [[nodiscard]] bool BestValid() const noexcept { return bestIndex_ != kNoCandidate; }
    [[nodiscard]] float CandidateCost(std::size_t index) const noexcept;
    [[nodiscard]] bool CandidateGuardRejected(std::size_t index) const noexcept;
    [[nodiscard]] bool CandidateIsDepth(std::size_t index) const noexcept {
        return index >= kAxisCandidates;
    }
    [[nodiscard]] int CandidateAxis(std::size_t index) const noexcept;
    [[nodiscard]] float CandidateOffsetT(std::size_t index) const noexcept;

    /// The production plane of candidate `index` of the current pose.
    [[nodiscard]] nosp::spatial::SplitPlane CandidatePlane(std::size_t index) const noexcept;
    [[nodiscard]] Plane3 CandidatePlane3(std::size_t index) const noexcept;

    [[nodiscard]] float SahCost() const noexcept { return sahCost_; }
    [[nodiscard]] float HeadroomPct() const noexcept { return headroomPct_; }
    [[nodiscard]] std::size_t ValidCandidateCount() const noexcept { return validCount_; }
    [[nodiscard]] std::size_t RejectedCandidateCount() const noexcept { return rejectedCount_; }
    /// How many registry tiles the model drew: always 0 while the entry is absent.
    [[nodiscard]] std::size_t DrawnTileCount() const noexcept { return TileCount(); }

private:
    static constexpr std::size_t kNoCandidate = static_cast<std::size_t>(-1);

    void EnsurePoseEvaluated(std::size_t pose);
    void ComputeGuardVerdicts();
    void BuildRanking();

    nosp::render::MeshData mesh_{};
    std::vector<nosp::spatial::Triangle> triangles_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    std::uint64_t seed_ = 0;

    std::vector<camera::OrbitPose> orbit_{};
    std::size_t poseCount_ = kPoseCount;

    // Current state.
    std::uint32_t level_ = kLevelPerPose;
    std::size_t step_ = 0;
    std::size_t pose_ = 0;
    std::size_t bestIndex_ = kNoCandidate;
    std::size_t scrubIndex_ = 0;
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

    // Per-step scratch, sized once in SetMesh: the per-step path allocates
    // nothing new after warm-up.
    std::vector<std::size_t> ranking_{};
    std::vector<Ray> rays_{};
    std::vector<nosp::spatial::RayHit> hits_{};
    std::vector<std::uint32_t> scratchIndices_{};
    nosp::spatial::BuildArena arena_{};
    nosp::spatial::ViewDepthInterval depthInterval_{};
};

} // namespace nosp::render::example
