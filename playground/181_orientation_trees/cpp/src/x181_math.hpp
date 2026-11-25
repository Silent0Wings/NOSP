// Idea 181 (n orientation trees): small vector, box and mesh types shared by the builder, the regions and the tool.
// Header only, no engine dependency. Floats throughout: the trees are meant for a GPU tracer (idea 182).
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::x181 {

struct V3 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
    float& operator[](int i) noexcept { return i == 0 ? x : (i == 1 ? y : z); }
    float operator[](int i) const noexcept { return i == 0 ? x : (i == 1 ? y : z); }
};

inline V3 operator+(V3 a, V3 b) noexcept { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) noexcept { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) noexcept { return {a.x * s, a.y * s, a.z * s}; }
inline float Dot(V3 a, V3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(V3 a, V3 b) noexcept { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float Length(V3 a) noexcept { return std::sqrt(Dot(a, a)); }
inline V3 Normalize(V3 a) noexcept {
    const float l = Length(a);
    return l > 0.0f ? a * (1.0f / l) : V3{0.0f, 0.0f, 1.0f};
}
inline V3 Min(V3 a, V3 b) noexcept { return {std::min(a.x, b.x), std::min(a.y, b.y), std::min(a.z, b.z)}; }
inline V3 Max(V3 a, V3 b) noexcept { return {std::max(a.x, b.x), std::max(a.y, b.y), std::max(a.z, b.z)}; }

inline constexpr float kFar = 1.0e30f;
inline constexpr std::uint32_t kNoTri = 0xffffffffu;

struct Box {
    V3 lo{kFar, kFar, kFar};
    V3 hi{-kFar, -kFar, -kFar};
    void Grow(V3 p) noexcept { lo = Min(lo, p); hi = Max(hi, p); }
    void Grow(const Box& b) noexcept { lo = Min(lo, b.lo); hi = Max(hi, b.hi); }
    bool Valid() const noexcept { return lo.x <= hi.x && lo.y <= hi.y && lo.z <= hi.z; }
    V3 Extent() const noexcept { return hi - lo; }
    V3 Center() const noexcept { return (lo + hi) * 0.5f; }
};

inline Box Intersect(const Box& a, const Box& b) noexcept { return {Max(a.lo, b.lo), Min(a.hi, b.hi)}; }

/// The area of a box weighted per axis pair: w.x * ey * ez + w.y * ex * ez + w.z * ex * ey.
/// With w = (1, 1, 1) this is half the surface area (the plain rule). With w = the mean of |d| over a set of ray
/// directions d it is the mean area of the box as SEEN along those directions (the direction-aware rule): the
/// projection of a box along d has area |d.x| ey ez + |d.y| ex ez + |d.z| ex ey.
inline float WeightedArea(const Box& b, V3 w) noexcept {
    if (!b.Valid()) return 0.0f;
    const V3 e = b.Extent();
    return w.x * e.y * e.z + w.y * e.x * e.z + w.z * e.x * e.y;
}

/// A triangle soup with shared vertices. `tri` holds three vertex indices per triangle.
struct Mesh {
    std::vector<V3> verts;
    std::vector<std::uint32_t> tri;
    std::size_t TriCount() const noexcept { return tri.size() / 3; }
    V3 Vert(std::size_t t, int k) const noexcept { return verts[tri[t * 3 + static_cast<std::size_t>(k)]]; }
    Box Bounds() const noexcept {
        Box b;
        for (const V3& v : verts) b.Grow(v);
        return b;
    }
    V3 Normal(std::size_t t) const noexcept { return Cross(Vert(t, 1) - Vert(t, 0), Vert(t, 2) - Vert(t, 0)); }
};

/// Reads the `v x y z` and `f a b c` lines of an OBJ file (faces with more corners are fanned; `a/b/c` corners keep
/// the vertex index). Throws on a file it cannot read or an index out of range.
inline Mesh LoadObj(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open mesh " + path);
    Mesh m;
    std::string line;
    while (std::getline(in, line)) {
        if (line.size() < 2) continue;
        if (line[0] == 'v' && (line[1] == ' ' || line[1] == '\t')) {
            std::istringstream s(line.substr(2));
            V3 v;
            s >> v.x >> v.y >> v.z;
            if (!s) throw std::runtime_error("bad vertex line in " + path);
            m.verts.push_back(v);
        } else if (line[0] == 'f' && (line[1] == ' ' || line[1] == '\t')) {
            std::istringstream s(line.substr(2));
            std::vector<std::uint32_t> corner;
            std::string tok;
            while (s >> tok) {
                const long long idx = std::stoll(tok.substr(0, tok.find('/')));
                const long long zero = idx > 0 ? idx - 1 : static_cast<long long>(m.verts.size()) + idx;
                if (zero < 0 || zero >= static_cast<long long>(m.verts.size()))
                    throw std::runtime_error("face index out of range in " + path);
                corner.push_back(static_cast<std::uint32_t>(zero));
            }
            for (std::size_t k = 2; k < corner.size(); ++k) {
                m.tri.push_back(corner[0]);
                m.tri.push_back(corner[k - 1]);
                m.tri.push_back(corner[k]);
            }
        }
    }
    if (m.tri.empty()) throw std::runtime_error("no triangles in " + path);
    return m;
}

/// splitmix64: the tool's only random source (seeded, the same on every machine).
struct Rng {
    std::uint64_t s;
    explicit Rng(std::uint64_t seed) : s(seed) {}
    std::uint64_t Next() noexcept {
        std::uint64_t z = (s += 0x9e3779b97f4a7c15ull);
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
        return z ^ (z >> 31);
    }
    float Uniform() noexcept { return static_cast<float>(Next() >> 40) * (1.0f / 16777216.0f); }
    V3 UnitVector() noexcept {
        const float z = 2.0f * Uniform() - 1.0f;
        const float phi = 6.28318530718f * Uniform();
        const float r = std::sqrt(std::max(0.0f, 1.0f - z * z));
        return {r * std::cos(phi), r * std::sin(phi), z};
    }
};

} // namespace nosp::x181
