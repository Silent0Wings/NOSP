// x100_adaptive.hpp - idea 100's opt-in adaptive stop (owner decision 61 item 6). Header only, no GL, no window.
//
// The draw keeps N draws per timer query and the maximum of timed rounds (--repeats). With --adaptive the views are
// timed in passes: the first pass gives every view --adaptive-min-rounds timed rounds, each later pass adds
// --adaptive-step more, up to --repeats. After each pass (never before the minimum) the mesh stops early when BOTH
//   (a) its A/A control (full_b / full) has a bootstrap CI half-width at most --adaptive-aa-half-width, and
//   (b) the worst-of-the-numerator-arms ratio over the denominator arm has a CI entirely below 1 - margin or entirely
//       above 1 + margin.
// The statistic is the score stage's (idea 93's pooled_core on one mesh): per-view median ns per draw summed into
// the shared direction ids, ratio of sums, percentile CI (numpy's linear rule) over the resamples the flow wrote with
// the score stage's own draws (idea 56's split_bootstrap_draws, 10000, seed 20261109). Mirrored in Python by
// scripts/adaptive_core.py, which the tests drive on synthetic rounds.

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
    RatioCi aa;
    RatioCi ratio;
};

/// The stopping rule after a pass with `rounds` timed rounds per view. Never stops below minRounds.
inline AdaptiveDecision AdaptiveDecide(const std::vector<double>& full, const std::vector<double>& fullB,
                                       const std::vector<std::vector<double>>& num, const std::vector<double>& den,
                                       const std::vector<std::int32_t>& dirPos, const BootDraws& draws, double level,
                                       double aaHalfWidthMax, double margin, std::uint32_t rounds,
                                       std::uint32_t minRounds) {
    AdaptiveDecision out;
    out.aa = WorstRatioCi({ fullB }, full, dirPos, draws, level);
    out.ratio = WorstRatioCi(num, den, dirPos, draws, level);
    out.aaOk = out.aa.finite && out.aa.halfWidth <= aaHalfWidthMax;
    out.ratioClear = out.ratio.finite && (out.ratio.upper < 1.0 - margin || out.ratio.lower > 1.0 + margin);
    out.stop = rounds >= minRounds && out.aaOk && out.ratioClear;
    return out;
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
