#include "nosp/neural/ValidityRadiusMap.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <string>

static_assert(std::endian::native == std::endian::little, "ValidityRadiusMap requires little-endian architecture");

namespace nosp::neural {
namespace {

constexpr std::array<char, 8> kMagic{ 'N', 'O', 'S', 'P', 'V', 'R', 'M', '\0' };
constexpr std::uint32_t kMaxNearest = 8;
constexpr float kRadToDeg = 180.0f / 3.14159265358979f;

std::uint32_t Crc32(std::span<const std::uint8_t> bytes) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t b : bytes) {
        crc ^= b;
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

/// Append-only little-endian writer over a caller-owned byte vector.
class ByteWriter {
public:
    explicit ByteWriter(std::vector<std::uint8_t>& out) : out_(out) {}

    void Raw(const void* data, std::size_t n) {
        const auto* p = static_cast<const std::uint8_t*>(data);
        out_.insert(out_.end(), p, p + n);
    }
    void U8(std::uint8_t v) { Raw(&v, 1); }
    void U32(std::uint32_t v) { Raw(&v, 4); }
    void U64(std::uint64_t v) { Raw(&v, 8); }
    void F32(float v) { Raw(&v, 4); }

private:
    std::vector<std::uint8_t>& out_;
};

/// Bounds-checked little-endian reader.
class ByteReader {
public:
    explicit ByteReader(std::span<const std::uint8_t> in) : in_(in) {}

    void Raw(void* dst, std::size_t n) {
        if (n > in_.size() - pos_) {
            throw std::runtime_error("ValidityRadiusMap: truncated file");
        }
        std::memcpy(dst, in_.data() + pos_, n);
        pos_ += n;
    }
    std::uint8_t U8() { std::uint8_t v; Raw(&v, 1); return v; }
    std::uint32_t U32() { std::uint32_t v; Raw(&v, 4); return v; }
    std::uint64_t U64() { std::uint64_t v; Raw(&v, 8); return v; }
    float F32() { float v; Raw(&v, 4); return v; }
    [[nodiscard]] std::size_t Remaining() const noexcept { return in_.size() - pos_; }

private:
    std::span<const std::uint8_t> in_;
    std::size_t pos_ = 0;
};

std::string Hex64(std::uint64_t v) {
    char buf[32];
    std::snprintf(buf, sizeof(buf), "0x%016llx", static_cast<unsigned long long>(v));
    return buf;
}

/// Dot product.
float Dot(Vector3 a, Vector3 b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

Vector3 SafeNormalize(Vector3 v) noexcept {
    const float len = std::sqrt(Dot(v, v));
    if (len <= 1e-12f) {
        return { 0.0f, 0.0f, 1.0f };
    }
    return { v.x / len, v.y / len, v.z / len };
}

} // namespace

std::uint64_t ComputeMeshHash(std::span<const spatial::Triangle> tris) noexcept {
    std::uint64_t h = 1469598103934665603ull;  // FNV offset basis
    const auto mix = [&h](float f) {
        std::uint32_t bits;
        std::memcpy(&bits, &f, 4);
        for (int i = 0; i < 4; ++i) {
            h ^= static_cast<std::uint8_t>(bits >> (8 * i));
            h *= 1099511628211ull;  // FNV prime
        }
    };
    for (const auto& t : tris) {
        for (const Vector3 v : { t.v0, t.v1, t.v2 }) {
            mix(v.x);
            mix(v.y);
            mix(v.z);
        }
    }
    return h;
}

ValidityRadiusMap::ValidityRadiusMap(Vector3 center, float sceneRadius, std::uint64_t meshHash,
                                     std::uint64_t provenanceHash, std::vector<RadiusMapEntry> entries,
                                     float sampledDeltaR)
    : center_(center),
      sceneRadius_(sceneRadius),
      sampledDeltaR_(sampledDeltaR),
      meshHash_(meshHash),
      provenanceHash_(provenanceHash),
      entries_(std::move(entries)) {
    for (auto& e : entries_) {
        e.dir = SafeNormalize(e.dir);
    }
    if (!entries_.empty()) {
        minOrbit_ = std::numeric_limits<float>::infinity();
        maxOrbit_ = -std::numeric_limits<float>::infinity();
        for (const auto& e : entries_) {
            minOrbit_ = std::min(minOrbit_, e.orbitRadius);
            maxOrbit_ = std::max(maxOrbit_, e.orbitRadius);
        }
    }
}

ValidityRadiusMap ValidityRadiusMap::Load(const std::filesystem::path& path, std::uint64_t expectedMeshHash) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        throw std::runtime_error("ValidityRadiusMap: cannot open " + path.string());
    }
    std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

    constexpr std::size_t kMinHeaderBytes = 8 + 4 + 8 + 8 + 16 + 4;
    if (bytes.size() < kMinHeaderBytes + 4) {
        throw std::runtime_error("ValidityRadiusMap: file too small");
    }

    // CRC covers everything except the trailing 4 bytes.
    const std::span<const std::uint8_t> body(bytes.data(), bytes.size() - 4);
    ByteReader tail(std::span<const std::uint8_t>(bytes.data() + bytes.size() - 4, 4));
    const std::uint32_t storedCrc = tail.U32();
    if (Crc32(body) != storedCrc) {
        throw std::runtime_error("ValidityRadiusMap: CRC mismatch in " + path.string());
    }

    ByteReader r(body);
    std::array<char, 8> magic{};
    r.Raw(magic.data(), magic.size());
    if (magic != kMagic) {
        throw std::runtime_error("ValidityRadiusMap: bad magic in " + path.string());
    }
    const std::uint32_t version = r.U32();
    if (version != 1 && version != kVersion) {
        throw std::runtime_error("ValidityRadiusMap: unsupported version " + std::to_string(version));
    }
    const std::uint64_t meshHash = r.U64();
    const std::uint64_t provenanceHash = r.U64();
    Vector3 center{ r.F32(), r.F32(), r.F32() };
    const float sceneRadius = r.F32();
    float sampledDeltaR = 0.4f;
    if (version >= 2) {
        sampledDeltaR = r.F32();
    }
    const std::uint32_t count = r.U32();

    constexpr std::size_t kEntryBytes = 4 * 6 + 4;  // 3 dir + orbit + valid + look floats, then flags + 3 pad bytes
    if (r.Remaining() != static_cast<std::size_t>(count) * kEntryBytes) {
        throw std::runtime_error("ValidityRadiusMap: entry count does not match file size");
    }

    if (expectedMeshHash != 0 && meshHash != expectedMeshHash) {
        throw std::runtime_error("ValidityRadiusMap: mesh mismatch: map is for " + Hex64(meshHash) +
                                 ", expected " + Hex64(expectedMeshHash));
    }

    std::vector<RadiusMapEntry> entries;
    entries.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        RadiusMapEntry e;
        e.dir = { r.F32(), r.F32(), r.F32() };
        e.orbitRadius = r.F32();
        e.validRadius = r.F32();
        e.lookToleranceDeg = r.F32();
        e.flags = r.U8();
        r.U8();
        r.U8();
        r.U8();
        entries.push_back(e);
    }
    return ValidityRadiusMap(center, sceneRadius, meshHash, provenanceHash, std::move(entries), sampledDeltaR);
}

void ValidityRadiusMap::Save(const std::filesystem::path& path) const {
    std::vector<std::uint8_t> bytes;
    bytes.reserve(52 + entries_.size() * 28 + 4);
    ByteWriter w(bytes);
    w.Raw(kMagic.data(), kMagic.size());
    w.U32(kVersion);
    w.U64(meshHash_);
    w.U64(provenanceHash_);
    w.F32(center_.x);
    w.F32(center_.y);
    w.F32(center_.z);
    w.F32(sceneRadius_);
    w.F32(sampledDeltaR_);
    w.U32(static_cast<std::uint32_t>(entries_.size()));
    for (const auto& e : entries_) {
        w.F32(e.dir.x);
        w.F32(e.dir.y);
        w.F32(e.dir.z);
        w.F32(e.orbitRadius);
        w.F32(e.validRadius);
        w.F32(e.lookToleranceDeg);
        w.U8(e.flags);
        w.U8(0);
        w.U8(0);
        w.U8(0);
    }
    w.U32(Crc32(bytes));

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        throw std::runtime_error("ValidityRadiusMap: cannot write " + path.string());
    }
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    if (!out) {
        throw std::runtime_error("ValidityRadiusMap: write failed for " + path.string());
    }
}

float ValidityRadiusMap::KNearestMin(Vector3 dir, std::uint32_t k, bool useLook) const noexcept {
    if (entries_.empty()) {
        return 0.0f;
    }
    k = std::clamp<std::uint32_t>(k, 1u, kMaxNearest);
    k = std::min<std::uint32_t>(k, static_cast<std::uint32_t>(entries_.size()));

    // Top-k by direction similarity, kept in a fixed-size array (no allocation).
    std::array<float, kMaxNearest> bestDot{};
    std::array<std::uint32_t, kMaxNearest> bestIdx{};
    std::uint32_t filled = 0;
    const Vector3 unitDir = SafeNormalize(dir);

    for (std::uint32_t i = 0; i < entries_.size(); ++i) {
        const float d = Dot(unitDir, entries_[i].dir);
        if (filled < k) {
            std::uint32_t pos = filled++;
            while (pos > 0 && bestDot[pos - 1] < d) {
                bestDot[pos] = bestDot[pos - 1];
                bestIdx[pos] = bestIdx[pos - 1];
                --pos;
            }
            bestDot[pos] = d;
            bestIdx[pos] = i;
        } else if (d > bestDot[k - 1]) {
            std::uint32_t pos = k - 1;
            while (pos > 0 && bestDot[pos - 1] < d) {
                bestDot[pos] = bestDot[pos - 1];
                bestIdx[pos] = bestIdx[pos - 1];
                --pos;
            }
            bestDot[pos] = d;
            bestIdx[pos] = i;
        }
    }

    float result = std::numeric_limits<float>::infinity();
    for (std::uint32_t j = 0; j < k; ++j) {
        const RadiusMapEntry& e = entries_[bestIdx[j]];
        result = std::min(result, useLook ? e.lookToleranceDeg : e.validRadius);
    }
    return result;
}

float ValidityRadiusMap::NearestDirectionCos(Vector3 dir) const noexcept {
    if (entries_.empty()) {
        return -1.0f;
    }
    const Vector3 unitDir = SafeNormalize(dir);
    float best = -1.0f;
    for (const RadiusMapEntry& e : entries_) {
        best = std::max(best, Dot(unitDir, e.dir));
    }
    return best;
}

float ValidityRadiusMap::RadiusAt(Vector3 dir, std::uint32_t k) const noexcept {
    return KNearestMin(dir, k, false);
}

float ValidityRadiusMap::LookToleranceAt(Vector3 dir, std::uint32_t k) const noexcept {
    return KNearestMin(dir, k, true);
}

RadiusMapGate::RadiusMapGate(const ValidityRadiusMap& map, FallbackThresholds fixed) noexcept
    : map_(&map), fixed_(fixed) {}

bool RadiusMapGate::OutsideBand(const Camera3D& cam) const noexcept {
    if (map_->Entries().empty() || map_->SceneRadius() <= 0.0f) {
        return true;
    }
    // Radial coverage: the orbit radius must lie inside the sampled band.
    const float orbit = Vector3Distance(cam.position, map_->Center()) / map_->SceneRadius();
    const float minAllowed = std::max(0.0f, map_->MinOrbitRadius() - map_->SampledDeltaR());
    const float maxAllowed = map_->MaxOrbitRadius() + map_->SampledDeltaR();
    if (orbit < minAllowed || orbit > maxAllowed) {
        return true;
    }
    // Angular coverage: the direction must be near some sampled anchor. A pose at a
    // valid radius but far from every anchor direction is out of coverage.
    const Vector3 dir = SafeNormalize(Vector3Subtract(cam.position, map_->Center()));
    const float minCos = std::cos(fixed_.maxAnchorGapDeg / kRadToDeg);
    return map_->NearestDirectionCos(dir) < minCos;
}

bool RadiusMapGate::ShouldInfer(const Camera3D& now) noexcept {
    bool infer = true;
    if (hasRef_) {
        const float R = map_->SceneRadius() > 0.0f ? map_->SceneRadius() : 1.0f;
        const float deltaR = Vector3Distance(now.position, ref_.position) / R;

        const Vector3 refForward = Vector3Normalize(Vector3Subtract(ref_.target, ref_.position));
        const Vector3 nowForward = Vector3Normalize(Vector3Subtract(now.target, now.position));
        const float cosBeta = std::clamp(Dot(refForward, nowForward), -1.0f, 1.0f);
        const float betaDeg = std::acos(cosBeta) * kRadToDeg;

        const bool fallback = refFallback_ || OutsideBand(now);
        if (fallback) {
            ++telemetry_.fallbacks;
            infer = deltaR > fixed_.positionDeltaR || betaDeg > fixed_.angleDeg;
        } else {
            infer = deltaR > refRadius_ || betaDeg > refBetaDeg_;
        }
    }

    if (infer) {
        ++telemetry_.inferences;
    } else {
        ++telemetry_.skips;
    }
    return infer;
}

void RadiusMapGate::OnInferred(const Camera3D& at) noexcept {
    ref_ = at;
    hasRef_ = true;
    refFallback_ = OutsideBand(at);
    if (refFallback_) {
        refRadius_ = 0.0f;
        refBetaDeg_ = 0.0f;
        return;
    }
    const Vector3 dir = SafeNormalize(Vector3Subtract(at.position, map_->Center()));
    refRadius_ = map_->RadiusAt(dir);
    refBetaDeg_ = map_->LookToleranceAt(dir);
}

} // namespace nosp::neural
