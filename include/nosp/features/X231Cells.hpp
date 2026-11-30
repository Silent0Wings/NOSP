#pragma once
// App copy of winner 231's x231_cells.hpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 2c28b6ddd618a0e6...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.

// Idea 231: balanced k-d cells of a splat cloud (copy of idea 230's cells). Offline only: BuildCells allocates and reorders the cloud.
// Plan: .ignore/implementation/plan_231_splat_single_onion_cache.md, sections 2.A and 3.2 (the copy of plan_230 sections 2.1 and 3.3).

#include "nosp/render/SplatCloud.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features::x231 {

inline constexpr int kMaxCellDepth = 12;
inline constexpr std::size_t kMaskWords = 64;           // 4096 bits; unused high bits are 0

struct Cells {
    std::uint32_t count = 0; int depth = 0;
    std::vector<std::uint32_t> start;      // count + 1: splat range of cell c is [start[c], start[c+1])
    std::vector<float> box;                // count * 6: min xyz, max xyz of the 3-sigma boxes (nosp::render::SplatAabb)
    std::vector<float> centre, radius;     // count * 3 (box middle), count (half diagonal)
    std::vector<float> region;             // count * 6: the k-d region; regions tile the box of all centres
    std::vector<std::uint32_t> nbrStart, nbr;  // CSR, ascending: cells whose closed regions intersect, self left out
    std::vector<std::uint32_t> origIndex;  // splats: new index -> index in the file
};

/// Split \p cloud into 2^depth balanced k-d cells and reorder it so each cell is one contiguous range.
/// Fails when depth is outside 1..12, when there are fewer than 4 x 2^depth splats, or when the covariances are
/// missing. On failure \p err is set and \p cloud is left unchanged.
[[nodiscard]] bool BuildCells(nosp::render::SplatCloud& cloud, int depth, Cells& out, std::string& err);

/// Write \p c as one JSON object (numbers with %.9g). False when the file cannot be written.
[[nodiscard]] bool WriteCellsJson(const Cells& c, const std::string& path);

} // namespace nosp::features::x231
