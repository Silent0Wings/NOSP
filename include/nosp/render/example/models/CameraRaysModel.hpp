#pragma once

// CameraRaysModel -- the window-free half of example E03 (`nosp_ex_camera_rays`).
//
// Pipeline piece: RAY GENERATION. The model generates the M x M camera ray grid
// with the real `ViewpointMetricProfiler::GenerateRayGrid`, builds a real BVH
// over the real bunny triangles with `SplitConstrainedBuilder::BuildDefaultSAH`,
// traces it with the real `nosp::spatial::TraceRaySet` / `TraverseRay` kernel,
// profiles it with the real `ViewpointMetricProfiler::ProfileViewpoint`, and
// classifies visibility with the real `BruteForceIndex` oracle.
//
// THE HIT SET IS NEVER COMPUTED BY A PRIVATE RAY/TRIANGLE TEST. The oracle side
// of the parity invariant is a linear scan that calls the production
// `nosp::spatial::detail::TriIntersect` (the same Moller-Trumbore the BVH kernel
// uses) over every triangle -- the classic brute-force strategy, with the
// production primitive test. There is no hand-rolled intersection routine in this
// file or in CameraRaysModel.cpp.
//
// Step levels:
//   Level 0 "per-ray"  M*M steps: one ray of the grid per step.
//   Level 1 "per-row"  M steps: one full row of the grid per step.
//
// Invariants (all also evaluated by `--verify`, which walks every level-0 step):
//   * the ray count is exactly M*M, all directions unit length and inside the
//     frustum, and every ray origin is on the camera near plane;
//   * the re-originated ray set (origin := camera position, direction unchanged)
//     has exactly the same origins as the camera and the same hit set, so "the
//     rays are emitted from the camera" is checked, not asserted;
//   * for every revealed ray the BVH traversal's hit set equals the brute-force
//     oracle's hit set bit-for-bit, with matching hit distance;
//   * every triangle hit by a revealed ray is inside the frustum, which the
//     `BruteForceIndex` oracle confirms independently;
//   * `ViewpointMetricProfiler::ProfileViewpoint`'s hit count equals the hit
//     count of the traversal the example displays.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"  // IExampleHost
#include "nosp/render/example/SceneDrawMath.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/SpatialIndex.hpp"        // BruteForceIndex (the oracle)
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <ostream>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class CameraRaysModel final : public IStepModel, public IExampleHost {
public:
    // -----------------------------------------------------------------------
    // Step levels and frozen ray-grid geometry
    // -----------------------------------------------------------------------

    static constexpr std::uint32_t kLevelPerRay = 0;
    static constexpr std::uint32_t kLevelPerRow = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    /// Grid resolution handed to `GenerateRayGrid` (it clamps to [16, 128]; 16 is
    /// the clamped minimum, so the grid is exactly what this constant says).
    static constexpr std::uint32_t kGridResolution = 16;
    static constexpr float kAspectRatio = 1.0f;
    /// The profiler's frozen clip planes (ViewpointMetricProfiler.cpp).
    // Draws the profiled ray frustum: must be the collector's frozen ray-grid near
    // plane (frozen-near-plane-coupling, 2026-10-17), never an independent literal.
    static constexpr float kNearPlane = static_cast<float>(nosp::camera::ViewpointMetricProfiler::kRayGridNearPlane);
    static constexpr float kFarPlane = 1000.0f;
    /// Orbit pose parameters used to place the profiled camera.
    static constexpr float kFovyDeg = 45.0f;
    static constexpr float kFitMargin = 1.15f;

    [[nodiscard]] static constexpr std::size_t RayCount() noexcept {
        return static_cast<std::size_t>(kGridResolution) * kGridResolution;
    }

    // -----------------------------------------------------------------------
    // IExampleHost
    // -----------------------------------------------------------------------

    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // -----------------------------------------------------------------------
    // IStepModel
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;

    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }

    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // -----------------------------------------------------------------------
    // Accessors used by the view and by the unit test
    // -----------------------------------------------------------------------

    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    [[nodiscard]] std::size_t CurrentStep() const noexcept { return step_; }
    /// How many rays of the grid the current step has revealed.
    [[nodiscard]] std::size_t RevealedRays() const noexcept { return revealed_; }
    /// Row index shown at level 1 (0 at level 0).
    [[nodiscard]] std::size_t CurrentRow() const noexcept { return currentRow_; }

    [[nodiscard]] const Camera3D& Camera() const noexcept { return camera_; }
    /// Orthonormal camera basis: forward, right, up.
    [[nodiscard]] Vec3 Forward() const noexcept { return forward_; }
    [[nodiscard]] Vec3 Right() const noexcept { return right_; }
    [[nodiscard]] Vec3 Up() const noexcept { return up_; }

    /// The production ray grid, verbatim from `GenerateRayGrid`.
    [[nodiscard]] std::span<const Ray> Rays() const noexcept { return rays_; }
    /// The same directions emitted from the camera position.
    [[nodiscard]] std::span<const Ray> CameraOriginRays() const noexcept { return eyeRays_; }
    /// BVH traversal results over `Rays()` (the path the example displays).
    [[nodiscard]] std::span<const nosp::spatial::RayHit> Hits() const noexcept { return hits_; }
    /// Brute-force oracle results (production `detail::TriIntersect`, linear scan).
    [[nodiscard]] std::span<const nosp::spatial::RayHit> BruteForceHits() const noexcept {
        return bruteHits_;
    }
    /// BVH traversal results over `CameraOriginRays()`.
    [[nodiscard]] std::span<const nosp::spatial::RayHit> CameraOriginHits() const noexcept {
        return eyeHits_;
    }

    [[nodiscard]] bool IsHit(std::size_t index) const noexcept {
        return index < hits_.size() && hits_[index].t >= 0.0f;
    }
    /// World-space hit point of ray `index` (the camera position for a miss).
    [[nodiscard]] Vector3 HitPoint(std::size_t index) const noexcept;

    [[nodiscard]] std::size_t HitCount() const noexcept { return hitCount_; }
    [[nodiscard]] std::size_t MissCount() const noexcept { return missCount_; }
    [[nodiscard]] std::size_t RevealedHitCount() const noexcept;

    [[nodiscard]] std::size_t BvhNodeCount() const noexcept { return bvh_.nodes.size(); }
    [[nodiscard]] std::size_t TriangleCount() const noexcept { return mesh_.TriangleCount(); }
    [[nodiscard]] const nosp::camera::ViewpointMetrics& Metrics() const noexcept { return metrics_; }
    [[nodiscard]] const nosp::spatial::TraversalStats& TraversalStatsRef() const noexcept {
        return traversalStats_;
    }

    /// The `BruteForceIndex` visible set for the camera frustum.
    [[nodiscard]] std::span<const std::size_t> VisibleTriangles() const noexcept {
        return visibleTriangles_;
    }
    [[nodiscard]] bool IsTriangleVisible(std::size_t triangle) const noexcept {
        return triangle < visibleMask_.size() && visibleMask_[triangle] != 0;
    }

    /// The 8 frustum corners produced by the production `FrustumCorners`, in its
    /// documented order (near BL, BR, TR, TL, then far), for the wireframe.
    [[nodiscard]] std::span<const Vec3> FrustumCornerPoints() const noexcept {
        return frustumCorners_;
    }

    [[nodiscard]] bool Ready() const noexcept { return ready_; }
    [[nodiscard]] bool GridDeterministic() const noexcept { return gridDeterministic_; }
    [[nodiscard]] bool HitSetMatchesOracle() const noexcept { return hitSetMatchesOracle_; }
    [[nodiscard]] bool HitSetMatchesCameraOrigin() const noexcept {
        return hitSetMatchesCameraOrigin_;
    }
    [[nodiscard]] std::size_t HitPrimMismatches() const noexcept { return hitPrimMismatches_; }

    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return mesh_.triangles;
    }

private:
    void EnsurePrepared();

    nosp::render::MeshData mesh_{};
    std::string meshPath_{};
    std::uint64_t seed_ = 0;

    Camera3D camera_{};
    Vec3 forward_{};
    Vec3 right_{};
    Vec3 up_{};

    std::vector<Ray> rays_{};
    std::vector<Ray> eyeRays_{};
    std::vector<nosp::spatial::RayHit> hits_{};
    std::vector<nosp::spatial::RayHit> bruteHits_{};
    std::vector<nosp::spatial::RayHit> eyeHits_{};
    std::vector<std::uint8_t> visibleMask_{};
    std::vector<std::size_t> visibleTriangles_{};
    std::array<Vec3, 8> frustumCorners_{};

    nosp::spatial::FlatBVH bvh_{};
    nosp::spatial::BuildArena arena_{};
    nosp::spatial::TraversalStats traversalStats_{};
    nosp::camera::ViewpointMetrics metrics_{};

    std::size_t hitCount_ = 0;
    std::size_t missCount_ = 0;
    std::size_t hitPrimMismatches_ = 0;

    bool prepared_ = false;
    bool ready_ = false;
    bool gridDeterministic_ = false;
    bool hitSetMatchesOracle_ = false;
    bool hitSetMatchesCameraOrigin_ = false;

    std::uint32_t level_ = kLevelPerRay;
    std::size_t step_ = 0;
    std::size_t revealed_ = 0;
    std::size_t currentRow_ = 0;
};

} // namespace nosp::render::example
