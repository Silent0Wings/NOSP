#include "nosp/neural/AnisotropicRadiusMap.hpp"

#include "nosp/math/Crc32.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>

namespace nosp::neural {

// ---------------------------------------------------------------- octahedral

namespace {
inline float SignNZ(float v) noexcept { return v >= 0.0f ? 1.0f : -1.0f; }
} // namespace

std::array<float, 2> OctEncode(const Vec3f& d) noexcept {
    const float l1 = std::fabs(d[0]) + std::fabs(d[1]) + std::fabs(d[2]);
    if (!(l1 > 0.0f)) return {0.5f, 0.5f};
    float x = d[0] / l1, y = d[1] / l1;
    const float z = d[2] / l1;
    if (z < 0.0f) {
        const float ox = x, oy = y;
        x = (1.0f - std::fabs(oy)) * SignNZ(ox);
        y = (1.0f - std::fabs(ox)) * SignNZ(oy);
    }
    return {x * 0.5f + 0.5f, y * 0.5f + 0.5f};
}

Vec3f OctDecode(float u, float v) noexcept {
    float x = u * 2.0f - 1.0f, y = v * 2.0f - 1.0f;
    const float z = 1.0f - std::fabs(x) - std::fabs(y);
    if (z < 0.0f) {
        const float ox = x, oy = y;
        x = (1.0f - std::fabs(oy)) * SignNZ(ox);
        y = (1.0f - std::fabs(ox)) * SignNZ(oy);
    }
    const float len = std::sqrt(x * x + y * y + z * z);
    return {x / len, y / len, z / len};
}

int OctBin(const Vec3f& dir) noexcept {
    const auto uv = OctEncode(dir);
    const int ix = std::clamp(static_cast<int>(uv[0] * 4.0f), 0, 3);
    const int iy = std::clamp(static_cast<int>(uv[1] * 4.0f), 0, 3);
    return ix + 4 * iy;
}

Vec3f OctBinCenter(int bin) noexcept {
    const int ix = bin & 3, iy = (bin >> 2) & 3;
    return OctDecode((static_cast<float>(ix) + 0.5f) * 0.25f, (static_cast<float>(iy) + 0.5f) * 0.25f);
}

// ------------------------------------------------------------ log quantizer

float LogQuantizer::Decode(std::uint8_t q) const noexcept {
    if (q == 0) return 0.0f;
    const double t = static_cast<double>(q - 1) / 254.0;
    return static_cast<float>(static_cast<double>(rMin) *
                              std::pow(static_cast<double>(rMax) / static_cast<double>(rMin), t));
}

std::uint8_t LogQuantizer::Encode(float r) const noexcept {
    if (!(r >= rMin)) return 0; // also catches NaN, negatives
    if (r >= rMax) return 255;
    const double t = std::log(static_cast<double>(r) / static_cast<double>(rMin)) /
                     std::log(static_cast<double>(rMax) / static_cast<double>(rMin));
    int q = 1 + static_cast<int>(std::floor(t * 254.0));
    q = std::clamp(q, 1, 255);
    while (q > 1 && Decode(static_cast<std::uint8_t>(q)) > r) --q; // guarantee round-down
    if (Decode(static_cast<std::uint8_t>(q)) > r) return 0;
    return static_cast<std::uint8_t>(q);
}

float LogQuantizer::RelativeStep() const noexcept {
    return static_cast<float>(std::pow(static_cast<double>(rMax) / static_cast<double>(rMin), 1.0 / 254.0) - 1.0);
}

// ------------------------------------------------------------------ conformal

ConformalResult ConformalLowerBound(std::span<const float> radii, double alpha) {
    ConformalResult res;
    res.n = radii.size();
    if (res.n == 0 || !(alpha > 0.0) || !(alpha < 1.0)) return res;
    const double nn = static_cast<double>(res.n);
    res.k = static_cast<std::size_t>(std::ceil((nn + 1.0) * (1.0 - alpha) - 1e-9));
    res.level = static_cast<double>(res.k) / nn;
    if (res.k > res.n || res.k == 0) return res; // not enough data: bound 0, ok=false
    std::vector<float> sorted(radii.begin(), radii.end());
    const std::size_t rank = res.n - res.k; // 0-based index of the (n-k+1)-th smallest
    std::nth_element(sorted.begin(), sorted.begin() + static_cast<std::ptrdiff_t>(rank), sorted.end());
    res.bound = std::max(0.0f, sorted[rank]);
    res.ok = true;
    return res;
}

double EmpiricalCoverage(std::span<const float> radii, float bound) noexcept {
    if (radii.empty()) return 1.0;
    std::size_t hit = 0;
    for (const float r : radii) hit += (r >= bound) ? 1u : 0u;
    return static_cast<double>(hit) / static_cast<double>(radii.size());
}

// ------------------------------------------------------------------ hashing

std::uint64_t HashBytes(const void* data, std::size_t size, std::uint64_t seed) noexcept {
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint64_t h = seed;
    for (std::size_t i = 0; i < size; ++i) {
        h ^= p[i];
        h *= 0x100000001b3ull;
    }
    return h;
}

const char* ToString(LoadStatus s) noexcept {
    switch (s) {
        case LoadStatus::Ok: return "ok";
        case LoadStatus::FileError: return "file_error";
        case LoadStatus::Truncated: return "truncated";
        case LoadStatus::BadMagic: return "bad_magic";
        case LoadStatus::BadVersion: return "bad_version";
        case LoadStatus::CrcMismatch: return "crc_mismatch";
        case LoadStatus::StaleMesh: return "stale_mesh";
    }
    return "unknown";
}

// ------------------------------------------------------------------------ map

void AnisotropicRadiusMap::SetAnchors(std::vector<AnisoAnchor> anchors) {
    anchors_ = std::move(anchors);
}

AnisotropicRadiusMap AnisotropicRadiusMap::Calibrate(std::span<const Vec3f> anchorPositions,
                                                     std::span<const RadiusSample> calibration,
                                                     double alpha, const LogQuantizer& quant,
                                                     const WorkloadFingerprint& fp,
                                                     std::span<const RadiusSample> holdout,
                                                     CalibrationReport* report) {
    AnisotropicRadiusMap map;
    map.quantizer = quant;
    map.alpha = static_cast<float>(alpha);
    map.fingerprint = fp;
    const std::size_t na = anchorPositions.size();
    std::vector<std::vector<float>> cells(na * kAnisoDirBins);
    for (const RadiusSample& s : calibration) {
        if (s.anchor >= na) continue;
        cells[s.anchor * kAnisoDirBins + static_cast<std::size_t>(OctBin(s.dir))].push_back(s.radius);
    }
    std::vector<AnisoAnchor> anchors(na);
    std::vector<float> bound(na * kAnisoDirBins, 0.0f);
    CalibrationReport rep;
    rep.cells = cells.size();
    for (std::size_t a = 0; a < na; ++a) {
        anchors[a].pos = anchorPositions[a];
        for (int b = 0; b < kAnisoDirBins; ++b) {
            const std::size_t cell = a * kAnisoDirBins + static_cast<std::size_t>(b);
            const ConformalResult r = ConformalLowerBound(cells[cell], alpha);
            if (r.ok) {
                ++rep.cellsCalibrated;
                anchors[a].q[static_cast<std::size_t>(b)] = quant.Encode(r.bound);
                bound[cell] = quant.Decode(anchors[a].q[static_cast<std::size_t>(b)]);
            } else {
                ++rep.cellsUncalibrated; // q stays 0: always infer
            }
        }
    }
    if (!holdout.empty()) {
        std::size_t hit = 0, used = 0;
        for (const RadiusSample& s : holdout) {
            if (s.anchor >= na) continue;
            ++used;
            hit += (s.radius >= bound[s.anchor * kAnisoDirBins + static_cast<std::size_t>(OctBin(s.dir))]) ? 1u : 0u;
        }
        rep.holdoutSamples = used;
        rep.holdoutCoverage = used ? static_cast<double>(hit) / static_cast<double>(used) : 1.0;
    }
    map.calibratedCoverage = static_cast<float>(rep.holdoutCoverage);
    map.SetAnchors(std::move(anchors));
    map.lipschitz = map.EstimateLipschitz();
    if (report) *report = rep;
    return map;
}

float AnisotropicRadiusMap::EstimateLipschitz(int k, double percentile) const {
    const std::size_t n = anchors_.size();
    if (n < 2) return 0.0f;
    k = std::clamp(k, 1, static_cast<int>(n) - 1);
    std::vector<float> ratios;
    std::vector<std::pair<float, std::size_t>> d(n);
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t j = 0; j < n; ++j) {
            const float dx = anchors_[i].pos[0] - anchors_[j].pos[0];
            const float dy = anchors_[i].pos[1] - anchors_[j].pos[1];
            const float dz = anchors_[i].pos[2] - anchors_[j].pos[2];
            d[j] = {i == j ? std::numeric_limits<float>::infinity() : std::sqrt(dx * dx + dy * dy + dz * dz), j};
        }
        std::partial_sort(d.begin(), d.begin() + k, d.end());
        for (int m = 0; m < k; ++m) {
            const auto& nb = d[static_cast<std::size_t>(m)];
            if (!(nb.first > 1e-9f)) continue;
            for (int b = 0; b < kAnisoDirBins; ++b) {
                const float ri = quantizer.Decode(anchors_[i].q[static_cast<std::size_t>(b)]);
                const float rj = quantizer.Decode(anchors_[nb.second].q[static_cast<std::size_t>(b)]);
                ratios.push_back(std::fabs(ri - rj) / nb.first);
            }
        }
    }
    if (ratios.empty()) return 0.0f;
    std::sort(ratios.begin(), ratios.end());
    const std::size_t rank = static_cast<std::size_t>(std::ceil(percentile * static_cast<double>(ratios.size())));
    return ratios[std::clamp<std::size_t>(rank == 0 ? 0 : rank - 1, 0, ratios.size() - 1)];
}

float AnisotropicRadiusMap::AnchorRadius(std::size_t i, const Vec3f& dir) const noexcept {
    return quantizer.Decode(anchors_[i].q[static_cast<std::size_t>(OctBin(dir))]);
}

float AnisotropicRadiusMap::RadiusAt(const Vec3f& x) const noexcept {
    const std::size_t n = anchors_.size();
    if (fallback_ || n == 0) return 0.0f;

    const bool all = (kNearest <= 0) || static_cast<std::size_t>(kNearest) >= n;
    const std::size_t k = all ? n : static_cast<std::size_t>(std::min(kNearest, kAnisoMaxK));

    float best = std::numeric_limits<float>::infinity();
    auto eval = [&](std::size_t i) noexcept {
        const AnisoAnchor& a = anchors_[i];
        const float dx = x[0] - a.pos[0], dy = x[1] - a.pos[1], dz = x[2] - a.pos[2];
        const float dist = std::sqrt(dx * dx + dy * dy + dz * dz);
        float r;
        if (dist < 1e-9f) {
            std::uint8_t qmin = 255;
            for (const std::uint8_t q : a.q) qmin = std::min(qmin, q);
            r = quantizer.Decode(qmin);
        } else {
            r = quantizer.Decode(a.q[static_cast<std::size_t>(OctBin({dx, dy, dz}))]);
        }
        best = std::min(best, r - lipschitz * dist);
    };

    if (all) {
        for (std::size_t i = 0; i < n; ++i) eval(i);
    } else {
        // Window of the k nearest anchors by squared distance (fixed-size, no heap).
        std::array<std::size_t, kAnisoMaxK> idx{};
        std::array<float, kAnisoMaxK> d2{};
        std::size_t count = 0;
        for (std::size_t i = 0; i < n; ++i) {
            const float dx = x[0] - anchors_[i].pos[0], dy = x[1] - anchors_[i].pos[1],
                        dz = x[2] - anchors_[i].pos[2];
            const float dist2 = dx * dx + dy * dy + dz * dz;
            std::size_t p;
            if (count < k) {
                p = count++;
            } else if (dist2 < d2[k - 1]) {
                p = k - 1;
            } else {
                continue;
            }
            while (p > 0 && d2[p - 1] > dist2) { d2[p] = d2[p - 1]; idx[p] = idx[p - 1]; --p; }
            d2[p] = dist2;
            idx[p] = i;
        }
        for (std::size_t m = 0; m < count; ++m) eval(idx[m]);
    }
    return std::max(best, 0.0f);
}

// ---------------------------------------------------------------- persistence

namespace {

template <typename T>
void Put(std::vector<std::uint8_t>& b, T v) {
    std::uint8_t tmp[sizeof(T)];
    std::memcpy(tmp, &v, sizeof(T)); // little-endian host (static_assert in Serialize)
    b.insert(b.end(), tmp, tmp + sizeof(T));
}

template <typename T>
bool Get(std::span<const std::uint8_t> b, std::size_t& off, T& v) {
    if (off + sizeof(T) > b.size()) return false;
    std::memcpy(&v, b.data() + off, sizeof(T));
    off += sizeof(T);
    return true;
}

constexpr std::size_t kHeaderBytes = 4 + 4 + 8 + 8 + 4 * 5 + 4;
constexpr std::size_t kAnchorBytes = 12 + kAnisoDirBins;

} // namespace

std::vector<std::uint8_t> AnisotropicRadiusMap::Serialize() const {
    static_assert(std::endian::native == std::endian::little, "format is little-endian");
    std::vector<std::uint8_t> b;
    b.reserve(kHeaderBytes + anchors_.size() * kAnchorBytes + 4);
    Put<std::uint32_t>(b, kAnisoMagic);
    Put<std::uint32_t>(b, kAnisoVersion);
    Put<std::uint64_t>(b, fingerprint.meshHash);
    Put<std::uint64_t>(b, fingerprint.rayHash);
    Put<float>(b, lipschitz);
    Put<float>(b, alpha);
    Put<float>(b, quantizer.rMin);
    Put<float>(b, quantizer.rMax);
    Put<float>(b, calibratedCoverage);
    Put<std::uint32_t>(b, static_cast<std::uint32_t>(anchors_.size()));
    for (const AnisoAnchor& a : anchors_) {
        for (const float c : a.pos) Put<float>(b, c);
        b.insert(b.end(), a.q.begin(), a.q.end());
    }
    Put<std::uint32_t>(b, math::Crc32(b.data(), b.size()));
    return b;
}

bool AnisotropicRadiusMap::Save(const std::string& path) const {
    const auto bytes = Serialize();
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) return false;
    f.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    return static_cast<bool>(f);
}

AnisotropicRadiusMap::LoadResult AnisotropicRadiusMap::Deserialize(
    std::span<const std::uint8_t> bytes, std::optional<std::uint64_t> expectedMeshHash,
    std::optional<std::uint64_t> expectedRayHash, AnisotropicRadiusMap& out) {
    LoadResult res;
    if (bytes.size() < kHeaderBytes + 4) { res.status = LoadStatus::Truncated; return res; }
    std::size_t off = 0;
    std::uint32_t magic = 0, version = 0;
    Get(bytes, off, magic);
    Get(bytes, off, version);
    if (magic != kAnisoMagic) { res.status = LoadStatus::BadMagic; return res; }
    if (version != kAnisoVersion) { res.status = LoadStatus::BadVersion; return res; }
    std::uint32_t stored = 0;
    std::memcpy(&stored, bytes.data() + bytes.size() - 4, 4);
    if (math::Crc32(bytes.data(), bytes.size() - 4) != stored) { res.status = LoadStatus::CrcMismatch; return res; }

    AnisotropicRadiusMap m;
    std::uint32_t count = 0;
    Get(bytes, off, m.fingerprint.meshHash);
    Get(bytes, off, m.fingerprint.rayHash);
    Get(bytes, off, m.lipschitz);
    Get(bytes, off, m.alpha);
    Get(bytes, off, m.quantizer.rMin);
    Get(bytes, off, m.quantizer.rMax);
    Get(bytes, off, m.calibratedCoverage);
    Get(bytes, off, count);
    if (bytes.size() != kHeaderBytes + static_cast<std::size_t>(count) * kAnchorBytes + 4) {
        res.status = LoadStatus::Truncated;
        return res;
    }
    if (expectedMeshHash && *expectedMeshHash != m.fingerprint.meshHash) {
        res.status = LoadStatus::StaleMesh;
        return res;
    }
    m.anchors_.resize(count);
    for (AnisoAnchor& a : m.anchors_) {
        for (float& c : a.pos) Get(bytes, off, c);
        std::memcpy(a.q.data(), bytes.data() + off, kAnisoDirBins);
        off += kAnisoDirBins;
    }
    res.workloadMatched = !(expectedRayHash && *expectedRayHash != m.fingerprint.rayHash);
    m.fallback_ = !res.workloadMatched;
    res.status = LoadStatus::Ok;
    out = std::move(m);
    return res;
}

AnisotropicRadiusMap::LoadResult AnisotropicRadiusMap::Load(
    const std::string& path, std::optional<std::uint64_t> expectedMeshHash,
    std::optional<std::uint64_t> expectedRayHash, AnisotropicRadiusMap& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return {};
    std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return Deserialize(bytes, expectedMeshHash, expectedRayHash, out);
}

} // namespace nosp::neural
