// App copy of winner 231's x231_net.cpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 8ed2fbb5e82adfca...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
#if defined(_MSC_VER)
#pragma warning(disable : 4100) // unused parameter: the winner's tool is built without this warning; the copy keeps its code
#endif
// x231_net - idea 231: loader and scalar forward pass of the one-network fall-back (see x231_net.hpp; plan_231 3.3).
// Loading allocates and checks every value; Forward does not allocate. Files are little endian and read with memcpy.
#include "nosp/features/X231Net.hpp"

#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::features::x231 {
namespace {

static_assert(std::endian::native == std::endian::little, "x231 net file is little endian");

constexpr std::size_t kHeadInts = 8;
constexpr std::int32_t kNetVersion = 1;
constexpr std::uint64_t kMaxWidth = std::uint64_t{1} << 16;  // a layer wider than this is refused (keeps sizes exact)
constexpr std::uint64_t kMaxCells = std::uint64_t{1} << 24;  // a cell count above this is refused (outputs fit int)

// Reads a whole file into bytes (loader only).
bool ReadFile(const std::string& path, std::vector<unsigned char>& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

// Copies count floats from the byte buffer at pos and advances pos (the caller checked the size first).
void TakeFloats(const std::vector<unsigned char>& bytes, std::size_t& pos, std::size_t count, std::vector<float>& out) {
    out.resize(count);
    if (count) std::memcpy(out.data(), bytes.data() + pos, count * sizeof(float));
    pos += count * sizeof(float);
}

// True when every value of the list is finite.
bool AllFinite(const std::vector<float>& v) {
    for (const float x : v) {
        if (!std::isfinite(x)) return false;
    }
    return true;
}

}  // namespace

bool Net::Load(const std::string& path, std::uint32_t cellCount, std::string& err) {
    std::vector<unsigned char> bytes;
    if (!ReadFile(path, bytes, err)) return false;
    constexpr std::size_t kHeadBytes = kHeadInts * sizeof(std::int32_t);
    constexpr std::size_t kNormBytes = 2 * kNetInputs * sizeof(float);
    if (bytes.size() < kHeadBytes + kNormBytes) {
        err = "short net file: " + path;
        return false;
    }
    std::int32_t head[kHeadInts];
    std::memcpy(head, bytes.data(), sizeof head);
    if (head[0] != kNetMagic) {
        err = "not a net file: " + path;
        return false;
    }
    if (head[1] != kNetVersion) {
        err = "net file version is not 1: " + path;
        return false;
    }
    if (head[2] != kNetInputs) {
        err = "net file input count is not 8: " + path;
        return false;
    }
    if (static_cast<std::uint64_t>(cellCount) >= kMaxCells) {
        err = "cell count too large for a net file: " + path;
        return false;
    }
    const std::int64_t h1 = head[3], h2 = head[4], nOut = head[5];
    if (h1 < 1 || static_cast<std::uint64_t>(h1) > kMaxWidth || h2 < 1 || static_cast<std::uint64_t>(h2) > kMaxWidth) {
        err = "net file hidden width out of range: " + path;
        return false;
    }
    if (nOut != static_cast<std::int64_t>(cellCount) + 1 || head[6] != static_cast<std::int32_t>(cellCount)) {
        err = "net file cell count differs from the scene: " + path;
        return false;
    }

    // Expected size from the counts (every count is bounded above, so the 64-bit sum cannot overflow).
    const std::uint64_t uh1 = static_cast<std::uint64_t>(h1), uh2 = static_cast<std::uint64_t>(h2);
    const std::uint64_t uOut = static_cast<std::uint64_t>(nOut);
    const std::uint64_t floats = uh1 * kNetInputs + uh1 + uh2 * uh1 + uh2 + uOut * uh2 + uOut;
    const std::uint64_t expect = kHeadBytes + kNormBytes + floats * sizeof(float);
    if (expect != bytes.size()) {
        err = "net file size does not match its counts: " + path;
        return false;
    }

    std::size_t pos = kHeadBytes;
    std::memcpy(mean_, bytes.data() + pos, sizeof mean_);
    pos += sizeof mean_;
    std::memcpy(std_, bytes.data() + pos, sizeof std_);
    pos += sizeof std_;
    for (int k = 0; k < kNetInputs; ++k) {
        if (!std::isfinite(mean_[k]) || !std::isfinite(std_[k]) || !(std_[k] > 0.0f)) {
            err = "net file normalisation is not finite or has a std not above 0: " + path;
            return false;
        }
    }

    h1_ = static_cast<int>(h1);
    h2_ = static_cast<int>(h2);
    nOut_ = static_cast<int>(nOut);
    TakeFloats(bytes, pos, uh1 * kNetInputs, w1_);
    TakeFloats(bytes, pos, uh1, b1_);
    TakeFloats(bytes, pos, uh2 * uh1, w2_);
    TakeFloats(bytes, pos, uh2, b2_);
    TakeFloats(bytes, pos, uOut * uh2, w3_);
    TakeFloats(bytes, pos, uOut, b3_);
    if (!AllFinite(w1_) || !AllFinite(b1_) || !AllFinite(w2_) || !AllFinite(b2_) || !AllFinite(w3_) || !AllFinite(b3_)) {
        err = "net file has a weight that is not finite: " + path;
        return false;
    }
    s1_.assign(uh1, 0.0f);
    s2_.assign(uh2, 0.0f);
    return true;
}

void Net::Forward(const float f[kNetInputs], float* out) const noexcept {
    float x[kNetInputs];
    for (int k = 0; k < kNetInputs; ++k) x[k] = (f[k] - mean_[k]) / std_[k];

    float* a1 = s1_.data();
    for (int j = 0; j < h1_; ++j) {
        float acc = b1_[static_cast<std::size_t>(j)];
        const float* row = w1_.data() + static_cast<std::size_t>(j) * kNetInputs;
        for (int k = 0; k < kNetInputs; ++k) acc += row[k] * x[k];
        a1[j] = acc > 0.0f ? acc : 0.0f;
    }

    float* a2 = s2_.data();
    for (int j = 0; j < h2_; ++j) {
        float acc = b2_[static_cast<std::size_t>(j)];
        const float* row = w2_.data() + static_cast<std::size_t>(j) * h1_;
        for (int i = 0; i < h1_; ++i) acc += row[i] * a1[i];
        a2[j] = acc > 0.0f ? acc : 0.0f;
    }

    for (int o = 0; o < nOut_; ++o) {
        float acc = b3_[static_cast<std::size_t>(o)];
        const float* row = w3_.data() + static_cast<std::size_t>(o) * h2_;
        for (int j = 0; j < h2_; ++j) acc += row[j] * a2[j];
        out[o] = acc;
    }
}

int Net::Outputs() const noexcept { return nOut_; }

std::size_t Net::Bytes() const noexcept {
    const std::size_t floats = w1_.size() + b1_.size() + w2_.size() + b2_.size() + w3_.size() + b3_.size() + s1_.size() +
                               s2_.size() + 2 * kNetInputs;
    return floats * sizeof(float);
}

}  // namespace nosp::features::x231
