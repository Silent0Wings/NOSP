// Idea 149: camera math, the exact per-part tests on the CPU (mirrors of cull.comp, for the self-check) and the
// cache keys. Header only. Plan: .ignore/implementation/plan_gpu_resident_visibility.md sections 4 and 6.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace nosp::x149 {

struct V3 {
    float x = 0, y = 0, z = 0;
};
inline V3 operator+(V3 a, V3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
inline V3 operator-(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
inline V3 operator*(V3 a, float s) { return { a.x * s, a.y * s, a.z * s }; }
inline float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
inline float Len(V3 a) { return std::sqrt(Dot(a, a)); }
inline V3 Norm(V3 a) {
    const float l = Len(a);
    return l > 0.0f ? a * (1.0f / l) : V3{ 0, 0, 1 };
}

/// Column-major 4 x 4, as OpenGL reads it.
using M4 = std::array<float, 16>;

inline M4 Mul(const M4& a, const M4& b) {
    M4 r{};
    for (int c = 0; c < 4; ++c)
        for (int row = 0; row < 4; ++row) {
            float s = 0;
            for (int k = 0; k < 4; ++k) s += a[k * 4 + row] * b[c * 4 + k];
            r[c * 4 + row] = s;
        }
    return r;
}

struct Cam {
    V3 eye, target, up;
    float fovy = 45.0f;  // degrees
    float nearZ = 0.1f, farZ = 100.0f;
};

/// Cam axes: right, true up, forward (unit). A view along the up vector falls back to the x axis.
inline void Axes(const Cam& c, V3& right, V3& up, V3& fwd) {
    fwd = Norm(c.target - c.eye);
    V3 r = Cross(fwd, c.up);
    if (Len(r) < 1.0e-6f) r = Cross(fwd, V3{ 1, 0, 0 });
    right = Norm(r);
    up = Cross(right, fwd);
}

inline M4 ViewMatrix(const Cam& c) {
    V3 r, u, f;
    Axes(c, r, u, f);
    return { r.x, u.x, -f.x, 0, r.y, u.y, -f.y, 0, r.z, u.z, -f.z, 0, -Dot(r, c.eye), -Dot(u, c.eye), Dot(f, c.eye), 1 };
}

/// OpenGL perspective, aspect 1 unless given. P00 = P11 / aspect.
inline M4 ProjMatrix(const Cam& c, float aspect = 1.0f) {
    const float t = 1.0f / std::tan(c.fovy * 3.14159265358979f / 360.0f);
    const float n = c.nearZ, f = c.farZ;
    return { t / aspect, 0, 0, 0, 0, t, 0, 0, 0, 0, -(f + n) / (f - n), -1, 0, 0, -2.0f * f * n / (f - n), 0 };
}

/// Six inward unit planes (xyz, w) of a view-projection matrix: left, right, bottom, top, near, far.
inline std::array<std::array<float, 4>, 6> FrustumPlanes(const M4& vp) {
    std::array<std::array<float, 4>, 6> out{};
    const auto row = [&vp](int r, int k) { return vp[k * 4 + r]; };
    for (int i = 0; i < 6; ++i) {
        const int r = i / 2;
        const float sign = (i % 2 == 0) ? 1.0f : -1.0f;
        float p[4];
        for (int k = 0; k < 4; ++k) p[k] = row(3, k) + sign * row(r, k);
        const float l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        for (int k = 0; k < 4; ++k) out[i][k] = p[k] / l;
    }
    return out;
}

/// \p p turned by \p degrees about the unit \p axis through \p pivot (Rodrigues).
inline V3 RotateAbout(V3 p, V3 pivot, V3 axis, float degrees) {
    const float a = degrees * 3.14159265358979f / 180.0f;
    const V3 v = p - pivot;
    const float c = std::cos(a), s = std::sin(a);
    return pivot + v * c + Cross(axis, v) * s + axis * (Dot(axis, v) * (1.0f - c));
}

/// Offset in degrees of frame \p k of an \p n frame pass: 0 up to \p amplitude and back to 0 (a triangle wave).
inline float PathOffsetDeg(int k, int n, float amplitude) {
    if (n <= 1) return 0.0f;
    const float t = static_cast<float>(k) / static_cast<float>(n);
    return amplitude * (1.0f - std::fabs(2.0f * t - 1.0f));
}

// ---- the exact tests, as cull.comp does them -------------------------------------------------------------

struct PartGpu {  // std430 layout of cull.comp's Part: 48 bytes
    float sphere[4];
    float cone[4];
    std::uint32_t first = 0;
    std::uint32_t count = 0;
    float sinA = 0;
    float perimPerArea = 0;  // max over the part's triangles of perimeter / area (1 / length); 0 when unused
};

/// The rasterizer snaps vertices to a 1/256 pixel grid (8 sub-pixel bits). A vertex moves at most one grid step per
/// coordinate (the worst case of truncation), so the screen area of a triangle is off by at most perimeter * sqrt(2)
/// / 512 px. A triangle's facing is trusted only when its projected area exceeds that error:
/// |cos(normal, view)| > kSnapPx * perimeter * dist / (area * f), f the focal length in pixels.
/// BackfaceMargin gives kSnapPx / f; the part's perimPerArea (perimeter / area, 1 / length) gives the rest.
inline const float kSnapPx = std::sqrt(2.0f) / 512.0f;
inline float BackfaceMargin(float focalPx) { return kSnapPx / focalPx; }

inline bool FrustumPass(const std::array<std::array<float, 4>, 6>& planes, V3 c, float r) {
    for (const auto& p : planes) {
        if (p[0] * c.x + p[1] * c.y + p[2] * c.z + p[3] < -r) return false;
    }
    return true;
}

/// True when every triangle of the part faces away from \p eye by more than the rasterizer's snapping error:
/// the normals lie within the cone, the points within the sphere, and n.(x - eye) must exceed
/// margin * perimPerArea * |x - eye|^2 for every x (see kSnapPx). \p margin = BackfaceMargin(focal px).
inline bool BackfaceCulled(const PartGpu& p, V3 eye, float margin) {
    if (p.cone[3] < -1.5f) return false;
    const V3 d = V3{ p.sphere[0], p.sphere[1], p.sphere[2] } - eye;
    const float len = Len(d);
    if (len <= p.sphere[3]) return false;
    const float ct = Dot(d, V3{ p.cone[0], p.cone[1], p.cone[2] }) / len;
    if (ct <= p.sinA) return false;
    const float st = std::sqrt(std::max(1.0f - ct * ct, 0.0f));
    const float least = len * (ct * p.cone[3] - st * p.sinA) - p.sphere[3];  // least n.(x - eye) over the part
    const float far = len + p.sphere[3];                                     // farthest point of the part
    return least > margin * p.perimPerArea * far * far;
}

// ---- cache keys -----------------------------------------------------------------------------------------

struct ZoneParams {
    float zoneDeg = 2.0f;         // cell size in degrees (V3, V4), ball diameter (V2)
    float shellsPerOctave = 2.0f; // distance shells per doubling of the distance
};

/// The cell of a camera: elevation band, azimuth cell (fewer cells near the poles, so cells stay about square) and
/// distance shell, packed into 64 bits. \p eye relative to the rig centre, \p unit the mesh unit radius.
inline std::uint64_t ZoneKey(V3 eye, V3 rig, float unit, const ZoneParams& z) {
    const V3 d = eye - rig;
    const float dist = std::max(Len(d), 1.0e-12f);
    const float pi = 3.14159265358979f;
    const float el = std::asin(std::clamp(d.y / dist, -1.0f, 1.0f)) * 180.0f / pi;  // -90 .. 90
    float az = std::atan2(d.z, d.x) * 180.0f / pi;                                    // -180 .. 180
    if (az < 0.0f) az += 360.0f;
    const int bands = std::max(1, static_cast<int>(std::lround(180.0f / z.zoneDeg)));
    const int band = std::min(bands - 1, static_cast<int>((el + 90.0f) / 180.0f * static_cast<float>(bands)));
    const float mid = (static_cast<float>(band) + 0.5f) / static_cast<float>(bands) * 180.0f - 90.0f;
    const int cells = std::max(1, static_cast<int>(std::lround(360.0f * std::cos(mid * pi / 180.0f) / z.zoneDeg)));
    const int cell = std::min(cells - 1, static_cast<int>(az / 360.0f * static_cast<float>(cells)));
    const int shell = static_cast<int>(std::floor(std::log2(dist / unit) * z.shellsPerOctave)) + 512;
    return (static_cast<std::uint64_t>(shell) << 40) | (static_cast<std::uint64_t>(band) << 20) |
           static_cast<std::uint64_t>(cell);
}

/// The centre of the cell of \p key: its direction and distance from the rig centre.
inline V3 ZoneCentreEye(std::uint64_t key, V3 rig, float unit, const ZoneParams& z) {
    const float pi = 3.14159265358979f;
    const int shell = static_cast<int>(key >> 40) - 512;
    const int band = static_cast<int>((key >> 20) & 0xFFFFF);
    const int cell = static_cast<int>(key & 0xFFFFF);
    const int bands = std::max(1, static_cast<int>(std::lround(180.0f / z.zoneDeg)));
    const float mid = (static_cast<float>(band) + 0.5f) / static_cast<float>(bands) * 180.0f - 90.0f;
    const int cells = std::max(1, static_cast<int>(std::lround(360.0f * std::cos(mid * pi / 180.0f) / z.zoneDeg)));
    const float az = (static_cast<float>(cell) + 0.5f) / static_cast<float>(cells) * 2.0f * pi;
    const float el = mid * pi / 180.0f;
    const float dist = unit * std::pow(2.0f, (static_cast<float>(shell) + 0.5f) / z.shellsPerOctave);
    return rig + V3{ std::cos(el) * std::cos(az), std::sin(el), std::cos(el) * std::sin(az) } * dist;
}

inline std::uint32_t Mix64(std::uint64_t k) {
    k ^= k >> 33;
    k *= 0xff51afd7ed558ccdULL;
    k ^= k >> 33;
    k *= 0xc4ceb9fe1a85ec53ULL;
    k ^= k >> 33;
    return static_cast<std::uint32_t>(k);
}

/// Slot of a key in a direct-mapped table of \p slots entries.
inline std::uint32_t ZoneSlot(std::uint64_t key, std::uint32_t slots) { return Mix64(key) % std::max(slots, 1u); }

/// 13-bit tag stored in a V4 cache entry; never 0 (0 = empty entry).
inline std::uint32_t ZoneTag(std::uint64_t key) { return ((Mix64(key) >> 16) & 0x1FFFu) | 1u; }

/// V2's validity ball: the stored answer holds while the camera stays within zoneDeg / 2 of the direction it was
/// computed for and within half a distance shell.
inline bool InsideBall(V3 eye, V3 stored, V3 rig, const ZoneParams& z) {
    const V3 a = eye - rig, b = stored - rig;
    const float la = std::max(Len(a), 1.0e-12f), lb = std::max(Len(b), 1.0e-12f);
    const float cosang = std::clamp(Dot(a, b) / (la * lb), -1.0f, 1.0f);
    const float ang = std::acos(cosang) * 180.0f / 3.14159265358979f;
    return ang <= 0.5f * z.zoneDeg && std::fabs(std::log2(la / lb)) <= 0.5f / z.shellsPerOctave;
}

} // namespace nosp::x149
