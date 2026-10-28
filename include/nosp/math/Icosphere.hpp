#pragma once

// Shared icosphere direction grids (header-only). One subdivision core, two
// outputs, so every baked or cached grid has a single definition:
//
//   IcosphereVertices(L)   unit vertices in double, canonical order: the 12
//                          icosahedron vertices, then the edge midpoints in
//                          first-encounter order while subdividing each face
//                          (edges ab, bc, ca; children {t0,a,c}, {t1,b,a},
//                          {t2,c,b}, {a,b,c}).
//   IcosphereFullSphere(L) the vertices cast to float: 10 * 4^L + 2 directions
//                          (envelope bake; the 162 U2b bins at L = 2).
//   IcosphereHemisphere(L) plane normals: sign-canonical (first |c| > 1e-9
//                          component positive), antipode-deduplicated, the three
//                          world axes added when missing, sorted
//                          lexicographically (free-oriented split family).
//
// Bit-exactness contract: the arithmetic is the arithmetic of the generators
// this header replaces. phi = (1 + sqrt 5) / 2 in double; every vertex and every
// midpoint is normalised by dividing by its double length. Do not change the
// operation order, the face table, or the subdivision order: baked grids
// depend on them.

#include "raylib.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <utility>
#include <vector>

namespace nosp::math {

namespace detail {

[[nodiscard]] inline std::array<double, 3> IcosphereUnit(std::array<double, 3> p) {
    const double l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
    return { p[0] / l, p[1] / l, p[2] / l };
}

} // namespace detail

/// Unit vertices (double) of the icosahedron subdivided `level` times.
[[nodiscard]] inline std::vector<std::array<double, 3>> IcosphereVertices(std::uint32_t level) {
    const double phi = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<std::array<double, 3>> v = {
        { -1, phi, 0 }, { 1, phi, 0 }, { -1, -phi, 0 }, { 1, -phi, 0 },
        { 0, -1, phi }, { 0, 1, phi }, { 0, -1, -phi }, { 0, 1, -phi },
        { phi, 0, -1 }, { phi, 0, 1 }, { -phi, 0, -1 }, { -phi, 0, 1 },
    };
    std::vector<std::array<std::uint32_t, 3>> f = {
        { 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 },
        { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
        { 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 },
        { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 },
    };
    for (auto& p : v) p = detail::IcosphereUnit(p);
    for (std::uint32_t l = 0; l < level; ++l) {
        std::map<std::pair<std::uint32_t, std::uint32_t>, std::uint32_t> mid;
        const auto midpoint = [&](std::uint32_t a, std::uint32_t b) {
            const std::pair<std::uint32_t, std::uint32_t> key{ std::min(a, b), std::max(a, b) };
            const auto it = mid.find(key);
            if (it != mid.end()) return it->second;
            const std::array<double, 3> sum{ v[a][0] + v[b][0], v[a][1] + v[b][1], v[a][2] + v[b][2] };
            v.push_back(detail::IcosphereUnit(sum));
            const auto idx = static_cast<std::uint32_t>(v.size() - 1);
            mid.emplace(key, idx);
            return idx;
        };
        std::vector<std::array<std::uint32_t, 3>> next;
        next.reserve(f.size() * 4);
        for (const auto& tri : f) {
            const std::uint32_t a = midpoint(tri[0], tri[1]);
            const std::uint32_t b = midpoint(tri[1], tri[2]);
            const std::uint32_t c = midpoint(tri[2], tri[0]);
            next.push_back({ tri[0], a, c });
            next.push_back({ tri[1], b, a });
            next.push_back({ tri[2], c, b });
            next.push_back({ a, b, c });
        }
        f = std::move(next);
    }
    return v;
}

/// FULL-sphere directions: every vertex of `IcosphereVertices(level)` as float.
[[nodiscard]] inline std::vector<Vector3> IcosphereFullSphere(std::uint32_t level) {
    const auto v = IcosphereVertices(level);
    std::vector<Vector3> out;
    out.reserve(v.size());
    for (const auto& p : v) out.push_back({ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) });
    return out;
}

/// HEMISPHERE plane normals: the vertices of `IcosphereVertices(level)`,
/// sign-canonical, antipode-deduplicated, plus the three world axes when not
/// already present, sorted lexicographically. Measured counts: level 0 -> 9,
/// level 1 -> 21, level 2 -> 81 (from level 1 on the world axes are already
/// vertices and nothing is added).
[[nodiscard]] inline std::vector<Vector3> IcosphereHemisphere(std::uint32_t level) {
    const auto v = IcosphereVertices(level);
    std::vector<std::array<double, 3>> out;
    const auto canon = [](std::array<double, 3> p) {
        for (int k = 0; k < 3; ++k) {
            if (std::fabs(p[std::size_t(k)]) > 1e-9) {
                if (p[std::size_t(k)] < 0) { p[0] = -p[0]; p[1] = -p[1]; p[2] = -p[2]; }
                break;
            }
        }
        return p;
    };
    const auto addUnique = [&](std::array<double, 3> p) {
        p = canon(p);
        for (const auto& q : out) {
            if (std::fabs(q[0] - p[0]) < 1e-9 && std::fabs(q[1] - p[1]) < 1e-9 && std::fabs(q[2] - p[2]) < 1e-9) return;
        }
        out.push_back(p);
    };
    for (const auto& p : v) addUnique(p);
    addUnique({ 1, 0, 0 });
    addUnique({ 0, 1, 0 });
    addUnique({ 0, 0, 1 });
    std::sort(out.begin(), out.end());
    std::vector<Vector3> result;
    result.reserve(out.size());
    for (const auto& p : out) result.push_back(Vector3{ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) });
    return result;
}

} // namespace nosp::math
