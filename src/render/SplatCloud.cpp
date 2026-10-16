// Gaussian splat storage and the deterministic mesh -> splat builder
// (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 1 Item 1,
// Stage 2 Item 1).
//
// Everything here is offline. The builder sizes the cloud once and nothing
// runs per frame. Arithmetic is done in double and narrowed to float at the
// store, so identical inputs give identical bits on every run.

#include "nosp/render/SplatCloud.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace nosp::render {
namespace {

constexpr std::uint64_t kFnvOffsetBasis = 1469598103934665603ULL;
constexpr std::uint64_t kFnvPrime = 1099511628211ULL;

/// Smallest density DensityForSplatCount returns. It keeps the result positive,
/// so BuildSplatsFromMesh does not reject it, while every triangle still gets
/// its floor of one splat.
constexpr double kMinDensity = 1e-30;

/// Clamp on area * density before llround, so a huge density cannot overflow
/// the integer conversion.
constexpr double kMaxSplatsPerTriangle = 1e12;

/// Base albedo before the Lambert shade.
constexpr double kBaseR = 0.8;
constexpr double kBaseG = 0.75;
constexpr double kBaseB = 0.7;

/// PCG32 (O'Neill, pcg-random.org). The seed selects the start state and the
/// stream constant is fixed, so the sample sequence is a pure function of it.
class Pcg32 {
public:
    explicit Pcg32(std::uint64_t seed) noexcept {
        inc_ = (kStream << 1u) | 1u;
        state_ = 0u;
        static_cast<void>(NextU32());
        state_ += seed;
        static_cast<void>(NextU32());
    }

    [[nodiscard]] std::uint32_t NextU32() noexcept {
        const std::uint64_t old = state_;
        state_ = old * kMultiplier + inc_;
        const auto xorshifted = static_cast<std::uint32_t>(((old >> 18u) ^ old) >> 27u);
        const auto rot = static_cast<std::uint32_t>(old >> 59u);
        return (xorshifted >> rot) | (xorshifted << ((0u - rot) & 31u));
    }

    /// Uniform in [0, 1).
    [[nodiscard]] double NextUnit() noexcept {
        return static_cast<double>(NextU32()) * (1.0 / 4294967296.0);
    }

private:
    static constexpr std::uint64_t kMultiplier = 6364136223846793005ULL;
    static constexpr std::uint64_t kStream = 0xda3e39cb94b95bdbULL;

    std::uint64_t state_ = 0u;
    std::uint64_t inc_ = 1u;
};

struct Vec3d {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

struct Quatd {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
    double w = 1.0;
};

[[nodiscard]] Vec3d ToVec3d(const Vector3& v) noexcept {
    return Vec3d{ static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z) };
}

[[nodiscard]] Vector3 ToVector3(const Vec3d& v) noexcept {
    return Vector3{ static_cast<float>(v.x), static_cast<float>(v.y), static_cast<float>(v.z) };
}

[[nodiscard]] Vec3d Add(const Vec3d& a, const Vec3d& b) noexcept {
    return Vec3d{ a.x + b.x, a.y + b.y, a.z + b.z };
}

[[nodiscard]] Vec3d Sub(const Vec3d& a, const Vec3d& b) noexcept {
    return Vec3d{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] Vec3d Scale(const Vec3d& a, double s) noexcept {
    return Vec3d{ a.x * s, a.y * s, a.z * s };
}

[[nodiscard]] double Dot(const Vec3d& a, const Vec3d& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] Vec3d Cross(const Vec3d& a, const Vec3d& b) noexcept {
    return Vec3d{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] double Length(const Vec3d& a) noexcept {
    return std::sqrt(Dot(a, a));
}

/// Unit vector along \p a. Callers guarantee a non-zero length.
[[nodiscard]] Vec3d Normalize(const Vec3d& a) noexcept {
    return Scale(a, 1.0 / Length(a));
}

/// Area of \p t in double. Zero for a degenerate or non-finite triangle.
[[nodiscard]] double TriangleArea(const spatial::Triangle& t) noexcept {
    const Vec3d v0 = ToVec3d(t.v0);
    const double area = 0.5 * Length(Cross(Sub(ToVec3d(t.v1), v0), Sub(ToVec3d(t.v2), v0)));
    return (std::isfinite(area) && area > 0.0) ? area : 0.0;
}

/// Per-triangle areas in triangle order. Degenerate triangles hold zero, so the
/// index still matches `mesh.triangles`.
[[nodiscard]] std::vector<double> TriangleAreas(const MeshData& mesh) {
    std::vector<double> areas;
    areas.reserve(mesh.triangles.size());
    for (const spatial::Triangle& t : mesh.triangles) {
        areas.push_back(TriangleArea(t));
    }
    return areas;
}

/// Splats given to one triangle: max(1, round(area * density)). Only called
/// for a positive area.
[[nodiscard]] std::size_t SplatsForArea(double area, double density) noexcept {
    const double expected = std::min(area * density, kMaxSplatsPerTriangle);
    const long long k = std::llround(expected);
    return (k > 1) ? static_cast<std::size_t>(k) : std::size_t{ 1 };
}

/// Total splat count for \p areas at \p density. Triangles with zero area are
/// skipped.
[[nodiscard]] std::size_t CountForDensity(const std::vector<double>& areas, double density) noexcept {
    std::size_t total = 0;
    for (const double a : areas) {
        if (a > 0.0) total += SplatsForArea(a, density);
    }
    return total;
}

/// Unit quaternion (x, y, z, w) of the rotation whose columns are c0, c1, c2,
/// by Shepperd's method. Branching on the largest diagonal term keeps the
/// division well conditioned for every orthonormal frame. The result is
/// canonicalised to w >= 0; q and -q are the same rotation.
[[nodiscard]] Quatd QuatFromColumns(const Vec3d& c0, const Vec3d& c1, const Vec3d& c2) noexcept {
    // Row-major m[row][col]; column j is the image of axis j.
    const double m00 = c0.x, m10 = c0.y, m20 = c0.z;
    const double m01 = c1.x, m11 = c1.y, m21 = c1.z;
    const double m02 = c2.x, m12 = c2.y, m22 = c2.z;

    Quatd q;
    const double trace = m00 + m11 + m22;
    if (trace > 0.0) {
        const double s = std::sqrt(trace + 1.0) * 2.0;
        q.w = 0.25 * s;
        q.x = (m21 - m12) / s;
        q.y = (m02 - m20) / s;
        q.z = (m10 - m01) / s;
    } else if (m00 > m11 && m00 > m22) {
        const double s = std::sqrt(1.0 + m00 - m11 - m22) * 2.0;
        q.w = (m21 - m12) / s;
        q.x = 0.25 * s;
        q.y = (m01 + m10) / s;
        q.z = (m02 + m20) / s;
    } else if (m11 > m22) {
        const double s = std::sqrt(1.0 + m11 - m00 - m22) * 2.0;
        q.w = (m02 - m20) / s;
        q.x = (m01 + m10) / s;
        q.y = 0.25 * s;
        q.z = (m12 + m21) / s;
    } else {
        const double s = std::sqrt(1.0 + m22 - m00 - m11) * 2.0;
        q.w = (m10 - m01) / s;
        q.x = (m02 + m20) / s;
        q.y = (m12 + m21) / s;
        q.z = 0.25 * s;
    }
    if (q.w < 0.0) {
        q.x = -q.x;
        q.y = -q.y;
        q.z = -q.z;
        q.w = -q.w;
    }
    return q;
}

/// FNV-1a 64 over the raw bytes of one array.
template <typename T>
void HashArray(std::uint64_t& h, const std::vector<T>& v) noexcept {
    const auto* bytes = reinterpret_cast<const unsigned char*>(v.data());
    const std::size_t count = v.size() * sizeof(T);
    for (std::size_t i = 0; i < count; ++i) {
        h ^= static_cast<std::uint64_t>(bytes[i]);
        h *= kFnvPrime;
    }
}

} // namespace

// ---------------------------------------------------------------------------
// SplatCloud
// ---------------------------------------------------------------------------

void SplatCloud::Resize(std::size_t n) {
    mean.resize(n);
    scale.resize(n);
    rotation.resize(n);
    opacity.resize(n);
    rgb.resize(n);
    cov3.resize(n * kSplatCovFloats);
}

// ---------------------------------------------------------------------------
// Density
// ---------------------------------------------------------------------------

double MeshSurfaceArea(const MeshData& mesh) noexcept {
    double total = 0.0;
    for (const spatial::Triangle& t : mesh.triangles) {
        total += TriangleArea(t);
    }
    return total;
}

float DensityForSplatCount(const MeshData& mesh, std::size_t targetCount) {
    const std::vector<double> areas = TriangleAreas(mesh);
    const double total = MeshSurfaceArea(mesh);
    if (targetCount == 0 || !(total > 0.0)) return 0.0f;

    // CountForDensity is non-decreasing in density, so bisect for the smallest
    // density that reaches the target. Start from the average-density guess and
    // double until the target is bracketed.
    double lo = 0.0;
    double hi = static_cast<double>(targetCount) / total;
    for (int i = 0; i < 200 && CountForDensity(areas, hi) < targetCount; ++i) {
        hi *= 2.0;
    }
    for (int i = 0; i < 100; ++i) {
        const double mid = 0.5 * (lo + hi);
        if (CountForDensity(areas, mid) < targetCount) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    return static_cast<float>(std::max(hi, kMinDensity));
}

// ---------------------------------------------------------------------------
// Builder
// ---------------------------------------------------------------------------

SplatCloud BuildSplatsFromMesh(const MeshData& mesh, const MeshSplatParams& p) {
    SplatCloud cloud;
    const double density = static_cast<double>(p.splatsPerUnitArea);
    if (!(density > 0.0) || !std::isfinite(density) || mesh.triangles.empty()) return cloud;

    // Pass 1: exact splat count, so the cloud is sized once.
    const std::vector<double> areas = TriangleAreas(mesh);
    const std::size_t total = CountForDensity(areas, density);
    if (total == 0) return cloud;
    cloud.Resize(total);

    const double sigmaN = static_cast<double>(p.normalSigmaFrac) *
                          static_cast<double>(mesh.BoundingRadius());
    const double tangentScale = static_cast<double>(p.tangentSigmaScale);
    const float opacity = std::clamp(p.opacity, 0.0f, 1.0f);
    const Vec3d light = Normalize(ToVec3d(kSplatLightDir));

    // Pass 2: samples in triangle order, one PCG stream across the whole mesh.
    Pcg32 rng(p.seed);
    std::size_t out = 0;
    for (std::size_t t = 0; t < mesh.triangles.size(); ++t) {
        const double area = areas[t];
        if (!(area > 0.0)) continue;

        const spatial::Triangle& tri = mesh.triangles[t];
        const Vec3d v0 = ToVec3d(tri.v0);
        const Vec3d v1 = ToVec3d(tri.v1);
        const Vec3d v2 = ToVec3d(tri.v2);
        const Vec3d e01 = Sub(v1, v0);
        const Vec3d e02 = Sub(v2, v0);
        const std::size_t k = SplatsForArea(area, density);
        const double sigmaT = tangentScale * std::sqrt(area / static_cast<double>(k));

        // Frame: tangent along the longest edge, normal = face normal,
        // bitangent = normal x tangent. Since t and n are orthonormal, (t, b, n)
        // is a right-handed rotation.
        const Vec3d e12 = Sub(v2, v1);
        const Vec3d e20 = Sub(v0, v2);
        Vec3d edge = e01;
        if (Dot(e12, e12) > Dot(edge, edge)) edge = e12;
        if (Dot(e20, e20) > Dot(edge, edge)) edge = e20;
        const Vec3d tangent = Normalize(edge);
        const Vec3d normal = Normalize(Cross(e01, e02));
        const Vec3d bitangent = Cross(normal, tangent);
        const Quatd q = QuatFromColumns(tangent, bitangent, normal);

        // Lambert shade of the face normal; abs() so winding does not matter.
        const double shade = 0.15 + 0.85 * std::fabs(Dot(normal, light));
        const Vector3 rgb{ static_cast<float>(kBaseR * shade),
                           static_cast<float>(kBaseG * shade),
                           static_cast<float>(kBaseB * shade) };
        const Quaternion rot{ static_cast<float>(q.x), static_cast<float>(q.y),
                              static_cast<float>(q.z), static_cast<float>(q.w) };
        const Vector3 sc{ static_cast<float>(sigmaT), static_cast<float>(sigmaT),
                          static_cast<float>(sigmaN) };

        for (std::size_t j = 0; j < k && out < total; ++j) {
            double r1 = rng.NextUnit();
            double r2 = rng.NextUnit();
            if (r1 + r2 > 1.0) {
                r1 = 1.0 - r1;
                r2 = 1.0 - r2;
            }
            const Vec3d point = Add(v0, Add(Scale(e01, r1), Scale(e02, r2)));

            cloud.mean[out] = ToVector3(point);
            cloud.scale[out] = sc;
            cloud.rotation[out] = rot;
            cloud.opacity[out] = opacity;
            cloud.rgb[out] = rgb;
            ++out;
        }
    }

    cloud.Resize(out); // out == total by construction; keeps the arrays consistent
    ComputeCovariances(cloud);
    return cloud;
}

// ---------------------------------------------------------------------------
// Covariance and bounds
// ---------------------------------------------------------------------------

void ComputeCovariances(SplatCloud& cloud) {
    const std::size_t n = cloud.Size();
    if (cloud.scale.size() != n || cloud.rotation.size() != n) {
        cloud.cov3.clear();
        cloud.bounds = BoundingBox{};
        return;
    }
    cloud.cov3.resize(n * kSplatCovFloats);

    for (std::size_t i = 0; i < n; ++i) {
        // Normalise in double so a float quaternion that drifted off unit length
        // still gives a rotation. A degenerate one falls back to identity.
        const Quaternion& qr = cloud.rotation[i];
        double x = qr.x;
        double y = qr.y;
        double z = qr.z;
        double w = qr.w;
        const double len = std::sqrt(x * x + y * y + z * z + w * w);
        if (std::isfinite(len) && len > 0.0) {
            x /= len;
            y /= len;
            z /= len;
            w /= len;
        } else {
            x = 0.0;
            y = 0.0;
            z = 0.0;
            w = 1.0;
        }

        // Rotation matrix of the unit quaternion, row-major.
        const double r[3][3] = {
            { 1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w) },
            { 2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w) },
            { 2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y) }
        };

        // Sigma = R diag(s^2) R^T.
        const Vector3& s = cloud.scale[i];
        const std::array<double, 3> s2 = {
            static_cast<double>(s.x) * static_cast<double>(s.x),
            static_cast<double>(s.y) * static_cast<double>(s.y),
            static_cast<double>(s.z) * static_cast<double>(s.z)
        };
        const auto sigma = [&r, &s2](std::size_t a, std::size_t b) {
            double acc = 0.0;
            for (std::size_t k = 0; k < 3; ++k) {
                acc += r[a][k] * r[b][k] * s2[k];
            }
            return acc;
        };

        float* c = &cloud.cov3[i * kSplatCovFloats];
        c[0] = static_cast<float>(sigma(0, 0)); // xx
        c[1] = static_cast<float>(sigma(0, 1)); // xy
        c[2] = static_cast<float>(sigma(0, 2)); // xz
        c[3] = static_cast<float>(sigma(1, 1)); // yy
        c[4] = static_cast<float>(sigma(1, 2)); // yz
        c[5] = static_cast<float>(sigma(2, 2)); // zz
    }

    ComputeSplatBounds(cloud);
}

void ComputeSplatBounds(SplatCloud& cloud) noexcept {
    cloud.bounds = BoundingBox{};
    const std::size_t n = cloud.Size();
    if (n == 0 || cloud.cov3.size() < n * kSplatCovFloats) return;

    cloud.bounds = SplatAabb(cloud, 0);
    for (std::size_t i = 1; i < n; ++i) {
        const BoundingBox box = SplatAabb(cloud, i);
        cloud.bounds.min.x = std::min(cloud.bounds.min.x, box.min.x);
        cloud.bounds.min.y = std::min(cloud.bounds.min.y, box.min.y);
        cloud.bounds.min.z = std::min(cloud.bounds.min.z, box.min.z);
        cloud.bounds.max.x = std::max(cloud.bounds.max.x, box.max.x);
        cloud.bounds.max.y = std::max(cloud.bounds.max.y, box.max.y);
        cloud.bounds.max.z = std::max(cloud.bounds.max.z, box.max.z);
    }
}

std::array<float, 9> SplatCovariance(const SplatCloud& cloud, std::size_t i) noexcept {
    const float* c = &cloud.cov3[i * kSplatCovFloats];
    return { c[0], c[1], c[2],
             c[1], c[3], c[4],
             c[2], c[4], c[5] };
}

BoundingBox SplatAabb(const SplatCloud& cloud, std::size_t i) noexcept {
    const float* c = &cloud.cov3[i * kSplatCovFloats];
    const float hx = kSplatSigmaExtent * std::sqrt(std::max(0.0f, c[0]));
    const float hy = kSplatSigmaExtent * std::sqrt(std::max(0.0f, c[3]));
    const float hz = kSplatSigmaExtent * std::sqrt(std::max(0.0f, c[5]));
    const Vector3& m = cloud.mean[i];
    return BoundingBox{ Vector3{ m.x - hx, m.y - hy, m.z - hz },
                        Vector3{ m.x + hx, m.y + hy, m.z + hz } };
}

float SplatViewZNear(const SplatCloud& cloud, std::size_t i,
                     Vector3 camPos, Vector3 viewDir) noexcept {
    const std::array<float, 9> S = SplatCovariance(cloud, i);
    const double vx = static_cast<double>(viewDir.x);
    const double vy = static_cast<double>(viewDir.y);
    const double vz = static_cast<double>(viewDir.z);

    // v^T Sigma v
    const double quad =
        vx * (static_cast<double>(S[0]) * vx + static_cast<double>(S[1]) * vy + static_cast<double>(S[2]) * vz) +
        vy * (static_cast<double>(S[3]) * vx + static_cast<double>(S[4]) * vy + static_cast<double>(S[5]) * vz) +
        vz * (static_cast<double>(S[6]) * vx + static_cast<double>(S[7]) * vy + static_cast<double>(S[8]) * vz);

    const Vector3& m = cloud.mean[i];
    const double along = (static_cast<double>(m.x) - static_cast<double>(camPos.x)) * vx +
                         (static_cast<double>(m.y) - static_cast<double>(camPos.y)) * vy +
                         (static_cast<double>(m.z) - static_cast<double>(camPos.z)) * vz;
    const double extent = static_cast<double>(kSplatSigmaExtent) * std::sqrt(std::max(0.0, quad));
    return static_cast<float>(along - extent);
}

// ---------------------------------------------------------------------------
// Hash
// ---------------------------------------------------------------------------

std::uint64_t HashSplatCloud(const SplatCloud& cloud) noexcept {
    std::uint64_t h = kFnvOffsetBasis;
    HashArray(h, cloud.mean);
    HashArray(h, cloud.scale);
    HashArray(h, cloud.rotation);
    HashArray(h, cloud.opacity);
    HashArray(h, cloud.rgb);
    HashArray(h, cloud.cov3);
    return h;
}

} // namespace nosp::render
