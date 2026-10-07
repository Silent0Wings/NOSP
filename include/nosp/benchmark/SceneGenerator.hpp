#pragma once

// Test Scene Generator (test-scene-generator): deterministic multi-instance
// scenes for culling baselines, parity tests and benchmarks.
//
// WHY THIS EXISTS. Culling baselines, parity tests and benchmarks must all be
// scored on identical, replayable inputs, but scene generation was ad hoc
// (`Scenario::GenerateInstances` and `InstancedRendererDemo::BuildInstances`
// each rolled their own). This module turns one `uint64_t` seed into a
// byte-for-byte reproducible scene: a vector of world transforms plus their
// precomputed world AABBs, at a controllable scale and distribution, with
// binary save/load so two runs can replay the exact same bytes.
//
// Golden rule: determinism is the product. One seed => one scene, byte for
// byte. The PRNG algorithm and the draw order are part of the contract, so
// neither uses `std::` distributions (their output is implementation-defined)
// -- raw `std::mt19937_64` words are mapped to values with an explicit,
// documented formula instead.

#include "nosp/Core.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::benchmark {

// The four required distribution modes (the same vocabulary the demo/backlog
// uses; the enum is local to this module so it can never drift from
// `Scenario::DistributionType`).
enum class SceneDistribution : std::uint8_t {
    UNIFORM_BOX = 0,       ///< Uniform positions in a box, flattened on Y
    GAUSSIAN_CLUSTER = 1,  ///< Four Gaussian clusters spread across the extent
    DIAGONAL_BAND = 2,     ///< A noisy band along the x ~ y ~ z diagonal
    TOWER_STACK = 3        ///< Deterministic Y-stacked spiral tower
};

/// Everything `GenerateScene` needs. `meshLocalBounds` is the AABB of the mesh
/// each instance will draw, expressed in the mesh's LOCAL frame; the generated
/// `SceneInstance::transform` maps that local AABB to world space, and
/// `SceneInstance::worldBounds` is its exact world AABB.
struct SceneSpec {
    SceneDistribution distribution = SceneDistribution::UNIFORM_BOX;
    std::uint64_t instanceCount = 1000;
    std::uint64_t seed = 1337ULL;
    float extent = 20.0f;              ///< Half-extent of the placement volume
    BoundingBox meshLocalBounds{};     ///< Local AABB of the instanced mesh
};

// Named scale presets: the instance-count levels every benchmark/tool must be
// able to reproduce from a seed. They name counts, not a size factor.
inline constexpr std::uint64_t kScalePreset1k = 1000;
inline constexpr std::uint64_t kScalePreset10k = 10000;
inline constexpr std::uint64_t kScalePreset100k = 100000;

/// One generated instance: the world transform and the exact world AABB of the
/// mesh's local AABB under that transform. The vector index is the object id.
struct SceneInstance {
    Matrix transform;       ///< scale -> rotate -> translate (column-major)
    BoundingBox worldBounds;///< Arvo-transform of `meshLocalBounds` by `transform`
};

// Scene-file identity: 8-byte magic + version + counts, then one record per
// instance (16 matrix floats + 6 AABB floats). Little-endian float layout,
// mirroring `Scenario`'s trajectory IO.
inline constexpr char kSceneMagic[8] = { 'N', 'O', 'S', 'P', 'S', 'C', 'E', 'N' };
inline constexpr std::uint32_t kSceneVersion = 1;

/// Deterministically generate a scene from \p spec. Returns a vector with
/// exactly `spec.instanceCount` instances, reserved once up front (no growth
/// inside the loop). The same spec always yields byte-identical results.
[[nodiscard]] std::vector<SceneInstance> GenerateScene(const SceneSpec& spec);

/// Preset helper: a `SceneSpec` at one of the scale presets. Every preset flows
/// through the same seed path, so `(preset, seed, extent, bounds)` fully
/// determines the scene.
[[nodiscard]] SceneSpec MakeScenePreset(SceneDistribution distribution,
                                        std::uint64_t instanceCount,
                                        std::uint64_t seed, float extent,
                                        const BoundingBox& meshLocalBounds);

/// Human-readable distribution name (for HUDs and test output).
[[nodiscard]] const char* SceneDistributionName(SceneDistribution distribution) noexcept;

/// Binary save of a scene for bit-identical replay. Returns false when the file
/// cannot be written.
[[nodiscard]] bool SaveSceneBinary(const std::filesystem::path& path,
                                   std::span<const SceneInstance> instances);

/// Binary load with magic and version checks. A wrong magic or version is
/// rejected loudly (a message on stderr) and returns false. `outInstances` is
/// untouched on failure.
[[nodiscard]] bool LoadSceneBinary(const std::filesystem::path& path,
                                   std::vector<SceneInstance>& outInstances);

} // namespace nosp::benchmark
