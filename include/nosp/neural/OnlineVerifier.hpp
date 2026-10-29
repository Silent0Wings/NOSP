#pragma once

// Online self-healing logic for the Onion operational layer (backlog
// onion-operational-inference-layer, sub-task online-self-healing; plan 3.4/3.5).
// Pure logic: no I/O, no threads, no ground-truth probe (the caller measures rho).
//
//  - OnlineSampler: deterministic 1-2 % "which held frame to verify" decision from a
//    seeded counter hash (splitmix64), not rand(); same seed => same frames.
//  - DriftCheck: rho below the bound (default 0.95) => violation.
//  - ContractNearest(): multiplies the radius code of the anchor nearest to the held
//    pose, in the direction bin of (pose - anchor), by gamma (default 0.8) in the
//    in-memory map. Codes only ever DECREASE (never expand). The quantizer rounds
//    DOWN, so the decoded radius is <= gamma * old (equal up to one code step).
//  - SwitchCostGain/ShouldReinfer: the C_switch regularizer of plan 3.4 as pure functions.

#include "nosp/neural/AnisotropicRadiusMap.hpp"

#include <cmath>
#include <cstdint>
#include <limits>

namespace nosp::neural {

[[nodiscard]] constexpr std::uint64_t SplitMix64(std::uint64_t x) noexcept {
    x += 0x9e3779b97f4a7c15ull;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ull;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}

class OnlineSampler {
public:
    explicit OnlineSampler(std::uint64_t seed = 0x5eed5eedull, double rate = 0.015) noexcept
        : seed_(seed) { SetRate(rate); }

    /// Rate is clamped to [0, 1]; the useful range is 0.01-0.02.
    void SetRate(double rate) noexcept {
        if (!(rate > 0.0)) { threshold_ = 0; return; }
        if (rate >= 1.0) { threshold_ = std::numeric_limits<std::uint64_t>::max(); return; }
        threshold_ = static_cast<std::uint64_t>(rate * 18446744073709551616.0);
    }
    /// True when the held frame `counter_` should be verified; advances the counter.
    [[nodiscard]] bool Next() noexcept { return SplitMix64(seed_ ^ SplitMix64(counter_++)) < threshold_; }
    [[nodiscard]] std::uint64_t counter() const noexcept { return counter_; }
    void Reset() noexcept { counter_ = 0; }

private:
    std::uint64_t seed_;
    std::uint64_t threshold_ = 0;
    std::uint64_t counter_ = 0;
};

/// Measured retention below the bound => the stored radius over-promised.
[[nodiscard]] constexpr bool DriftViolated(float rhoMeasured, float bound = 0.95f) noexcept {
    return !(rhoMeasured >= bound); // NaN counts as a violation
}

struct ContractionResult {
    bool contracted = false;
    std::size_t anchor = 0;
    int bin = 0;
    std::uint8_t oldCode = 0;
    std::uint8_t newCode = 0;
};

/// Contract the (anchor, bin) cell nearest to pose `x`. No-op on an empty map.
inline ContractionResult ContractNearest(AnisotropicRadiusMap& map, const Vec3f& x, float gamma = 0.8f) noexcept {
    ContractionResult r;
    auto& anchors = map.mutableAnchors();
    if (anchors.empty()) return r;
    float best = std::numeric_limits<float>::max();
    for (std::size_t i = 0; i < anchors.size(); ++i) {
        const float dx = x[0] - anchors[i].pos[0], dy = x[1] - anchors[i].pos[1], dz = x[2] - anchors[i].pos[2];
        const float d2 = dx * dx + dy * dy + dz * dz;
        if (d2 < best) { best = d2; r.anchor = i; }
    }
    AnisoAnchor& a = anchors[r.anchor];
    const Vec3f d{x[0] - a.pos[0], x[1] - a.pos[1], x[2] - a.pos[2]};
    r.bin = best > 1e-12f ? OctBin(d) : 0;
    std::uint8_t& q = a.q[static_cast<std::size_t>(r.bin)];
    r.oldCode = q;
    if (q == 0) { r.newCode = 0; return r; }
    // gamma >= 1 (or NaN) is a no-op: re-encoding Decode(q) can round down a code
    // step, so it must not go through the quantizer at all.
    if (!(gamma < 1.0f)) { r.newCode = q; return r; }
    if (gamma < 0.0f) gamma = 0.0f;
    std::uint8_t nq = map.quantizer.Encode(gamma * map.quantizer.Decode(q));
    if (gamma < 1.0f && nq >= q) nq = static_cast<std::uint8_t>(q - 1); // guarantee progress
    if (nq > q) nq = q;                                                  // never expand
    q = nq;
    r.newCode = nq;
    r.contracted = nq != r.oldCode;
    return r;
}

struct SwitchCostParams {
    float cSah = 1.0f;       ///< SAH cost of the held plane.
    float cOpt = 0.5f;       ///< SAH cost of the optimal plane.
    float horizonFrames = 60.0f; ///< Dwell horizon H.
    float nRays = 1.0f;
    float cInfer = 0.0f;
    float cSwitch = 0.0f;    ///< BVH rebuild + cache invalidation cost.
};

/// Gain = (rho_new - rho_held) * (C_SAH - C_opt) * H * N_rays   (plan 3.4).
[[nodiscard]] constexpr float SwitchGain(float rhoNew, float rhoHeld, const SwitchCostParams& p) noexcept {
    return (rhoNew - rhoHeld) * (p.cSah - p.cOpt) * p.horizonFrames * p.nRays;
}
/// Re-infer only when the expected gain exceeds C_infer + C_switch.
[[nodiscard]] constexpr bool ShouldReinfer(float rhoNew, float rhoHeld, const SwitchCostParams& p) noexcept {
    return SwitchGain(rhoNew, rhoHeld, p) > p.cInfer + p.cSwitch;
}

} // namespace nosp::neural
