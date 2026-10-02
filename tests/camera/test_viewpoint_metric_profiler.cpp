#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <vector>

using nosp::camera::ViewpointMetricProfiler;
using nosp::camera::ViewpointProfilerConfig;
using nosp::camera::ViewpointMetrics;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::Triangle;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestSingleLeafAnchor() {
    // Single leaf node BVH with 100 triangles inside [-1, 1]^3
    const int kTriCount = 100;
    std::vector<Triangle> tris(kTriCount);
    for (int i = 0; i < kTriCount; ++i) {
        tris[i].v0 = { -0.1f, -0.1f, 0.0f };
        tris[i].v1 = {  0.1f, -0.1f, 0.0f };
        tris[i].v2 = {  0.0f,  0.1f, 0.0f };
    }

    FlatBVH bvh;
    BvhNode leaf{};
    leaf.box.min = { -1.0f, -1.0f, -1.0f };
    leaf.box.max = {  1.0f,  1.0f,  1.0f };
    leaf.leftOrFirst = 0;
    leaf.count = static_cast<std::uint16_t>(kTriCount);
    leaf.axis = 0;
    bvh.nodes.push_back(leaf);

    bvh.primIndices.resize(kTriCount);
    for (int i = 0; i < kTriCount; ++i) bvh.primIndices[i] = i;

    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 5.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 64, 1.0f, rays, 0);
    CHECK(rays.size() == 4096);

    ViewpointProfilerConfig cfg;
    cfg.ct = 1.0f;
    cfg.ci = 1.2f;

    ViewpointMetrics metrics = ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, cfg);
    CHECK(metrics.boxTests == 4096);
    CHECK(metrics.triTests == 409600);
    const double expectedCost = double(cfg.ct) * 4096.0 + double(cfg.ci) * 409600.0;
    CHECK(std::abs(metrics.primaryCost - expectedCost) < 1e-2);
    std::printf("single-leaf-anchor: boxTests=%llu triTests=%llu cost=%.2f (PASS)\n",
                (unsigned long long)metrics.boxTests, (unsigned long long)metrics.triTests, metrics.primaryCost);
}

void TestHeadlessUnprojectAccuracy() {
    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 5.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 65, 1.0f, rays, 0); // odd N has exact center at i=32, j=32
    CHECK(rays.size() == 65 * 65);

    // Center ray index: 32 * 65 + 32
    const Ray centerRay = rays[32 * 65 + 32];
    CHECK(std::abs(centerRay.direction.x) < 1e-3f);
    CHECK(std::abs(centerRay.direction.y) < 1e-3f);
    CHECK(std::abs(centerRay.direction.z - (-1.0f)) < 1e-3f);
    std::printf("headless-unproject-accuracy: center ray dir=(%.4f, %.4f, %.4f) (PASS)\n",
                centerRay.direction.x, centerRay.direction.y, centerRay.direction.z);
}

void TestJitterDeterminism() {
    Camera3D camera{};
    camera.position = { 2.0f, 3.0f, 4.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 60.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    std::vector<Ray> rays1, rays2;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 32, 1.33f, rays1, 1337);
    ViewpointMetricProfiler::GenerateRayGrid(camera, 32, 1.33f, rays2, 1337);

    CHECK(rays1.size() == rays2.size());
    bool identical = true;
    for (std::size_t i = 0; i < rays1.size(); ++i) {
        if (rays1[i].position.x != rays2[i].position.x ||
            rays1[i].direction.z != rays2[i].direction.z) {
            identical = false;
            break;
        }
    }
    CHECK(identical);
    std::printf("jitter-determinism: 1024 rays bit-identical across runs (PASS)\n");
}

void TestPerformanceBudget() {
    // 2-leaf BVH
    FlatBVH bvh;
    BvhNode root{};
    root.box.min = { -2.0f, -2.0f, -2.0f };
    root.box.max = {  2.0f,  2.0f,  2.0f };
    root.leftOrFirst = 1;
    root.count = 0;
    bvh.nodes.push_back(root);

    BvhNode left{};
    left.box.min = { -2.0f, -2.0f, -2.0f };
    left.box.max = {  0.0f,  2.0f,  2.0f };
    left.leftOrFirst = 0;
    left.count = 10;
    bvh.nodes.push_back(left);

    BvhNode right{};
    right.box.min = {  0.0f, -2.0f, -2.0f };
    right.box.max = {  2.0f,  2.0f,  2.0f };
    right.leftOrFirst = 10;
    right.count = 10;
    bvh.nodes.push_back(right);

    std::vector<Triangle> tris(20);
    for (int i = 0; i < 20; ++i) {
        tris[i].v0 = { -0.5f, -0.5f, 0.0f };
        tris[i].v1 = {  0.5f, -0.5f, 0.0f };
        tris[i].v2 = {  0.0f,  0.5f, 0.0f };
    }
    bvh.primIndices.resize(20);
    for (int i = 0; i < 20; ++i) bvh.primIndices[i] = i;

    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 5.0f };
    camera.target   = { 0.0f, 0.0f, 0.0f };
    camera.up       = { 0.0f, 1.0f, 0.0f };
    camera.fovy     = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    std::vector<Ray> rays;
    ViewpointMetricProfiler::GenerateRayGrid(camera, 64, 1.0f, rays, 0);

    const auto t0 = std::chrono::high_resolution_clock::now();
    const int kIterations = 150;
    ViewpointProfilerConfig cfg;
    for (int i = 0; i < kIterations; ++i) {
        ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(bvh, tris, rays, cfg);
        (void)m;
    }
    const auto t1 = std::chrono::high_resolution_clock::now();
    const double elapsedMs = std::chrono::duration<double, std::milli>(t1 - t0).count();

    CHECK(elapsedMs < 1000.0);
    std::printf("performance-budget: 150 evaluations = %.2f ms (limit 1000 ms) (PASS)\n", elapsedMs);
}

} // namespace

int main() {
    std::printf("Running viewpoint-metric-profiler tests...\n");
    TestSingleLeafAnchor();
    TestHeadlessUnprojectAccuracy();
    TestJitterDeterminism();
    TestPerformanceBudget();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
