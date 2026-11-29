// Idea 223's core (see include/nosp/features/ShadowRays223.hpp). Ported from the record's own code, read only:
//   winning_ideas/223_shadow_rays_small_statues/scripts/small_core.py (the flow's rules: the size limit, the layout of the
//   surface files, the hashes), playground/216_shadow_ray_surface_timed/scripts/shadow_core.py (the shadow ray rule: facing,
//   the origin's offset, a hidden cell declared in shadow), cpp/shaders/score_mask.comp (the cell keep test: kept when outside
//   the shells or f >= tau) and shadow.comp (the masked walk: a hidden cell is declared in shadow with no walk).
//   The surface is idea 179's field as the app ports it: src/features/CurvedField179.cpp (the atlas file, the blend of the
//   3 nearest anchors, the closed-form coefficients, the half-float table, the shell test). That code sits in an anonymous
//   namespace there and cannot be linked, so the parts this core needs are copied here, the scalar path of the coefficients.
// The walk uses the kernel helpers of the app's traversal (spatial::detail::SlabTestInv and TriIntersect) with an any-hit stop.
// The BVH is spatial::BuildTinyFlatBVH (binned SAH), the app's own build.
#include "nosp/features/ShadowRays223.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/TinyBVHFlat.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <stdexcept>
#include <type_traits>
#include <utility>

namespace nosp::features {

namespace {

constexpr std::size_t kAtlasHeaderBytes = 96;   // X179FLD1 version 1: magic and the header fields before the arrays
constexpr float kShellMargin = 0.05f;           // log-distance margin of the trained shells (179's field_core.inside_shells)
constexpr float kFrameTolerance = 1.0e-5f;      // the atlas frame (centre, radius) must match the mesh to this, scaled
constexpr int kBlendAnchors = 3;                // the blend of the 3 nearest anchors (179's field_core.blend_weights)
constexpr double kBlendEps = 1.0e-12;
constexpr float kSegment = 1.0f;                // a shadow ray is the segment from its origin to the light: t in [0, 1]
constexpr std::uint32_t kClusterTriangles = 64; // cells: clusters of 64 triangles (the cell ids of ClusterOfTriangle)

Vector3 Sub(Vector3 a, Vector3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
Vector3 MulAdd(Vector3 p, Vector3 n, float s) { return { p.x + n.x * s, p.y + n.y * s, p.z + n.z * s }; }
float Dot(Vector3 a, Vector3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
float Len(Vector3 a) { return std::sqrt(Dot(a, a)); }

/// The whole file as bytes (throws when it cannot be opened).
std::vector<char> ReadAllBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

/// crc32 with zlib's polynomial (the files' trailers and the units' centroid hash, as idea 179 writes them).
std::uint32_t CrcZlib(const void* data, std::size_t size) {
    static const auto table = [] {
        std::array<std::uint32_t, 256> t{};
        for (std::uint32_t i = 0; i < 256; ++i) {
            std::uint32_t c = i;
            for (int k = 0; k < 8; ++k) c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
            t[i] = c;
        }
        return t;
    }();
    std::uint32_t c = 0xFFFFFFFFu;
    const auto* p = static_cast<const unsigned char*>(data);
    for (std::size_t i = 0; i < size; ++i) c = table[(c ^ p[i]) & 0xFFu] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

/// IEEE binary16 from a float, round to nearest even (the table's rounding, as the record's FloatToHalf).
std::uint16_t FloatToHalf(float f) {
    std::uint32_t x;
    std::memcpy(&x, &f, 4);
    const std::uint32_t sign = (x >> 16) & 0x8000u;
    const std::int32_t exp = static_cast<std::int32_t>((x >> 23) & 0xFFu) - 127 + 15;
    std::uint32_t man = x & 0x7FFFFFu;
    if (exp >= 31) return static_cast<std::uint16_t>(sign | 0x7C00u);
    if (exp <= 0) {
        if (exp < -10) return static_cast<std::uint16_t>(sign);
        man |= 0x800000u;
        const int shift = 14 - exp;
        std::uint32_t half = man >> shift;
        const std::uint32_t rem = man & ((1u << shift) - 1u), mid = 1u << (shift - 1);
        if (rem > mid || (rem == mid && (half & 1u))) ++half;
        return static_cast<std::uint16_t>(sign | half);
    }
    std::uint32_t half = (static_cast<std::uint32_t>(exp) << 10) | (man >> 13);
    const std::uint32_t rem = man & 0x1FFFu;
    if (rem > 0x1000u || (rem == 0x1000u && (half & 1u))) ++half;
    return static_cast<std::uint16_t>(sign | half);
}

/// A float from IEEE binary16 (exact: every half is a float). Covers zero, subnormals, normals, infinities and NaN.
float HalfToFloat(std::uint16_t h) {
    const std::uint32_t sign = (static_cast<std::uint32_t>(h) & 0x8000u) << 16;
    const std::uint32_t expo = (h >> 10) & 0x1Fu;
    std::uint32_t man = h & 0x3FFu;
    std::uint32_t bits = 0;
    if (expo == 0) {
        if (man == 0) {
            bits = sign;
        } else {
            int e = -1; // shift the leading bit up to bit 10
            do {
                ++e;
                man <<= 1;
            } while ((man & 0x400u) == 0);
            man &= 0x3FFu;
            bits = sign | (static_cast<std::uint32_t>(127 - 15 - e) << 23) | (man << 13);
        }
    } else if (expo == 31) {
        bits = sign | 0x7F800000u | (man << 13);
    } else {
        bits = sign | ((expo + 112u) << 23) | (man << 13);
    }
    float f;
    std::memcpy(&f, &bits, 4);
    return f;
}

/// The camera's direction from the rig centre (omega) and its log distance in units of the radius (rho).
struct Terms {
    double omega[3] = { 0.0, 0.0, 1.0 };
    double rho = 0.0;
};

Terms TermsOf(Vector3 centre, float radius, Vector3 eye) {
    Terms t;
    const double dx = double(eye.x) - centre.x, dy = double(eye.y) - centre.y, dz = double(eye.z) - centre.z;
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(len > 1e-12)) return t;  // a point at the centre: omega = +Z, rho = 0 (as 179)
    t.omega[0] = dx / len;
    t.omega[1] = dy / len;
    t.omega[2] = dz / len;
    t.rho = std::log(len / double(radius));
    return t;
}

/// idea 179's atlas (kind 0) as the port reads it: the feature count, the threshold, the shells, the frame, the weights.
struct Atlas {
    std::uint32_t D = 0, K = 0, U = 0;
    float tau = 0.0f, rhoWeight = 0.0f, rhoMin = 0.0f, rhoMax = 0.0f, radius = 1.0f;
    Vector3 centre{};
    std::uint64_t unitsCrc = 0;
    std::vector<float> G, H, S, Phi;     // G, H: D x 3; S, Phi: D
    std::vector<float> anchors;          // K x 3: the anchor eye positions
    std::vector<float> weights;          // K x (D + 2): [a, b0, w_1..w_D] per anchor
    std::vector<float> ax, ay, az, arho; // per anchor, derived: direction and log distance
};

/// Reads one value at \p pos and moves past it; throws when the file is short.
template <typename T>
T Take(const std::vector<char>& raw, std::size_t& pos, const std::string& name) {
    if (pos + sizeof(T) > raw.size()) throw std::runtime_error(name + ": truncated");
    T v{};
    std::memcpy(&v, raw.data() + pos, sizeof(T));
    pos += sizeof(T);
    return v;
}

/// Reads \p n values of T at \p pos into \p out; throws when the file is short.
template <typename T>
void TakeArray(const std::vector<char>& raw, std::size_t& pos, const std::string& name, std::vector<T>& out, std::size_t n) {
    if (n > (raw.size() - pos) / sizeof(T)) throw std::runtime_error(name + ": truncated");
    out.resize(n);
    if (n != 0) std::memcpy(out.data(), raw.data() + pos, n * sizeof(T));
    pos += n * sizeof(T);
}

/// Parses idea 179's atlas file: the 96-byte header (version 1, kind 0), D x 3 G, D x 3 H, D S, D Phi, K x 3 anchors,
/// K x (D + 2) weights, then a crc32 of everything before it. Throws std::runtime_error with the reason.
Atlas ParseAtlas(const std::vector<char>& raw, const std::string& name) {
    if (raw.size() < kAtlasHeaderBytes + 4 || std::memcmp(raw.data(), "X179FLD1", 8) != 0) {
        throw std::runtime_error(name + ": not an idea 179 model file");
    }
    std::uint32_t stored = 0;
    std::memcpy(&stored, raw.data() + raw.size() - 4, 4);
    if (CrcZlib(raw.data(), raw.size() - 4) != stored) throw std::runtime_error(name + ": CRC mismatch");
    std::size_t pos = 8;
    const auto version = Take<std::uint32_t>(raw, pos, name);
    const auto kind = Take<std::uint32_t>(raw, pos, name);
    Atlas a;
    a.D = Take<std::uint32_t>(raw, pos, name);
    a.K = Take<std::uint32_t>(raw, pos, name);
    a.U = Take<std::uint32_t>(raw, pos, name);
    (void)Take<std::uint32_t>(raw, pos, name); // layers (an atlas has none)
    a.tau = Take<float>(raw, pos, name);
    (void)Take<float>(raw, pos, name);         // sigma x
    (void)Take<float>(raw, pos, name);         // sigma omega
    (void)Take<float>(raw, pos, name);         // sigma rho
    a.rhoWeight = Take<float>(raw, pos, name);
    a.rhoMin = Take<float>(raw, pos, name);
    a.rhoMax = Take<float>(raw, pos, name);
    (void)Take<float>(raw, pos, name);         // a field the port does not read
    a.centre.x = Take<float>(raw, pos, name);
    a.centre.y = Take<float>(raw, pos, name);
    a.centre.z = Take<float>(raw, pos, name);
    a.radius = Take<float>(raw, pos, name);
    (void)Take<std::uint64_t>(raw, pos, name); // the random-feature seed
    a.unitsCrc = Take<std::uint64_t>(raw, pos, name);
    if (version != 1) throw std::runtime_error(name + ": model version " + std::to_string(version) + " is not 1");
    if (kind != 0) throw std::runtime_error(name + ": kind " + std::to_string(kind) + " is not the atlas (kind 0)");
    if (a.D == 0 || a.D > kShadowMaxDimension223 || a.D % 4 != 0) {
        throw std::runtime_error(name + ": D must be a multiple of 4 and at most 256 (the GPU pass takes that)");
    }
    if (a.K == 0 || !(a.radius > 0.0f)) throw std::runtime_error(name + ": bad anchor count or radius");
    TakeArray(raw, pos, name, a.G, std::size_t{ 3 } * a.D);
    TakeArray(raw, pos, name, a.H, std::size_t{ 3 } * a.D);
    TakeArray(raw, pos, name, a.S, a.D);
    TakeArray(raw, pos, name, a.Phi, a.D);
    TakeArray(raw, pos, name, a.anchors, std::size_t{ 3 } * a.K);
    TakeArray(raw, pos, name, a.weights, std::size_t{ a.K } * (std::size_t{ a.D } + 2));
    if (pos != raw.size() - 4) throw std::runtime_error(name + ": size does not match its header");
    a.ax.resize(a.K);
    a.ay.resize(a.K);
    a.az.resize(a.K);
    a.arho.resize(a.K);
    for (std::uint32_t k = 0; k < a.K; ++k) {
        const Terms t = TermsOf(a.centre, a.radius, Vector3{ a.anchors[3 * k], a.anchors[3 * k + 1], a.anchors[3 * k + 2] });
        a.ax[k] = static_cast<float>(t.omega[0]);
        a.ay[k] = static_cast<float>(t.omega[1]);
        a.az[k] = static_cast<float>(t.omega[2]);
        a.arho[k] = static_cast<float>(t.rho);
    }
    return a;
}

/// The nearest anchors of a camera (at most 3) and their normalised shares (179's blend_weights): squared distance over the
/// direction and the rho term, ties to the lower index, share 1 / (distance + 1e-12). Returns how many anchors were found.
int NearestAnchors(const Atlas& a, const Terms& t, std::uint32_t idx[kBlendAnchors], double lam[kBlendAnchors]) {
    const float ox = static_cast<float>(t.omega[0]), oy = static_cast<float>(t.omega[1]), oz = static_cast<float>(t.omega[2]);
    const float rho = static_cast<float>(t.rho);
    float best[kBlendAnchors] = { 3.0e38f, 3.0e38f, 3.0e38f };
    std::uint32_t at[kBlendAnchors] = { 0, 0, 0 };
    for (std::size_t k = 0; k < a.K; ++k) {
        const float dx = a.ax[k] - ox, dy = a.ay[k] - oy, dz = a.az[k] - oz, dr = a.rhoWeight * (a.arho[k] - rho);
        const float v = dx * dx + dy * dy + dz * dz + dr * dr;
        if (v >= best[2]) continue; // strict: an equal distance keeps the lower index
        int slot = 2;
        while (slot > 0 && v < best[slot - 1]) {
            best[slot] = best[slot - 1];
            at[slot] = at[slot - 1];
            --slot;
        }
        best[slot] = v;
        at[slot] = static_cast<std::uint32_t>(k);
    }
    const int n = static_cast<int>(std::min<std::size_t>(kBlendAnchors, a.K));
    double sum = 0.0;
    for (int i = 0; i < n; ++i) {
        idx[i] = at[i];
        lam[i] = 1.0 / (double(best[i]) + kBlendEps);
        sum += lam[i];
    }
    for (int i = 0; i < n; ++i) lam[i] /= sum;
    return n;
}

/// theta of a camera (179's closed form, scalar path): the blend of the nearest anchors' weight rows, then per feature
/// alpha = w cos(u) and beta = -w sin(u) with u = H . omega + S rho + Phi.
void ThetaOf(const Atlas& a, const Terms& t, float* theta) {
    std::uint32_t idx[kBlendAnchors];
    double lam[kBlendAnchors];
    const int got = NearestAnchors(a, t, idx, lam);
    const std::size_t n = std::size_t{ a.D } + 2;
    const auto blend = [&](std::size_t i) {
        float v = static_cast<float>(lam[0]) * a.weights[std::size_t{ idx[0] } * n + i];
        for (int j = 1; j < got; ++j) v += static_cast<float>(lam[j]) * a.weights[std::size_t{ idx[j] } * n + i];
        return v;
    };
    theta[0] = static_cast<float>(double(blend(0)) * t.omega[0]);
    theta[1] = static_cast<float>(double(blend(0)) * t.omega[1]);
    theta[2] = static_cast<float>(double(blend(0)) * t.omega[2]);
    theta[3] = blend(1);
    for (std::size_t k = 0; k < a.D; ++k) {
        const double u = double(a.H[3 * k]) * t.omega[0] + double(a.H[3 * k + 1]) * t.omega[1] +
                         double(a.H[3 * k + 2]) * t.omega[2] + double(a.S[k]) * t.rho + double(a.Phi[k]);
        const double wk = blend(2 + k);
        theta[4 + 2 * k] = static_cast<float>(wk * std::cos(u));
        theta[5 + 2 * k] = static_cast<float>(-wk * std::sin(u));
    }
}

/// The cell table the scorers read: per cell its normalised centroid, and per cell and feature the decoded half-float cos and
/// sin of the surface (the same values the GPU table decodes to), plus the threshold.
struct CellTable {
    std::uint32_t cells = 0;
    std::uint32_t dim = 0;
    float tau = 0.0f;
    std::vector<float> xn;   // cells x 3
    std::vector<float> cosF; // cells x dim
    std::vector<float> sinF; // cells x dim
};

/// The CPU cell scorer: f = (a omega) . x + b0 + sum_k (cos_k alpha_k + sin_k beta_k), kept when f >= tau. A light outside the
/// shells keeps every cell. The same sums as the GPU pass, in float; the order of the adds may differ.
class CpuCellScorer final : public CellScorer223 {
public:
    explicit CpuCellScorer(const CellTable* table) : t_(table) {}
    /// Scores the lights into keep (light-major), from their theta.
    void Score(std::span<const ShadowTheta223> lights, std::uint8_t* keep) override {
        const std::size_t D = t_->dim, U = t_->cells;
        for (std::size_t l = 0; l < lights.size(); ++l) {
            std::uint8_t* out = keep + l * U;
            if (!lights[l].inside) {
                std::fill_n(out, U, std::uint8_t{ 1 });
                continue;
            }
            const float* th = lights[l].theta.data();
            for (std::size_t j = 0; j < U; ++j) {
                const float* x = &t_->xn[3 * j];
                float acc = x[0] * th[0] + x[1] * th[1] + x[2] * th[2] + th[3];
                const float* c = &t_->cosF[j * D];
                const float* s = &t_->sinF[j * D];
                for (std::size_t k = 0; k < D; ++k) acc += c[k] * th[4 + 2 * k] + s[k] * th[5 + 2 * k];
                out[j] = acc >= t_->tau ? std::uint8_t{ 1 } : std::uint8_t{ 0 };
            }
        }
    }

private:
    const CellTable* t_;
};

/// Checks that the BVH is well formed for the walk: nodes and leaf ranges in range, triangle indices in range, and a depth the
/// walk's stack holds. Throws std::runtime_error with the reason when it is not.
void ValidateBvh(const spatial::FlatBVH& bvh, std::size_t triangles, const std::string& name) {
    if (bvh.nodes.empty()) throw std::runtime_error(name + ": the BVH has no nodes");
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack{ { 0u, 1u } }; // (node, depth of the node; root is 1)
    std::uint32_t deepest = 0;
    std::size_t visited = 0;
    while (!stack.empty()) {
        const auto [k, depth] = stack.back();
        stack.pop_back();
        if (++visited > bvh.nodes.size()) throw std::runtime_error(name + ": the BVH is not a tree");
        if (k >= bvh.nodes.size()) throw std::runtime_error(name + ": a BVH child is out of range");
        deepest = std::max(deepest, depth);
        const spatial::BvhNode& node = bvh.nodes[k];
        if (node.count > 0) {
            if (std::size_t{ node.leftOrFirst } + node.count > bvh.primIndices.size()) {
                throw std::runtime_error(name + ": a BVH leaf is out of range");
            }
            for (std::size_t i = 0; i < node.count; ++i) {
                if (bvh.primIndices[node.leftOrFirst + i] >= triangles) throw std::runtime_error(name + ": a BVH triangle is out of range");
            }
        } else {
            if (std::size_t{ node.leftOrFirst } + 1 >= bvh.nodes.size()) throw std::runtime_error(name + ": a BVH child is out of range");
            stack.emplace_back(node.leftOrFirst, depth + 1);
            stack.emplace_back(node.leftOrFirst + 1, depth + 1);
        }
    }
    if (deepest + 1 > spatial::kMaxStackDepth) throw std::runtime_error(name + ": the BVH is deeper than the walk's stack");
}

/// Any-hit walk of the segment origin -> light (t in [0, 1]): true at the first triangle it meets. The app's closest-hit kernel
/// has no any-hit form, so this is its traversal with the stop at the first hit; the same slab and triangle tests.
bool SegmentHit(const spatial::FlatBVH& bvh, std::span<const spatial::Triangle> tris, Vector3 origin, Vector3 light) {
    const Ray ray{ origin, Sub(light, origin) };
    const Vector3 inv{ 1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z };
    std::array<std::uint32_t, spatial::kMaxStackDepth> stack{};
    std::uint32_t sp = 0;
    stack[sp++] = 0;
    while (sp > 0) {
        const spatial::BvhNode& node = bvh.nodes[stack[--sp]];
        if (spatial::detail::SlabTestInv(node.box, ray, inv, kSegment) < 0.0f) continue;
        if (node.count > 0) {
            for (std::uint16_t k = 0; k < node.count; ++k) {
                const std::uint32_t prim = bvh.primIndices[node.leftOrFirst + k];
                const float t = spatial::detail::TriIntersect(tris[prim], ray);
                if (t >= 0.0f && t <= kSegment) return true;
            }
        } else {
            stack[sp++] = node.leftOrFirst + 1;
            stack[sp++] = node.leftOrFirst;
        }
    }
    return false;
}

} // namespace

struct ShadowRays223::Impl {
    std::string name;
    std::uint64_t triangles = 0;
    std::vector<spatial::Triangle> tris;
    spatial::FlatBVH bvh;
    std::vector<std::uint32_t> cellOf; // per triangle: its cell
    Atlas atlas;
    CellTable table;
    CpuCellScorer cpu{ &table };
    std::vector<std::uint32_t> halfTab; // cells x D words
    Vector3 centre{};
    float radius = 1.0f;
    float halfDiag = 1.0f;
    float shadowEps = 0.0f;
    std::size_t maxPoints = 0;
    std::vector<ShadowTheta223> thetas;  // one per light of a frame
    std::vector<std::uint8_t> keep;      // lights x cells
    std::vector<std::uint8_t> facing;    // lights x points
    std::vector<std::uint8_t> plainAns;  // lights x points: arm (a) answers (1 = in shadow)
    std::vector<std::uint8_t> surfAns;   // lights x points: arm (b) answers
    std::size_t lastCount = 0;           // lights x points of the last frame
};

ShadowRays223::ShadowRays223() = default;

ShadowRays223::~ShadowRays223() = default;

bool ShadowRays223::Load(const ShadowInputs223& in, std::size_t maxPoints, std::string& error) {
    Unload();
    try {
        if (maxPoints == 0) throw std::runtime_error("maxPoints must be above 0");
        impl_ = std::make_unique<Impl>();
        Impl& s = *impl_;
        s.name = in.name;
        s.maxPoints = maxPoints;

        // The mesh, its size limit, its bounds (centre, radius of 179's frame, half diagonal of 216's shadow origin).
        const render::MeshLoadResult loaded = render::LoadObjMesh(in.meshPath);
        if (!loaded.ok || loaded.mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + in.meshPath);
        if (loaded.mesh.triangles.size() > kShadowTriangleLimit223) {
            throw std::runtime_error(in.name + " has " + std::to_string(loaded.mesh.triangles.size()) +
                                     " triangles, above the claim's limit of " + std::to_string(kShadowTriangleLimit223));
        }
        s.tris = loaded.mesh.triangles;
        s.triangles = s.tris.size();
        Vector3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
        for (const spatial::Triangle& t : s.tris) {
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
                hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
            }
        }
        s.centre = { 0.5f * (lo.x + hi.x), 0.5f * (lo.y + hi.y), 0.5f * (lo.z + hi.z) };
        s.halfDiag = 0.5f * Len(Sub(hi, lo));
        s.radius = 0.0f;
        for (const spatial::Triangle& t : s.tris) {
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) s.radius = std::max(s.radius, Len(Sub(v, s.centre)));
        }
        if (!(s.radius > 0.0f)) throw std::runtime_error("mesh has no size: " + in.meshPath);
        s.shadowEps = kShadowEpsRel223 * s.halfDiag;

        // The cells: clusters of 64 triangles, in the cluster order the atlas was trained on.
        spatial::ClusterConfig cfg;
        cfg.trianglesPerCluster = kClusterTriangles;
        const spatial::TriangleClusterSet set = spatial::TriangleClusterSet::Build(std::span<const spatial::Triangle>(s.tris), cfg);
        const auto clusters = set.Clusters();
        const auto clusterOf = set.ClusterOfTriangle();
        if (clusterOf.size() != s.tris.size()) throw std::runtime_error("cell map does not cover the triangles");
        s.cellOf.assign(clusterOf.begin(), clusterOf.end());
        s.table.cells = static_cast<std::uint32_t>(clusters.size());
        if (s.table.cells == 0) throw std::runtime_error("mesh has no cells");

        // The BVH: the app's own build, validated for the walk.
        spatial::TinyFlatResult built = spatial::BuildTinyFlatBVH(std::span<const spatial::Triangle>(s.tris), spatial::TinyBuildMode::BinnedSah);
        if (!built.ok) throw std::runtime_error("BVH build failed for " + in.meshPath);
        s.bvh = std::move(built.bvh);
        ValidateBvh(s.bvh, s.tris.size(), in.name);

        // The atlas: its units, its centroid hash and its frame must be this mesh's.
        const Atlas a = ParseAtlas(ReadAllBytes(in.atlasPath), in.atlasPath);
        const std::uint32_t U = s.table.cells;
        if (a.U != U) throw std::runtime_error(in.name + ": atlas made for " + std::to_string(a.U) + " cells, the mesh has " + std::to_string(U));
        std::vector<float> rawCentroids(3 * std::size_t{ U });
        for (std::uint32_t c = 0; c < U; ++c) {
            rawCentroids[3 * c] = clusters[c].centroid.x;
            rawCentroids[3 * c + 1] = clusters[c].centroid.y;
            rawCentroids[3 * c + 2] = clusters[c].centroid.z;
        }
        if (a.unitsCrc != CrcZlib(rawCentroids.data(), rawCentroids.size() * sizeof(float))) {
            throw std::runtime_error(in.name + ": atlas made for other cells (centroid hash)");
        }
        const float tol = kFrameTolerance * std::max(1.0f, s.radius);
        if (std::fabs(a.centre.x - s.centre.x) > tol || std::fabs(a.centre.y - s.centre.y) > tol ||
            std::fabs(a.centre.z - s.centre.z) > tol || std::fabs(a.radius - s.radius) > tol) {
            throw std::runtime_error(in.name + ": atlas made for another frame (centre or radius)");
        }
        s.atlas = a;
        s.table.dim = a.D;
        s.table.tau = a.tau;

        // Per cell: the normalised centroid (the frame of the atlas), and the half-float cos and sin of each feature.
        const std::size_t D = a.D;
        s.table.xn.resize(3 * std::size_t{ U });
        s.table.cosF.resize(std::size_t{ U } * D);
        s.table.sinF.resize(std::size_t{ U } * D);
        s.halfTab.resize(std::size_t{ U } * D);
        for (std::uint32_t j = 0; j < U; ++j) {
            const float x[3] = { (rawCentroids[3 * j] - s.centre.x) / s.radius, (rawCentroids[3 * j + 1] - s.centre.y) / s.radius,
                                 (rawCentroids[3 * j + 2] - s.centre.z) / s.radius };
            for (int q = 0; q < 3; ++q) s.table.xn[3 * std::size_t{ j } + q] = x[q];
            for (std::size_t k = 0; k < D; ++k) {
                const double A = double(a.G[3 * k]) * x[0] + double(a.G[3 * k + 1]) * x[1] + double(a.G[3 * k + 2]) * x[2];
                const std::uint16_t hc = FloatToHalf(static_cast<float>(std::cos(A)));
                const std::uint16_t hs = FloatToHalf(static_cast<float>(std::sin(A)));
                s.halfTab[j * D + k] = std::uint32_t{ hc } | (std::uint32_t{ hs } << 16);
                s.table.cosF[j * D + k] = HalfToFloat(hc);
                s.table.sinF[j * D + k] = HalfToFloat(hs);
            }
        }

        // Every buffer of a frame, reserved here (RunFrame neither grows nor allocates them).
        const std::size_t lights = kShadowLightsPerFrame223;
        s.thetas.resize(lights);
        for (ShadowTheta223& th : s.thetas) th.theta.assign(4 + 2 * D, 0.0f);
        s.keep.assign(lights * U, 0);
        s.facing.assign(lights * maxPoints, 0);
        s.plainAns.assign(lights * maxPoints, 0);
        s.surfAns.assign(lights * maxPoints, 0);
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void ShadowRays223::Unload() { impl_.reset(); }

bool ShadowRays223::Loaded() const noexcept { return impl_ != nullptr; }

std::uint32_t ShadowRays223::Cells() const noexcept { return impl_ ? impl_->table.cells : 0u; }

std::uint64_t ShadowRays223::Triangles() const noexcept { return impl_ ? impl_->triangles : 0u; }

std::uint32_t ShadowRays223::Dimension() const noexcept { return impl_ ? impl_->table.dim : 0u; }

float ShadowRays223::Tau() const noexcept { return impl_ ? impl_->table.tau : 0.0f; }

float ShadowRays223::HalfDiagonal() const noexcept { return impl_ ? impl_->halfDiag : 0.0f; }

const std::vector<float>& ShadowRays223::CellPositions() const noexcept {
    static const std::vector<float> kNone;
    return impl_ ? impl_->table.xn : kNone;
}

const std::vector<std::uint32_t>& ShadowRays223::HalfTable() const noexcept {
    static const std::vector<std::uint32_t> kNone;
    return impl_ ? impl_->halfTab : kNone;
}

void ShadowRays223::Coefficients(Vector3 light, ShadowTheta223& out) {
    if (!impl_) {
        out.inside = false;
        return;
    }
    const Atlas& a = impl_->atlas;
    const Terms t = TermsOf(impl_->centre, impl_->radius, light);
    out.inside = t.rho >= double(a.rhoMin) - kShellMargin && t.rho <= double(a.rhoMax) + kShellMargin;
    if (!out.inside) return;
    const std::size_t need = 4 + 2 * std::size_t{ a.D };
    if (out.theta.size() != need) out.theta.resize(need);
    ThetaOf(a, t, out.theta.data());
}

CellScorer223* ShadowRays223::CpuScorer() noexcept { return impl_ ? &impl_->cpu : nullptr; }

bool ShadowRays223::RunFrame(std::span<const Vector3> lights, std::span<const ShadowPoint223> points, CellScorer223& scorer,
                             bool check, ShadowFrame223& out, ShadowArms223 arms) {
    if (!impl_) return false;
    const bool runPlain = arms != ShadowArms223::SurfaceOnly;
    const bool runSurface = arms != ShadowArms223::PlainOnly;
    check = check && runPlain && runSurface;
    Impl& s = *impl_;
    if (lights.empty() || lights.size() > kShadowLightsPerFrame223 || points.size() > s.maxPoints) return false;
    for (const ShadowPoint223& p : points) {
        if (p.triangle >= s.cellOf.size()) return false;
    }
    using Clock = std::chrono::steady_clock;
    const auto usSince = [](Clock::time_point t0) {
        return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
    };
    const std::size_t L = lights.size(), P = points.size(), U = s.table.cells;
    out = ShadowFrame223{};
    ShadowCounts223& c = out.counts;
    ShadowTimes223& tm = out.times;
    c.checked = check;
    c.points = P * L;
    c.cells = U * L;

    // Arm (a): the facing test and the plain any-hit walk of every facing point, for every light.
    Clock::time_point t0 = Clock::now();
    for (std::size_t l = 0; l < L; ++l) {
        for (std::size_t i = 0; i < P; ++i) {
            const ShadowPoint223& p = points[i];
            const std::size_t at = l * P + i;
            const bool face = Dot(p.normal, Sub(lights[l], p.position)) > 0.0f;
            s.facing[at] = face ? 1 : 0;
            s.plainAns[at] = 0;
            if (face) {
                ++c.facing;
                if (runPlain) s.plainAns[at] = SegmentHit(s.bvh, s.tris, MulAdd(p.position, p.normal, s.shadowEps), lights[l]) ? 1 : 0;
            }
        }
    }
    tm.plainTraceUs = runPlain ? usSince(t0) : 0.0;
    c.raysPlain = runPlain ? c.facing : 0;
    s.lastCount = L * P;
    if (!runSurface) {
        std::fill_n(s.surfAns.data(), L * P, std::uint8_t{ 0 });
        return true;
    }

    // The surface: the coefficients of each light and one keep decision per cell, for the frame's lights in one call.
    t0 = Clock::now();
    for (std::size_t l = 0; l < L; ++l) Coefficients(lights[l], s.thetas[l]);
    scorer.Score(std::span<const ShadowTheta223>(s.thetas.data(), L), s.keep.data());
    for (std::size_t l = 0; l < L; ++l) {
        if (!s.thetas[l].inside) std::fill_n(s.keep.data() + l * U, U, std::uint8_t{ 1 });
    }
    for (std::size_t i = 0; i < L * U; ++i) c.cellsKept += s.keep[i];
    tm.scoringUs = usSince(t0);

    // Arm (b): a facing point in a hidden cell is declared in shadow with no ray; the others are walked.
    t0 = Clock::now();
    for (std::size_t l = 0; l < L; ++l) {
        for (std::size_t i = 0; i < P; ++i) {
            const std::size_t at = l * P + i;
            s.surfAns[at] = 0;
            if (!s.facing[at]) continue;
            const ShadowPoint223& p = points[i];
            if (s.keep[l * U + s.cellOf[p.triangle]] == 0) {
                s.surfAns[at] = 1;
                ++c.skipped;
                continue;
            }
            s.surfAns[at] = SegmentHit(s.bvh, s.tris, MulAdd(p.position, p.normal, s.shadowEps), lights[l]) ? 1 : 0;
            ++c.raysSurface;
        }
    }
    tm.surfaceTraceUs = usSince(t0);

    // The check, outside the timed parts: a declared shadow that arm (a) calls lit, and a lit answer where arm (a) is shadow.
    if (check) {
        for (std::size_t i = 0; i < L * P; ++i) {
            if (!s.facing[i]) continue;
            if (s.surfAns[i] && !s.plainAns[i]) ++c.wrongSkips;
            if (!s.surfAns[i] && s.plainAns[i]) ++c.missed;
        }
    }
    return true;
}

std::span<const std::uint8_t> ShadowRays223::Facing() const noexcept {
    return impl_ ? std::span<const std::uint8_t>(impl_->facing.data(), impl_->lastCount) : std::span<const std::uint8_t>{};
}

std::span<const std::uint8_t> ShadowRays223::PlainAnswers() const noexcept {
    return impl_ ? std::span<const std::uint8_t>(impl_->plainAns.data(), impl_->lastCount) : std::span<const std::uint8_t>{};
}

std::span<const std::uint8_t> ShadowRays223::SurfaceAnswers() const noexcept {
    return impl_ ? std::span<const std::uint8_t>(impl_->surfAns.data(), impl_->lastCount) : std::span<const std::uint8_t>{};
}

std::size_t ShadowRays223::ExtraBytes() const noexcept {
    if (!impl_) return 0;
    const Impl& s = *impl_;
    const auto bytesOf = [](const auto& v) { return v.capacity() * sizeof(typename std::decay_t<decltype(v)>::value_type); };
    std::size_t bytes = bytesOf(s.tris) + bytesOf(s.bvh.nodes) + bytesOf(s.bvh.primIndices) + bytesOf(s.cellOf);
    bytes += bytesOf(s.atlas.G) + bytesOf(s.atlas.H) + bytesOf(s.atlas.S) + bytesOf(s.atlas.Phi) + bytesOf(s.atlas.anchors) +
             bytesOf(s.atlas.weights) + bytesOf(s.atlas.ax) + bytesOf(s.atlas.ay) + bytesOf(s.atlas.az) + bytesOf(s.atlas.arho);
    bytes += bytesOf(s.table.xn) + bytesOf(s.table.cosF) + bytesOf(s.table.sinF) + bytesOf(s.halfTab);
    for (const ShadowTheta223& th : s.thetas) bytes += th.theta.capacity() * sizeof(float);
    bytes += bytesOf(s.keep) + bytesOf(s.facing) + bytesOf(s.plainAns) + bytesOf(s.surfAns);
    return bytes;
}

} // namespace nosp::features
