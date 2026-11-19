#pragma once

// Idea 164 (idea 148 with a wide pose table): the pure parts, no GL and no file access besides the table reader, so the
// self-check runs without a window. Plan: .ignore/implementation/plan_tiled_lights_wide_pose_table.md.
//
// The tile test is idea 106's (x106_tiles): a light is in a tile when its sphere is not behind any of the tile's four side
// planes (through the eye) by more than its radius. Every tile of a column shares its left and right plane and every tile
// of a row its top and bottom plane, so the test is separable: lights(tile i, j) = column set(i) AND row set(j). The
// binned build therefore tests each light against the across + 1 and down + 1 boundary planes only (34 planes for a
// 16 x 16 grid, 8 lights per AVX step), keeps one bit set of lights per column and per row, and writes each tile's list
// from one AND of two bit sets. No (tile, light) pair is tested.
//
// Shared boundary planes (BuildPlanes): plane x[i] passes through the eye and the image column px = i * tile, its normal
// points to the right of the image; plane y[j] through the image row py = j * tile, its normal points down the image.
//   column i keeps a light when  x[i] . d >= -r  and  x[i + 1] . d <= r
//   row j keeps a light when     y[j] . d >= -r  and  y[j + 1] . d <= r          (d = light centre - eye, r its radius)
// MaterialiseFrusta writes the same planes as idea 106's TileFrustum (inward normals: y[j], -x[i + 1], -y[j + 1], x[i]),
// so idea 106's CullBaseline on them is the brute-force build of the SAME test with the SAME floats: the binned list must
// equal it pair for pair (the tool checks it on every view; the dot is (nx*dx + ny*dy) + nz*dz in both, no FMA).
//
// The lists are the hand-off format: grid[2 t] = offset, grid[2 t + 1] = count (uint32) per tile, row-major, and uint16
// light indices, increasing within a tile (the order idea 106's pair list has).
//
// The pose table (part B). Key of a view, five numbers about the light ball (ball = light set centre of the view):
//   u       unit(eye - ball)            -> cube-map cell, 6 * perSide^2 cells (no pole is special on the cube)
//   logr    log(|eye - ball| / radius)  -> band in [lo, hi], `bands` bands
//   a, b    the view axis about -u: forward = unit(-u + alpha t1 + beta t2), t1 and t2 the tangent frame of u's cube face
//           (see Tangents in x164_table.cpp; no world up, so no pole); a = alpha |eye - ball| / radius, b likewise
//           -> angleCells x angleCells cells over [-amax, amax]
// These five fix every light's camera-space position (the up vector is the world's). A view outside a range, with
// another field of view, or whose view axis is exactly vertical (MakeView has no basis for it) is a miss.
// Value of a cell: the binned lists at the cell's centre pose with every light's radius grown by
//   marginScale * max over the cell's lattice poses of ( |k d_s - d_c| + max(0, k r - r) ) + absEps * radius,
// k = |e_c| / |e_s| (the tile test is scale free, so a pose is compared at the centre pose's eye distance). A plane test is
// 1-Lipschitz in the light position, so a light a pose of the cell keeps is kept by the cell (conservative when the
// lattice maximum bounds the cell's; the tool counts the missed pairs on the held-out views, the gate needs none).
// File: "X164", int32 version 1, perSide, bands, angleCells, tiles, lights, int32 0, double lo, hi, amax, fovy, radius,
// uint64 cells, uint64 blob bytes, uint64 offsets[cells + 1], blob. A cell's bytes: uint16 count per tile, then its
// uint16 light indices; no bytes = not filled (a miss).

#include "x106_tiles.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x164 {

using nosp::x106::Light;
using nosp::x106::TileFrustum;
using nosp::x106::Vec3;
using nosp::x106::View;

[[nodiscard]] constexpr std::size_t Pad8(std::size_t n) noexcept { return (n + 7) / 8 * 8; }

/// The boundary planes of one view, as arrays of normal components (padded to a multiple of 8).
struct Planes {
    std::size_t across = 0;
    std::size_t down = 0;
    std::vector<float> x[3]; ///< across + 1 planes
    std::vector<float> y[3]; ///< down + 1 planes
};

void BuildPlanes(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile, Planes& out);

/// The planes as idea 106's tile frusta (across * down entries, row-major).
void MaterialiseFrusta(const Planes& planes, std::span<TileFrustum> out) noexcept;

/// Per-tile light lists in the hand-off format.
struct Lists {
    std::vector<std::uint32_t> grid; ///< 2 per tile: offset, count
    std::vector<std::uint16_t> idx;  ///< capacity tiles * lights
    std::size_t count = 0;
    void Resize(std::size_t tiles, std::size_t lights);
    [[nodiscard]] std::size_t Tiles() const noexcept { return grid.size() / 2; }
    [[nodiscard]] std::size_t Bytes() const noexcept { return grid.size() * 4 + count * 2; }
};

/// Work memory of the binned build (allocated once).
struct Scratch {
    std::size_t lights = 0, padded = 0, words = 0;
    std::vector<float> dx, dy, dz, r, nr;
    std::vector<std::uint64_t> ge, le;   ///< (planes) x words, reused for x then y
    std::vector<std::uint64_t> col, row; ///< across x words, down x words
    void Prepare(std::size_t lightCount, std::size_t across, std::size_t down);
};

/// True when the CPU reports AVX2.
[[nodiscard]] bool CpuHasAvx2() noexcept;

/// The binned build: the lists of every tile. Returns the number of kept pairs. \p simd false forces the scalar path
/// (same floats, same lists). \p out must be Resize'd, \p s Prepare'd for these lights and this grid.
std::size_t BinnedLists(const Planes& planes, Vec3 eye, std::span<const Light> lights, Scratch& s, Lists& out,
                        bool simd) noexcept;

/// A tile-major pair list (t * lights + l, increasing) as lists. Returns the pair count.
std::size_t PairsToLists(std::span<const std::uint32_t> pairs, std::size_t lights, Lists& out) noexcept;

/// The lists as idea 106's pair list.
void ListsToPairs(const Lists& lists, std::size_t lights, std::vector<std::uint32_t>& pairs);

/// The oracle lower bound: the finished lists copied into the hand-off buffers. Returns the pair count.
std::size_t CopyLists(const Lists& ready, Lists& out) noexcept;

/// The per-tile light loop of the timed path (the shading stand-in; the same code in every arm): out[t] = the sum of
/// att[index] over tile t's list, for every tile. Returns the sum over all tiles. att holds one value per light.
float ShadeTiles(const Lists& lists, const float* att, float* out) noexcept;

// ---- the pose table -----------------------------------------------------------------------------------------------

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

/// The key of a view, or -1 for a miss. \p ball is the light set centre of the view.
[[nodiscard]] int PoseKey(const PoseSpec& spec, const double eye[3], const double target[3], const double ball[3],
                          double fovy) noexcept;

/// The pose at fractions frac[0..5) in [0, 1] of cell \p key (cube u, cube v, band, a, b): the eye relative to the ball
/// (\p e) and the unit view axis (\p f). False only for a view axis that is exactly vertical (no camera basis).
[[nodiscard]] bool PoseFromCell(const PoseSpec& spec, std::size_t key, const double frac[5], double e[3], double f[3]) noexcept;

/// Camera-space coordinates (right, up, forward; idea 106's MakeView basis, world up (0, 1, 0)) of point \p q for an eye at
/// \p e looking along the unit axis \p f. False when f is parallel to the world up.
[[nodiscard]] bool CameraSpace(const double e[3], const double f[3], const double q[3], double out[3]) noexcept;

struct PoseTable {
    PoseSpec spec;
    std::size_t tiles = 0, lights = 0;
    std::vector<std::uint64_t> offsets; ///< cells + 1
    std::vector<std::uint8_t> blob;
    [[nodiscard]] bool Filled(std::size_t key) const noexcept { return offsets[key + 1] > offsets[key]; }
    [[nodiscard]] std::size_t Bytes() const noexcept { return offsets.size() * 8 + blob.size(); }
};

/// The lists of a filled cell into the hand-off buffers (a prefix sum of the counts and one copy). Returns the pair count.
std::size_t TableLists(const PoseTable& table, std::size_t key, Lists& out) noexcept;

/// Evicts a cell's bytes from the CPU caches (the cold-entry pass; never on the gated path).
void FlushCell(const PoseTable& table, std::size_t key) noexcept;

std::vector<std::uint8_t> SerialiseTable(const PoseTable& table);
bool ParseTable(std::span<const std::uint8_t> bytes, PoseTable& table, std::string& err);
bool ReadTable(const std::string& path, PoseTable& table, std::string& err);

struct FillOptions {
    int samples = 3;          ///< lattice points per axis (corners included), at least 2
    double marginScale = 1.1; ///< multiplies the lattice maximum of the displacement
    double absEps = 1e-3;     ///< added margin, in region radii
    double capY = 1.0;        ///< cells whose every lattice direction has y above this are left empty (1 = none)
    std::uint64_t maxBytes = 0;
    std::uint32_t width = 0, height = 0, tile = 0;
};

struct FillStats {
    std::size_t cells = 0, filled = 0, skippedCap = 0, skippedDegenerate = 0;
    std::uint64_t pairs = 0;
    double deltaMax = 0.0, deltaSum = 0.0; ///< the radius growth, in region radii (max, and summed over filled cell x light)
    bool tooLarge = false;
};

/// Fills every cell of \p spec for \p lights given relative to the ball centre. False (stats.tooLarge) when the table
/// would pass options.maxBytes.
bool FillTable(const PoseSpec& spec, std::span<const Light> lights, const FillOptions& options, PoseTable& table,
               FillStats& stats, bool simd);

} // namespace nosp::x164
