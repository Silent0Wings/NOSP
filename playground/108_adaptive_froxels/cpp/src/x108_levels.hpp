#pragma once

// Idea 108: the froxel levels, the screen tiles and the atlas layout (plan .ignore/implementation/plan_adaptive_froxels.md,
// sections 3.2 and 3.4). Header-only and pure: the same numbers as scripts/adaptive_froxels_core.py (LEVEL_SCALE, BASE_GRID,
// DEPTH_SLICES, TILES_X, TILES_Y). A level scales the base grid of 160 x 90 x 64 in x and y only; the depth slices stay 64.
//
// The scale is kept as an integer fraction (num / 2) so every level is exact: level 0 is x 1/2, level 1 is x 1, level 2 is
// x 2 (80 x 45, 160 x 90 and 320 x 180 in x and y).
//
// Screen tiles: the screen is cut into kTilesX x kTilesY tiles (10 x 5), the same at every level. Tile t = row * kTilesX +
// column, row 0 at the top. A tile at a level is (W / 10) x (H / 5) cells in x and y, times 64 slices.
//
// Atlas: each slice of the fog volume is one RGBA32F texture of kAtlasWidth x kAtlasHeight texels. The three level grids sit
// side by side: level l occupies columns kAtlasOffset[l] .. kAtlasOffset[l] + W_l - 1 and rows 0 .. H_l - 1. A tile at level
// l is drawn into its own cells of that block, so one draw per slice covers every tile at whatever level it has.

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
inline constexpr int kTilesX = 10;           // screen tiles across
inline constexpr int kTilesY = 5;            // screen tiles down
inline constexpr int kTileCount = kTilesX * kTilesY;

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

/// The froxel count of a level's whole grid (x * y * z).
[[nodiscard]] constexpr std::int64_t FroxelCountOf(int level) noexcept {
    const FroxelDims d = FroxelDimsOf(level);
    return static_cast<std::int64_t>(d.x) * d.y * d.z;
}

/// The froxels of one screen tile at a level: (x / kTilesX) * (y / kTilesY) * z.
[[nodiscard]] constexpr std::int64_t TileFroxelsOf(int level) noexcept {
    const FroxelDims d = FroxelDimsOf(level);
    return static_cast<std::int64_t>(d.x / kTilesX) * (d.y / kTilesY) * d.z;
}

/// Atlas columns of each level's block: the sum of the widths of the lower levels (0, 80, 240).
[[nodiscard]] constexpr int AtlasOffsetOf(int level) noexcept {
    int off = 0;
    for (int l = 0; l < level; ++l) off += FroxelDimsOf(l).x;
    return off;
}

inline constexpr int kAtlasWidth = 560;   // 80 + 160 + 320
inline constexpr int kAtlasHeight = 180;  // the reference height

static_assert(FroxelDimsOf(0).x == 80 && FroxelDimsOf(0).y == 45, "level 0 is 80 x 45");
static_assert(FroxelDimsOf(1).x == 160 && FroxelDimsOf(1).y == 90, "level 1 is 160 x 90");
static_assert(FroxelDimsOf(2).x == 320 && FroxelDimsOf(2).y == 180, "level 2 is 320 x 180");
static_assert(AtlasOffsetOf(0) == 0 && AtlasOffsetOf(1) == 80 && AtlasOffsetOf(2) == 240, "atlas block offsets");
static_assert(AtlasOffsetOf(kLevels - 1) + FroxelDimsOf(kLevels - 1).x == kAtlasWidth, "atlas width");
static_assert(TileFroxelsOf(kFixedLevel) * kTileCount == FroxelCountOf(kFixedLevel), "tiles cover the fixed grid");

} // namespace nosp::x108
