#pragma once

// World-axis near/far cuts for the occlusion audit (backlog
// `view-aligned-occlusion-measurement`). nosp_occ_split already reports the exact
// camera-forward cut; this adds the same exact cut with the key taken along a fixed
// world direction, so the two can be compared on S_ff and P. Both sides of each axis
// are tried, because a plane may keep either side.

#include "nosp/spatial/NearFarSplitScore.hpp"
#include "nosp/spatial/OcclusionSplitOracle.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::bench {

inline constexpr std::size_t kWorldDirections = 6;
inline constexpr std::array<const char*, kWorldDirections> kWorldDirectionNames{ "+X", "-X", "+Y", "-Y", "+Z", "-Z" };

/// Key of direction \p dir: the signed centroid coordinate, so "near iff key >= tau" keeps
/// the part of the mesh furthest along that direction. Same centroid rule as EvaluatePlane.
[[nodiscard]] inline float WorldAxisKey(const spatial::Triangle& t, std::size_t dir) noexcept {
    const std::size_t axis = dir / 2u;
    const float c = axis == 0u ? (t.v0.x + t.v1.x + t.v2.x) / 3.0f
                  : axis == 1u ? (t.v0.y + t.v1.y + t.v2.y) / 3.0f
                               : (t.v0.z + t.v1.z + t.v2.z) / 3.0f;
    return (dir % 2u) == 0u ? c : -c;
}

/// The exact cut at pixel budget \p budget along each of the six directions.
[[nodiscard]] inline std::array<spatial::KeyCut, kWorldDirections> WorldAxisCuts(
    std::span<const spatial::Triangle> tris, std::span<const spatial::TriangleViewStats> stats, float budget,
    std::span<float> keyScratch, std::span<std::uint32_t> sortScratch) noexcept {
    std::array<spatial::KeyCut, kWorldDirections> out{};
    for (std::size_t dir = 0; dir < kWorldDirections; ++dir) {
        for (std::size_t i = 0; i < tris.size(); ++i) keyScratch[i] = WorldAxisKey(tris[i], dir);
        out[dir] = spatial::OcclusionSplitOracle::ExactKeyCut(keyScratch, stats, budget, sortScratch);
    }
    return out;
}

/// Index of the feasible cut with the largest S_ff; kWorldDirections when none is feasible.
[[nodiscard]] inline std::size_t BestWorldAxis(const std::array<spatial::KeyCut, kWorldDirections>& cuts) noexcept {
    std::size_t best = kWorldDirections;
    for (std::size_t d = 0; d < kWorldDirections; ++d) {
        if (!cuts[d].feasible) continue;
        if (best == kWorldDirections || cuts[d].score.skipped > cuts[best].score.skipped) best = d;
    }
    return best;
}

} // namespace nosp::bench
