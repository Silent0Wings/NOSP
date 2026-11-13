#pragma once

// Idea 108: the froxel levels of the adaptive fog grid (plan .ignore/implementation/plan_adaptive_froxels.md, section 3.2).
// Header-only and pure: the same numbers as scripts/adaptive_froxels_core.py (LEVEL_SCALE, BASE_GRID, DEPTH_SLICES).
// A level scales the base grid of 160 x 90 x 64 in x and y only; the depth slices stay at 64.
//
// The scale is kept as an integer fraction (num / 2) so that every level is exact: level 0 is x 1/2, level 1 is x 1, level 2
// is x 2 (80 x 45, 160 x 90 and 320 x 180 in x and y).

#include <cstdint>

namespace nosp::x108 {

inline constexpr int kLevels = 3;            // levels 0, 1 and 2 (the Python LEVEL_SCALE has three entries)
inline constexpr int kReferenceLevel = 2;    // 320 x 180 x 64, the reference grid
inline constexpr int kFixedLevel = 1;        // 160 x 90 x 64, the fixed baseline arm
inline constexpr int kBaseWidth = 160;       // BASE_GRID x
inline constexpr int kBaseHeight = 90;       // BASE_GRID y
inline constexpr int kDepthSlices = 64;      // BASE_GRID z, fixed for every level
inline constexpr int kScaleDenominator = 2;  // the scale of a level is kLevelNumerator[level] / kScaleDenominator
inline constexpr int kLevelNumerator[kLevels] = {1, 2, 4};  // 0.5, 1.0, 2.0

struct FroxelDims {
    int x;
    int y;
    int z;
};

/// The grid of a level. The caller passes 0, 1 or 2; any other level is clamped to the reference level.
[[nodiscard]] constexpr FroxelDims FroxelDimsOf(int level) noexcept {
    const int l = (level < 0 || level >= kLevels) ? kReferenceLevel : level;
    return FroxelDims{kBaseWidth * kLevelNumerator[l] / kScaleDenominator,
                      kBaseHeight * kLevelNumerator[l] / kScaleDenominator, kDepthSlices};
}

/// The froxel count of a level (x * y * z), as the cost proxy of the Python flow counts it.
[[nodiscard]] constexpr std::int64_t FroxelCountOf(int level) noexcept {
    const FroxelDims d = FroxelDimsOf(level);
    return static_cast<std::int64_t>(d.x) * d.y * d.z;
}

} // namespace nosp::x108
