#include "nosp/camera/OrbitRig.hpp"

#include <cmath>
#include <cstdio>

namespace nosp::camera {

namespace {

constexpr double kPi = 3.14159265358979323846;
// Golden angle = pi * (3 - sqrt(5)) ~ 2.399963 rad (precomputed: std::sqrt is not constexpr in C++20).
constexpr double kGoldenAngle = 2.39996322972865332547;
constexpr double kRadToDeg = 180.0 / kPi;
constexpr double kDegToRad = kPi / 180.0;

/// Near-pole threshold on |dot(dir, worldUp)|: beyond this the view direction
/// is effectively parallel to the world up axis and look-at would flip.
constexpr double kPoleThreshold = 0.9995;

/// World up, with an alternate up used when the view direction is near-parallel
/// to it (avoids the classic look-at gimbal flip at the poles).
inline Vector3 SafeUp(Vector3 offset, bool yUp) {
    const Vector3 worldUp = yUp ? Vector3{ 0.0f, 1.0f, 0.0f } : Vector3{ 0.0f, 0.0f, 1.0f };
    const Vector3 altUp   = yUp ? Vector3{ 0.0f, 0.0f, -1.0f } : Vector3{ 0.0f, 1.0f, 0.0f };

    const double len = std::sqrt(double(offset.x) * offset.x + double(offset.y) * offset.y +
                                 double(offset.z) * offset.z);
    if (len <= 0.0) return worldUp;

    const double d = (double(offset.x) * worldUp.x + double(offset.y) * worldUp.y +
                      double(offset.z) * worldUp.z) / len;
    return std::abs(d) > kPoleThreshold ? altUp : worldUp;
}

} // namespace

Vector3 OrbitRig::SphericalToCartesian(float radius, float azRad, float elRad, bool yUp) {
    // Computed in double, cast once at the end (spec: avoid float drift at large N).
    const double r = radius;
    const double az = azRad;
    const double el = elRad;

    const double x = r * std::cos(el) * std::cos(az);
    const double y = r * std::sin(el);
    const double z = r * std::cos(el) * std::sin(az);

    const Vector3 v = {
        float(x),
        float(yUp ? y : z), // Z-up swaps the Y and Z axes
        float(yUp ? z : y)
    };
    return v;
}

float OrbitRig::AutoRadius(const BoundingBox& b, float fovyDeg, float margin) {
    const double dx = double(b.max.x) - b.min.x;
    const double dy = double(b.max.y) - b.min.y;
    const double dz = double(b.max.z) - b.min.z;
    const double halfDiag = 0.5 * std::sqrt(dx * dx + dy * dy + dz * dz);

    if (halfDiag <= 0.0 || fovyDeg <= 0.0f || fovyDeg >= 180.0f) {
        // Degenerate bounds or unusable FOV: fall back to a radius of 1 and warn.
        std::fprintf(stderr, "[OrbitRig] AutoRadius: degenerate bounds or invalid fovy; using radius 1\n");
        return 1.0f;
    }

    const double halfFovRad = double(fovyDeg) * kDegToRad * 0.5;
    const double r = double(margin) * halfDiag / std::sin(halfFovRad);
    return float(r);
}

std::vector<OrbitPose> OrbitRig::Generate(const BoundingBox& bounds, const OrbitParams& p) {
    // --- Validation: log and return empty on invalid input (spec section 5.2) ---
    if (p.count < 1) {
        std::fprintf(stderr, "[OrbitRig] Generate: count must be >= 1 (got %d)\n", p.count);
        return {};
    }
    if (!(p.fovyDeg > 1.0f && p.fovyDeg < 179.0f)) {
        std::fprintf(stderr, "[OrbitRig] Generate: fovy must be in (1, 179) (got %g)\n",
                     double(p.fovyDeg));
        return {};
    }
    if (!(p.elevMinDeg < p.elevMaxDeg)) {
        std::fprintf(stderr, "[OrbitRig] Generate: elevMin (%g) must be < elevMax (%g)\n",
                     double(p.elevMinDeg), double(p.elevMaxDeg));
        return {};
    }

    const Vector3 center = {
        (bounds.min.x + bounds.max.x) * 0.5f,
        (bounds.min.y + bounds.max.y) * 0.5f,
        (bounds.min.z + bounds.max.z) * 0.5f
    };

    const float R = (p.radius > 0.0f) ? p.radius : AutoRadius(bounds, p.fovyDeg, p.fitMargin);

    // Equal-area band: sample sin(elevation) linearly so points do not cluster
    // at the poles when the elevation range is clamped.
    const double sinMin = std::sin(double(p.elevMinDeg) * kDegToRad);
    const double sinMax = std::sin(double(p.elevMaxDeg) * kDegToRad);
    const double azOffset = double(p.azimuthOffsetDeg) * kDegToRad;
    const double twoPi = 2.0 * kPi;

    std::vector<OrbitPose> poses;
    poses.reserve(size_t(p.count));

    for (int i = 0; i < p.count; ++i) {
        const double t = (double(i) + 0.5) / double(p.count);
        const double s = sinMin + (sinMax - sinMin) * t; // lerp in sin(elevation) space
        const double el = std::asin(s);
        double az = std::fmod(kGoldenAngle * double(i) + azOffset, twoPi);
        if (az < 0.0) az += twoPi;

        const Vector3 offset = SphericalToCartesian(R, float(az), float(el), p.yUp);
        const Vector3 pos = { center.x + offset.x, center.y + offset.y, center.z + offset.z };
        const Vector3 up = SafeUp(offset, p.yUp);

        OrbitPose pose;
        pose.index = i;
        pose.position = pos;
        pose.target = center;
        pose.up = up;
        pose.azimuthDeg = float(az * kRadToDeg);
        pose.elevationDeg = float(el * kRadToDeg);
        pose.radius = R;

        Camera3D cam{};
        cam.position = pos;
        cam.target = center;
        cam.up = up;
        cam.fovy = p.fovyDeg;
        cam.projection = p.projection;
        pose.camera = cam;

        poses.push_back(pose);
    }

    return poses;
}

} // namespace nosp::camera
