#pragma once

// CollectionViewer.hpp -- collection-flow-viewer `viewer-model`: the window-free
// half of `nosp_collection_viewer` (replay mode). It loads a collected .nospds
// (records, provenance, regenerated poses: LoadDatasetForReplay), its .nospfam
// sidecar when present, and answers per pose:
//   * the stored record and its pose;
//   * the 3x51 axis cost heatmap and the labeler's chosen cell (the record's
//     bestAxis / bestT located on the evaluator's own grid; the labeler's
//     comparator treats costs within 1e-4 as tied), outlined in the viewer;
//   * every family's best plane at that pose, rebuilt from the family exactly
//     as collected (MakeSplitFamilyAsCollected) at the regenerated camera, with
//     its left / right triangle counts;
//   * the parity of the record against a fresh evaluation through the
//     collector's own per-pose path (VerifyDatasetRecord), cached per record;
//   * the camera-to-object slide curve when the sidecar holds view_depth in
//     camera_to_far mode.
// Nothing is computed for display that the collector did not compute: costs and
// best indices come from the files, planes from the families' own Generate.

#include "nosp/spatial/DatasetVerifier.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct ViewerFamilyBest {
    std::uint16_t familyId = 0;
    std::string name;
    std::uint32_t index = 0;   ///< best candidate index in the family's own order
    float cost = 0.0f;         ///< the stored best cost (record / sidecar summary)
    SplitPlane plane{};        ///< the family's candidate `index` at this pose
    std::uint32_t leftCount = 0, rightCount = 0;
    bool valid = false;        ///< false: no finite candidate at this pose
};

enum class ViewerParity : std::uint8_t { Unchecked, Match, Mismatch };

/// Viewer label of a candidate's guard verdict: "scoreable", "near side empty"
/// (for view_depth: camera side empty), "far side empty", "under the guard".
[[nodiscard]] const char* CandidateReasonLabel(SplitReject r, bool viewDepth) noexcept;

/// Shell index of every pose (viewer-shells). `radii` = each pose's camera
/// distance; `scales` = the provenance radius_scales_csv (in units of the
/// auto-fit radius unless `absolute`). The auto-fit radius is recovered as
/// min(radii) / min(scales) (1 when `absolute`), then each pose takes the index
/// (position in `scales`) of the scale whose radius is nearest. Fewer than two
/// scales (fixed / log-uniform mode) puts every pose in shell 0. Writes `out`;
/// called once at load, never per frame.
void AssignShells(std::span<const float> radii, std::span<const float> scales, bool absolute,
                  std::vector<std::uint16_t>& out);

/// Ranking of a pose's family bests (split-gallery-viewer): valid tiles by
/// ascending cost, equal costs keep their slot order (stable), tiles without a
/// finite candidate last. Returns slot indices.
[[nodiscard]] std::vector<std::size_t> RankFamilyBests(const std::vector<ViewerFamilyBest>& bests);

class CollectionViewerModel {
public:
    /// Load `dataset` collected on `tris` (the caller verifies the mesh hash).
    [[nodiscard]] DatasetVerifyStatus Load(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                           std::string& err);

    [[nodiscard]] std::size_t Count() const noexcept { return data_.records.size(); }
    [[nodiscard]] const LoadedDataset& Data() const noexcept { return data_; }
    [[nodiscard]] const DatasetRecord& Record(std::size_t i) const { return data_.records[i]; }
    [[nodiscard]] const camera::OrbitPose& Pose(std::size_t i) const { return data_.poses[i]; }
    [[nodiscard]] std::span<const Triangle> Triangles() const noexcept { return tris_; }
    [[nodiscard]] bool HasSidecar() const noexcept { return !descriptors_.empty(); }

    /// The axis candidate the labeler chose for record i: the index whose axis
    /// is bestAxis and whose evaluator-grid t (GenerateCandidateGrid) equals
    /// bestT bit for bit (-1 when none does).
    [[nodiscard]] int LabelerAxisIndex(std::size_t i) const;

    /// viewer-shells: the shell of pose i (index into radius_scales_csv; 0 for
    /// fixed / log-uniform datasets), computed once in Load.
    [[nodiscard]] std::uint16_t Shell(std::size_t i) const { return shell_[i]; }
    [[nodiscard]] std::size_t ShellCount() const noexcept { return shellCounts_.size(); }
    [[nodiscard]] std::uint32_t ShellPoseCount(std::size_t s) const { return shellCounts_[s]; }

    /// Axis family first, then every sidecar family in sidecar order.
    [[nodiscard]] std::vector<ViewerFamilyBest> FamilyBests(std::size_t i) const;

    /// Every candidate of family `slot` (0 = axis, then sidecar order) at pose i:
    /// planes from the family's own Generate at the regenerated camera, costs as
    /// stored (record costVector / sidecar costs; +inf = not scoreable). The
    /// split gallery's scrubber walks this list. Empty for an unknown slot.
    struct FamilyCandidates {
        std::string name;
        std::vector<SplitPlane> planes;
        std::vector<float> costs;
        std::vector<bool> degenerate;
        std::vector<std::uint32_t> leftCounts; ///< h >= 0 (camera-near for view_depth) triangles
        /// MeshSplitter::ValidateSplit's verdict on each candidate's counts with
        /// the dataset's guard ratio -- the scorer's own reason a cost is +inf
        /// (None = scoreable).
        std::vector<SplitReject> reasons;
    };
    [[nodiscard]] FamilyCandidates CandidatesOf(std::size_t i, std::size_t slot) const;
    [[nodiscard]] std::size_t FamilySlots() const noexcept { return 1 + descriptors_.size(); }

    /// The view_depth camera_to_far costs at pose i (empty when the sidecar has
    /// no such family); `distances` receives the stations' camera distances.
    [[nodiscard]] std::vector<float> SlideCurve(std::size_t i, std::vector<float>* distances = nullptr) const;

    /// The SAH baseline's root split (split-gallery-viewer SAH-root tile). The
    /// baseline tree is BuildDefaultSAH over the mesh with the collector's build
    /// config: view independent, so it is built once in Load. Its root is a
    /// binned-centroid partition, not a stored plane, so the tile shows what it
    /// really is: each triangle's root subtree and the two child boxes.
    struct SahRoot {
        bool valid = false;            ///< false: the baseline is a single leaf
        std::uint8_t axis = 0;         ///< the root node's split axis
        BoundingBox leftBox{}, rightBox{};
        std::vector<std::uint8_t> inLeft; ///< per triangle: 1 = left root subtree
        std::uint32_t leftCount = 0, rightCount = 0;
    };
    [[nodiscard]] const SahRoot& SahRootSplit() const noexcept { return sahRoot_; }

    /// Hierarchical depth-3 tile (split-gallery-viewer): load the labeler's .hier
    /// for this dataset (same views: every hier pose must equal the record pose
    /// bit for bit, else refused). v1 (axis-only) and v2 (mixed) are accepted.
    [[nodiscard]] bool LoadHier(const std::filesystem::path& hier, std::string& err);
    [[nodiscard]] bool HasHier() const noexcept { return !hierLabels_.empty(); }

    /// The label tree at pose i, resolved exactly as nosp_pred_eval's tree mode
    /// does (LabelTreeToFamilyTree + ResolveFamilyTree), each triangle's region =
    /// the builder slot it stops in (walking the builder table with
    /// MeshSplitter::ClassifyTriangles, the guard, and the builder's left-slot
    /// rule), and the whole tree's cost = OptimalSliceEvaluator::ScoreTree on the
    /// pose's collector ray grid.
    struct TreeTile {
        bool valid = false;
        std::vector<std::uint8_t> region;   ///< per triangle: builder slot 0..14 it stops in
        std::uint32_t regions = 0;          ///< distinct regions
        std::uint32_t forcedNodes = 0, refusedNodes = 0;
        std::array<std::uint32_t, 7> triCount{}; ///< label heap order (ResolveFamilyTree)
        std::array<int, 7> familyId{};      ///< label heap order; -1 = absent
        float cost = 0.0f;                  ///< ScoreTree of the resolved tree
    };
    [[nodiscard]] TreeTile TreeAt(std::size_t i) const;

    /// Re-evaluate record i (cached). False only on an evaluation error.
    [[nodiscard]] bool CheckParity(std::size_t i, std::string& err);
    [[nodiscard]] ViewerParity Parity(std::size_t i) const { return parity_[i]; }
    [[nodiscard]] const std::string& ParityDiff(std::size_t i) const { return parityDiff_[i]; }

private:
    LoadedDataset data_;
    std::span<const Triangle> tris_;
    PcaFrame pca_{};
    std::vector<float> axisT_; ///< t of axis candidate k (pose independent)
    std::vector<FamilyDescriptorRecord> descriptors_;
    std::vector<ViewFamilyRecord> famViews_;
    std::vector<std::shared_ptr<ISplitFamily>> families_; ///< parallel to descriptors_
    std::vector<ViewerParity> parity_;
    std::vector<std::string> parityDiff_;
    PoseEvalScratch scratch_;
    SahRoot sahRoot_;
    std::vector<HierarchicalLabel> hierLabels_;
    std::vector<std::uint16_t> shell_;       ///< per pose, set in Load
    std::vector<std::uint32_t> shellCounts_; ///< poses per shell, set in Load
};

} // namespace nosp::spatial
