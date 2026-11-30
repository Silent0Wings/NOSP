// Idea 230: balanced k-d cells (see x233_cells.hpp). Offline only.

#include "x233_cells.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <functional>
#include <limits>

namespace x233 {
namespace {

using nosp::render::SplatCloud;

[[nodiscard]] float Coord(const SplatCloud& c, std::uint32_t i, int axis) noexcept {
    const auto& m = c.mean[i];
    return axis == 0 ? m.x : (axis == 1 ? m.y : m.z);
}

// Region layout: min xyz (0..2), max xyz (3..5).
using Region = std::array<float, 6>;

// Recursive median split of idx[lo, hi). Leaves are visited left first and get ids 0, 1, ... in that order.
void SplitRange(const SplatCloud& cloud, std::vector<std::uint32_t>& idx, Cells& out, std::uint32_t lo,
                std::uint32_t hi, int level, const Region& region, std::uint32_t& nextLeaf) {
    if (level == out.depth) {
        const std::uint32_t c = nextLeaf++;
        out.start[c] = lo;
        for (std::size_t k = 0; k < 6; ++k) {
            out.region[c * 6 + k] = region[k];
        }
        return;
    }
    // Widest extent of the centres in the range; ties go to x, then y, then z.
    float mn[3] = { std::numeric_limits<float>::max(), std::numeric_limits<float>::max(),
                    std::numeric_limits<float>::max() };
    float mx[3] = { -std::numeric_limits<float>::max(), -std::numeric_limits<float>::max(),
                    -std::numeric_limits<float>::max() };
    for (std::uint32_t k = lo; k < hi; ++k) {
        const auto& m = cloud.mean[idx[k]];
        const float v[3] = { m.x, m.y, m.z };
        for (int a = 0; a < 3; ++a) {
            mn[a] = std::min(mn[a], v[a]);
            mx[a] = std::max(mx[a], v[a]);
        }
    }
    int axis = 0;
    for (int a = 1; a < 3; ++a) {
        if (mx[a] - mn[a] > mx[axis] - mn[axis]) {
            axis = a;
        }
    }
    const std::uint32_t mid = lo + (hi - lo) / 2;
    std::nth_element(idx.begin() + lo, idx.begin() + mid, idx.begin() + hi,
                     [&cloud, axis](std::uint32_t a, std::uint32_t b) {
                         const float ca = Coord(cloud, a, axis);
                         const float cb = Coord(cloud, b, axis);
                         return ca < cb || (ca == cb && a < b);
                     });
    const float plane = Coord(cloud, idx[mid], axis);
    Region left = region;
    left[3 + axis] = plane;  // left region max = plane
    Region right = region;
    right[axis] = plane;     // right region min = plane
    SplitRange(cloud, idx, out, lo, mid, level + 1, left, nextLeaf);
    SplitRange(cloud, idx, out, mid, hi, level + 1, right, nextLeaf);
}

// new index -> old index: out[i] = source[order[i]] for `stride` values per splat.
template <typename T>
void Permute(std::vector<T>& v, const std::vector<std::uint32_t>& order, std::size_t stride) {
    std::vector<T> tmp(v.size());
    for (std::size_t i = 0; i < order.size(); ++i) {
        for (std::size_t k = 0; k < stride; ++k) {
            tmp[i * stride + k] = v[static_cast<std::size_t>(order[i]) * stride + k];
        }
    }
    v.swap(tmp);
}

// Closed boxes intersect on every axis.
[[nodiscard]] bool Touch(const Region& a, const Region& b) noexcept {
    for (int k = 0; k < 3; ++k) {
        if (a[k] > b[k + 3] || b[k] > a[k + 3]) {
            return false;
        }
    }
    return true;
}

template <typename T>
void AppendArray(std::string& s, const std::vector<T>& v) {
    s += '[';
    char buf[32];
    for (std::size_t i = 0; i < v.size(); ++i) {
        if (i != 0) {
            s += ',';
        }
        std::snprintf(buf, sizeof buf, "%.9g", static_cast<double>(v[i]));
        s += buf;
    }
    s += ']';
}

} // namespace

bool BuildCells(SplatCloud& cloud, int depth, Cells& out, std::string& err) {
    if (depth < 1 || depth > kMaxCellDepth) {
        err = "cell depth " + std::to_string(depth) + " is outside 1..12";
        return false;
    }
    const std::size_t n = cloud.Size();
    const std::size_t count = std::size_t{ 1 } << depth;
    if (n < 4 * count) {
        err = "only " + std::to_string(n) + " splats for " + std::to_string(count) + " cells (need 4 each)";
        return false;
    }
    if (cloud.cov3.size() != n * nosp::render::kSplatCovFloats) {
        err = "covariances are missing (call ComputeCovariances first)";
        return false;
    }

    out = Cells{};
    out.count = static_cast<std::uint32_t>(count);
    out.depth = depth;
    out.start.assign(count + 1, 0);
    out.region.assign(count * 6, 0.0f);

    // Root region: the box of all centres.
    Region root{ std::numeric_limits<float>::max(), std::numeric_limits<float>::max(),
                 std::numeric_limits<float>::max(), -std::numeric_limits<float>::max(),
                 -std::numeric_limits<float>::max(), -std::numeric_limits<float>::max() };
    for (std::size_t i = 0; i < n; ++i) {
        const auto& m = cloud.mean[i];
        const float v[3] = { m.x, m.y, m.z };
        for (int a = 0; a < 3; ++a) {
            root[a] = std::min(root[a], v[a]);
            root[a + 3] = std::max(root[a + 3], v[a]);
        }
    }

    std::vector<std::uint32_t> idx(n);
    for (std::size_t i = 0; i < n; ++i) {
        idx[i] = static_cast<std::uint32_t>(i);
    }
    std::uint32_t nextLeaf = 0;
    SplitRange(cloud, idx, out, 0, static_cast<std::uint32_t>(n), 0, root, nextLeaf);
    out.start[count] = static_cast<std::uint32_t>(n);

    // Each cell's indices ascending (file order kept inside a cell), then the arrays follow.
    for (std::size_t c = 0; c < count; ++c) {
        std::sort(idx.begin() + out.start[c], idx.begin() + out.start[c + 1]);
    }
    out.origIndex = idx;
    Permute(cloud.mean, idx, 1);
    Permute(cloud.scale, idx, 1);
    Permute(cloud.rotation, idx, 1);
    Permute(cloud.opacity, idx, 1);
    Permute(cloud.rgb, idx, 1);
    Permute(cloud.cov3, idx, nosp::render::kSplatCovFloats);

    // Per-cell 3-sigma box, its middle and half diagonal.
    out.box.assign(count * 6, 0.0f);
    out.centre.assign(count * 3, 0.0f);
    out.radius.assign(count, 0.0f);
    for (std::size_t c = 0; c < count; ++c) {
        const auto b = nosp::render::SplatAabb(cloud, out.start[c]);
        float lo[3] = { b.min.x, b.min.y, b.min.z };
        float hi[3] = { b.max.x, b.max.y, b.max.z };
        for (std::size_t i = out.start[c] + 1; i < out.start[c + 1]; ++i) {
            const auto s = nosp::render::SplatAabb(cloud, i);
            const float sl[3] = { s.min.x, s.min.y, s.min.z };
            const float sh[3] = { s.max.x, s.max.y, s.max.z };
            for (int a = 0; a < 3; ++a) {
                lo[a] = std::min(lo[a], sl[a]);
                hi[a] = std::max(hi[a], sh[a]);
            }
        }
        float sq = 0.0f;
        for (int a = 0; a < 3; ++a) {
            out.box[c * 6 + a] = lo[a];
            out.box[c * 6 + 3 + a] = hi[a];
            out.centre[c * 3 + a] = 0.5f * (lo[a] + hi[a]);
            sq += (hi[a] - lo[a]) * (hi[a] - lo[a]);
        }
        out.radius[c] = 0.5f * std::sqrt(sq);
    }

    // Neighbours: cells whose closed regions intersect, ascending, self left out.
    out.nbrStart.assign(count + 1, 0);
    out.nbr.clear();
    for (std::size_t c = 0; c < count; ++c) {
        out.nbrStart[c] = static_cast<std::uint32_t>(out.nbr.size());
        Region rc{};
        std::copy(out.region.begin() + c * 6, out.region.begin() + c * 6 + 6, rc.begin());
        for (std::size_t d = 0; d < count; ++d) {
            if (d == c) {
                continue;
            }
            Region rd{};
            std::copy(out.region.begin() + d * 6, out.region.begin() + d * 6 + 6, rd.begin());
            if (Touch(rc, rd)) {
                out.nbr.push_back(static_cast<std::uint32_t>(d));
            }
        }
    }
    out.nbrStart[count] = static_cast<std::uint32_t>(out.nbr.size());
    return true;
}

bool SortCellsByContribution(SplatCloud& cloud, Cells& cells, std::string& err) {
    const std::size_t n = cloud.Size();
    if (cloud.scale.size() != n || cloud.rotation.size() != n || cloud.opacity.size() != n || cloud.rgb.size() != n ||
        cloud.cov3.size() != n * nosp::render::kSplatCovFloats) {
        err = "cloud arrays do not match the splat count " + std::to_string(n);
        return false;
    }
    if (cells.origIndex.size() != n || cells.start.size() != static_cast<std::size_t>(cells.count) + 1 ||
        cells.start.back() != n) {
        err = "cells do not describe this cloud (call BuildCells first)";
        return false;
    }

    // Contribution key per splat, read from the current order.
    std::vector<float> key(n);
    for (std::size_t i = 0; i < n; ++i) {
        const auto& s = cloud.scale[i];
        float sig[3] = { s.x, s.y, s.z };
        std::sort(sig, sig + 3, std::greater<float>());
        key[i] = cloud.opacity[i] * sig[0] * sig[1];
        if (!std::isfinite(key[i])) {
            err = "non-finite contribution key at splat " + std::to_string(cells.origIndex[i]);
            return false;
        }
    }

    // order: new index -> current index. Sorted inside each cell only, so the cell ranges stay put.
    std::vector<std::uint32_t> order(n);
    for (std::size_t i = 0; i < n; ++i) {
        order[i] = static_cast<std::uint32_t>(i);
    }
    const std::size_t count = cells.count;
    for (std::size_t c = 0; c < count; ++c) {
        std::sort(order.begin() + cells.start[c], order.begin() + cells.start[c + 1],
                  [&key, &cells](std::uint32_t a, std::uint32_t b) {
                      if (key[a] != key[b]) {
                          return key[a] > key[b];
                      }
                      return cells.origIndex[a] < cells.origIndex[b];
                  });
    }

    Permute(cloud.mean, order, 1);
    Permute(cloud.scale, order, 1);
    Permute(cloud.rotation, order, 1);
    Permute(cloud.opacity, order, 1);
    Permute(cloud.rgb, order, 1);
    Permute(cloud.cov3, order, nosp::render::kSplatCovFloats);
    Permute(cells.origIndex, order, 1);
    return true;
}

bool WriteCellsJson(const Cells& c, const std::string& path) {
    if (c.start.size() != static_cast<std::size_t>(c.count) + 1 || c.centre.size() != c.count * 3u ||
        c.radius.size() != c.count || c.nbrStart.size() != static_cast<std::size_t>(c.count) + 1) {
        return false;
    }
    std::string s = "{\"cells\":" + std::to_string(c.count) + ",\"depth\":" + std::to_string(c.depth) +
                    ",\"splats\":" + std::to_string(c.start.back()) + ",\"start\":";
    AppendArray(s, c.start);
    s += ",\"centre\":";
    AppendArray(s, c.centre);
    s += ",\"radius\":";
    AppendArray(s, c.radius);
    s += ",\"nbr_start\":";
    AppendArray(s, c.nbrStart);
    s += ",\"nbr\":";
    AppendArray(s, c.nbr);
    s += "}\n";

    std::ofstream f(path, std::ios::binary);
    if (!f) {
        return false;
    }
    f.write(s.data(), static_cast<std::streamsize>(s.size()));
    return static_cast<bool>(f);
}

} // namespace x233
