#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 2: 35-dim scene descriptor -> 24-dim gate features.
//
// Kept : global 0..6 and the active per-face slots 7..23 of the idea 34 descriptor v1.
// Dropped : reserved 24..28 (always 0) and the face one-hot 29..34 (it would make clusters follow face identity).
#include "nosp/dsb/DirectionalBuildParams.hpp"

#include <array>
#include <cstdint>
#include <span>

namespace nosp::kbg {

inline constexpr std::uint32_t kGateFeatureDims = 24;
using GateFeatures = std::array<double, kGateFeatureDims>;

/// Copies descriptor[0..23] into a GateFeatures. No allocation.
[[nodiscard]] GateFeatures ExtractFeatures(std::span<const float, dsb::kDescriptorV1Dims> descriptor) noexcept;

struct FeatureScaler {
    GateFeatures mean{};
    GateFeatures invStd{};   // 0 for a zero-variance dimension, which removes it from every distance
    /// f[i] = (f[i] - mean[i]) * invStd[i]. No allocation.
    void Apply(GateFeatures& f) const noexcept;
};

/// Population mean / std over `rows` (unscaled). A dimension with std < 1e-9 gets invStd = 0. Empty input: all zeros.
[[nodiscard]] FeatureScaler FitScaler(std::span<const GateFeatures> rows) noexcept;

} // namespace nosp::kbg
