#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include <cmath>
#include <random>

namespace nosp::camera {

namespace {

/// Surface area of a BoundingBox: 2 * (dx*dy + dy*dz + dz*dx)
double BoxSurfaceArea(const BoundingBox& box) {
    const double dx = std::max(0.0, double(box.max.x) - double(box.min.x));
    const double dy = std::max(0.0, double(box.max.y) - double(box.min.y));
    const double dz = std::max(0.0, double(box.max.z) - double(box.min.z));
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

/// Simple deterministic pseudo-random sub-pixel jitter generator in [-0.5, 0.5]
std::pair<float, float> GetPixelJitter(std::uint32_t i, std::uint32_t j, std::uint32_t seed) {
    if (seed == 0) return { 0.0f, 0.0f };
    // Hash (i, j, seed) into 32-bit integer
    std::uint32_t h = seed ^ (i * 0x45d9f3b) ^ (j * 0x119de1f3);
    h = ((h >> 16) ^ h) * 0x45d9f3b;
    h = ((h >> 16) ^ h) * 0x45d9f3b;
    h = (h >> 16) ^ h;

    std::uint32_t h2 = h ^ 0x9e3779b9;
    h2 = ((h2 >> 16) ^ h2) * 0x45d9f3b;
    h2 = (h2 >> 16) ^ h2;

    const float jx = (float(h % 10000u) / 10000.0f) - 0.5f;
    const float jy = (float(h2 % 10000u) / 10000.0f) - 0.5f;
    return { jx, jy };
}

} // namespace

void ViewpointMetricProfiler::GenerateRayGrid(const Camera3D& camera,
                                             std::uint32_t gridResolution,
                                             float aspectRatio,
                                             std::vector<Ray>& outRays,
                                             std::uint32_t jitterSeed) {
    const std::uint32_t M = (gridResolution >= 1) ? gridResolution : 1;
    const std::size_t totalRays = static_cast<std::size_t>(M) * M;
    outRays.resize(totalRays);

    // Build View Matrix (LookAt)
    const Matrix matView = MatrixLookAt(camera.position, camera.target, camera.up);

    // Build Projection Matrix (Perspective or Orthographic)
    const double fovyRad = double(camera.fovy) * DEG2RAD;
    const float aspect = (aspectRatio > 0.0f) ? aspectRatio : 1.0f;
    Matrix matProj;
    if (camera.projection == CAMERA_ORTHOGRAPHIC) {
        const double top = double(camera.fovy) * 0.5;
        const double right = top * double(aspect);
        matProj = MatrixOrtho(-right, right, -top, top, 0.01, 1000.0);
    } else {
        matProj = MatrixPerspective(fovyRad, double(aspect), 0.01, 1000.0);
    }

    // Combine & Invert: M_inv = (P * V)^-1
    const Matrix matVP = MatrixMultiply(matView, matProj);
    const Matrix invVP = MatrixInvert(matVP);

    std::size_t idx = 0;
    for (std::uint32_t j = 0; j < M; ++j) {
        for (std::uint32_t i = 0; i < M; ++i) {
            const auto [jx, jy] = GetPixelJitter(i, j, jitterSeed);
            const float u = ((float(i) + 0.5f + jx) / float(M)) * 2.0f - 1.0f;
            const float v = 1.0f - ((float(j) + 0.5f + jy) / float(M)) * 2.0f;

            const Vector3 pNearClip = { u, v, -1.0f };
            const Vector3 pFarClip  = { u, v,  1.0f };

            const Vector3 pNearWorld = Vector3Transform(pNearClip, invVP);
            const Vector3 pFarWorld  = Vector3Transform(pFarClip, invVP);

            Vector3 rayDir = Vector3Normalize(Vector3Subtract(pFarWorld, pNearWorld));
            // Degenerate direction guard
            if (Vector3LengthSqr(rayDir) <= 0.0f) {
                rayDir = { 0.0f, 0.0f, 1.0f };
            }

            outRays[idx++] = Ray{ pNearWorld, rayDir };
        }
    }
}

ViewpointMetrics ViewpointMetricProfiler::ProfileViewpoint(
    const nosp::spatial::FlatBVH& bvh,
    std::span<const nosp::spatial::Triangle> tris,
    std::span<const Ray> rays,
    const ViewpointProfilerConfig& config) {

    ViewpointMetrics metrics{};
    if (rays.empty() || bvh.nodes.empty()) return metrics;

    std::vector<nosp::spatial::RayHit> hits(rays.size());
    nosp::spatial::TraversalStats stats = nosp::spatial::TraceRaySet(bvh, tris, rays, hits);

    metrics.boxTests = stats.boxTests;
    metrics.triTests = stats.triTests;
    metrics.maxDepth = stats.maxDepth;
    metrics.primaryCost = double(config.ct) * double(stats.boxTests) + double(config.ci) * double(stats.triTests);

    std::uint32_t hitCount = 0;
    for (const auto& hit : hits) {
        if (hit.t >= 0.0f) {
            ++hitCount;
        }
    }
    metrics.hitCount = hitCount;
    metrics.hitCoverage = float(hitCount) / float(rays.size());

    // Auxiliary root child metrics
    if (bvh.nodes.size() >= 3 && bvh.nodes[0].count == 0) {
        const auto& root = bvh.nodes[0];
        const auto& leftChild = bvh.nodes[1];
        const auto& rightChild = bvh.nodes[2];

        const double saRoot = BoxSurfaceArea(root.box);
        const double saL = BoxSurfaceArea(leftChild.box);
        const double saR = BoxSurfaceArea(rightChild.box);
        metrics.childAreaRatio = (saRoot > 0.0) ? float((saL + saR) / saRoot) : 0.0f;

        std::uint32_t overlapRays = 0;
        for (const auto& ray : rays) {
            const Vector3 invDir = { 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
            const float tL = nosp::spatial::detail::SlabTestInv(leftChild.box, ray, invDir, 1e30f);
            const float tR = nosp::spatial::detail::SlabTestInv(rightChild.box, ray, invDir, 1e30f);
            if (tL >= 0.0f && tR >= 0.0f) {
                ++overlapRays;
            }
        }
        metrics.childOverlapRays = overlapRays;
    }

    return metrics;
}

} // namespace nosp::camera
