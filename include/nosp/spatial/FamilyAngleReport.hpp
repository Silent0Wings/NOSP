#pragma once

// FamilyAngleReport.hpp -- free-oriented-split-family `angle-diagnostics`
// (plan_free_oriented_split_family.md HTP `E`: angle histograms).
//
// For every view of a collected dataset, the free-oriented family's best normal
// (bestParams[0] of its PATH.nospfam entry) is compared against the world axes,
// the camera forward, the camera right / up and the mesh's PCA axes with
// NormalAngleDiagnostics. The angles are not stored in the sidecar: they are a
// pure function of the best normal index, the view's camera (regenerated from
// the provenance, RegenerateCollectorPoses) and the mesh, so they are computed
// here from exactly those inputs.

#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>

namespace nosp::spatial {

inline constexpr std::uint32_t kAngleBins = 9; ///< 10-degree bins over [0, 90]

struct FamilyAngleStats {
    std::uint32_t views = 0;      ///< views in the dataset
    std::uint32_t validViews = 0; ///< views whose free-oriented entry has a finite best
    std::uint32_t normals = 0;    ///< free-oriented normal count (level 1: 21)
    /// [k] for the four NormalAngleDiagnostics angles: 0 nearest world axis,
    /// 1 camera forward, 2 nearest of camera right / up, 3 nearest PCA axis.
    std::array<std::array<std::uint32_t, kAngleBins>, 4> histogram{};
    std::array<double, 4> meanDeg{};
    std::array<std::uint32_t, 4> withinFiveDeg{}; ///< views with that angle <= 5 degrees
    bool pcaValid = false;
};

/// Compute the stats for `dataset` (PATH.nospds + .nospfam + .provenance.json)
/// collected on `tris`. Fails (false, `err`) when a file is missing, the mesh
/// does not match the provenance triangle count, the sidecar has no
/// free_oriented family, or a best index disagrees with its normal index.
[[nodiscard]] bool ComputeFreeOrientedAngleStats(const std::filesystem::path& dataset,
                                                 std::span<const Triangle> tris,
                                                 FamilyAngleStats& out, std::string& err);

/// Markdown section ("## Free-oriented best-normal angles"): the four
/// histograms as one table, the means and the <= 5 degree shares.
[[nodiscard]] std::string FormatFamilyAngleMarkdown(const FamilyAngleStats& stats);

} // namespace nosp::spatial
