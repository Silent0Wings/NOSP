#pragma once

#include "nosp/Core.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"        // OnnxSessionConfig (type-only; no link dependency)
#include "nosp/neural/PoseTensorEncoder.hpp"        // BoundingSphere, feature dimensions
#include "nosp/spatial/MeshSplitter.hpp"            // SplitPlane
#include "nosp/spatial/SplitConstrainedBuilder.hpp" // BuildConfig, BuildArena, FlatBVH, Triangle

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

namespace nosp::neural {

/// Fallback for the camera-relative view-aligned split position ("view_depth_distance"):
/// the midpoint of the slider band [0.05, 0.95] every depth head is squashed
/// into (VIEW_DEPTH_T_MIN/MAX on the Python side, ClampViewDepthT on the C++
/// side). Used wherever a producer or consumer does not handle the
/// `view_depth_distance` ONNX output yet — e.g. stub predictors leave
/// SplitPrediction::viewDepthDistance at this value while the ONNX predictors
/// fill in the real decoded output.
inline constexpr float kViewDepthFallback = 0.5f;

/// Sentinel for SplitPrediction::modeClass: the producer does not emit/decode
/// the `mode_logits` split-mode output. Real classes are in [0, 3] (0=X, 1=Y,
/// 2=Z, 3=VIEW_DEPTH_MODE, the view-aligned depth split family).
inline constexpr int kModeClassUnknown = -1;

/// One split decision produced by a SplitPredictor.
///
/// axisLogits carries the raw argmax payload for diagnostics/training replay.
/// The controller never reads it (the predictor has already decoded `axis`).
/// It is a fixed array plus a count (`axisLogitCount`, 0 = not emitted), so
/// writing it can never allocate (runtime-latency-zero-alloc-bridge
/// `fixed-prediction-arrays`); the controller resets both counts before every
/// predictor call, so a payload never outlives the call that wrote it.
///
/// viewDepthDistance carries Model 1/Model 2's `view_depth_distance` output,
/// the camera-relative view-aligned split position. The controller's split
/// decision (axis + offset) does not read it yet; it is published on this seam
/// for consumers that do (e.g. the partition gizmo's view-depth slider).
///
/// modeClass / modeLogits carry Model 1's `mode_logits` split-mode output the
/// same way: `modeClass` is the decoded argmax (0=X, 1=Y, 2=Z,
/// 3=VIEW_DEPTH_MODE, ties keep the lowest index; kModeClassUnknown when the
/// producer does not emit it) and `modeLogits` is the raw 4-wide payload with
/// the same fixed-array + count contract as axisLogits. The axis + offset
/// split decision does not read them yet — the family choice (axis-aligned vs
/// view-aligned) is published here for the follow-up controller logic.
struct SplitPrediction {
    int axis = 0;        ///< Decoded split axis; must land in [0, 2]
    float offset = 0.5f; ///< Normalized offset (controller clamps to [kMinOffset, kMaxOffset])
    bool valid = false;  ///< false => controller rejects the prediction and evaluates SAH
    std::array<float, 3> axisLogits{}; ///< Decoder payload; valid entries = axisLogitCount
    std::uint8_t axisLogitCount = 0;   ///< 3 when the producer emitted axisLogits, else 0
    float viewDepthDistance = kViewDepthFallback; ///< Decoded "view_depth_distance" (band [0.05, 0.95]); kViewDepthFallback when the producer does not emit it
    int modeClass = kModeClassUnknown; ///< Decoded `mode_logits` argmax in [0, 3] (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE); kModeClassUnknown when absent
    std::array<float, 4> modeLogits{}; ///< Raw `mode_logits` payload; valid entries = modeLogitCount
    std::uint8_t modeLogitCount = 0;   ///< 4 when the producer emitted mode_logits, else 0
};

/// Seam between the controller and any split-decision source (stub, ONNX, ...).
///
/// Deliberately NOT noexcept: Refit() must catch a misbehaving predictor and
/// degrade to the SAH baseline (acceptance: no exception may escape a refit);
/// a noexcept virtual would std::terminate instead of falling back. Hot-path
/// implementations write into the caller-provided SplitPrediction and reuse
/// their own preallocated output buffers — neither argument allocates.
class SplitPredictor {
public:
    virtual ~SplitPredictor() = default;

    /// Produce one prediction for \p features (length
    /// DynamicPartitionController::FeatureDim()). Return false OR set
    /// out.valid = false to reject; out-of-range values are sanitized (and
    /// counted) by the controller afterwards. May throw — Refit catches.
    virtual bool Predict(std::span<const float> features, SplitPrediction& out) = 0;

    /// Stable, allocation-free diagnostic name (quoted in LastError()).
    [[nodiscard]] virtual const char* Name() const noexcept = 0;

    /// False when the predictor can never predict (e.g. an ONNX model that
    /// failed its tensor contract and is inert): callers that must not run a
    /// silent SAH fallback (nosp_runtime_replay) refuse it.
    [[nodiscard]] virtual bool Ready() const noexcept { return true; }
};

/// Optional consumer of the splits the controller accepted (oriented-bsp-builder
/// Stage 2; OrientedBSPController in OrientedBSPWiring.hpp is the implementation).
/// Called once per neural refit that produced a tree, after that tree is live. It
/// builds beside the FlatBVH and cannot change it. noexcept: Refit's failure policy
/// must not see this consumer's errors.
class AcceptedSplitSink {
public:
    virtual ~AcceptedSplitSink() = default;
    virtual void OnAcceptedSplit(std::span<const nosp::spatial::Triangle> triangles, int axis,
                                 float offset) noexcept = 0;
};

/// Which split-decision backend the controller consults on the next Refit.
///
/// Namespace-scope on purpose: DynamicPartitionController::ModelSource() is
/// the required getter, and a member function shadows a type for every later
/// use in class scope (GCC: "'ModelSource' does not name a type"). The .cpp
/// fully qualifies every use of this enum; see the getter's comment.
enum class ModelSource : std::uint8_t {
    BaselineSAH, ///< Never call a predictor; plain BuildDefaultSAH every refit
    Model1,      ///< Slot set by SetPredictor while Model1 is selected
    Model2,      ///< Second live slot, so two exported models can be toggled
    Oracle,      ///< Debug only: an injected ground-truth predictor (e.g. a dataset oracle split) in its own slot; never selected by default
};

/// What a Refit does when the margin gate rejects a proposal
/// (Config::minSoftmaxMargin). Namespace-scope for the same reason as ModelSource.
enum class LowConfidenceAction : std::uint8_t {
    Sah,          ///< Build the universal SAH tree (counted in sahFallbackCount)
    KeepPrevious, ///< Keep the live tree and advance the refit camera (counted in keptPreviousCount); SAH when no tree exists yet
};

/// Runtime orchestrator: camera -> PoseTensorEncoder -> SplitPredictor ->
/// forced-root split-constrained build, with a non-blocking SAH fallback.
///
/// Plan (plan_dynamic_partition_controller.md): stage 1 decodes the axis via
/// argmax (OnnxSplitPredictor) and clamps the offset to [0.05, 0.95], with
/// live Model1/Model2/baseline toggling; stage 2 recomputes the child boxes
/// B1/B2 deterministically and without allocations and publishes them through
/// ChildBounds() for renderers/gizmos.
///
/// THREAD SAFETY: none — one instance per worker thread, like the engine's
/// BuildArena users. All state (arena, feature buffer, prediction scratch,
/// stats) is instance-local; nothing synchronizes.
///
/// Exception safety: Refit is noexcept and catches everything (including the
/// builder's std::bad_alloc). A failed build leaves the PREVIOUS tree intact
/// — CurrentTree() returns a member copy of the build output, never an alias
/// of the arena that PrepareArena resets at build entry. The one exception is
/// BuildArena::Reserve, which the builder declares noexcept itself: an
/// allocation failure inside it terminates (pre-existing builder policy this
/// class cannot intercept).
class PredictionCache;  // PredictionCache.hpp
class InferenceCache;   // InferenceCache.hpp (full type needed only in the .cpp)
class SplitStabilizer;  // SplitStabilizer.hpp

/// One Refit()'s decisions (runtime-inference-replay-runner `controller-hooks`),
/// in the fixed gating order: refit gate (the caller's ShouldRefit) -> cache ->
/// inference -> stabilizer -> rebuild. Reset at the start of every Refit().
struct FrameTelemetry {
    bool cacheHit = false;           ///< the split came from the PredictionCache
    bool inferenceCacheHit = false;  ///< the split came from the InferenceCache (populated offline); no predictor ran for it
    bool inferenceCacheOutOfBand = false; ///< the InferenceCache reported OutOfBand for this pose (live inference followed)
    bool cameraDirtySkip = false;    ///< the last accepted proposal was reused: the camera did not move (no lookup, no inference)
    bool lowConfidence = false;      ///< a proposal failed the margin gate this Refit (Config::minSoftmaxMargin); a Model 2 rejection may still be followed by an accepted Model 1 proposal, so check `neural` too
    float confidenceMargin = -1.0f;  ///< softmax margin of the proposal in [0, 1]; -1 when not computed (InferenceCache hit, no axis logits)
    bool inferenceRan = false;       ///< a predictor was called
    bool neural = false;             ///< an accepted neural split exists (cached or predicted)
    bool stabilizerAccepted = true;  ///< false: the stabilizer suppressed the rebuild
    bool rebuildRan = false;         ///< a tree was built (neural or SAH)
    int axis = -1;                   ///< split used for the build (-1: SAH / none)
    float offset = 0.0f;
    /// The split the cache or the predictor proposed this frame, BEFORE the
    /// stabilizer (-1: no neural proposal). With `stabilizerAccepted == false`
    /// this is the split that was NOT built.
    int proposedAxis = -1;
    float proposedOffset = 0.0f;
    float inferenceMs = 0.0f;        ///< timing columns (never compared for determinism)
    float rebuildMs = 0.0f;
};

class DynamicPartitionController {
public:
    /// Feature tensor width; sizes match PoseTensorEncoder exactly
    /// (kBaseFeatureDim = 12 / kFourierFeatureDim = 28).
    /// Pose7: the training-side 7D [p_hat, quat] pose (PoseTensorEncoder::EncodePose7),
    /// normalized with Config::pose7Center / pose7Radius.
    enum class FeatureMode : std::uint8_t { Base12, Fourier28, Pose7 };

    /// Which exported tensor contract an auto-wired ONNX predictor must
    /// satisfy (Config::onnxModelType). Both decode the split axis via argmax
    /// over three components and leave offset clamping to the controller.
    enum class OnnxModelType : std::uint8_t {
        Model1,    ///< Outputs axis_logits[3] + split_offset[1] + view_depth_distance[1] + mode_logits[4] (OnnxSplitPredictor)
        Model2LUT, ///< Outputs axis_offset[4] ([axis softmax (3) | offset]) + view_depth_distance[1] (Model2LUTPredictor)
    };

    struct Config {
        /// Offset clamp (plan stage 1, item 1): finite predictions outside
        /// [kMinOffset, kMaxOffset] are pulled in and counted in
        /// clampCount. The 5% margin keeps both children of a forced root a
        /// real volume instead of a sliver against the box wall.
        static constexpr float kMinOffset = 0.05f;
        static constexpr float kMaxOffset = 0.95f;

        /// Scene sphere fed to PoseTensorEncoder, and the root-box fallback
        /// when the triangle set has no finite vertex (empty / all-NaN).
        BoundingSphere bounds{ { 0.0f, 0.0f, 0.0f }, 10.0f };

        /// ShouldRefit thresholds. The position threshold is in units of
        /// bounds.radius (0.25 = a quarter of the scene sphere), so it is
        /// independent of scene scale. The direction threshold is in degrees.
        ///
        /// The Model 2 traversal-ratio gate (C_pred / C_best > 1.20) is NOT a
        /// runtime fallback: it needs the oracle's best cost, which the runtime
        /// does not compute. It exists only in the offline probe
        /// (tools/training/model2_learned_lut.py: probe_off_trajectory).
        float maxPositionDeltaR = 0.25f;
        float maxDirectionAngleDeg = 15.0f;

        /// Refit cooldown (runtime-latency-zero-alloc-bridge
        /// `refit-amortization-and-cooldown`): after a refit, ShouldRefit()
        /// answers false for this many AdvanceFrame() ticks even when the
        /// camera crossed a threshold, so a continuously moving camera cannot
        /// trigger a rebuild every frame. 0 (the default) disables it. It never
        /// delays the first build or a refit after InvalidateRefit(): those
        /// are correctness, not amortization.
        std::uint32_t minFramesBetweenRefits = 0;

        /// Builder configuration, passed to BOTH BuildWithSplit (neural) and
        /// BuildDefaultSAH (fallback) so only the root decision varies.
        nosp::spatial::BuildConfig build{};

        FeatureMode featureMode = FeatureMode::Fourier28;
        /// Pose7 only: the training normalization (center, radius) the model was fitted with.
        std::array<double, 3> pose7Center{ 0.0, 0.0, 0.0 };
        double pose7Radius = 1.0;

        /// Selects the tensor contract the auto-wired ONNX predictor
        /// validates against (see OnnxModelType). Defaults to Model1 so
        /// existing configurations keep their exact behavior; set to
        /// Model2LUT for a Model 2 learned-lookup-table export.
        OnnxModelType onnxModelType = OnnxModelType::Model1;

        /// Low-confidence gate (backlog dynamic-partition-controller
        /// `low-confidence-fallback`). The confidence of a proposal is the
        /// softmax margin of the predictor's three axis logits: top-1 probability
        /// minus top-2 probability, in [0, 1]. A live prediction or a
        /// PredictionCache hit whose margin is below minSoftmaxMargin is rejected
        /// and handled per lowConfidenceAction. 0 (the default) disables the gate.
        /// A proposal with no axis logits, or an InferenceCache hit (which stores
        /// none), has no margin and is never gated. Each rejection counts in
        /// ControllerStats::lowConfidenceCount. A probability vector (Model 2's
        /// softmax output) is used as is, not softmaxed again. A PredictionCache
        /// cell rejected by the gate is not re-inferred: raising the threshold at
        /// run time keeps such cells on the fallback until the cache is cleared.
        float minSoftmaxMargin = 0.0f;
        LowConfidenceAction lowConfidenceAction = LowConfidenceAction::Sah;

        /// Camera-dirty check on the controller path (backlog prediction-cache
        /// `camera-dirty-check`). Needs a PredictionCache. When on, a Refit whose
        /// camera has not moved beyond the thresholds since the camera that
        /// produced the last accepted proposal reuses that proposal: no cache
        /// lookup and no inference. The anchor camera advances only on a fresh
        /// proposal, so slow drift accumulates against the anchor and triggers
        /// re-inference once the total moved exceeds the threshold. Off by default.
        /// Thresholds follow PredictionCache::IsCameraDirty: position in units of
        /// the cache's QuantizationConfig::sceneRadius, angle in degrees.
        bool cameraDirtySkip = false;
        float dirtyPositionThreshold = 0.05f;
        float dirtyAngleThresholdDeg = 2.5f;

        /// Optional ONNX wiring. modelPath is honored ONLY when compiled with
        /// NOSP_ENABLE_ONNXRUNTIME: the constructor then installs an
        /// OnnxSplitPredictor (Model 1) or Model2LUTPredictor (per
        /// onnxModelType) into the Model 1 slot. Without the guard the path
        /// is ignored with a one-shot stderr notice and the controller starts
        /// SAH-only.
        OnnxSessionConfig onnx{};
    };

    /// Aggregate counters. Invariant: whenever a Refit produced a tree,
    /// refitCount == neuralRefitCount + sahFallbackCount. A Refit where BOTH
    /// builds threw increments nothing (the previous tree stays live).
    struct ControllerStats {
        std::uint64_t refitCount = 0;              ///< Trees produced (neural or SAH)
        std::uint64_t neuralRefitCount = 0;        ///< Forced-root BuildWithSplit trees
        std::uint64_t sahFallbackCount = 0;        ///< BuildDefaultSAH trees: baseline selection, no predictor, rejected prediction, degenerate forced root, or failed neural build
        std::uint64_t clampCount = 0;              ///< Finite offsets moved into [kMinOffset, kMaxOffset]
        std::uint64_t rejectedPredictionCount = 0; ///< valid==false / non-finite offset / axis outside [0,2] / throwing predictor (NOT counted for baseline or missing-predictor refits)
        std::uint64_t model1FallbackCount = 0;     ///< Neural refits where Model 2 was rejected and Model 1 produced the split (counted inside neuralRefitCount)
        std::uint64_t degenerateRootCount = 0;     ///< Predicted planes whose forced-root build came back as a single leaf (one side empty, no split to publish). Each one is rejected to the SAH fallback (counted inside sahFallbackCount, never inside neuralRefitCount); empty input is not counted
        std::uint64_t lowConfidenceCount = 0;      ///< Proposals (live prediction or PredictionCache hit) whose softmax margin fell below Config::minSoftmaxMargin; each one is handled per Config::lowConfidenceAction
        std::uint64_t keptPreviousCount = 0;       ///< Refits that kept the live tree on a low-confidence proposal (LowConfidenceAction::KeepPrevious). Not counted in refitCount: no tree was produced
        std::uint64_t dirtySkipCount = 0;          ///< Refits that reused the last proposal because the camera had not moved (Config::cameraDirtySkip): no cache lookup, no inference
        float lastInferenceLatencyMs = 0.0f;       ///< Wall time of the most recent Predict() attempt; unchanged when no predictor ran
        float lastBuildLatencyMs = 0.0f;           ///< Wall time of the most recent successful build + copy into the live tree (T_build)
    };

    /// Break-even query count of one refit: how many queries a refit must
    /// serve before its cost (T_infer + T_build) is repaid by a per-query saving
    /// of \p queryGainUs. Returns UINT64_MAX when the saving is not positive or
    /// an input is not finite (a refit that saves nothing never pays off).
    /// Pure: the controller cannot measure the query saving itself, so the
    /// caller supplies it (e.g. from the `bunny-latency-rows` benchmark).
    [[nodiscard]] static std::uint64_t BreakEvenQueries(float inferMs, float buildMs,
                                                        double queryGainUs) noexcept;

    // Two overloads instead of `= Config{}` on one: a default argument using
    // Config's default member initializers cannot appear inside the enclosing
    // class body (GCC: "default member initializer ... required before the end
    // of its enclosing class"), so the delegation happens out-of-line.
    DynamicPartitionController();
    explicit DynamicPartitionController(const Config& config);
    ~DynamicPartitionController() = default; // Predictor slots are BORROWED; only ownedPredictor_ is deleted

    // Heavy state (arena + tree) is never meant to be duplicated; moves keep
    // factory-style construction working.
    DynamicPartitionController(const DynamicPartitionController&) = delete;
    DynamicPartitionController& operator=(const DynamicPartitionController&) = delete;
    DynamicPartitionController(DynamicPartitionController&&) = default;
    DynamicPartitionController& operator=(DynamicPartitionController&&) = default;

    // --- backend selection (plan stage 1, item 2) ---------------------------

    /// Install \p predictor into the CURRENTLY SELECTED model slot; while the
    /// baseline is selected (it has no slot) the install targets Model 1.
    /// The pointer is borrowed — the controller never deletes it. nullptr
    /// clears the slot, making that source SAH-only.
    void SetPredictor(SplitPredictor* predictor) noexcept;

    /// Switch the backend consulted by the next Refit. Does no work itself:
    /// no caches depend on the selection, the next Refit simply takes the
    /// other path.
    void SetModelSource(ModelSource source) noexcept;

    // --- refit gate ---------------------------------------------------------

    /// True when nothing has been built yet, the camera moved more than
    /// Config::maxPositionDeltaR scene radii, or the view direction pivoted more than
    /// Config::maxDirectionAngleDeg since the last REFIT THAT PRODUCED A TREE.
    /// A camera whose direction cannot be computed (zero-length or
    /// non-finite) counts as changed: refitting a degenerate view is cheap,
    /// serving a stale tree is not. Comparisons are written negated so NaN
    /// metrics also trigger a refit rather than masking one.
    [[nodiscard]] bool ShouldRefit(const Camera3D& camera) const noexcept;

    /// The gate above sees ONLY the camera. When the triangle set changes
    /// (scene edit, streaming, animation), the caller must call this so the
    /// next ShouldRefit() returns true; otherwise a stationary camera keeps
    /// the tree built from the old geometry (heuristic-cache-validity-audit).
    /// The current tree, child boxes and stats are left untouched until the
    /// next successful Refit.
    void InvalidateRefit() noexcept { hasRefitCamera_ = false; }

    /// Advance the controller's frame counter by one (call once per rendered
    /// frame). Only the cooldown reads it.
    void AdvanceFrame() noexcept { ++frameIndex_; }

    /// ShouldRefit() calls the camera gate passed but the cooldown answered
    /// false (telemetry: how much rebuilding the cooldown saved).
    [[nodiscard]] std::uint64_t CooldownSuppressedCount() const noexcept {
        return cooldownSuppressed_;
    }

    /// Encode pose -> predict -> sanitize -> forced-root build, falling back
    /// to SplitConstrainedBuilder::BuildDefaultSAH for anything that goes
    /// wrong. Returns true when the neural (forced-root) path produced the
    /// tree, false when SAH did (or when both builds failed and the previous
    /// tree still stands — LastError() then explains).
    ///
    /// Never rethrows. Failure policy, in order: rejected prediction -> SAH;
    /// degenerate forced root (single-leaf build from a non-empty input) ->
    /// SAH, counted in degenerateRootCount; neural build threw -> SAH (previous
    /// tree intact until SAH lands); SAH threw too -> previous tree intact, no
    /// counter moves, return false.
    ///
    /// Allocation policy (what the zero-allocation test measures): the
    /// feature buffer is a member std::array, the prediction scratch is a
    /// member with its logits reserved in the constructor, and the arena is
    /// reserved for the input size at entry — growth is allowed only (a) at
    /// construction, (b) when the triangle count first reaches a new high,
    /// and (c) inside SplitConstrainedBuilder's CopyOut, which copies the
    /// built tree out of the arena on EVERY build by its documented design
    /// (two vectors; see the CopyOut comment in SplitConstrainedBuilder.cpp).
    /// The error path writes a fixed char buffer and never allocates.
    bool Refit(std::span<const nosp::spatial::Triangle> triangles, const Camera3D& camera) noexcept;

    // --- optional runtime hooks (runtime-inference-replay-runner) ------------
    /// BORROWED, may be null (null = the hook is off and Refit behaves exactly
    /// as without it). With a cache, a hit supplies the split and no predictor
    /// runs; a miss runs the predictor and inserts the accepted split. With a
    /// stabilizer, an accepted split passes SplitStabilizer::Filter at
    /// `SetFrameTimeSec`'s time: a suppressed rebuild keeps the current tree
    /// (the refit camera still advances, so the gate governs the cadence) and
    /// an accepted one builds the STABILIZED split.
    /// True when a READY Model 1 predictor is installed (injected or auto-wired
    /// ONNX); an inert one (failed contract) does not count.
    [[nodiscard]] bool HasModel1Predictor() const noexcept { return model1_ != nullptr && model1_->Ready(); }
    void SetPredictionCache(PredictionCache* cache) noexcept {
        cache_ = cache;
        anchor_.valid = false; // the camera-dirty anchor belonged to the old cache
    }
    /// Hit rate of the attached PredictionCache (its own lookups; 0 when none
    /// is attached or it has no lookups yet). Skipped refits (cameraDirtySkip)
    /// make no lookup and do not count.
    [[nodiscard]] double PredictionCacheHitRate() const noexcept;
    /// BORROWED, may be null (null = no InferenceCache; Refit behaves as before).
    /// Consulted before the PredictionCache block: a Hit supplies the split and
    /// skips the predictor; Miss / OutOfBand / NotApplicable fall through.
    void SetInferenceCache(InferenceCache* cache) noexcept { inferenceCache_ = cache; }
    void SetStabilizer(SplitStabilizer* stabilizer) noexcept { stabilizer_ = stabilizer; }
    /// BORROWED, may be null (null, the default, = off: nothing is called and Refit
    /// behaves exactly as without it). See AcceptedSplitSink.
    void SetAcceptedSplitSink(AcceptedSplitSink* sink) noexcept { acceptedSplitSink_ = sink; }
    void SetFrameTimeSec(double t) noexcept { frameTimeSec_ = t; }
    /// The decisions of the most recent Refit().
    [[nodiscard]] const FrameTelemetry& LastFrameTelemetry() const noexcept { return frameTelemetry_; }

    // --- state published to renderers/gizmos (plan stage 2, item 4) ---------

    /// Last successfully built tree. This is a member COPY of the build
    /// output, not an alias of the arena (which PrepareArena resets at build
    /// entry — aliasing would expose a half-built tree after a failure).
    /// Content is replaced by every successful Refit; treat references as
    /// invalidated by any Refit. After a failed Refit it still holds the
    /// previous tree.
    [[nodiscard]] const nosp::spatial::FlatBVH& CurrentTree() const noexcept;

    /// Last FORCED root plane (neural path). SAH refits never touch it —
    /// baseline builds choose their own root internally — so it holds the
    /// last requested neural split (default-constructed until the first).
    [[nodiscard]] const nosp::spatial::SplitPlane& LastSplit() const noexcept;

    /// The scene sphere passed to PoseTensorEncoder (Config::bounds).
    [[nodiscard]] const BoundingSphere& Bounds() const noexcept;

    [[nodiscard]] const ControllerStats& Stats() const noexcept;

    /// Most recent Refit error message, or "" after a clean Refit: the
    /// buffer is cleared at Refit entry and only written on the error path,
    /// so a Refit that finished without an error reports empty even if an
    /// earlier one failed. Fixed-size member buffer written with snprintf —
    /// chosen over std::string so reporting an error can neither allocate
    /// nor throw inside a noexcept function (truncation is silent).
    [[nodiscard]] const char* LastError() const noexcept;

    /// Recompute the two child boxes B1/B2 from the parent bounds and a
    /// split plane, deterministically and without allocations (plan stage 2,
    /// item 3). Convention: h = n·x - d, h >= 0 -> child 0, h < 0 -> child 1 —
    /// matching MeshSplitter::ClassifyTriangles and the forced-root builder.
    /// Both children inherit the parent's extents on the two non-split axes;
    /// the split axis is cut at s = d / n_axis, clamped into the parent's
    /// extent so the pair always partitions the parent (children ⊆ parent,
    /// union == parent). Non-axis-aligned or non-finite planes yield
    /// child0 = child1 = parent (conservative over-approximation; the
    /// controller itself only ever emits axis-aligned planes).
    static void RebuildChildBounds(const BoundingBox& parent,
                                   const nosp::spatial::SplitPlane& split, BoundingBox& child0,
                                   BoundingBox& child1) noexcept;

    /// The two cached child boxes, recomputed once per Refit (never per
    /// query):
    ///  - neural refit: RebuildChildBounds(triangle bounds, LastSplit());
    ///  - SAH refit: the built root's two child boxes, or {root, root} when
    ///    the tree is a single leaf or empty (no split exists to publish).
    /// Always exactly two entries; both zeroed before the first Refit.
    [[nodiscard]] std::span<const BoundingBox> ChildBounds() const noexcept;

    /// Feature width for the configured mode (12 or 28) — the exact span
    /// handed to PoseTensorEncoder::Encode and SplitPredictor::Predict.
    [[nodiscard]] std::size_t FeatureDim() const noexcept;

    /// One untimed Predict on a zero feature vector, so the predictor's first-run
    /// setup (an ORT session's lazy allocation: measured 2026-10-16, 5.0 ms first vs
    /// 0.03-0.18 ms warm) never lands on a frame. Call once after construction or a
    /// predictor swap, off the hot path; it changes no controller state (no cache,
    /// stabilizer or telemetry update). False when no predictor is active or it
    /// rejects / throws. Allocates (init-time only).
    bool WarmUpPredictor() noexcept;

#ifdef NOSP_ENABLE_ONNXRUNTIME
    /// Build the ONNX-backed predictor for \p config. The tensor contract is
    /// selected by Config::onnxModelType: Model1 (raw frozen features in,
    /// axis_logits[3] + split_offset[1] + view_depth_distance[1] +
    /// mode_logits[4] out) or
    /// Model2LUT (raw frozen features in, axis_offset[4] decoded via argmax
    /// over the first three components + view_depth_distance[1] out). Returns
    /// nullptr with a stderr notice when
    /// the session or signature cannot be established — callers degrade to
    /// SAH. Compiled out entirely without the guard so no bridge symbol is
    /// referenced (the stub-injection test links without
    /// OnnxRuntimeBridge.cpp).
    [[nodiscard]] static std::unique_ptr<SplitPredictor> CreateOnnxPredictor(const Config& config);
#endif

private:
    /// Tight AABB over finite triangle vertices — the SAME v0,v1,v2 fold
    /// order SplitConstrainedBuilder uses, so the forced root plane agrees
    /// bit-for-bit with the built root box. False when nothing was finite.
    [[nodiscard]] static bool ComputeTriangleBounds(
        std::span<const nosp::spatial::Triangle> tris, BoundingBox& out) noexcept;

    /// AABB of Config::bounds (fallback root box).
    [[nodiscard]] BoundingBox BoundsBox() const noexcept;

    /// The cooldown half of ShouldRefit(): true when no cooldown is configured
    /// or enough frames have passed; otherwise counts the suppression.
    [[nodiscard]] bool CooldownAllows() const noexcept;

    /// Predictor for the selected source (nullptr for baseline or an empty slot).
    [[nodiscard]] SplitPredictor* ActivePredictor() noexcept;

    /// Low-confidence gate for one proposal whose softmax margin is \p margin
    /// (-1 = unknown, passes). Records frameTelemetry_.lowConfidence and
    /// counts lowConfidenceCount on rejection. Returns true when the proposal
    /// may proceed.
    [[nodiscard]] bool PassesConfidenceGate(float margin) noexcept;

    /// The last accepted fresh proposal (cameraDirtySkip). Valid only while the
    /// PredictionCache it was produced for stays attached and the source is unchanged.
    struct Anchor {
        SpatialSplit split{};
        float margin = -1.0f;
        bool valid = false;
    };

    /// Encode the camera, run `predictor`, and sanitize its output into
    /// prediction_. Returns true when the prediction is usable (neural path).
    /// Counts rejections and throws in stats_; sets the last error on rejection.
    [[nodiscard]] bool RunPredictor(SplitPredictor* predictor, const Camera3D& camera);

    /// Refresh the published child boxes from the just-built SAH tree
    /// (the forced-root path refreshes them via RebuildChildBounds directly).
    void AdoptTreeChildBounds(const BoundingBox& fallback) noexcept;

    /// Fixed-buffer error recording (never allocates, never throws).
    void SetError(const char* fmt, ...) noexcept;

    Config config_;
    // 28 floats max; FeatureDim() decides how many are live for this config.
    std::array<float, PoseTensorEncoder::kFourierFeatureDim> features_{};
    SplitPrediction prediction_; ///< Predict() scratch; fixed-size, counts reset before each call
    nosp::spatial::BuildArena arena_;
    nosp::spatial::FlatBVH tree_;           ///< Copy of the last successful build
    nosp::spatial::FlatBVH treeBack_;       ///< Build target; copied into tree_ on success
    nosp::spatial::SplitPlane lastSplit_{}; ///< Last forced (neural) root plane
    std::array<BoundingBox, 2> childBounds_{};
    SplitPredictor* model1_ = nullptr;               ///< BORROWED
    SplitPredictor* model2_ = nullptr;               ///< BORROWED
    SplitPredictor* oracle_ = nullptr;               ///< BORROWED; ModelSource::Oracle slot
    std::unique_ptr<SplitPredictor> ownedPredictor_; ///< The only OWNED predictor (ONNX auto-wiring)
    Anchor anchor_{};                                ///< cameraDirtySkip reuse source
    ControllerStats stats_{};
    Camera3D lastRefitCamera_{}; ///< Value member (no alloc) behind ShouldRefit
    bool hasRefitCamera_ = false;
    std::uint64_t frameIndex_ = 0;     ///< AdvanceFrame() ticks
    std::uint64_t lastRefitFrame_ = 0; ///< frameIndex_ at the last refit that produced a tree
    mutable std::uint64_t cooldownSuppressed_ = 0; ///< see CooldownSuppressedCount()
    std::array<char, 192> lastError_{}; ///< Fixed error buffer — never a std::string
    ModelSource modelSource_ = ModelSource::Model1; ///< Default: use an injected predictor when present
    PredictionCache* cache_ = nullptr;     ///< BORROWED, optional
    InferenceCache* inferenceCache_ = nullptr; ///< BORROWED, optional (SetInferenceCache)
    SplitStabilizer* stabilizer_ = nullptr; ///< BORROWED, optional
    AcceptedSplitSink* acceptedSplitSink_ = nullptr; ///< BORROWED, optional (SetAcceptedSplitSink)
    double frameTimeSec_ = 0.0;
    FrameTelemetry frameTelemetry_{};

public:
    /// Selected backend. Declared LAST on purpose: once a member function
    /// ModelSource() exists, every later use of that name in class scope
    /// resolves to the function, not the namespace-scope enum ("'ModelSource'
    /// does not name a type"). All enum-typed declarations above must
    /// therefore precede it, and the .cpp fully qualifies its uses.
    [[nodiscard]] ModelSource ModelSource() const noexcept { return modelSource_; }
};

} // namespace nosp::neural
