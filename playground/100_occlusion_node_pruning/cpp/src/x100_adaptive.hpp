// x100_adaptive.hpp - idea 100's opt-in adaptive stop (owner decision 61 item 6). Header only, no GL, no window.
//
// The draw keeps N draws per timer query and the maximum of timed rounds (--repeats). With --adaptive the views are
// timed in passes: the first pass gives every view --adaptive-min-rounds timed rounds, each later pass adds
// --adaptive-step more, up to --repeats. After each pass (never before the minimum) the mesh stops early when its A/A
// control (full_b / full) has a bootstrap CI half-width at most --adaptive-aa-half-width AND one of
//   (b) clear:  the worst-of-the-numerator-arms ratio over the denominator arm has a CI entirely below 1 - margin or
//               entirely above 1 + margin;
//   (c) futile: that CI lies entirely inside [1 - margin, 1 + margin] and its half-width is at most
//               --adaptive-futile-half-width (owner request 2026-11-16: the idea is a no-op on this mesh; more rounds
//               only shrink the per-view median noise, not the spread between directions the bootstrap resamples, so
//               they will not move the CI out of the band). 0 switches the futility stop off.
// (b) and (c) cannot both hold. The statistic is the score stage's (idea 93's pooled_core on one mesh): per-view median
// ns per draw summed into the shared direction ids, ratio of sums, percentile CI (numpy's linear rule) over the
// resamples the flow wrote with the score stage's own draws (idea 56's split_bootstrap_draws, 10000, seed 20261109).
// Mirrored in Python by scripts/adaptive_core.py, which the tests drive on synthetic rounds.
//
// Pass costs (owner request 2026-11-16, the timed draw was 45 % of all run time):
//   residency  a view's meshes are uploaded once, on its first visit, into the view's own buffers, and kept for every
//              later pass, while the running total of resident bytes (kept triangles x kBytesPerKeptTriangle) stays
//              within the budget: min(--adaptive-resident-mb, free video memory at the start - kVidmemReserveMb) when
//              the driver reports free memory (GL_NVX_gpu_memory_info), else --adaptive-resident-mb. Views are taken
//              greedily in view order; a view that does not fit keeps the old policy (fresh uploads on every pass,
//              freed after the visit: only the current view's buffers live).
//   warm-up    a later pass skips the --warmup rounds of a view unless the view's buffers were uploaded again (not
//              resident) or more than --adaptive-rewarm-gap-ms passed since the last round finished on the GPU (a
//              stall: the flow's thermal guard pauses only between meshes, so inside one tool run a thermal pause or a
//              suspended process shows up as such a gap). The first pass always warms up every view.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <string>
#include <vector>

namespace nosp::x100 {

inline constexpr double kDefaultFutileHalfWidth = 0.003;   ///< --adaptive-futile-half-width when not given
inline constexpr std::uint32_t kDefaultRewarmGapMs = 1000; ///< --adaptive-rewarm-gap-ms when not given
inline constexpr std::uint32_t kDefaultResidentMb = 6144;  ///< --adaptive-resident-mb when not given (config vram_limit_gb)
inline constexpr std::uint32_t kVidmemReserveMb = 1024;    ///< free video memory left to the driver and the other path
inline constexpr std::uint64_t kBytesPerKeptTriangle = 84; ///< 3 vertices x (position 12 + normal 12 + colour 4) bytes

/// The cumulative timed-round targets of the passes: min(minRounds, maxRounds), then + step each pass, the last one
/// exactly maxRounds. step 0 is read as 1. Empty only when maxRounds is 0.
inline std::vector<std::uint32_t> AdaptiveSchedule(std::uint32_t minRounds, std::uint32_t step, std::uint32_t maxRounds) {
    std::vector<std::uint32_t> out;
    if (maxRounds == 0) return out;
    if (step == 0) step = 1;
    std::uint32_t t = std::max<std::uint32_t>(1, std::min(minRounds, maxRounds));
    out.push_back(t);
    while (t < maxRounds) {
        t = (maxRounds - t > step) ? t + step : maxRounds;
        out.push_back(t);
    }
    return out;
}

/// numpy.percentile(values, q) with the default linear rule; q in [0, 100]. NaN for no value.
inline double PercentileLinear(std::vector<double> values, double q) {
    if (values.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(values.begin(), values.end());
    const double h = (q / 100.0) * static_cast<double>(values.size() - 1);
    const auto lo = static_cast<std::size_t>(std::floor(h));
    const std::size_t hi = std::min(lo + 1, values.size() - 1);
    return values[lo] + (h - static_cast<double>(lo)) * (values[hi] - values[lo]);
}

/// Resamples of whole directions: resamples x directions positions into the direction ids, row-major.
struct BootDraws {
    std::uint32_t resamples = 0;
    std::uint32_t directions = 0;
    std::vector<std::int32_t> pos;
};

struct RatioCi {
    bool finite = false;
    double point = std::numeric_limits<double>::quiet_NaN();
    double lower = std::numeric_limits<double>::quiet_NaN();
    double upper = std::numeric_limits<double>::quiet_NaN();
    double halfWidth = std::numeric_limits<double>::quiet_NaN();
};

/// Per-direction sums of per-view values: dirPos[v] is view v's position in the direction ids.
inline std::vector<double> DirectionSums(const std::vector<double>& perView, const std::vector<std::int32_t>& dirPos,
                                         std::uint32_t directions) {
    std::vector<double> s(directions, 0.0);
    for (std::size_t v = 0; v < perView.size() && v < dirPos.size(); ++v) s[static_cast<std::size_t>(dirPos[v])] += perView[v];
    return s;
}

/// The worst (largest) ratio sum(num_k) / sum(den) over the numerator arms, and its percentile CI over the resamples.
/// Not finite when a value is not finite, a denominator sum is not positive, or there is no numerator arm.
inline RatioCi WorstRatioCi(const std::vector<std::vector<double>>& numPerView, const std::vector<double>& denPerView,
                            const std::vector<std::int32_t>& dirPos, const BootDraws& draws, double level) {
    RatioCi out;
    const std::uint32_t d = draws.directions;
    if (numPerView.empty() || d == 0 || draws.resamples == 0) return out;
    const auto finiteAll = [](const std::vector<double>& v) {
        return std::all_of(v.begin(), v.end(), [](double x) { return std::isfinite(x); });
    };
    if (!finiteAll(denPerView)) return out;
    for (const auto& n : numPerView) {
        if (n.size() != denPerView.size() || !finiteAll(n)) return out;
    }
    const std::vector<double> den = DirectionSums(denPerView, dirPos, d);
    std::vector<std::vector<double>> num;
    for (const auto& n : numPerView) num.push_back(DirectionSums(n, dirPos, d));
    double denTotal = 0.0;
    for (const double x : den) denTotal += x;
    if (!(denTotal > 0.0)) return out;
    double worst = -std::numeric_limits<double>::infinity();
    for (const auto& n : num) {
        double t = 0.0;
        for (const double x : n) t += x;
        worst = std::max(worst, t / denTotal);
    }
    std::vector<double> res(draws.resamples);
    for (std::uint32_t b = 0; b < draws.resamples; ++b) {
        const std::int32_t* row = draws.pos.data() + static_cast<std::size_t>(b) * d;
        double ds = 0.0;
        for (std::uint32_t j = 0; j < d; ++j) ds += den[static_cast<std::size_t>(row[j])];
        double w = -std::numeric_limits<double>::infinity();
        for (const auto& n : num) {
            double ns = 0.0;
            for (std::uint32_t j = 0; j < d; ++j) ns += n[static_cast<std::size_t>(row[j])];
            w = std::max(w, ns / ds);
        }
        res[b] = w;
    }
    const double tail = 100.0 * (1.0 - level) / 2.0;
    out.point = worst;
    out.lower = PercentileLinear(res, tail);
    out.upper = PercentileLinear(res, 100.0 - tail);
    out.halfWidth = 0.5 * (out.upper - out.lower);
    out.finite = std::isfinite(out.point) && std::isfinite(out.lower) && std::isfinite(out.upper);
    return out;
}

struct AdaptiveDecision {
    bool stop = false;
    bool aaOk = false;
    bool ratioClear = false;
    bool futile = false;   ///< the ratio CI inside [1 - margin, 1 + margin] with a half-width at most the futile limit
    RatioCi aa;
    RatioCi ratio;
    /// "clear", "futile", or "none" (no stop).
    [[nodiscard]] const char* Reason() const noexcept { return !stop ? "none" : ratioClear ? "clear" : "futile"; }
};

/// The stopping rule after a pass with `rounds` timed rounds per view. Never stops below minRounds; never stops with a
/// wide A/A. futileHalfWidthMax <= 0 switches the futility stop off.
inline AdaptiveDecision AdaptiveDecide(const std::vector<double>& full, const std::vector<double>& fullB,
                                       const std::vector<std::vector<double>>& num, const std::vector<double>& den,
                                       const std::vector<std::int32_t>& dirPos, const BootDraws& draws, double level,
                                       double aaHalfWidthMax, double margin, std::uint32_t rounds,
                                       std::uint32_t minRounds, double futileHalfWidthMax = kDefaultFutileHalfWidth) {
    AdaptiveDecision out;
    out.aa = WorstRatioCi({ fullB }, full, dirPos, draws, level);
    out.ratio = WorstRatioCi(num, den, dirPos, draws, level);
    out.aaOk = out.aa.finite && out.aa.halfWidth <= aaHalfWidthMax;
    out.ratioClear = out.ratio.finite && (out.ratio.upper < 1.0 - margin || out.ratio.lower > 1.0 + margin);
    out.futile = futileHalfWidthMax > 0.0 && out.ratio.finite && out.ratio.lower >= 1.0 - margin &&
                 out.ratio.upper <= 1.0 + margin && out.ratio.halfWidth <= futileHalfWidthMax;
    out.stop = rounds >= minRounds && out.aaOk && (out.ratioClear || out.futile);
    return out;
}

/// The warm-up rule of one visit: always on a view's first visit and whenever its buffers were uploaded again (not
/// resident); on a later visit of a resident view only when more than gapLimitMs passed since the last GPU round.
inline bool NeedsWarmup(bool firstVisit, bool resident, double gapMs, double gapLimitMs) noexcept {
    return firstVisit || !resident || !(gapMs <= gapLimitMs);
}

/// The residency budget in bytes: min(flagMb, freeMb - kVidmemReserveMb) when freeMb is known (> 0), else flagMb.
inline std::uint64_t ResidentBudgetBytes(std::uint32_t flagMb, std::int64_t freeMb) noexcept {
    std::uint64_t mb = flagMb;
    if (freeMb > 0) {
        const std::int64_t avail = freeMb - static_cast<std::int64_t>(kVidmemReserveMb);
        mb = std::min<std::uint64_t>(mb, avail > 0 ? static_cast<std::uint64_t>(avail) : 0);
    }
    return mb * 1024ull * 1024ull;
}

/// Greedy residency in view order: true when the view's bytes fit in what the budget has left (and then counts them).
inline bool TakeResident(std::uint64_t viewBytes, std::uint64_t budgetBytes, std::uint64_t& usedBytes) noexcept {
    if (viewBytes > budgetBytes || usedBytes > budgetBytes - viewBytes) return false;
    usedBytes += viewBytes;
    return true;
}

/// --adaptive-boot FILE: little-endian int32 resamples, int32 directions, then resamples x directions int32 positions
/// in [0, directions). False with a message on any other content.
inline bool ReadBootDraws(const std::string& path, BootDraws& out, std::string& err) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        err = "cannot open the bootstrap draws " + path;
        return false;
    }
    std::int32_t head[2] = { 0, 0 };
    f.read(reinterpret_cast<char*>(head), sizeof head);
    if (!f || head[0] <= 0 || head[1] <= 0) {
        err = path + ": the header is not two positive int32 counts";
        return false;
    }
    out.resamples = static_cast<std::uint32_t>(head[0]);
    out.directions = static_cast<std::uint32_t>(head[1]);
    const std::size_t n = static_cast<std::size_t>(out.resamples) * out.directions;
    out.pos.assign(n, 0);
    f.read(reinterpret_cast<char*>(out.pos.data()), static_cast<std::streamsize>(n * sizeof(std::int32_t)));
    if (!f) {
        err = path + ": fewer draws than resamples x directions";
        return false;
    }
    char extra = 0;
    if (f.read(&extra, 1)) {
        err = path + ": bytes after the draws";
        return false;
    }
    for (const std::int32_t p : out.pos) {
        if (p < 0 || static_cast<std::uint32_t>(p) >= out.directions) {
            err = path + ": a draw outside [0, directions)";
            return false;
        }
    }
    return true;
}

/// --adaptive-dirs FILE: one direction position per line, one line per --view-rows row, each in [0, directions).
inline bool ReadDirPositions(const std::string& path, std::size_t views, std::uint32_t directions,
                             std::vector<std::int32_t>& out, std::string& err) {
    std::ifstream f(path);
    if (!f) {
        err = "cannot open the direction positions " + path;
        return false;
    }
    out.clear();
    std::string line;
    while (std::getline(f, line)) {
        const std::size_t b = line.find_first_not_of(" \t\r");
        if (b == std::string::npos) continue;
        char* end = nullptr;
        const long v = std::strtol(line.c_str() + b, &end, 10);
        if (end == line.c_str() + b || v < 0 || static_cast<unsigned long>(v) >= directions) {
            err = path + ": a line is not a direction position in [0, " + std::to_string(directions) + ")";
            return false;
        }
        out.push_back(static_cast<std::int32_t>(v));
    }
    if (out.size() != views) {
        err = path + ": " + std::to_string(out.size()) + " positions for " + std::to_string(views) + " views";
        return false;
    }
    std::vector<bool> seen(directions, false);
    for (const std::int32_t p : out) seen[static_cast<std::size_t>(p)] = true;
    if (std::find(seen.begin(), seen.end(), false) != seen.end()) {
        err = path + ": a direction id has no view on this mesh";
        return false;
    }
    return true;
}

} // namespace nosp::x100
