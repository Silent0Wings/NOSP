#pragma once

// Idea 140: the per-view network inputs and the two inference engines on the timed path.
// Plan: .ignore/implementation/plan_tiled_light_lists_counted.md, sections 3.2 and 3.4.
//
// Inputs per (view, tile), 7 floats, exactly idea 106's tile_features: unit(eye - light ball centre) (3),
// log(|eye - light ball centre| / region radius) (1), the tile centre u and v in [0, 1] (2), and 1.0. Computed in double and
// cast to float, as numpy does (float64, then astype(float32)). Only the first 4 change per view; the tile columns are
// filled once.
//
// Engines (both write logits, row-major (tiles, lights); the threshold is in logit space, z >= ztau, so no sigmoid runs):
//   OrtNet  ONNX Runtime C++ API, CPU, a fixed input shape (tiles, 7), pre-allocated input and output tensors bound once,
//           an explicit intra-op thread count, inter-op 1, graph optimisation ORT_ENABLE_ALL, one warm session.
//   Mlp     a hand-written float32 MLP (AVX2 + FMA when the CPU has both, else scalar). The first layer is split: its tile
//           part (u, v, 1 and the bias) is folded into one vector per tile at load, so a view costs 4 x H0 multiply-adds for
//           the first layer plus the per-tile hidden and output layers.
//
// MLP weight file (little endian), written by counted_core.write_mlp:
//   char[4] "X14M", int32 version (1), int32 layers, then per layer int32 out, int32 in, float32 W[out][in], float32 b[out].
//   ReLU after every layer but the last. The first layer must have in == 7.

#include <onnxruntime_cxx_api.h>

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::x140 {

constexpr std::size_t kFeatures = 7;
constexpr std::size_t kViewFeatures = 4;

/// The 4 per-view inputs: unit(eye - centre) and log(r / radius). False (the view has no direction) when eye == centre or
/// the radius is not positive.
bool ViewFeatures(const double eye[3], const double centre[3], double radius, double out[4]) noexcept;

/// (tiles, 2) u, v of each tile centre, row-major tiles (t = ty * across + tx), as double.
std::vector<double> TileUV(std::uint32_t width, std::uint32_t height, std::uint32_t tile);

/// Writes the full (tiles, 7) float input of one view into \p out (used by the self-check and the reference forward).
void FillFeatures(const double view[4], std::span<const double> tileUV, std::span<float> out) noexcept;

struct DenseLayer {
    std::size_t out = 0;
    std::size_t in = 0;
    std::vector<float> w; ///< out x in, row-major
    std::vector<float> b; ///< out
};

/// Parses the MLP weight file bytes. False with \p err on a bad magic, version or size.
bool ParseMlp(std::span<const std::uint8_t> bytes, std::vector<DenseLayer>& layers, std::string& err);
bool ReadMlp(const std::string& path, std::vector<DenseLayer>& layers, std::string& err);

/// Plain float forward of one input row (reference for the self-check): ReLU after every layer but the last.
void ReferenceForward(const std::vector<DenseLayer>& layers, std::span<const float> x, std::span<float> out);

/// True when the CPU reports AVX2 and FMA.
[[nodiscard]] bool CpuHasAvx2Fma() noexcept;

class Mlp {
public:
    /// \p layers: the first has in == 7. \p tileUV from TileUV. \p simd false forces the scalar path.
    Mlp(std::vector<DenseLayer> layers, std::span<const double> tileUV, bool simd);

    /// The first layer's view part, from the 4 view inputs (the features phase of the counted path).
    void SetView(const double view[4]) noexcept;
    /// Every tile's logits into Logits() (the inference phase).
    void Run() noexcept;

    [[nodiscard]] const float* Logits() const noexcept { return logits_.data(); }
    [[nodiscard]] std::size_t Outputs() const noexcept { return outputs_; }
    [[nodiscard]] bool Simd() const noexcept { return simd_; }
    [[nodiscard]] std::uint64_t MultiplyAdds() const noexcept { return macs_; }

private:
    struct Packed {
        std::size_t in = 0;     ///< input width (padded to 8, except the folded first layer)
        std::size_t out = 0;    ///< real output width
        std::size_t outPad = 0; ///< output width padded to 8
        bool relu = true;
        std::vector<float> wt;  ///< in x outPad, transposed (column j of W is row j of wt), zero padded
        std::vector<float> b;   ///< outPad, zero padded
    };
    void Dense(const Packed& p, const float* x, float* y) const noexcept;

    bool simd_ = false;
    std::size_t tiles_ = 0;
    std::size_t outputs_ = 0;
    std::size_t h0_ = 0;            ///< first layer width padded to 8
    std::vector<float> w0view_;     ///< 4 x h0_, transposed view part of the first layer
    std::vector<float> tileBias_;   ///< tiles x h0_: the first layer's tile part plus its bias
    std::vector<float> view_;       ///< h0_: the first layer's view part of the current view
    std::vector<Packed> rest_;      ///< the layers after the first
    std::vector<float> bufA_, bufB_;
    std::vector<float> logits_;     ///< tiles x outputs
    std::uint64_t macs_ = 0;
};

class OrtNet {
public:
    /// One warm session over \p path: input "x" (tiles, 7) float, output "logits" (tiles, outputs) float. Throws on a
    /// model whose names or shapes differ.
    OrtNet(Ort::Env& env, const std::string& path, int threads, bool allowSpinning, std::span<const double> tileUV,
           std::size_t outputs);

    void SetView(const double view[4]) noexcept; ///< writes the 4 view columns of every row (the features phase)
    void Run();                                  ///< session Run into the bound output (the inference phase)

    [[nodiscard]] const float* Logits() const noexcept { return logits_.data(); }
    [[nodiscard]] int Threads() const noexcept { return threads_; }

private:
    int threads_ = 1;
    std::size_t tiles_ = 0;
    std::vector<float> input_;
    std::vector<float> logits_;
    std::unique_ptr<Ort::Session> session_;
    Ort::MemoryInfo memInfo_{ nullptr };
    Ort::Value inputValue_{ nullptr };
    Ort::Value outputValue_{ nullptr };
    Ort::RunOptions runOptions_{ nullptr };
};

} // namespace nosp::x140
