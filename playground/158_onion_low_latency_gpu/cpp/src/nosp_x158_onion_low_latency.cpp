// Idea 158 - onion low-latency inference on the GPU: the tool. Plan: .ignore/implementation/plan_onion_low_latency_gpu.md.
//
// Everything of one frame runs on the GPU and is timed: the lookup of the arm (the anchored onion of idea 131 with
// its entry and miss rules, or winner 125's ball cache on the GPU, or the every-frame network), the network (compute
// passes, weights in a storage buffer, the 5 camera features computed in the shader from the pose), the compaction of
// the kept groups into an index buffer (atomic counter), and the draw (glDrawElementsIndirect, back-face culling on).
// The timed path reads nothing back and uses no ONNX Runtime. The arms "whole" (no compute, all triangles) and "fixed"
// (one pooled mask, compacted once at setup) are the baselines.
//
// Inputs (little-endian binary, written by scripts/run_flow.py; magics checked):
//   --mesh M     "X158MSH1" u32 V, T, G; f32 verts[V][3]; u32 tris[T][3] (triangles ordered by group); u32 gfirst[G+1]
//   --poses P    "X158POS1" u32 N; f64 rows[N][6] (position xyz, view direction xyz), one camera path
//   --net N      "X158NET1" the network (the layout of idea 131's X131NET1); input width 5 (camera features)
//   --tree T     "X158TRE1" (decode tree only): u32 N, G; i32 left[N], right[N], group[N]; u8 removable[G]
//   --decode     threshold | tree:<tau>   (threshold: out width G; tree: out width N, tau on the raw value, as idea 100)
//   --env E      "X131ENV2" the anchors' envelope (idea 131's file; its centre is the rig, used by the features)
//   --store S    "X158STO1" u32 A, G; u8 filled[A]; u8 rows[A][G] (the anchors' answers, premeasured where filled = 1)
//   --fallback F "X158MSK1" u32 G; u8 mask[G] (the pooled mask: drawn before any answer; also the fixed arm's mask)
//   --ref R      "X158REF1" u32 F, G; u8 answers[F][G] (every-frame answers of the flow, for the untimed check)
// Arms: --arm NAME=whole | NAME=fixed | NAME=every | NAME=live:<slots> | NAME=onion:<prefetch 0|1>
// Other: --unit-radius X --live-scale S --cover-rad C --margin M --prefetch-ahead K --fovy DEG --width W --height H
//        --near N --far F --warmup W --repeats R --order-seed S --out PREFIX
// Outputs: <out>_frames.csv (arm, round, frame, wall_ns, gpu_ns) and <out>_decisions.csv (untimed verification: arm,
//          frame, kind, hit, anchor, src, kept, diff_vs_ref) and <out>_summary.txt (p50 / p95 / p99 per arm).
// kind: 0 hit (anchor served), 1 anchor entry empty (last served, anchor filled), 2 miss (last served, pose filled or ball
// filled), 9 none (whole and fixed arms).
// --self-check: the GPU network against the CPU rule (both decodes), the onion lookup / entry / miss rule and the live
// ball rule against CPU simulations, and the kept triangle counts. Synthetic inputs; no file is read.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX

#include <windows.h>

#include <GL/gl.h>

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
#include <optional>
#include <initializer_list>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

// Hybrid-graphics hints: the driver gives the discrete GPU when the exe starts.
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

constexpr int kBins = 16;
constexpr int kDirs = 32;
constexpr int kEdges = 8;
constexpr int kHalfBins = kBins / 2;
constexpr double kPi = 3.14159265358979323846;
constexpr std::uint32_t kNone = 0xFFFFFFFFu;

// State buffer indices (uint). Shared by the shaders below.
constexpr std::uint32_t ST_ANCHOR = 0, ST_HIT = 1, ST_SRC = 2, ST_LAST = 3, ST_FILL = 4, ST_KEPT = 5, ST_COUNTER = 6,
                        ST_KIND = 7, ST_Q0_ON = 8, ST_Q0_DST = 9, ST_Q1_ON = 10, ST_Q1_DST = 11, ST_HINT = 12, ST_CLOCK = 13,
                        ST_SIZE = 16;

// ---- file reading ----------------------------------------------------------------------------------------------------------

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
        if (b_.size() < off_ + n || std::memcmp(b_.data() + off_, m, n) != 0) throw std::runtime_error(std::string("bad magic, want ") + m);
        off_ += n;
    }
    bool AtEnd() const { return off_ == b_.size(); }

private:
    const std::vector<std::uint8_t>& b_;
    std::size_t off_ = 0;
};

// The anchors' envelope (idea 131's X131ENV2, struct layout in its tool).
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
    return e;
}

struct Tree {
    std::vector<std::int32_t> left, right, group;
    std::vector<std::uint8_t> removable;
};

Tree ReadTree(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158TRE1");
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    Tree t;
    c.Take(hdr[0], t.left);
    c.Take(hdr[0], t.right);
    c.Take(hdr[0], t.group);
    c.Take(hdr[1], t.removable);
    if (!c.AtEnd()) throw std::runtime_error("tree file: trailing bytes");
    return t;
}

// The network (magic "X158NET1", the layout of idea 131's X131NET1): u32 L, sigmoid; u32 in[L], out[L] interleaved; then per
// layer f32 W[out][in] and f32 b[out]. Hidden layers are ReLU.
struct Net {
    std::vector<int> in, out;
    std::vector<std::vector<float>> w, b;
    bool sigmoid = false;
    int Layers() const { return static_cast<int>(in.size()); }
};

Net ReadNet(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158NET1");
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
    if (n.in[0] != 5) throw std::runtime_error("network file: the camera network has 5 input features");
    return n;
}

// The decision threshold on the value BEFORE the final Sigmoid: logit(tau) in double (as idea 131).
float CutOf(const Net& net, float tau) {
    if (!net.sigmoid) return tau;
    const double t = static_cast<double>(tau);
    if (!(t > 0.0)) return -std::numeric_limits<float>::infinity();
    if (!(t < 1.0)) return std::numeric_limits<float>::infinity();
    return static_cast<float>(std::log(t / (1.0 - t)));
}

// The plain C++ forward (the layer sums in index order): the value before the final Sigmoid.
void CpuLogits(const Net& net, const float* x, std::vector<float>& out) {
    std::vector<float> cur(x, x + net.in[0]), next;
    for (int l = 0; l < net.Layers(); ++l) {
        next.assign(static_cast<std::size_t>(net.out[l]), 0.0f);
        for (int j = 0; j < net.out[l]; ++j) {
            float acc = net.b[l][static_cast<std::size_t>(j)];
            const float* wr = &net.w[l][static_cast<std::size_t>(j) * net.in[l]];
            for (int i = 0; i < net.in[l]; ++i) acc += wr[i] * cur[static_cast<std::size_t>(i)];
            next[static_cast<std::size_t>(j)] = (l + 1 < net.Layers()) ? std::max(acc, 0.0f) : acc;
        }
        cur.swap(next);
    }
    out = cur;
}

// The camera features (idea 100's rule, as the shader computes them): unit direction of (camera - rig), log(|d| / unit), 1.
void CamFeatures(const double* p, const double* rig, double unit, float* f) {
    const double d0 = p[0] - rig[0], d1 = p[1] - rig[1], d2 = p[2] - rig[2];
    const double r = std::sqrt(d0 * d0 + d1 * d1 + d2 * d2);
    const double rr = r > 0.0 ? r : 1e-12;
    f[0] = static_cast<float>(d0 / rr);
    f[1] = static_cast<float>(d1 / rr);
    f[2] = static_cast<float>(d2 / rr);
    f[3] = static_cast<float>(std::log(rr / unit));
    f[4] = 1.0f;
}

// ---- CPU rules (the self-check's reference; the GPU runs the same operations) -----------------------------------------------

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
    for (int k = 0; k < kDirs; ++k) {
        const double dot = v0 * e.dirs[k * 3] + v1 * e.dirs[k * 3 + 1] + v2 * e.dirs[k * 3 + 2];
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

// Idea 100's drawn mask on the CPU (as idea 131's DecodeInto, tree case): kept or not removable.
void TreeMaskCpu(const Tree& t, const float* out, float tau, std::uint8_t* answer, int width) {
    std::vector<std::uint8_t> kept(static_cast<std::size_t>(width), 0);
    std::vector<std::int32_t> stack{0};
    while (!stack.empty()) {
        const std::int32_t n = stack.back();
        stack.pop_back();
        if (out[n] < tau) continue;
        if (t.left[static_cast<std::size_t>(n)] < 0) {
            kept[static_cast<std::size_t>(t.group[static_cast<std::size_t>(n)])] = 1;
        } else {
            stack.push_back(t.left[static_cast<std::size_t>(n)]);
            stack.push_back(t.right[static_cast<std::size_t>(n)]);
        }
    }
    for (int g = 0; g < width; ++g) answer[g] = (kept[g] || !t.removable[static_cast<std::size_t>(g)]) ? 1 : 0;
}

// ---- scene inputs ----------------------------------------------------------------------------------------------------------

struct Mesh {
    std::uint32_t V = 0, T = 0, G = 0;
    std::vector<float> verts;
    std::vector<std::uint32_t> tris, gfirst;
};

Mesh ReadMesh(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158MSH1");
    std::vector<std::uint32_t> hdr;
    c.Take(3, hdr);
    Mesh m;
    m.V = hdr[0];
    m.T = hdr[1];
    m.G = hdr[2];
    c.Take(static_cast<std::size_t>(m.V) * 3, m.verts);
    c.Take(static_cast<std::size_t>(m.T) * 3, m.tris);
    c.Take(static_cast<std::size_t>(m.G) + 1, m.gfirst);
    if (!c.AtEnd()) throw std::runtime_error("mesh file: trailing bytes");
    if (m.gfirst.front() != 0 || m.gfirst.back() != m.T) throw std::runtime_error("mesh file: group ranges do not cover the triangles");
    return m;
}

struct Poses {
    std::uint32_t N = 0;
    std::vector<double> rows;   // N x 6
};

Poses ReadPoses(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158POS1");
    std::vector<std::uint32_t> hdr;
    c.Take(1, hdr);
    Poses p;
    p.N = hdr[0];
    c.Take(static_cast<std::size_t>(p.N) * 6, p.rows);
    if (!c.AtEnd()) throw std::runtime_error("poses file: trailing bytes");
    return p;
}

// Byte tables: "X158STO1" (store: A, G, filled[A], rows[A][G]), "X158MSK1" (mask: G, bytes), "X158REF1" (F, G, answers).


struct StoreFile {
    std::uint32_t A = 0, G = 0;
    std::vector<std::uint8_t> filled, rows;
};

StoreFile ReadStore(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158STO1");
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    StoreFile s;
    s.A = hdr[0];
    s.G = hdr[1];
    c.Take(s.A, s.filled);
    c.Take(static_cast<std::size_t>(s.A) * s.G, s.rows);
    if (!c.AtEnd()) throw std::runtime_error("store file: trailing bytes");
    return s;
}

std::vector<std::uint8_t> ReadMask(const std::string& path, std::uint32_t G) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158MSK1");
    std::vector<std::uint32_t> hdr;
    c.Take(1, hdr);
    if (hdr[0] != G) throw std::runtime_error("mask file: width differs from the mesh's groups");
    std::vector<std::uint8_t> m;
    c.Take(G, m);
    if (!c.AtEnd()) throw std::runtime_error("mask file: trailing bytes");
    return m;
}

struct RefFile {
    std::uint32_t F = 0, G = 0;
    std::vector<std::uint8_t> answers;
};

RefFile ReadRef(const std::string& path) {
    const auto bytes = ReadBytes(path);
    Cursor c(bytes);
    c.Magic("X158REF1");
    std::vector<std::uint32_t> hdr;
    c.Take(2, hdr);
    RefFile r;
    r.F = hdr[0];
    r.G = hdr[1];
    c.Take(static_cast<std::size_t>(r.F) * r.G, r.answers);
    if (!c.AtEnd()) throw std::runtime_error("reference file: trailing bytes");
    return r;
}

// ---- the decision of the network: threshold (out width G) or tree (out width N, mask G) ------------------------------------

struct Decode {
    bool tree = false;
    float tau = 0.5f;       // threshold on the value before the Sigmoid (threshold decode), or the raw tree cut (tree)
    float cut = 0.0f;       // the cut the GPU compares with
    int width = 0;          // G, the mask width
    const Tree* t = nullptr;
};

// ---- OpenGL 4.3: hidden window (WGL), the entry points -------------------------------------------------------------------

using GLchar = char;
using GLsizeiptr = std::ptrdiff_t;
using GLintptr = std::ptrdiff_t;
using GLuint64 = std::uint64_t;
constexpr GLenum kComputeShader = 0x91B9, kVertexShader = 0x8B31, kFragmentShader = 0x8B30;
constexpr GLenum kCompileStatus = 0x8B81, kLinkStatus = 0x8B82, kInfoLogLength = 0x8B84;
constexpr GLenum kShaderStorageBuffer = 0x90D2, kDispatchIndirectBuffer = 0x90EE, kDrawIndirectBuffer = 0x8F3F;
constexpr GLenum kArrayBuffer = 0x8892, kElementArrayBuffer = 0x8893;
constexpr GLenum kDynamicCopy = 0x88EA, kStaticDraw = 0x88E4, kDynamicDraw = 0x88E8;
constexpr GLenum kTimeElapsed = 0x88BF, kQueryResult = 0x8866, kMajorVersion = 0x821B, kMinorVersion = 0x821C;
constexpr GLbitfield kStorageBarrier = 0x00002000, kCommandBarrier = 0x00000040, kElementBarrier = 0x00000002;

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
    void(APIENTRY* UniformMatrix4fv)(GLint, GLsizei, GLboolean, const GLfloat*) = nullptr;
    void(APIENTRY* GenBuffers)(GLsizei, GLuint*) = nullptr;
    void(APIENTRY* BindBuffer)(GLenum, GLuint) = nullptr;
    void(APIENTRY* BufferData)(GLenum, GLsizeiptr, const void*, GLenum) = nullptr;
    void(APIENTRY* BufferSubData)(GLenum, GLintptr, GLsizeiptr, const void*) = nullptr;
    void(APIENTRY* GetBufferSubData)(GLenum, GLintptr, GLsizeiptr, void*) = nullptr;
    void(APIENTRY* BindBufferBase)(GLenum, GLuint, GLuint) = nullptr;
    void(APIENTRY* DispatchCompute)(GLuint, GLuint, GLuint) = nullptr;
    void(APIENTRY* DispatchComputeIndirect)(GLintptr) = nullptr;
    void(APIENTRY* MemoryBarrier)(GLbitfield) = nullptr;
    void(APIENTRY* GenQueries)(GLsizei, GLuint*) = nullptr;
    void(APIENTRY* BeginQuery)(GLenum, GLuint) = nullptr;
    void(APIENTRY* EndQuery)(GLenum) = nullptr;
    void(APIENTRY* GetQueryObjectui64v)(GLuint, GLenum, GLuint64*) = nullptr;
    void(APIENTRY* GenVertexArrays)(GLsizei, GLuint*) = nullptr;
    void(APIENTRY* BindVertexArray)(GLuint) = nullptr;
    void(APIENTRY* VertexAttribPointer)(GLuint, GLint, GLenum, GLboolean, GLsizei, const void*) = nullptr;
    void(APIENTRY* EnableVertexAttribArray)(GLuint) = nullptr;
    void(APIENTRY* DrawElementsIndirect)(GLenum, GLenum, const void*) = nullptr;
};

template <typename T>
void LoadGl(T& fn, const char* name) {
    fn = reinterpret_cast<T>(wglGetProcAddress(name));
    if (!fn) throw std::runtime_error(std::string("GL entry point missing: ") + name);
}

class GlContext {
public:
    GlContext(int width, int height) {
        WNDCLASSA wc{};
        wc.style = CS_OWNDC;
        wc.lpfnWndProc = DefWindowProcA;
        wc.hInstance = GetModuleHandleA(nullptr);
        wc.lpszClassName = "nosp_x158_gl";
        RegisterClassA(&wc);
        RECT rc{0, 0, width, height};
        AdjustWindowRect(&rc, WS_OVERLAPPEDWINDOW, FALSE);
        hwnd_ = CreateWindowExA(0, wc.lpszClassName, "x158", WS_OVERLAPPEDWINDOW, 0, 0, rc.right - rc.left, rc.bottom - rc.top,
                                nullptr, nullptr, wc.hInstance, nullptr);
        if (!hwnd_) throw std::runtime_error("cannot create the hidden window");
        hdc_ = GetDC(hwnd_);
        PIXELFORMATDESCRIPTOR pfd{};
        pfd.nSize = sizeof(pfd);
        pfd.nVersion = 1;
        pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
        pfd.iPixelType = PFD_TYPE_RGBA;
        pfd.cColorBits = 32;
        pfd.cDepthBits = 24;
        const int pf = ChoosePixelFormat(hdc_, &pfd);
        if (pf == 0 || !SetPixelFormat(hdc_, pf, &pfd)) throw std::runtime_error("no OpenGL pixel format");
        const HGLRC legacy = wglCreateContext(hdc_);
        if (!legacy || !wglMakeCurrent(hdc_, legacy)) throw std::runtime_error("cannot create an OpenGL context");
        using CreateAttribs = HGLRC(WINAPI*)(HDC, HGLRC, const int*);
        const auto create = reinterpret_cast<CreateAttribs>(wglGetProcAddress("wglCreateContextAttribsARB"));
        if (!create) throw std::runtime_error("wglCreateContextAttribsARB is missing");
        const int attribs[] = {0x2091, 4, 0x2092, 3, 0x9126, 0x00000001, 0};
        rc_ = create(hdc_, nullptr, attribs);
        if (!rc_ || !wglMakeCurrent(hdc_, rc_)) throw std::runtime_error("the driver gave no OpenGL 4.3 core context");
        wglDeleteContext(legacy);
        glGetIntegerv(kMajorVersion, &major);
        glGetIntegerv(kMinorVersion, &minor);
        if (major < 4 || (major == 4 && minor < 3)) throw std::runtime_error("OpenGL 4.3 is needed for compute shaders");
        const auto* r = glGetString(GL_RENDERER);
        renderer = r ? reinterpret_cast<const char*>(r) : "unknown";
        for (char& ch : renderer)
            if (ch == ' ' || ch == ',') ch = '_';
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
        LoadGl(gl.UniformMatrix4fv, "glUniformMatrix4fv");
        LoadGl(gl.GenBuffers, "glGenBuffers");
        LoadGl(gl.BindBuffer, "glBindBuffer");
        LoadGl(gl.BufferData, "glBufferData");
        LoadGl(gl.BufferSubData, "glBufferSubData");
        LoadGl(gl.GetBufferSubData, "glGetBufferSubData");
        LoadGl(gl.BindBufferBase, "glBindBufferBase");
        LoadGl(gl.DispatchCompute, "glDispatchCompute");
        LoadGl(gl.DispatchComputeIndirect, "glDispatchComputeIndirect");
        LoadGl(gl.MemoryBarrier, "glMemoryBarrier");
        LoadGl(gl.GenQueries, "glGenQueries");
        LoadGl(gl.BeginQuery, "glBeginQuery");
        LoadGl(gl.EndQuery, "glEndQuery");
        LoadGl(gl.GetQueryObjectui64v, "glGetQueryObjectui64v");
        LoadGl(gl.GenVertexArrays, "glGenVertexArrays");
        LoadGl(gl.BindVertexArray, "glBindVertexArray");
        LoadGl(gl.VertexAttribPointer, "glVertexAttribPointer");
        LoadGl(gl.EnableVertexAttribArray, "glEnableVertexAttribArray");
        LoadGl(gl.DrawElementsIndirect, "glDrawElementsIndirect");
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

// ---- shaders ---------------------------------------------------------------------------------------------------------------

// One dense layer over one row (the query's features, or the previous layer's activations). SRC_FEATS 1: input is the
// query's feature row at QFEAT. OUT_KIND 0: ReLU into Acts; 1: raw value into Acts; 2: threshold (value >= cut) into the
// mask pool row the state names (QDST), the last layer of a threshold decode.
const char* const kLayerShader = R"GLSL(
layout(local_size_x = 64) in;
layout(std430, binding = 0) readonly buffer Weights { float w[]; };
layout(std430, binding = 1) readonly buffer Feats { float f[]; };
layout(std430, binding = 2) buffer Acts { float a[]; };
layout(std430, binding = 3) buffer Pool { uint pool[]; };
layout(std430, binding = 4) readonly buffer State { uint st[]; };
uniform uint inDim;
uniform uint outDim;
uniform uint wOff;
uniform uint bOff;
uniform uint srcOff;
uniform uint dstOff;
uniform uint groups;
uniform float cut;
void main() {
    uint j = gl_GlobalInvocationID.x;
    if (j >= outDim) return;
    float acc = w[bOff + j];
    uint wr = wOff + j * inDim;
#if SRC_FEATS
    for (uint i = 0u; i < inDim; ++i) acc += w[wr + i] * f[QFEAT + i];
#else
    for (uint i = 0u; i < inDim; ++i) acc += w[wr + i] * a[srcOff + i];
#endif
#if OUT_KIND == 0
    a[dstOff + j] = max(acc, 0.0);
#elif OUT_KIND == 1
    a[dstOff + j] = acc;
#else
    pool[st[QDST] * groups + j] = (acc >= cut) ? 1u : 0u;
#endif
}
)GLSL";

// Idea 100's drawn mask (as idea 131): a group is drawn when not removable or one of its leaves is alive (the leaf and every
// ancestor >= cut). Writes the pool row the state names (QDST).
const char* const kTreeShader = R"GLSL(
layout(local_size_x = 64) in;
layout(std430, binding = 2) readonly buffer Acts { float a[]; };
layout(std430, binding = 3) buffer Pool { uint pool[]; };
layout(std430, binding = 4) readonly buffer State { uint st[]; };
layout(std430, binding = 9) readonly buffer TreeBuf { int t[]; };
uniform uint srcOff;
uniform uint groupCount;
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
            n = t[uint(n)];
        }
        drawn = alive;
    }
    pool[st[QDST] * groupCount + g] = drawn ? 1u : 0u;
}
)GLSL";

// The camera features of a point, the lookups' common part (double, as the CPU rule; log in float: the one rounding).
const char* const kLookupCommon = R"GLSL(
#define ST_ANCHOR 0u
#define ST_HIT 1u
#define ST_SRC 2u
#define ST_LAST 3u
#define ST_FILL 4u
#define ST_KEPT 5u
#define ST_COUNTER 6u
#define ST_KIND 7u
#define ST_Q0_ON 8u
#define ST_Q0_DST 9u
#define ST_Q1_ON 10u
#define ST_Q1_DST 11u
#define ST_HINT 12u
#define ST_CLOCK 13u
layout(std430, binding = 1) buffer Feats { float feat[]; };
layout(std430, binding = 4) buffer State { uint st[]; };
layout(std430, binding = 5) buffer Args { uint args[]; };
layout(std430, binding = 6) readonly buffer Env { double e[]; };
layout(std430, binding = 8) readonly buffer Poses { double pose[]; };
layout(std430, binding = 14) buffer Live { double lv[]; };
layout(std430, binding = 15) buffer Meta { uint meta[]; };
layout(std430, binding = 16) buffer Flags { uint flag[]; };
uniform uint frame;
uniform uint nCuts;
uniform uint nAnch;
uniform uint nSlots;
uniform uint nPasses;
uniform uint passGroups[16];
uniform uint offCut;
uniform uint offDirs;
uniform uint offApos;
uniform uint offAunit;
uniform uint offR2;
uniform uint offCosb;
uniform uint offEdges;
uniform uint prefetchOn;
uniform uint prefetchAhead;

void WriteFeat(uint q, dvec3 p) {
    dvec3 d = p - dvec3(e[0], e[1], e[2]);
    precise double r2 = d.x * d.x + d.y * d.y + d.z * d.z;
    double r = sqrt(r2);
    double rr = (r > 0.0) ? r : 1e-12;
    feat[q * 5u + 0u] = float(d.x / rr);
    feat[q * 5u + 1u] = float(d.y / rr);
    feat[q * 5u + 2u] = float(d.z / rr);
    feat[q * 5u + 3u] = log(float(rr / e[3]));
    feat[q * 5u + 4u] = 1.0;
}

int Locate(dvec3 p) {
    precise double v0 = p.x - e[0];
    precise double v1 = p.y - e[1];
    precise double v2 = p.z - e[2];
    precise double d2 = v0 * v0 + v1 * v1 + v2 * v2;
    if (!(d2 > 0.0)) return -1;
    uint shell = nCuts;
    for (uint s = 0u; s < nCuts; ++s) {
        if (d2 <= e[offCut + s]) { shell = s; break; }
    }
    int cell = 0;
    double best = 0.0;
    for (int k = 0; k < 32; ++k) {
        uint o = offDirs + uint(k) * 3u;
        precise double dp = v0 * e[o] + v1 * e[o + 1u] + v2 * e[o + 2u];
        if (k == 0 || dp > best) { best = dp; cell = k; }
    }
    return int(shell) * 32 + cell;
}

bool ServesE(dvec3 p, dvec3 v, int a) {
    uint a3 = offApos + uint(a) * 3u;
    precise double d0 = p.x - e[a3];
    precise double d1 = p.y - e[a3 + 1u];
    precise double d2 = p.z - e[a3 + 2u];
    precise double dist2 = d0 * d0 + d1 * d1 + d2 * d2;
    double wx = -d0, wz = -d2;
    int base = 0;
    int bin = 8;
    if (!(wx == 0.0 && wz == 0.0)) {
        if (!(wz > 0.0 || (wz == 0.0 && wx > 0.0))) { wx = -wx; wz = -wz; base = 8; }
        int cnt = 0;
        for (int k = 1; k < 8; ++k) {
            uint eo = offEdges + uint(k) * 2u;
            precise double side = e[eo] * wz - e[eo + 1u] * wx;
            if (side >= 0.0) ++cnt;
        }
        bin = base + cnt;
    }
    uint idx = uint(a) * 16u + uint(bin);
    if (!(dist2 <= e[offR2 + idx])) return false;
    uint u3 = offAunit + uint(a) * 3u;
    precise double dv = v.x * e[u3] + v.y * e[u3 + 1u] + v.z * e[u3 + 2u];
    precise double nv2 = v.x * v.x + v.y * v.y + v.z * v.z;
    double nv = sqrt(nv2);
    double cb = e[offCosb + idx];
    if (!(nv > 0.0)) return cb <= 0.0;
    precise double rhs = cb * nv;
    return dv >= rhs;
}

void SetPasses(uint q, uint on, uint dstFlag) {
    for (uint p = 0u; p < nPasses; ++p) {
        uint o = (q * nPasses + p) * 3u;
        args[o] = (on != 0u) ? passGroups[p] : 0u;
        args[o + 1u] = 1u;
        args[o + 2u] = 1u;
    }
}
)GLSL";

// Onion (idea 131's lookup with the entry and miss rules of plan section 1.1). Query 0: a miss fills the pose (into one of
// two fill rows: nAnch + 1 + fill) or an empty anchor (into its own row). Query 1 (prefetch): an empty anchor the pose will
// reach next, filled now.
const char* const kLookupOnion = R"GLSL(
layout(local_size_x = 1) in;
void main() {
    uint pb = frame * 6u;
    dvec3 p = dvec3(pose[pb], pose[pb + 1u], pose[pb + 2u]);
    dvec3 v = dvec3(pose[pb + 3u], pose[pb + 4u], pose[pb + 5u]);
    int a = Locate(p);
    uint kind = 2u;
    if (a >= 0 && flag[uint(a)] == 0u) kind = 1u;
    else if (a >= 0 && ServesE(p, v, a)) kind = 0u;
    uint src = (kind == 0u) ? uint(a) : st[ST_LAST];
    uint q0on = 0u, q0dst = 0u, q1on = 0u, q1dst = 0u;
    if (kind == 1u) {
        q0on = 1u;
        q0dst = uint(a);
        flag[uint(a)] = 1u;
        WriteFeat(0u, dvec3(e[offApos + uint(a) * 3u], e[offApos + uint(a) * 3u + 1u], e[offApos + uint(a) * 3u + 2u]));
    } else if (kind == 2u) {
        q0on = 1u;
        q0dst = nAnch + 1u + st[ST_FILL];
        WriteFeat(0u, p);
    }
    if (prefetchOn != 0u && frame > 0u) {
        uint pq = (frame - 1u) * 6u;
        dvec3 pl = dvec3(pose[pq], pose[pq + 1u], pose[pq + 2u]);
        dvec3 pp = p + double(prefetchAhead) * (p - pl);
        int pa = Locate(pp);
        if (pa >= 0 && flag[uint(pa)] == 0u) {
            q1on = 1u;
            q1dst = uint(pa);
            flag[uint(pa)] = 1u;
            uint pa3 = offApos + uint(pa) * 3u;
            WriteFeat(1u, dvec3(e[pa3], e[pa3 + 1u], e[pa3 + 2u]));
        }
    }
    st[ST_ANCHOR] = (a >= 0) ? uint(a) : 0xFFFFFFFFu;
    st[ST_HIT] = (kind == 0u) ? 1u : 0u;
    st[ST_SRC] = src;
    st[ST_KIND] = kind;
    st[ST_Q0_ON] = q0on;
    st[ST_Q0_DST] = q0dst;
    st[ST_Q1_ON] = q1on;
    st[ST_Q1_DST] = q1dst;
    SetPasses(0u, q0on, 0u);
    SetPasses(1u, q1on, 0u);
}
)GLSL";

// Live ball cache (winner 125's rule on the GPU): the hint slot first, then the first used slot whose ball holds the point;
// a miss takes the first unused slot or the least recently used one, stores the ball and fills the slot (query 0).
const char* const kLookupLive = R"GLSL(
layout(local_size_x = 1) in;
bool Inside(uint s, dvec3 p) {
    dvec3 d = dvec3(lv[4u * s], lv[4u * s + 1u], lv[4u * s + 2u]) - p;
    precise double d2 = d.x * d.x + d.y * d.y + d.z * d.z;
    double r = lv[4u * s + 3u];
    return d2 <= r * r;
}
void main() {
    uint pb = frame * 6u;
    dvec3 p = dvec3(pose[pb], pose[pb + 1u], pose[pb + 2u]);
    dvec3 dc = p - dvec3(e[0], e[1], e[2]);
    double dist = sqrt(dc.x * dc.x + dc.y * dc.y + dc.z * dc.z);
    double rad = e[4] * dist;
    uint hint = st[ST_HINT];
    int found = -1;
    if (hint < nSlots && meta[2u * hint] != 0u && Inside(hint, p)) {
        found = int(hint);
    } else {
        for (uint s = 0u; s < nSlots; ++s) {
            if (meta[2u * s] != 0u && Inside(s, p)) { found = int(s); break; }
        }
    }
    uint clock = st[ST_CLOCK] + 1u;
    st[ST_CLOCK] = clock;
    st[ST_ANCHOR] = 0xFFFFFFFFu;
    if (found >= 0) {
        uint s = uint(found);
        meta[2u * s + 1u] = clock;
        st[ST_HINT] = s;
        st[ST_KIND] = 0u;
        st[ST_HIT] = 1u;
        st[ST_SRC] = s;
        st[ST_Q0_ON] = 0u;
        st[ST_Q0_DST] = 0u;
        SetPasses(0u, 0u, 0u);
    } else {
        int v = -1;
        for (uint s = 0u; s < nSlots; ++s) {
            if (meta[2u * s] == 0u) { v = int(s); break; }
        }
        if (v < 0) {
            uint best = 0xFFFFFFFFu;
            for (uint s = 0u; s < nSlots; ++s) {
                if (meta[2u * s + 1u] < best) { best = meta[2u * s + 1u]; v = int(s); }
            }
        }
        uint w = uint(v);
        lv[4u * w] = p.x;
        lv[4u * w + 1u] = p.y;
        lv[4u * w + 2u] = p.z;
        lv[4u * w + 3u] = rad;
        meta[2u * w] = 1u;
        meta[2u * w + 1u] = clock;
        st[ST_HINT] = w;
        st[ST_KIND] = 2u;
        st[ST_HIT] = 0u;
        st[ST_SRC] = w;
        st[ST_Q0_ON] = 1u;
        st[ST_Q0_DST] = w;
        WriteFeat(0u, p);
        SetPasses(0u, 1u, 0u);
    }
    SetPasses(1u, 0u, 0u);
    st[ST_Q1_ON] = 0u;
    st[ST_Q1_DST] = 0u;
}
)GLSL";

// Every frame: the network on the pose into row 0.
const char* const kLookupEvery = R"GLSL(
layout(local_size_x = 1) in;
void main() {
    uint pb = frame * 6u;
    dvec3 p = dvec3(pose[pb], pose[pb + 1u], pose[pb + 2u]);
    WriteFeat(0u, p);
    st[ST_ANCHOR] = 0xFFFFFFFFu;
    st[ST_HIT] = 0u;
    st[ST_SRC] = 0u;
    st[ST_KIND] = 2u;
    st[ST_Q0_ON] = 1u;
    st[ST_Q0_DST] = 0u;
    st[ST_Q1_ON] = 0u;
    st[ST_Q1_DST] = 0u;
    SetPasses(0u, 1u, 0u);
    SetPasses(1u, 0u, 0u);
}
)GLSL";

// Compaction, pass 1: every kept group's triangles are copied into the index buffer at an offset reserved by an atomic add.
const char* const kCompactShader = R"GLSL(
layout(local_size_x = 64) in;
layout(std430, binding = 3) readonly buffer Pool { uint pool[]; };
layout(std430, binding = 4) buffer State { uint st[]; };
layout(std430, binding = 10) writeonly buffer Compact { uint idx[]; };
layout(std430, binding = 11) readonly buffer Tris { uint tri[]; };
layout(std430, binding = 12) readonly buffer GFirst { uint gf[]; };
uniform uint G;
void main() {
    uint g = gl_GlobalInvocationID.x;
    if (g >= G) return;
    if (pool[st[2] * G + g] == 0u) return;
    uint t0 = gf[g];
    uint t1 = gf[g + 1u];
    if (t1 <= t0) return;
    uint off = atomicAdd(st[6], (t1 - t0) * 3u);
    for (uint t = t0; t < t1; ++t) {
        uint o = off + (t - t0) * 3u;
        idx[o] = tri[t * 3u];
        idx[o + 1u] = tri[t * 3u + 1u];
        idx[o + 2u] = tri[t * 3u + 2u];
    }
}
)GLSL";

// Compaction, pass 2 (one thread): the indirect draw command, the kept triangle count, the counter reset, and the onion's
// commit of the served mask (a hit: the anchor's row is the last served; a miss with a pose fill: that fill row, and the
// other fill row is next).
const char* const kFinalShader = R"GLSL(
layout(local_size_x = 1) in;
layout(std430, binding = 4) buffer State { uint st[]; };
layout(std430, binding = 17) writeonly buffer Cmd { uint cmd[]; };
void main() {
    uint counter = st[6];
    cmd[0] = counter;
    cmd[1] = 1u;
    cmd[2] = 0u;
    cmd[3] = 0u;
    cmd[4] = 0u;
    st[5] = counter / 3u;
    st[6] = 0u;
    uint kind = st[7];
    if (kind == 0u) {
        st[3] = st[2];
    } else if (kind == 2u && st[8] == 1u) {
        st[3] = st[9];
        st[4] = 1u - st[4];
    }
}
)GLSL";

const char* const kDrawVs = R"GLSL(
#version 430
layout(location = 0) in vec3 pos;
uniform mat4 vp;
void main() { gl_Position = vp * vec4(pos, 1.0); }
)GLSL";

const char* const kDrawFs = R"GLSL(
#version 430
out vec4 colour;
void main() { colour = vec4(0.75, 0.80, 0.90, 1.0); }
)GLSL";

GLuint CompileStage(const Gl& gl, GLenum type, const std::string& src) {
    const GLuint sh = gl.CreateShader(type);
    const char* p = src.c_str();
    gl.ShaderSource(sh, 1, &p, nullptr);
    gl.CompileShader(sh);
    GLint ok = 0;
    gl.GetShaderiv(sh, kCompileStatus, &ok);
    if (!ok) {
        char log[4096] = {0};
        gl.GetShaderInfoLog(sh, sizeof(log) - 1, nullptr, log);
        throw std::runtime_error(std::string("shader does not compile: ") + log);
    }
    return sh;
}

GLuint LinkProgram(const Gl& gl, std::initializer_list<GLuint> shaders) {
    const GLuint prog = gl.CreateProgram();
    for (const GLuint s : shaders) gl.AttachShader(prog, s);
    gl.LinkProgram(prog);
    GLint ok = 0;
    gl.GetProgramiv(prog, kLinkStatus, &ok);
    if (!ok) {
        char log[4096] = {0};
        gl.GetProgramInfoLog(prog, sizeof(log) - 1, nullptr, log);
        throw std::runtime_error(std::string("program does not link: ") + log);
    }
    for (const GLuint s : shaders) gl.DeleteShader(s);
    return prog;
}

GLuint Compute(const Gl& gl, const std::string& defines, const char* body) {
    return LinkProgram(gl, {CompileStage(gl, kComputeShader, "#version 430\n" + defines + body)});
}

GLuint MakeBuffer(const Gl& gl, std::size_t bytes, const void* data, GLenum usage) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(kShaderStorageBuffer, id);
    gl.BufferData(kShaderStorageBuffer, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 16)), bytes ? data : nullptr, usage);
    return id;
}

// ---- the arms and the runner -----------------------------------------------------------------------------------------------

enum class ArmKind { Whole, Fixed, Every, Live, Onion };

struct ArmSpec {
    std::string name;
    ArmKind kind = ArmKind::Every;
    int slots = 0;
    int prefetch = 0;
};

ArmSpec ParseArm(const std::string& text) {
    const auto eq = text.find('=');
    if (eq == std::string::npos) throw std::runtime_error("--arm needs NAME=KIND[:PARAM]: " + text);
    ArmSpec a;
    a.name = text.substr(0, eq);
    const std::string rest = text.substr(eq + 1);
    const auto colon = rest.find(':');
    const std::string kind = rest.substr(0, colon);
    const std::string param = colon == std::string::npos ? "" : rest.substr(colon + 1);
    if (kind == "whole") {
        a.kind = ArmKind::Whole;
    } else if (kind == "fixed") {
        a.kind = ArmKind::Fixed;
    } else if (kind == "every") {
        a.kind = ArmKind::Every;
    } else if (kind == "live") {
        a.kind = ArmKind::Live;
        a.slots = std::stoi(param);
        if (a.slots < 1 || a.slots > 512) throw std::runtime_error("--arm live:<slots> needs 1 to 512 slots: " + text);
    } else if (kind == "onion") {
        a.kind = ArmKind::Onion;
        a.prefetch = std::stoi(param);
        if (a.prefetch != 0 && a.prefetch != 1) throw std::runtime_error("--arm onion:<prefetch> needs 0 or 1: " + text);
    } else {
        throw std::runtime_error("unknown arm kind: " + text);
    }
    return a;
}

// Everything the runner needs about the scene. The envelope's centre is the rig; the camera features use it.
struct Scene {
    Mesh mesh;
    Net net;
    bool tree = false;
    float tau = 0.0f, cut = 0.0f;   // tau as given; cut = CutOf(net, tau), the value the GPU compares with
    Tree treeData;
    Envelope env;
    std::uint32_t A = 0;
    std::vector<std::uint8_t> storeRows, storeFilled, fallback;
    std::vector<float> vp;          // frames x 16, column-major
    std::vector<double> poses;      // frames x 6
    std::uint32_t frames = 0;
    double unitRadius = 1.0, liveScale = 1.0, coverRad = 0.5, margin = 0.1;
    int prefetchAhead = 3;
};

// The view-projection of one frame (column-major, GL): look-at from the position along the view direction, then perspective.
void ViewProjection(const double* pos, const double* view, double fovyDeg, double aspect, double zn, double zf, float* m) {
    double f[3] = {view[0], view[1], view[2]};
    const double fn = std::sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    for (double& v : f) v /= (fn > 0 ? fn : 1.0);
    double up[3] = {0.0, 1.0, 0.0};
    double s[3] = {f[1] * up[2] - f[2] * up[1], f[2] * up[0] - f[0] * up[2], f[0] * up[1] - f[1] * up[0]};
    if (std::sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]) < 1e-9) {
        up[0] = 0.0;
        up[1] = 0.0;
        up[2] = 1.0;
        s[0] = f[1] * up[2] - f[2] * up[1];
        s[1] = f[2] * up[0] - f[0] * up[2];
        s[2] = f[0] * up[1] - f[1] * up[0];
    }
    const double sn = std::sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2]);
    for (double& v : s) v /= sn;
    const double u[3] = {s[1] * f[2] - s[2] * f[1], s[2] * f[0] - s[0] * f[2], s[0] * f[1] - s[1] * f[0]};
    const double t = std::tan(fovyDeg * kPi / 360.0);
    const double V[4][4] = {
        {s[0], s[1], s[2], -(s[0] * pos[0] + s[1] * pos[1] + s[2] * pos[2])},
        {u[0], u[1], u[2], -(u[0] * pos[0] + u[1] * pos[1] + u[2] * pos[2])},
        {-f[0], -f[1], -f[2], f[0] * pos[0] + f[1] * pos[1] + f[2] * pos[2]},
        {0.0, 0.0, 0.0, 1.0}};
    const double P[4][4] = {{1.0 / (aspect * t), 0, 0, 0},
                            {0, 1.0 / t, 0, 0},
                            {0, 0, (zf + zn) / (zn - zf), 2.0 * zf * zn / (zn - zf)},
                            {0, 0, -1.0, 0}};
    for (int c = 0; c < 4; ++c)
        for (int r = 0; r < 4; ++r) {
            double acc = 0.0;
            for (int k = 0; k < 4; ++k) acc += P[r][k] * V[k][c];
            m[c * 4 + r] = static_cast<float>(acc);
        }
}

struct EnvOff {
    GLuint cut = 0, dirs = 0, apos = 0, aunit = 0, r2 = 0, cosb = 0, edges = 0;
};

class Runner {
public:
    Runner(const Gl& gl, const Scene& sc, const std::vector<ArmSpec>& arms) : gl_(gl), sc_(sc), arms_(arms) {
        const Net& net = sc.net;
        G_ = sc.mesh.G;
        if (sc.tree) {
            if (net.out.back() != static_cast<int>(sc.treeData.left.size()))
                throw std::runtime_error("network output width differs from the tree's nodes");
        } else if (net.out.back() != static_cast<int>(G_)) {
            throw std::runtime_error("network output width differs from the mesh's groups");
        }
        std::vector<float> weights;
        std::vector<GLuint> wOff, bOff;
        for (int l = 0; l < net.Layers(); ++l) {
            wOff.push_back(static_cast<GLuint>(weights.size()));
            weights.insert(weights.end(), net.w[l].begin(), net.w[l].end());
            bOff.push_back(static_cast<GLuint>(weights.size()));
            weights.insert(weights.end(), net.b[l].begin(), net.b[l].end());
        }
        GLuint widest = 1;
        for (int v : net.out) widest = std::max<GLuint>(widest, static_cast<GLuint>(v));
        weights_ = MakeBuffer(gl, weights.size() * sizeof(float), weights.data(), kStaticDraw);
        feats_ = MakeBuffer(gl, 2 * 5 * sizeof(float), nullptr, kDynamicCopy);
        acts_ = MakeBuffer(gl, static_cast<std::size_t>(widest) * 2 * sizeof(float), nullptr, kDynamicCopy);
        poses_ = MakeBuffer(gl, sc.poses.size() * sizeof(double), sc.poses.data(), kStaticDraw);
        const std::vector<double> head = {sc.env.centre[0], sc.env.centre[1], sc.env.centre[2], sc.unitRadius,
                                          2.0 * sc.liveScale * std::sin(0.5 * sc.coverRad) * (1.0 + sc.margin)};
        env_ = BuildEnv(sc.env, head);
        env_buf_ = MakeBuffer(gl, env_.size() * sizeof(double), env_.data(), kStaticDraw);
        if (sc.tree) BuildTree(sc.treeData);

        // The network passes, for two query slots (0: the frame's fill, 1: the prefetch fill). The last layer writes the mask
        // row the state names (threshold) or the node values (tree, then the tree pass writes the mask).
        for (int q = 0; q < 2; ++q) {
            for (int l = 0; l < net.Layers(); ++l) {
                const bool last = l + 1 == net.Layers();
                const int kind = !last ? 0 : (sc.tree ? 1 : 2);
                const std::string defs = "#define SRC_FEATS " + std::string(l == 0 ? "1" : "0") + "\n#define OUT_KIND " +
                                         std::to_string(kind) + "\n#define QFEAT " + std::to_string(q * 5) + "\n#define QDST " +
                                         std::to_string(q == 0 ? ST_Q0_DST : ST_Q1_DST) + "\n";
                Pass p;
                p.prog = Compute(gl, defs, kLayerShader);
                const GLuint count = static_cast<GLuint>(net.out[l]);
                const GLuint src = (l % 2 == 1) ? 0u : widest, dst = (l % 2 == 1) ? widest : 0u;
                gl.UseProgram(p.prog);
                Set(p.prog, "inDim", static_cast<GLuint>(net.in[l]));
                Set(p.prog, "outDim", count);
                Set(p.prog, "wOff", wOff[l]);
                Set(p.prog, "bOff", bOff[l]);
                Set(p.prog, "srcOff", src);
                Set(p.prog, "dstOff", dst);
                Set(p.prog, "groups", static_cast<GLuint>(G_));
                gl.Uniform1f(gl.GetUniformLocation(p.prog, "cut"), sc.cut);
                p.groups = (count + 63u) / 64u;
                passes_[q].push_back(p);
                lastOut_ = dst;
            }
            if (sc.tree) {
                Pass p;
                const std::string defs = "#define QDST " + std::to_string(q == 0 ? ST_Q0_DST : ST_Q1_DST) + "\n";
                p.prog = Compute(gl, defs, kTreeShader);
                gl.UseProgram(p.prog);
                Set(p.prog, "srcOff", lastOut_);
                Set(p.prog, "groupCount", static_cast<GLuint>(G_));
                Set(p.prog, "offRemovable", offRemovable_);
                Set(p.prog, "offStart", offStart_);
                Set(p.prog, "offLeaves", offLeaves_);
                gl.Uniform1f(gl.GetUniformLocation(p.prog, "cut"), sc.cut);
                p.groups = (G_ + 63u) / 64u;
                passes_[q].push_back(p);
            }
        }
        NP_ = static_cast<GLuint>(passes_[0].size());
        if (NP_ > 16) throw std::runtime_error("too many passes");
        compact_ = Compute(gl, "", kCompactShader);
        gl.UseProgram(compact_);
        Set(compact_, "G", G_);
        final_ = Compute(gl, "", kFinalShader);
        draw_ = LinkProgram(gl, {CompileStage(gl, kVertexShader, kDrawVs), CompileStage(gl, kFragmentShader, kDrawFs)});
        vpLoc_ = gl.GetUniformLocation(draw_, "vp");

        gl.GenBuffers(1, &vbo_);
        gl.BindBuffer(kArrayBuffer, vbo_);
        gl.BufferData(kArrayBuffer, static_cast<GLsizeiptr>(sc.mesh.verts.size() * sizeof(float)), sc.mesh.verts.data(), kStaticDraw);
        tris_ = MakeBuffer(gl, sc.mesh.tris.size() * sizeof(std::uint32_t), sc.mesh.tris.data(), kStaticDraw);
        gfirst_ = MakeBuffer(gl, sc.mesh.gfirst.size() * sizeof(std::uint32_t), sc.mesh.gfirst.data(), kStaticDraw);

        glEnable(GL_DEPTH_TEST);
        glEnable(GL_CULL_FACE);
        glCullFace(GL_BACK);
        glFrontFace(GL_CCW);
        glDepthFunc(GL_LESS);

        for (const ArmSpec& spec : arms_) arms_gpu_.push_back(BuildArm(spec));
        gl.GenQueries(1, &query_);
        glFinish();
        if (glGetError() != GL_NO_ERROR) throw std::runtime_error("OpenGL reported an error while the scene was set up");
    }

    std::size_t Arms() const { return arms_gpu_.size(); }
    std::uint32_t Groups() const { return G_; }
    std::uint32_t Passes() const { return NP_; }

    // Untimed: the arm's state at its start (store rows and flags, fallback, ball slots, counters). The fixed arm's pooled
    // mask is compacted here, once.
    void Reset(std::size_t i) {
        ArmGpu& a = arms_gpu_[i];
        const ArmSpec& spec = arms_[i];
        if (spec.kind == ArmKind::Whole) {
            glFinish();
            return;
        }
        std::vector<std::uint32_t> st(ST_SIZE, 0u);
        st[ST_ANCHOR] = kNone;
        st[ST_HINT] = kNone;
        if (spec.kind == ArmKind::Onion) {
            std::vector<std::uint8_t> rows(static_cast<std::size_t>(sc_.A + 3) * G_, 0);
            std::copy(sc_.storeRows.begin(), sc_.storeRows.end(), rows.begin());
            std::copy(sc_.fallback.begin(), sc_.fallback.end(), rows.begin() + static_cast<std::ptrdiff_t>(sc_.A * G_));
            UploadPool(a, rows);
            std::vector<std::uint32_t> flags(sc_.A + 1, 0u);
            for (std::uint32_t k = 0; k < sc_.A; ++k) flags[k] = sc_.storeFilled[k] ? 1u : 0u;
            gl_.BindBuffer(kShaderStorageBuffer, a.flags);
            gl_.BufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(flags.size() * sizeof(std::uint32_t)), flags.data());
            st[ST_LAST] = sc_.A;
        } else if (spec.kind == ArmKind::Live) {
            UploadPool(a, std::vector<std::uint8_t>(static_cast<std::size_t>(spec.slots) * G_, 0));
            const std::vector<std::uint32_t> meta(static_cast<std::size_t>(spec.slots) * 2, 0u);
            gl_.BindBuffer(kShaderStorageBuffer, a.meta);
            gl_.BufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(meta.size() * sizeof(std::uint32_t)), meta.data());
        } else if (spec.kind == ArmKind::Every) {
            UploadPool(a, std::vector<std::uint8_t>(G_, 0));
        } else {
            UploadPool(a, sc_.fallback);   // fixed
        }
        gl_.BindBuffer(kShaderStorageBuffer, a.state);
        gl_.BufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(st.size() * sizeof(std::uint32_t)), st.data());
        if (spec.kind == ArmKind::Fixed) {
            RunCompaction(i);
        } else {
            const std::vector<std::uint32_t> cmd{0u, 1u, 0u, 0u, 0u};
            gl_.BindBuffer(kDrawIndirectBuffer, a.cmd);
            gl_.BufferSubData(kDrawIndirectBuffer, 0, static_cast<GLsizeiptr>(cmd.size() * sizeof(std::uint32_t)), cmd.data());
        }
        glFinish();
    }

    // The timed path: the frame's commands only (clear, lookup, network passes, compaction, draw). Nothing is read back.
    void Frame(std::size_t i, std::uint32_t frame) const {
        const ArmGpu& a = arms_gpu_[i];
        const ArmSpec& spec = arms_[i];
        glClearColor(0.05f, 0.05f, 0.07f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        if (spec.kind != ArmKind::Whole && spec.kind != ArmKind::Fixed) RunCompute(i, frame);
        gl_.UseProgram(draw_);
        gl_.UniformMatrix4fv(vpLoc_, 1, GL_FALSE, sc_.vp.data() + static_cast<std::size_t>(frame) * 16);
        gl_.BindVertexArray(a.vao);
        if (spec.kind == ArmKind::Whole) {
            glDrawElements(GL_TRIANGLES, static_cast<GLsizei>(sc_.mesh.tris.size()), GL_UNSIGNED_INT, nullptr);
        } else {
            gl_.BindBuffer(kDrawIndirectBuffer, a.cmd);
            gl_.DrawElementsIndirect(GL_TRIANGLES, GL_UNSIGNED_INT, nullptr);
        }
    }

    void BeginGpuTimer() const { gl_.BeginQuery(kTimeElapsed, query_); }
    void EndGpuTimer() const { gl_.EndQuery(kTimeElapsed); }
    // After glFinish only.
    double GpuTimerNs() const {
        GLuint64 ns = 0;
        gl_.GetQueryObjectui64v(query_, kQueryResult, &ns);
        return static_cast<double>(ns);
    }

    // UNTIMED (after glFinish): the arm's state words.
    void ReadState(std::size_t i, std::uint32_t out[ST_SIZE]) const {
        glFinish();
        gl_.BindBuffer(kShaderStorageBuffer, arms_gpu_[i].state);
        gl_.GetBufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(ST_SIZE * sizeof(std::uint32_t)), out);
    }

    // UNTIMED: one mask row of the arm's pool (G bytes).
    void ReadRow(std::size_t i, std::uint32_t row, std::vector<std::uint8_t>& mask) const {
        glFinish();
        std::vector<std::uint32_t> wide(G_);
        gl_.BindBuffer(kShaderStorageBuffer, arms_gpu_[i].pool);
        gl_.GetBufferSubData(kShaderStorageBuffer, static_cast<GLintptr>(static_cast<std::size_t>(row) * G_ * sizeof(std::uint32_t)),
                             static_cast<GLsizeiptr>(G_ * sizeof(std::uint32_t)), wide.data());
        mask.resize(G_);
        for (std::uint32_t g = 0; g < G_; ++g) mask[g] = static_cast<std::uint8_t>(wide[g]);
    }

    // UNTIMED: the whole pool (rows) and the anchors' flags of an onion arm, after its run.
    void ReadPool(std::size_t i, std::vector<std::uint8_t>& rows, std::vector<std::uint32_t>& flags) const {
        glFinish();
        const std::size_t n = arms_gpu_[i].rows;
        std::vector<std::uint32_t> wide(n * G_);
        gl_.BindBuffer(kShaderStorageBuffer, arms_gpu_[i].pool);
        gl_.GetBufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(wide.size() * sizeof(std::uint32_t)), wide.data());
        rows.resize(wide.size());
        for (std::size_t k = 0; k < wide.size(); ++k) rows[k] = static_cast<std::uint8_t>(wide[k]);
        flags.assign(sc_.A + 1, 0u);
        gl_.BindBuffer(kShaderStorageBuffer, arms_gpu_[i].flags);
        gl_.GetBufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(flags.size() * sizeof(std::uint32_t)), flags.data());
    }

private:
    struct Pass {
        GLuint prog = 0, groups = 0;
    };
    struct ArmGpu {
        GLuint pool = 0, state = 0, args = 0, flags = 0, live = 0, meta = 0, compact = 0, cmd = 0, vao = 0, lookup = 0;
        GLint lookupFrame = -1;
        std::size_t rows = 1;
    };

    void Set(GLuint prog, const char* name, GLuint v) const { gl_.Uniform1ui(gl_.GetUniformLocation(prog, name), v); }

    std::vector<double> BuildEnv(const Envelope& e, std::vector<double> head) {
        std::vector<double> buf = head;
        auto put = [&buf](const std::vector<double>& v) {
            const GLuint off = static_cast<GLuint>(buf.size());
            buf.insert(buf.end(), v.begin(), v.end());
            return off;
        };
        envOff_.cut = put(e.cut2);
        envOff_.dirs = put(e.dirs);
        envOff_.apos = put(e.apos);
        envOff_.aunit = put(e.aunit);
        std::vector<double> r2 = e.r2;
        for (std::size_t i = 0; i < r2.size(); ++i)
            if (!e.cal[i]) r2[i] = -1.0;   // a bin that is not calibrated never serves (the squared distance is >= 0)
        envOff_.r2 = put(r2);
        envOff_.cosb = put(e.cosb);
        envOff_.edges = put(e.edges);
        return buf;
    }

    void BuildTree(const Tree& t) {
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
        offRemovable_ = static_cast<GLuint>(buf.size());
        for (std::size_t i = 0; i < g; ++i) buf.push_back(t.removable[i] ? 1 : 0);
        offStart_ = static_cast<GLuint>(buf.size());
        std::int32_t run = 0;
        for (std::size_t i = 0; i < g; ++i) {
            buf.push_back(run);
            run += static_cast<std::int32_t>(leaves[i].size());
        }
        buf.push_back(run);
        offLeaves_ = static_cast<GLuint>(buf.size());
        for (std::size_t i = 0; i < g; ++i) buf.insert(buf.end(), leaves[i].begin(), leaves[i].end());
        tree_buf_ = MakeBuffer(gl_, buf.size() * sizeof(std::int32_t), buf.data(), kStaticDraw);
    }

    void UploadPool(const ArmGpu& a, const std::vector<std::uint8_t>& rows) const {
        std::vector<std::uint32_t> wide(rows.begin(), rows.end());
        gl_.BindBuffer(kShaderStorageBuffer, a.pool);
        gl_.BufferSubData(kShaderStorageBuffer, 0, static_cast<GLsizeiptr>(wide.size() * sizeof(std::uint32_t)), wide.data());
    }

    ArmGpu BuildArm(const ArmSpec& spec) {
        ArmGpu a;
        a.rows = spec.kind == ArmKind::Onion ? static_cast<std::size_t>(sc_.A + 3)
                 : spec.kind == ArmKind::Live ? static_cast<std::size_t>(spec.slots)
                                              : 1u;
        const std::vector<std::uint32_t> zeros(std::max<std::size_t>(a.rows * G_, 16), 0u);
        a.pool = MakeBuffer(gl_, zeros.size() * sizeof(std::uint32_t), zeros.data(), kDynamicCopy);
        std::vector<std::uint32_t> st(ST_SIZE, 0u);
        st[ST_ANCHOR] = kNone;
        st[ST_HINT] = kNone;
        a.state = MakeBuffer(gl_, st.size() * sizeof(std::uint32_t), st.data(), kDynamicCopy);
        a.args = MakeBuffer(gl_, static_cast<std::size_t>(2) * NP_ * 3 * sizeof(std::uint32_t) + 16, nullptr, kDynamicCopy);
        const std::vector<std::uint32_t> flags(sc_.A + 1, 0u);
        a.flags = MakeBuffer(gl_, flags.size() * sizeof(std::uint32_t), flags.data(), kDynamicCopy);
        const std::vector<double> live(static_cast<std::size_t>(std::max(spec.slots, 1)) * 4, 0.0);
        a.live = MakeBuffer(gl_, live.size() * sizeof(double), live.data(), kDynamicCopy);
        const std::vector<std::uint32_t> meta(static_cast<std::size_t>(std::max(spec.slots, 1)) * 2, 0u);
        a.meta = MakeBuffer(gl_, meta.size() * sizeof(std::uint32_t), meta.data(), kDynamicCopy);
        const std::vector<std::uint32_t> cmd{0u, 1u, 0u, 0u, 0u};
        a.cmd = MakeBuffer(gl_, cmd.size() * sizeof(std::uint32_t), cmd.data(), kDynamicCopy);
        a.compact = MakeBuffer(gl_, static_cast<std::size_t>(sc_.mesh.T) * 3 * sizeof(std::uint32_t), nullptr, kDynamicCopy);

        const char* body = nullptr;
        std::string lookupSrc;
        if (spec.kind == ArmKind::Every) body = kLookupEvery;
        if (spec.kind == ArmKind::Live) body = kLookupLive;
        if (spec.kind == ArmKind::Onion) body = kLookupOnion;
        if (body) {
            lookupSrc = std::string(kLookupCommon) + body;
            a.lookup = Compute(gl_, "", lookupSrc.c_str());
            gl_.UseProgram(a.lookup);
            a.lookupFrame = gl_.GetUniformLocation(a.lookup, "frame");
            Set(a.lookup, "nCuts", static_cast<GLuint>(sc_.env.cut2.size()));
            Set(a.lookup, "nAnch", sc_.A);
            Set(a.lookup, "nSlots", static_cast<GLuint>(spec.slots));
            Set(a.lookup, "nPasses", NP_);
            std::vector<GLuint> groups;
            for (const Pass& p : passes_[0]) groups.push_back(p.groups);
            gl_.Uniform1uiv(gl_.GetUniformLocation(a.lookup, "passGroups"), static_cast<GLsizei>(groups.size()), groups.data());
            Set(a.lookup, "offCut", envOff_.cut);
            Set(a.lookup, "offDirs", envOff_.dirs);
            Set(a.lookup, "offApos", envOff_.apos);
            Set(a.lookup, "offAunit", envOff_.aunit);
            Set(a.lookup, "offR2", envOff_.r2);
            Set(a.lookup, "offCosb", envOff_.cosb);
            Set(a.lookup, "offEdges", envOff_.edges);
            Set(a.lookup, "prefetchOn", static_cast<GLuint>(spec.prefetch));
            Set(a.lookup, "prefetchAhead", static_cast<GLuint>(sc_.prefetchAhead));
        }
        // The index buffer: the whole mesh's for the whole arm, the arm's compacted list otherwise.
        const GLuint ebo = spec.kind == ArmKind::Whole ? tris_ : a.compact;
        gl_.GenVertexArrays(1, &a.vao);
        gl_.BindVertexArray(a.vao);
        gl_.BindBuffer(kArrayBuffer, vbo_);
        gl_.VertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 3 * sizeof(float), nullptr);
        gl_.EnableVertexAttribArray(0);
        gl_.BindBuffer(kElementArrayBuffer, ebo);
        gl_.BindVertexArray(0);
        return a;
    }

    // Binds the arm's buffers and the shared ones at their binding points.
    void BindArm(std::size_t i) const {
        const ArmGpu& a = arms_gpu_[i];
        gl_.BindBufferBase(kShaderStorageBuffer, 0, weights_);
        gl_.BindBufferBase(kShaderStorageBuffer, 1, feats_);
        gl_.BindBufferBase(kShaderStorageBuffer, 2, acts_);
        gl_.BindBufferBase(kShaderStorageBuffer, 3, a.pool);
        gl_.BindBufferBase(kShaderStorageBuffer, 4, a.state);
        gl_.BindBufferBase(kShaderStorageBuffer, 5, a.args);
        gl_.BindBufferBase(kShaderStorageBuffer, 6, env_buf_);
        gl_.BindBufferBase(kShaderStorageBuffer, 8, poses_);
        gl_.BindBufferBase(kShaderStorageBuffer, 9, tree_buf_ ? tree_buf_ : env_buf_);
        gl_.BindBufferBase(kShaderStorageBuffer, 10, a.compact);
        gl_.BindBufferBase(kShaderStorageBuffer, 11, tris_);
        gl_.BindBufferBase(kShaderStorageBuffer, 12, gfirst_);
        gl_.BindBufferBase(kShaderStorageBuffer, 14, a.live);
        gl_.BindBufferBase(kShaderStorageBuffer, 15, a.meta);
        gl_.BindBufferBase(kShaderStorageBuffer, 16, a.flags);
        gl_.BindBufferBase(kShaderStorageBuffer, 17, a.cmd);
    }

    // Compaction and the final pass (the fixed arm at reset; the compute arms each frame).
    void RunCompaction(std::size_t i) const {
        BindArm(i);
        gl_.UseProgram(compact_);
        gl_.DispatchCompute((G_ + 63u) / 64u, 1, 1);
        gl_.MemoryBarrier(kStorageBarrier);
        gl_.UseProgram(final_);
        gl_.DispatchCompute(1, 1, 1);
        gl_.MemoryBarrier(kStorageBarrier | kCommandBarrier | kElementBarrier);
    }

    // The arm's lookup, then the query passes (indirect dispatch from the arguments the lookup wrote: zero groups when a
    // query is idle), then the compaction of the served mask and the final pass.
    void RunCompute(std::size_t i, std::uint32_t frame) const {
        const ArmGpu& a = arms_gpu_[i];
        const ArmSpec& spec = arms_[i];
        BindArm(i);
        gl_.UseProgram(a.lookup);
        gl_.Uniform1ui(a.lookupFrame, frame);
        gl_.DispatchCompute(1, 1, 1);
        gl_.MemoryBarrier(kStorageBarrier | kCommandBarrier);
        const std::size_t queries = spec.kind == ArmKind::Every ? 1 : 2;
        gl_.BindBuffer(kDispatchIndirectBuffer, a.args);
        for (std::size_t q = 0; q < queries; ++q) {
            for (std::size_t p = 0; p < passes_[q].size(); ++p) {
                gl_.UseProgram(passes_[q][p].prog);
                gl_.DispatchComputeIndirect(static_cast<GLintptr>((q * NP_ + p) * 3 * sizeof(GLuint)));
                gl_.MemoryBarrier(kStorageBarrier);
            }
        }
        RunCompaction(i);
    }

    const Gl& gl_;
    const Scene& sc_;
    std::vector<ArmSpec> arms_;
    GLuint G_ = 0, NP_ = 0, lastOut_ = 0, offRemovable_ = 0, offStart_ = 0, offLeaves_ = 0;
    GLuint weights_ = 0, feats_ = 0, acts_ = 0, poses_ = 0, env_buf_ = 0, tree_buf_ = 0, tris_ = 0, gfirst_ = 0, vbo_ = 0;
    GLuint compact_ = 0, final_ = 0, draw_ = 0, query_ = 0;
    GLint vpLoc_ = -1;
    EnvOff envOff_;
    std::vector<double> env_;
    std::vector<Pass> passes_[2];
    std::vector<ArmGpu> arms_gpu_;
};

// ---- synthetic inputs (self-check) -------------------------------------------------------------------------------------------

// The envelope of the self-check: the six report shells around a centre, Fibonacci directions, random bounds (the lookup
// constants as onion_anchor_core.lookup_tables computes them).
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

// A synthetic scene: G groups of random triangles (ordered by group), a random network (threshold: width G; tree: width of
// a complete binary tree over G leaves), poses around the envelope, a random store (2/3 of the anchors filled), a fallback.
Scene MakeSyntheticScene(std::mt19937_64& rng, bool tree, std::uint32_t G, std::uint32_t frames) {
    Scene sc;
    sc.mesh.G = G;
    std::uniform_real_distribution<float> uf(-1.0f, 1.0f);
    std::vector<std::uint32_t> gfirst{0};
    for (std::uint32_t g = 0; g < G; ++g) {
        const int k = 2 + static_cast<int>(rng() % 4);
        for (int t = 0; t < k; ++t) {
            const std::uint32_t base = g * 6 + static_cast<std::uint32_t>(t % 2) * 3;
            sc.mesh.tris.push_back(base);
            sc.mesh.tris.push_back(base + 1);
            sc.mesh.tris.push_back(base + 2);
        }
        gfirst.push_back(static_cast<std::uint32_t>(sc.mesh.tris.size() / 3));
    }
    sc.mesh.T = static_cast<std::uint32_t>(sc.mesh.tris.size() / 3);
    sc.mesh.gfirst = gfirst;
    sc.mesh.V = G * 6;
    for (std::uint32_t v = 0; v < sc.mesh.V * 3; ++v) sc.mesh.verts.push_back(uf(rng));
    // Triangles index only the first 3 vertices of their group block (valid indices, deterministic).
    sc.env = SyntheticEnvelope(rng);
    sc.A = sc.env.A;
    sc.tree = tree;
    sc.tau = 0.0f;
    sc.net.sigmoid = false;
    std::normal_distribution<float> nd(0.0f, 1.0f);
    const int out = tree ? static_cast<int>(2 * G - 1) : static_cast<int>(G);
    const std::vector<int> dims = {5, 12, out};
    for (std::size_t l = 0; l + 1 < dims.size(); ++l) {
        sc.net.in.push_back(dims[l]);
        sc.net.out.push_back(dims[l + 1]);
        std::vector<float> w(static_cast<std::size_t>(dims[l]) * dims[l + 1]), b(static_cast<std::size_t>(dims[l + 1]));
        const float scale = 1.0f / std::sqrt(static_cast<float>(dims[l]));
        for (float& v : w) v = nd(rng) * scale;
        for (float& v : b) v = 0.1f * nd(rng);
        sc.net.w.push_back(std::move(w));
        sc.net.b.push_back(std::move(b));
    }
    if (tree) {
        const std::uint32_t N = 2 * G - 1;
        for (std::uint32_t i = 0; i < N; ++i) {
            const bool inner = i < G - 1;
            sc.treeData.left.push_back(inner ? static_cast<std::int32_t>(2 * i + 1) : -1);
            sc.treeData.right.push_back(inner ? static_cast<std::int32_t>(2 * i + 2) : -1);
            sc.treeData.group.push_back(inner ? -1 : static_cast<std::int32_t>(i - (G - 1)));
        }
        for (std::uint32_t g = 0; g < G; ++g) sc.treeData.removable.push_back(rng() % 3 == 0 ? 1 : 0);
    }
    sc.cut = CutOf(sc.net, sc.tau);
    std::uniform_real_distribution<double> uc(-1.0, 1.0), ul(std::log(0.2), std::log(12.0));
    sc.poses.assign(static_cast<std::size_t>(frames) * 6, 0.0);
    for (std::uint32_t i = 0; i < frames; ++i) {
        double* q = &sc.poses[static_cast<std::size_t>(i) * 6];
        if (i % 2 == 0) {
            const std::size_t an = static_cast<std::size_t>(rng() % sc.A);
            for (int j = 0; j < 3; ++j) q[j] = sc.env.apos[an * 3 + j] + 0.4 * sc.env.r0 * uc(rng);
            for (int j = 0; j < 3; ++j) q[3 + j] = sc.env.aview[an * 3 + j] + 0.2 * uc(rng);
        } else {
            double dx = uc(rng), dy = uc(rng), dz = uc(rng);
            const double nn = std::sqrt(dx * dx + dy * dy + dz * dz) + 1e-9;
            const double rad = std::exp(ul(rng)) * sc.env.r0;
            q[0] = sc.env.centre[0] + rad * dx / nn;
            q[1] = sc.env.centre[1] + rad * dy / nn;
            q[2] = sc.env.centre[2] + rad * dz / nn;
            for (int j = 0; j < 3; ++j) q[3 + j] = uc(rng);
        }
    }
    sc.frames = frames;
    sc.vp.assign(static_cast<std::size_t>(frames) * 16, 0.0f);
    for (std::uint32_t i = 0; i < frames; ++i)
        ViewProjection(&sc.poses[static_cast<std::size_t>(i) * 6], &sc.poses[static_cast<std::size_t>(i) * 6 + 3], 60.0, 16.0 / 9.0,
                       0.01, 1000.0, &sc.vp[static_cast<std::size_t>(i) * 16]);
    sc.storeRows.assign(static_cast<std::size_t>(sc.A) * G, 0);
    for (auto& v : sc.storeRows) v = rng() % 2 ? 1 : 0;
    sc.storeFilled.assign(sc.A, 0);
    for (std::uint32_t a = 0; a < sc.A; ++a) sc.storeFilled[a] = (rng() % 3) != 0 ? 1 : 0;
    sc.fallback.assign(G, 0);
    for (auto& v : sc.fallback) v = rng() % 2 ? 1 : 0;
    sc.unitRadius = 1.0;
    sc.liveScale = 1.0;
    sc.coverRad = 0.5;
    sc.margin = 0.1;
    sc.prefetchAhead = 3;
    return sc;
}

// The CPU mirror of the network: the mask of a camera position (threshold: value >= cut; tree: idea 100's drawn mask), and
// whether a value is so close to its cut that the float rounding of the GPU's log could decide it either way.
struct CpuMask {
    std::vector<std::uint8_t> mask;
    bool ambiguous = false;
};

CpuMask CpuNetMask(const Scene& sc, const double* pos) {
    float f[5];
    CamFeatures(pos, sc.env.centre, sc.unitRadius, f);
    std::vector<float> vals;
    CpuLogits(sc.net, f, vals);
    CpuMask m;
    m.mask.assign(sc.mesh.G, 0);
    constexpr float kEps = 1e-4f;
    if (!sc.tree) {
        for (std::uint32_t g = 0; g < sc.mesh.G; ++g) {
            m.mask[g] = vals[g] >= sc.cut ? 1 : 0;
            if (std::fabs(vals[g] - sc.cut) < kEps) m.ambiguous = true;
        }
    } else {
        for (const float v : vals)
            if (std::fabs(v - sc.cut) < kEps) m.ambiguous = true;
        TreeMaskCpu(sc.treeData, vals.data(), sc.cut, m.mask.data(), static_cast<int>(sc.mesh.G));
    }
    return m;
}

// Triangles of the kept groups.
std::uint64_t KeptTriangles(const Scene& sc, const std::vector<std::uint8_t>& mask) {
    std::uint64_t n = 0;
    for (std::uint32_t g = 0; g < sc.mesh.G; ++g)
        if (mask[g]) n += sc.mesh.gfirst[g + 1] - sc.mesh.gfirst[g];
    return n;
}

// Hard and soft differences of two masks (soft: the CPU value is within rounding of its cut, so it may decide either way).
long long CountHardDiff(const std::vector<std::uint8_t>& a, const std::vector<std::uint8_t>& b, bool ambiguous) {
    if (ambiguous) return 0;
    long long d = 0;
    for (std::size_t i = 0; i < a.size(); ++i) d += a[i] != b[i] ? 1 : 0;
    return d;
}

// ---- timing and output ------------------------------------------------------------------------------------------------------

double Quantile(std::vector<double> v, double q) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const double pos = std::ceil(q * static_cast<double>(v.size())) - 1.0;
    return v[static_cast<std::size_t>(std::min(std::max(pos, 0.0), static_cast<double>(v.size() - 1)))];
}

double NowNs() {
    return std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

struct Args {
    std::map<std::string, std::string> kv;
    std::vector<std::string> arms;
    bool selfCheck = false;
    std::string Get(const char* key, const char* def = "") const {
        const auto it = kv.find(key);
        return it == kv.end() ? std::string(def) : it->second;
    }
    bool Has(const char* key) const { return kv.count(key) != 0; }
};

Args ParseArgs(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string s = argv[i];
        if (s == "--self-check") {
            a.selfCheck = true;
            continue;
        }
        if (s.rfind("--", 0) != 0 || i + 1 >= argc) throw std::runtime_error("bad argument " + s);
        if (s == "--arm") a.arms.push_back(argv[++i]);
        else a.kv[s.substr(2)] = argv[++i];
    }
    return a;
}

// Decode spec: "threshold:<tau>" or "tree:<tau>".
void ParseDecode(const std::string& text, Scene& sc) {
    const auto colon = text.find(':');
    const std::string kind = text.substr(0, colon);
    if (colon == std::string::npos) throw std::runtime_error("--decode needs threshold:<tau> or tree:<tau>");
    sc.tau = std::stof(text.substr(colon + 1));
    if (kind == "threshold") sc.tree = false;
    else if (kind == "tree") sc.tree = true;
    else throw std::runtime_error("--decode needs threshold or tree");
    sc.cut = CutOf(sc.net, sc.tau);
}

// Real inputs: the files named by the flow (magics checked by each reader).
Scene LoadScene(const Args& a) {
    Scene sc;
    sc.mesh = ReadMesh(a.Get("mesh"));
    const Poses p = ReadPoses(a.Get("poses"));
    sc.poses = p.rows;
    sc.frames = p.N;
    sc.net = ReadNet(a.Get("net"));
    sc.env = ReadEnvelope(a.Get("env"));
    sc.A = sc.env.A;
    ParseDecode(a.Get("decode", "threshold:0"), sc);
    if (sc.tree) sc.treeData = ReadTree(a.Get("tree"));
    if (sc.net.out.back() != (sc.tree ? static_cast<int>(sc.treeData.left.size()) : static_cast<int>(sc.mesh.G)))
        throw std::runtime_error("the network's output width does not match the decode");
    if (!a.Get("store").empty()) {
        const StoreFile s = ReadStore(a.Get("store"));
        if (s.A != sc.A || s.G != sc.mesh.G) throw std::runtime_error("store file: anchors or groups differ from the envelope and mesh");
        sc.storeRows = s.rows;
        sc.storeFilled = s.filled;
    } else {
        sc.storeRows.assign(static_cast<std::size_t>(sc.A) * sc.mesh.G, 0);
        sc.storeFilled.assign(sc.A, 0);
    }
    sc.fallback = ReadMask(a.Get("fallback"), sc.mesh.G);
    sc.unitRadius = std::stod(a.Get("unit-radius", "1"));
    sc.liveScale = std::stod(a.Get("live-scale", "1"));
    sc.coverRad = std::stod(a.Get("cover-rad", "0.5"));
    sc.margin = std::stod(a.Get("margin", "0.1"));
    sc.prefetchAhead = std::stoi(a.Get("prefetch-ahead", "3"));
    const double fovy = std::stod(a.Get("fovy", "60"));
    const int width = std::stoi(a.Get("width", "640")), height = std::stoi(a.Get("height", "360"));
    const double zn = std::stod(a.Get("near", "0.01")), zf = std::stod(a.Get("far", "1000"));
    sc.vp.assign(static_cast<std::size_t>(sc.frames) * 16, 0.0f);
    for (std::uint32_t i = 0; i < sc.frames; ++i)
        ViewProjection(&sc.poses[static_cast<std::size_t>(i) * 6], &sc.poses[static_cast<std::size_t>(i) * 6 + 3], fovy,
                       static_cast<double>(width) / height, zn, zf, &sc.vp[static_cast<std::size_t>(i) * 16]);
    return sc;
}

int RunTiming(const Args& a) {
    const Scene sc = LoadScene(a);
    std::vector<ArmSpec> arms;
    for (const std::string& s : a.arms) arms.push_back(ParseArm(s));
    if (arms.empty()) throw std::runtime_error("no --arm given");
    const int warmup = std::stoi(a.Get("warmup", "1")), repeats = std::stoi(a.Get("repeats", "3"));
    std::mt19937 order(static_cast<std::uint32_t>(std::stoul(a.Get("order-seed", "1"))));
    const std::string out = a.Get("out");
    if (out.empty()) throw std::runtime_error("--out PREFIX is needed");
    const int width = std::stoi(a.Get("width", "640")), height = std::stoi(a.Get("height", "360"));
    GlContext ctx(width, height);
    glViewport(0, 0, width, height);
    Runner run(ctx.gl, sc, arms);

    // Timed rounds. Each arm: reset (untimed), then every frame in order: one window per frame, glFinish inside.
    std::vector<std::vector<double>> wall(arms.size()), gpu(arms.size());
    std::FILE* fr = std::fopen((out + "_frames.csv").c_str(), "w");
    if (!fr) throw std::runtime_error("cannot write " + out + "_frames.csv");
    std::fprintf(fr, "arm,round,frame,wall_ns,gpu_ns\n");
    for (int r = 0; r < warmup + repeats; ++r) {
        std::vector<std::size_t> idx(arms.size());
        std::iota(idx.begin(), idx.end(), std::size_t{0});
        std::shuffle(idx.begin(), idx.end(), order);
        for (const std::size_t i : idx) {
            run.Reset(i);
            for (std::uint32_t f = 0; f < sc.frames; ++f) {
                const double t0 = NowNs();
                run.BeginGpuTimer();
                run.Frame(i, f);
                run.EndGpuTimer();
                glFinish();
                const double t1 = NowNs();
                if (r < warmup) continue;
                const double g = run.GpuTimerNs();
                wall[i].push_back(t1 - t0);
                gpu[i].push_back(g);
                std::fprintf(fr, "%s,%d,%u,%.0f,%.0f\n", arms[i].name.c_str(), r - warmup, f, t1 - t0, g);
            }
        }
    }
    std::fclose(fr);

    // Untimed verification: state and served mask per frame, against the flow's every-frame answers (when given).
    RefFile ref;
    const bool haveRef = a.Has("ref");
    if (haveRef) {
        ref = ReadRef(a.Get("ref"));
        if (ref.F != sc.frames || ref.G != sc.mesh.G) throw std::runtime_error("reference file: frames or groups differ");
    }
    std::FILE* dec = std::fopen((out + "_decisions.csv").c_str(), "w");
    if (!dec) throw std::runtime_error("cannot write " + out + "_decisions.csv");
    std::fprintf(dec, "arm,frame,kind,hit,anchor,src,kept_triangles,diff_vs_ref\n");
    std::FILE* sum = std::fopen((out + "_summary.txt").c_str(), "w");
    if (!sum) throw std::runtime_error("cannot write " + out + "_summary.txt");
    std::fprintf(sum, "renderer %s; frames %u; groups %u; triangles %u; passes %u\n", ctx.renderer.c_str(), sc.frames,
                 sc.mesh.G, sc.mesh.T, run.Passes());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        run.Reset(i);
        long long hits = 0, kinds[3] = {0, 0, 0}, diffTotal = 0, diffFrames = 0;
        double keptSum = 0.0;
        std::vector<std::uint8_t> served;
        for (std::uint32_t f = 0; f < sc.frames; ++f) {
            run.Frame(i, f);
            std::uint32_t st[ST_SIZE] = {0};
            run.ReadState(i, st);
            const bool compute = arms[i].kind != ArmKind::Whole;
            int kind = compute ? static_cast<int>(st[ST_KIND]) : 9;
            if (arms[i].kind == ArmKind::Fixed) kind = 9;
            long long diff = -1;
            std::uint32_t kept = static_cast<std::uint32_t>(sc.mesh.T);
            if (compute) {
                if (arms[i].kind == ArmKind::Fixed) {
                    run.ReadRow(i, 0, served);
                } else {
                    run.ReadRow(i, st[ST_SRC], served);
                }
                kept = st[ST_KEPT];
            }
            if (compute && haveRef) {
                diff = 0;
                for (std::uint32_t g = 0; g < sc.mesh.G; ++g)
                    diff += served[g] != ref.answers[static_cast<std::size_t>(f) * sc.mesh.G + g] ? 1 : 0;
                diffTotal += diff;
                diffFrames += diff > 0 ? 1 : 0;
            }
            if (kind == 0) hits++;
            if (kind >= 0 && kind < 3) kinds[kind]++;
            keptSum += kept;
            std::fprintf(dec, "%s,%u,%d,%u,%d,%u,%u,%lld\n", arms[i].name.c_str(), f, kind, st[ST_HIT],
                         st[ST_ANCHOR] == kNone ? -1 : static_cast<int>(st[ST_ANCHOR]), st[ST_SRC], kept, diff);
        }
        const double n = static_cast<double>(sc.frames);
        std::fprintf(sum,
                     "arm %s: wall p50 %.0f ns, p95 %.0f ns, p99 %.0f ns, mean gpu %.0f ns; kinds hit %.4f, anchor-empty %.4f, "
                     "miss %.4f; mean kept triangles %.1f of %u; cells differing from the reference: %s\n",
                     arms[i].name.c_str(), Quantile(wall[i], 0.5), Quantile(wall[i], 0.95), Quantile(wall[i], 0.99),
                     [&] {
                         double s = 0;
                         for (double v : gpu[i]) s += v;
                         return gpu[i].empty() ? 0.0 : s / static_cast<double>(gpu[i].size());
                     }(),
                     hits / n, kinds[1] / n, kinds[2] / n, keptSum / n, sc.mesh.T,
                     haveRef ? (std::to_string(diffTotal) + " over " + std::to_string(diffFrames) + " frames").c_str() : "not checked");
    }
    std::fclose(dec);
    std::fclose(sum);
    std::printf("timed and verified: %s_frames.csv, %s_decisions.csv, %s_summary.txt\n", out.c_str(), out.c_str(), out.c_str());
    return 0;
}

// ---- self-check -------------------------------------------------------------------------------------------------------------

// Compares one scene's arms with CPU simulations of the same rules. Returns true when every check holds.
bool CheckScene(const Gl& gl, Scene& sc, const char* label, bool withOnion) {
    std::vector<ArmSpec> arms = {ArmSpec{"every", ArmKind::Every, 0, 0}, ArmSpec{"live", ArmKind::Live, 4, 0},
                                 ArmSpec{"fixed", ArmKind::Fixed, 0, 0}};
    if (withOnion) {
        arms.push_back(ArmSpec{"onion0", ArmKind::Onion, 0, 0});
        arms.push_back(ArmSpec{"onion1", ArmKind::Onion, 0, 1});
    }
    Runner run(gl, sc, arms);
    const std::uint32_t G = sc.mesh.G;
    bool ok = true;
    long long hardEvery = 0, hardLive = 0, hardOnion = 0, kindMismatch = 0, keptMismatch = 0;
    long long ambiguousSkips = 0, liveKinds[3] = {0, 0, 0}, onionKinds[3] = {0, 0, 0};
    long long densityMin = 1LL << 40, densityMax = -1;
    const std::size_t iEvery = 0, iLive = 1, iFixed = 2;

    // every: served mask == CPU network mask, every frame; kept triangles == CPU count.
    run.Reset(iEvery);
    for (std::uint32_t f = 0; f < sc.frames; ++f) {
        run.Frame(iEvery, f);
        std::uint32_t st[ST_SIZE] = {0};
        run.ReadState(iEvery, st);
        std::vector<std::uint8_t> served;
        run.ReadRow(iEvery, st[ST_SRC], served);
        const CpuMask cpu = CpuNetMask(sc, &sc.poses[static_cast<std::size_t>(f) * 6]);
        hardEvery += CountHardDiff(served, cpu.mask, cpu.ambiguous);
        ambiguousSkips += cpu.ambiguous ? 1 : 0;
        long long ones = 0;
        for (const std::uint8_t b : cpu.mask) ones += b;
        densityMin = std::min(densityMin, ones);
        densityMax = std::max(densityMax, ones);
        if (st[ST_KEPT] != KeptTriangles(sc, cpu.mask) && !cpu.ambiguous) keptMismatch++;
    }
    // fixed: the pooled mask, compacted at reset.
    run.Reset(iFixed);
    {
        std::uint32_t st[ST_SIZE] = {0};
        run.Frame(iFixed, 0);
        run.ReadState(iFixed, st);
        if (st[ST_KEPT] != KeptTriangles(sc, sc.fallback)) keptMismatch++;
    }
    // live: the ball rule (hint, first holder, LRU victim), the filled ball's mask from the network at the pose.
    {
        const std::size_t S = 4;
        std::vector<double> cen(S * 3, 0.0), rad(S, 0.0);
        std::vector<std::uint8_t> used(S, 0);
        std::vector<std::uint32_t> lastUse(S, 0);
        std::vector<std::vector<std::uint8_t>> rows(S, std::vector<std::uint8_t>(G, 0));
        std::uint32_t hint = kNone, clock = 0;
        const double K = 2.0 * sc.liveScale * std::sin(0.5 * sc.coverRad) * (1.0 + sc.margin);
        run.Reset(iLive);
        for (std::uint32_t f = 0; f < sc.frames; ++f) {
            const double* p = &sc.poses[static_cast<std::size_t>(f) * 6];
            const double dist = std::sqrt(std::pow(p[0] - sc.env.centre[0], 2) + std::pow(p[1] - sc.env.centre[1], 2) +
                                          std::pow(p[2] - sc.env.centre[2], 2));
            const double r = K * dist;
            auto inside = [&](std::size_t s) {
                const double d0 = cen[s * 3] - p[0], d1 = cen[s * 3 + 1] - p[1], d2 = cen[s * 3 + 2] - p[2];
                return d0 * d0 + d1 * d1 + d2 * d2 <= rad[s] * rad[s];
            };
            long found = -1;
            if (hint < S && used[hint] && inside(hint)) {
                found = static_cast<long>(hint);
            } else {
                for (std::size_t s = 0; s < S; ++s)
                    if (used[s] && inside(s)) {
                        found = static_cast<long>(s);
                        break;
                    }
            }
            ++clock;
            std::uint32_t kind = 0, src = 0;
            CpuMask fill;
            if (found >= 0) {
                kind = 0;
                src = static_cast<std::uint32_t>(found);
                lastUse[src] = clock;
                hint = src;
            } else {
                long v = -1;
                for (std::size_t s = 0; s < S; ++s)
                    if (!used[s]) {
                        v = static_cast<long>(s);
                        break;
                    }
                if (v < 0) {
                    std::uint32_t best = 0xFFFFFFFFu;
                    for (std::size_t s = 0; s < S; ++s)
                        if (lastUse[s] < best) {
                            best = lastUse[s];
                            v = static_cast<long>(s);
                        }
                }
                const std::size_t w = static_cast<std::size_t>(v);
                cen[w * 3] = p[0];
                cen[w * 3 + 1] = p[1];
                cen[w * 3 + 2] = p[2];
                rad[w] = r;
                used[w] = 1;
                lastUse[w] = clock;
                hint = static_cast<std::uint32_t>(w);
                kind = 2;
                src = static_cast<std::uint32_t>(w);
                fill = CpuNetMask(sc, p);
                rows[w] = fill.mask;
            }
            std::uint32_t st[ST_SIZE] = {0};
            run.Frame(iLive, f);
            run.ReadState(iLive, st);
            if (st[ST_KIND] != kind || st[ST_SRC] != src) kindMismatch++;
            std::vector<std::uint8_t> served;
            run.ReadRow(iLive, st[ST_SRC], served);
            hardLive += CountHardDiff(served, rows[src], fill.ambiguous);
            liveKinds[kind]++;
            if (st[ST_KEPT] != KeptTriangles(sc, rows[src]) && !fill.ambiguous) keptMismatch++;
        }
    }
    // onion: idea 131's lookup and the entry / miss rules, against the CPU simulation (prefetch off, then on).
    if (withOnion) {
        for (std::size_t which = 0; which < 2; ++which) {
            const std::size_t iOn = which == 0 ? 3 : 4;
            const int prefetch = static_cast<int>(which);
            const std::uint32_t A = sc.A;
            std::vector<std::uint8_t> rows((static_cast<std::size_t>(A) + 3) * G, 0);
            std::copy(sc.storeRows.begin(), sc.storeRows.end(), rows.begin());
            std::copy(sc.fallback.begin(), sc.fallback.end(), rows.begin() + static_cast<std::ptrdiff_t>(A * G));
            std::vector<std::uint32_t> flag(A + 1, 0u);
            for (std::uint32_t k = 0; k < A; ++k) flag[k] = sc.storeFilled[k] ? 1u : 0u;
            std::uint32_t last = A, fill = 0;
            run.Reset(iOn);
            for (std::uint32_t f = 0; f < sc.frames; ++f) {
                const double* p = &sc.poses[static_cast<std::size_t>(f) * 6];
                const double* v = p + 3;
                const int a = LocateFast(sc.env, p);
                std::uint32_t kind = 2;
                if (a >= 0 && flag[static_cast<std::size_t>(a)] == 0) kind = 1;
                else if (a >= 0 && ServesFast(sc.env, a, p, v)) kind = 0;
                const std::uint32_t src = kind == 0 ? static_cast<std::uint32_t>(a) : last;
                bool ambiguous = false;
                if (kind == 1) {
                    flag[static_cast<std::size_t>(a)] = 1;
                    const CpuMask m = CpuNetMask(sc, &sc.env.apos[static_cast<std::size_t>(a) * 3]);
                    rows[static_cast<std::size_t>(a) * G] = 0;
                    std::copy(m.mask.begin(), m.mask.end(), rows.begin() + static_cast<std::ptrdiff_t>(a) * G);
                    ambiguous = ambiguous || m.ambiguous;
                }
                std::uint32_t q0dst = A + 1 + fill;
                if (kind == 2) {
                    const CpuMask m = CpuNetMask(sc, p);
                    std::copy(m.mask.begin(), m.mask.end(), rows.begin() + static_cast<std::ptrdiff_t>(q0dst) * G);
                    ambiguous = ambiguous || m.ambiguous;
                }
                if (prefetch && f > 0) {
                    const double* pl = &sc.poses[static_cast<std::size_t>(f - 1) * 6];
                    double pp[3];
                    for (int j = 0; j < 3; ++j) pp[j] = p[j] + static_cast<double>(sc.prefetchAhead) * (p[j] - pl[j]);
                    const int pa = LocateFast(sc.env, pp);
                    if (pa >= 0 && flag[static_cast<std::size_t>(pa)] == 0) {
                        flag[static_cast<std::size_t>(pa)] = 1;
                        const CpuMask m = CpuNetMask(sc, &sc.env.apos[static_cast<std::size_t>(pa) * 3]);
                        std::copy(m.mask.begin(), m.mask.end(), rows.begin() + static_cast<std::ptrdiff_t>(pa) * G);
                        ambiguous = ambiguous || m.ambiguous;
                    }
                }
                if (kind == 0) last = static_cast<std::uint32_t>(a);
                else if (kind == 2) {
                    last = q0dst;
                    fill = 1 - fill;
                }
                std::uint32_t st[ST_SIZE] = {0};
                run.Frame(iOn, f);
                run.ReadState(iOn, st);
                const bool anchorOk = st[ST_ANCHOR] == (a >= 0 ? static_cast<std::uint32_t>(a) : kNone);
                if (st[ST_KIND] != kind || st[ST_SRC] != src || !anchorOk) kindMismatch++;
                onionKinds[kind]++;
                std::vector<std::uint8_t> served;
                run.ReadRow(iOn, st[ST_SRC], served);
                const std::vector<std::uint8_t> ref(rows.begin() + static_cast<std::ptrdiff_t>(src) * G,
                                                    rows.begin() + static_cast<std::ptrdiff_t>(src + 1) * G);
                hardOnion += CountHardDiff(served, ref, ambiguous);
            }
            // The stored answers after the run (rows and flags) against the CPU store.
            std::vector<std::uint8_t> gpuRows;
            std::vector<std::uint32_t> gpuFlags;
            run.ReadPool(iOn, gpuRows, gpuFlags);
            for (std::size_t r = 0; r < A + 3; ++r) {
                if (r < A && gpuFlags[r] != flag[r]) kindMismatch++;
                long long d = 0;
                for (std::uint32_t g = 0; g < G; ++g) d += gpuRows[r * G + g] != rows[r * G + g] ? 1 : 0;
                if (d != 0) hardOnion += d;
            }
        }
    }
    const bool everyOk = hardEvery == 0 && keptMismatch == 0;
    const bool liveOk = hardLive == 0;
    const bool onionOk = !withOnion || (hardOnion == 0 && kindMismatch == 0);
    std::printf("self-check %s: every hard diffs %lld; live hard diffs %lld; onion hard diffs %lld; kind/anchor/src mismatches %lld; "
                "kept-count mismatches %lld -> %s\n",
                label, hardEvery, hardLive, hardOnion, kindMismatch, keptMismatch,
                (everyOk && liveOk && onionOk) ? "OK" : "FAILED");
    std::printf("  coverage: near-cut frames (skipped in the hard count) %lld; kept groups per frame %lld to %lld of %u; "
                "live kinds hit %lld, miss %lld; onion kinds hit %lld, anchor-empty %lld, pose-miss %lld\n",
                ambiguousSkips, densityMin, densityMax, G, liveKinds[0], liveKinds[2], onionKinds[0], onionKinds[1], onionKinds[2]);
    ok = everyOk && liveOk && onionOk;
    return ok;
}

int SelfCheck() {
    GlContext ctx(64, 64);
    glViewport(0, 0, 64, 64);
    std::printf("self-check gpu: OpenGL %d.%d on %s\n", ctx.major, ctx.minor, ctx.renderer.c_str());
    std::mt19937_64 rng(20261118ULL);
    bool ok = true;
    {
        Scene sc = MakeSyntheticScene(rng, false, 24, 64);
        ok = CheckScene(ctx.gl, sc, "threshold (5-12-24, 24 groups, 64 frames)", true) && ok;
    }
    {
        Scene sc = MakeSyntheticScene(rng, true, 12, 64);
        ok = CheckScene(ctx.gl, sc, "tree (5-12-23, 12 groups, 64 frames)", false) && ok;
    }
    std::printf("self-check -> %s\n", ok ? "OK" : "FAILED");
    return ok ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        if (a.selfCheck) return SelfCheck();
        return RunTiming(a);
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x158_onion_low_latency: %s\n", e.what());
        return 1;
    }
}
