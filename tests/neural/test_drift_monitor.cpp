// online-retraining-trigger, plan Stage 3 Item 2: DriftMonitor on synthetic
// costs. A stable stream never triggers; a step regression triggers exactly once
// after `consecutive` windows, then the cooldown holds; a single spike window
// does not trigger; Rebaseline() after recovery re-arms against the new level;
// bad samples are skipped, not pooled.

#include "nosp/neural/RetrainTrigger.hpp"

#include <cmath>
#include <cstdio>
#include <limits>
#include <random>

using nosp::neural::DriftConfig;
using nosp::neural::DriftEvent;
using nosp::neural::DriftMonitor;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

/// Feed `windows` windows whose predicted cost is opt * (1 + ratio + noise).
int Feed(DriftMonitor& m, std::mt19937& rng, int windows, std::size_t w, double ratio, int* triggers = nullptr) {
    std::uniform_real_distribution<double> opt(80.0, 120.0);
    std::uniform_real_distribution<double> noise(-0.01, 0.01);
    int regressed = 0;
    for (int i = 0; i < windows * static_cast<int>(w); ++i) {
        const double o = opt(rng);
        const DriftEvent e = m.AddSample(o * (1.0 + ratio + noise(rng)), o);
        if (e == DriftEvent::WindowRegressed) ++regressed;
        if (e == DriftEvent::Triggered && triggers) ++*triggers;
    }
    return regressed;
}

} // namespace

int main() {
    std::mt19937 rng(20261016u);
    DriftConfig cfg;
    cfg.window = 64;
    cfg.threshold = 0.05;
    cfg.consecutive = 2;
    cfg.cooldownWindows = 4;

    // Stable deployment: 2 % above optimum forever -> baseline ~0.02, no trigger.
    DriftMonitor stable(cfg);
    int trig = 0;
    Feed(stable, rng, 50, cfg.window, 0.02, &trig);
    CHECK(stable.HasBaseline());
    CHECK(std::fabs(stable.Baseline() - 0.02) < 0.005);
    CHECK(trig == 0 && stable.Triggers() == 0);
    std::printf("stable: 50 windows at +2 %%, baseline %.4f, 0 triggers (PASS)\n", stable.Baseline());

    // Step regression +2 % -> +15 %: exactly one trigger, on the 2nd regressed window.
    DriftMonitor step(cfg);
    Feed(step, rng, 5, cfg.window, 0.02);
    int stepTrig = 0;
    int firstTriggerWindow = -1;
    for (int wdx = 0; wdx < 4; ++wdx) {
        int t = 0;
        Feed(step, rng, 1, cfg.window, 0.15, &t);
        if (t > 0 && firstTriggerWindow < 0) firstTriggerWindow = wdx;
        stepTrig += t;
    }
    CHECK(stepTrig == 1);
    CHECK(firstTriggerWindow == 1); // consecutive = 2: windows 0 (regressed) and 1 (trigger)
    // Still regressed during the cooldown (windows 2..3 above, plus 2 more): no new trigger.
    Feed(step, rng, 2, cfg.window, 0.15, &stepTrig);
    CHECK(stepTrig == 1);
    // Cooldown over, still regressed: it may trigger again (the retrain did not help).
    Feed(step, rng, 2, cfg.window, 0.15, &stepTrig);
    CHECK(stepTrig == 2);
    std::printf("step: +2 %% -> +15 %% triggers once on regressed window #2, cooldown holds 4 windows, "
                "re-triggers after it while still regressed (PASS)\n");

    // Single spike window: regressed once, never triggers.
    DriftMonitor spike(cfg);
    Feed(spike, rng, 5, cfg.window, 0.02);
    int spikeTrig = 0;
    const int spikeRegressed = Feed(spike, rng, 1, cfg.window, 0.30, &spikeTrig);
    Feed(spike, rng, 10, cfg.window, 0.02, &spikeTrig);
    CHECK(spikeRegressed == 1);
    CHECK(spikeTrig == 0);
    std::printf("spike: one +30 %% window is regressed but never triggers (PASS)\n");

    // Recovery: after a retrain the model is at +1 %; Rebaseline re-arms there.
    DriftMonitor rec(cfg);
    Feed(rec, rng, 3, cfg.window, 0.15);
    rec.Rebaseline();
    CHECK(!rec.HasBaseline());
    int recTrig = 0;
    Feed(rec, rng, 20, cfg.window, 0.01, &recTrig);
    CHECK(recTrig == 0);
    CHECK(std::fabs(rec.Baseline() - 0.01) < 0.005);
    std::printf("rebaseline: new baseline %.4f after recovery, 0 triggers (PASS)\n", rec.Baseline());

    // Bad samples are skipped and do not close windows.
    DriftMonitor bad(cfg);
    CHECK(bad.AddSample(1.0, 0.0) == DriftEvent::None);
    CHECK(bad.AddSample(std::numeric_limits<double>::quiet_NaN(), 1.0) == DriftEvent::None);
    CHECK(bad.AddSample(1.0, std::numeric_limits<double>::infinity()) == DriftEvent::None);
    CHECK(bad.Skipped() == 3 && bad.Windows() == 0);
    std::printf("bad-samples: 3 skipped, 0 windows (PASS)\n");

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
