// Idea 179: winner 145's stored table for the reported arm table145. A COPY of the table reader and the key rule of
// idea 174's tool (playground/174_scene_table_gpu_bins_pass/cpp/src, "stored tables and the object-frame key"), which
// is itself winner 168's reader of winner 145's table. Nothing of those ideas is edited. Header only, no OpenGL.
//
// A stored table is idea 132's 288-key answer table of one mesh and seed (1 = draw the group), exported by
// scripts/table_export.py. File: int32 magic, int32 K (288), int32 G (groups), uint8 rows[K * G], uint8 constant[G].
// Key (idea 73's cell_band): cube cell of the direction (4 x 4 cells per face) * 3 + band, band = [0, 1, 2, 2, 2, 2][shell].
// The shell is the view's distance in units of R: the nearest of 0.4, 0.6, 1, 2, 4, 8 on a linear scale, ties to the
// lower shell. Beyond 8 R the shell is 5 (band 2).
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::x179 {

inline constexpr std::int32_t kTableMagic = 0x38363154;  // "T168" as little-endian int32
inline constexpr int kCellsPerSide = 4;
inline constexpr int kShells = 6;
inline constexpr int kBands = 3;
inline constexpr int kBandOfShell[kShells] = { 0, 1, 2, 2, 2, 2 };
inline constexpr double kShellScale[kShells] = { 0.4, 0.6, 1.0, 2.0, 4.0, 8.0 };

struct StoredTable {
    std::uint32_t keys = 0;
    std::uint32_t groups = 0;
    std::vector<std::uint8_t> rows;      ///< keys x groups, row-major, 1 = draw the group
    std::vector<std::uint8_t> constant;  ///< groups: the any-view-keeps row (not used by a key of the table)
};

inline StoredTable ParseStoredTable(const std::vector<char>& raw, const std::string& path) {
    const auto fail = [&path](const char* what) { throw std::runtime_error(std::string(what) + ": " + path); };
    if (raw.size() < 12) fail("stored table too short");
    std::int32_t head[3] = { 0, 0, 0 };
    std::memcpy(head, raw.data(), 12);
    if (head[0] != kTableMagic) fail("not a stored table (bad magic)");
    if (head[1] < 1 || head[2] < 1) fail("stored table without keys or groups");
    StoredTable t;
    t.keys = static_cast<std::uint32_t>(head[1]);
    t.groups = static_cast<std::uint32_t>(head[2]);
    const std::size_t rowBytes = std::size_t{ t.keys } * t.groups;
    if (raw.size() != 12 + rowBytes + t.groups) fail("stored table size does not match its header");
    t.rows.resize(rowBytes);
    t.constant.resize(t.groups);
    std::memcpy(t.rows.data(), raw.data() + 12, rowBytes);
    std::memcpy(t.constant.data(), raw.data() + 12 + rowBytes, t.groups);
    for (const std::uint8_t v : t.rows) if (v > 1) fail("stored table rows must be 0 or 1");
    return t;
}

/// Idea 65's cell_index (4 x 4 per face) of one direction, in double and in numpy's order of operations.
inline int TableCell(double x, double y, double z) {
    const double c[3] = { x, y, z };
    int axis = 0;
    for (int i = 1; i < 3; ++i) if (std::fabs(c[i]) > std::fabs(c[axis])) axis = i;  // first of equal maxima
    const int negative = c[axis] < 0.0 ? 1 : 0;
    const double dominant = std::fabs(c[axis]);
    const auto side = [&](int k) {
        const int v = static_cast<int>(std::floor((c[k] / dominant + 1.0) * 0.5 * kCellsPerSide));
        return std::clamp(v, 0, kCellsPerSide - 1);
    };
    const int u = side((axis + 1) % 3), v = side((axis + 2) % 3);
    return (axis * 2 + negative) * kCellsPerSide * kCellsPerSide + u * kCellsPerSide + v;
}

/// The shell (0..5) of a distance in units of R: the nearest scale on a linear scale, the first of equal gaps.
inline int TableShellOfRatio(double ratio) {
    int best = 0;
    double bestGap = std::fabs(ratio - kShellScale[0]);
    for (int s = 1; s < kShells; ++s) {
        const double gap = std::fabs(ratio - kShellScale[s]);
        if (gap < bestGap) { best = s; bestGap = gap; }
    }
    return best;
}

/// The table key of a camera: cell x 3 + band of its shell. (dx, dy, dz) = eye - rig centre, unit = R.
inline std::uint32_t TableKeyOfEye(double dx, double dy, double dz, double unit) {
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(dist > 0.0) || !(unit > 0.0)) return 0;
    const int shell = TableShellOfRatio(dist / unit);
    return static_cast<std::uint32_t>(TableCell(dx, dy, dz) * kBands + kBandOfShell[shell]);
}

}  // namespace nosp::x179
