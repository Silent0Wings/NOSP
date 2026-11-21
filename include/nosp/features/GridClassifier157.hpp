// Winner 157 (grid classifier with offset bins): the native per-view decision, as the winner runs it.
// Shared by the feature (src/features/Feature157GridClassifier.cpp) and its same-answers check
// (tests/features/same_answers_157.cpp).
//
// One decision = the 30 view features from the camera pose (idea 16's encoder), the two-layer SiLU network
// (128 wide, 21 normal logits, then the 25 offset-bin logits of the picked normal only), the argmax normal and the
// argmax bin; the bin's grid offset t picks the plane d = lo + t (hi - lo) of that normal (the family's sweep).
// Backends: AVX2 + FMA (GridClassifier157Avx2.cpp) when the CPU has them, else the portable scalar path.
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features::grid157 {

inline constexpr int kClasses = 21;   ///< the family-3 icosphere normals (level 1)
inline constexpr int kFeatures = 30;  ///< idea 16's view features
inline constexpr int kBins = 25;      ///< offset bins per normal (the family's offset count)
inline constexpr int kMaxBins = 32;   ///< the bin row is padded to 32 lanes
inline constexpr int kLogits = 24;    ///< the normal logits are padded to 24 lanes

/// The offset_bins network of the winner's full run (X157MLP1 file, row-major [out][in] float32).
struct Weights {
    std::uint32_t in = 0, hidden = 0, classes = 0, bins = 0;
    float tLo = 0.02f, tHi = 0.98f;
    std::vector<float> w1, b1, w2, b2, wl, bl, wb, bb; ///< wb: [classes * bins][hidden], normal-major
};

/// Reads an X157MLP1 file and checks its sha256 (64 lowercase hex characters) before parsing. False with \p error
/// when the file is missing, has another sha256, or is malformed.
[[nodiscard]] bool LoadWeights(const std::string& path, const std::string& expectedSha256, Weights& out,
                               std::string& error);

/// The bunny's scene descriptors (the winner's scene.f64: 21 float64): target (the AABB centre every view looks
/// at), up, centroid, extents, covariance xx yy zz xy xz yz, and the PCA axis.
struct SceneDescriptor {
    double target[3]{}, up[3]{}, centroid[3]{}, extents[3]{}, cov[6]{}, axis[3]{};
};
[[nodiscard]] bool LoadSceneDescriptor(const std::string& path, SceneDescriptor& out, std::string& error);

/// The 30 view features of one camera: position (x, y, z) and the vertical field of view in degrees, with the
/// scene's target and up (idea 16's encode_features, float32; the same arithmetic as the winner's native tool).
void BuildFeatures(const SceneDescriptor& scene, float px, float py, float pz, float fovDeg, float* f);

/// The logits and the decision of one call.
struct Output {
    float logits[kLogits]{};
    float binRow[kMaxBins]{};
    int cls = 0; ///< the picked normal (argmax of the normal logits, lowest index on a tie)
    int bin = 0; ///< the picked bin (argmax of that normal's bin logits)
};

/// Portable float32 path (no intrinsics). Used without AVX2 + FMA, and when forced.
class ScalarNet {
public:
    explicit ScalarNet(const Weights& w);
    void Forward(const float* x, Output& out);

private:
    const Weights* w_;
    std::vector<float> h1_, h2_;
};

/// AVX2 + FMA path (GridClassifier157Avx2.cpp). Construct only when CpuHasAvx2Fma() is true.
class Avx2Net {
public:
    explicit Avx2Net(const Weights& w);
    void Forward(const float* x, Output& out);
    /// Bytes of the padded, transposed copy this path keeps.
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    std::size_t in_, hid_, bins_;
    std::vector<float> w1t_, w2t_, wlt_, wbt_, b1_, b2_, bl_, bb_, h1_, h2_;
};

/// True when the CPU has AVX2, FMA and the OS saves the YMM state.
[[nodiscard]] bool CpuHasAvx2Fma() noexcept;

/// The network of one loaded weights file: AVX2 when the CPU has it (and \p forceScalar is false), else scalar.
class Network {
public:
    Network(Weights weights, bool forceScalar);
    void Forward(const float* x, Output& out);
    [[nodiscard]] bool UsesAvx2() const noexcept { return avx2_ != nullptr; }
    [[nodiscard]] const Weights& weights() const noexcept { return weights_; }
    /// Bytes this network keeps beyond the weights file's own (the padded copy, the scalar scratch).
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    Weights weights_;
    std::unique_ptr<Avx2Net> avx2_;
    std::unique_ptr<ScalarNet> scalar_;
};

/// The offset grid the winner's decode uses: tLo + (tHi - tLo) * k / (bins - 1), k = 0 .. bins - 1 (as float).
[[nodiscard]] float OffsetGrid(const Weights& w, int bin) noexcept;

} // namespace nosp::features::grid157
