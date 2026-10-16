#include "nosp/spatial/DirectionalVisibilityEnvelope.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <map>
#include <stdexcept>
#include <utility>

namespace nosp::spatial {

namespace {

// --- small vector helpers (double for the offline paths) -----------------------

[[nodiscard]] Vector3 Normalized(Vector3 v) noexcept {
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 0.0f)) return { 0.0f, 1.0f, 0.0f };
    return { v.x / len, v.y / len, v.z / len };
}

[[nodiscard]] float Dot(Vector3 a, Vector3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
[[nodiscard]] Vector3 Sub(Vector3 a, Vector3 b) noexcept { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
[[nodiscard]] float Length(Vector3 v) noexcept { return std::sqrt(Dot(v, v)); }

/// Children-before-parent order of every node reachable from the root.
[[nodiscard]] std::vector<std::uint32_t> PostOrder(const FlatBVH& bvh) {
    std::vector<std::uint32_t> order;
    order.reserve(bvh.nodes.size());
    std::vector<std::pair<std::uint32_t, bool>> stack;
    stack.reserve(kMaxStackDepth * 2);
    stack.emplace_back(0u, false);
    while (!stack.empty()) {
        auto [idx, expanded] = stack.back();
        stack.pop_back();
        const BvhNode& node = bvh.nodes[idx];
        if (node.count != 0 || expanded) {
            order.push_back(idx);
            continue;
        }
        stack.emplace_back(idx, true);
        stack.emplace_back(node.leftOrFirst + 1u, false);
        stack.emplace_back(node.leftOrFirst, false);
    }
    return order;
}

void ValidateUnitBvh(const FlatBVH& bvh, std::uint32_t unitCount) {
    if (bvh.nodes.empty()) throw std::invalid_argument("DirectionalVisibilityEnvelope: empty unit BVH");
    if (bvh.primIndices.size() != unitCount) {
        throw std::invalid_argument("DirectionalVisibilityEnvelope: primIndices size != unit count");
    }
    for (const std::uint32_t u : bvh.primIndices) {
        if (u >= unitCount) throw std::invalid_argument("DirectionalVisibilityEnvelope: unit index out of range");
    }
    for (const BvhNode& n : bvh.nodes) {
        if (n.count == 0) {
            if (static_cast<std::size_t>(n.leftOrFirst) + 1u >= bvh.nodes.size()) {
                throw std::invalid_argument("DirectionalVisibilityEnvelope: child index out of range");
            }
        } else if (static_cast<std::size_t>(n.leftOrFirst) + n.count > bvh.primIndices.size()) {
            throw std::invalid_argument("DirectionalVisibilityEnvelope: leaf range out of range");
        }
    }
}

/// Per-slot max of the field at one (omega, rho): units first, then nodes
/// bottom-up. \p g has unitCount + nodeCount entries.
void SlotMaxima(const FlatBVH& bvh, std::uint32_t unitCount, std::span<const std::uint32_t> postOrder,
                std::span<const float> unitValues, std::span<float> g) noexcept {
    std::copy(unitValues.begin(), unitValues.end(), g.begin());
    for (const std::uint32_t idx : postOrder) {
        const BvhNode& node = bvh.nodes[idx];
        float m = -std::numeric_limits<float>::infinity();
        if (node.count != 0) {
            for (std::uint32_t p = node.leftOrFirst; p < node.leftOrFirst + node.count; ++p) {
                m = std::max(m, unitValues[bvh.primIndices[p]]);
            }
        } else {
            m = std::max(g[unitCount + node.leftOrFirst], g[unitCount + node.leftOrFirst + 1u]);
        }
        g[unitCount + idx] = m;
    }
}

/// In-place Cholesky solve of the 16x16 SPD system M X = B for 16 right-hand
/// sides laid out as B[row][col]; returns false when M is not positive definite.
bool CholeskySolve16(std::array<double, 256>& M, std::vector<double>& B, std::size_t cols) {
    constexpr std::size_t n = kEnvelopeShCount;
    for (std::size_t j = 0; j < n; ++j) {
        double d = M[j * n + j];
        for (std::size_t k = 0; k < j; ++k) d -= M[j * n + k] * M[j * n + k];
        if (!(d > 0.0)) return false;
        d = std::sqrt(d);
        M[j * n + j] = d;
        for (std::size_t i = j + 1; i < n; ++i) {
            double s = M[i * n + j];
            for (std::size_t k = 0; k < j; ++k) s -= M[i * n + k] * M[j * n + k];
            M[i * n + j] = s / d;
        }
    }
    for (std::size_t c = 0; c < cols; ++c) {
        for (std::size_t i = 0; i < n; ++i) {  // forward: L y = b
            double s = B[i * cols + c];
            for (std::size_t k = 0; k < i; ++k) s -= M[i * n + k] * B[k * cols + c];
            B[i * cols + c] = s / M[i * n + i];
        }
        for (std::size_t ii = n; ii-- > 0;) {   // backward: L^T x = y
            double s = B[ii * cols + c];
            for (std::size_t k = ii + 1; k < n; ++k) s -= M[k * n + ii] * B[k * cols + c];
            B[ii * cols + c] = s / M[ii * n + ii];
        }
    }
    return true;
}

// --- little-endian codec ----------------------------------------------------------

void PutU32(std::vector<std::uint8_t>& out, std::uint32_t v) {
    for (int i = 0; i < 4; ++i) out.push_back(static_cast<std::uint8_t>(v >> (8 * i)));
}
void PutF32(std::vector<std::uint8_t>& out, float f) {
    std::uint32_t v = 0;
    std::memcpy(&v, &f, sizeof v);
    PutU32(out, v);
}

struct Reader {
    std::span<const std::uint8_t> bytes;
    std::size_t pos = 0;
    bool ok = true;
    std::uint32_t U32() {
        if (pos + 4 > bytes.size()) { ok = false; return 0; }
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= static_cast<std::uint32_t>(bytes[pos + static_cast<std::size_t>(i)]) << (8 * i);
        pos += 4;
        return v;
    }
    float F32() {
        const std::uint32_t v = U32();
        float f = 0.0f;
        std::memcpy(&f, &v, sizeof f);
        return f;
    }
};

constexpr char kMagic[8] = { 'N', 'O', 'S', 'P', 'E', 'N', 'V', '1' };
constexpr std::uint32_t kFileVersion = 1;

[[nodiscard]] std::string ProvenanceText(const EnvelopeSet& set) {
    const EnvelopeProvenance& p = set.provenance;
    char crc[16];
    std::snprintf(crc, sizeof crc, "%08x", p.fieldOnnxCrc32);
    std::string s;
    s += "provenance_format_version=3\n";
    s += "dataset_kind=vis_envelope\n";
    s += "tool=" + p.tool + "\n";
    s += "mesh_sha256=" + p.meshSha256 + "\n";
    s += std::string("field_onnx_crc32=") + crc + "\n";
    s += "sh_order=3\n";
    s += "bake_level=" + std::to_string(p.bakeLevel) + "\n";
    s += "held_out_level=" + std::to_string(p.heldOutLevel) + "\n";
    return s;
}

void ParseProvenance(const std::string& text, EnvelopeProvenance& p) {
    std::size_t start = 0;
    while (start < text.size()) {
        std::size_t end = text.find('\n', start);
        if (end == std::string::npos) end = text.size();
        const std::string line = text.substr(start, end - start);
        const std::size_t eq = line.find('=');
        if (eq != std::string::npos) {
            const std::string key = line.substr(0, eq);
            const std::string val = line.substr(eq + 1);
            if (key == "tool") p.tool = val;
            else if (key == "mesh_sha256") p.meshSha256 = val;
            else if (key == "bake_level") p.bakeLevel = static_cast<std::uint32_t>(std::stoul(val));
            else if (key == "held_out_level") p.heldOutLevel = static_cast<std::uint32_t>(std::stoul(val));
            else if (key == "field_onnx_crc32") p.fieldOnnxCrc32 = static_cast<std::uint32_t>(std::stoul(val, nullptr, 16));
        }
        start = end + 1;
    }
}

} // namespace

// --- SH basis ---------------------------------------------------------------------

void ShBasis(Vector3 omega, ShBasis16& out) noexcept {
    ShBasisT<float>(omega.x, omega.y, omega.z, out);
}

float EnvelopeUpper(const NodeEnvelope& env, const ShBasis16& basis) noexcept {
    float s = 0.0f;
    for (std::uint32_t k = 0; k < kEnvelopeShCount; ++k) s += env.sh[k] * basis[k];
    return s + env.eps;
}

// --- icosphere ----------------------------------------------------------------------

std::vector<Vector3> IcosphereDirections(std::uint32_t level) {
    const double t = (1.0 + std::sqrt(5.0)) / 2.0;
    std::vector<std::array<double, 3>> v = {
        { -1, t, 0 }, { 1, t, 0 }, { -1, -t, 0 }, { 1, -t, 0 },
        { 0, -1, t }, { 0, 1, t }, { 0, -1, -t }, { 0, 1, -t },
        { t, 0, -1 }, { t, 0, 1 }, { -t, 0, -1 }, { -t, 0, 1 },
    };
    for (auto& p : v) {
        const double l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        for (double& c : p) c /= l;
    }
    std::vector<std::array<std::uint32_t, 3>> f = {
        { 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 },
        { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
        { 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 },
        { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 },
    };
    for (std::uint32_t l = 0; l < level; ++l) {
        std::map<std::pair<std::uint32_t, std::uint32_t>, std::uint32_t> mid;
        const auto midpoint = [&](std::uint32_t a, std::uint32_t b) {
            const auto key = std::minmax(a, b);
            const auto it = mid.find(key);
            if (it != mid.end()) return it->second;
            std::array<double, 3> m{ v[a][0] + v[b][0], v[a][1] + v[b][1], v[a][2] + v[b][2] };
            const double len = std::sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]);
            for (double& c : m) c /= len;
            v.push_back(m);
            const auto idx = static_cast<std::uint32_t>(v.size() - 1);
            mid.emplace(key, idx);
            return idx;
        };
        std::vector<std::array<std::uint32_t, 3>> next;
        next.reserve(f.size() * 4);
        for (const auto& tri : f) {
            const std::uint32_t a = midpoint(tri[0], tri[1]);
            const std::uint32_t b = midpoint(tri[1], tri[2]);
            const std::uint32_t c = midpoint(tri[2], tri[0]);
            next.push_back({ tri[0], a, c });
            next.push_back({ tri[1], b, a });
            next.push_back({ tri[2], c, b });
            next.push_back({ a, b, c });
        }
        f = std::move(next);
    }
    std::vector<Vector3> out;
    out.reserve(v.size());
    for (const auto& p : v) {
        out.push_back({ static_cast<float>(p[0]), static_cast<float>(p[1]), static_cast<float>(p[2]) });
    }
    return out;
}

// --- bake ---------------------------------------------------------------------------

EnvelopeSet BakeEnvelopes(const FlatBVH& unitBvh, std::uint32_t unitCount, const UnitFieldFn& field,
                          const EnvelopeBakeConfig& cfg, std::vector<EnvelopeBandReport>* reports) {
    ValidateUnitBvh(unitBvh, unitCount);
    if (cfg.bandRho.empty()) throw std::invalid_argument("BakeEnvelopes: no distance band");
    if (!field) throw std::invalid_argument("BakeEnvelopes: empty field callback");

    const std::vector<std::uint32_t> post = PostOrder(unitBvh);
    if (post.size() != unitBvh.nodes.size()) throw std::invalid_argument("BakeEnvelopes: unreachable nodes");

    const std::vector<Vector3> bakeDirs = IcosphereDirections(cfg.bakeLevel);
    const std::vector<Vector3> heldDirs = IcosphereDirections(cfg.heldOutLevel);
    const std::size_t nd = bakeDirs.size();

    // Bases (float, the exact runtime evaluation) and the LS projector
    // P = (Y^T Y)^-1 Y^T in double, 16 x nd, shared by every slot.
    std::vector<ShBasis16> bakeBasis(nd);
    for (std::size_t i = 0; i < nd; ++i) ShBasis(bakeDirs[i], bakeBasis[i]);
    std::array<double, 256> M{};
    for (std::size_t i = 0; i < nd; ++i) {
        for (std::size_t a = 0; a < kEnvelopeShCount; ++a) {
            for (std::size_t b = 0; b < kEnvelopeShCount; ++b) {
                M[a * kEnvelopeShCount + b] += static_cast<double>(bakeBasis[i][a]) * bakeBasis[i][b];
            }
        }
    }
    std::vector<double> P(kEnvelopeShCount * nd);
    for (std::size_t a = 0; a < kEnvelopeShCount; ++a) {
        for (std::size_t i = 0; i < nd; ++i) P[a * nd + i] = bakeBasis[i][a];
    }
    if (!CholeskySolve16(M, P, nd)) throw std::runtime_error("BakeEnvelopes: SH normal matrix not SPD");

    EnvelopeSet set;
    set.unitCount = unitCount;
    set.nodeCount = static_cast<std::uint32_t>(unitBvh.nodes.size());
    set.bandRho = cfg.bandRho;
    set.provenance.bakeLevel = cfg.bakeLevel;
    set.provenance.heldOutLevel = cfg.heldOutLevel;
    const std::size_t slots = set.SlotCount();
    set.envelopes.resize(cfg.bandRho.size() * slots);
    if (reports) reports->clear();

    std::vector<float> unitValues(unitCount);
    std::vector<float> g(slots);
    std::vector<double> coeff(slots * kEnvelopeShCount);
    std::vector<double> sq(slots);
    std::vector<double> margin(slots);

    for (std::size_t band = 0; band < cfg.bandRho.size(); ++band) {
        const float rho = cfg.bandRho[band];
        EnvelopeBandReport rep;
        rep.rho = rho;
        NodeEnvelope* env = set.envelopes.data() + band * slots;

        // Pass 1: least-squares coefficients, streamed.
        std::fill(coeff.begin(), coeff.end(), 0.0);
        for (std::size_t i = 0; i < nd; ++i) {
            field(bakeDirs[i], rho, unitValues);
            SlotMaxima(unitBvh, unitCount, post, unitValues, g);
            for (std::size_t s = 0; s < slots; ++s) {
                const double gs = g[s];
                double* c = coeff.data() + s * kEnvelopeShCount;
                for (std::size_t a = 0; a < kEnvelopeShCount; ++a) c[a] += P[a * nd + i] * gs;
            }
        }
        for (std::size_t s = 0; s < slots; ++s) {
            for (std::size_t a = 0; a < kEnvelopeShCount; ++a) {
                env[s].sh[a] = static_cast<float>(coeff[s * kEnvelopeShCount + a]);
            }
            env[s].eps = 0.0f;
        }

        // Pass 2: margin with the runtime float evaluation (eps = 0 at this point).
        std::fill(margin.begin(), margin.end(), 0.0);
        std::fill(sq.begin(), sq.end(), 0.0);
        for (std::size_t i = 0; i < nd; ++i) {
            field(bakeDirs[i], rho, unitValues);
            SlotMaxima(unitBvh, unitCount, post, unitValues, g);
            for (std::size_t s = 0; s < slots; ++s) {
                const double r = static_cast<double>(g[s]) - static_cast<double>(EnvelopeUpper(env[s], bakeBasis[i]));
                margin[s] = std::max(margin[s], r);
                sq[s] += r * r;
            }
        }
        for (std::size_t s = 0; s < slots; ++s) {
            // Round up so the float sum ghat + eps is never below g (g is a float,
            // and round-to-nearest of a real >= g stays >= g).
            float e = static_cast<float>(margin[s]);
            if (static_cast<double>(e) < margin[s]) e = std::nextafter(e, std::numeric_limits<float>::infinity());
            env[s].eps = e;
            rep.meanEps += e;
            rep.maxEps = std::max(rep.maxEps, static_cast<double>(e));
            rep.meanFitRms += std::sqrt(sq[s] / static_cast<double>(nd));
        }
        rep.meanEps /= static_cast<double>(slots);
        rep.meanFitRms /= static_cast<double>(slots);

        // Pass 3: exactness on bake directions (must be 0) and held-out violations.
        for (std::size_t i = 0; i < nd; ++i) {
            field(bakeDirs[i], rho, unitValues);
            SlotMaxima(unitBvh, unitCount, post, unitValues, g);
            for (std::size_t s = 0; s < slots; ++s) {
                ++rep.bakePairs;
                if (EnvelopeUpper(env[s], bakeBasis[i]) < g[s]) ++rep.bakeViolations;
            }
        }
        ShBasis16 basis{};
        for (const Vector3& dir : heldDirs) {
            field(dir, rho, unitValues);
            SlotMaxima(unitBvh, unitCount, post, unitValues, g);
            ShBasis(dir, basis);
            for (std::size_t s = 0; s < slots; ++s) {
                ++rep.heldOutPairs;
                const float up = EnvelopeUpper(env[s], basis);
                if (up < g[s]) {
                    ++rep.heldOutViolations;
                    rep.heldOutMaxViolation = std::max(rep.heldOutMaxViolation, g[s] - up);
                }
            }
        }
        if (reports) reports->push_back(rep);
    }
    return set;
}

// --- file format -------------------------------------------------------------------

std::uint32_t EnvelopeCrc32(std::span<const std::uint8_t> data) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t b : data) {
        crc ^= b;
        for (int k = 0; k < 8; ++k) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return crc ^ 0xFFFFFFFFu;
}

const char* EnvelopeFileErrorName(EnvelopeFileError e) noexcept {
    switch (e) {
    case EnvelopeFileError::None: return "None";
    case EnvelopeFileError::IoError: return "IoError";
    case EnvelopeFileError::BadMagic: return "BadMagic";
    case EnvelopeFileError::UnsupportedVersion: return "UnsupportedVersion";
    case EnvelopeFileError::Truncated: return "Truncated";
    case EnvelopeFileError::CrcMismatch: return "CrcMismatch";
    case EnvelopeFileError::FieldCrcMismatch: return "FieldCrcMismatch";
    case EnvelopeFileError::SizeMismatch: return "SizeMismatch";
    }
    return "Unknown";
}

std::vector<std::uint8_t> SerializeEnvelopeSet(const EnvelopeSet& set) {
    std::vector<std::uint8_t> out;
    out.insert(out.end(), kMagic, kMagic + 8);
    PutU32(out, kFileVersion);
    const std::string prov = ProvenanceText(set);
    PutU32(out, static_cast<std::uint32_t>(prov.size()));
    out.insert(out.end(), prov.begin(), prov.end());
    PutU32(out, set.unitCount);
    PutU32(out, set.nodeCount);
    PutU32(out, static_cast<std::uint32_t>(set.bandRho.size()));
    for (const float r : set.bandRho) PutF32(out, r);
    for (const NodeEnvelope& e : set.envelopes) {
        for (const float c : e.sh) PutF32(out, c);
        PutF32(out, e.eps);
    }
    PutU32(out, set.provenance.fieldOnnxCrc32);
    PutU32(out, EnvelopeCrc32(out));
    return out;
}

EnvelopeFileError DeserializeEnvelopeSet(std::span<const std::uint8_t> bytes, std::uint32_t expectedFieldCrc32,
                                         EnvelopeSet& out) {
    if (bytes.size() < 8 + 4 + 4) return EnvelopeFileError::Truncated;
    if (std::memcmp(bytes.data(), kMagic, 8) != 0) return EnvelopeFileError::BadMagic;
    Reader trailer{ bytes, bytes.size() - 4 };
    if (EnvelopeCrc32(bytes.first(bytes.size() - 4)) != trailer.U32()) return EnvelopeFileError::CrcMismatch;

    Reader r{ bytes.first(bytes.size() - 4), 8 };
    if (r.U32() != kFileVersion) return EnvelopeFileError::UnsupportedVersion;
    const std::uint32_t provLen = r.U32();
    if (!r.ok || r.pos + provLen > r.bytes.size()) return EnvelopeFileError::Truncated;
    EnvelopeSet set;
    ParseProvenance(std::string(reinterpret_cast<const char*>(r.bytes.data() + r.pos), provLen), set.provenance);
    r.pos += provLen;
    set.unitCount = r.U32();
    set.nodeCount = r.U32();
    const std::uint32_t bands = r.U32();
    if (!r.ok) return EnvelopeFileError::Truncated;
    const std::uint64_t floats = static_cast<std::uint64_t>(bands) * (1ull + 17ull * set.SlotCount());
    if (r.pos + floats * 4ull + 4ull != r.bytes.size()) return EnvelopeFileError::Truncated;
    set.bandRho.resize(bands);
    for (float& v : set.bandRho) v = r.F32();
    set.envelopes.resize(static_cast<std::size_t>(bands) * set.SlotCount());
    for (NodeEnvelope& e : set.envelopes) {
        for (float& c : e.sh) c = r.F32();
        e.eps = r.F32();
    }
    const std::uint32_t fieldCrc = r.U32();
    if (!r.ok) return EnvelopeFileError::Truncated;
    if (fieldCrc != set.provenance.fieldOnnxCrc32 || fieldCrc != expectedFieldCrc32) {
        return EnvelopeFileError::FieldCrcMismatch;
    }
    out = std::move(set);
    return EnvelopeFileError::None;
}

EnvelopeFileError WriteEnvelopeFile(const std::filesystem::path& path, const EnvelopeSet& set) {
    const std::vector<std::uint8_t> bytes = SerializeEnvelopeSet(set);
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) return EnvelopeFileError::IoError;
    f.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    return f ? EnvelopeFileError::None : EnvelopeFileError::IoError;
}

EnvelopeFileError ReadEnvelopeFile(const std::filesystem::path& path, std::uint32_t expectedFieldCrc32,
                                   EnvelopeSet& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return EnvelopeFileError::IoError;
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    return DeserializeEnvelopeSet(bytes, expectedFieldCrc32, out);
}

// --- runtime query -------------------------------------------------------------------

DirectionalVisibilityEnvelope::DirectionalVisibilityEnvelope(const FlatBVH& unitBvh,
                                                             std::span<const BoundingBox> unitBoxes,
                                                             EnvelopeSet set, EnvelopeFrame frame)
    : bvh_(&unitBvh), unitBoxes_(unitBoxes), set_(std::move(set)), frame_(frame) {
    ValidateUnitBvh(unitBvh, set_.unitCount);
    if (unitBoxes.size() != set_.unitCount || set_.nodeCount != unitBvh.nodes.size() || set_.bandRho.empty() ||
        set_.envelopes.size() != set_.bandRho.size() * set_.SlotCount()) {
        throw std::invalid_argument("DirectionalVisibilityEnvelope: envelope set does not match the BVH");
    }
    subtreeUnits_.assign(unitBvh.nodes.size(), 0u);
    for (const std::uint32_t idx : PostOrder(unitBvh)) {
        const BvhNode& n = unitBvh.nodes[idx];
        subtreeUnits_[idx] = (n.count != 0) ? n.count
                                            : subtreeUnits_[n.leftOrFirst] + subtreeUnits_[n.leftOrFirst + 1u];
    }
}

std::uint32_t DirectionalVisibilityEnvelope::BandFor(Vector3 eye) const noexcept {
    const float dist = Length(Sub(eye, frame_.center));
    const float rho = std::log(std::max(dist, 1e-30f) / frame_.radius);
    std::uint32_t best = 0;
    for (std::uint32_t b = 1; b < set_.bandRho.size(); ++b) {
        if (std::abs(set_.bandRho[b] - rho) < std::abs(set_.bandRho[best] - rho)) best = b;
    }
    return best;
}

Vector3 DirectionalVisibilityEnvelope::DirectionFor(Vector3 eye) const noexcept {
    return Normalized(Sub(eye, frame_.center));
}

float DirectionalVisibilityEnvelope::UnitUpper(std::uint32_t unit, std::uint32_t band,
                                               const ShBasis16& basis) const noexcept {
    return EnvelopeUpper(set_.Unit(band, unit), basis);
}

float DirectionalVisibilityEnvelope::NodeUpper(std::uint32_t node, std::uint32_t band,
                                               const ShBasis16& basis) const noexcept {
    return EnvelopeUpper(set_.Node(band, node), basis);
}

void DirectionalVisibilityEnvelope::Query(const Frustum& frustum, Vector3 eye, float tau,
                                          std::span<std::uint32_t> unitsOut, std::uint32_t& count,
                                          CullQueryStats& stats) const noexcept {
    count = 0;
    stats = {};
    const FlatBVH& bvh = *bvh_;
    ShBasis16 basis{};
    ShBasis(DirectionFor(eye), basis);
    const std::uint32_t band = BandFor(eye);

    std::array<std::uint32_t, kMaxStackDepth> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const std::uint32_t idx = stack[--sp];
        const BvhNode& node = bvh.nodes[idx];
        ++stats.nodesVisited;
        if (!frustum.Intersects(node.box)) continue;
        ++stats.nodeEvals;
        if (NodeUpper(idx, band, basis) < tau) {
            ++stats.subtreesPruned;
            if (node.count == 0) stats.unitsPrunedInternal += subtreeUnits_[idx];
            else stats.unitsPrunedLeaf += subtreeUnits_[idx];
            continue;
        }
        if (node.count == 0) {
            if (sp + 2 > stack.size()) { // depth cap: builders must respect kMaxStackDepth
                ++stats.stackOverflows;
                continue;
            }
            stack[sp++] = node.leftOrFirst + 1u;
            stack[sp++] = node.leftOrFirst;
            continue;
        }
        for (std::uint32_t p = node.leftOrFirst; p < node.leftOrFirst + node.count; ++p) {
            const std::uint32_t unit = bvh.primIndices[p];
            if (!frustum.Intersects(unitBoxes_[unit])) continue;
            ++stats.unitEvals;
            if (UnitUpper(unit, band, basis) < tau) {
                ++stats.unitsPrunedAtUnit;
                continue;
            }
            if (count < unitsOut.size()) unitsOut[count++] = unit;
            else stats.truncated = true;
        }
    }
    stats.unitsOut = count;
}

// --- normal cone ---------------------------------------------------------------------

NormalCone ComputeNormalCone(std::span<const Triangle> tris) noexcept {
    NormalCone cone;
    if (tris.empty()) return cone;
    // Bounding sphere: AABB centre, max vertex distance (conservative, simple).
    Vector3 lo{ std::numeric_limits<float>::max(), std::numeric_limits<float>::max(), std::numeric_limits<float>::max() };
    Vector3 hi{ -lo.x, -lo.y, -lo.z };
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
            hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
        }
    }
    cone.center = { 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
    float r = 0.0f;
    Vector3 sum{ 0.0f, 0.0f, 0.0f };
    std::uint32_t used = 0;
    for (const Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) r = std::max(r, Length(Sub(v, cone.center)));
        const Vector3 e1 = Sub(t.v1, t.v0), e2 = Sub(t.v2, t.v0);
        const Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
        const float len = Length(n);
        if (!(len > 0.0f)) continue; // degenerate: has no facing, never visible
        sum = { sum.x + n.x / len, sum.y + n.y / len, sum.z + n.z / len };
        ++used;
    }
    cone.radius = r * (1.0f + 1e-6f) + 1e-12f;
    if (used == 0 || !(Length(sum) > 0.0f)) return cone;
    cone.axis = Normalized(sum);
    float minDp = 1.0f;
    for (const Triangle& t : tris) {
        const Vector3 e1 = Sub(t.v1, t.v0), e2 = Sub(t.v2, t.v0);
        const Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
        const float len = Length(n);
        if (!(len > 0.0f)) continue;
        minDp = std::min(minDp, Dot(cone.axis, { n.x / len, n.y / len, n.z / len }));
    }
    if (!(minDp > 1e-3f)) return cone; // normals span a half-space: no cone
    // Shrink the cone's dot bound by a few ulps so float rounding never makes it optimistic.
    minDp = std::max(0.0f, minDp - 1e-5f);
    cone.cutoff = std::sqrt(1.0f - minDp * minDp);
    cone.valid = true;
    return cone;
}

bool NormalConeBackfacing(const NormalCone& cone, Vector3 eye) noexcept {
    if (!cone.valid) return false;
    // For every point q of the sphere and every normal n inside the cone,
    // n . (q - eye) >= 0 holds when axis.(c - eye) >= cutoff*|c - eye| + r*(1 + cutoff).
    // (The widely used "+ r" form omits the r*cutoff term and is not strictly
    // conservative; this one is, and test_directional_visibility_envelope checks it.)
    const Vector3 d = Sub(cone.center, eye);
    return Dot(cone.axis, d) >= cone.cutoff * Length(d) + cone.radius * (1.0f + cone.cutoff);
}

} // namespace nosp::spatial
