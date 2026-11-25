#pragma once
// Idea 186: a local copy of idea 34's BuildFaceWorkloads (playground/34_directional_scene_buckets/cpp/src/FaceWorkload.cpp,
// read only). The one change: the orbit's azimuth offset is a parameter. Idea 34's P_L and P_E sets are made by
// dsb::BuildFaceWorkloads itself (offset 0). The select set P_S is made here with a fixed non-zero offset, so it is
// not the build set with a tiny jitter (OrbitRig's seed only moves each point by 1e-3 of the spacing).
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/render/FrustumExtractor.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::x186 {

[[nodiscard]] inline bool BuildFaceWorkloadsOffset(const dsb::DsbScene& scene, const dsb::PoseSetConfig& cfg,
                                                   float azimuthOffsetDeg,
                                                   std::array<dsb::FaceWorkload, dsb::kFaceCount>& out,
                                                   std::string& err) {
    constexpr float kAspect = 1.0f;   // as idea 34's FaceWorkload.cpp
    err.clear();
    for (std::uint8_t f = 0; f < dsb::kFaceCount; ++f) {
        out[f] = dsb::FaceWorkload{};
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
    op.azimuthOffsetDeg = azimuthOffsetDeg;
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
            dsb::FaceWorkload& w = out[dsb::FaceOf(pose.position, centre)];
            grid.clear();
            camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, cfg.gridM, kAspect, grid, 0);
            if (grid.size() != std::size_t(cfg.gridM) * cfg.gridM) {
                err = "GenerateRayGrid produced an unexpected ray count";
                return false;
            }
            const float farDist = pose.radius + diag;
            const math::Frustum fr =
                dsb::MakeCullFrustum(pose.camera, std::uint32_t(pose.index), 0.5f * diag, farDist, cfg);
            w.poses.push_back(pose);
            w.rays.insert(w.rays.end(), grid.begin(), grid.end());
            w.frusta.push_back(fr);
            w.raysPerPose = cfg.gridM * cfg.gridM;
        }
    }
    for (std::uint8_t f = 0; f < dsb::kFaceCount; ++f) {
        if (out[f].poses.empty()) {
            err = "face " + std::to_string(f) + " received no poses";
            return false;
        }
    }
    return true;
}

} // namespace nosp::x186
