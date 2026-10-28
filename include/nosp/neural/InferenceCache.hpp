#pragma once

/**
 * @file InferenceCache.hpp
 * @brief Seam in front of SplitPredictor: a pose-keyed lookup that the
 *        controller can consult before it runs live inference.
 *
 * Three implementations:
 *  - NoOpInferenceCache: always misses. Reproduces today's behaviour (every
 *    refit calls the predictor) bit-for-bit.
 *  - PopulatedInferenceCache: fixed-size, pose-keyed store filled offline by
 *    Populate(predictor, poseSet). Reports out-of-band for poses outside the
 *    populated radius band.
 *  - PredictionCacheAdapter: wraps an existing PredictionCache (borrowed) so
 *    the controller can hold one InferenceCache pointer. Hit/miss follows the
 *    wrapped cache exactly.
 *
 * Unbound caches (no model fingerprint, or no successful Populate) refuse
 * lookups and report LookupStatus::NotApplicable: no answer exists, so no
 * answer is counted as a hit, a miss or a pass.
 *
 * Lookup performs no heap allocation. Populate is offline and may allocate
 * (std::function), but it never runs from the per-frame path.
 */

#include "nosp/Core.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp" // BoundingSphere, kFourierFeatureDim
#include "nosp/neural/PredictionCache.hpp"   // QuantizationConfig, PredictionCache

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>

namespace nosp::neural {

class SplitPredictor; // DynamicPartitionController.hpp (full type needed only in the .cpp)

/// Outcome of one Lookup. The controller treats Hit as "use the stored split";
/// every other value means "no stored split was used".
enum class LookupStatus : std::uint8_t {
    Hit,           ///< A stored split was returned in outSplit.
    Miss,          ///< Cache is bound and the pose is inside the band, but no stored answer exists (or, for NoOp, always).
    OutOfBand,     ///< Cache is bound and the pose lies outside the populated radius band.
    NotApplicable, ///< Cache is unbound (no model fingerprint / no successful Populate, or no wrapped cache). Nothing was looked up.
};

/// Telemetry for one InferenceCache. Invariant:
/// lookups == hits + misses + outOfBand + notApplicable.
struct InferenceCacheTelemetry {
    std::uint64_t lookups = 0;
    std::uint64_t hits = 0;
    std::uint64_t misses = 0;
    std::uint64_t outOfBand = 0;
    std::uint64_t notApplicable = 0;
    std::uint64_t populated = 0; ///< Poses stored by the last accepted Populate (0 when unbound)
};

/// Result of Populate. accepted == false means nothing was stored and the
/// cache stays (or becomes) unbound; `refusal` names the static reason.
struct PopulateReport {
    bool accepted = false;
    const char* refusal = "";        ///< Static reason when !accepted; "" otherwise
    std::size_t stored = 0;          ///< Predictions written, overwrites of an already-filled quantised cell included (Size() is the distinct-cell count)
    std::size_t rejectedPredictions = 0; ///< Predictor false / !valid / axis outside [0,2] / non-finite offset / encoder false
    std::size_t collisions = 0;      ///< Probe chain full; the pose was skipped
};

/// Fills one feature row for a pose. Returns false to skip the pose.
/// The span has exactly the featureWidth passed to Populate.
using PoseFeatureEncoder = std::function<bool(const Camera3D& pose, std::span<float> outFeatures)>;

/// Abstract lookup seam. Not noexcept on Populate (it calls the predictor,
/// which may throw); Lookup is noexcept and allocation-free.
class InferenceCache {
public:
    /// Widest feature row this seam accepts (PoseTensorEncoder Fourier mode).
    static constexpr std::size_t kMaxFeatureWidth = PoseTensorEncoder::kFourierFeatureDim;

    virtual ~InferenceCache() = default;

    /// Look up the split for \p pose. On Hit, outSplit is populated.
    [[nodiscard]] virtual LookupStatus Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept = 0;

    /// Offline fill. The previous contents are discarded as soon as the argument
    /// pre-checks pass (a refusal before that leaves them intact; a refusal after
    /// that leaves the cache unbound).
    /// \p modelFingerprint must be non-zero; \p featureWidth in [1, kMaxFeatureWidth].
    /// The predictor must be Ready(). Each pose is encoded with \p encode and
    /// predicted once; invalid predictions are rejected, offsets are clamped to
    /// [DynamicPartitionController::Config::kMinOffset, kMaxOffset].
    virtual PopulateReport Populate(SplitPredictor& predictor,
                                    std::uint64_t modelFingerprint,
                                    std::span<const Camera3D> poseSet,
                                    std::size_t featureWidth,
                                    const PoseFeatureEncoder& encode) = 0;

    /// Drop stored answers and bind state. Telemetry is reset too.
    virtual void Clear() noexcept = 0;

    /// True when Lookup can return Hit / Miss / OutOfBand (not NotApplicable).
    [[nodiscard]] virtual bool Bound() const noexcept = 0;

    /// Stable diagnostic name.
    [[nodiscard]] virtual const char* Name() const noexcept = 0;

    [[nodiscard]] const InferenceCacheTelemetry& GetTelemetry() const noexcept { return telemetry_; }

protected:
    InferenceCacheTelemetry telemetry_{};
};

/// Always-miss cache. Stores nothing; Populate is refused.
class NoOpInferenceCache final : public InferenceCache {
public:
    [[nodiscard]] LookupStatus Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept override;
    PopulateReport Populate(SplitPredictor& predictor,
                            std::uint64_t modelFingerprint,
                            std::span<const Camera3D> poseSet,
                            std::size_t featureWidth,
                            const PoseFeatureEncoder& encode) override;
    void Clear() noexcept override;
    [[nodiscard]] bool Bound() const noexcept override { return false; }
    [[nodiscard]] const char* Name() const noexcept override { return "noop"; }
};

/// Fixed-size, pose-keyed store filled by Populate.
///
/// Keys: the same quantisation as PredictionCache (position cell + yaw/pitch
/// bins). A hit also requires the stored quantised tuple to match, so a hash
/// collision is a miss, never a wrong split.
///
/// Out-of-band: the populated radius band is [minRadius, maxRadius], the range
/// of distances from bounds.center over the stored poses. A lookup outside that
/// band (with a small tolerance) returns OutOfBand and is counted.
class PopulatedInferenceCache final : public InferenceCache {
public:
    static constexpr std::size_t kCapacity = 512;

    explicit PopulatedInferenceCache(QuantizationConfig quant = {}, BoundingSphere bounds = {}) noexcept;

    [[nodiscard]] LookupStatus Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept override;
    PopulateReport Populate(SplitPredictor& predictor,
                            std::uint64_t modelFingerprint,
                            std::span<const Camera3D> poseSet,
                            std::size_t featureWidth,
                            const PoseFeatureEncoder& encode) override;
    void Clear() noexcept override;
    [[nodiscard]] bool Bound() const noexcept override { return bound_; }
    [[nodiscard]] const char* Name() const noexcept override { return "populated"; }

    [[nodiscard]] std::uint64_t ModelFingerprint() const noexcept { return fingerprint_; }
    [[nodiscard]] std::size_t Size() const noexcept { return size_; }
    [[nodiscard]] float MinRadius() const noexcept { return minRadius_; }
    [[nodiscard]] float MaxRadius() const noexcept { return maxRadius_; }

private:
    struct QuantizedPose {
        std::int64_t qx = 0, qy = 0, qz = 0, qyaw = 0, qpitch = 0;
        bool operator==(const QuantizedPose&) const noexcept = default;
    };
    struct Entry {
        std::uint64_t key = 0;
        QuantizedPose pose{};
        SpatialSplit split{};
        bool valid = false;
    };

    [[nodiscard]] QuantizedPose Quantize(const Camera3D& pose) const noexcept;
    [[nodiscard]] static std::uint64_t HashQuantized(const QuantizedPose& q) noexcept;
    [[nodiscard]] float RadiusOf(const Camera3D& pose) const noexcept;
    bool Insert(const QuantizedPose& pose, std::uint64_t key, const SpatialSplit& split) noexcept;
    void ResetStore() noexcept;

    QuantizationConfig quant_;
    BoundingSphere bounds_;
    std::array<Entry, kCapacity> entries_{};
    std::size_t size_ = 0;
    std::uint64_t fingerprint_ = 0;
    bool bound_ = false;
    float minRadius_ = 0.0f;
    float maxRadius_ = 0.0f;
};

/// Wraps an existing PredictionCache (borrowed; the adapter does not own it).
/// Hit / miss is exactly the wrapped cache's Lookup result. The adapter has no
/// band, so it never reports OutOfBand. Populate is refused: PredictionCache is
/// filled by the controller from live predictions.
class PredictionCacheAdapter final : public InferenceCache {
public:
    /// \p modelFingerprint must be non-zero and \p cache non-null, or the
    /// adapter is unbound and reports NotApplicable.
    PredictionCacheAdapter(PredictionCache* cache, std::uint64_t modelFingerprint) noexcept;

    [[nodiscard]] LookupStatus Lookup(const Camera3D& pose, SpatialSplit& outSplit) noexcept override;
    PopulateReport Populate(SplitPredictor& predictor,
                            std::uint64_t modelFingerprint,
                            std::span<const Camera3D> poseSet,
                            std::size_t featureWidth,
                            const PoseFeatureEncoder& encode) override;
    /// Resets the adapter's telemetry only; the wrapped PredictionCache is not touched.
    void Clear() noexcept override;
    [[nodiscard]] bool Bound() const noexcept override { return cache_ != nullptr && fingerprint_ != 0; }
    [[nodiscard]] const char* Name() const noexcept override { return "prediction-cache"; }

private:
    PredictionCache* cache_ = nullptr;
    std::uint64_t fingerprint_ = 0;
};

} // namespace nosp::neural
