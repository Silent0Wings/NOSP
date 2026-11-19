#include "nosp/spatial/VisibilityLabelFile.hpp"

#include "nosp/spatial/DatasetSchema.hpp" // ComputeCRC32

#include <algorithm>
#include <cstring>
#include <fstream>

namespace nosp::spatial {

namespace {

constexpr char kVisMagic[8] = { 'N', 'O', 'S', 'P', 'V', 'I', 'S', '1' };

void SetErr(std::string* err, const std::string& msg) {
    if (err) *err = msg;
}

template <typename T>
void Put(std::uint8_t*& p, const T& v) {
    std::memcpy(p, &v, sizeof(T));
    p += sizeof(T);
}

template <typename T>
void Get(const std::uint8_t*& p, T& v) {
    std::memcpy(&v, p, sizeof(T));
    p += sizeof(T);
}

[[nodiscard]] std::array<std::uint8_t, VisLabelHeader::kHeaderBytes> EncodeHeader(const VisLabelHeader& h) {
    std::array<std::uint8_t, VisLabelHeader::kHeaderBytes> buf{};
    std::uint8_t* p = buf.data();
    std::memcpy(p, kVisMagic, 8);
    p += 8;
    Put(p, VisLabelHeader::kVersion);
    Put(p, static_cast<std::uint32_t>(h.unitKind));
    Put(p, h.unitCount);
    Put(p, h.viewCount);
    Put(p, h.resolution);
    Put(p, h.trianglesPerCluster);
    Put(p, h.meshTriangleCount);
    Put(p, h.frameCenter.x);
    Put(p, h.frameCenter.y);
    Put(p, h.frameCenter.z);
    Put(p, h.frameRadius);
    Put(p, h.fovyDeg);
    Put(p, h.nearDist);
    Put(p, h.farDist);
    Put(p, h.seed);
    char sha[64]{};
    std::memcpy(sha, h.meshSha256.data(), std::min<std::size_t>(64, h.meshSha256.size()));
    std::memcpy(p, sha, 64);
    p += 64;
    Put(p, h.payloadCrc32);
    return buf;
}

[[nodiscard]] std::size_t RecordBytes(std::size_t units) noexcept {
    return VisLabelHeader::kRecordFixedBytes + 5 * units;
}

} // namespace

bool VisibilityLabelFile::Write(const std::filesystem::path& path, const VisLabelData& data,
                                std::string* err) {
    const VisLabelHeader& h0 = data.header;
    const std::size_t U = h0.unitCount;
    if (data.unitPoints.size() != U || data.unitAreas.size() != U || data.views.size() != h0.viewCount) {
        SetErr(err, "VisibilityLabelFile::Write: header counts disagree with the data");
        return false;
    }
    for (const VisLabelView& v : data.views) {
        if (v.pixels.size() != U || v.flags.size() != U) {
            SetErr(err, "VisibilityLabelFile::Write: a view has the wrong unit count");
            return false;
        }
    }
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) {
        SetErr(err, "VisibilityLabelFile::Write: cannot open " + path.string());
        return false;
    }
    VisLabelHeader h = h0;
    h.payloadCrc32 = 0;
    auto header = EncodeHeader(h);
    out.write(reinterpret_cast<const char*>(header.data()), std::streamsize(header.size()));

    std::uint32_t crc = 0;
    const auto emit = [&](const void* p, std::size_t n) {
        if (n == 0) return;
        crc = ComputeCRC32(p, n, crc);
        out.write(static_cast<const char*>(p), std::streamsize(n));
    };
    std::vector<float> pts(3 * U);
    for (std::size_t u = 0; u < U; ++u) {
        pts[3 * u] = data.unitPoints[u].x;
        pts[3 * u + 1] = data.unitPoints[u].y;
        pts[3 * u + 2] = data.unitPoints[u].z;
    }
    emit(pts.data(), pts.size() * sizeof(float));
    emit(data.unitAreas.data(), U * sizeof(float));
    std::array<std::uint8_t, VisLabelHeader::kRecordFixedBytes> fixed{};
    for (const VisLabelView& v : data.views) {
        std::uint8_t* p = fixed.data();
        for (float f : v.pose) Put(p, f);
        Put(p, v.forward.x);
        Put(p, v.forward.y);
        Put(p, v.forward.z);
        Put(p, v.viewIndex);
        Put(p, std::uint32_t{ 0 });
        Put(p, v.coveredPixels);
        emit(fixed.data(), fixed.size());
        emit(v.pixels.data(), U * sizeof(std::uint32_t));
        emit(v.flags.data(), U);
    }
    h.payloadCrc32 = crc;
    header = EncodeHeader(h);
    out.seekp(0);
    out.write(reinterpret_cast<const char*>(header.data()), std::streamsize(header.size()));
    if (!out) {
        SetErr(err, "VisibilityLabelFile::Write: write failed for " + path.string());
        return false;
    }
    return true;
}

bool VisibilityLabelFile::Read(const std::filesystem::path& path, VisLabelData& out, std::string* err) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        SetErr(err, "VisibilityLabelFile::Read: cannot open " + path.string());
        return false;
    }
    const auto size = static_cast<std::size_t>(in.tellg());
    in.seekg(0);
    if (size < VisLabelHeader::kHeaderBytes) {
        SetErr(err, "VisibilityLabelFile::Read: file shorter than the header");
        return false;
    }
    std::vector<std::uint8_t> bytes(size);
    in.read(reinterpret_cast<char*>(bytes.data()), std::streamsize(size));
    if (!in) {
        SetErr(err, "VisibilityLabelFile::Read: read failed");
        return false;
    }
    const std::uint8_t* p = bytes.data();
    if (std::memcmp(p, kVisMagic, 8) != 0) {
        SetErr(err, "VisibilityLabelFile::Read: bad magic");
        return false;
    }
    p += 8;
    VisLabelData d;
    VisLabelHeader& h = d.header;
    std::uint32_t version = 0, kind = 0;
    Get(p, version);
    Get(p, kind);
    Get(p, h.unitCount);
    Get(p, h.viewCount);
    Get(p, h.resolution);
    Get(p, h.trianglesPerCluster);
    Get(p, h.meshTriangleCount);
    Get(p, h.frameCenter.x);
    Get(p, h.frameCenter.y);
    Get(p, h.frameCenter.z);
    Get(p, h.frameRadius);
    Get(p, h.fovyDeg);
    Get(p, h.nearDist);
    Get(p, h.farDist);
    Get(p, h.seed);
    char sha[65]{};
    std::memcpy(sha, p, 64);
    p += 64;
    h.meshSha256 = sha;
    Get(p, h.payloadCrc32);
    if (version != VisLabelHeader::kVersion || kind > 1) {
        SetErr(err, "VisibilityLabelFile::Read: unsupported version or unit kind");
        return false;
    }
    h.unitKind = static_cast<VisUnitKind>(kind);
    const std::size_t U = h.unitCount;
    const std::size_t expected = VisLabelHeader::kHeaderBytes + 16 * U + h.viewCount * RecordBytes(U);
    if (size != expected) {
        SetErr(err, "VisibilityLabelFile::Read: size " + std::to_string(size) + " != expected " +
                        std::to_string(expected));
        return false;
    }
    const std::uint32_t crc = ComputeCRC32(bytes.data() + VisLabelHeader::kHeaderBytes,
                                           size - VisLabelHeader::kHeaderBytes);
    if (crc != h.payloadCrc32) {
        SetErr(err, "VisibilityLabelFile::Read: CRC mismatch");
        return false;
    }
    p = bytes.data() + VisLabelHeader::kHeaderBytes;
    d.unitPoints.resize(U);
    for (std::size_t u = 0; u < U; ++u) {
        Get(p, d.unitPoints[u].x);
        Get(p, d.unitPoints[u].y);
        Get(p, d.unitPoints[u].z);
    }
    d.unitAreas.resize(U);
    std::memcpy(d.unitAreas.data(), p, U * sizeof(float));
    p += U * sizeof(float);
    d.views.resize(h.viewCount);
    for (VisLabelView& v : d.views) {
        for (float& f : v.pose) Get(p, f);
        Get(p, v.forward.x);
        Get(p, v.forward.y);
        Get(p, v.forward.z);
        Get(p, v.viewIndex);
        std::uint32_t reserved = 0;
        Get(p, reserved);
        Get(p, v.coveredPixels);
        v.pixels.resize(U);
        std::memcpy(v.pixels.data(), p, U * sizeof(std::uint32_t));
        p += U * sizeof(std::uint32_t);
        v.flags.assign(p, p + U);
        p += U;
    }
    out = std::move(d);
    return true;
}

void VisibilityLabelFile::ToStats(const VisLabelData& data, std::size_t view,
                                  std::span<TriangleViewStats> out) noexcept {
    if (view >= data.views.size()) return;
    const VisLabelView& v = data.views[view];
    const Vector3 eye = data.Eye(view);
    const std::size_t n = std::min(out.size(), data.unitPoints.size());
    for (std::size_t u = 0; u < n; ++u) {
        TriangleViewStats st;
        st.centroidDepth = Vector3DotProduct(Vector3Subtract(data.unitPoints[u], eye), v.forward);
        st.area = data.unitAreas[u];
        st.pixels = v.pixels[u];
        st.frustumSurvivor = (v.flags[u] & kVisFlagFrustum) != 0;
        st.frontFacing = (v.flags[u] & kVisFlagFrontFacing) != 0;
        out[u] = st;
    }
}

} // namespace nosp::spatial
