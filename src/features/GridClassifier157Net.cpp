// Winner 157: the weights file, the scene descriptors, the view features and the scalar network (see
// GridClassifier157.hpp). Port of winning_ideas/157_grid_classifier_offset_bins/cpp/src/nosp_x157_infer.cpp (read only):
// the same arithmetic, the same file layout, the same argmax tie rule. Timing and the tool's CLI are not ported.
#include "nosp/features/GridClassifier157.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <utility>

namespace nosp::features::grid157 {

namespace {

constexpr char kMagic[8] = { 'X', '1', '5', '7', 'M', 'L', 'P', '1' };

// SHA-256 (FIPS 180-4), for the weights file check.
std::string Sha256Hex(const std::vector<unsigned char>& data) {
    static const std::uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2 };
    std::uint32_t h[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
    std::vector<unsigned char> m(data);
    const std::uint64_t bits = std::uint64_t(m.size()) * 8;
    m.push_back(0x80);
    while (m.size() % 64 != 56) m.push_back(0);
    for (int i = 7; i >= 0; --i) m.push_back(static_cast<unsigned char>(bits >> (8 * i)));
    auto rotr = [](std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); };
    for (std::size_t off = 0; off < m.size(); off += 64) {
        std::uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = (std::uint32_t(m[off + 4 * i]) << 24) | (std::uint32_t(m[off + 4 * i + 1]) << 16) |
                   (std::uint32_t(m[off + 4 * i + 2]) << 8) | std::uint32_t(m[off + 4 * i + 3]);
        for (int i = 16; i < 64; ++i) {
            const std::uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const std::uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        std::uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; ++i) {
            const std::uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const std::uint32_t t1 = hh + s1 + ((e & f) ^ (~e & g)) + k[i] + w[i];
            const std::uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const std::uint32_t t2 = s0 + ((a & b) ^ (a & c) ^ (b & c));
            hh = g, g = f, f = e, e = d + t1, d = c, c = b, b = a, a = t1 + t2;
        }
        h[0] += a, h[1] += b, h[2] += c, h[3] += d, h[4] += e, h[5] += f, h[6] += g, h[7] += hh;
    }
    char buf[65];
    for (int i = 0; i < 8; ++i) std::snprintf(buf + 8 * i, 9, "%08x", h[i]);
    return std::string(buf, 64);
}

bool ReadBytes(const std::string& path, std::vector<unsigned char>& out, std::string& error) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    out.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    if (f.bad()) {
        error = "cannot read " + path;
        return false;
    }
    return true;
}

bool ParseWeights(const std::vector<unsigned char>& data, Weights& w, std::string& error) {
    if (data.size() < 32 || std::memcmp(data.data(), kMagic, 8) != 0) {
        error = "not an X157MLP1 weights file";
        return false;
    }
    std::memcpy(&w.in, data.data() + 8, 4);
    std::memcpy(&w.hidden, data.data() + 12, 4);
    std::memcpy(&w.classes, data.data() + 16, 4);
    std::memcpy(&w.bins, data.data() + 20, 4);
    std::memcpy(&w.tLo, data.data() + 24, 4);
    std::memcpy(&w.tHi, data.data() + 28, 4);
    if (w.in != static_cast<std::uint32_t>(kFeatures) || w.hidden == 0 || w.hidden > 4096 ||
        w.classes != static_cast<std::uint32_t>(kClasses) || w.bins < 2 ||
        w.bins > static_cast<std::uint32_t>(kMaxBins)) {
        error = "X157MLP1: unexpected dimensions (want 30 features, 21 classes, 2 to 32 bins)";
        return false;
    }
    std::size_t pos = 32;
    auto take = [&](std::vector<float>& v, std::size_t n) {
        if (pos + 4 * n > data.size()) return false;
        v.resize(n);
        std::memcpy(v.data(), data.data() + pos, 4 * n);
        pos += 4 * n;
        return true;
    };
    const std::size_t h = w.hidden, cells = std::size_t(w.classes) * w.bins;
    const bool ok = take(w.w1, h * w.in) && take(w.b1, h) && take(w.w2, h * h) && take(w.b2, h) &&
                    take(w.wl, std::size_t(w.classes) * h) && take(w.bl, w.classes) && take(w.wb, cells * h) &&
                    take(w.bb, cells);
    if (!ok || pos != data.size()) {
        error = "X157MLP1: truncated or with trailing bytes";
        return false;
    }
    return true;
}

// The argmax rule of numpy and of the winner's tool: the lowest index on a tie.
int ArgMax(const float* v, int n) {
    int best = 0;
    for (int i = 1; i < n; ++i)
        if (v[i] > v[best]) best = i;
    return best;
}

} // namespace

bool LoadWeights(const std::string& path, const std::string& expectedSha256, Weights& out, std::string& error) {
    std::vector<unsigned char> data;
    if (!ReadBytes(path, data, error)) return false;
    if (expectedSha256.size() != 64) {
        error = "the expected sha256 must be 64 hex characters";
        return false;
    }
    const std::string got = Sha256Hex(data);
    if (got != expectedSha256) {
        error = "weights file sha256 is " + got + ", expected " + expectedSha256 + " (" + path + ")";
        return false;
    }
    return ParseWeights(data, out, error);
}

bool LoadSceneDescriptor(const std::string& path, SceneDescriptor& out, std::string& error) {
    std::vector<unsigned char> data;
    if (!ReadBytes(path, data, error)) return false;
    if (data.size() != 21 * sizeof(double)) {
        error = "scene file " + path + " must hold 21 float64";
        return false;
    }
    double v[21];
    std::memcpy(v, data.data(), sizeof(v));
    std::memcpy(out.target, v, 24);
    std::memcpy(out.up, v + 3, 24);
    std::memcpy(out.centroid, v + 6, 24);
    std::memcpy(out.extents, v + 9, 24);
    std::memcpy(out.cov, v + 12, 48);
    std::memcpy(out.axis, v + 18, 24);
    return true;
}

void BuildFeatures(const SceneDescriptor& s, float px, float py, float pz, float fovDeg, float* f) {
    const float dx = static_cast<float>(s.target[0]) - px, dy = static_cast<float>(s.target[1]) - py,
                dz = static_cast<float>(s.target[2]) - pz;
    const float radius = std::sqrt(dx * dx + dy * dy + dz * dz);
    const float nr = radius > 1e-4f ? radius : 1.0f;
    float cx = 0.0f, cy = 0.0f, cz = -1.0f;
    if (radius > 1e-6f) cx = dx / nr, cy = dy / nr, cz = dz / nr;
    float ux = static_cast<float>(s.up[0]), uy = static_cast<float>(s.up[1]), uz = static_cast<float>(s.up[2]);
    const float ul = std::sqrt(ux * ux + uy * uy + uz * uz);
    if (ul > 1e-6f) ux /= ul, uy /= ul, uz /= ul;
    else ux = 0.0f, uy = 1.0f, uz = 0.0f;
    const double theta = std::atan2(double(cz), double(cx));
    const double covScale = 1.0 / (double(nr) * double(nr));
    f[0] = px / nr, f[1] = py / nr, f[2] = pz / nr;
    f[3] = cx, f[4] = cy, f[5] = cz;
    f[6] = ux, f[7] = uy, f[8] = uz;
    f[9] = static_cast<float>(double(radius) * 0.1);
    f[10] = static_cast<float>(double(fovDeg) / 90.0);
    f[11] = static_cast<float>(std::sin(theta));
    f[12] = static_cast<float>(std::cos(theta));
    f[13] = static_cast<float>(std::sin(2.0 * theta));
    f[14] = static_cast<float>(std::cos(2.0 * theta));
    for (int i = 0; i < 3; ++i) {
        f[15 + i] = static_cast<float>(s.centroid[i] / double(nr));
        f[18 + i] = static_cast<float>(s.extents[i] / double(nr));
        f[27 + i] = static_cast<float>(s.axis[i]);
    }
    for (int i = 0; i < 6; ++i) f[21 + i] = static_cast<float>(s.cov[i] * covScale);
}

float OffsetGrid(const Weights& w, int bin) noexcept {
    return w.tLo + ((w.tHi - w.tLo) * float(bin)) / float(w.bins - 1);
}

// -- scalar network -------------------------------------------------------------------------------------------------

ScalarNet::ScalarNet(const Weights& w) : w_(&w), h1_(w.hidden), h2_(w.hidden) {}

void ScalarNet::Forward(const float* x, Output& out) {
    const Weights& w = *w_;
    const std::size_t in = w.in, h = w.hidden, k = w.bins;
    for (std::size_t o = 0; o < h; ++o) {
        float s = w.b1[o];
        const float* row = w.w1.data() + o * in;
        for (std::size_t i = 0; i < in; ++i) s += row[i] * x[i];
        h1_[o] = s / (1.0f + std::exp(-s));
    }
    for (std::size_t o = 0; o < h; ++o) {
        float s = w.b2[o];
        const float* row = w.w2.data() + o * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h1_[i];
        h2_[o] = s / (1.0f + std::exp(-s));
    }
    for (int o = 0; o < kClasses; ++o) {
        float s = w.bl[o];
        const float* row = w.wl.data() + std::size_t(o) * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h2_[i];
        out.logits[o] = s;
    }
    out.cls = ArgMax(out.logits, kClasses);
    for (std::size_t b = 0; b < k; ++b) {
        const std::size_t r = std::size_t(out.cls) * k + b;
        float s = w.bb[r];
        const float* row = w.wb.data() + r * h;
        for (std::size_t i = 0; i < h; ++i) s += row[i] * h2_[i];
        out.binRow[b] = s;
    }
    out.bin = ArgMax(out.binRow, static_cast<int>(k));
}

// -- dispatch -------------------------------------------------------------------------------------------------------

Network::Network(Weights weights, bool forceScalar) : weights_(std::move(weights)) {
    if (!forceScalar && CpuHasAvx2Fma()) avx2_ = std::make_unique<Avx2Net>(weights_);
    else scalar_ = std::make_unique<ScalarNet>(weights_);
}

void Network::Forward(const float* x, Output& out) {
    if (avx2_) avx2_->Forward(x, out);
    else scalar_->Forward(x, out);
}

std::size_t Network::ExtraBytes() const noexcept {
    std::size_t bytes = 0;
    if (avx2_) bytes += avx2_->Bytes();
    if (scalar_) bytes += (weights_.hidden * 2) * sizeof(float);
    return bytes;
}

} // namespace nosp::features::grid157
