// raylib-instanced-renderer, Done when: "100k instances render with the visible count
// matching the active backend's query output exactly". The older tests cover the 100k
// gather and a backend count separately (200 boxes). This covers them together, with
// real tree backends and not only the linear oracle: a backend answers a real camera
// frustum over 100,000 instances, and the renderer gathers exactly that answer.
// Headless: Submit with an empty Mesh only counts, so no GL context is needed. The real
// draw at this count is nosp_instanced_renderer_demo --instances 100000 --smoke N.

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/InstancedRenderer.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include "raymath.h"

#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <memory>
#include <random>
#include <span>
#include <string>
#include <vector>

using nosp::render::InstancedRenderer;
using nosp::render::InstancedRendererConfig;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::SpatialIndex;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);           \
        }                                                                           \
    } while (false)

constexpr std::size_t kInstances = 100000u;
constexpr std::size_t kMaxBatch = 8192u;

} // namespace

int main() {
    std::mt19937 rng(20261104u);
    std::uniform_real_distribution<float> pos(-50.0f, 50.0f);
    std::vector<BoundingBox> boxes(kInstances);
    std::vector<Matrix> transforms(kInstances);
    for (std::size_t i = 0; i < kInstances; ++i) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        boxes[i] = BoundingBox{ Vector3{ c.x - 0.5f, c.y - 0.5f, c.z - 0.5f }, Vector3{ c.x + 0.5f, c.y + 0.5f, c.z + 0.5f } };
        transforms[i] = MatrixTranslate(c.x, c.y, c.z);
    }

    BruteForceIndex oracle;
    oracle.Build(boxes);
    nosp::spatial::BVHIndex bvh;
    bvh.Build(boxes);

    InstancedRendererConfig cfg;
    cfg.maxBatchSize = kMaxBatch;
    InstancedRenderer renderer(cfg);
    renderer.Reserve(kInstances);
    const std::size_t capacity = renderer.GetCapacity();

    const std::vector<Vector3> eyes{ { 120.0f, 40.0f, 0.0f }, { 0.0f, 0.0f, 90.0f }, { -60.0f, 60.0f, -60.0f }, { 5.0f, 2.0f, 5.0f } };
    std::vector<std::size_t> truth;
    std::vector<std::size_t> visible;
    Mesh empty{};
    for (const Vector3& eye : eyes) {
        Camera3D cam{};
        cam.position = eye;
        cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, 16.0f / 9.0f, 0.1f, 400.0f);

        oracle.QuerySorted(frustum, truth);
        CHECK(!truth.empty());
        CHECK(truth.size() < kInstances); // non-vacuous: some are culled

        const std::vector<const SpatialIndex*> backends{ &oracle, &bvh };
        for (const SpatialIndex* backend : backends) {
            backend->QuerySorted(frustum, visible);
            CHECK(visible == truth);

            renderer.GatherTransforms(visible, transforms);
            renderer.Submit(empty);
            const auto stats = renderer.GetLastStats();
            CHECK(renderer.GetGatheredCount() == visible.size());
            CHECK(stats.gatheredInstances == visible.size());
            CHECK(stats.batchCount == (visible.size() + kMaxBatch - 1u) / kMaxBatch);
            CHECK(renderer.GetCapacity() == capacity); // no per-frame growth

            // The gathered transforms are the visible instances', in order.
            const std::span<const Matrix> gathered = renderer.GetGatheredTransforms();
            bool same = gathered.size() == visible.size();
            for (std::size_t i = 0; same && i < visible.size(); ++i) {
                const Matrix& m = transforms[visible[i]];
                same = gathered[i].m12 == m.m12 && gathered[i].m13 == m.m13 && gathered[i].m14 == m.m14;
            }
            CHECK(same);
        }
        std::printf("eye (%.0f, %.0f, %.0f): %zu of %zu visible\n", static_cast<double>(eye.x), static_cast<double>(eye.y),
                    static_cast<double>(eye.z), truth.size(), kInstances);
    }

    std::printf("instanced_100k_backends: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
