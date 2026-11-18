// Idea 157 (grid classifier with offset bins): the native per-view decision, timed.
//
// One decision = build the 30 view features from the camera pose (idea 16's encoder, ported here), run the network
// (two SiLU layers, 21 normal logits, then the K offset-bin logits of the picked normal only), pick the bin.
// Feature building and the network are timed SEPARATELY, per call, with the invariant TSC (steady_clock when the CPU
// has none). Nothing of the decision is outside the two timed regions.
//
// Backends: avx2 (x157_avx2.cpp, AVX2 + FMA) and scalar (portable C++). The scalar path is the fallback: it is taken
// when the CPU has no AVX2 + FMA or when --force-fallback is given, and the meta file says so.
// The weights file is checked against --weights-sha256 at load; a mismatch is an error (exit 1).
//
//   nosp_x157_infer --self-check
//   nosp_x157_infer --weights W.x157w --weights-sha256 HEX --scene scene.f64 --views views.f32 --rows N
//                   --backends avx2,scalar --iters 2000 --warmup 200 --rounds 10 --seed 1 --out PREFIX
//                   [--pin-core C] [--force-fallback]
//
// Inputs: scene.f64 = 21 float64 (target 3, up 3, centroid 3, extents 3, covariance xx yy zz xy xz yz, pca axis 3);
// views.f32 = rows x 4 float32 (camera position x y z, fov in degrees).
// Outputs: PREFIX_calls.csv (per call: feature_ns, network_ns), PREFIX_features.f32 (rows x 30, the native features),
// PREFIX_outputs_<i>.f32 per variant (rows x (21 + K): the normal logits, the picked normal's bin logits),
// PREFIX_decisions.csv (variant, row, class, bin, t), PREFIX_meta.json.
// Exit codes: 0 ok, 1 error.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <intrin.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "x157_mlp.h"

namespace x157 {

// -- scalar fallback ------------------------------------------------------------------------------------------------

ScalarMlp::ScalarMlp(const Weights& w) : w_(w), h1_(w.hidden), h2_(w.hidden) {}

void ScalarMlp::Forward(const float* x, Output& out) {
    const std::size_t in = w_.in, h = w_.hidden, k = w_.bins;
    for (std::size_t o = 0; o < h; ++o) {
        float s = w_.b1[o];
        const float* row = w_.w1.data() + o * in;
        for (std::size_t i = 0; i < in; ++i) s += row[i] * x[i];
        h1_[o] = s / (1.0f + std::exp(-s));
    }
    for (std::size_t o = 0; o < h; ++o) {
        float s = w_.b2[o];
        const float* row = w_.w2.data() + o * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h1_[i];
        h2_[o] = s / (1.0f + std::exp(-s));
    }
    for (int o = 0; o < kClasses; ++o) {
        float s = w_.bl[o];
        const float* row = w_.wl.data() + std::size_t(o) * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h2_[i];
        out.logits[o] = s;
    }
    out.cls = ArgMax(out.logits, kClasses);
    for (std::size_t b = 0; b < k; ++b) {
        const std::size_t r = std::size_t(out.cls) * k + b;
        float s = w_.bb[r];
        const float* row = w_.wb.data() + r * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h2_[i];
        out.binRow[b] = s;
    }
    out.bin = ArgMax(out.binRow, static_cast<int>(k));
}

}  // namespace x157

namespace {

using x157::kClasses;
using x157::kFeatures;
using x157::Output;
using x157::Weights;

constexpr char kMagic[8] = {'X', '1', '5', '7', 'M', 'L', 'P', '1'};

// -- CPU ------------------------------------------------------------------------------------------------------------

bool CpuHasAvx2Fma() {
    int r[4];
    __cpuid(r, 1);
    const bool fma = (r[2] >> 12) & 1, osxsave = (r[2] >> 27) & 1, avx = (r[2] >> 28) & 1;
    if (!(fma && osxsave && avx)) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false;   // the OS saves the YMM state
    __cpuidex(r, 7, 0);
    return (r[1] >> 5) & 1;
}

bool CpuHasInvariantTsc() {
    int r[4];
    __cpuid(r, static_cast<int>(0x80000000u));
    if (static_cast<unsigned>(r[0]) < 0x80000007u) return false;
    __cpuid(r, static_cast<int>(0x80000007u));
    return (r[3] >> 8) & 1;
}

// -- timer: invariant TSC ticks, converted with a measured rate; steady_clock otherwise ------------------------------

struct Timer {
    bool tsc = false;
    double nsPerTick = 1.0;

    static Timer Make() {
        Timer t;
        t.tsc = CpuHasInvariantTsc();
        if (t.tsc) {
            using Clock = std::chrono::steady_clock;
            const auto c0 = Clock::now();
            const std::uint64_t t0 = __rdtsc();
            while (Clock::now() - c0 < std::chrono::milliseconds(100)) {}
            const std::uint64_t t1 = __rdtsc();
            const double ns = std::chrono::duration<double, std::nano>(Clock::now() - c0).count();
            t.nsPerTick = ns / double(t1 - t0);
            if (!(t.nsPerTick > 0.0) || !std::isfinite(t.nsPerTick)) t.tsc = false, t.nsPerTick = 1.0;
        }
        return t;
    }
    std::uint64_t Now() const {
        if (tsc) return __rdtsc();
        return static_cast<std::uint64_t>(std::chrono::steady_clock::now().time_since_epoch().count());
    }
    double Ns(std::uint64_t a, std::uint64_t b) const { return double(b - a) * nsPerTick; }
};

// -- SHA-256 (FIPS 180-4), for the weights file check ---------------------------------------------------------------

std::string Sha256Hex(const std::vector<char>& data) {
    static const std::uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2};
    std::uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    std::vector<unsigned char> m(data.begin(), data.end());
    const std::uint64_t bits = std::uint64_t(m.size()) * 8;
    m.push_back(0x80);
    while (m.size() % 64 != 56) m.push_back(0);
    for (int i = 7; i >= 0; --i) m.push_back(static_cast<unsigned char>(bits >> (8 * i)));
    auto rotr = [](std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); };
    for (std::size_t off = 0; off < m.size(); off += 64) {
        std::uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = (std::uint32_t(m[off + 4 * i]) << 24) | (std::uint32_t(m[off + 4 * i + 1]) << 16) |
                   (std::uint32_t(m[off + 4 * i + 2]) << 8) | std::uint32_t(m[off + 4 * i + 3]);
        for (int i = 16; i < 64; ++i) {
            const std::uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const std::uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        std::uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; ++i) {
            const std::uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const std::uint32_t t1 = hh + s1 + ((e & f) ^ (~e & g)) + k[i] + w[i];
            const std::uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const std::uint32_t t2 = s0 + ((a & b) ^ (a & c) ^ (b & c));
            hh = g, g = f, f = e, e = d + t1, d = c, c = b, b = a, a = t1 + t2;
        }
        h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e, h[5] += f, h[6] += g, h[7] += hh;
    }
    char buf[65];
    for (int i = 0; i < 8; ++i) std::snprintf(buf + 8 * i, 9, "%08x", h[i]);
    return std::string(buf, 64);
}

// -- files ----------------------------------------------------------------------------------------------------------

std::vector<char> ReadFile(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

Weights ParseWeights(const std::vector<char>& data) {
    Weights w;
    if (data.size() < 32 || std::memcmp(data.data(), kMagic, 8) != 0) throw std::runtime_error("not an X157MLP1 file");
    std::memcpy(&w.in, data.data() + 8, 4);
    std::memcpy(&w.hidden, data.data() + 12, 4);
    std::memcpy(&w.classes, data.data() + 16, 4);
    std::memcpy(&w.bins, data.data() + 20, 4);
    std::memcpy(&w.tLo, data.data() + 24, 4);
    std::memcpy(&w.tHi, data.data() + 28, 4);
    if (w.in != static_cast<std::uint32_t>(kFeatures) || w.hidden == 0 || w.hidden > 4096 ||
        w.classes != static_cast<std::uint32_t>(kClasses) || w.bins < 2 || w.bins > x157::kMaxBins)
        throw std::runtime_error("X157MLP1: unexpected dimensions");
    std::size_t pos = 32;
    auto take = [&](std::vector<float>& v, std::size_t n) {
        if (pos + 4 * n > data.size()) throw std::runtime_error("X157MLP1: truncated");
        v.resize(n);
        std::memcpy(v.data(), data.data() + pos, 4 * n);
        pos += 4 * n;
    };
    const std::size_t h = w.hidden, cells = std::size_t(w.classes) * w.bins;
    take(w.w1, h * w.in);
    take(w.b1, h);
    take(w.w2, h * h);
    take(w.b2, h);
    take(w.wl, std::size_t(w.classes) * h);
    take(w.bl, w.classes);
    take(w.wb, cells * h);
    take(w.bb, cells);
    if (pos != data.size()) throw std::runtime_error("X157MLP1: trailing bytes");
    return w;
}

std::vector<char> SerializeWeights(const Weights& w) {   // the self-check's round trip only
    std::vector<char> out(32);
    std::memcpy(out.data(), kMagic, 8);
    std::memcpy(out.data() + 8, &w.in, 4);
    std::memcpy(out.data() + 12, &w.hidden, 4);
    std::memcpy(out.data() + 16, &w.classes, 4);
    std::memcpy(out.data() + 20, &w.bins, 4);
    std::memcpy(out.data() + 24, &w.tLo, 4);
    std::memcpy(out.data() + 28, &w.tHi, 4);
    for (const auto* v : {&w.w1, &w.b1, &w.w2, &w.b2, &w.wl, &w.bl, &w.wb, &w.bb}) {
        const std::size_t at = out.size();
        out.resize(at + 4 * v->size());
        std::memcpy(out.data() + at, v->data(), 4 * v->size());
    }
    return out;
}

// The weights file, checked against the expected sha256 before it is parsed.
Weights LoadWeightsChecked(const std::vector<char>& data, const std::string& wantSha, std::string* gotSha) {
    const std::string got = Sha256Hex(data);
    if (gotSha) *gotSha = got;
    if (wantSha.size() != 64) throw std::runtime_error("--weights-sha256 must be 64 hex characters");
    if (got != wantSha) throw std::runtime_error("weights file sha256 is " + got + ", expected " + wantSha);
    return ParseWeights(data);
}

// -- features: idea 16's encode_features (tools/training/view_parameter_predictor.py), float32 ----------------------

struct Scene {
    double target[3], up[3], centroid[3], extents[3], cov[6], axis[3];   // cov: xx yy zz xy xz yz
};

Scene ParseScene(const std::vector<char>& data) {
    if (data.size() != 21 * sizeof(double)) throw std::runtime_error("scene file must hold 21 float64");
    double v[21];
    std::memcpy(v, data.data(), sizeof(v));
    Scene s;
    std::memcpy(s.target, v, 24);
    std::memcpy(s.up, v + 3, 24);
    std::memcpy(s.centroid, v + 6, 24);
    std::memcpy(s.extents, v + 9, 24);
    std::memcpy(s.cov, v + 12, 48);
    std::memcpy(s.axis, v + 18, 24);
    return s;
}

// view = camera position x y z, fov (degrees). The scene part (up, axis) could be cached per scene; it is three
// copies, so it stays in the timed region.
inline void BuildFeatures(const Scene& s, const float* view, float* f) {
    const float px = view[0], py = view[1], pz = view[2];
    const float dx = static_cast<float>(s.target[0]) - px, dy = static_cast<float>(s.target[1]) - py,
                dz = static_cast<float>(s.target[2]) - pz;
    const float radius = std::sqrt(dx * dx + dy * dy + dz * dz);
    const float nr = radius > 1e-4f ? radius : 1.0f;
    float cx = 0.0f, cy = 0.0f, cz = -1.0f;
    if (radius > 1e-6f) cx = dx / nr, cy = dy / nr, cz = dz / nr;
    float ux = static_cast<float>(s.up[0]), uy = static_cast<float>(s.up[1]), uz = static_cast<float>(s.up[2]);
    const float ul = std::sqrt(ux * ux + uy * uy + uz * uz);
    if (ul > 1e-6f) ux /= ul, uy /= ul, uz /= ul;
    else ux = 0.0f, uy = 1.0f, uz = 0.0f;
    const double theta = std::atan2(double(cz), double(cx));
    const double covScale = 1.0 / (double(nr) * double(nr));
    f[0] = px / nr, f[1] = py / nr, f[2] = pz / nr;
    f[3] = cx, f[4] = cy, f[5] = cz;
    f[6] = ux, f[7] = uy, f[8] = uz;
    f[9] = static_cast<float>(double(radius) * 0.1);
    f[10] = static_cast<float>(double(view[3]) / 90.0);
    f[11] = static_cast<float>(std::sin(theta));
    f[12] = static_cast<float>(std::cos(theta));
    f[13] = static_cast<float>(std::sin(2.0 * theta));
    f[14] = static_cast<float>(std::cos(2.0 * theta));
    for (int i = 0; i < 3; ++i) {
        f[15 + i] = static_cast<float>(s.centroid[i] / double(nr));
        f[18 + i] = static_cast<float>(s.extents[i] / double(nr));
        f[27 + i] = static_cast<float>(s.axis[i]);
    }
    for (int i = 0; i < 6; ++i) f[21 + i] = static_cast<float>(s.cov[i] * covScale);
}

// -- backends -------------------------------------------------------------------------------------------------------

// The backend a request resolves to: avx2 when asked, supported and not forced off; else the scalar fallback.
std::string ResolveBackend(const std::string& requested, bool cpuAvx2, bool forceFallback, std::string* reason) {
    if (requested != "avx2" && requested != "scalar") throw std::runtime_error("bad backend " + requested);
    if (requested == "scalar") {
        *reason = "scalar asked for";
        return "scalar";
    }
    if (forceFallback) {
        *reason = "fallback forced (--force-fallback)";
        return "scalar";
    }
    if (!cpuAvx2) {
        *reason = "fallback: the CPU has no AVX2 + FMA";
        return "scalar";
    }
    *reason = "avx2";
    return "avx2";
}

struct Runner {
    std::string requested, used, reason, label;
    std::unique_ptr<x157::Avx2Mlp> avx2;
    std::unique_ptr<x157::ScalarMlp> scalar;
    void Forward(const float* x, Output& out) {
        if (avx2) avx2->Forward(x, out);
        else scalar->Forward(x, out);
    }
};

Runner MakeRunner(const Weights& w, const std::string& requested, bool cpuAvx2, bool forceFallback, std::size_t index) {
    Runner r;
    r.requested = requested;
    r.used = ResolveBackend(requested, cpuAvx2, forceFallback, &r.reason);
    r.label = requested + "#" + std::to_string(index);
    if (r.used == "avx2") r.avx2 = std::make_unique<x157::Avx2Mlp>(w);
    else r.scalar = std::make_unique<x157::ScalarMlp>(w);
    return r;
}

// Float64 reference of the same network (self-check only).
void ReferenceForward(const Weights& w, const float* x, std::vector<double>& logits, std::vector<double>& bins) {
    auto silu = [](double z) { return z / (1.0 + std::exp(-z)); };
    const std::size_t h = w.hidden;
    std::vector<double> h1(h), h2(h);
    for (std::size_t o = 0; o < h; ++o) {
        double s = w.b1[o];
        for (std::size_t i = 0; i < w.in; ++i) s += double(w.w1[o * w.in + i]) * x[i];
        h1[o] = silu(s);
    }
    for (std::size_t o = 0; o < h; ++o) {
        double s = w.b2[o];
        for (std::size_t i = 0; i < h; ++i) s += double(w.w2[o * h + i]) * h1[i];
        h2[o] = silu(s);
    }
    logits.assign(kClasses, 0.0);
    for (int o = 0; o < kClasses; ++o) {
        double s = w.bl[o];
        for (std::size_t i = 0; i < h; ++i) s += double(w.wl[std::size_t(o) * h + i]) * h2[i];
        logits[o] = s;
    }
    const std::size_t cells = std::size_t(kClasses) * w.bins;
    bins.assign(cells, 0.0);
    for (std::size_t r = 0; r < cells; ++r) {
        double s = w.bb[r];
        for (std::size_t i = 0; i < h; ++i) s += double(w.wb[r * h + i]) * h2[i];
        bins[r] = s;
    }
}

// -- self-check -----------------------------------------------------------------------------------------------------

Weights SyntheticWeights(std::uint32_t hidden, std::uint32_t bins, std::uint32_t seed) {
    Weights w;
    w.in = kFeatures, w.hidden = hidden, w.classes = kClasses, w.bins = bins;
    w.tLo = 0.02f, w.tHi = 0.98f;
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u(-0.25f, 0.25f);
    auto fill = [&](std::vector<float>& v, std::size_t n) {
        v.resize(n);
        for (auto& x : v) x = u(rng);
    };
    const std::size_t h = hidden, cells = std::size_t(kClasses) * bins;
    fill(w.w1, h * w.in), fill(w.b1, h), fill(w.w2, h * h), fill(w.b2, h);
    fill(w.wl, std::size_t(kClasses) * h), fill(w.bl, kClasses), fill(w.wb, cells * h), fill(w.bb, cells);
    return w;
}

int SelfCheck() {
    int failed = 0;
    auto check = [&](bool ok, const char* what) {
        std::printf("  %-64s %s\n", what, ok ? "ok" : "FAILED");
        if (!ok) ++failed;
    };
    const bool cpuAvx2 = CpuHasAvx2Fma();
    std::printf("nosp_x157_infer --self-check (AVX2 + FMA: %s, invariant TSC: %s)\n", cpuAvx2 ? "yes" : "no",
                CpuHasInvariantTsc() ? "yes" : "no");

    // SHA-256 known answers.
    const std::string abc = "abc";
    check(Sha256Hex(std::vector<char>(abc.begin(), abc.end())) ==
              "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "sha256(\"abc\")");
    check(Sha256Hex({}) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "sha256(empty)");

    // Weights file: round trip, sha check, truncation.
    const Weights w = SyntheticWeights(128, 25, 157);
    const std::vector<char> blob = SerializeWeights(w);
    const std::string sha = Sha256Hex(blob);
    bool roundTrip = false;
    try {
        const Weights r = LoadWeightsChecked(blob, sha, nullptr);
        roundTrip = r.w1 == w.w1 && r.wb == w.wb && r.bb == w.bb && r.bins == 25 && r.hidden == 128;
    } catch (const std::exception&) {}
    check(roundTrip, "weights file round trip with the right sha256");
    bool rejected = false;
    try {
        std::vector<char> bad = blob;
        bad[100] ^= 1;
        LoadWeightsChecked(bad, sha, nullptr);
    } catch (const std::exception&) { rejected = true; }
    check(rejected, "a changed weights file is rejected by the sha256 check");
    rejected = false;
    try {
        ParseWeights(std::vector<char>(blob.begin(), blob.end() - 4));
    } catch (const std::exception&) { rejected = true; }
    check(rejected, "a truncated weights file is rejected");

    // Fallback choice.
    std::string why;
    check(ResolveBackend("avx2", true, true, &why) == "scalar", "forced fallback resolves avx2 -> scalar");
    check(ResolveBackend("avx2", false, false, &why) == "scalar", "no AVX2 + FMA resolves avx2 -> scalar");
    check(ResolveBackend("avx2", true, false, &why) == "avx2", "avx2 is used when supported");

    // Forward passes against the float64 reference, 500 inputs.
    std::mt19937 rng(7);
    std::uniform_real_distribution<float> u(-1.5f, 1.5f);
    x157::ScalarMlp scalar(w);
    Runner forced = MakeRunner(w, "avx2", cpuAvx2, true, 0);
    std::unique_ptr<x157::Avx2Mlp> avx2;
    if (cpuAvx2) avx2 = std::make_unique<x157::Avx2Mlp>(w);
    double maxScalar = 0.0, maxAvx2 = 0.0;
    int disagreeScalar = 0, disagreeAvx2 = 0, disagreeForced = 0;
    std::vector<double> refL, refB;
    for (int n = 0; n < 500; ++n) {
        float x[kFeatures];
        for (float& v : x) v = u(rng);
        ReferenceForward(w, x, refL, refB);
        int rc = 0;
        for (int i = 1; i < kClasses; ++i)
            if (refL[i] > refL[rc]) rc = i;
        int rb = 0;
        for (int i = 1; i < 25; ++i)
            if (refB[rc * 25 + i] > refB[rc * 25 + rb]) rb = i;
        Output o;
        scalar.Forward(x, o);
        for (int i = 0; i < kClasses; ++i) maxScalar = std::max(maxScalar, std::abs(o.logits[i] - refL[i]));
        if (o.cls == rc)
            for (int i = 0; i < 25; ++i) maxScalar = std::max(maxScalar, std::abs(o.binRow[i] - refB[rc * 25 + i]));
        disagreeScalar += (o.cls != rc || o.bin != rb);
        Output f;
        forced.Forward(x, f);
        disagreeForced += (f.cls != o.cls || f.bin != o.bin);
        if (avx2) {
            Output a;
            avx2->Forward(x, a);
            for (int i = 0; i < kClasses; ++i) maxAvx2 = std::max(maxAvx2, std::abs(a.logits[i] - refL[i]));
            if (a.cls == rc)
                for (int i = 0; i < 25; ++i) maxAvx2 = std::max(maxAvx2, std::abs(a.binRow[i] - refB[rc * 25 + i]));
            disagreeAvx2 += (a.cls != rc || a.bin != rb);
        }
    }
    std::printf("  max |scalar - reference| %.3g, max |avx2 - reference| %.3g\n", maxScalar, maxAvx2);
    check(maxScalar < 1e-4 && disagreeScalar == 0, "scalar path equals the float64 reference (500 inputs)");
    check(forced.used == "scalar" && disagreeForced == 0, "the forced-fallback runner runs the scalar path");
    if (cpuAvx2) check(maxAvx2 < 1e-4 && disagreeAvx2 == 0, "avx2 path equals the float64 reference (500 inputs)");
    else std::printf("  avx2 path: skipped (the CPU has no AVX2 + FMA)\n");

    // Features: camera at (0, 0, 2) looking at the origin.
    Scene s{};
    s.up[1] = 1.0;
    s.centroid[0] = 1.0, s.centroid[1] = 2.0, s.centroid[2] = 3.0;
    s.extents[0] = 4.0, s.extents[1] = 6.0, s.extents[2] = 8.0;
    s.cov[0] = 4.0, s.cov[3] = 8.0;
    s.axis[2] = 1.0;
    const float view[4] = {0.0f, 0.0f, 2.0f, 45.0f};
    float f[kFeatures];
    BuildFeatures(s, view, f);
    auto closeTo = [](float a, double b) { return std::abs(double(a) - b) < 1e-6; };
    const bool featOk = closeTo(f[2], 1.0) && closeTo(f[5], -1.0) && closeTo(f[7], 1.0) && closeTo(f[9], 0.2) && closeTo(f[10], 0.5) &&
                        closeTo(f[11], -1.0) && closeTo(f[12], 0.0) && closeTo(f[13], 0.0) && closeTo(f[14], -1.0) &&
                        closeTo(f[15], 0.5) && closeTo(f[16], 1.0) && closeTo(f[17], 1.5) && closeTo(f[18], 2.0) &&
                        closeTo(f[20], 4.0) && closeTo(f[21], 1.0) && closeTo(f[24], 2.0) && closeTo(f[29], 1.0) && closeTo(f[0], 0.0);
    check(featOk, "features of a known camera pose");

    const Timer t = Timer::Make();
    const std::uint64_t a = t.Now();
    Sleep(2);
    const double ns = t.Ns(a, t.Now());
    check(ns > 1e6 && ns < 1e9, "timer measures a 2 ms sleep as 1 ms .. 1 s");

    std::printf(failed ? "self-check FAILED (%d)\n" : "self-check ok\n", failed);
    return failed ? 1 : 0;
}

// -- main -----------------------------------------------------------------------------------------------------------

std::map<std::string, std::string> ParseArgs(int argc, char** argv) {
    std::map<std::string, std::string> kv;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self-check" || a == "--force-fallback") {
            kv[a] = "1";
        } else if (a.rfind("--", 0) == 0 && i + 1 < argc) {
            kv[a] = argv[++i];
        } else {
            throw std::runtime_error("bad argument " + a);
        }
    }
    return kv;
}

std::string Need(const std::map<std::string, std::string>& kv, const char* key) {
    const auto it = kv.find(key);
    if (it == kv.end()) throw std::runtime_error(std::string("missing ") + key);
    return it->second;
}

int Run(const std::map<std::string, std::string>& kv) {
    const std::string out = Need(kv, "--out");
    const std::size_t rows = std::stoull(Need(kv, "--rows"));
    const int iters = std::stoi(Need(kv, "--iters")), warmup = std::stoi(Need(kv, "--warmup"));
    const int rounds = std::stoi(Need(kv, "--rounds"));
    const unsigned seed = static_cast<unsigned>(std::stoul(Need(kv, "--seed")));
    const int pinCore = kv.count("--pin-core") ? std::stoi(kv.at("--pin-core")) : -1;
    const bool forceFallback = kv.count("--force-fallback") != 0;
    if (rows == 0 || iters < rounds || rounds < 1 || warmup < 0) throw std::runtime_error("bad --rows / --iters / --rounds");

    std::string sha;
    const Weights w = LoadWeightsChecked(ReadFile(Need(kv, "--weights")), Need(kv, "--weights-sha256"), &sha);
    const Scene scene = ParseScene(ReadFile(Need(kv, "--scene")));
    const std::vector<char> viewBytes = ReadFile(Need(kv, "--views"));
    if (viewBytes.size() != rows * 4 * sizeof(float)) throw std::runtime_error("--views must hold rows x 4 float32");
    std::vector<float> views(rows * 4);
    std::memcpy(views.data(), viewBytes.data(), viewBytes.size());

    const bool cpuAvx2 = CpuHasAvx2Fma();
    std::vector<Runner> runners;
    {
        std::stringstream ss(Need(kv, "--backends"));
        std::string item;
        while (std::getline(ss, item, ',')) runners.push_back(MakeRunner(w, item, cpuAvx2, forceFallback, runners.size()));
        if (runners.empty()) throw std::runtime_error("no backends");
    }

    if (pinCore >= 0 && !SetThreadAffinityMask(GetCurrentThread(), DWORD_PTR{1} << pinCore))
        throw std::runtime_error("cannot pin to core " + std::to_string(pinCore));
    const Timer timer = Timer::Make();
    const int K = static_cast<int>(w.bins);
    std::vector<float> grid(K);
    for (int k = 0; k < K; ++k) grid[k] = w.tLo + ((w.tHi - w.tLo) * float(k)) / float(K - 1);   // SplitFamily.cpp

    // Untimed pass over every row: the native features and each variant's outputs, for the flow's checks.
    std::vector<float> feats(rows * kFeatures);
    for (std::size_t r = 0; r < rows; ++r) BuildFeatures(scene, views.data() + 4 * r, feats.data() + kFeatures * r);
    {
        std::ofstream f(out + "_features.f32", std::ios::binary);
        f.write(reinterpret_cast<const char*>(feats.data()), std::streamsize(feats.size() * sizeof(float)));
    }
    std::ofstream dec(out + "_decisions.csv");
    dec << "variant,backend,row,class,bin,t\n";
    for (std::size_t v = 0; v < runners.size(); ++v) {
        std::vector<float> dump(rows * (kClasses + K));
        for (std::size_t r = 0; r < rows; ++r) {
            Output o;
            runners[v].Forward(feats.data() + kFeatures * r, o);
            std::memcpy(dump.data() + r * (kClasses + K), o.logits, kClasses * sizeof(float));
            std::memcpy(dump.data() + r * (kClasses + K) + kClasses, o.binRow, K * sizeof(float));
            char line[160];
            std::snprintf(line, sizeof(line), "%s,%s,%zu,%d,%d,%.9g\n", runners[v].label.c_str(), runners[v].used.c_str(),
                          r, o.cls, o.bin, double(grid[o.bin]));
            dec << line;
        }
        std::ofstream f(out + "_outputs_" + std::to_string(v) + ".f32", std::ios::binary);
        f.write(reinterpret_cast<const char*>(dump.data()), std::streamsize(dump.size() * sizeof(float)));
    }
    dec.close();

    // Timed calls: warm-up, then `rounds` rounds of iters / rounds calls per variant, the variant order shuffled per
    // round, the row of each call drawn from a seeded generator. Per call: stamp, features, stamp, network + decode,
    // stamp. The decision is folded into a checksum so the work cannot be dropped.
    std::mt19937 rng(seed);
    std::uniform_int_distribution<std::size_t> pick(0, rows - 1);
    const int perRound = iters / rounds;
    struct Call { std::uint32_t variant, round, call, row; float featureNs, networkNs; };
    std::vector<Call> calls;
    calls.reserve(runners.size() * std::size_t(perRound) * rounds);
    std::uint64_t checksum = 0;
    float feat[kFeatures + 2];
    Output o;
    for (auto& r : runners)
        for (int i = 0; i < warmup; ++i) {
            BuildFeatures(scene, views.data() + 4 * pick(rng), feat);
            r.Forward(feat, o);
            checksum += std::uint64_t(o.cls * 32 + o.bin);
        }
    std::vector<std::uint32_t> order(runners.size());
    for (std::uint32_t i = 0; i < order.size(); ++i) order[i] = i;
    for (int round = 0; round < rounds; ++round) {
        std::shuffle(order.begin(), order.end(), rng);
        for (std::uint32_t v : order) {
            Runner& r = runners[v];
            for (int i = 0; i < perRound; ++i) {
                const std::size_t row = pick(rng);
                const float* view = views.data() + 4 * row;
                const std::uint64_t s0 = timer.Now();
                BuildFeatures(scene, view, feat);
                const std::uint64_t s1 = timer.Now();
                r.Forward(feat, o);
                const float t = grid[o.bin];
                const std::uint64_t s2 = timer.Now();
                checksum += std::uint64_t(o.cls * 32 + o.bin) + std::uint64_t(t > 0.0f);
                calls.push_back({v, std::uint32_t(round), std::uint32_t(i), std::uint32_t(row),
                                 float(timer.Ns(s0, s1)), float(timer.Ns(s1, s2))});
            }
        }
    }

    {
        std::ofstream f(out + "_calls.csv");
        f << "variant,backend,round,call,row,feature_ns,network_ns\n";
        char line[200];
        for (const Call& c : calls) {
            std::snprintf(line, sizeof(line), "%s,%s,%u,%u,%u,%.1f,%.1f\n", runners[c.variant].label.c_str(),
                          runners[c.variant].used.c_str(), c.round, c.call, c.row, double(c.featureNs), double(c.networkNs));
            f << line;
        }
    }
    {
        std::ofstream f(out + "_meta.json");
        f << "{\n  \"tool\": \"nosp_x157_infer\",\n  \"weights_sha256\": \"" << sha << "\",\n"
          << "  \"rows\": " << rows << ",\n  \"hidden\": " << w.hidden << ",\n  \"bins\": " << w.bins << ",\n"
          << "  \"cpu_avx2_fma\": " << (cpuAvx2 ? "true" : "false") << ",\n"
          << "  \"force_fallback\": " << (forceFallback ? "true" : "false") << ",\n"
          << "  \"timer\": \"" << (timer.tsc ? "invariant TSC (rdtsc), rate measured against steady_clock" : "std::chrono::steady_clock")
          << "\",\n  \"ns_per_tick\": " << timer.nsPerTick << ",\n"
          << "  \"timed_region\": \"feature_ns: the 30 view features from the camera pose; network_ns: forward + argmax "
             "normal + that normal's bin logits + argmax bin + grid offset\",\n"
          << "  \"batch\": 1,\n  \"threads\": 1,\n  \"pin_core\": " << pinCore << ",\n  \"checksum\": " << checksum << ",\n"
          << "  \"variants\": [\n";
        for (std::size_t v = 0; v < runners.size(); ++v)
            f << "    {\"label\": \"" << runners[v].label << "\", \"requested\": \"" << runners[v].requested
              << "\", \"used\": \"" << runners[v].used << "\", \"fallback\": "
              << (runners[v].requested != runners[v].used ? "true" : "false") << ", \"reason\": \"" << runners[v].reason
              << "\"}" << (v + 1 < runners.size() ? "," : "") << "\n";
        f << "  ]\n}\n";
    }
    std::printf("nosp_x157_infer: %zu variants, %zu timed calls, checksum %llu\n", runners.size(), calls.size(),
                static_cast<unsigned long long>(checksum));
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const auto kv = ParseArgs(argc, argv);
        if (kv.count("--self-check")) return SelfCheck();
        return Run(kv);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x157_infer: %s\n", e.what());
        return 1;
    }
}
