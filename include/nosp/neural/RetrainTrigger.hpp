#pragma once
// online-retraining-trigger, plan Stage 2 Item 1 (`drift-metric`): the drift
// statistic and its hysteresis. Pure arithmetic over fixed-size windows -- no
// allocation, no threads -- so the worker that re-scores sampled live views by
// brute force can feed it directly, and the tests can drive it synthetically.
//
//   window drift = sum(predCost) / sum(optCost) - 1     (pooled over W samples)
//   baseline     = drift of the first complete window after (re)deployment
//   trigger      = `consecutive` windows in a row with drift > baseline + threshold,
//                  then `cooldownWindows` windows during which nothing triggers.

#include <cmath>
#include <cstddef>
#include <cstdint>

namespace nosp::neural {

struct DriftConfig {
    std::size_t window = 64;          ///< samples per window
    double threshold = 0.05;          ///< drift above baseline that counts as regressed
    std::uint32_t consecutive = 2;    ///< regressed windows in a row needed to trigger
    std::uint32_t cooldownWindows = 4;///< windows ignored after a trigger
};

enum class DriftEvent : std::uint8_t {
    None,           ///< sample absorbed, no window closed
    WindowOk,       ///< a window closed within the band
    WindowRegressed,///< a window closed above baseline + threshold (not yet a trigger)
    Triggered       ///< `consecutive` regressed windows: launch a retrain
};

class DriftMonitor {
public:
    explicit DriftMonitor(DriftConfig cfg = {}) noexcept : cfg_(cfg) {
        if (cfg_.window == 0) cfg_.window = 1;
        if (cfg_.consecutive == 0) cfg_.consecutive = 1;
    }

    /// Feed one re-scored view. Non-finite or non-positive optimum costs are
    /// skipped (counted in Skipped()), never folded into the pooled ratio.
    DriftEvent AddSample(double predCost, double optCost) noexcept {
        if (!std::isfinite(predCost) || !std::isfinite(optCost) || !(optCost > 0.0)) {
            ++skipped_;
            return DriftEvent::None;
        }
        sumPred_ += predCost;
        sumOpt_ += optCost;
        if (++inWindow_ < cfg_.window) return DriftEvent::None;

        const double drift = sumPred_ / sumOpt_ - 1.0;
        sumPred_ = sumOpt_ = 0.0;
        inWindow_ = 0;
        lastDrift_ = drift;
        ++windows_;
        if (!hasBaseline_) {
            baseline_ = drift;
            hasBaseline_ = true;
            return DriftEvent::WindowOk;
        }
        if (cooldownLeft_ > 0) {
            --cooldownLeft_;
            regressedRun_ = 0;
            return DriftEvent::WindowOk;
        }
        if (drift > baseline_ + cfg_.threshold) {
            if (++regressedRun_ >= cfg_.consecutive) {
                regressedRun_ = 0;
                cooldownLeft_ = cfg_.cooldownWindows;
                ++triggers_;
                return DriftEvent::Triggered;
            }
            return DriftEvent::WindowRegressed;
        }
        regressedRun_ = 0;
        return DriftEvent::WindowOk;
    }

    /// A new model was deployed: the next complete window becomes the baseline.
    void Rebaseline() noexcept {
        hasBaseline_ = false;
        regressedRun_ = 0;
        sumPred_ = sumOpt_ = 0.0;
        inWindow_ = 0;
    }

    [[nodiscard]] bool HasBaseline() const noexcept { return hasBaseline_; }
    [[nodiscard]] double Baseline() const noexcept { return baseline_; }
    [[nodiscard]] double LastDrift() const noexcept { return lastDrift_; }
    [[nodiscard]] std::uint64_t Windows() const noexcept { return windows_; }
    [[nodiscard]] std::uint64_t Triggers() const noexcept { return triggers_; }
    [[nodiscard]] std::uint64_t Skipped() const noexcept { return skipped_; }

private:
    DriftConfig cfg_;
    double sumPred_ = 0.0;
    double sumOpt_ = 0.0;
    std::size_t inWindow_ = 0;
    bool hasBaseline_ = false;
    double baseline_ = 0.0;
    double lastDrift_ = 0.0;
    std::uint32_t regressedRun_ = 0;
    std::uint32_t cooldownLeft_ = 0;
    std::uint64_t windows_ = 0;
    std::uint64_t triggers_ = 0;
    std::uint64_t skipped_ = 0;
};

} // namespace nosp::neural
