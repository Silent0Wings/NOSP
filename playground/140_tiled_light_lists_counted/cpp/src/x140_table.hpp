#pragma once

// Idea 140 (idea 106's tiled light lists with the inference counted): the build-time keep-mask table and its O(1) lookup,
// and the cull over a keep bitmask. Pure C++, no GL, no ORT, so the self-check runs without a window.
// Plan: .ignore/implementation/plan_tiled_light_lists_counted.md, sections 3.3 and 3.5.
//
// Key (the same formula as scripts/counted_core.py, table_key; idea 65's cube-map cell, as idea 132 documents it):
//   d = unit(eye - light ball centre), logr = log(|eye - light ball centre| / region radius)
//   axis = argmax |d| (first maximum wins), negative = d[axis] < 0, u_axis = (axis + 1) % 3, v_axis = (axis + 2) % 3
//   u = clamp(floor((d[u_axis] / |d[axis]| + 1) * 0.5 * per_side), 0, per_side - 1), v likewise
//   cell = (axis * 2 + negative) * per_side^2 + u * per_side + v
//   band = -1 (a miss) when logr < lo or logr > hi, else min(floor((logr - lo) / (hi - lo) * bands), bands - 1)
//   key  = cell * bands + band, or -1 for a miss
//
// Table file (little endian), written by counted_core.write_table:
//   char[4] "X140", int32 version (1), int32 per_side, int32 bands, float64 lo, float64 hi, int32 tiles, int32 lights,
//   int32 K (= 6 * per_side^2 * bands), uint8 status[K] (0 confident, 1 unsure, 2 empty),
//   uint8 mask[K][tiles * lights / 8] (pair p = t * lights + l is bit p & 7 of byte p >> 3, least significant bit first).

#include "x106_tiles.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x140 {

enum class Status : std::uint8_t { Confident = 0, Unsure = 1, Empty = 2 };

/// The cube-map cell of a direction (need not be unit). A zero direction maps to u = v = 0 of face 0.
[[nodiscard]] int CubeCell(const double d[3], int perSide) noexcept;

/// The distance band of logr in [lo, hi] split into `bands`, or -1 when logr is outside [lo, hi] or not finite.
[[nodiscard]] int Band(double logr, double lo, double hi, int bands) noexcept;

/// cell * bands + band, or -1 for a miss.
[[nodiscard]] int TableKey(const double d[3], double logr, int perSide, int bands, double lo, double hi) noexcept;

struct KeepTable {
    int perSide = 0;
    int bands = 0;
    double lo = 0.0;
    double hi = 0.0;
    std::size_t tiles = 0;
    std::size_t lights = 0;
    std::size_t entries = 0;
    std::size_t rowBytes = 0;          ///< tiles * lights / 8
    std::vector<std::uint8_t> status;  ///< one per entry
    std::vector<std::uint8_t> masks;   ///< entries * rowBytes

    [[nodiscard]] const std::uint8_t* Row(std::size_t key) const noexcept { return masks.data() + key * rowBytes; }
};

/// Parses the table file bytes. False with \p err set on a bad magic, version, size or field.
bool ParseTable(std::span<const std::uint8_t> bytes, KeepTable& out, std::string& err);

/// Reads and parses a table file.
bool ReadTable(const std::string& path, KeepTable& out, std::string& err);

/// The learned build over a keep bitmask: only the pairs whose bit is set are tested against the tile's frustum. Writes
/// the kept pairs into \p out (tile-major, increasing) and returns their count; \p tests grows by one per tested pair.
/// lights must be a multiple of 8 (each tile starts on a byte).
std::size_t CullBits(std::span<const nosp::x106::TileFrustum> frusta, nosp::x106::Vec3 eye,
                     std::span<const nosp::x106::Light> lights, const std::uint8_t* bits, std::span<std::uint32_t> out,
                     std::uint64_t& tests) noexcept;

} // namespace nosp::x140
