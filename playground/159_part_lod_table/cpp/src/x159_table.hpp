// Idea 159: the part-level table, CPU side. Pure helpers (no GL, no network): the table index, the packing of
// levels into words, the camera's row lookup and the distance rule. Plan: .ignore/implementation/plan_part_lod_table.md.
//
// The table: kRows rows (kDirections directions x kBands distance bands), one level byte per group (0..3). The index
// file names the direction vectors (unit, from the rig centre) and the two distance edges that make the bands:
//   band 0: distance <= e1, band 1: e1 < distance <= e2, band 2: distance > e2.
// A row is looked up for a camera by its nearest direction (largest dot product) and its band. No network runs anywhere.
#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <sstream>
#include <span>
#include <string>

namespace nosp::x159 {

struct Point3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

inline constexpr std::size_t kDirections = 36;
inline constexpr std::size_t kBands = 3;
inline constexpr std::size_t kRows = kDirections * kBands;
inline constexpr std::uint8_t kMaxLevel = 3;

/// Words of four level bytes for \p groups groups.
[[nodiscard]] inline std::size_t WordsForGroups(std::size_t groups) noexcept { return (groups + 3) / 4; }

/// Four level bytes per word, group g in byte g % 4 of word g / 4 (the layout of the select shader).
inline void PackLevels(std::span<const std::uint8_t> levels, std::span<std::uint32_t> words) noexcept {
    for (std::size_t w = 0; w < words.size(); ++w) words[w] = 0u;
    for (std::size_t g = 0; g < levels.size(); ++g) {
        words[g / 4] |= static_cast<std::uint32_t>(levels[g]) << (8u * (g % 4));
    }
}

/// The level of group g in packed words (the same arithmetic as the select shader).
[[nodiscard]] inline std::uint8_t LevelOfPacked(std::span<const std::uint32_t> words, std::size_t g) noexcept {
    return static_cast<std::uint8_t>((words[g / 4] >> (8u * (g % 4))) & 0xFFu);
}

struct TableIndex {
    std::size_t rows = 0;
    std::size_t groups = 0;
    std::array<std::array<float, 3>, kDirections> dirs{};
    float e1 = 0.0f;
    float e2 = 0.0f;
};

/// Parses the index text. Format (one item per line, in this order):
///   table_index v1 / rows 108 / groups G / dirs 36 / 36 lines "x y z" / edges E1 E2
/// False with \p err when a line is missing, a number does not parse, the sizes disagree with \p groups or the edges
/// are not 0 < E1 <= E2.
inline bool ParseIndex(const std::string& text, std::size_t groups, TableIndex& out, std::string& err) {
    std::istringstream in(text);
    std::string word;
    std::string version;
    in >> word >> version;
    if (word != "table_index" || version != "v1") {
        err = "the index does not start with 'table_index v1'";
        return false;
    }
    std::size_t rows = 0;
    std::size_t g = 0;
    std::size_t dirs = 0;
    in >> word >> rows;
    if (word != "rows") { err = "index: expected 'rows N'"; return false; }
    in >> word >> g;
    if (word != "groups") { err = "index: expected 'groups G'"; return false; }
    in >> word >> dirs;
    if (word != "dirs") { err = "index: expected 'dirs D'"; return false; }
    if (rows != kRows || dirs != kDirections || g != groups) {
        err = "index sizes: rows " + std::to_string(rows) + " (want " + std::to_string(kRows) + "), dirs " +
              std::to_string(dirs) + " (want " + std::to_string(kDirections) + "), groups " + std::to_string(g) +
              " (want " + std::to_string(groups) + ")";
        return false;
    }
    TableIndex idx;
    idx.rows = rows;
    idx.groups = g;
    for (std::size_t i = 0; i < kDirections; ++i) {
        for (std::size_t k = 0; k < 3; ++k) {
            if (!(in >> idx.dirs[i][k])) { err = "index: a direction is missing"; return false; }
        }
        const float norm = std::sqrt(idx.dirs[i][0] * idx.dirs[i][0] + idx.dirs[i][1] * idx.dirs[i][1] +
                                     idx.dirs[i][2] * idx.dirs[i][2]);
        if (!(std::fabs(norm - 1.0f) < 1e-3f)) { err = "index: a direction is not a unit vector"; return false; }
    }
    in >> word;
    if (word != "edges" || !(in >> idx.e1 >> idx.e2)) { err = "index: expected 'edges E1 E2'"; return false; }
    if (!(idx.e1 > 0.0f && idx.e1 <= idx.e2)) { err = "index: the edges must satisfy 0 < E1 <= E2"; return false; }
    out = idx;
    return true;
}

/// The row of a camera: the nearest direction from the rig centre (largest dot product), times the band of its distance.
/// A camera at the rig centre takes direction 0 and band 0.
[[nodiscard]] inline std::uint32_t LookupRow(const TableIndex& idx, Point3 camera, Point3 rig) noexcept {
    const float vx = camera.x - rig.x;
    const float vy = camera.y - rig.y;
    const float vz = camera.z - rig.z;
    const float d = std::sqrt(vx * vx + vy * vy + vz * vz);
    std::uint32_t best = 0;
    if (d > 0.0f) {
        const float ux = vx / d;
        const float uy = vy / d;
        const float uz = vz / d;
        float bestDot = -2.0f;
        for (std::uint32_t i = 0; i < kDirections; ++i) {
            const float dot = ux * idx.dirs[i][0] + uy * idx.dirs[i][1] + uz * idx.dirs[i][2];
            if (dot > bestDot) {
                bestDot = dot;
                best = i;
            }
        }
    }
    const std::uint32_t band = d > idx.e2 ? 2u : (d > idx.e1 ? 1u : 0u);
    return best * static_cast<std::uint32_t>(kBands) + band;
}

/// The distance rule (idea 154's, unchanged): level 2 when d > t2, else 1 when d > t1, else 0.
[[nodiscard]] inline std::uint8_t RuleLevel(float d, float t1, float t2) noexcept {
    return d > t2 ? std::uint8_t{ 2 } : (d > t1 ? std::uint8_t{ 1 } : std::uint8_t{ 0 });
}

} // namespace nosp::x159
