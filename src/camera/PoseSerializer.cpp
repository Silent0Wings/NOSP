#include "nosp/camera/PoseSerializer.hpp"

#include <nlohmann/json.hpp>

#include <charconv>
#include <cmath>
#include <fstream>
#include <system_error>

namespace nosp::camera {

namespace {

using nlohmann::json;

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

// --- Binary -------------------------------------------------------------------

bool PoseSerializer::WriteBinary(const std::filesystem::path& path,
                                 std::span<const CameraPoseRecord> poses) {
    if (poses.size() > 0xFFFFFFFFull) return false; // count field is uint32

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out) return false;

    BinaryHeader hdr{};
    for (size_t i = 0; i < 8; ++i) hdr.magic[i] = kBinaryMagic[i];
    hdr.version = kBinaryVersion;
    hdr.count = static_cast<std::uint32_t>(poses.size());

    out.write(reinterpret_cast<const char*>(&hdr), sizeof(hdr));
    // Single contiguous write over the packed POD array (spec: zero-copy).
    if (!poses.empty()) {
        out.write(reinterpret_cast<const char*>(poses.data()),
                  std::streamsize(poses.size() * sizeof(CameraPoseRecord)));
    }
    return static_cast<bool>(out);
}

bool PoseSerializer::ReadBinary(const std::filesystem::path& path,
                                std::vector<CameraPoseRecord>& out) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return false;

    const auto fileSize = static_cast<std::uint64_t>(in.tellg());
    if (fileSize < sizeof(BinaryHeader)) return false;

    in.seekg(0);
    BinaryHeader hdr{};
    in.read(reinterpret_cast<char*>(&hdr), sizeof(hdr));
    if (!in) return false;

    for (size_t i = 0; i < 8; ++i) {
        if (hdr.magic[i] != kBinaryMagic[i]) return false;
    }
    if (hdr.version != kBinaryVersion) return false;

    // Truncation / count-vs-size validation before allocating.
    const std::uint64_t expected =
        sizeof(BinaryHeader) + std::uint64_t(hdr.count) * sizeof(CameraPoseRecord);
    if (fileSize != expected) return false;

    std::vector<CameraPoseRecord> records(hdr.count);
    if (hdr.count > 0) {
        in.read(reinterpret_cast<char*>(records.data()),
                std::streamsize(std::uint64_t(hdr.count) * sizeof(CameraPoseRecord)));
        if (!in) return false;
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

    // Bounding-sphere metadata (spec stage 2 item 4).
    const json center = json::array({ bounds.min.x, bounds.min.y, bounds.min.z });
    const json corner = json::array({ bounds.max.x, bounds.max.y, bounds.max.z });
    root["boundingSphere"] = { { "min", center }, { "max", corner } };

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
        records.reserve(root["count"].get<size_t>());
        for (const auto& item : root["poses"]) {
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
