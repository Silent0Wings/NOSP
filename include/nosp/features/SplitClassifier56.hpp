// Winner 56 (classifier against SAH) with its confirmation 62 (the same trees on re-jittered ray grids), as a
// runnable feature (batch 2, owner 2026-11-21, plan_app_runnable_winners.md).
//
// The winner's pieces, read only from where they live:
//   - the pose encoder: tools/training/dataset_preprocessor.py encode_pose_direction_logdist_rot6d (idea 51's);
//   - the root cells: playground/51_cost_model_distillation/scripts/rank_candidates.py (cell = axis * 51 + step);
//   - the classifier: winning_ideas/_output/56_classifier_vs_sah/full/03_train/cap_holdout/seed<S>/model.onnx,
//     with the normalization of its training views (02_prepare/norm_stats_cap_holdout.json);
//   - the trees and the counted cost: the trees of rjr_scorer (idea 62) and nosp_pred_eval root mode, on the
//     bunny's 1080 directions x 6 shells (playground/_cache/datasets/bunny_v1080_..., provenance and all).
//
// Per view: the network's largest logit picks a root cell; the cell's plane is the root (rejected on the label
// grid, as the winner rejects it, it is replaced by the SAH tree); SAH builds below it. The counted cost is
// Ct * boxTests + Ci * triTests of the traversal of the view's rays, the same kernel the winner's numbers use.
// Nothing here is timed: the winner's record is a counted gain only, and it is not faster when timed (idea 58).
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp"
#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::neural {
class OnnxRuntimeBridge;
}

namespace nosp::features::split56 {

inline constexpr int kPoseDim = 10;            ///< dir(3), log(dist / radius)(1), rotation 6D(6)
inline constexpr std::uint32_t kCells = 153;   ///< root cells: 3 axes x 51 offsets (the axis family)
inline constexpr std::uint32_t kViews = 6480;  ///< 1080 directions x 6 shells (the winner's dataset)
inline constexpr std::uint32_t kSeeds[3] = { 1337, 7, 42 }; ///< the winner's classifier seeds (cap_holdout)

/// The training views' normalization: the center and the radius of the classifier's pose encoding.
struct Normalization {
    std::array<double, 3> center{};
    double radius = 1.0;
};

[[nodiscard]] bool ReadNormalization(const std::filesystem::path& path, Normalization& out, std::string& err);

/// The winner's pose encoding of one recorded camera pose (the same numbers as the Python encoder, in double
/// and then float32, as numpy does it).
void EncodePose(const CameraPoseRecord& pose, const Normalization& norm, std::array<float, kPoseDim>& out);

/// One ONNX classifier (input "pose_enc", output "score": 153 logits), run on the CPU with one thread.
class Classifier {
public:
    Classifier();
    ~Classifier();
    Classifier(const Classifier&) = delete;
    Classifier& operator=(const Classifier&) = delete;

    [[nodiscard]] bool Open(const std::filesystem::path& onnx, std::string& err);
    /// The cell of the largest logit (a tie goes to the first, as numpy's argmax).
    [[nodiscard]] bool Pick(const std::array<float, kPoseDim>& pose, std::uint32_t& cell, std::string& err);
    [[nodiscard]] std::size_t FileBytes() const noexcept { return bytes_; }

private:
    std::unique_ptr<nosp::neural::OnnxRuntimeBridge> bridge_;
    std::size_t bytes_ = 0;
};

} // namespace nosp::features::split56

namespace nosp::features {

/// The rays the counted cost is measured on. LabelGrid is idea 56's own grid (jitter 0, the labels' grid);
/// Jitter1..Jitter4 are idea 62's re-jittered grids; Pooled1To4 is idea 62's record: the mean over the four.
enum class RayGrid56 : std::uint8_t { LabelGrid, Jitter1, Jitter2, Jitter3, Jitter4, Pooled1To4 };

/// The 56 + 62 feature. A setting (SetRayGrid) chooses the ray grid of the counted cost; the default is idea 56's.
class SplitClassifier56Feature final : public SceneFeature {
public:
    SplitClassifier56Feature();
    ~SplitClassifier56Feature() override;

    const char* Id() const noexcept override { return "56"; }
    const char* Title() const noexcept override { return "56 + 62 split classifier vs SAH"; }
    const char* Summary() const noexcept override;
    const char* Limit() const noexcept override;

    bool Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) override;
    void Unload() override;
    void Decide(const Camera3D& camera, float aspect) override;
    void Submit() override;
    const FrameStats& Stats() const noexcept override { return stats_; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baseline_; }
    const char* OwnBaselineName() const noexcept override { return "SAH tree"; }
    std::size_t ExtraMemoryBytes() const noexcept override;
    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return loaded_ ? records_ : 0; }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override;

    /// The ray grid of the counted cost (a setting: it changes no tree and no pick).
    void SetRayGrid(RayGrid56 grid) noexcept { grid_ = grid; }
    [[nodiscard]] RayGrid56 GetRayGrid() const noexcept { return grid_; }
    /// The same-answers and counted-cost checks run in Load: one line each, for the log and the panel.
    [[nodiscard]] const std::string& CheckReport() const noexcept { return checkReport_; }

private:
    struct Decision {
        int view = -1;               ///< recorded view id, -1 when none
        std::uint32_t cell = 0;      ///< the classifier's root cell
        bool valid = false;          ///< the pick could be made
        bool degenerate = false;     ///< rejected on the label grid: the SAH tree is used
        spatial::SplitPlane plane{}; ///< the picked cell's plane
        spatial::SplitPlane sahPlane{}; ///< SAH's root plane (drawn; the midpoint of its two children)
        bool haveSahPlane = false;
    };
    struct Counted {
        double cost = 0.0;
        std::uint64_t boxTests = 0, triTests = 0;
    };

    /// The recorded view whose camera stands at the camera's position, -1 for a free camera.
    [[nodiscard]] int FindView(const Camera3D& camera) const noexcept;
    /// The classifier's pick and the trees of one view (the label grid decides a rejection, as the winner's).
    void DecideTrees(int view);
    /// The counted cost of the shown tree and of SAH on the grid of the setting (idea 56's grid, or 62's).
    void CountTrees(int view);
    [[nodiscard]] Counted Count(const spatial::FlatBVH& bvh, std::span<const Ray> rays);
    /// Load-time proof: the picks of the three seeds on the held-out views equal the winner's picks, and four
    /// views' counted costs equal the dataset's stored costs. Returns false (and says why) on any difference.
    [[nodiscard]] bool RunSameAnswersAndCounts(std::string& report);
    [[nodiscard]] bool BuildGpu(std::string& error);
    void FreeGpu();
    void AppendPlane(const spatial::SplitPlane& plane, float r, float g, float b, float a, std::vector<float>& out) const;

    std::vector<spatial::Triangle> tris_;
    Vector3 boundsCenter_{};
    float boundsRadius_ = 1.0f;
    spatial::LoadedDataset ds_;
    std::size_t records_ = 0;
    std::size_t expectedViews_ = split56::kViews; ///< the dataset's view count: the recorded run's, or the active session's
    split56::Normalization norm_{};
    std::vector<std::unique_ptr<split56::Classifier>> nets_; ///< seeds 1337, 7, 42; nets_[0] is the shown one
    std::unique_ptr<spatial::AxisFamily> axis_;
    std::vector<spatial::FamilyCandidate> candidates_;
    std::vector<Ray> labelRays_, rays_;
    std::vector<spatial::RayHit> hits_;
    std::vector<std::uint32_t> indices_;
    spatial::BuildArena arena_;
    spatial::FlatBVH sahTree_;
    spatial::FlatBVH clsTree_;
    const spatial::FlatBVH* shownTree_ = nullptr; ///< the classifier's tree, or SAH's when rejected

    Decision decision_;
    int countedView_ = -1;              ///< the view whose counts are in sahCount_ / clsCount_
    RayGrid56 countedGrid_ = RayGrid56::LabelGrid;
    Counted clsCount_{}, sahCount_{};
    Vector3 eye_{};
    Matrix viewProj_{};
    FrameStats stats_{};
    FrameStats baseline_{};
    RayGrid56 grid_ = RayGrid56::LabelGrid;
    std::string checkReport_;
    bool loaded_ = false;

    unsigned int program_ = 0, meshVao_ = 0, meshVbo_ = 0, planeVao_ = 0, planeVbo_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1, litLoc_ = -1;
    std::size_t meshVertices_ = 0;
    std::vector<float> planeData_;
};

} // namespace nosp::features
