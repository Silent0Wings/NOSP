#pragma once

// Tiered response cascade, DECISION LOGIC ONLY (backlog entry
// onion-operational-inference-layer, sub-task tiered-refit-engine; plan section 3.3).
//
//   rho_hat >= holdThreshold (0.97)           -> Tier 0: hold the plane
//   refitFloor (0.85) <= rho_hat < 0.97       -> Tier 1: cheap 1D refit (if enabled)
//   rho_hat < 0.85, NaN, or Tier 1 disabled   -> Tier 2: full inference
//
// NOT implemented here: the Tier 1 golden-section SAH refit itself. The repo has no
// reusable 1D cost function (OptimalSliceEvaluator exposes whole-candidate scoring
// only), so the refit must be added together with such a function. This header
// supplies the decision and the 60 % recovery gate that switches Tier 1 off.

#include <cmath>
#include <cstdint>

namespace nosp::spatial {

enum class RefitTier : std::uint8_t {
    Hold = 0,      ///< Tier 0
    LocalRefit,    ///< Tier 1
    FullInference, ///< Tier 2
};

struct TierThresholds {
    float holdThreshold = 0.97f;
    float refitFloor = 0.85f;
};

/// Pure decision from the estimated retention rho_hat.
[[nodiscard]] constexpr RefitTier DecideTier(float rhoHat, bool tier1Enabled,
                                             const TierThresholds& th = {}) noexcept {
    if (!(rhoHat == rhoHat)) return RefitTier::FullInference; // NaN: be conservative
    if (rhoHat >= th.holdThreshold) return RefitTier::Hold;
    if (rhoHat >= th.refitFloor && tier1Enabled) return RefitTier::LocalRefit;
    return RefitTier::FullInference;
}

/// Tracks Tier 1 outcomes on borderline cases and disables the tier when the
/// recovery rate (refit reaches rho >= hold threshold) falls below `minRecovery`
/// after at least `minAttempts` attempts. Once disabled it stays disabled until Reset().
class Tier1RecoveryGate {
public:
    double minRecovery = 0.60;
    std::uint32_t minAttempts = 32;

    void Record(bool recovered) noexcept {
        ++attempts_;
        if (recovered) ++recoveries_;
        if (attempts_ >= minAttempts && RecoveryRate() < minRecovery) disabled_ = true;
    }
    [[nodiscard]] bool enabled() const noexcept { return !disabled_; }
    [[nodiscard]] std::uint32_t attempts() const noexcept { return attempts_; }
    [[nodiscard]] double RecoveryRate() const noexcept {
        return attempts_ ? static_cast<double>(recoveries_) / static_cast<double>(attempts_) : 1.0;
    }
    void Reset() noexcept { attempts_ = recoveries_ = 0; disabled_ = false; }

private:
    std::uint32_t attempts_ = 0;
    std::uint32_t recoveries_ = 0;
    bool disabled_ = false;
};

} // namespace nosp::spatial
