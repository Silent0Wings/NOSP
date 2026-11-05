#pragma once
// Per-Instance View Bucket (idea 37), Stage 1 Item 7: scene specs, instance generation and scripted paths.
#include "nosp/Core.hpp"
#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/pivb/InstanceRef.hpp"
#include "nosp/render/MeshAsset.hpp"

#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::pivb {

struct PivbSceneSpec {
    std::string id;
    std::string mesh;                 // catalog name; the bucket lives in <buckets>/<mesh>/
    std::filesystem::path path;
    std::string sha256;
    benchmark::SceneDistribution distribution = benchmark::SceneDistribution::UNIFORM_BOX;
    std::uint64_t instanceCount = 0;
    std::uint64_t layoutSeed = 0;
    float extentInMeshRadii = 0.0f;
};

/// Schema pivb-scenes-v1. Unknown schema, duplicate ids or a bad field are refused.
[[nodiscard]] bool LoadPivbScenes(const std::filesystem::path& file, std::vector<PivbSceneSpec>& out, std::string& err);

/// Missing file, hash mismatch and an empty mesh are all refused. A stand-in mesh is never used (rule 9).
[[nodiscard]] bool LoadPivbMesh(const std::filesystem::path& meshPath, const std::string& sha256,
                                render::MeshData& out, std::string& err);

/// Deterministic instances from GenerateScene: extent = extentInMeshRadii * half the bucket's bounds diagonal.
[[nodiscard]] bool MakeSceneInstances(const PivbSceneSpec& spec, const SharedBucket& bucket,
                                      std::vector<InstanceRef>& out, std::string& err);

[[nodiscard]] BoundingBox SceneBounds(std::span<const InstanceRef> instances) noexcept;

enum class PathKind : std::uint8_t { SlowOrbit = 0, FastOrbit = 1, PoleCrossing = 2, Teleport = 3 };
inline constexpr std::uint32_t kPathCount = 4;
inline constexpr std::uint32_t kTeleportEvery = 10;

[[nodiscard]] const char* PathName(PathKind kind) noexcept;
[[nodiscard]] bool ParsePathKind(const std::string& name, PathKind& out) noexcept;

/// Cameras at AutoRadius(scene bounds): slow orbit (30 degrees total), fast orbit (360 degrees), a great circle through
/// the +Y pole, and a jump every 10 frames to a direction drawn from raw mt19937_64 words seeded by `seed`.
void MakePathFrames(const BoundingBox& sceneBounds, PathKind kind, std::uint32_t frames, std::uint64_t seed,
                    std::vector<Camera3D>& out);

/// Camera radius of the scripted paths.
[[nodiscard]] float PathRadius(const BoundingBox& sceneBounds);

} // namespace nosp::pivb
