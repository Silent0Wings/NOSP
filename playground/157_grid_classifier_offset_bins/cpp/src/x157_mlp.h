// Idea 157: the offset-bins grid classifier as a native per-view call. Shared by the two translation units:
// nosp_x157_infer.cpp (default instruction set: features, scalar fallback, timing) and x157_avx2.cpp (/arch:AVX2).
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace x157 {

constexpr int kClasses = 21;   // family-3 icosphere normals
constexpr int kFeatures = 30;  // idea 16's view features
constexpr int kMaxBins = 32;   // the bin row is padded to 32 lanes

// X157MLP1 file: row-major [out][in] float32, as torch's Linear.
struct Weights {
    std::uint32_t in = 0, hidden = 0, classes = 0, bins = 0;
    float tLo = 0.0f, tHi = 1.0f;
    std::vector<float> w1, b1, w2, b2, wl, bl, wb, bb;   // wb: [classes * bins][hidden], normal-major
};

// One decision. binRow holds the K bin logits of the picked normal only.
struct Output {
    float logits[24];
    float binRow[kMaxBins];
    int cls = 0, bin = 0;
};

// Lowest index on a tie, as numpy.argmax.
inline int ArgMax(const float* v, int n) {
    int best = 0;
    for (int i = 1; i < n; ++i)
        if (v[i] > v[best]) best = i;
    return best;
}

// Portable float32 path: no intrinsics. The fallback when the CPU has no AVX2 + FMA, or when it is forced.
class ScalarMlp {
public:
    explicit ScalarMlp(const Weights& w);
    void Forward(const float* x, Output& out);

private:
    const Weights& w_;
    std::vector<float> h1_, h2_;
};

// AVX2 + FMA path (x157_avx2.cpp). Construct only when CpuHasAvx2Fma() is true.
class Avx2Mlp {
public:
    explicit Avx2Mlp(const Weights& w);
    void Forward(const float* x, Output& out);

private:
    std::size_t in_, hid_, bins_;
    std::vector<float> w1t_, w2t_, wlt_, wbt_, b1_, b2_, bl_, bb_, h1_, h2_;
};

}  // namespace x157
