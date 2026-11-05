// Per-Instance View Bucket (idea 37), Stage 2 Item 1: view workloads, composed from idea 34's and the engine's pieces
// the way playground/34_directional_scene_buckets/cpp/src/FaceWorkload.cpp uses them.
#include "nosp/pivb/ViewWorkload.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include <cstddef>

namespace nosp::pivb {

namespace {
constexpr float kAspect = 1.0f;    // the labeler's constant
} // namespace

Vector3 BoxCentre(const BoundingBox& b) noexcept {
    return {(b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f};
}

Camera3D MakeLookAtCamera(Vector3 centre, Vector3 dir, float radius) noexcept {
    const camera::OrbitParams defaults;
    Camera3D c{};
    c.position = Vector3Add(centre, Vector3Scale(dir, radius));
    c.target = centre;
    c.up = camera::OrbitRig::PoleSafeUp(dir, defaults.yUp);
    c.fovy = defaults.fovyDeg;
    c.projection = defaults.projection;
    return c;
}

bool BuildViewWorkload(const BoundingBox& bounds, Vector3 dir, std::uint32_t gridM,
                       const std::array<float, 3>& radiusScale, dsb::FaceWorkload& out, std::string& err) {
    if (gridM < 16 || gridM > 128) {
        err = "BuildViewWorkload: gridM must be in [16,128]";
        return false;
    }
    const camera::OrbitParams op;
    const float autoR = camera::OrbitRig::AutoRadius(bounds, op.fovyDeg, op.fitMargin);
    const float diag = Vector3Length(Vector3Subtract(bounds.max, bounds.min));
    const Vector3 centre = BoxCentre(bounds);
    const dsb::PoseSetConfig cull;   // only its culling-view fields are read

    out = dsb::FaceWorkload{};
    out.raysPerPose = gridM * gridM;
    out.poses.reserve(radiusScale.size());
    out.frusta.reserve(radiusScale.size());
    out.rays.reserve(radiusScale.size() * std::size_t(out.raysPerPose));
    std::vector<Ray> grid;
    grid.reserve(out.raysPerPose);
    std::uint32_t index = 0;
    for (const float scale : radiusScale) {
        const float radius = autoR * scale;
        camera::OrbitPose pose{};
        pose.index = static_cast<int>(index);
        pose.camera = MakeLookAtCamera(centre, dir, radius);
        pose.position = pose.camera.position;
        pose.target = pose.camera.target;
        pose.up = pose.camera.up;
        pose.radius = radius;
        grid.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, gridM, kAspect, grid, 0);
        if (grid.size() != out.raysPerPose) {
            err = "GenerateRayGrid produced an unexpected ray count";
            return false;
        }
        out.rays.insert(out.rays.end(), grid.begin(), grid.end());
        out.frusta.push_back(dsb::MakeCullFrustum(pose.camera, index, 0.5f * diag, radius + diag, cull));
        out.poses.push_back(pose);
        ++index;
    }
    return true;
}

bool MakeOrbitDirections(const BoundingBox& bounds, std::uint32_t count, std::uint32_t relaxSteps, std::uint64_t seed,
                         std::vector<Vector3>& out, std::string& err) {
    camera::OrbitParams op;
    op.count = static_cast<int>(count);
    op.relaxSteps = static_cast<int>(relaxSteps);
    op.relaxSeed = seed;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(bounds, op);
    if (poses.size() != count) {
        err = "OrbitRig::Generate returned an unexpected pose count";
        return false;
    }
    out.clear();
    out.reserve(poses.size());
    for (const camera::OrbitPose& p : poses) {
        out.push_back(Vector3Normalize(Vector3Subtract(p.position, p.target)));
    }
    return true;
}

} // namespace nosp::pivb
