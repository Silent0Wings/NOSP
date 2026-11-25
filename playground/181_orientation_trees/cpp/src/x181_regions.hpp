// Idea 181: the regions of the sphere of view directions, the nearest-region rule and the build views of a region.
//
// A view direction is the unit vector from the mesh centre to the camera. A region is the set of directions nearest to
// one of n fixed directions (a Voronoi cell on the sphere). The layouts:
//   6   the cube's face centres
//   14  the faces and the corners of the cube
//   26  the faces, the corners and the edge midpoints of the cube
//   62  the vertices, the face centres and the edge midpoints of the icosahedron (12 + 20 + 30)
//   any other n: a Fibonacci spiral (evenly spread, no symmetry)
// A region is WIDENED by a margin for building: a direction belongs to the widened region r when it is at most
// `margin` outside every boundary plane of r (the planes halfway between r and each other region).
#pragma once

#include "x181_math.hpp"

namespace nosp::x181 {

inline constexpr float kPi = 3.14159265358979323846f;
inline float Radians(float deg) noexcept { return deg * (kPi / 180.0f); }
inline float Degrees(float rad) noexcept { return rad * (180.0f / kPi); }

inline std::vector<V3> FibonacciDirections(int n) {
    std::vector<V3> out;
    out.reserve(static_cast<std::size_t>(n));
    const double golden = 3.14159265358979323846 * (3.0 - std::sqrt(5.0));
    for (int i = 0; i < n; ++i) {
        const double z = 1.0 - (2.0 * i + 1.0) / n;
        const double r = std::sqrt(std::max(0.0, 1.0 - z * z));
        const double phi = golden * i;
        out.push_back({static_cast<float>(r * std::cos(phi)), static_cast<float>(r * std::sin(phi)), static_cast<float>(z)});
    }
    return out;
}

inline std::vector<V3> RegionDirections(int n) {
    std::vector<V3> d;
    if (n == 6 || n == 14 || n == 26) {
        for (int a = 0; a < 3; ++a)
            for (int s = -1; s <= 1; s += 2) {
                V3 v;
                v[a] = static_cast<float>(s);
                d.push_back(v);
            }
        if (n >= 14)
            for (int sx = -1; sx <= 1; sx += 2)
                for (int sy = -1; sy <= 1; sy += 2)
                    for (int sz = -1; sz <= 1; sz += 2)
                        d.push_back(Normalize({static_cast<float>(sx), static_cast<float>(sy), static_cast<float>(sz)}));
        if (n == 26)
            for (int a = 0; a < 3; ++a)  // the axis that stays zero
                for (int s1 = -1; s1 <= 1; s1 += 2)
                    for (int s2 = -1; s2 <= 1; s2 += 2) {
                        V3 v;
                        v[(a + 1) % 3] = static_cast<float>(s1);
                        v[(a + 2) % 3] = static_cast<float>(s2);
                        d.push_back(Normalize(v));
                    }
        return d;
    }
    if (n == 62) {
        const float phi = (1.0f + std::sqrt(5.0f)) * 0.5f;
        std::vector<V3> vert;
        for (int a = 0; a < 3; ++a)
            for (int s1 = -1; s1 <= 1; s1 += 2)
                for (int s2 = -1; s2 <= 1; s2 += 2) {
                    V3 v;
                    v[(a + 1) % 3] = static_cast<float>(s1);
                    v[(a + 2) % 3] = static_cast<float>(s2) * phi;
                    vert.push_back(Normalize(v));
                }
        const float adjacent = 1.0f / std::sqrt(5.0f);  // the dot product of two neighbouring vertices
        auto isEdge = [&](std::size_t i, std::size_t j) { return std::fabs(Dot(vert[i], vert[j]) - adjacent) < 1e-3f; };
        d = vert;
        for (std::size_t i = 0; i < vert.size(); ++i)
            for (std::size_t j = i + 1; j < vert.size(); ++j)
                for (std::size_t k = j + 1; k < vert.size(); ++k)
                    if (isEdge(i, j) && isEdge(j, k) && isEdge(i, k)) d.push_back(Normalize(vert[i] + vert[j] + vert[k]));
        for (std::size_t i = 0; i < vert.size(); ++i)
            for (std::size_t j = i + 1; j < vert.size(); ++j)
                if (isEdge(i, j)) d.push_back(Normalize(vert[i] + vert[j]));
        return d;
    }
    return FibonacciDirections(n);
}

struct Regions {
    std::vector<V3> dir;
    float spacingDeg = 0.0f;  ///< the median, over the regions, of the angle to the nearest other region
    float marginDeg = 0.0f;   ///< the build margin: the hysteresis band + a quarter of the spacing
};

inline Regions MakeRegions(int n, float bandDeg) {
    Regions r;
    r.dir = RegionDirections(n);
    std::vector<float> nearest;
    for (std::size_t i = 0; i < r.dir.size(); ++i) {
        float best = -2.0f;
        for (std::size_t j = 0; j < r.dir.size(); ++j)
            if (j != i) best = std::max(best, Dot(r.dir[i], r.dir[j]));
        nearest.push_back(Degrees(std::acos(std::clamp(best, -1.0f, 1.0f))));
    }
    std::sort(nearest.begin(), nearest.end());
    r.spacingDeg = nearest.empty() ? 180.0f : nearest[nearest.size() / 2];
    r.marginDeg = bandDeg + 0.25f * r.spacingDeg;
    return r;
}

/// The chooser's rule: the region with the largest dot product; the lowest index on a tie. n dot products.
inline int NearestRegion(const Regions& r, V3 d) noexcept {
    int best = 0;
    float bestDot = -2.0f;
    for (std::size_t i = 0; i < r.dir.size(); ++i) {
        const float v = Dot(r.dir[i], d);
        if (v > bestDot) { bestDot = v; best = static_cast<int>(i); }
    }
    return best;
}

/// True when unit direction d lies in region `region` widened by marginDeg.
inline bool InWidened(const Regions& r, int region, V3 d, float marginDeg) noexcept {
    const V3 c = r.dir[static_cast<std::size_t>(region)];
    const float limit = -std::sin(Radians(marginDeg));
    for (std::size_t j = 0; j < r.dir.size(); ++j) {
        if (static_cast<int>(j) == region) continue;
        const V3 nrm = Normalize(c - r.dir[j]);
        if (Dot(d, nrm) < limit) return false;
    }
    return true;
}

/// K build directions of a region: the region's own direction first, then farthest-point picks among a dense set of
/// candidate directions inside the widened region. Farthest-point order puts the widened border and its corners in
/// early, which is where the seen set changes most. Deterministic.
inline std::vector<V3> BuildDirections(const Regions& r, int region, int k, const std::vector<V3>& candidates) {
    std::vector<V3> pool;
    for (const V3& c : candidates)
        if (InWidened(r, region, c, r.marginDeg)) pool.push_back(c);
    std::vector<V3> out{r.dir[static_cast<std::size_t>(region)]};
    std::vector<float> nearestDot(pool.size(), -2.0f);
    while (static_cast<int>(out.size()) < k && !pool.empty()) {
        std::size_t pick = 0;
        float pickDot = 2.0f;
        for (std::size_t i = 0; i < pool.size(); ++i) {
            nearestDot[i] = std::max(nearestDot[i], Dot(pool[i], out.back()));
            if (nearestDot[i] < pickDot) { pickDot = nearestDot[i]; pick = i; }
        }
        if (pickDot >= 1.0f - 1e-7f) break;  // every candidate is already taken
        out.push_back(pool[pick]);
    }
    return out;
}

} // namespace nosp::x181
