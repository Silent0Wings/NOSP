// Gaussian splat PLY loader (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 4 Item 1).
// Field semantics adapted from maya-gaussian-splatting-viewport-plugin src/PlyLoader.cpp (MIT License, Copyright (c) 2026 chordee); cross-checked against splatview viewer/dataset.cc (MIT). Parser is original.
//
// Both donor projects are released under the MIT License; their copyright notices
// and permission text apply to the adopted field semantics (position, scale and
// opacity activations, quaternion order, SH coefficient layout). No donor code is
// copied: the header parser, the payload reader and every helper are written here.

#include "nosp/render/SplatPly.hpp"

#include <bit>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <ios>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace nosp::render {

namespace {

// The payload is read with memcpy from the file bytes, which yields the right
// float only on a little-endian host. Every supported target is little-endian.
static_assert(std::endian::native == std::endian::little,
              "SplatPly reads little-endian float payloads with memcpy; a big-endian host needs a byte swap");

constexpr std::size_t kNotFound = static_cast<std::size_t>(-1);
constexpr std::size_t kFloatBytes = 4;

/// Per-splat floats outside the SH rest block: mean3 + scale3 + rot4 + opacity1
/// + rgb3 = 14. In-memory bytes per splat = (14 + 3 * nb) * 4 with nb SH bases
/// per colour channel (0 for degree 0).
constexpr std::size_t kBaseFloatsPerSplat = 14;

/// Required per-vertex properties, in the order the record loop reads them.
constexpr std::string_view kRequired[14] = {
    "x", "y", "z",
    "scale_0", "scale_1", "scale_2",
    "rot_0", "rot_1", "rot_2", "rot_3",
    "opacity",
    "f_dc_0", "f_dc_1", "f_dc_2",
};
constexpr std::size_t kIxX = 0, kIxScale = 3, kIxRot = 6, kIxOpacity = 10, kIxDc = 11;

struct Header {
    std::vector<std::string> props; ///< Every vertex property, all float, file order
    std::uint64_t vertexCount = 0;
    std::size_t dataOffset = 0;     ///< First payload byte (after the end_header newline)
    std::string error;              ///< Empty on success
};

std::string_view StripCR(std::string_view line) noexcept {
    if (!line.empty() && line.back() == '\r') {
        line.remove_suffix(1);
    }
    return line;
}

std::vector<std::string_view> SplitTokens(std::string_view line) {
    std::vector<std::string_view> out;
    std::size_t i = 0;
    while (i < line.size()) {
        while (i < line.size() && (line[i] == ' ' || line[i] == '\t')) {
            ++i;
        }
        const std::size_t start = i;
        while (i < line.size() && line[i] != ' ' && line[i] != '\t') {
            ++i;
        }
        if (i > start) {
            out.push_back(line.substr(start, i - start));
        }
    }
    return out;
}

std::size_t FindProp(const std::vector<std::string>& props, std::string_view name) noexcept {
    for (std::size_t i = 0; i < props.size(); ++i) {
        if (props[i] == name) {
            return i;
        }
    }
    return kNotFound;
}

bool ParseCount(std::string_view text, std::uint64_t& out) noexcept {
    if (text.empty()) {
        return false;
    }
    const char* const last = text.data() + text.size();
    const auto [ptr, ec] = std::from_chars(text.data(), last, out);
    return ec == std::errc{} && ptr == last;
}

/// Reads the ASCII header. Stops after the end_header line; `dataOffset` then
/// points at the first payload byte.
Header ParseHeader(std::string_view bytes) {
    Header h;
    std::size_t pos = 0;
    bool sawMagic = false;
    bool sawFormat = false;
    bool sawElement = false;
    bool sawEnd = false;

    while (!sawEnd) {
        const std::size_t nl = bytes.find('\n', pos);
        if (nl == std::string_view::npos) {
            h.error = "malformed PLY: header has no end_header line";
            return h;
        }
        const std::string_view line = StripCR(bytes.substr(pos, nl - pos));
        pos = nl + 1;

        if (!sawMagic) {
            if (line != "ply") {
                h.error = "not a PLY file: missing 'ply' magic";
                return h;
            }
            sawMagic = true;
            continue;
        }

        const std::vector<std::string_view> tok = SplitTokens(line);
        if (tok.empty() || tok[0] == "comment" || tok[0] == "obj_info") {
            continue;
        }
        const std::string_view kw = tok[0];

        if (kw == "end_header") {
            sawEnd = true;
            continue;
        }

        if (kw == "format") {
            if (sawFormat) {
                h.error = "malformed PLY: duplicate format line";
                return h;
            }
            if (tok.size() != 3) {
                h.error = "malformed PLY: format line needs a format and a version";
                return h;
            }
            if (tok[1] != "binary_little_endian") {
                h.error = "unsupported format: " + std::string(tok[1]);
                return h;
            }
            if (tok[2] != "1.0") {
                h.error = "unsupported format version: " + std::string(tok[2]);
                return h;
            }
            sawFormat = true;
            continue;
        }

        if (kw == "element") {
            if (sawElement) {
                h.error = "unsupported: a second element (only one vertex element is accepted)";
                return h;
            }
            if (tok.size() != 3) {
                h.error = "malformed PLY: element line needs a name and a count";
                return h;
            }
            if (tok[1] != "vertex") {
                h.error = "unsupported element: " + std::string(tok[1]);
                return h;
            }
            if (!ParseCount(tok[2], h.vertexCount)) {
                h.error = "malformed PLY: bad vertex count '" + std::string(tok[2]) + "'";
                return h;
            }
            sawElement = true;
            continue;
        }

        if (kw == "property") {
            if (!sawElement) {
                h.error = "malformed PLY: property declared before element vertex";
                return h;
            }
            if (tok.size() >= 2 && tok[1] == "list") {
                h.error = "unsupported: list property";
                return h;
            }
            if (tok.size() != 3) {
                h.error = "malformed PLY: property line needs a type and a name";
                return h;
            }
            if (tok[1] != "float" && tok[1] != "float32") {
                h.error = "unsupported property type: " + std::string(tok[1]) + " " + std::string(tok[2]);
                return h;
            }
            if (FindProp(h.props, tok[2]) != kNotFound) {
                h.error = "duplicate property: " + std::string(tok[2]);
                return h;
            }
            h.props.emplace_back(tok[2]);
            continue;
        }

        h.error = "unrecognised header line: " + std::string(line);
        return h;
    }

    if (!sawFormat) {
        h.error = "malformed PLY: missing format line";
        return h;
    }
    if (!sawElement) {
        h.error = "malformed PLY: missing element vertex";
        return h;
    }
    h.dataOffset = pos;
    return h;
}

/// Clamp a colour to [0, 1]; NaN maps to 0.
float ClampUnit(double v) noexcept {
    if (!(v > 0.0)) {
        return 0.0f;
    }
    if (v >= 1.0) {
        return 1.0f;
    }
    return static_cast<float>(v);
}

/// File quaternion is w first; output is raylib (x, y, z, w). Normalised; a
/// non-finite or near-zero input becomes identity and sets `repaired`.
Quaternion WFirstToRaylib(float w, float x, float y, float z, bool& repaired) noexcept {
    if (std::isfinite(w) && std::isfinite(x) && std::isfinite(y) && std::isfinite(z)) {
        const double dw = w;
        const double dx = x;
        const double dy = y;
        const double dz = z;
        const double len = std::sqrt(dw * dw + dx * dx + dy * dy + dz * dz);
        if (len >= 1e-8) {
            const double inv = 1.0 / len;
            return Quaternion{ static_cast<float>(dx * inv), static_cast<float>(dy * inv),
                               static_cast<float>(dz * inv), static_cast<float>(dw * inv) };
        }
    }
    repaired = true;
    return Quaternion{ 0.0f, 0.0f, 0.0f, 1.0f };
}

} // namespace

SplatLoadResult ParseSplatPly(std::string_view bytes) {
    SplatLoadResult out;

    const Header h = ParseHeader(bytes);
    if (!h.error.empty()) {
        out.error = h.error;
        return out;
    }

    std::size_t ix[kBaseFloatsPerSplat];
    for (std::size_t i = 0; i < kBaseFloatsPerSplat; ++i) {
        ix[i] = FindProp(h.props, kRequired[i]);
        if (ix[i] == kNotFound) {
            out.error = "missing required property: " + std::string(kRequired[i]);
            return out;
        }
    }

    // f_rest_* count selects the SH degree: 0 -> 0, 9 -> 1, 24 -> 2, 45 -> 3.
    std::size_t restCount = 0;
    for (const std::string& p : h.props) {
        if (std::string_view(p).starts_with("f_rest_")) {
            ++restCount;
        }
    }
    std::size_t nb = 0;
    switch (restCount) {
    case 0:  out.shDegree = 0; nb = 0;  break;
    case 9:  out.shDegree = 1; nb = 3;  break;
    case 24: out.shDegree = 2; nb = 8;  break;
    case 45: out.shDegree = 3; nb = 15; break;
    default:
        out.error = "unsupported f_rest count: " + std::to_string(restCount) +
                    " (expected 0, 9, 24 or 45)";
        return out;
    }

    // restIdx[f] = property index of f_rest_f, file order (channel-major).
    std::vector<std::size_t> restIdx(restCount, kNotFound);
    for (std::size_t f = 0; f < restCount; ++f) {
        const std::string name = "f_rest_" + std::to_string(f);
        restIdx[f] = FindProp(h.props, name);
        if (restIdx[f] == kNotFound) {
            out.error = "f_rest properties must be f_rest_0..f_rest_" +
                        std::to_string(restCount - 1) + ", missing " + name;
            return out;
        }
    }

    const std::size_t stride = h.props.size() * kFloatBytes;
    const std::size_t avail = bytes.size() - h.dataOffset;
    if (h.vertexCount > static_cast<std::uint64_t>(avail / stride)) {
        out.error = "truncated payload: " + std::to_string(h.vertexCount) + " vertices of " +
                    std::to_string(stride) + " bytes need more than the " +
                    std::to_string(avail) + " bytes present";
        return out;
    }
    const std::size_t n = static_cast<std::size_t>(h.vertexCount);

    const char* const base = bytes.data() + h.dataOffset;
    auto field = [base, stride](std::size_t splat, std::size_t prop) noexcept -> float {
        float v = 0.0f;
        std::memcpy(&v, base + splat * stride + prop * kFloatBytes, kFloatBytes);
        return v;
    };

    SplatCloud& cloud = out.cloud;
    cloud.Resize(n);
    out.shRest.assign(n * nb * 3, 0.0f);

    for (std::size_t i = 0; i < n; ++i) {
        cloud.mean[i] = Vector3{ field(i, ix[kIxX]), field(i, ix[kIxX + 1]), field(i, ix[kIxX + 2]) };

        cloud.scale[i] = Vector3{
            static_cast<float>(std::exp(static_cast<double>(field(i, ix[kIxScale])))),
            static_cast<float>(std::exp(static_cast<double>(field(i, ix[kIxScale + 1])))),
            static_cast<float>(std::exp(static_cast<double>(field(i, ix[kIxScale + 2])))),
        };

        bool repaired = false;
        cloud.rotation[i] = WFirstToRaylib(field(i, ix[kIxRot]), field(i, ix[kIxRot + 1]),
                                           field(i, ix[kIxRot + 2]), field(i, ix[kIxRot + 3]),
                                           repaired);
        if (repaired) {
            ++out.repairedQuats;
        }

        const double opacityIn = field(i, ix[kIxOpacity]);
        cloud.opacity[i] = static_cast<float>(1.0 / (1.0 + std::exp(-opacityIn)));

        // Degree-0 colour: DC term of the SH expansion, clamped to displayable range.
        cloud.rgb[i] = Vector3{
            ClampUnit(0.5 + kShC0 * static_cast<double>(field(i, ix[kIxDc]))),
            ClampUnit(0.5 + kShC0 * static_cast<double>(field(i, ix[kIxDc + 1]))),
            ClampUnit(0.5 + kShC0 * static_cast<double>(field(i, ix[kIxDc + 2]))),
        };

        // Channel-major file order f = c * nb + k, stored interleaved as [(i*nb + k)*3 + c].
        for (std::size_t k = 0; k < nb; ++k) {
            for (std::size_t c = 0; c < 3; ++c) {
                out.shRest[(i * nb + k) * 3 + c] = field(i, restIdx[c * nb + k]);
            }
        }
    }

    ComputeCovariances(cloud);
    out.bytesPerSplat = (kBaseFloatsPerSplat + 3 * nb) * kFloatBytes;
    return out;
}

SplatLoadResult LoadSplatPly(const std::string& path) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        SplatLoadResult out;
        out.error = "cannot open: " + path;
        return out;
    }
    const std::streamoff size = in.tellg();
    if (size < 0) {
        SplatLoadResult out;
        out.error = "cannot read: " + path;
        return out;
    }
    in.seekg(0, std::ios::beg);
    std::string bytes(static_cast<std::size_t>(size), '\0');
    if (size > 0 && !in.read(bytes.data(), static_cast<std::streamsize>(size))) {
        SplatLoadResult out;
        out.error = "cannot read: " + path;
        return out;
    }
    return ParseSplatPly(bytes);
}

} // namespace nosp::render
