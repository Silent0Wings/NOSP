// Playground idea 130 (view-parameter grid classifier): the native per-view latency tool (rework 2026-11-16, owner
// request). Plan: .ignore/implementation/plan_view_param_grid_classifier.md, section 6.
//
// It times ONE grid_classifier call per view (batch 1) on the CPU, the way a per-view runtime path would make it, for
// each requested variant:
//   ort:<t>   ONNX Runtime C++ API, CPU execution provider, intra-op threads t, inter-op 1, sequential execution,
//             ORT_ENABLE_ALL, the batch axis fixed to 1 (free-dimension override), spinning off, IoBinding over
//             pre-allocated input / output buffers (no allocation per call), a warm session.
//   avx2:1    a hand-written float32 AVX2 + FMA MLP over the same weights (X130MLP1 file written by the flow,
//             scripts/native_latency.write_weights): transposed, zero-padded weights, a vectorised exp for the SiLU
//             and the offset sigmoid, one thread.
// The timed region of one call is: copy the 30 features into the bound input, the forward, the argmax over the 21
// class logits and the read of that class's offset (clipped to the family range). Session creation, weight loading
// and the warm-up calls are excluded. Variants are interleaved in a seeded order per round. FTZ/DAZ is on.
//
// Every variant is also checked against a separate reference ORT session (1 thread) on every feature row before any
// timing: max |logit| and |offset| difference, and argmax disagreements (all, and those with a clear top-2 gap). The
// flow (scripts/run_flow.py stage_latency) picks the fastest eligible variant by p50 and re-times it twice (A/A).
//
// Outputs (prefix --out):
//   <prefix>_calls.csv  variant,backend,threads,round,call,row,ns       one line per timed call
//   <prefix>_check.csv  variant,backend,threads,rows,max_abs_logit,max_abs_offset,argmax_disagree,argmax_disagree_clear
//   <prefix>_meta.json  ORT version, provider, precision, FTZ/DAZ, CPU flags, pinned core, timer, the arguments
//
// Usage:
//   nosp_x130_infer --onnx M.onnx --weights M.x130w --features F.f32 --rows N --dim 30 --variants ort:1,ort:2,ort:4,avx2:1
//                   --iters 2000 --warmup 200 --rounds 10 --seed 1301 --tol 1e-4 --out PREFIX [--pin-core C]
//   nosp_x130_infer --self-check
// Exit: 0 OK, 1 error (bad arguments, files, a failed self-check, a missing AVX2/FMA CPU).
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <onnxruntime_cxx_api.h>

#include <immintrin.h>
#include <intrin.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

constexpr int kClasses = 21;           // family-3 icosphere normals
constexpr float kTLo = 0.02f, kTHi = 0.98f;   // decode clip (grid_classifier_core.T_LO / T_HI)
constexpr char kMagic[8] = {'X', '1', '3', '0', 'M', 'L', 'P', '1'};

// ---- CPU features -------------------------------------------------------------------------------------------------

bool CpuHasAvx2Fma() {
    int r[4];
    __cpuid(r, 1);
    const bool fma = (r[2] >> 12) & 1, osxsave = (r[2] >> 27) & 1, avx = (r[2] >> 28) & 1;
    if (!(fma && osxsave && avx)) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false;   // the OS saves the YMM state
    __cpuidex(r, 7, 0);
    return (r[1] >> 5) & 1;                         // AVX2
}

// ---- weights (X130MLP1, scripts/native_latency.py) ---------------------------------------------------------------

struct Weights {
    std::uint32_t in = 0, hidden = 0, classes = 0, offsets = 0;
    float tLo = 0.0f, tHi = 1.0f;
    std::vector<float> w1, b1, w2, b2, wl, bl, wo, bo;   // row-major [out][in], as torch's Linear
};

Weights ParseWeights(const std::vector<char>& data) {
    Weights w;
    if (data.size() < 32 || std::memcmp(data.data(), kMagic, 8) != 0) throw std::runtime_error("not an X130MLP1 file");
    std::memcpy(&w.in, data.data() + 8, 4);
    std::memcpy(&w.hidden, data.data() + 12, 4);
    std::memcpy(&w.classes, data.data() + 16, 4);
    std::memcpy(&w.offsets, data.data() + 20, 4);
    std::memcpy(&w.tLo, data.data() + 24, 4);
    std::memcpy(&w.tHi, data.data() + 28, 4);
    if (w.in == 0 || w.hidden == 0 || w.classes != static_cast<std::uint32_t>(kClasses) || w.offsets != w.classes)
        throw std::runtime_error("X130MLP1: unexpected dimensions");
    std::size_t pos = 32;
    auto take = [&](std::vector<float>& v, std::size_t n) {
        if (pos + 4 * n > data.size()) throw std::runtime_error("X130MLP1: truncated");
        v.resize(n);
        std::memcpy(v.data(), data.data() + pos, 4 * n);
        pos += 4 * n;
    };
    take(w.w1, std::size_t{w.hidden} * w.in);
    take(w.b1, w.hidden);
    take(w.w2, std::size_t{w.hidden} * w.hidden);
    take(w.b2, w.hidden);
    take(w.wl, std::size_t{w.classes} * w.hidden);
    take(w.bl, w.classes);
    take(w.wo, std::size_t{w.offsets} * w.hidden);
    take(w.bo, w.offsets);
    if (pos != data.size()) throw std::runtime_error("X130MLP1: trailing bytes");
    return w;
}

std::vector<char> SerializeWeights(const Weights& w) {   // the self-check's round trip only
    std::vector<char> out(32);
    std::memcpy(out.data(), kMagic, 8);
    std::memcpy(out.data() + 8, &w.in, 4);
    std::memcpy(out.data() + 12, &w.hidden, 4);
    std::memcpy(out.data() + 16, &w.classes, 4);
    std::memcpy(out.data() + 20, &w.offsets, 4);
    std::memcpy(out.data() + 24, &w.tLo, 4);
    std::memcpy(out.data() + 28, &w.tHi, 4);
    for (const auto* v : {&w.w1, &w.b1, &w.w2, &w.b2, &w.wl, &w.bl, &w.wo, &w.bo}) {
        const std::size_t at = out.size();
        out.resize(at + 4 * v->size());
        std::memcpy(out.data() + at, v->data(), 4 * v->size());
    }
    return out;
}

std::vector<char> ReadFile(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

// ---- AVX2 MLP -----------------------------------------------------------------------------------------------------

// exp(x) for 8 floats: Cephes-style range reduction (x = n ln2 + r) and a degree-6 polynomial; relative error about
// 2e-7 on [-87, 88] (checked by --self-check against std::exp).
inline __m256 Exp256(__m256 x) {
    x = _mm256_min_ps(_mm256_max_ps(x, _mm256_set1_ps(-87.0f)), _mm256_set1_ps(88.0f));
    const __m256 n = _mm256_round_ps(_mm256_mul_ps(x, _mm256_set1_ps(1.44269504088896341f)),
                                     _MM_FROUND_TO_NEAREST_INT | _MM_FROUND_NO_EXC);
    __m256 r = _mm256_fnmadd_ps(n, _mm256_set1_ps(0.693359375f), x);
    r = _mm256_fnmadd_ps(n, _mm256_set1_ps(-2.12194440e-4f), r);
    __m256 p = _mm256_set1_ps(1.9875691500e-4f);
    p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(1.3981999507e-3f));
    p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(8.3334519073e-3f));
    p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(4.1665795894e-2f));
    p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(1.6666665459e-1f));
    p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(5.0000001201e-1f));
    p = _mm256_fmadd_ps(p, _mm256_mul_ps(r, r), _mm256_add_ps(r, _mm256_set1_ps(1.0f)));
    const __m256i e = _mm256_slli_epi32(_mm256_add_epi32(_mm256_cvtps_epi32(n), _mm256_set1_epi32(127)), 23);
    return _mm256_mul_ps(p, _mm256_castsi256_ps(e));
}

inline __m256 Sigmoid256(__m256 z) {
    const __m256 one = _mm256_set1_ps(1.0f);
    return _mm256_div_ps(one, _mm256_add_ps(one, Exp256(_mm256_sub_ps(_mm256_setzero_ps(), z))));
}

constexpr std::size_t Pad8(std::size_t n) { return (n + 7) / 8 * 8; }

// One dense layer y = W x + b, W stored transposed and zero-padded: wt[i * outPad + o]. Blocks of 32 outputs keep 4
// accumulators in registers; the tail runs 8 at a time.
inline void Dense(const float* wt, const float* b, const float* x, std::size_t in, std::size_t outPad, float* y) {
    std::size_t o = 0;
    for (; o + 32 <= outPad; o += 32) {
        __m256 a0 = _mm256_loadu_ps(b + o), a1 = _mm256_loadu_ps(b + o + 8);
        __m256 a2 = _mm256_loadu_ps(b + o + 16), a3 = _mm256_loadu_ps(b + o + 24);
        for (std::size_t i = 0; i < in; ++i) {
            const __m256 xi = _mm256_broadcast_ss(x + i);
            const float* row = wt + i * outPad + o;
            a0 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(row), a0);
            a1 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(row + 8), a1);
            a2 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(row + 16), a2);
            a3 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(row + 24), a3);
        }
        _mm256_storeu_ps(y + o, a0);
        _mm256_storeu_ps(y + o + 8, a1);
        _mm256_storeu_ps(y + o + 16, a2);
        _mm256_storeu_ps(y + o + 24, a3);
    }
    for (; o < outPad; o += 8) {
        __m256 a = _mm256_loadu_ps(b + o);
        for (std::size_t i = 0; i < in; ++i)
            a = _mm256_fmadd_ps(_mm256_broadcast_ss(x + i), _mm256_loadu_ps(wt + i * outPad + o), a);
        _mm256_storeu_ps(y + o, a);
    }
}

inline void SiluInPlace(float* v, std::size_t nPad) {
    for (std::size_t o = 0; o < nPad; o += 8) {
        const __m256 z = _mm256_loadu_ps(v + o);
        _mm256_storeu_ps(v + o, _mm256_mul_ps(z, Sigmoid256(z)));
    }
}

class Avx2Mlp {
public:
    explicit Avx2Mlp(const Weights& w) : in_(w.in), hid_(Pad8(w.hidden)), heads_(Pad8(2 * kClasses)), tLo_(w.tLo),
                                         tHi_(w.tHi) {
        // Transpose to [in][outPad], zero padding: the padded hidden units are SiLU(0) = 0 and feed zero weights.
        auto transpose = [](const std::vector<float>& rowMajor, std::size_t out, std::size_t in, std::size_t outPad,
                            std::size_t inPad, std::vector<float>& dst, std::size_t colOffset) {
            if (dst.empty()) dst.assign(inPad * outPad, 0.0f);
            for (std::size_t o = 0; o < out; ++o)
                for (std::size_t i = 0; i < in; ++i) dst[i * outPad + colOffset + o] = rowMajor[o * in + i];
        };
        transpose(w.w1, w.hidden, w.in, hid_, w.in, w1t_, 0);
        transpose(w.w2, w.hidden, w.hidden, hid_, hid_, w2t_, 0);
        transpose(w.wl, kClasses, w.hidden, heads_, hid_, wht_, 0);         // logits in columns 0..20
        transpose(w.wo, kClasses, w.hidden, heads_, hid_, wht_, kClasses);  // offsets in columns 21..41
        b1_.assign(hid_, 0.0f);
        b2_.assign(hid_, 0.0f);
        bh_.assign(heads_, 0.0f);
        std::copy(w.b1.begin(), w.b1.end(), b1_.begin());
        std::copy(w.b2.begin(), w.b2.end(), b2_.begin());
        std::copy(w.bl.begin(), w.bl.end(), bh_.begin());
        std::copy(w.bo.begin(), w.bo.end(), bh_.begin() + kClasses);
        h1_.assign(hid_, 0.0f);
        h2_.assign(hid_, 0.0f);
        out_.assign(heads_, 0.0f);
    }

    // Forward of one view; logits and offsets (already mapped into [tLo, tHi]) are left in Logits() / Offsets().
    void Forward(const float* x) {
        Dense(w1t_.data(), b1_.data(), x, in_, hid_, h1_.data());
        SiluInPlace(h1_.data(), hid_);
        Dense(w2t_.data(), b2_.data(), h1_.data(), hid_, hid_, h2_.data());
        SiluInPlace(h2_.data(), hid_);
        Dense(wht_.data(), bh_.data(), h2_.data(), hid_, heads_, out_.data());
        // The offset head: tLo + (tHi - tLo) * sigmoid(z), on columns 16..47 (21..41 are the offsets; the logits in
        // 16..20 are restored from a copy, so only 8-wide stores are used).
        float keep[kClasses - 16];
        std::memcpy(keep, out_.data() + 16, sizeof(keep));
        const __m256 lo = _mm256_set1_ps(tLo_), span = _mm256_set1_ps(tHi_ - tLo_);
        for (std::size_t o = 16; o < heads_; o += 8)
            _mm256_storeu_ps(out_.data() + o, _mm256_fmadd_ps(span, Sigmoid256(_mm256_loadu_ps(out_.data() + o)), lo));
        std::memcpy(out_.data() + 16, keep, sizeof(keep));
    }
    const float* Logits() const { return out_.data(); }
    const float* Offsets() const { return out_.data() + kClasses; }

private:
    std::size_t in_, hid_, heads_;
    float tLo_, tHi_;
    std::vector<float> w1t_, w2t_, wht_, b1_, b2_, bh_, h1_, h2_, out_;
};

// Scalar double-precision reference (self-check only).
void ReferenceForward(const Weights& w, const float* x, std::vector<double>& logits, std::vector<double>& offsets) {
    auto silu = [](double z) { return z / (1.0 + std::exp(-z)); };
    std::vector<double> h1(w.hidden), h2(w.hidden);
    for (std::size_t o = 0; o < w.hidden; ++o) {
        double s = w.b1[o];
        for (std::size_t i = 0; i < w.in; ++i) s += double(w.w1[o * w.in + i]) * x[i];
        h1[o] = silu(s);
    }
    for (std::size_t o = 0; o < w.hidden; ++o) {
        double s = w.b2[o];
        for (std::size_t i = 0; i < w.hidden; ++i) s += double(w.w2[o * w.hidden + i]) * h1[i];
        h2[o] = silu(s);
    }
    logits.assign(kClasses, 0.0);
    offsets.assign(kClasses, 0.0);
    for (int o = 0; o < kClasses; ++o) {
        double s = w.bl[o], z = w.bo[o];
        for (std::size_t i = 0; i < w.hidden; ++i) {
            s += double(w.wl[o * w.hidden + i]) * h2[i];
            z += double(w.wo[o * w.hidden + i]) * h2[i];
        }
        logits[o] = s;
        offsets[o] = w.tLo + (w.tHi - w.tLo) / (1.0 + std::exp(-z));
    }
}

template <typename T>
int ArgMax(const T* v, int n) {   // lowest index on a tie, as numpy.argmax
    int best = 0;
    for (int i = 1; i < n; ++i)
        if (v[i] > v[best]) best = i;
    return best;
}

// ---- ORT variant ---------------------------------------------------------------------------------------------------

struct OrtRunner {
    std::unique_ptr<Ort::Session> session;
    std::unique_ptr<Ort::IoBinding> binding;
    std::vector<float> in, logits, offsets;
    Ort::Value inTensor{nullptr}, logitTensor{nullptr}, offsetTensor{nullptr};
    Ort::RunOptions runOpts;   // a real (default) RunOptions object, created once

    OrtRunner(Ort::Env& env, const std::wstring& onnx, int threads, std::size_t dim) {
        Ort::SessionOptions so;
        so.SetIntraOpNumThreads(threads);
        so.SetInterOpNumThreads(1);
        so.SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
        so.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        so.AddFreeDimensionOverrideByName("batch_size", 1);   // fixed shape [1, dim]
        so.AddConfigEntry("session.intra_op.allow_spinning", "0");
        so.AddConfigEntry("session.inter_op.allow_spinning", "0");
        session = std::make_unique<Ort::Session>(env, onnx.c_str(), so);
        Ort::AllocatorWithDefaultOptions alloc;
        if (session->GetInputCount() != 1) throw std::runtime_error("the ONNX must have one input");
        const std::string inName = session->GetInputNameAllocated(0, alloc).get();
        in.assign(dim, 0.0f);
        logits.assign(kClasses, 0.0f);
        offsets.assign(kClasses, 0.0f);
        Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
        const std::array<std::int64_t, 2> inShape{1, static_cast<std::int64_t>(dim)};
        const std::array<std::int64_t, 2> outShape{1, kClasses};
        inTensor = Ort::Value::CreateTensor<float>(mem, in.data(), in.size(), inShape.data(), inShape.size());
        logitTensor = Ort::Value::CreateTensor<float>(mem, logits.data(), logits.size(), outShape.data(), outShape.size());
        offsetTensor = Ort::Value::CreateTensor<float>(mem, offsets.data(), offsets.size(), outShape.data(), outShape.size());
        binding = std::make_unique<Ort::IoBinding>(*session);
        binding->BindInput(inName.c_str(), inTensor);
        bool haveLogits = false, haveOffset = false;
        for (std::size_t i = 0; i < session->GetOutputCount(); ++i) {
            const std::string name = session->GetOutputNameAllocated(i, alloc).get();
            if (name == "class_logits") {
                binding->BindOutput(name.c_str(), logitTensor);
                haveLogits = true;
            } else if (name == "offset") {
                binding->BindOutput(name.c_str(), offsetTensor);
                haveOffset = true;
            }
        }
        if (!haveLogits || !haveOffset) throw std::runtime_error("the ONNX must output class_logits and offset");
    }

    void Forward(const float* x) {
        std::memcpy(in.data(), x, in.size() * sizeof(float));
        session->Run(runOpts, *binding);
    }
};

// ---- arguments ------------------------------------------------------------------------------------------------------

struct Variant {
    std::string backend;
    int threads = 1;
    std::string label;   // backend:threads#index
};

std::vector<Variant> ParseVariants(const std::string& spec) {
    std::vector<Variant> out;
    std::stringstream ss(spec);
    std::string item;
    while (std::getline(ss, item, ',')) {
        const auto colon = item.find(':');
        if (colon == std::string::npos) throw std::runtime_error("bad variant " + item);
        Variant v;
        v.backend = item.substr(0, colon);
        v.threads = std::stoi(item.substr(colon + 1));
        if ((v.backend != "ort" && v.backend != "avx2") || v.threads < 1 || (v.backend == "avx2" && v.threads != 1))
            throw std::runtime_error("bad variant " + item + " (want ort:<threads> or avx2:1)");
        v.label = v.backend + ":" + std::to_string(v.threads) + "#" + std::to_string(out.size());
        out.push_back(v);
    }
    if (out.empty()) throw std::runtime_error("no variants");
    return out;
}

std::map<std::string, std::string> ParseArgs(int argc, char** argv) {
    std::map<std::string, std::string> kv;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self-check") {
            kv["self-check"] = "1";
            continue;
        }
        if (a.rfind("--", 0) != 0 || i + 1 >= argc) throw std::runtime_error("bad argument " + a);
        kv[a.substr(2)] = argv[++i];
    }
    return kv;
}

std::string Need(const std::map<std::string, std::string>& kv, const std::string& key) {
    const auto it = kv.find(key);
    if (it == kv.end() || it->second.empty()) throw std::runtime_error("missing --" + key);
    return it->second;
}

std::string JsonEscape(const std::string& s) {
    std::string o;
    for (const char c : s) {
        if (c == '"' || c == '\\') o += '\\';
        o += c;
    }
    return o;
}

// ---- self-check ------------------------------------------------------------------------------------------------------

Weights RandomWeights(std::mt19937_64& rng, std::uint32_t in, std::uint32_t hidden) {
    Weights w;
    w.in = in;
    w.hidden = hidden;
    w.classes = w.offsets = kClasses;
    w.tLo = kTLo;
    w.tHi = kTHi;
    std::normal_distribution<float> g(0.0f, 1.0f);
    auto fill = [&](std::vector<float>& v, std::size_t n, float scale) {
        v.resize(n);
        for (auto& e : v) e = g(rng) * scale;
    };
    fill(w.w1, std::size_t{hidden} * in, 1.0f / std::sqrt(float(in)));
    fill(w.b1, hidden, 0.1f);
    fill(w.w2, std::size_t{hidden} * hidden, 1.0f / std::sqrt(float(hidden)));
    fill(w.b2, hidden, 0.1f);
    fill(w.wl, std::size_t{kClasses} * hidden, 1.0f / std::sqrt(float(hidden)));
    fill(w.bl, kClasses, 0.1f);
    fill(w.wo, std::size_t{kClasses} * hidden, 1.0f / std::sqrt(float(hidden)));
    fill(w.bo, kClasses, 0.1f);
    return w;
}

int SelfCheck() {
    bool ok = true;
    // 1. Vector exp against std::exp.
    double expErr = 0.0;
    for (int k = 0; k <= 1600; k += 8) {
        alignas(32) float xs[8], ys[8];
        for (int j = 0; j < 8; ++j) xs[j] = -80.0f + 0.1f * float(k + j);
        _mm256_store_ps(ys, Exp256(_mm256_load_ps(xs)));
        for (int j = 0; j < 8; ++j) expErr = std::max(expErr, std::abs(ys[j] / std::exp(double(xs[j])) - 1.0));
    }
    const bool expOk = expErr < 2e-6;
    std::printf("self-check exp256: max relative error %.3g -> %s\n", expErr, expOk ? "OK" : "FAILED");
    ok = ok && expOk;

    // 2. AVX2 MLP against the double reference, on random weights of the real shape and of an odd shape.
    std::mt19937_64 rng(130);
    for (const auto& shape : {std::array<std::uint32_t, 2>{30, 128}, std::array<std::uint32_t, 2>{7, 37}}) {
        const Weights w = RandomWeights(rng, shape[0], shape[1]);
        Avx2Mlp mlp(w);
        std::normal_distribution<float> g(0.0f, 1.5f);
        double maxL = 0.0, maxO = 0.0;
        int argDiff = 0;
        std::vector<float> x(w.in);
        std::vector<double> rl, ro;
        for (int t = 0; t < 200; ++t) {
            for (auto& e : x) e = g(rng);
            mlp.Forward(x.data());
            ReferenceForward(w, x.data(), rl, ro);
            for (int c = 0; c < kClasses; ++c) {
                maxL = std::max(maxL, std::abs(double(mlp.Logits()[c]) - rl[c]));
                maxO = std::max(maxO, std::abs(double(mlp.Offsets()[c]) - ro[c]));
            }
            argDiff += ArgMax(mlp.Logits(), kClasses) != ArgMax(rl.data(), kClasses);
        }
        const bool mlpOk = maxL < 1e-4 && maxO < 1e-5 && argDiff == 0;
        std::printf("self-check avx2 mlp %ux%u: max |logit| %.3g, max |offset| %.3g, argmax differs %d -> %s\n",
                    w.in, w.hidden, maxL, maxO, argDiff, mlpOk ? "OK" : "FAILED");
        ok = ok && mlpOk;
    }

    // 3. Weights file round trip (the flow's writer and this reader share the X130MLP1 layout) and its rejections.
    {
        const Weights w = RandomWeights(rng, 30, 128);
        const std::vector<char> bytes = SerializeWeights(w);
        const Weights back = ParseWeights(bytes);
        bool same = back.in == w.in && back.hidden == w.hidden && back.w2 == w.w2 && back.bo == w.bo && back.tHi == w.tHi;
        int rejected = 0;
        std::vector<char> bad = bytes;
        bad[0] = 'Y';
        try { ParseWeights(bad); } catch (const std::exception&) { ++rejected; }
        bad = bytes;
        bad.pop_back();
        try { ParseWeights(bad); } catch (const std::exception&) { ++rejected; }
        bad = bytes;
        bad.push_back(0);
        try { ParseWeights(bad); } catch (const std::exception&) { ++rejected; }
        same = same && rejected == 3;
        std::printf("self-check weights file: round trip and 3 rejections -> %s\n", same ? "OK" : "FAILED");
        ok = ok && same;
    }

    // 4. Argument parsing and the argmax tie rule.
    {
        bool parse = ParseVariants("ort:1,ort:4,avx2:1").size() == 3 && ParseVariants("ort:2,ort:2")[1].label == "ort:2#1";
        int rejected = 0;
        for (const char* badSpec : {"avx2:2", "gpu:1", "ort:0", "ort"}) {
            try { ParseVariants(badSpec); } catch (const std::exception&) { ++rejected; }
        }
        const float tie[3] = {1.0f, 3.0f, 3.0f};
        parse = parse && rejected == 4 && ArgMax(tie, 3) == 1;
        std::printf("self-check variants and argmax: -> %s\n", parse ? "OK" : "FAILED");
        ok = ok && parse;
    }
    std::printf("self-check -> %s\n", ok ? "OK" : "FAILED");
    return ok ? 0 : 1;
}

// ---- the timed run ---------------------------------------------------------------------------------------------------

struct Check {
    std::size_t rows = 0;
    double maxLogit = 0.0, maxOffset = 0.0;
    int disagree = 0, disagreeClear = 0;
};

int Run(const std::map<std::string, std::string>& kv) {
    const std::string onnxPath = Need(kv, "onnx"), outPrefix = Need(kv, "out");
    const Weights w = ParseWeights(ReadFile(Need(kv, "weights")));
    const std::size_t rows = std::stoul(Need(kv, "rows")), dim = std::stoul(Need(kv, "dim"));
    const int iters = std::stoi(Need(kv, "iters")), warmup = std::stoi(Need(kv, "warmup"));
    const int rounds = std::stoi(Need(kv, "rounds"));
    const std::uint32_t seed = static_cast<std::uint32_t>(std::stoul(Need(kv, "seed")));
    const double tol = std::stod(Need(kv, "tol"));
    const int pinCore = kv.count("pin-core") ? std::stoi(kv.at("pin-core")) : -1;
    std::vector<Variant> variants = ParseVariants(Need(kv, "variants"));
    if (w.in != dim) throw std::runtime_error("weights input width differs from --dim");
    if (rows == 0 || iters < 1 || warmup < 0 || rounds < 1 || iters % rounds != 0)
        throw std::runtime_error("need rows > 0, iters > 0, warmup >= 0, rounds > 0 and rounds dividing iters");

    const std::vector<char> raw = ReadFile(Need(kv, "features"));
    if (raw.size() != rows * dim * sizeof(float)) throw std::runtime_error("features file size differs from rows x dim");
    std::vector<float> feats(rows * dim);
    std::memcpy(feats.data(), raw.data(), raw.size());

    // Flush denormals to zero for every variant (ORT runs intra-op 1 on this thread; its pool threads set their own).
    _MM_SET_FLUSH_ZERO_MODE(_MM_FLUSH_ZERO_ON);
    _MM_SET_DENORMALS_ZERO_MODE(_MM_DENORMALS_ZERO_ON);
    if (pinCore >= 0 && !SetThreadAffinityMask(GetCurrentThread(), DWORD_PTR{1} << pinCore))
        throw std::runtime_error("cannot pin the timing thread to core " + std::to_string(pinCore));

    bool cpuProvider = false;
    for (const auto& p : Ort::GetAvailableProviders()) cpuProvider = cpuProvider || p == "CPUExecutionProvider";
    if (!cpuProvider) throw std::runtime_error("CPUExecutionProvider is not available");

    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "x130");
    const std::wstring onnxW(onnxPath.begin(), onnxPath.end());
    OrtRunner reference(env, onnxW, 1, dim);
    std::vector<float> refLogits(rows * kClasses), refOffsets(rows * kClasses);
    for (std::size_t r = 0; r < rows; ++r) {
        reference.Forward(&feats[r * dim]);
        std::copy(reference.logits.begin(), reference.logits.end(), refLogits.begin() + r * kClasses);
        std::copy(reference.offsets.begin(), reference.offsets.end(), refOffsets.begin() + r * kClasses);
    }

    // The variants: one warm runner each (an A/A pair is two separate sessions / MLP copies).
    std::vector<std::unique_ptr<OrtRunner>> orts(variants.size());
    std::vector<std::unique_ptr<Avx2Mlp>> mlps(variants.size());
    for (std::size_t v = 0; v < variants.size(); ++v) {
        if (variants[v].backend == "ort") orts[v] = std::make_unique<OrtRunner>(env, onnxW, variants[v].threads, dim);
        else mlps[v] = std::make_unique<Avx2Mlp>(w);
    }
    auto forward = [&](std::size_t v, const float* x, const float*& logits, const float*& offsets) {
        if (orts[v]) {
            orts[v]->Forward(x);
            logits = orts[v]->logits.data();
            offsets = orts[v]->offsets.data();
        } else {
            mlps[v]->Forward(x);
            logits = mlps[v]->Logits();
            offsets = mlps[v]->Offsets();
        }
    };

    // Check every variant against the reference on every row (untimed).
    std::vector<Check> checks(variants.size());
    for (std::size_t v = 0; v < variants.size(); ++v) {
        Check& c = checks[v];
        for (std::size_t r = 0; r < rows; ++r) {
            const float *lg = nullptr, *of = nullptr;
            forward(v, &feats[r * dim], lg, of);
            const float* rl = &refLogits[r * kClasses];
            const float* ro = &refOffsets[r * kClasses];
            for (int k = 0; k < kClasses; ++k) {
                c.maxLogit = std::max(c.maxLogit, std::abs(double(lg[k]) - rl[k]));
                c.maxOffset = std::max(c.maxOffset, std::abs(double(of[k]) - ro[k]));
            }
            const int a = ArgMax(lg, kClasses), b = ArgMax(rl, kClasses);
            if (a != b) {
                ++c.disagree;
                float second = -INFINITY;
                for (int k = 0; k < kClasses; ++k)
                    if (k != b) second = std::max(second, rl[k]);
                if (double(rl[b]) - second > 2.0 * tol) ++c.disagreeClear;
            }
        }
        c.rows = rows;
    }

    // Timed calls: warm-up, then `rounds` rounds of iters / rounds calls per variant, the variant order shuffled per
    // round with a seeded generator. One call = features copy + forward + argmax + the class's clipped offset.
    using Clock = std::chrono::steady_clock;
    volatile float sink = 0.0f;
    auto call = [&](std::size_t v, std::size_t row) {
        const float *lg = nullptr, *of = nullptr;
        forward(v, &feats[row * dim], lg, of);
        const int cls = ArgMax(lg, kClasses);
        sink = sink + std::clamp(of[cls], kTLo, kTHi) + float(cls);
    };
    for (std::size_t v = 0; v < variants.size(); ++v)
        for (int i = 0; i < warmup; ++i) call(v, static_cast<std::size_t>(i) % rows);

    const int perRound = iters / rounds;
    std::vector<std::vector<double>> ns(variants.size(), std::vector<double>(static_cast<std::size_t>(iters), 0.0));
    std::vector<std::size_t> order(variants.size());
    for (int round = 0; round < rounds; ++round) {
        for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
        std::mt19937 rng(seed + static_cast<std::uint32_t>(round));
        std::shuffle(order.begin(), order.end(), rng);
        for (const std::size_t v : order) {
            for (int i = 0; i < perRound; ++i) {
                const int k = round * perRound + i;
                const std::size_t row = static_cast<std::size_t>(k) % rows;
                const auto t0 = Clock::now();
                call(v, row);
                const auto t1 = Clock::now();
                ns[v][static_cast<std::size_t>(k)] = std::chrono::duration<double, std::nano>(t1 - t0).count();
            }
        }
    }

    {
        std::ofstream f(outPrefix + "_calls.csv");
        f << "variant,backend,threads,round,call,row,ns\n";
        for (std::size_t v = 0; v < variants.size(); ++v)
            for (int k = 0; k < iters; ++k)
                f << variants[v].label << ',' << variants[v].backend << ',' << variants[v].threads << ',' << k / perRound
                  << ',' << k << ',' << static_cast<std::size_t>(k) % rows << ',' << ns[v][static_cast<std::size_t>(k)]
                  << '\n';
        if (!f) throw std::runtime_error("cannot write " + outPrefix + "_calls.csv");
    }
    {
        std::ofstream f(outPrefix + "_check.csv");
        f << "variant,backend,threads,rows,max_abs_logit,max_abs_offset,argmax_disagree,argmax_disagree_clear\n";
        f.precision(9);
        for (std::size_t v = 0; v < variants.size(); ++v)
            f << variants[v].label << ',' << variants[v].backend << ',' << variants[v].threads << ',' << checks[v].rows
              << ',' << checks[v].maxLogit << ',' << checks[v].maxOffset << ',' << checks[v].disagree << ','
              << checks[v].disagreeClear << '\n';
        if (!f) throw std::runtime_error("cannot write " + outPrefix + "_check.csv");
    }
    {
        std::ofstream f(outPrefix + "_meta.json");
        f << "{\n  \"ort_version\": \"" << JsonEscape(Ort::GetVersionString()) << "\",\n"
          << "  \"provider\": \"CPUExecutionProvider\",\n"
          << "  \"precision\": \"fp32\",\n"
          << "  \"graph_optimization\": \"ORT_ENABLE_ALL\",\n"
          << "  \"execution_mode\": \"ORT_SEQUENTIAL\",\n"
          << "  \"inter_op_threads\": 1,\n"
          << "  \"spinning\": \"off\",\n"
          << "  \"fixed_batch\": 1,\n"
          << "  \"io\": \"IoBinding over pre-allocated buffers\",\n"
          << "  \"ftz_daz\": true,\n"
          << "  \"avx2_fma\": true,\n"
          << "  \"pin_core\": " << pinCore << ",\n"
          << "  \"timer\": \"std::chrono::steady_clock\",\n"
          << "  \"timed_region\": \"features copy + forward + argmax + clipped offset of the class\",\n"
          << "  \"rows\": " << rows << ",\n  \"dim\": " << dim << ",\n  \"iters\": " << iters << ",\n"
          << "  \"warmup\": " << warmup << ",\n  \"rounds\": " << rounds << ",\n  \"seed\": " << seed << ",\n"
          << "  \"tol\": " << tol << ",\n  \"variants\": \"" << JsonEscape(Need(kv, "variants")) << "\"\n}\n";
        if (!f) throw std::runtime_error("cannot write " + outPrefix + "_meta.json");
    }
    std::printf("x130: %zu variants x %d calls on %zu rows; ort %s\n", variants.size(), iters, rows,
                Ort::GetVersionString().c_str());
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (!CpuHasAvx2Fma()) {
            std::fprintf(stderr, "nosp_x130_infer: this CPU (or OS) has no AVX2 + FMA; the tool is built for AVX2\n");
            return 1;
        }
        const auto kv = ParseArgs(argc, argv);
        if (kv.count("self-check")) return SelfCheck();
        return Run(kv);
    } catch (const Ort::Exception& e) {
        std::fprintf(stderr, "nosp_x130_infer: onnxruntime: %s\n", e.what());
        return 1;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x130_infer: %s\n", e.what());
        return 1;
    }
}
