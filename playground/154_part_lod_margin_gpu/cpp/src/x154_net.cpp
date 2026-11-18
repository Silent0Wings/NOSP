// Idea 154: the weight file and the CPU reference of the level network. See x154_net.hpp.

#include "x154_net.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::x154 {

namespace {

bool ReadU32(std::string_view bytes, std::size_t& at, std::uint32_t& out) {
    if (bytes.size() < at + 4) return false;
    std::memcpy(&out, bytes.data() + at, 4);
    at += 4;
    return true;
}

} // namespace

bool ParseWeights(std::string_view bytes, NetWeights& out, std::string& err) {
    out = NetWeights{};
    std::size_t at = 0;
    std::uint32_t layerCount = 0;
    if (!ReadU32(bytes, at, layerCount) || layerCount < 2 || layerCount > kMaxLayers) {
        err = "weights: the layer count must be 2 to 16";
        return false;
    }
    std::size_t floats = 0;
    std::uint32_t previous = kFeatureCount;
    for (std::uint32_t k = 0; k < layerCount; ++k) {
        NetLayer layer;
        if (!ReadU32(bytes, at, layer.in) || !ReadU32(bytes, at, layer.out)) {
            err = "weights: the header is cut short";
            return false;
        }
        if (layer.in != previous || layer.out == 0 || layer.out > (1u << 22) || layer.in > (1u << 16)) {
            err = "weights: layer " + std::to_string(k) + " has sizes that do not chain from the 5 features";
            return false;
        }
        layer.wOffset = floats;
        floats += static_cast<std::size_t>(layer.in) * layer.out;
        layer.bOffset = floats;
        floats += layer.out;
        previous = layer.out;
        if (k + 1 < layerCount) out.hiddenWidth = std::max(out.hiddenWidth, layer.out);
        out.layers.push_back(layer);
    }
    if (previous % kLevelCount != 0) {
        err = "weights: the last layer's out is not 4 x groups";
        return false;
    }
    if (bytes.size() - at != floats * sizeof(float)) {
        err = "weights: " + std::to_string(bytes.size() - at) + " value bytes, expected " +
              std::to_string(floats * sizeof(float));
        return false;
    }
    out.data.resize(floats);
    std::memcpy(out.data.data(), bytes.data() + at, floats * sizeof(float));
    for (const float v : out.data) {
        if (!std::isfinite(v)) {
            err = "weights: a value is not finite";
            return false;
        }
    }
    out.groupCount = previous / kLevelCount;
    return true;
}

bool ReadWeights(const std::string& path, NetWeights& out, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open weights " + path;
        return false;
    }
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseWeights(bytes, out, err)) {
        err = path + ": " + err;
        return false;
    }
    return true;
}

void CameraFeatures(Point3 camera, Point3 rigCentre, float unit, float out[kFeatureCount]) noexcept {
    const float dx = camera.x - rigCentre.x;
    const float dy = camera.y - rigCentre.y;
    const float dz = camera.z - rigCentre.z;
    const float dist = std::max(std::sqrt(dx * dx + dy * dy + dz * dz), 1e-12f);
    out[0] = dx / dist;
    out[1] = dy / dist;
    out[2] = dz / dist;
    out[3] = std::log(dist / unit);
    out[4] = 1.0f;
}

std::uint8_t LevelFromLogits(const float logits[kLevelCount], float tau, float tauDrop) noexcept {
    const float m = std::max(std::max(logits[0], logits[1]), std::max(logits[2], logits[3]));
    const float e0 = std::exp(logits[0] - m);
    const float e1 = std::exp(logits[1] - m);
    const float e2 = std::exp(logits[2] - m);
    const float e3 = std::exp(logits[3] - m);
    const float s = e0 + e1 + e2 + e3;
    if (e3 >= tauDrop * s) return 3;
    if (e2 + e3 >= tau * s) return 2;
    if (e1 + e2 + e3 >= tau * s) return 1;
    return 0;
}

std::uint8_t RuleLevel(float d, float t1, float t2) noexcept {
    return static_cast<std::uint8_t>(d > t2 ? 2 : (d > t1 ? 1 : 0));
}

void ReferenceLevels(const NetWeights& net, Point3 camera, Point3 rigCentre, float unit, float tau, float tauDrop,
                     std::span<std::uint8_t> levels) {
    float feat[kFeatureCount];
    CameraFeatures(camera, rigCentre, unit, feat);
    std::vector<float> x(feat, feat + kFeatureCount);
    std::vector<float> y;
    for (std::size_t k = 0; k + 1 < net.layers.size(); ++k) {
        const NetLayer& layer = net.layers[k];
        y.assign(layer.out, 0.0f);
        for (std::uint32_t j = 0; j < layer.out; ++j) {
            float acc = net.data[layer.bOffset + j];
            const float* row = net.data.data() + layer.wOffset + static_cast<std::size_t>(j) * layer.in;
            for (std::uint32_t i = 0; i < layer.in; ++i) acc += row[i] * x[i];
            y[j] = std::max(acc, 0.0f);
        }
        x.swap(y);
    }
    const NetLayer& last = net.layers.back();
    const std::size_t groups = std::min<std::size_t>(net.groupCount, levels.size());
    for (std::size_t g = 0; g < groups; ++g) {
        float logits[kLevelCount];
        for (std::uint32_t k = 0; k < kLevelCount; ++k) {
            const std::size_t j = kLevelCount * g + k;
            float acc = net.data[last.bOffset + j];
            const float* row = net.data.data() + last.wOffset + j * last.in;
            for (std::uint32_t i = 0; i < last.in; ++i) acc += row[i] * x[i];
            logits[k] = acc;
        }
        levels[g] = LevelFromLogits(logits, tau, tauDrop);
    }
}

void PackLevels(std::span<const std::uint8_t> levels, std::span<std::uint32_t> words) noexcept {
    std::fill(words.begin(), words.end(), 0u);
    for (std::size_t g = 0; g < levels.size(); ++g) {
        words[g / 4] |= static_cast<std::uint32_t>(levels[g]) << (8u * (g % 4));
    }
}

} // namespace nosp::x154
