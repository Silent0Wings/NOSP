#include "nosp/benchmark/Scenario.hpp"
#include "nlohmann/json.hpp"

#include <cmath>
#include <cstring>
#include <fstream>
#include <random>

namespace nosp::benchmark {

namespace {

// Deterministic Arvo's algorithm to compute exact world-space AABB of a transformed local AABB
BoundingBox TransformAABB(const BoundingBox& localBox, const Matrix& m) {
    Vector3 minAABB = { m.m12, m.m13, m.m14 };
    Vector3 maxAABB = { m.m12, m.m13, m.m14 };

    const float a[3] = { localBox.min.x, localBox.min.y, localBox.min.z };
    const float b[3] = { localBox.max.x, localBox.max.y, localBox.max.z };

    const float mat[3][3] = {
        { m.m0, m.m4, m.m8 },
        { m.m1, m.m5, m.m9 },
        { m.m2, m.m6, m.m10 }
    };

    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            float e = mat[i][j] * a[j];
            float f = mat[i][j] * b[j];
            if (e < f) {
                if (i == 0) { minAABB.x += e; maxAABB.x += f; }
                else if (i == 1) { minAABB.y += e; maxAABB.y += f; }
                else { minAABB.z += e; maxAABB.z += f; }
            } else {
                if (i == 0) { minAABB.x += f; maxAABB.x += e; }
                else if (i == 1) { minAABB.y += f; maxAABB.y += e; }
                else { minAABB.z += f; maxAABB.z += e; }
            }
        }
    }

    return BoundingBox{ minAABB, maxAABB };
}

Matrix CreateTranslationMatrix(float x, float y, float z) {
    Matrix m = { 0 };
    m.m0 = 1.0f; m.m5 = 1.0f; m.m10 = 1.0f; m.m15 = 1.0f;
    m.m12 = x; m.m13 = y; m.m14 = z;
    return m;
}

std::string DistributionToString(DistributionType d) {
    switch (d) {
        case DistributionType::UNIFORM_BOX: return "UNIFORM_BOX";
        case DistributionType::GAUSSIAN_CLUSTER: return "GAUSSIAN_CLUSTER";
        case DistributionType::DIAGONAL_BAND: return "DIAGONAL_BAND";
        case DistributionType::TOWER_STACK: return "TOWER_STACK";
    }
    return "UNIFORM_BOX";
}

DistributionType StringToDistribution(const std::string& str) {
    if (str == "GAUSSIAN_CLUSTER") return DistributionType::GAUSSIAN_CLUSTER;
    if (str == "DIAGONAL_BAND") return DistributionType::DIAGONAL_BAND;
    if (str == "TOWER_STACK") return DistributionType::TOWER_STACK;
    return DistributionType::UNIFORM_BOX;
}

std::string TrajectoryToString(TrajectoryType t) {
    switch (t) {
        case TrajectoryType::FULL_SPHERE_ORBIT: return "FULL_SPHERE_ORBIT";
        case TrajectoryType::EQUATORIAL_ORBIT: return "EQUATORIAL_ORBIT";
        case TrajectoryType::POLAR_CAP_HOLDOUT: return "POLAR_CAP_HOLDOUT";
        case TrajectoryType::DOLLY_ZOOM: return "DOLLY_ZOOM";
        case TrajectoryType::FLY_THROUGH: return "FLY_THROUGH";
    }
    return "EQUATORIAL_ORBIT";
}

TrajectoryType StringToTrajectory(const std::string& str) {
    if (str == "FULL_SPHERE_ORBIT") return TrajectoryType::FULL_SPHERE_ORBIT;
    if (str == "POLAR_CAP_HOLDOUT") return TrajectoryType::POLAR_CAP_HOLDOUT;
    if (str == "DOLLY_ZOOM") return TrajectoryType::DOLLY_ZOOM;
    if (str == "FLY_THROUGH") return TrajectoryType::FLY_THROUGH;
    return TrajectoryType::EQUATORIAL_ORBIT;
}

} // namespace

Scenario::Scenario(ScenarioConfig config) : config_(std::move(config)) {}

std::vector<InstanceData> Scenario::GenerateInstances(const BoundingBox& meshLocalBounds) const {
    std::vector<InstanceData> instances;
    instances.reserve(config_.instanceCount);

    std::mt19937_64 rng(config_.seed);
    const float extent = config_.sceneExtent;

    std::uniform_real_distribution<float> distBox(-extent, extent);
    std::normal_distribution<float> distGaussian(0.0f, extent * 0.25f);
    std::uniform_real_distribution<float> distClusterOffset(-extent * 0.7f, extent * 0.7f);

    std::vector<Vector3> clusterCenters;
    if (config_.distribution == DistributionType::GAUSSIAN_CLUSTER) {
        clusterCenters.resize(4);
        for (auto& c : clusterCenters) {
            c = { distClusterOffset(rng), distClusterOffset(rng) * 0.5f, distClusterOffset(rng) };
        }
    }

    for (std::size_t i = 0; i < config_.instanceCount; ++i) {
        Vector3 pos = { 0.0f, 0.0f, 0.0f };

        switch (config_.distribution) {
            case DistributionType::UNIFORM_BOX: {
                pos.x = distBox(rng);
                pos.y = distBox(rng) * 0.5f;
                pos.z = distBox(rng);
                break;
            }
            case DistributionType::GAUSSIAN_CLUSTER: {
                const auto& center = clusterCenters[i % clusterCenters.size()];
                pos.x = center.x + distGaussian(rng);
                pos.y = center.y + distGaussian(rng) * 0.5f;
                pos.z = center.z + distGaussian(rng);
                break;
            }
            case DistributionType::DIAGONAL_BAND: {
                // Clustered along diagonal x = y = z with perpendicular noise
                float t = distBox(rng);
                float noiseX = distGaussian(rng) * 0.2f;
                float noiseY = distGaussian(rng) * 0.2f;
                float noiseZ = distGaussian(rng) * 0.2f;
                pos.x = t + noiseX;
                pos.y = t * 0.5f + noiseY;
                pos.z = t + noiseZ;
                break;
            }
            case DistributionType::TOWER_STACK: {
                float h = (static_cast<float>(i) / static_cast<float>(config_.instanceCount)) * extent * 2.0f - extent;
                float rad = extent * 0.2f;
                float angle = static_cast<float>(i) * 0.1f;
                pos.x = std::cos(angle) * rad + distGaussian(rng) * 0.1f;
                pos.y = h;
                pos.z = std::sin(angle) * rad + distGaussian(rng) * 0.1f;
                break;
            }
        }

        Matrix transform = CreateTranslationMatrix(pos.x, pos.y, pos.z);
        BoundingBox worldBox = TransformAABB(meshLocalBounds, transform);

        instances.push_back(InstanceData{
            .id = i,
            .transform = transform,
            .worldBounds = worldBox
        });
    }

    return instances;
}

std::vector<Camera3D> Scenario::GenerateTrajectory(const BoundingBox& sceneBounds) const {
    std::vector<Camera3D> trajectory;
    trajectory.reserve(config_.frameCount);

    Vector3 center = {
        (sceneBounds.min.x + sceneBounds.max.x) * 0.5f,
        (sceneBounds.min.y + sceneBounds.max.y) * 0.5f,
        (sceneBounds.min.z + sceneBounds.max.z) * 0.5f
    };

    float dx = sceneBounds.max.x - sceneBounds.min.x;
    float dy = sceneBounds.max.y - sceneBounds.min.y;
    float dz = sceneBounds.max.z - sceneBounds.min.z;
    float radius = std::sqrt(dx * dx + dy * dy + dz * dz) * 0.85f;
    if (radius < 1.0f) radius = 10.0f;

    const float twoPi = 6.28318530718f;
    const std::uint32_t frames = (config_.frameCount > 0) ? config_.frameCount : 1;

    for (std::uint32_t f = 0; f < frames; ++f) {
        float t = static_cast<float>(f) / static_cast<float>(frames);
        Camera3D cam = { 0 };
        cam.target = center;
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;

        switch (config_.trajectory) {
            case TrajectoryType::EQUATORIAL_ORBIT: {
                float angle = t * twoPi;
                cam.position = Vector3{
                    center.x + radius * std::cos(angle),
                    center.y + radius * 0.25f,
                    center.z + radius * std::sin(angle)
                };
                break;
            }
            case TrajectoryType::FULL_SPHERE_ORBIT: {
                // Helical spherical orbit
                float phi = t * twoPi * 2.0f;
                float theta = 0.3f + t * 2.5f; // From elevation near bottom to top
                cam.position = Vector3{
                    center.x + radius * std::sin(theta) * std::cos(phi),
                    center.y + radius * std::cos(theta),
                    center.z + radius * std::sin(theta) * std::sin(phi)
                };
                break;
            }
            case TrajectoryType::POLAR_CAP_HOLDOUT: {
                // High-angle orbit restricted to [65, 80] deg elevation
                float angle = t * twoPi;
                float polarRadius = radius * 0.35f;
                cam.position = Vector3{
                    center.x + polarRadius * std::cos(angle),
                    center.y + radius * 0.95f,
                    center.z + polarRadius * std::sin(angle)
                };
                break;
            }
            case TrajectoryType::DOLLY_ZOOM: {
                // Distance changes from 2.5R to 0.6R while FOV compensates
                float distFactor = 2.5f - 1.9f * t;
                cam.position = Vector3{
                    center.x,
                    center.y + radius * 0.2f,
                    center.z + radius * distFactor
                };
                cam.fovy = 20.0f + 50.0f * t;
                break;
            }
            case TrajectoryType::FLY_THROUGH: {
                // Straight fly-through across Z axis with a gentle sine wave in X/Y
                float zPos = center.z + radius * (1.5f - 3.0f * t);
                cam.position = Vector3{
                    center.x + radius * 0.3f * std::sin(t * twoPi),
                    center.y + radius * 0.15f * std::cos(t * twoPi),
                    zPos
                };
                cam.target = Vector3{
                    cam.position.x,
                    cam.position.y,
                    cam.position.z - radius * 0.5f
                };
                break;
            }
        }

        trajectory.push_back(cam);
    }

    return trajectory;
}

bool Scenario::SaveTrajectoryBinary(const std::filesystem::path& path,
                                    std::span<const Camera3D> poses) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) return false;

    out.write(kTrajectoryMagic, sizeof(kTrajectoryMagic));
    const std::uint32_t version = kTrajectoryVersion;
    const std::uint32_t count = static_cast<std::uint32_t>(poses.size());

    out.write(reinterpret_cast<const char*>(&version), sizeof(version));
    out.write(reinterpret_cast<const char*>(&count), sizeof(count));

    for (const auto& cam : poses) {
        float buf[10];
        buf[0] = cam.position.x;
        buf[1] = cam.position.y;
        buf[2] = cam.position.z;
        buf[3] = cam.target.x;
        buf[4] = cam.target.y;
        buf[5] = cam.target.z;
        buf[6] = cam.up.x;
        buf[7] = cam.up.y;
        buf[8] = cam.up.z;
        buf[9] = cam.fovy;
        out.write(reinterpret_cast<const char*>(buf), sizeof(buf));
        const std::int32_t proj = cam.projection;
        out.write(reinterpret_cast<const char*>(&proj), sizeof(proj));
    }

    return out.good();
}

bool Scenario::LoadTrajectoryBinary(const std::filesystem::path& path,
                                    std::vector<Camera3D>& outPoses) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;

    char magic[8];
    in.read(magic, sizeof(magic));
    if (std::memcmp(magic, kTrajectoryMagic, sizeof(magic)) != 0) return false;

    std::uint32_t version = 0;
    std::uint32_t count = 0;
    in.read(reinterpret_cast<char*>(&version), sizeof(version));
    in.read(reinterpret_cast<char*>(&count), sizeof(count));

    if (version != kTrajectoryVersion) return false;

    std::vector<Camera3D> loaded;
    loaded.reserve(count);

    for (std::uint32_t i = 0; i < count; ++i) {
        float buf[10];
        in.read(reinterpret_cast<char*>(buf), sizeof(buf));
        std::int32_t proj = 0;
        in.read(reinterpret_cast<char*>(&proj), sizeof(proj));

        if (!in) return false;

        Camera3D cam = { 0 };
        cam.position = Vector3{ buf[0], buf[1], buf[2] };
        cam.target   = Vector3{ buf[3], buf[4], buf[5] };
        cam.up       = Vector3{ buf[6], buf[7], buf[8] };
        cam.fovy     = buf[9];
        cam.projection = proj;

        loaded.push_back(cam);
    }

    outPoses = std::move(loaded);
    return true;
}

std::vector<ScenarioConfig> Scenario::LoadManifest(const std::filesystem::path& manifestPath) {
    std::ifstream in(manifestPath);
    if (!in) return {};

    nlohmann::json root;
    try {
        in >> root;
    } catch (...) {
        return {};
    }

    std::vector<ScenarioConfig> scenarios;
    if (!root.contains("scenarios") || !root["scenarios"].is_array()) return {};

    for (const auto& item : root["scenarios"]) {
        ScenarioConfig sc;
        sc.id = item.value("id", "scenario");
        sc.name = item.value("name", "Scenario");
        sc.meshPath = item.value("meshPath", "external/3d/bunny.obj.txt");
        sc.instanceCount = item.value("instanceCount", 1000ULL);
        sc.distribution = StringToDistribution(item.value("distribution", "UNIFORM_BOX"));
        sc.trajectory = StringToTrajectory(item.value("trajectory", "EQUATORIAL_ORBIT"));
        sc.frameCount = item.value("frameCount", 120U);
        sc.seed = item.value("seed", 1337ULL);
        sc.sceneExtent = item.value("sceneExtent", 50.0f);
        scenarios.push_back(std::move(sc));
    }

    return scenarios;
}

bool Scenario::SaveManifest(const std::filesystem::path& manifestPath,
                            std::span<const ScenarioConfig> scenarios) {
    nlohmann::json root;
    root["version"] = 1;
    root["scenarios"] = nlohmann::json::array();

    for (const auto& sc : scenarios) {
        nlohmann::json item;
        item["id"] = sc.id;
        item["name"] = sc.name;
        item["meshPath"] = sc.meshPath;
        item["instanceCount"] = sc.instanceCount;
        item["distribution"] = DistributionToString(sc.distribution);
        item["trajectory"] = TrajectoryToString(sc.trajectory);
        item["frameCount"] = sc.frameCount;
        item["seed"] = sc.seed;
        item["sceneExtent"] = sc.sceneExtent;
        root["scenarios"].push_back(std::move(item));
    }

    if (manifestPath.has_parent_path()) {
        std::error_code ec;
        std::filesystem::create_directories(manifestPath.parent_path(), ec);
    }

    std::ofstream out(manifestPath);
    if (!out) return false;
    out << root.dump(4);
    return out.good();
}

std::vector<ScenarioConfig> Scenario::GetStandardPresets() {
    return {
        ScenarioConfig{
            .id = "bunny_equatorial_1k",
            .name = "Stanford Bunny Equatorial Orbit (1,000 instances)",
            .meshPath = "external/3d/bunny.obj.txt",
            .instanceCount = 1000,
            .distribution = DistributionType::UNIFORM_BOX,
            .trajectory = TrajectoryType::EQUATORIAL_ORBIT,
            .frameCount = 120,
            .seed = 1337ULL,
            .sceneExtent = 30.0f
        },
        ScenarioConfig{
            .id = "bunny_equatorial_10k",
            .name = "Stanford Bunny Equatorial Orbit (10,000 instances)",
            .meshPath = "external/3d/bunny.obj.txt",
            .instanceCount = 10000,
            .distribution = DistributionType::UNIFORM_BOX,
            .trajectory = TrajectoryType::EQUATORIAL_ORBIT,
            .frameCount = 180,
            .seed = 4242ULL,
            .sceneExtent = 50.0f
        },
        ScenarioConfig{
            .id = "bunny_diagonal_10k",
            .name = "Stanford Bunny Diagonal Band (10,000 instances)",
            .meshPath = "external/3d/bunny.obj.txt",
            .instanceCount = 10000,
            .distribution = DistributionType::DIAGONAL_BAND,
            .trajectory = TrajectoryType::FULL_SPHERE_ORBIT,
            .frameCount = 240,
            .seed = 9999ULL,
            .sceneExtent = 60.0f
        },
        ScenarioConfig{
            .id = "bunny_polar_cap_10k",
            .name = "Stanford Bunny Polar Cap Holdout (10,000 instances)",
            .meshPath = "external/3d/bunny.obj.txt",
            .instanceCount = 10000,
            .distribution = DistributionType::GAUSSIAN_CLUSTER,
            .trajectory = TrajectoryType::POLAR_CAP_HOLDOUT,
            .frameCount = 120,
            .seed = 7777ULL,
            .sceneExtent = 40.0f
        },
        ScenarioConfig{
            .id = "bunny_stress_100k",
            .name = "Stanford Bunny High-Scale Stress (100,000 instances)",
            .meshPath = "external/3d/bunny.obj.txt",
            .instanceCount = 100000,
            .distribution = DistributionType::UNIFORM_BOX,
            .trajectory = TrajectoryType::DOLLY_ZOOM,
            .frameCount = 180,
            .seed = 5555ULL,
            .sceneExtent = 100.0f
        }
    };
}

} // namespace nosp::benchmark
