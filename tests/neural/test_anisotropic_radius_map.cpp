// Tests for the Onion operational layer CPU core (backlog onion-operational-inference-layer:
// anisotropic-radius-map, workload-fingerprint, velocity-gating, tiered-refit-engine decision).
// Self-contained synthetic data, seeded RNG, no external files.

#include "nosp/neural/AnisotropicRadiusMap.hpp"
#include "nosp/neural/VelocityGate.hpp"
#include "nosp/spatial/TieredRefitEngine.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <random>
#include <vector>

using namespace nosp::neural;
using nosp::spatial::DecideTier;
using nosp::spatial::RefitTier;
using nosp::spatial::Tier1RecoveryGate;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

// Deterministic uniform [0,1) from the raw engine (distributions are not portable).
struct Rng {
    std::mt19937_64 e;
    explicit Rng(std::uint64_t s) : e(s) {}
    double U() { return static_cast<double>(e() >> 11) * (1.0 / 9007199254740992.0); }
    double N() { // Box-Muller
        const double u1 = std::max(U(), 1e-300), u2 = U();
        return std::sqrt(-2.0 * std::log(u1)) * std::cos(6.283185307179586 * u2);
    }
    Vec3f Dir() {
        for (;;) {
            Vec3f v{static_cast<float>(U() * 2 - 1), static_cast<float>(U() * 2 - 1), static_cast<float>(U() * 2 - 1)};
            const float l2 = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
            if (l2 > 1e-4f && l2 <= 1.0f) {
                const float il = 1.0f / std::sqrt(l2);
                return {v[0] * il, v[1] * il, v[2] * il};
            }
        }
    }
    Vec3f Pos(float scale) { return {static_cast<float>(U() * 2 - 1) * scale, static_cast<float>(U() * 2 - 1) * scale,
                                      static_cast<float>(U() * 2 - 1) * scale}; }
};

float Dist(const Vec3f& a, const Vec3f& b) {
    const float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return std::sqrt(x * x + y * y + z * z);
}

AnisotropicRadiusMap MakeRandomMap(Rng& rng, int anchors, bool isotropic, float posScale = 1.0f, std::uint64_t meshHash = 0xABCDu,
                                   std::uint64_t rayHash = 0x1234u) {
    AnisotropicRadiusMap m;
    m.fingerprint = {meshHash, rayHash};
    std::vector<AnisoAnchor> a(static_cast<std::size_t>(anchors));
    for (auto& an : a) {
        an.pos = rng.Pos(posScale);
        const float base = static_cast<float>(0.05 + 0.4 * rng.U());
        for (std::size_t b = 0; b < kAnisoDirBins; ++b) {
            const float r = isotropic ? base : static_cast<float>(0.02 + 0.5 * rng.U());
            an.q[b] = m.quantizer.Encode(r);
        }
        if (isotropic) std::fill(an.q.begin(), an.q.end(), an.q[0]);
    }
    m.SetAnchors(std::move(a));
    m.lipschitz = 0.7f;
    m.alpha = 0.05f;
    m.calibratedCoverage = 0.951f;
    return m;
}

// Helpers keep commas out of NOSP_EXPECT_NO_ALLOC arguments.
volatile float g_sink = 0.0f;
void ProbeRadius(const AnisotropicRadiusMap& m, const Vec3f& x) { g_sink = m.RadiusAt(x); }
void ProbeGate(const AnisotropicRadiusMap& m, const Vec3f& a, const Vec3f& x, const Vec3f& v) {
    g_sink = EvaluateVelocityGate(m, a, x, v).margin;
}

// --------------------------------------------------------------------- tests

void TestOctahedral() {
    // Analytical anchors: +Z centre texel, +X right edge middle, -Z corner.
    CHECK(OctBin({0, 0, 1}) == 10);
    CHECK(OctBin({1, 0, 0}) == 11);
    CHECK(OctBin({0, 0, -1}) == 15);
    // Every bin: centre decodes to a unit vector that re-encodes to the same bin.
    std::array<int, kAnisoDirBins> seen{};
    for (int b = 0; b < kAnisoDirBins; ++b) {
        const Vec3f d = OctBinCenter(b);
        CHECK(std::fabs(std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) - 1.0f) < 1e-5f);
        CHECK(OctBin(d) == b);
        ++seen[static_cast<std::size_t>(b)];
    }
    for (int s : seen) CHECK(s == 1);
    // Continuous round trip within 0.1 degrees, bin idempotence, on random directions.
    Rng rng(42);
    int binCounts[kAnisoDirBins] = {};
    double worstDeg = 0.0;
    for (int i = 0; i < 20000; ++i) {
        const Vec3f d = rng.Dir();
        const auto uv = OctEncode(d);
        CHECK(uv[0] >= 0.0f && uv[0] <= 1.0f && uv[1] >= 0.0f && uv[1] <= 1.0f);
        const Vec3f r = OctDecode(uv[0], uv[1]);
        const double dot = std::clamp(static_cast<double>(d[0] * r[0] + d[1] * r[1] + d[2] * r[2]), -1.0, 1.0);
        worstDeg = std::max(worstDeg, std::acos(dot) * 57.29577951308232);
        const int b = OctBin(d);
        CHECK(b >= 0 && b < kAnisoDirBins);
        CHECK(OctBin(OctBinCenter(b)) == b);
        ++binCounts[b];
    }
    CHECK(worstDeg < 0.1); // float32 limit; plan tolerance is 0.5 deg
    for (int c : binCounts) CHECK(c > 0);
    std::printf("[octahedral] worst continuous round-trip error %.5f deg\n", worstDeg);
}

void TestQuantizer() {
    LogQuantizer q;
    CHECK(q.Decode(0) == 0.0f);
    CHECK(q.Encode(0.0f) == 0 && q.Encode(-1.0f) == 0 && q.Encode(q.rMin * 0.5f) == 0);
    CHECK(q.Encode(q.rMax) == 255 && q.Encode(10.0f) == 255);
    CHECK(std::fabs(q.Decode(1) - q.rMin) < 1e-9f);
    CHECK(std::fabs(q.Decode(255) - q.rMax) < 1e-5f);
    const float step = q.RelativeStep();
    Rng rng(7);
    double worst = 0.0;
    for (int i = 0; i < 20000; ++i) {
        const float r = static_cast<float>(std::exp(std::log(q.rMin) + rng.U() * (std::log(q.rMax) - std::log(q.rMin))));
        const float d = q.Decode(q.Encode(r));
        CHECK(d <= r);                    // conservative
        worst = std::max(worst, static_cast<double>((r - d) / r));
        CHECK((r - d) / r <= step * 1.001f);
    }
    for (int c = 1; c < 255; ++c) CHECK(q.Decode(static_cast<std::uint8_t>(c)) < q.Decode(static_cast<std::uint8_t>(c + 1)));
    std::printf("[quantizer] step %.4f %%, worst relative error %.4f %% (rMin=%g rMax=%g)\n", step * 100.0,
                worst * 100.0, q.rMin, q.rMax);
}

void TestConformal() {
    // Finite-sample bookkeeping.
    {
        std::vector<float> v(19, 1.0f);
        const auto r = ConformalLowerBound(v, 0.05);
        CHECK(r.ok && r.k == 19 && std::fabs(r.level - 1.0) < 1e-12);
        std::vector<float> w(18, 1.0f);
        const auto r2 = ConformalLowerBound(w, 0.05);
        CHECK(!r2.ok && r2.bound == 0.0f);
        // Hand-checked: n = 100, alpha 0.05 -> k = ceil(101*0.95) = 96 -> 5th smallest radius.
        std::vector<float> h(100);
        for (int i = 0; i < 100; ++i) h[static_cast<std::size_t>(99 - i)] = static_cast<float>(i + 1);
        const auto r3 = ConformalLowerBound(h, 0.05);
        CHECK(r3.ok && r3.k == 96 && r3.bound == 5.0f);
        CHECK(std::fabs(r3.level - 0.96) < 1e-12);
    }
    // Seeded lognormal radii: calibrate on half, check on the other half.
    auto draw = [](Rng& rng, std::size_t n) {
        std::vector<float> v(n);
        for (auto& x : v) x = static_cast<float>(0.2 * std::exp(0.6 * rng.N()));
        return v;
    };
    {
        Rng rng(2024);
        auto cal = draw(rng, 2000);
        auto chk = draw(rng, 2000);
        const auto r = ConformalLowerBound(cal, 0.05);
        const double cov = EmpiricalCoverage(chk, r.bound);
        std::printf("[conformal] n=2000 split: bound %.5f coverage %.4f (target >= 0.95)\n", r.bound, cov);
        CHECK(r.ok);
        CHECK(cov >= 0.95);
    }
    {   // Repeated splits: mean coverage must reach 1-alpha (the guarantee is marginal).
        Rng rng(99);
        double sum = 0.0;
        const int trials = 300;
        for (int t = 0; t < trials; ++t) {
            auto cal = draw(rng, 200);
            auto chk = draw(rng, 4000);
            sum += EmpiricalCoverage(chk, ConformalLowerBound(cal, 0.05).bound);
        }
        const double mean = sum / trials;
        std::printf("[conformal] %d trials, n=200: mean coverage %.4f\n", trials, mean);
        CHECK(mean >= 0.95);
    }
    {   // End-to-end Calibrate(): two anchors, each cell 60 calibration + holdout samples.
        Rng rng(5);
        std::vector<Vec3f> pos = {{0, 0, 0}, {0.3f, 0, 0}};
        std::vector<RadiusSample> cal, hold;
        for (std::uint32_t a = 0; a < 2; ++a)
            for (int b = 0; b < kAnisoDirBins; ++b)
                for (int i = 0; i < 400; ++i) {
                    const float scale = 0.05f * static_cast<float>(1 + b % 4);
                    RadiusSample s{a, OctBinCenter(b), scale * static_cast<float>(std::exp(0.3 * rng.N()))};
                    (i < 200 ? cal : hold).push_back(s);
                }
        CalibrationReport rep;
        const auto m = AnisotropicRadiusMap::Calibrate(pos, cal, 0.05, LogQuantizer{}, {1, 2}, hold, &rep);
        std::printf("[calibrate] cells %zu calibrated %zu holdout coverage %.4f L=%.4f\n", rep.cells,
                    rep.cellsCalibrated, rep.holdoutCoverage, m.lipschitz);
        CHECK(rep.cells == 32 && rep.cellsCalibrated == 32 && rep.cellsUncalibrated == 0);
        CHECK(rep.holdoutCoverage >= 0.93); // per-cell n=200, sampling noise only
        CHECK(m.anchors().size() == 2);
        CHECK(m.fingerprint.meshHash == 1 && m.fingerprint.rayHash == 2);
        // Sparse cells -> radius 0 (always infer).
        std::vector<RadiusSample> sparse;
        for (int i = 0; i < 10; ++i) sparse.push_back({0, OctBinCenter(3), 0.2f});
        CalibrationReport rep2;
        const auto m2 = AnisotropicRadiusMap::Calibrate(std::vector<Vec3f>{{0, 0, 0}}, sparse, 0.05, LogQuantizer{}, {}, {}, &rep2);
        CHECK(rep2.cellsCalibrated == 0 && rep2.cellsUncalibrated == 16);
        CHECK(m2.RadiusAt({0, 0, 0}) == 0.0f);
    }
}

void TestLipschitz() {
    Rng rng(11);
    {   // Isotropic anchors: the envelope is an L-Lipschitz field.
        AnisotropicRadiusMap m = MakeRandomMap(rng, 40, true, 0.3f);
        m.kNearest = 0;
        m.lipschitz = 0.3f;
        {   // Large, varying radii so the envelope is non-trivially positive.
            auto an = m.anchors();
            for (auto& a : an) a.q.fill(m.quantizer.Encode(static_cast<float>(0.6 + 0.3 * rng.U())));
            m.SetAnchors(std::move(an));
        }
        const float L = m.lipschitz;
        double worstRatio = 0.0;
        int nonzero = 0;
        for (int i = 0; i < 5000; ++i) {
            const Vec3f a = rng.Pos(0.35f), b = rng.Pos(0.35f);
            const float ra = m.RadiusAt(a), rb = m.RadiusAt(b);
            const float d = Dist(a, b);
            nonzero += (ra > 0.0f);
            CHECK(std::fabs(ra - rb) <= L * d * 1.0001f + 1e-6f);
            if (d > 1e-3f) worstRatio = std::max(worstRatio, static_cast<double>(std::fabs(ra - rb) / d));
            // A nearby second point too (small steps stress the bound).
            const Vec3f c = {a[0] + 0.01f, a[1] - 0.005f, a[2] + 0.002f};
            CHECK(std::fabs(m.RadiusAt(c) - ra) <= L * Dist(a, c) * 1.0001f + 1e-6f);
        }
        CHECK(nonzero > 2500); // field is not vacuously clamped to 0
        std::printf("[lipschitz] L=%.3f worst observed |dr|/|dx| = %.3f\n", L, worstRatio);
    }
    {   // Anisotropic anchors: never exceeds any anchor's bound in the queried direction.
        AnisotropicRadiusMap m = MakeRandomMap(rng, 40, false);
        m.kNearest = 0;
        for (int i = 0; i < 5000; ++i) {
            const Vec3f x = rng.Pos(1.2f);
            const float r = m.RadiusAt(x);
            CHECK(r >= 0.0f);
            for (std::size_t a = 0; a < m.anchors().size(); ++a) {
                const Vec3f& p = m.anchors()[a].pos;
                const Vec3f d = {x[0] - p[0], x[1] - p[1], x[2] - p[2]};
                CHECK(r <= m.AnchorRadius(a, d) + 1e-6f);
            }
        }
        // k-nearest window is never smaller than the all-anchor envelope and never exceeds its own members.
        AnisotropicRadiusMap mk = m;
        mk.kNearest = 4;
        for (int i = 0; i < 2000; ++i) {
            const Vec3f x = rng.Pos(1.2f);
            CHECK(mk.RadiusAt(x) >= m.RadiusAt(x) - 1e-6f);
            std::vector<std::pair<float, std::size_t>> d;
            for (std::size_t a = 0; a < m.anchors().size(); ++a) d.push_back({Dist(x, m.anchors()[a].pos), a});
            std::sort(d.begin(), d.end());
            const float r = mk.RadiusAt(x);
            for (int k = 0; k < 4; ++k) {
                const Vec3f& p = m.anchors()[d[static_cast<std::size_t>(k)].second].pos;
                CHECK(r <= m.AnchorRadius(d[static_cast<std::size_t>(k)].second, {x[0] - p[0], x[1] - p[1], x[2] - p[2]}) + 1e-6f);
            }
        }
        // At an anchor the conservative min over its bins is used.
        const auto& a0 = m.anchors()[0];
        std::uint8_t qmin = 255;
        for (auto q : a0.q) qmin = std::min(qmin, q);
        CHECK(m.RadiusAt(a0.pos) <= m.quantizer.Decode(qmin) + 1e-6f);
    }
    {   // Estimated L is finite and non-negative.
        AnisotropicRadiusMap m = MakeRandomMap(rng, 30, true);
        const float L = m.EstimateLipschitz();
        CHECK(L >= 0.0f && std::isfinite(L));
    }
}

void TestVelocity() {
    // Constant velocity, dyadic numbers so the extrapolation is bit exact.
    PoseTracker tr;
    const Vec3f p0 = {0.25f, -0.5f, 1.0f};
    const Vec3f v = {0.5f, -0.25f, 0.125f};
    for (int i = 0; i < 8; ++i) {
        const double t = 0.25 * i;
        tr.Update({p0[0] + v[0] * static_cast<float>(t), p0[1] + v[1] * static_cast<float>(t),
                   p0[2] + v[2] * static_cast<float>(t)}, t);
        if (i >= 1) {
            CHECK(tr.hasVelocity());
            CHECK(tr.velocity()[0] == v[0] && tr.velocity()[1] == v[1] && tr.velocity()[2] == v[2]);
            const Vec3f e = tr.Extrapolate(0.5);
            const double tf = t + 0.5;
            CHECK(e[0] == p0[0] + v[0] * static_cast<float>(tf));
            CHECK(e[1] == p0[1] + v[1] * static_cast<float>(tf));
            CHECK(e[2] == p0[2] + v[2] * static_cast<float>(tf));
        }
    }
    // Non-dyadic 60 Hz path: exact to float tolerance.
    PoseTracker t60;
    const Vec3f v2 = {0.37f, 0.11f, -0.23f};
    for (int i = 0; i < 120; ++i) {
        const double t = i / 60.0;
        t60.Update({static_cast<float>(v2[0] * t), static_cast<float>(v2[1] * t), static_cast<float>(v2[2] * t)}, t);
    }
    CHECK(std::fabs(t60.velocity()[0] - v2[0]) < 2e-4f && std::fabs(t60.velocity()[2] - v2[2]) < 2e-4f);

    // Single anchor, isotropic radius, L = 0: t_exit and the 80 % dispatch are analytic.
    AnisotropicRadiusMap m;
    m.lipschitz = 0.0f;
    AnisoAnchor a;
    a.pos = {0, 0, 0};
    a.q.fill(m.quantizer.Encode(0.5f));
    m.SetAnchors({a});
    const float R = m.quantizer.Decode(a.q[0]);
    CHECK(R <= 0.5f && R > 0.48f);
    const Vec3f vel = {0.1f, 0.0f, 0.0f};
    VelocityGateConfig cfg;
    {
        const auto g = EvaluateVelocityGate(m, a.pos, {0.1f, 0, 0}, vel, cfg);
        CHECK(g.action == GateAction::Hold);
        CHECK(std::fabs(g.tExit - (R - 0.1f) / 0.1f) < 1e-4f * g.tExit);
        CHECK(std::fabs(g.margin - (R - 0.1f)) < 1e-6f);
    }
    {
        const auto g = EvaluateVelocityGate(m, a.pos, {0.8f * R + 0.001f, 0, 0}, vel, cfg);
        CHECK(g.action == GateAction::DispatchSpeculative);
        CHECK(std::fabs(g.tExit - (R - (0.8f * R + 0.001f)) / 0.1f) < 1e-4f);
        const auto h = EvaluateVelocityGate(m, a.pos, {0.8f * R - 0.001f, 0, 0}, vel, cfg);
        CHECK(h.action == GateAction::Hold);
    }
    CHECK(EvaluateVelocityGate(m, a.pos, {R + 0.01f, 0, 0}, vel, cfg).action == GateAction::InferNow);
    CHECK(EvaluateVelocityGate(m, a.pos, {R, 0, 0}, vel, cfg).action == GateAction::InferNow); // margin 0
    // Moving inward or stationary near the edge: hold, t_exit infinite.
    {
        const auto g = EvaluateVelocityGate(m, a.pos, {0.9f * R, 0, 0}, {-0.1f, 0, 0}, cfg);
        CHECK(g.action == GateAction::Hold && std::isinf(g.tExit));
        const auto s = EvaluateVelocityGate(m, a.pos, {0.9f * R, 0, 0}, {0, 0, 0}, cfg);
        CHECK(s.action == GateAction::Hold);
    }
    {   // Latency rule: far from 80 % but exits within 1.5 * latency.
        VelocityGateConfig c2;
        c2.inferLatencySec = 1.0f;
        const auto g = EvaluateVelocityGate(m, a.pos, {0.5f * R, 0, 0}, {0.2f, 0, 0}, c2);
        CHECK(g.action == GateAction::DispatchSpeculative); // tExit = 0.5R/0.2 ~ 1.2 s < 1.5 s
        CHECK(std::fabs(g.futurePose[0] - (0.5f * R + 0.2f)) < 1e-6f);
    }
    // Fallback map always infers.
    m.SetFallback(true);
    CHECK(EvaluateVelocityGate(m, a.pos, {0.0f, 0, 0}, vel, cfg).action == GateAction::InferNow);

    // Object-space transform: scale 2, +90 deg about Z, translation (1,2,3), R0 = 4.
    const float M[16] = {0, 2, 0, 0, -2, 0, 0, 0, 0, 0, 2, 0, 1, 2, 3, 1};
    const auto ot = ObjectSpaceTransform::FromModelMatrix(M, 4.0f);
    CHECK(ot.valid);
    const Vec3f po = {0.3f, -0.2f, 0.7f};
    // forward: p_cam = M * p_obj * R0
    const float sx = po[0] * 4.0f, sy = po[1] * 4.0f, sz = po[2] * 4.0f;
    const Vec3f pc = {M[0] * sx + M[4] * sy + M[8] * sz + M[12], M[1] * sx + M[5] * sy + M[9] * sz + M[13],
                      M[2] * sx + M[6] * sy + M[10] * sz + M[14]};
    const Vec3f back = ot.ToObject(pc);
    CHECK(Dist(back, po) < 1e-5f);
    const float sing[16] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1};
    CHECK(!ObjectSpaceTransform::FromModelMatrix(sing, 1.0f).valid);
}

void TestPersistence() {
    Rng rng(77);
    const AnisotropicRadiusMap m = MakeRandomMap(rng, 25, false, 1.0f, 0xDEADBEEFCAFEull, 0x1111222233334444ull);
    const auto bytes = m.Serialize();
    CHECK(bytes.size() == 4 + 4 + 8 + 8 + 20 + 4 + 25 * 28 + 4);

    // Bit-identical round trip (memory).
    AnisotropicRadiusMap r;
    auto res = AnisotropicRadiusMap::Deserialize(bytes, m.fingerprint.meshHash, m.fingerprint.rayHash, r);
    CHECK(res.status == LoadStatus::Ok && res.workloadMatched && !r.fallbackActive());
    CHECK(r.Serialize() == bytes);
    CHECK(r.lipschitz == m.lipschitz && r.alpha == m.alpha && r.calibratedCoverage == m.calibratedCoverage);
    for (int i = 0; i < 200; ++i) {
        const Vec3f x = rng.Pos(1.0f);
        CHECK(r.RadiusAt(x) == m.RadiusAt(x));
    }

    // File round trip.
    const auto path = (std::filesystem::temp_directory_path() / "nosp_test_anisotropic.nospanr").string();
    CHECK(m.Save(path));
    AnisotropicRadiusMap f;
    res = AnisotropicRadiusMap::Load(path, m.fingerprint.meshHash, m.fingerprint.rayHash, f);
    CHECK(res.status == LoadStatus::Ok && f.Serialize() == bytes);
    AnisotropicRadiusMap none;
    res = AnisotropicRadiusMap::Load(path, std::nullopt, std::nullopt, none); // checks skipped
    CHECK(res.status == LoadStatus::Ok && !none.fallbackActive());
    CHECK(AnisotropicRadiusMap::Load(path + ".missing", std::nullopt, std::nullopt, none).status == LoadStatus::FileError);

    // Stale mesh hash refused; output untouched.
    AnisotropicRadiusMap stale;
    stale.lipschitz = 123.0f;
    res = AnisotropicRadiusMap::Deserialize(bytes, m.fingerprint.meshHash ^ 1u, m.fingerprint.rayHash, stale);
    CHECK(res.status == LoadStatus::StaleMesh);
    CHECK(stale.lipschitz == 123.0f && stale.anchors().empty());

    // Workload (ray) mismatch: loads, graceful fallback => radius 0 => always infer.
    AnisotropicRadiusMap fb;
    res = AnisotropicRadiusMap::Deserialize(bytes, m.fingerprint.meshHash, m.fingerprint.rayHash + 1, fb);
    CHECK(res.status == LoadStatus::Ok && !res.workloadMatched && fb.fallbackActive());
    CHECK(fb.RadiusAt(m.anchors()[0].pos) == 0.0f && fb.RadiusAt({0.1f, 0.2f, 0.3f}) == 0.0f);
    CHECK(EvaluateVelocityGate(fb, m.anchors()[0].pos, m.anchors()[0].pos, {0, 0, 0}).action == GateAction::InferNow);

    // CRC corruption: flip one bit anywhere in the payload (and in the CRC itself).
    int refused = 0, tried = 0;
    for (std::size_t i = 8; i < bytes.size(); i += 7) { // skip magic/version, tested below
        auto bad = bytes;
        bad[i] ^= 0x10;
        AnisotropicRadiusMap o;
        ++tried;
        const auto br = AnisotropicRadiusMap::Deserialize(bad, std::nullopt, std::nullopt, o);
        if (br.status == LoadStatus::CrcMismatch && o.anchors().empty()) ++refused;
    }
    CHECK(tried > 20 && refused == tried);
    {
        auto bad = bytes;
        bad.back() ^= 0x01;
        AnisotropicRadiusMap o;
        CHECK(AnisotropicRadiusMap::Deserialize(bad, std::nullopt, std::nullopt, o).status == LoadStatus::CrcMismatch);
        bad = bytes;
        bad[0] ^= 0xFF;
        CHECK(AnisotropicRadiusMap::Deserialize(bad, std::nullopt, std::nullopt, o).status == LoadStatus::BadMagic);
        bad = bytes;
        bad[4] = 99;
        CHECK(AnisotropicRadiusMap::Deserialize(bad, std::nullopt, std::nullopt, o).status == LoadStatus::BadVersion);
        bad = bytes;
        bad.resize(bad.size() - 10);
        CHECK(AnisotropicRadiusMap::Deserialize(bad, std::nullopt, std::nullopt, o).status != LoadStatus::Ok);
        std::vector<std::uint8_t> tiny(10, 0);
        CHECK(AnisotropicRadiusMap::Deserialize(tiny, std::nullopt, std::nullopt, o).status == LoadStatus::Truncated);
    }
    std::filesystem::remove(path);

    // HashBytes is deterministic and input sensitive.
    const char s1[] = "bunny", s2[] = "bunnz";
    CHECK(HashBytes(s1, 5) == HashBytes(s1, 5));
    CHECK(HashBytes(s1, 5) != HashBytes(s2, 5));
    CHECK(HashBytes(s1, 5, 1) != HashBytes(s1, 5, 2));
}

void TestTiers() {
    CHECK(DecideTier(1.0f, true) == RefitTier::Hold);
    CHECK(DecideTier(0.97f, true) == RefitTier::Hold);
    CHECK(DecideTier(0.9699f, true) == RefitTier::LocalRefit);
    CHECK(DecideTier(0.85f, true) == RefitTier::LocalRefit);
    CHECK(DecideTier(0.8499f, true) == RefitTier::FullInference);
    CHECK(DecideTier(0.9f, false) == RefitTier::FullInference); // Tier 1 disabled
    CHECK(DecideTier(-0.2f, true) == RefitTier::FullInference);
    CHECK(DecideTier(std::nanf(""), true) == RefitTier::FullInference);
    static_assert(DecideTier(0.99f, true) == RefitTier::Hold);

    Tier1RecoveryGate g;
    g.minAttempts = 10;
    for (int i = 0; i < 9; ++i) g.Record(false);
    CHECK(g.enabled());              // not enough attempts yet
    g.Record(false);
    CHECK(!g.enabled());             // 0 % < 60 %
    g.Reset();
    for (int i = 0; i < 10; ++i) g.Record(i < 6); // exactly 60 %
    CHECK(g.enabled() && std::fabs(g.RecoveryRate() - 0.6) < 1e-12);
}

void TestNoAlloc() {
    Rng rng(3);
    AnisotropicRadiusMap m = MakeRandomMap(rng, 200, false);
    nosp::test::WarmUpAllocator();
    const Vec3f x = {0.1f, 0.2f, 0.3f}, a = {0, 0, 0}, v = {0.1f, 0.0f, 0.0f};
    m.kNearest = 4;
    NOSP_EXPECT_NO_ALLOC(ProbeRadius(m, x));
    NOSP_EXPECT_NO_ALLOC(ProbeGate(m, a, x, v));
    m.kNearest = 0;
    NOSP_EXPECT_NO_ALLOC(ProbeRadius(m, x));
    PoseTracker tr;
    NOSP_EXPECT_NO_ALLOC(tr.Update(x, 0.0));
    NOSP_EXPECT_NO_ALLOC(tr.Update(a, 0.5));
    NOSP_EXPECT_NO_ALLOC(g_sink = tr.Extrapolate(0.1)[0]);
    ++g_checks;
    if (nosp::test::GetFailureCount() > 0) ++g_failures;
}

} // namespace

int main() {
    TestOctahedral();
    TestQuantizer();
    TestConformal();
    TestLipschitz();
    TestVelocity();
    TestPersistence();
    TestTiers();
    TestNoAlloc();
    std::printf("test_anisotropic_radius_map: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
