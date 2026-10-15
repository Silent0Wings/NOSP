#pragma once
/**
 * @file PerfHarness.hpp
 * @brief Shared helpers for wall-clock budget tests (perf-budget-tests-serial).
 *
 * Wall-clock budgets never run in the default correctness suite. Each test
 * executable that owns a budget accepts `--perf`; CTest registers it a second
 * time as `<name>_perf` with `LABELS perf` and `RUN_SERIAL TRUE`. In perf mode
 * the executable runs only its timed sections, each timed as the best (minimum)
 * of K runs, and asserts the budget. In default mode the same sections may run
 * once and PRINT their figure, never assert it.
 *
 * Budgets are set by one formula, declared before measuring (see
 * .ignore/implementation/plan_perf_budget_tests_serial.md):
 *   time limit       = 3 x max over 20 serial --perf runs of the best-of-5 value,
 *                      rounded UP to 2 significant figures;
 *   throughput floor = 1/3 x min over 20 serial --perf runs of the best-of-5 rate,
 *                      rounded DOWN to 2 significant figures.
 */

#include <algorithm>
#include <chrono>
#include <cstring>
#include <limits>

namespace nosp::test {

/// True when `--perf` is among the arguments.
inline bool HasPerfFlag(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--perf") == 0) return true;
    }
    return false;
}

/// Number of timed runs per budget in perf mode.
inline constexpr int kPerfRuns = 5;

/// Minimum wall time in milliseconds of `body` over `runs` executions.
template <class Body>
double BestOfMs(int runs, Body&& body) {
    double best = std::numeric_limits<double>::infinity();
    for (int r = 0; r < runs; ++r) {
        const auto t0 = std::chrono::steady_clock::now();
        body();
        const auto t1 = std::chrono::steady_clock::now();
        best = std::min(best, std::chrono::duration<double, std::milli>(t1 - t0).count());
    }
    return best;
}

} // namespace nosp::test
