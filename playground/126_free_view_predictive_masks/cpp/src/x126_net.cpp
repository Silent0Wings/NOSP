// Idea 126: the network's files and CPU references (declarations and contracts: x126_net.hpp).

#include "x126_net.hpp"

#include <array>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>

namespace nosp::x126 {

namespace {

constexpr const char* kInputName = "features";
constexpr const char* kOutputName = "keep_prob";
constexpr char kMagic[8] = { 'X', '1', '2', '6', 'N', 'E', 'T', '1' };
constexpr std::uint32_t kMaxDim = 1u << 24;

} // namespace

bool ReadNetWeights(const std::string& path, NetWeights& out, std::string& err) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        err = "cannot open " + path;
        return false;
    }
    const std::vector<char> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (bytes.size() < 24 || std::memcmp(bytes.data(), kMagic, 8) != 0) {
        err = path + ": not a weights file (magic X126NET1)";
        return false;
    }
    std::uint32_t dims[4];
    std::memcpy(dims, bytes.data() + 8, 16); // little-endian hosts (x86)
    out.inputs = dims[0];
    out.h1 = dims[1];
    out.h2 = dims[2];
    out.cells = dims[3];
    if (out.inputs != kNetInputs || out.h1 == 0 || out.h2 == 0 || out.cells == 0 || out.h1 > kMaxDim || out.h2 > kMaxDim ||
        out.cells > kMaxDim) {
        err = path + ": dimensions " + std::to_string(out.inputs) + ", " + std::to_string(out.h1) + ", " +
              std::to_string(out.h2) + ", " + std::to_string(out.cells) + " are not a 9-input network";
        return false;
    }
    const std::size_t n1 = static_cast<std::size_t>(out.h1) * out.inputs;
    const std::size_t n2 = static_cast<std::size_t>(out.h2) * out.h1;
    const std::size_t n3 = static_cast<std::size_t>(out.cells) * out.h2;
    const std::size_t floats = n1 + out.h1 + n2 + out.h2 + n3 + out.cells;
    if (bytes.size() != 24 + 4 * floats) {
        err = path + ": " + std::to_string(bytes.size()) + " bytes, its header asks for " + std::to_string(24 + 4 * floats);
        return false;
    }
    const char* at = bytes.data() + 24;
    auto take = [&](std::vector<float>& v, std::size_t n) {
        v.resize(n);
        std::memcpy(v.data(), at, 4 * n);
        at += 4 * n;
    };
    take(out.w1, n1);
    take(out.b1, out.h1);
    take(out.w2, n2);
    take(out.b2, out.h2);
    take(out.w3, n3);
    take(out.b3, out.cells);
    for (const std::vector<float>* v : { &out.w1, &out.b1, &out.w2, &out.b2, &out.w3, &out.b3 }) {
        for (float x : *v) {
            if (!std::isfinite(x)) {
                err = path + ": a weight is not finite";
                return false;
            }
        }
    }
    return true;
}

void PoseFeatures(const Pose& pose, V3 rig, float unitRadius, float out[kNetInputs]) noexcept {
    const float inv = unitRadius > 0.0f ? 1.0f / unitRadius : 1.0f;
    const V3 rel = (pose.pos - rig) * inv;
    const V3 up = UpFromForward(pose.fwd);
    out[0] = rel.x;
    out[1] = rel.y;
    out[2] = rel.z;
    out[3] = pose.fwd.x;
    out[4] = pose.fwd.y;
    out[5] = pose.fwd.z;
    out[6] = up.x;
    out[7] = up.y;
    out[8] = up.z;
}

void CpuForward(const NetWeights& w, const float features[kNetInputs], std::span<float> probs) {
    std::vector<float> a1(w.h1);
    std::vector<float> a2(w.h2);
    for (std::size_t i = 0; i < w.h1; ++i) {
        float a = w.b1[i];
        for (std::size_t k = 0; k < kNetInputs; ++k) a += w.w1[i * kNetInputs + k] * features[k];
        a1[i] = a > 0.0f ? a : 0.0f;
    }
    for (std::size_t j = 0; j < w.h2; ++j) {
        float a = w.b2[j];
        for (std::size_t i = 0; i < w.h1; ++i) a += w.w2[j * w.h1 + i] * a1[i];
        a2[j] = a > 0.0f ? a : 0.0f;
    }
    for (std::size_t c = 0; c < w.cells && c < probs.size(); ++c) {
        float a = w.b3[c];
        for (std::size_t i = 0; i < w.h2; ++i) a += w.w3[c * w.h2 + i] * a2[i];
        probs[c] = 1.0f / (1.0f + std::exp(-a));
    }
}

NetRunner::NetRunner(Ort::Env& env, const std::string& onnxPath, std::size_t cells)
    : memInfo_(Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault)),
      features_(kNetInputs, 0.0f),
      probs_(cells, 0.0f) {
    if (cells == 0) throw std::runtime_error("network " + onnxPath + ": no cells");
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(1);
    options.SetInterOpNumThreads(1);
    session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(onnxPath).c_str(), options);
    if (session_->GetInputCount() != 1 || session_->GetOutputCount() != 1) {
        throw std::runtime_error("model " + onnxPath + " must have one input and one output");
    }
    const std::array<std::int64_t, 2> inShape{ 1, static_cast<std::int64_t>(kNetInputs) };
    const std::array<std::int64_t, 2> outShape{ 1, static_cast<std::int64_t>(cells) };
    input_ = Ort::Value::CreateTensor<float>(memInfo_, features_.data(), features_.size(), inShape.data(), inShape.size());
    output_ = Ort::Value::CreateTensor<float>(memInfo_, probs_.data(), probs_.size(), outShape.data(), outShape.size());
}

void NetRunner::Infer(const float features[kNetInputs]) {
    std::memcpy(features_.data(), features, kNetInputs * sizeof(float));
    const char* const inNames[1] = { kInputName };
    const char* const outNames[1] = { kOutputName };
    session_->Run(Ort::RunOptions{ nullptr }, inNames, &input_, 1, outNames, &output_, 1);
}

} // namespace nosp::x126
