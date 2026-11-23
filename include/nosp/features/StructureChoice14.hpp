// Winner 14, per-view structure choice (batch 2, owner 2026-11-21), the counted core of its feature.
// Read only from winning_ideas/14_per_view_structure_selection (its code is nosp_structsel, src/tools/StructSelectMain.cpp):
//   Build (once): the bunny's triangles, and every view-independent structure the winner measured
//     (bruteforce, bvh-index, tinybvh, flatbvh-sah, uniform-grid, rtree, pca-oriented) through the same
//     PartitionConfig and the same counted kernel (StructureSelector::BuildViewIndependent).
//   Evaluate (per view): the view's 64 x 64 ray grid (square, jitter 0, as the winner's poses were traced)
//     is traced through every structure with the one counted kernel; the cheapest Ok structure is the pick.
//     No model, no training. The NOSP-oracle row is a per-view reference in the winner and is not built here.
// The counted cost is Ct * nodeTests + Ci * triTests (not time). The winner's chosen-per-view result is
// in-sample: the same grid chooses and scores.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/StructureSelector.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

/// Ray grid side of the winner's views (the winner's 64 x 64 rays).
inline constexpr std::uint32_t kRays14 = 64;
/// The path walks every 10th of the 6000 recorded views (the poses scatter, so consecutive views jump).
inline constexpr std::size_t kPathStride14 = 10;
/// The baseline the winner compares with: the best single structure over the views (tinybvh, entrant id 2).
inline constexpr std::uint16_t kBaselineId14 = 2;

/// Winner 14's inputs (repository-relative; resolved by walking up from the working directory).
inline constexpr const char* kPosesPath14 = "winning_ideas/_output/14_per_view_structure_selection/full/01_poses/poses.csv";
inline constexpr const char* kSidecarPath14 = "winning_ideas/_output/14_per_view_structure_selection/full/02_select/structures.nospstruct";

/// The bunny's triangles, SHA-256 verified like the winner's nosp_structsel; with an interactive session of idea 14 active, the
/// session's mesh.obj (checked against the sha256 in session.json). False with \p error otherwise.
[[nodiscard]] bool LoadBunnyTriangles14(std::vector<spatial::Triangle>& tris, std::string& error);

/// The winner's recorded poses (6000 for the full run), or the active session's own poses (01_poses/poses.csv).
/// False with \p error when missing or malformed.
[[nodiscard]] bool LoadRecordedPoses14(std::vector<camera::OrbitPose>& poses, std::string& error);

class StructureChoice14 {
public:
    /// Build every view-independent structure over \p tris. False with \p error when none is Ok.
    [[nodiscard]] bool Build(const std::vector<spatial::Triangle>& tris, std::string& error);

    /// Rays per side of the grid the views are traced with (the winner's 64; a quick session traced 32). 8 to 128.
    void SetRays(std::uint32_t rays) noexcept { rayCount_ = rays < 8 ? 8 : (rays > 128 ? 128 : rays); }
    [[nodiscard]] std::uint32_t Rays() const noexcept { return rayCount_; }

    /// Trace the ray grid of \p camera through every structure; fills Result().
    void Evaluate(const Camera3D& camera) noexcept;

    [[nodiscard]] const spatial::StructureViewResult& Result() const noexcept { return result_; }
    [[nodiscard]] const spatial::StructureSelector& Selector() const noexcept { return selector_; }

    /// Bytes of the exported structures plus the per-view ray and scratch buffers, as allocated.
    [[nodiscard]] std::size_t MemoryUsage() const noexcept;

private:
    spatial::StructureSelector selector_;
    spatial::StructureScratch scratch_;
    std::vector<Ray> rays_;
    std::uint32_t rayCount_ = kRays14;
    spatial::StructureViewResult result_{};
};

} // namespace nosp::features
