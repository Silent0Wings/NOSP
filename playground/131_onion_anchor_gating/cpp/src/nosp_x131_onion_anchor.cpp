// Idea 131 - onion anchor gating: the replay tool. 2026-11-18 (owner's rule: live inference runs on the GPU and its answer
// stays there): the RUN-TIME path is on the GPU. The host network is evaluated by compute shaders (weights in a storage
// buffer, one pass per layer, all rows of a pose as one batch: idea 106's 256 tile rows), the decode (threshold, argmax, tree
// walk) is a compute pass, the anchors' envelopes and stored answers live in GPU buffers, and the envelope test and the
// hit / miss choice are a compute pass that writes the INDIRECT dispatch arguments of the network passes (no work on a hit).
// The served answer stays on the GPU: the arm's state buffer says whether it is the arm's live answer buffer or the anchor's
// row of the store. The timed path reads nothing back and uses no ONNX Runtime; the every-frame arms run the same passes.
//
// Time of one decision (gated): a window sends `inner` decisions of one frame of one arm and ends with glFinish; the wall time
// of the window, less the window overhead (the median of kEmptyWindows windows that send nothing but the same two finishes,
// measured once per job before the timed rounds), divided by `inner`. Arms are interleaved by a seeded order. The lookup
// alone is timed in its own window (reported, same correction). The GPU's GL_TIME_ELAPSED is taken in a SEPARATE window after
// the gated one, so the timer query is not inside the wall time.
// After the timed rounds an UNTIMED verification pass reads every arm's state and served answer back, per frame: the GPU
// decision against the Python replay's rule (LocateFast / ServesFast below), the answer against the every-frame arm's and
// against the build stages' answers (--ref, the flow's torch-on-GPU answers, magic X131REF1). Differences are counted and
// written, never hidden.
//
// The lookup rule (2026-11-16): build-time constants from the envelope file (X131ENV2, scripts/onion_anchor_core.py
// lookup_tables): squared shell cuts, dot products without the division, squared radii, cos(beta), sector edge vectors. The
// GPU pass runs the same operations in double precision; LocateReference / ServesReference stay for --self-check.
//
// Inputs (binary, little-endian, written by scripts/run_flow.py):
//   --net N        the network's layers (magic "X131NET1", see ReadNet), read by the flow from the host's ONNX file
//   --features F   frames x rows x in_dim float32: the network's feature rows for each frame (path-major), uploaded once
//   --poses P      frames x 6 float64: position (x, y, z) and view direction (x, y, z) of each frame, uploaded once
//   --answers A    the anchors' stored answers (magic "X131ANS1"), needed by the anchors / nearest arms
//   --ref R        optional: the build stages' every-frame answers (GPU, torch; magic "X131REF1"), for the untimed check
//   --tree T       a tree file (magic "X131TRE1") for --decode tree:<tau>, see ReadTree
// Arms: --arm name=every | name=anchors:<env> | name=nearest:<env> | name=fixed:<K>. The file of an arm is named after the colon.
// Decode: argmax (rows must be 1) | threshold:<tau> (answer = out >= tau, rows*out_dim cells) | tree:<tau> with --tree
//   (the drawn mask: a group is drawn when the walk keeps it or it is not removable). tau is compared before the final
//   Sigmoid, as logit(tau).
// --repeats 0 runs the verification pass only (no timing).
// Outputs: <out>_frames.csv (settings header, then one row per frame and arm) and <out>_phases.csv (p50 / p95 / p99).
// --self-check checks the engine's ConformalLowerBound (src/neural/AnisotropicRadiusMap.cpp, compiled by path), FNV-1a, the
// tree decode, the fast lookup against the reference rule, and the GPU path against the plain C++ path on small networks.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <GL/gl.h>

#include "nosp/neural/AnisotropicRadiusMap.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <optional>
#include <random>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

// Hybrid-graphics hints: the driver reads them when the exe starts and gives the discrete GPU.
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

constexpr int kBins = 16;
constexpr int kDirs = 32;
constexpr int kEdges = 8;
constexpr int kHalfBins = kBins / 2;
constexpr int kEmptyWindows = 200;   // windows that send nothing (the window overhead, median)
constexpr double kPi = 3.14159265358979323846;
constexpr std::uint64_t kFnvOffset = 0xcbf29ce484222325ULL;
constexpr std::uint64_t kFnvPrime = 0x100000001b3ULL;

std::uint64_t Fnv1a(const std::uint8_t* p, std::size_t n) {
    std::uint64_t h = kFnvOffset;
    for (std::size_t i = 0; i < n; ++i) {
        h ^= p[i];
        h *= kFnvPrime;
    }
    return h;
}

std::vector<std::uint8_t> ReadBytes(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    return std::vector<std::uint8_t>(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
}

class Cursor {
public:
    explicit Cursor(const std::vector<std::uint8_t>& b) : b_(b) {}
    template <typename T>
    void Take(std::size_t n, std::vector<T>& out) {
        const std::size_t bytes = n * sizeof(T);
        if (off_ + bytes > b_.size()) throw std::runtime_error("file is shorter than its header says");
        out.resize(n);
        if (bytes) std::memcpy(out.data(), b_.data() + off_, bytes);
        off_ += bytes;
    }
    void Magic(const char* m) {
        const std::size_t n = std::strlen(m);
        if (b_.size() < off_ + n || std::memcmp(b_.data() + off_, m, n) != 0) throw std::runtime_error("bad magic");
        off_ += n;
    }
    bool AtEnd() const { return off_ == b_.size(); }
private:
    const std::vector<std::uint8_t>& b_;
    std::size_t off_ = 0;
};

// Envelope file, written by scripts/run_flow.py (struct layout, little-endian):
//   char[8] "X131ENV2"; u32 A (anchors), u32 S (shells), u32 32 (directions), u32 16 (bins);
//   f64 centre[3], f64 r0; f64 shells[S]; f64 dirs[32][3]; f64 apos[A][3]; f64 aview[A][3];
//   f64 r[A][16]; f64 beta[A][16]; u8 cal[A][16]; u64 hash[A] (FNV-1a of the anchor's stored answer);
//   then the lookup constants (onion_anchor_core.lookup_tables): f64 cut2[S-1]; f64 aunit[A][3]; f64 r2[A][16];
//   f64 cosb[A][16]; f64 edges[8][2].
struct Envelope {
    std::uint32_t A = 0;
    double centre[3] = {0, 0, 0};
    double r0 = 1.0;
    std::vector<double> shells, dirs, apos, aview, r, beta;
    std::vector<std::uint8_t> cal;
    std::vector<std::uint64_t> hash;
    std::vector<double> cut2, aunit, r2, cosb, edges;
};

Envelope ReadEnvelope(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X131ENV2");
    std::vector<std::uint32_t> hdr;
    c.Take(4, hdr);
    if (hdr[2] != kDirs || hdr[3] != kBins) throw std::runtime_error("envelope file: directions or bins differ");
    if (hdr[1] < 1) throw std::runtime_error("envelope file: no shell");
    Envelope e;
    e.A = hdr[0];
    std::vector<double> head;
    c.Take(4, head);
    std::memcpy(e.centre, head.data(), 3 * sizeof(double));
    e.r0 = head[3];
    c.Take(hdr[1], e.shells);
    c.Take(kDirs * 3, e.dirs);
    c.Take(e.A * 3, e.apos);
    c.Take(e.A * 3, e.aview);
    c.Take(e.A * kBins, e.r);
    c.Take(e.A * kBins, e.beta);
    c.Take(e.A * kBins, e.cal);
    c.Take(e.A, e.hash);
    c.Take(hdr[1] - 1, e.cut2);
    c.Take(e.A * 3, e.aunit);
    c.Take(e.A * kBins, e.r2);
    c.Take(e.A * kBins, e.cosb);
    c.Take(kEdges * 2, e.edges);
    if (!c.AtEnd()) throw std::runtime_error("envelope file: trailing bytes");
    if (!(e.r0 > 0.0)) throw std::runtime_error("envelope file: R0 must be positive");
    if (e.A != hdr[1] * kDirs) throw std::runtime_error("envelope file: anchors must be shells x 32");
    for (std::size_t s = 1; s < e.cut2.size(); ++s)
        if (!(e.cut2[s] > e.cut2[s - 1])) throw std::runtime_error("envelope file: shell cuts must increase");
    return e;
}

// Tree file (magic "X131TRE1"): u32 N (nodes), u32 G (groups); i32 left[N]; i32 right[N]; i32 group[N]; u8 removable[G].
struct Tree {
    std::vector<std::int32_t> left, right, group;
    std::vector<std::uint8_t> removable;
};

Tree ReadTree(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X131TRE1");
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    Tree t;
    c.Take(hdr[0], t.left);
    c.Take(hdr[0], t.right);
    c.Take(hdr[0], t.group);
    c.Take(hdr[1], t.removable);
    return t;
}

// ---- reference rule (the original one: log, division, acos, atan2); --self-check only ----------------------------------

int AzimuthBinReference(const double* d) {
    const double az = std::atan2(d[2], d[0]);
    int b = static_cast<int>(std::floor((az + kPi) / (2.0 * kPi) * kBins)) % kBins;
    return b < 0 ? b + kBins : b;
}

int LocateReference(const Envelope& e, const double* p) {
    const double v0 = p[0] - e.centre[0], v1 = p[1] - e.centre[1], v2 = p[2] - e.centre[2];
    const double d = std::sqrt(v0 * v0 + v1 * v1 + v2 * v2);
    if (!(d > 0.0)) return -1;
    std::size_t shell = 0;
    double best = std::numeric_limits<double>::infinity();
    const double ld = std::log(d / e.r0);
    for (std::size_t s = 0; s < e.shells.size(); ++s) {
        const double diff = std::fabs(std::log(e.shells[s]) - ld);
        if (diff < best) {
            best = diff;
            shell = s;
        }
    }
    int cell = 0;
    double bestDot = -std::numeric_limits<double>::infinity();
    for (int k = 0; k < kDirs; ++k) {
        const double dot = (v0 * e.dirs[k * 3] + v1 * e.dirs[k * 3 + 1] + v2 * e.dirs[k * 3 + 2]) / d;
        if (dot > bestDot) {
            bestDot = dot;
            cell = k;
        }
    }
    return static_cast<int>(shell) * kDirs + cell;
}

bool ServesReference(const Envelope& e, int a, const double* p, const double* v) {
    const double* ap = &e.apos[static_cast<std::size_t>(a) * 3];
    const double* av = &e.aview[static_cast<std::size_t>(a) * 3];
    const double disp[3] = {p[0] - ap[0], p[1] - ap[1], p[2] - ap[2]};
    const double dist = std::sqrt(disp[0] * disp[0] + disp[1] * disp[1] + disp[2] * disp[2]) / e.r0;
    const double nv = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    const double na = std::sqrt(av[0] * av[0] + av[1] * av[1] + av[2] * av[2]);
    double c = (v[0] * av[0] + v[1] * av[1] + v[2] * av[2]) / std::max(nv * na, 1e-12);
    c = std::min(1.0, std::max(-1.0, c));
    const double angle = std::acos(c) * 180.0 / kPi;
    const int bin = AzimuthBinReference(disp);
    const std::size_t idx = static_cast<std::size_t>(a) * kBins + static_cast<std::size_t>(bin);
    return e.cal[idx] != 0 && dist <= e.r[idx] && angle <= e.beta[idx];
}

// ---- fast rule (the CPU side of the checks; the GPU lookup pass runs the same operations); onion_anchor_core.py locate_fast -----------------

// The sector of phi = angle of (-x, -z) in [0, 2 pi), counted against the edge vectors (onion_anchor_core.azimuth_bin_fast).
inline int AzimuthBinFast(double x, double z, const double* edges) {
    double wx = -x, wz = -z;
    if (wx == 0.0 && wz == 0.0) return kHalfBins;
    int base = 0;
    if (!(wz > 0.0 || (wz == 0.0 && wx > 0.0))) {
        wx = -wx;
        wz = -wz;
        base = kHalfBins;
    }
    int count = 0;
    for (int k = 1; k < kHalfBins; ++k)
        if (edges[k * 2] * wz - edges[k * 2 + 1] * wx >= 0.0) ++count;
    return base + count;
}

// The anchor of a pose: the first shell whose squared cut is >= the squared distance (else the outer one), then the direction
// of largest dot product (first on ties). -1 at the centre.
inline int LocateFast(const Envelope& e, const double* p) {
    const double v0 = p[0] - e.centre[0], v1 = p[1] - e.centre[1], v2 = p[2] - e.centre[2];
    const double d2 = v0 * v0 + v1 * v1 + v2 * v2;
    if (!(d2 > 0.0)) return -1;
    const std::size_t cuts = e.cut2.size();
    std::size_t shell = cuts;
    for (std::size_t s = 0; s < cuts; ++s) {
        if (d2 <= e.cut2[s]) {
            shell = s;
            break;
        }
    }
    int cell = 0;
    double best = -std::numeric_limits<double>::infinity();
    const double* dr = e.dirs.data();
    for (int k = 0; k < kDirs; ++k) {
        const double dot = v0 * dr[k * 3] + v1 * dr[k * 3 + 1] + v2 * dr[k * 3 + 2];
        if (dot > best) {
            best = dot;
            cell = k;
        }
    }
    return static_cast<int>(shell) * kDirs + cell;
}

inline bool ServesFast(const Envelope& e, int a, const double* p, const double* v) {
    const std::size_t a3 = static_cast<std::size_t>(a) * 3;
    const double d0 = p[0] - e.apos[a3], d1 = p[1] - e.apos[a3 + 1], d2 = p[2] - e.apos[a3 + 2];
    const double dist2 = d0 * d0 + d1 * d1 + d2 * d2;
    const int b = AzimuthBinFast(d0, d2, e.edges.data());
    const std::size_t idx = static_cast<std::size_t>(a) * kBins + static_cast<std::size_t>(b);
    if (!e.cal[idx] || !(dist2 <= e.r2[idx])) return false;
    const double dot = v[0] * e.aunit[a3] + v[1] * e.aunit[a3 + 1] + v[2] * e.aunit[a3 + 2];
    const double nv = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    const double cb = e.cosb[idx];
    if (!(nv > 0.0)) return cb <= 0.0;
    return dot >= cb * nv;
}

enum class Decode { Argmax, Threshold, Tree };

struct Decoder {
    Decode kind = Decode::Argmax;
    float tau = 0.0f;
    int rows = 1;
    int outDim = 0;
    int width = 1;
    const Tree* tree = nullptr;
};

// The C++ decode (untimed: the self-check's CPU side). Writes the answer bytes of one frame (width bytes) from the network
// values (rows * outDim floats). kept and stack are preallocated by the caller.
void DecodeInto(const Decoder& d, const float* out, std::uint8_t* answer, std::vector<std::uint8_t>& kept,
                std::vector<std::int32_t>& stack) {
    if (d.kind == Decode::Argmax) {
        int best = 0;
        for (int i = 1; i < d.outDim; ++i)
            if (out[i] > out[best]) best = i;
        answer[0] = static_cast<std::uint8_t>(best);
        return;
    }
    if (d.kind == Decode::Threshold) {
        for (int i = 0; i < d.width; ++i) answer[i] = out[i] >= d.tau ? 1 : 0;
        return;
    }
    // Tree: a node with output < tau drops its subtree; a leaf with output >= tau keeps its group. The answer is the drawn
    // mask of idea 100's draw: kept, or not removable (2026-11-16; it was kept and not removable).
    const Tree& t = *d.tree;
    std::fill(kept.begin(), kept.end(), std::uint8_t{0});
    std::size_t top = 0;
    stack[top++] = 0;
    while (top > 0) {
        const std::int32_t n = stack[--top];
        if (out[n] < d.tau) continue;
        if (t.left[n] < 0) {
            kept[static_cast<std::size_t>(t.group[n])] = 1;
        } else {
            stack[top++] = t.left[n];
            stack[top++] = t.right[n];
        }
    }
    for (int g = 0; g < d.width; ++g) answer[g] = (kept[g] || !t.removable[g]) ? 1 : 0;
}

struct Arm {
    std::string name;
    std::string kind;          // every | anchors | nearest | fixed
    int fixedK = 0;
    std::optional<Envelope> env;
};

bool IsOnion(const Arm& a) { return a.kind == "anchors" || a.kind == "nearest"; }

// ---- the network (file "X131NET1", written by scripts/onion_anchor_core.py pack_network) -------------------------------------
//   char[8] "X131NET1"; u32 L (layers), u32 sigmoid (1: the ONNX graph ends in a Sigmoid); u32 in[L], out[L] interleaved
//   (in0, out0, in1, out1, ...); then per layer f32 W[out][in] (row-major) and f32 b[out]. Hidden layers are ReLU.
struct Net {
    std::vector<int> in, out;
    std::vector<std::vector<float>> w, b;
    bool sigmoid = false;
    int Layers() const { return static_cast<int>(in.size()); }
    int Widest() const {
        int m = 1;
        for (int v : out) m = std::max(m, v);
        return m;
    }
};

Net ReadNet(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X131NET1");
    std::vector<std::uint32_t> hdr, dims;
    c.Take(2, hdr);
    if (hdr[0] < 1 || hdr[0] > 15) throw std::runtime_error("network file: 1 to 15 layers expected");
    c.Take(static_cast<std::size_t>(hdr[0]) * 2, dims);
    Net n;
    n.sigmoid = hdr[1] != 0;
    for (std::uint32_t l = 0; l < hdr[0]; ++l) {
        n.in.push_back(static_cast<int>(dims[l * 2]));
        n.out.push_back(static_cast<int>(dims[l * 2 + 1]));
        if (n.in[l] < 1 || n.out[l] < 1) throw std::runtime_error("network file: empty layer");
        if (l > 0 && n.in[l] != n.out[l - 1]) throw std::runtime_error("network file: layer widths do not chain");
    }
    for (int l = 0; l < n.Layers(); ++l) {
        n.w.emplace_back();
        n.b.emplace_back();
        c.Take(static_cast<std::size_t>(n.in[l]) * n.out[l], n.w.back());
        c.Take(static_cast<std::size_t>(n.out[l]), n.b.back());
    }
    if (!c.AtEnd()) throw std::runtime_error("network file: trailing bytes");
    return n;
}

// A byte table file: char[8] magic; u32 count, u32 width; u8[count][width]. "X131ANS1": the anchors' stored answers;
// "X131REF1": the CPU path's every-frame answers (ONNX Runtime, written by the flow), for the untimed answer check.
struct ByteTable {
    std::uint32_t count = 0, width = 0;
    std::vector<std::uint8_t> bytes;
};

ByteTable ReadByteTable(const std::string& path, const char* magic) {
    const auto raw = ReadBytes(path);
    Cursor c(raw);
    c.Magic(magic);
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    ByteTable t;
    t.count = hdr[0];
    t.width = hdr[1];
    c.Take(static_cast<std::size_t>(t.count) * t.width, t.bytes);
    if (!c.AtEnd()) throw std::runtime_error(std::string(magic) + " file: trailing bytes");
    return t;
}

// The decision threshold on the value BEFORE the final Sigmoid: logit(tau) in double, so the GPU never evaluates a sigmoid.
float CutOf(const Net& net, float tau) {
    if (!net.sigmoid) return tau;
    const double t = static_cast<double>(tau);
    if (!(t > 0.0)) return -std::numeric_limits<float>::infinity();
    if (!(t < 1.0)) return std::numeric_limits<float>::infinity();
    return static_cast<float>(std::log(t / (1.0 - t)));
}

// The plain C++ forward (FP32, the layer's sums in index order): the value before the final Sigmoid. Untimed: the self-check's
// CPU side. out: rows * outDim floats.
void CpuLogits(const Net& net, const float* x, int rows, std::vector<float>& out) {
    std::vector<float> cur(x, x + static_cast<std::size_t>(rows) * net.in[0]), next;
    for (int l = 0; l < net.Layers(); ++l) {
        next.assign(static_cast<std::size_t>(rows) * net.out[l], 0.0f);
        for (int r = 0; r < rows; ++r) {
            for (int j = 0; j < net.out[l]; ++j) {
                float acc = net.b[l][static_cast<std::size_t>(j)];
                const float* wr = &net.w[l][static_cast<std::size_t>(j) * net.in[l]];
                const float* xr = &cur[static_cast<std::size_t>(r) * net.in[l]];
                for (int i = 0; i < net.in[l]; ++i) acc += wr[i] * xr[i];
                next[static_cast<std::size_t>(r) * net.out[l] + j] = (l + 1 < net.Layers()) ? std::max(acc, 0.0f) : acc;
            }
        }
        cur.swap(next);
    }
    out = cur;
}

// ---- OpenGL 4.3: a hidden window's context (WGL), the entry points, the compute programs ------------------------------------

using GLchar = char;
using GLsizeiptr = std::ptrdiff_t;
using GLintptr = std::ptrdiff_t;
using GLuint64 = std::uint64_t;
constexpr GLenum kComputeShader = 0x91B9, kCompileStatus = 0x8B81, kLinkStatus = 0x8B82, kInfoLogLength = 0x8B84;
constexpr GLenum kShaderStorageBuffer = 0x90D2, kDispatchIndirectBuffer = 0x90EE, kDynamicCopy = 0x88EA, kStaticDraw = 0x88E4;
constexpr GLenum kTimeElapsed = 0x88BF, kQueryResult = 0x8866, kMajorVersion = 0x821B, kMinorVersion = 0x821C;
constexpr GLbitfield kStorageBarrier = 0x00002000, kCommandBarrier = 0x00000040;

struct Gl {
    GLuint(APIENTRY* CreateShader)(GLenum) = nullptr;
    void(APIENTRY* DeleteShader)(GLuint) = nullptr;
    void(APIENTRY* ShaderSource)(GLuint, GLsizei, const GLchar* const*, const GLint*) = nullptr;
    void(APIENTRY* CompileShader)(GLuint) = nullptr;
    void(APIENTRY* GetShaderiv)(GLuint, GLenum, GLint*) = nullptr;
    void(APIENTRY* GetShaderInfoLog)(GLuint, GLsizei, GLsizei*, GLchar*) = nullptr;
    GLuint(APIENTRY* CreateProgram)() = nullptr;
    void(APIENTRY* AttachShader)(GLuint, GLuint) = nullptr;
    void(APIENTRY* LinkProgram)(GLuint) = nullptr;
    void(APIENTRY* GetProgramiv)(GLuint, GLenum, GLint*) = nullptr;
    void(APIENTRY* GetProgramInfoLog)(GLuint, GLsizei, GLsizei*, GLchar*) = nullptr;
    void(APIENTRY* UseProgram)(GLuint) = nullptr;
    GLint(APIENTRY* GetUniformLocation)(GLuint, const GLchar*) = nullptr;
    void(APIENTRY* Uniform1ui)(GLint, GLuint) = nullptr;
    void(APIENTRY* Uniform1uiv)(GLint, GLsizei, const GLuint*) = nullptr;
    void(APIENTRY* Uniform1f)(GLint, GLfloat) = nullptr;
    void(APIENTRY* GenBuffers)(GLsizei, GLuint*) = nullptr;
    void(APIENTRY* BindBuffer)(GLenum, GLuint) = nullptr;
    void(APIENTRY* BufferData)(GLenum, GLsizeiptr, const void*, GLenum) = nullptr;
    void(APIENTRY* GetBufferSubData)(GLenum, GLintptr, GLsizeiptr, void*) = nullptr;
    void(APIENTRY* BindBufferBase)(GLenum, GLuint, GLuint) = nullptr;
    void(APIENTRY* DispatchCompute)(GLuint, GLuint, GLuint) = nullptr;
    void(APIENTRY* DispatchComputeIndirect)(GLintptr) = nullptr;
    void(APIENTRY* MemoryBarrier)(GLbitfield) = nullptr;
    void(APIENTRY* GenQueries)(GLsizei, GLuint*) = nullptr;
    void(APIENTRY* BeginQuery)(GLenum, GLuint) = nullptr;
    void(APIENTRY* EndQuery)(GLenum) = nullptr;
    void(APIENTRY* GetQueryObjectui64v)(GLuint, GLenum, GLuint64*) = nullptr;
};

template <typename T>
void LoadGl(T& fn, const char* name) {
    fn = reinterpret_cast<T>(wglGetProcAddress(name));
    if (!fn) throw std::runtime_error(std::string("GL entry point missing: ") + name);
}

// A hidden window with an OpenGL 4.3 core context (nothing is drawn or shown). Throws when the driver gives less than 4.3.
class GlContext {
public:
    GlContext() {
        WNDCLASSA wc{};
        wc.style = CS_OWNDC;
        wc.lpfnWndProc = DefWindowProcA;
        wc.hInstance = GetModuleHandleA(nullptr);
        wc.lpszClassName = "nosp_x131_gl";
        RegisterClassA(&wc);
        hwnd_ = CreateWindowExA(0, wc.lpszClassName, "x131", WS_OVERLAPPEDWINDOW, 0, 0, 16, 16, nullptr, nullptr, wc.hInstance,
                                nullptr);
        if (!hwnd_) throw std::runtime_error("cannot create the hidden window");
        hdc_ = GetDC(hwnd_);
        PIXELFORMATDESCRIPTOR pfd{};
        pfd.nSize = sizeof(pfd);
        pfd.nVersion = 1;
        pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
        pfd.iPixelType = PFD_TYPE_RGBA;
        pfd.cColorBits = 32;
        const int pf = ChoosePixelFormat(hdc_, &pfd);
        if (pf == 0 || !SetPixelFormat(hdc_, pf, &pfd)) throw std::runtime_error("no OpenGL pixel format");
        const HGLRC legacy = wglCreateContext(hdc_);
        if (!legacy || !wglMakeCurrent(hdc_, legacy)) throw std::runtime_error("cannot create an OpenGL context");
        using CreateAttribs = HGLRC(WINAPI*)(HDC, HGLRC, const int*);
        const auto create = reinterpret_cast<CreateAttribs>(wglGetProcAddress("wglCreateContextAttribsARB"));
        if (!create) throw std::runtime_error("wglCreateContextAttribsARB is missing");
        const int attribs[] = {0x2091, 4, 0x2092, 3, 0x9126, 0x00000001, 0};   // major 4, minor 3, core profile
        rc_ = create(hdc_, nullptr, attribs);
        if (!rc_ || !wglMakeCurrent(hdc_, rc_)) throw std::runtime_error("the driver gave no OpenGL 4.3 core context");
        wglDeleteContext(legacy);
        glGetIntegerv(kMajorVersion, &major);
        glGetIntegerv(kMinorVersion, &minor);
        if (major < 4 || (major == 4 && minor < 3)) throw std::runtime_error("OpenGL 4.3 is needed for compute shaders");
        const auto* r = glGetString(GL_RENDERER);
        renderer = r ? reinterpret_cast<const char*>(r) : "unknown";
        for (char& ch : renderer)
            if (ch == ' ' || ch == ',') ch = '_';     // one token in the CSV header
        LoadGl(gl.CreateShader, "glCreateShader");
        LoadGl(gl.DeleteShader, "glDeleteShader");
        LoadGl(gl.ShaderSource, "glShaderSource");
        LoadGl(gl.CompileShader, "glCompileShader");
        LoadGl(gl.GetShaderiv, "glGetShaderiv");
        LoadGl(gl.GetShaderInfoLog, "glGetShaderInfoLog");
        LoadGl(gl.CreateProgram, "glCreateProgram");
        LoadGl(gl.AttachShader, "glAttachShader");
        LoadGl(gl.LinkProgram, "glLinkProgram");
        LoadGl(gl.GetProgramiv, "glGetProgramiv");
        LoadGl(gl.GetProgramInfoLog, "glGetProgramInfoLog");
        LoadGl(gl.UseProgram, "glUseProgram");
        LoadGl(gl.GetUniformLocation, "glGetUniformLocation");
        LoadGl(gl.Uniform1ui, "glUniform1ui");
        LoadGl(gl.Uniform1uiv, "glUniform1uiv");
        LoadGl(gl.Uniform1f, "glUniform1f");
        LoadGl(gl.GenBuffers, "glGenBuffers");
        LoadGl(gl.BindBuffer, "glBindBuffer");
        LoadGl(gl.BufferData, "glBufferData");
        LoadGl(gl.GetBufferSubData, "glGetBufferSubData");
        LoadGl(gl.BindBufferBase, "glBindBufferBase");
        LoadGl(gl.DispatchCompute, "glDispatchCompute");
        LoadGl(gl.DispatchComputeIndirect, "glDispatchComputeIndirect");
        LoadGl(gl.MemoryBarrier, "glMemoryBarrier");
        LoadGl(gl.GenQueries, "glGenQueries");
        LoadGl(gl.BeginQuery, "glBeginQuery");
        LoadGl(gl.EndQuery, "glEndQuery");
        LoadGl(gl.GetQueryObjectui64v, "glGetQueryObjectui64v");
    }
    ~GlContext() {
        wglMakeCurrent(nullptr, nullptr);
        if (rc_) wglDeleteContext(rc_);
        if (hwnd_ && hdc_) ReleaseDC(hwnd_, hdc_);
        if (hwnd_) DestroyWindow(hwnd_);
    }
    GlContext(const GlContext&) = delete;
    GlContext& operator=(const GlContext&) = delete;

    Gl gl;
    int major = 0, minor = 0;
    std::string renderer;

private:
    HWND hwnd_ = nullptr;
    HDC hdc_ = nullptr;
    HGLRC rc_ = nullptr;
};

// One dense layer over a batch of rows: one invocation per (row, output neuron). SRC_FEATS 1: the input is the frame's rows
// of the feature buffer (featOff = frame * rows * inDim); 0: the previous layer's outputs in Acts. OUT_KIND 0: ReLU into
// Acts; 1: the raw value into Acts (argmax and tree read it); 2: the thresholded answer (value >= cut) into Answer.
const char* const kLayerShader = R"GLSL(
layout(local_size_x = 64) in;
layout(std430, binding = 0) readonly buffer Weights { float w[]; };
layout(std430, binding = 1) readonly buffer Feats { float f[]; };
layout(std430, binding = 2) buffer Acts { float a[]; };
layout(std430, binding = 3) buffer Answer { uint ans[]; };
uniform uint inDim;
uniform uint outDim;
uniform uint wOff;
uniform uint bOff;
uniform uint srcOff;
uniform uint dstOff;
uniform uint count;      // rows * outDim
uniform uint featOff;
uniform float cut;
void main() {
    uint idx = gl_GlobalInvocationID.x;
    if (idx >= count) return;
    uint row = idx / outDim;
    uint j = idx - row * outDim;
    float acc = w[bOff + j];
    uint wr = wOff + j * inDim;
#if SRC_FEATS
    uint xr = featOff + row * inDim;
    for (uint i = 0u; i < inDim; ++i) acc += w[wr + i] * f[xr + i];
#else
    uint xr = srcOff + row * inDim;
    for (uint i = 0u; i < inDim; ++i) acc += w[wr + i] * a[xr + i];
#endif
#if OUT_KIND == 0
    a[dstOff + idx] = max(acc, 0.0);
#elif OUT_KIND == 1
    a[dstOff + idx] = acc;
#else
    ans[idx] = (acc >= cut) ? 1u : 0u;
#endif
}
)GLSL";

// The class of one row: the index of the largest output (the first on ties), as the CPU decode.
const char* const kArgmaxShader = R"GLSL(
layout(local_size_x = 1) in;
layout(std430, binding = 2) readonly buffer Acts { float a[]; };
layout(std430, binding = 3) buffer Answer { uint ans[]; };
uniform uint srcOff;
uniform uint outDim;
void main() {
    uint best = 0u;
    float bv = a[srcOff];
    for (uint i = 1u; i < outDim; ++i) {
        float v = a[srcOff + i];
        if (v > bv) { bv = v; best = i; }
    }
    ans[0] = best;
}
)GLSL";

// Idea 100's drawn mask, one invocation per group: drawn when not removable, or when one of its leaves is alive (the leaf and
// every ancestor >= cut). TreeBuf: parent[N], removable[G], start[G + 1], leaves[...] (built by the tool from the tree file).
const char* const kTreeShader = R"GLSL(
layout(local_size_x = 64) in;
layout(std430, binding = 2) readonly buffer Acts { float a[]; };
layout(std430, binding = 3) buffer Answer { uint ans[]; };
layout(std430, binding = 9) readonly buffer TreeBuf { int t[]; };
uniform uint srcOff;
uniform uint groupCount;
uniform uint offParent;
uniform uint offRemovable;
uniform uint offStart;
uniform uint offLeaves;
uniform float cut;
void main() {
    uint g = gl_GlobalInvocationID.x;
    if (g >= groupCount) return;
    bool drawn = t[offRemovable + g] == 0;
    int k1 = t[offStart + g + 1u];
    for (int k = t[offStart + g]; k < k1 && !drawn; ++k) {
        int n = t[offLeaves + uint(k)];
        bool alive = true;
        while (n >= 0) {
            if (a[srcOff + uint(n)] < cut) { alive = false; break; }
            n = t[offParent + uint(n)];
        }
        drawn = alive;
    }
    ans[g] = drawn ? 1u : 0u;
}
)GLSL";

// The onion lookup of one frame, in double precision, the operations of LocateFast / ServesFast in the same order (precise:
// no fused multiply-add). It writes the arm's state (anchor, hit, source, frame) and the indirect dispatch arguments of the
// network passes: zero work groups on a hit, the pass's groups on a miss. The CPU never reads either in the timed path.
// Env: centre[3], then cut2, dirs, apos, aunit, r2, cosb, edges at the offsets given as uniforms.
const char* const kLookupShader = R"GLSL(
layout(local_size_x = 1) in;
layout(std430, binding = 4) buffer State { uint st[]; };
layout(std430, binding = 5) buffer Args { uint args[]; };
layout(std430, binding = 6) readonly buffer Env { double e[]; };
layout(std430, binding = 7) readonly buffer Cal { uint cal[]; };
layout(std430, binding = 8) readonly buffer Poses { double pose[]; };
uniform uint frame;
uniform uint nCuts;
uniform uint testEnvelope;
uniform uint nPasses;
uniform uint passGroups[16];
uniform uint offCut;
uniform uint offDirs;
uniform uint offApos;
uniform uint offAunit;
uniform uint offR2;
uniform uint offCosb;
uniform uint offEdges;
void main() {
    uint pb = frame * 6u;
    double px = pose[pb], py = pose[pb + 1u], pz = pose[pb + 2u];
    double vx = pose[pb + 3u], vy = pose[pb + 4u], vz = pose[pb + 5u];
    precise double v0 = px - e[0];
    precise double v1 = py - e[1];
    precise double v2 = pz - e[2];
    precise double d2 = v0 * v0 + v1 * v1 + v2 * v2;
    int anchor = -1;
    bool hit = false;
    if (d2 > 0.0) {
        uint shell = nCuts;
        for (uint s = 0u; s < nCuts; ++s) {
            if (d2 <= e[offCut + s]) { shell = s; break; }
        }
        int cell = 0;
        double best = 0.0;
        for (int k = 0; k < 32; ++k) {
            uint o = offDirs + uint(k) * 3u;
            precise double dotp = v0 * e[o] + v1 * e[o + 1u] + v2 * e[o + 2u];
            if (k == 0 || dotp > best) { best = dotp; cell = k; }
        }
        anchor = int(shell) * 32 + cell;
        hit = true;
        if (testEnvelope != 0u) {
            hit = false;
            uint a3 = offApos + uint(anchor) * 3u;
            precise double q0 = px - e[a3];
            precise double q1 = py - e[a3 + 1u];
            precise double q2 = pz - e[a3 + 2u];
            precise double dist2 = q0 * q0 + q1 * q1 + q2 * q2;
            double wx = -q0;
            double wz = -q2;
            int bin = 8;
            if (!(wx == 0.0 && wz == 0.0)) {
                int base = 0;
                if (!(wz > 0.0 || (wz == 0.0 && wx > 0.0))) { wx = -wx; wz = -wz; base = 8; }
                int cnt = 0;
                for (int k = 1; k < 8; ++k) {
                    uint eo = offEdges + uint(k) * 2u;
                    precise double side = e[eo] * wz - e[eo + 1u] * wx;
                    if (side >= 0.0) ++cnt;
                }
                bin = base + cnt;
            }
            uint idx = uint(anchor) * 16u + uint(bin);
            if (cal[idx] != 0u && dist2 <= e[offR2 + idx]) {
                uint u3 = offAunit + uint(anchor) * 3u;
                precise double dv = vx * e[u3] + vy * e[u3 + 1u] + vz * e[u3 + 2u];
                precise double nv2 = vx * vx + vy * vy + vz * vz;
                double nv = sqrt(nv2);
                double cb = e[offCosb + idx];
                if (!(nv > 0.0)) {
                    hit = cb <= 0.0;
                } else {
                    precise double rhs = cb * nv;
                    hit = dv >= rhs;
                }
            }
        }
    }
    st[0] = uint(anchor);
    st[1] = hit ? 1u : 0u;
    st[2] = hit ? 1u : 0u;      // source of the served answer: 1 = the anchor's stored answer, 0 = the arm's live answer
    st[3] = frame;
    for (uint p = 0u; p < nPasses; ++p) {
        args[p * 3u] = hit ? 0u : passGroups[p];
        args[p * 3u + 1u] = 1u;
        args[p * 3u + 2u] = 1u;
    }
}
)GLSL";

GLuint CompileCompute(const Gl& gl, const std::string& defines, const char* body) {
    const std::string src = "#version 430\n" + defines + body;
    const GLuint sh = gl.CreateShader(kComputeShader);
    const char* p = src.c_str();
    gl.ShaderSource(sh, 1, &p, nullptr);
    gl.CompileShader(sh);
    GLint ok = 0;
    gl.GetShaderiv(sh, kCompileStatus, &ok);
    if (!ok) {
        char log[4096] = {0};
        gl.GetShaderInfoLog(sh, sizeof(log) - 1, nullptr, log);
        throw std::runtime_error(std::string("compute shader does not compile: ") + log);
    }
    const GLuint prog = gl.CreateProgram();
    gl.AttachShader(prog, sh);
    gl.LinkProgram(prog);
    gl.GetProgramiv(prog, kLinkStatus, &ok);
    if (!ok) {
        char log[4096] = {0};
        gl.GetProgramInfoLog(prog, sizeof(log) - 1, nullptr, log);
        throw std::runtime_error(std::string("compute program does not link: ") + log);
    }
    gl.DeleteShader(sh);
    return prog;
}

GLuint MakeBuffer(const Gl& gl, std::size_t bytes, const void* data, GLenum usage) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(kShaderStorageBuffer, id);
    gl.BufferData(kShaderStorageBuffer, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 16)), bytes ? data : nullptr, usage);
    return id;
}

// The run-time path of one job on the GPU. Buffers: the network weights, every frame's feature rows, the poses, the scratch
// activations, the tree, the anchors' stored answers (one store, shared by the arms of the job), and per arm its live answer,
// its state and, for an onion arm, its envelope constants and its indirect dispatch arguments.
// Issue() is the timed path: it only sends commands; nothing is read back. A served answer is, on the GPU, either the
// arm's live answer buffer or the anchor's row of the store, as the arm's state says (the consumer binds both).
class Runner {
public:
    Runner(const Gl& gl, const Net& net, const Decoder& dec, float cut, int rows, const std::vector<float>& feats,
           const std::vector<double>& poses, const std::vector<Arm>& arms, const std::vector<std::uint8_t>& store)
        : gl_(gl), rows_(rows), width_(dec.width), inDim_(net.in[0]) {
        if (net.out.back() != dec.outDim) throw std::runtime_error("the network's output width differs from --out-dim");
        if (net.Layers() + 1 > 16) throw std::runtime_error("too many passes");
        // Weights: every layer's W then b.
        std::vector<float> weights;
        std::vector<GLuint> wOff, bOff;
        for (int l = 0; l < net.Layers(); ++l) {
            wOff.push_back(static_cast<GLuint>(weights.size()));
            weights.insert(weights.end(), net.w[l].begin(), net.w[l].end());
            bOff.push_back(static_cast<GLuint>(weights.size()));
            weights.insert(weights.end(), net.b[l].begin(), net.b[l].end());
        }
        const GLuint half = static_cast<GLuint>(rows) * static_cast<GLuint>(net.Widest());
        weights_ = MakeBuffer(gl, weights.size() * sizeof(float), weights.data(), kStaticDraw);
        feats_ = MakeBuffer(gl, feats.size() * sizeof(float), feats.data(), kStaticDraw);
        poses_ = MakeBuffer(gl, poses.size() * sizeof(double), poses.data(), kStaticDraw);
        acts_ = MakeBuffer(gl, static_cast<std::size_t>(half) * 2 * sizeof(float), nullptr, kDynamicCopy);
        std::vector<GLuint> wide(store.begin(), store.end());
        store_ = MakeBuffer(gl, wide.size() * sizeof(GLuint), wide.data(), kStaticDraw);

        // The network passes: one program per layer, its constants set once.
        GLuint lastOut = 0;
        for (int l = 0; l < net.Layers(); ++l) {
            const bool last = l + 1 == net.Layers();
            const int kind = !last ? 0 : (dec.kind == Decode::Threshold ? 2 : 1);
            const std::string defs = "#define SRC_FEATS " + std::string(l == 0 ? "1" : "0") + "\n#define OUT_KIND " +
                                     std::to_string(kind) + "\n";
            Pass p;
            p.prog = CompileCompute(gl, defs, kLayerShader);
            const GLuint count = static_cast<GLuint>(rows) * static_cast<GLuint>(net.out[l]);
            const GLuint src = (l % 2 == 1) ? 0u : half, dst = (l % 2 == 1) ? half : 0u;
            gl.UseProgram(p.prog);
            Set(p.prog, "inDim", static_cast<GLuint>(net.in[l]));
            Set(p.prog, "outDim", static_cast<GLuint>(net.out[l]));
            Set(p.prog, "wOff", wOff[l]);
            Set(p.prog, "bOff", bOff[l]);
            Set(p.prog, "srcOff", src);
            Set(p.prog, "dstOff", dst);
            Set(p.prog, "count", count);
            gl.Uniform1f(gl.GetUniformLocation(p.prog, "cut"), cut);
            p.featOff = l == 0 ? gl.GetUniformLocation(p.prog, "featOff") : -1;
            p.groups = (count + 63u) / 64u;
            passes_.push_back(p);
            lastOut = dst;
        }
        if (dec.kind == Decode::Argmax) {
            Pass p;
            p.prog = CompileCompute(gl, "", kArgmaxShader);
            gl.UseProgram(p.prog);
            Set(p.prog, "srcOff", lastOut);
            Set(p.prog, "outDim", static_cast<GLuint>(dec.outDim));
            p.groups = 1;
            passes_.push_back(p);
        } else if (dec.kind == Decode::Tree) {
            // parent[] from a walk from the root; the reached leaves of each group as a start / list pair.
            const Tree& t = *dec.tree;
            const std::size_t n = t.left.size(), g = t.removable.size();
            std::vector<std::int32_t> parent(n, -1), stack{0};
            std::vector<std::vector<std::int32_t>> leaves(g);
            std::vector<std::uint8_t> seen(n, 0);
            while (!stack.empty()) {
                const std::int32_t v = stack.back();
                stack.pop_back();
                if (v < 0 || static_cast<std::size_t>(v) >= n || seen[static_cast<std::size_t>(v)])
                    throw std::runtime_error("tree file: a child index is out of range or visited twice");
                seen[static_cast<std::size_t>(v)] = 1;
                if (t.left[static_cast<std::size_t>(v)] < 0) {
                    const std::int32_t grp = t.group[static_cast<std::size_t>(v)];
                    if (grp < 0 || static_cast<std::size_t>(grp) >= g) throw std::runtime_error("tree file: leaf group out of range");
                    leaves[static_cast<std::size_t>(grp)].push_back(v);
                } else {
                    for (const std::int32_t c : {t.left[static_cast<std::size_t>(v)], t.right[static_cast<std::size_t>(v)]}) {
                        if (c < 0 || static_cast<std::size_t>(c) >= n) throw std::runtime_error("tree file: child out of range");
                        parent[static_cast<std::size_t>(c)] = v;
                        stack.push_back(c);
                    }
                }
            }
            std::vector<std::int32_t> buf(parent);
            const GLuint offRemovable = static_cast<GLuint>(buf.size());
            for (std::size_t i = 0; i < g; ++i) buf.push_back(t.removable[i] ? 1 : 0);
            const GLuint offStart = static_cast<GLuint>(buf.size());
            std::int32_t run = 0;
            for (std::size_t i = 0; i < g; ++i) {
                buf.push_back(run);
                run += static_cast<std::int32_t>(leaves[i].size());
            }
            buf.push_back(run);
            const GLuint offLeaves = static_cast<GLuint>(buf.size());
            for (std::size_t i = 0; i < g; ++i) buf.insert(buf.end(), leaves[i].begin(), leaves[i].end());
            tree_ = MakeBuffer(gl, buf.size() * sizeof(std::int32_t), buf.data(), kStaticDraw);
            Pass p;
            p.prog = CompileCompute(gl, "", kTreeShader);
            gl.UseProgram(p.prog);
            Set(p.prog, "srcOff", lastOut);
            Set(p.prog, "groupCount", static_cast<GLuint>(g));
            Set(p.prog, "offParent", 0u);
            Set(p.prog, "offRemovable", offRemovable);
            Set(p.prog, "offStart", offStart);
            Set(p.prog, "offLeaves", offLeaves);
            gl.Uniform1f(gl.GetUniformLocation(p.prog, "cut"), cut);
            p.groups = (static_cast<GLuint>(g) + 63u) / 64u;
            passes_.push_back(p);
        }

        // Per arm: the live answer, the state and, for an onion arm, the envelope, the dispatch arguments and its lookup program.
        std::vector<GLuint> groups;
        for (const Pass& p : passes_) groups.push_back(p.groups);
        for (const Arm& arm : arms) {
            ArmGpu a;
            const std::vector<GLuint> zeros(static_cast<std::size_t>(width_), 0u);
            a.answer = MakeBuffer(gl, zeros.size() * sizeof(GLuint), zeros.data(), kDynamicCopy);
            const GLuint st[4] = {0xFFFFFFFFu, 0u, 0u, 0u};      // no anchor, no hit, source = the live answer
            a.state = MakeBuffer(gl, sizeof(st), st, kDynamicCopy);
            if (IsOnion(arm)) {
                const Envelope& e = *arm.env;
                if (static_cast<std::size_t>(e.A) * static_cast<std::size_t>(width_) != store.size())
                    throw std::runtime_error("the stored answers do not match the envelope's anchors");
                std::vector<double> buf(e.centre, e.centre + 3);
                auto put = [&](const std::vector<double>& v) {
                    const GLuint off = static_cast<GLuint>(buf.size());
                    buf.insert(buf.end(), v.begin(), v.end());
                    return off;
                };
                const GLuint offCut = put(e.cut2), offDirs = put(e.dirs), offApos = put(e.apos), offAunit = put(e.aunit);
                const GLuint offR2 = put(e.r2), offCosb = put(e.cosb), offEdges = put(e.edges);
                a.env = MakeBuffer(gl, buf.size() * sizeof(double), buf.data(), kStaticDraw);
                const std::vector<GLuint> cal(e.cal.begin(), e.cal.end());
                a.cal = MakeBuffer(gl, cal.size() * sizeof(GLuint), cal.data(), kStaticDraw);
                const std::vector<GLuint> args(passes_.size() * 3, 0u);
                a.args = MakeBuffer(gl, args.size() * sizeof(GLuint), args.data(), kDynamicCopy);
                a.lookup = CompileCompute(gl, "", kLookupShader);
                gl.UseProgram(a.lookup);
                Set(a.lookup, "nCuts", static_cast<GLuint>(e.cut2.size()));
                Set(a.lookup, "testEnvelope", arm.kind == "anchors" ? 1u : 0u);
                Set(a.lookup, "nPasses", static_cast<GLuint>(passes_.size()));
                gl.Uniform1uiv(gl.GetUniformLocation(a.lookup, "passGroups"), static_cast<GLsizei>(groups.size()), groups.data());
                Set(a.lookup, "offCut", offCut);
                Set(a.lookup, "offDirs", offDirs);
                Set(a.lookup, "offApos", offApos);
                Set(a.lookup, "offAunit", offAunit);
                Set(a.lookup, "offR2", offR2);
                Set(a.lookup, "offCosb", offCosb);
                Set(a.lookup, "offEdges", offEdges);
                a.frame = gl.GetUniformLocation(a.lookup, "frame");
            }
            arms_.push_back(a);
        }
        gl.GenQueries(1, &query_);
        gl.BindBufferBase(kShaderStorageBuffer, 0, weights_);
        gl.BindBufferBase(kShaderStorageBuffer, 1, feats_);
        gl.BindBufferBase(kShaderStorageBuffer, 2, acts_);
        gl.BindBufferBase(kShaderStorageBuffer, 8, poses_);
        if (tree_) gl.BindBufferBase(kShaderStorageBuffer, 9, tree_);
        if (glGetError() != GL_NO_ERROR) throw std::runtime_error("OpenGL reported an error while the job was set up");
        glFinish();
    }

    // The onion lookup of one frame alone (the reported lookup window; also the first step of Issue).
    void IssueLookup(std::size_t arm, int frame) const {
        const ArmGpu& a = arms_[arm];
        gl_.BindBufferBase(kShaderStorageBuffer, 4, a.state);
        gl_.BindBufferBase(kShaderStorageBuffer, 5, a.args);
        gl_.BindBufferBase(kShaderStorageBuffer, 6, a.env);
        gl_.BindBufferBase(kShaderStorageBuffer, 7, a.cal);
        gl_.UseProgram(a.lookup);
        gl_.Uniform1ui(a.frame, static_cast<GLuint>(frame));
        gl_.DispatchCompute(1, 1, 1);
        gl_.MemoryBarrier(kStorageBarrier | kCommandBarrier);
    }

    // The decision of one frame of one arm, as GPU commands only. An onion arm: the lookup, then the network passes
    // dispatched INDIRECTLY from the arguments the lookup wrote (no work on a hit). Another arm: the passes when `recompute`
    // (the every-frame arm always; the fixed-interval arm on its schedule, known from the frame number), else nothing.
    void Issue(std::size_t arm, int frame, bool onion, bool recompute) const {
        const ArmGpu& a = arms_[arm];
        if (onion) {
            IssueLookup(arm, frame);
            gl_.BindBuffer(kDispatchIndirectBuffer, a.args);
        } else if (!recompute) {
            return;
        }
        gl_.BindBufferBase(kShaderStorageBuffer, 3, a.answer);
        const GLuint featOff = static_cast<GLuint>(frame) * static_cast<GLuint>(rows_) * static_cast<GLuint>(inDim_);
        for (std::size_t p = 0; p < passes_.size(); ++p) {
            gl_.UseProgram(passes_[p].prog);
            if (passes_[p].featOff >= 0) gl_.Uniform1ui(passes_[p].featOff, featOff);
            if (onion) gl_.DispatchComputeIndirect(static_cast<GLintptr>(p * 3 * sizeof(GLuint)));
            else gl_.DispatchCompute(passes_[p].groups, 1, 1);
            gl_.MemoryBarrier(kStorageBarrier);
        }
    }

    // UNTIMED (verification only): the arm's state and the answer it serves, read back from the GPU after glFinish.
    void ReadServed(std::size_t arm, int& anchor, int& hit, std::vector<std::uint8_t>& bytes) {
        const ArmGpu& a = arms_[arm];
        glFinish();
        GLuint st[4] = {0, 0, 0, 0};
        gl_.BindBuffer(kShaderStorageBuffer, a.state);
        gl_.GetBufferSubData(kShaderStorageBuffer, 0, sizeof(st), st);
        anchor = static_cast<int>(st[0]);
        hit = static_cast<int>(st[1]);
        scratch_.resize(static_cast<std::size_t>(width_));
        const GLsizeiptr n = static_cast<GLsizeiptr>(scratch_.size() * sizeof(GLuint));
        if (st[2] != 0u) {
            gl_.BindBuffer(kShaderStorageBuffer, store_);
            gl_.GetBufferSubData(kShaderStorageBuffer, static_cast<GLintptr>(st[0]) * n, n, scratch_.data());
        } else {
            gl_.BindBuffer(kShaderStorageBuffer, a.answer);
            gl_.GetBufferSubData(kShaderStorageBuffer, 0, n, scratch_.data());
        }
        bytes.resize(scratch_.size());
        for (std::size_t i = 0; i < scratch_.size(); ++i) bytes[i] = static_cast<std::uint8_t>(scratch_[i]);
    }

    void BeginGpuTimer() const { gl_.BeginQuery(kTimeElapsed, query_); }
    void EndGpuTimer() const { gl_.EndQuery(kTimeElapsed); }
    // After glFinish only (outside the timed window).
    double GpuTimerNs() const {
        GLuint64 ns = 0;
        gl_.GetQueryObjectui64v(query_, kQueryResult, &ns);
        return static_cast<double>(ns);
    }
    std::size_t Passes() const { return passes_.size(); }

private:
    struct Pass {
        GLuint prog = 0, groups = 0;
        GLint featOff = -1;
    };
    struct ArmGpu {
        GLuint answer = 0, state = 0, args = 0, env = 0, cal = 0, lookup = 0;
        GLint frame = -1;
    };
    void Set(GLuint prog, const char* name, GLuint v) const { gl_.Uniform1ui(gl_.GetUniformLocation(prog, name), v); }

    const Gl& gl_;
    int rows_, width_, inDim_;
    GLuint weights_ = 0, feats_ = 0, poses_ = 0, acts_ = 0, store_ = 0, tree_ = 0, query_ = 0;
    std::vector<Pass> passes_;
    std::vector<ArmGpu> arms_;
    std::vector<GLuint> scratch_;
};

struct Series {
    std::vector<std::vector<double>> ns, lookup, gpu;      // per frame, one value per recorded repeat
    std::vector<int> anchor, hit, recompute, replayRecompute; // per frame, from the untimed verification pass
    std::vector<long long> diffEvery, diffBuild;              // answer cells that differ from the every arm / the --ref answers
    std::vector<std::uint64_t> hash;
};

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return v.size() % 2 ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

// The q-quantile (nearest rank) of v.
double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = std::ceil(q * static_cast<double>(v.size())) - 1.0;
    return v[static_cast<std::size_t>(std::min(std::max(pos, 0.0), static_cast<double>(v.size() - 1)))];
}

long long CountDiff(const std::uint8_t* a, const std::uint8_t* b, std::size_t n) {
    long long d = 0;
    for (std::size_t i = 0; i < n; ++i) d += a[i] != b[i] ? 1 : 0;
    return d;
}

std::map<std::string, std::string> ParseArgs(int argc, char** argv, std::vector<std::string>& arms) {
    std::map<std::string, std::string> kv;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--self-check") {
            kv["self-check"] = "1";
            continue;
        }
        if (a.rfind("--", 0) != 0 || i + 1 >= argc) throw std::runtime_error("bad argument " + a);
        if (a == "--arm") arms.push_back(argv[++i]);
        else kv[a.substr(2)] = argv[++i];
    }
    return kv;
}

// A synthetic envelope for the self-check: the six report shells around a centre, Fibonacci directions, random bounds. The
// lookup constants are computed the way onion_anchor_core.lookup_tables computes them.
Envelope SyntheticEnvelope(std::mt19937_64& rng) {
    Envelope e;
    e.centre[0] = 0.3;
    e.centre[1] = -1.0;
    e.centre[2] = 2.0;
    e.r0 = 1.7;
    e.shells = {0.4, 0.6, 1.0, 2.0, 4.0, 8.0};
    const double golden = kPi * (3.0 - std::sqrt(5.0));
    e.dirs.resize(kDirs * 3);
    for (int i = 0; i < kDirs; ++i) {
        const double y = 1.0 - (2.0 * i + 1.0) / kDirs;
        const double rr = std::sqrt(std::max(0.0, 1.0 - y * y));
        const double phi = i * golden;
        e.dirs[i * 3] = rr * std::cos(phi);
        e.dirs[i * 3 + 1] = y;
        e.dirs[i * 3 + 2] = rr * std::sin(phi);
    }
    e.A = static_cast<std::uint32_t>(e.shells.size() * kDirs);
    std::uniform_real_distribution<double> ur(0.0, 0.6), ub(0.0, 25.0), u01(0.0, 1.0);
    for (std::uint32_t a = 0; a < e.A; ++a) {
        const int s = static_cast<int>(a) / kDirs, k = static_cast<int>(a) % kDirs;
        for (int j = 0; j < 3; ++j) {
            e.apos.push_back(e.centre[j] + e.shells[s] * e.r0 * e.dirs[k * 3 + j]);
            e.aview.push_back(-e.dirs[k * 3 + j]);
        }
        for (int b = 0; b < kBins; ++b) {
            e.r.push_back(ur(rng));
            e.beta.push_back(ub(rng));
            e.cal.push_back(u01(rng) < 0.8 ? 1 : 0);
        }
        e.hash.push_back(a);
    }
    for (std::size_t s = 0; s + 1 < e.shells.size(); ++s) e.cut2.push_back((e.shells[s] * e.shells[s + 1]) * e.r0 * e.r0);
    for (std::uint32_t a = 0; a < e.A; ++a) {
        const double* av = &e.aview[a * 3];
        const double n = std::sqrt(av[0] * av[0] + av[1] * av[1] + av[2] * av[2]);
        for (int j = 0; j < 3; ++j) e.aunit.push_back(av[j] / n);
    }
    for (std::size_t i = 0; i < e.r.size(); ++i) {
        const double rw = e.r[i] * e.r0;
        e.r2.push_back(rw * rw);
        e.cosb.push_back(std::cos(e.beta[i] * kPi / 180.0));
    }
    for (int k = 0; k < kEdges; ++k) {
        const double ang = k * (2.0 * kPi / kBins);
        e.edges.push_back(k == 0 ? 1.0 : std::cos(ang));
        e.edges.push_back(k == 0 ? 0.0 : std::sin(ang));
    }
    return e;
}

bool CpuSelfCheck() {
    // Engine rule: n = 40, alpha 0.03 -> k = 40, the smallest radius; n = 20 -> k = 21 > n, not ok.
    std::vector<float> radii(40);
    for (int i = 0; i < 40; ++i) radii[static_cast<std::size_t>(i)] = static_cast<float>(i + 1);
    const nosp::neural::ConformalResult a = nosp::neural::ConformalLowerBound(std::span<const float>(radii), 0.03);
    const nosp::neural::ConformalResult b =
        nosp::neural::ConformalLowerBound(std::span<const float>(radii.data(), 20), 0.03);
    const std::uint64_t fnvA = Fnv1a(reinterpret_cast<const std::uint8_t*>("a"), 1);
    bool ok = a.ok && a.k == 40 && std::fabs(a.bound - 1.0f) < 1e-6f && !b.ok && fnvA == 0xaf63dc4c8601ec8cULL;
    std::printf("self-check conformal n40 k=%zu bound=%g ok=%d; n20 ok=%d; fnv(a)=%016llx\n", a.k,
                static_cast<double>(a.bound), a.ok ? 1 : 0, b.ok ? 1 : 0, static_cast<unsigned long long>(fnvA));

    // Tree decode: root 0 -> leaves 1 (group 0, removable) and 2 (group 1, not removable). Drawn = kept or not removable.
    Tree t;
    t.left = {1, -1, -1};
    t.right = {2, -1, -1};
    t.group = {-1, 0, 1};
    t.removable = {1, 0};
    Decoder dec;
    dec.kind = Decode::Tree;
    dec.tau = 0.5f;
    dec.width = 2;
    dec.tree = &t;
    std::vector<std::uint8_t> kept(2), ans(2);
    std::vector<std::int32_t> stack(3);
    const float keepAll[3] = {0.9f, 0.9f, 0.1f};
    DecodeInto(dec, keepAll, ans.data(), kept, stack);
    const bool treeA = ans[0] == 1 && ans[1] == 1;
    const float dropLeft[3] = {0.9f, 0.1f, 0.1f};
    DecodeInto(dec, dropLeft, ans.data(), kept, stack);
    const bool treeB = ans[0] == 0 && ans[1] == 1;
    std::printf("self-check tree decode (drawn mask): %s\n", treeA && treeB ? "OK" : "FAILED");
    ok = ok && treeA && treeB;

    // Fast lookup against the reference rule on random poses around a synthetic envelope, and the cost of each.
    std::mt19937_64 rng(20261116ULL);
    const Envelope e = SyntheticEnvelope(rng);
    std::uniform_real_distribution<double> uc(-1.0, 1.0), ul(std::log(0.2), std::log(12.0));
    const int n = 200000;
    std::vector<double> poses(static_cast<std::size_t>(n) * 6);
    for (int i = 0; i < n; ++i) {
        double* q = &poses[static_cast<std::size_t>(i) * 6];
        if (i % 2 == 0) {
            // near an anchor (so the envelope test is exercised): an anchor's position plus a small offset
            const std::size_t an = static_cast<std::size_t>(rng() % e.A);
            for (int j = 0; j < 3; ++j) q[j] = e.apos[an * 3 + j] + 0.4 * e.r0 * uc(rng);
            for (int j = 0; j < 3; ++j) q[3 + j] = e.aview[an * 3 + j] + 0.2 * uc(rng);
        } else {
            double dx = uc(rng), dy = uc(rng), dz = uc(rng);
            const double nn = std::sqrt(dx * dx + dy * dy + dz * dz) + 1e-9;
            const double rad = std::exp(ul(rng)) * e.r0;
            q[0] = e.centre[0] + rad * dx / nn;
            q[1] = e.centre[1] + rad * dy / nn;
            q[2] = e.centre[2] + rad * dz / nn;
            for (int j = 0; j < 3; ++j) q[3 + j] = uc(rng);
        }
    }
    int locateDiff = 0, serveDiff = 0, hits = 0;
    for (int i = 0; i < n; ++i) {
        const double* q = &poses[static_cast<std::size_t>(i) * 6];
        const int af = LocateFast(e, q), ar = LocateReference(e, q);
        if (af != ar) {
            ++locateDiff;
            continue;
        }
        if (af < 0) continue;
        const bool sf = ServesFast(e, af, q, q + 3), sr = ServesReference(e, af, q, q + 3);
        if (sf != sr) ++serveDiff;
        hits += sf ? 1 : 0;
    }
    // Cost: the whole sweep, per pose (a volatile sink keeps the work).
    using Clock = std::chrono::steady_clock;
    volatile int sink = 0;
    auto t0 = Clock::now();
    for (int i = 0; i < n; ++i) {
        const double* q = &poses[static_cast<std::size_t>(i) * 6];
        const int af = LocateFast(e, q);
        sink = sink + (af >= 0 && ServesFast(e, af, q, q + 3) ? 1 : 0);
    }
    auto t1 = Clock::now();
    for (int i = 0; i < n; ++i) {
        const double* q = &poses[static_cast<std::size_t>(i) * 6];
        const int ar = LocateReference(e, q);
        sink = sink + (ar >= 0 && ServesReference(e, ar, q, q + 3) ? 1 : 0);
    }
    auto t2 = Clock::now();
    const double fastNs = std::chrono::duration<double, std::nano>(t1 - t0).count() / n;
    const double refNs = std::chrono::duration<double, std::nano>(t2 - t1).count() / n;
    const bool lookupOk = locateDiff == 0 && serveDiff == 0 && hits > n / 50;
    std::printf("self-check lookup: %d poses, locate differs %d, serve differs %d, hits %d; fast %.1f ns, reference %.1f ns "
                "per pose -> %s\n", n, locateDiff, serveDiff, hits, fastNs, refNs, lookupOk ? "OK" : "FAILED");
    return ok && lookupOk;
}

// One synthetic job on the GPU against the plain C++ path: a random network, random features, poses around the synthetic
// envelope, random stored answers; arms every, anchors, nearest and fixed:4. Counted: decisions (anchor, hit) that differ from
// LocateFast / ServesFast, answer cells that differ from the C++ forward and decode, and hits that do not serve the anchor's
// stored row exactly. Near-threshold flips are counted and printed; the case fails above 0.1 % of cells or decisions.
bool GpuCase(GlContext& ctx, const char* name, Decode kind, int rows, const std::vector<int>& dims, bool sigmoid, float tau,
             std::mt19937_64& rng) {
    Net net;
    net.sigmoid = sigmoid;
    std::normal_distribution<float> nd(0.0f, 1.0f);
    for (std::size_t l = 0; l + 1 < dims.size(); ++l) {
        net.in.push_back(dims[l]);
        net.out.push_back(dims[l + 1]);
        std::vector<float> w(static_cast<std::size_t>(dims[l]) * dims[l + 1]), b(static_cast<std::size_t>(dims[l + 1]));
        const float scale = 1.0f / std::sqrt(static_cast<float>(dims[l]));
        for (float& v : w) v = nd(rng) * scale;
        for (float& v : b) v = 0.1f * nd(rng);
        net.w.push_back(std::move(w));
        net.b.push_back(std::move(b));
    }
    Tree tree;
    Decoder dec;
    dec.kind = kind;
    dec.rows = rows;
    dec.outDim = dims.back();
    const float cut = CutOf(net, tau);
    dec.tau = cut;                         // the C++ decode reads the value before the Sigmoid, as the GPU does
    if (kind == Decode::Argmax) {
        dec.width = 1;
    } else if (kind == Decode::Threshold) {
        dec.width = rows * dec.outDim;
    } else {
        // A complete binary tree of 15 nodes (8 leaves) over 5 groups, the third never removable.
        for (int i = 0; i < 15; ++i) {
            tree.left.push_back(i < 7 ? 2 * i + 1 : -1);
            tree.right.push_back(i < 7 ? 2 * i + 2 : -1);
            tree.group.push_back(i < 7 ? -1 : (i - 7) % 5);
        }
        tree.removable = {1, 1, 0, 1, 1};
        dec.tree = &tree;
        dec.width = 5;
    }
    const Envelope e = SyntheticEnvelope(rng);
    const int frames = 1024, fixedK = 4;
    std::uniform_real_distribution<double> uc(-1.0, 1.0), ul(std::log(0.2), std::log(12.0));
    std::vector<double> poses(static_cast<std::size_t>(frames) * 6);
    for (int i = 0; i < frames; ++i) {
        double* q = &poses[static_cast<std::size_t>(i) * 6];
        if (i % 2 == 0) {
            const std::size_t an = static_cast<std::size_t>(rng() % e.A);
            for (int j = 0; j < 3; ++j) q[j] = e.apos[an * 3 + j] + 0.4 * e.r0 * uc(rng);
            for (int j = 0; j < 3; ++j) q[3 + j] = e.aview[an * 3 + j] + 0.2 * uc(rng);
        } else {
            double dx = uc(rng), dy = uc(rng), dz = uc(rng);
            const double nn = std::sqrt(dx * dx + dy * dy + dz * dz) + 1e-9;
            const double rad = std::exp(ul(rng)) * e.r0;
            q[0] = e.centre[0] + rad * dx / nn;
            q[1] = e.centre[1] + rad * dy / nn;
            q[2] = e.centre[2] + rad * dz / nn;
            for (int j = 0; j < 3; ++j) q[3 + j] = uc(rng);
        }
    }
    std::uniform_real_distribution<float> uf(-1.0f, 1.0f);
    std::vector<float> feats(static_cast<std::size_t>(frames) * rows * dims[0]);
    for (float& v : feats) v = uf(rng);
    const std::size_t width = static_cast<std::size_t>(dec.width);
    std::vector<std::uint8_t> store(static_cast<std::size_t>(e.A) * width);
    for (std::uint8_t& v : store)
        v = static_cast<std::uint8_t>(rng() % (kind == Decode::Argmax ? static_cast<unsigned>(dec.outDim) : 2u));
    std::vector<Arm> arms(4);
    arms[0].name = arms[0].kind = "every";
    arms[1].name = arms[1].kind = "anchors";
    arms[1].env = e;
    arms[2].name = arms[2].kind = "nearest";
    arms[2].env = e;
    arms[3].name = arms[3].kind = "fixed";
    arms[3].fixedK = fixedK;

    // The C++ answers of every frame.
    std::vector<std::uint8_t> cpu(static_cast<std::size_t>(frames) * width), kept(width), bytes;
    std::vector<std::int32_t> stack(static_cast<std::size_t>(dec.outDim) + 2);
    std::vector<float> logits;
    for (int f = 0; f < frames; ++f) {
        CpuLogits(net, &feats[static_cast<std::size_t>(f) * rows * dims[0]], rows, logits);
        DecodeInto(dec, logits.data(), &cpu[static_cast<std::size_t>(f) * width], kept, stack);
    }

    Runner run(ctx.gl, net, dec, cut, rows, feats, poses, arms, store);
    long long cells = 0, cellDiff = 0, decisions = 0, decisionDiff = 0, hits = 0, hitNotStored = 0;
    for (std::size_t ai = 0; ai < arms.size(); ++ai) {
        const bool onion = IsOnion(arms[ai]);
        for (int f = 0; f < frames; ++f) {
            const bool recompute = arms[ai].kind == "every" || (arms[ai].kind == "fixed" && f % fixedK == 0);
            run.Issue(ai, f, onion, recompute);
            int anchor = -1, hit = 0;
            run.ReadServed(ai, anchor, hit, bytes);
            const std::uint8_t* want = &cpu[static_cast<std::size_t>(arms[ai].kind == "fixed" ? f - f % fixedK : f) * width];
            if (onion) {
                const double* q = &poses[static_cast<std::size_t>(f) * 6];
                const int ca = LocateFast(e, q);
                const int ch = ca >= 0 && (arms[ai].kind == "nearest" || ServesFast(e, ca, q, q + 3)) ? 1 : 0;
                ++decisions;
                if (ca != anchor || ch != hit) ++decisionDiff;
                if (hit) {
                    ++hits;
                    if (anchor < 0 || CountDiff(bytes.data(), &store[static_cast<std::size_t>(anchor) * width], width) != 0)
                        ++hitNotStored;
                    continue;
                }
                if (ch) continue;          // the GPU missed where the CPU hits: counted above, nothing to compare
            }
            cells += static_cast<long long>(width);
            cellDiff += CountDiff(bytes.data(), want, width);
        }
    }
    const bool ok = hitNotStored == 0 && hits > 0 && hits < decisions && decisionDiff * 1000 <= decisions &&
                    cellDiff * 1000 <= cells;
    std::printf("self-check gpu %s: %d frames x 4 arms; decisions differ %lld of %lld; hits %lld, not the stored row %lld; "
                "network answer cells differ %lld of %lld (%.5f %%) -> %s\n",
                name, frames, decisionDiff, decisions, hits, hitNotStored, cellDiff, cells,
                cells ? 100.0 * static_cast<double>(cellDiff) / static_cast<double>(cells) : 0.0, ok ? "OK" : "FAILED");
    return ok;
}

int SelfCheck() {
    bool ok = CpuSelfCheck();
    GlContext ctx;
    std::printf("self-check gpu: OpenGL %d.%d on %s\n", ctx.major, ctx.minor, ctx.renderer.c_str());
    std::mt19937_64 rng(20261118ULL);
    // The three host shapes in small: 106 (tile rows, threshold), 56 (argmax), 100 (tree).
    ok = GpuCase(ctx, "threshold (16 rows, 7-32-32-24, sigmoid)", Decode::Threshold, 16, {7, 32, 32, 24}, true, 0.5f, rng) && ok;
    ok = GpuCase(ctx, "argmax (10-32-17)", Decode::Argmax, 1, {10, 32, 17}, false, 0.0f, rng) && ok;
    ok = GpuCase(ctx, "tree (5-24-15, sigmoid)", Decode::Tree, 1, {5, 24, 15}, true, 0.3f, rng) && ok;
    std::printf("self-check -> %s\n", ok ? "OK" : "FAILED");
    return ok ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        std::vector<std::string> armSpecs;
        const auto args = ParseArgs(argc, argv, armSpecs);
        if (args.count("self-check")) return SelfCheck();
        auto need = [&](const char* k) -> std::string {
            const auto it = args.find(k);
            if (it == args.end()) throw std::runtime_error(std::string("missing --") + k);
            return it->second;
        };
        const Net net = ReadNet(need("net"));
        const int rows = std::stoi(need("rows"));
        const int inDim = std::stoi(need("in-dim"));
        const int outDim = std::stoi(need("out-dim"));
        const int pathFrames = std::stoi(need("path-frames"));
        const int warmup = std::stoi(need("warmup"));
        const int repeats = std::stoi(need("repeats"));       // 0: no timed round, the untimed verification pass only
        const int inner = std::stoi(need("inner"));
        const std::uint32_t orderSeed = static_cast<std::uint32_t>(std::stoul(need("order-seed")));
        const std::string outPrefix = need("out");
        const std::string decodeArg = need("decode");
        if (inner < 1 || repeats < 0 || warmup < 0) throw std::runtime_error("--inner must be at least 1, --repeats and --warmup 0 or more");
        if (net.in[0] != inDim || net.out.back() != outDim) throw std::runtime_error("the network file differs from --in-dim / --out-dim");

        // Features and poses.
        const auto featBytes = ReadBytes(need("features"));
        std::vector<float> feats;
        Cursor fc(featBytes);
        fc.Take(featBytes.size() / sizeof(float), feats);
        const auto poseBytes = ReadBytes(need("poses"));
        std::vector<double> poses;
        Cursor pc(poseBytes);
        pc.Take(poseBytes.size() / sizeof(double), poses);
        const int frames = static_cast<int>(poses.size() / 6);
        if (frames <= 0 || feats.size() != static_cast<std::size_t>(frames) * rows * inDim)
            throw std::runtime_error("features and poses disagree on the frame count");

        // Decoder. The GPU and the C++ decode compare the value before the final Sigmoid with `cut`.
        std::optional<Tree> tree;
        Decoder dec;
        dec.rows = rows;
        dec.outDim = outDim;
        float tau = 0.0f;
        if (decodeArg == "argmax") {
            if (rows != 1) throw std::runtime_error("argmax needs one row per pose");
            dec.kind = Decode::Argmax;
            dec.width = 1;
        } else if (decodeArg.rfind("threshold:", 0) == 0) {
            dec.kind = Decode::Threshold;
            tau = std::stof(decodeArg.substr(10));
            dec.width = rows * outDim;
        } else if (decodeArg.rfind("tree:", 0) == 0) {
            if (rows != 1) throw std::runtime_error("tree needs one row per pose");
            dec.kind = Decode::Tree;
            tau = std::stof(decodeArg.substr(5));
            tree = ReadTree(need("tree"));
            dec.tree = &*tree;
            dec.width = static_cast<int>(tree->removable.size());
            if (static_cast<int>(tree->left.size()) != outDim) throw std::runtime_error("tree nodes differ from --out-dim");
        } else {
            throw std::runtime_error("unknown decode " + decodeArg);
        }
        const float cut = CutOf(net, tau);
        dec.tau = cut;
        const std::size_t width = static_cast<std::size_t>(dec.width);

        // Arms.
        std::vector<Arm> arms;
        bool anyOnion = false;
        for (const std::string& spec : armSpecs) {
            const auto eq = spec.find('=');
            if (eq == std::string::npos) throw std::runtime_error("arm needs name=kind: " + spec);
            Arm arm;
            arm.name = spec.substr(0, eq);
            const std::string rest = spec.substr(eq + 1);
            const auto colon = rest.find(':');
            arm.kind = rest.substr(0, colon);
            const std::string param = colon == std::string::npos ? "" : rest.substr(colon + 1);
            if (arm.kind == "every") {
            } else if (arm.kind == "anchors" || arm.kind == "nearest") {
                arm.env = ReadEnvelope(param);
                anyOnion = true;
            } else if (arm.kind == "fixed") {
                arm.fixedK = std::stoi(param);
                if (arm.fixedK <= 0) throw std::runtime_error("fixed needs K >= 1");
            } else {
                throw std::runtime_error("unknown arm kind " + arm.kind);
            }
            arms.push_back(std::move(arm));
        }
        if (arms.empty()) throw std::runtime_error("no arms");

        // The anchors' stored answers (one table for the job) and, optionally, the CPU path's every-frame answers.
        ByteTable store;
        if (anyOnion) {
            store = ReadByteTable(need("answers"), "X131ANS1");
            if (store.width != width) throw std::runtime_error("the stored answers' width differs from the decode's");
            for (const Arm& arm : arms) {
                if (!arm.env) continue;
                if (arm.env->A != store.count) throw std::runtime_error("the stored answers do not match the envelope's anchors");
                for (std::uint32_t a = 0; a < store.count; ++a)
                    if (Fnv1a(&store.bytes[a * width], width) != arm.env->hash[a])
                        throw std::runtime_error("a stored answer's hash differs from the envelope file's");
            }
        }
        std::optional<ByteTable> ref;
        if (args.count("ref")) {
            ref = ReadByteTable(args.at("ref"), "X131REF1");
            if (ref->width != width || ref->count != static_cast<std::uint32_t>(frames))
                throw std::runtime_error("the CPU reference answers differ in frames or width");
        }

        using Clock = std::chrono::steady_clock;
        const auto clockStart = Clock::now();
        GlContext ctx;
        Runner run(ctx.gl, net, dec, cut, rows, feats, poses, arms, store.bytes);
        const auto clockSetup = Clock::now();

        const std::size_t nArms = arms.size();
        std::vector<Series> series(nArms);
        for (auto& s : series) {
            for (auto* v : {&s.ns, &s.lookup, &s.gpu}) {
                v->assign(static_cast<std::size_t>(frames), {});
                for (auto& per : *v) per.reserve(static_cast<std::size_t>(repeats));
            }
            s.anchor.assign(static_cast<std::size_t>(frames), -1);
            s.hit.assign(static_cast<std::size_t>(frames), 0);
            s.recompute.assign(static_cast<std::size_t>(frames), 0);
            s.replayRecompute.assign(static_cast<std::size_t>(frames), 0);
            s.diffEvery.assign(static_cast<std::size_t>(frames), -1);
            s.diffBuild.assign(static_cast<std::size_t>(frames), -1);
            s.hash.assign(static_cast<std::size_t>(frames), 0);
        }
        auto ns = [](Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double, std::nano>(b - a).count(); };

        // The window overhead: an empty window (the same two finishes, nothing sent), median of kEmptyWindows. Subtracted from
        // every gated and lookup window, so the cost of the finish itself is not spread over `inner` decisions.
        double overheadNs = 0.0;
        if (repeats > 0) {
            std::vector<double> empty;
            for (int i = 0; i < kEmptyWindows; ++i) {
                glFinish();
                const auto e0 = Clock::now();
                glFinish();
                empty.push_back(ns(e0, Clock::now()));
            }
            overheadNs = Median(empty);
        }
        auto perDecision = [&](Clock::time_point a, Clock::time_point b) {
            return std::max(ns(a, b) - overheadNs, 0.0) / inner;
        };

        // The timed rounds. One decision = the arm's GPU commands of one frame. A window sends `inner` decisions and ends
        // with glFinish (a wait, not a read-back): the wall time of the window less the window overhead, / inner, so the
        // command submission, the driver and the GPU work are all inside. Nothing is read back from the GPU here.
        const int totalRounds = repeats > 0 ? warmup + repeats : 0;
        std::vector<std::size_t> order(nArms);
        for (int round = 0; round < totalRounds; ++round) {
            const bool record = round >= warmup;
            // Seeded arm order for this round; frames run in order, arms interleaved in that order.
            for (std::size_t i = 0; i < nArms; ++i) order[i] = i;
            std::mt19937 rng(orderSeed + static_cast<std::uint32_t>(round));
            std::shuffle(order.begin(), order.end(), rng);
            for (int f = 0; f < frames; ++f) {
                for (const std::size_t ai : order) {
                    const Arm& arm = arms[ai];
                    const bool onion = IsOnion(arm);
                    const bool recompute = arm.kind == "every" || (arm.kind == "fixed" && f % arm.fixedK == 0);
                    double lookupNs = 0.0;
                    if (onion) {
                        // Reported only: the lookup alone (the gated window below sends it again with the network passes).
                        glFinish();
                        const auto l0 = Clock::now();
                        for (int k = 0; k < inner; ++k) run.IssueLookup(ai, f);
                        glFinish();
                        lookupNs = perDecision(l0, Clock::now());
                    }
                    glFinish();
                    const auto t0 = Clock::now();
                    for (int k = 0; k < inner; ++k) run.Issue(ai, f, onion, recompute);
                    glFinish();
                    const auto t1 = Clock::now();
                    if (record) {
                        const std::size_t fi = static_cast<std::size_t>(f);
                        series[ai].ns[fi].push_back(perDecision(t0, t1));
                        series[ai].lookup[fi].push_back(lookupNs);
                        // The GPU's own time, in a separate window (outside the wall time above): the same decisions again.
                        glFinish();
                        run.BeginGpuTimer();
                        for (int k = 0; k < inner; ++k) run.Issue(ai, f, onion, recompute);
                        run.EndGpuTimer();
                        glFinish();
                        series[ai].gpu[fi].push_back(run.GpuTimerNs() / inner);
                    }
                }
            }
        }

        const auto clockRounds = Clock::now();

        // The UNTIMED verification pass: every arm once more, frame by frame, and now the arm's state and served answer are
        // read back. Recorded: the GPU's decision and the CPU's (LocateFast / ServesFast), the answer's hash, the cells that
        // differ from the every-frame arm's GPU answer and from the CPU path's answer (--ref). Nothing here is timed.
        std::size_t everyArm = nArms;
        for (std::size_t ai = 0; ai < nArms && everyArm == nArms; ++ai)
            if (arms[ai].kind == "every") everyArm = ai;
        std::vector<std::size_t> verifyOrder;
        if (everyArm < nArms) verifyOrder.push_back(everyArm);
        for (std::size_t ai = 0; ai < nArms; ++ai)
            if (ai != everyArm) verifyOrder.push_back(ai);
        std::vector<std::uint8_t> everyBytes, bytes;
        if (everyArm < nArms) everyBytes.resize(static_cast<std::size_t>(frames) * width);
        for (const std::size_t ai : verifyOrder) {
            const Arm& arm = arms[ai];
            Series& s = series[ai];
            const bool onion = IsOnion(arm);
            for (int f = 0; f < frames; ++f) {
                const std::size_t fi = static_cast<std::size_t>(f);
                const bool recompute = arm.kind == "every" || (arm.kind == "fixed" && f % arm.fixedK == 0);
                run.Issue(ai, f, onion, recompute);
                int anchor = -1, hit = 0;
                run.ReadServed(ai, anchor, hit, bytes);
                s.recompute[fi] = onion ? (hit ? 0 : 1) : (recompute ? 1 : 0);
                s.replayRecompute[fi] = s.recompute[fi];
                if (onion) {
                    s.anchor[fi] = anchor;
                    s.hit[fi] = hit;
                    const double* p = &poses[fi * 6];
                    const int ca = LocateFast(*arm.env, p);
                    const bool ch = ca >= 0 && (arm.kind == "nearest" || ServesFast(*arm.env, ca, p, p + 3));
                    s.replayRecompute[fi] = ch ? 0 : 1;
                    if (ca != anchor) s.replayRecompute[fi] += 2;   // 2 or 3: the Python replay's rule locates another anchor
                }
                s.hash[fi] = Fnv1a(bytes.data(), bytes.size());
                if (ai == everyArm) std::copy(bytes.begin(), bytes.end(), everyBytes.begin() + static_cast<std::ptrdiff_t>(fi * width));
                if (everyArm < nArms) s.diffEvery[fi] = CountDiff(bytes.data(), &everyBytes[fi * width], width);
                if (ref) s.diffBuild[fi] = CountDiff(bytes.data(), &ref->bytes[fi * width], width);
            }
        }
        if (glGetError() != GL_NO_ERROR) throw std::runtime_error("OpenGL reported an error during the run");
        const auto clockVerify = Clock::now();
        // Seconds of the three parts (context, buffers and programs; the timed rounds; the verification): the flow's time estimate.
        const double setupS = ns(clockStart, clockSetup) * 1e-9, roundsS = ns(clockSetup, clockRounds) * 1e-9;
        const double verifyS = ns(clockRounds, clockVerify) * 1e-9;

        // Outputs. ns is the gated time of one decision. check_ns is the lookup-only window (onion arms); infer_ns is the
        // rest of the decision (ns - check_ns, not below 0): the network passes, empty on a hit. gpu_ns: the GPU's own
        // GL_TIME_ELAPSED over the gated window, per decision (reported).
        {
            std::ofstream fr(outPrefix + "_frames.csv");
            if (!fr) throw std::runtime_error("cannot write " + outPrefix + "_frames.csv");
            fr << "# tool=nosp_x131_onion_anchor rows=" << rows << " in_dim=" << inDim << " out_dim=" << outDim
               << " decode=" << decodeArg << " cut=" << cut << " frames=" << frames << " path_frames=" << pathFrames
               << " warmup=" << warmup << " repeats=" << repeats << " inner=" << inner << " order_seed=" << orderSeed
               << " inference=gpu_compute gl=" << ctx.major << '.' << ctx.minor << " renderer=" << ctx.renderer
               << " passes=" << run.Passes() << " width=" << width << " window_overhead_ns=" << overheadNs
               << " timing=wall_to_glFinish_less_window_overhead_per_decision"
               << " lookup=gpu_fp64 setup_s=" << setupS << " rounds_s=" << roundsS << " verify_s=" << verifyS << "\n";
            fr << "path,frame,arm,recompute,anchor,hit,ns,check_ns,infer_ns,gpu_ns,out_hash,cells,diff_vs_every,diff_vs_build,"
                  "replay_recompute\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    const Series& s = series[ai];
                    char hex[17];
                    std::snprintf(hex, sizeof(hex), "%016llx", static_cast<unsigned long long>(s.hash[fi]));
                    const double total = Median(s.ns[fi]), look = Median(s.lookup[fi]);
                    fr << f / pathFrames << ',' << f % pathFrames << ',' << arms[ai].name << ',' << s.recompute[fi] << ','
                       << s.anchor[fi] << ',' << s.hit[fi] << ',' << total << ',' << look << ',' << std::max(total - look, 0.0)
                       << ',' << Median(s.gpu[fi]) << ',' << hex << ',' << width << ',' << s.diffEvery[fi] << ','
                       << s.diffBuild[fi] << ',' << s.replayRecompute[fi] << '\n';
                }
            }
        }
        {
            std::ofstream ph(outPrefix + "_phases.csv");
            if (!ph) throw std::runtime_error("cannot write " + outPrefix + "_phases.csv");
            ph << "# sums and quantiles of per-frame medians; renderer=" << ctx.renderer << "\n";
            ph << "arm,frames,recomputed,ns_sum,check_ns_sum,gpu_ns_sum,p50_ns,p95_ns,p99_ns,hits,misses,no_anchor,hit_share,"
                  "miss_share,frames_differ_vs_build,cells_differ_vs_build,decisions_differ_vs_replay\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                const Series& s = series[ai];
                double total = 0.0, look = 0.0, gpu = 0.0;
                long long cellsBuild = 0;
                int recomputed = 0, hits = 0, noAnchor = 0, framesBuild = 0, decisions = 0;
                std::vector<double> per;
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    per.push_back(Median(s.ns[fi]));
                    total += per.back();
                    look += Median(s.lookup[fi]);
                    gpu += Median(s.gpu[fi]);
                    recomputed += s.recompute[fi];
                    hits += s.hit[fi];
                    noAnchor += IsOnion(arms[ai]) && s.anchor[fi] < 0 ? 1 : 0;
                    framesBuild += s.diffBuild[fi] > 0 ? 1 : 0;
                    cellsBuild += std::max<long long>(s.diffBuild[fi], 0);
                    decisions += s.replayRecompute[fi] != s.recompute[fi] ? 1 : 0;
                }
                const double nf = static_cast<double>(frames);
                ph << arms[ai].name << ',' << frames << ',' << recomputed << ',' << total << ',' << look << ',' << gpu << ','
                   << Quantile(per, 0.50) << ',' << Quantile(per, 0.95) << ',' << Quantile(per, 0.99) << ',' << hits << ','
                   << recomputed << ',' << noAnchor << ',' << (frames - recomputed) / nf << ',' << recomputed / nf << ','
                   << (ref ? framesBuild : -1) << ',' << (ref ? cellsBuild : -1) << ',' << decisions << '\n';
            }
        }
        std::printf("x131 replay (GPU compute, %s): %d frames, %zu arms, %d warmup + %d repeats, inner %d, done\n",
                    ctx.renderer.c_str(), frames, nArms, warmup, repeats, inner);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x131: %s\n", e.what());
        return 1;
    }
}
