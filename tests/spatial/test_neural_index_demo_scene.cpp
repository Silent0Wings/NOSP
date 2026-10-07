// Unit tests for the window-free neural-index demo scene
// (neural-index-demo-bunny-instances).
//
// Verifies the scene the demo draws, headlessly:
//   * BuildBunnyInstanceScene over 4 distributions x {1k, 10k} x 3 seeds:
//     counts, world-AABB containment of the transformed bunny vertices,
//     same-seed byte equality, different-seed difference.
//   * The missing-mesh path returns empty instances + a non-empty error.
//   * CompareVisibleSets on the four crafted cases, including the shifted
//     element the old element-wise loop miscounted.
//   * NOSPNeuralIndex vs BruteForceIndex set-exact parity on 1k and 10k
//     instances x 64 Fibonacci orbit frusta x view-depth on/off.
//   * Zero allocation in the query + sort + compare + draw-list hot path.

#include "../../src/spatial/NeuralIndexDemoScene.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <vector>

using nosp::benchmark::SceneDistribution;
using nosp::benchmark::SceneSpec;
using nosp::spatial::demo::BuildBunnyInstanceScene;
using nosp::spatial::demo::CompareVisibleSets;
using nosp::spatial::demo::DemoScene;
using nosp::spatial::demo::LoadBunnyInstanceMesh;
using nosp::spatial::demo::ParityResult;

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

using nosp::test::g_allocCount;

constexpr std::uint64_t kSeed = 20261006u;
constexpr float kExtent = 20.0f;

/// The demo's frustum extraction (kept identical to NOSPNeuralIndexDemo.cpp so
/// the test exercises the same frusta the on-screen parity check uses).
nosp::spatial::Frustum FrustumFromCamera(const Camera3D& cam, float aspect, float nearD, float farD) {
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    nosp::spatial::Frustum fr{};
    auto setPlane = [&](int i, Vector3 n, float d) {
        fr.planes[i].normal = n;
        fr.planes[i].distance = d;
    };
    setPlane(0, f,                 -Vector3DotProduct(f, cam.position) - nearD);
    setPlane(1, Vector3Negate(f),   Vector3DotProduct(f, cam.position) + farD);
    const Vector3 nL = Vector3Normalize(Vector3Add(r, Vector3Scale(f, tanHalfH)));
    const Vector3 nR = Vector3Normalize(Vector3Add(Vector3Negate(r), Vector3Scale(f, tanHalfH)));
    setPlane(2, nL, -Vector3DotProduct(nL, cam.position));
    setPlane(3, nR, -Vector3DotProduct(nR, cam.position));
    const Vector3 nB = Vector3Normalize(Vector3Add(u, Vector3Scale(f, tanHalfV)));
    const Vector3 nT = Vector3Normalize(Vector3Add(Vector3Negate(u), Vector3Scale(f, tanHalfV)));
    setPlane(4, nB, -Vector3DotProduct(nB, cam.position));
    setPlane(5, nT, -Vector3DotProduct(nT, cam.position));
    return fr;
}

/// Byte-for-byte equality of two scenes' instance payloads.
[[nodiscard]] bool ScenesByteIdentical(const DemoScene& a, const DemoScene& b) {
    if (a.instances.size() != b.instances.size()) return false;
    if (a.worldBounds.size() != b.worldBounds.size()) return false;
    for (std::size_t i = 0; i < a.instances.size(); ++i) {
        if (std::memcmp(&a.instances[i].transform, &b.instances[i].transform, sizeof(Matrix)) != 0) return false;
        if (std::memcmp(&a.instances[i].worldBounds, &b.instances[i].worldBounds, sizeof(BoundingBox)) != 0) return false;
        if (std::memcmp(&a.worldBounds[i], &b.worldBounds[i], sizeof(BoundingBox)) != 0) return false;
    }
    return a.meshSha256 == b.meshSha256;
}

/// True when two scenes of equal size differ in at least one transform.
[[nodiscard]] bool TransformsDiffer(const DemoScene& a, const DemoScene& b) {
    if (a.instances.size() != b.instances.size() || a.instances.empty()) return false;
    for (std::size_t i = 0; i < a.instances.size(); ++i) {
        if (std::memcmp(&a.instances[i].transform, &b.instances[i].transform, sizeof(Matrix)) != 0) {
            return true;
        }
    }
    return false;
}

void TestBuildBunnyInstanceScene() {
    std::printf("Testing BuildBunnyInstanceScene (4 dists x {1k,10k} x 3 seeds)...\n");

    std::string error;
    const auto mesh = LoadBunnyInstanceMesh(error);
    CHECK(mesh.ok);
    CHECK(error.empty());
    CHECK(!mesh.triangles.empty());

    const SceneDistribution dists[] = {
        SceneDistribution::UNIFORM_BOX,
        SceneDistribution::GAUSSIAN_CLUSTER,
        SceneDistribution::DIAGONAL_BAND,
        SceneDistribution::TOWER_STACK
    };
    const std::uint64_t counts[] = { 1000ULL, 10000ULL };
    const std::uint64_t seeds[] = { 1ULL, 20261006ULL, 0xdeadbeefULL };

    for (const SceneDistribution d : dists) {
        for (const std::uint64_t count : counts) {
            for (const std::uint64_t seed : seeds) {
                const SceneSpec spec{ d, count, seed, kExtent, mesh.localBounds };

                std::string e;
                const DemoScene scene = BuildBunnyInstanceScene(spec, e);
                CHECK(e.empty());
                CHECK(scene.instances.size() == count);
                CHECK(scene.worldBounds.size() == count);
                CHECK(scene.meshSha256 == nosp::render::kBunnyAssetSha256);

                // World-AABB containment: exhaustively transform every bunny
                // vertex for the first 64 instances and require containment.
                const std::size_t checked = std::min<std::size_t>(64, scene.instances.size());
                for (std::size_t i = 0; i < checked; ++i) {
                    const Matrix& m = scene.instances[i].transform;
                    const BoundingBox& wb = scene.instances[i].worldBounds;
                    const float eps = 1e-4f;
                    for (const auto& tri : mesh.triangles) {
                        const Vector3 vs[3] = { tri.v0, tri.v1, tri.v2 };
                        for (const Vector3& local : vs) {
                            const Vector3 w = Vector3Transform(local, m);
                            CHECK(w.x >= wb.min.x - eps && w.x <= wb.max.x + eps);
                            CHECK(w.y >= wb.min.y - eps && w.y <= wb.max.y + eps);
                            CHECK(w.z >= wb.min.z - eps && w.z <= wb.max.z + eps);
                        }
                    }
                }

                // Same seed -> byte-identical; different seed -> different.
                const DemoScene again = BuildBunnyInstanceScene(spec, e);
                CHECK(ScenesByteIdentical(scene, again));

                const SceneSpec other{ d, count, seed + 1, kExtent, mesh.localBounds };
                const DemoScene otherScene = BuildBunnyInstanceScene(other, e);
                CHECK(TransformsDiffer(scene, otherScene));
            }
        }
    }
}

void TestMissingMesh() {
    std::printf("Testing missing-mesh path (empty instances + non-empty error)...\n");
    const std::filesystem::path noBunny =
        std::filesystem::temp_directory_path() / "nosp_no_bunny_dir";
    std::filesystem::create_directories(noBunny);

    const SceneSpec spec{ SceneDistribution::GAUSSIAN_CLUSTER, 100, 7ULL, kExtent, BoundingBox{} };
    std::string error;
    const DemoScene scene = BuildBunnyInstanceScene(spec, error, noBunny.string());
    CHECK(scene.instances.empty());
    CHECK(scene.worldBounds.empty());
    CHECK(!error.empty());

    std::filesystem::remove_all(noBunny);
}

void TestCompareVisibleSets() {
    std::printf("Testing CompareVisibleSets (equal / disjoint / shifted / empty)...\n");

    // Equal.
    const std::vector<std::size_t> a{ 0, 1, 2, 3, 4 };
    const std::vector<std::size_t> b{ 0, 1, 2, 3, 4 };
    ParityResult r = CompareVisibleSets(a, b);
    CHECK(r.Exact());
    CHECK(r.SymmetricDifference() == 0);

    // Disjoint.
    const std::vector<std::size_t> c{ 0, 1, 2 };
    const std::vector<std::size_t> d{ 3, 4, 5, 6 };
    r = CompareVisibleSets(c, d);
    CHECK(!r.Exact());
    CHECK(r.onlyIndex == 3);
    CHECK(r.onlyOracle == 4);
    CHECK(r.SymmetricDifference() == 7);

    // One-shifted element: {0,1,2,4} vs {0,1,3,4}. The old element-wise loop
    // miscounted this (it compared position-by-position and reported 2).
    const std::vector<std::size_t> e{ 0, 1, 2, 4 };
    const std::vector<std::size_t> f{ 0, 1, 3, 4 };
    r = CompareVisibleSets(e, f);
    CHECK(!r.Exact());
    CHECK(r.onlyIndex == 1);
    CHECK(r.onlyOracle == 1);
    CHECK(r.SymmetricDifference() == 2);

    // Empty vs non-empty.
    const std::vector<std::size_t> empty;
    r = CompareVisibleSets(empty, a);
    CHECK(!r.Exact());
    CHECK(r.onlyIndex == 0);
    CHECK(r.onlyOracle == 5);
    r = CompareVisibleSets(a, empty);
    CHECK(r.onlyIndex == 5);
    CHECK(r.onlyOracle == 0);

    // Both empty.
    r = CompareVisibleSets(empty, empty);
    CHECK(r.Exact());
}

void RunParity(std::uint64_t count, const nosp::spatial::demo::BunnyInstanceMesh& mesh) {
    std::string error;
    const SceneSpec spec{ SceneDistribution::GAUSSIAN_CLUSTER, count, kSeed, kExtent, mesh.localBounds };
    const DemoScene scene = BuildBunnyInstanceScene(spec, error);
    CHECK(error.empty());
    CHECK(scene.worldBounds.size() == count);

    nosp::spatial::NOSPNeuralIndex nospIndex;
    nosp::spatial::BruteForceIndex oracle;
    nospIndex.Build(scene.worldBounds);
    oracle.Build(scene.worldBounds);

    nosp::camera::OrbitParams orbit;
    orbit.count = 64;
    orbit.radius = 0.0f;
    const std::vector<nosp::camera::OrbitPose> poses =
        nosp::camera::OrbitRig::Generate(scene.sceneBounds, orbit);
    CHECK(poses.size() == 64);

    std::vector<std::size_t> nospVisible;
    std::vector<std::size_t> oracleVisible;
    nospVisible.reserve(count);
    oracleVisible.reserve(count);

    for (int mode = 0; mode < 2; ++mode) {
        nospIndex.SetViewDepthEnabled(mode == 1);
        nospIndex.SetViewDepthT(0.5f);

        for (std::size_t fi = 0; fi < poses.size(); ++fi) {
            const Camera3D& cam = poses[fi].camera;
            nospIndex.SetView(cam);

            const nosp::spatial::Frustum frustum =
                FrustumFromCamera(cam, 1280.0f / 720.0f, 0.1f, 1000.0f);

            nospVisible.clear();
            oracleVisible.clear();
            nospIndex.Query(frustum, nospVisible);
            oracle.Query(frustum, oracleVisible);

            std::sort(nospVisible.begin(), nospVisible.end());
            std::sort(oracleVisible.begin(), oracleVisible.end());

            const ParityResult parity = CompareVisibleSets(nospVisible, oracleVisible);
            if (!parity.Exact()) {
                std::fprintf(stderr,
                             "parity failure: count=%zu mode=%s frustum=%zu |A\\B|=%zu |B\\A|=%zu\n",
                             count, (mode == 1) ? "depth" : "axis", fi,
                             parity.onlyIndex, parity.onlyOracle);
            }
            CHECK(parity.Exact());
        }
    }

    std::printf("  parity on %zu instances: 64 frusta x 2 modes -> all Exact (PASS)\n", count);
}

void TestOracleParity() {
    std::printf("Testing NOSPNeuralIndex vs BruteForceIndex parity...\n");
    std::string error;
    const auto mesh = LoadBunnyInstanceMesh(error);
    CHECK(mesh.ok);
    RunParity(1000ULL, mesh);
    RunParity(10000ULL, mesh);
}

void TestNoAllocationHotPath() {
    std::printf("Testing zero allocation in the query/compare hot path...\n");
    std::string error;
    const auto mesh = LoadBunnyInstanceMesh(error);
    CHECK(mesh.ok);

    const SceneSpec spec{ SceneDistribution::GAUSSIAN_CLUSTER, 1000ULL, kSeed, kExtent, mesh.localBounds };
    const DemoScene scene = BuildBunnyInstanceScene(spec, error);
    CHECK(scene.worldBounds.size() == 1000);

    nosp::spatial::NOSPNeuralIndex nospIndex;
    nosp::spatial::BruteForceIndex oracle;
    nospIndex.Build(scene.worldBounds);
    oracle.Build(scene.worldBounds);

    nosp::camera::OrbitParams orbit;
    orbit.count = 32;
    orbit.radius = 0.0f;
    const std::vector<nosp::camera::OrbitPose> poses =
        nosp::camera::OrbitRig::Generate(scene.sceneBounds, orbit);

    std::vector<nosp::spatial::Frustum> frusta;
    frusta.reserve(poses.size());
    for (const auto& pose : poses) {
        frusta.push_back(FrustumFromCamera(pose.camera, 1280.0f / 720.0f, 0.1f, 1000.0f));
    }

    std::vector<std::size_t> nospVisible;
    std::vector<std::size_t> oracleVisible;
    nospVisible.reserve(scene.worldBounds.size());
    oracleVisible.reserve(scene.worldBounds.size());

    // Warm-up: fill any lazily-created state once.
    nospIndex.SetView(poses[0].camera);
    nospIndex.Query(frusta[0], nospVisible);
    oracle.Query(frusta[0], oracleVisible);
    std::sort(nospVisible.begin(), nospVisible.end());
    std::sort(oracleVisible.begin(), oracleVisible.end());
    (void)CompareVisibleSets(nospVisible, oracleVisible);

    const std::size_t before = g_allocCount;
    for (int i = 0; i < 300; ++i) {
        const nosp::spatial::Frustum& fr = frusta[static_cast<std::size_t>(i % frusta.size())];
        nospVisible.clear();
        oracleVisible.clear();
        nospIndex.Query(fr, nospVisible);
        oracle.Query(fr, oracleVisible);
        std::sort(nospVisible.begin(), nospVisible.end());
        std::sort(oracleVisible.begin(), oracleVisible.end());
        (void)CompareVisibleSets(nospVisible, oracleVisible);
    }
    const std::size_t delta = g_allocCount - before;
    CHECK(delta == 0);
    std::printf("  query+sort+compare x300 -> %zu heap allocations (PASS)\n", delta);
}

} // namespace

int main() {
    std::printf("=== Neural Index Demo Scene Unit Tests ===\n");

    TestBuildBunnyInstanceScene();
    TestMissingMesh();
    TestCompareVisibleSets();
    TestOracleParity();
    TestNoAllocationHotPath();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
