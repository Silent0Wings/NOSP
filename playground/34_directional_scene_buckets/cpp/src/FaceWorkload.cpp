#include "nosp/dsb/FaceWorkload.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/FrustumExtractor.hpp"

#include <cmath>

namespace nosp::dsb {

namespace {
// The labeler's constants (OrbitParams default fovy 45, aspect 1.0, frozen ray-grid near plane).
constexpr float kAspect = 1.0f;
} // namespace

std::uint8_t FaceOf(Vector3 cameraPos, Vector3 centre) noexcept {
    const float d[3] = {cameraPos.x - centre.x, cameraPos.y - centre.y, cameraPos.z - centre.z};
    int axis = 0;
    float best = std::fabs(d[0]);
    for (int a = 1; a < 3; ++a) {
        const float m = std::fabs(d[a]);
        if (m > best) { best = m; axis = a; }   // strict: ties keep the lower axis
    }
    return std::uint8_t(2 * axis + (d[axis] < 0.0f ? 1 : 0));
}

Vector3 FaceAxis(std::uint8_t face) noexcept {
    const float s = (face & 1u) ? -1.0f : 1.0f;
    switch (face >> 1) {
        case 0: return {s, 0.0f, 0.0f};
        case 1: return {0.0f, s, 0.0f};
        default: return {0.0f, 0.0f, s};
    }
}

math::Frustum MakeCullFrustum(const Camera3D& camera, std::uint32_t poseIndex, float sceneRadius,
                              float farDist, const PoseSetConfig& cfg) noexcept {
    constexpr float kGoldenAngle = 2.39996323f;
    const Vector3 forward = Vector3Normalize(Vector3Subtract(camera.target, camera.position));
    const Vector3 right = Vector3Normalize(Vector3CrossProduct(forward, camera.up));
    const Vector3 up = Vector3CrossProduct(right, forward);
    const float bearing = kGoldenAngle * float(poseIndex);
    const float pan = cfg.cullPanFrac * sceneRadius;

    Camera3D view = camera;
    view.fovy = camera.fovy * cfg.cullFovyScale;
    view.target = Vector3Add(camera.target, Vector3Add(Vector3Scale(right, pan * std::cos(bearing)),
                                                       Vector3Scale(up, pan * std::sin(bearing))));
    view.up = up;   // perpendicular to the unpanned view, so a pan toward a pole cannot make it degenerate
    return render::MakeFrustumFromCamera(view, kAspect, float(camera::ViewpointMetricProfiler::kRayGridNearPlane),
                                         farDist);
}

bool BuildFaceWorkloads(const DsbScene& scene, const PoseSetConfig& cfg,
                        std::array<FaceWorkload, kFaceCount>& out, std::string& err) {
    err.clear();
    for (std::uint8_t f = 0; f < kFaceCount; ++f) {
        out[f] = FaceWorkload{};
        out[f].face = f;
    }
    if (cfg.directions == 0 || cfg.gridM < 16 || cfg.gridM > 128) {
        err = "PoseSetConfig: directions must be >= 1 and gridM in [16,128]";
        return false;
    }
    const BoundingBox& b = scene.bounds;
    const Vector3 centre{(b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f};
    const float diag = Vector3Length(Vector3Subtract(b.max, b.min));

    camera::OrbitParams op;
    op.count = int(cfg.directions);
    op.relaxSteps = int(cfg.relaxSteps);
    op.relaxSeed = cfg.seed;
    const float autoR = camera::OrbitRig::AutoRadius(b, op.fovyDeg, op.fitMargin);

    std::vector<Ray> grid;
    grid.reserve(std::size_t(cfg.gridM) * cfg.gridM);
    for (const float scale : cfg.radiusScale) {
        op.radius = autoR * scale;
        const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(b, op);
        if (poses.empty()) {
            err = "OrbitRig::Generate returned no poses";
            return false;
        }
        for (const camera::OrbitPose& pose : poses) {
            FaceWorkload& w = out[FaceOf(pose.position, centre)];
            grid.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.gridM, kAspect, grid, 0);
            if (grid.size() != std::size_t(cfg.gridM) * cfg.gridM) {
                err = "GenerateRayGrid produced an unexpected ray count";
                return false;
            }
            const float farDist = pose.radius + diag;
            const math::Frustum fr = MakeCullFrustum(pose.camera, std::uint32_t(pose.index), 0.5f * diag, farDist, cfg);
            w.poses.push_back(pose);
            w.rays.insert(w.rays.end(), grid.begin(), grid.end());
            w.frusta.push_back(fr);
            w.raysPerPose = cfg.gridM * cfg.gridM;
        }
    }
    for (std::uint8_t f = 0; f < kFaceCount; ++f) {
        if (out[f].poses.empty()) {
            err = "face " + std::to_string(f) + " received no poses";
            return false;
        }
    }
    return true;
}

} // namespace nosp::dsb
