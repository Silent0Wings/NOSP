// Idea 131 - onion anchor gating: the replay tool. CPU only, one ONNX Runtime session (intra-op thread count --threads, picked
// by measurement in the flow and written to the CSV header), arms interleaved by a seeded order, no allocation in the timed
// loops. It times the decision of each arm per frame (lookup and envelope test, and the network's inference on a miss, with
// its decode) and writes the served answer's hash, which the Python side checks against the every-frame answers.
//
// 2026-11-16 (owner request, performance rework): the per-frame lookup reads build-time constants from the envelope file
// (X131ENV2, scripts/onion_anchor_core.py lookup_tables): squared shell cuts (no log), dot products without the division,
// squared radii, cos(beta) (no acos) and sector edge vectors (no atan2). The per-frame path is one locate (3 squares, at most
// S-1 compares, 32 dot products) and one test (a few products, one sqrt). The original rule (LocateReference / ServesReference)
// stays for --self-check, which checks the two agree on random poses and prints their cost. Phases are timed separately
// (locate, locate + test, feature copy, run, decode) and the hit / miss / no-anchor shares are counted per arm.
//
// Inputs (binary, little-endian, written by scripts/run_flow.py):
//   --features F   frames x rows x in_dim float32: the network's feature rows for each frame (path-major)
//   --poses P      frames x 6 float64: position (x, y, z) and view direction (x, y, z) of each frame
//   --env E        an envelope file (magic "X131ENV2"), used by the anchors / anchors_iso / nearest arms, see ReadEnvelope
//   --tree T       a tree file (magic "X131TRE1") for --decode tree:<tau>, see ReadTree
// Arms: --arm name=every | name=anchors:<env> | name=nearest:<env> | name=fixed:<K>. The file of an arm is named after the colon.
// Decode: argmax (rows must be 1) | threshold:<tau> (answer = out >= tau, rows*out_dim bytes) | tree:<tau> with --tree
//   (the drawn mask: a group is drawn when the walk keeps it or it is not removable).
// --threads N    ONNX Runtime intra-op threads (default 1); inter-op 1; graph optimisation ENABLE_ALL; fixed shapes.
// Outputs: <out>_frames.csv (settings header, then one row per frame and arm) and <out>_phases.csv.
// --self-check checks the engine's ConformalLowerBound (src/neural/AnisotropicRadiusMap.cpp, compiled by path), FNV-1a, the
// tree decode, and the fast lookup against the reference rule.
#include <onnxruntime_cxx_api.h>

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

namespace {

constexpr int kBins = 16;
constexpr int kDirs = 32;
constexpr int kEdges = 8;
constexpr int kHalfBins = kBins / 2;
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

// ---- fast rule (the per-frame path); mirrored op for op by onion_anchor_core.py locate_fast / serves_fast -----------------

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

// Writes the answer bytes of one frame (width bytes) from the network outputs (rows * outDim floats). kept and stack are
// preallocated by the caller (no allocation here).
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

struct Series {
    std::vector<std::vector<double>> check, locate, feat, run, decode;   // per frame, one value per recorded repeat
    std::vector<int> anchor, hit, recompute;                              // per frame, from the first recorded repeat
    std::vector<std::uint64_t> hash;
};

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return v.size() % 2 ? v[m] : 0.5 * (v[m - 1] + v[m]);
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

int SelfCheck() {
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
    ok = ok && lookupOk;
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
        const std::string onnxPath = need("onnx");
        const int rows = std::stoi(need("rows"));
        const int inDim = std::stoi(need("in-dim"));
        const int outDim = std::stoi(need("out-dim"));
        const int pathFrames = std::stoi(need("path-frames"));
        const int warmup = std::stoi(need("warmup"));
        const int repeats = std::stoi(need("repeats"));
        const int inner = std::stoi(need("inner"));
        const int threads = args.count("threads") ? std::stoi(args.at("threads")) : 1;
        const std::uint32_t orderSeed = static_cast<std::uint32_t>(std::stoul(need("order-seed")));
        const std::string outPrefix = need("out");
        const std::string decodeArg = need("decode");
        if (threads < 1) throw std::runtime_error("--threads must be at least 1");
        if (inner < 1 || repeats < 1) throw std::runtime_error("--inner and --repeats must be at least 1");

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
        if (frames <= 0 || static_cast<int>(feats.size()) != frames * rows * inDim)
            throw std::runtime_error("features and poses disagree on the frame count");

        // Decoder.
        std::optional<Tree> tree;
        Decoder dec;
        dec.rows = rows;
        dec.outDim = outDim;
        if (decodeArg == "argmax") {
            if (rows != 1) throw std::runtime_error("argmax needs one row per pose");
            dec.kind = Decode::Argmax;
            dec.width = 1;
        } else if (decodeArg.rfind("threshold:", 0) == 0) {
            dec.kind = Decode::Threshold;
            dec.tau = std::stof(decodeArg.substr(10));
            dec.width = rows * outDim;
        } else if (decodeArg.rfind("tree:", 0) == 0) {
            if (rows != 1) throw std::runtime_error("tree needs one row per pose");
            dec.kind = Decode::Tree;
            dec.tau = std::stof(decodeArg.substr(5));
            tree = ReadTree(need("tree"));
            dec.tree = &*tree;
            dec.width = static_cast<int>(tree->removable.size());
            if (static_cast<int>(tree->left.size()) != outDim) throw std::runtime_error("tree nodes differ from --out-dim");
        } else {
            throw std::runtime_error("unknown decode " + decodeArg);
        }

        // Arms.
        std::vector<Arm> arms;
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
            } else if (arm.kind == "fixed") {
                arm.fixedK = std::stoi(param);
                if (arm.fixedK <= 0) throw std::runtime_error("fixed needs K >= 1");
            } else {
                throw std::runtime_error("unknown arm kind " + arm.kind);
            }
            arms.push_back(std::move(arm));
        }
        if (arms.empty()) throw std::runtime_error("no arms");

        // Session: one session, --threads intra-op threads (recorded), inter-op 1, every graph optimisation.
        Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "x131");
        Ort::SessionOptions so;
        so.SetIntraOpNumThreads(threads);
        so.SetInterOpNumThreads(1);
        so.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
        Ort::Session session(env, std::wstring(onnxPath.begin(), onnxPath.end()).c_str(), so);
        Ort::AllocatorWithDefaultOptions alloc;
        const auto inName = session.GetInputNameAllocated(0, alloc);
        const auto outName = session.GetOutputNameAllocated(0, alloc);
        const char* inNames[] = {inName.get()};
        const char* outNames[] = {outName.get()};
        Ort::MemoryInfo mem = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);

        // Preallocated buffers: the input tensor, the bound output tensor, the answer, the kept mask and the walk stack.
        std::vector<float> inBuf(static_cast<std::size_t>(rows) * inDim, 0.0f);
        std::vector<float> outBuf(static_cast<std::size_t>(rows) * outDim, 0.0f);
        std::vector<std::uint8_t> answer(static_cast<std::size_t>(dec.width), 0);
        std::vector<std::uint8_t> kept(static_cast<std::size_t>(dec.width), 0);
        std::vector<std::int32_t> stack(static_cast<std::size_t>(std::max(outDim, 1)) + 2, 0);
        const std::array<std::int64_t, 2> inShape{rows, inDim};
        const std::array<std::int64_t, 2> outShape{rows, outDim};
        // The tensors wrap the preallocated buffers once; the loop only refills inBuf and reads outBuf.
        Ort::Value inTensor = Ort::Value::CreateTensor<float>(mem, inBuf.data(), inBuf.size(), inShape.data(), inShape.size());
        Ort::Value outTensor =
            Ort::Value::CreateTensor<float>(mem, outBuf.data(), outBuf.size(), outShape.data(), outShape.size());
        Ort::RunOptions runOpts{nullptr};

        const std::size_t nArms = arms.size();
        std::vector<Series> series(nArms);
        for (auto& s : series) {
            for (auto* v : {&s.check, &s.locate, &s.feat, &s.run, &s.decode}) {
                v->assign(static_cast<std::size_t>(frames), {});
                for (auto& per : *v) per.reserve(static_cast<std::size_t>(repeats));
            }
            s.anchor.assign(static_cast<std::size_t>(frames), -1);
            s.hit.assign(static_cast<std::size_t>(frames), 0);
            s.recompute.assign(static_cast<std::size_t>(frames), 0);
            s.hash.assign(static_cast<std::size_t>(frames), 0);
        }
        volatile int sink = 0;
        using Clock = std::chrono::steady_clock;
        auto ns = [](Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double, std::nano>(b - a).count(); };

        const int totalRounds = warmup + repeats;
        std::vector<std::size_t> order(nArms);
        std::vector<std::uint64_t> fixedLast(nArms, 0);
        for (int round = 0; round < totalRounds; ++round) {
            const bool record = round >= warmup;
            // Seeded arm order for this round; frames run in order, arms interleaved in that order.
            for (std::size_t i = 0; i < nArms; ++i) order[i] = i;
            std::mt19937 rng(orderSeed + static_cast<std::uint32_t>(round));
            std::shuffle(order.begin(), order.end(), rng);
            std::fill(fixedLast.begin(), fixedLast.end(), std::uint64_t{0});

            for (int f = 0; f < frames; ++f) {
                const double* p = &poses[static_cast<std::size_t>(f) * 6];
                const float* frow = &feats[static_cast<std::size_t>(f) * rows * inDim];
                for (const std::size_t ai : order) {
                    const Arm& arm = arms[ai];
                    Series& s = series[ai];
                    const std::size_t fi = static_cast<std::size_t>(f);
                    int anchor = -1;
                    int hit = 0;
                    int recompute = 1;
                    double checkNs = 0.0, locateNs = 0.0;
                    if (arm.kind == "anchors" || arm.kind == "nearest") {
                        const Envelope& e = *arm.env;
                        // The pose is read through a volatile pointer each iteration so the loop-invariant lookup is not
                        // hoisted out of the timed loop.
                        const double* volatile pv = p;
                        auto t0 = Clock::now();
                        for (int k = 0; k < inner; ++k) sink = sink + LocateFast(e, pv);
                        auto t1 = Clock::now();
                        for (int k = 0; k < inner; ++k) {
                            const double* q = pv;
                            const int a = LocateFast(e, q);
                            const bool h = arm.kind == "nearest" ? a >= 0 : (a >= 0 && ServesFast(e, a, q, q + 3));
                            sink = sink + (h ? 1 : 0);
                        }
                        auto t2 = Clock::now();
                        locateNs = ns(t0, t1) / inner;
                        checkNs = ns(t1, t2) / inner;
                        anchor = LocateFast(e, p);
                        // nearest serves the located anchor without the envelope test; no anchor means no answer to serve.
                        if (anchor >= 0) hit = (arm.kind == "nearest" || ServesFast(e, anchor, p, p + 3)) ? 1 : 0;
                        recompute = hit ? 0 : 1;
                    } else if (arm.kind == "fixed") {
                        recompute = (f % arm.fixedK == 0) ? 1 : 0;
                    }

                    std::uint64_t served = 0;
                    double featNs = 0.0, runNs = 0.0, decodeNs = 0.0;
                    if (recompute) {
                        auto c0 = Clock::now();
                        std::copy(frow, frow + static_cast<std::size_t>(rows) * inDim, inBuf.begin());
                        auto t1 = Clock::now();
                        session.Run(runOpts, inNames, &inTensor, 1, outNames, &outTensor, 1);
                        auto t2 = Clock::now();
                        DecodeInto(dec, outBuf.data(), answer.data(), kept, stack);
                        auto t3 = Clock::now();
                        featNs = ns(c0, t1);
                        runNs = ns(t1, t2);
                        decodeNs = ns(t2, t3);
                        served = Fnv1a(answer.data(), answer.size());
                        if (arm.kind == "fixed") fixedLast[ai] = served;
                    } else if (arm.kind == "anchors" || arm.kind == "nearest") {
                        served = arm.env->hash[static_cast<std::size_t>(anchor)];
                    } else {
                        served = fixedLast[ai];
                    }

                    if (record) {
                        s.check[fi].push_back(checkNs);
                        s.locate[fi].push_back(locateNs);
                        s.feat[fi].push_back(featNs);
                        s.run[fi].push_back(runNs);
                        s.decode[fi].push_back(decodeNs);
                        if (round == warmup) {
                            s.anchor[fi] = anchor;
                            s.hit[fi] = hit;
                            s.recompute[fi] = recompute;
                            s.hash[fi] = served;
                        }
                    }
                }
            }
        }

        // Outputs. infer_ns (the gated inference of a miss) = run + decode, as before the rework; feat_ns (the copy of the
        // frame's feature rows) is reported beside it.
        {
            std::ofstream fr(outPrefix + "_frames.csv");
            if (!fr) throw std::runtime_error("cannot write " + outPrefix + "_frames.csv");
            fr << "# tool=nosp_x131_onion_anchor rows=" << rows << " in_dim=" << inDim << " out_dim=" << outDim
               << " decode=" << decodeArg << " frames=" << frames << " path_frames=" << pathFrames << " warmup=" << warmup
               << " repeats=" << repeats << " inner=" << inner << " order_seed=" << orderSeed << " threads=" << threads
               << " ort=" << Ort::GetVersionString() << " lookup=fast_v2\n";
            fr << "path,frame,arm,recompute,anchor,hit,check_ns,infer_ns,out_hash,locate_ns,feat_ns,run_ns,decode_ns\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    const Series& s = series[ai];
                    char hex[17];
                    std::snprintf(hex, sizeof(hex), "%016llx", static_cast<unsigned long long>(s.hash[fi]));
                    const double run = Median(s.run[fi]), decode = Median(s.decode[fi]);
                    fr << f / pathFrames << ',' << f % pathFrames << ',' << arms[ai].name << ',' << s.recompute[fi] << ','
                       << s.anchor[fi] << ',' << s.hit[fi] << ',' << Median(s.check[fi]) << ',' << (run + decode) << ','
                       << hex << ',' << Median(s.locate[fi]) << ',' << Median(s.feat[fi]) << ',' << run << ',' << decode
                       << '\n';
                }
            }
        }
        {
            std::ofstream ph(outPrefix + "_phases.csv");
            if (!ph) throw std::runtime_error("cannot write " + outPrefix + "_phases.csv");
            ph << "# sums of per-frame medians; threads=" << threads << "\n";
            ph << "arm,frames,recomputed,check_ns_sum,infer_ns_sum,locate_ns_sum,feat_ns_sum,run_ns_sum,decode_ns_sum,"
                  "hits,misses,no_anchor,hit_share,miss_share,threads\n";
            for (std::size_t ai = 0; ai < nArms; ++ai) {
                double check = 0.0, locate = 0.0, feat = 0.0, run = 0.0, decode = 0.0;
                int recomputed = 0, hits = 0, noAnchor = 0;
                for (int f = 0; f < frames; ++f) {
                    const std::size_t fi = static_cast<std::size_t>(f);
                    const Series& s = series[ai];
                    check += Median(s.check[fi]);
                    locate += Median(s.locate[fi]);
                    feat += Median(s.feat[fi]);
                    run += Median(s.run[fi]);
                    decode += Median(s.decode[fi]);
                    recomputed += s.recompute[fi];
                    hits += s.hit[fi];
                    noAnchor += (arms[ai].kind == "anchors" || arms[ai].kind == "nearest") && s.anchor[fi] < 0 ? 1 : 0;
                }
                const double nf = static_cast<double>(frames);
                ph << arms[ai].name << ',' << frames << ',' << recomputed << ',' << check << ',' << (run + decode) << ','
                   << locate << ',' << feat << ',' << run << ',' << decode << ',' << hits << ',' << recomputed << ','
                   << noAnchor << ',' << (frames - recomputed) / nf << ',' << recomputed / nf << ',' << threads << '\n';
            }
        }
        std::printf("x131 replay: %d frames, %zu arms, %d warmup + %d repeats, %d threads, done\n", frames, nArms, warmup,
                    repeats, threads);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "x131: %s\n", e.what());
        return 1;
    }
}
