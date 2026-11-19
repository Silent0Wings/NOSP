#pragma once
// Idea 156: the Morton-code LBVH builder of idea 72 (playground/72_baseline_panel/cpp/src/nosp_x72_lbvh.cpp), copied
// unchanged so the timed LBVH is the same tree idea 72 counted. Rules: 30-bit Morton codes of the triangle AABB
// centroids, stable sort by (code, id), split at the highest differing bit (median when equal), leaf at `bucket`
// primitives or at depth `depth`. Do not edit here without re-copying from idea 72.

#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace x156 {
using namespace nosp::spatial;

// ---- Morton codes ---------------------------------------------------------------------------

/// Spread the low 10 bits of \p v so that two zero bits separate each of them.
[[nodiscard]] inline std::uint32_t ExpandBits10(std::uint32_t v) noexcept {
    v &= 0x3FFu;
    v = (v | (v << 16)) & 0x030000FFu;
    v = (v | (v << 8)) & 0x0300F00Fu;
    v = (v | (v << 4)) & 0x030C30C3u;
    v = (v | (v << 2)) & 0x09249249u;
    return v;
}

[[nodiscard]] inline std::uint32_t Quantize10(double c, double lo, double extent) noexcept {
    if (!(extent > 0.0)) return 0u;
    const double q = std::floor((c - lo) / extent * 1024.0);
    return static_cast<std::uint32_t>(std::clamp(q, 0.0, 1023.0));
}

struct Keyed {
    std::uint32_t code;
    std::uint32_t id;
};

[[nodiscard]] inline BoundingBox UnionOf(std::span<const BoundingBox> boxes, std::span<const Keyed> order,
                                  std::size_t lo, std::size_t hi) noexcept {
    BoundingBox out = boxes[order[lo].id];
    for (std::size_t k = lo + 1; k < hi; ++k) {
        const BoundingBox& b = boxes[order[k].id];
        out.min.x = std::min(out.min.x, b.min.x);
        out.min.y = std::min(out.min.y, b.min.y);
        out.min.z = std::min(out.min.z, b.min.z);
        out.max.x = std::max(out.max.x, b.max.x);
        out.max.y = std::max(out.max.y, b.max.y);
        out.max.z = std::max(out.max.z, b.max.z);
    }
    return out;
}

// nosp_core.lib predates the inline AssignNearFirstHints, so calling the header's copy would clash at link time
// (LNK2005); this body must stay identical to StructureExporters.hpp's.
inline void ApplyNearFirstHints(CountedTree& tree) noexcept {
    const auto centre = [](const BoundingBox& b, std::uint8_t axis) {
        return axis == 0 ? b.min.x + b.max.x : axis == 1 ? b.min.y + b.max.y : b.min.z + b.max.z;
    };
    for (CountedNode& node : tree.nodes) {
        if (node.childCount != 2) continue;
        CountedNode& a = tree.nodes[node.firstChild];
        CountedNode& b = tree.nodes[node.firstChild + 1];
        const float d[3] = { std::fabs(centre(a.box, 0) - centre(b.box, 0)),
                             std::fabs(centre(a.box, 1) - centre(b.box, 1)),
                             std::fabs(centre(a.box, 2) - centre(b.box, 2)) };
        node.axis = (d[0] >= d[1] && d[0] >= d[2]) ? 0 : (d[1] >= d[2] ? 1 : 2);
        if (centre(a.box, node.axis) > centre(b.box, node.axis)) std::swap(a, b);
    }
}

[[nodiscard]] inline bool IsFinite(const BoundingBox& b) noexcept {
    return std::isfinite(b.min.x) && std::isfinite(b.min.y) && std::isfinite(b.min.z) &&
           std::isfinite(b.max.x) && std::isfinite(b.max.y) && std::isfinite(b.max.z);
}

inline ExportResult Uncounted(std::string reason) {
    return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
}

/// The LBVH entrant. See the file comment for the rules.
inline ExportResult BuildCountedLbvh(const ExportInputs& in, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    const std::span<const BoundingBox> boxes = in.objectBoxes;
    const std::size_t n = boxes.size();
    if (n == 0) return Uncounted("no objects to build an LBVH over");
    if (n > std::numeric_limits<std::uint32_t>::max() / 2) return Uncounted("too many objects for 32-bit indices");
    for (const BoundingBox& b : boxes) {
        if (!IsFinite(b)) return Uncounted("an object box is NaN or infinite; a counted tree must reach every object");
    }

    // Centroid bounds, in double.
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(),
                     std::numeric_limits<double>::max() };
    double hi[3] = { std::numeric_limits<double>::lowest(), std::numeric_limits<double>::lowest(),
                     std::numeric_limits<double>::lowest() };
    const auto centroid = [](const BoundingBox& b, double c[3]) {
        c[0] = 0.5 * (static_cast<double>(b.min.x) + static_cast<double>(b.max.x));
        c[1] = 0.5 * (static_cast<double>(b.min.y) + static_cast<double>(b.max.y));
        c[2] = 0.5 * (static_cast<double>(b.min.z) + static_cast<double>(b.max.z));
    };
    for (const BoundingBox& b : boxes) {
        double c[3];
        centroid(b, c);
        for (int a = 0; a < 3; ++a) {
            lo[a] = std::min(lo[a], c[a]);
            hi[a] = std::max(hi[a], c[a]);
        }
    }

    std::vector<Keyed> order(n);
    for (std::size_t i = 0; i < n; ++i) {
        double c[3];
        centroid(boxes[i], c);
        const std::uint32_t code = (ExpandBits10(Quantize10(c[0], lo[0], hi[0] - lo[0])) << 2) |
                                   (ExpandBits10(Quantize10(c[1], lo[1], hi[1] - lo[1])) << 1) |
                                   ExpandBits10(Quantize10(c[2], lo[2], hi[2] - lo[2]));
        order[i] = Keyed{ code, static_cast<std::uint32_t>(i) };
    }
    // (code, id) is a unique key, so the order is the same on every run and machine.
    std::sort(order.begin(), order.end(), [](const Keyed& a, const Keyed& b) {
        return a.code != b.code ? a.code < b.code : a.id < b.id;
    });

    out.primIndices.resize(n);
    for (std::size_t i = 0; i < n; ++i) out.primIndices[i] = order[i].id;

    struct Work {
        std::uint32_t node;
        std::size_t lo;
        std::size_t hi;
        std::uint32_t depth;  // root = 0
    };
    std::vector<Work> stack;
    // Clamped to the traversal stack, as BuildCountedSahTree clamps the SAH depth.
    const std::size_t depthCap = std::min<std::size_t>(in.maxDepth, kMaxStackDepth - 1);
    out.nodes.reserve(2 * (n / std::max<std::size_t>(in.bucketSize, 1)) + 3);
    out.nodes.emplace_back();
    out.nodes[0].box = UnionOf(boxes, order, 0, n);
    stack.push_back(Work{ 0u, 0, n, 0u });
    std::uint32_t deepest = 1;  // counted with the root as depth 1, as ValidateCountedTree measures it

    while (!stack.empty()) {
        const Work w = stack.back();
        stack.pop_back();
        deepest = std::max(deepest, w.depth + 1u);
        const std::size_t count = w.hi - w.lo;
        if (count <= in.bucketSize || w.depth >= depthCap) {
            CountedNode& leaf = out.nodes[w.node];
            leaf.childCount = 0;
            leaf.firstPrim = static_cast<std::uint32_t>(w.lo);
            leaf.primCount = static_cast<std::uint32_t>(count);
            continue;
        }
        const std::uint32_t first = order[w.lo].code;
        const std::uint32_t last = order[w.hi - 1].code;
        std::size_t mid;
        if (first == last) {
            mid = w.lo + count / 2;  // every code equal: median split
        } else {
            // Highest differing bit; codes are sorted, so the bit is 0 then 1 across the range.
            const std::uint32_t diff = first ^ last;
            std::uint32_t bit = 31u;
            while (((diff >> bit) & 1u) == 0u) --bit;
            const std::uint32_t mask = 1u << bit;
            const auto it = std::partition_point(order.begin() + static_cast<std::ptrdiff_t>(w.lo),
                                                 order.begin() + static_cast<std::ptrdiff_t>(w.hi),
                                                 [mask](const Keyed& k) { return (k.code & mask) == 0u; });
            mid = static_cast<std::size_t>(it - order.begin());
        }
        // The two children are allocated together, so both sit after their parent.
        const std::uint32_t left = static_cast<std::uint32_t>(out.nodes.size());
        out.nodes.emplace_back();
        out.nodes.emplace_back();
        out.nodes[left].box = UnionOf(boxes, order, w.lo, mid);
        out.nodes[left + 1].box = UnionOf(boxes, order, mid, w.hi);
        CountedNode& parent = out.nodes[w.node];
        parent.firstChild = left;
        parent.childCount = 2;
        stack.push_back(Work{ left + 1u, mid, w.hi, w.depth + 1u });
        stack.push_back(Work{ left, w.lo, mid, w.depth + 1u });
    }

    out.maxChildren = 2;
    out.maxDepth = deepest;
    ApplyNearFirstHints(out);
    return ExportResult{ ExportStatus::Ok, {} };
}

}  // namespace x156
