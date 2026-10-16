#include "nosp/spatial/MeshDescriptor.hpp"

#include "nosp/spatial/SymmetricEigen3.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <vector>

namespace nosp::spatial {
namespace {

constexpr double kPi = 3.14159265358979323846;

/// Floor on the per-axis extent, mirroring np.maximum(hi - lo, 1e-6) in the Python reference.
constexpr double kMinExtent = 1e-6;

/// Triangles whose projected area is below this are skipped in the silhouette raster.
constexpr double kMinProjectedArea = 1e-12;

/// Below this half-diagonal the AABB is treated as degenerate and the silhouette is zero.
constexpr double kDegenerateHalfDiag = 1e-12;

struct Vec3d {
    double x;
    double y;
    double z;
};

struct Vec2d {
    double x;
    double y;
};

[[nodiscard]] Vec3d ToD(const Vector3& v) noexcept {
    return { static_cast<double>(v.x), static_cast<double>(v.y), static_cast<double>(v.z) };
}

[[nodiscard]] Vec3d Sub(const Vec3d& a, const Vec3d& b) noexcept {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] Vec3d Scale(const Vec3d& a, double s) noexcept {
    return { a.x * s, a.y * s, a.z * s };
}

[[nodiscard]] double Dot(const Vec3d& a, const Vec3d& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] Vec3d Cross(const Vec3d& a, const Vec3d& b) noexcept {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] Vec3d Normalize(const Vec3d& a) noexcept {
    const double len = std::sqrt(Dot(a, a));
    return Scale(a, 1.0 / len);
}

/// Fibonacci-sphere direction i in double precision (unit length by construction).
[[nodiscard]] Vec3d DirectionD(std::size_t i) noexcept {
    const double n = static_cast<double>(kSilhouetteBins);
    const double fi = static_cast<double>(i);
    const double y = 1.0 - (fi + 0.5) * 2.0 / n;
    const double rr = std::sqrt(std::max(0.0, 1.0 - y * y));
    const double phi = fi * kPi * (3.0 - std::sqrt(5.0));
    return { std::cos(phi) * rr, y, std::sin(phi) * rr };
}

/// Inclusive point-in-triangle test for a 2D triangle with signed doubled area \p orient.
[[nodiscard]] bool InsideTriangle2(double px, double py, const Vec2d& a, const Vec2d& b,
                                   const Vec2d& c, double orient) noexcept {
    const double e0 = (b.x - a.x) * (py - a.y) - (b.y - a.y) * (px - a.x);
    const double e1 = (c.x - b.x) * (py - b.y) - (c.y - b.y) * (px - b.x);
    const double e2 = (a.x - c.x) * (py - c.y) - (a.y - c.y) * (px - c.x);
    return orient > 0.0 ? (e0 >= 0.0 && e1 >= 0.0 && e2 >= 0.0)
                        : (e0 <= 0.0 && e1 <= 0.0 && e2 <= 0.0);
}

/// Inclusive range of grid cell indices whose centres may lie in [minCoord, maxCoord].
/// Padded by one cell on each side so rounding never drops a cell; the exact
/// per-cell test decides coverage, so the padding cannot change the result.
struct CellRange {
    std::int64_t first;
    std::int64_t last;
};

[[nodiscard]] CellRange CellIndexRange(double minCoord, double maxCoord, std::uint32_t grid) noexcept {
    const double g = static_cast<double>(grid);
    const double perUnit = 0.5 * g; // cell index per unit of [-1, 1] coordinate
    const double top = g - 1.0;
    const double lo = std::clamp(std::floor((minCoord + 1.0) * perUnit - 0.5) - 1.0, 0.0, top);
    const double hi = std::clamp(std::ceil((maxCoord + 1.0) * perUnit - 0.5) + 1.0, 0.0, top);
    return { static_cast<std::int64_t>(lo), static_cast<std::int64_t>(hi) };
}

} // namespace

std::array<float, kGeometryDescriptorDim> ComputeGeometryDescriptor(std::span<const Vector3> positions,
                                                                    std::size_t triangleCount) {
    std::array<float, kGeometryDescriptorDim> out{};
    if (positions.empty()) {
        return out;
    }

    // Extents: per-axis min/max of the float positions, then floored in double.
    Vector3 lo = positions.front();
    Vector3 hi = positions.front();
    for (const Vector3& p : positions) {
        lo.x = std::min(lo.x, p.x);
        lo.y = std::min(lo.y, p.y);
        lo.z = std::min(lo.z, p.z);
        hi.x = std::max(hi.x, p.x);
        hi.y = std::max(hi.y, p.y);
        hi.z = std::max(hi.z, p.z);
    }
    const double dx = std::max(static_cast<double>(hi.x) - static_cast<double>(lo.x), kMinExtent);
    const double dy = std::max(static_cast<double>(hi.y) - static_cast<double>(lo.y), kMinExtent);
    const double dz = std::max(static_cast<double>(hi.z) - static_cast<double>(lo.z), kMinExtent);

    const double aspectY = dy / dx;
    const double aspectZ = dz / dx;

    // Compactness: AABB volume over bounding-sphere volume, clamped to [0, 1].
    const double aabbVol = dx * dy * dz;
    const double radius = 0.5 * std::sqrt(dx * dx + dy * dy + dz * dz);
    const double sphereVol = (4.0 / 3.0) * kPi * radius * radius * radius;
    const double compactness = std::clamp(aabbVol / std::max(sphereVol, 1e-9), 0.0, 1.0);

    // Population covariance of the vertex cloud, eigenvalues normalised by their sum.
    const double n = static_cast<double>(positions.size());
    Vec3d mean{ 0.0, 0.0, 0.0 };
    for (const Vector3& p : positions) {
        const Vec3d d = ToD(p);
        mean.x += d.x;
        mean.y += d.y;
        mean.z += d.z;
    }
    mean = Scale(mean, 1.0 / n);

    double cov[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    for (const Vector3& p : positions) {
        const Vec3d c = Sub(ToD(p), mean);
        const double v[3] = { c.x, c.y, c.z };
        for (std::size_t r = 0; r < 3; ++r) {
            for (std::size_t k = 0; k < 3; ++k) {
                cov[r][k] += v[r] * v[k];
            }
        }
    }
    for (std::size_t r = 0; r < 3; ++r) {
        for (std::size_t k = 0; k < 3; ++k) {
            cov[r][k] /= n;
        }
    }

    double eval[3] = { 0.0, 0.0, 0.0 };
    double evec[3][3] = { { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 }, { 0.0, 0.0, 0.0 } };
    detail::SymmetricEigen3(cov, eval, evec); // descending order

    double ev[3] = { std::max(eval[0], 0.0), std::max(eval[1], 0.0), std::max(eval[2], 0.0) };
    const double evSum = ev[0] + ev[1] + ev[2] + 1e-9;
    const double lambda1 = ev[0] / evSum;
    const double lambda2 = ev[1] / evSum;
    const double lambda3 = ev[2] / evSum;

    // Triangle-count terms; a zero count is treated as one triangle, as in the reference.
    const double tri = static_cast<double>(std::max<std::size_t>(triangleCount, 1));
    const double logTriangles = std::log10(tri + 1.0) / 5.0;

    const double areaAabb = 2.0 * (dx * dy + dy * dz + dz * dx);
    const double density = tri / std::max(areaAabb, 1e-6);
    const double densityFactor = std::log10(density + 1.0) / 4.0;

    out[0] = static_cast<float>(aspectY);
    out[1] = static_cast<float>(aspectZ);
    out[2] = static_cast<float>(compactness);
    out[3] = static_cast<float>(lambda1);
    out[4] = static_cast<float>(lambda2);
    out[5] = static_cast<float>(lambda3);
    out[6] = static_cast<float>(logTriangles);
    out[7] = static_cast<float>(densityFactor);
    return out;
}

std::array<float, kSilhouetteBins> ComputeSilhouetteSignature(std::span<const Triangle> tris) {
    std::array<float, kSilhouetteBins> out{};
    if (tris.empty()) {
        return out;
    }

    // AABB over every triangle vertex (min/max are order-independent).
    Vector3 lo = tris.front().v0;
    Vector3 hi = lo;
    const auto expand = [&lo, &hi](const Vector3& p) {
        lo.x = std::min(lo.x, p.x);
        lo.y = std::min(lo.y, p.y);
        lo.z = std::min(lo.z, p.z);
        hi.x = std::max(hi.x, p.x);
        hi.y = std::max(hi.y, p.y);
        hi.z = std::max(hi.z, p.z);
    };
    for (const Triangle& t : tris) {
        expand(t.v0);
        expand(t.v1);
        expand(t.v2);
    }

    const Vec3d loD = ToD(lo);
    const Vec3d hiD = ToD(hi);
    const Vec3d centre{ 0.5 * (loD.x + hiD.x), 0.5 * (loD.y + hiD.y), 0.5 * (loD.z + hiD.z) };
    const Vec3d extent = Sub(hiD, loD);
    const double halfDiag = 0.5 * std::sqrt(Dot(extent, extent));
    if (!(halfDiag > kDegenerateHalfDiag)) {
        return out;
    }
    const double s = 1.0 / halfDiag;

    // Normalised vertices q = (v - c) * s, which fit in the unit ball.
    std::vector<std::array<Vec3d, 3>> normalised;
    normalised.reserve(tris.size());
    for (const Triangle& t : tris) {
        normalised.push_back({ Scale(Sub(ToD(t.v0), centre), s),
                               Scale(Sub(ToD(t.v1), centre), s),
                               Scale(Sub(ToD(t.v2), centre), s) });
    }

    const std::uint32_t grid = kSilhouetteGrid;
    const std::size_t gridSize = static_cast<std::size_t>(grid);
    const double cellSize = 2.0 / static_cast<double>(grid);
    const double cellCount = static_cast<double>(gridSize * gridSize);
    std::vector<std::uint8_t> covered(gridSize * gridSize, 0);

    std::array<double, kSilhouetteBins> fractions{};
    for (std::size_t dirIndex = 0; dirIndex < kSilhouetteBins; ++dirIndex) {
        const Vec3d d = DirectionD(dirIndex);
        const Vec3d helper = (std::abs(d.y) < 0.9) ? Vec3d{ 0.0, 1.0, 0.0 } : Vec3d{ 1.0, 0.0, 0.0 };
        const Vec3d u = Normalize(Cross(helper, d));
        const Vec3d w = Cross(d, u);

        std::fill(covered.begin(), covered.end(), static_cast<std::uint8_t>(0));
        std::size_t coveredCount = 0;

        for (const auto& tri : normalised) {
            const Vec2d a{ Dot(tri[0], u), Dot(tri[0], w) };
            const Vec2d b{ Dot(tri[1], u), Dot(tri[1], w) };
            const Vec2d c{ Dot(tri[2], u), Dot(tri[2], w) };

            const double orient = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
            if (0.5 * std::abs(orient) < kMinProjectedArea) {
                continue;
            }

            const double minX = std::min({ a.x, b.x, c.x });
            const double maxX = std::max({ a.x, b.x, c.x });
            const double minY = std::min({ a.y, b.y, c.y });
            const double maxY = std::max({ a.y, b.y, c.y });
            const CellRange rx = CellIndexRange(minX, maxX, grid);
            const CellRange ry = CellIndexRange(minY, maxY, grid);

            for (std::int64_t j = ry.first; j <= ry.last; ++j) {
                const double py = -1.0 + (static_cast<double>(j) + 0.5) * cellSize;
                for (std::int64_t i = rx.first; i <= rx.last; ++i) {
                    const double px = -1.0 + (static_cast<double>(i) + 0.5) * cellSize;
                    if (!InsideTriangle2(px, py, a, b, c, orient)) {
                        continue;
                    }
                    const std::size_t cell = static_cast<std::size_t>(j) * gridSize + static_cast<std::size_t>(i);
                    if (covered[cell] == 0) {
                        covered[cell] = 1;
                        ++coveredCount;
                    }
                }
            }
        }

        fractions[dirIndex] = static_cast<double>(coveredCount) / cellCount;
    }

    std::sort(fractions.begin(), fractions.end(), std::greater<double>{});
    for (std::size_t k = 0; k < kSilhouetteBins; ++k) {
        out[k] = static_cast<float>(fractions[k]);
    }
    return out;
}

MeshDescriptor ComputeMeshDescriptor(std::span<const Vector3> positions, std::span<const Triangle> tris) {
    MeshDescriptor result{};
    const auto geometry = ComputeGeometryDescriptor(positions, tris.size());
    const auto silhouette = ComputeSilhouetteSignature(tris);
    std::copy(geometry.begin(), geometry.end(), result.g.data());
    std::copy(silhouette.begin(), silhouette.end(), result.g.data() + kGeometryDescriptorDim);
    return result;
}

std::array<Vector3, kSilhouetteBins> SilhouetteDirections() noexcept {
    std::array<Vector3, kSilhouetteBins> out{};
    for (std::size_t i = 0; i < kSilhouetteBins; ++i) {
        const Vec3d d = DirectionD(i);
        out[i] = { static_cast<float>(d.x), static_cast<float>(d.y), static_cast<float>(d.z) };
    }
    return out;
}

} // namespace nosp::spatial
