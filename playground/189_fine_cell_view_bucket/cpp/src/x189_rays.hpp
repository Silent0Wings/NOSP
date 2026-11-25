#pragma once
// Idea 189: view workloads with a jitter seed. The construction is idea 37's BuildViewWorkload
// (playground/37_per_instance_view_bucket/cpp/src/ViewWorkload.cpp), with the jitter seed as a parameter.
// Idea 37 passes jitter seed 0 everywhere, so seed 0 here must reproduce 37's rays exactly. The self-check tests that.
#include "nosp/Core.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/pivb/ViewWorkload.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace nosp::x189 {

inline constexpr float kSeededAspect = 1.0f;   // the labeler's constant, as in idea 37

/// Ray sets of one run. Seed 0 is idea 37's build set. A (build), B (select) and C (score) are the fresh sets.
struct SeedPlan {
    std::uint32_t build37 = 0;
    std::uint32_t build = 1;
    std::uint32_t select = 2;
    std::vector<std::uint32_t> score;
};

/// True when no two seeds of the plan are equal. Equal seeds are refused, never silently merged.
inline bool SeedsDisjoint(const SeedPlan& p, std::string& why) {
    if (p.score.empty()) {
        why = "no score seeds";
        return false;
    }
    std::vector<std::pair<std::uint32_t, std::string>> seeds{
        {p.build37, "build_37"}, {p.build, "build"}, {p.select, "select"}};
    for (std::size_t i = 0; i < p.score.size(); ++i) {
        seeds.push_back({p.score[i], "score[" + std::to_string(i) + "]"});
    }
    for (std::size_t i = 0; i < seeds.size(); ++i) {
        for (std::size_t j = i + 1; j < seeds.size(); ++j) {
            if (seeds[i].first == seeds[j].first) {
                why = "seed " + std::to_string(seeds[i].first) + " is used by " + seeds[i].second + " and " +
                      seeds[j].second;
                return false;
            }
        }
    }
    return true;
}

/// One pose per shell along `dir` at AutoRadius(bounds) * scale, gridM * gridM rays per pose, jittered by `jitterSeed`.
inline bool BuildSeededWorkload(const BoundingBox& bounds, Vector3 dir, std::uint32_t gridM,
                                const std::array<float, 3>& radiusScale, std::uint32_t jitterSeed,
                                dsb::FaceWorkload& out, std::string& err) {
    if (gridM < 16 || gridM > 128) {
        err = "BuildSeededWorkload: gridM must be in [16,128]";
        return false;
    }
    const camera::OrbitParams op;
    const float autoR = camera::OrbitRig::AutoRadius(bounds, op.fovyDeg, op.fitMargin);
    const float diag = Vector3Length(Vector3Subtract(bounds.max, bounds.min));
    const Vector3 centre = pivb::BoxCentre(bounds);
    const dsb::PoseSetConfig cull;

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
        pose.camera = pivb::MakeLookAtCamera(centre, dir, radius);
        pose.position = pose.camera.position;
        pose.target = pose.camera.target;
        pose.up = pose.camera.up;
        pose.radius = radius;
        grid.clear();
        camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, gridM, kSeededAspect, grid, jitterSeed);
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

/// Unit direction at angle theta (radians) from the unit normal n, at azimuth phi (radians) around n.
inline Vector3 OffsetDirection(Vector3 n, double thetaRad, double phiRad) {
    const Vector3 ref = std::fabs(n.x) < 0.9f ? Vector3{1.0f, 0.0f, 0.0f} : Vector3{0.0f, 1.0f, 0.0f};
    // e1 = normalize(n x ref); e2 = n x e1. Both are perpendicular to n.
    Vector3 e1{n.y * ref.z - n.z * ref.y, n.z * ref.x - n.x * ref.z, n.x * ref.y - n.y * ref.x};
    const float len = std::sqrt(e1.x * e1.x + e1.y * e1.y + e1.z * e1.z);
    e1 = Vector3{e1.x / len, e1.y / len, e1.z / len};
    const Vector3 e2{n.y * e1.z - n.z * e1.y, n.z * e1.x - n.x * e1.z, n.x * e1.y - n.y * e1.x};
    const double ct = std::cos(thetaRad);
    const double st = std::sin(thetaRad);
    const double cp = std::cos(phiRad);
    const double sp = std::sin(phiRad);
    return Vector3{
        static_cast<float>(ct * n.x + st * (cp * e1.x + sp * e2.x)),
        static_cast<float>(ct * n.y + st * (cp * e1.y + sp * e2.y)),
        static_cast<float>(ct * n.z + st * (cp * e1.z + sp * e2.z))};
}

} // namespace nosp::x189
