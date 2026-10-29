#pragma once

// InstanceCullingModel -- the window-free half of E11, `nosp_ex_instance_culling`
// (plan_pipeline_stage_examples.md section 1.2, row E11).
//
// PIPELINE PIECE: the runtime workload -- frustum culling of bunny instances.
// Step levels: level 0 = per sub-volume AABB test, level 1 = per view.
//
// WHAT IS REAL HERE, TODAY (and therefore steps, narrates and verifies)
// ---------------------------------------------------------------------
//   * the shared view set -- `OrbitRig::Generate` over the real bunny bounds, a
//     deterministic relaxed Fibonacci/repulsion lattice with no RNG;
//   * the object set -- one AABB per triangle of the LOADED mesh, in mesh order.
//     It is real geometry, reduced from real data, and it is what makes the
//     parity check below a real workload. It is NOT a generated multi-instance
//     scene: that generator has not landed (see below).
//   * `NOSPNeuralIndex` -- the real view-dependent index, driven through BOTH of
//     the sub-volume partitions it actually implements: the dominant-axis
//     sub-volumes and the view-aligned depth (NEAR/FAR) sub-volumes;
//   * `BruteForceIndex` -- the real linear oracle;
//   * the per-sub-volume AABB test is the real `Frustum::Intersects` on the
//     child boxes the index itself publishes.
//
// THE HARD CHECK THE PLAN DEMANDS (HTP `e11` parity)
// --------------------------------------------------
// For every view and for BOTH sub-volume modes, the visible set returned by
// `NOSPNeuralIndex::Query` is compared, element by element, with the
// `BruteForceIndex` oracle's. Zero mismatches is asserted by an invariant, so
// `--verify` fails loudly if parity ever breaks. That check is the one hard,
// honest verification this example has, and it genuinely runs.
//
// WHAT IS NOT BUILT YET, AND IS DELIBERATELY NOT FAKED
// ----------------------------------------------------
//   * `test-scene-generator` (`.ignore/todo/todo.md` line 280) owns deterministic
//     MULTI-INSTANCE scenes. Without it there are no placed bunny instances, so
//     this example places none: `PlacedInstanceSceneAvailable()` is false, the
//     placed-instance count is 0, and the view draws no instance transforms.
//   * `neural-index-real-predictor` (`.ignore/todo/todo.md` line 2090) owns the
//     real predictor injection. The live index is `DominantAxisIndex`, the
//     named dominant-axis baseline, because `NOSPNeuralIndex` has no predictor
//     to fall back on. So `RealPredictorAvailable()` is false, the
//     narration says "heuristic, not a network", and no network output is
//     invented anywhere in this example.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/DominantAxisIndex.hpp"
// `BruteForceIndex` / `UniformGridIndex` / `OctreeIndex` / `BVHIndex` are all
// declared in `SpatialIndex.hpp`: the four backends the plan names as separate
// headers share one header in this repository.
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <cstdint>
#include <iosfwd>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

/// Backlog entries that own the unbuilt halves of this example's pipeline stage.
/// Both verified in `.ignore/todo/todo.md`.
inline constexpr const char* kInstanceCullingSceneEntry = "test-scene-generator";
inline constexpr const char* kInstanceCullingPredictorEntry = "neural-index-real-predictor";

class InstanceCullingModel final : public IStepModel, public IExampleHost {
public:
    /// Level 0 (finest, the level `--verify` walks): one step per sub-volume test.
    static constexpr std::uint32_t kLevelPerSubVolume = 0;
    /// Level 1: one step per view.
    static constexpr std::uint32_t kLevelPerView = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    static constexpr std::size_t kViewCount = 12;
    static constexpr std::uint32_t kSubVolumesPerView = 2; // NEAR, FAR

    static constexpr float kFovyDeg = 45.0f;
    static constexpr float kAspect = 16.0f / 9.0f;
    static constexpr float kNearDist = 0.01f;
    static constexpr float kFarDist = 8.0f;

    /// Orbit radius as a fraction of the real `OrbitRig::AutoRadius` fit. Tighter
    /// than 1.0 on purpose: the frustum must clip a strict part of the instance
    /// set, or the oracle comparison would be vacuous (see the SetMesh comment).
    static constexpr float kFramingFactor = 0.40f;

    InstanceCullingModel();
    ~InstanceCullingModel() override;

    InstanceCullingModel(const InstanceCullingModel&) = delete;
    InstanceCullingModel& operator=(const InstanceCullingModel&) = delete;

    // IExampleHost
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // IStepModel
    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;
    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    /// `Apply(level, k)` recomputes the view's queries from scratch, so the player
    /// can seek directly.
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

    [[nodiscard]] bool PlacedInstanceSceneAvailable() const noexcept { return false; }
    [[nodiscard]] bool RealPredictorAvailable() const noexcept { return false; }
    [[nodiscard]] std::size_t PlacedInstanceCount() const noexcept { return 0; }
    [[nodiscard]] const char* SceneEntry() const noexcept { return kInstanceCullingSceneEntry; }
    [[nodiscard]] const char* PredictorEntry() const noexcept {
        return kInstanceCullingPredictorEntry;
    }
    /// The object set really used: mesh-derivative primitive AABBs.
    [[nodiscard]] std::size_t InstanceCount() const noexcept { return boxes_.size(); }
    [[nodiscard]] std::uint64_t ObjectSetHash() const noexcept { return objectSetHash_; }

    // -----------------------------------------------------------------------
    // Live state for the view
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t ViewIndex() const noexcept { return viewIndex_; }
    [[nodiscard]] std::uint32_t SubVolumeIndex() const noexcept { return subVolumeIndex_; }
    [[nodiscard]] const Camera3D& ViewCamera() const noexcept { return camera_; }
    [[nodiscard]] const nosp::spatial::Frustum& ViewFrustum() const noexcept { return frustum_; }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    [[nodiscard]] std::span<const BoundingBox> InstanceBoxes() const noexcept { return boxes_; }
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] const std::vector<std::size_t>& OracleVisible() const noexcept {
        return oracleVisible_;
    }
    [[nodiscard]] const std::vector<std::size_t>& NeuralAxisVisible() const noexcept {
        return neuralAxisVisible_;
    }
    [[nodiscard]] const std::vector<std::size_t>& NeuralDepthVisible() const noexcept {
        return neuralDepthVisible_;
    }
    [[nodiscard]] std::size_t AxisMismatches() const noexcept { return axisMismatches_; }
    [[nodiscard]] std::size_t DepthMismatches() const noexcept { return depthMismatches_; }
    [[nodiscard]] std::size_t TotalAxisMismatches() const noexcept { return totalAxisMismatches_; }
    [[nodiscard]] std::size_t TotalDepthMismatches() const noexcept {
        return totalDepthMismatches_;
    }
    [[nodiscard]] std::size_t LeftCount() const noexcept { return neural_.GetLeftCount(); }
    [[nodiscard]] std::size_t RightCount() const noexcept { return neural_.GetRightCount(); }
    [[nodiscard]] const BoundingBox& LeftBounds() const noexcept { return neural_.GetLeftBounds(); }
    [[nodiscard]] const BoundingBox& RightBounds() const noexcept {
        return neural_.GetRightBounds();
    }
    [[nodiscard]] std::size_t NearCount() const noexcept { return neural_.GetNearCount(); }
    [[nodiscard]] std::size_t FarCount() const noexcept { return neural_.GetFarCount(); }
    [[nodiscard]] const BoundingBox& NearBounds() const noexcept { return neural_.GetNearBounds(); }
    [[nodiscard]] const BoundingBox& FarBounds() const noexcept { return neural_.GetFarBounds(); }
    [[nodiscard]] bool SubVolumeAccepted() const noexcept { return subVolumeAccepted_; }
    [[nodiscard]] const BoundingBox& TestedSubVolume() const noexcept { return testedSubVolume_; }
    [[nodiscard]] std::size_t FrustumCornerFailures() const noexcept { return cornerFailures_; }
    /// View `i`'s frustum, for the view's own view-set drawing.
    [[nodiscard]] const nosp::spatial::Frustum& FrustumAt(std::size_t i) const noexcept {
        return viewFrusta_[i];
    }
    [[nodiscard]] const Camera3D& CameraAt(std::size_t i) const noexcept {
        return viewCameras_[i];
    }

private:
    void BuildObjectSet();
    void EnsureIndices();
    /// Run the oracle and both neural sub-volume modes for `view`, filling the
    /// per-view results. Deterministic: no timing, no allocation after warm-up.
    void QueryView(std::size_t view);
    void PublishSubVolume(std::size_t view, std::uint32_t side);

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

    mutable nosp::spatial::DominantAxisIndex neural_{};
    mutable nosp::spatial::BruteForceIndex oracle_{};

    std::vector<std::size_t> oracleVisible_{};
    std::vector<std::size_t> neuralAxisVisible_{};
    std::vector<std::size_t> neuralDepthVisible_{};
    std::vector<std::size_t> scratch_{};

    std::size_t viewIndex_ = 0;
    std::uint32_t subVolumeIndex_ = 0;
    std::size_t axisMismatches_ = 0;
    std::size_t depthMismatches_ = 0;
    std::size_t totalAxisMismatches_ = 0;
    std::size_t totalDepthMismatches_ = 0;
    bool subVolumeAccepted_ = false;
    BoundingBox testedSubVolume_{};
    std::size_t cornerFailures_ = 0;
    nosp::spatial::Frustum frustum_{};
    Camera3D camera_{};
    std::uint32_t level_ = kLevelPerSubVolume;
    std::size_t step_ = 0;
};

} // namespace nosp::render::example
