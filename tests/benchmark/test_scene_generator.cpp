// Unit tests for nosp::benchmark::SceneGenerator (test-scene-generator).
//
// Determinism is the product: the same seed must produce byte-identical scene
// files across runs, all four distribution modes and all three scale presets
// must exist and produce exactly the requested instance count, every instance
// must carry a precomputed world AABB that contains the transformed mesh local
// AABB, and the binary loader must reject a wrong magic or version.

#include "nosp/benchmark/SceneGenerator.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <vector>

using nosp::benchmark::GenerateScene;
using nosp::benchmark::LoadSceneBinary;
using nosp::benchmark::MakeScenePreset;
using nosp::benchmark::SaveSceneBinary;
using nosp::benchmark::SceneDistribution;
using nosp::benchmark::SceneInstance;
using nosp::benchmark::SceneSpec;
using nosp::benchmark::kScalePreset100k;
using nosp::benchmark::kScalePreset10k;
using nosp::benchmark::kScalePreset1k;
using nosp::benchmark::kSceneMagic;
using nosp::benchmark::kSceneVersion;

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

/// A non-trivial mesh local AABB used to check world-AABB containment.
const BoundingBox kTestLocalBounds{ Vector3{ -1.0f, -2.0f, -0.5f },
                                    Vector3{ 1.5f, 0.5f, 1.0f } };

[[nodiscard]] bool ReadFileBytes(const std::filesystem::path& path, std::vector<char>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

[[nodiscard]] bool FilesByteIdentical(const std::filesystem::path& a,
                                      const std::filesystem::path& b) {
    std::vector<char> ba, bb;
    if (!ReadFileBytes(a, ba) || !ReadFileBytes(b, bb)) return false;
    return ba == bb;
}

void TestDistributionCountsAndAabb() {
    std::printf("Testing distribution counts and world-AABB containment...\n");
    const SceneDistribution dists[] = {
        SceneDistribution::UNIFORM_BOX,
        SceneDistribution::GAUSSIAN_CLUSTER,
        SceneDistribution::DIAGONAL_BAND,
        SceneDistribution::TOWER_STACK
    };

    for (const SceneDistribution d : dists) {
        const SceneSpec spec{ d, 200, 12345ULL, 30.0f, kTestLocalBounds };
        const std::vector<SceneInstance> instances = GenerateScene(spec);

        CHECK(instances.size() == 200);
        CHECK(instances.capacity() == instances.size()); // reserved once, no growth

        for (const SceneInstance& inst : instances) {
            CHECK(inst.worldBounds.max.x >= inst.worldBounds.min.x);
            CHECK(inst.worldBounds.max.y >= inst.worldBounds.min.y);
            CHECK(inst.worldBounds.max.z >= inst.worldBounds.min.z);

            // The precomputed world AABB must contain the transformed mesh local
            // AABB: transform all 8 local corners and require containment.
            for (int cx = 0; cx < 2; ++cx) {
                for (int cy = 0; cy < 2; ++cy) {
                    for (int cz = 0; cz < 2; ++cz) {
                        const Vector3 local{
                            cx ? kTestLocalBounds.max.x : kTestLocalBounds.min.x,
                            cy ? kTestLocalBounds.max.y : kTestLocalBounds.min.y,
                            cz ? kTestLocalBounds.max.z : kTestLocalBounds.min.z
                        };
                        const Vector3 world = Vector3Transform(local, inst.transform);
                        const float eps = 1e-4f;
                        CHECK(world.x >= inst.worldBounds.min.x - eps);
                        CHECK(world.x <= inst.worldBounds.max.x + eps);
                        CHECK(world.y >= inst.worldBounds.min.y - eps);
                        CHECK(world.y <= inst.worldBounds.max.y + eps);
                        CHECK(world.z >= inst.worldBounds.min.z - eps);
                        CHECK(world.z <= inst.worldBounds.max.z + eps);
                    }
                }
            }
        }
    }
}

void TestDeterminismAndSeedVariation() {
    std::printf("Testing byte-identical replay and seed variation...\n");
    std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_scene_gen";
    std::filesystem::create_directories(dir);

    const SceneSpec spec{ SceneDistribution::GAUSSIAN_CLUSTER, 1000, 42ULL, 20.0f, kTestLocalBounds };

    const std::vector<SceneInstance> a = GenerateScene(spec);
    const std::vector<SceneInstance> b = GenerateScene(spec);
    CHECK(a.size() == 1000);
    CHECK(b.size() == 1000);

    const std::filesystem::path fa = dir / "same_a.bin";
    const std::filesystem::path fb = dir / "same_b.bin";
    CHECK(SaveSceneBinary(fa, a));
    CHECK(SaveSceneBinary(fb, b));
    CHECK(FilesByteIdentical(fa, fb));

    // A different seed must produce a different byte stream.
    const SceneSpec other{ SceneDistribution::GAUSSIAN_CLUSTER, 1000, 43ULL, 20.0f, kTestLocalBounds };
    const std::vector<SceneInstance> c = GenerateScene(other);
    const std::filesystem::path fc = dir / "other.bin";
    CHECK(SaveSceneBinary(fc, c));
    CHECK(!FilesByteIdentical(fa, fc));

    std::filesystem::remove_all(dir);
}

void TestSerializationRoundTrip() {
    std::printf("Testing binary save/load round-trip...\n");
    std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_scene_gen_rt";
    std::filesystem::create_directories(dir);

    const SceneSpec spec{ SceneDistribution::DIAGONAL_BAND, 300, 777ULL, 40.0f, kTestLocalBounds };
    const std::vector<SceneInstance> original = GenerateScene(spec);
    const std::filesystem::path path = dir / "scene.bin";
    CHECK(SaveSceneBinary(path, original));

    std::vector<SceneInstance> loaded;
    CHECK(LoadSceneBinary(path, loaded));
    CHECK(loaded.size() == original.size());

    for (std::size_t i = 0; i < original.size(); ++i) {
        CHECK(std::memcmp(&original[i].transform, &loaded[i].transform, sizeof(Matrix)) == 0);
        CHECK(std::memcmp(&original[i].worldBounds, &loaded[i].worldBounds, sizeof(BoundingBox)) == 0);
    }

    // Round-trip must be byte-identical to the source too.
    const std::filesystem::path path2 = dir / "scene_rt.bin";
    CHECK(SaveSceneBinary(path2, loaded));
    CHECK(FilesByteIdentical(path, path2));

    std::filesystem::remove_all(dir);
}

void TestLoadRejectsBadMagicAndVersion() {
    std::printf("Testing load rejects wrong magic/version...\n");
    std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_scene_gen_bad";
    std::filesystem::create_directories(dir);

    const SceneSpec spec{ SceneDistribution::UNIFORM_BOX, 8, 1ULL, 10.0f, kTestLocalBounds };
    const std::vector<SceneInstance> instances = GenerateScene(spec);
    const std::filesystem::path good = dir / "good.bin";
    CHECK(SaveSceneBinary(good, instances));

    // Bad magic.
    {
        std::vector<char> bytes;
        CHECK(ReadFileBytes(good, bytes));
        std::filesystem::path badMagic = dir / "bad_magic.bin";
        std::ofstream out(badMagic, std::ios::binary);
        const char wrong[8] = { 'B', 'A', 'D', 'M', 'A', 'G', 'I', 'C' };
        out.write(wrong, 8);
        out.write(bytes.data() + 8, static_cast<std::streamsize>(bytes.size() - 8));
        out.close();
        std::vector<SceneInstance> loaded;
        CHECK(!LoadSceneBinary(badMagic, loaded));
    }

    // Bad version (flip the version field, which follows the 8-byte magic).
    {
        std::vector<char> bytes;
        CHECK(ReadFileBytes(good, bytes));
        std::filesystem::path badVersion = dir / "bad_version.bin";
        std::ofstream out(badVersion, std::ios::binary);
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        out.seekp(8, std::ios::beg);
        const std::uint32_t bad = kSceneVersion + 1;
        out.write(reinterpret_cast<const char*>(&bad), sizeof(bad));
        out.close();
        std::vector<SceneInstance> loaded;
        CHECK(!LoadSceneBinary(badVersion, loaded));
    }

    std::filesystem::remove_all(dir);
}

void TestScalePresets() {
    std::printf("Testing scale presets 1k/10k/100k...\n");
    const SceneSpec p1k = MakeScenePreset(SceneDistribution::UNIFORM_BOX, kScalePreset1k,
                                          5ULL, 30.0f, kTestLocalBounds);
    const SceneSpec p10k = MakeScenePreset(SceneDistribution::GAUSSIAN_CLUSTER, kScalePreset10k,
                                           5ULL, 30.0f, kTestLocalBounds);
    const SceneSpec p100k = MakeScenePreset(SceneDistribution::DIAGONAL_BAND, kScalePreset100k,
                                            5ULL, 30.0f, kTestLocalBounds);

    const auto v1k = GenerateScene(p1k);
    const auto v10k = GenerateScene(p10k);
    const auto v100k = GenerateScene(p100k);

    CHECK(v1k.size() == kScalePreset1k);
    CHECK(v10k.size() == kScalePreset10k);
    CHECK(v100k.size() == kScalePreset100k);

    // Reserve-once evidence at the largest preset: capacity == count, so the
    // generation loop never reallocated.
    CHECK(v1k.capacity() == v1k.size());
    CHECK(v10k.capacity() == v10k.size());
    CHECK(v100k.capacity() == v100k.size());
}

} // namespace

int main() {
    std::printf("=== Scene Generator Unit Tests ===\n");
    TestDistributionCountsAndAabb();
    TestDeterminismAndSeedVariation();
    TestSerializationRoundTrip();
    TestLoadRejectsBadMagicAndVersion();
    TestScalePresets();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
