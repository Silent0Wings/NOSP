#pragma once

// Idea 120: the binary inputs of the tool (tree, planes, probabilities). Loaders run before the timed loop; their vectors
// are owned by the caller. Layouts: plan section 3.4 and scripts/frustum_early_stop_core.py (write_tree_bin, the planes
// and probability files are raw little-endian float32, row-major).

#include <cstdint>
#include <string>
#include <vector>

namespace nosp::x120 {

/// The tree as the flow writes it: int32 N, then left[N], right[N], group[N], then float32 box_min[3N], box_max[3N].
struct TreeData {
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<std::int32_t> group;
    std::vector<float> box_min;
    std::vector<float> box_max;
    std::size_t groups = 0;  // max group index + 1: the kept array length
};

/// Reads a tree file. False with \p error on a short file, a bad count, a child id out of range, or a group index that is
/// not a leaf's.
[[nodiscard]] bool ReadTree(const std::string& path, TreeData& out, std::string& error);

/// Reads a raw float32 file; its element count must be a multiple of \p unit (planes: 24 per view, probs: N per view).
[[nodiscard]] bool ReadFloats(const std::string& path, std::size_t unit, std::vector<float>& out, std::string& error);

}  // namespace nosp::x120
