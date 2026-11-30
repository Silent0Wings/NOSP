#pragma once

// Idea 230: balanced k-d cells of a splat cloud. Offline only: BuildCells allocates and reorders the cloud.
// Plan: .ignore/implementation/plan_230_splat_cells_view_stop.md, sections 2.1 and 3.3.

#include "nosp/render/SplatCloud.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace x233 {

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

/// Sort the splats inside every cell by contribution, largest first: key opacity * a * b with a and b the two largest
/// of the three scale sigmas; ties by ascending original index (plan 233, section 2). Permutes every splat array of
/// \p cloud and cells.origIndex the same way; cell ranges, boxes, centres, radii and regions do not change. Offline
/// only (allocates). False (err set, nothing changed) when an array of the cloud or cells.origIndex has the wrong size
/// or a key is not finite.
[[nodiscard]] bool SortCellsByContribution(nosp::render::SplatCloud& cloud, Cells& cells, std::string& err);

/// Write \p c as one JSON object (numbers with %.9g). False when the file cannot be written.
[[nodiscard]] bool WriteCellsJson(const Cells& c, const std::string& path);

} // namespace x233
