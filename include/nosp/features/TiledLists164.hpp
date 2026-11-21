// Winner 164's tile light lists, read only from winning_ideas/164_tiled_lights_wide_pose_table/cpp/src (x164_table.hpp/.cpp,
// and idea 106's MakeView and BuildPlanes as the winner's x106/x164 code uses them). Plan: WORKER_BRIEF_batch2.md, unit U10.
//
// Pure arithmetic: no GL, no files. The feature (Feature164TiledLights.cpp) reads the inputs and calls these.
//   - The tile test (idea 106's): a light is in a tile when its sphere is not behind any of the tile's four side planes by
//     more than its radius. Every tile of a column shares its left and right plane and every tile of a row its top and
//     bottom plane, so the binned build tests each light against the across + 1 and down + 1 boundary planes only, keeps
//     one bit set per column and per row, and writes each tile's list from one AND of two bit sets.
//   - The wide pose table: the key of a view is its cube-map cell of the eye direction about the light ball, its distance
//     band and its view-axis cell (five numbers). A table cell holds the binned lists at the cell's centre pose, with every
//     light's radius grown by a margin over the cell's pose lattice, so a hit's lists are a conservative superset.
//   - The hand-off lists: grid[2 t] = offset, grid[2 t + 1] = count (uint32) per tile, row-major; idx = uint16 light
//     indices, increasing within a tile.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <vector>

namespace nosp::features::tiled164 {

struct Vec3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};

struct Light {
    Vec3 centre{};
    float radius = 0.0f;
};

/// The camera basis of one view (idea 106's MakeView): unit forward, right, up and the half extents of the image plane.
struct View {
    Vec3 eye{};
    Vec3 forward{};
    Vec3 right{};
    Vec3 up{};
    float tanHalfY = 0.0f;
    float tanHalfX = 0.0f;
};

/// The view from \p eye towards \p target with world up (0, 1, 0), a vertical field of view in degrees and an aspect ratio.
[[nodiscard]] View MakeView(Vec3 eye, Vec3 target, float fovyDegrees, float aspect) noexcept;

/// The boundary planes of one view, as normal components (padded to a multiple of 8).
struct Planes {
    std::size_t across = 0;
    std::size_t down = 0;
    std::vector<float> x[3]; ///< across + 1 planes
    std::vector<float> y[3]; ///< down + 1 planes
};

void BuildPlanes(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile, Planes& out);

/// Per-tile light lists in the hand-off format.
struct Lists {
    std::vector<std::uint32_t> grid; ///< 2 per tile: offset, count
    std::vector<std::uint16_t> idx;  ///< capacity tiles * lights
    std::size_t count = 0;           ///< pairs
    void Resize(std::size_t tiles, std::size_t lights);
    [[nodiscard]] std::size_t Tiles() const noexcept { return grid.size() / 2; }
};

/// Work memory of the binned build (allocated once).
struct Scratch {
    std::size_t lights = 0, padded = 0, words = 0;
    std::vector<float> dx, dy, dz, r, nr;
    std::vector<std::uint64_t> ge, le;   ///< (planes) x words
    std::vector<std::uint64_t> col, row; ///< across x words, down x words
    void Prepare(std::size_t lightCount, std::size_t across, std::size_t down);
};

/// True when the CPU reports AVX2 (the same floats and lists as the scalar path; no FMA).
[[nodiscard]] bool CpuHasAvx2() noexcept;

/// The binned build: the lists of every tile of \p planes for \p lights seen from \p eye. Returns the pairs kept.
std::size_t BinnedLists(const Planes& planes, Vec3 eye, std::span<const Light> lights, Scratch& s, Lists& out, bool simd) noexcept;

/// The per-tile light loop (the shading stand-in, the same in every path): out[t] = the sum of att[index] over tile t's
/// list. Returns the sum over all tiles.
float ShadeTiles(const Lists& lists, const float* att, float* out) noexcept;

/// The lists as (tile * lights + light) pairs, and the count of lit tiles of a pair list.
void ListsToPairs(const Lists& lists, std::size_t lights, std::vector<std::uint32_t>& pairs);
[[nodiscard]] std::size_t LitTiles(std::span<const std::uint32_t> pairs, std::size_t lights) noexcept;
/// The FNV-1a hash of the pair list's bytes (idea 106's ListHash: the same bytes, the same hash).
[[nodiscard]] std::uint64_t ListHash(std::span<const std::uint32_t> pairs) noexcept;

// ---- the pose table -------------------------------------------------------------------------------------------------

struct PoseSpec {
    int perSide = 0, bands = 0, angleCells = 0;
    double lo = 0.0, hi = 0.0, amax = 0.0, fovy = 0.0, radius = 0.0;
    [[nodiscard]] std::size_t Cells() const noexcept {
        return static_cast<std::size_t>(6) * static_cast<std::size_t>(perSide) * static_cast<std::size_t>(perSide) *
               static_cast<std::size_t>(bands) * static_cast<std::size_t>(angleCells) * static_cast<std::size_t>(angleCells);
    }
    [[nodiscard]] bool Valid() const noexcept {
        return perSide >= 1 && bands >= 1 && angleCells >= 1 && hi > lo && amax > 0.0 && fovy > 0.0 && fovy < 180.0 &&
               radius > 0.0;
    }
};

/// The key of a view, or -1 for a miss. \p ball is the light set centre of the view (the eye is measured from it).
[[nodiscard]] int PoseKey(const PoseSpec& spec, const double eye[3], const double target[3], const double ball[3],
                          double fovy) noexcept;

struct PoseTable {
    PoseSpec spec;
    std::size_t tiles = 0, lights = 0;
    std::vector<std::uint64_t> offsets; ///< cells + 1
    std::vector<std::uint8_t> blob;     ///< per filled cell: uint16 count per tile, then the uint16 light indices
    [[nodiscard]] bool Filled(std::size_t key) const noexcept { return offsets[key + 1] > offsets[key]; }
    [[nodiscard]] std::size_t Bytes() const noexcept { return offsets.size() * 8 + blob.size(); }
};

/// The lists of a filled cell into \p out (a prefix sum of the counts and one copy). Returns the pair count.
std::size_t TableLists(const PoseTable& table, std::size_t key, Lists& out) noexcept;

struct FillOptions {
    int samples = 3;          ///< lattice points per axis (corners included)
    double marginScale = 1.1; ///< multiplies the lattice maximum of the displacement
    double absEps = 1e-3;     ///< added margin, in region radii
    std::uint64_t maxBytes = 0;
    std::uint32_t width = 0, height = 0, tile = 0;
};

struct FillStats {
    std::size_t cells = 0, filled = 0, skippedDegenerate = 0;
    std::uint64_t pairs = 0;
    bool tooLarge = false;
};

/// Called every few thousand cells with (cells done, cells).
using FillProgressFn = std::function<void(std::size_t done, std::size_t cells)>;

/// Fills every cell of \p spec for \p lights given relative to the ball centre. False (stats.tooLarge) when the table
/// would pass options.maxBytes.
bool FillTable(const PoseSpec& spec, std::span<const Light> lights, const FillOptions& options, PoseTable& table,
               FillStats& stats, bool simd, const FillProgressFn& progress);

/// The table's view ranges from training views (idea 148's rule, the winner's view_ranges): one camera row per view
/// (eye, target, fovy) and its ball. lo, hi = the log distance range widened by logMargin on each side, amax = the largest
/// |a| or |b| times (1 + shiftMargin). False when no view has a direction about its ball.
struct ViewCamera {
    double eye[3] = { 0.0, 0.0, 0.0 };
    double target[3] = { 0.0, 0.0, 0.0 };
};
struct ViewRanges {
    double lo = 0.0, hi = 0.0, amax = 0.0;
};
[[nodiscard]] bool ComputeViewRanges(std::span<const ViewCamera> cams, std::span<const double> balls /* 3 per view */,
                                     double radius, double logMargin, double shiftMargin, ViewRanges& out) noexcept;

} // namespace nosp::features::tiled164
