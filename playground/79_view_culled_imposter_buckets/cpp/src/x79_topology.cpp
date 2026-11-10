// x79_topology.cpp - closure audit of a triangle soup (plan section 4, contract Topology).

#include "x79_contract.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <numeric>
#include <vector>

namespace nosp::x79 {

namespace {

using Key = std::array<std::uint32_t, 3>;

constexpr std::uint32_t kNone = std::numeric_limits<std::uint32_t>::max();

/// Float bits with -0.0f normalised to +0.0f, so that the two zeros weld.
std::uint32_t FloatBits(float f) noexcept {
    if (f == 0.0f) {
        f = 0.0f;
    }
    return std::bit_cast<std::uint32_t>(f);
}

Key KeyOf(Vector3 p) noexcept {
    return {FloatBits(p.x), FloatBits(p.y), FloatBits(p.z)};
}

/// Welded vertex id of each corner (three per triangle, corner k of triangle t is index 3t + k).
std::vector<std::uint32_t> Weld(std::span<const Triangle> tris) {
    const std::size_t corners = tris.size() * 3;
    std::vector<Key> keys(corners);
    for (std::size_t t = 0; t < tris.size(); ++t) {
        keys[3 * t] = KeyOf(tris[t].v0);
        keys[3 * t + 1] = KeyOf(tris[t].v1);
        keys[3 * t + 2] = KeyOf(tris[t].v2);
    }

    std::vector<std::uint32_t> order(corners);
    std::iota(order.begin(), order.end(), 0u);
    std::sort(order.begin(), order.end(), [&keys](std::uint32_t a, std::uint32_t b) { return keys[a] < keys[b]; });

    std::vector<std::uint32_t> id(corners);
    std::uint32_t next = 0;
    for (std::size_t i = 0; i < corners; ++i) {
        if (i > 0 && keys[order[i]] != keys[order[i - 1]]) {
            ++next;
        }
        id[order[i]] = next;
    }
    return id;
}

/// One directed edge of a non-degenerate triangle, stored with its undirected key (lo, hi).
struct Edge {
    std::uint32_t lo = 0;
    std::uint32_t hi = 0;
    std::uint32_t tri = 0;
    bool forward = false; ///< traversed from lo to hi
};

std::uint32_t Find(std::vector<std::uint32_t>& parent, std::uint32_t i) noexcept {
    while (parent[i] != i) {
        parent[i] = parent[parent[i]];
        i = parent[i];
    }
    return i;
}

void Join(std::vector<std::uint32_t>& parent, std::uint32_t a, std::uint32_t b) noexcept {
    a = Find(parent, a);
    b = Find(parent, b);
    if (a != b) {
        parent[std::max(a, b)] = std::min(a, b);
    }
}

void Extend(BoundingBox& box, Vector3 p) noexcept {
    box.min.x = std::min(box.min.x, p.x);
    box.min.y = std::min(box.min.y, p.y);
    box.min.z = std::min(box.min.z, p.z);
    box.max.x = std::max(box.max.x, p.x);
    box.max.y = std::max(box.max.y, p.y);
    box.max.z = std::max(box.max.z, p.z);
}

/// dot(v0, cross(v1, v2)) / 6 in double: the signed volume of the tetrahedron to the origin.
double SignedVolumeTerm(const Triangle& tri) noexcept {
    const double ax = tri.v0.x, ay = tri.v0.y, az = tri.v0.z;
    const double bx = tri.v1.x, by = tri.v1.y, bz = tri.v1.z;
    const double cx = tri.v2.x, cy = tri.v2.y, cz = tri.v2.z;
    const double crossX = by * cz - bz * cy;
    const double crossY = bz * cx - bx * cz;
    const double crossZ = bx * cy - by * cx;
    return (ax * crossX + ay * crossY + az * crossZ) / 6.0;
}

} // namespace

Topology AnalyseTopology(std::span<const Triangle> tris) {
    Topology topo;
    const std::size_t n = tris.size();
    topo.componentOf.assign(n, 0);
    topo.closedTriangle.assign(n, 0);

    const std::vector<std::uint32_t> weld = Weld(tris);

    // Degenerate triangles (a repeated welded vertex) contribute no edges and stay singletons.
    std::vector<std::uint8_t> degenerate(n, 0);
    std::vector<Edge> edges;
    edges.reserve(n * 3);
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t a = weld[3 * t];
        const std::uint32_t b = weld[3 * t + 1];
        const std::uint32_t c = weld[3 * t + 2];
        if (a == b || b == c || a == c) {
            degenerate[t] = 1;
            ++topo.degenerateTriangles;
            continue;
        }
        const std::array<std::uint32_t, 3> from{a, b, c};
        const std::array<std::uint32_t, 3> to{b, c, a};
        for (std::size_t e = 0; e < 3; ++e) {
            Edge edge;
            edge.lo = std::min(from[e], to[e]);
            edge.hi = std::max(from[e], to[e]);
            edge.tri = static_cast<std::uint32_t>(t);
            edge.forward = from[e] < to[e];
            edges.push_back(edge);
        }
    }

    std::sort(edges.begin(), edges.end(), [](const Edge& x, const Edge& y) {
        return x.lo != y.lo ? x.lo < y.lo : x.hi < y.hi;
    });

    // Joins triangles through shared edges only. A triangle with a bad edge is marked open.
    std::vector<std::uint32_t> parent(n);
    std::iota(parent.begin(), parent.end(), 0u);
    std::vector<std::uint8_t> bad(n, 0);
    for (std::size_t i = 0; i < edges.size();) {
        std::size_t j = i + 1;
        while (j < edges.size() && edges[j].lo == edges[i].lo && edges[j].hi == edges[i].hi) {
            ++j;
        }
        const std::size_t count = j - i;
        if (count == 1) {
            ++topo.boundaryEdges;
            bad[edges[i].tri] = 1;
        } else {
            for (std::size_t k = i + 1; k < j; ++k) {
                Join(parent, edges[i].tri, edges[k].tri);
            }
            if (count > 2) {
                ++topo.nonManifoldEdges;
                for (std::size_t k = i; k < j; ++k) {
                    bad[edges[k].tri] = 1;
                }
            } else if (edges[i].forward == edges[i + 1].forward) {
                ++topo.misorientedEdges;
                bad[edges[i].tri] = 1;
                bad[edges[i + 1].tri] = 1;
            }
        }
        i = j;
    }

    // Component ids in order of first triangle.
    std::vector<std::uint32_t> rootId(n, kNone);
    std::uint32_t components = 0;
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t root = Find(parent, static_cast<std::uint32_t>(t));
        if (rootId[root] == kNone) {
            rootId[root] = components++;
        }
        topo.componentOf[t] = rootId[root];
    }

    std::vector<std::uint8_t> open(components, 0);
    std::vector<double> volume(components, 0.0);
    constexpr float kInf = std::numeric_limits<float>::infinity();
    topo.componentBox.assign(components, BoundingBox{Vector3{kInf, kInf, kInf}, Vector3{-kInf, -kInf, -kInf}});
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t c = topo.componentOf[t];
        if (bad[t] != 0 || degenerate[t] != 0) {
            open[c] = 1;
        }
        Extend(topo.componentBox[c], tris[t].v0);
        Extend(topo.componentBox[c], tris[t].v1);
        Extend(topo.componentBox[c], tris[t].v2);
        if (degenerate[t] == 0) {
            volume[c] += SignedVolumeTerm(tris[t]);
        }
    }

    std::vector<std::uint8_t> closed(components, 0);
    for (std::uint32_t c = 0; c < components; ++c) {
        if (open[c] != 0) {
            continue;
        }
        if (volume[c] > 0.0) {
            closed[c] = 1;
        } else {
            ++topo.negativeVolumeComponents;
        }
    }

    topo.closedComponent = closed;
    for (std::size_t t = 0; t < n; ++t) {
        topo.closedTriangle[t] = closed[topo.componentOf[t]];
        if (topo.closedTriangle[t] != 0) {
            ++topo.closedTriangles;
        }
    }
    return topo;
}

} // namespace nosp::x79
