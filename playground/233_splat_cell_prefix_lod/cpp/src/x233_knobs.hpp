#pragma once

// Idea 233 (plan_233_235_splat_knobs sections 2 and 3.1). NEW in this idea, not in idea 230's copy: the region grid of the
// screen, the cap and prefix lengths, the per-view knob rows (stop level per region, cap share per region, prefix share
// per view) and the knob file loader. Loaders allocate and check every value; Find, the grid and the lengths do not
// allocate and are noexcept.

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace x233 {

inline constexpr int kMaxRegions = 64;
inline constexpr int kMaxCapRungs = 8;     // cap ladder values plus the appended 1.0
inline constexpr int kMaxPrefixRungs = 8;  // prefix ladder values plus the appended 1.0

/// Screen regions: square blocks of regionTiles x regionTiles tiles (a tile is nosp::render::kSplatTileSize pixels).
struct RegionGrid {
    int regionTiles = 8, tilesX = 0, tilesY = 0, regionsX = 0, regionsY = 0;

    [[nodiscard]] int Count() const noexcept { return regionsX * regionsY; }
    /// Region of tile (tx, ty): (ty / regionTiles) * regionsX + tx / regionTiles.
    [[nodiscard]] int RegionOfTile(int tx, int ty) const noexcept {
        return (ty / regionTiles) * regionsX + tx / regionTiles;
    }
};

/// Grid for a picture of width x height pixels. regionTiles below 1 is treated as 1.
[[nodiscard]] RegionGrid MakeRegionGrid(int width, int height, int regionTiles) noexcept;

/// Keys a tile list of len keys walks under a cap share: len when share >= 1 or len == 0, else
/// min(len, max(1, ceil(len * share))).
[[nodiscard]] std::uint32_t CapLength(std::uint32_t len, float share) noexcept;

/// Splats a cell of len splats keeps under a prefix share. Same formula as CapLength.
[[nodiscard]] std::uint32_t PrefixLength(std::uint32_t len, float share) noexcept;

/// The knobs of one view: the prefix share of its cells, and per screen region the pixel stop level and the cap share.
struct KnobRow {
    float prefixFrac = 1.0f;
    float stopT[kMaxRegions] = {};
    float capFrac[kMaxRegions] = {};
};

/// Knob file (magic 2332): one row per view id, ascending. Load is the only code that allocates.
class KnobTable {
public:
    /// Reads and checks the knob file. Returns false and sets err (a short reason) on any failure; the table is then empty.
    [[nodiscard]] bool Load(const std::string& path, std::string& err);
    /// Row of a view id, or nullptr when the view is not in the table (binary search, no allocation).
    [[nodiscard]] const KnobRow* Find(long long viewId) const noexcept;
    /// Regions per picture the rows were written for.
    [[nodiscard]] int Regions() const noexcept;
    /// Tiles per region side the rows were written for.
    [[nodiscard]] int RegionTiles() const noexcept;
    /// Number of rows.
    [[nodiscard]] std::size_t Size() const noexcept;
    /// True when some row has prefixFrac below 1.
    [[nodiscard]] bool AnyPrefix() const noexcept;

private:
    std::vector<std::int64_t> viewId_;
    std::vector<KnobRow> rows_;
    int regions_ = 0, regionTiles_ = 0;
    bool anyPrefix_ = false;
};

/// sRGB display encoding of a linear value (the tool's Shown()): clamped to [0, 1], then the sRGB curve.
inline float DisplayEncode(float v) noexcept {
    const float c = std::clamp(v, 0.0f, 1.0f);
    return c <= 0.0031308f ? 12.92f * c : 1.055f * std::pow(c, 1.0f / 2.4f) - 0.055f;
}

} // namespace x233
