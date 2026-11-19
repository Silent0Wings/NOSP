#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/InferenceCache.hpp"
#include "nosp/neural/BatchPrecompute.hpp" // SanitizeSplitPrediction (shared Refit sanitisation)

#include "nosp/benchmark/ProfilingHooks.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <exception>
#include <functional>

// NOTE on ModelSource: DynamicPartitionController::ModelSource() (the getter)
// shadows the namespace-scope ModelSource enum for every lookup inside class
// scope, so this file spells each use fully qualified
// (nosp::neural::ModelSource::...). See the getter comment in the header.

namespace nosp::neural {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kRadToDeg = 180.0 / kPi;

/// Local geometry helpers — repo R6 forbids raylib FUNCTION calls on hot
/// paths, and these three ops are trivial POD math anyway.
[[nodiscard]] inline float Dot3(const Vector3& a, const Vector3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] inline float Length3(const Vector3& v) noexcept {
    return std::sqrt(Dot3(v, v));
}

[[nodiscard]] inline Vector3 Sub3(const Vector3& a, const Vector3& b) noexcept {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] inline float GetComp(const Vector3& v, int axis) noexcept {
    switch (axis) {
        case 0:  return v.x;
        case 1:  return v.y;
        default: return v.z;
    }
}

inline void SetComp(Vector3& v, int axis, float value) noexcept {
    switch (axis) {
        case 0:  v.x = value; break;
        case 1:  v.y = value; break;
        default: v.z = value; break;
    }
}

/// Name() that tolerates a null predictor (quoted into LastError()).
[[nodiscard]] inline const char* NameOf(const SplitPredictor* predictor) noexcept {
    const char* name = (predictor != nullptr) ? predictor->Name() : nullptr;
    return (name != nullptr && name[0] != '\0') ? name : "<unnamed>";
}

/// Softmax margin of the three axis scores: top-1 probability minus top-2
/// probability, in [0, 1]. -1 when the producer emitted no scores (unknown, so
/// the gate passes it). A non-finite score counts as 0, the least confident value,
/// so a poisoned payload can never pass a confidence gate. Model 2 already emits
/// a probability vector (softmax inside the graph, export_model2_onnx.py); a
/// vector that is one (every entry in [0, 1], sum 1 within 1e-3) is used as is,
/// because softmaxing probabilities again would cap the margin near 0.364.
[[nodiscard]] float SoftmaxMargin(const SplitPrediction& p) noexcept {
    if (p.axisLogitCount != 3) return -1.0f;
    double maxLogit = 0.0;
    double rawSum = 0.0;
    bool unitInterval = true;
    for (std::size_t i = 0; i < 3; ++i) {
        if (!std::isfinite(p.axisLogits[i])) return 0.0f;
        const double v = static_cast<double>(p.axisLogits[i]);
        maxLogit = (i == 0) ? v : std::max(maxLogit, v);
        rawSum += v;
        unitInterval = unitInterval && v >= 0.0 && v <= 1.0;
    }
    if (unitInterval && std::abs(rawSum - 1.0) <= 1e-3) {
        std::array<double, 3> given = { static_cast<double>(p.axisLogits[0]),
                                        static_cast<double>(p.axisLogits[1]),
                                        static_cast<double>(p.axisLogits[2]) };
        std::sort(given.begin(), given.end(), std::greater<double>());
        return static_cast<float>(given[0] - given[1]);
    }
    std::array<double, 3> prob{};
    double sum = 0.0;
    for (std::size_t i = 0; i < 3; ++i) {
        prob[i] = std::exp(static_cast<double>(p.axisLogits[i]) - maxLogit); // max term is exp(0) = 1
        sum += prob[i];
    }
    std::sort(prob.begin(), prob.end(), std::greater<double>());
    return static_cast<float>((prob[0] - prob[1]) / sum);
}

} // namespace

// --- Construction ------------------------------------------------------------

DynamicPartitionController::DynamicPartitionController()
    : DynamicPartitionController(Config{}) {}

DynamicPartitionController::DynamicPartitionController(const Config& config)
    : config_(config) {
    // The logits payloads are fixed arrays (fixed-prediction-arrays), so the
    // first Refit's Predict cannot allocate for them. Everything else -- arena,
    // tree -- grows on the first Refit, where the input size is finally known.

#ifdef NOSP_ENABLE_ONNXRUNTIME
    if (!config_.onnx.modelPath.empty()) {
        ownedPredictor_ = CreateOnnxPredictor(config_);
        if (ownedPredictor_ != nullptr) model1_ = ownedPredictor_.get();
    }
#else
    if (!config_.onnx.modelPath.empty()) {
        std::fprintf(stderr,
                     "[DynamicPartitionController] onnx.modelPath '%s' ignored: built "
                     "without NOSP_ENABLE_ONNXRUNTIME; Model 1 stays SAH-only\n",
                     config_.onnx.modelPath.c_str());
    }
#endif
}

// --- Backend selection (plan stage 1, item 2) --------------------------------

void DynamicPartitionController::SetPredictor(SplitPredictor* predictor) noexcept {
    // Current-slot install: Model2 selected => Model2 slot; Oracle selected =>
    // the oracle slot; baseline selected (which has no slot of its own) =>
    // Model 1, the default model. Flow for two live models: SetPredictor(p1)
    // with the default Model1 selected, SetModelSource(Model2), SetPredictor(p2)
    // — then toggle freely.
    if (modelSource_ == nosp::neural::ModelSource::Model2) {
        model2_ = predictor;
    } else if (modelSource_ == nosp::neural::ModelSource::Oracle) {
        oracle_ = predictor;
    } else {
        model1_ = predictor;
    }
    anchor_.valid = false; // the camera-dirty anchor was produced by the old predictor
}

void DynamicPartitionController::SetModelSource(nosp::neural::ModelSource source) noexcept {
    if (source != modelSource_) anchor_.valid = false;
    modelSource_ = source;
}

SplitPredictor* DynamicPartitionController::ActivePredictor() noexcept {
    if (modelSource_ == nosp::neural::ModelSource::Model1) return model1_;
    if (modelSource_ == nosp::neural::ModelSource::Model2) return model2_;
    if (modelSource_ == nosp::neural::ModelSource::Oracle) return oracle_;
    return nullptr; // BaselineSAH: never consult a predictor
}

bool DynamicPartitionController::PassesConfidenceGate(float margin) noexcept {
    // Gate off (threshold 0), or no margin to judge (-1): pass.
    if (!(config_.minSoftmaxMargin > 0.0f) || margin < 0.0f) return true;
    if (margin >= config_.minSoftmaxMargin) return true;
    // Negated comparisons above: a NaN margin falls through and is rejected here.
    ++stats_.lowConfidenceCount;
    frameTelemetry_.lowConfidence = true;
    return false;
}

double DynamicPartitionController::PredictionCacheHitRate() const noexcept {
    return (cache_ != nullptr) ? cache_->GetTelemetry().GetHitRate() : 0.0;
}

bool DynamicPartitionController::RunPredictor(SplitPredictor* predictor, const Camera3D& camera) {
    const std::size_t dim = FeatureDim();
    if (config_.featureMode == FeatureMode::Pose7) {
        PoseTensorEncoder::EncodePose7(camera, config_.pose7Center, config_.pose7Radius,
                                       std::span<float>(features_.data(), dim));
    } else {
        PoseTensorEncoder::Encode(camera, config_.bounds,
                                  std::span<float>(features_.data(), dim),
                                  config_.featureMode == FeatureMode::Fourier28);
    }

    // Reset the fields the controller owns BEFORE the call so a predictor
    // that writes nothing reads as rejected, and a payload it does not emit
    // reads as absent instead of the previous call's values.
    prediction_.valid = false;
    prediction_.axis = 0;
    prediction_.offset = 0.5f;
    prediction_.axisLogitCount = 0;
    prediction_.modeLogitCount = 0;

    const auto t0 = std::chrono::steady_clock::now();
    bool ran = false;
    bool threw = false;
    try {
        ran = predictor->Predict(std::span<const float>(features_.data(), dim), prediction_);
    } catch (const std::exception& e) {
        threw = true;
        SetError("predictor '%s' threw: %s", NameOf(predictor), e.what());
    } catch (...) {
        threw = true;
        SetError("predictor '%s' threw (unknown exception)", NameOf(predictor));
    }
    const auto t1 = std::chrono::steady_clock::now();
    stats_.lastInferenceLatencyMs = std::chrono::duration<float, std::milli>(t1 - t0).count();

    // Sanitize, in this order: structural validity first (so a
    // garbage axis is REJECTED before any offset clamping happens —
    // clampCount counts only offsets that reached the builder), then
    // finiteness, then the axis range, then the offset clamp.
    if (threw) {
        ++stats_.rejectedPredictionCount;
        return false;
    }
    // The rules live in SanitizeSplitPrediction (BatchPrecompute.hpp), shared
    // with the batch precompute so populated and live answers pass the same
    // checks. An out-of-range axis is REJECTED, never clamped: routing axis 9
    // through as axis 2 would trust a broken decoder. The offset clamp is the
    // only mutation in the pipeline.
    bool offsetClamped = false;
    switch (SanitizeSplitPrediction(prediction_, ran, offsetClamped)) {
        case SplitPredictionCheck::Accepted:
            break;
        case SplitPredictionCheck::NotValid:
            ++stats_.rejectedPredictionCount;
            SetError("predictor '%s' rejected (returned false or valid == false)", NameOf(predictor));
            return false;
        case SplitPredictionCheck::NonFiniteOffset:
            ++stats_.rejectedPredictionCount;
            SetError("predictor '%s' produced a non-finite offset", NameOf(predictor));
            return false;
        case SplitPredictionCheck::AxisOutOfRange:
            ++stats_.rejectedPredictionCount;
            SetError("predictor '%s' axis %d out of [0, 2]", NameOf(predictor), prediction_.axis);
            return false;
    }
    if (offsetClamped) ++stats_.clampCount;
    return true;
}

// --- Refit gate --------------------------------------------------------------

bool DynamicPartitionController::ShouldRefit(const Camera3D& camera) const noexcept {
    if (!hasRefitCamera_) return true; // nothing built yet

    // Position delta. Written negated: a NaN delta must TRIGGER a refit,
    // not satisfy the "small enough" comparison by being false everywhere.
    // Measured in scene radii, so the threshold does not depend on scene scale.
    // A non-positive radius cannot be normalized and counts as changed.
    const float radius = config_.bounds.radius;
    if (!(radius > 0.0f)) return true;
    const Vector3 dp = Sub3(camera.position, lastRefitCamera_.position);
    const float posDeltaR = Length3(dp) / radius;
    if (!(posDeltaR <= config_.maxPositionDeltaR)) return CooldownAllows();

    // View-direction pivot: d = target - position, angle between the current
    // and last refit directions. Zero-length or non-finite directions cannot
    // be compared and count as changed (fail toward refitting).
    const Vector3 d0 = Sub3(camera.target, camera.position);
    const Vector3 d1 = Sub3(lastRefitCamera_.target, lastRefitCamera_.position);
    const float l0 = Length3(d0);
    const float l1 = Length3(d1);
    if (!(l0 > 1e-12f) || !(l1 > 1e-12f)) return CooldownAllows();

    const float cosRaw = Dot3(d0, d1) / (l0 * l1);
    const float cosClamped = (cosRaw < -1.0f) ? -1.0f : ((cosRaw > 1.0f) ? 1.0f : cosRaw);
    const float angleDeg = static_cast<float>(std::acos(double(cosClamped)) * kRadToDeg);
    if (!(angleDeg <= config_.maxDirectionAngleDeg)) return CooldownAllows();
    return false;
}

bool DynamicPartitionController::CooldownAllows() const noexcept {
    if (config_.minFramesBetweenRefits == 0) return true;
    if (frameIndex_ - lastRefitFrame_ >= config_.minFramesBetweenRefits) return true;
    ++cooldownSuppressed_;
    return false;
}

std::uint64_t DynamicPartitionController::BreakEvenQueries(float inferMs, float buildMs,
                                                           double queryGainUs) noexcept {
    const double costUs = (double(inferMs) + double(buildMs)) * 1000.0;
    if (!std::isfinite(costUs) || !std::isfinite(queryGainUs) || !(queryGainUs > 0.0) ||
        costUs < 0.0) {
        return UINT64_MAX;
    }
    const double n = std::ceil(costUs / queryGainUs);
    if (!(n < 1.8e19)) return UINT64_MAX;
    return static_cast<std::uint64_t>(n);
}

// --- Refit -------------------------------------------------------------------

bool DynamicPartitionController::Refit(std::span<const nosp::spatial::Triangle> triangles,
                                       const Camera3D& camera) noexcept {
    lastError_[0] = '\0'; // a clean Refit must end with LastError() == ""
    frameTelemetry_ = FrameTelemetry{};
    try {
        // The builder's index space is uint32 and its guard there is an
        // assert (which aborts — the one failure we cannot catch). Refuse
        // oversized input here instead.
        if (triangles.size() > 0xFFFFFFFFull) {
            SetError("Refit refused: %zu triangles exceeds the uint32 index space",
                     triangles.size());
            return false;
        }
        // Reserve for the input size BEFORE any measured work. Growth is
        // allowed here on the first Refit / a new high-water triangle count;
        // a warm arena for this size allocates nothing. (BuildArena::Reserve
        // is declared noexcept by the builder — an allocation failure inside
        // it terminates; see the class comment.)
        arena_.Reserve(static_cast<std::uint32_t>(triangles.size()));

        // --- prediction (stage 1: argmax decode lives in the predictor) -----
        // Model 2 first; a rejected Model 2 prediction is retried with Model 1
        // before the SAH fallback. Model 1 is never tried for other sources.
        bool neural = false;
        bool fromAnchor = false;    // camera-dirty reuse: no lookup, no inference
        bool cacheRejected = false; // a cached proposal failed the margin gate: no predictor runs
        SplitPredictor* const active = ActivePredictor();
        // Camera-dirty check (cameraDirtySkip, off by default): an unmoved camera
        // reuses the anchor proposal before any cache lookup or inference.
        if (config_.cameraDirtySkip && cache_ != nullptr && active != nullptr && anchor_.valid &&
            !cache_->IsCameraDirty(camera, config_.dirtyPositionThreshold,
                                   config_.dirtyAngleThresholdDeg)) {
            prediction_.valid = true;
            prediction_.axis = anchor_.split.axis;
            prediction_.offset = anchor_.split.offset;
            frameTelemetry_.confidenceMargin = anchor_.margin;
            neural = true;
            fromAnchor = true;
            frameTelemetry_.cameraDirtySkip = true;
            ++stats_.dirtySkipCount;
        }
        // Gating order (fixed): inference cache -> PredictionCache -> inference
        // -> stabilizer -> rebuild. Caches only apply when a predictor would run
        // (never to the BaselineSAH source).
        //
        // OPEN OWNER QUESTION (inference-cache-interface, question 1): this policy
        // infers live on EVERY non-Hit (Miss, OutOfBand and NotApplicable all fall
        // through to the PredictionCache and then to RunPredictor, unchanged).
        // The alternative, live inference only on OutOfBand, would change the
        // fall-through condition below and nothing on the Hit path.
        if (!neural && inferenceCache_ != nullptr && active != nullptr) {
            SpatialSplit cached{};
            const LookupStatus status = inferenceCache_->Lookup(camera, cached);
            if (status == LookupStatus::Hit) {
                prediction_.valid = true;
                prediction_.axis = cached.axis;
                prediction_.offset = cached.offset;
                neural = true;
                frameTelemetry_.inferenceCacheHit = true;
            } else if (status == LookupStatus::OutOfBand) {
                frameTelemetry_.inferenceCacheOutOfBand = true;
            }
        }
        if (!neural && cache_ != nullptr && active != nullptr) {
            SpatialSplit cached{};
            float confidence = 0.0f;
            if (cache_->Lookup(camera, cached, confidence)) {
                prediction_.valid = true;
                prediction_.axis = cached.axis;
                prediction_.offset = cached.offset;
                frameTelemetry_.confidenceMargin = confidence;
                if (PassesConfidenceGate(confidence)) {
                    neural = true;
                    frameTelemetry_.cacheHit = true;
                } else {
                    // A stored proposal below the threshold: no predictor re-run
                    // (it would return the same answer), the policy below decides.
                    cacheRejected = true;
                }
            }
        }
        // Live inference. A proposal the margin gate rejects is treated like a
        // rejected prediction: it falls through to the Model 2 -> Model 1 retry.
        const auto runLive = [this, &camera](SplitPredictor* predictor) -> bool {
            frameTelemetry_.inferenceRan = true;
            if (!RunPredictor(predictor, camera)) return false;
            const float margin = SoftmaxMargin(prediction_);
            frameTelemetry_.confidenceMargin = margin;
            return PassesConfidenceGate(margin);
        };
        if (!neural && !cacheRejected && active != nullptr) {
            neural = runLive(active);
            frameTelemetry_.inferenceMs = stats_.lastInferenceLatencyMs;
        }
        if (!neural && !cacheRejected && modelSource_ == nosp::neural::ModelSource::Model2 &&
            model1_ != nullptr) {
            neural = runLive(model1_);
            if (neural) ++stats_.model1FallbackCount;
        }
        frameTelemetry_.neural = neural;

        // Anchor for the camera-dirty check: only a FRESH proposal (inference
        // cache, PredictionCache or live) moves it, so drift accumulates against
        // the camera that produced the proposal, never against the last frame.
        const bool fresh = neural && !fromAnchor;
        if (config_.cameraDirtySkip) {
            if (fresh && cache_ != nullptr) {
                cache_->UpdateLastCamera(camera);
                anchor_ = Anchor{ SpatialSplit{ prediction_.axis, prediction_.offset },
                                  frameTelemetry_.confidenceMargin, true };
            } else if (!neural) {
                anchor_.valid = false; // a rejected proposal is never reused
            }
        }

        // Keep-previous policy: a low-confidence proposal leaves the live tree
        // untouched (it returns like a stabilizer suppression: true, no tree
        // produced). With no tree yet the SAH fallback below applies.
        if (!neural && frameTelemetry_.lowConfidence &&
            config_.lowConfidenceAction == LowConfidenceAction::KeepPrevious && stats_.refitCount > 0) {
            ++stats_.keptPreviousCount;
            lastRefitCamera_ = camera;
            hasRefitCamera_ = true;
            lastRefitFrame_ = frameIndex_;
            return true;
        }

        if (neural) {
            // What the cache or the predictor proposed, BEFORE the stabilizer
            // (which may keep the live tree or smooth the offset).
            frameTelemetry_.proposedAxis = prediction_.axis;
            frameTelemetry_.proposedOffset = prediction_.offset;
        }

        // Only live predictions enter the PredictionCache, and only once a build
        // accepts them (see commitProposal below): a degenerate or failed plane
        // is never stored, so cache hits cannot repeat a rejected split.
        // An InferenceCache hit is already a stored offline answer.
        const bool liveProposal = neural && !fromAnchor && !frameTelemetry_.cacheHit &&
                                  !frameTelemetry_.inferenceCacheHit;
        const SpatialSplit proposal{ prediction_.axis, prediction_.offset };
        const float proposalMargin = frameTelemetry_.confidenceMargin;
        const auto commitProposal = [this, &camera, &proposal, proposalMargin, liveProposal]() noexcept {
            if (liveProposal && cache_ != nullptr) {
                cache_->Insert(camera, proposal, proposalMargin >= 0.0f ? proposalMargin : 1.0f);
            }
        };

        if (neural && stabilizer_ != nullptr) {
            SpatialSplit stable{};
            const bool rebuild = stabilizer_->Filter(proposal, 1.0f, frameTimeSec_, stable);
            if (!rebuild) {
                // Suppressed: keep the live tree; the decision was made for this
                // camera, so the gate measures from here.
                frameTelemetry_.stabilizerAccepted = false;
                commitProposal();
                lastRefitCamera_ = camera;
                hasRefitCamera_ = true;
                lastRefitFrame_ = frameIndex_;
                return true;
            }
            prediction_.axis = stable.axis;
            prediction_.offset = stable.offset;
        }

        // --- tree buffers: reserved to the builder's 2N-1 node / N index bound
        // (the same bound BuildArena::Reserve uses), so the copy-outs below
        // never allocate on a warm refit, whatever shape this tree takes.
        {
            const std::size_t n = triangles.size();
            const std::size_t nodeBound = (n > 0) ? (2 * n - 1) : 0;
            for (nosp::spatial::FlatBVH* t : { &tree_, &treeBack_ }) {
                if (t->nodes.capacity() < nodeBound) t->nodes.reserve(nodeBound);
                if (t->primIndices.capacity() < n) t->primIndices.reserve(n);
            }
        }

        // --- root box: triangle-set bounds, sphere fallback (empty / all-NaN)
        BoundingBox rootBox{};
        if (!ComputeTriangleBounds(triangles, rootBox)) rootBox = BoundsBox();

        // --- neural path: forced-root split-constrained build ---------------
        if (neural) {
            const nosp::spatial::SplitPlane plane = nosp::spatial::SplitPlane::AxisAligned(
                prediction_.axis, rootBox, prediction_.offset);
            bool degenerate = false;
            try {
                // Build into the BACK buffer, then copy into tree_
                // (double-buffered-bvh-refit). Both keep their capacity, so a
                // warm refit allocates nothing; a build that throws leaves
                // tree_ untouched. A swap was rejected to keep tree_'s
                // buffers stable across refits (callers may hold its data).
                const auto b0 = std::chrono::steady_clock::now();
                nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(
                    triangles, plane, config_.build, arena_, treeBack_);
                // Degenerate forced root: the predicted plane left one side
                // empty, so the builder returned a single leaf. Publishing it
                // would count a neural refit whose child boxes describe a split
                // the tree does not have, so it is rejected to SAH below
                // (tree_ stays untouched). Empty input has no root to split and
                // is not degenerate.
                degenerate = !triangles.empty() && !nosp::spatial::HasUsableRoot(treeBack_);
                if (!degenerate) {
                    tree_.nodes.assign(treeBack_.nodes.begin(), treeBack_.nodes.end());
                    tree_.primIndices.assign(treeBack_.primIndices.begin(),
                                             treeBack_.primIndices.end());
                    lastSplit_ = plane;
                    RebuildChildBounds(rootBox, plane, childBounds_[0], childBounds_[1]);
                    stats_.lastBuildLatencyMs = std::chrono::duration<float, std::milli>(
                        std::chrono::steady_clock::now() - b0).count();
                    frameTelemetry_.rebuildRan = true;
                    frameTelemetry_.axis = prediction_.axis;
                    frameTelemetry_.offset = prediction_.offset;
                    frameTelemetry_.rebuildMs = stats_.lastBuildLatencyMs;
                    commitProposal();
                    ++stats_.neuralRefitCount;
                    ++stats_.refitCount;
                    lastRefitCamera_ = camera;
                    hasRefitCamera_ = true;
                    lastRefitFrame_ = frameIndex_;
                    if (acceptedSplitSink_ != nullptr) {
                        acceptedSplitSink_->OnAcceptedSplit(triangles, prediction_.axis, prediction_.offset);
                    }
                    return true;
                }
            } catch (const std::exception& e) {
                SetError("neural build failed: %s (SAH fallback)", e.what());
            } catch (...) {
                SetError("neural build failed (unknown exception; SAH fallback)");
            }
            if (degenerate) {
                ++stats_.degenerateRootCount;
                frameTelemetry_.neural = false; // the proposed split was not accepted
                SetError("neural forced root degenerate (one side empty; SAH fallback)");
            }
            // The anchor proposal did not produce a tree: drop it, so the camera-
            // dirty check cannot keep reusing a plane that was rejected.
            anchor_.valid = false;
            // Fall through to SAH. A failed or degenerate build left tree_
            // untouched — CurrentTree() still serves the previous tree until
            // (and unless) the SAH build below succeeds.
        }

        // --- SAH: the universal fallback (baseline, missing/failed predictor,
        // --- or a neural build that threw) ------------------------------------
        try {
            const auto b0 = std::chrono::steady_clock::now();
            nosp::spatial::SplitConstrainedBuilder::BuildDefaultSAH(triangles, config_.build,
                                                                    arena_, treeBack_);
            tree_.nodes.assign(treeBack_.nodes.begin(), treeBack_.nodes.end());
            tree_.primIndices.assign(treeBack_.primIndices.begin(), treeBack_.primIndices.end());
            AdoptTreeChildBounds(rootBox);
            stats_.lastBuildLatencyMs = std::chrono::duration<float, std::milli>(
                std::chrono::steady_clock::now() - b0).count();
            frameTelemetry_.rebuildRan = true;
            frameTelemetry_.rebuildMs = stats_.lastBuildLatencyMs;
            ++stats_.sahFallbackCount;
            ++stats_.refitCount;
            lastRefitCamera_ = camera;
            hasRefitCamera_ = true;
            lastRefitFrame_ = frameIndex_;
            return false;
        } catch (const std::exception& e) {
            SetError("SAH build failed: %s", e.what());
            return false;
        } catch (...) {
            SetError("SAH build failed (unknown exception)");
            return false;
        }
    } catch (const std::exception& e) {
        SetError("Refit aborted: %s", e.what());
        return false;
    } catch (...) {
        SetError("Refit aborted (unknown exception)");
        return false;
    }
}

// --- Accessors ---------------------------------------------------------------

const nosp::spatial::FlatBVH& DynamicPartitionController::CurrentTree() const noexcept {
    return tree_;
}

const nosp::spatial::SplitPlane& DynamicPartitionController::LastSplit() const noexcept {
    return lastSplit_;
}

const BoundingSphere& DynamicPartitionController::Bounds() const noexcept {
    return config_.bounds;
}

const DynamicPartitionController::ControllerStats& DynamicPartitionController::Stats() const
    noexcept {
    return stats_;
}

const char* DynamicPartitionController::LastError() const noexcept {
    return lastError_.data();
}

std::span<const BoundingBox> DynamicPartitionController::ChildBounds() const noexcept {
    return std::span<const BoundingBox>(childBounds_.data(), childBounds_.size());
}

bool DynamicPartitionController::WarmUpPredictor() noexcept {
    SplitPredictor* predictor = ActivePredictor();
    if (predictor == nullptr) return false;
    try {
        std::vector<float> zeros(FeatureDim(), 0.0f);
        SplitPrediction out{};
        return predictor->Predict(std::span<const float>(zeros.data(), zeros.size()), out);
    } catch (...) {
        return false;
    }
}

std::size_t DynamicPartitionController::FeatureDim() const noexcept {
    if (config_.featureMode == FeatureMode::Pose7) return PoseTensorEncoder::kPose7FeatureDim;
    return (config_.featureMode == FeatureMode::Base12)
               ? PoseTensorEncoder::kBaseFeatureDim
               : PoseTensorEncoder::kFourierFeatureDim;
}

// --- Child bounds (plan stage 2, item 3) -------------------------------------

void DynamicPartitionController::RebuildChildBounds(const BoundingBox& parent,
                                                    const nosp::spatial::SplitPlane& split,
                                                    BoundingBox& child0,
                                                    BoundingBox& child1) noexcept {
    NOSP_PROFILE_ZONE("Split Rebuild");

    // Convention (matches MeshSplitter::ClassifyTriangles and the
    // SplitConstrainedBuilder forced root): h = n·x - d, h >= 0 -> child 0,
    // h < 0 -> child 1. Both children copy the parent's extents on the two
    // non-split axes; the split axis is cut at the plane coordinate
    // s = d / n_axis, clamped into the parent's extent so the pair is always
    // a true partition (children ⊆ parent, union == parent) even when a
    // caller's d lands outside the box.
    const float nx = split.normal.x;
    const float ny = split.normal.y;
    const float nz = split.normal.z;

    int axis = -1;
    int nonzero = 0;
    if (nx != 0.0f) { axis = 0; ++nonzero; }
    if (ny != 0.0f) { axis = 1; ++nonzero; }
    if (nz != 0.0f) { axis = 2; ++nonzero; }
    if (nonzero != 1) {
        // Oriented (non-axis-aligned) normal: extent surgery cannot localize
        // the cut — the conservative, deterministic answer is both children
        // == parent. The controller itself only ever emits axis-aligned
        // planes (SplitPlane::AxisAligned), so this branch is defensive.
        child0 = parent;
        child1 = parent;
        return;
    }

    const float n = GetComp(split.normal, axis);
    const float s = split.d / n; // plane coordinate on `axis`
    if (!std::isfinite(s)) {
        child0 = parent;
        child1 = parent;
        return;
    }

    float lo = GetComp(parent.min, axis);
    float hi = GetComp(parent.max, axis);
    if (lo > hi) { const float t = lo; lo = hi; hi = t; } // tolerate inverted input
    const float cut = (s < lo) ? lo : ((s > hi) ? hi : s);

    child0 = parent;
    child1 = parent;
    if (n > 0.0f) {
        // h >= 0 <=> x[axis] >= cut: child 0 is the upper slab.
        SetComp(child0.min, axis, cut);
        SetComp(child1.max, axis, cut);
    } else {
        // n < 0: h >= 0 <=> x[axis] <= cut: child 0 is the lower slab.
        SetComp(child0.max, axis, cut);
        SetComp(child1.min, axis, cut);
    }
}

// --- Private helpers ---------------------------------------------------------

bool DynamicPartitionController::ComputeTriangleBounds(
    std::span<const nosp::spatial::Triangle> tris, BoundingBox& out) noexcept {
    // Same fold as SplitConstrainedBuilder's PrimRec (v0, v1, v2 in index
    // order, non-finite vertices skipped, first finite vertex seeds the box):
    // the forced root plane then agrees bit-for-bit with the built root box.
    // A single NaN vertex must never poison every min/max comparison.
    out.min = { 0.0f, 0.0f, 0.0f };
    out.max = { 0.0f, 0.0f, 0.0f };
    bool seen = false;
    auto grow = [&out, &seen](const Vector3& v) noexcept {
        if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) return;
        if (!seen) {
            out.min = v;
            out.max = v;
            seen = true;
            return;
        }
        if (v.x < out.min.x) out.min.x = v.x;
        if (v.x > out.max.x) out.max.x = v.x;
        if (v.y < out.min.y) out.min.y = v.y;
        if (v.y > out.max.y) out.max.y = v.y;
        if (v.z < out.min.z) out.min.z = v.z;
        if (v.z > out.max.z) out.max.z = v.z;
    };
    for (const nosp::spatial::Triangle& t : tris) {
        grow(t.v0);
        grow(t.v1);
        grow(t.v2);
    }
    return seen;
}

BoundingBox DynamicPartitionController::BoundsBox() const noexcept {
    const BoundingSphere& s = config_.bounds;
    BoundingBox box;
    box.min = { s.center.x - s.radius, s.center.y - s.radius, s.center.z - s.radius };
    box.max = { s.center.x + s.radius, s.center.y + s.radius, s.center.z + s.radius };
    return box;
}

void DynamicPartitionController::AdoptTreeChildBounds(const BoundingBox& fallback) noexcept {
    const auto& nodes = tree_.nodes;
    if (nodes.empty()) {
        childBounds_[0] = fallback;
        childBounds_[1] = fallback;
        return;
    }
    const nosp::spatial::BvhNode& root = nodes[0];
    if (nosp::spatial::HasUsableRoot(tree_)) {
        const std::size_t left = root.leftOrFirst;
        const std::size_t right = left + 1;
        if (right < nodes.size()) {
            childBounds_[0] = nodes[left].box;
            childBounds_[1] = nodes[right].box;
            return;
        }
    }
    // Single-leaf tree (or malformed index): there is no split to publish,
    // so both boxes report the root extent.
    childBounds_[0] = root.box;
    childBounds_[1] = root.box;
}

void DynamicPartitionController::SetError(const char* fmt, ...) noexcept {
    va_list args;
    va_start(args, fmt);
    std::vsnprintf(lastError_.data(), lastError_.size(), fmt, args);
    va_end(args);
    // Truncation is silent by design: a fixed buffer keeps error reporting
    // allocation-free and infallible inside a noexcept function, and any
    // prefix still identifies the failure.
}

// --- ONNX-backed predictor (compiled out without NOSP_ENABLE_ONNXRUNTIME) ----

#ifdef NOSP_ENABLE_ONNXRUNTIME

namespace {

// Exported tensor contract this decoder expects (Model 1, matching
// OnnxRuntimeBridge's CreateModel1Bridge signature validation and the frozen
// kModel1OutputNames list):
//   input  "camera_pose"         : float32 [1, dim] — the RAW frozen feature
//                                  vector (12D base or 28D Fourier per
//                                  Config::featureMode);
//   output "axis_logits"         : float32 [1, 3]   — argmax decodes the split axis;
//   output "split_offset"        : float32 [1, 1]   — normalized split offset
//                                  (clamped to [0.05, 0.95] by the controller);
//   output "view_depth_distance" : float32 [1, 1]   — camera-relative
//                                  view-aligned split position, decoded and
//                                  published on SplitPrediction::viewDepthDistance
//                                  (the axis + offset split decision ignores it);
//   output "mode_logits"         : float32 [1, 4]   — split-mode logits, argmax
//                                  decoded and published on
//                                  SplitPrediction::modeClass (0=X, 1=Y, 2=Z,
//                                  3=VIEW_DEPTH_MODE) with the raw payload on
//                                  SplitPrediction::modeLogits (the axis +
//                                  offset split decision ignores it too).
// RunInferenceZeroAllocation copies outputs in SESSION ORDER, so the buffers
// are bound BY NAME against the session's output order instead of fixed
// indices; an output outside the frozen contract list is bound to a discard
// slot the copy step skips. Every ORT/tensor-shape failure surfaces as a false
// return from the bridge and maps to valid = false here, which is the
// controller's cue to fall back to SAH.
/// The model's `camera_pose` feature width (last input dimension) when it is
/// fixed, else -1. A fixed width that differs from the controller's encoder
/// (12 / 28) can never be fed: such a model is inert, not a silent SAH
/// fallback on every frame (runtime-encoder-parity).
std::int64_t ModelPoseWidth(const OnnxRuntimeBridge& bridge) {
    const std::vector<std::int64_t> shape = bridge.GetInputShape("camera_pose");
    return shape.empty() ? -1 : shape.back();
}

class OnnxSplitPredictor final : public SplitPredictor {
public:
    explicit OnnxSplitPredictor(const DynamicPartitionController::Config& config)
        : bridge_(config.onnx), name_("onnx:" + config.onnx.modelPath) {
        featureDim_ = (config.featureMode == DynamicPartitionController::FeatureMode::Pose7)
                          ? PoseTensorEncoder::kPose7FeatureDim
                          : (config.featureMode == DynamicPartitionController::FeatureMode::Base12)
                          ? PoseTensorEncoder::kBaseFeatureDim
                          : PoseTensorEncoder::kFourierFeatureDim;
        inputShape_ = { 1, static_cast<std::int64_t>(featureDim_) };

        if (!bridge_.IsInitialized()) {
            inert_ = true;
            return;
        }
        // Signature validation follows the frozen kModel1OutputNames list
        // (exact-count), so the four-output graph the current export writes is
        // the accepted Model 1 contract.
        inert_ = !bridge_.ValidateModelSignature({ "camera_pose" },
                                                 Model1ExpectedOutputs());
        if (!inert_) {
            const std::int64_t width = ModelPoseWidth(bridge_);
            if (width > 0 && width != static_cast<std::int64_t>(featureDim_)) {
                std::fprintf(stderr,
                             "[OnnxSplitPredictor] %s takes a %lld-wide camera_pose but the runtime encoder "
                             "produces %zu features (runtime-encoder-parity); predictor inert\n",
                             name_.c_str(), static_cast<long long>(width), featureDim_);
                inert_ = true;
                return;
            }
        }
        if (inert_) {
            std::fprintf(stderr,
                         "[OnnxSplitPredictor] %s does not expose the axis_logits/"
                         "split_offset/view_depth_distance/mode_logits contract; "
                         "predictor inert (SAH fallback)\n",
                         name_.c_str());
            return;
        }

        // Prebind the zero-allocation output vectors ONCE (in SESSION ORDER):
        // every contract output gets its fixed stack buffer, any output outside
        // the contract list gets a discard slot, so Predict() never allocates
        // and graph output order never matters.
        outs_.clear();
        outSizes_.clear();
        for (const std::string& outputName : bridge_.GetOutputNames()) {
            if (outputName == kModel1OutputNames[0]) {        // "axis_logits"
                outs_.push_back(axisLogits_.data());
                outSizes_.push_back(axisLogits_.size());
            } else if (outputName == kModel1OutputNames[1]) { // "split_offset"
                outs_.push_back(offset_.data());
                outSizes_.push_back(offset_.size());
            } else if (outputName == kModel1OutputNames[2]) { // "view_depth_distance"
                outs_.push_back(viewDepth_.data());
                outSizes_.push_back(viewDepth_.size());
            } else if (outputName == kModel1OutputNames[3]) { // "mode_logits"
                outs_.push_back(modeLogits_.data());
                outSizes_.push_back(modeLogits_.size());
            } else {
                outs_.push_back(nullptr); // discard slot: the copy step skips it
                outSizes_.push_back(0);
            }
        }
    }

    bool Predict(std::span<const float> features, SplitPrediction& out) override {
        out.valid = false;
        if (inert_ || features.size() != featureDim_) return false;
        if (!bridge_.RunInferenceZeroAllocation("camera_pose", features.data(), inputShape_,
                                                outs_, outSizes_)) {
            return false;
        }
        // argmax over the 3 axis logits: non-finite logits disqualify the
        // decode (a poisoned logit set must not pick an axis), ties keep the
        // LOWEST index (strict '>'), matching argmax's usual convention.
        int best = -1;
        for (int i = 0; i < 3; ++i) {
            const float logit = axisLogits_[static_cast<std::size_t>(i)];
            if (!std::isfinite(logit)) return false;
            if (best < 0 || logit > axisLogits_[static_cast<std::size_t>(best)]) best = i;
        }
        if (best < 0) return false;
        out.axis = best;
        out.offset = offset_[0]; // scalar; finiteness is the controller's sanitize step
        // "view_depth_distance" is decoded and validated here (a poisoned
        // depth output disqualifies the whole prediction, like a poisoned logit
        // set) but does not influence the axis + offset split decision; it is
        // published for consumers such as the gizmo's view-depth slider.
        if (!std::isfinite(viewDepth_[0])) return false;
        out.viewDepthDistance = viewDepth_[0];
        // "mode_logits" is decoded exactly like the axis logits: non-finite
        // values disqualify the prediction (a poisoned logit set must not pick
        // a split-mode class), ties keep the LOWEST index. The decoded class is
        // published on SplitPrediction::modeClass with the raw payload beside
        // it; like view_depth_distance it does not influence the axis + offset
        // split decision yet.
        int bestMode = -1;
        for (int i = 0; i < 4; ++i) {
            const float logit = modeLogits_[static_cast<std::size_t>(i)];
            if (!std::isfinite(logit)) return false;
            if (bestMode < 0 || logit > modeLogits_[static_cast<std::size_t>(bestMode)]) bestMode = i;
        }
        if (bestMode < 0) return false;
        out.modeClass = bestMode;
        std::copy(modeLogits_.begin(), modeLogits_.end(), out.modeLogits.begin());
        out.modeLogitCount = static_cast<std::uint8_t>(out.modeLogits.size());
        std::copy(axisLogits_.begin(), axisLogits_.end(), out.axisLogits.begin());
        out.axisLogitCount = static_cast<std::uint8_t>(out.axisLogits.size());
        out.valid = true;
        return true;
    }

    [[nodiscard]] const char* Name() const noexcept override { return name_.c_str(); }

private:
    OnnxRuntimeBridge bridge_;
    std::string name_;
    std::vector<std::int64_t> inputShape_;
    std::array<float, 3> axisLogits_{};
    std::array<float, 1> offset_{};
    std::array<float, 1> viewDepth_{}; // "view_depth_distance"
    std::array<float, 4> modeLogits_{}; // "mode_logits"
    std::vector<float*> outs_;      // one slot per session output, built in the ctor
    std::vector<std::size_t> outSizes_;
    std::size_t featureDim_ = 0;
    bool inert_ = false;

public:
    [[nodiscard]] bool Ready() const noexcept override { return !inert_; }
};

// Exported tensor contract this decoder expects (Model 2 LUT — a learned
// lookup table folding axis logits and offset into one output; matches
// OnnxRuntimeBridge's CreateModel2Bridge and the frozen kModel2OutputNames):
//   input  "camera_pose"         : float32 [1, dim] — the RAW frozen feature
//                                  vector (12D base or 28D Fourier per
//                                  Config::featureMode);
//   output "axis_offset"         : float32 [1, 4]   — [axis_x, axis_y, axis_z,
//                                  offset]; argmax over the first three components
//                                  decodes the split axis, the fourth is the
//                                  normalized split offset (clamped to
//                                  [0.05, 0.95] by the controller);
//   output "view_depth_distance" : float32 [1, 1]   — camera-relative
//                                  view-aligned split position, published on
//                                  SplitPrediction::viewDepthDistance like
//                                  Model 1's (the split decision ignores it).
// Same binding and failure surface as OnnxSplitPredictor: outputs bound BY
// NAME in session order with a discard slot for outputs not consumed yet, and
// every ORT/tensor-shape failure returns false from the bridge and maps to
// valid = false here, which is the controller's cue to fall back to SAH.
class Model2LUTPredictor final : public SplitPredictor {
public:
    explicit Model2LUTPredictor(const DynamicPartitionController::Config& config)
        : bridge_(config.onnx), name_("onnx_lut:" + config.onnx.modelPath) {
        featureDim_ = (config.featureMode == DynamicPartitionController::FeatureMode::Pose7)
                          ? PoseTensorEncoder::kPose7FeatureDim
                          : (config.featureMode == DynamicPartitionController::FeatureMode::Base12)
                          ? PoseTensorEncoder::kBaseFeatureDim
                          : PoseTensorEncoder::kFourierFeatureDim;
        inputShape_ = { 1, static_cast<std::int64_t>(featureDim_) };

        if (!bridge_.IsInitialized()) {
            inert_ = true;
            return;
        }
        // The exact two-output set {"axis_offset", "view_depth_distance"}: the
        // regenerated Model 2 artifact carries the depth output beside the
        // unchanged axis_offset, and an older single-output graph must NOT
        // validate here (frozen list in kModel2OutputNames).
        inert_ = !bridge_.ValidateModelSignature({ "camera_pose" },
                                                 Model2ExpectedOutputs());
        if (!inert_) {
            const std::int64_t width = ModelPoseWidth(bridge_);
            if (width > 0 && width != static_cast<std::int64_t>(featureDim_)) {
                std::fprintf(stderr,
                             "[Model2LUTPredictor] %s takes a %lld-wide camera_pose but the runtime encoder "
                             "produces %zu features (runtime-encoder-parity); predictor inert\n",
                             name_.c_str(), static_cast<long long>(width), featureDim_);
                inert_ = true;
                return;
            }
        }
        if (inert_) {
            std::fprintf(stderr,
                         "[Model2LUTPredictor] %s does not expose the axis_offset/"
                         "view_depth_distance contract; predictor inert (SAH fallback)\n",
                         name_.c_str());
            return;
        }

        // Prebind the zero-allocation output vectors ONCE (in SESSION ORDER):
        // every contract output gets its fixed stack buffer, any output the
        // decoder does not consume yet gets a discard slot, so Predict() never
        // allocates and graph output order never matters.
        outs_.clear();
        outSizes_.clear();
        for (const std::string& outputName : bridge_.GetOutputNames()) {
            if (outputName == kModel2OutputNames[0]) {        // "axis_offset"
                outs_.push_back(lutOutput_.data());
                outSizes_.push_back(lutOutput_.size());
            } else if (outputName == kModel2OutputNames[1]) { // "view_depth_distance"
                outs_.push_back(viewDepth_.data());
                outSizes_.push_back(viewDepth_.size());
            } else {
                outs_.push_back(nullptr); // discard slot: the copy step skips it
                outSizes_.push_back(0);
            }
        }
    }

    bool Predict(std::span<const float> features, SplitPrediction& out) override {
        out.valid = false;
        if (inert_ || features.size() != featureDim_) return false;
        if (!bridge_.RunInferenceZeroAllocation("camera_pose", features.data(), inputShape_,
                                                outs_, outSizes_)) {
            return false;
        }
        // argmax over the first 3 components [axis_x, axis_y, axis_z]:
        // non-finite components disqualify the decode (a poisoned output must
        // not pick an axis), ties keep the LOWEST index (strict '>'),
        // matching OnnxSplitPredictor's decode convention.
        int best = -1;
        for (int i = 0; i < 3; ++i) {
            const float logit = lutOutput_[static_cast<std::size_t>(i)];
            if (!std::isfinite(logit)) return false;
            if (best < 0 || logit > lutOutput_[static_cast<std::size_t>(best)]) best = i;
        }
        if (best < 0) return false;
        out.axis = best;
        out.offset = lutOutput_[3]; // scalar; finiteness is the controller's sanitize step
        // "view_depth_distance" is decoded and validated here (a poisoned
        // depth output disqualifies the whole prediction) but does not
        // influence the axis + offset split decision; published like Model 1's.
        if (!std::isfinite(viewDepth_[0])) return false;
        out.viewDepthDistance = viewDepth_[0];
        std::copy(lutOutput_.begin(), lutOutput_.begin() + 3, out.axisLogits.begin());
        out.axisLogitCount = 3;
        out.valid = true;
        return true;
    }

    [[nodiscard]] const char* Name() const noexcept override { return name_.c_str(); }

private:
    OnnxRuntimeBridge bridge_;
    std::string name_;
    std::vector<std::int64_t> inputShape_;
    std::array<float, 4> lutOutput_{}; // [axis_x, axis_y, axis_z, offset]
    std::array<float, 1> viewDepth_{}; // "view_depth_distance"
    std::vector<float*> outs_;         // one slot per session output, built in the ctor
    std::vector<std::size_t> outSizes_;
    std::size_t featureDim_ = 0;
    bool inert_ = false;

public:
    [[nodiscard]] bool Ready() const noexcept override { return !inert_; }
};

} // namespace

std::unique_ptr<SplitPredictor> DynamicPartitionController::CreateOnnxPredictor(
    const Config& config) {
    try {
        if (config.onnx.modelPath.empty()) return nullptr;
        if (config.onnxModelType == OnnxModelType::Model2LUT) {
            return std::make_unique<Model2LUTPredictor>(config);
        }
        return std::make_unique<OnnxSplitPredictor>(config);
    } catch (const std::exception& e) {
        std::fprintf(stderr,
                     "[DynamicPartitionController] ONNX predictor for '%s' unavailable: %s\n",
                     config.onnx.modelPath.c_str(), e.what());
        return nullptr;
    } catch (...) {
        std::fprintf(stderr,
                     "[DynamicPartitionController] ONNX predictor for '%s' unavailable "
                     "(unknown error)\n",
                     config.onnx.modelPath.c_str());
        return nullptr;
    }
}

#endif // NOSP_ENABLE_ONNXRUNTIME

} // namespace nosp::neural
