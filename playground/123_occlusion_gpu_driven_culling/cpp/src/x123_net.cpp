// Idea 123: file layouts and the CPU reference of the network and of the cell rule. See x123_net.hpp for the formats.

#include "x123_net.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <utility>

static_assert(std::endian::native == std::endian::little, "idea 123 weight files are little-endian float32 arrays");

namespace nosp::x123 {

namespace {

std::uint32_t ReadU32(std::string_view bytes, std::size_t at) noexcept {
    const auto b = [&bytes, at](std::size_t k) {
        return static_cast<std::uint32_t>(static_cast<unsigned char>(bytes[at + k]));
    };
    return b(0) | (b(1) << 8) | (b(2) << 16) | (b(3) << 24);
}

bool ReadAll(const std::string& path, std::string& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

} // namespace

bool ParseWeights(std::string_view bytes, NetWeights& out, std::string& err) {
    out = NetWeights{};
    if (bytes.size() < 4) {
        err = "weight file shorter than its layer count";
        return false;
    }
    const std::uint32_t layerCount = ReadU32(bytes, 0);
    if (layerCount < 2 || layerCount > kMaxLayers) {
        err = "weight file needs 2 to 16 layers, has " + std::to_string(layerCount);
        return false;
    }
    const std::size_t headerBytes = 4 + 8 * static_cast<std::size_t>(layerCount);
    if (bytes.size() < headerBytes) {
        err = "weight file header is cut short";
        return false;
    }
    std::vector<NetLayer> layers(layerCount);
    for (std::uint32_t l = 0; l < layerCount; ++l) {
        layers[l].in = ReadU32(bytes, 4 + 8 * static_cast<std::size_t>(l));
        layers[l].out = ReadU32(bytes, 8 + 8 * static_cast<std::size_t>(l));
        if (layers[l].in == 0 || layers[l].out == 0) {
            err = "layer " + std::to_string(l) + " has a zero size";
            return false;
        }
    }
    if (layers[0].in != kFeatureCount) {
        err = "the first layer must take the 5 camera features";
        return false;
    }
    std::uint64_t total = 0;
    for (std::uint32_t l = 0; l < layerCount; ++l) {
        if (l > 0 && layers[l].in != layers[l - 1].out) {
            err = "layer " + std::to_string(l) + " does not take the outputs of layer " + std::to_string(l - 1);
            return false;
        }
        total += static_cast<std::uint64_t>(layers[l].in) * layers[l].out + layers[l].out;
        if (total > (std::uint64_t{ 1 } << 28)) {
            err = "weight file is too large";
            return false;
        }
    }
    const std::uint64_t expected = headerBytes + 4 * total;
    if (bytes.size() != expected) {
        err = "weight file has " + std::to_string(bytes.size()) + " bytes, its header needs " + std::to_string(expected);
        return false;
    }

    out.data.resize(static_cast<std::size_t>(total));
    std::size_t at = headerBytes;
    std::size_t floatAt = 0;
    for (std::uint32_t l = 0; l < layerCount; ++l) {
        NetLayer& layer = layers[l];
        const std::size_t wCount = static_cast<std::size_t>(layer.in) * layer.out;
        layer.wOffset = floatAt;
        std::memcpy(out.data.data() + floatAt, bytes.data() + at, 4 * wCount);
        at += 4 * wCount;
        floatAt += wCount;
        layer.bOffset = floatAt;
        std::memcpy(out.data.data() + floatAt, bytes.data() + at, 4 * static_cast<std::size_t>(layer.out));
        at += 4 * static_cast<std::size_t>(layer.out);
        floatAt += layer.out;
    }

    out.layers = std::move(layers);
    out.nodeCount = out.layers.back().out;
    out.hiddenWidth = 0;
    for (std::size_t l = 0; l + 1 < out.layers.size(); ++l) {
        out.hiddenWidth = std::max(out.hiddenWidth, out.layers[l].out);
    }
    return true;
}

bool ReadWeights(const std::string& path, NetWeights& out, std::string& err) {
    std::string bytes;
    if (!ReadAll(path, bytes, err)) return false;
    if (!ParseWeights(bytes, out, err)) {
        err = "weights " + path + ": " + err;
        return false;
    }
    return true;
}

bool ParsePaths(std::string_view bytes, std::size_t cellCount, std::uint32_t nodeCount, CellPaths& out, std::string& err) {
    out.offset.assign(cellCount, 0);
    out.data.clear();
    std::size_t at = 0;
    for (std::size_t c = 0; c < cellCount; ++c) {
        if (bytes.size() - at < 4) {
            err = "path file ends before cell " + std::to_string(c);
            return false;
        }
        const std::uint32_t n = ReadU32(bytes, at);
        at += 4;
        if (n == 0 || n > kMaxPathLength) {
            err = "cell " + std::to_string(c) + " has a path of " + std::to_string(n) + " nodes (1 to 4096)";
            return false;
        }
        if (bytes.size() - at < 4 * static_cast<std::size_t>(n)) {
            err = "path file ends inside cell " + std::to_string(c);
            return false;
        }
        out.offset[c] = static_cast<std::uint32_t>(out.data.size());
        out.data.push_back(n);
        for (std::uint32_t k = 0; k < n; ++k) {
            const std::uint32_t id = ReadU32(bytes, at);
            at += 4;
            if (id >= nodeCount) {
                err = "cell " + std::to_string(c) + " names node " + std::to_string(id) + ", the network has " +
                      std::to_string(nodeCount);
                return false;
            }
            out.data.push_back(id);
        }
    }
    if (at != bytes.size()) {
        err = "path file has " + std::to_string(bytes.size() - at) + " bytes after cell " + std::to_string(cellCount - 1);
        return false;
    }
    return true;
}

bool ReadPaths(const std::string& path, std::size_t cellCount, std::uint32_t nodeCount, CellPaths& out, std::string& err) {
    std::string bytes;
    if (!ReadAll(path, bytes, err)) return false;
    if (!ParsePaths(bytes, cellCount, nodeCount, out, err)) {
        err = "paths " + path + ": " + err;
        return false;
    }
    return true;
}

bool ParseFlags(std::string_view bytes, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    if (bytes.size() != expected) {
        err = "has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(expected);
        return false;
    }
    out.assign(expected, 0);
    for (std::size_t i = 0; i < expected; ++i) {
        const auto v = static_cast<std::uint8_t>(bytes[i]);
        if (v > 1) {
            err = "byte " + std::to_string(i) + " is not 0 or 1";
            return false;
        }
        out[i] = v;
    }
    return true;
}

bool ReadFlags(const std::string& path, std::size_t expected, std::vector<std::uint8_t>& out, std::string& err) {
    std::string bytes;
    if (!ReadAll(path, bytes, err)) return false;
    if (!ParseFlags(bytes, expected, out, err)) {
        err = "flags " + path + ": " + err;
        return false;
    }
    return true;
}

void PackFlags(std::span<const std::uint8_t> flags, std::span<std::uint32_t> words) noexcept {
    std::fill(words.begin(), words.end(), 0u);
    for (std::size_t c = 0; c < flags.size(); ++c) {
        words[c / 4] |= static_cast<std::uint32_t>(flags[c] & 1u) << (8 * (c % 4));
    }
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

void ForwardReference(const NetWeights& net, Point3 camera, Point3 rigCentre, float unit, std::span<float> keep) {
    float feature[kFeatureCount];
    CameraFeatures(camera, rigCentre, unit, feature);
    std::vector<float> cur(feature, feature + kFeatureCount);
    std::vector<float> next;
    for (std::size_t l = 0; l < net.layers.size(); ++l) {
        const NetLayer& layer = net.layers[l];
        const bool last = l + 1 == net.layers.size();
        next.assign(layer.out, 0.0f);
        for (std::uint32_t j = 0; j < layer.out; ++j) {
            float acc = net.data[layer.bOffset + j];
            const float* row = net.data.data() + layer.wOffset + static_cast<std::size_t>(j) * layer.in;
            for (std::uint32_t i = 0; i < layer.in; ++i) {
                acc += row[i] * cur[i];
            }
            next[j] = last ? 1.0f / (1.0f + std::exp(-acc)) : std::max(acc, 0.0f);
        }
        cur.swap(next);
    }
    std::copy_n(cur.begin(), std::min(keep.size(), cur.size()), keep.begin());
}

bool CellKept(bool removable, std::span<const float> keep, std::span<const std::uint32_t> path, float tau) noexcept {
    if (!removable) return true;
    for (const std::uint32_t id : path) {
        if (!(keep[id] >= tau)) return false;
    }
    return true;
}

void ReferenceCellMask(std::span<const float> keep, const CellPaths& paths, std::span<const std::uint8_t> removable, float tau,
                       std::span<std::uint8_t> out) {
    for (std::size_t c = 0; c < out.size(); ++c) {
        const std::uint32_t o = paths.offset[c];
        const std::uint32_t n = paths.data[o];
        const std::span<const std::uint32_t> path(paths.data.data() + o + 1, n);
        out[c] = CellKept(removable[c] != 0, keep, path, tau) ? 1 : 0;
    }
}

} // namespace nosp::x123
