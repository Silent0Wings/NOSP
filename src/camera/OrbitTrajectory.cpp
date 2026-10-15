#include "nosp/camera/OrbitTrajectory.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::camera {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kDegToRad = kPi / 180.0;
constexpr double kRadToDeg = 180.0 / kPi;

Vector3 Centre(const BoundingBox& b) {
    return Vector3{ 0.5f * (b.min.x + b.max.x), 0.5f * (b.min.y + b.max.y),
                    0.5f * (b.min.z + b.max.z) };
}

/// One pose from (azimuth, elevation) in radians, with OrbitRig's conventions.
OrbitPose MakePose(int index, const Vector3& centre, float radius, double az, double el,
                   float fovyDeg, bool yUp) {
    const Vector3 offset =
        OrbitRig::SphericalToCartesian(radius, static_cast<float>(az), static_cast<float>(el), yUp);
    OrbitPose pose{};
    pose.index = index;
    pose.position = Vector3{ centre.x + offset.x, centre.y + offset.y, centre.z + offset.z };
    pose.target = centre;
    pose.up = OrbitRig::PoleSafeUp(offset, yUp);
    double azDeg = std::fmod(az * kRadToDeg, 360.0);
    if (azDeg < 0.0) azDeg += 360.0;
    pose.azimuthDeg = static_cast<float>(azDeg);
    pose.elevationDeg = static_cast<float>(el * kRadToDeg);
    pose.radius = radius;
    Camera3D cam{};
    cam.position = pose.position;
    cam.target = centre;
    cam.up = pose.up;
    cam.fovy = fovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    pose.camera = cam;
    return pose;
}

float ResolveRadius(const BoundingBox& bounds, float radius, float fovyDeg, float margin) {
    return (radius > 0.0f) ? radius : OrbitRig::AutoRadius(bounds, fovyDeg, margin);
}

} // namespace

std::vector<OrbitPose> OrbitTrajectory::GreatCircle(const BoundingBox& bounds,
                                                    const GreatCircleParams& p) {
    std::vector<OrbitPose> poses;
    if (p.count < 1) return poses;
    poses.reserve(static_cast<std::size_t>(p.count));
    const Vector3 centre = Centre(bounds);
    const float radius = ResolveRadius(bounds, p.radius, p.fovyDeg, p.fitMargin);
    const double incl = std::clamp(static_cast<double>(p.inclinationDeg), 0.0, 90.0) * kDegToRad;
    const double sinI = std::sin(incl);
    const double cosI = std::cos(incl);
    for (int k = 0; k < p.count; ++k) {
        const double theta = static_cast<double>(p.phaseDeg) * kDegToRad +
                             2.0 * kPi * static_cast<double>(k) / static_cast<double>(p.count);
        // Unit direction in the (x, up, z) frame of SphericalToCartesian: the
        // equator (cos t, 0, sin t) rotated by `incl` about +X.
        const double dx = std::cos(theta);
        const double dy = std::sin(theta) * sinI;
        const double dz = std::sin(theta) * cosI;
        const double el = std::asin(std::clamp(dy, -1.0, 1.0));
        const double az = std::atan2(dz, dx);
        poses.push_back(MakePose(k, centre, radius, az, el, p.fovyDeg, p.yUp));
    }
    return poses;
}

std::vector<OrbitPose> OrbitTrajectory::Helix(const BoundingBox& bounds, const HelixParams& p) {
    std::vector<OrbitPose> poses;
    if (p.count < 1) return poses;
    poses.reserve(static_cast<std::size_t>(p.count));
    const Vector3 centre = Centre(bounds);
    const float radius = ResolveRadius(bounds, p.radius, p.fovyDeg, p.fitMargin);
    const double band = std::clamp(static_cast<double>(p.bandDeg), 0.0, 89.9) * kDegToRad;
    for (int k = 0; k < p.count; ++k) {
        const double s = (p.count == 1) ? 0.5
                                        : static_cast<double>(k) / static_cast<double>(p.count - 1);
        const double el = -band + 2.0 * band * s;
        const double az = static_cast<double>(p.phaseDeg) * kDegToRad +
                          2.0 * kPi * static_cast<double>(p.turns) * s;
        poses.push_back(MakePose(k, centre, radius, az, el, p.fovyDeg, p.yUp));
    }
    return poses;
}

} // namespace nosp::camera
