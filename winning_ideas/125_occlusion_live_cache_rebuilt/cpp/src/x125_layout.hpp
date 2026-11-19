#pragma once

// Idea 125 (header-only, copied from idea 121's layout code and renamed): the triangles in idea 79's group order, the welding
// of one vertex buffer in that order, and the range builder of a per-cell mask. The one shared mesh of the live arms is built
// here once; a cache miss only writes its range table (FillRanges), it never rebuilds an index list.
// Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md, section 3. [ambigious] [need revision]: copied, not shared,
// because idea 121's helpers sit in its anonymous namespace.

#include "x79_contract.hpp"

#include "raylib.h"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <map>
#include <span>
#include <vector>

namespace nosp::x125 {

/// One group's slice of the draw-ordered index list: first index and index count (3 per triangle), first triangle in draw
/// order and triangle count.
struct GroupRange {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    std::uint32_t firstTriangle = 0;
    std::uint32_t triangles = 0;
};

/// The triangles in draw order: each group is one run, ascending triangle id within a group.
struct Layout {
    std::vector<std::uint32_t> order; ///< per draw position, the triangle id
    std::vector<GroupRange> groups;   ///< per group
};

inline Layout BuildLayout(const nosp::x79::Groups& groups) {
    Layout out;
    const std::size_t n = groups.groupOf.size();
    const std::size_t groupCount = groups.desc.size();
    std::vector<std::uint32_t> counts(groupCount, 0);
    for (std::size_t t = 0; t < n; ++t) ++counts[static_cast<std::size_t>(groups.groupOf[t])];

    out.groups.assign(groupCount, GroupRange{});
    std::vector<std::uint32_t> cursor(groupCount, 0);
    std::uint32_t firstTriangle = 0;
    for (std::size_t g = 0; g < groupCount; ++g) {
        GroupRange& r = out.groups[g];
        r.firstTriangle = firstTriangle;
        r.triangles = counts[g];
        r.firstIndex = 3 * firstTriangle;
        r.indexCount = 3 * counts[g];
        cursor[g] = firstTriangle;
        firstTriangle += counts[g];
    }
    out.order.assign(n, 0);
    for (std::size_t t = 0; t < n; ++t) {
        out.order[cursor[static_cast<std::size_t>(groups.groupOf[t])]++] = static_cast<std::uint32_t>(t);
    }
    return out;
}

/// Positions (3 floats per vertex) and indices (3 per triangle, into the positions) of the one uploadable mesh.
struct IndexedMesh {
    std::vector<float> positions;
    std::vector<std::uint32_t> indices;
};

/// Welds the vertices of the triangles of \p order by exact float bits, as idea 79's topology does, and writes the index list in
/// that order. Clears \p mesh first. Runs once at start (allocates); never in the timed loop.
inline void WeldTriangles(std::span<const nosp::x79::Triangle> tris, std::span<const std::uint32_t> order, IndexedMesh& mesh) {
    mesh.positions.clear();
    mesh.indices.clear();
    mesh.indices.reserve(3 * order.size());
    std::map<std::array<std::uint32_t, 3>, std::uint32_t> ids;
    for (const std::uint32_t t : order) {
        const Vector3 p[3] = { tris[t].v0, tris[t].v1, tris[t].v2 }; // raylib's Vector3, as idea 121's welding
        for (const Vector3& v : p) {
            const std::array<std::uint32_t, 3> key = { std::bit_cast<std::uint32_t>(v.x), std::bit_cast<std::uint32_t>(v.y),
                                                        std::bit_cast<std::uint32_t>(v.z) };
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                mesh.positions.push_back(v.x);
                mesh.positions.push_back(v.y);
                mesh.positions.push_back(v.z);
            }
            mesh.indices.push_back(it->second);
        }
    }
}

/// The draw ranges of a per-cell mask: the element ranges of the groups marked 1 in \p keep, in draw order, adjacent ranges
/// merged. Writes range i to counts[i] (indices) and offsets[i] (byte offset into the shared element buffer), and returns the
/// number of ranges. \p counts and \p offsets must hold groups.size() entries. Writes by index only: nothing is allocated, so
/// this is safe inside the timed loop. \p keptTriangles receives the number of triangles of the kept groups.
inline int FillRanges(std::span<const std::uint8_t> keep, std::span<const GroupRange> groups, int* counts, const void** offsets,
                      std::size_t& keptTriangles) noexcept {
    int n = 0;
    keptTriangles = 0;
    bool open = false;
    std::uint32_t runFirst = 0;
    std::uint32_t runCount = 0;
    for (std::size_t g = 0; g < groups.size(); ++g) {
        if (keep[g] == 0) continue;
        const GroupRange& r = groups[g];
        keptTriangles += r.triangles;
        if (open && runFirst + runCount == r.firstIndex) {
            runCount += r.indexCount;
            continue;
        }
        if (open) {
            counts[n] = static_cast<int>(runCount);
            offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
            ++n;
        }
        runFirst = r.firstIndex;
        runCount = r.indexCount;
        open = true;
    }
    if (open) {
        counts[n] = static_cast<int>(runCount);
        offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
        ++n;
    }
    return n;
}

} // namespace nosp::x125
