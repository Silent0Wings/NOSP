#pragma once

// Idea 125 (header-only, rework 2026-11-16, owner request): a native float32 / AVX2 forward pass of idea 100's camera network,
// so a cache miss does not go through onnxruntime, and the output layer is evaluated LAZILY: only the units of the tree nodes
// the walk actually tests are computed.
//
//   NativeMlp   the network read from the flow's weight file (scripts/live_rebuilt_core.py mlp_bytes, written from the pinned
//               ONNX by the weights stage). Hidden layers are float32 with ReLU; the output layer (one unit per tree node, the
//               part that dominates: 256 x N) is float32, float16 or int8 with a per-row scale. Every buffer is sized in Load,
//               so Hidden, Logit and LazyWalk allocate nothing (safe inside the timed loop).
//   LazyWalk    idea 100's walk (a tested node at or above tau tests its children, a tested leaf keeps its group), comparing
//               the LOGIT with logit(tau) instead of the sigmoid with tau, and computing a node's logit only when the walk
//               reaches it.
//
// Conservative rule for the reduced-precision output layers ("unsure -> keep"): the flow stores, per output row, the largest
// absolute weight error of the stored row (max_i |W_ki - stored_ki|). With exact float32 hidden activations h, the logit error is
// at most err_k x ||h||_1, so a node is KEPT when logit + margin >= logit(tau): the native walk never drops a node the float32
// network keeps (up to float32 summation order, covered by a small relative slack). A node inside the margin is counted as
// "unsure"; it costs extra drawn cells, never holes. The extra kept share is measured by the tool's --bench-infer mode and bounds
// which engine the flow may pick.
//
// File format (little endian): "X125MLP1", u32 version (1), u32 layers; per layer u32 in, u32 out, u32 type (0 f32, 1 f16,
// 2 i8), u32 activation (0 none, 1 relu, 2 sigmoid), the weights (out x in, row-major, of the type), f32 bias[out], f32
// scale[out] (int8 only: the dequantisation step of each row), f32 err[out] (the largest weight error of each row; 0 for f32).

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <string>
#include <vector>

#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_IX86))
#include <intrin.h>
#include <immintrin.h>
#elif defined(__AVX2__)
#include <immintrin.h>
#endif

namespace nosp::x125 {

enum class WeightType : std::uint32_t { F32 = 0, F16 = 1, I8 = 2 };
enum class Activation : std::uint32_t { None = 0, Relu = 1, Sigmoid = 2 };

inline constexpr char kMlpMagic[8] = { 'X', '1', '2', '5', 'M', 'L', 'P', '1' };
inline constexpr std::uint32_t kMlpVersion = 1;
/// Relative slack added to every margin: covers the different float32 summation order of onnxruntime and this code.
inline constexpr float kSumOrderSlack = 1e-5f;

/// True when this binary's vector path is compiled in (the tool's source is built with /arch:AVX2).
inline constexpr bool kAvx2Compiled =
#if defined(__AVX2__)
    true;
#else
    false;
#endif

/// True when the CPU and the OS support AVX2, FMA and F16C (the instructions of the compiled vector path).
inline bool CpuHasAvx2FmaF16c() noexcept {
#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_IX86))
    int r[4] = {};
    __cpuid(r, 0);
    if (r[0] < 7) return false;
    __cpuid(r, 1);
    const bool fma = ((r[2] >> 12) & 1) != 0;
    const bool osxsave = ((r[2] >> 27) & 1) != 0;
    const bool avx = ((r[2] >> 28) & 1) != 0;
    const bool f16c = ((r[2] >> 29) & 1) != 0;
    if (!(fma && osxsave && avx && f16c)) return false;
    if ((_xgetbv(0) & 6ULL) != 6ULL) return false;
    __cpuidex(r, 7, 0);
    return ((r[1] >> 5) & 1) != 0;
#else
    return false;
#endif
}

/// IEEE half -> float (scalar; the vector path uses F16C). Handles zero, subnormals, infinities and NaN.
inline float HalfToFloat(std::uint16_t h) noexcept {
    const std::uint32_t sign = static_cast<std::uint32_t>(h & 0x8000u) << 16;
    std::uint32_t exp = (h >> 10) & 0x1Fu;
    std::uint32_t man = h & 0x3FFu;
    std::uint32_t bits = 0;
    if (exp == 0) {
        if (man == 0) {
            bits = sign;
        } else {
            exp = 127 - 15 + 1;
            while ((man & 0x400u) == 0) {
                man <<= 1;
                --exp;
            }
            man &= 0x3FFu;
            bits = sign | (exp << 23) | (man << 13);
        }
    } else if (exp == 31) {
        bits = sign | 0x7F800000u | (man << 13);
    } else {
        bits = sign | ((exp + 127 - 15) << 23) | (man << 13);
    }
    float f = 0.0f;
    std::memcpy(&f, &bits, sizeof f);
    return f;
}

/// logit(tau) = log(tau / (1 - tau)): sigmoid(z) >= tau  <=>  z >= logit(tau). -inf for tau <= 0 (keep all), +inf for tau >= 1.
inline float LogitThreshold(double tau) noexcept {
    if (!(tau > 0.0)) return -std::numeric_limits<float>::infinity();
    if (!(tau < 1.0)) return std::numeric_limits<float>::infinity();
    return static_cast<float>(std::log(tau) - std::log1p(-tau));
}

#if defined(__AVX2__)
inline float HSum256(__m256 v) noexcept {
    __m128 lo = _mm256_castps256_ps128(v);
    const __m128 hi = _mm256_extractf128_ps(v, 1);
    lo = _mm_add_ps(lo, hi);
    __m128 sh = _mm_movehdup_ps(lo);
    __m128 s = _mm_add_ps(lo, sh);
    sh = _mm_movehl_ps(sh, s);
    s = _mm_add_ss(s, sh);
    return _mm_cvtss_f32(s);
}
#endif

/// dot(w, x) over n floats.
inline float DotF32(const float* w, const float* x, std::size_t n) noexcept {
    std::size_t i = 0;
    float s = 0.0f;
#if defined(__AVX2__)
    __m256 a0 = _mm256_setzero_ps();
    __m256 a1 = _mm256_setzero_ps();
    for (; i + 16 <= n; i += 16) {
        a0 = _mm256_fmadd_ps(_mm256_loadu_ps(w + i), _mm256_loadu_ps(x + i), a0);
        a1 = _mm256_fmadd_ps(_mm256_loadu_ps(w + i + 8), _mm256_loadu_ps(x + i + 8), a1);
    }
    for (; i + 8 <= n; i += 8) a0 = _mm256_fmadd_ps(_mm256_loadu_ps(w + i), _mm256_loadu_ps(x + i), a0);
    s = HSum256(_mm256_add_ps(a0, a1));
#endif
    for (; i < n; ++i) s += w[i] * x[i];
    return s;
}

/// dot(half w, x) over n values (float32 accumulation).
inline float DotF16(const std::uint16_t* w, const float* x, std::size_t n) noexcept {
    std::size_t i = 0;
    float s = 0.0f;
#if defined(__AVX2__)
    __m256 a0 = _mm256_setzero_ps();
    __m256 a1 = _mm256_setzero_ps();
    for (; i + 16 <= n; i += 16) {
        const __m256 w0 = _mm256_cvtph_ps(_mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i)));
        const __m256 w1 = _mm256_cvtph_ps(_mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i + 8)));
        a0 = _mm256_fmadd_ps(w0, _mm256_loadu_ps(x + i), a0);
        a1 = _mm256_fmadd_ps(w1, _mm256_loadu_ps(x + i + 8), a1);
    }
    for (; i + 8 <= n; i += 8) {
        const __m256 w0 = _mm256_cvtph_ps(_mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i)));
        a0 = _mm256_fmadd_ps(w0, _mm256_loadu_ps(x + i), a0);
    }
    s = HSum256(_mm256_add_ps(a0, a1));
#endif
    for (; i < n; ++i) s += HalfToFloat(w[i]) * x[i];
    return s;
}

/// dot(int8 w, x) over n values, NOT scaled (the caller multiplies by the row's step).
inline float DotI8(const std::int8_t* w, const float* x, std::size_t n) noexcept {
    std::size_t i = 0;
    float s = 0.0f;
#if defined(__AVX2__)
    __m256 a0 = _mm256_setzero_ps();
    __m256 a1 = _mm256_setzero_ps();
    for (; i + 16 <= n; i += 16) {
        const __m128i q = _mm_loadu_si128(reinterpret_cast<const __m128i*>(w + i));
        const __m256 w0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(q));
        const __m256 w1 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_srli_si128(q, 8)));
        a0 = _mm256_fmadd_ps(w0, _mm256_loadu_ps(x + i), a0);
        a1 = _mm256_fmadd_ps(w1, _mm256_loadu_ps(x + i + 8), a1);
    }
    for (; i + 8 <= n; i += 8) {
        const __m256 w0 = _mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(_mm_loadl_epi64(reinterpret_cast<const __m128i*>(w + i))));
        a0 = _mm256_fmadd_ps(w0, _mm256_loadu_ps(x + i), a0);
    }
    s = HSum256(_mm256_add_ps(a0, a1));
#endif
    for (; i < n; ++i) s += static_cast<float>(w[i]) * x[i];
    return s;
}

/// One layer as stored: the weights in their type, the bias, the int8 step and the per-row weight error.
struct MlpLayer {
    std::uint32_t in = 0;
    std::uint32_t out = 0;
    WeightType type = WeightType::F32;
    Activation act = Activation::None;
    std::vector<float> wf;
    std::vector<std::uint16_t> wh;
    std::vector<std::int8_t> wq;
    std::vector<float> bias;
    std::vector<float> scale;
    std::vector<float> err;
};

class NativeMlp {
public:
    /// Reads \p path (the flow's weight file) and checks it against the network's contract: input \p inputDim, \p outputs
    /// output units (one per tree node), float32 ReLU hidden layers, a sigmoid output layer.
    [[nodiscard]] bool Load(const std::string& path, std::size_t inputDim, std::size_t outputs, std::string& err) {
        std::ifstream in(path, std::ios::binary);
        if (!in) {
            err = "cannot open weight file " + path;
            return false;
        }
        const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        if (!LoadFromBytes(bytes.data(), bytes.size(), inputDim, outputs, err)) {
            err = path + ": " + err;
            return false;
        }
        return true;
    }

    /// Transactional: the layers are parsed into a local list and replace this network's only when the whole file is valid, so
    /// a failed load leaves a loaded network exactly as it was (fix 2026-11-16: a failed load used to leave the hidden layers
    /// of the rejected file in place, and the next Logit() read a hidden layer as the output layer).
    [[nodiscard]] bool LoadFromBytes(const std::uint8_t* data, std::size_t size, std::size_t inputDim, std::size_t outputs,
                                     std::string& err) {
        std::vector<MlpLayer> layers;
        std::size_t at = 0;
        const auto take = [&](void* dst, std::size_t n) {
            if (n > size - at) return false;
            std::memcpy(dst, data + at, n);
            at += n;
            return true;
        };
        char magic[8] = {};
        std::uint32_t version = 0;
        std::uint32_t count = 0;
        if (size < 16 || !take(magic, 8) || std::memcmp(magic, kMlpMagic, 8) != 0) {
            err = "not an X125MLP1 weight file";
            return false;
        }
        if (!take(&version, 4) || version != kMlpVersion || !take(&count, 4) || count < 2 || count > 16) {
            err = "bad version or layer count";
            return false;
        }
        std::size_t widest = inputDim;
        for (std::uint32_t l = 0; l < count; ++l) {
            MlpLayer L;
            std::uint32_t type = 0;
            std::uint32_t act = 0;
            if (!take(&L.in, 4) || !take(&L.out, 4) || !take(&type, 4) || !take(&act, 4) || type > 2 || act > 2 ||
                L.in == 0 || L.out == 0 || L.in > (1u << 20) || L.out > (1u << 24)) {
                err = "bad layer header " + std::to_string(l);
                return false;
            }
            L.type = static_cast<WeightType>(type);
            L.act = static_cast<Activation>(act);
            const std::size_t n = static_cast<std::size_t>(L.in) * L.out;
            bool ok = true;
            if (L.type == WeightType::F32) {
                L.wf.resize(n);
                ok = take(L.wf.data(), n * sizeof(float));
            } else if (L.type == WeightType::F16) {
                L.wh.resize(n);
                ok = take(L.wh.data(), n * sizeof(std::uint16_t));
            } else {
                L.wq.resize(n);
                ok = take(L.wq.data(), n);
            }
            L.bias.resize(L.out);
            ok = ok && take(L.bias.data(), L.out * sizeof(float));
            L.scale.assign(L.out, 1.0f);
            if (L.type == WeightType::I8) ok = ok && take(L.scale.data(), L.out * sizeof(float));
            L.err.resize(L.out);
            ok = ok && take(L.err.data(), L.out * sizeof(float));
            if (!ok) {
                err = "truncated layer " + std::to_string(l);
                return false;
            }
            const bool last = (l + 1 == count);
            const std::size_t want = (l == 0) ? inputDim : layers.back().out;
            if (L.in != want) {
                err = "layer " + std::to_string(l) + " takes " + std::to_string(L.in) + " inputs, expected " + std::to_string(want);
                return false;
            }
            if (!last && (L.type != WeightType::F32 || L.act != Activation::Relu)) {
                err = "hidden layer " + std::to_string(l) + " must be float32 with ReLU (the margin rule needs exact hidden values)";
                return false;
            }
            if (last && (L.act != Activation::Sigmoid || L.out != outputs)) {
                err = "the output layer must be a sigmoid with one unit per tree node (" + std::to_string(outputs) + ")";
                return false;
            }
            for (std::size_t k = 0; k < L.out; ++k) {
                if (!std::isfinite(L.bias[k]) || !std::isfinite(L.scale[k]) || !(L.err[k] >= 0.0f) || !std::isfinite(L.err[k])) {
                    err = "layer " + std::to_string(l) + " has a non-finite bias, step or error";
                    return false;
                }
            }
            if (!last) widest = std::max<std::size_t>(widest, L.out);
            layers.push_back(std::move(L));
        }
        if (at != size) {
            err = "trailing bytes after the last layer";
            return false;
        }
        layers_ = std::move(layers);
        in_.assign(inputDim, 0.0f);
        a_.assign(widest, 0.0f);
        b_.assign(widest, 0.0f);
        h_ = nullptr;
        return true;
    }

    /// The input features of the next Hidden() call.
    [[nodiscard]] float* Features() noexcept { return in_.data(); }

    /// The hidden layers on Features() (float32, ReLU); keeps the last hidden activation and its L1 norm. Allocates nothing.
    void Hidden() noexcept {
        const float* cur = in_.data();
        float* dst = a_.data();
        for (std::size_t l = 0; l + 1 < layers_.size(); ++l) {
            const MlpLayer& L = layers_[l];
            for (std::size_t o = 0; o < L.out; ++o) {
                const float z = DotF32(L.wf.data() + o * L.in, cur, L.in) + L.bias[o];
                dst[o] = z > 0.0f ? z : 0.0f;
            }
            cur = dst;
            dst = (dst == a_.data()) ? b_.data() : a_.data();
        }
        h_ = cur;
        const std::size_t n = layers_.back().in;
        float s = 0.0f;
        for (std::size_t i = 0; i < n; ++i) s += h_[i]; // ReLU outputs are >= 0, so the sum is the L1 norm
        hNorm1_ = s;
    }

    /// Output unit k's logit from the last Hidden() call (only this row of the output layer is read).
    [[nodiscard]] float Logit(std::size_t k) const noexcept {
        const MlpLayer& L = layers_.back();
        const std::size_t off = k * L.in;
        switch (L.type) {
        case WeightType::F16: return DotF16(L.wh.data() + off, h_, L.in) + L.bias[k];
        case WeightType::I8: return DotI8(L.wq.data() + off, h_, L.in) * L.scale[k] + L.bias[k];
        default: return DotF32(L.wf.data() + off, h_, L.in) + L.bias[k];
        }
    }

    /// The bound on |Logit(k) - the float32 network's logit| for the last Hidden() call.
    [[nodiscard]] float Margin(std::size_t k, float logit) const noexcept {
        return layers_.back().err[k] * hNorm1_ + kSumOrderSlack * (std::fabs(logit) + 1.0f);
    }

    /// Every output probability (sigmoid of every logit): the bench and the self-check only, never the miss path.
    void AllProbs(float* out) const noexcept {
        const std::size_t n = layers_.back().out;
        for (std::size_t k = 0; k < n; ++k) out[k] = 1.0f / (1.0f + std::exp(-Logit(k)));
    }

    [[nodiscard]] WeightType OutputType() const noexcept { return layers_.back().type; }
    [[nodiscard]] std::size_t Outputs() const noexcept { return layers_.empty() ? 0 : layers_.back().out; }
    [[nodiscard]] std::size_t Layers() const noexcept { return layers_.size(); }
    /// Bytes of the output layer's weights (the part a miss streams from memory).
    [[nodiscard]] std::size_t OutputBytes() const noexcept {
        const MlpLayer& L = layers_.back();
        return L.wf.size() * sizeof(float) + L.wh.size() * sizeof(std::uint16_t) + L.wq.size();
    }

private:
    std::vector<MlpLayer> layers_;
    std::vector<float> in_;
    std::vector<float> a_;
    std::vector<float> b_;
    const float* h_ = nullptr;
    float hNorm1_ = 0.0f;
};

/// Counts of one lazy walk.
struct LazyCounts {
    std::size_t visited = 0; ///< tested nodes = output units evaluated
    std::size_t unsure = 0;  ///< tested nodes whose logit lay within the margin of logit(tau) (kept, conservatively)
};

/// Idea 100's walk on the native network after Hidden(): a node's logit is computed only when the walk tests it; a node is
/// kept when logit + margin >= thr (thr = LogitThreshold(tau)). \p tested (nodes bytes) and \p keptGroup (groupCount bytes) are
/// overwritten. Allocates nothing.
inline LazyCounts LazyWalk(const NativeMlp& mlp, float thr, std::size_t nodes, const std::int32_t* left, const std::int32_t* right,
                           const std::int32_t* group, std::uint8_t* tested, std::uint8_t* keptGroup,
                           std::size_t groupCount) noexcept {
    std::fill_n(tested, nodes, std::uint8_t{ 0 });
    std::fill_n(keptGroup, groupCount, std::uint8_t{ 0 });
    tested[0] = 1;
    LazyCounts c;
    for (std::size_t k = 0; k < nodes; ++k) {
        if (tested[k] == 0) continue;
        ++c.visited;
        const float z = mlp.Logit(k);
        const float m = mlp.Margin(k, z);
        const bool ok = z + m >= thr;
        if (ok && z - m < thr) ++c.unsure;
        if (left[k] < 0) {
            if (ok) keptGroup[static_cast<std::size_t>(group[k])] = 1;
        } else if (ok) {
            tested[static_cast<std::size_t>(left[k])] = 1;
            tested[static_cast<std::size_t>(right[k])] = 1;
        }
    }
    return c;
}

} // namespace nosp::x125
