#pragma once

// Window-free helpers for NOSPNeuralIndexDemo's frame-time diagnostics
// (frame-plateau-diagnosis `diagnostic-flags`, cross-gpu-transfer-benchmark
// `low-percentile-stats`). Pure functions only: no raylib, no GL, no window, so
// tests/render/test_frame_diagnostics.cpp compiles the exact code the demo runs.
//
//   * flag value parsers + the cross-flag validator (bad value -> the demo exits 3)
//   * frame-time histogram (0.5 ms bins) and the 16.7 / 33.3 ms cluster counts
//   * low-percentile statistics: 1 % / 0.1 % low and the coefficient of variation

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace nosp::spatial::demo {

// --- Flag values -------------------------------------------------------------

/// Largest --gpu-load N accepted (extra full-screen quads per frame).
constexpr std::uint32_t kMaxGpuLoad = 1000;

/// "0" or "1" only (glfwSwapInterval values the demo supports).
inline bool ParseSwapInterval(std::string_view text, int& out) {
    if (text == "0") { out = 0; return true; }
    if (text == "1") { out = 1; return true; }
    return false;
}

/// "on" / "off" only.
inline bool ParseOnOffValue(std::string_view text, bool& out) {
    if (text == "on") { out = true; return true; }
    if (text == "off") { out = false; return true; }
    return false;
}

/// Whole-string decimal 0..kMaxGpuLoad; "", "-1", "+1", "3x", overflow rejected.
inline bool ParseGpuLoad(std::string_view text, std::uint32_t& out) {
    if (text.empty()) return false;
    std::uint64_t v = 0;
    const char* first = text.data();
    const char* last = first + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, v);
    if (ec != std::errc() || ptr != last || v > kMaxGpuLoad) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

/// Everything the five diagnostic flags select. A default-constructed value
/// means "no flag passed": the demo must then behave exactly as before.
struct FrameDiagnosticsOptions {
    int swapInterval = -1;         ///< -1 = not passed; 0 or 1 = requested glfwSwapInterval
    bool fullscreen = false;       ///< --fullscreen on
    bool phaseFinish = false;      ///< --phase-finish on
    std::string histogramPath;     ///< --frame-histogram PATH (empty = off)
    std::uint32_t gpuLoad = 0;     ///< --gpu-load N

    bool AnyActive() const {
        return swapInterval >= 0 || fullscreen || phaseFinish || !histogramPath.empty() ||
               gpuLoad > 0;
    }
};

/// Cross-flag rules. Returns nullptr when valid, else the message for exit 3.
/// --phase-finish and --frame-histogram read the bench samples, so they need
/// --bench-frames; --phase-finish adds its own glFinish calls and would
/// contaminate (and be contaminated by) --bench-gpu, so the two are exclusive
/// (one variable per run).
inline const char* ValidateDiagnostics(const FrameDiagnosticsOptions& o, bool benchMode,
                                       bool benchGpuActive) {
    if (o.phaseFinish && !benchMode) return "--phase-finish only applies with --bench-frames";
    if (!o.histogramPath.empty() && !benchMode) {
        return "--frame-histogram only applies with --bench-frames";
    }
    if (o.phaseFinish && benchGpuActive) {
        return "--phase-finish cannot be combined with --bench-gpu timer or finish";
    }
    return nullptr;
}

// --- Frame-time histogram ----------------------------------------------------

constexpr double kVsync60Ms = 1000.0 / 60.0; ///< 16.667 ms
constexpr double kVsync30Ms = 1000.0 / 30.0; ///< 33.333 ms
constexpr double kClusterTolMs = 1.0;        ///< "near" = within +-1 ms
constexpr double kHistogramBinMs = 0.5;
constexpr double kHistogramMaxMs = 100.0;    ///< frames >= this land in the overflow bin

struct FrameHistogram {
    double binMs = kHistogramBinMs;
    double maxMs = kHistogramMaxMs;
    /// counts[i] covers [i*binMs, (i+1)*binMs); the LAST entry is the overflow
    /// bin [maxMs, inf). Non-finite samples are ignored; negatives go to bin 0.
    std::vector<std::uint64_t> counts;
    std::uint64_t total = 0;
};

inline FrameHistogram BuildFrameHistogram(std::span<const double> ms,
                                          double binMs = kHistogramBinMs,
                                          double maxMs = kHistogramMaxMs) {
    FrameHistogram h;
    h.binMs = binMs;
    h.maxMs = maxMs;
    // At least one regular bin, so `regular - 1` below cannot wrap when maxMs < binMs.
    const std::size_t regular = std::max<std::size_t>(1, static_cast<std::size_t>(std::llround(maxMs / binMs)));
    h.counts.assign(regular + 1, 0);
    for (const double v : ms) {
        if (!std::isfinite(v)) continue;
        std::size_t idx = 0;
        if (v >= maxMs) idx = regular;
        else if (v > 0.0) idx = std::min(static_cast<std::size_t>(v / binMs), regular - 1);
        ++h.counts[idx];
        ++h.total;
    }
    return h;
}

/// Frames within +-tolMs of centerMs (inclusive).
inline std::uint64_t CountNear(std::span<const double> ms, double centerMs,
                               double tolMs = kClusterTolMs) {
    std::uint64_t n = 0;
    for (const double v : ms) {
        if (std::isfinite(v) && std::fabs(v - centerMs) <= tolMs) ++n;
    }
    return n;
}

/// The histogram file: '#' comment lines (counts near 16.7 / 33.3 ms), then
/// `bin_lo_ms,bin_hi_ms,count` for every bin up to the last non-empty one
/// (overflow bin: bin_hi_ms = inf).
inline std::string FormatHistogramCsv(std::span<const double> totalMs,
                                      double binMs = kHistogramBinMs,
                                      double maxMs = kHistogramMaxMs) {
    const FrameHistogram h = BuildFrameHistogram(totalMs, binMs, maxMs);
    const std::uint64_t n167 = CountNear(totalMs, kVsync60Ms);
    const std::uint64_t n333 = CountNear(totalMs, kVsync30Ms);
    const double denom = h.total > 0 ? static_cast<double>(h.total) : 1.0;
    char line[160];
    std::string out;
    std::snprintf(line, sizeof(line), "# frames,%llu\n", static_cast<unsigned long long>(h.total));
    out += line;
    std::snprintf(line, sizeof(line), "# near_16.7ms(+-%.1f),%llu,%.4f\n", kClusterTolMs,
                  static_cast<unsigned long long>(n167), static_cast<double>(n167) / denom);
    out += line;
    std::snprintf(line, sizeof(line), "# near_33.3ms(+-%.1f),%llu,%.4f\n", kClusterTolMs,
                  static_cast<unsigned long long>(n333), static_cast<double>(n333) / denom);
    out += line;
    out += "bin_lo_ms,bin_hi_ms,count\n";
    std::size_t last = 0;
    for (std::size_t i = 0; i < h.counts.size(); ++i) {
        if (h.counts[i] != 0) last = i;
    }
    for (std::size_t i = 0; i <= last; ++i) {
        const bool overflow = (i + 1 == h.counts.size());
        if (overflow) {
            std::snprintf(line, sizeof(line), "%.3f,inf,%llu\n", maxMs,
                          static_cast<unsigned long long>(h.counts[i]));
        } else {
            std::snprintf(line, sizeof(line), "%.3f,%.3f,%llu\n", static_cast<double>(i) * binMs,
                          static_cast<double>(i + 1) * binMs,
                          static_cast<unsigned long long>(h.counts[i]));
        }
        out += line;
    }
    return out;
}

/// Per-frame companion file: frame, Total Frame ms, summed CPU-phase ms, gap.
/// A constant gap ~ 16.7 - CPU sum points at pacing, not work
/// (plan_frame_plateau_diagnosis.md section 7).
inline std::string FormatFramesCsv(std::span<const double> totalMs,
                                   std::span<const double> cpuSumMs) {
    std::string out = "frame,total_ms,cpu_phase_sum_ms,gap_ms\n";
    char line[128];
    for (std::size_t i = 0; i < totalMs.size(); ++i) {
        const double cpu = i < cpuSumMs.size() ? cpuSumMs[i] : 0.0;
        std::snprintf(line, sizeof(line), "%zu,%.4f,%.4f,%.4f\n", i, totalMs[i], cpu,
                      totalMs[i] - cpu);
        out += line;
    }
    return out;
}

inline bool WriteTextFile(const std::string& path, const std::string& text) {
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) return false;
    f.write(text.data(), static_cast<std::streamsize>(text.size()));
    return static_cast<bool>(f);
}

// --- Low-percentile statistics ----------------------------------------------

/// Frame-time statistics for one series. "N % low" (cross-gpu plan, section 7):
/// the MEAN of the worst k = ceil(N/100 * n) frame times (largest ms), k computed
/// in integers so it is exact. The 0.1 % low is only defined for n >= 1000.
/// `fps` fields are 1000 / (mean ms of those frames). SD is the sample SD
/// (n - 1); CV = SD / mean.
struct LowStats {
    std::size_t n = 0;
    double mean = 0.0;
    double sd = 0.0;
    double cv = 0.0;
    std::size_t k1 = 0;       ///< frames in the 1 % set
    double low1Ms = 0.0;      ///< mean of the worst k1 frame times
    double low1Fps = 0.0;
    bool low01Valid = false;  ///< n >= 1000
    std::size_t k01 = 0;
    double low01Ms = 0.0;
    double low01Fps = 0.0;
};

inline LowStats ComputeLowStats(std::span<const double> ms) {
    LowStats s;
    s.n = ms.size();
    if (s.n == 0) return s;
    std::vector<double> v(ms.begin(), ms.end());
    std::sort(v.begin(), v.end(), [](double a, double b) { return a > b; }); // worst first
    double sum = 0.0;
    for (const double x : v) sum += x;
    s.mean = sum / static_cast<double>(s.n);
    if (s.n >= 2) {
        double ss = 0.0;
        for (const double x : v) ss += (x - s.mean) * (x - s.mean);
        s.sd = std::sqrt(ss / static_cast<double>(s.n - 1));
    }
    s.cv = s.mean > 0.0 ? s.sd / s.mean : 0.0;
    const auto meanWorst = [&](std::size_t k) {
        double a = 0.0;
        for (std::size_t i = 0; i < k; ++i) a += v[i];
        return a / static_cast<double>(k);
    };
    s.k1 = (s.n + 99) / 100; // ceil(n / 100)
    s.low1Ms = meanWorst(s.k1);
    s.low1Fps = s.low1Ms > 0.0 ? 1000.0 / s.low1Ms : 0.0;
    if (s.n >= 1000) {
        s.low01Valid = true;
        s.k01 = (s.n + 999) / 1000; // ceil(n / 1000)
        s.low01Ms = meanWorst(s.k01);
        s.low01Fps = s.low01Ms > 0.0 ? 1000.0 / s.low01Ms : 0.0;
    }
    return s;
}

} // namespace nosp::spatial::demo
