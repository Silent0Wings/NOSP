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
//   * `BuildFlythroughPath`  -- an interior camera fly-through through the
//     densest k-means cells of the instance centres (nearest-neighbour
//     ordering, Catmull-Rom smoothing, look-ahead orientation), so the demo
//     exercises frustum culling instead of "return everything".
//   * `BuildNarrowPanPath`   -- a fixed position at the densest cell with a
//     yaw/pitch sweep and a narrow FOV.
//
// The path builders return plain `Camera3D` lists plus the near/far planes
// derived from the scene radius (`near = 0.01*R`, `far = 2*R`), all window-free
// and deterministic from (scene, seed), so the demo and the unit test share the
// exact same paths (plan_culling_camera_paths.md, Golden Rules).
//
// Both are `inline` so the demo translation unit and the test translation unit
// compile the SAME code: a green test is evidence about the demo, not about a
// parallel reimplementation.

#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/camera/TrajectorySmoother.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <random>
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

// ---------------------------------------------------------------------------
// Camera paths that exercise frustum culling (culling-camera-paths).
//
// Both builders are window-free, deterministic from (scene, seed), and return
// plain `Camera3D` poses so the demo translation unit and the test translation
// unit check the exact same paths. Near/far derive from the scene bounding
// radius R (`near = 0.01*R`, `far = 2*R`): tight enough to clip geometry behind
// the camera on an interior path, loose enough to never clip the scene itself.
// ---------------------------------------------------------------------------

/// A built camera path: one `Camera3D` per frame plus its near/far planes.
struct CameraPath {
    std::vector<Camera3D> cameras; ///< one pose per frame; empty when the scene is empty
    float nearPlane = 0.1f;        ///< derived: MakeScaleAwareEpsilons(scene radius).nearPlane
    float farPlane = 1000.0f;      ///< derived: 2 * scene bounding radius
    const char* name = "orbit";    ///< stable identifier for reports and the HUD
};

/// The bounding-sphere radius of `bounds` (centre to corner). Zero for a
/// degenerate box; callers fall back to a unit radius so near/far stay finite.
[[nodiscard]] inline float SceneBoundingRadius(const BoundingBox& bounds) noexcept {
    const Vector3 center = Vector3Scale(Vector3Add(bounds.min, bounds.max), 0.5f);
    return Vector3Length(Vector3Subtract(bounds.max, center));
}

namespace detail {

/// One k-means cell: the running centroid and its membership count.
struct KMeansCell {
    Vector3 centroid{ 0.0f, 0.0f, 0.0f };
    std::size_t count = 0;
};

inline float DistanceSq(Vector3 a, Vector3 b) noexcept {
    const float dx = a.x - b.x;
    const float dy = a.y - b.y;
    const float dz = a.z - b.z;
    return dx * dx + dy * dy + dz * dz;
}

/// Deterministic k-means over instance centres: the first seed comes from
/// `seed` (std::mt19937_64), the rest by greedy farthest-point seeding, then a
/// fixed number of Lloyd iterations with a fixed visit order. Every tie
/// resolves to the lowest index, so the partition depends only on
/// (centres, seed, k). `k` is clamped to the number of centres; empty centres
/// input yields an empty cell list. Allocation happens here at path-build
/// time, never inside a per-frame loop.
[[nodiscard]] inline std::vector<KMeansCell> KMeansCells(std::span<const Vector3> centres,
                                                         std::uint64_t seed, std::size_t k) {
    std::vector<KMeansCell> cells;
    const std::size_t n = centres.size();
    if (n == 0 || k == 0) return cells;
    k = std::min(k, n);

    std::mt19937_64 rng(seed);
    std::vector<std::size_t> chosen;
    chosen.reserve(k);
    chosen.push_back(static_cast<std::size_t>(rng() % n));
    std::vector<float> minDist(n, std::numeric_limits<float>::infinity());
    while (chosen.size() < k) {
        const Vector3 last = centres[chosen.back()];
        for (std::size_t i = 0; i < n; ++i) {
            const float d = DistanceSq(centres[i], last);
            if (d < minDist[i]) minDist[i] = d;
        }
        // Strictly-greater keeps the lowest index on ties.
        std::size_t best = 0;
        float bestDist = -1.0f;
        for (std::size_t i = 0; i < n; ++i) {
            if (minDist[i] > bestDist) {
                bestDist = minDist[i];
                best = i;
            }
        }
        chosen.push_back(best);
    }

    cells.resize(k);
    for (std::size_t c = 0; c < k; ++c) {
        cells[c].centroid = centres[chosen[c]];
    }

    constexpr int kLloydIterations = 24;
    std::vector<Vector3> sum(k, Vector3{ 0.0f, 0.0f, 0.0f });
    for (int iter = 0; iter < kLloydIterations; ++iter) {
        std::fill(sum.begin(), sum.end(), Vector3{ 0.0f, 0.0f, 0.0f });
        for (std::size_t c = 0; c < k; ++c) cells[c].count = 0;

        for (std::size_t i = 0; i < n; ++i) {
            // Strictly-less keeps the lowest cell index on ties.
            std::size_t nearest = 0;
            float nearestDist = std::numeric_limits<float>::infinity();
            for (std::size_t c = 0; c < k; ++c) {
                const float d = DistanceSq(centres[i], cells[c].centroid);
                if (d < nearestDist) {
                    nearestDist = d;
                    nearest = c;
                }
            }
            cells[nearest].count += 1;
            sum[nearest] = Vector3Add(sum[nearest], centres[i]);
        }
        for (std::size_t c = 0; c < k; ++c) {
            if (cells[c].count > 0) {
                const float inv = 1.0f / static_cast<float>(cells[c].count);
                cells[c].centroid = Vector3Scale(sum[c], inv);
            }
        }
    }
    return cells;
}

/// Indices of the `take` densest cells, ordered by a greedy nearest-neighbour
/// chain that starts at the densest cell. Ties resolve to the lowest cell
/// index, so the order is deterministic for a fixed cell list.
[[nodiscard]] inline std::vector<std::size_t> DensestCellsByNNChain(
    std::span<const KMeansCell> cells, std::size_t take) {
    std::vector<std::size_t> order;
    const std::size_t k = cells.size();
    if (k == 0) return order;
    take = std::min(take, k);

    std::vector<std::size_t> byDensity(k);
    for (std::size_t c = 0; c < k; ++c) byDensity[c] = c;
    std::stable_sort(byDensity.begin(), byDensity.end(), [&](std::size_t a, std::size_t b) {
        return cells[a].count > cells[b].count; // stable: index order on ties
    });

    std::vector<bool> used(k, false);
    std::size_t current = byDensity[0];
    order.push_back(current);
    used[current] = true;
    while (order.size() < take) {
        std::size_t next = 0;
        float bestDist = std::numeric_limits<float>::infinity();
        bool found = false;
        for (std::size_t c = 0; c < k; ++c) {
            if (used[c]) continue;
            const float d = DistanceSq(cells[c].centroid, cells[current].centroid);
            if (d < bestDist) { // strictly-less: lowest index on ties
                bestDist = d;
                next = c;
                found = true;
            }
        }
        if (!found) break; // every remaining cell used (cannot happen: take <= k)
        used[next] = true;
        order.push_back(next);
        current = next;
    }
    return order;
}

/// Instance centres (world AABBs' midpoints) in id order.
[[nodiscard]] inline std::vector<Vector3> InstanceCentres(const DemoScene& scene) {
    std::vector<Vector3> centres;
    centres.reserve(scene.worldBounds.size());
    for (const BoundingBox& b : scene.worldBounds) {
        centres.push_back(Vector3Scale(Vector3Add(b.min, b.max), 0.5f));
    }
    return centres;
}

/// An up hint guaranteed not to be parallel to `forward`.
[[nodiscard]] inline Vector3 UpHintFor(Vector3 forward) noexcept {
    return (std::fabs(forward.y) < 0.99f) ? Vector3{ 0.0f, 1.0f, 0.0f }
                                          : Vector3{ 1.0f, 0.0f, 0.0f };
}

} // namespace detail

/// Designed constants of the fly-through (plan_culling_camera_paths.md §4,
/// "primary": interior path, FOV 30-45 deg, 10-30 s).
inline constexpr float kFlythroughFovDeg = 35.0f;     ///< inside the designed 30-45 deg band
inline constexpr int kFlythroughClusterCount = 8;     ///< k-means cells over the instance centres
inline constexpr std::size_t kFlythroughWaypointCount = 6; ///< densest cells visited, in NN order
inline constexpr std::uint64_t kPanClusterSeed = 20261007u; ///< fixed seed: the pan is fully deterministic

/// Build the interior fly-through (plan Stage 1, Item 1): waypoints at the
/// centroids of the densest k-means cells of the instance centres, ordered by
/// nearest neighbour, smoothed with `nosp::camera::TrajectorySmoother`, with
/// the orientation derived from a look-ahead along the tangent. `fovDeg` is
/// clamped to the designed 30-45 deg band; non-finite or non-positive
/// `seconds`/`fps` fall back to a 10 s @ 30 fps path. Deterministic from
/// (scene, seed): same inputs give a byte-identical camera list.
[[nodiscard]] inline CameraPath BuildFlythroughPath(const DemoScene& scene, std::uint64_t seed,
                                                    float seconds, float fps,
                                                    float fovDeg = kFlythroughFovDeg) {
    CameraPath path;
    path.name = "flythrough";

    float radius = SceneBoundingRadius(scene.sceneBounds);
    if (!(radius > 0.0f) || !std::isfinite(radius)) radius = 1.0f;
    path.nearPlane = nosp::render::MakeScaleAwareEpsilons(radius).nearPlane; // 1% of R
    path.farPlane = 2.0f * radius;

    const std::vector<Vector3> centres = detail::InstanceCentres(scene);
    if (centres.empty()) return path;

    if (!std::isfinite(seconds) || seconds <= 0.0f) seconds = 10.0f;
    if (!std::isfinite(fps) || fps <= 0.0f) fps = 30.0f;
    seconds = std::clamp(seconds, 1.0f, 120.0f);
    fps = std::clamp(fps, 1.0f, 240.0f);
    std::size_t poseCount = static_cast<std::size_t>(std::lround(seconds * fps));
    poseCount = std::clamp(poseCount, std::size_t{ 2 }, std::size_t{ 100000 });

    if (!std::isfinite(fovDeg)) fovDeg = kFlythroughFovDeg;
    fovDeg = std::clamp(fovDeg, 30.0f, 45.0f);

    const std::vector<detail::KMeansCell> cells =
        detail::KMeansCells(centres, seed, kFlythroughClusterCount);
    const std::vector<std::size_t> waypoints =
        detail::DensestCellsByNNChain(cells, kFlythroughWaypointCount);

    // Positions only: the smoother carries positions; orientation is rebuilt
    // per sample from the tangent look-ahead below, so waypoint quaternions
    // stay identity.
    std::vector<nosp::camera::TrajectorySample> samples;
    samples.reserve(waypoints.size());
    for (const std::size_t cellIdx : waypoints) {
        nosp::camera::TrajectorySample s;
        s.position = cells[cellIdx].centroid;
        s.fovyDeg = fovDeg;
        samples.push_back(s);
    }
    if (samples.empty()) return path;

    const nosp::camera::TrajectorySmoother smoother =
        nosp::camera::TrajectorySmoother::Build(std::span<const nosp::camera::TrajectorySample>(samples));
    if (smoother.Empty()) return path;

    // Look-ahead along the tangent: far enough that the view direction is
    // stable, a fraction of the scene radius so it stays inside the cluster.
    const float lookAhead = 0.5f * radius;

    path.cameras.reserve(poseCount);
    for (std::size_t k = 0; k < poseCount; ++k) {
        const float t = (poseCount > 1) ? static_cast<float>(k) / static_cast<float>(poseCount - 1)
                                        : 0.0f;
        const nosp::camera::TrajectoryPose pose = smoother.SampleAt(t);
        const Vector3 forward = Vector3Normalize(pose.tangent);

        Camera3D cam{};
        cam.position = pose.position;
        cam.target = Vector3Add(pose.position, Vector3Scale(forward, lookAhead));
        cam.up = detail::UpHintFor(forward);
        cam.fovy = pose.fovyDeg;
        cam.projection = CAMERA_PERSPECTIVE;
        path.cameras.push_back(cam);
    }
    return path;
}

/// Build the narrow-FOV pan (plan Stage 1, Item 2): a fixed camera position at
/// the densest k-means cell of the instance centres, sweeping yaw from
/// -sweepDeg/2 to +sweepDeg/2 while pitch sweeps from -sweepDeg/4 to
/// +sweepDeg/4 (clamped to +/-60 deg) over `kNarrowPanPoseCount` poses.
/// Deterministic: no random input at all.
[[nodiscard]] inline CameraPath BuildNarrowPanPath(const DemoScene& scene, float fovDeg,
                                                   float sweepDeg) {
    constexpr std::size_t kNarrowPanPoseCount = 512;

    CameraPath path;
    path.name = "pan";

    float radius = SceneBoundingRadius(scene.sceneBounds);
    if (!(radius > 0.0f) || !std::isfinite(radius)) radius = 1.0f;
    path.nearPlane = nosp::render::MakeScaleAwareEpsilons(radius).nearPlane; // 1% of R
    path.farPlane = 2.0f * radius;

    const std::vector<Vector3> centres = detail::InstanceCentres(scene);
    if (centres.empty()) return path;

    if (!std::isfinite(fovDeg)) fovDeg = 30.0f;
    fovDeg = std::clamp(fovDeg, 1.0f, 179.0f);
    if (!std::isfinite(sweepDeg)) sweepDeg = 60.0f;
    sweepDeg = std::clamp(sweepDeg, 1.0f, 360.0f);

    const std::vector<detail::KMeansCell> cells =
        detail::KMeansCells(centres, kPanClusterSeed, kFlythroughClusterCount);
    const std::vector<std::size_t> densest =
        detail::DensestCellsByNNChain(cells, 1);
    if (densest.empty()) return path;
    const Vector3 position = cells[densest[0]].centroid;

    const float pitchAmp = std::min(60.0f, 0.25f * sweepDeg) * DEG2RAD;
    const float yawAmp = 0.5f * sweepDeg * DEG2RAD;

    path.cameras.reserve(kNarrowPanPoseCount);
    for (std::size_t k = 0; k < kNarrowPanPoseCount; ++k) {
        const float f = (kNarrowPanPoseCount > 1)
                            ? static_cast<float>(k) / static_cast<float>(kNarrowPanPoseCount - 1)
                            : 0.0f;
        const float yaw = (2.0f * f - 1.0f) * yawAmp;
        const float pitch = (2.0f * f - 1.0f) * pitchAmp;
        const float cosPitch = std::cos(pitch);
        const Vector3 forward{ std::sin(yaw) * cosPitch, std::sin(pitch), -std::cos(yaw) * cosPitch };

        Camera3D cam{};
        cam.position = position;
        cam.target = Vector3Add(position, Vector3Scale(forward, radius));
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = fovDeg;
        cam.projection = CAMERA_PERSPECTIVE;
        path.cameras.push_back(cam);
    }
    return path;
}

} // namespace nosp::spatial::demo
