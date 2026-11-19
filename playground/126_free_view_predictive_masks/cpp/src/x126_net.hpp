#pragma once

// Idea 126: the network's files and its CPU references. At run time the network is evaluated ON THE GPU (x126_gpu.hpp); this
// file holds what the GPU path is checked against, never anything of the timed path:
//   NetWeights / ReadNetWeights   the flow's weights file (the same numbers as its ONNX file), uploaded to the GPU.
//   CpuForward                    a plain float forward pass (self-check and netcheck reference).
//   NetRunner                     the ONNX file through ONNX Runtime on the CPU: netcheck mode only (cheap, not live, its
//                                 answer is compared on the CPU and never drawn).
//
// Network contract: input (9) float32 = (position - rig) / unit radius (3), forward (3), up (3); two hidden ReLU layers; one
// sigmoid per cell, in GROUP order (the order of the flow's labels). A cell is kept when its probability is at least tau, or
// when it is not removable.
//
// Weights file (little-endian): 8 bytes "X126NET1"; uint32 inputs, hidden1, hidden2, cells; then float32 W1 (hidden1 x
// inputs, row-major: one row per output), b1, W2 (hidden2 x hidden1), b2, W3 (cells x hidden2), b3.

#include "x126_core.hpp"

#include "onnxruntime_cxx_api.h"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace nosp::x126 {

constexpr std::size_t kNetInputs = 9;

struct NetWeights {
    std::uint32_t inputs = 0;
    std::uint32_t h1 = 0;
    std::uint32_t h2 = 0;
    std::uint32_t cells = 0;
    std::vector<float> w1, b1, w2, b2, w3, b3;
};

/// Reads the weights file. False with \p err on a bad magic, a size that does not match its header, or a non-finite weight.
bool ReadNetWeights(const std::string& path, NetWeights& out, std::string& err);

/// The 9 features of \p pose, as the flow's pose_features.
void PoseFeatures(const Pose& pose, V3 rig, float unitRadius, float out[kNetInputs]) noexcept;

/// Plain float forward pass: \p probs gets one probability per cell (group order). Reference only.
void CpuForward(const NetWeights& w, const float features[kNetInputs], std::span<float> probs);

/// One ONNX Runtime session on the CPU (netcheck mode only).
class NetRunner {
public:
    /// Loads the session at \p onnxPath and binds its input and output. Throws std::runtime_error on a failure.
    NetRunner(Ort::Env& env, const std::string& onnxPath, std::size_t cells);
    ~NetRunner() = default;
    NetRunner(const NetRunner&) = delete;
    NetRunner& operator=(const NetRunner&) = delete;

    /// Runs the session on \p features; the probabilities are then in Probs().
    void Infer(const float features[kNetInputs]);

    [[nodiscard]] std::span<const float> Probs() const noexcept { return probs_; }

private:
    Ort::MemoryInfo memInfo_; ///< set in the constructor's initializer list (declared first: the tensors bind to it)
    std::unique_ptr<Ort::Session> session_;
    std::vector<float> features_;
    std::vector<float> probs_;
    Ort::Value input_{ nullptr };
    Ort::Value output_{ nullptr };
};

} // namespace nosp::x126
