// test_frame_diagnostics.cpp -- pure tests for src/spatial/FrameDiagnostics.hpp.
//
// Headless: no window, no raylib, no GL. Covers the HTP rows of
// frame-plateau-diagnosis (N: bad flag values refused) and
// cross-gpu-transfer-benchmark (U: 1 % low == hand-computed value):
//   * flag parsers + cross-flag validation (bad values -> the demo exits 3)
//   * 0.5 ms frame-time histogram bins and the 16.7 / 33.3 ms cluster counts
//   * 1 % / 0.1 % low, SD and CV on synthetic series with hand-computed answers

#include "../../src/spatial/FrameDiagnostics.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using namespace nosp::spatial::demo;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

#define CHECK_NEAR(actual, expected, tolerance)                                         \
    do {                                                                                \
        ++g_checks;                                                                     \
        const double a_ = (actual);                                                     \
        const double e_ = (expected);                                                   \
        if (!(std::fabs(a_ - e_) <= (tolerance))) {                                     \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n", __FILE__, __LINE__, a_, \
                         e_, static_cast<double>(tolerance));                           \
        }                                                                               \
    } while (0)

void TestParsers() {
    int si = -9;
    CHECK(ParseSwapInterval("0", si) && si == 0);
    CHECK(ParseSwapInterval("1", si) && si == 1);
    for (const char* bad : { "", "2", "-1", "01", "1 ", "on", "0.5", "1x" }) {
        CHECK(!ParseSwapInterval(bad, si));
    }
    bool b = false;
    CHECK(ParseOnOffValue("on", b) && b);
    CHECK(ParseOnOffValue("off", b) && !b);
    for (const char* bad : { "", "ON", "1", "true", "onn" }) CHECK(!ParseOnOffValue(bad, b));

    std::uint32_t g = 77;
    CHECK(ParseGpuLoad("0", g) && g == 0);
    CHECK(ParseGpuLoad("4", g) && g == 4);
    CHECK(ParseGpuLoad("1000", g) && g == 1000);
    for (const char* bad : { "", "-1", "+1", "3x", "1001", "99999999999999999999", "1.5", " 2" }) {
        CHECK(!ParseGpuLoad(bad, g));
    }
}

void TestValidation() {
    FrameDiagnosticsOptions none;
    CHECK(!none.AnyActive());
    CHECK(ValidateDiagnostics(none, false, false) == nullptr);
    CHECK(ValidateDiagnostics(none, true, true) == nullptr);

    FrameDiagnosticsOptions o;
    o.swapInterval = 0;
    CHECK(o.AnyActive());
    CHECK(ValidateDiagnostics(o, false, false) == nullptr); // swap-interval works outside bench
    o = {};
    o.gpuLoad = 2;
    CHECK(o.AnyActive() && ValidateDiagnostics(o, false, false) == nullptr);
    o = {};
    o.fullscreen = true;
    CHECK(o.AnyActive() && ValidateDiagnostics(o, false, false) == nullptr);

    o = {};
    o.phaseFinish = true;
    CHECK(ValidateDiagnostics(o, false, false) != nullptr); // needs --bench-frames
    CHECK(ValidateDiagnostics(o, true, false) == nullptr);
    CHECK(ValidateDiagnostics(o, true, true) != nullptr);   // exclusive with --bench-gpu
    o = {};
    o.histogramPath = "out.csv";
    CHECK(ValidateDiagnostics(o, false, false) != nullptr); // needs --bench-frames
    CHECK(ValidateDiagnostics(o, true, false) == nullptr);
    CHECK(ValidateDiagnostics(o, true, true) == nullptr);   // histogram fine with --bench-gpu
}

void TestHistogramBins() {
    const std::vector<double> v = { 0.2, 0.4, 0.5, 0.9, 16.5, 16.9, 33.0, 150.0,
                                    std::numeric_limits<double>::quiet_NaN(), -3.0 };
    const FrameHistogram h = BuildFrameHistogram(v);
    CHECK(h.counts.size() == 201);        // 200 bins of 0.5 ms below 100 ms + overflow
    CHECK(h.total == 9);                  // NaN ignored
    CHECK(h.counts[0] == 3);              // 0.2, 0.4 and the clamped -3.0
    CHECK(h.counts[1] == 2);              // 0.5, 0.9 -> [0.5, 1.0)
    CHECK(h.counts[33] == 2);             // 16.5, 16.9 -> [16.5, 17.0)
    CHECK(h.counts[66] == 1);             // 33.0 -> [33.0, 33.5)
    CHECK(h.counts[200] == 1);            // 150 -> overflow
    std::uint64_t sum = 0;
    for (const auto c : h.counts) sum += c;
    CHECK(sum == h.total);
    // Exactly maxMs is overflow, just below is the last regular bin.
    const std::vector<double> edge = { 99.9999, 100.0 };
    const FrameHistogram he = BuildFrameHistogram(edge);
    CHECK(he.counts[199] == 1 && he.counts[200] == 1);
    // maxMs below one bin: one regular bin + overflow, no index wrap.
    const std::vector<double> tiny = { 0.1, 0.3, 5.0 };
    const FrameHistogram ht = BuildFrameHistogram(tiny, 1.0, 0.4);
    CHECK(ht.counts.size() == 2u);
    CHECK(ht.counts[0] == 2 && ht.counts[1] == 1 && ht.total == 3u);
}

void TestClusters() {
    // 100 synthetic frames: 60 vsync-locked at 16.7, 30 at 33.3, 10 fast at 8.0.
    std::vector<double> s;
    for (int i = 0; i < 60; ++i) s.push_back(16.7);
    for (int i = 0; i < 30; ++i) s.push_back(33.3);
    for (int i = 0; i < 10; ++i) s.push_back(8.0);
    CHECK(CountNear(s, kVsync60Ms) == 60);
    CHECK(CountNear(s, kVsync30Ms) == 30);
    CHECK(CountNear(s, 8.0, 0.1) == 10);
    CHECK(CountNear(s, 100.0) == 0);
    // Tolerance is +-1 ms by default: 17.5 / 15.7 are in, 17.7 / 15.6 are out.
    const std::vector<double> t = { 17.5, 17.7, 15.7, 15.6 };
    CHECK(CountNear(t, kVsync60Ms) == 2);

    const std::string csv = FormatHistogramCsv(s);
    CHECK(csv.find("# frames,100\n") != std::string::npos);
    CHECK(csv.find(",60,0.6000\n") != std::string::npos);
    CHECK(csv.find(",30,0.3000\n") != std::string::npos);
    CHECK(csv.find("bin_lo_ms,bin_hi_ms,count\n") != std::string::npos);
    CHECK(csv.find("16.500,17.000,60\n") != std::string::npos); // 16.7 -> [16.5, 17.0)
    CHECK(csv.find("33.000,33.500,30\n") != std::string::npos); // 33.3 -> [33.0, 33.5)
    CHECK(csv.find("8.000,8.500,10\n") != std::string::npos);
    CHECK(csv.find("inf") == std::string::npos);                // nothing in overflow

    const std::vector<double> cpu = { 3.0, 4.0 };
    const std::string frames = FormatFramesCsv(std::vector<double>{ 18.0, 17.0 }, cpu);
    CHECK(frames == "frame,total_ms,cpu_phase_sum_ms,gap_ms\n0,18.0000,3.0000,15.0000\n"
                    "1,17.0000,4.0000,13.0000\n");
}

void TestLowStats() {
    // U: n = 1000, v_i = 0.1 * i (i = 1..1000), fed worst-first (order must not matter).
    std::vector<double> v;
    for (int i = 1000; i >= 1; --i) v.push_back(0.1 * i);
    const LowStats s = ComputeLowStats(v);
    CHECK(s.n == 1000);
    CHECK(s.k1 == 10);
    // worst 10 = 99.1 .. 100.0 -> mean 99.55 (hand value)
    CHECK_NEAR(s.low1Ms, 99.55, 1e-9);
    CHECK_NEAR(s.low1Fps, 1000.0 / 99.55, 1e-9);
    CHECK(s.low01Valid && s.k01 == 1);
    CHECK_NEAR(s.low01Ms, 100.0, 1e-9);        // the single worst frame
    CHECK_NEAR(s.mean, 50.05, 1e-9);           // 0.1 * 1000*1001/2 / 1000
    // Sample SD of an arithmetic series with step 0.1: 0.1 * sqrt(n (n + 1) / 12).
    const double sd = 0.1 * std::sqrt(1000.0 * 1001.0 / 12.0);
    CHECK_NEAR(s.sd, sd, 1e-9);
    CHECK_NEAR(s.cv, sd / 50.05, 1e-9);

    // n = 100: k = 1, 0.1 % undefined.
    std::vector<double> h;
    for (int i = 1; i <= 100; ++i) h.push_back(0.1 * i);
    const LowStats s100 = ComputeLowStats(h);
    CHECK(s100.k1 == 1 && !s100.low01Valid);
    CHECK_NEAR(s100.low1Ms, 10.0, 1e-9);

    // n = 250: k = ceil(2.5) = 3 -> mean(250, 249, 248) = 249.
    std::vector<double> q;
    for (int i = 1; i <= 250; ++i) q.push_back(static_cast<double>(i));
    const LowStats s250 = ComputeLowStats(q);
    CHECK(s250.k1 == 3);
    CHECK_NEAR(s250.low1Ms, 249.0, 1e-9);

    // n = 1001: k1 = ceil(10.01) = 11, k01 = ceil(1.001) = 2.
    std::vector<double> big(1001, 1.0);
    big[0] = 9.0;
    big[1] = 5.0;
    const LowStats sb = ComputeLowStats(big);
    CHECK(sb.k1 == 11 && sb.k01 == 2 && sb.low01Valid);
    CHECK_NEAR(sb.low01Ms, 7.0, 1e-9);                     // (9 + 5) / 2
    CHECK_NEAR(sb.low1Ms, (9.0 + 5.0 + 9 * 1.0) / 11.0, 1e-9);

    // Constant series: CV 0, lows equal the value. Empty / single sample are safe.
    const std::vector<double> flat(200, 4.0);
    const LowStats sf = ComputeLowStats(flat);
    CHECK_NEAR(sf.cv, 0.0, 1e-12);
    CHECK_NEAR(sf.low1Ms, 4.0, 1e-12);
    CHECK(ComputeLowStats(std::vector<double>{}).n == 0);
    const LowStats one = ComputeLowStats(std::vector<double>{ 5.0 });
    CHECK(one.k1 == 1 && one.sd == 0.0 && one.low1Ms == 5.0 && !one.low01Valid);
}

} // namespace

int main() {
    TestParsers();
    TestValidation();
    TestHistogramBins();
    TestClusters();
    TestLowStats();
    std::printf("frame_diagnostics: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
