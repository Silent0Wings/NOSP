// Idea 140: the view inputs, the native MLP and the ONNX Runtime runner (declarations in x140_infer.hpp).

#include "x140_infer.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>

#if defined(_MSC_VER)
#include <intrin.h>
#endif
#include <immintrin.h>

namespace nosp::x140 {

namespace {

constexpr const char* kInputName = "x";
constexpr const char* kOutputName = "logits";
const char* const kInputNames[1] = { kInputName };
const char* const kOutputNames[1] = { kOutputName };

std::size_t Pad8(std::size_t n) noexcept { return (n + 7) / 8 * 8; }

template <typename T>
bool Take(std::span<const std::uint8_t> bytes, std::size_t& at, T& value) {
    if (at + sizeof(T) > bytes.size()) return false;
    std::memcpy(&value, bytes.data() + at, sizeof(T));
    at += sizeof(T);
    return true;
}

} // namespace

bool ViewFeatures(const double eye[3], const double centre[3], double radius, double out[4]) noexcept {
    const double dx = eye[0] - centre[0];
    const double dy = eye[1] - centre[1];
    const double dz = eye[2] - centre[2];
    const double r = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(r > 0.0) || !(radius > 0.0)) return false;
    out[0] = dx / r;
    out[1] = dy / r;
    out[2] = dz / r;
    out[3] = std::log(r / radius);
    return true;
}

std::vector<double> TileUV(std::uint32_t width, std::uint32_t height, std::uint32_t tile) {
    const std::size_t across = width / tile;
    const std::size_t down = height / tile;
    std::vector<double> uv(across * down * 2);
    for (std::size_t j = 0; j < down; ++j) {
        for (std::size_t i = 0; i < across; ++i) {
            const std::size_t t = j * across + i;
            const double x0 = static_cast<double>(i * tile), x1 = static_cast<double>((i + 1) * tile);
            const double y0 = static_cast<double>(j * tile), y1 = static_cast<double>((j + 1) * tile);
            uv[2 * t] = (x0 + x1) / 2.0 / static_cast<double>(width);
            uv[2 * t + 1] = (y0 + y1) / 2.0 / static_cast<double>(height);
        }
    }
    return uv;
}

void FillFeatures(const double view[4], std::span<const double> tileUV, std::span<float> out) noexcept {
    const std::size_t tiles = tileUV.size() / 2;
    for (std::size_t t = 0; t < tiles && (t + 1) * kFeatures <= out.size(); ++t) {
        float* row = out.data() + t * kFeatures;
        for (std::size_t c = 0; c < kViewFeatures; ++c) row[c] = static_cast<float>(view[c]);
        row[4] = static_cast<float>(tileUV[2 * t]);
        row[5] = static_cast<float>(tileUV[2 * t + 1]);
        row[6] = 1.0f;
    }
}

bool ParseMlp(std::span<const std::uint8_t> bytes, std::vector<DenseLayer>& layers, std::string& err) {
    if (bytes.size() < 4 || std::memcmp(bytes.data(), "X14M", 4) != 0) {
        err = "the MLP file does not start with X14M";
        return false;
    }
    std::size_t at = 4;
    std::int32_t version = 0, count = 0;
    if (!Take(bytes, at, version) || !Take(bytes, at, count) || version != 1 || count < 1 || count > 64) {
        err = "bad MLP header (version 1, 1..64 layers)";
        return false;
    }
    layers.clear();
    std::size_t previous = kFeatures;
    for (std::int32_t k = 0; k < count; ++k) {
        std::int32_t out = 0, in = 0;
        if (!Take(bytes, at, out) || !Take(bytes, at, in) || out < 1 || in < 1 || static_cast<std::size_t>(in) != previous) {
            err = "MLP layer " + std::to_string(k) + ": bad shape (the first takes 7 inputs, each the last one's outputs)";
            return false;
        }
        DenseLayer L;
        L.out = static_cast<std::size_t>(out);
        L.in = static_cast<std::size_t>(in);
        const std::size_t wBytes = L.out * L.in * sizeof(float);
        const std::size_t bBytes = L.out * sizeof(float);
        if (at + wBytes + bBytes > bytes.size()) {
            err = "MLP layer " + std::to_string(k) + " is cut short";
            return false;
        }
        L.w.resize(L.out * L.in);
        L.b.resize(L.out);
        std::memcpy(L.w.data(), bytes.data() + at, wBytes);
        at += wBytes;
        std::memcpy(L.b.data(), bytes.data() + at, bBytes);
        at += bBytes;
        previous = L.out;
        layers.push_back(std::move(L));
    }
    if (at != bytes.size()) {
        err = "the MLP file has trailing bytes";
        return false;
    }
    return true;
}

bool ReadMlp(const std::string& path, std::vector<DenseLayer>& layers, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open MLP " + path;
        return false;
    }
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseMlp(bytes, layers, err)) {
        err = path + ": " + err;
        return false;
    }
    return true;
}

void ReferenceForward(const std::vector<DenseLayer>& layers, std::span<const float> x, std::span<float> out) {
    std::vector<float> cur(x.begin(), x.end());
    for (std::size_t k = 0; k < layers.size(); ++k) {
        const DenseLayer& L = layers[k];
        std::vector<float> next(L.out);
        for (std::size_t j = 0; j < L.out; ++j) {
            float acc = L.b[j];
            for (std::size_t i = 0; i < L.in; ++i) acc += L.w[j * L.in + i] * cur[i];
            next[j] = (k + 1 < layers.size()) ? std::max(acc, 0.0f) : acc;
        }
        cur.swap(next);
    }
    std::copy(cur.begin(), cur.begin() + static_cast<std::ptrdiff_t>(std::min(cur.size(), out.size())), out.begin());
}

bool CpuHasAvx2Fma() noexcept {
#if defined(_MSC_VER)
    int info[4] = {};
    __cpuid(info, 0);
    if (info[0] < 7) return false;
    __cpuid(info, 1);
    const bool fma = (info[2] & (1 << 12)) != 0;
    const bool osxsave = (info[2] & (1 << 27)) != 0;
    const bool avx = (info[2] & (1 << 28)) != 0;
    if (!(fma && osxsave && avx)) return false;
    if ((_xgetbv(0) & 0x6) != 0x6) return false; // the OS saves the ymm registers
    __cpuidex(info, 7, 0);
    return (info[1] & (1 << 5)) != 0;
#else
    return false;
#endif
}

Mlp::Mlp(std::vector<DenseLayer> layers, std::span<const double> tileUV, bool simd) : simd_(simd && CpuHasAvx2Fma()) {
    if (layers.empty() || layers.front().in != kFeatures) throw std::invalid_argument("the MLP's first layer must take 7 inputs");
    tiles_ = tileUV.size() / 2;
    const DenseLayer& first = layers.front();
    h0_ = Pad8(first.out);
    w0view_.assign(kViewFeatures * h0_, 0.0f);
    tileBias_.assign(tiles_ * h0_, 0.0f);
    view_.assign(h0_, 0.0f);
    for (std::size_t j = 0; j < first.out; ++j) {
        for (std::size_t c = 0; c < kViewFeatures; ++c) w0view_[c * h0_ + j] = first.w[j * kFeatures + c];
    }
    for (std::size_t t = 0; t < tiles_; ++t) {
        const float u = static_cast<float>(tileUV[2 * t]);
        const float v = static_cast<float>(tileUV[2 * t + 1]);
        for (std::size_t j = 0; j < first.out; ++j) {
            const float* w = first.w.data() + j * kFeatures;
            tileBias_[t * h0_ + j] = w[4] * u + w[5] * v + w[6] * 1.0f + first.b[j];
        }
    }
    macs_ = kViewFeatures * first.out + tiles_ * first.out; // per view: the view part, then one add per tile and unit
    std::size_t width = h0_;
    std::size_t widest = h0_;
    for (std::size_t k = 1; k < layers.size(); ++k) {
        const DenseLayer& L = layers[k];
        Packed p;
        p.in = width;
        p.out = L.out;
        p.outPad = Pad8(L.out);
        p.relu = k + 1 < layers.size();
        p.wt.assign(p.in * p.outPad, 0.0f);
        p.b.assign(p.outPad, 0.0f);
        for (std::size_t j = 0; j < L.out; ++j) {
            for (std::size_t i = 0; i < L.in; ++i) p.wt[i * p.outPad + j] = L.w[j * L.in + i];
            p.b[j] = L.b[j];
        }
        macs_ += static_cast<std::uint64_t>(tiles_) * L.in * L.out;
        width = p.outPad;
        widest = std::max(widest, width);
        rest_.push_back(std::move(p));
    }
    outputs_ = layers.back().out;
    bufA_.assign(widest, 0.0f);
    bufB_.assign(widest, 0.0f);
    logits_.assign(tiles_ * outputs_, 0.0f);
}

void Mlp::SetView(const double view[4]) noexcept {
    std::fill(view_.begin(), view_.end(), 0.0f);
    for (std::size_t c = 0; c < kViewFeatures; ++c) {
        const float f = static_cast<float>(view[c]);
        const float* w = w0view_.data() + c * h0_;
        for (std::size_t j = 0; j < h0_; ++j) view_[j] += w[j] * f;
    }
}

void Mlp::Dense(const Packed& p, const float* x, float* y) const noexcept {
    if (simd_) {
        const __m256 zero = _mm256_setzero_ps();
        std::size_t j = 0;
        for (; j + 32 <= p.outPad; j += 32) {
            __m256 a0 = _mm256_loadu_ps(p.b.data() + j);
            __m256 a1 = _mm256_loadu_ps(p.b.data() + j + 8);
            __m256 a2 = _mm256_loadu_ps(p.b.data() + j + 16);
            __m256 a3 = _mm256_loadu_ps(p.b.data() + j + 24);
            const float* w = p.wt.data() + j;
            for (std::size_t i = 0; i < p.in; ++i, w += p.outPad) {
                const __m256 xi = _mm256_set1_ps(x[i]);
                a0 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(w), a0);
                a1 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(w + 8), a1);
                a2 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(w + 16), a2);
                a3 = _mm256_fmadd_ps(xi, _mm256_loadu_ps(w + 24), a3);
            }
            if (p.relu) {
                a0 = _mm256_max_ps(a0, zero);
                a1 = _mm256_max_ps(a1, zero);
                a2 = _mm256_max_ps(a2, zero);
                a3 = _mm256_max_ps(a3, zero);
            }
            _mm256_storeu_ps(y + j, a0);
            _mm256_storeu_ps(y + j + 8, a1);
            _mm256_storeu_ps(y + j + 16, a2);
            _mm256_storeu_ps(y + j + 24, a3);
        }
        for (; j < p.outPad; j += 8) {
            __m256 a = _mm256_loadu_ps(p.b.data() + j);
            const float* w = p.wt.data() + j;
            for (std::size_t i = 0; i < p.in; ++i, w += p.outPad) a = _mm256_fmadd_ps(_mm256_set1_ps(x[i]), _mm256_loadu_ps(w), a);
            if (p.relu) a = _mm256_max_ps(a, zero);
            _mm256_storeu_ps(y + j, a);
        }
        return;
    }
    for (std::size_t j = 0; j < p.outPad; ++j) {
        float acc = p.b[j];
        for (std::size_t i = 0; i < p.in; ++i) acc += x[i] * p.wt[i * p.outPad + j];
        y[j] = p.relu ? std::max(acc, 0.0f) : acc;
    }
}

void Mlp::Run() noexcept {
    const bool single = rest_.empty(); // one layer only: its output is the logits, no ReLU
    for (std::size_t t = 0; t < tiles_; ++t) {
        const float* tb = tileBias_.data() + t * h0_;
        float* x = bufA_.data();
        float* y = bufB_.data();
        for (std::size_t j = 0; j < h0_; ++j) {
            const float s = view_[j] + tb[j];
            x[j] = single ? s : std::max(s, 0.0f);
        }
        for (const Packed& p : rest_) {
            Dense(p, x, y);
            std::swap(x, y);
        }
        std::memcpy(logits_.data() + t * outputs_, x, outputs_ * sizeof(float));
    }
}

OrtNet::OrtNet(Ort::Env& env, const std::string& path, int threads, bool allowSpinning, std::span<const double> tileUV,
               std::size_t outputs)
    : threads_(threads), tiles_(tileUV.size() / 2), input_(tiles_ * kFeatures, 0.0f), logits_(tiles_ * outputs, 0.0f) {
    if (threads < 1) throw std::invalid_argument("ORT threads must be at least 1");
    Ort::SessionOptions options;
    options.SetIntraOpNumThreads(threads);
    options.SetInterOpNumThreads(1);
    options.SetExecutionMode(ExecutionMode::ORT_SEQUENTIAL);
    options.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    options.AddConfigEntry("session.intra_op.allow_spinning", allowSpinning ? "1" : "0");
    session_ = std::make_unique<Ort::Session>(env, std::filesystem::path(path).c_str(), options);
    if (session_->GetInputCount() != 1 || session_->GetOutputCount() != 1) {
        throw std::runtime_error("model " + path + " must have one input and one output");
    }
    Ort::AllocatorWithDefaultOptions allocator;
    const Ort::AllocatedStringPtr inName = session_->GetInputNameAllocated(0, allocator);
    const Ort::AllocatedStringPtr outName = session_->GetOutputNameAllocated(0, allocator);
    if (std::string(inName.get()) != kInputName || std::string(outName.get()) != kOutputName) {
        throw std::runtime_error("model " + path + " must map x to logits");
    }
    const auto inShape = session_->GetInputTypeInfo(0).GetTensorTypeAndShapeInfo().GetShape();
    const auto outShape = session_->GetOutputTypeInfo(0).GetTensorTypeAndShapeInfo().GetShape();
    if (inShape.size() != 2 || inShape[0] != static_cast<std::int64_t>(tiles_) ||
        inShape[1] != static_cast<std::int64_t>(kFeatures) || outShape.size() != 2 ||
        outShape[0] != static_cast<std::int64_t>(tiles_) || outShape[1] != static_cast<std::int64_t>(outputs)) {
        throw std::runtime_error("model " + path + " must have the fixed shapes x (tiles, 7) and logits (tiles, lights)");
    }
    const double zero[4] = { 0.0, 0.0, 0.0, 0.0 };
    FillFeatures(zero, tileUV, input_); // the tile columns; the view columns are rewritten per view
    memInfo_ = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    const std::array<std::int64_t, 2> xs = { static_cast<std::int64_t>(tiles_), static_cast<std::int64_t>(kFeatures) };
    const std::array<std::int64_t, 2> ys = { static_cast<std::int64_t>(tiles_), static_cast<std::int64_t>(outputs) };
    inputValue_ = Ort::Value::CreateTensor<float>(memInfo_, input_.data(), input_.size(), xs.data(), xs.size());
    outputValue_ = Ort::Value::CreateTensor<float>(memInfo_, logits_.data(), logits_.size(), ys.data(), ys.size());
}

void OrtNet::SetView(const double view[4]) noexcept {
    const float f0 = static_cast<float>(view[0]), f1 = static_cast<float>(view[1]);
    const float f2 = static_cast<float>(view[2]), f3 = static_cast<float>(view[3]);
    for (std::size_t t = 0; t < tiles_; ++t) {
        float* row = input_.data() + t * kFeatures;
        row[0] = f0;
        row[1] = f1;
        row[2] = f2;
        row[3] = f3;
    }
}

void OrtNet::Run() {
    session_->Run(runOptions_, kInputNames, &inputValue_, 1, kOutputNames, &outputValue_, 1);
}

} // namespace nosp::x140
