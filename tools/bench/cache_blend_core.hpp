#pragma once

// Nearest-cell versus blended pose-cache lookup (backlog
// `cache-interpolation-and-hysteresis`, plan section 4, modes A and B). Measurement
// code for nosp_cache_blend_compare and its test; the engine's caches are not changed.
//
// Cells use PredictionCache's quantisation (position voxel, yaw and pitch bins), with
// the plan's yaw-seam wrap added, because a cell lattice that breaks at +-180 degrees
// would charge the seam to whichever mode it hurts more.
//
// A: the answer of the cell containing the pose.
// B: multilinear over the 2^5 lattice corners around the pose. Missing corners are
//    skipped and the weights renormalised; no occupied corner is a miss. If the
//    occupied corners disagree on axis there is no meaningful mean, so the answer is
//    mode A's. Lookups allocate nothing, as the plan requires.

#include "nosp/Core.hpp"
#include "nosp/neural/PredictionCache.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <unordered_map>

namespace nosp::bench {

struct CellKey {
    std::array<std::int64_t, 5> q{};
    bool operator==(const CellKey&) const noexcept = default;
};

struct CellKeyHash {
    std::size_t operator()(const CellKey& k) const noexcept {
        std::uint64_t h = 0xcbf29ce484222325ull;
        for (const std::int64_t v : k.q) {
            h ^= static_cast<std::uint64_t>(v);
            h *= 0x100000001b3ull;
        }
        return static_cast<std::size_t>(h);
    }
};

struct CachedAnswer {
    int axis = -1;
    float offset = 0.5f;
};

/// How a blended lookup produced its answer.
enum class BlendOutcome : std::uint8_t { Miss, Blended, AxisDisagreeNearest };

class BlendCacheTable {
public:
    explicit BlendCacheTable(neural::QuantizationConfig quant) : quant_(quant) {
        const float pos = quant_.positionVoxelSize * quant_.sceneRadius;
        posStep_ = pos > 1e-5f ? pos : 0.05f;
        angStep_ = quant_.angularStepDeg > 0.1f ? quant_.angularStepDeg : 2.5f;
        yawBins_ = std::max<std::int64_t>(1, std::llround(360.0f / angStep_));
    }

    /// Stores the answer in the cell containing \p pose; later poses overwrite.
    void Insert(const Camera3D& pose, CachedAnswer answer) { cells_[KeyOf(pose)] = answer; }

    [[nodiscard]] std::size_t Size() const noexcept { return cells_.size(); }

    /// Mode A. False on a miss.
    [[nodiscard]] bool Nearest(const Camera3D& pose, CachedAnswer& out) const noexcept {
        const auto it = cells_.find(KeyOf(pose));
        if (it == cells_.end()) return false;
        out = it->second;
        return true;
    }

    /// Mode B.
    [[nodiscard]] BlendOutcome Blend(const Camera3D& pose, CachedAnswer& out) const noexcept {
        const std::array<float, 5> c = Coords(pose);
        std::array<std::int64_t, 5> low{};
        std::array<float, 5> frac{};
        for (std::size_t d = 0; d < 5u; ++d) {
            const float fl = std::floor(c[d]);
            low[d] = static_cast<std::int64_t>(fl);
            frac[d] = c[d] - fl;
        }

        double weightSum = 0.0;
        double offsetSum = 0.0;
        int axis = -1;
        bool disagree = false;
        for (std::uint32_t corner = 0; corner < 32u; ++corner) {
            double weight = 1.0;
            CellKey key;
            for (std::size_t d = 0; d < 5u; ++d) {
                const bool up = ((corner >> d) & 1u) != 0u;
                weight *= static_cast<double>(up ? frac[d] : 1.0f - frac[d]);
                key.q[d] = low[d] + (up ? 1 : 0);
            }
            if (weight <= 0.0) continue;
            key.q[3] = WrapYaw(key.q[3]);
            const auto it = cells_.find(key);
            if (it == cells_.end()) continue;
            if (axis < 0) axis = it->second.axis;
            else if (axis != it->second.axis) disagree = true;
            weightSum += weight;
            offsetSum += weight * static_cast<double>(it->second.offset);
        }
        if (axis < 0) return BlendOutcome::Miss;
        if (disagree) {
            if (Nearest(pose, out)) return BlendOutcome::AxisDisagreeNearest;
            return BlendOutcome::Miss; // the plan's fallback has no answer: the pose's own cell is empty
        }
        out.axis = axis;
        out.offset = static_cast<float>(offsetSum / weightSum);
        return BlendOutcome::Blended;
    }

private:
    [[nodiscard]] std::array<float, 5> Coords(const Camera3D& pose) const noexcept {
        float dx = pose.target.x - pose.position.x;
        float dy = pose.target.y - pose.position.y;
        float dz = pose.target.z - pose.position.z;
        const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (len > 1e-6f) {
            dx /= len;
            dy /= len;
            dz /= len;
        } else {
            dx = 0.0f;
            dy = 0.0f;
            dz = -1.0f;
        }
        const float yawDeg = std::atan2(dz, dx) * 57.2957795f;
        const float pitchDeg = std::asin(std::clamp(dy, -1.0f, 1.0f)) * 57.2957795f;
        return { pose.position.x / posStep_, pose.position.y / posStep_, pose.position.z / posStep_,
                 yawDeg / angStep_, pitchDeg / angStep_ };
    }

    [[nodiscard]] std::int64_t WrapYaw(std::int64_t q) const noexcept {
        const std::int64_t m = q % yawBins_;
        return m < 0 ? m + yawBins_ : m;
    }

    [[nodiscard]] CellKey KeyOf(const Camera3D& pose) const noexcept {
        const std::array<float, 5> c = Coords(pose);
        CellKey key;
        for (std::size_t d = 0; d < 5u; ++d) key.q[d] = std::llround(c[d]);
        key.q[3] = WrapYaw(key.q[3]);
        return key;
    }

    neural::QuantizationConfig quant_;
    float posStep_ = 0.05f;
    float angStep_ = 2.5f;
    std::int64_t yawBins_ = 144;
    std::unordered_map<CellKey, CachedAnswer, CellKeyHash> cells_;
};

} // namespace nosp::bench
