// Idea 179 (curved occlusion field on large meshes): the field on the CPU. Header only, no OpenGL.
// The model file, the blend of the 3 nearest anchors, the closed-form coefficients, the scalar reference scorer, the
// AVX2 scorer, the half-float table and the stored-mask file. Python mirror: scripts/field_core.py (same formulas,
// same file layouts). Plan: .ignore/implementation/plan_179_curved_occlusion_large_meshes.md.
//
//   x~ = (x - c) / R      omega = (p - c) / |p - c|      rho = log(|p - c| / R)
//   f(x, p) = a (x~ . omega) + b0 + sum_k w_k cos(g_k . x~ + u_k(p)),   u_k(p) = h_k . omega + s_k rho + phi_k
//           = (a omega) . x~ + b0 + sum_k [cos(A_jk) alpha_k + sin(A_jk) (-beta_k)],  alpha = w cos u, beta = w sin u
//   drawn(x) <=> f(x, p) >= tau
//
// The coefficients of one camera ("theta", 4 + 2 D floats, what the scoring pass reads):
//   [a omega_x, a omega_y, a omega_z, b0, (alpha_0, -beta_0), (alpha_1, -beta_1), ...]
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <immintrin.h>
#include <intrin.h>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::x179 {

inline constexpr std::uint32_t kKindAtlas = 0, kKindOneSet = 1, kKindHyper = 2;
inline constexpr int kBlendAnchors = 3;
inline constexpr double kBlendEps = 1.0e-12;
inline constexpr float kShellMargin = 0.05f;  // log-distance margin of the trained shells (field_core.inside_shells)

[[noreturn]] inline void FieldFail(const std::string& what) { throw std::runtime_error(what); }

// ---- crc32 (zlib's polynomial, as Python's zlib.crc32) -------------------------------------------------------

inline std::uint32_t Crc32(const void* data, std::size_t size) {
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

// ---- half floats (IEEE binary16, round to nearest even) ------------------------------------------------------

inline std::uint16_t FloatToHalf(float f) {
    std::uint32_t x;
    std::memcpy(&x, &f, 4);
    const std::uint32_t sign = (x >> 16) & 0x8000u;
    const std::int32_t exp = static_cast<std::int32_t>((x >> 23) & 0xFFu) - 127 + 15;
    std::uint32_t man = x & 0x7FFFFFu;
    if (exp >= 31) return static_cast<std::uint16_t>(sign | 0x7C00u);  // overflow or inf (the table holds [-1, 1])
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
    if (rem > 0x1000u || (rem == 0x1000u && (half & 1u))) ++half;  // may carry into the exponent: still correct
    return static_cast<std::uint16_t>(sign | half);
}

inline float HalfToFloat(std::uint16_t h) {
    const std::uint32_t sign = (static_cast<std::uint32_t>(h) & 0x8000u) << 16;
    std::uint32_t exp = (h >> 10) & 0x1Fu, man = h & 0x3FFu, x;
    if (exp == 0) {
        if (man == 0) {
            x = sign;
        } else {
            int e = -1;
            do { ++e; man <<= 1; } while ((man & 0x400u) == 0);
            x = sign | (static_cast<std::uint32_t>(127 - 15 - e) << 23) | ((man & 0x3FFu) << 13);
        }
    } else if (exp == 31) {
        x = sign | 0x7F800000u | (man << 13);
    } else {
        x = sign | ((exp + 127 - 15) << 23) | (man << 13);
    }
    float f;
    std::memcpy(&f, &x, 4);
    return f;
}

// ---- the model file ------------------------------------------------------------------------------------------

struct FieldModel {
    std::uint32_t kind = 0, D = 0, K = 0, U = 0, layers = 0;
    float tau = 0, sigmaX = 0, sigmaOmega = 0, sigmaRho = 0, rhoWeight = 0, rhoMin = 0, rhoMax = 0;
    float centre[3] = { 0, 0, 0 };
    float radius = 1;
    std::uint64_t rffSeed = 0, unitsCrc = 0;
    std::vector<float> G, H, S, Phi;     // D x 3, D x 3, D, D
    std::vector<float> anchors;          // K x 3 eye positions (kinds 0 and 1)
    std::vector<float> weights;          // K x (D + 2): [a, b0, w...]
    std::uint32_t sizes[4] = { 0, 0, 0, 0 };  // hyper: inputs, hidden, hidden, outputs
    std::vector<float> netW[3], netB[3]; // hyper: W row-major (out x in), b (out)
    // Derived at load: the anchors as directions and log distances (structure of arrays, for the nearest search).
    std::vector<float> ax, ay, az, arho;
    mutable std::vector<float> dist;     // scratch of the nearest search (one model is used by one thread)

    [[nodiscard]] std::size_t SetSize() const { return std::size_t{ D } + 2; }
    [[nodiscard]] std::size_t ThetaSize() const { return 4 + 2 * std::size_t{ D }; }
};

struct ViewTerms {
    double omega[3] = { 0, 0, 1 };
    double rho = 0;
};

inline ViewTerms TermsOf(const float centre[3], float radius, float ex, float ey, float ez) {
    ViewTerms t;
    const double dx = double(ex) - centre[0], dy = double(ey) - centre[1], dz = double(ez) - centre[2];
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(len > 1e-12)) return t;  // a camera at the centre: omega = +Z, rho = 0
    t.omega[0] = dx / len;
    t.omega[1] = dy / len;
    t.omega[2] = dz / len;
    t.rho = std::log(len / double(radius));
    return t;
}

namespace detail {
struct Reader {
    const std::vector<char>& raw;
    std::size_t pos = 0;
    const std::string& name;
    void Raw(void* out, std::size_t n) {
        if (pos + n > raw.size()) FieldFail(name + ": truncated");
        std::memcpy(out, raw.data() + pos, n);
        pos += n;
    }
    template <typename T> T Get() { T v; Raw(&v, sizeof(T)); return v; }
    void Floats(std::vector<float>& v, std::size_t n) {
        if (n > (raw.size() - pos) / 4) FieldFail(name + ": truncated");
        v.resize(n);
        if (n != 0) Raw(v.data(), 4 * n);
    }
};
}  // namespace detail

/// The anchors of a model as directions and log distances (called by ParseField; a model built in memory calls it too).
inline void DeriveAnchors(FieldModel& m) {
    m.ax.resize(m.K); m.ay.resize(m.K); m.az.resize(m.K); m.arho.resize(m.K); m.dist.resize(m.K);
    for (std::uint32_t k = 0; k < m.K; ++k) {
        const ViewTerms t = TermsOf(m.centre, m.radius, m.anchors[3 * k], m.anchors[3 * k + 1], m.anchors[3 * k + 2]);
        m.ax[k] = static_cast<float>(t.omega[0]);
        m.ay[k] = static_cast<float>(t.omega[1]);
        m.az[k] = static_cast<float>(t.omega[2]);
        m.arho[k] = static_cast<float>(t.rho);
    }
}

inline FieldModel ParseField(const std::vector<char>& raw, const std::string& name) {
    if (raw.size() < 100 || std::memcmp(raw.data(), "X179FLD1", 8) != 0) FieldFail(name + ": not an idea 179 model file");
    std::uint32_t stored;
    std::memcpy(&stored, raw.data() + raw.size() - 4, 4);
    if (Crc32(raw.data(), raw.size() - 4) != stored) FieldFail(name + ": CRC mismatch");
    detail::Reader r{ raw, 8, name };
    FieldModel m;
    const auto version = r.Get<std::uint32_t>();
    m.kind = r.Get<std::uint32_t>();
    m.D = r.Get<std::uint32_t>();
    m.K = r.Get<std::uint32_t>();
    m.U = r.Get<std::uint32_t>();
    m.layers = r.Get<std::uint32_t>();
    m.tau = r.Get<float>();
    m.sigmaX = r.Get<float>();
    m.sigmaOmega = r.Get<float>();
    m.sigmaRho = r.Get<float>();
    m.rhoWeight = r.Get<float>();
    m.rhoMin = r.Get<float>();
    m.rhoMax = r.Get<float>();
    (void)r.Get<float>();
    r.Raw(m.centre, 12);
    m.radius = r.Get<float>();
    m.rffSeed = r.Get<std::uint64_t>();
    m.unitsCrc = r.Get<std::uint64_t>();
    if (version != 1 || m.D == 0 || m.D > 4096 || m.kind > kKindHyper || !(m.radius > 0.0f)) FieldFail(name + ": bad header");
    r.Floats(m.G, 3 * std::size_t{ m.D });
    r.Floats(m.H, 3 * std::size_t{ m.D });
    r.Floats(m.S, m.D);
    r.Floats(m.Phi, m.D);
    if (m.kind == kKindHyper) {
        if (m.layers != 3) FieldFail(name + ": a hyper model has 3 layers");
        r.Raw(m.sizes, 16);
        if (m.sizes[0] != 4 || m.sizes[3] != m.D + 2 || m.sizes[1] == 0 || m.sizes[2] == 0 || m.sizes[1] > 4096 ||
            m.sizes[2] > 4096) {
            FieldFail(name + ": bad hyper layer sizes");
        }
        for (int l = 0; l < 3; ++l) {
            r.Floats(m.netW[l], std::size_t{ m.sizes[l] } * m.sizes[l + 1]);
            r.Floats(m.netB[l], m.sizes[l + 1]);
        }
    } else {
        if (m.K == 0 || (m.kind == kKindOneSet && m.K != 1)) FieldFail(name + ": bad weight set count");
        r.Floats(m.anchors, 3 * std::size_t{ m.K });
        r.Floats(m.weights, std::size_t{ m.K } * m.SetSize());
        DeriveAnchors(m);
    }
    if (r.pos != raw.size() - 4) FieldFail(name + ": size mismatch");
    return m;
}

[[nodiscard]] inline bool InsideShells(const FieldModel& m, double rho) {
    return rho >= double(m.rhoMin) - kShellMargin && rho <= double(m.rhoMax) + kShellMargin;
}

// ---- the nearest anchors -------------------------------------------------------------------------------------

/// The n <= 3 nearest anchors of a camera and their shares (field_core.blend_weights): distance
/// |omega - omega_i|^2 + (rhoWeight (rho - rho_i))^2, ties to the lower index, share 1 / (distance + 1e-12), normalised.
/// One pass over K fills the distances (a plain float loop the compiler vectorises), a second keeps the best three.
inline int NearestAnchors(const std::vector<float>& ax, const std::vector<float>& ay, const std::vector<float>& az,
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
        while (slot > 0 && v < best[slot - 1]) { best[slot] = best[slot - 1]; at[slot] = at[slot - 1]; --slot; }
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

/// The hyper network on the CPU (float32): the reference of the tool's GPU layers, and the untimed self-check.
inline void HyperWeightsCpu(const FieldModel& m, const ViewTerms& t, float* w) {
    std::vector<float> a = { static_cast<float>(t.omega[0]), static_cast<float>(t.omega[1]), static_cast<float>(t.omega[2]),
                             static_cast<float>(t.rho) };
    for (int l = 0; l < 3; ++l) {
        const std::uint32_t in = m.sizes[l], out = m.sizes[l + 1];
        std::vector<float> b(out);
        for (std::uint32_t o = 0; o < out; ++o) {
            float s = m.netB[l][o];
            const float* row = m.netW[l].data() + std::size_t{ o } * in;
            for (std::uint32_t i = 0; i < in; ++i) s += row[i] * a[i];
            b[o] = (l < 2) ? std::max(s, 0.0f) : s;
        }
        a.swap(b);
    }
    std::memcpy(w, a.data(), 4 * m.SetSize());
}

/// The weight row [a, b0, w...] of a camera: the blend of the nearest anchors, the single set, or (CPU reference
/// only) the network. No allocation for kinds 0 and 1.
inline void WeightsFor(const FieldModel& m, const ViewTerms& t, float* w) {
    const std::size_t n = m.SetSize();
    if (m.kind == kKindOneSet) {
        std::memcpy(w, m.weights.data(), 4 * n);
    } else if (m.kind == kKindAtlas) {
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
    } else {
        HyperWeightsCpu(m, t, w);
    }
}

[[nodiscard]] inline bool CpuHasAvx2Fma();

/// theta of a camera from its weight row, in closed form (D sin and D cos). No allocation. With AVX2 the sines and
/// cosines are taken four at a time in double (the compiler's vector maths): the same values to the last few bits of a
/// double, long before the float they are stored as. The scalar loop is the fallback and finishes a D that is not a
/// multiple of four.
inline void Coefficients(const FieldModel& m, const float* w, const ViewTerms& t, float* theta) {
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

/// f of one normalised point without the factorisation, in double (idea 27's EvaluateDirect): the parity reference.
inline double EvalDirect(const FieldModel& m, const float* w, const ViewTerms& t, const float xn[3]) {
    double acc = 0.0;
    for (std::size_t k = 0; k < m.D; ++k) {
        const double arg = double(m.G[3 * k]) * xn[0] + double(m.G[3 * k + 1]) * xn[1] + double(m.G[3 * k + 2]) * xn[2] +
                           double(m.H[3 * k]) * t.omega[0] + double(m.H[3 * k + 1]) * t.omega[1] +
                           double(m.H[3 * k + 2]) * t.omega[2] + double(m.S[k]) * t.rho + double(m.Phi[k]);
        acc += double(w[2 + k]) * std::cos(arg);
    }
    const double eta = xn[0] * t.omega[0] + xn[1] * t.omega[1] + xn[2] * t.omega[2];
    return double(w[0]) * eta + double(w[1]) + acc;
}

// ---- the static table of a mesh ------------------------------------------------------------------------------

/// The table of a mesh for a model: per unit and feature one u32, cos(A) as a half in the low 16 bits and sin(A) in
/// the high 16 bits (GLSL unpackHalf2x16 -> vec2(cos, sin)). U x D words.
inline std::vector<std::uint32_t> BuildHalfTable(const FieldModel& m, const std::vector<float>& xn /* U x 3 */) {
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

/// The same table decoded to float32, interleaved as the scoring pass reads it: per unit (cos_0, sin_0, cos_1, ...).
/// The values are the half values exactly, so a CPU scorer on it mirrors the GPU pass.
inline std::vector<float> DecodeHalfTable(const std::vector<std::uint32_t>& tab) {
    std::vector<float> out(2 * tab.size());
    for (std::size_t i = 0; i < tab.size(); ++i) {
        out[2 * i] = HalfToFloat(static_cast<std::uint16_t>(tab[i] & 0xFFFFu));
        out[2 * i + 1] = HalfToFloat(static_cast<std::uint16_t>(tab[i] >> 16));
    }
    return out;
}

/// The scalar reference scorer: the order of operations of score.comp (float32, one running sum).
inline void ScoreUnitsScalar(const float* table /* U x 2 D, interleaved */, const float* xn /* U x 3 */, std::size_t U,
                             std::size_t D, const float* theta, float* out) {
    for (std::size_t j = 0; j < U; ++j) {
        const float* row = table + j * 2 * D;
        float acc = (xn[3 * j] * theta[0] + xn[3 * j + 1] * theta[1] + xn[3 * j + 2] * theta[2]) + theta[3];
        for (std::size_t k = 0; k < D; ++k) acc += row[2 * k] * theta[4 + 2 * k] + row[2 * k + 1] * theta[5 + 2 * k];
        out[j] = acc;
    }
}

[[nodiscard]] inline bool CpuHasAvx2Fma() {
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

/// The AVX2 scorer of the reported arm field_cpu: one dot product of length 2 D per unit (the row and theta's pairs are
/// laid out the same way), four running sums. D must be a multiple of 16 for the fast path; else the scalar scorer runs.
inline void ScoreUnitsAvx2(const float* table, const float* xn, std::size_t U, std::size_t D, const float* theta,
                           float* out) {
    const std::size_t n = 2 * D;
    if (n % 32 != 0) { ScoreUnitsScalar(table, xn, U, D, theta, out); return; }
    const float* coef = theta + 4;
    for (std::size_t j = 0; j < U; ++j) {
        const float* row = table + j * n;
        __m256 s0 = _mm256_setzero_ps(), s1 = _mm256_setzero_ps(), s2 = _mm256_setzero_ps(), s3 = _mm256_setzero_ps();
        for (std::size_t i = 0; i < n; i += 32) {
            s0 = _mm256_fmadd_ps(_mm256_loadu_ps(row + i), _mm256_loadu_ps(coef + i), s0);
            s1 = _mm256_fmadd_ps(_mm256_loadu_ps(row + i + 8), _mm256_loadu_ps(coef + i + 8), s1);
            s2 = _mm256_fmadd_ps(_mm256_loadu_ps(row + i + 16), _mm256_loadu_ps(coef + i + 16), s2);
            s3 = _mm256_fmadd_ps(_mm256_loadu_ps(row + i + 24), _mm256_loadu_ps(coef + i + 24), s3);
        }
        const __m256 s = _mm256_add_ps(_mm256_add_ps(s0, s1), _mm256_add_ps(s2, s3));
        __m128 q = _mm_add_ps(_mm256_castps256_ps128(s), _mm256_extractf128_ps(s, 1));
        q = _mm_add_ps(q, _mm_movehl_ps(q, q));
        q = _mm_add_ss(q, _mm_shuffle_ps(q, q, 1));
        out[j] = _mm_cvtss_f32(q) + (xn[3 * j] * theta[0] + xn[3 * j + 1] * theta[1] + xn[3 * j + 2] * theta[2]) + theta[3];
    }
}

// ---- the stored-mask file (the nearest-view mask, the table stand-in for the dragons) ------------------------

struct MaskFile {
    std::uint32_t K = 0, U = 0, words = 0;
    float centre[3] = { 0, 0, 0 };
    float radius = 1, rhoWeight = 0;
    std::vector<float> anchors;        // K x 3
    std::vector<std::uint32_t> bits;   // K x words, bit u of row k = draw unit u
    std::vector<float> ax, ay, az, arho;
    mutable std::vector<float> dist;
};

inline void DeriveMaskAnchors(MaskFile& m) {
    m.ax.resize(m.K); m.ay.resize(m.K); m.az.resize(m.K); m.arho.resize(m.K); m.dist.resize(m.K);
    for (std::uint32_t k = 0; k < m.K; ++k) {
        const ViewTerms t = TermsOf(m.centre, m.radius, m.anchors[3 * k], m.anchors[3 * k + 1], m.anchors[3 * k + 2]);
        m.ax[k] = static_cast<float>(t.omega[0]);
        m.ay[k] = static_cast<float>(t.omega[1]);
        m.az[k] = static_cast<float>(t.omega[2]);
        m.arho[k] = static_cast<float>(t.rho);
    }
}

inline MaskFile ParseMask(const std::vector<char>& raw, const std::string& name) {
    if (raw.size() < 60 || std::memcmp(raw.data(), "X179MSK1", 8) != 0) FieldFail(name + ": not an idea 179 mask file");
    std::uint32_t stored;
    std::memcpy(&stored, raw.data() + raw.size() - 4, 4);
    if (Crc32(raw.data(), raw.size() - 4) != stored) FieldFail(name + ": CRC mismatch");
    detail::Reader r{ raw, 8, name };
    MaskFile m;
    m.K = r.Get<std::uint32_t>();
    m.U = r.Get<std::uint32_t>();
    m.words = r.Get<std::uint32_t>();
    (void)r.Get<std::uint32_t>();
    r.Raw(m.centre, 12);
    m.radius = r.Get<float>();
    m.rhoWeight = r.Get<float>();
    for (int i = 0; i < 3; ++i) (void)r.Get<float>();
    if (m.K == 0 || m.U == 0 || m.words != (m.U + 31) / 32 || !(m.radius > 0.0f)) FieldFail(name + ": bad mask header");
    r.Floats(m.anchors, 3 * std::size_t{ m.K });
    const std::size_t n = std::size_t{ m.K } * m.words;
    if (n > (raw.size() - r.pos) / 4) FieldFail(name + ": truncated");
    m.bits.resize(n);
    r.Raw(m.bits.data(), 4 * n);
    if (r.pos != raw.size() - 4) FieldFail(name + ": size mismatch");
    DeriveMaskAnchors(m);
    return m;
}

[[nodiscard]] inline std::uint32_t NearestMaskRow(const MaskFile& m, const ViewTerms& t) {
    std::uint32_t idx[kBlendAnchors];
    double lam[kBlendAnchors];
    NearestAnchors(m.ax, m.ay, m.az, m.arho, m.dist, m.rhoWeight, t, idx, lam);
    return idx[0];
}

}  // namespace nosp::x179
