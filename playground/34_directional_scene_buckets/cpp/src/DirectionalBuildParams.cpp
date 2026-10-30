#include "nosp/dsb/DirectionalBuildParams.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::dsb {

namespace {
constexpr std::uint32_t kAlphaCount = 5;
constexpr std::uint32_t kLeafCount = 3;
constexpr std::uint32_t kRootBlocks = 1 + 3 * kRootTSteps;   // block 0 = Sah
constexpr float kTLo = 0.1f;
constexpr float kTSpan = 0.8f;

[[nodiscard]] std::uint32_t TStep(float t) noexcept {
    const float s = (t - kTLo) / kTSpan * float(kRootTSteps - 1);
    if (!(s > 0.0f)) return 0;                       // also NaN
    if (s >= float(kRootTSteps - 1)) return kRootTSteps - 1;   // clamp BEFORE lround: huge / inf t must not hit its domain error
    return std::min<std::uint32_t>(kRootTSteps - 1, std::uint32_t(std::lround(s)));
}
[[nodiscard]] float TValue(std::uint32_t s) noexcept {
    return kTLo + kTSpan * float(s) / float(kRootTSteps - 1);
}
} // namespace

spatial::SplitPlane RootPlane(const DirectionalBuildParams& p, const BoundingBox& sceneBounds) noexcept {
    if (p.rootMode == RootMode::Sah) return spatial::SplitPlane{};
    const int axis = int(p.rootMode) - 1;
    return spatial::SplitPlane::AxisAligned(axis, sceneBounds, p.rootT);
}

std::uint32_t CandidateIndex(const DirectionalBuildParams& p) noexcept {
    std::uint32_t block = 0;
    if (p.rootMode != RootMode::Sah) {
        block = 1 + (std::uint32_t(p.rootMode) - 1) * kRootTSteps + TStep(p.rootT);
    }
    const std::uint32_t a = std::min<std::uint32_t>(p.alphaIdx, kAlphaCount - 1);
    const std::uint32_t l = std::min<std::uint32_t>(p.leafIdx, kLeafCount - 1);
    return (block * kAlphaCount + a) * kLeafCount + l;
}

DirectionalBuildParams FromCandidateIndex(std::uint32_t id) noexcept {
    if (id >= kCandidateSpace) return DirectionalBuildParams{};   // out of range -> baseline
    DirectionalBuildParams p;
    p.leafIdx = std::uint8_t(id % kLeafCount);
    id /= kLeafCount;
    p.alphaIdx = std::uint8_t(id % kAlphaCount);
    const std::uint32_t block = id / kAlphaCount;
    if (block == 0) {
        p.rootMode = RootMode::Sah;
        p.rootT = 0.5f;
    } else {
        p.rootMode = RootMode(1 + (block - 1) / kRootTSteps);
        p.rootT = TValue((block - 1) % kRootTSteps);
    }
    (void)kRootBlocks;
    return p;
}

} // namespace nosp::dsb
