#pragma once
// Per-Instance View Bucket (idea 37), Stage 2 Item 4: the measured variant x direction cost table and the keep cones.
// Every cost in the table comes from ScoreFace on a mesh-only view workload. This file only reads the table.
//
//   rho[k][d]  = min_j C[j][d] / C[k][d]
//   theta_k    = the largest angle such that, among all directions up to that angle from n_k, at least 97 % have
//                rho[k][d] >= 0.97. No such prefix: theta_k = 0, so cosKeep[k] = 1.
//   best single variant = lowest mean C[k][d]; ties take the lowest id.
#include "nosp/Core.hpp"
#include "nosp/pivb/ViewAxes.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::pivb {

inline constexpr double kKeepRho = 0.97;     // idea 32's targets, computed here on this idea's own costs
inline constexpr double kKeepShare = 0.97;

struct ViewCostMatrix {
    std::vector<Vector3> directions;
    std::vector<double> ray, cull;               // kVariantCount * directions, row k then direction d
    std::vector<double> staticRay, staticCull;   // per direction

    void Resize(std::size_t count);
    [[nodiscard]] double& Ray(std::uint32_t k, std::size_t d) noexcept { return ray[k * directions.size() + d]; }
    [[nodiscard]] double Ray(std::uint32_t k, std::size_t d) const noexcept { return ray[k * directions.size() + d]; }
    [[nodiscard]] double& Cull(std::uint32_t k, std::size_t d) noexcept { return cull[k * directions.size() + d]; }
    [[nodiscard]] double Cull(std::uint32_t k, std::size_t d) const noexcept { return cull[k * directions.size() + d]; }
};

struct ViewTableResult {
    std::array<float, kVariantCount> cosKeep{};
    std::array<double, kVariantCount> thetaDeg{};
    std::array<double, kVariantCount> meanRay{};
    std::uint8_t bestSingleVariant = 0;
    // Diagnostics, reported only.
    double ceilingGain = 0;        // mean over d of 1 - min_k C[k][d] / C_static[d]
    double nearestRegret = 0;      // mean over d of C[nearest(d)][d] / min_k C[k][d] - 1
    double nearestGain = 0;        // mean over d of 1 - C[nearest(d)][d] / C_static[d]
    double bestSingleGain = 0;     // mean over d of 1 - C[best][d] / C_static[d]
    double antipodalDiff = 0;      // mean over pairs and d of |C[k][d] / C[antipode(k)][d] - 1|
    double antipodalRegret = 0;    // mean over d of C[antipode(nearest(d))][d] / C[nearest(d)][d] - 1
};

[[nodiscard]] double Rho(const ViewCostMatrix& table, std::uint32_t k, std::size_t d) noexcept;

/// false: empty table, or a cost that is not finite and positive.
[[nodiscard]] bool AnalyzeViewTable(const ViewAxes& axes, const ViewCostMatrix& table, ViewTableResult& out,
                                    std::string& err);

/// One corner of a variant cell: a dodecahedron vertex, 37.377 degrees from its three adjacent normals.
struct CellVertex {
    Vector3 direction{};
    std::array<std::uint8_t, 3> normals{};
};
/// The 20 cell vertices, in ascending (a, b, c) order of their normals.
[[nodiscard]] std::vector<CellVertex> MakeCellVertices(const ViewAxes& axes);

} // namespace nosp::pivb
