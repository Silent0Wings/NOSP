#include "nosp/camera/PoseSerializer.hpp"

#include <nlohmann/json.hpp>

#include <array>
#include <bit>
#include <charconv>
#include <cmath>
#include <cstring>
#include <fstream>
#include <string_view>
#include <system_error>

namespace nosp::camera {

namespace {

using nlohmann::json;

// --- CRC-32 (IEEE 802.3, reflected, matches zlib.crc32) ----------------------

constexpr std::array<std::uint32_t, 256> BuildCrc32Table() {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int bit = 0; bit < 8; ++bit) {
            c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    return table;
}

constexpr std::array<std::uint32_t, 256> kCrc32Table = BuildCrc32Table();

// --- Explicit little-endian scalar codecs ------------------------------------

void StoreU32Le(std::uint8_t* dst, std::uint32_t v) noexcept {
    dst[0] = static_cast<std::uint8_t>(v & 0xFFu);
    dst[1] = static_cast<std::uint8_t>((v >> 8) & 0xFFu);
    dst[2] = static_cast<std::uint8_t>((v >> 16) & 0xFFu);
    dst[3] = static_cast<std::uint8_t>((v >> 24) & 0xFFu);
}

std::uint32_t LoadU32Le(const std::uint8_t* src) noexcept {
    return (static_cast<std::uint32_t>(src[0]) << 0) |
           (static_cast<std::uint32_t>(src[1]) << 8) |
           (static_cast<std::uint32_t>(src[2]) << 16) |
           (static_cast<std::uint32_t>(src[3]) << 24);
}

void StoreF32Le(std::uint8_t* dst, float v) noexcept {
    std::uint32_t bits = 0;
    static_assert(sizeof(bits) == sizeof(v));
    std::memcpy(&bits, &v, sizeof(bits));
    StoreU32Le(dst, bits);
}

float LoadF32Le(const std::uint8_t* src) noexcept {
    const std::uint32_t bits = LoadU32Le(src);
    float v = 0.0f;
    std::memcpy(&v, &bits, sizeof(v));
    return v;
}

// --- CSV helpers (shortest round-trip float formatting) ----------------------

/// Shortest round-trip float formatting (bit-exact CSV per spec).
std::string Ftoa(float v) {
    char buf[32];
    const auto res = std::to_chars(buf, buf + sizeof(buf), v);
    if (res.ec != std::errc{}) return "nan";
    return std::string(buf, res.ptr);
}

/// Parse a shortest-round-trip float back bit-exactly.
bool Atof(std::string_view s, float& out) {
    const char* first = s.data();
    const char* last = s.data() + s.size();
    const auto res = std::from_chars(first, last, out);
    return res.ec == std::errc{} && res.ptr == last;
}

bool ParseU32(std::string_view s, std::uint32_t& out) {
    const auto res = std::from_chars(s.data(), s.data() + s.size(), out);
    return res.ec == std::errc{} && res.ptr == s.data() + s.size();
}

/// Split one CSV line (no quoting needed: all fields are numeric).
bool SplitCsvLine(const std::string& line, std::vector<std::string_view>& fields) {
    fields.clear();
    size_t start = 0;
    while (start <= line.size()) {
        const size_t comma = line.find(',', start);
        const size_t end = (comma == std::string::npos) ? line.size() : comma;
        fields.emplace_back(line.data() + start, end - start);
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    return true;
}

constexpr const char* kCsvHeader = "id,pos_x,pos_y,pos_z,rot_w,rot_x,rot_y,rot_z,fov";

} // namespace

// --- Primitives ---------------------------------------------------------------

std::uint32_t PoseSerializer::Crc32(std::span<const std::uint8_t> data) {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (std::uint8_t byte : data) {
        crc = kCrc32Table[(crc ^ byte) & 0xFFu] ^ (crc >> 8);
    }
    return ~crc;
}

void PoseSerializer::EncodeRecordLe(const CameraPoseRecord& src,
                                    std::span<std::uint8_t, kRecordSize> dst) {
    std::uint8_t* p = dst.data();
    StoreF32Le(p + 0, src.posX);
    StoreF32Le(p + 4, src.posY);
    StoreF32Le(p + 8, src.posZ);
    StoreF32Le(p + 12, src.rotW);
    StoreF32Le(p + 16, src.rotX);
    StoreF32Le(p + 20, src.rotY);
    StoreF32Le(p + 24, src.rotZ);
    StoreF32Le(p + 28, src.fov);
    StoreU32Le(p + 32, src.viewpointId);
}

void PoseSerializer::DecodeRecordLe(std::span<const std::uint8_t, kRecordSize> src,
                                    CameraPoseRecord& dst) {
    const std::uint8_t* p = src.data();
    dst.posX = LoadF32Le(p + 0);
    dst.posY = LoadF32Le(p + 4);
    dst.posZ = LoadF32Le(p + 8);
    dst.rotW = LoadF32Le(p + 12);
    dst.rotX = LoadF32Le(p + 16);
    dst.rotY = LoadF32Le(p + 20);
    dst.rotZ = LoadF32Le(p + 24);
    dst.fov = LoadF32Le(p + 28);
    dst.viewpointId = LoadU32Le(p + 32);
}

// --- Binary -------------------------------------------------------------------

bool PoseSerializer::WriteBinary(const std::filesystem::path& path,
                                 std::span<const CameraPoseRecord> poses) {
    if (poses.size() > 0xFFFFFFFFull) return false; // count field is uint32

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) return false;

    const std::uint32_t count = static_cast<std::uint32_t>(poses.size());

    // Zero-copy byte view of the record array. On little-endian hosts the
    // packed POD layout already is the LE encoding, so it is viewed in place
    // with no copy; on big-endian hosts each record is encoded field-by-field
    // into a scratch buffer. Either way `payload` is the exact LE byte stream
    // that CRC32 covers and that lands on disk.
    std::vector<std::uint8_t> scratch;
    std::span<const std::uint8_t> payload;

    if constexpr (std::endian::native == std::endian::little) {
        payload = std::span<const std::uint8_t>(
            reinterpret_cast<const std::uint8_t*>(poses.data()), poses.size_bytes());
    } else {
        scratch.resize(poses.size_bytes());
        for (std::size_t i = 0; i < poses.size(); ++i) {
            EncodeRecordLe(poses[i],
                           std::span<std::uint8_t, kRecordSize>(
                               scratch.data() + i * kRecordSize, kRecordSize));
        }
        payload = scratch;
    }

    const std::uint32_t crc = Crc32(payload);

    // Explicit little-endian header (magic is already a byte string).
    std::array<std::uint8_t, kHeaderSize> hdr{};
    std::memcpy(hdr.data(), kBinaryMagic, 8);
    StoreU32Le(hdr.data() + 8, kBinaryVersion);
    StoreU32Le(hdr.data() + 12, count);
    StoreU32Le(hdr.data() + 16, crc);

    out.write(reinterpret_cast<const char*>(hdr.data()),
              static_cast<std::streamsize>(hdr.size()));
    if (!payload.empty()) {
        out.write(reinterpret_cast<const char*>(payload.data()),
                  static_cast<std::streamsize>(payload.size()));
    }
    return static_cast<bool>(out);
}

bool PoseSerializer::ReadBinary(const std::filesystem::path& path,
                                std::vector<CameraPoseRecord>& out) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return false;

    const auto fileSize = static_cast<std::uint64_t>(in.tellg());
    if (fileSize < kHeaderSize) return false;

    in.seekg(0);

    std::array<std::uint8_t, kHeaderSize> hdr{};
    in.read(reinterpret_cast<char*>(hdr.data()),
            static_cast<std::streamsize>(hdr.size()));
    if (!in) return false;

    if (std::memcmp(hdr.data(), kBinaryMagic, 8) != 0) return false;
    if (LoadU32Le(hdr.data() + 8) != kBinaryVersion) return false;

    const std::uint32_t count = LoadU32Le(hdr.data() + 12);
    const std::uint32_t storedCrc = LoadU32Le(hdr.data() + 16);

    const std::uint64_t payloadBytes = std::uint64_t(count) * kRecordSize;
    if (fileSize != kHeaderSize + payloadBytes) return false;

    std::vector<std::uint8_t> payload(static_cast<std::size_t>(payloadBytes));
    if (!payload.empty()) {
        in.read(reinterpret_cast<char*>(payload.data()),
                static_cast<std::streamsize>(payload.size()));
        if (!in) return false;
    }

    // Integrity: CRC32 must match before trusting any records.
    if (Crc32(payload) != storedCrc) return false;

    std::vector<CameraPoseRecord> records(count);
    if constexpr (std::endian::native == std::endian::little) {
        if (count > 0) {
            std::memcpy(records.data(), payload.data(), payload.size());
        }
    } else {
        for (std::size_t i = 0; i < count; ++i) {
            DecodeRecordLe(std::span<const std::uint8_t, kRecordSize>(
                               payload.data() + i * kRecordSize, kRecordSize),
                           records[i]);
        }
    }

    out.swap(records);
    return true;
}

// --- CSV ----------------------------------------------------------------------

bool PoseSerializer::WriteCsv(const std::filesystem::path& path,
                              std::span<const CameraPoseRecord> poses) {
    std::ofstream out(path, std::ios::trunc);
    if (!out) return false;

    out << kCsvHeader << '\n';
    for (const auto& r : poses) {
        out << r.viewpointId << ','
            << Ftoa(r.posX) << ',' << Ftoa(r.posY) << ',' << Ftoa(r.posZ) << ','
            << Ftoa(r.rotW) << ',' << Ftoa(r.rotX) << ',' << Ftoa(r.rotY) << ','
            << Ftoa(r.rotZ) << ','
            << Ftoa(r.fov) << '\n';
    }
    return static_cast<bool>(out);
}

bool PoseSerializer::ReadCsv(const std::filesystem::path& path,
                             std::vector<CameraPoseRecord>& out) {
    std::ifstream in(path);
    if (!in) return false;

    std::string line;
    if (!std::getline(in, line)) return false;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line != kCsvHeader) return false;

    std::vector<CameraPoseRecord> records;
    std::vector<std::string_view> fields;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;

        SplitCsvLine(line, fields);
        if (fields.size() != 9) return false;

        CameraPoseRecord r{};
        std::uint32_t id = 0;
        if (!ParseU32(fields[0], id)) return false;
        r.viewpointId = id;
        float* floats[8] = { &r.posX, &r.posY, &r.posZ,
                             &r.rotW, &r.rotX, &r.rotY, &r.rotZ, &r.fov };
        for (int i = 0; i < 8; ++i) {
            if (!Atof(fields[size_t(i) + 1], *floats[i])) return false;
        }
        records.push_back(r);
    }

    out.swap(records);
    return true;
}

// --- JSON ---------------------------------------------------------------------

bool PoseSerializer::WriteJson(const std::filesystem::path& path,
                               std::span<const CameraPoseRecord> poses,
                               const BoundingBox& bounds) {
    json root;
    root["version"] = kBinaryVersion;
    root["count"] = poses.size();

    // Bounding-sphere metadata: center + radius of the bounds box.
    const float cx = (bounds.min.x + bounds.max.x) * 0.5f;
    const float cy = (bounds.min.y + bounds.max.y) * 0.5f;
    const float cz = (bounds.min.z + bounds.max.z) * 0.5f;
    const float hx = (bounds.max.x - bounds.min.x) * 0.5f;
    const float hy = (bounds.max.y - bounds.min.y) * 0.5f;
    const float hz = (bounds.max.z - bounds.min.z) * 0.5f;
    const float radius = std::sqrt(hx * hx + hy * hy + hz * hz);
    root["boundingSphere"] = {
        { "center", json::array({ cx, cy, cz }) },
        { "radius", radius }
    };

    json arr = json::array();
    for (const auto& r : poses) {
        arr.push_back(json{
            { "id", r.viewpointId },
            { "pos", json::array({ r.posX, r.posY, r.posZ }) },
            { "rot", json::array({ r.rotW, r.rotX, r.rotY, r.rotZ }) },
            { "fov", r.fov }
        });
    }
    root["poses"] = std::move(arr);

    std::ofstream out(path, std::ios::trunc);
    if (!out) return false;
    out << root.dump();
    return static_cast<bool>(out);
}

bool PoseSerializer::ReadJson(const std::filesystem::path& path,
                              std::vector<CameraPoseRecord>& out) {
    std::ifstream in(path);
    if (!in) return false;

    json root;
    try {
        in >> root;
    } catch (...) {
        return false;
    }

    if (!root.is_object() || !root.contains("poses") || !root["poses"].is_array()) {
        return false;
    }

    try {
        std::vector<CameraPoseRecord> records;
        records.reserve(root.value("count", std::size_t{0}));
        for (const auto& item : root["poses"]) {
            if (!item.is_object()) return false;

            CameraPoseRecord r{};
            r.viewpointId = item.at("id").get<std::uint32_t>();
            const auto& pos = item.at("pos");
            const auto& rot = item.at("rot");
            if (!pos.is_array() || pos.size() != 3) return false;
            if (!rot.is_array() || rot.size() != 4) return false;
            r.posX = pos[0].get<float>();
            r.posY = pos[1].get<float>();
            r.posZ = pos[2].get<float>();
            r.rotW = rot[0].get<float>();
            r.rotX = rot[1].get<float>();
            r.rotY = rot[2].get<float>();
            r.rotZ = rot[3].get<float>();
            r.fov = item.at("fov").get<float>();
            records.push_back(r);
        }
        out.swap(records);
    } catch (...) {
        return false;
    }
    return true;
}

} // namespace nosp::camera
