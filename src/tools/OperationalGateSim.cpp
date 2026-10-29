// nosp_operational_gate_sim: Phase 0 gate/tier simulation (sibling of the oracle-scored nosp_operational_benchmark) of the Onion operational layer (backlog
// onion-operational-inference-layer, sub-task operational-benchmark; plan section 4).
//
// Runs four scripted object-space camera paths (slow_orbit, fast_flick, fly_through,
// subpixel_jitter) through the real decision stack (AnisotropicRadiusMap +
// EvaluateVelocityGate + DecideTier) with a MOCK predictor and a SYNTHETIC rho proxy,
// and reports skip rate, tier counts, stall events and per-frame decision latency
// (p50/p99) as CSV + markdown.
//
// What is mocked (no ONNX needed):
//   - the radius map is a synthetic anchor grid with anisotropic codes;
//   - "inference" is instantaneous in the data path (held anchor := requested pose) and
//     costs --infer-ms of SIMULATED time; a speculative request arrives that many
//     frames later; a synchronous inference above the stall budget (8 ms) is a stall;
//   - rho_hat outside the radius is a monotone proxy of the overshoot, NOT a measured
//     retention (real rho against PlaneRetentionProbe is out of scope here).
// Latency numbers are the wall-clock cost of the gate + tier decision only.
//
// Usage: nosp_operational_benchmark [--smoke] [--frames N] [--hz F] [--infer-ms F]
//                                   [--out-dir DIR]
// --smoke: tiny sizes, no files unless --out-dir is given, exit 0 iff invariants hold.
// Without --smoke, --out-dir is required (exit 3 otherwise).

#include "nosp/neural/AnisotropicRadiusMap.hpp"
#include "nosp/neural/OnlineVerifier.hpp"
#include "nosp/neural/VelocityGate.hpp"
#include "nosp/spatial/TieredRefitEngine.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

using namespace nosp::neural;
using nosp::spatial::DecideTier;
using nosp::spatial::RefitTier;
using nosp::spatial::Tier1RecoveryGate;

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kStallBudgetMs = 8.0;

struct Options {
    bool smoke = false;
    int frames = 3600;
    double hz = 60.0;
    double inferMs = 10.0;
    std::string outDir;
};

struct Pose {
    Vec3f pos{0, 0, 0};
};

double Jitter(std::uint64_t seed, std::uint64_t i) { // deterministic in [-1, 1)
    return static_cast<double>(SplitMix64(seed ^ SplitMix64(i)) >> 11) * (2.0 / 9007199254740992.0) - 1.0;
}

std::vector<Pose> MakePath(const std::string& name, int n, double hz) {
    std::vector<Pose> p(static_cast<std::size_t>(n));
    double ang = 0.0;
    for (int i = 0; i < n; ++i) {
        const double t = i / hz;
        Vec3f v{0, 0, 0};
        if (name == "slow_orbit") {
            ang = 0.25 * t;
            v = {static_cast<float>(3.0 * std::cos(ang)), static_cast<float>(0.5 * std::sin(0.5 * ang)),
                 static_cast<float>(3.0 * std::sin(ang))};
        } else if (name == "fast_flick") {
            // Slow drift with a violent pan burst (8 frames at ~8 rad/s) every second.
            const int period = std::max(1, static_cast<int>(hz)); // --hz < 1 must not divide by zero
            const bool burst = (i % period) < 8;
            ang += (burst ? 8.0 : 0.25) / hz;
            v = {static_cast<float>(3.0 * std::cos(ang)), 0.0f, static_cast<float>(3.0 * std::sin(ang))};
        } else if (name == "fly_through") {
            // Radial zoom 6 -> 0.5 -> 6 through the anchor shells, 12 s period.
            const double u = 0.5 - 0.5 * std::cos(2.0 * kPi * t / 12.0);
            const double r = 6.0 - 5.5 * u;
            v = {static_cast<float>(r), 0.0f, static_cast<float>(0.3 * r)};
        } else { // subpixel_jitter
            const auto k = static_cast<std::uint64_t>(i);
            v = {static_cast<float>(3.0 + 1e-4 * Jitter(1, k)), static_cast<float>(1e-4 * Jitter(2, k)),
                 static_cast<float>(1e-4 * Jitter(3, k))};
        }
        p[static_cast<std::size_t>(i)].pos = v;
    }
    return p;
}

AnisotropicRadiusMap MakeMap() {
    AnisotropicRadiusMap m;
    m.quantizer = {0.01f, 2.0f};
    m.lipschitz = 0.1f;
    std::vector<AnisoAnchor> an;
    for (int x = -2; x <= 2; ++x)
        for (int y = -1; y <= 1; ++y)
            for (int z = -2; z <= 2; ++z) {
                AnisoAnchor a;
                a.pos = {2.0f * static_cast<float>(x), 2.0f * static_cast<float>(y), 2.0f * static_cast<float>(z)};
                for (int b = 0; b < kAnisoDirBins; ++b)
                    a.q[static_cast<std::size_t>(b)] = static_cast<std::uint8_t>(190 + 4 * (b % 4)); // anisotropic
                an.push_back(a);
            }
    m.SetAnchors(std::move(an));
    return m;
}

struct Stats {
    std::string path;
    int frames = 0;
    int tier0 = 0, tier1 = 0, tier2 = 0;
    int speculative = 0, speculativeApplied = 0, stalls = 0;
    double p50ns = 0, p99ns = 0, maxNs = 0;
    [[nodiscard]] double SkipRate() const { return frames ? static_cast<double>(tier0) / frames : 0.0; }
};

double Percentile(std::vector<double>& v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const auto i = static_cast<std::size_t>(q * static_cast<double>(v.size() - 1));
    return v[i];
}

Stats RunPath(const std::string& name, const AnisotropicRadiusMap& map, const Options& o) {
    Stats s;
    s.path = name;
    const std::vector<Pose> poses = MakePath(name, o.frames, o.hz);
    const double dt = 1.0 / o.hz;
    const int arrivalFrames = std::max(1, static_cast<int>(std::ceil(o.inferMs / 1000.0 / dt)));

    PoseTracker tracker;
    Tier1RecoveryGate recovery;
    VelocityGateConfig cfg;
    cfg.inferLatencySec = static_cast<float>(o.inferMs / 1000.0);

    Vec3f held{0, 0, 0};
    bool haveHeld = false;
    bool pending = false;
    int pendingArrival = 0;
    Vec3f pendingPose{0, 0, 0};
    std::vector<double> lat;
    lat.reserve(poses.size());

    for (int f = 0; f < o.frames; ++f) {
        const Vec3f x = poses[static_cast<std::size_t>(f)].pos;
        tracker.Update(x, f * dt);
        const Vec3f v = tracker.hasVelocity() ? tracker.velocity() : Vec3f{0, 0, 0};

        const auto t0 = std::chrono::steady_clock::now();
        // Speculative result arrival at the frame boundary.
        if (pending && f >= pendingArrival) {
            held = pendingPose;
            haveHeld = true;
            pending = false;
            ++s.speculativeApplied;
        }
        RefitTier tier = RefitTier::FullInference;
        bool dispatch = false;
        float rhoHat = 0.0f;
        if (haveHeld) {
            const GateResult g = EvaluateVelocityGate(map, held, x, v, cfg);
            if (g.action == GateAction::InferNow) {
                // rho proxy: 0.97 at the radius boundary, falling 0.5 per radius of overshoot.
                const float over = g.radius > 1e-6f ? (-g.margin) / g.radius : 1.0f;
                rhoHat = 0.97f - 0.5f * over;
                tier = DecideTier(rhoHat, recovery.enabled());
            } else {
                tier = RefitTier::Hold;
                dispatch = g.action == GateAction::DispatchSpeculative && !pending;
                if (dispatch) {
                    pending = true;
                    pendingArrival = f + arrivalFrames;
                    pendingPose = g.futurePose;
                }
            }
        }
        const auto t1 = std::chrono::steady_clock::now();
        lat.push_back(std::chrono::duration<double, std::nano>(t1 - t0).count());

        switch (tier) {
        case RefitTier::Hold:
            ++s.tier0;
            if (dispatch) ++s.speculative;
            break;
        case RefitTier::LocalRefit:
            ++s.tier1;
            recovery.Record(rhoHat + 0.12f >= 0.97f); // mock Tier 1 outcome
            held = x;
            pending = false;
            break;
        case RefitTier::FullInference:
            ++s.tier2;
            if (o.inferMs > kStallBudgetMs) ++s.stalls; // synchronous inference blew the frame budget
            held = x;
            haveHeld = true;
            pending = false;
            break;
        }
        ++s.frames;
    }
    s.p50ns = Percentile(lat, 0.50);
    s.p99ns = Percentile(lat, 0.99);
    s.maxNs = lat.empty() ? 0.0 : lat.back();
    return s;
}

bool ParseArgs(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&](double& d) { if (i + 1 >= argc) return false; d = std::atof(argv[++i]); return true; };
        double d = 0;
        if (a == "--smoke") o.smoke = true;
        else if (a == "--frames") { if (!next(d) || !(d >= 1.0 && d <= 1.0e8)) return false; o.frames = static_cast<int>(d); }
        else if (a == "--hz") { if (!next(d)) return false; o.hz = d; }
        else if (a == "--infer-ms") { if (!next(d)) return false; o.inferMs = d; }
        else if (a == "--out-dir") { if (i + 1 >= argc) return false; o.outDir = argv[++i]; }
        else return false;
    }
    if (o.smoke) o.frames = std::min(o.frames, 240);
    return o.frames > 0 && o.hz > 0.0 && o.inferMs >= 0.0;
}

} // namespace

int main(int argc, char** argv) {
    Options o;
    if (!ParseArgs(argc, argv, o)) {
        std::fprintf(stderr, "usage: nosp_operational_gate_sim [--smoke] [--frames N] [--hz F] [--infer-ms F] [--out-dir DIR]\n");
        return 2;
    }
    // A full run must say where its report goes: a default relative directory
    // landed in whatever the working directory was (the repo root, once).
    if (!o.smoke && o.outDir.empty()) {
        std::fprintf(stderr, "nosp_operational_gate_sim: --out-dir DIR is required without --smoke\n");
        return 3;
    }

    const AnisotropicRadiusMap map = MakeMap();
    std::vector<Stats> all;
    for (const char* p : {"slow_orbit", "fast_flick", "fly_through", "subpixel_jitter"}) all.push_back(RunPath(p, map, o));

    char line[512];
    std::string csv = "path,frames,skip_rate,tier0,tier1,tier2,speculative_dispatches,speculative_applied,stall_events,decision_p50_ns,decision_p99_ns\n";
    std::string md = "# Operational layer benchmark (mock predictor, synthetic rho proxy)\n\n"
                     "| path | frames | skip rate | tier0 | tier1 | tier2 | spec dispatch | stalls | p50 ns | p99 ns |\n"
                     "|---|---|---|---|---|---|---|---|---|---|\n";
    bool ok = true;
    for (const Stats& s : all) {
        std::snprintf(line, sizeof line, "%s,%d,%.4f,%d,%d,%d,%d,%d,%d,%.0f,%.0f\n", s.path.c_str(), s.frames, s.SkipRate(),
                      s.tier0, s.tier1, s.tier2, s.speculative, s.speculativeApplied, s.stalls, s.p50ns, s.p99ns);
        csv += line;
        std::snprintf(line, sizeof line, "| %s | %d | %.2f%% | %d | %d | %d | %d | %d | %.0f | %.0f |\n", s.path.c_str(),
                      s.frames, 100.0 * s.SkipRate(), s.tier0, s.tier1, s.tier2, s.speculative, s.stalls, s.p50ns, s.p99ns);
        md += line;
        ok = ok && (s.tier0 + s.tier1 + s.tier2 == s.frames) && s.frames == o.frames && s.p99ns >= s.p50ns;
    }
    std::snprintf(line, sizeof line, "\nframes=%d hz=%.1f infer_ms=%.2f stall_budget_ms=%.1f\n", o.frames, o.hz, o.inferMs, kStallBudgetMs);
    md += line;

    std::fputs(csv.c_str(), stdout);
    if (!o.outDir.empty()) {
        std::error_code ec;
        std::filesystem::create_directories(o.outDir, ec);
        std::ofstream(std::filesystem::path(o.outDir) / "operational_benchmark.csv") << csv;
        std::ofstream(std::filesystem::path(o.outDir) / "operational_benchmark.md") << md;
    }
    if (!ok) std::fprintf(stderr, "operational benchmark: invariant violated\n");
    return ok ? 0 : 1;
}
