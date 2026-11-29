// Idea 183 (idea 179's curved occlusion field on large meshes) as a runnable part of the scene features; see
// include/nosp/features/CurvedField179.hpp. Ported from the winner's own code (read only):
//   playground/179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp (the atlas blend, the closed-form coefficients with
//   the AVX2 double sincos of the tool's fast path, the half-float table, the mask file and its nearest row),
//   nosp_x179_curved_field.cpp (units from the 64-triangle clusters, the frame, the zone cache: FindSlot, Decide, Rescore;
//   RunScore's uniform-theta path, RunMask; the stats pass's per-view start), x149_math.hpp (the camera's axes, the
//   rotation of the path, the zone ball), and shaders/score.comp (its THETA_UNIFORM and MASK_ROW variants, unchanged
//   arithmetic; the uint uniforms are int here, as rlgl sets int and float uniforms only).
// The recorded inputs are winning_ideas/183_curved_occlusion_statues/full (read only); nothing is copied or linked.
//
// Differences from the winner, and why:
//   - The scoring pass is a compute dispatch. The winner's flow ran it as the vertex stage of a point draw (score_pass:
//     vertex); the arithmetic is the same, so the decisions are the same, but the timing of that pass is not ported.
//   - Only the atlas (model kind 0, D a multiple of 4 and at most 256: the uniform-theta path) and the widened mask are read.
//   - The whole mesh is one indirect command (one draw call, as feature 145 draws its whole mesh).
//   - The scoring pass sums the panel's counts on the GPU (two words per arm). A record of them is copied to a ring only
//     when the drawn list changes (a rescoring, a fallback frame, an arm switch), and read back three frames later, once.
#include "nosp/features/CurvedField179.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/SineField222.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

#include "raymath.h"
#include "rlgl.h"

#include <nlohmann/json.hpp>

#include <immintrin.h>
#include <intrin.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <initializer_list>
#include <iterator>
#include <map>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace nosp::features {

namespace {

constexpr float kPi = 3.14159265358979f;
constexpr std::uint32_t kCommandBytes = 20;   ///< DrawElementsIndirectCommand (5 uint)
constexpr unsigned int kCountBytes = 8;       ///< the scoring pass's counts: units and triangles (2 uint)
constexpr std::uint32_t kMaxFeatures = 256;   ///< the uniform-theta scoring pass: D a multiple of 4, at most 256
constexpr std::uint32_t kRing = 4;            ///< records of counts kept in the ring (one 2-word copy each)
constexpr std::uint64_t kLag = 3;             ///< ReadBackLagged reads the frame this many submits back (< kRing)
static_assert(kLag < kRing, "the lagged frame must still be in the ring");
constexpr int kBlendAnchors = 3;              ///< the blend of the 3 nearest anchors (field_core.blend_weights)
constexpr double kBlendEps = 1.0e-12;
constexpr float kShellMargin = 0.05f;         ///< log-distance margin of the trained shells (field_core.inside_shells)
constexpr float kZoneDeg = 2.0f;              ///< winner 160's validity ball: zone size in degrees (the tool's default)
constexpr float kShellsPerOctave = 2.0f;      ///< distance shells per doubling of the distance (the tool's default)
constexpr float kFrameTolerance = 1.0e-5f;    ///< the centre and radius of a model must match the mesh's frame to this
constexpr std::uint32_t kBufferBarrier = 0x00000200u; ///< GL_BUFFER_UPDATE_BARRIER_BIT

// The scoring pass: score.comp's arithmetic (idea 179), THETA_UNIFORM (the field) or MASK_ROW (the widened mask).
// The defines go after the #version line. theta is the uniform array th: th[0] = (a omega, b0), then four features per
// two vec4s (th[1 + 2q], th[2 + 2q]); the table holds cos and sin of each unit and feature as two halves in one uint.
constexpr const char* kScoreSource = R"GLSL(#version 430
// Idea 183 (idea 179's score.comp, the uniform-theta and mask variants). One thread per unit (64 triangles): one indirect
// command per unit, its index count when the unit is drawn and 0 when skipped.
layout(local_size_x = 64) in;

struct Unit {
    vec4 xn;      // normalised centroid x~ (xyz)
    uint first;   // first index
    uint count;   // index count
    uint pad0;
    uint pad1;
};

layout(std430, binding = 0) readonly buffer Units { Unit units[]; };
layout(std430, binding = 1) writeonly buffer Commands { uint cmds[]; };  // 5 uint per command
#ifdef MASK_ROW
layout(std430, binding = 2) readonly buffer Mask { uint maskBits[]; };
uniform int rowBase;       // first word of the chosen row (int in the port: rlgl sets int uniforms)
#else
layout(std430, binding = 2) readonly buffer Table { uvec4 tab4[]; };  // units x D / 4
uniform vec4 th[129];      // theta: 4 + 2 D floats as vec4s
uniform int featureCount;  // D (int in the port)
uniform float tau;
#endif
uniform int unitCount;     // int in the port
layout(std430, binding = 3) buffer Counts { uint counts[]; };  // [0] units drawn, [1] triangles drawn (zeroed before a pass)

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(unitCount)) return;
    Unit u = units[i];
#ifdef MASK_ROW
    bool keep = ((maskBits[uint(rowBase) + (i >> 5)] >> (i & 31u)) & 1u) != 0u;
#else
    uint quads = uint(featureCount) >> 2;
    uint base = i * quads;
    float acc = dot(u.xn.xyz, th[0].xyz) + th[0].w;
    float acc1 = 0.0;
    for (uint q = 0u; q < quads; ++q) {
        uvec4 t = tab4[base + q];
        acc += dot(vec4(unpackHalf2x16(t.x), unpackHalf2x16(t.y)), th[1u + 2u * q]);
        acc1 += dot(vec4(unpackHalf2x16(t.z), unpackHalf2x16(t.w)), th[2u + 2u * q]);
    }
    acc += acc1;
    bool keep = acc >= tau;
#endif
    if (keep && u.count != 0u) {
        atomicAdd(counts[0], 1u);
        atomicAdd(counts[1], u.count / 3u);
    }
    uint o = 5u * i;
    cmds[o] = keep ? u.count : 0u;
    cmds[o + 1u] = 1u;
    cmds[o + 2u] = u.first;
    cmds[o + 3u] = 0u;
    cmds[o + 4u] = 0u;
}
)GLSL";

// Copies the first `words` uints of the source into the destination (the lagged counts of the panel).
constexpr const char* kCopySource = R"GLSL(#version 430
layout(local_size_x = 64) in;
layout(std430, binding = 0) readonly buffer Src { uint src[]; };
layout(std430, binding = 1) writeonly buffer Dst { uint dst[]; };
uniform int words;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i < uint(words)) dst[i] = src[i];
}
)GLSL";

// The draw: flat tint with a light from the eye (the same look as the other winners' pictures).
constexpr const char* kDrawVertex = R"GLSL(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)GLSL";

constexpr const char* kDrawFragment = R"GLSL(#version 430
in vec3 vWorld;
uniform vec3 uEye;
uniform vec3 uTint;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(uTint * (0.22 + 0.78 * d), 1.0);
}
)GLSL";

// ---- vectors -----------------------------------------------------------------------------------------------------

struct V3 {
    float x = 0, y = 0, z = 0;
};
V3 operator+(V3 a, V3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
V3 operator-(V3 a, V3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
V3 operator*(V3 a, float s) { return { a.x * s, a.y * s, a.z * s }; }
float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3 Cross(V3 a, V3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
float Len(V3 a) { return std::sqrt(Dot(a, a)); }
V3 Norm(V3 a) {
    const float l = Len(a);
    return l > 0.0f ? a * (1.0f / l) : V3{ 0, 0, 1 };
}
V3 FromRaylib(Vector3 v) { return { v.x, v.y, v.z }; }

/// \p p turned by \p degrees about the unit \p axis through \p pivot (Rodrigues; the winner's RotateAbout).
V3 RotateAbout(V3 p, V3 pivot, V3 axis, float degrees) {
    const float a = degrees * kPi / 180.0f;
    const V3 v = p - pivot;
    const float c = std::cos(a), s = std::sin(a);
    return pivot + v * c + Cross(axis, v) * s + axis * (Dot(axis, v) * (1.0f - c));
}

/// Offset in degrees of frame \p k of an \p n frame pass: 0 up to \p amplitude and back to 0 (a triangle wave).
float PathOffsetDeg(int k, int n, float amplitude) {
    if (n <= 1) return 0.0f;
    const float t = static_cast<float>(k) / static_cast<float>(n);
    return amplitude * (1.0f - std::fabs(2.0f * t - 1.0f));
}

// ---- checksums and half floats -----------------------------------------------------------------------------------

/// crc32 with zlib's polynomial (the files' trailers, and the unit centroids' hash: as the tool's Crc32).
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

/// IEEE binary16, round to nearest even (the tool's FloatToHalf).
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

// ---- the camera's terms, the zone ball and the shells (x179_field.hpp, x149_math.hpp) ----------------------------

/// The direction from the rig centre to the eye (omega) and the log distance in units of R (rho).
struct ViewTerms {
    double omega[3] = { 0, 0, 1 };
    double rho = 0;
};

ViewTerms TermsOf(V3 centre, float radius, V3 eye) {
    ViewTerms t;
    const double dx = double(eye.x) - centre.x, dy = double(eye.y) - centre.y, dz = double(eye.z) - centre.z;
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(len > 1e-12)) return t;  // a camera at the centre: omega = +Z, rho = 0
    t.omega[0] = dx / len;
    t.omega[1] = dy / len;
    t.omega[2] = dz / len;
    t.rho = std::log(len / double(radius));
    return t;
}

/// The zone of winner 160 (V2's ball): the stored answer holds while the eye stays within half a zone of its direction and
/// within half a distance shell about the rig centre.
bool InsideZone(V3 eye, V3 stored, V3 rig) {
    const V3 a = eye - rig, b = stored - rig;
    const float la = std::max(Len(a), 1.0e-12f), lb = std::max(Len(b), 1.0e-12f);
    const float cosang = std::clamp(Dot(a, b) / (la * lb), -1.0f, 1.0f);
    const float ang = std::acos(cosang) * 180.0f / kPi;
    return ang <= 0.5f * kZoneDeg && std::fabs(std::log2(la / lb)) <= 0.5f / kShellsPerOctave;
}

// ---- the nearest anchors and the atlas (x179_field.hpp) ----------------------------------------------------------

/// The atlas model of idea 179 (kind 0): per view anchor, a weight row [a, b0, w_1..w_D] and the anchor's direction and
/// log distance (derived).
struct AtlasModel {
    std::uint32_t D = 0, K = 0, U = 0;
    float tau = 0.0f, rhoWeight = 0.0f, rhoMin = 0.0f, rhoMax = 0.0f;
    V3 centre{};
    float radius = 1.0f;
    std::uint64_t unitsCrc = 0;
    std::vector<float> G, H, S, Phi;   // D x 3, D x 3, D, D
    std::vector<float> anchors;        // K x 3 eye positions
    std::vector<float> weights;        // K x (D + 2)
    mutable std::vector<float> ax, ay, az, arho, dist; // derived: anchor directions, log distances, scratch of the search
};

/// The widened stored mask (idea 183, step 2): per stored view a bit per unit (the union of its k nearest views).
struct WidenedMask {
    std::uint32_t K = 0, U = 0, words = 0;
    V3 centre{};
    float radius = 1.0f, rhoWeight = 0.0f;
    std::vector<float> anchors;        // K x 3
    std::vector<std::uint32_t> bits;   // K x words, bit u of row k = draw unit u
    mutable std::vector<float> ax, ay, az, arho, dist;
};

void DeriveAnchors(V3 centre, float radius, const std::vector<float>& anchors, std::uint32_t K, std::vector<float>& ax,
                   std::vector<float>& ay, std::vector<float>& az, std::vector<float>& arho, std::vector<float>& dist) {
    ax.resize(K); ay.resize(K); az.resize(K); arho.resize(K); dist.resize(K);
    for (std::uint32_t k = 0; k < K; ++k) {
        const ViewTerms t = TermsOf(centre, radius, V3{ anchors[3 * k], anchors[3 * k + 1], anchors[3 * k + 2] });
        ax[k] = static_cast<float>(t.omega[0]);
        ay[k] = static_cast<float>(t.omega[1]);
        az[k] = static_cast<float>(t.omega[2]);
        arho[k] = static_cast<float>(t.rho);
    }
}

/// The n <= 3 nearest anchors of a camera and their shares (field_core.blend_weights): distance |omega - omega_i|^2 +
/// (rhoWeight (rho - rho_i))^2, ties to the lower index, share 1 / (distance + 1e-12), normalised. No allocation.
int NearestAnchors(const std::vector<float>& ax, const std::vector<float>& ay, const std::vector<float>& az,
                   const std::vector<float>& arho, std::vector<float>& dist, float rhoWeight, const ViewTerms& t,
                   std::uint32_t idx[kBlendAnchors], double lam[kBlendAnchors]) {
    const std::size_t K = ax.size();
    const float ox = static_cast<float>(t.omega[0]), oy = static_cast<float>(t.omega[1]), oz = static_cast<float>(t.omega[2]);
    const float rho = static_cast<float>(t.rho);
    float* d = dist.data();
    const float* px = ax.data();
    const float* py = ay.data();
    const float* pz = az.data();
    const float* pr = arho.data();
    for (std::size_t k = 0; k < K; ++k) {
        const float dx = px[k] - ox, dy = py[k] - oy, dz = pz[k] - oz, dr = rhoWeight * (pr[k] - rho);
        d[k] = dx * dx + dy * dy + dz * dz + dr * dr;
    }
    const int n = static_cast<int>(std::min<std::size_t>(kBlendAnchors, K));
    float best[kBlendAnchors] = { 3.0e38f, 3.0e38f, 3.0e38f };
    std::uint32_t at[kBlendAnchors] = { 0, 0, 0 };
    for (std::size_t k = 0; k < K; ++k) {
        const float v = d[k];
        if (v >= best[2]) continue;  // strict: an equal distance keeps the lower index
        int slot = 2;
        while (slot > 0 && v < best[slot - 1]) {
            best[slot] = best[slot - 1];
            at[slot] = at[slot - 1];
            --slot;
        }
        best[slot] = v;
        at[slot] = static_cast<std::uint32_t>(k);
    }
    double sum = 0.0;
    for (int i = 0; i < n; ++i) {
        idx[i] = at[i];
        lam[i] = 1.0 / (double(best[i]) + kBlendEps);
        sum += lam[i];
    }
    for (int i = 0; i < n; ++i) lam[i] /= sum;
    return n;
}

/// The weight row [a, b0, w...] of a camera: the blend of its 3 nearest anchors (no allocation).
void WeightsForAtlas(const AtlasModel& m, const ViewTerms& t, float* w) {
    const std::size_t n = std::size_t{ m.D } + 2;
    std::uint32_t idx[kBlendAnchors];
    double lam[kBlendAnchors];
    const int got = NearestAnchors(m.ax, m.ay, m.az, m.arho, m.dist, m.rhoWeight, t, idx, lam);
    const float* r0 = m.weights.data() + std::size_t{ idx[0] } * n;
    const float l0 = static_cast<float>(lam[0]);
    for (std::size_t i = 0; i < n; ++i) w[i] = l0 * r0[i];
    for (int j = 1; j < got; ++j) {
        const float* rj = m.weights.data() + std::size_t{ idx[j] } * n;
        const float lj = static_cast<float>(lam[j]);
        for (std::size_t i = 0; i < n; ++i) w[i] += lj * rj[i];
    }
}

bool CpuHasAvx2Fma() {
    int info[4];
    __cpuid(info, 0);
    if (info[0] < 7) return false;
    __cpuid(info, 1);
    const bool fma = (info[2] & (1 << 12)) != 0, osxsave = (info[2] & (1 << 27)) != 0;
    if (!fma || !osxsave) return false;
    if ((_xgetbv(0) & 6) != 6) return false;
    __cpuidex(info, 7, 0);
    return (info[1] & (1 << 5)) != 0;
}

/// theta of a camera from its weight row, in closed form (the tool's Coefficients): the AVX2 path takes the sines and
/// cosines four at a time in double, the scalar loop finishes the rest. No allocation.
void FieldCoefficients183(const AtlasModel& m, const float* w, const ViewTerms& t, float* theta) {
    const std::size_t D = m.D;
    theta[0] = static_cast<float>(double(w[0]) * t.omega[0]);
    theta[1] = static_cast<float>(double(w[0]) * t.omega[1]);
    theta[2] = static_cast<float>(double(w[0]) * t.omega[2]);
    theta[3] = w[1];
    const float* H = m.H.data();
    std::size_t k = 0;
    static const bool fast = CpuHasAvx2Fma();
    if (fast) {
        const __m256d o0 = _mm256_set1_pd(t.omega[0]), o1 = _mm256_set1_pd(t.omega[1]), o2 = _mm256_set1_pd(t.omega[2]);
        const __m256d rho = _mm256_set1_pd(t.rho), zero = _mm256_setzero_pd();
        const float* S = m.S.data();
        const float* Phi = m.Phi.data();
        for (; k + 4 <= D; k += 4) {
            const float* h = H + 3 * k;
            const __m256d hx = _mm256_cvtps_pd(_mm_set_ps(h[9], h[6], h[3], h[0]));
            const __m256d hy = _mm256_cvtps_pd(_mm_set_ps(h[10], h[7], h[4], h[1]));
            const __m256d hz = _mm256_cvtps_pd(_mm_set_ps(h[11], h[8], h[5], h[2]));
            __m256d u = _mm256_add_pd(_mm256_mul_pd(hx, o0), _mm256_mul_pd(hy, o1));
            u = _mm256_add_pd(u, _mm256_mul_pd(hz, o2));
            u = _mm256_add_pd(u, _mm256_mul_pd(_mm256_cvtps_pd(_mm_loadu_ps(S + k)), rho));
            u = _mm256_add_pd(u, _mm256_cvtps_pd(_mm_loadu_ps(Phi + k)));
            __m256d c;
            const __m256d sn = _mm256_sincos_pd(&c, u);
            const __m256d wk = _mm256_cvtps_pd(_mm_loadu_ps(w + 2 + k));
            const __m128 alpha = _mm256_cvtpd_ps(_mm256_mul_pd(wk, c));
            const __m128 beta = _mm256_cvtpd_ps(_mm256_mul_pd(_mm256_sub_pd(zero, wk), sn));
            _mm_storeu_ps(theta + 4 + 2 * k, _mm_unpacklo_ps(alpha, beta));
            _mm_storeu_ps(theta + 8 + 2 * k, _mm_unpackhi_ps(alpha, beta));
        }
    }
    for (; k < D; ++k) {
        const double u = double(H[3 * k]) * t.omega[0] + double(H[3 * k + 1]) * t.omega[1] + double(H[3 * k + 2]) * t.omega[2] +
                         double(m.S[k]) * t.rho + double(m.Phi[k]);
        const double wk = w[2 + k];
        theta[4 + 2 * k] = static_cast<float>(wk * std::cos(u));
        theta[5 + 2 * k] = static_cast<float>(-wk * std::sin(u));
    }
}

/// The half table of a model for the units' centroids: per unit and feature one uint, cos(A) in the low half and sin(A) in
/// the high half (U x D words).
std::vector<std::uint32_t> BuildHalfTable(const AtlasModel& m, const std::vector<float>& xn /* U x 3 */) {
    const std::size_t U = xn.size() / 3, D = m.D;
    std::vector<std::uint32_t> tab(U * D);
    for (std::size_t j = 0; j < U; ++j) {
        for (std::size_t k = 0; k < D; ++k) {
            const double A = double(m.G[3 * k]) * xn[3 * j] + double(m.G[3 * k + 1]) * xn[3 * j + 1] +
                             double(m.G[3 * k + 2]) * xn[3 * j + 2];
            tab[j * D + k] = std::uint32_t{ FloatToHalf(static_cast<float>(std::cos(A))) } |
                             (std::uint32_t{ FloatToHalf(static_cast<float>(std::sin(A))) } << 16);
        }
    }
    return tab;
}

/// The nearest stored view of a camera: the row of the widened mask it answers with.
std::uint32_t NearestMaskRow(const WidenedMask& m, const ViewTerms& t) {
    std::uint32_t idx[kBlendAnchors];
    double lam[kBlendAnchors];
    NearestAnchors(m.ax, m.ay, m.az, m.arho, m.dist, m.rhoWeight, t, idx, lam);
    return idx[0];
}

/// Outside the trained distance shells the atlas is not trusted: the whole mesh is drawn.
bool InsideShells(const AtlasModel& m, double rho) {
    return rho >= double(m.rhoMin) - kShellMargin && rho <= double(m.rhoMax) + kShellMargin;
}

// ---- the files (little-endian, as idea 179 wrote them) -----------------------------------------------------------

/// A bounds-checked reader of a file's bytes after the magic (the tool's detail::Reader).
class Reader {
public:
    Reader(const std::vector<char>& raw, std::size_t pos, const std::string& name) : raw_(raw), pos_(pos), name_(name) {}

    void Raw(void* out, std::size_t n) {
        if (n > raw_.size() - pos_) throw std::runtime_error(name_ + ": truncated");
        std::memcpy(out, raw_.data() + pos_, n);
        pos_ += n;
    }
    template <typename T>
    T Get() {
        T v{};
        Raw(&v, sizeof(T));
        return v;
    }
    template <typename T>
    void Array(std::vector<T>& v, std::size_t n) {
        if (n > (raw_.size() - pos_) / sizeof(T)) throw std::runtime_error(name_ + ": truncated");
        v.resize(n);
        if (n != 0) Raw(v.data(), sizeof(T) * n);
    }
    [[nodiscard]] std::size_t Pos() const noexcept { return pos_; }

private:
    const std::vector<char>& raw_;
    std::size_t pos_;
    const std::string& name_;
};

/// The atlas file "X179FLD1" (idea 179's model, kind 0): version 1, the header of 96 bytes, then D x 3 G, D x 3 H, D S,
/// D Phi, K x 3 anchors and K x (D + 2) weights, then a crc32 of everything before it.
AtlasModel ParseAtlas(const std::vector<char>& raw, const std::string& name) {
    if (raw.size() < 100 || std::memcmp(raw.data(), "X179FLD1", 8) != 0) {
        throw std::runtime_error(name + ": not an idea 179 model file");
    }
    std::uint32_t stored = 0;
    std::memcpy(&stored, raw.data() + raw.size() - 4, 4);
    if (CrcZlib(raw.data(), raw.size() - 4) != stored) throw std::runtime_error(name + ": CRC mismatch");
    Reader r(raw, 8, name);
    const auto version = r.Get<std::uint32_t>();
    const auto kind = r.Get<std::uint32_t>();
    AtlasModel m;
    m.D = r.Get<std::uint32_t>();
    m.K = r.Get<std::uint32_t>();
    m.U = r.Get<std::uint32_t>();
    (void)r.Get<std::uint32_t>(); // layers (an atlas has none)
    m.tau = r.Get<float>();
    (void)r.Get<float>();         // sigma x
    (void)r.Get<float>();         // sigma omega
    (void)r.Get<float>();         // sigma rho
    m.rhoWeight = r.Get<float>();
    m.rhoMin = r.Get<float>();
    m.rhoMax = r.Get<float>();
    (void)r.Get<float>();
    r.Raw(&m.centre, 12);
    m.radius = r.Get<float>();
    (void)r.Get<std::uint64_t>(); // the random-feature seed
    m.unitsCrc = r.Get<std::uint64_t>();
    if (version != 1) throw std::runtime_error(name + ": model version " + std::to_string(version) + " is not 1");
    if (kind != 0) throw std::runtime_error(name + ": kind " + std::to_string(kind) + " is not the atlas (this port reads kind 0)");
    if (m.D == 0 || m.D > kMaxFeatures || m.D % 4 != 0) {
        throw std::runtime_error(name + ": D must be a multiple of 4 and at most 256 (the scoring pass takes that)");
    }
    if (m.K == 0 || !(m.radius > 0.0f)) throw std::runtime_error(name + ": bad anchor count or radius");
    r.Array(m.G, std::size_t{ 3 } * m.D);
    r.Array(m.H, std::size_t{ 3 } * m.D);
    r.Array(m.S, m.D);
    r.Array(m.Phi, m.D);
    r.Array(m.anchors, std::size_t{ 3 } * m.K);
    r.Array(m.weights, std::size_t{ m.K } * (std::size_t{ m.D } + 2));
    if (r.Pos() != raw.size() - 4) throw std::runtime_error(name + ": size does not match its header");
    DeriveAnchors(m.centre, m.radius, m.anchors, m.K, m.ax, m.ay, m.az, m.arho, m.dist);
    return m;
}

/// The mask file "X179MSK1" (idea 179's stored mask; idea 183's widened masks share the format): K, U, words, the frame,
/// the rho weight, K x 3 anchors, K x words bits, then a crc32.
WidenedMask ParseMask(const std::vector<char>& raw, const std::string& name) {
    if (raw.size() < 60 || std::memcmp(raw.data(), "X179MSK1", 8) != 0) {
        throw std::runtime_error(name + ": not an idea 179 mask file");
    }
    std::uint32_t stored = 0;
    std::memcpy(&stored, raw.data() + raw.size() - 4, 4);
    if (CrcZlib(raw.data(), raw.size() - 4) != stored) throw std::runtime_error(name + ": CRC mismatch");
    Reader r(raw, 8, name);
    WidenedMask m;
    m.K = r.Get<std::uint32_t>();
    m.U = r.Get<std::uint32_t>();
    m.words = r.Get<std::uint32_t>();
    (void)r.Get<std::uint32_t>();
    r.Raw(&m.centre, 12);
    m.radius = r.Get<float>();
    m.rhoWeight = r.Get<float>();
    for (int i = 0; i < 3; ++i) (void)r.Get<float>();
    if (m.K == 0 || m.U == 0 || m.words != (m.U + 31) / 32 || !(m.radius > 0.0f)) {
        throw std::runtime_error(name + ": bad mask header");
    }
    r.Array(m.anchors, std::size_t{ 3 } * m.K);
    r.Array(m.bits, std::size_t{ m.K } * m.words);
    if (r.Pos() != raw.size() - 4) throw std::runtime_error(name + ": size does not match its header");
    DeriveAnchors(m.centre, m.radius, m.anchors, m.K, m.ax, m.ay, m.az, m.arho, m.dist);
    return m;
}

std::vector<char> ReadAll(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

/// The k of a session's equal.json (idea 183's equal stage, widened_k). -1 when it is null: no k reaches the field's wrong
/// pixels on the validation views.
int ReadWidenedK(const std::string& path) {
    const std::vector<char> raw = ReadAll(path);
    const nlohmann::json doc = nlohmann::json::parse(raw.begin(), raw.end());
    const nlohmann::json& k = doc.at("widened_k");
    if (k.is_null()) return -1;
    const int value = k.get<int>();
    if (value < 1) throw std::runtime_error(path + ": widened_k must be at least 1");
    return value;
}

/// Widens a stored mask at load (idea 183's rule, the union the flow bakes): each stored view's row becomes the union of the
/// rows of its k nearest stored views, by the field's distance |omega - omega_i|^2 + (rho_weight (rho - rho_i))^2, ties to the
/// lower index, the view itself included. k = 1 leaves the mask as it is. Double arithmetic, as the tool's numpy.
/// The omega and rho of every stored view of a mask (the widening's inputs, in double as the tool's numpy).
void StoredViewTerms(const WidenedMask& m, std::vector<double>& ox, std::vector<double>& oy, std::vector<double>& oz,
                     std::vector<double>& orho) {
    for (std::uint32_t i = 0; i < m.K; ++i) {
        const ViewTerms t = TermsOf(m.centre, m.radius, V3{ m.anchors[3 * i], m.anchors[3 * i + 1], m.anchors[3 * i + 2] });
        ox[i] = t.omega[0];
        oy[i] = t.omega[1];
        oz[i] = t.omega[2];
        orho[i] = t.rho;
    }
}

/// The widening's distance between stored views i and j: |omega_i - omega_j|^2 + (rho_weight (rho_j - rho_i))^2.
double ViewDistance(const std::vector<double>& ox, const std::vector<double>& oy, const std::vector<double>& oz,
                    const std::vector<double>& orho, double rw, std::uint32_t i, std::uint32_t j) {
    const double dx = ox[i] - ox[j], dy = oy[i] - oy[j], dz = oz[i] - oz[j], dr = rw * (orho[j] - orho[i]);
    return dx * dx + dy * dy + dz * dz + dr * dr;
}

void WidenRows(WidenedMask& m, std::uint32_t k) {
    if (k <= 1) return;
    const std::uint32_t K = m.K, W = m.words;
    k = std::min(k, K);
    std::vector<double> ox(K), oy(K), oz(K), orho(K);
    StoredViewTerms(m, ox, oy, oz, orho);
    const double rw = double(m.rhoWeight);
    std::vector<std::uint32_t> bits(std::size_t{ K } * W, 0u);
    std::vector<std::pair<double, std::uint32_t>> byDistance(K);
    for (std::uint32_t i = 0; i < K; ++i) {
        for (std::uint32_t j = 0; j < K; ++j) byDistance[j] = { ViewDistance(ox, oy, oz, orho, rw, i, j), j };
        std::partial_sort(byDistance.begin(), byDistance.begin() + k, byDistance.end());
        std::uint32_t* row = bits.data() + std::size_t{ i } * W;
        for (std::uint32_t n = 0; n < k; ++n) {
            const std::uint32_t* src = m.bits.data() + std::size_t{ byDistance[n].second } * W;
            for (std::uint32_t w = 0; w < W; ++w) row[w] |= src[w];
        }
    }
    m.bits = std::move(bits);
}

/// The held views of the winner's poses file: index, eye (3), target (3), up (3), fovy; rows in index order.
std::vector<HeldView183> ReadHeldViews(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open the held views " + path);
    std::map<std::uint32_t, HeldView183> rows;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        std::vector<std::string> c;
        std::istringstream fields(line);
        std::string item;
        while (std::getline(fields, item, ',')) c.push_back(item);
        if (c.size() < 11) throw std::runtime_error("bad view line in " + path + ": " + line);
        float v[11] = {};
        for (std::size_t k = 1; k < 11; ++k) v[k] = std::strtof(c[k].c_str(), nullptr);
        HeldView183 view;
        view.eye = { v[1], v[2], v[3] };
        view.target = { v[4], v[5], v[6] };
        view.up = { v[7], v[8], v[9] };
        view.fovy = v[10];
        rows[static_cast<std::uint32_t>(std::strtoul(c[0].c_str(), nullptr, 10))] = view;
    }
    if (rows.empty()) throw std::runtime_error("no views in " + path);
    std::vector<HeldView183> out;
    out.reserve(rows.size());
    for (const auto& kv : rows) out.push_back(kv.second);
    return out;
}

// ---- the mesh: welded vertices, 64-triangle units in unit order (the tool's BuildMesh) ----------------------------

struct MeshKeyHash183 {
    std::size_t operator()(const std::array<std::uint32_t, 3>& k) const noexcept {
        return (k[0] * 73856093u) ^ (k[1] * 19349663u) ^ (k[2] * 83492791u);
    }
};

struct ClusteredMesh {
    std::vector<float> positions;            // welded, 3 per vertex
    std::vector<std::uint32_t> indices;      // triangles in unit order (the draw order of the field and of the whole mesh)
    std::vector<float> centroids;            // units x 3, as the cluster set holds them
    std::vector<std::uint32_t> firstTri;     // per unit: first sorted position
    std::vector<std::uint32_t> triCount;     // per unit: triangles
    V3 centre{};                             // centre of the bounds of the vertices
    float radius = 0.0f;                     // largest vertex distance from the centre
    std::uint64_t triangles = 0;
};

ClusteredMesh ClusterMesh(std::span<const spatial::Triangle> tris) {
    if (tris.empty()) throw std::runtime_error("the mesh has no triangles");
    ClusteredMesh m;
    std::unordered_map<std::array<std::uint32_t, 3>, std::uint32_t, MeshKeyHash183> ids;
    ids.reserve(tris.size());
    std::vector<std::uint32_t> idxOrig;
    idxOrig.reserve(3 * tris.size());
    V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (const spatial::Triangle& t : tris) {
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            std::array<std::uint32_t, 3> key{};
            std::memcpy(key.data(), &v, 12);
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                m.positions.insert(m.positions.end(), { v.x, v.y, v.z });
                lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
                hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
            }
            idxOrig.push_back(it->second);
        }
    }
    m.centre = (lo + hi) * 0.5f;
    for (std::size_t v = 0; v < m.positions.size(); v += 3) {
        m.radius = std::max(m.radius, Len(V3{ m.positions[v], m.positions[v + 1], m.positions[v + 2] } - m.centre));
    }

    spatial::ClusterConfig cfg;
    cfg.trianglesPerCluster = 64;
    const spatial::TriangleClusterSet set = spatial::TriangleClusterSet::Build(tris, cfg);
    const auto clusters = set.Clusters();
    const auto perm = set.TrianglePermutation();
    m.indices.resize(3 * tris.size());
    m.centroids.resize(3 * clusters.size());
    m.firstTri.resize(clusters.size());
    m.triCount.resize(clusters.size());
    for (std::size_t c = 0; c < clusters.size(); ++c) {
        const spatial::Cluster& cl = clusters[c];
        m.centroids[3 * c] = cl.centroid.x;
        m.centroids[3 * c + 1] = cl.centroid.y;
        m.centroids[3 * c + 2] = cl.centroid.z;
        m.firstTri[c] = cl.firstTri;
        m.triCount[c] = cl.triCount;
        for (std::uint32_t d = cl.firstTri; d < cl.firstTri + cl.triCount; ++d) {
            const std::uint32_t src = perm[d];
            for (std::size_t k = 0; k < 3; ++k) m.indices[3 * std::size_t{ d } + k] = idxOrig[3 * std::size_t{ src } + k];
        }
    }
    m.triangles = tris.size();
    return m;
}

/// The GPU's unit record (score.comp's Unit: 32 bytes).
struct UnitGpu {
    float xn[4] = {};
    std::uint32_t first = 0, count = 0, pad0 = 0, pad1 = 0;
};

/// A compute program from \p body with \p defines after its #version line. Throws with the GL log's reason on failure.
unsigned int MakeCompute(const char* body, const char* defines) {
    std::string text = body;
    text.insert(text.find('\n') + 1, defines);
    const unsigned int shader = rlLoadShader(text.c_str(), RL_COMPUTE_SHADER);
    const unsigned int program = shader != 0 ? rlLoadShaderProgramCompute(shader) : 0;
    if (program == 0) throw std::runtime_error("a compute pass failed to build (see the log above)");
    return program;
}

} // namespace

namespace detail {

namespace {

/// The port's WidenedMask from the exposed mask (the same fields; the derived ones are rebuilt where they are used).
WidenedMask AsWidened(const MaskFile183& f) {
    WidenedMask m;
    m.K = f.k;
    m.U = f.units;
    m.words = f.words;
    m.centre = V3{ f.centre.x, f.centre.y, f.centre.z };
    m.radius = f.radius;
    m.rhoWeight = f.rhoWeight;
    m.anchors = f.anchors;
    m.bits = f.bits;
    return m;
}

} // namespace

MaskFile183 ReadMaskFile183(const std::string& path, const std::string& name) {
    const WidenedMask m = ParseMask(ReadAll(path), name);
    MaskFile183 out;
    out.k = m.K;
    out.units = m.U;
    out.words = m.words;
    out.centre = Vector3{ m.centre.x, m.centre.y, m.centre.z };
    out.radius = m.radius;
    out.rhoWeight = m.rhoWeight;
    out.anchors = m.anchors;
    out.bits = m.bits;
    return out;
}

void WidenMaskFile183(MaskFile183& mask, std::uint32_t k) {
    WidenedMask m = AsWidened(mask);
    WidenRows(m, k);
    mask.bits = std::move(m.bits);
}

std::vector<std::pair<double, std::uint32_t>> RankedNeighbours183(const MaskFile183& mask, std::uint32_t row) {
    const WidenedMask m = AsWidened(mask);
    const std::uint32_t K = m.K;
    if (row >= K) throw std::out_of_range("RankedNeighbours183: no stored view " + std::to_string(row));
    std::vector<double> ox(K), oy(K), oz(K), orho(K);
    StoredViewTerms(m, ox, oy, oz, orho);
    const double rw = double(m.rhoWeight);
    std::vector<std::pair<double, std::uint32_t>> ranked(K);
    for (std::uint32_t j = 0; j < K; ++j) ranked[j] = { ViewDistance(ox, oy, oz, orho, rw, row, j), j };
    std::sort(ranked.begin(), ranked.end());
    return ranked;
}

} // namespace detail

// ---- the private state ------------------------------------------------------------------------------------------

struct CurvedField179::Impl {
    /// Per arm (index = the arm): the zone cache of its one slot and its counts.
    struct Zone {
        bool valid = false;
        V3 eye{};
        std::uint64_t frames = 0, rescorings = 0, fallbacks = 0;
    };

    // ---- the mesh (CPU)
    std::string name;
    V3 rig{};
    float unit = 1.0f;
    std::uint32_t units = 0;
    std::uint64_t triangles = 0;
    std::vector<float> xn;         // units x 3: the normalised centroids of the frame
    std::vector<float> centroids;  // units x 3: the atlas's hash covers these
    std::vector<HeldView183> views;

    // ---- the two files (CPU)
    AtlasModel atlas;
    WidenedMask mask;
    bool atlasUsable = false;
    bool maskUsable = false;
    std::string whyNotField;
    std::string whyNotMask;
    // ---- the sine network (idea 222): when the inputs name one, the Field arm reads it and the atlas is not read
    SineFile222 sine;
    bool sineUsable = false;
    std::vector<float> sineCam;  // H: the camera part of this frame (SineCameraPart222)
    ViewTerms sineTerms;         // this frame's camera terms: the direction the scoring pass takes
    std::vector<float> theta;    // 4 + 2 D: the coefficients of this frame
    std::vector<float> weights;  // D + 2: the blended weight row of this frame
    std::uint32_t maskRow = 0;

    // ---- this frame (CPU)
    bool rescoring = false;
    bool fallback = false;
    Zone zone[3];

    // ---- GPU
    unsigned int vao = 0, positions = 0, ebo = 0;
    unsigned int unitsBuf = 0, tableBuf = 0, maskBuf = 0, sineNet = 0;
    unsigned int cmdWhole = 0, cmdField = 0, cmdMask = 0;
    unsigned int countBuf[3] = {};  ///< per arm (index = the arm): the two words the scoring pass sums (units, triangles)
    unsigned int ringBuf[kRing] = {}; ///< 2 words each: a copy of a count buffer, one per record
    /// A record of the counts: one per change of the drawn list (a rescoring, a fallback frame, an arm switch). A frame's
    /// counts are those of the newest record at or before it.
    struct Rec {
        std::uint64_t frame = 0;
        bool whole = false;
        unsigned int slot = 0;
    };
    Rec recs[kRing] = {};
    std::uint64_t recordCount = 0;
    int recordArm = -1;            ///< the arm of the newest record (-1: none)
    std::uint64_t cachedSeq1 = 0;  ///< 1 + the record count of the cached read (0: none)
    CurvedCounts183 cached;        ///< the counts of that record
    std::uint64_t submitted = 0;
    std::uint32_t widenedK = 0;
    unsigned int progField = 0, progMask = 0, progCopy = 0, progDraw = 0, progSine = 0;
    int fieldFeatureCount = -1, fieldTau = -1, fieldTh = -1, fieldUnitCount = -1;
    int sineCvLoc = -1, sineOm4 = -1, sinePb = -1, sineW0 = -1, sineTau = -1, sineUnitCount = -1;
    int maskRowBase = -1, maskUnitCount = -1;
    int copyWords = -1;
    int drawVp = -1, drawEye = -1, drawTint = -1;
    std::vector<std::uint32_t> readScratch; ///< 5 uint per unit: read-back scratch

    ~Impl() { Release(); }

    void Release() {
        if (vao != 0) rlUnloadVertexArray(vao);
        if (positions != 0) rlUnloadVertexBuffer(positions);
        if (ebo != 0) rlUnloadVertexBuffer(ebo);
        for (const unsigned int b : { unitsBuf, tableBuf, maskBuf, sineNet, cmdWhole, cmdField, cmdMask }) {
            if (b != 0) rlUnloadShaderBuffer(b);
        }
        for (const unsigned int b : countBuf) {
            if (b != 0) rlUnloadShaderBuffer(b);
        }
        for (const unsigned int b : ringBuf) {
            if (b != 0) rlUnloadShaderBuffer(b);
        }
        for (const unsigned int p : { progField, progMask, progCopy, progDraw, progSine }) {
            if (p != 0) rlUnloadShaderProgram(p);
        }
        vao = positions = ebo = 0;
        unitsBuf = tableBuf = maskBuf = sineNet = cmdWhole = cmdField = cmdMask = 0;
        for (unsigned int& b : countBuf) b = 0;
        for (unsigned int& b : ringBuf) b = 0;
        progField = progMask = progCopy = progDraw = progSine = 0;
    }

    /// True when the Field arm runs: the atlas or, when the inputs name one, the sine network (never both).
    bool FieldUsable() const noexcept { return atlasUsable || sineUsable; }

    /// The Field arm from idea 222's sine network (CurvedInputs183::sineRel): reads it, checks it against this mesh (units,
    /// centroid hash, frame) and runs its self-check. Any fault sets the Field arm's reason; the whole mesh is then drawn.
    void LoadSine(const CurvedInputs183& in, const ClusteredMesh& cm) {
        const std::string path = render::ResolveAssetPath(in.sineRel);
        if (path.empty()) {
            whyNotField = "no sine field file (" + in.sineRel + "): the whole mesh is drawn";
            return;
        }
        std::string err;
        if (!ReadSineField222(path, sine, err)) {
            whyNotField = err + ": the whole mesh is drawn";
            return;
        }
        const float centre[3] = { rig.x, rig.y, rig.z };
        if (!SineMatchesFrame222(sine, units, centre, unit, err)) {
            whyNotField = err + ": the whole mesh is drawn";
            return;
        }
        if (sine.unitsCrc != CrcZlib(cm.centroids.data(), cm.centroids.size() * sizeof(float))) {
            whyNotField = sine.path + ": made for other units (centroid hash): the whole mesh is drawn";
            return;
        }
        if (!SineSelfCheck222(sine, err)) {
            whyNotField = err + ": the whole mesh is drawn";
            return;
        }
        sineCam.assign(sine.hidden, 0.0f);
        sineUsable = true;
    }

    /// The scoring pass of the sine network (idea 222): one dispatch over every unit, writing the unit commands of the Field arm
    /// and its counts. The camera part and the direction are set by Decide.
    void RunSine() {
        const int unitCount = static_cast<int>(units);
        const std::uint32_t zero[2] = { 0u, 0u };
        rlUpdateShaderBuffer(countBuf[1], zero, kCountBytes, 0);
        rlBindShaderBuffer(unitsBuf, 0);
        rlBindShaderBuffer(cmdField, 1);
        rlBindShaderBuffer(sineNet, 2);
        rlBindShaderBuffer(countBuf[1], 3);
        rlEnableShader(progSine);
        const float om4[4] = { static_cast<float>(sineTerms.omega[0]), static_cast<float>(sineTerms.omega[1]),
                               static_cast<float>(sineTerms.omega[2]), sine.a };
        const int cvVectors = static_cast<int>(sine.hidden / 4);
        const float pb = sine.b0, w0 = sine.w0, tau = sine.tau;
        rlSetUniform(sineCvLoc, sineCam.data(), RL_SHADER_UNIFORM_VEC4, cvVectors);
        rlSetUniform(sineOm4, om4, RL_SHADER_UNIFORM_VEC4, 1);
        rlSetUniform(sinePb, &pb, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(sineW0, &w0, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(sineTau, &tau, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(sineUnitCount, &unitCount, RL_SHADER_UNIFORM_INT, 1);
        rlComputeShaderDispatch((units + 63u) / 64u, 1, 1);
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
        rlDisableShader();
    }

    /// The scoring pass of this frame's atlas coefficients: one dispatch over every unit.
    void RunField() {
        const int features = static_cast<int>(atlas.D);
        const float tau = atlas.tau;
        const int unitCount = static_cast<int>(units);
        const std::uint32_t zero[2] = { 0u, 0u };
        rlUpdateShaderBuffer(countBuf[1], zero, kCountBytes, 0);
        rlBindShaderBuffer(unitsBuf, 0);
        rlBindShaderBuffer(cmdField, 1);
        rlBindShaderBuffer(tableBuf, 2);
        rlBindShaderBuffer(countBuf[1], 3);
        rlEnableShader(progField);
        rlSetUniform(fieldFeatureCount, &features, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(fieldTau, &tau, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(fieldUnitCount, &unitCount, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(fieldTh, theta.data(), RL_SHADER_UNIFORM_VEC4, 1 + features / 2);
        rlComputeShaderDispatch((units + 63u) / 64u, 1, 1);
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
        rlDisableShader();
    }

    /// The widened mask's row of this frame: one dispatch that writes the row's bits as the commands.
    void RunMask() {
        const int rowBase = static_cast<int>(maskRow * mask.words);
        const int unitCount = static_cast<int>(units);
        const std::uint32_t zero[2] = { 0u, 0u };
        rlUpdateShaderBuffer(countBuf[2], zero, kCountBytes, 0);
        rlBindShaderBuffer(unitsBuf, 0);
        rlBindShaderBuffer(cmdMask, 1);
        rlBindShaderBuffer(maskBuf, 2);
        rlBindShaderBuffer(countBuf[2], 3);
        rlEnableShader(progMask);
        rlSetUniform(maskRowBase, &rowBase, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(maskUnitCount, &unitCount, RL_SHADER_UNIFORM_INT, 1);
        rlComputeShaderDispatch((units + 63u) / 64u, 1, 1);
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
        rlDisableShader();
    }

    /// A record of arm \p arm's counts for this frame: a 2-word copy of its count buffer (nothing for a whole frame).
    void AddRecord(int arm, bool whole) {
        const unsigned int slot = static_cast<unsigned int>(recordCount % kRing);
        Rec& r = recs[slot];
        r.frame = submitted;
        r.whole = whole;
        r.slot = slot;
        if (!whole) {
            const int words = 2;
            rlBindShaderBuffer(countBuf[arm], 0);
            rlBindShaderBuffer(ringBuf[slot], 1);
            rlEnableShader(progCopy);
            rlSetUniform(copyWords, &words, RL_SHADER_UNIFORM_INT, 1);
            rlComputeShaderDispatch(1, 1, 1);
            rlDisableShader();
            render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | kBufferBarrier);
        }
        recordArm = arm;
        ++recordCount;
    }

    /// One indirect multi-draw of \p count commands of \p cmd over the mesh's units (the mesh at the identity transform).
    void DrawList(unsigned int cmd, int count, const CurvedDraw183& view) {
        using namespace render::gl;
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(progDraw);
        rlSetUniformMatrix(drawVp, view.viewProj);
        const float eye[3] = { view.eye.x, view.eye.y, view.eye.z };
        rlSetUniform(drawEye, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(drawTint, view.tint, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao);
        api.BindBuffer(kElementBuffer, ebo);
        api.BindBuffer(kIndirectBuffer, cmd);
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(count),
                                      static_cast<GLsizei>(kCommandBytes));
        api.BindBuffer(kIndirectBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }
};

// ---- the class ---------------------------------------------------------------------------------------------------

CurvedField179::CurvedField179() = default;

CurvedField179::~CurvedField179() = default;

bool CurvedField179::Load(const CurvedInputs183& in, std::string& error, const ProgressFn& progress) {
    Unload();
    try {
        if (!render::gl::api.loaded) throw std::runtime_error("the OpenGL 4.3 helpers are not loaded (gl::Load)");
        impl_ = std::make_unique<Impl>();
        Impl& s = *impl_;
        s.name = in.name;

        // The mesh and its units: the winner's clusters, in its order.
        if (progress) progress("mesh " + in.name, 0.0f);
        const std::string meshPath = render::ResolveAssetPath(in.meshRel);
        if (meshPath.empty()) throw std::runtime_error("mesh missing: " + in.meshRel);
        const render::MeshLoadResult loaded = render::LoadObjMesh(meshPath);
        if (!loaded.ok || loaded.mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + in.meshRel);
        const ClusteredMesh cm = ClusterMesh(loaded.mesh.triangles);
        s.rig = cm.centre;
        s.unit = cm.radius;
        if (!(s.unit > 0.0f)) throw std::runtime_error("mesh has no size: " + in.meshRel);
        s.units = static_cast<std::uint32_t>(cm.firstTri.size());
        s.triangles = cm.triangles;
        s.centroids = cm.centroids;
        s.xn.resize(3 * std::size_t{ s.units });
        std::vector<UnitGpu> gpuUnits(s.units);
        for (std::uint32_t i = 0; i < s.units; ++i) {
            const float x[3] = { (cm.centroids[3 * i] - s.rig.x) / s.unit, (cm.centroids[3 * i + 1] - s.rig.y) / s.unit,
                                 (cm.centroids[3 * i + 2] - s.rig.z) / s.unit };
            s.xn[3 * std::size_t{ i } + 0] = x[0];
            s.xn[3 * std::size_t{ i } + 1] = x[1];
            s.xn[3 * std::size_t{ i } + 2] = x[2];
            gpuUnits[i].xn[0] = x[0];
            gpuUnits[i].xn[1] = x[1];
            gpuUnits[i].xn[2] = x[2];
            gpuUnits[i].first = 3 * cm.firstTri[i];
            gpuUnits[i].count = 3 * cm.triCount[i];
        }

        // The views of the timed run (required: the path of the feature comes from them).
        if (progress) progress("views " + in.name, 0.2f);
        const std::string viewsPath = render::ResolveAssetPath(dataroot::ResolveIdeaPath(in.idea, in.viewsRel));
        if (viewsPath.empty()) throw std::runtime_error("held views missing: " + in.viewsRel + " (idea 183's recorded run)");
        s.views = ReadHeldViews(viewsPath);

        // The Field arm: idea 222's sine network when the inputs name one (the atlas is then not read), else the atlas. A
        // missing or wrong file leaves the field arm to draw the whole mesh (counted), with the reason shown.
        if (!in.sineRel.empty()) {
            if (progress) progress("sine field " + in.name, 0.4f);
            s.LoadSine(in, cm);
        } else {
            if (progress) progress("atlas " + in.name, 0.4f);
            const std::string atlasPath = render::ResolveAssetPath(dataroot::ResolveIdeaPath(in.idea, in.atlasRel));
            if (atlasPath.empty()) {
                s.whyNotField = "no atlas file (" + in.atlasRel + "): the whole mesh is drawn";
            } else {
                try {
                    AtlasModel a = ParseAtlas(ReadAll(atlasPath), in.atlasRel);
                    if (a.U != s.units) {
                        throw std::runtime_error("made for " + std::to_string(a.U) + " units, the mesh has " + std::to_string(s.units));
                    }
                    if (a.unitsCrc != CrcZlib(cm.centroids.data(), cm.centroids.size() * sizeof(float))) {
                        throw std::runtime_error("made for other units (centroid hash)");
                    }
                    const float tol = kFrameTolerance * std::max(1.0f, s.unit);
                    if (std::fabs(a.centre.x - s.rig.x) > tol || std::fabs(a.centre.y - s.rig.y) > tol ||
                        std::fabs(a.centre.z - s.rig.z) > tol || std::fabs(a.radius - s.unit) > tol) {
                        throw std::runtime_error("made for another frame (centre or radius)");
                    }
                    s.atlas = std::move(a);
                    s.atlasUsable = true;
                } catch (const std::exception& e) {
                    s.whyNotField = std::string(e.what()) + ": the whole mesh is drawn";
                }
            }
        }

        // The widened stored mask (the same frame and units checks).
        if (progress) progress("widened mask " + in.name, 0.5f);
        const std::string maskPath = render::ResolveAssetPath(dataroot::ResolveIdeaPath(in.idea, in.maskRel));
        if (maskPath.empty()) {
            s.whyNotMask = "no widened mask file (" + in.maskRel + "): the whole mesh is drawn";
        } else {
            try {
                WidenedMask k = ParseMask(ReadAll(maskPath), in.maskRel);
                if (k.U != s.units) {
                    throw std::runtime_error("made for " + std::to_string(k.U) + " units, the mesh has " + std::to_string(s.units));
                }
                const float tol = kFrameTolerance * std::max(1.0f, s.unit);
                if (std::fabs(k.centre.x - s.rig.x) > tol || std::fabs(k.centre.y - s.rig.y) > tol ||
                    std::fabs(k.centre.z - s.rig.z) > tol || std::fabs(k.radius - s.unit) > tol) {
                    throw std::runtime_error("made for another frame (centre or radius)");
                }
                // A session's plain mask is widened here to the k of its equal.json; a missing or null k keeps the plain mask.
                if (!in.equalRel.empty()) {
                    try {
                        const std::string eqPath = render::ResolveAssetPath(dataroot::ResolveIdeaPath(in.idea, in.equalRel));
                        if (eqPath.empty()) throw std::runtime_error("no equal.json (" + in.equalRel + ")");
                        const int want = ReadWidenedK(eqPath);
                        if (want < 0) throw std::runtime_error("equal.json has no k that reaches the field's wrong pixels");
                        WidenRows(k, static_cast<std::uint32_t>(want));
                        s.widenedK = static_cast<std::uint32_t>(want);
                    } catch (const std::exception& e) {
                        s.whyNotMask = std::string(e.what()) + ": the plain stored mask (k = 1) is drawn in this mode";
                    }
                }
                if (in.equalRel.empty() && in.widenedK > 0) s.widenedK = static_cast<std::uint32_t>(in.widenedK); // a recorded mask's k
                s.mask = std::move(k);
                s.maskUsable = true;
            } catch (const std::exception& e) {
                s.whyNotMask = std::string(e.what()) + ": the whole mesh is drawn";
            }
        }

        // The GPU: the mesh (positions, unit-ordered indices), the unit records, the command lists and the ring.
        if (progress) progress("GPU buffers " + in.name, 0.6f);
        s.vao = rlLoadVertexArray();
        rlEnableVertexArray(s.vao);
        s.positions = rlLoadVertexBuffer(cm.positions.data(), static_cast<int>(cm.positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        s.ebo = rlLoadVertexBufferElement(cm.indices.data(), static_cast<int>(cm.indices.size() * sizeof(std::uint32_t)), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);
        if (s.vao == 0 || s.positions == 0 || s.ebo == 0) throw std::runtime_error("GPU buffer creation failed for the mesh");

        s.unitsBuf = rlLoadShaderBuffer(static_cast<unsigned int>(gpuUnits.size() * sizeof(UnitGpu)), gpuUnits.data(), RL_STATIC_DRAW);
        const std::uint32_t whole[5] = { static_cast<std::uint32_t>(3 * cm.triangles), 1u, 0u, 0u, 0u };
        s.cmdWhole = rlLoadShaderBuffer(kCommandBytes, whole, RL_STATIC_DRAW);
        const unsigned int listBytes = static_cast<unsigned int>(std::size_t{ s.units } * kCommandBytes);
        s.cmdField = rlLoadShaderBuffer(listBytes, nullptr, RL_DYNAMIC_DRAW);
        s.cmdMask = rlLoadShaderBuffer(listBytes, nullptr, RL_DYNAMIC_DRAW);
        const std::uint32_t zeroCounts[2] = { 0u, 0u };
        s.countBuf[1] = rlLoadShaderBuffer(kCountBytes, zeroCounts, RL_DYNAMIC_DRAW);
        s.countBuf[2] = rlLoadShaderBuffer(kCountBytes, zeroCounts, RL_DYNAMIC_DRAW);
        for (unsigned int& b : s.ringBuf) b = rlLoadShaderBuffer(kCountBytes, nullptr, RL_DYNAMIC_DRAW);
        if (s.unitsBuf == 0 || s.cmdWhole == 0 || s.cmdField == 0 || s.cmdMask == 0 || s.countBuf[1] == 0 || s.countBuf[2] == 0 ||
            s.ringBuf[kRing - 1] == 0) {
            throw std::runtime_error("GPU buffer creation failed for the unit lists");
        }
        if (s.atlasUsable) {
            const std::vector<std::uint32_t> half = BuildHalfTable(s.atlas, s.xn);
            s.tableBuf = rlLoadShaderBuffer(static_cast<unsigned int>(half.size() * sizeof(std::uint32_t)), half.data(), RL_STATIC_DRAW);
            if (s.tableBuf == 0) throw std::runtime_error("GPU buffer creation failed for the field's table");
            s.theta.assign(4 + 2 * std::size_t{ s.atlas.D }, 0.0f);
            s.weights.assign(std::size_t{ s.atlas.D } + 2, 0.0f);
        }
        if (s.sineUsable) {
            const std::vector<float> net = SineGpuNet222(s.sine);
            s.sineNet = rlLoadShaderBuffer(static_cast<unsigned int>(net.size() * sizeof(float)), net.data(), RL_STATIC_DRAW);
            if (s.sineNet == 0) throw std::runtime_error("GPU buffer creation failed for the sine network");
        }
        if (s.maskUsable) {
            s.maskBuf = rlLoadShaderBuffer(static_cast<unsigned int>(s.mask.bits.size() * sizeof(std::uint32_t)), s.mask.bits.data(),
                                           RL_STATIC_DRAW);
            if (s.maskBuf == 0) throw std::runtime_error("GPU buffer creation failed for the widened mask");
        }

        if (progress) progress("passes " + in.name, 0.8f);
        s.progField = MakeCompute(kScoreSource, "#define THETA_UNIFORM\n");
        s.progMask = MakeCompute(kScoreSource, "#define MASK_ROW\n");
        s.progCopy = MakeCompute(kCopySource, "");
        s.progDraw = rlLoadShaderProgram(kDrawVertex, kDrawFragment);
        if (s.progDraw == 0 || s.progDraw == rlGetShaderIdDefault()) {
            s.progDraw = 0;
            throw std::runtime_error("the draw shader failed to build (see the log above)");
        }
        s.fieldFeatureCount = rlGetLocationUniform(s.progField, "featureCount");
        s.fieldTau = rlGetLocationUniform(s.progField, "tau");
        s.fieldTh = rlGetLocationUniform(s.progField, "th");
        s.fieldUnitCount = rlGetLocationUniform(s.progField, "unitCount");
        s.maskRowBase = rlGetLocationUniform(s.progMask, "rowBase");
        s.maskUnitCount = rlGetLocationUniform(s.progMask, "unitCount");
        s.copyWords = rlGetLocationUniform(s.progCopy, "words");
        s.drawVp = rlGetLocationUniform(s.progDraw, "uVp");
        s.drawEye = rlGetLocationUniform(s.progDraw, "uEye");
        s.drawTint = rlGetLocationUniform(s.progDraw, "uTint");
        if (s.sineUsable) {
            const std::string width = "#define HIDDEN " + std::to_string(s.sine.hidden) + "\n";
            s.progSine = MakeCompute(SineScoreShader222(), width.c_str());
            s.sineCvLoc = rlGetLocationUniform(s.progSine, "cv");
            s.sineOm4 = rlGetLocationUniform(s.progSine, "om4");
            s.sinePb = rlGetLocationUniform(s.progSine, "pb");
            s.sineW0 = rlGetLocationUniform(s.progSine, "w0");
            s.sineTau = rlGetLocationUniform(s.progSine, "tau");
            s.sineUnitCount = rlGetLocationUniform(s.progSine, "unitCount");
        }

        s.readScratch.assign(5 * std::size_t{ s.units }, 0u);
        if (progress) progress("ready " + in.name, 1.0f);
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void CurvedField179::Unload() { impl_.reset(); }

bool CurvedField179::Loaded() const noexcept { return impl_ != nullptr; }

bool CurvedField179::Usable(CurvedArm183 arm) const noexcept {
    if (!impl_) return false;
    switch (arm) {
    case CurvedArm183::Whole: return true;
    case CurvedArm183::Field: return impl_->FieldUsable();
    case CurvedArm183::WidenedMask: return impl_->maskUsable;
    }
    return false;
}

const std::string& CurvedField179::WhyNot(CurvedArm183 arm) const noexcept {
    static const std::string kNone;
    if (!impl_) return kNone;
    if (arm == CurvedArm183::Field) return impl_->whyNotField;
    if (arm == CurvedArm183::WidenedMask) return impl_->whyNotMask;
    return kNone;
}

const std::string& CurvedField179::Name() const noexcept {
    static const std::string kNone;
    return impl_ ? impl_->name : kNone;
}

std::uint32_t CurvedField179::Units() const noexcept { return impl_ ? impl_->units : 0u; }

std::uint64_t CurvedField179::Triangles() const noexcept { return impl_ ? impl_->triangles : 0u; }

const std::vector<HeldView183>& CurvedField179::Views() const noexcept {
    static const std::vector<HeldView183> kNone;
    return impl_ ? impl_->views : kNone;
}

std::uint64_t CurvedField179::Frames(CurvedArm183 arm) const noexcept {
    return impl_ && arm != CurvedArm183::Whole ? impl_->zone[static_cast<std::size_t>(arm)].frames : 0u;
}

std::uint64_t CurvedField179::Rescorings(CurvedArm183 arm) const noexcept {
    return impl_ && arm != CurvedArm183::Whole ? impl_->zone[static_cast<std::size_t>(arm)].rescorings : 0u;
}

std::uint64_t CurvedField179::Fallbacks(CurvedArm183 arm) const noexcept {
    return impl_ && arm != CurvedArm183::Whole ? impl_->zone[static_cast<std::size_t>(arm)].fallbacks : 0u;
}

void CurvedField179::ResetZone(CurvedArm183 arm) noexcept {
    if (impl_ && arm != CurvedArm183::Whole) impl_->zone[static_cast<std::size_t>(arm)] = Impl::Zone{};
}

void CurvedField179::ResetCounts() noexcept {
    if (!impl_) return;
    Impl& s = *impl_;
    s.recordCount = 0;
    s.recordArm = -1;
    s.cachedSeq1 = 0;
    s.cached = CurvedCounts183{};
    s.submitted = 0;
}

void CurvedField179::Decide(CurvedArm183 arm, Vector3 eyeRay) {
    if (!impl_) return;
    Impl& s = *impl_;
    s.rescoring = false;
    s.fallback = false;
    if (arm == CurvedArm183::Whole) return;
    Impl::Zone& z = s.zone[static_cast<std::size_t>(arm)];
    ++z.frames;
    const V3 eye = FromRaylib(eyeRay);
    const bool field = arm == CurvedArm183::Field;
    if (!(field ? s.FieldUsable() : s.maskUsable)) {
        s.fallback = true;
        ++z.fallbacks;
        return;
    }
    // The zone cache: a hit draws the stored list again (no inference, no pass).
    if (z.valid && InsideZone(eye, z.eye, s.rig)) return;

    const ViewTerms t = TermsOf(s.rig, s.unit, eye);
    if (field && s.sineUsable) {
        // The sine network's distance shells (its own range, as the tool's SineInside): outside them the whole mesh.
        if (t.rho < double(s.sine.rhoMin) - double(kShellMargin) || t.rho > double(s.sine.rhoMax) + double(kShellMargin)) {
            z.valid = false;
            s.fallback = true;
            ++z.fallbacks;
            return;
        }
        SineCameraPart222(s.sine, t.omega, t.rho, s.sineCam.data());
        s.sineTerms = t;
    } else if (field) {
        if (!InsideShells(s.atlas, t.rho)) {
            // Outside the trained distance shells: the whole mesh. The zone cache holds nothing for this camera.
            z.valid = false;
            s.fallback = true;
            ++z.fallbacks;
            return;
        }
        WeightsForAtlas(s.atlas, t, s.weights.data());
        FieldCoefficients183(s.atlas, s.weights.data(), t, s.theta.data());
    } else {
        s.maskRow = NearestMaskRow(s.mask, t);
    }
    z.valid = true;
    z.eye = eye;
    ++z.rescorings;
    s.rescoring = true;
}

void CurvedField179::DrawWhole(const CurvedDraw183& view) {
    if (!impl_) return;
    impl_->DrawList(impl_->cmdWhole, 1, view);
}

void CurvedField179::DrawArm(CurvedArm183 arm, const CurvedDraw183& view) {
    if (!impl_) return;
    Impl& s = *impl_;
    if (arm == CurvedArm183::Whole || !Usable(arm) || s.fallback) {
        s.DrawList(s.cmdWhole, 1, view);
        return;
    }
    if (arm == CurvedArm183::Field) {
        if (s.rescoring) {
            if (s.sineUsable) {
                s.RunSine();
            } else {
                s.RunField();
            }
        }
        s.DrawList(s.cmdField, static_cast<int>(s.units), view);
    } else {
        if (s.rescoring) s.RunMask();
        s.DrawList(s.cmdMask, static_cast<int>(s.units), view);
    }
}

void CurvedField179::CopyCounts(CurvedArm183 arm) {
    if (!impl_) return;
    Impl& s = *impl_;
    const bool whole = arm == CurvedArm183::Whole || s.fallback || !Usable(arm);
    // The counts change only with the drawn list: a rescoring, a whole-mesh frame, or the first frame of another arm.
    if (whole || s.rescoring || static_cast<int>(arm) != s.recordArm) s.AddRecord(static_cast<int>(arm), whole);
    ++s.submitted;
}

CurvedCounts183 CurvedField179::ReadBackLagged() {
    CurvedCounts183 c;
    if (!impl_) return c;
    Impl& s = *impl_;
    if (s.submitted <= kLag) return c;
    const std::uint64_t frame = s.submitted - 1 - kLag;
    // The newest record at or before the frame. The records are in frame order and only the last kRing are kept; at most
    // kLag records come after this frame, so the one found is still in the ring.
    std::uint64_t seq1 = 0;
    for (std::uint64_t q = s.recordCount; q > 0 && q + kRing > s.recordCount; --q) {
        if (s.recs[(q - 1) % kRing].frame <= frame) {
            seq1 = q;
            break;
        }
    }
    if (seq1 == 0) return c;
    const Impl::Rec& r = s.recs[(seq1 - 1) % kRing];
    if (r.whole) {
        c.units = s.units;
        c.triangles = s.triangles;
        return c;
    }
    if (seq1 != s.cachedSeq1) {
        std::uint32_t words[2] = { 0u, 0u };
        rlReadShaderBuffer(s.ringBuf[r.slot], words, kCountBytes, 0);
        s.cached.units = words[0];
        s.cached.triangles = words[1];
        s.cachedSeq1 = seq1;
    }
    return s.cached;
}

int CurvedField179::WidenedK() const noexcept { return impl_ ? static_cast<int>(impl_->widenedK) : 0; }

CurvedCounts183 CurvedField179::ReadBackExact(CurvedArm183 arm) {
    CurvedCounts183 c;
    if (!impl_) return c;
    Impl& s = *impl_;
    if (arm == CurvedArm183::Whole || s.fallback || !Usable(arm)) {
        c.units = s.units;
        c.triangles = s.triangles;
        return c;
    }
    const unsigned int cmd = arm == CurvedArm183::Field ? s.cmdField : s.cmdMask;
    rlReadShaderBuffer(cmd, s.readScratch.data(), static_cast<unsigned int>(s.readScratch.size() * 4), 0);
    for (std::uint32_t i = 0; i < s.units; ++i) {
        const std::uint32_t n = s.readScratch[5 * std::size_t{ i }];
        if (n == 0) continue;
        ++c.units;
        c.triangles += n / 3;
    }
    return c;
}

bool CurvedField179::LastFallback() const noexcept { return impl_ && impl_->fallback; }

std::size_t CurvedField179::ExtraBytes() const noexcept {
    if (!impl_) return 0;
    const Impl& s = *impl_;
    const std::size_t units = s.units;
    // GPU: the unit records, the two command lists, the ring of copies, the table of the field and the mask's bits.
    std::size_t bytes = units * (sizeof(UnitGpu) + kCommandBytes * 2) + 8 * (std::size_t{ kRing } + 3);  // counts: ring + 2 buffers + 1 spare
    if (s.atlasUsable) bytes += units * std::size_t{ s.atlas.D } * sizeof(std::uint32_t);
    if (s.sineUsable) bytes += SineGpuVec4Count222(s.sine.hidden) * 4 * sizeof(float);  // the sine network's GPU copy
    bytes += s.mask.bits.size() * sizeof(std::uint32_t);
    // CPU: the models (the table's source, the anchors and the weights), the scratch and the read-back buffer.
    bytes += (s.atlas.G.size() + s.atlas.H.size() + s.atlas.S.size() + s.atlas.Phi.size() + s.atlas.anchors.size() +
              s.atlas.weights.size() + s.theta.size() + s.weights.size()) * sizeof(float);
    bytes += (s.mask.anchors.size()) * sizeof(float);
    if (s.sineUsable) {
        bytes += (s.sine.W0.size() + s.sine.B0.size() + s.sine.W1.size() + s.sine.B1.size() + s.sine.W2.size() + s.sineCam.size()) *
                 sizeof(float);
    }
    bytes += s.readScratch.capacity() * sizeof(std::uint32_t) + s.xn.size() * sizeof(float);
    return bytes;
}

// ---- the held views' paths and the factory helpers ----------------------------------------------------------------

std::vector<CurvedInputs183> CurvedRecordedInputs183() {
    if (dataroot::ActiveFor("183")) {
        // A session (tools/sessions_sandbox/ideas/x183.py): its one mesh and its own files. Its plain stored mask is widened
        // at load to the k of its equal.json (the layout of that script's stages rig, train, widen).
        const std::string m = dataroot::ActiveSession().meshName;
        CurvedInputs183 in;
        in.name = m;
        in.meshRel = dataroot::ResolveMeshPath("183", "");
        in.atlasRel = "06_train/" + m + "/seed1337/atlas.x179f.bin";
        in.maskRel = "06_train/" + m + "/seed1337/mask.x179m.bin";
        in.viewsRel = "05_views/" + m + "/held.csv";
        in.equalRel = "07_check/" + m + "/equal.json";
        in.widenedK = 0;
        return { in };
    }
    return {
        CurvedInputs183{ "dragon_res1", "external/3d/dragon_res1.obj.txt", "06_train/dragon_res1/seed1337/atlas.x179f.bin",
                         "06_train/dragon_res1/seed1337/mask_wide_k3.x183m.bin", "03_tool/views/dragon_res1_held.csv", 3 },
        CurvedInputs183{ "armadillo", "external/3d/stanford/converted/armadillo.obj.txt",
                         "06_train/armadillo/seed1337/atlas.x179f.bin", "06_train/armadillo/seed1337/mask_wide_k2.x183m.bin",
                         "03_tool/views/armadillo_held.csv", 2 },
    };
}

Camera3D CurvedPathCamera183(const HeldView183& view, int frame) noexcept {
    // The winner's Axes of the pose (the true up is the right vector crossed with the forward one), then the eye turned
    // about that axis through the target by the triangle wave of frame \p frame (its MakePath).
    const V3 eye = FromRaylib(view.eye), target = FromRaylib(view.target), up = FromRaylib(view.up);
    const V3 fwd = Norm(target - eye);
    V3 r = Cross(fwd, up);
    if (Len(r) < 1.0e-6f) r = Cross(fwd, V3{ 1, 0, 0 });
    const V3 right = Norm(r);
    const V3 trueUp = Cross(right, fwd);
    const V3 moved = RotateAbout(eye, target, trueUp, PathOffsetDeg(frame, kCurvedPathFrames183, kCurvedPathAmpDeg183));
    Camera3D c{};
    c.position = Vector3{ moved.x, moved.y, moved.z };
    c.target = view.target;
    c.up = view.up;
    c.fovy = view.fovy;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

} // namespace nosp::features
