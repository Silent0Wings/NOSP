#include "nosp/benchmark/Scenario.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <vector>

using nosp::benchmark::DistributionType;
using nosp::benchmark::InstanceData;
using nosp::benchmark::Scenario;
using nosp::benchmark::ScenarioConfig;
using nosp::benchmark::TrajectoryType;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

void TestStandardPresets() {
    auto presets = Scenario::GetStandardPresets();
    CHECK(presets.size() >= 5);

    bool found1k = false;
    bool found10k = false;
    bool found100k = false;

    for (const auto& p : presets) {
        if (p.instanceCount == 1000) found1k = true;
        if (p.instanceCount == 10000) found10k = true;
        if (p.instanceCount == 100000) found100k = true;
        CHECK(!p.id.empty());
        CHECK(!p.name.empty());
        CHECK(p.frameCount > 0);
        CHECK(p.sceneExtent > 0.0f);
    }

    CHECK(found1k);
    CHECK(found10k);
    CHECK(found100k);
}

void TestInstanceGenerationDeterminism() {
    ScenarioConfig cfg{
        .id = "test_det",
        .name = "Determinism Test",
        .instanceCount = 500,
        .distribution = DistributionType::UNIFORM_BOX,
        .seed = 42ULL,
        .sceneExtent = 25.0f
    };

    Scenario scenario1(cfg);
    Scenario scenario2(cfg);

    BoundingBox localBox{ Vector3{ -0.5f, -0.5f, -0.5f }, Vector3{ 0.5f, 0.5f, 0.5f } };

    auto inst1 = scenario1.GenerateInstances(localBox);
    auto inst2 = scenario2.GenerateInstances(localBox);

    CHECK(inst1.size() == 500);
    CHECK(inst2.size() == 500);

    for (std::size_t i = 0; i < 500; ++i) {
        CHECK(inst1[i].id == inst2[i].id);
        CHECK_NEAR(inst1[i].transform.m12, inst2[i].transform.m12, 1e-6f);
        CHECK_NEAR(inst1[i].transform.m13, inst2[i].transform.m13, 1e-6f);
        CHECK_NEAR(inst1[i].transform.m14, inst2[i].transform.m14, 1e-6f);
        CHECK_NEAR(inst1[i].worldBounds.min.x, inst2[i].worldBounds.min.x, 1e-6f);
        CHECK_NEAR(inst1[i].worldBounds.max.z, inst2[i].worldBounds.max.z, 1e-6f);
    }
}

void TestDistributionVarieties() {
    BoundingBox localBox{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };

    DistributionType dists[] = {
        DistributionType::UNIFORM_BOX,
        DistributionType::GAUSSIAN_CLUSTER,
        DistributionType::DIAGONAL_BAND,
        DistributionType::TOWER_STACK
    };

    for (auto d : dists) {
        ScenarioConfig cfg{
            .instanceCount = 200,
            .distribution = d,
            .seed = 12345ULL,
            .sceneExtent = 30.0f
        };
        Scenario s(cfg);
        auto instances = s.GenerateInstances(localBox);
        CHECK(instances.size() == 200);

        for (const auto& inst : instances) {
            CHECK(inst.worldBounds.max.x >= inst.worldBounds.min.x);
            CHECK(inst.worldBounds.max.y >= inst.worldBounds.min.y);
            CHECK(inst.worldBounds.max.z >= inst.worldBounds.min.z);
        }
    }
}

void TestTrajectoryGeneration() {
    BoundingBox sceneBox{ Vector3{ -20.0f, -10.0f, -20.0f }, Vector3{ 20.0f, 10.0f, 20.0f } };

    TrajectoryType types[] = {
        TrajectoryType::FULL_SPHERE_ORBIT,
        TrajectoryType::EQUATORIAL_ORBIT,
        TrajectoryType::POLAR_CAP_HOLDOUT,
        TrajectoryType::DOLLY_ZOOM,
        TrajectoryType::FLY_THROUGH
    };

    for (auto t : types) {
        ScenarioConfig cfg{
            .trajectory = t,
            .frameCount = 60
        };
        Scenario s(cfg);
        auto poses = s.GenerateTrajectory(sceneBox);
        CHECK(poses.size() == 60);

        for (const auto& cam : poses) {
            // Camera position must not be NaN or Inf
            CHECK(!std::isnan(cam.position.x) && !std::isinf(cam.position.x));
            CHECK(!std::isnan(cam.position.y) && !std::isinf(cam.position.y));
            CHECK(!std::isnan(cam.position.z) && !std::isinf(cam.position.z));
            CHECK(cam.fovy > 0.0f && cam.fovy < 180.0f);
        }
    }
}

void TestBinaryTrajectoryRoundTrip() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_scenario";
    std::filesystem::create_directories(tempDir);
    std::filesystem::path trajPath = tempDir / "test_traj.bin";

    std::vector<Camera3D> original;
    for (int i = 0; i < 32; ++i) {
        Camera3D c = { 0 };
        c.position = Vector3{ static_cast<float>(i), 2.5f, static_cast<float>(i * 2) };
        c.target = Vector3{ 0.0f, 1.0f, 0.0f };
        c.up = Vector3{ 0.0f, 1.0f, 0.0f };
        c.fovy = 45.0f;
        c.projection = CAMERA_PERSPECTIVE;
        original.push_back(c);
    }

    CHECK(Scenario::SaveTrajectoryBinary(trajPath, original));

    std::vector<Camera3D> loaded;
    CHECK(Scenario::LoadTrajectoryBinary(trajPath, loaded));
    CHECK(loaded.size() == original.size());

    for (std::size_t i = 0; i < original.size(); ++i) {
        CHECK_NEAR(original[i].position.x, loaded[i].position.x, 1e-6f);
        CHECK_NEAR(original[i].position.y, loaded[i].position.y, 1e-6f);
        CHECK_NEAR(original[i].position.z, loaded[i].position.z, 1e-6f);
        CHECK_NEAR(original[i].target.x, loaded[i].target.x, 1e-6f);
        CHECK_NEAR(original[i].fovy, loaded[i].fovy, 1e-6f);
        CHECK(original[i].projection == loaded[i].projection);
    }

    // Corrupted file test: bad magic
    std::filesystem::path corruptPath = tempDir / "corrupt_traj.bin";
    {
        std::ofstream out(corruptPath, std::ios::binary);
        out.write("BADMAGIC", 8);
    }
    std::vector<Camera3D> corruptLoaded;
    CHECK(!Scenario::LoadTrajectoryBinary(corruptPath, corruptLoaded));

    std::filesystem::remove_all(tempDir);
}

void TestManifestRoundTrip() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_scenario_manifest";
    std::filesystem::create_directories(tempDir);
    std::filesystem::path manifestPath = tempDir / "manifest.json";

    auto originalPresets = Scenario::GetStandardPresets();
    CHECK(Scenario::SaveManifest(manifestPath, originalPresets));

    auto loadedPresets = Scenario::LoadManifest(manifestPath);
    CHECK(loadedPresets.size() == originalPresets.size());

    for (std::size_t i = 0; i < originalPresets.size(); ++i) {
        CHECK(originalPresets[i].id == loadedPresets[i].id);
        CHECK(originalPresets[i].instanceCount == loadedPresets[i].instanceCount);
        CHECK(originalPresets[i].distribution == loadedPresets[i].distribution);
        CHECK(originalPresets[i].trajectory == loadedPresets[i].trajectory);
        CHECK(originalPresets[i].frameCount == loadedPresets[i].frameCount);
        CHECK(originalPresets[i].seed == loadedPresets[i].seed);
    }

    std::filesystem::remove_all(tempDir);
}

} // namespace

int main() {
    std::printf("=== Scenario Suite Unit Tests ===\n");
    TestStandardPresets();
    TestInstanceGenerationDeterminism();
    TestDistributionVarieties();
    TestTrajectoryGeneration();
    TestBinaryTrajectoryRoundTrip();
    TestManifestRoundTrip();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
