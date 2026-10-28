#include "nosp/neural/InferenceCache.hpp"

#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor, SplitPrediction, Config::kMinOffset/kMaxOffset

#include <algorithm>
#include <cmath>

namespace nosp::neural {

namespace {

inline std::uint64_t SplitMix64(std::uint64_t x) noexcept {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    x ^= x >> 31;
    return x;
}

constexpr float kRadToDeg = 57.2957795f;

} // namespace

// ---------------------------------------------------------------------------
// NoOpInferenceCache
// ---------------------------------------------------------------------------

LookupStatus NoOpInferenceCache::Lookup(const Camera3D& /*pose*/, SpatialSplit& /*outSplit*/) noexcept {
    telemetry_.lookups++;
    telemetry_.misses++;
    return LookupStatus::Miss;
}

PopulateReport NoOpInferenceCache::Populate(SplitPredictor& /*predictor*/,
                                            std::uint64_t /*modelFingerprint*/,
                                            std::span<const Camera3D> /*poseSet*/,
                                            std::size_t /*featureWidth*/,
                                            const PoseFeatureEncoder& /*encode*/) {
    PopulateReport report;
    report.refusal = "refused: no-op cache stores nothing";
    return report;
}

void NoOpInferenceCache::Clear() noexcept {
    telemetry_ = InferenceCacheTelemetry{};
}

// ---------------------------------------------------------------------------
// PopulatedInferenceCache
// ---------------------------------------------------------------------------

PopulatedInferenceCache::PopulatedInferenceCache(QuantizationConfig quant, BoundingSphere bounds) noexcept
    : quant_(quant), bounds_(bounds) {}

void PopulatedInferenceCache::ResetStore() noexcept {
    for (auto& entry : entries_) {
        entry = Entry{};
    }
    size_ = 0;
    fingerprint_ = 0;
    bound_ = false;
    minRadius_ = 0.0f;
    maxRadius_ = 0.0f;
    telemetry_.populated = 0; // an unbound cache reports 0 stored poses
}

void PopulatedInferenceCache::Clear() noexcept {
    ResetStore();
    telemetry_ = InferenceCacheTelemetry{};
}

std::uint64_t PopulatedInferenceCache::HashQuantized(const QuantizedPose& q) noexcept {
    std::uint64_t h = SplitMix64(static_cast<std::uint64_t>(q.qx));
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qy)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qz)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qyaw)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qpitch)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    return h;
}

// Same quantisation as PredictionCache::Quantize, so a populated grid and the
// live cache agree on what "the same pose" means.
PopulatedInferenceCache::QuantizedPose PopulatedInferenceCache::Quantize(const Camera3D& pose) const noexcept {
    float step = quant_.positionVoxelSize * quant_.sceneRadius;
    if (step <= 1e-5f) step = 0.05f;

    auto qx = static_cast<std::int64_t>(std::llround(pose.position.x / step));
    auto qy = static_cast<std::int64_t>(std::llround(pose.position.y / step));
    auto qz = static_cast<std::int64_t>(std::llround(pose.position.z / step));

    float dx = pose.target.x - pose.position.x;
    float dy = pose.target.y - pose.position.y;
    float dz = pose.target.z - pose.position.z;
    float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (len > 1e-6f) {
        dx /= len;
        dy /= len;
        dz /= len;
    } else {
        dx = 0.0f; dy = 0.0f; dz = -1.0f;
    }

    float angStep = (quant_.angularStepDeg > 0.1f) ? quant_.angularStepDeg : 2.5f;
    float yawDeg = std::atan2(dz, dx) * kRadToDeg;
    float pitchDeg = std::asin(std::clamp(dy, -1.0f, 1.0f)) * kRadToDeg;

    auto qyaw = static_cast<std::int64_t>(std::llround(yawDeg / angStep));
    auto qpitch = static_cast<std::int64_t>(std::llround(pitchDeg / angStep));

    return QuantizedPose{ qx, qy, qz, qyaw, qpitch };
}

float PopulatedInferenceCache::RadiusOf(const Camera3D& pose) const noexcept {
    const float dx = pose.position.x - bounds_.center.x;
    const float dy = pose.position.y - bounds_.center.y;
    const float dz = pose.position.z - bounds_.center.z;
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

bool PopulatedInferenceCache::Insert(const QuantizedPose& pose, std::uint64_t key, const SpatialSplit& split) noexcept {
    constexpr std::size_t kMaxProbes = 4;
    const std::size_t baseIdx = static_cast<std::size_t>(key % kCapacity);
    for (std::size_t p = 0; p < kMaxProbes; ++p) {
        const std::size_t idx = (baseIdx + p) % kCapacity;
        Entry& entry = entries_[idx];
        if (!entry.valid) {
            entry = Entry{ key, pose, split, true };
            ++size_;
            return true;
        }
        if (entry.key == key && entry.pose == pose) {
            entry.split = split;
            return true;
        }
    }
    return false;
}

LookupStatus PopulatedInferenceCache::Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept {
    telemetry_.lookups++;
    if (!bound_) {
        telemetry_.notApplicable++;
        return LookupStatus::NotApplicable;
    }

    const float radius = RadiusOf(pose);
    const float tolerance = 1e-4f * std::max(1.0f, maxRadius_);
    if (radius < minRadius_ - tolerance || radius > maxRadius_ + tolerance) {
        telemetry_.outOfBand++;
        return LookupStatus::OutOfBand;
    }

    const QuantizedPose q = Quantize(pose);
    const std::uint64_t key = HashQuantized(q);

    constexpr std::size_t kMaxProbes = 4;
    const std::size_t baseIdx = static_cast<std::size_t>(key % kCapacity);
    for (std::size_t p = 0; p < kMaxProbes; ++p) {
        const std::size_t idx = (baseIdx + p) % kCapacity;
        const Entry& entry = entries_[idx];
        if (entry.valid && entry.key == key && entry.pose == q) {
            telemetry_.hits++;
            outSplit = entry.split;
            return LookupStatus::Hit;
        }
        if (!entry.valid) {
            break;
        }
    }

    telemetry_.misses++;
    return LookupStatus::Miss;
}

PopulateReport PopulatedInferenceCache::Populate(SplitPredictor& predictor,
                                                 std::uint64_t modelFingerprint,
                                                 std::span<const Camera3D> poseSet,
                                                 std::size_t featureWidth,
                                                 const PoseFeatureEncoder& encode) {
    PopulateReport report;
    // Refusals below leave any previous store untouched.
    if (modelFingerprint == 0) {
        report.refusal = "refused: model fingerprint is 0 (unbound)";
        return report;
    }
    if (!predictor.Ready()) {
        report.refusal = "refused: predictor is not Ready()";
        return report;
    }
    if (poseSet.empty()) {
        report.refusal = "refused: empty pose set";
        return report;
    }
    if (poseSet.size() > kCapacity) {
        report.refusal = "refused: pose set exceeds kCapacity";
        return report;
    }
    if (featureWidth == 0 || featureWidth > kMaxFeatureWidth) {
        report.refusal = "refused: feature width outside [1, kMaxFeatureWidth]";
        return report;
    }
    if (!encode) {
        report.refusal = "refused: no feature encoder";
        return report;
    }

    // From here on the previous store is replaced.
    ResetStore();
    try {
        std::array<float, kMaxFeatureWidth> row{};
        const std::span<float> rowOut(row.data(), featureWidth);
        const std::span<const float> rowIn(row.data(), featureWidth);

        for (const Camera3D& pose : poseSet) {
            if (!encode(pose, rowOut)) {
                ++report.rejectedPredictions;
                continue;
            }
            SplitPrediction prediction{};
            const bool ok = predictor.Predict(rowIn, prediction);
            if (!ok || !prediction.valid || prediction.axis < 0 || prediction.axis > 2 ||
                !std::isfinite(prediction.offset)) {
                ++report.rejectedPredictions;
                continue;
            }

            const SpatialSplit split{
                prediction.axis,
                std::clamp(prediction.offset,
                           DynamicPartitionController::Config::kMinOffset,
                           DynamicPartitionController::Config::kMaxOffset)
            };
            const QuantizedPose q = Quantize(pose);
            const std::uint64_t key = HashQuantized(q);
            if (!Insert(q, key, split)) {
                ++report.collisions;
                continue;
            }

            const float radius = RadiusOf(pose);
            if (report.stored == 0) {
                minRadius_ = radius;
                maxRadius_ = radius;
            } else {
                minRadius_ = std::min(minRadius_, radius);
                maxRadius_ = std::max(maxRadius_, radius);
            }
            ++report.stored;
        }
    } catch (...) {
        ResetStore();
        PopulateReport refused;
        refused.refusal = "refused: predictor or encoder threw during Populate";
        return refused;
    }

    if (report.stored == 0) {
        ResetStore();
        report.refusal = "refused: no pose produced a valid split";
        return report;
    }

    fingerprint_ = modelFingerprint;
    bound_ = true;
    telemetry_.populated = report.stored;
    report.accepted = true;
    return report;
}

// ---------------------------------------------------------------------------
// PredictionCacheAdapter
// ---------------------------------------------------------------------------

PredictionCacheAdapter::PredictionCacheAdapter(PredictionCache* cache, std::uint64_t modelFingerprint) noexcept
    : cache_(cache), fingerprint_(modelFingerprint) {}

LookupStatus PredictionCacheAdapter::Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept {
    telemetry_.lookups++;
    if (!Bound()) {
        telemetry_.notApplicable++;
        return LookupStatus::NotApplicable;
    }
    float confidence = 0.0f;
    if (cache_->Lookup(pose, outSplit, confidence)) {
        telemetry_.hits++;
        return LookupStatus::Hit;
    }
    telemetry_.misses++;
    return LookupStatus::Miss;
}

PopulateReport PredictionCacheAdapter::Populate(SplitPredictor& /*predictor*/,
                                                std::uint64_t /*modelFingerprint*/,
                                                std::span<const Camera3D> /*poseSet*/,
                                                std::size_t /*featureWidth*/,
                                                const PoseFeatureEncoder& /*encode*/) {
    PopulateReport report;
    report.refusal = "refused: PredictionCache is filled from live predictions, not by Populate";
    return report;
}

void PredictionCacheAdapter::Clear() noexcept {
    telemetry_ = InferenceCacheTelemetry{};
}

} // namespace nosp::neural
