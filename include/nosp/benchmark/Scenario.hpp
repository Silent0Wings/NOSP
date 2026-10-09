#pragma once

#include "nosp/Core.hpp"
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::benchmark {

enum class DistributionType : std::uint8_t {
    UNIFORM_BOX = 0,
    GAUSSIAN_CLUSTER = 1,
    DIAGONAL_BAND = 2,
    TOWER_STACK = 3
};

enum class TrajectoryType : std::uint8_t {
    FULL_SPHERE_ORBIT = 0,
    EQUATORIAL_ORBIT = 1,
    POLAR_CAP_HOLDOUT = 2,
    DOLLY_ZOOM = 3,
    FLY_THROUGH = 4
};

/// Parameters defining a reproducible benchmark scenario.
struct ScenarioConfig {
    std::string id = "";
    std::string name = "";
    std::string meshPath = "external/3d/bunny.obj.txt";
    std::size_t instanceCount = 1000;
    DistributionType distribution = DistributionType::UNIFORM_BOX;
    TrajectoryType trajectory = TrajectoryType::EQUATORIAL_ORBIT;
    std::uint32_t frameCount = 120;
    std::uint64_t seed = 1337ULL;
    float sceneExtent = 50.0f;
};

/// A generated instance in world space.
struct InstanceData {
    std::size_t id;
    Matrix transform;
    BoundingBox worldBounds;
};

/// Benchmark Scenario Suite: Manages scene instance distributions, camera
/// trajectories, deterministic replays, and manifest definitions.
class Scenario {
public:
    static constexpr char kTrajectoryMagic[8] = { 'N', 'O', 'S', 'P', 'T', 'R', 'A', 'J' };
    static constexpr std::uint32_t kTrajectoryVersion = 1;

    explicit Scenario(ScenarioConfig config);

    [[nodiscard]] const ScenarioConfig& GetConfig() const noexcept { return config_; }

    /// Deterministically generates instances according to the scenario distribution and seed.
    [[nodiscard]] std::vector<InstanceData> GenerateInstances(const BoundingBox& meshLocalBounds) const;

    /// Evaluates the complete sequence of Camera3D poses for this scenario's trajectory.
    [[nodiscard]] std::vector<Camera3D> GenerateTrajectory(const BoundingBox& sceneBounds) const;

    /// Binary save of camera trajectory poses for bit-identical replay.
    [[nodiscard]] static bool SaveTrajectoryBinary(const std::filesystem::path& path,
                                                  std::span<const Camera3D> poses);

    /// Binary load of camera trajectory poses with magic and version checks.
    [[nodiscard]] static bool LoadTrajectoryBinary(const std::filesystem::path& path,
                                                  std::vector<Camera3D>& outPoses);

    /// Load scenario manifest from JSON.
    [[nodiscard]] static std::vector<ScenarioConfig> LoadManifest(const std::filesystem::path& manifestPath);

    /// Save scenario manifest to JSON.
    [[nodiscard]] static bool SaveManifest(const std::filesystem::path& manifestPath,
                                          std::span<const ScenarioConfig> scenarios);

    /// Get standard project benchmark scenario presets.
    [[nodiscard]] static std::vector<ScenarioConfig> GetStandardPresets();

private:
    ScenarioConfig config_;
};

} // namespace nosp::benchmark
