#pragma once

// CompareBackendsModel -- the window-free half of E12, `nosp_ex_compare_backends`
// (plan_pipeline_stage_examples.md section 1.2, row E12).
//
// PIPELINE PIECE: the final comparison. Step levels: level 0 = per backend,
// level 1 = per view.
//
// WHAT IS REAL HERE, TODAY (and therefore steps, narrates and verifies)
// ---------------------------------------------------------------------
//   * the shared view set -- `OrbitRig::Generate` over the real bunny bounds,
//     built ONCE and stored, so every backend is handed the very same
//     `nosp::spatial::Frustum` object for a given view. The evidence is
//     checkable: `FrustumUseCount(view)` counts the queries that consumed that
//     view's stored frustum, and it must be exactly `kBackendCount`.
//   * the object set -- one AABB per triangle of the LOADED mesh, in mesh order.
//     It is real geometry reduced from real data. It is NOT the harness's
//     generated scenario scene, which has not landed (see below).
//   * five real `SpatialIndex` backends, built over that one object span:
//     `BruteForceIndex` (the oracle), `UniformGridIndex`, `OctreeIndex`,
//     `BVHIndex`, and `NOSPNeuralIndex` (view-dependent: each view's camera is
//     handed to it through `PrepareBackendForView` before its timed Query);
//   * the real `Query` contract: the oracle's output is ascending and unique,
//     and every backend must return EXACTLY the oracle's visible set.
//
// THE INVARIANTS THAT ARE CHECKABLE
// ---------------------------------
//   * identical view set: one Frustum per view, fed unchanged to every backend;
//   * oracle parity: for every (view, backend) pair, the visible SET equals
//     `BruteForceIndex`'s. Per-backend mismatch totals are asserted to be 0.
//
// WHAT IS NOT BUILT YET, AND IS DELIBERATELY NOT FAKED
// ----------------------------------------------------
// `comparison-harness` (`.ignore/todo/todo.md` line 1273; its header exists but
// `src/benchmark/ComparisonHarness.cpp` does not -- see the open entry
// `comparison-harness-dead-declarations` at `.ignore/todo/todo.md` line 1681)
// owns the scenario catalogue: deterministic generated scenes, viewpoint and
// update phases, and the aggregated report. Without it there is no scenario to
// drive, so this example invents none: `ScenarioCatalogueAvailable()` is false,
// the scenario count is 0, and the view draws no scenario list. What it drives
// instead is the real `SpatialIndex` interface over the real mesh-derived object
// set and the real orbit view set -- and it says exactly that.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"
// The four static backends (BruteForceIndex, UniformGridIndex, OctreeIndex,
// BVHIndex) are declared in this one header in this repository.
#include "nosp/spatial/SpatialIndex.hpp"
// The view-dependent backend (DominantAxisIndex, the NOSPNeuralIndex baseline
// with the dominant-axis split; "DominantAxis" in the table).
#include "nosp/spatial/DominantAxisIndex.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iosfwd>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

/// The backlog entry that owns the missing scenario catalogue.
/// Verified in `.ignore/todo/todo.md` line 1273.
inline constexpr const char* kCompareBackendsScenarioEntry = "comparison-harness";

class CompareBackendsModel final : public IStepModel, public IExampleHost {
public:
    /// Level 0 (finest, the level `--verify` walks): one step per backend.
    static constexpr std::uint32_t kLevelPerBackend = 0;
    /// Level 1: one step per view.
    static constexpr std::uint32_t kLevelPerView = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    static constexpr std::size_t kViewCount = 12;
    static constexpr std::size_t kBackendCount = 5;

    static constexpr float kFovyDeg = 45.0f;
    static constexpr float kAspect = 16.0f / 9.0f;
    static constexpr float kNearDist = 0.01f;
    static constexpr float kFarDist = 8.0f;

    /// Orbit radius as a fraction of the real `OrbitRig::AutoRadius` fit. Tighter
    /// than 1.0 on purpose: the frustum must clip a strict part of the object set,
    /// or the oracle comparison would be vacuous (see the SetMesh comment).
    static constexpr float kFramingFactor = 0.40f;

    CompareBackendsModel();
    ~CompareBackendsModel() override;

    CompareBackendsModel(const CompareBackendsModel&) = delete;
    CompareBackendsModel& operator=(const CompareBackendsModel&) = delete;

    // IExampleHost
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // IStepModel
    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;
    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    /// `Apply(level, k)` re-runs the deterministic queries, so the player can seek
    /// directly.
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }
    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // -----------------------------------------------------------------------
    // Honesty flags
    // -----------------------------------------------------------------------

    [[nodiscard]] bool ScenarioCatalogueAvailable() const noexcept { return false; }
    [[nodiscard]] std::size_t ScenarioCount() const noexcept { return 0; }
    [[nodiscard]] const char* ScenarioEntry() const noexcept { return kCompareBackendsScenarioEntry; }
    [[nodiscard]] std::size_t InstanceCount() const noexcept { return boxes_.size(); }
    [[nodiscard]] std::span<const BoundingBox> InstanceBoxes() const noexcept { return boxes_; }
    [[nodiscard]] std::uint64_t ObjectSetHash() const noexcept { return objectSetHash_; }

    // -----------------------------------------------------------------------
    // Live state for the view
    // -----------------------------------------------------------------------

    [[nodiscard]] static const char* ShortBackendName(std::size_t index) noexcept;
    [[nodiscard]] const char* BackendName(std::size_t index) const noexcept;
    [[nodiscard]] std::size_t ViewIndex() const noexcept { return viewIndex_; }
    [[nodiscard]] std::size_t FocusedBackend() const noexcept { return focusedBackend_; }
    [[nodiscard]] const Camera3D& ViewCamera() const noexcept { return viewCameras_[viewIndex_]; }
    /// The shared view set's `i`-th camera, for the view's own view-set drawing.
    [[nodiscard]] const Camera3D& ViewCameraAt(std::size_t i) const noexcept {
        return viewCameras_[i];
    }
    [[nodiscard]] const nosp::spatial::Frustum& ViewFrustum() const noexcept {
        return viewFrusta_[viewIndex_];
    }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] const std::vector<std::size_t>& OracleVisible() const noexcept {
        return visibleBuffers_[0];
    }
    [[nodiscard]] const std::vector<std::size_t>& BackendVisible(std::size_t backend) const
        noexcept {
        return visibleBuffers_[backend];
    }
    [[nodiscard]] std::size_t ViewMismatches(std::size_t backend) const noexcept {
        return viewMismatches_[backend];
    }
    [[nodiscard]] std::size_t TotalMismatches(std::size_t backend) const noexcept {
        return totalMismatches_[backend];
    }
    [[nodiscard]] std::size_t FrustumUseCount(std::size_t view) const noexcept {
        return frustumUseCount_[view];
    }
    [[nodiscard]] std::size_t MemoryUsage(std::size_t backend) const noexcept {
        return memoryUsage_[backend];
    }
    /// Wall-clock microseconds of the most recent query for `backend` and the
    /// running mean. LIVE ONLY: deliberately excluded from the narration and the
    /// snapshot JSON, because the snapshot must stay byte-identical across runs.
    [[nodiscard]] double LastQueryMicros(std::size_t backend) const noexcept {
        return lastQueryMicros_[backend];
    }
    [[nodiscard]] double MeanQueryMicros(std::size_t backend) const noexcept {
        return meanQueryMicros_[backend];
    }
    [[nodiscard]] std::size_t ViewVisibleCount(std::size_t view, std::size_t backend) const
        noexcept {
        return viewVisibleCount_[view][backend];
    }
    [[nodiscard]] std::size_t ViewCount() const noexcept { return viewCameras_.size(); }

private:
    void BuildObjectSet();
    void EnsureIndices();
    /// Ensure every (view, backend) pair in `views` has been queried with the
    /// stored, shared frustum, then publish the focus of step `k`.
    void QueryAll(std::size_t throughView);

    std::vector<nosp::spatial::Triangle> triangles_{};
    std::vector<BoundingBox> boxes_{};
    std::vector<nosp::camera::OrbitPose> poses_{};
    std::vector<nosp::spatial::Frustum> viewFrusta_{};
    std::vector<Camera3D> viewCameras_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    std::uint64_t objectSetHash_ = 0;
    std::uint64_t seed_ = 0;
    bool indicesBuilt_ = false;

    // Concrete storage (no per-query allocation); `backends_[0]` is the oracle.
    nosp::spatial::BruteForceIndex bruteForce_{};
    nosp::spatial::UniformGridIndex uniformGrid_{};
    nosp::spatial::OctreeIndex octree_{};
    nosp::spatial::BVHIndex bvh_{};
    nosp::spatial::DominantAxisIndex neural_{};
    std::array<nosp::spatial::SpatialIndex*, kBackendCount> backends_{};
    std::array<std::size_t, kBackendCount> memoryUsage_{};
    std::array<std::size_t, kBackendCount> totalMismatches_{};
    std::array<std::size_t, kBackendCount> viewMismatches_{};
    std::array<double, kBackendCount> lastQueryMicros_{};
    std::array<double, kBackendCount> meanQueryMicros_{};
    std::array<std::size_t, kBackendCount> queryCounts_{};
    std::vector<std::array<std::size_t, kBackendCount>> viewVisibleCount_{};
    std::array<std::vector<std::size_t>, kBackendCount> visibleBuffers_{};
    std::vector<std::size_t> sortScratch_{};
    std::vector<std::size_t> frustumUseCount_{};

    std::size_t viewIndex_ = 0;
    std::size_t focusedBackend_ = 0;
    std::uint32_t level_ = kLevelPerBackend;
    std::size_t step_ = 0;
};

} // namespace nosp::render::example
