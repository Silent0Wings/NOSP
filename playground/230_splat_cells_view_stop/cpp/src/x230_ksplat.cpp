// Idea 230: byte copy of idea 219's reader (namespace x230). The `.ksplat` reader (see x230_ksplat.hpp for the layout and what is not confirmed).

#include "x230_ksplat.hpp"

#include <cmath>
#include <cstring>
#include <fstream>
#include <limits>

namespace x230 {
namespace {

template <typename T>
[[nodiscard]] T ReadLe(const std::uint8_t* p) noexcept {
    T v{};
    std::memcpy(&v, p, sizeof v); // the build target is little endian (x64)
    return v;
}

[[nodiscard]] bool Finite3(float a, float b, float c) noexcept {
    return std::isfinite(a) && std::isfinite(b) && std::isfinite(c);
}

} // namespace

float HalfToFloat(std::uint16_t h) noexcept {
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

std::uint32_t KsplatBytesPerSplat(unsigned level, unsigned shDegree) noexcept {
    if (level > 2 || shDegree > 2) {
        return 0;
    }
    const std::uint32_t base = level == 0 ? 44u : 24u;
    const std::uint32_t perValue = level == 0 ? 4u : (level == 1 ? 2u : 1u);
    const std::uint32_t values = shDegree == 0 ? 0u : (shDegree == 1 ? 9u : 24u);
    return base + perValue * values;
}

bool ParseKsplatHeader(std::span<const std::uint8_t> bytes, KsplatHeader& out, std::string& err) {
    out = KsplatHeader{};
    if (bytes.size() < kKsplatHeaderBytes) {
        err = "file is shorter than the 4096-byte header";
        return false;
    }
    const std::uint8_t* b = bytes.data();
    out.versionMajor = b[0];
    out.versionMinor = b[1];
    out.maxSectionCount = ReadLe<std::uint32_t>(b + 4);
    out.sectionCount = ReadLe<std::uint32_t>(b + 8);
    out.maxSplatCount = ReadLe<std::uint32_t>(b + 12);
    out.splatCount = ReadLe<std::uint32_t>(b + 16);
    out.compressionLevel = ReadLe<std::uint16_t>(b + 20);
    for (int k = 0; k < 3; ++k) {
        out.sceneCentre[k] = ReadLe<float>(b + 24 + 4 * k);
    }
    out.shMin = ReadLe<float>(b + 36);
    out.shMax = ReadLe<float>(b + 40);

    if (out.versionMajor != 0 || out.versionMinor != 1) {
        err = "version is " + std::to_string(out.versionMajor) + "." + std::to_string(out.versionMinor) +
              ", expected 0.1";
        return false;
    }
    if (out.compressionLevel > 2) {
        err = "unknown compression level " + std::to_string(out.compressionLevel);
        return false;
    }
    if (out.sectionCount == 0 || out.sectionCount > out.maxSectionCount || out.maxSectionCount > 65536u) {
        err = "bad section counts (" + std::to_string(out.sectionCount) + " of " +
              std::to_string(out.maxSectionCount) + ")";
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

        sec.bytesPerSplat = KsplatBytesPerSplat(out.compressionLevel, sec.shDegree);
        if (sec.bytesPerSplat == 0) {
            err = where + "unknown harmonics degree " + std::to_string(sec.shDegree);
            return false;
        }
        if (sec.splatCount > sec.maxSplatCount) {
            err = where + "splat count above its max splat count";
            return false;
        }
        if (out.compressionLevel >= 1) {
            if (sec.bucketStorageBytes != 12) {
                err = where + "bucket storage is " + std::to_string(sec.bucketStorageBytes) + " bytes, expected 12";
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
                err = where + "full buckets x bucket size + partly filled lengths = " + std::to_string(held) +
                      ", but the splat count is " + std::to_string(sec.splatCount);
                return false;
            }
        }
        splatSum += sec.splatCount;
        offset += sec.sizeBytes;
        out.sections.push_back(sec);
    }
    out.expectedFileBytes = offset;
    if (offset != bytes.size()) {
        err = "section sizes add up to " + std::to_string(offset) + " bytes, the file has " +
              std::to_string(bytes.size());
        return false;
    }
    if (splatSum != out.splatCount) {
        err = "section splat counts add up to " + std::to_string(splatSum) + ", the header says " +
              std::to_string(out.splatCount);
        return false;
    }
    return true;
}

KsplatLoad ParseKsplat(std::span<const std::uint8_t> bytes, RotOrder rot) {
    KsplatLoad out;
    out.fileBytes = bytes.size();
    if (!ParseKsplatHeader(bytes, out.header, out.error)) {
        return out;
    }
    const KsplatHeader& hd = out.header;
    const unsigned level = hd.compressionLevel;
    nosp::render::SplatCloud& cloud = out.cloud;
    cloud.Resize(hd.splatCount);

    // Offsets inside one record.
    const std::size_t offScale = level == 0 ? 12u : 6u;
    const std::size_t offRot = level == 0 ? 24u : 12u;
    const std::size_t offColour = level == 0 ? 40u : 20u;

    std::size_t g = 0; // global splat index
    for (const KsplatSection& sec : hd.sections) {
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

        // Walk of the partly filled buckets: `partialIndex` is the current one, `partialEnd` the local index one past
        // its last splat.
        std::uint32_t partialIndex = 0;
        std::uint64_t partialEnd = fullSplats;
        if (sec.partialBucketCount > 0) {
            partialEnd += ReadLe<std::uint32_t>(partialLengths);
        }

        for (std::uint32_t i = 0; i < sec.splatCount; ++i, ++g) {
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

            if (!Finite3(cx, cy, cz)) ++out.nonFiniteValues;
            if (!Finite3(sx, sy, sz)) ++out.nonFiniteValues;
            if (!(sx > 0.0f) || !(sy > 0.0f) || !(sz > 0.0f)) ++out.nonPositiveScales;

            float qx = 0.0f, qy = 0.0f, qz = 0.0f, qw = 1.0f;
            if (rot == RotOrder::WXYZ) {
                qw = q0;
                qx = q1;
                qy = q2;
                qz = q3;
            } else {
                qx = q0;
                qy = q1;
                qz = q2;
                qw = q3;
            }
            const float len = std::sqrt(qx * qx + qy * qy + qz * qz + qw * qw);
            if (std::isfinite(len) && len >= 0.9f && len <= 1.1f) {
                ++out.rotLengthInRange;
            }
            if (!std::isfinite(len) || len < 1e-8f) {
                if (!std::isfinite(len)) ++out.nonFiniteValues;
                ++out.repairedQuats;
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
            cloud.rgb[g] = ::Vector3{ static_cast<float>(col[0]) / 255.0f, static_cast<float>(col[1]) / 255.0f,
                                      static_cast<float>(col[2]) / 255.0f };
            cloud.opacity[g] = static_cast<float>(col[3]) / 255.0f;
        }
    }
    if (g != hd.splatCount) {
        out.error = "decoded " + std::to_string(g) + " splats, the header says " + std::to_string(hd.splatCount);
        return out;
    }
    nosp::render::ComputeCovariances(cloud);
    return out;
}

KsplatLoad LoadKsplat(const std::string& path, RotOrder rot) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        KsplatLoad out;
        out.error = "cannot open " + path;
        return out;
    }
    const std::streamoff size = in.tellg();
    if (size <= 0) {
        KsplatLoad out;
        out.error = "empty file " + path;
        return out;
    }
    std::vector<std::uint8_t> bytes(static_cast<std::size_t>(size));
    in.seekg(0);
    in.read(reinterpret_cast<char*>(bytes.data()), size);
    if (!in) {
        KsplatLoad out;
        out.error = "cannot read " + path;
        return out;
    }
    return ParseKsplat(std::span<const std::uint8_t>(bytes.data(), bytes.size()), rot);
}

} // namespace x230
