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
// THE FAMILY GALLERY (split-gallery-viewer, 2026-10-15): `split-family-registry`
// has landed, so level 1 shows one tile per registry family -- axis, view_depth,
// camera_frame, free_oriented, pca -- for every camera. Every tile is the
// registry's own result (`OptimalSliceEvaluator::EvaluateFamilies` on the same
// 64x64 rays), never a stand-in: a family without a valid candidate is shown as
// unavailable with no cost.
//
// STEP LEVELS
//   * level 1/2 "families" (redesigned 2026-10-17): one step per camera (16);
//     all 5 families' best planes for that camera, and a scoreboard over
//     cameras 1..k (wins per family, mean saving vs SAH) -- the conclusion.
//   * level 2/2 "candidates": one step per camera (16), each step scoring all
//     153 axis-aligned + 19 view-depth candidates of that camera with the real
//     evaluator (the detailed ranking).
//
// LIVE INVARIANTS (the same ones `--verify-all-levels` evaluates)
//   * family tiles are the registry's results (level 1): one tile per family,
//     the axis tile equals the per-camera evaluator's best bit for bit, and
//     every valid tile's plane rebuilt from its params scores to its cost;
//   * the family ranking is sorted, unavailable tiles last (level 1);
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
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <array>
#include <future>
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
    /// Level 1/2 "families" (redesigned 2026-10-17): one step per camera, all
    /// 5 split families' best planes at once plus a running scoreboard. It used
    /// to be 5 steps on camera 1 only -- which sits straight under the bunny,
    /// so 4 of 5 winners were horizontal and nothing could be concluded.
    static constexpr std::uint32_t kLevelFamilies = 0;
    /// Level 2/2 "candidates": the per-camera candidate ranking (detail).
    static constexpr std::uint32_t kLevelPerPose = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    // --- frozen evaluator geometry (the collector's defaults) -------------
    static constexpr std::uint32_t kGridSteps = 50;                        ///< 3 * 51 = 153 axis candidates
    static constexpr std::size_t kAxisCandidates = 3u * (kGridSteps + 1u);  ///< 153
    static constexpr std::size_t kDepthCandidates =
        static_cast<std::size_t>(nosp::spatial::kDefaultViewDepthSteps);    ///< 19
    static constexpr std::size_t kCandidatesPerPose = kAxisCandidates + kDepthCandidates;

    /// Poses shown as gallery steps. The orbit is the real relaxed 5000-pose
    /// orbit the canonical dataset was collected on, so the example does not
    /// need a second orbit parameterisation. Step k shows the pose in the
    /// MIDDLE of the k-th of 16 equal slices of the orbit (`OrbitIndexOf`):
    /// the orbit runs pole to pole, so the 16 cameras climb from below the mesh
    /// to above it at changing azimuths. (Until 2026-10-17 they were the
    /// orbit's FIRST 16 poses -- all within a few degrees of the bottom pole,
    /// i.e. one viewpoint 16 times; measured camera 8 at (-0.03, -0.26, -0.03).)
    static constexpr std::size_t kPoseCount = 16;
    static constexpr int kOrbitPoseCount = 5000;
    [[nodiscard]] static constexpr std::size_t OrbitIndexOf(std::size_t step) noexcept {
        constexpr std::size_t n = static_cast<std::size_t>(kOrbitPoseCount);
        return step * n / kPoseCount + n / (2 * kPoseCount);
    }

    /// M x M ray grid per pose: the collector's frozen default.
    static constexpr std::uint32_t kRayGrid = 64;

    /// Registry families shown as tiles (ids 0..4: axis, view_depth,
    /// camera_frame, free_oriented, pca).
    static constexpr std::size_t kSplitFamilyCount = 5;

    /// One family tile: the registry's result for the anchored pose.
    struct FamilyTile {
        std::uint16_t familyId = 0;
        std::string name;
        bool valid = false;               ///< false: no valid candidate (shown unavailable)
        float cost = 0.0f;                ///< best cost (+inf when !valid)
        std::uint32_t bestIndex = 0;
        std::array<float, 4> params{};
        std::uint32_t candidates = 0;
        std::uint32_t degenerate = 0;
        bool planeOk = false;             ///< PlaneFromParams rebuilt the best plane
        nosp::spatial::SplitPlane plane{};
    };

    /// One camera's family results: the SAH baseline and one tile per family.
    struct PoseFamilies {
        float sahCost = 0.0f;
        std::vector<FamilyTile> tiles{};
    };

    /// Over cameras 1..k (k = the current camera): how often each family's best
    /// plane was the cheapest of the five, and its mean saving vs SAH. A camera
    /// where two or more families share the cheapest cost bit for bit is a TIE:
    /// it is no family's win. It counts once in `tiedCameras` and once in
    /// `ties[i]` for every family that shares the cheapest cost, so
    /// sum(wins) + tiedCameras == cameras (for cameras with a valid family).
    struct FamilyScoreboard {
        std::size_t cameras = 0;
        std::size_t tiedCameras = 0;
        std::array<std::size_t, kSplitFamilyCount> wins{};
        std::array<std::size_t, kSplitFamilyCount> ties{};
        std::array<double, kSplitFamilyCount> meanSavingPct{};
    };

    ~SplitGalleryModel() override;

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

    // --- the family gallery ------------------------------------------------
    [[nodiscard]] std::size_t SplitFamilyCount() const noexcept { return kSplitFamilyCount; }
    /// Tiles evaluated for the anchored pose (0 until level 1 is first applied).
    [[nodiscard]] std::size_t TileCount() const noexcept { return tiles_.size(); }
    [[nodiscard]] std::span<const FamilyTile> Tiles() const noexcept { return tiles_; }
    /// Tile indices: valid tiles ascending by cost (ties: lower family id), then
    /// the unavailable ones in id order.
    [[nodiscard]] std::span<const std::size_t> TileRanking() const noexcept { return tileRanking_; }
    /// A tile's best plane for drawing (only meaningful when `t.planeOk`).
    [[nodiscard]] static Plane3 TilePlane3(const FamilyTile& t) noexcept {
        return Plane3{ Vec3{ t.plane.normal.x, t.plane.normal.y, t.plane.normal.z }, t.plane.d };
    }
    /// Level 1: the SAH cost the family pass measured for this camera.
    [[nodiscard]] float FamilySahCost() const noexcept { return familySah_; }
    /// Level 1: the scoreboard over cameras 1..current.
    [[nodiscard]] const FamilyScoreboard& Scoreboard() const noexcept { return scoreboard_; }
    /// Saving of a tile vs this camera's SAH, in percent (positive = cheaper).
    [[nodiscard]] double TileSavingPct(const FamilyTile& t) const noexcept {
        return (t.valid && familySah_ > 0.0f)
                   ? (double(familySah_) - double(t.cost)) / double(familySah_) * 100.0
                   : 0.0;
    }
    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    /// A short plain-language description of a family's planes.
    [[nodiscard]] static const char* FamilyDescription(std::uint16_t id) noexcept;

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
    /// The current camera's index in the 5000-pose orbit and its elevation
    /// above the mesh centre in degrees (negative = below).
    [[nodiscard]] std::size_t PoseOrbitIndex() const noexcept { return orbitIndex_; }
    [[nodiscard]] float PoseElevationDeg() const noexcept { return elevationDeg_; }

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
    /// How many registry tiles the model draws (the evaluated ones).
    [[nodiscard]] std::size_t DrawnTileCount() const noexcept { return TileCount(); }

private:
    static constexpr std::size_t kNoCandidate = static_cast<std::size_t>(-1);

    void EnsurePoseEvaluated(std::size_t pose);
    [[nodiscard]] const camera::OrbitPose& OrbitPoseFor(std::size_t pose) const noexcept;
    void StartFamilyWorkers();
    void StopFamilyWorkers();
    const PoseFamilies& FamiliesFor(std::size_t pose);
    void RankTiles();
    void UpdateScoreboard(std::size_t pose);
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
    std::size_t orbitIndex_ = 0;
    float elevationDeg_ = 0.0f;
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

    // Family tiles of the current camera (level 1 only).
    std::vector<FamilyTile> tiles_{};
    std::vector<std::size_t> tileRanking_{};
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

    // Level 1: every camera's 5-family pass, computed in background workers
    // started by SetMesh (one camera takes ~3 s; in the frame loop that would
    // freeze the window on every step). Workers read `triangles_`/`bounds_`
    // only, through their own buffers, so results equal the inline pass.
    nosp::spatial::PcaFrame pca_{};
    std::vector<PoseFamilies> poseFamilies_{};
    std::vector<std::uint8_t> poseFamiliesReady_{};
    float familySah_ = 0.0f;
    FamilyScoreboard scoreboard_{};
    /// Declared LAST: destroyed first, so every worker has finished (a
    /// std::async future waits in its destructor) before the triangles go.
    std::vector<std::future<PoseFamilies>> familyWorkers_{};
};

} // namespace nosp::render::example
