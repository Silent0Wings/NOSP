#pragma once

// Window-free demo scene for NOSPNeuralIndexDemo (neural-index-demo-bunny-instances).
//
// This header owns the two pure functions the demo and its unit test share:
//
//   * `BuildBunnyInstanceScene` -- the canonical bunny instanced through
//     `nosp::benchmark::GenerateScene`, exposed without a window so a test can
//     assert the exact same geometry the demo draws.
//   * `CompareVisibleSets`   -- a set-exact symmetric-difference parity metric
//     (counts only, no allocation) that replaces the demo's old element-wise
//     loop, which undercounted mismatches on a shifted-element difference.
//
// Both are `inline` so the demo translation unit and the test translation unit
// compile the SAME code: a green test is evidence about the demo, not about a
// parallel reimplementation.

#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial::demo {

/// The assembled scene. `instances[i].transform` maps the unit-sphere bunny to
/// world space and `worldBounds[i]` is the exact world AABB the spatial indices
/// are built from; the two always describe the same object, and `worldBounds`
/// is what `NOSPNeuralIndex` / `BruteForceIndex` consume.
struct DemoScene {
    std::vector<nosp::benchmark::SceneInstance> instances; ///< transform + world AABB
    std::vector<BoundingBox> worldBounds;                  ///< what the indices are built from
    BoundingBox sceneBounds{};                             ///< union of `worldBounds`
    std::string meshSha256;                                ///< canonical bunny identity (pin)
};

/// The unit-sphere bunny used for instancing: triangles to upload to the GPU
/// plus the exact local AABB `GenerateScene` was given, so the drawn mesh and
/// the culled AABBs can never disagree about the mesh's local frame.
struct BunnyInstanceMesh {
    std::vector<nosp::spatial::Triangle> triangles; ///< unit-sphere normalized
    BoundingBox localBounds{};                      ///< bounds of `triangles`
    std::string meshSha256;                         ///< canonical bunny identity (pin)
    bool ok = false;                                ///< false when the asset is absent
};

/// Load the canonical bunny and normalize it to the unit sphere. When the asset
/// is missing or unreadable, `ok` is false and `error` names the problem; there
/// is no synthetic fallback (the demo must exit 2 rather than draw a stand-in).
[[nodiscard]] inline BunnyInstanceMesh LoadBunnyInstanceMesh(std::string& error,
                                                             const std::string& startDir = {});

/// Build the demo scene from \p spec plus the canonical bunny. The spec's
/// `meshLocalBounds` is replaced by the loaded bunny's unit-sphere bounds so the
/// transforms and AABBs describe the real mesh. On failure `instances` is empty
/// and `error` is filled; the caller must not substitute geometry.
[[nodiscard]] inline DemoScene BuildBunnyInstanceScene(const nosp::benchmark::SceneSpec& spec,
                                                       std::string& error,
                                                       const std::string& startDir = {});

/// Set-exact parity result: how many ids each side holds that the other lacks.
struct ParityResult {
    std::size_t onlyIndex = 0;   ///< ids in `sortedIndex` but not `sortedOracle`
    std::size_t onlyOracle = 0;  ///< ids in `sortedOracle` but not `sortedIndex`

    /// The symmetric difference |A △ B| = onlyIndex + onlyOracle.
    [[nodiscard]] std::size_t SymmetricDifference() const noexcept { return onlyIndex + onlyOracle; }

    /// Exact parity: neither side has an id the other lacks.
    [[nodiscard]] bool Exact() const noexcept { return onlyIndex == 0 && onlyOracle == 0; }
};

/// Set-exact comparison of two SORTED index lists. Counts only, no allocation:
/// a two-pointer merge that advances past equal ids and tallies the unpaired
/// ones. Correct for a one-shifted-element difference, which the demo's old
/// element-wise loop miscounted.
[[nodiscard]] inline ParityResult CompareVisibleSets(std::span<const std::size_t> sortedIndex,
                                                     std::span<const std::size_t> sortedOracle) noexcept {
    ParityResult r;
    std::size_t i = 0;
    std::size_t j = 0;
    while (i < sortedIndex.size() && j < sortedOracle.size()) {
        if (sortedIndex[i] == sortedOracle[j]) {
            ++i;
            ++j;
        } else if (sortedIndex[i] < sortedOracle[j]) {
            ++r.onlyIndex;
            ++i;
        } else {
            ++r.onlyOracle;
            ++j;
        }
    }
    r.onlyIndex += sortedIndex.size() - i;
    r.onlyOracle += sortedOracle.size() - j;
    return r;
}

inline BunnyInstanceMesh LoadBunnyInstanceMesh(std::string& error, const std::string& startDir) {
    error.clear();
    BunnyInstanceMesh out;

    const std::string resolved = nosp::render::ResolveBunnyAssetPath(startDir);
    if (resolved.empty()) {
        error = "canonical bunny not found at external/3d/bunny.obj.txt "
                "(run scripts/setup_dependencies.ps1); refusing to substitute synthetic geometry";
        return out;
    }

    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(resolved);
    if (!loaded.ok || loaded.mesh.Empty()) {
        error = "cannot read or parse " + resolved;
        return out;
    }

    (void)nosp::render::NormalizeToUnitSphere(loaded.mesh);
    out.triangles = std::move(loaded.mesh.triangles);
    out.localBounds = loaded.mesh.bounds;
    out.meshSha256 = nosp::render::kBunnyAssetSha256;
    out.ok = true;
    return out;
}

inline DemoScene BuildBunnyInstanceScene(const nosp::benchmark::SceneSpec& spec,
                                         std::string& error, const std::string& startDir) {
    DemoScene scene;

    const BunnyInstanceMesh mesh = LoadBunnyInstanceMesh(error, startDir);
    if (!mesh.ok) {
        return scene; // instances empty; error already set
    }

    nosp::benchmark::SceneSpec effective = spec;
    effective.meshLocalBounds = mesh.localBounds;

    scene.instances = nosp::benchmark::GenerateScene(effective);
    scene.meshSha256 = mesh.meshSha256;

    scene.worldBounds.reserve(scene.instances.size());
    bool seen = false;
    for (const auto& inst : scene.instances) {
        scene.worldBounds.push_back(inst.worldBounds);
        if (!seen) {
            scene.sceneBounds = inst.worldBounds;
            seen = true;
        } else {
            scene.sceneBounds.min = Vector3Min(scene.sceneBounds.min, inst.worldBounds.min);
            scene.sceneBounds.max = Vector3Max(scene.sceneBounds.max, inst.worldBounds.max);
        }
    }
    return scene;
}

} // namespace nosp::spatial::demo
