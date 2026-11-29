// Idea 222 (the small sine field) core; see include/nosp/features/SineField222.hpp. Read from idea 218's tool and export
// (read only): cpp/src/nosp_x218_sine_field.cpp (LoadSine: the header and the GPU layout), scripts/export_sine.py (the
// file format and forward), cpp/shaders/sine_score.comp (the scoring pass; below, its arithmetic as a compute shader).
#include "nosp/features/SineField222.hpp"

#include <array>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

namespace nosp::features {

namespace {

constexpr char kMagic[8] = { 'X', '2', '1', '8', 'S', 'I', 'N', '2' };
constexpr std::uint32_t kVersion = 2;
constexpr std::uint32_t kInputs = 7;
constexpr double kRhoCentre = 1.791759469228055; ///< ln 6, the centre of the log distance (export_sine.RHO_CENTRE)
constexpr std::size_t kHeaderBytes = 8 + 5 * 4 + 10 * 4; ///< magic, five uint32, ten float32
constexpr double kSelfCheckTolerance = 1.0e-9;  ///< the two readings use the same float32 numbers in double
constexpr std::size_t kMaxHidden = 64;          ///< the widest network of the scoring pass

/// Offsets (in vec4) of the parts of the GPU copy (the tool's SineLayoutOf, the shader's OFF_ constants).
struct GpuLayout {
    std::size_t wx = 0, w1 = 0, b1 = 0, w2 = 0, b2 = 0, vec4s = 0, quads = 0;
};

/// The GPU layout of width \p h: Wx H vec4, W1 H rows of H / 4 vec4, b1 H / 4, W2 H / 4, b2 one vec4.
GpuLayout LayoutOf(std::size_t h) {
    GpuLayout l;
    l.quads = h / 4;
    l.wx = 0;
    l.w1 = h;
    l.b1 = l.w1 + h * l.quads;
    l.w2 = l.b1 + l.quads;
    l.b2 = l.w2 + l.quads;
    l.vec4s = l.b2 + 1;
    return l;
}

/// The float32 numbers of a network of width \p h: W0 (h x 7), B0 (h), W1 (h x h), B1 (h), W2 (h), B2 (1).
std::size_t FloatCount(std::size_t h) {
    return h * kInputs + h + h * h + h + h + 1;
}

/// The camera part of layer 1 for camera direction \p omega and log distance \p rho: c_j = B0_j + W0_j[3:7] . [omega, rho - ln 6].
void CameraPart(const SineFile222& f, const double omega[3], double rho, double* c) noexcept {
    const std::size_t h = f.hidden;
    const double feat[4] = { omega[0], omega[1], omega[2], rho - kRhoCentre };
    for (std::size_t j = 0; j < h; ++j) {
        double acc = static_cast<double>(f.B0[j]);
        for (std::size_t i = 0; i < 4; ++i) acc += static_cast<double>(f.W0[kInputs * j + 3 + i]) * feat[i];
        c[j] = acc;
    }
}

} // namespace

std::size_t SineFileBytes222(std::uint32_t hidden) noexcept {
    return kHeaderBytes + 4 * FloatCount(hidden);
}

bool ReadSineField222(const std::string& path, SineFile222& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        error = "cannot open the sine field " + path;
        return false;
    }
    const std::vector<char> raw((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (raw.size() < kHeaderBytes) {
        error = path + ": the sine field is shorter than its header";
        return false;
    }
    if (std::memcmp(raw.data(), kMagic, sizeof kMagic) != 0) {
        error = path + ": not an idea 218 sine field (wrong magic)";
        return false;
    }
    std::uint32_t head[5];
    std::memcpy(head, raw.data() + 8, sizeof head);
    float hdr[10];
    std::memcpy(hdr, raw.data() + 28, sizeof hdr);
    if (head[0] != kVersion || (head[1] != 32u && head[1] != 64u) || head[2] != kInputs) {
        error = path + ": the sine field must be version 2, 7 inputs, two hidden layers of 32 or 64 units";
        return false;
    }
    const std::size_t h = head[1];
    if (raw.size() != SineFileBytes222(head[1])) {
        error = path + ": " + std::to_string(raw.size()) + " bytes, expected " + std::to_string(SineFileBytes222(head[1]));
        return false;
    }
    std::vector<float> all(FloatCount(h));
    std::memcpy(all.data(), raw.data() + kHeaderBytes, 4 * all.size());
    for (const float v : all) {
        if (!std::isfinite(v)) {
            error = path + ": the sine field holds a non-finite weight";
            return false;
        }
    }
    for (const float v : hdr) {
        if (!std::isfinite(v)) {
            error = path + ": the sine field header holds a non-finite value";
            return false;
        }
    }
    if (!(hdr[5] >= hdr[4])) {
        error = path + ": the sine field has an empty distance range";
        return false;
    }
    if (!(hdr[9] > 0.0f)) {
        error = path + ": the sine field has no positive radius";
        return false;
    }
    out.path = path;
    out.hidden = head[1];
    out.units = head[3];
    out.unitsCrc = head[4];
    out.w0 = hdr[0];
    out.tau = hdr[1];
    out.a = hdr[2];
    out.b0 = hdr[3];
    out.rhoMin = hdr[4];
    out.rhoMax = hdr[5];
    out.centre[0] = hdr[6];
    out.centre[1] = hdr[7];
    out.centre[2] = hdr[8];
    out.radius = hdr[9];
    std::size_t o = 0;
    out.W0.assign(all.begin() + o, all.begin() + o + h * kInputs); o += h * kInputs;
    out.B0.assign(all.begin() + o, all.begin() + o + h); o += h;
    out.W1.assign(all.begin() + o, all.begin() + o + h * h); o += h * h;
    out.B1.assign(all.begin() + o, all.begin() + o + h); o += h;
    out.W2.assign(all.begin() + o, all.begin() + o + h); o += h;
    out.B2 = all[o];
    return true;
}

bool SineMatchesFrame222(const SineFile222& f, std::uint32_t units, const float centre[3], float radius, std::string& error) {
    if (f.units != units) {
        error = "the sine field was trained for " + std::to_string(f.units) + " units, the mesh has " + std::to_string(units);
        return false;
    }
    const float tol = 1.0e-5f * std::fmax(1.0f, radius);
    if (std::fabs(f.centre[0] - centre[0]) > tol || std::fabs(f.centre[1] - centre[1]) > tol ||
        std::fabs(f.centre[2] - centre[2]) > tol || std::fabs(f.radius - radius) > tol) {
        error = "the sine field was trained for another frame (centre or radius)";
        return false;
    }
    return true;
}

std::size_t SineGpuVec4Count222(std::uint32_t hidden) noexcept {
    return LayoutOf(hidden).vec4s;
}

std::vector<float> SineGpuNet222(const SineFile222& f) {
    const std::size_t h = f.hidden;
    const GpuLayout l = LayoutOf(h);
    std::vector<float> net(4 * l.vec4s, 0.0f);
    for (std::size_t j = 0; j < h; ++j) {
        for (std::size_t i = 0; i < 3; ++i) net[4 * (l.wx + j) + i] = f.W0[kInputs * j + i];
    }
    std::memcpy(net.data() + 4 * l.w1, f.W1.data(), sizeof(float) * h * h); // row j starts at float 4 * w1 + j * h
    std::memcpy(net.data() + 4 * l.b1, f.B1.data(), sizeof(float) * h);
    std::memcpy(net.data() + 4 * l.w2, f.W2.data(), sizeof(float) * h);
    net[4 * l.b2] = f.B2;
    return net;
}

void SineCameraPart222(const SineFile222& f, const double omega[3], double rho, float* c) noexcept {
    std::array<double, kMaxHidden> d{};
    CameraPart(f, omega, rho, d.data());
    for (std::size_t j = 0; j < f.hidden; ++j) c[j] = static_cast<float>(d[j]);
}

double SineEvaluate222(const SineFile222& f, const float xn[3], const double omega[3], double rho) noexcept {
    const std::size_t h = f.hidden;
    std::array<double, kMaxHidden> c{}, h1{}, h2{};
    CameraPart(f, omega, rho, c.data());
    const double w0 = static_cast<double>(f.w0);
    for (std::size_t j = 0; j < h; ++j) {
        double cell = 0.0;
        for (std::size_t i = 0; i < 3; ++i) cell += static_cast<double>(f.W0[kInputs * j + i]) * static_cast<double>(xn[i]);
        h1[j] = std::sin(w0 * (cell + c[j]));
    }
    for (std::size_t j = 0; j < h; ++j) {
        double z = static_cast<double>(f.B1[j]);
        for (std::size_t k = 0; k < h; ++k) z += static_cast<double>(f.W1[j * h + k]) * h1[k];
        h2[j] = std::sin(w0 * z);
    }
    double o = static_cast<double>(f.B2);
    for (std::size_t j = 0; j < h; ++j) o += static_cast<double>(f.W2[j]) * h2[j];
    const double planar = omega[0] * xn[0] + omega[1] * xn[1] + omega[2] * xn[2];
    return static_cast<double>(f.a) * planar + static_cast<double>(f.b0) - o;
}

double SineEvaluateGpuLayout222(const SineFile222& f, const std::vector<float>& net, const float xn[3], const double omega[3],
                                double rho) noexcept {
    const std::size_t h = f.hidden;
    const GpuLayout l = LayoutOf(h);
    std::array<double, kMaxHidden> c{}, h1{}, h2{};
    CameraPart(f, omega, rho, c.data());
    const double w0 = static_cast<double>(f.w0);
    for (std::size_t j = 0; j < h; ++j) {
        double z = c[j];
        for (std::size_t i = 0; i < 3; ++i) z += static_cast<double>(net[4 * (l.wx + j) + i]) * static_cast<double>(xn[i]);
        h1[j] = std::sin(w0 * z);
    }
    double o = static_cast<double>(net[4 * l.b2]);
    for (std::size_t j = 0; j < h; ++j) {
        double z = static_cast<double>(net[4 * (l.b1 + j / 4) + j % 4]);
        for (std::size_t k = 0; k < h; ++k) {
            z += static_cast<double>(net[4 * (l.w1 + j * l.quads + k / 4) + k % 4]) * h1[k];
        }
        h2[j] = std::sin(w0 * z);
        o += static_cast<double>(net[4 * (l.w2 + j / 4) + j % 4]) * h2[j];
    }
    const double planar = omega[0] * xn[0] + omega[1] * xn[1] + omega[2] * xn[2];
    return static_cast<double>(f.a) * planar + static_cast<double>(f.b0) - o;
}

bool SineSelfCheck222(const SineFile222& f, std::string& error) {
    const std::vector<float> net = SineGpuNet222(f);
    const float xn[3] = { 0.25f, -0.5f, 0.125f };
    const double omega[3] = { 0.6, 0.0, 0.8 };
    const double rhos[3] = { static_cast<double>(f.rhoMin), 0.5 * (static_cast<double>(f.rhoMin) + static_cast<double>(f.rhoMax)),
                             static_cast<double>(f.rhoMax) };
    for (const double rho : rhos) {
        const double ref = SineEvaluate222(f, xn, omega, rho);
        const double got = SineEvaluateGpuLayout222(f, net, xn, omega, rho);
        if (!std::isfinite(ref) || !(std::fabs(ref - got) <= kSelfCheckTolerance * std::fmax(1.0, std::fabs(ref)))) {
            error = f.path + ": the GPU layout of the sine field does not give the reference value (" + std::to_string(got) +
                    " against " + std::to_string(ref) + ")";
            return false;
        }
    }
    return true;
}

const char* SineScoreShader222() noexcept {
    // The arithmetic of sine_score.comp; the thread index replaces gl_VertexID, and the counts buffer is score.comp's. The first
    // line after #version is the width (HIDDEN), inserted by the caller.
    return R"GLSL(#version 430
#ifndef HIDDEN
#define HIDDEN 64
#endif
layout(local_size_x = 64) in;

struct Unit {
    vec4 xn;      // normalised centroid x~ (xyz)
    uint first;   // first index
    uint count;   // index count
    uint pad0;
    uint pad1;
};

layout(std430, binding = 0) readonly buffer Units { Unit units[]; };
layout(std430, binding = 1) writeonly buffer Commands { uint cmds[]; };
layout(std430, binding = 2) readonly buffer Net { vec4 net[]; };
layout(std430, binding = 3) buffer Counts { uint counts[]; };  // [0] units drawn, [1] triangles drawn (zeroed before a pass)
#ifdef OUT_SCORES
layout(std430, binding = 4) writeonly buffer Scores { float scoreOut[]; };
#endif

uniform vec4 cv[HIDDEN / 4];   // the camera part of layer 1 (host: SineCameraPart222)
uniform vec4 om4;              // the camera direction (xyz) and the planar scalar a (w)
uniform float pb;              // the planar offset b0
uniform float w0;              // the sine frequency
uniform float tau;             // the threshold
uniform int unitCount;         // int in the port (rlgl sets int uniforms)

const uint QUADS = uint(HIDDEN / 4);               // hidden units, four at a time
const uint OFF_WX = 0u;
const uint OFF_W1 = uint(HIDDEN);                  // H rows of QUADS vec4
const uint OFF_B1 = OFF_W1 + uint(HIDDEN) * QUADS;
const uint OFF_W2 = OFF_B1 + QUADS;
const uint OFF_B2 = OFF_W2 + QUADS;

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(unitCount)) return;
    Unit u = units[i];
    vec3 x = u.xn.xyz;

    // Layer 1, four hidden units per step.
    vec4 h1[HIDDEN / 4];
    for (uint q = 0u; q < QUADS; ++q) {
        uint j = OFF_WX + 4u * q;
        vec4 z = vec4(dot(net[j].xyz, x), dot(net[j + 1u].xyz, x), dot(net[j + 2u].xyz, x), dot(net[j + 3u].xyz, x)) + cv[q];
        h1[q] = sin(w0 * z);
    }

    // Layer 2 and the output, four hidden units per step (one vector sine per four units).
    float o = net[OFF_B2].x;
    for (uint q = 0u; q < QUADS; ++q) {
        vec4 z = net[OFF_B1 + q];
        uint row = OFF_W1 + 4u * QUADS * q;          // rows 4 q .. 4 q + 3, QUADS vec4 each
        for (uint k = 0u; k < QUADS; ++k) {
            vec4 h = h1[k];
            z += vec4(dot(net[row + k], h), dot(net[row + QUADS + k], h), dot(net[row + 2u * QUADS + k], h),
                      dot(net[row + 3u * QUADS + k], h));
        }
        o += dot(net[OFF_W2 + q], sin(w0 * z));
    }

    float f = om4.w * dot(om4.xyz, x) + pb - o;
    bool keep = f >= tau;
#ifdef OUT_SCORES
    scoreOut[i] = f;
#endif
    if (keep && u.count != 0u) {
        atomicAdd(counts[0], 1u);
        atomicAdd(counts[1], u.count / 3u);
    }
    uint oo = 5u * i;
    cmds[oo] = keep ? u.count : 0u;
    cmds[oo + 1u] = 1u;
    cmds[oo + 2u] = u.first;
    cmds[oo + 3u] = 0u;
    cmds[oo + 4u] = 0u;
}
)GLSL";
}

} // namespace nosp::features
