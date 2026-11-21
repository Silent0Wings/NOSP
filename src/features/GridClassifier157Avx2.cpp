// Winner 157: the AVX2 + FMA forward pass (port of winning_ideas/157_grid_classifier_offset_bins/cpp/src/x157_avx2.cpp,
// read only). Every weight matrix is stored transposed and padded, [in][outPad], so one input lane is broadcast against a
// contiguous row of outputs. The bin head is stored as 21 blocks: a decision reads only the picked normal's K rows.
#include "nosp/features/GridClassifier157.hpp"

#include <immintrin.h>
#include <intrin.h>

#include <algorithm>
#include <cstring>

namespace nosp::features::grid157 {

namespace {

constexpr std::size_t Pad8(std::size_t n) { return (n + 7) / 8 * 8; }

// exp(x), Cephes-style: range reduction by ln 2, degree-5 polynomial. About 1e-7 relative.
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

// y[0..outPad) = b + sum_i x[i] * wt[i][.]; four accumulators of 8 lanes per pass.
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
    const __m256 one = _mm256_set1_ps(1.0f);
    for (std::size_t o = 0; o < nPad; o += 8) {
        const __m256 z = _mm256_loadu_ps(v + o);
        const __m256 s = _mm256_div_ps(one, _mm256_add_ps(one, Exp256(_mm256_sub_ps(_mm256_setzero_ps(), z))));
        _mm256_storeu_ps(v + o, _mm256_mul_ps(z, s));
    }
}

// The argmax rule of numpy and of the winner's tool: the lowest index on a tie.
int ArgMax(const float* v, int n) {
    int best = 0;
    for (int i = 1; i < n; ++i)
        if (v[i] > v[best]) best = i;
    return best;
}

// rowMajor [out][in] -> dst [inPad][outPad] (zero padded by the caller).
void Transpose(const float* rowMajor, std::size_t out, std::size_t in, std::size_t outPad, float* dst) {
    for (std::size_t o = 0; o < out; ++o)
        for (std::size_t i = 0; i < in; ++i) dst[i * outPad + o] = rowMajor[o * in + i];
}

} // namespace

bool CpuHasAvx2Fma() noexcept {
    int r[4];
    __cpuid(r, 1);
    const bool fma = (r[2] >> 12) & 1, osxsave = (r[2] >> 27) & 1, avx = (r[2] >> 28) & 1;
    if (!(fma && osxsave && avx)) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false; // the OS saves the YMM state
    __cpuidex(r, 7, 0);
    return (r[1] >> 5) & 1;
}

Avx2Net::Avx2Net(const Weights& w) : in_(w.in), hid_(Pad8(w.hidden)), bins_(w.bins) {
    const std::size_t h = w.hidden;
    w1t_.assign(in_ * hid_, 0.0f);
    w2t_.assign(hid_ * hid_, 0.0f);
    wlt_.assign(hid_ * kLogits, 0.0f);
    wbt_.assign(std::size_t{ kClasses } * hid_ * kMaxBins, 0.0f);
    Transpose(w.w1.data(), h, in_, hid_, w1t_.data());
    Transpose(w.w2.data(), h, h, hid_, w2t_.data());
    Transpose(w.wl.data(), kClasses, h, kLogits, wlt_.data());
    for (int c = 0; c < kClasses; ++c)
        Transpose(w.wb.data() + std::size_t(c) * bins_ * h, bins_, h, kMaxBins,
                  wbt_.data() + std::size_t(c) * hid_ * kMaxBins);
    b1_.assign(hid_, 0.0f);
    b2_.assign(hid_, 0.0f);
    bl_.assign(kLogits, 0.0f);
    bb_.assign(std::size_t{ kClasses } * kMaxBins, 0.0f);
    std::copy(w.b1.begin(), w.b1.end(), b1_.begin());
    std::copy(w.b2.begin(), w.b2.end(), b2_.begin());
    std::copy(w.bl.begin(), w.bl.end(), bl_.begin());
    for (int c = 0; c < kClasses; ++c)
        std::copy(w.bb.begin() + std::size_t(c) * bins_, w.bb.begin() + std::size_t(c + 1) * bins_,
                  bb_.begin() + std::size_t(c) * kMaxBins);
    h1_.assign(hid_, 0.0f);
    h2_.assign(hid_, 0.0f);
}

std::size_t Avx2Net::Bytes() const noexcept {
    const std::size_t floats = w1t_.size() + w2t_.size() + wlt_.size() + wbt_.size() + b1_.size() + b2_.size() +
                               bl_.size() + bb_.size() + h1_.size() + h2_.size();
    return floats * sizeof(float);
}

void Avx2Net::Forward(const float* x, Output& out) {
    Dense(w1t_.data(), b1_.data(), x, in_, hid_, h1_.data());
    SiluInPlace(h1_.data(), hid_);
    Dense(w2t_.data(), b2_.data(), h1_.data(), hid_, hid_, h2_.data());
    SiluInPlace(h2_.data(), hid_);
    Dense(wlt_.data(), bl_.data(), h2_.data(), hid_, kLogits, out.logits);
    out.cls = ArgMax(out.logits, kClasses);
    // Only the picked normal's K bin logits are computed.
    Dense(wbt_.data() + std::size_t(out.cls) * hid_ * kMaxBins, bb_.data() + std::size_t(out.cls) * kMaxBins,
          h2_.data(), hid_, kMaxBins, out.binRow);
    out.bin = ArgMax(out.binRow, static_cast<int>(bins_));
}

} // namespace nosp::features::grid157
