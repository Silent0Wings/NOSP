// k-means Bucket Gate (idea 35), Stage 1 Item 2: 35-dim descriptor -> 24-dim gate features, and the scaler.
#include "nosp/kbg/GateFeatures.hpp"

#include <cmath>
#include <cstddef>

namespace nosp::kbg {
namespace {

// Below this std the dimension is treated as constant and removed from every distance.
constexpr double kMinStd = 1e-9;

} // namespace

GateFeatures ExtractFeatures(std::span<const float, dsb::kDescriptorV1Dims> descriptor) noexcept {
    GateFeatures f{};
    for (std::size_t i = 0; i < kGateFeatureDims; ++i) f[i] = static_cast<double>(descriptor[i]);
    return f;
}

void FeatureScaler::Apply(GateFeatures& f) const noexcept {
    for (std::size_t i = 0; i < kGateFeatureDims; ++i) f[i] = (f[i] - mean[i]) * invStd[i];
}

FeatureScaler FitScaler(std::span<const GateFeatures> rows) noexcept {
    FeatureScaler s{};
    if (rows.empty()) return s;

    const double n = static_cast<double>(rows.size());
    for (const GateFeatures& r : rows) {
        for (std::size_t d = 0; d < kGateFeatureDims; ++d) s.mean[d] += r[d];
    }
    for (std::size_t d = 0; d < kGateFeatureDims; ++d) s.mean[d] /= n;

    GateFeatures var{};
    for (const GateFeatures& r : rows) {
        for (std::size_t d = 0; d < kGateFeatureDims; ++d) {
            const double t = r[d] - s.mean[d];
            var[d] += t * t;
        }
    }
    for (std::size_t d = 0; d < kGateFeatureDims; ++d) {
        const double sd = std::sqrt(var[d] / n);
        s.invStd[d] = sd < kMinStd ? 0.0 : 1.0 / sd;
    }
    return s;
}

} // namespace nosp::kbg
