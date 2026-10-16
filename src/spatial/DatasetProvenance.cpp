#include "nosp/spatial/DatasetProvenance.hpp"

#include <filesystem>
#include <cmath>
#include <array>
#include <cerrno>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <sstream>
#include <vector>

namespace nosp::spatial {

// ---------------------------------------------------------------------------
// SHA-256 (FIPS 180-4), self-contained: the repository has no other hash
// implementation and the dataset tools must not depend on a crypto library.
// ---------------------------------------------------------------------------
namespace {

constexpr std::array<std::uint32_t, 64> kSha256K = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u, 0x923f82a4u, 0xab1c5ed5u,
    0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u, 0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u,
    0xe49b69c1u, 0xefbe4786u, 0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u, 0x06ca6351u, 0x14292967u,
    0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u, 0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u,
    0xa2bfe8a1u, 0xa81a664bu, 0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au, 0x5b9cca4fu, 0x682e6ff3u,
    0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u, 0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
};

inline std::uint32_t Rotr(std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }

class Sha256 {
public:
    void Update(const std::uint8_t* data, std::size_t len) {
        for (std::size_t i = 0; i < len; ++i) {
            block_[blockLen_++] = data[i];
            if (blockLen_ == 64) {
                Compress();
                blockLen_ = 0;
            }
        }
        bitLen_ += std::uint64_t(len) * 8u;
    }

    std::string FinalHex() {
        const std::uint64_t bits = bitLen_;
        const std::uint8_t pad80 = 0x80;
        UpdateNoLen(&pad80, 1);
        const std::uint8_t zero = 0;
        while (blockLen_ != 56) UpdateNoLen(&zero, 1);
        std::uint8_t lenBytes[8];
        for (int i = 0; i < 8; ++i) lenBytes[i] = std::uint8_t(bits >> (56 - 8 * i));
        UpdateNoLen(lenBytes, 8);

        static const char* hex = "0123456789abcdef";
        std::string out;
        out.reserve(64);
        for (std::uint32_t v : h_) {
            for (int s = 28; s >= 0; s -= 4) out.push_back(hex[(v >> s) & 0xFu]);
        }
        return out;
    }

private:
    void UpdateNoLen(const std::uint8_t* data, std::size_t len) {
        for (std::size_t i = 0; i < len; ++i) {
            block_[blockLen_++] = data[i];
            if (blockLen_ == 64) {
                Compress();
                blockLen_ = 0;
            }
        }
    }

    void Compress() {
        std::uint32_t w[64];
        for (int i = 0; i < 16; ++i) {
            w[i] = (std::uint32_t(block_[4 * i]) << 24) | (std::uint32_t(block_[4 * i + 1]) << 16) |
                   (std::uint32_t(block_[4 * i + 2]) << 8) | std::uint32_t(block_[4 * i + 3]);
        }
        for (int i = 16; i < 64; ++i) {
            const std::uint32_t s0 = Rotr(w[i - 15], 7) ^ Rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const std::uint32_t s1 = Rotr(w[i - 2], 17) ^ Rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        std::uint32_t a = h_[0], b = h_[1], c = h_[2], d = h_[3];
        std::uint32_t e = h_[4], f = h_[5], g = h_[6], h = h_[7];
        for (int i = 0; i < 64; ++i) {
            const std::uint32_t S1 = Rotr(e, 6) ^ Rotr(e, 11) ^ Rotr(e, 25);
            const std::uint32_t ch = (e & f) ^ (~e & g);
            const std::uint32_t t1 = h + S1 + ch + kSha256K[size_t(i)] + w[i];
            const std::uint32_t S0 = Rotr(a, 2) ^ Rotr(a, 13) ^ Rotr(a, 22);
            const std::uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const std::uint32_t t2 = S0 + maj;
            h = g; g = f; f = e; e = d + t1;
            d = c; c = b; b = a; a = t1 + t2;
        }
        h_[0] += a; h_[1] += b; h_[2] += c; h_[3] += d;
        h_[4] += e; h_[5] += f; h_[6] += g; h_[7] += h;
    }

    std::array<std::uint32_t, 8> h_ = { 0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
                                        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u };
    std::array<std::uint8_t, 64> block_{};
    std::size_t blockLen_ = 0;
    std::uint64_t bitLen_ = 0;
};

} // namespace

std::string ComputeSha256Hex(std::span<const std::uint8_t> data) {
    Sha256 s;
    s.Update(data.data(), data.size());
    return s.FinalHex();
}

bool ComputeFileSha256Hex(const std::filesystem::path& path, std::string& outHex, std::string* err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        if (err) *err = "cannot open " + path.string();
        return false;
    }
    Sha256 s;
    std::vector<char> buf(64 * 1024);
    while (in) {
        in.read(buf.data(), std::streamsize(buf.size()));
        const std::streamsize got = in.gcount();
        if (got > 0) s.Update(reinterpret_cast<const std::uint8_t*>(buf.data()), std::size_t(got));
    }
    if (in.bad()) {
        if (err) *err = "read error on " + path.string();
        return false;
    }
    outHex = s.FinalHex();
    return true;
}

// ---------------------------------------------------------------------------
// JSON sidecar
// ---------------------------------------------------------------------------
namespace {

/// One visitor drives serialization, parsing and comparison, so the three can
/// never disagree about which fields exist or what they are called.
template <class V>
void VisitFields(DatasetProvenance& p, V&& v) {
    v.Str("format", nullptr); // constant marker, handled by the visitor
    v.Int("format_version", nullptr);
    v.Bool("complete", p.complete);
    v.Str("tool", &p.tool);
    v.Str("build_git_commit", &p.buildGitCommit);
    v.Str("scene_source", &p.sceneSource);
    v.Str("mesh_path", &p.meshPath);
    v.Str("mesh_sha256", &p.meshSha256);
    v.Str("scene_geometry_sha256", &p.sceneGeometrySha256);
    v.U32("triangle_count", p.triangleCount);
    v.F32("aabb_min_x", p.sceneBounds.min.x);
    v.F32("aabb_min_y", p.sceneBounds.min.y);
    v.F32("aabb_min_z", p.sceneBounds.min.z);
    v.F32("aabb_max_x", p.sceneBounds.max.x);
    v.F32("aabb_max_y", p.sceneBounds.max.y);
    v.F32("aabb_max_z", p.sceneBounds.max.z);
    v.U32("orbit_view_count", p.orbitViewCount);
    v.F32("orbit_radius_requested", p.orbitRadiusRequested);
    v.F32("orbit_radius_effective", p.orbitRadiusEffective);
    v.F32("orbit_fovy_deg", p.orbitFovyDeg);
    v.I32("orbit_relax_steps", p.orbitRelaxSteps);
    v.U64("orbit_relax_seed", p.orbitRelaxSeed);
    v.F32("orbit_elev_min_deg", p.orbitElevMinDeg);
    v.F32("orbit_elev_max_deg", p.orbitElevMaxDeg);
    v.U64("seed", p.seed);
    if (v.IncludeV2Fields()) {
        v.Str("radius_mode", &p.radiusMode);
        v.Bool("radius_absolute", p.radiusAbsolute);
        v.Str("radius_scales_csv", &p.radiusScalesCsv);
        v.F32("radius_min", p.radiusMin);
        v.F32("radius_max", p.radiusMax);
        v.U64("radius_seed", p.radiusSeedValue);
    }
    if (v.IncludeV3Fields()) {
        v.Str("pose_quat_convention", &p.poseQuatConvention);
        v.Str("orbit_path_kind", &p.orbitPathKind);
        v.Str("orbit_path_params", &p.orbitPathParams);
        v.F32("orbit_roll_deg", p.orbitRollDeg);
        v.F32("orbit_target_offset_frac", p.orbitTargetOffsetFrac);
        v.F32("orbit_target_bearing_deg", p.orbitTargetBearingDeg);
        v.Str("orbit_up_mode", &p.orbitUpMode);
        v.Str("fovy_protocol", &p.fovyProtocol);
        v.F32("orbit_min_nn_deg_raw", p.orbitMinNnDegRaw);
        v.F32("orbit_min_nn_deg_relaxed", p.orbitMinNnDegRelaxed);
        v.Str("split_families", &p.splitFamilies);
    }
    v.U32("grid_steps", p.gridSteps);
    v.U32("ray_grid", p.rayGrid);
    v.F32("aspect_ratio", p.aspectRatio);
    v.U32("view_depth_steps", p.viewDepthSteps);
    v.F32("min_triangle_ratio", p.minTriangleRatio);
    v.F32("ct", p.ct);
    v.F32("ci", p.ci);
    v.U32("schema_version", p.schemaVersion);
    v.U32("record_size", p.recordSize);
    v.U32("record_count", p.recordCount);
    v.Hex32("payload_crc32", p.payloadCrc32);
}

constexpr const char* kFormatName = "nosp-dataset-provenance";

std::string Escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 2);
    for (char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", unsigned(static_cast<unsigned char>(c)));
                    out += buf;
                } else {
                    out += c;
                }
        }
    }
    return out;
}

struct Writer {
    std::ostringstream os;
    bool first = true;
    void Key(const char* k) {
        os << (first ? "{\n" : ",\n") << "  \"" << k << "\": ";
        first = false;
    }
    void Str(const char* k, std::string* v) {
        Key(k);
        os << '"' << Escape(v ? *v : std::string(kFormatName)) << '"';
    }
    void Int(const char* k, int*) { Key(k); os << DatasetProvenance::kFormatVersion; }
    [[nodiscard]] bool IncludeV2Fields() const { return true; } // this build writes v3 ...
    [[nodiscard]] bool IncludeV3Fields() const { return true; } // ... which includes v2
    void Bool(const char* k, bool& v) { Key(k); os << (v ? "true" : "false"); }
    void U32(const char* k, std::uint32_t& v) { Key(k); os << v; }
    void I32(const char* k, int& v) { Key(k); os << v; }
    void U64(const char* k, std::uint64_t& v) { Key(k); os << v; }
    void F32(const char* k, float& v) {
        Key(k);
        char buf[48];
        std::snprintf(buf, sizeof(buf), "%.9g", double(v));
        os << buf;
    }
    void Hex32(const char* k, std::uint32_t& v) {
        Key(k);
        char buf[16];
        std::snprintf(buf, sizeof(buf), "\"0x%08X\"", v);
        os << buf;
    }
};

/// Minimal parser for the flat object the Writer produces: string, number and
/// boolean values only. Values are kept as raw tokens (strings unescaped).
bool ParseFlatObject(const std::string& text, std::map<std::string, std::string>& kv,
                     std::map<std::string, bool>& isString, std::string* err) {
    std::size_t i = 0;
    auto ws = [&] { while (i < text.size() && std::strchr(" \t\r\n", text[i])) ++i; };
    auto fail = [&](const std::string& m) {
        if (err) *err = m + " at offset " + std::to_string(i);
        return false;
    };
    auto parseString = [&](std::string& out) -> bool {
        if (i >= text.size() || text[i] != '"') return false;
        ++i;
        out.clear();
        while (i < text.size() && text[i] != '"') {
            char c = text[i++];
            if (c == '\\') {
                if (i >= text.size()) return false;
                const char e = text[i++];
                switch (e) {
                    case '"': out += '"'; break;
                    case '\\': out += '\\'; break;
                    case '/': out += '/'; break;
                    case 'n': out += '\n'; break;
                    case 'r': out += '\r'; break;
                    case 't': out += '\t'; break;
                    case 'u': {
                        if (i + 4 > text.size()) return false;
                        const unsigned long cp = std::strtoul(text.substr(i, 4).c_str(), nullptr, 16);
                        i += 4;
                        if (cp > 0x7F) return false; // the writer only escapes control characters
                        out += char(cp);
                        break;
                    }
                    default: return false;
                }
            } else {
                out += c;
            }
        }
        if (i >= text.size()) return false;
        ++i; // closing quote
        return true;
    };

    ws();
    if (i >= text.size() || text[i] != '{') return fail("expected '{'");
    ++i;
    ws();
    if (i < text.size() && text[i] == '}') { ++i; return true; }
    while (true) {
        ws();
        std::string key;
        if (!parseString(key)) return fail("expected key string");
        ws();
        if (i >= text.size() || text[i] != ':') return fail("expected ':'");
        ++i;
        ws();
        std::string value;
        bool str = false;
        if (i < text.size() && text[i] == '"') {
            if (!parseString(value)) return fail("bad string value");
            str = true;
        } else {
            const std::size_t start = i;
            while (i < text.size() && !std::strchr(",}\r\n\t ", text[i])) ++i;
            value = text.substr(start, i - start);
            if (value.empty()) return fail("empty value");
        }
        if (kv.count(key)) return fail("duplicate key \"" + key + "\"");
        kv[key] = value;
        isString[key] = str;
        ws();
        if (i < text.size() && text[i] == ',') { ++i; continue; }
        if (i < text.size() && text[i] == '}') { ++i; break; }
        return fail("expected ',' or '}'");
    }
    ws();
    if (i != text.size()) return fail("trailing content");
    return true;
}

struct Reader {
    std::map<std::string, std::string>& kv;
    std::map<std::string, bool>& isString;
    std::string error;
    std::size_t consumed = 0;
    int version = 0; // set by Int("format_version", ...) before any v2-gated field is visited

    [[nodiscard]] bool IncludeV2Fields() const { return version >= 2; }
    [[nodiscard]] bool IncludeV3Fields() const { return version >= 3; }

    const std::string* Take(const char* k, bool wantString) {
        if (!error.empty()) return nullptr;
        auto it = kv.find(k);
        if (it == kv.end()) { error = std::string("missing key \"") + k + "\""; return nullptr; }
        if (isString[k] != wantString) {
            error = std::string("key \"") + k + (wantString ? "\" must be a string" : "\" must not be a string");
            return nullptr;
        }
        ++consumed;
        return &it->second;
    }
    template <class T>
    void Number(const char* k, T& out, bool isUnsigned, bool isFloat) {
        const std::string* v = Take(k, false);
        if (!v) return;
        char* end = nullptr;
        errno = 0;
        if (isFloat) {
            const double d = std::strtod(v->c_str(), &end);
            out = T(d);
        } else if (isUnsigned) {
            if (!v->empty() && (*v)[0] == '-') { error = std::string("negative value for \"") + k + "\""; return; }
            out = T(std::strtoull(v->c_str(), &end, 10));
        } else {
            out = T(std::strtoll(v->c_str(), &end, 10));
        }
        if (end == v->c_str() || *end != '\0' || errno == ERANGE) {
            error = std::string("bad number for \"") + k + "\": " + *v;
        }
    }
    void Str(const char* k, std::string* v) {
        const std::string* s = Take(k, true);
        if (!s) return;
        if (!v) {
            if (*s != kFormatName) error = "not a nosp dataset provenance file (format = \"" + *s + "\")";
            return;
        }
        *v = *s;
    }
    void Int(const char* k, int*) {
        int v = 0;
        Number(k, v, false, false);
        if (error.empty() &&
            (v < DatasetProvenance::kMinSupportedFormatVersion || v > DatasetProvenance::kFormatVersion)) {
            error = "unsupported provenance format_version " + std::to_string(v);
            return;
        }
        if (error.empty()) version = v;
    }
    void Bool(const char* k, bool& v) {
        const std::string* s = Take(k, false);
        if (!s) return;
        if (*s == "true") v = true;
        else if (*s == "false") v = false;
        else error = std::string("bad boolean for \"") + k + "\"";
    }
    void U32(const char* k, std::uint32_t& v) { Number(k, v, true, false); }
    void I32(const char* k, int& v) { Number(k, v, false, false); }
    void U64(const char* k, std::uint64_t& v) { Number(k, v, true, false); }
    void F32(const char* k, float& v) { Number(k, v, false, true); }
    void Hex32(const char* k, std::uint32_t& v) {
        const std::string* s = Take(k, true);
        if (!s) return;
        if (s->size() != 10 || (*s)[0] != '0' || ((*s)[1] != 'x' && (*s)[1] != 'X')) {
            error = std::string("bad hex value for \"") + k + "\"";
            return;
        }
        char* end = nullptr;
        v = std::uint32_t(std::strtoul(s->c_str() + 2, &end, 16));
        if (*end != '\0') error = std::string("bad hex value for \"") + k + "\"";
    }
};

} // namespace

std::filesystem::path ProvenancePathFor(const std::filesystem::path& datasetPath) {
    return std::filesystem::path(datasetPath.string() + ".provenance.json");
}

std::string ProvenanceToJson(const DatasetProvenance& p) {
    DatasetProvenance copy = p; // the visitor takes mutable refs; serialization never writes
    Writer w;
    VisitFields(copy, w);
    w.os << "\n}\n";
    return w.os.str();
}

bool ProvenanceFromJson(const std::string& text, DatasetProvenance& out, std::string* err) {
    std::map<std::string, std::string> kv;
    std::map<std::string, bool> isString;
    if (!ParseFlatObject(text, kv, isString, err)) return false;
    DatasetProvenance p;
    Reader r{ kv, isString, {}, 0 };
    VisitFields(p, r);
    if (r.error.empty() && r.consumed != kv.size()) {
        r.error = "unknown key(s) in provenance file (" + std::to_string(kv.size() - r.consumed) +
                  " not part of format_version " + std::to_string(DatasetProvenance::kFormatVersion) + ")";
    }
    if (!r.error.empty()) {
        if (err) *err = r.error;
        return false;
    }
    out = p;
    return true;
}

bool WriteProvenance(const std::filesystem::path& path, const DatasetProvenance& p, std::string* err) {
    const std::string text = ProvenanceToJson(p);
    // Write-then-rename so a crash never leaves a half-written sidecar.
    const std::filesystem::path tmp(path.string() + ".tmp");
    {
        std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
        if (!out) {
            if (err) *err = "cannot open " + tmp.string();
            return false;
        }
        out.write(text.data(), std::streamsize(text.size()));
        if (!out.good()) {
            if (err) *err = "write error on " + tmp.string();
            return false;
        }
    }
    std::error_code ec;
    std::filesystem::rename(tmp, path, ec);
    if (ec) {
        // Windows rename does not replace an existing file on every runtime.
        std::filesystem::remove(path, ec);
        ec.clear();
        std::filesystem::rename(tmp, path, ec);
    }
    if (ec) {
        if (err) *err = "cannot move " + tmp.string() + " to " + path.string() + ": " + ec.message();
        return false;
    }
    return true;
}

bool ReadProvenance(const std::filesystem::path& path, DatasetProvenance& out, std::string* err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        if (err) *err = "cannot open " + path.string();
        return false;
    }
    std::ostringstream ss;
    ss << in.rdbuf();
    std::string perr;
    if (!ProvenanceFromJson(ss.str(), out, &perr)) {
        if (err) *err = path.string() + ": " + perr;
        return false;
    }
    return true;
}

bool SameCollectionRun(const DatasetProvenance& a, const DatasetProvenance& b, std::string* why) {
    DatasetProvenance x = a, y = b;
    // Progress / build fields are not part of run identity.
    x.complete = y.complete = false;
    x.recordCount = y.recordCount = 0;
    x.payloadCrc32 = y.payloadCrc32 = 0;
    x.buildGitCommit = y.buildGitCommit = "";
    x.tool = y.tool = "";

    // Compare field by field through the same visitor, so the first
    // difference can be named.
    Writer wa, wb;
    VisitFields(x, wa);
    VisitFields(y, wb);
    const std::string ja = wa.os.str(), jb = wb.os.str();
    if (ja == jb) return true;
    if (why) {
        std::istringstream sa(ja), sb(jb);
        std::string la, lb;
        while (std::getline(sa, la) && std::getline(sb, lb)) {
            if (la != lb) {
                *why = "provenance differs: " + la + "  vs  " + lb;
                return false;
            }
        }
        *why = "provenance differs";
    }
    return false;
}

bool ReadPosesCsv(const std::filesystem::path& path, std::vector<camera::OrbitPose>& out, std::string& err) {
    out.clear();
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open poses file " + path.string();
        return false;
    }
    std::string line;
    bool header = false;
    std::size_t lineNo = 0;
    while (std::getline(in, line)) {
        ++lineNo;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        if (!header) {
            if (line.rfind("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy", 0) != 0) {
                err = path.string() + ": missing the --dump-poses header line";
                return false;
            }
            header = true;
            continue;
        }
        float v[14];
        char* p = line.data();
        for (int k = 0; k < 14; ++k) {
            char* end = nullptr;
            v[k] = std::strtof(p, &end);
            if (end == p || (k < 13 && *end != ',') || !std::isfinite(v[k])) {
                err = path.string() + ":" + std::to_string(lineNo) + ": expected 14 finite comma-separated numbers";
                return false;
            }
            p = end + (k < 13 ? 1 : 0);
        }
        camera::OrbitPose pose{};
        pose.index = static_cast<int>(out.size());
        pose.position = { v[1], v[2], v[3] };
        pose.target = { v[4], v[5], v[6] };
        pose.up = { v[7], v[8], v[9] };
        pose.azimuthDeg = v[11];
        pose.elevationDeg = v[12];
        pose.radius = v[13];
        pose.camera.position = pose.position;
        pose.camera.target = pose.target;
        pose.camera.up = pose.up;
        pose.camera.fovy = v[10];
        pose.camera.projection = CAMERA_PERSPECTIVE;
        out.push_back(pose);
    }
    if (!header || out.empty()) {
        err = path.string() + ": no poses";
        return false;
    }
    return true;
}

bool WritePosesCsv(const std::filesystem::path& path, const std::vector<camera::OrbitPose>& poses,
                   const std::string& comment, std::string& err) {
    std::FILE* f = std::fopen(path.string().c_str(), "wb");
    if (f == nullptr) {
        err = "cannot write " + path.string();
        return false;
    }
    std::fprintf(f, "# %s\n", comment.c_str());
    std::fprintf(f, "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n");
    for (const camera::OrbitPose& p : poses) {
        const Camera3D& c = p.camera;
        std::fprintf(f, "%d,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g,%.9g\n", p.index,
                     double(c.position.x), double(c.position.y), double(c.position.z), double(c.target.x),
                     double(c.target.y), double(c.target.z), double(c.up.x), double(c.up.y), double(c.up.z),
                     double(c.fovy), double(p.azimuthDeg), double(p.elevationDeg), double(p.radius));
    }
    const bool ok = std::fflush(f) == 0;
    std::fclose(f);
    if (!ok) err = "write failed: " + path.string();
    return ok;
}

} // namespace nosp::spatial
