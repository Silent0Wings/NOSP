// x79_groups.cpp - view-independent triangle groups (plan section 3, contract GroupDesc and BuildGroups).

#include "x79_contract.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <limits>
#include <numeric>
#include <stdexcept>
#include <vector>

namespace nosp::x79 {

namespace {

constexpr std::size_t kFaceBins = 20;

/// Double-precision vector, used for every normal, area and centroid sum.
struct D3 {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

D3 ToD3(Vector3 v) noexcept {
    return {static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z)};
}

D3 Add(D3 a, D3 b) noexcept {
    return {a.x + b.x, a.y + b.y, a.z + b.z};
}

D3 Sub(D3 a, D3 b) noexcept {
    return {a.x - b.x, a.y - b.y, a.z - b.z};
}

D3 Scale(D3 a, double s) noexcept {
    return {a.x * s, a.y * s, a.z * s};
}

double Dot(D3 a, D3 b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

D3 Cross(D3 a, D3 b) noexcept {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

double Length(D3 a) noexcept {
    return std::sqrt(Dot(a, a));
}

bool IsIcosahedronEdge(D3 a, D3 b) noexcept {
    const D3 d = Sub(a, b);
    return std::abs(Dot(d, d) - 4.0) < 1e-9; // edge length 2 for these vertices
}

/// The 20 unit face centres. The 12 vertices come from the golden ratio. A face is a vertex triple whose three pairs
/// are all edges; the centre is the normalised mean of its vertices.
std::array<D3, kFaceBins> FaceCentres() {
    const double phi = (1.0 + std::sqrt(5.0)) / 2.0;
    const std::array<D3, 12> v{{
        {0, 1, phi}, {0, -1, phi}, {0, 1, -phi}, {0, -1, -phi},
        {1, phi, 0}, {-1, phi, 0}, {1, -phi, 0}, {-1, -phi, 0},
        {phi, 0, 1}, {-phi, 0, 1}, {phi, 0, -1}, {-phi, 0, -1},
    }};

    std::array<D3, kFaceBins> centres{};
    std::size_t faces = 0;
    for (std::size_t i = 0; i < v.size(); ++i) {
        for (std::size_t j = i + 1; j < v.size(); ++j) {
            for (std::size_t k = j + 1; k < v.size(); ++k) {
                if (!IsIcosahedronEdge(v[i], v[j]) || !IsIcosahedronEdge(v[j], v[k]) ||
                    !IsIcosahedronEdge(v[i], v[k])) {
                    continue;
                }
                if (faces < kFaceBins) {
                    const D3 mean = Scale(Add(Add(v[i], v[j]), v[k]), 1.0 / 3.0);
                    centres[faces] = Scale(mean, 1.0 / Length(mean));
                }
                ++faces;
            }
        }
    }
    return centres;
}

/// The nearest face centre by dot product, the lowest index on a tie.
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

/// Spreads the low 10 bits of v so that bit i moves to bit 3 i.
std::uint32_t SpreadBits(std::uint32_t v) noexcept {
    v &= 0x3FFu;
    v = (v | (v << 16)) & 0x030000FFu;
    v = (v | (v << 8)) & 0x0300F00Fu;
    v = (v | (v << 4)) & 0x030C30C3u;
    v = (v | (v << 2)) & 0x09249249u;
    return v;
}

/// 10 bits of one axis: the position within [lo, hi]. A zero extent maps to 0.
std::uint32_t Quantise(double value, double lo, double hi) noexcept {
    const double extent = hi - lo;
    if (!(extent > 0.0)) {
        return 0;
    }
    const double s = std::clamp((value - lo) / extent, 0.0, 1.0);
    return std::min<std::uint32_t>(static_cast<std::uint32_t>(std::floor(s * 1024.0)), 1023u);
}

struct TriInfo {
    D3 unitNormal{};
    D3 centroid{};
    double area = 0.0;
    std::uint32_t bin = 0;
    std::uint32_t morton = 0;
    std::uint8_t open = 0; ///< 1 when the triangle is not in a closed component
};

struct GroupAcc {
    D3 areaCentroid{};   ///< sum of area * centroid
    D3 areaNormal{};     ///< sum of area * unit normal
    D3 plainCentroid{};  ///< sum of centroid, used only when the group has no area
    double area = 0.0;
    std::uint32_t triangles = 0;
    std::uint8_t removable = 0;
};

} // namespace

Groups BuildGroups(std::span<const Triangle> tris, const Topology& topo, std::uint32_t maxGroupSize) {
    Groups out;
    const std::size_t n = tris.size();
    if (topo.closedTriangle.size() != n) {
        throw std::invalid_argument("BuildGroups: topology does not match the triangles");
    }
    out.groupOf.assign(n, 0);
    if (n == 0) {
        return out;
    }
    maxGroupSize = std::max<std::uint32_t>(maxGroupSize, 1u);

    const double inf = std::numeric_limits<double>::infinity();
    D3 lo{inf, inf, inf};
    D3 hi{-inf, -inf, -inf};
    for (const Triangle& tri : tris) {
        for (const D3 p : {ToD3(tri.v0), ToD3(tri.v1), ToD3(tri.v2)}) {
            lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)};
            hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)};
        }
    }

    const std::array<D3, kFaceBins> centres = FaceCentres();
    std::vector<TriInfo> info(n);
    for (std::size_t t = 0; t < n; ++t) {
        const D3 v0 = ToD3(tris[t].v0);
        const D3 v1 = ToD3(tris[t].v1);
        const D3 v2 = ToD3(tris[t].v2);
        const D3 cross = Cross(Sub(v1, v0), Sub(v2, v0));
        const double len = Length(cross);

        TriInfo& ti = info[t];
        ti.area = 0.5 * len;
        ti.unitNormal = len > 0.0 ? Scale(cross, 1.0 / len) : D3{0.0, 0.0, 1.0};
        ti.bin = ti.area > 0.0 ? BinOf(ti.unitNormal, centres) : 0u;
        ti.centroid = Scale(Add(Add(v0, v1), v2), 1.0 / 3.0);

        const std::uint32_t qx = Quantise(ti.centroid.x, lo.x, hi.x);
        const std::uint32_t qy = Quantise(ti.centroid.y, lo.y, hi.y);
        const std::uint32_t qz = Quantise(ti.centroid.z, lo.z, hi.z);
        ti.morton = (SpreadBits(qx) << 2) | (SpreadBits(qy) << 1) | SpreadBits(qz);

        ti.open = topo.closedTriangle[t] != 0 ? 0 : 1;
    }

    // Closed triangles first, then bin, then Morton code, then triangle id.
    std::vector<std::uint32_t> order(n);
    std::iota(order.begin(), order.end(), 0u);
    std::sort(order.begin(), order.end(), [&info](std::uint32_t a, std::uint32_t b) {
        const TriInfo& x = info[a];
        const TriInfo& y = info[b];
        if (x.open != y.open) {
            return x.open < y.open;
        }
        if (x.bin != y.bin) {
            return x.bin < y.bin;
        }
        if (x.morton != y.morton) {
            return x.morton < y.morton;
        }
        return a < b;
    });

    // Cut each run of equal (closed flag, bin) into groups of at most maxGroupSize triangles.
    std::uint32_t group = 0;
    std::uint32_t inGroup = 0;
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
        meanNormal[gi] = normalLen > 0.0 ? Scale(g.areaNormal, 1.0 / normalLen) : D3{0.0, 0.0, 1.0};

        GroupDesc& d = out.desc[gi];
        d.centroid = Vector3{static_cast<float>(centroid.x), static_cast<float>(centroid.y),
                             static_cast<float>(centroid.z)};
        d.meanNormal = Vector3{static_cast<float>(meanNormal[gi].x), static_cast<float>(meanNormal[gi].y),
                               static_cast<float>(meanNormal[gi].z)};
        d.area = static_cast<float>(g.area);
        d.triangles = g.triangles;
        d.removable = g.removable;
    }

    // Cone: the largest angle from the mean normal to a triangle normal, zero-area triangles ignored.
    std::vector<double> cone(groupCount, 0.0);
    for (std::size_t t = 0; t < n; ++t) {
        const TriInfo& ti = info[t];
        if (!(ti.area > 0.0)) {
            continue;
        }
        const std::uint32_t g = out.groupOf[t];
        const double c = std::clamp(Dot(meanNormal[g], ti.unitNormal), -1.0, 1.0);
        cone[g] = std::max(cone[g], std::acos(c));
    }
    for (std::size_t gi = 0; gi < groupCount; ++gi) {
        out.desc[gi].coneHalfAngle = static_cast<float>(cone[gi]);
    }
    return out;
}

} // namespace nosp::x79
