// Winner 125 as a runnable feature (batch 2, owner 2026-11-21): the pure pieces of the occlusion live cache, header-only.
//   CameraFeatures  idea 100's camera features for one pose: unit direction (camera - rig), log(|camera - rig| / unit radius), 1.
//   BallCache       the ball cache of one live arm: a slot holds the draw ranges of the camera where it was filled and the ball
//                   inside which they stay valid; a hit is a camera inside a stored ball; a miss takes a free slot or the LRU one.
//   FillRanges      the kept cells' draw ranges over the FIXED per-group index ranges of the one shared mesh (no index rebuild).
//   NativeMlp       idea 100's camera network read from the winner's weight file (X125MLP1: float32, float16 or int8 output layer,
//                   float32 ReLU hidden layers), evaluated with AVX2 on the CPU; the output layer is LAZY (only the units the walk
//                   tests are computed). Unsure nodes (inside the reduced-precision margin) are kept, never dropped.
//   LazyWalk        idea 100's walk: a tested node at or above tau tests its children, a tested leaf keeps its group.
// The rules are the winner's (winning_ideas/125_occlusion_live_cache_rebuilt/cpp/src/x125_*.hpp), copied and cleaned; nothing
// is included from winning_ideas or playground. Read-only inputs are read by the feature (src/features/Feature125LiveCache.cpp).
#pragma once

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

#if defined(_MSC_VER) && defined(_M_X64)
#include <immintrin.h>
#include <intrin.h>
#define NOSP_LIVE125_AVX2 1
#else
#define NOSP_LIVE125_AVX2 0
#endif

namespace nosp::features::live125 {

inline constexpr std::size_t kFeatureDim = 5;     ///< camera features per pose
inline constexpr float kSumOrderSlack = 1e-5f;    ///< relative slack for the float32 summation order
inline constexpr char kMlpMagic[8] = { 'X', '1', '2', '5', 'M', 'L', 'P', '1' };
inline constexpr std::uint32_t kMlpVersion = 1;

/// The five camera features of one pose. False when the camera is at the rig centre or the unit radius is not positive.
inline bool CameraFeatures(double cx, double cy, double cz, double rx, double ry, double rz, double unitRadius,
                           float* out) noexcept {
    const double dx = cx - rx;
    const double dy = cy - ry;
    const double dz = cz - rz;
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(r > 0.0) || !(unitRadius > 0.0)) return false;
    out[0] = static_cast<float>(dx / r);
    out[1] = static_cast<float>(dy / r);
    out[2] = static_cast<float>(dz / r);
    out[3] = static_cast<float>(std::log(r / unitRadius));
    out[4] = 1.0f;
    return true;
}

/// The live ball around a camera (idea 99's rule, live radius scale 1): 2 x distance x sin(covering / 2) x (1 + margin).
inline double BallRadius(double distanceToRig, double coveringRadiusRad, double margin) noexcept {
    return 2.0 * distanceToRig * std::sin(0.5 * coveringRadiusRad) * (1.0 + margin);
}

/// The hit rule: the point lies inside the closed ball.
inline bool BallHolds(double cx, double cy, double cz, double radius, double x, double y, double z) noexcept {
    const double dx = x - cx;
    const double dy = y - cy;
    const double dz = z - cz;
    return dx * dx + dy * dy + dz * dz <= radius * radius;
}

/// One group's slice of the one shared index list (indices, not triangles) and its triangle count.
struct GroupSpan {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
};

/// The ball cache of one live arm. Storage is reserved in the constructor; Find, Victim, Store and the table accessors allocate
/// nothing.
class BallCache {
public:
    BallCache(std::size_t slots, std::size_t groupStride)
        : slots_(slots),
          stride_(groupStride),
          used_(slots, 0),
          cx_(slots, 0.0),
          cy_(slots, 0.0),
          cz_(slots, 0.0),
          radius_(slots, 0.0),
          ranges_(slots, 0),
          keptCells_(slots, 0),
          keptTriangles_(slots, 0),
          lastUse_(slots, 0),
          counts_(slots * groupStride, 0),
          offsets_(slots * groupStride, nullptr) {}

    /// A used slot whose ball holds the point (touched: most recent), or -1. \p hint (the slot drawn last) is tested first.
    [[nodiscard]] int Find(double x, double y, double z, int hint) noexcept {
        if (hint >= 0 && static_cast<std::size_t>(hint) < slots_) {
            const auto h = static_cast<std::size_t>(hint);
            if (used_[h] != 0 && BallHolds(cx_[h], cy_[h], cz_[h], radius_[h], x, y, z)) {
                lastUse_[h] = ++tick_;
                return hint;
            }
        }
        for (std::size_t s = 0; s < slots_; ++s) {
            if (used_[s] != 0 && BallHolds(cx_[s], cy_[s], cz_[s], radius_[s], x, y, z)) {
                lastUse_[s] = ++tick_;
                return static_cast<int>(s);
            }
        }
        return -1;
    }

    /// The first unused slot, else the least recently used one.
    [[nodiscard]] int Victim() const noexcept {
        if (slots_ == 0) return -1;
        std::size_t best = 0;
        for (std::size_t s = 0; s < slots_; ++s) {
            if (used_[s] == 0) return static_cast<int>(s);
            if (lastUse_[s] < lastUse_[best]) best = s;
        }
        return static_cast<int>(best);
    }

    void Store(int s, double x, double y, double z, double radius, int ranges, std::size_t keptCells,
               std::size_t keptTriangles) noexcept {
        const auto i = static_cast<std::size_t>(s);
        used_[i] = 1;
        cx_[i] = x;
        cy_[i] = y;
        cz_[i] = z;
        radius_[i] = radius;
        ranges_[i] = ranges;
        keptCells_[i] = keptCells;
        keptTriangles_[i] = keptTriangles;
        lastUse_[i] = ++tick_;
    }

    [[nodiscard]] int* Counts(int s) noexcept { return counts_.data() + static_cast<std::size_t>(s) * stride_; }
    [[nodiscard]] const void** Offsets(int s) noexcept { return offsets_.data() + static_cast<std::size_t>(s) * stride_; }
    [[nodiscard]] const int* CountsOf(int s) const noexcept { return counts_.data() + static_cast<std::size_t>(s) * stride_; }
    [[nodiscard]] const void* const* OffsetsOf(int s) const noexcept {
        return offsets_.data() + static_cast<std::size_t>(s) * stride_;
    }
    [[nodiscard]] int RangesOf(int s) const noexcept { return ranges_[static_cast<std::size_t>(s)]; }
    [[nodiscard]] std::size_t KeptCellsOf(int s) const noexcept { return keptCells_[static_cast<std::size_t>(s)]; }
    [[nodiscard]] std::size_t KeptTrianglesOf(int s) const noexcept { return keptTriangles_[static_cast<std::size_t>(s)]; }
    [[nodiscard]] std::size_t Slots() const noexcept { return slots_; }

    /// DEBUG VIEW (read only): a slot's ball (its centre and radius) and whether it is in use.
    struct BallView {
        double x = 0.0, y = 0.0, z = 0.0, radius = 0.0;
        bool used = false;
    };
    [[nodiscard]] BallView BallOf(int s) const noexcept {
        const auto i = static_cast<std::size_t>(s);
        return BallView{ cx_[i], cy_[i], cz_[i], radius_[i], used_[i] != 0 };
    }

    /// Empties the cache (a new mesh or a new run starts with no slot).
    void Clear() noexcept {
        std::fill(used_.begin(), used_.end(), std::uint8_t{ 0 });
        tick_ = 0;
    }

    /// Bytes this cache holds.
    [[nodiscard]] std::size_t Bytes() const noexcept {
        return counts_.size() * sizeof(int) + offsets_.size() * sizeof(const void*) + slots_ * 64;
    }

private:
    std::size_t slots_;
    std::size_t stride_;
    std::vector<std::uint8_t> used_;
    std::vector<double> cx_, cy_, cz_, radius_;
    std::vector<int> ranges_;
    std::vector<std::size_t> keptCells_, keptTriangles_;
    std::vector<std::uint64_t> lastUse_;
    std::vector<int> counts_;
    std::vector<const void*> offsets_;
    std::uint64_t tick_ = 0;
};

/// The draw ranges of a per-cell mask: the index ranges of the groups with keep[g] != 0, in draw order, adjacent ranges merged.
/// Writes range i to counts[i] and offsets[i] (byte offset into the element buffer); returns the number of ranges. Writes by index
/// only. \p keptCells and \p keptTriangles receive the number of kept groups and of their triangles.
inline int FillRanges(const std::uint8_t* keep, const GroupSpan* groups, std::size_t groupCount, int* counts, const void** offsets,
                      std::size_t& keptCells, std::size_t& keptTriangles) noexcept {
    int n = 0;
    keptCells = 0;
    keptTriangles = 0;
    bool open = false;
    std::uint32_t runFirst = 0;
    std::uint32_t runCount = 0;
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (keep[g] == 0) continue;
        const GroupSpan& r = groups[g];
        ++keptCells;
        keptTriangles += r.indexCount / 3;
        if (open && runFirst + runCount == r.firstIndex) {
            runCount += r.indexCount;
            continue;
        }
        if (open) {
            counts[n] = static_cast<int>(runCount);
            offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
            ++n;
        }
        runFirst = r.firstIndex;
        runCount = r.indexCount;
        open = true;
    }
    if (open) {
        counts[n] = static_cast<int>(runCount);
        offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
        ++n;
    }
    return n;
}

/// True when the CPU and the OS support AVX2, FMA and F16C (the instructions of the vector path).
inline bool CpuHasAvx2FmaF16c() noexcept {
#if NOSP_LIVE125_AVX2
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

#if NOSP_LIVE125_AVX2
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

/// dot(w, x) over n float32 values.
inline float DotF32(const float* w, const float* x, std::size_t n) noexcept {
    std::size_t i = 0;
    float s = 0.0f;
#if NOSP_LIVE125_AVX2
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
#if NOSP_LIVE125_AVX2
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
    for (; i < n; ++i) {
        // scalar half -> float for the tail (the same rounding as F16C)
        std::uint32_t h = w[i];
        const std::uint32_t sign = (h & 0x8000u) << 16;
        std::uint32_t e = (h >> 10) & 0x1Fu;
        std::uint32_t m = h & 0x3FFu;
        std::uint32_t bits = 0;
        if (e == 0) {
            if (m == 0) {
                bits = sign;
            } else {
                e = 127 - 15 + 1; // subnormal: normalise the mantissa, as HalfToFloat does
                while ((m & 0x400u) == 0) {
                    m <<= 1;
                    --e;
                }
                m &= 0x3FFu;
                bits = sign | (e << 23) | (m << 13);
            }
        } else if (e == 31) {
            bits = sign | 0x7F800000u | (m << 13);
        } else {
            bits = sign | ((e + 127 - 15) << 23) | (m << 13);
        }
        float f = 0.0f;
        std::memcpy(&f, &bits, sizeof f);
        s += f * x[i];
    }
    return s;
}

/// dot(int8 w, x) over n values (float32 accumulation; the row scale is applied by the caller).
inline float DotI8(const std::int8_t* w, const float* x, std::size_t n) noexcept {
    std::size_t i = 0;
    float s = 0.0f;
#if NOSP_LIVE125_AVX2
    __m256 a0 = _mm256_setzero_ps();
    for (; i + 8 <= n; i += 8) {
        const __m128i w8 = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(w + i));
        a0 = _mm256_fmadd_ps(_mm256_cvtepi32_ps(_mm256_cvtepi8_epi32(w8)), _mm256_loadu_ps(x + i), a0);
    }
    s = HSum256(a0);
#endif
    for (; i < n; ++i) s += static_cast<float>(w[i]) * x[i];
    return s;
}

/// logit(tau) = log(tau / (1 - tau)): sigmoid(z) >= tau  <=>  z >= logit(tau). -inf for tau <= 0, +inf for tau >= 1.
inline float LogitThreshold(double tau) noexcept {
    if (!(tau > 0.0)) return -std::numeric_limits<float>::infinity();
    if (!(tau < 1.0)) return std::numeric_limits<float>::infinity();
    return static_cast<float>(std::log(tau) - std::log1p(-tau));
}

/// The camera network of one tier: the winner's weight file, read as written by its weights stage (X125MLP1, little endian):
/// "X125MLP1", u32 version, u32 layers; per layer u32 in, u32 out, u32 type (0 f32, 1 f16, 2 i8), u32 activation (1 relu,
/// 2 sigmoid), the weights (out x in row-major), f32 bias[out], f32 scale[out] (i8 only), f32 err[out] (largest weight error
/// of each row). Hidden layers are float32 ReLU; the output layer is one sigmoid unit per tree node.
class NativeMlp {
public:
    /// Reads and checks \p path. False with \p err on any failure (the file is then not used).
    [[nodiscard]] bool Load(const std::string& path, std::size_t inputDim, std::size_t outputs, std::string& err) {
        std::ifstream in(path, std::ios::binary);
        if (!in) {
            err = "cannot open weight file " + path;
            return false;
        }
        const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
        std::vector<Layer> layers;
        std::size_t at = 0;
        const auto take = [&](void* dst, std::size_t n) {
            if (n > bytes.size() - at) return false;
            std::memcpy(dst, bytes.data() + at, n);
            at += n;
            return true;
        };
        char magic[8] = {};
        std::uint32_t version = 0;
        std::uint32_t count = 0;
        if (bytes.size() < 16 || !take(magic, 8) || std::memcmp(magic, kMlpMagic, 8) != 0) {
            err = path + ": not an X125MLP1 weight file";
            return false;
        }
        if (!take(&version, 4) || version != kMlpVersion || !take(&count, 4) || count < 2 || count > 16) {
            err = path + ": bad version or layer count";
            return false;
        }
        std::size_t want = inputDim;
        for (std::uint32_t l = 0; l < count; ++l) {
            Layer L;
            std::uint32_t type = 0;
            std::uint32_t act = 0;
            if (!take(&L.in, 4) || !take(&L.out, 4) || !take(&type, 4) || !take(&act, 4) || type > 2 || act > 2 || L.in == 0 ||
                L.out == 0 || L.in > (1u << 20) || L.out > (1u << 24)) {
                err = path + ": bad layer header " + std::to_string(l);
                return false;
            }
            L.type = type;
            const std::size_t n = static_cast<std::size_t>(L.in) * L.out;
            bool ok = true;
            if (type == 0) {
                L.wf.resize(n);
                ok = take(L.wf.data(), n * sizeof(float));
            } else if (type == 1) {
                L.wh.resize(n);
                ok = take(L.wh.data(), n * sizeof(std::uint16_t));
            } else {
                L.wq.resize(n);
                ok = take(L.wq.data(), n);
            }
            L.bias.resize(L.out);
            L.scale.assign(L.out, 1.0f);
            L.err.resize(L.out);
            ok = ok && take(L.bias.data(), L.out * sizeof(float));
            if (type == 2) ok = ok && take(L.scale.data(), L.out * sizeof(float));
            ok = ok && take(L.err.data(), L.out * sizeof(float));
            if (!ok) {
                err = path + ": truncated layer " + std::to_string(l);
                return false;
            }
            const bool last = (l + 1 == count);
            if (L.in != want) {
                err = path + ": layer " + std::to_string(l) + " takes " + std::to_string(L.in) + " inputs, expected " +
                      std::to_string(want);
                return false;
            }
            if (!last && (type != 0 || act != 1)) {
                err = path + ": hidden layer " + std::to_string(l) + " must be float32 with ReLU";
                return false;
            }
            if (last && (act != 2 || L.out != outputs)) {
                err = path + ": the output layer must be a sigmoid with one unit per tree node (" + std::to_string(outputs) + ")";
                return false;
            }
            for (std::size_t k = 0; k < L.out; ++k) {
                if (!std::isfinite(L.bias[k]) || !std::isfinite(L.scale[k]) || !(L.err[k] >= 0.0f) || !std::isfinite(L.err[k])) {
                    err = path + ": layer " + std::to_string(l) + " has a non-finite bias, step or error";
                    return false;
                }
            }
            want = L.out;
            layers.push_back(std::move(L));
        }
        if (at != bytes.size()) {
            err = path + ": trailing bytes after the last layer";
            return false;
        }
        std::size_t widest = inputDim;
        for (const Layer& L : layers) widest = std::max<std::size_t>(widest, L.out);
        layers_ = std::move(layers);
        in_.assign(inputDim, 0.0f);
        a_.assign(widest, 0.0f);
        b_.assign(widest, 0.0f);
        h_ = nullptr;
        return true;
    }

    [[nodiscard]] float* Features() noexcept { return in_.data(); }

    /// The hidden layers on Features() (float32, ReLU). Keeps the last hidden activation and its L1 norm. Allocates nothing.
    void Hidden() noexcept {
        const float* cur = in_.data();
        float* dst = a_.data();
        for (std::size_t l = 0; l + 1 < layers_.size(); ++l) {
            const Layer& L = layers_[l];
            for (std::size_t o = 0; o < L.out; ++o) {
                const float z = DotF32(L.wf.data() + o * L.in, cur, L.in) + L.bias[o];
                dst[o] = z > 0.0f ? z : 0.0f;
            }
            cur = dst;
            dst = (dst == a_.data()) ? b_.data() : a_.data();
        }
        h_ = cur;
        float s = 0.0f;
        const std::size_t n = layers_.back().in;
        for (std::size_t i = 0; i < n; ++i) s += h_[i]; // ReLU outputs are >= 0: the sum is the L1 norm
        hNorm1_ = s;
    }

    /// Output unit k's logit from the last Hidden() call.
    [[nodiscard]] float Logit(std::size_t k) const noexcept {
        const Layer& L = layers_.back();
        const std::size_t off = k * L.in;
        switch (L.type) {
        case 1: return DotF16(L.wh.data() + off, h_, L.in) + L.bias[k];
        case 2: return DotI8(L.wq.data() + off, h_, L.in) * L.scale[k] + L.bias[k];
        default: return DotF32(L.wf.data() + off, h_, L.in) + L.bias[k];
        }
    }

    /// Bound on |Logit(k) - the float32 network's logit| for the last Hidden() call.
    [[nodiscard]] float Margin(std::size_t k, float logit) const noexcept {
        return layers_.back().err[k] * hNorm1_ + kSumOrderSlack * (std::fabs(logit) + 1.0f);
    }

    /// The weight type of the output layer: 0 f32, 1 f16, 2 i8.
    [[nodiscard]] std::uint32_t OutputType() const noexcept { return layers_.back().type; }

    /// Bytes this network holds (weights, biases, steps, errors, buffers).
    [[nodiscard]] std::size_t Bytes() const noexcept {
        std::size_t b = (in_.size() + a_.size() + b_.size()) * sizeof(float);
        for (const Layer& L : layers_) {
            b += L.wf.size() * sizeof(float) + L.wh.size() * sizeof(std::uint16_t) + L.wq.size() +
                 (L.bias.size() + L.scale.size() + L.err.size()) * sizeof(float);
        }
        return b;
    }

private:
    struct Layer {
        std::uint32_t in = 0;
        std::uint32_t out = 0;
        std::uint32_t type = 0;
        std::vector<float> wf;
        std::vector<std::uint16_t> wh;
        std::vector<std::int8_t> wq;
        std::vector<float> bias, scale, err;
    };
    std::vector<Layer> layers_;
    std::vector<float> in_, a_, b_;
    const float* h_ = nullptr;
    float hNorm1_ = 0.0f;
};

/// Counts of one lazy walk.
struct LazyCounts {
    std::size_t visited = 0; ///< tested nodes = output units evaluated
    std::size_t unsure = 0;  ///< tested nodes inside the margin of logit(tau) (kept, conservatively)
};

/// Idea 100's walk on the network after Hidden(): a node's logit is computed only when the walk tests it, and a node is kept when
/// logit + margin >= thr (thr = LogitThreshold(tau)). \p tested (nodes bytes) and \p keptGroup (groupCount bytes) are overwritten.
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

} // namespace nosp::features::live125
