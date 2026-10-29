#pragma once
// Pure report helpers for nosp_path_tree (plan_path_specialized_partition.md, path-tree-cli):
// alpha-list parsing, cost ratio, leaf-depth histogram, CSV text. Header-only so the unit
// test (tests/spatial/test_path_tree_file.cpp) needs no new source.

#include "nosp/spatial/TraversalKernel.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace nosp::spatial {

inline constexpr std::size_t kMaxAlphaSweep = 32;

/// Parses "a1,a2,..." into alphas, each a finite number in [0, 1]. False (with `err`, `out`
/// empty) for an empty list, an empty/non-numeric item, a value outside [0, 1], or more than
/// kMaxAlphaSweep items.
[[nodiscard]] inline bool ParseAlphaList(const std::string& text, std::vector<double>& out, std::string& err) {
    out.clear();
    if (text.empty()) { err = "alpha list is empty"; return false; }
    std::size_t pos = 0;
    while (true) {
        const std::size_t comma = text.find(',', pos);
        const std::string item = text.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
        char* end = nullptr;
        const double v = std::strtod(item.c_str(), &end);
        if (item.empty() || end == item.c_str() || *end != '\0' || !std::isfinite(v)) {
            err = "bad alpha '" + item + "'";
            out.clear();
            return false;
        }
        if (!(v >= 0.0 && v <= 1.0)) {
            err = "alpha '" + item + "' outside [0, 1]";
            out.clear();
            return false;
        }
        out.push_back(v);
        if (out.size() > kMaxAlphaSweep) { err = "too many alphas (max 32)"; out.clear(); return false; }
        if (comma == std::string::npos) break;
        pos = comma + 1;
    }
    return true;
}

/// numerator / denominator; false (out untouched) when the denominator is not > 0.
[[nodiscard]] inline bool CostRatio(double numerator, double denominator, double& out) noexcept {
    if (!(denominator > 0.0)) return false;
    out = numerator / denominator;
    return true;
}

struct DepthBin {
    std::uint32_t depth = 0;
    std::uint64_t leafCount = 0;
    std::uint64_t primCount = 0;
};

/// Leaves and primitives per depth (root = depth 0), index = depth. Empty for an empty tree.
/// Iterative; skips out-of-range child indices.
[[nodiscard]] inline std::vector<DepthBin> LeafDepthHistogram(const FlatBVH& tree) {
    std::vector<DepthBin> bins;
    if (tree.nodes.empty()) return bins;
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack{{0u, 0u}};  // node, depth
    while (!stack.empty()) {
        const auto [idx, depth] = stack.back();
        stack.pop_back();
        if (idx >= tree.nodes.size()) continue;
        const BvhNode& n = tree.nodes[idx];
        if (n.count > 0) {
            if (bins.size() <= depth) {
                const std::size_t old = bins.size();
                bins.resize(static_cast<std::size_t>(depth) + 1);
                for (std::size_t d = old; d < bins.size(); ++d) bins[d].depth = static_cast<std::uint32_t>(d);
            }
            ++bins[depth].leafCount;
            bins[depth].primCount += n.count;
        } else {
            stack.emplace_back(n.leftOrFirst, depth + 1);
            stack.emplace_back(n.leftOrFirst + 1, depth + 1);
        }
    }
    return bins;
}

[[nodiscard]] inline std::uint64_t HistogramLeafTotal(const std::vector<DepthBin>& h) noexcept {
    std::uint64_t s = 0;
    for (const DepthBin& b : h) s += b.leafCount;
    return s;
}

/// Deepest leaf depth, 0 for an empty histogram.
[[nodiscard]] inline std::uint32_t HistogramMaxDepth(const std::vector<DepthBin>& h) noexcept {
    return h.empty() ? 0u : h.back().depth;
}

[[nodiscard]] inline std::string CsvNum(double v) {
    std::ostringstream s;
    s.precision(9);
    s << v;
    return s.str();
}

/// Ratio as CSV text: empty when undefined (denominator not > 0).
[[nodiscard]] inline std::string CsvRatio(double numerator, double denominator) {
    double r = 0.0;
    if (!CostRatio(numerator, denominator, r)) return {};
    return CsvNum(r);
}

inline constexpr const char* kPathTreeCsvHeader =
    "tree,alpha,raySet,rays,boxTests,triTests,cost,costRatioVsSah,leaves,maxDepth,buildMs";
inline constexpr const char* kPathTreeLeafDepthHeader = "tree,alpha,depth,leafCount,primCount";
inline constexpr const char* kPathTreePerFrameHeader = "tree,alpha,frame,pathCost,sahCost,costRatio";

} // namespace nosp::spatial
