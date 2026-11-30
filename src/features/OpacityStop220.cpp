// Idea 220: the opacity stop core (see include/nosp/features/OpacityStop220.hpp).
// Ported from idea 219's timed copy of the engine's CPU rasterizer (x219_raster.cpp) and its .ksplat reader (x219_ksplat.cpp).
// The arithmetic is theirs, expression for expression. The stop test is theirs: after each blend, T < stop level ends the
// pixel. The reader is fixed to the record's settings, which idea 219's decode report confirmed: the first stored rotation
// value is w, and the colour bytes are display values.

#include "nosp/features/OpacityStop220.hpp"

#include "nosp/math/Frustum.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <limits>
#include <string>
#include <utility>
#include <vector>

namespace nosp::features {
namespace {

using nosp::render::SplatCloud;

constexpr double kPiD = 3.14159265358979323846;
constexpr std::size_t kRadixPasses = 8;
constexpr std::size_t kRadixBuckets = 256;
/// Same constant as the engine (ln(1/255) rounded down): a splat whose power is below it is skipped.
constexpr float kSkipPower = -5.6f;
constexpr std::size_t kKsplatHeaderBytes = 4096;
constexpr std::size_t kKsplatSectionHeaderBytes = 1024;
constexpr std::uint32_t kKsplatDefaultScaleRange = 32767;

// ---- Reader (x219_ksplat.cpp, fixed to the record's settings) ----

/// One section header of a .ksplat file (the fields the decoder uses).
struct KsplatSection {
    std::uint32_t splatCount = 0;
    std::uint32_t maxSplatCount = 0;
    std::uint32_t bucketSize = 0;
    std::uint32_t bucketCount = 0;
    float bucketBlockSize = 0.0f;
    std::uint16_t bucketStorageBytes = 0;
    std::uint32_t compressionScaleRange = 0;
    std::uint32_t fullBucketCount = 0;
    std::uint32_t partialBucketCount = 0;
    std::uint16_t shDegree = 0;
    std::uint32_t bytesPerSplat = 0;
    std::uint64_t dataOffset = 0;
    std::uint64_t sizeBytes = 0;
    std::uint64_t partialLengthSum = 0;
};

/// The file header and the section headers of a .ksplat file.
struct KsplatHeader {
    std::uint16_t compressionLevel = 0;
    std::uint32_t maxSectionCount = 0;
    std::uint32_t sectionCount = 0;
    std::uint32_t splatCount = 0;
    std::vector<KsplatSection> sections;
    std::uint64_t expectedFileBytes = 0;
};

template <typename T>
[[nodiscard]] T ReadLe(const std::uint8_t* p) noexcept {
    T v{};
    std::memcpy(&v, p, sizeof v); // the build target is little endian (x64)
    return v;
}

/// IEEE 754 half float (16 bits) to float.
[[nodiscard]] float HalfToFloat(std::uint16_t h) noexcept {
    const std::uint32_t sign = (static_cast<std::uint32_t>(h) & 0x8000u) << 16;
    const std::uint32_t exp = (static_cast<std::uint32_t>(h) >> 10) & 0x1Fu;
    std::uint32_t mant = static_cast<std::uint32_t>(h) & 0x3FFu;
    std::uint32_t bits = 0;
    if (exp == 0) {
        if (mant == 0) {
            bits = sign; // signed zero
        } else {
            // Subnormal half: shift the mantissa up until its top bit is set.
            int e = -1;
            do {
                ++e;
                mant <<= 1;
            } while ((mant & 0x400u) == 0u);
            mant &= 0x3FFu;
            bits = sign | (static_cast<std::uint32_t>(127 - 15 - e) << 23) | (mant << 13);
        }
    } else if (exp == 31) {
        bits = sign | 0x7F800000u | (mant << 13); // infinity or NaN
    } else {
        bits = sign | ((exp + (127 - 15)) << 23) | (mant << 13);
    }
    float out = 0.0f;
    std::memcpy(&out, &bits, sizeof out);
    return out;
}

/// Bytes of one splat record for a compression level (0, 1, 2) and a harmonics degree (0, 1, 2); 0 when unknown.
[[nodiscard]] std::uint32_t BytesPerSplat(unsigned level, unsigned shDegree) noexcept {
    if (level > 2 || shDegree > 2) {
        return 0;
    }
    const std::uint32_t base = level == 0 ? 44u : 24u;
    const std::uint32_t perValue = level == 0 ? 4u : (level == 1 ? 2u : 1u);
    const std::uint32_t values = shDegree == 0 ? 0u : (shDegree == 1 ? 9u : 24u);
    return base + perValue * values;
}

/// Parses the file header and the section headers with the round-number checks (version 0.1, known level and degree, the
/// bucket counts of each section, the section sizes adding up to the file size, the splat counts adding up to the header's).
[[nodiscard]] bool ParseHeader(const std::vector<std::uint8_t>& bytes, KsplatHeader& out, std::string& err) {
    if (bytes.size() < kKsplatHeaderBytes) {
        err = "file is shorter than the 4096-byte header";
        return false;
    }
    const std::uint8_t* b = bytes.data();
    const std::uint8_t versionMajor = b[0];
    const std::uint8_t versionMinor = b[1];
    out.maxSectionCount = ReadLe<std::uint32_t>(b + 4);
    out.sectionCount = ReadLe<std::uint32_t>(b + 8);
    out.splatCount = ReadLe<std::uint32_t>(b + 16);
    out.compressionLevel = ReadLe<std::uint16_t>(b + 20);
    if (versionMajor != 0 || versionMinor != 1) {
        err = "version is not 0.1";
        return false;
    }
    if (out.compressionLevel > 2) {
        err = "unknown compression level " + std::to_string(out.compressionLevel);
        return false;
    }
    if (out.sectionCount == 0 || out.sectionCount > out.maxSectionCount || out.maxSectionCount > 65536u) {
        err = "bad section counts";
        return false;
    }
    const std::uint64_t headersEnd = static_cast<std::uint64_t>(kKsplatHeaderBytes) +
                                     static_cast<std::uint64_t>(kKsplatSectionHeaderBytes) * out.maxSectionCount;
    if (bytes.size() < headersEnd) {
        err = "file is shorter than its section headers";
        return false;
    }

    std::uint64_t offset = headersEnd;
    std::uint64_t splatSum = 0;
    out.sections.clear();
    out.sections.reserve(out.sectionCount);
    for (std::uint32_t s = 0; s < out.sectionCount; ++s) {
        const std::uint8_t* h = b + kKsplatHeaderBytes + kKsplatSectionHeaderBytes * static_cast<std::size_t>(s);
        KsplatSection sec;
        sec.splatCount = ReadLe<std::uint32_t>(h + 0);
        sec.maxSplatCount = ReadLe<std::uint32_t>(h + 4);
        sec.bucketSize = ReadLe<std::uint32_t>(h + 8);
        sec.bucketCount = ReadLe<std::uint32_t>(h + 12);
        sec.bucketBlockSize = ReadLe<float>(h + 16);
        sec.bucketStorageBytes = ReadLe<std::uint16_t>(h + 20);
        sec.compressionScaleRange = ReadLe<std::uint32_t>(h + 24);
        sec.fullBucketCount = ReadLe<std::uint32_t>(h + 32);
        sec.partialBucketCount = ReadLe<std::uint32_t>(h + 36);
        sec.shDegree = ReadLe<std::uint16_t>(h + 40);
        const std::string where = "section " + std::to_string(s) + ": ";

        sec.bytesPerSplat = BytesPerSplat(out.compressionLevel, sec.shDegree);
        if (sec.bytesPerSplat == 0) {
            err = where + "unknown harmonics degree";
            return false;
        }
        if (sec.splatCount > sec.maxSplatCount) {
            err = where + "splat count above its max splat count";
            return false;
        }
        if (out.compressionLevel >= 1) {
            if (sec.bucketStorageBytes != 12) {
                err = where + "bucket storage is not 12 bytes";
                return false;
            }
            if (sec.bucketSize == 0 || !(sec.bucketBlockSize > 0.0f) || !std::isfinite(sec.bucketBlockSize)) {
                err = where + "bad bucket size or block size";
                return false;
            }
        }
        if (static_cast<std::uint64_t>(sec.fullBucketCount) + sec.partialBucketCount > sec.bucketCount) {
            err = where + "full plus partly filled buckets exceed the bucket count";
            return false;
        }
        sec.dataOffset = offset;
        sec.sizeBytes = static_cast<std::uint64_t>(sec.bytesPerSplat) * sec.maxSplatCount +
                        static_cast<std::uint64_t>(sec.bucketStorageBytes) * sec.bucketCount +
                        4ull * sec.partialBucketCount;
        if (offset + sec.sizeBytes > bytes.size()) {
            err = where + "its data runs past the end of the file";
            return false;
        }
        for (std::uint32_t k = 0; k < sec.partialBucketCount; ++k) {
            sec.partialLengthSum += ReadLe<std::uint32_t>(b + offset + 4ull * k);
        }
        if (out.compressionLevel >= 1) {
            const std::uint64_t held = static_cast<std::uint64_t>(sec.fullBucketCount) * sec.bucketSize +
                                       sec.partialLengthSum;
            if (held != sec.splatCount) {
                err = where + "bucket lengths do not add up to the splat count";
                return false;
            }
        }
        splatSum += sec.splatCount;
        offset += sec.sizeBytes;
        out.sections.push_back(sec);
    }
    out.expectedFileBytes = offset;
    if (offset != bytes.size()) {
        err = "section sizes do not add up to the file size";
        return false;
    }
    if (splatSum != out.splatCount) {
        err = "section splat counts do not add up to the header's count";
        return false;
    }
    return true;
}

/// Decodes the first \p limit splats (in file order) into \p cloud, which must already hold \p limit entries.
[[nodiscard]] bool DecodeSplats(const std::vector<std::uint8_t>& bytes, const KsplatHeader& hd, std::size_t limit,
                                SplatCloud& cloud, std::string& err) {
    const unsigned level = hd.compressionLevel;
    // Offsets inside one record.
    const std::size_t offScale = level == 0 ? 12u : 6u;
    const std::size_t offRot = level == 0 ? 24u : 12u;
    const std::size_t offColour = level == 0 ? 40u : 20u;

    std::size_t g = 0; // global splat index
    for (const KsplatSection& sec : hd.sections) {
        if (g >= limit) {
            break;
        }
        const std::uint8_t* base = bytes.data() + sec.dataOffset;
        const std::uint8_t* partialLengths = base;
        const std::uint8_t* bucketCentres = base + 4ull * sec.partialBucketCount;
        const std::uint8_t* records = bucketCentres + static_cast<std::uint64_t>(sec.bucketStorageBytes) *
                                                          sec.bucketCount;
        const std::uint32_t range = sec.compressionScaleRange != 0 ? sec.compressionScaleRange
                                                                   : kKsplatDefaultScaleRange;
        const float factor = sec.bucketBlockSize * 0.5f / static_cast<float>(range);
        const float rangeF = static_cast<float>(range);
        const std::uint64_t fullSplats = static_cast<std::uint64_t>(sec.fullBucketCount) * sec.bucketSize;

        // Walk of the partly filled buckets: partialIndex is the current one, partialEnd one past its last splat.
        std::uint32_t partialIndex = 0;
        std::uint64_t partialEnd = fullSplats;
        if (sec.partialBucketCount > 0) {
            partialEnd += ReadLe<std::uint32_t>(partialLengths);
        }

        for (std::uint32_t i = 0; i < sec.splatCount && g < limit; ++i, ++g) {
            const std::uint8_t* r = records + static_cast<std::uint64_t>(sec.bytesPerSplat) * i;
            float cx = 0.0f, cy = 0.0f, cz = 0.0f;
            float sx = 0.0f, sy = 0.0f, sz = 0.0f;
            float q0 = 0.0f, q1 = 0.0f, q2 = 0.0f, q3 = 0.0f;
            if (level == 0) {
                cx = ReadLe<float>(r + 0);
                cy = ReadLe<float>(r + 4);
                cz = ReadLe<float>(r + 8);
                sx = ReadLe<float>(r + offScale + 0);
                sy = ReadLe<float>(r + offScale + 4);
                sz = ReadLe<float>(r + offScale + 8);
                q0 = ReadLe<float>(r + offRot + 0);
                q1 = ReadLe<float>(r + offRot + 4);
                q2 = ReadLe<float>(r + offRot + 8);
                q3 = ReadLe<float>(r + offRot + 12);
            } else {
                // Bucket of local index i: floor(i / bucket size) inside the full buckets, then the walk.
                std::uint64_t bucket = 0;
                if (static_cast<std::uint64_t>(i) < fullSplats) {
                    bucket = static_cast<std::uint64_t>(i) / sec.bucketSize;
                } else {
                    while (static_cast<std::uint64_t>(i) >= partialEnd && partialIndex + 1 < sec.partialBucketCount) {
                        ++partialIndex;
                        partialEnd += ReadLe<std::uint32_t>(partialLengths + 4ull * partialIndex);
                    }
                    bucket = static_cast<std::uint64_t>(sec.fullBucketCount) + partialIndex;
                }
                const std::uint8_t* bc = bucketCentres + 12ull * bucket;
                const float bx = ReadLe<float>(bc + 0);
                const float by = ReadLe<float>(bc + 4);
                const float bz = ReadLe<float>(bc + 8);
                cx = (static_cast<float>(ReadLe<std::uint16_t>(r + 0)) - rangeF) * factor + bx;
                cy = (static_cast<float>(ReadLe<std::uint16_t>(r + 2)) - rangeF) * factor + by;
                cz = (static_cast<float>(ReadLe<std::uint16_t>(r + 4)) - rangeF) * factor + bz;
                sx = HalfToFloat(ReadLe<std::uint16_t>(r + offScale + 0));
                sy = HalfToFloat(ReadLe<std::uint16_t>(r + offScale + 2));
                sz = HalfToFloat(ReadLe<std::uint16_t>(r + offScale + 4));
                q0 = HalfToFloat(ReadLe<std::uint16_t>(r + offRot + 0));
                q1 = HalfToFloat(ReadLe<std::uint16_t>(r + offRot + 2));
                q2 = HalfToFloat(ReadLe<std::uint16_t>(r + offRot + 4));
                q3 = HalfToFloat(ReadLe<std::uint16_t>(r + offRot + 6));
            }

            // Rotation: the first stored value is w (the record's reading). Non-finite or too short: identity.
            float qx = q1, qy = q2, qz = q3, qw = q0;
            const float len = std::sqrt(qx * qx + qy * qy + qz * qz + qw * qw);
            if (!std::isfinite(len) || len < 1e-8f) {
                qx = 0.0f;
                qy = 0.0f;
                qz = 0.0f;
                qw = 1.0f;
            } else {
                const float inv = 1.0f / len;
                qx *= inv;
                qy *= inv;
                qz *= inv;
                qw *= inv;
            }

            cloud.mean[g] = ::Vector3{ cx, cy, cz };
            cloud.scale[g] = ::Vector3{ sx, sy, sz };
            cloud.rotation[g] = ::Quaternion{ qx, qy, qz, qw }; // raylib layout (x, y, z, w)
            const std::uint8_t* col = r + offColour;
            // Colour bytes are display values, used as they are (the record's reading).
            cloud.rgb[g] = ::Vector3{ static_cast<float>(col[0]) / 255.0f, static_cast<float>(col[1]) / 255.0f,
                                      static_cast<float>(col[2]) / 255.0f };
            cloud.opacity[g] = static_cast<float>(col[3]) / 255.0f;
        }
    }
    if (g != limit) {
        err = "decoded " + std::to_string(g) + " splats, expected " + std::to_string(limit);
        return false;
    }
    return true;
}

// ---- Renderer (x219_raster.cpp, the stop arm only) ----

struct DVec {
    double x = 0.0, y = 0.0, z = 0.0;
};

[[nodiscard]] DVec ToDVec(::Vector3 v) noexcept { return DVec{ v.x, v.y, v.z }; }
[[nodiscard]] DVec DSub(DVec a, DVec b) noexcept { return DVec{ a.x - b.x, a.y - b.y, a.z - b.z }; }
[[nodiscard]] double DDot(DVec a, DVec b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
[[nodiscard]] DVec DCross(DVec a, DVec b) noexcept {
    return DVec{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
[[nodiscard]] DVec DUnit(DVec a) noexcept {
    const double inv = 1.0 / std::sqrt(DDot(a, a));
    return DVec{ a.x * inv, a.y * inv, a.z * inv };
}

/// The view basis: forward f, right r, true up u (as the engine's SplatRasterizerRef).
struct ViewBasis {
    DVec pos{}, r{}, u{}, f{};
};

[[nodiscard]] ViewBasis MakeViewBasis(const ::Camera3D& cam) noexcept {
    ViewBasis b;
    b.pos = ToDVec(cam.position);
    b.f = DUnit(DSub(ToDVec(cam.target), b.pos));
    b.r = DUnit(DCross(b.f, ToDVec(cam.up)));
    b.u = DCross(b.r, b.f);
    return b;
}

/// EWA projection of one splat (the engine's struct, copied).
struct Projection {
    double u = 0.0, v = 0.0;
    double a = 0.0, b = 0.0, c = 0.0;
    double det = 0.0;
    double radius = 0.0;
    double depth = 0.0;
    bool finite = false;
};

/// The EWA projection of splat i (Sigma' = J W Sigma W^T J^T + low pass), as the tool's ProjectSplat.
[[nodiscard]] Projection ProjectSplat(const SplatCloud& cloud, std::size_t i, const ViewBasis& vb, double fy,
                                      double halfW, double halfH) noexcept {
    Projection out;
    const DVec p = DSub(ToDVec(cloud.mean[i]), vb.pos);
    const double x = DDot(p, vb.r);
    const double y = DDot(p, vb.u);
    const double z = DDot(p, vb.f);
    const double fx = fy;
    const double iz = 1.0 / z;
    out.depth = z;
    out.u = halfW + fx * x * iz;
    out.v = halfH - fy * y * iz;

    const double J[2][3] = { { fx * iz, 0.0, -fx * x * iz * iz },
                             { 0.0, -fy * iz, fy * y * iz * iz } };
    const double W[3][3] = { { vb.r.x, vb.r.y, vb.r.z },
                             { vb.u.x, vb.u.y, vb.u.z },
                             { vb.f.x, vb.f.y, vb.f.z } };
    double G[2][3] = {};
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                G[k][col] += J[k][m] * W[m][col];
            }
        }
    }

    const std::array<float, 9> sig = nosp::render::SplatCovariance(cloud, i);
    double T[2][3] = {};
    for (int k = 0; k < 2; ++k) {
        for (int col = 0; col < 3; ++col) {
            for (int m = 0; m < 3; ++m) {
                T[k][col] += G[k][m] * static_cast<double>(sig[static_cast<std::size_t>(m * 3 + col)]);
            }
        }
    }
    double S[2][2] = {};
    for (int k = 0; k < 2; ++k) {
        for (int l = 0; l < 2; ++l) {
            for (int col = 0; col < 3; ++col) {
                S[k][l] += T[k][col] * G[l][col];
            }
        }
    }

    const double lowPass = static_cast<double>(nosp::render::kSplatLowPass);
    out.a = S[0][0] + lowPass;
    out.b = S[0][1];
    out.c = S[1][1] + lowPass;
    out.det = out.a * out.c - out.b * out.b;
    const double mid = 0.5 * (out.a + out.c);
    const double lambda1 = mid + std::sqrt(std::max(0.1, mid * mid - out.det));
    out.radius = std::ceil(static_cast<double>(nosp::render::kSplatSigmaExtent) * std::sqrt(lambda1));

    out.finite = z > 0.0 && std::isfinite(out.u) && std::isfinite(out.v) && std::isfinite(out.a) &&
                 std::isfinite(out.b) && std::isfinite(out.c) && std::isfinite(out.det) && std::isfinite(out.radius);
    return out;
}

/// The sort key's depth part: the float's bits in an order that sorts as the float does.
[[nodiscard]] std::uint32_t OrderedDepthBits(float depth) noexcept {
    std::uint32_t bits = 0;
    std::memcpy(&bits, &depth, sizeof bits);
    return (bits & 0x80000000u) != 0u ? ~bits : (bits | 0x80000000u);
}

/// The tile index (clamped to the image) of a pixel coordinate.
[[nodiscard]] int ClampCell(double coord, double cellSize, int count) noexcept {
    const double cell = std::floor(coord / cellSize);
    return static_cast<int>(std::clamp(cell, 0.0, static_cast<double>(count - 1)));
}

/// Nanoseconds of a steady-clock read (the only clock the frame uses; five reads per frame).
[[nodiscard]] std::uint64_t NowNs() noexcept {
    const auto now = std::chrono::steady_clock::now().time_since_epoch();
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(now).count());
}

/// The robust radius: the distance from the look-at point that holds 95 % of the opacity-weighted splats.
[[nodiscard]] double WeightedQuantile95(std::vector<std::pair<float, float>>& valueWeight) {
    std::sort(valueWeight.begin(), valueWeight.end());
    double total = 0.0;
    for (const auto& vw : valueWeight) total += static_cast<double>(vw.second);
    if (!(total > 0.0)) return std::numeric_limits<double>::quiet_NaN();
    double run = 0.0;
    for (const auto& vw : valueWeight) {
        run += static_cast<double>(vw.second);
        if (run >= 0.95 * total) return static_cast<double>(vw.first);
    }
    return static_cast<double>(valueWeight.back().first);
}

[[nodiscard]] double Len(DVec a) noexcept { return std::sqrt(DDot(a, a)); }

} // namespace

bool OpacityStop220::Load(const OpacityStopLoadOptions& options, std::string& error) {
    Unload();
    if (options.scenePath.empty()) {
        error = "no scene path given";
        return false;
    }
    if (options.maxWidth <= 0 || options.maxHeight <= 0 || options.maxTileKeys == 0) {
        error = "buffer sizes must be positive";
        return false;
    }
    if (!(options.nearFrac > 0.0f)) {
        error = "nearFrac must be above 0";
        return false;
    }
    const std::string path = nosp::render::ResolveAssetPath(options.scenePath);
    if (path.empty()) {
        error = "scene not found: " + options.scenePath;
        return false;
    }
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    const std::streamoff size = in.tellg();
    if (size <= 0) {
        error = "empty file " + path;
        return false;
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
    in.seekg(0);
    in.read(reinterpret_cast<char*>(bytes.data()), size);
    if (!in) {
        error = "cannot read " + path;
        return false;
    }

    KsplatHeader hd;
    if (!ParseHeader(bytes, hd, error)) {
        error = path + ": " + error;
        return false;
    }
    const std::size_t total = hd.splatCount;
    const std::size_t limit = (options.maxSplats > 0 && options.maxSplats < total) ? options.maxSplats : total;
    if (limit == 0) {
        error = path + ": the scene holds no splats";
        return false;
    }
    cloud_.Resize(limit);
    if (!DecodeSplats(bytes, hd, limit, cloud_, error)) {
        error = path + ": " + error;
        Unload();
        return false;
    }
    nosp::render::ComputeCovariances(cloud_);

    // The camera frame of the record: the demo distance, the robust radius, the near and far distances.
    const ::Vector3 lookAt = options.lookAt;
    const DVec look{ lookAt.x, lookAt.y, lookAt.z };
    const DVec demo = DSub(DVec{ options.demoPos.x, options.demoPos.y, options.demoPos.z }, look);
    const double demoDist = Len(demo);
    if (!(demoDist > 1e-9)) {
        error = "demoPos and lookAt must differ";
        Unload();
        return false;
    }
    std::vector<std::pair<float, float>> dw;
    dw.reserve(limit);
    for (std::size_t i = 0; i < limit; ++i) {
        const DVec p{ cloud_.mean[i].x, cloud_.mean[i].y, cloud_.mean[i].z };
        dw.emplace_back(static_cast<float>(Len(DSub(p, look))), cloud_.opacity[i]);
    }
    const double radius = WeightedQuantile95(dw);
    if (!(radius > 0.0) || !std::isfinite(radius)) {
        error = "the robust radius is not a positive number";
        Unload();
        return false;
    }
    const double nearDist = static_cast<double>(options.nearFrac) * demoDist;
    const DVec bmin{ cloud_.bounds.min.x, cloud_.bounds.min.y, cloud_.bounds.min.z };
    const DVec bmax{ cloud_.bounds.max.x, cloud_.bounds.max.y, cloud_.bounds.max.z };
    const double diag = Len(DSub(bmax, bmin));
    const double reach = std::max(Len(DSub(bmin, look)), Len(DSub(bmax, look)));
    const double farDist = 2.0 * (diag + reach) + 4.0 * demoDist + 4.0 * radius;
    if (!std::isfinite(farDist) || !(farDist > nearDist)) {
        error = path + ": the scene bounds are not finite";
        Unload();
        return false;
    }
    robustRadius_ = static_cast<float>(radius);
    nearDist_ = static_cast<float>(nearDist);
    farDist_ = static_cast<float>(farDist);

    // Every buffer is reserved here, so RenderView never allocates.
    const std::size_t maxTilesX = static_cast<std::size_t>((options.maxWidth + nosp::render::kSplatTileSize - 1) /
                                                           nosp::render::kSplatTileSize);
    const std::size_t maxTilesY = static_cast<std::size_t>((options.maxHeight + nosp::render::kSplatTileSize - 1) /
                                                           nosp::render::kSplatTileSize);
    maxW_ = options.maxWidth;
    maxH_ = options.maxHeight;
    maxTileKeys_ = options.maxTileKeys;
    survivors_.assign(limit, 0u);
    projId_.assign(limit, 0u);
    projU_.assign(limit, 0.0f);
    projV_.assign(limit, 0.0f);
    projConic_.assign(limit * 3, 0.0f);
    projDepth_.assign(limit, 0.0f);
    keys_.assign(maxTileKeys_, 0u);
    keySlot_.assign(maxTileKeys_, 0u);
    sortScratch_.assign(maxTileKeys_, 0u);
    slotScratch_.assign(maxTileKeys_, 0u);
    tileRange_.assign(2 * maxTilesX * maxTilesY, 0u);
    loaded_ = true;
    return true;
}

void OpacityStop220::Unload() {
    loaded_ = false;
    cellStart_ = nullptr;
    cellKeep_ = nullptr;
    cellCount_ = 0;
    cloud_ = SplatCloud{};
    robustRadius_ = 0.0f;
    nearDist_ = 0.0f;
    farDist_ = 0.0f;
    maxW_ = 0;
    maxH_ = 0;
    maxTileKeys_ = 0;
    survivors_ = {};
    projId_ = {};
    projU_ = {};
    projV_ = {};
    projConic_ = {};
    projDepth_ = {};
    keys_ = {};
    keySlot_ = {};
    sortScratch_ = {};
    slotScratch_ = {};
    tileRange_ = {};
}

nosp::math::Frustum OpacityStop220::ViewFrustum(const ::Camera3D& camera, int width, int height) const noexcept {
    return nosp::render::MakeFrustumFromCamera(camera, static_cast<float>(width) / static_cast<float>(height), nearDist_,
                                               farDist_);
}

bool OpacityStop220::RenderView(const ::Camera3D& camera, int width, int height, float stopLevel,
                                std::span<std::uint8_t> rgba, OpacityStopCounters& out, OpacityStopFrameMs& ms,
                                std::string& error) {
    out = OpacityStopCounters{};
    ms = OpacityStopFrameMs{};
    if (!loaded_) {
        error = "no scene loaded";
        return false;
    }
    if (!(stopLevel > 0.0f && stopLevel < 1.0f)) {
        error = "stop level must be above 0 and below 1";
        return false;
    }
    if (width <= 0 || height <= 0 || width > maxW_ || height > maxH_) {
        error = "view size is outside the loaded buffers";
        return false;
    }
    const std::size_t pixels = static_cast<std::size_t>(width) * static_cast<std::size_t>(height);
    if (rgba.size() < pixels * 4) {
        error = "rgba buffer is too small for the view";
        return false;
    }
    const std::size_t n = cloud_.Size();
    out.splatsInput = static_cast<std::uint32_t>(n);

    const nosp::math::Frustum fr = nosp::render::MakeFrustumFromCamera(
        camera, static_cast<float>(width) / static_cast<float>(height), nearDist_, farDist_);
    if (nosp::render::IsDegenerateFrustum(fr)) {
        error = "degenerate camera";
        return false;
    }

    std::uint64_t t[5] = {};
    t[0] = NowNs();
    // Setup: clear the picture (black, opaque) and the per-splat arrays, then the frustum and near tests.
    for (std::size_t p = 0; p < pixels; ++p) {
        rgba[p * 4 + 0] = 0;
        rgba[p * 4 + 1] = 0;
        rgba[p * 4 + 2] = 0;
        rgba[p * 4 + 3] = 255;
    }

    const ViewBasis vb = MakeViewBasis(camera);
    const ::Vector3 camPos = camera.position;
    const ::Vector3 camFwd{ static_cast<float>(vb.f.x), static_cast<float>(vb.f.y), static_cast<float>(vb.f.z) };
    std::size_t nSurv = 0;
    // The frustum and near tests of one splat range. Without a cell filter the range is every splat (the record's loop);
    // with one, only the ranges of the kept cells are walked (features 231 and 232).
    const auto testRange = [&](std::size_t first, std::size_t last) {
        for (std::size_t i = first; i < last; ++i) {
            if (!fr.Intersects(nosp::render::SplatAabb(cloud_, i))) {
                continue;
            }
            const double z = DDot(DSub(ToDVec(cloud_.mean[i]), vb.pos), vb.f);
            if (!(z >= static_cast<double>(nearDist_))) {
                continue;
            }
            survivors_[nSurv] = static_cast<std::uint32_t>(i);
            ++nSurv;
        }
    };
    if (cellStart_ == nullptr) {
        testRange(0, n);
    } else {
        for (std::uint32_t c = 0; c < cellCount_; ++c) {
            if (((cellKeep_[c / 64] >> (c % 64)) & 1u) == 0u) {
                continue;
            }
            testRange(std::min<std::size_t>(cellStart_[c], n), std::min<std::size_t>(cellStart_[c + 1], n));
        }
    }
    out.splatsAfterFrustum = static_cast<std::uint32_t>(nSurv);
    t[1] = NowNs();

    // Projection and key emit: the EWA projection, then one key per 16 x 16 tile the 3-sigma rectangle covers.
    const int tilesX = (width + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const int tilesY = (height + nosp::render::kSplatTileSize - 1) / nosp::render::kSplatTileSize;
    const std::size_t tileCount = static_cast<std::size_t>(tilesX) * static_cast<std::size_t>(tilesY);
    std::fill_n(tileRange_.begin(), 2 * tileCount, 0u);

    const double fovRad = static_cast<double>(camera.fovy) * kPiD / 180.0;
    const double halfW = 0.5 * static_cast<double>(width);
    const double halfH = 0.5 * static_cast<double>(height);
    const double fy = halfH / std::tan(0.5 * fovRad);

    std::size_t nSlots = 0;
    std::size_t numKeys = 0;
    std::uint32_t nProjected = 0;
    const double tile = static_cast<double>(nosp::render::kSplatTileSize);
    for (std::size_t s = 0; s < nSurv; ++s) {
        const std::size_t i = survivors_[s];
        const Projection pr = ProjectSplat(cloud_, i, vb, fy, halfW, halfH);
        if (!pr.finite) {
            continue;
        }
        ++nProjected;
        if (pr.det <= 0.0) {
            continue;
        }
        if (pr.u + pr.radius < 0.0 || pr.u - pr.radius >= static_cast<double>(width) ||
            pr.v + pr.radius < 0.0 || pr.v - pr.radius >= static_cast<double>(height)) {
            continue;
        }

        const int x0 = ClampCell(pr.u - pr.radius, tile, tilesX);
        const int x1 = ClampCell(pr.u + pr.radius, tile, tilesX);
        const int y0 = ClampCell(pr.v - pr.radius, tile, tilesY);
        const int y1 = ClampCell(pr.v + pr.radius, tile, tilesY);
        const std::size_t area = static_cast<std::size_t>(x1 - x0 + 1) * static_cast<std::size_t>(y1 - y0 + 1);
        if (area > maxTileKeys_ - numKeys) {
            out.splatsAfterProjection = nProjected;
            out.tileKeys = numKeys;
            error = "sort keys overflow: the view needs more than maxTileKeys";
            std::fill_n(rgba.begin(), pixels * 4, std::uint8_t{ 0 });
            return false;
        }

        const std::size_t slot = nSlots++;
        projId_[slot] = static_cast<std::uint32_t>(i);
        projU_[slot] = static_cast<float>(pr.u);
        projV_[slot] = static_cast<float>(pr.v);
        projConic_[slot * 3 + 0] = static_cast<float>(pr.c / pr.det);
        projConic_[slot * 3 + 1] = static_cast<float>(-pr.b / pr.det);
        projConic_[slot * 3 + 2] = static_cast<float>(pr.a / pr.det);
        projDepth_[slot] = static_cast<float>(pr.depth);

        const std::uint64_t depthBits = OrderedDepthBits(projDepth_[slot]);
        for (int ty = y0; ty <= y1; ++ty) {
            for (int tx = x0; tx <= x1; ++tx) {
                const std::uint64_t tileId = static_cast<std::uint64_t>(ty * tilesX + tx);
                keys_[numKeys] = (tileId << 32) | depthBits;
                keySlot_[numKeys] = static_cast<std::uint32_t>(slot);
                ++numKeys;
            }
        }
    }
    out.splatsAfterProjection = nProjected;
    out.tileKeys = static_cast<std::uint64_t>(numKeys);
    t[2] = NowNs();

    // Sort: LSD radix sort by (tile, depth), then the tile ranges.
    std::uint64_t* srcKeys = keys_.data();
    std::uint32_t* srcSlot = keySlot_.data();
    std::uint64_t* dstKeys = sortScratch_.data();
    std::uint32_t* dstSlot = slotScratch_.data();
    if (numKeys > 1) {
        for (std::size_t pass = 0; pass < kRadixPasses; ++pass) {
            const unsigned shift = static_cast<unsigned>(8 * pass);
            std::size_t count[kRadixBuckets] = {};
            for (std::size_t k = 0; k < numKeys; ++k) {
                ++count[(srcKeys[k] >> shift) & 0xFFu];
            }
            if (count[(srcKeys[0] >> shift) & 0xFFu] == numKeys) {
                continue;
            }
            std::size_t offset[kRadixBuckets] = {};
            std::size_t running = 0;
            for (std::size_t d = 0; d < kRadixBuckets; ++d) {
                offset[d] = running;
                running += count[d];
            }
            for (std::size_t k = 0; k < numKeys; ++k) {
                const std::size_t d = (srcKeys[k] >> shift) & 0xFFu;
                const std::size_t dst = offset[d]++;
                dstKeys[dst] = srcKeys[k];
                dstSlot[dst] = srcSlot[k];
            }
            std::swap(srcKeys, dstKeys);
            std::swap(srcSlot, dstSlot);
        }
    }
    for (std::size_t k = 0; k < numKeys;) {
        const std::size_t tileIdx = static_cast<std::size_t>(srcKeys[k] >> 32);
        const std::size_t begin = k;
        while (k < numKeys && static_cast<std::size_t>(srcKeys[k] >> 32) == tileIdx) {
            ++k;
        }
        tileRange_[2 * tileIdx] = static_cast<std::uint32_t>(begin);
        tileRange_[2 * tileIdx + 1] = static_cast<std::uint32_t>(k);
    }
    t[3] = NowNs();

    // Blend: front-to-back per pixel over its tile's keys. A pixel stops once T < stopLevel (the splat that brings T
    // below the level is still blended). The entries it does not reach are counted as skipped by the stop.
    std::uint64_t blendOps = 0;
    std::uint64_t skipped = 0;
    std::uint32_t stopped = 0;
    const float stopT = stopLevel;
    for (int ty = 0; ty < tilesY; ++ty) {
        for (int tx = 0; tx < tilesX; ++tx) {
            const std::size_t tileIdx = static_cast<std::size_t>(ty * tilesX + tx);
            const std::uint32_t begin = tileRange_[2 * tileIdx];
            const std::uint32_t end = tileRange_[2 * tileIdx + 1];
            if (begin == end) {
                continue;
            }
            const int px0 = tx * nosp::render::kSplatTileSize;
            const int px1 = std::min(width, px0 + nosp::render::kSplatTileSize);
            const int py0 = ty * nosp::render::kSplatTileSize;
            const int py1 = std::min(height, py0 + nosp::render::kSplatTileSize);
            for (int py = py0; py < py1; ++py) {
                for (int px = px0; px < px1; ++px) {
                    const float sx = static_cast<float>(px) + 0.5f;
                    const float sy = static_cast<float>(py) + 0.5f;
                    float T = 1.0f;
                    float cr = 0.0f, cg = 0.0f, cb = 0.0f;
                    for (std::uint32_t k = begin; k < end; ++k) {
                        const std::uint32_t slot = srcSlot[k];
                        const float dx = sx - projU_[slot];
                        const float dy = sy - projV_[slot];
                        const float* conic = &projConic_[static_cast<std::size_t>(slot) * 3];
                        const float power = -0.5f * (conic[0] * dx * dx + 2.0f * conic[1] * dx * dy +
                                                     conic[2] * dy * dy);
                        if (power > 0.0f || power < kSkipPower) {
                            continue;
                        }
                        const std::uint32_t id = projId_[slot];
                        const float alpha = std::min(nosp::render::kSplatMaxAlpha,
                                                     cloud_.opacity[id] * std::exp(power));
                        if (alpha < nosp::render::kSplatMinAlpha) {
                            continue;
                        }
                        ++blendOps;
                        const float contribution = alpha * T;
                        const ::Vector3& c = cloud_.rgb[id];
                        cr += c.x * contribution;
                        cg += c.y * contribution;
                        cb += c.z * contribution;
                        T *= (1.0f - alpha);
                        if (T < stopT) {
                            ++stopped;
                            skipped += static_cast<std::uint64_t>(end - (k + 1));
                            break;
                        }
                    }
                    const std::size_t pix = static_cast<std::size_t>(py) * static_cast<std::size_t>(width) +
                                            static_cast<std::size_t>(px);
                    rgba[pix * 4 + 0] = static_cast<std::uint8_t>(std::lround(std::clamp(cr, 0.0f, 1.0f) * 255.0f));
                    rgba[pix * 4 + 1] = static_cast<std::uint8_t>(std::lround(std::clamp(cg, 0.0f, 1.0f) * 255.0f));
                    rgba[pix * 4 + 2] = static_cast<std::uint8_t>(std::lround(std::clamp(cb, 0.0f, 1.0f) * 255.0f));
                    rgba[pix * 4 + 3] = 255;
                }
            }
        }
    }
    out.pixelBlends = blendOps;
    out.skippedByStop = skipped;
    out.pixelsStopped = stopped;
    t[4] = NowNs();

    const auto toMs = [](std::uint64_t a, std::uint64_t b) { return static_cast<double>(b - a) * 1e-6; };
    ms.setupMs = toMs(t[0], t[1]);
    ms.projectEmitMs = toMs(t[1], t[2]);
    ms.sortMs = toMs(t[2], t[3]);
    ms.blendMs = toMs(t[3], t[4]);
    ms.totalMs = ms.setupMs + ms.projectEmitMs + ms.sortMs + ms.blendMs;
    return true;
}

} // namespace nosp::features
