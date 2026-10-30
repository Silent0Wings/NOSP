#pragma once
// Directional Scene Buckets (idea 34), Stage 1 Item 2: scene spec + assembled scene.
#include "nosp/Core.hpp"
#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::dsb {

struct DsbMeshPart {
    std::string catalogName;          // "bunny", "curved_torus", ...
    std::filesystem::path path;       // repo-relative OBJ(.txt)
    std::string sha256;               // verified at load; mismatch -> refuse
    std::uint64_t instanceCount = 1;
    benchmark::SceneDistribution layout = benchmark::SceneDistribution::UNIFORM_BOX;
    std::uint64_t layoutSeed = 0;
    float extent = 1.0f;              // in units of the scene's largest mesh radius
};

struct DsbSceneSpec {
    std::string id;                   // "S01".."S10" or "V<base>_<k>"
    std::vector<DsbMeshPart> parts;
    Quaternion rotation{0, 0, 0, 1};  // applied to the whole assembled scene
    Vector3 scale{1, 1, 1};
};

inline constexpr std::uint32_t kDsbTriangleBudget = 262144;

struct DsbScene {
    std::vector<spatial::Triangle> tris;        // world space
    std::vector<BoundingBox> instanceBounds;    // one per instance (reported, culling is triangle level)
    std::vector<std::uint32_t> triInstance;     // tris[i] belongs to instance triInstance[i]
    BoundingBox bounds{};
    std::array<std::uint8_t, 32> sceneHash{};   // SHA-256 over spec + triangle bytes
};

/// Refusals: missing file, sha mismatch, triangle count > kDsbTriangleBudget,
/// degenerate scene (zero-volume bounds). `err` is set on false.
[[nodiscard]] bool AssembleScene(const DsbSceneSpec& spec, const std::filesystem::path& repoRoot,
                                 DsbScene& out, std::string& err);

[[nodiscard]] bool LoadSceneSpecs(const std::filesystem::path& json, std::vector<DsbSceneSpec>& out,
                                  std::string& err);

} // namespace nosp::dsb
