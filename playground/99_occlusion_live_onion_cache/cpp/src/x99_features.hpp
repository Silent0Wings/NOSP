#pragma once

// Idea 99 (occlusion live onion cache): the live-ball network input, one ball at a time. Port of idea 79's
// bucket_core.features for ONE entry (E = 1), column for column, in double with the row stored as float.
// Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md, section 3.1.
//
// Group data is read once from idea 79's Groups (MakeGroupStats, at start, allocates). LiveFeatures works on a
// caller-owned span and never allocates. Engine code is called, never copied.

#include "nosp/Core.hpp"
#include "x79_contract.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x99 {

/// Length of one feature row (bucket_core.FEATURE_DIM).
constexpr std::size_t kFeatureDim = 10;

/// A double-precision 3-vector for the group table (kept apart from the float Vector3 of the engine).
struct DVec3 {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

/// The per-group inputs of the features, built once from idea 79's Groups. Index = group id.
struct GroupStats {
    std::vector<DVec3> centroid;        ///< area-weighted centroid of the group
    std::vector<DVec3> normal;          ///< unit mean normal of the group
    std::vector<double> cone;           ///< cone half-angle, radians
    std::vector<double> area;           ///< sum of triangle areas
    std::vector<std::uint32_t> triangles;
    std::vector<std::uint8_t> removable; ///< 1 when the group may be removed (all its triangles are closed)
    double meanArea = 0.0;              ///< mean of area over all groups; positive

    [[nodiscard]] std::size_t Count() const noexcept { return centroid.size(); }
};

/// Copies idea 79's group table into GroupStats and computes the mean area. Throws std::invalid_argument when there is
/// no group or the mean area is not positive. Called once at start, outside every loop.
[[nodiscard]] GroupStats MakeGroupStats(const nosp::x79::Groups& groups);

/// Writes G x kFeatureDim floats into \p out, row g at out[g * kFeatureDim ..], for the ball (ballCentre, ballRadius)
/// seen from rigCentre. Columns, as bucket_core.features: 0 margin = (dot(normal, centre - centroid) + radius) / dist,
/// 1 depth / unit, 2 lateral / unit, 3 dot(d, normal), 4 cone, 5 log1p(area / mean area), 6 triangles / maxGroup,
/// 7 log(dist / unit), 8 radius / dist, 9 d.y, with d = unit(centre - rig), v = centroid - rig, depth = dot(d, v) and
/// lateral = |v - depth d|. A ball centred on the rig, or unit <= 0, or maxGroup <= 0, writes NaN rows (the network
/// then keeps every group). Writes nothing when out is smaller than G x kFeatureDim.
void LiveFeatures(const GroupStats& g, Vector3 ballCentre, float ballRadius, Vector3 rigCentre, double unitRadius,
                  int maxGroup, std::span<float> out) noexcept;

/// The live ball's radius for a camera: scale * 2 |camera - rigCentre| sin(coveringRadiusRad / 2) (1 + margin), idea 79's
/// entry-ball radius at that distance (x79_contract.hpp), in double, stored as float.
[[nodiscard]] float LiveBallRadius(Vector3 camera, Vector3 rigCentre, double coveringRadiusRad, double margin,
                                   double scale) noexcept;

/// Hand-computed check of LiveFeatures on one group and one ball. Returns true when every column is within 1e-6.
/// On failure, \p err names the columns that differ.
[[nodiscard]] bool FeaturesSelfCheck(std::string& err);

} // namespace nosp::x99
