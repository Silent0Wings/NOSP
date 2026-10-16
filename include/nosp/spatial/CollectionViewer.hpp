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
#include "nosp/spatial/SplitFamily.hpp"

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

    /// Axis family first, then every sidecar family in sidecar order.
    [[nodiscard]] std::vector<ViewerFamilyBest> FamilyBests(std::size_t i) const;

    /// The view_depth camera_to_far costs at pose i (empty when the sidecar has
    /// no such family); `distances` receives the stations' camera distances.
    [[nodiscard]] std::vector<float> SlideCurve(std::size_t i, std::vector<float>* distances = nullptr) const;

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
};

} // namespace nosp::spatial
