#include "nosp/neural/PredictionCache.hpp"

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

/// Largest |position / cell| that std::llround converts without overflow
/// (llround is undefined outside the int64 range).
constexpr float kMaxCellIndex = 9.0e18f;

[[nodiscard]] inline bool AllFinite(const Vector3& v) noexcept {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

} // namespace

PredictionCache::PredictionCache(QuantizationConfig config)
    : config_(config) {
    Clear();
}

void PredictionCache::Clear() noexcept {
    telemetry_ = CacheTelemetry{};
    InvalidateEntries();
    hasLastCamera_ = false;
}

void PredictionCache::InvalidateEntries() noexcept {
    for (auto& entry : entries_) {
        entry = Entry{};
    }
}

void PredictionCache::SetConfig(const QuantizationConfig& config) noexcept {
    config_ = config;
    InvalidateEntries();
}

float PredictionCache::CellStep() const noexcept {
    float step = config_.positionVoxelSize * config_.sceneRadius;
    // Written as a negated comparison so a NaN step falls back too.
    if (!(step > 1e-5f)) step = 0.05f;
    return step;
}

bool PredictionCache::Cacheable(const Camera3D& camera) const noexcept {
    if (!AllFinite(camera.position) || !AllFinite(camera.target)) return false;

    // Same float arithmetic as Quantize(), so the range guard and the cell
    // index agree on every input.
    const float step = CellStep();
    const float qx = camera.position.x / step;
    const float qy = camera.position.y / step;
    const float qz = camera.position.z / step;
    if (!(std::fabs(qx) < kMaxCellIndex) || !(std::fabs(qy) < kMaxCellIndex) ||
        !(std::fabs(qz) < kMaxCellIndex)) {
        return false;
    }

    const float dx = camera.target.x - camera.position.x;
    const float dy = camera.target.y - camera.position.y;
    const float dz = camera.target.z - camera.position.z;
    return std::isfinite(std::sqrt(dx * dx + dy * dy + dz * dz));
}

std::uint64_t PredictionCache::ComputeHashKey(const Camera3D& camera) const noexcept {
    if (!Cacheable(camera)) return 0;
    return HashQuantized(Quantize(camera));
}

std::uint64_t PredictionCache::HashQuantized(const QuantizedPose& q) noexcept {
    std::uint64_t h = SplitMix64(static_cast<std::uint64_t>(q.qx));
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qy)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qz)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qyaw)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    h ^= SplitMix64(static_cast<std::uint64_t>(q.qpitch)) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
    return h;
}

PredictionCache::QuantizedPose PredictionCache::Quantize(const Camera3D& camera) const noexcept {
    // Callers guard with Cacheable(): llround is only defined inside int64 range.
    const float step = CellStep();

    auto qx = static_cast<std::int64_t>(std::llround(camera.position.x / step));
    auto qy = static_cast<std::int64_t>(std::llround(camera.position.y / step));
    auto qz = static_cast<std::int64_t>(std::llround(camera.position.z / step));

    float dx = camera.target.x - camera.position.x;
    float dy = camera.target.y - camera.position.y;
    float dz = camera.target.z - camera.position.z;
    float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (len > 1e-6f) {
        dx /= len;
        dy /= len;
        dz /= len;
    } else {
        dx = 0.0f; dy = 0.0f; dz = -1.0f;
    }

    float angStep = (config_.angularStepDeg > 0.1f) ? config_.angularStepDeg : 2.5f;
    float yawDeg = std::atan2(dz, dx) * 57.2957795f;
    float pitchDeg = std::asin(std::clamp(dy, -1.0f, 1.0f)) * 57.2957795f;

    auto qyaw = static_cast<std::int64_t>(std::llround(yawDeg / angStep));
    auto qpitch = static_cast<std::int64_t>(std::llround(pitchDeg / angStep));

    return QuantizedPose{ qx, qy, qz, qyaw, qpitch };
}

bool PredictionCache::Lookup(const Camera3D& camera,
                             SpatialSplit& outSplit,
                             float& outConfidence) noexcept {
    telemetry_.lookups++;
    if (!Cacheable(camera)) {
        telemetry_.misses++;
        return false;
    }
    const QuantizedPose pose = Quantize(camera);
    const std::uint64_t key = HashQuantized(pose);

    constexpr std::size_t kMaxProbes = 4;
    std::size_t baseIdx = key % kCapacity;

    for (std::size_t p = 0; p < kMaxProbes; ++p) {
        std::size_t idx = (baseIdx + p) % kCapacity;
        const auto& entry = entries_[idx];
        // Exact-key compare: the 64-bit key is only a fast reject; a hit needs
        // the stored quantized pose to equal the query's, so two distinct
        // poses that share a slot (or a key) can never answer each other.
        if (entry.valid && entry.key == key && entry.pose == pose) {
            telemetry_.hits++;
            outSplit = entry.split;
            outConfidence = entry.confidence;
            return true;
        }
        if (!entry.valid) {
            break;
        }
    }

    telemetry_.misses++;
    return false;
}

void PredictionCache::Insert(const Camera3D& camera,
                             const SpatialSplit& split,
                             float confidence) noexcept {
    if (!Cacheable(camera)) return;
    telemetry_.insertions++;
    const QuantizedPose pose = Quantize(camera);
    const std::uint64_t key = HashQuantized(pose);

    constexpr std::size_t kMaxProbes = 4;
    std::size_t baseIdx = key % kCapacity;
    std::size_t targetIdx = baseIdx; // full probe window: evict the base slot

    for (std::size_t p = 0; p < kMaxProbes; ++p) {
        std::size_t idx = (baseIdx + p) % kCapacity;
        if (!entries_[idx].valid || (entries_[idx].key == key && entries_[idx].pose == pose)) {
            targetIdx = idx;
            break;
        }
    }

    entries_[targetIdx] = Entry{
        .key = key,
        .pose = pose,
        .split = split,
        .confidence = confidence,
        .valid = true
    };
}

bool PredictionCache::IsCameraDirty(const Camera3D& camera,
                                    float posDeltaThreshold,
                                    float angleDeltaDegThreshold) const noexcept {
    if (!hasLastCamera_) return true;
    // A non-finite or out-of-range pose cannot be compared, so it is dirty.
    if (!Cacheable(camera)) return true;

    float dx = camera.position.x - lastCamera_.position.x;
    float dy = camera.position.y - lastCamera_.position.y;
    float dz = camera.position.z - lastCamera_.position.z;
    float dist = std::sqrt(dx * dx + dy * dy + dz * dz);

    float thresholdDist = posDeltaThreshold * config_.sceneRadius;
    // Negated: a NaN distance (non-finite last camera) must read as dirty.
    if (!(dist <= thresholdDist)) return true;

    // Forward angle delta
    float f1x = camera.target.x - camera.position.x;
    float f1y = camera.target.y - camera.position.y;
    float f1z = camera.target.z - camera.position.z;
    float l1 = std::sqrt(f1x * f1x + f1y * f1y + f1z * f1z);
    if (l1 > 1e-6f) { f1x /= l1; f1y /= l1; f1z /= l1; }

    float f2x = lastCamera_.target.x - lastCamera_.position.x;
    float f2y = lastCamera_.target.y - lastCamera_.position.y;
    float f2z = lastCamera_.target.z - lastCamera_.position.z;
    float l2 = std::sqrt(f2x * f2x + f2y * f2y + f2z * f2z);
    if (l2 > 1e-6f) { f2x /= l2; f2y /= l2; f2z /= l2; }

    float dot = f1x * f2x + f1y * f2y + f1z * f2z;
    dot = std::clamp(dot, -1.0f, 1.0f);
    float angleDeg = std::acos(dot) * 57.2957795f;

    // Negated for the same reason: a NaN angle is dirty, not "unchanged".
    return !(angleDeg <= angleDeltaDegThreshold);
}

void PredictionCache::UpdateLastCamera(const Camera3D& camera) noexcept {
    lastCamera_ = camera;
    hasLastCamera_ = true;
}

} // namespace nosp::neural
