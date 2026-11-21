// Port of idea 79's AnalyseTopology and BuildGroups (x79_topology.cpp, x79_groups.cpp), kept
// step for step so the groups are identical; and the winners' BuildMesh layout. See MeshGroups.hpp.
#include "nosp/scene/MeshGroups.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <unordered_map>

namespace nosp::scene {

// ---- topology (x79_topology.cpp) ------------------------------------------------------------

namespace {

using Key = std::array<std::uint32_t, 3>;
constexpr std::uint32_t kNone = std::numeric_limits<std::uint32_t>::max();

std::uint32_t FloatBits(float f) noexcept {
    if (f == 0.0f) f = 0.0f; // -0 welds with +0
    return std::bit_cast<std::uint32_t>(f);
}

Key KeyOf(Vector3 p) noexcept { return { FloatBits(p.x), FloatBits(p.y), FloatBits(p.z) }; }

/// Welded vertex id of each corner (corner k of triangle t is 3t + k), ids in sorted-key order.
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
        if (i > 0 && keys[order[i]] != keys[order[i - 1]]) ++next;
        id[order[i]] = next;
    }
    return id;
}

struct Edge {
    std::uint32_t lo = 0, hi = 0, tri = 0;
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
    if (a != b) parent[std::max(a, b)] = std::min(a, b);
}

void Extend(BoundingBox& box, Vector3 p) noexcept {
    box.min.x = std::min(box.min.x, p.x);
    box.min.y = std::min(box.min.y, p.y);
    box.min.z = std::min(box.min.z, p.z);
    box.max.x = std::max(box.max.x, p.x);
    box.max.y = std::max(box.max.y, p.y);
    box.max.z = std::max(box.max.z, p.z);
}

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

    std::vector<std::uint8_t> degenerate(n, 0);
    std::vector<Edge> edges;
    edges.reserve(n * 3);
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t a = weld[3 * t], b = weld[3 * t + 1], c = weld[3 * t + 2];
        if (a == b || b == c || a == c) {
            degenerate[t] = 1;
            ++topo.degenerateTriangles;
            continue;
        }
        const std::array<std::uint32_t, 3> from{ a, b, c };
        const std::array<std::uint32_t, 3> to{ b, c, a };
        for (std::size_t e = 0; e < 3; ++e) {
            Edge edge;
            edge.lo = std::min(from[e], to[e]);
            edge.hi = std::max(from[e], to[e]);
            edge.tri = static_cast<std::uint32_t>(t);
            edge.forward = from[e] < to[e];
            edges.push_back(edge);
        }
    }
    // Same comparator as idea 79 (not stable): equal keys may land in any order, which only the
    // misorientation check below reads, and it is symmetric in the two triangles of the edge.
    std::sort(edges.begin(), edges.end(),
              [](const Edge& x, const Edge& y) { return x.lo != y.lo ? x.lo < y.lo : x.hi < y.hi; });

    std::vector<std::uint32_t> parent(n);
    std::iota(parent.begin(), parent.end(), 0u);
    std::vector<std::uint8_t> bad(n, 0);
    for (std::size_t i = 0; i < edges.size();) {
        std::size_t j = i + 1;
        while (j < edges.size() && edges[j].lo == edges[i].lo && edges[j].hi == edges[i].hi) ++j;
        const std::size_t count = j - i;
        if (count == 1) {
            ++topo.boundaryEdges;
            bad[edges[i].tri] = 1;
        } else {
            for (std::size_t k = i + 1; k < j; ++k) Join(parent, edges[i].tri, edges[k].tri);
            if (count > 2) {
                ++topo.nonManifoldEdges;
                for (std::size_t k = i; k < j; ++k) bad[edges[k].tri] = 1;
            } else if (edges[i].forward == edges[i + 1].forward) {
                ++topo.misorientedEdges;
                bad[edges[i].tri] = 1;
                bad[edges[i + 1].tri] = 1;
            }
        }
        i = j;
    }

    std::vector<std::uint32_t> rootId(n, kNone);
    std::uint32_t components = 0;
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t root = Find(parent, static_cast<std::uint32_t>(t));
        if (rootId[root] == kNone) rootId[root] = components++;
        topo.componentOf[t] = rootId[root];
    }

    std::vector<std::uint8_t> open(components, 0);
    std::vector<double> volume(components, 0.0);
    constexpr float kInf = std::numeric_limits<float>::infinity();
    topo.componentBox.assign(components, BoundingBox{ Vector3{ kInf, kInf, kInf }, Vector3{ -kInf, -kInf, -kInf } });
    for (std::size_t t = 0; t < n; ++t) {
        const std::uint32_t c = topo.componentOf[t];
        if (bad[t] != 0 || degenerate[t] != 0) open[c] = 1;
        Extend(topo.componentBox[c], tris[t].v0);
        Extend(topo.componentBox[c], tris[t].v1);
        Extend(topo.componentBox[c], tris[t].v2);
        if (degenerate[t] == 0) volume[c] += SignedVolumeTerm(tris[t]);
    }

    std::vector<std::uint8_t> closed(components, 0);
    for (std::uint32_t c = 0; c < components; ++c) {
        if (open[c] != 0) continue;
        if (volume[c] > 0.0) closed[c] = 1;
        else ++topo.negativeVolumeComponents;
    }
    topo.closedComponent = closed;
    for (std::size_t t = 0; t < n; ++t) {
        topo.closedTriangle[t] = closed[topo.componentOf[t]];
        if (topo.closedTriangle[t] != 0) ++topo.closedTriangles;
    }
    return topo;
}

// ---- groups (x79_groups.cpp) ----------------------------------------------------------------

namespace {

constexpr std::size_t kFaceBins = 20;

struct D3 {
    double x = 0.0, y = 0.0, z = 0.0;
};

D3 ToD3(Vector3 v) noexcept { return { static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z) }; }
D3 Add(D3 a, D3 b) noexcept { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
D3 Sub(D3 a, D3 b) noexcept { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
D3 Scale(D3 a, double s) noexcept { return { a.x * s, a.y * s, a.z * s }; }
double Dot(D3 a, D3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
D3 Cross(D3 a, D3 b) noexcept { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
double Length(D3 a) noexcept { return std::sqrt(Dot(a, a)); }

bool IsIcosahedronEdge(D3 a, D3 b) noexcept {
    const D3 d = Sub(a, b);
    return std::abs(Dot(d, d) - 4.0) < 1e-9;
}

std::array<D3, kFaceBins> FaceCentres() {
    const double phi = (1.0 + std::sqrt(5.0)) / 2.0;
    const std::array<D3, 12> v{ {
        { 0, 1, phi }, { 0, -1, phi }, { 0, 1, -phi }, { 0, -1, -phi },
        { 1, phi, 0 }, { -1, phi, 0 }, { 1, -phi, 0 }, { -1, -phi, 0 },
        { phi, 0, 1 }, { -phi, 0, 1 }, { phi, 0, -1 }, { -phi, 0, -1 },
    } };
    std::array<D3, kFaceBins> centres{};
    std::size_t faces = 0;
    for (std::size_t i = 0; i < v.size(); ++i)
        for (std::size_t j = i + 1; j < v.size(); ++j)
            for (std::size_t k = j + 1; k < v.size(); ++k) {
                if (!IsIcosahedronEdge(v[i], v[j]) || !IsIcosahedronEdge(v[j], v[k]) || !IsIcosahedronEdge(v[i], v[k]))
                    continue;
                if (faces < kFaceBins) {
                    const D3 mean = Scale(Add(Add(v[i], v[j]), v[k]), 1.0 / 3.0);
                    centres[faces] = Scale(mean, 1.0 / Length(mean));
                }
                ++faces;
            }
    return centres;
}

std::uint32_t BinOf(D3 unitNormal, const std::array<D3, kFaceBins>& centres) noexcept {
    std::uint32_t best = 0;
    double bestDot = -std::numeric_limits<double>::infinity();
    for (std::uint32_t i = 0; i < kFaceBins; ++i) {
        const double d = Dot(unitNormal, centres[i]);
        if (d > bestDot) {
            bestDot = d;
            best = i;
        }
    }
    return best;
}

std::uint32_t SpreadBits(std::uint32_t v) noexcept {
    v &= 0x3FFu;
    v = (v | (v << 16)) & 0x030000FFu;
    v = (v | (v << 8)) & 0x0300F00Fu;
    v = (v | (v << 4)) & 0x030C30C3u;
    v = (v | (v << 2)) & 0x09249249u;
    return v;
}

std::uint32_t Quantise(double value, double lo, double hi) noexcept {
    const double extent = hi - lo;
    if (!(extent > 0.0)) return 0;
    const double s = std::clamp((value - lo) / extent, 0.0, 1.0);
    return std::min<std::uint32_t>(static_cast<std::uint32_t>(std::floor(s * 1024.0)), 1023u);
}

struct TriInfo {
    D3 unitNormal{}, centroid{};
    double area = 0.0;
    std::uint32_t bin = 0, morton = 0;
    std::uint8_t open = 0;
};

struct GroupAcc {
    D3 areaCentroid{}, areaNormal{}, plainCentroid{};
    double area = 0.0;
    std::uint32_t triangles = 0;
    std::uint8_t removable = 0;
};

} // namespace

Groups BuildGroups(std::span<const Triangle> tris, const Topology& topo, std::uint32_t maxGroupSize) {
    Groups out;
    const std::size_t n = tris.size();
    if (topo.closedTriangle.size() != n) throw std::invalid_argument("BuildGroups: topology does not match the triangles");
    out.groupOf.assign(n, 0);
    if (n == 0) return out;
    maxGroupSize = std::max<std::uint32_t>(maxGroupSize, 1u);

    const double inf = std::numeric_limits<double>::infinity();
    D3 lo{ inf, inf, inf }, hi{ -inf, -inf, -inf };
    for (const Triangle& tri : tris)
        for (const D3 p : { ToD3(tri.v0), ToD3(tri.v1), ToD3(tri.v2) }) {
            lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
            hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
        }

    const std::array<D3, kFaceBins> centres = FaceCentres();
    std::vector<TriInfo> info(n);
    for (std::size_t t = 0; t < n; ++t) {
        const D3 v0 = ToD3(tris[t].v0), v1 = ToD3(tris[t].v1), v2 = ToD3(tris[t].v2);
        const D3 cross = Cross(Sub(v1, v0), Sub(v2, v0));
        const double len = Length(cross);
        TriInfo& ti = info[t];
        ti.area = 0.5 * len;
        ti.unitNormal = len > 0.0 ? Scale(cross, 1.0 / len) : D3{ 0.0, 0.0, 1.0 };
        ti.bin = ti.area > 0.0 ? BinOf(ti.unitNormal, centres) : 0u;
        ti.centroid = Scale(Add(Add(v0, v1), v2), 1.0 / 3.0);
        const std::uint32_t qx = Quantise(ti.centroid.x, lo.x, hi.x);
        const std::uint32_t qy = Quantise(ti.centroid.y, lo.y, hi.y);
        const std::uint32_t qz = Quantise(ti.centroid.z, lo.z, hi.z);
        ti.morton = (SpreadBits(qx) << 2) | (SpreadBits(qy) << 1) | SpreadBits(qz);
        ti.open = topo.closedTriangle[t] != 0 ? 0 : 1;
    }

    std::vector<std::uint32_t> order(n);
    std::iota(order.begin(), order.end(), 0u);
    std::sort(order.begin(), order.end(), [&info](std::uint32_t a, std::uint32_t b) {
        const TriInfo& x = info[a];
        const TriInfo& y = info[b];
        if (x.open != y.open) return x.open < y.open;
        if (x.bin != y.bin) return x.bin < y.bin;
        if (x.morton != y.morton) return x.morton < y.morton;
        return a < b;
    });

    std::uint32_t group = 0, inGroup = 0;
    for (std::size_t i = 0; i < n; ++i) {
        const std::uint32_t t = order[i];
        if (i > 0) {
            const TriInfo& prev = info[order[i - 1]];
            const TriInfo& cur = info[t];
            const bool newRun = prev.open != cur.open || prev.bin != cur.bin;
            if (newRun || inGroup == maxGroupSize) {
                ++group;
                inGroup = 0;
            }
        }
        out.groupOf[t] = group;
        ++inGroup;
    }

    const std::size_t groupCount = static_cast<std::size_t>(group) + 1;
    std::vector<GroupAcc> acc(groupCount);
    for (std::size_t t = 0; t < n; ++t) {
        GroupAcc& g = acc[out.groupOf[t]];
        const TriInfo& ti = info[t];
        g.area += ti.area;
        g.areaCentroid = Add(g.areaCentroid, Scale(ti.centroid, ti.area));
        g.areaNormal = Add(g.areaNormal, Scale(ti.unitNormal, ti.area));
        g.plainCentroid = Add(g.plainCentroid, ti.centroid);
        ++g.triangles;
        g.removable = topo.closedTriangle[t];
    }

    std::vector<D3> meanNormal(groupCount);
    out.desc.resize(groupCount);
    for (std::size_t gi = 0; gi < groupCount; ++gi) {
        const GroupAcc& g = acc[gi];
        const D3 centroid = g.area > 0.0 ? Scale(g.areaCentroid, 1.0 / g.area)
                                         : Scale(g.plainCentroid, 1.0 / static_cast<double>(g.triangles));
        const double normalLen = Length(g.areaNormal);
        meanNormal[gi] = normalLen > 0.0 ? Scale(g.areaNormal, 1.0 / normalLen) : D3{ 0.0, 0.0, 1.0 };
        GroupDesc& d = out.desc[gi];
        d.centroid = Vector3{ static_cast<float>(centroid.x), static_cast<float>(centroid.y), static_cast<float>(centroid.z) };
        d.meanNormal = Vector3{ static_cast<float>(meanNormal[gi].x), static_cast<float>(meanNormal[gi].y),
                                static_cast<float>(meanNormal[gi].z) };
        d.area = static_cast<float>(g.area);
        d.triangles = g.triangles;
        d.removable = g.removable;
    }

    std::vector<double> cone(groupCount, 0.0);
    for (std::size_t t = 0; t < n; ++t) {
        const TriInfo& ti = info[t];
        if (!(ti.area > 0.0)) continue;
        const std::uint32_t g = out.groupOf[t];
        const double c = std::clamp(Dot(meanNormal[g], ti.unitNormal), -1.0, 1.0);
        cone[g] = std::max(cone[g], std::acos(c));
    }
    for (std::size_t gi = 0; gi < groupCount; ++gi) out.desc[gi].coneHalfAngle = static_cast<float>(cone[gi]);
    return out;
}

// ---- the winners' BuildMesh layout ----------------------------------------------------------

namespace {
struct RawKeyHash {
    std::size_t operator()(const std::array<std::uint32_t, 3>& k) const noexcept {
        return (k[0] * 73856093u) ^ (k[1] * 19349663u) ^ (k[2] * 83492791u);
    }
};
} // namespace

GroupedMesh BuildGroupedMesh(std::span<const Triangle> tris, std::span<const std::uint32_t> groupOf,
                             std::size_t groupCount) {
    if (groupOf.size() != tris.size()) throw std::invalid_argument("BuildGroupedMesh: groupOf does not match the triangles");
    GroupedMesh m;
    std::vector<std::uint32_t> counts(groupCount, 0), start(groupCount, 0);
    for (const std::uint32_t g : groupOf) {
        if (g >= groupCount) throw std::invalid_argument("BuildGroupedMesh: group id out of range");
        ++counts[g];
    }
    std::uint32_t run = 0;
    for (std::size_t g = 0; g < groupCount; ++g) {
        start[g] = run;
        run += counts[g];
    }
    std::vector<std::uint32_t> order(tris.size()), cursor = start;
    for (std::size_t t = 0; t < tris.size(); ++t) order[cursor[groupOf[t]]++] = static_cast<std::uint32_t>(t);

    std::unordered_map<std::array<std::uint32_t, 3>, std::uint32_t, RawKeyHash> ids;
    ids.reserve(tris.size());
    m.indices.reserve(3 * tris.size());
    m.positions.reserve(3 * tris.size() / 2);
    BoundingBox box{ { 1e30f, 1e30f, 1e30f }, { -1e30f, -1e30f, -1e30f } };
    for (const std::uint32_t t : order) {
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            std::array<std::uint32_t, 3> key;
            std::memcpy(key.data(), &v, 12);
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                m.positions.insert(m.positions.end(), { v.x, v.y, v.z });
                Extend(box, v);
            }
            m.indices.push_back(it->second);
        }
    }
    m.bounds = box;
    m.groupFirst.resize(groupCount);
    m.groupCount.resize(groupCount);
    for (std::size_t g = 0; g < groupCount; ++g) {
        m.groupFirst[g] = 3 * start[g];
        m.groupCount[g] = 3 * counts[g];
    }
    return m;
}

} // namespace nosp::scene
