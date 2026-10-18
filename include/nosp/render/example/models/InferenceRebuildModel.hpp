#pragma once

// InferenceRebuildModel -- the window-free half of E10, `nosp_ex_inference_rebuild`
// (plan_pipeline_stage_examples.md section 1.2, row E10; it absorbs the planned
// `runtime-inference-replay-runner --visual`).
//
// PIPELINE PIECE: the runtime loop. One step = one frame of a scripted camera
// path; the loop runs the documented chain
//
//     refit gate  ->  prediction cache  ->  inference  ->  stabilizer  ->  rebuild
//
// WHAT IS REAL HERE, TODAY (and therefore steps, narrates and verifies)
// ---------------------------------------------------------------------
//   * the scripted camera path -- a pure function of (seed, frame): static,
//     slow orbit, fast orbit, jitter, revisit (exact pose replay) and teleport;
//   * `DynamicPartitionController::ShouldRefit` -- the real refit gate, with its
//     real decision order (never built -> position delta -> direction pivot);
//   * `PredictionCache` -- the real quantized viewpoint cache is driven every
//     frame (Lookup, IsCameraDirty, UpdateLastCamera, telemetry);
//   * `DynamicPartitionController::Refit` -- the real rebuild. With no predictor
//     installed it takes the controller's documented SAH fallback, which is the
//     real unconstrained baseline tree over the real bunny;
//   * `ViewpointMetricProfiler::GenerateRayGrid` + `ProfileViewpoint` -- the real
//     composite traversal cost (Ct*boxTests + Ci*triTests) of that tree, on real
//     rays generated from the very camera the rebuild was framed with.
//
// WITH A BOUND MODEL 1 (2026-10-17; `runtime-inference-replay-runner` is done)
// ------------------------------------------------------------------------------
// `SetModelPath()` before `SetMesh()` installs a bound Model 1 ONNX through the
// production `nosp::neural::ConfigureModel1` (the call `nosp_runtime_replay`
// makes: a missing file or one without `nosp.dataset_sha256` is refused, never
// replaced). The controller then runs the REAL chain on every gated frame, with
// the model's own PredictionCache and SplitStabilizer hooked in exactly as
// `RunReplay` hooks them: cache hit / inference / stabilizer accept / rebuild
// come from `LastFrameTelemetry()`, and every frame scores the live tree AND
// the SAH tree on the SAME rays (C / C_SAH). The example's default model is the
// documented runtime model `build/runtime_replay/model1_bunny.onnx`
// (`.ignore/benchmark_results/runtime_replay_bunny.md`).
//
// WITHOUT A MODEL (no path, missing file, unbound, or an inert contract) the
// example runs the gate-only loop below and says why in `ModelStatus()`: NO
// axis logits, NO split offset, NO stabilizer decision and NO neural tree are
// produced or drawn; the static-path invariant is then the gate analogue
// (exactly one gate, one rebuild, no predictor, no cache insert).

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <iosfwd>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

/// The backlog entry that owns the unbuilt half of this example's pipeline stage.
/// Verified in `.ignore/todo/todo.md` line 2038 and
/// `.ignore/todo/todo_raylib_integration.md` line 159.
inline constexpr const char* kInferenceRebuildBlockingEntry = "runtime-inference-replay-runner";

/// One scripted camera pose, before it is turned into a `Camera3D`.
struct ScriptedPose {
    float azimuthDeg = 0.0f;
    float elevationDeg = 0.0f;
    float radius = 1.0f;
};

class InferenceRebuildModel final : public IStepModel, public IExampleHost {
public:
    /// Level 0 (finest, the level `--verify` walks): one step per frame.
    static constexpr std::uint32_t kLevelPerFrame = 0;
    /// Level 1: one step per scripted phase.
    static constexpr std::uint32_t kLevelPerPhase = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    static constexpr std::size_t kFramesPerPhase = 6;
    static constexpr std::size_t kPhaseCount = 6;
    static constexpr std::size_t kFrameCount = kFramesPerPhase * kPhaseCount;

    /// Ray grid side for the cost measurement. 16 is `GenerateRayGrid`'s own
    /// lower clamp, so 256 rays: enough to be a real measurement, small enough
    /// that `--verify`'s replay-every-step sweep stays far inside the timeout.
    static constexpr std::uint32_t kRayGridSide = 16;
    static constexpr std::size_t kRayCount =
        static_cast<std::size_t>(kRayGridSide) * static_cast<std::size_t>(kRayGridSide);

    static constexpr float kFovyDeg = 45.0f;
    static constexpr float kAspect = 16.0f / 9.0f;
    static constexpr float kNearDist = 0.01f;
    static constexpr float kFarDist = 8.0f;

    InferenceRebuildModel();
    ~InferenceRebuildModel() override;

    InferenceRebuildModel(const InferenceRebuildModel&) = delete;
    InferenceRebuildModel& operator=(const InferenceRebuildModel&) = delete;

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

    /// The runtime loop accumulates: `Apply(k)` is only meaningful after
    /// `Apply(0..k-1)`, which is exactly the contract `StepPlayer` replays for.
    [[nodiscard]] bool Rewindable() const noexcept override { return false; }

    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // -----------------------------------------------------------------------
    // The bound model (see the header comment)
    // -----------------------------------------------------------------------

    /// The documented runtime model (runtime_replay_bunny.md), repo-relative.
    static constexpr const char* kDefaultModelPath = "build/runtime_replay/model1_bunny.onnx";
    /// Simulated frame rate of the stabilizer's clock (RunReplay's default).
    static constexpr double kFrameHz = 60.0;

    /// Call before `SetMesh`. An empty path means "no model" (gate-only loop).
    void SetModelPath(std::string path) { modelPath_ = std::move(path); }
    [[nodiscard]] const std::string& ModelPath() const noexcept { return modelPath_; }
    /// "loaded", "not requested", or why the model was refused.
    [[nodiscard]] const std::string& ModelStatus() const noexcept { return modelStatus_; }
    /// The model's `nosp.dataset_sha256` stamp (empty without a model).
    [[nodiscard]] const std::string& ModelDatasetStamp() const noexcept { return modelDatasetStamp_; }
    [[nodiscard]] const std::string& ModelEncoder() const noexcept { return modelEncoder_; }

    /// True when a bound Model 1 is installed as a READY predictor.
    [[nodiscard]] bool BoundModelAvailable() const noexcept { return modelLoaded_; }
    /// True once the controller has built at least one neural (forced-root) tree.
    [[nodiscard]] bool NeuralTreeAvailable() const noexcept {
        return modelLoaded_ && controller_ != nullptr && controller_->Stats().neuralRefitCount > 0;
    }
    [[nodiscard]] const char* BlockingEntry() const noexcept {
        return modelLoaded_ ? "" : kInferenceRebuildBlockingEntry;
    }
    [[nodiscard]] bool InferenceStageAvailable() const noexcept { return modelLoaded_; }
    [[nodiscard]] bool StabilizerStageAvailable() const noexcept { return modelLoaded_; }
    [[nodiscard]] bool NeuralCostComparisonAvailable() const noexcept { return modelLoaded_; }

    // Per-frame chain flags (with a model: from `LastFrameTelemetry()` on a gated
    // frame, all false on a held frame).
    [[nodiscard]] bool InferenceRan() const noexcept { return inferenceRan_; }
    [[nodiscard]] bool StabilizerAccepted() const noexcept { return stabilizerAccepted_; }
    [[nodiscard]] bool SplitIsNeural() const noexcept { return splitNeural_; }
    [[nodiscard]] int SplitAxis() const noexcept { return splitAxis_; }
    [[nodiscard]] float SplitOffset() const noexcept { return splitOffset_; }
    /// What the cache / model proposed THIS frame, before the stabilizer
    /// (-1: no proposal this frame -- a held frame or no model).
    [[nodiscard]] int ProposedAxis() const noexcept { return proposedAxis_; }
    [[nodiscard]] float ProposedOffset() const noexcept { return proposedOffset_; }
    /// The live tree's root plane when it is a neural (forced-root) tree.
    [[nodiscard]] const nosp::spatial::SplitPlane& NeuralRootPlane() const noexcept {
        return controller_->LastSplit();
    }
    // Running totals over the frames applied so far.
    [[nodiscard]] std::size_t InferenceCount() const noexcept { return inferenceCount_; }
    [[nodiscard]] std::size_t CacheHitCount() const noexcept { return cacheHitCount_; }
    [[nodiscard]] std::size_t SuppressedCount() const noexcept { return suppressedCount_; }
    [[nodiscard]] std::size_t StaticPhaseInferences() const noexcept { return staticPhaseInferences_; }
    /// This frame's live-tree cost and the SAH tree's cost on the SAME rays.
    [[nodiscard]] double CostTree() const noexcept { return costPrimary_; }
    [[nodiscard]] double CostSahSameRays() const noexcept { return costSahSameRays_; }
    /// What happened on one frame, kept for every frame applied so far: the
    /// view's timeline is drawn from this (a function of the frames applied,
    /// rebuilt by the replay like every other piece of state).
    struct FrameRecord {
        bool applied = false;
        bool gate = false, cacheHit = false, inference = false, rebuilt = false, kept = false;
        int proposedAxis = -1;
        float proposedOffset = 0.0f;
        double costRatio = 1.0; ///< C_tree / C_SAH on this frame's rays
    };
    [[nodiscard]] const std::array<FrameRecord, kFrameCount>& History() const noexcept { return history_; }
    /// Mean of C_tree / C_SAH over the frames applied so far (1 = as good as SAH).
    [[nodiscard]] double MeanCostRatio() const noexcept {
        return appliedFrames_ == 0 ? 1.0 : costRatioSum_ / static_cast<double>(appliedFrames_);
    }

    // -----------------------------------------------------------------------
    // Live state for the view (never the source of truth for the invariants)
    // -----------------------------------------------------------------------

    [[nodiscard]] const Camera3D& Camera() const noexcept { return camera_; }
    [[nodiscard]] const BoundingBox& Bounds() const noexcept { return bounds_; }
    /// The scripted camera's orbit radius around the mesh centre.
    [[nodiscard]] float OrbitRadius() const noexcept { return orbitRadius_; }
    [[nodiscard]] std::span<const nosp::spatial::Triangle> Triangles() const noexcept {
        return triangles_;
    }
    [[nodiscard]] std::uint64_t Seed() const noexcept { return seed_; }
    [[nodiscard]] std::size_t Frame() const noexcept { return frame_; }
    [[nodiscard]] std::size_t Phase() const noexcept { return phase_; }
    [[nodiscard]] std::size_t FrameInPhase() const noexcept { return frameInPhase_; }
    [[nodiscard]] const char* PhaseName() const noexcept;
    [[nodiscard]] bool GateFired() const noexcept { return gateFired_; }
    [[nodiscard]] bool RefitRan() const noexcept { return refitRan_; }
    [[nodiscard]] bool RefitWasNeural() const noexcept { return refitNeural_; }
    [[nodiscard]] bool CacheHit() const noexcept { return cacheHit_; }
    [[nodiscard]] bool CameraDirty() const noexcept { return cameraDirty_; }
    [[nodiscard]] std::uint64_t CacheKey() const noexcept { return cacheKey_; }
    [[nodiscard]] double CostSah() const noexcept { return costPrimary_; }
    [[nodiscard]] std::uint64_t CostBoxTests() const noexcept { return costBoxTests_; }
    [[nodiscard]] std::uint64_t CostTriTests() const noexcept { return costTriTests_; }
    [[nodiscard]] std::uint32_t CostHits() const noexcept { return costHits_; }
    [[nodiscard]] std::size_t CostRayCount() const noexcept { return costRays_; }
    [[nodiscard]] std::size_t RefitsPerformed() const noexcept { return refitsPerformed_; }
    [[nodiscard]] std::size_t AppliedFrames() const noexcept { return appliedFrames_; }
    [[nodiscard]] const nosp::neural::PredictionCache& Cache() const noexcept { return cache_; }
    [[nodiscard]] const nosp::neural::DynamicPartitionController& Controller() const noexcept {
        return *controller_;
    }
    /// True once at least one real tree exists (always after frame 0).
    [[nodiscard]] bool HasTree() const noexcept;
    /// The gate-order probe result, exposed for the view's honesty badge.
    [[nodiscard]] bool GateOrderProbePassed() const noexcept { return gateOrderOk_; }
    [[nodiscard]] const char* GateOrderProbeDetail() const noexcept { return gateOrderDetail_; }

    /// The scripted pose of frame `f`: a pure function of (seed, f). Public so
    /// the unit test can prove determinism and the view can pre-compute nothing
    /// it would have to allocate for.
    [[nodiscard]] ScriptedPose PoseForFrame(std::size_t f) const noexcept;

private:
    void LoadModel();
    void InternalReset();
    void ApplyFrame(std::size_t f);
    void MeasureCost();
    void RunGateOrderProbe();
    [[nodiscard]] Camera3D CameraFromPose(const ScriptedPose& pose) const noexcept;
    /// Deterministic per-frame jitter in [-1, 1], derived from (seed, frame).
    [[nodiscard]] float Jitter(std::size_t f, std::uint32_t channel) const noexcept;

    nosp::neural::DynamicPartitionController::Config config_{};
    nosp::neural::QuantizationConfig quantization_{};
    std::unique_ptr<nosp::neural::DynamicPartitionController> controller_{};
    nosp::neural::PredictionCache cache_{};

    std::vector<nosp::spatial::Triangle> triangles_{};
    std::string meshFile_{};
    BoundingBox bounds_{};
    Vector3 center_{};
    float orbitRadius_ = 1.0f;
    std::uint64_t seed_ = 0;

    // Cost measurement scratch: sized once, reused (no per-step allocation).
    std::vector<Ray> rayScratch_{};
    std::vector<nosp::spatial::RayHit> hitScratch_{};

    // The bound model and its runtime hooks (owned here, borrowed by the
    // controller exactly as RunReplay lends its own).
    std::string modelPath_{};
    std::string modelStatus_ = "not requested";
    std::string modelDatasetStamp_{};
    std::string modelEncoder_{};
    bool modelLoaded_ = false;
    nosp::neural::SplitStabilizer stabilizer_{};
    /// The SAH reference tree, built once (static scene): every frame's
    /// C / C_SAH compares the live tree with it on the same rays.
    nosp::spatial::FlatBVH sahReference_{};

    std::uint32_t level_ = kLevelPerFrame;
    std::size_t step_ = 0;
    std::size_t appliedFrames_ = 0;
    std::size_t frame_ = 0;
    std::size_t phase_ = 0;
    std::size_t frameInPhase_ = 0;
    Camera3D camera_{};

    bool gateFired_ = false;
    bool inferenceRan_ = false;
    bool stabilizerAccepted_ = true;
    bool splitNeural_ = false;
    int splitAxis_ = -1;
    int proposedAxis_ = -1;
    float proposedOffset_ = 0.0f;
    float splitOffset_ = 0.0f;
    std::size_t inferenceCount_ = 0;
    std::size_t cacheHitCount_ = 0;
    std::size_t suppressedCount_ = 0;
    std::size_t staticPhaseInferences_ = 0;
    double costSahSameRays_ = 0.0;
    double costRatioSum_ = 0.0;
    std::array<FrameRecord, kFrameCount> history_{};
    bool refitRan_ = false;
    bool refitNeural_ = false;
    bool cacheHit_ = false;
    bool cameraDirty_ = false;
    std::uint64_t cacheKey_ = 0;

    std::size_t refitsPerformed_ = 0;
    std::size_t gateTrueFrames_ = 0;
    std::size_t staticPhaseGateCount_ = 0;
    std::size_t staticPhaseRefitCount_ = 0;
    std::size_t jitterPhaseGateCount_ = 0;
    std::size_t jitterPhaseFrames_ = 0;
    std::size_t teleportPhaseGateCount_ = 0;
    std::size_t teleportPhaseFrames_ = 0;

    bool hasLastRefitPose_ = false;
    Camera3D lastRefitCamera_{};
    float lastPosDelta_ = 0.0f;
    float lastDirAngleDeg_ = 0.0f;

    bool costMeasured_ = false;
    Camera3D costCamera_{};
    double costPrimary_ = 0.0;
    std::uint64_t costBoxTests_ = 0;
    std::uint64_t costTriTests_ = 0;
    std::uint32_t costHits_ = 0;
    std::size_t costRays_ = 0;

    bool gateOrderOk_ = false;
    char gateOrderDetail_[192] = { 0 };
};

} // namespace nosp::render::example
