// nosp_x180_two_layer_onion - idea 180 (two-layer inference: answer now + prefetch for the predicted next zone).
// Plan: .ignore/implementation/plan_180_two_layer_prefetch_onion.md. A COPY of winner 165's tool source
// (winning_ideas/165_configurable_onion_cache/cpp, itself idea 149's tool plus the configurable onion cache), with:
//   arm kinds  two      the winners' cache (--anchors, --zone-deg, --store) plus layer 2: one spare list, filled by ONE
//                       network run for an anchor ahead of the zone edge when the predictor (x180_predict.hpp) says the
//                       edge is at most --lead frames away; a miss runs the winners' miss path unchanged
//              pf158    the same cache with idea 158's prefetch rule (the point --pf-ahead steps ahead)
//              two_off  the same code with layer 2 off (must give the onion arm's counts: the same-as-winner check)
//   layer 2    --lead L --split C --share X --margin M --accel 0|1 --keep-retired 0|1 --pf-ahead N
//              --sleep-window W --sleep-min N --sleep-frames F   (rules: x180_two_layer.hpp, scripts/two_layer_rule.py)
//   --path-file FILE   the camera of every frame of every view (idea 163's reader, copied): replaces the 149 path
//   --mode frames      one GPU timer query per frame (a separate profile pass, never the gated time): PREFIX_frames.csv
//   --mode shots       untimed: a PNG of the frame each arm drew at a hit frame and at a zone change: PREFIX_shots.csv
//   time also writes PREFIX_two.csv (network runs, prefetches, spare hits, wasted prefetches per view and arm).
// 2026-11-25 (improvement before the full run):
//   arm kinds  two      now the improved rule (mode Arc2 of x180_two_layer.hpp: centred anchors, --miss-ahead,
//                       --wide-steps / --zone-max-deg, --chain / --chain-frames, --same-frame, --retire-miss)
//              two_v1   the first rule, unchanged (reported)
//              v2_opt   V2's own decisions with the lean network run of the two-layer arms (reported: the best
//                       single-layer version, so the two-layer arm is not compared with a handicapped one)
//   lean run   the two-layer arms and v2_opt run the network through Scene::RunLean: no view / frustum / pyramid
//              state the network never reads, no camera matrices on the host, and every run of a frame in ONE pass
//              (cull.comp NET_MULTI). --lean-impl compute|vertex picks the compute pass or the vertex-stage pass.
//              The arms whole, live, v1..v4 and onion still run the copied code (RunCull), unchanged.
//   --mode stages      the cost breakdown: per frame, one GPU timer query per stage and the time-stamp counter around
//                      each host part; a separate pass, never the gated time: PREFIX_stages.csv
//   --mode cost        what one network run costs: the draw alone, then 1, 2 and 4 runs per frame before it, for the
//                      copied run, the lean run and the vertex-stage run: PREFIX_cost.csv
// The arms whole, live, v1..v4 and onion are the copied code, unchanged. All prefetch work is submitted inside the
// timed frame that issues it. Below: the original header of the copied tool.
//
// nosp_x149_gpu_visibility - idea 149 (GPU-resident visibility): the native tool.
// Plan: .ignore/implementation/plan_gpu_resident_visibility.md. Based on idea 123's tool (compute passes, storage
// buffers, one indirect multi-draw); the GL layer, the shaders and the arms are new.
//
//   --mode selfcheck
//   --mode labels  --mesh OBJ --max-group N --poses CSV --rows FILE --rig X,Y,Z --unit R --out PREFIX
//   --mode infer   (as labels) --weights FILE
//   --mode time    (as labels) --arm NAME=KIND[:WEIGHTS]... --frames N --path-amp DEG --warmup W --repeats R
//                  --order-seed S [--zone-deg D] [--shells-per-octave K] [--slots S] [--verify-every K]
//                  [--verify-mod M] [--fallback-limit L] [--audit-stride A] [--warm-cycles K] [--allow-battery]
//                  (--hide-threshold is only a default for an arm with no network; a network's own threshold wins)
//   --mode precheck  the same as time with the pre-check arm list (no network needed)
//   common: [--width W] [--height H] [--hiz-base B] [--hiz-levels L]
//
// Arm kinds:
//   whole      the whole mesh, one draw, hardware back-face culling (reference)
//   live       the three culls live on the GPU per part (frustum, back-face cone, depth pyramid of the last frame),
//              one indirect multi-draw, then the pyramid of this frame (the baseline; run it twice for the A/A pair)
//   cull_X     the live compute pass alone, X a subset of f, b, o (o also builds the pyramid); no draw (pre-check)
//   pyr        the pyramid build alone (pre-check)
//   drawlist   the indirect draw of a stored list alone (pre-check: the draw after culling, also a 100 % cache hit)
//   empty      our pass with an empty model, then the draw (pre-check: fixed overhead)
//   v1         network every frame for all three culls, then the draw
//   v2         v1 + onion cache: the last list is redrawn while the camera stays in its validity ball
//   v3         a table of lists indexed by camera cell; a miss runs the network for the cell centre
//   v4         frustum and back-face exact per frame, occlusion from a per-part cache; a miss asks the network or
//              the pyramid, whichever the start-up calibration found cheaper (v4_model, v4_exact force one);
//              a verification sample runs every --verify-every frames
//   v4_hit     v4 with every probe a hit (pre-check: fixed overhead with a 100 % cache hit)
// Every network evaluation is in cull.comp on the GPU, FP32, weights in a storage buffer. Nothing is read back
// inside a timed pass.
//
// Outputs. labels: PREFIX_parts.bin, PREFIX_counts.bin (uint32 rows x parts, pixels), PREFIX_flags.bin (uint8 rows x
// parts: 1 frustum pass, 2 back-face pass, 4 pyramid pass). infer: PREFIX_logits.bin (float32 rows x parts).
// time: PREFIX_time.csv (one row per view and arm: GPU ns per frame, host_submit_ns and host_decide_ns per frame)
//       and PREFIX_samples.csv (every timed round, the same columns per round).
//       Host counting: a frame's host work is its decision (zone test, cell lookup, cost choice, program lookup,
//       host counters: timed apart over kDecideReps repeats from the same saved state) and its submit (the GL calls,
//       timed inside the GPU query's pass). The frame time the flow gates on is max(GPU, submit) + decide, the rule
//       of idea 145, the same for every arm. The decisions are made before the query, so the query holds submits only.
//
// Exit codes: 0 ok, 1 write failure, 2 usage, input or GL error, 3 not on AC power, 5 BLOCKED (GL below 4.3 or no
// indirect count draw).

#include "x79_contract.hpp"

#include "x149_gl.hpp"
#include "x149_math.hpp"
#include "x149_shaders.hpp"  // generated by CMake from shaders/
#include "x180_gl.hpp"
#include "x180_shots.hpp"
#include "x180_two_layer.hpp"

#include "PowerStatus.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "raylib.h"

#include <algorithm>
#include <array>
#include <intrin.h>
#include <iomanip>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

using namespace nosp::x149;
using nosp::spatial::Triangle;

extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

constexpr const char* kTag = "[x180]";
constexpr int kExitBlocked = 5;

[[noreturn]] void Fail(const std::string& what) { throw std::runtime_error(what); }

// ---- files ----------------------------------------------------------------------------------------------

void WriteBytes(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) Fail("cannot write " + path);
    const bool ok = std::fwrite(data, 1, size, f) == size;
    if (std::fclose(f) != 0 || !ok) Fail("failed writing " + path);
}

std::vector<char> ReadBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) Fail("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> out;
    std::string item;
    std::istringstream in(s);
    while (std::getline(in, item, sep)) out.push_back(item);
    return out;
}

/// poses.csv of the engine (or one written by the flow): index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...
std::vector<Cam> ReadPoses(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot open poses " + path);
    std::vector<Cam> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        const auto c = Split(line, ',');
        if (c.size() < 11) Fail("bad pose line: " + line);
        Cam cam;
        float v[11];
        for (int k = 1; k < 11; ++k) v[k] = std::strtof(c[k].c_str(), nullptr);
        cam.eye = { v[1], v[2], v[3] };
        cam.target = { v[4], v[5], v[6] };
        cam.up = { v[7], v[8], v[9] };
        cam.fovy = v[10];
        out.push_back(cam);
    }
    if (out.empty()) Fail("no poses in " + path);
    return out;
}

std::vector<std::uint32_t> ReadRows(const std::string& path, std::size_t poses) {
    std::ifstream in(path);
    if (!in) Fail("cannot open rows " + path);
    std::vector<std::uint32_t> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
        const unsigned long v = std::strtoul(line.c_str(), nullptr, 10);
        if (v >= poses) Fail("row " + line + " is outside the poses");
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (out.empty()) Fail("no rows in " + path);
    return out;
}

// ---- the network file -----------------------------------------------------------------------------------

/// "X149NET1", uint32 nIn, h1, h2, emb, parts, float32 hideThreshold, then float32 W1 (h1 x nIn), b1, W2 (h2 x h1), b2,
/// W3 (h2), b3, then the embedding (parts x emb). FP32.
struct Net {
    std::uint32_t nIn = 0, h1 = 0, h2 = 0, emb = 0, parts = 0;
    float hideThreshold = 0.98f;
    std::vector<float> w, e;
    GLuint wBuf = 0, eBuf = 0;
    [[nodiscard]] std::string Arch() const {
        return std::to_string(nIn) + "_" + std::to_string(h1) + "_" + std::to_string(h2) + "_" + std::to_string(emb);
    }
    [[nodiscard]] std::size_t WeightCount() const { return nIn * h1 + h1 + h1 * h2 + h2 + h2 + 1; }
};

constexpr std::uint32_t kGeoFeatures = 15;

Net ParseNet(const std::vector<char>& bytes, const std::string& what) {
    Net n;
    if (bytes.size() < 32 || std::memcmp(bytes.data(), "X149NET1", 8) != 0) Fail(what + ": not an X149NET1 file");
    std::uint32_t head[5];
    std::memcpy(head, bytes.data() + 8, 20);
    std::memcpy(&n.hideThreshold, bytes.data() + 28, 4);
    n.nIn = head[0]; n.h1 = head[1]; n.h2 = head[2]; n.emb = head[3]; n.parts = head[4];
    if (n.nIn != kGeoFeatures + n.emb || n.h1 == 0 || n.h2 == 0 || n.h1 > 128 || n.h2 > 128) Fail(what + ": bad sizes");
    const std::size_t wc = n.WeightCount(), ec = static_cast<std::size_t>(n.parts) * n.emb;
    if (bytes.size() != 32 + 4 * (wc + ec)) Fail(what + ": size does not match its header");
    n.w.resize(wc);
    n.e.resize(std::max<std::size_t>(ec, 1), 0.0f);
    std::memcpy(n.w.data(), bytes.data() + 32, 4 * wc);
    if (ec > 0) std::memcpy(n.e.data(), bytes.data() + 32 + 4 * wc, 4 * ec);
    if (!(n.hideThreshold > 0.0f && n.hideThreshold < 1.0f)) Fail(what + ": hide threshold outside (0, 1)");
    return n;
}

/// logit(1 - t): the network hides a part when its "visible" logit is below this.
float Zcut(float hideThreshold) { return std::log((1.0f - hideThreshold) / hideThreshold); }

/// The network on the CPU, the same arithmetic as cull.comp (self-check only).
float NetLogitCpu(const Net& n, const PartGpu& p, std::uint32_t i, V3 eye, V3 fwd, V3 rig, float unit) {
    std::vector<float> x(n.nIn);
    const V3 c{ p.sphere[0], p.sphere[1], p.sphere[2] }, axis{ p.cone[0], p.cone[1], p.cone[2] };
    const V3 v = c - eye;
    const float dist = std::max(Len(v), 1.0e-12f);
    const V3 dir = v * (1.0f / dist);
    const V3 ce = eye - rig;
    const float cd = std::max(Len(ce), 1.0e-12f);
    const V3 cdir = ce * (1.0f / cd), rel = (c - rig) * (1.0f / unit);
    x[0] = cdir.x; x[1] = cdir.y; x[2] = cdir.z;
    x[3] = std::log2(cd / unit) / 3.0f;
    x[4] = Dot(dir, axis);
    x[5] = std::max(p.cone[3], -1.0f);
    x[6] = std::min(p.sphere[3] / dist * 16.0f, 4.0f);
    x[7] = rel.x; x[8] = rel.y; x[9] = rel.z;
    x[10] = axis.x; x[11] = axis.y; x[12] = axis.z;
    x[13] = Dot(dir, fwd);
    x[14] = (dist - cd) / unit;
    for (std::uint32_t k = 0; k < n.emb; ++k) x[15 + k] = n.e[i * n.emb + k];
    std::vector<float> h1(n.h1), h2(n.h2);
    const float* w = n.w.data();
    for (std::uint32_t j = 0; j < n.h1; ++j) {
        float s = w[n.nIn * n.h1 + j];
        for (std::uint32_t k = 0; k < n.nIn; ++k) s += w[j * n.nIn + k] * x[k];
        h1[j] = std::max(s, 0.0f);
    }
    const std::uint32_t w2 = n.nIn * n.h1 + n.h1, b2 = w2 + n.h1 * n.h2, w3 = b2 + n.h2;
    for (std::uint32_t j = 0; j < n.h2; ++j) {
        float s = w[b2 + j];
        for (std::uint32_t k = 0; k < n.h1; ++k) s += w[w2 + j * n.h1 + k] * h1[k];
        h2[j] = std::max(s, 0.0f);
    }
    float z = w[w3 + n.h2];
    for (std::uint32_t k = 0; k < n.h2; ++k) z += w[w3 + k] * h2[k];
    return z;
}

// ---- the scene on the CPU -------------------------------------------------------------------------------

struct MeshCpu {
    std::vector<float> positions;         // welded, 3 per vertex
    std::vector<std::uint32_t> indices;   // triangles ordered by part
    std::vector<std::uint32_t> partOfTri; // per triangle in draw order
    std::vector<PartGpu> parts;
    V3 centre;
    float radius = 0;
};

struct KeyHash {
    std::size_t operator()(const std::array<std::uint32_t, 3>& k) const noexcept {
        return (k[0] * 73856093u) ^ (k[1] * 19349663u) ^ (k[2] * 83492791u);
    }
};

V3 ToV3(Vector3 v) { return { v.x, v.y, v.z }; }

/// Orders the triangles by part, welds the vertices and computes each part's sphere and normal cone.
MeshCpu BuildMesh(const std::vector<Triangle>& tris, const std::vector<std::uint32_t>& groupOf, std::size_t groupCount) {
    MeshCpu m;
    std::vector<std::uint32_t> counts(groupCount, 0), start(groupCount, 0);
    for (const std::uint32_t g : groupOf) ++counts[g];
    std::uint32_t run = 0;
    for (std::size_t g = 0; g < groupCount; ++g) { start[g] = run; run += counts[g]; }
    std::vector<std::uint32_t> order(tris.size()), cursor = start;
    for (std::size_t t = 0; t < tris.size(); ++t) order[cursor[groupOf[t]]++] = static_cast<std::uint32_t>(t);

    std::unordered_map<std::array<std::uint32_t, 3>, std::uint32_t, KeyHash> ids;
    ids.reserve(tris.size());
    m.indices.reserve(3 * tris.size());
    m.partOfTri.resize(tris.size());
    V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (std::size_t d = 0; d < order.size(); ++d) {
        const Triangle& t = tris[order[d]];
        m.partOfTri[d] = groupOf[order[d]];
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            std::array<std::uint32_t, 3> key;
            std::memcpy(key.data(), &v, 12);
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                m.positions.insert(m.positions.end(), { v.x, v.y, v.z });
                lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
                hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
            }
            m.indices.push_back(it->second);
        }
    }
    m.centre = (lo + hi) * 0.5f;
    for (std::size_t v = 0; v < m.positions.size(); v += 3) {
        m.radius = std::max(m.radius, Len(V3{ m.positions[v], m.positions[v + 1], m.positions[v + 2] } - m.centre));
    }

    m.parts.resize(groupCount);
    for (std::size_t g = 0; g < groupCount; ++g) {
        PartGpu& p = m.parts[g];
        p.first = 3 * start[g];
        p.count = 3 * counts[g];
        V3 blo{ 1e30f, 1e30f, 1e30f }, bhi{ -1e30f, -1e30f, -1e30f }, mean{};
        for (std::uint32_t d = start[g]; d < start[g] + counts[g]; ++d) {
            const Triangle& t = tris[order[d]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                blo = { std::min(blo.x, v.x), std::min(blo.y, v.y), std::min(blo.z, v.z) };
                bhi = { std::max(bhi.x, v.x), std::max(bhi.y, v.y), std::max(bhi.z, v.z) };
            }
            mean = mean + Cross(ToV3(t.v1) - ToV3(t.v0), ToV3(t.v2) - ToV3(t.v0));  // area weighted
        }
        const V3 c = (blo + bhi) * 0.5f;
        float r = 0;
        float minCos = 1.0f;
        float perimPerArea = 0.0f;  // the largest perimeter / area: a thin triangle is seen with snapping error
        bool sliver = false;        // a zero-area triangle has no normal and no screen facing: never culled
        const bool flat = Len(mean) <= 0.0f;
        const V3 axis = Norm(mean);
        for (std::uint32_t d = start[g]; d < start[g] + counts[g]; ++d) {
            const Triangle& t = tris[order[d]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) r = std::max(r, Len(ToV3(v) - c));
            const V3 n = Cross(ToV3(t.v1) - ToV3(t.v0), ToV3(t.v2) - ToV3(t.v0));
            const float twiceArea = Len(n);
            if (twiceArea > 0.0f) {
                minCos = std::min(minCos, Dot(Norm(n), axis));
                const float perimeter = Len(ToV3(t.v1) - ToV3(t.v0)) + Len(ToV3(t.v2) - ToV3(t.v1)) +
                                        Len(ToV3(t.v0) - ToV3(t.v2));
                perimPerArea = std::max(perimPerArea, 2.0f * perimeter / twiceArea);
            } else {
                sliver = true;
            }
        }
        // A small margin keeps the cone conservative against float rounding.
        const float half = std::acos(std::clamp(minCos, -1.0f, 1.0f)) + 2.0e-3f;
        p.sphere[0] = c.x; p.sphere[1] = c.y; p.sphere[2] = c.z; p.sphere[3] = r * 1.0001f + 1.0e-7f;
        p.cone[0] = axis.x; p.cone[1] = axis.y; p.cone[2] = axis.z;
        const bool usable = !flat && !sliver && half < 1.5f;
        p.cone[3] = usable ? std::cos(half) : -2.0f;
        p.sinA = usable ? std::sin(half) : 1.0f;
        p.perimPerArea = usable ? perimPerArea : 0.0f;
    }
    return m;
}

// ---- the scene on the GPU -------------------------------------------------------------------------------

GLuint MakeBuffer(GLenum target, std::size_t bytes, const void* data, GLenum usage = kDynamicCopy) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(target, id);
    gl.BufferData(target, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 4)), data, usage);
    return id;
}

GLuint MakeTexture(GLenum format, int w, int h, int levels) {
    GLuint id = 0;
    gl.GenTextures(1, &id);
    gl.BindTexture(kTexture2D, id);
    gl.TexStorage2D(kTexture2D, levels, format, w, h);
    gl.TexParameteri(kTexture2D, kMinFilter, static_cast<GLint>(levels > 1 ? kNearestMipNearest : kNearest));
    gl.TexParameteri(kTexture2D, kMagFilter, static_cast<GLint>(kNearest));
    gl.TexParameteri(kTexture2D, kWrapS, static_cast<GLint>(kClampToEdge));
    gl.TexParameteri(kTexture2D, kWrapT, static_cast<GLint>(kClampToEdge));
    return id;
}

GLuint MakeFbo(GLuint colour, int level, GLuint depth) {
    GLuint id = 0;
    gl.GenFramebuffers(1, &id);
    gl.BindFramebuffer(kFramebuffer, id);
    gl.FramebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, colour, level);
    if (depth != 0) gl.FramebufferTexture2D(kFramebuffer, kDepthAttachment, kTexture2D, depth, 0);
    if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) Fail("framebuffer incomplete");
    return id;
}

/// One frame's camera, with everything the passes need.
struct CamState {
    Cam cam;
    M4 view{}, proj{}, vp{};
    std::array<std::array<float, 4>, 6> planes{};
    V3 fwd;
};

struct CullProg {
    GLuint id = 0;
    GLint cmdBase = -1, counterSlot = -1, view = -1, planes = -1, eye = -1, fwd = -1, proj = -1, zcut = -1,
          cacheBase = -1, keyTag = -1, v4Flags = -1, frameIdx = -1, bfMargin = -1;
    GLint partFirst = -1, partLimit = -1;  // idea 180: the PART_RANGE variant only
    GLint eyes = -1, fwds = -1, bases = -1, cslots = -1;  // idea 180: the NET_MULTI variant only
};

// Idea 180: the network runs of one frame (layer 1's miss first when there is one, then layer 2's prefetches). Only
// what the network reads: each run's eye and view direction, and where its list goes.
inline constexpr std::uint32_t kMaxRuns = 1 + nosp::x180::kMaxChain;
struct NetRuns {
    std::uint32_t n, layer1;  // layer1: 1 when runs[0] is layer 1's miss
    float eyes[kMaxRuns][3], fwds[kMaxRuns][3];
    std::uint32_t bases[kMaxRuns], slots[kMaxRuns];
};
inline constexpr std::uint32_t kPlanMask = 1023;  // an arm keeps the runs of its last 1024 decided frames

/// A network pass can report where it is (set-up done, pass submitted, barrier done); the timed arms pass NoMark,
/// which compiles to nothing. The breakdown mode passes a type that switches GPU timer queries there.
struct NoMark {
    void At(int) {}
};

// ---- the configurable onion cache (idea 165) ------------------------------------------------------------
// Mirrors scripts/onion_rule.py: K stored anchors, each with its own GPU visible list; a ring or least-recently-used
// store; the zone test of V2 (InsideBall); an optional outer layer served until its refresh age; linear or bucketed
// search. A bucket is a cube-map cell (24: face x quadrant of the direction from the rig) and a distance shell.
// A bucketed query tests the anchors of its own cell and of the cells one hop away, in its shell and both neighbour
// shells. Anchors are tested in slot order in both searches, so the first valid anchor is the same.

struct OnionCfg {
    std::uint32_t K = 1;              // stored lists, 1 to 256 (1 = idea 149's V2)
    float outerZoneDeg = 0.0f;        // 0: one layer only
    std::uint32_t outerRefresh = 16;  // decisions a list may serve in the outer layer
    bool bucket = false;              // search: false linear, true bucketed
    bool lru = false;                 // store: false ring, true least recently used
    bool tour = false;                // protocol: false per view (reset), true tour (cache kept across views)
};

struct Settings {
    int width = 1024, height = 1024, hizBase = 512, hizLevels = 4;
    ZoneParams zone;
    std::uint32_t slots = 64, verifyEvery = 16, verifyMod = 8, fallbackLimit = 64;
    float hideThreshold = -1.0f;  // < 0: the weights file's own
    V3 rig;
    float unit = 1.0f;
    OnionCfg onion;
    nosp::x180::TwoCfg two;  // idea 180: layer 2 (K and the store are the onion's)
    int leanImpl = 0;        // idea 180: the lean network run: 0 compute pass, 1 vertex-stage pass
};

constexpr std::uint32_t kOnionCells = 24;
constexpr int kOnionShellMin = -64, kOnionShells = 128;
constexpr std::size_t kOnionBuckets = kOnionCells * kOnionShells;

// The index of the lowest set bit (MSVC).
inline int OnionCtz(std::uint64_t x) {
    unsigned long i = 0;
    _BitScanForward64(&i, x);
    return static_cast<int>(i);
}

// The cube-map cell of a direction (python: onion_rule.cell_of). Ties on |component| go to the first axis.
inline int OnionCellOf(const double r[3]) {
    int ax = 0;
    for (int i = 1; i < 3; ++i)
        if (std::fabs(r[i]) > std::fabs(r[ax])) ax = i;
    int others[2] = { 0, 0 }, k = 0;
    for (int i = 0; i < 3; ++i)
        if (i != ax) others[k++] = i;
    const int quad = (r[others[0]] > 0.0 ? 2 : 0) + (r[others[1]] > 0.0 ? 1 : 0);
    const int face = ax * 2 + (r[ax] > 0.0 ? 1 : 0);
    return face * 4 + quad;
}

// The cells one hop away from each cell, from a 0.5 degree lat-long grid with the longitude wrap (python:
// onion_rule.cell_adjacency; the same grid: lat -89.75 .. 89.75, lon -179.75 .. 179.75).
inline std::array<std::uint32_t, kOnionCells> OnionAdjacency() {
    constexpr int NL = 360, NO = 720;
    const double pi = 3.14159265358979323846;
    std::vector<int> cell(static_cast<std::size_t>(NL) * NO);
    for (int i = 0; i < NL; ++i) {
        const double la = (-89.75 + 0.5 * i) * pi / 180.0;
        for (int j = 0; j < NO; ++j) {
            const double lo = (-179.75 + 0.5 * j) * pi / 180.0;
            const double d[3] = { std::cos(la) * std::cos(lo), std::cos(la) * std::sin(lo), std::sin(la) };
            cell[static_cast<std::size_t>(i) * NO + j] = OnionCellOf(d);
        }
    }
    std::array<std::uint32_t, kOnionCells> adj{};
    const auto link = [&](int a, int b) {
        if (a != b) {
            adj[a] |= 1u << b;
            adj[b] |= 1u << a;
        }
    };
    for (int i = 0; i < NL; ++i) {
        for (int j = 0; j < NO; ++j) {
            const int c = cell[static_cast<std::size_t>(i) * NO + j];
            if (j + 1 < NO) link(c, cell[static_cast<std::size_t>(i) * NO + j + 1]);
            else link(c, cell[static_cast<std::size_t>(i) * NO]);  // the wrap at +-180 degrees
            if (i + 1 < NL) link(c, cell[static_cast<std::size_t>(i + 1) * NO + j]);
        }
    }
    return adj;
}

// The bucket of a camera: cell * kOnionShells + (shell - kOnionShellMin), the shell clamped to the table (clamping
// keeps the candidate set a superset; every candidate is still tested with InsideBall).
inline std::uint32_t OnionBucketOf(V3 eye, const Settings& st, int* cellOut = nullptr) {
    const double d[3] = { double(eye.x) - double(st.rig.x), double(eye.y) - double(st.rig.y), double(eye.z) - double(st.rig.z) };
    const double dist = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    const int cell = OnionCellOf(d);
    const double v = std::floor(std::log2(std::max(dist, 1.0e-12) / double(st.unit)) * double(st.zone.shellsPerOctave));
    const int shell = static_cast<int>(std::min(std::max(v, double(kOnionShellMin)), double(kOnionShellMin + kOnionShells - 1)));
    if (cellOut != nullptr) *cellOut = cell;
    return static_cast<std::uint32_t>(cell * kOnionShells + (shell - kOnionShellMin));
}

// The anchors of one onion arm: the eye each list was made from, its decision index, its bucket and its LRU use.
struct OnionState {
    std::vector<V3> eye;
    std::vector<std::uint8_t> full;
    std::vector<std::uint32_t> frame, used, bucket;  // frame: decision index of the store; used: LRU clock
    std::vector<std::array<std::uint64_t, 4>> mask;  // per bucket, the slots stored in it (bit = slot)
    std::uint32_t ringNext = 0, clock = 0, decisions = 0;
    bool primed = false;

    void Reset(std::uint32_t K) {
        eye.assign(K, V3{});
        full.assign(K, 0);
        frame.assign(K, 0);
        used.assign(K, 0);
        bucket.assign(K, 0);
        mask.assign(kOnionBuckets, std::array<std::uint64_t, 4>{ 0, 0, 0, 0 });
        ringNext = clock = decisions = 0;
    }
};

struct OnionHit {
    int slot = -1;           // -1: miss
    int layer = 0;           // 1 inner, 2 outer
    std::uint32_t cmp = 0;   // anchors tested
};

// The lookup (python: OnionCache.lookup). idx is the decision index of this frame. Inner zone over all candidates
// first, then the outer layer over the candidates whose list is younger than the refresh age.
inline OnionHit OnionLookup(const OnionState& s, const OnionCfg& cfg, const Settings& st, V3 eye, std::uint32_t idx) {
    static const std::array<std::uint32_t, kOnionCells> adj = OnionAdjacency();
    std::array<int, 256> cand{};
    int n = 0;
    if (!cfg.bucket) {
        for (std::uint32_t k = 0; k < cfg.K; ++k)
            if (s.full[k] != 0) cand[n++] = static_cast<int>(k);
    } else {
        std::array<std::uint64_t, 4> bits{ 0, 0, 0, 0 };
        int cell = 0;
        const std::uint32_t b = OnionBucketOf(eye, st, &cell);
        const int shell = static_cast<int>(b % kOnionShells);
        const std::uint32_t cells = (1u << cell) | adj[cell];
        for (int c = 0; c < static_cast<int>(kOnionCells); ++c) {
            if (((cells >> c) & 1u) == 0) continue;
            for (int ds = -1; ds <= 1; ++ds) {
                const int sh = shell + ds;
                if (sh < 0 || sh >= kOnionShells) continue;
                const auto& m = s.mask[static_cast<std::size_t>(c * kOnionShells + sh)];
                for (int w = 0; w < 4; ++w) bits[w] |= m[w];
            }
        }
        for (int w = 0; w < 4; ++w)
            for (std::uint64_t x = bits[w]; x != 0; x &= x - 1) cand[n++] = w * 64 + OnionCtz(x);
    }
    OnionHit h;
    for (int i = 0; i < n; ++i) {
        ++h.cmp;
        if (InsideBall(eye, s.eye[cand[i]], st.rig, st.zone)) {
            h.slot = cand[i];
            h.layer = 1;
            return h;
        }
    }
    if (cfg.outerZoneDeg > 0.0f) {
        ZoneParams oz;
        oz.zoneDeg = cfg.outerZoneDeg;
        oz.shellsPerOctave = st.zone.shellsPerOctave;
        for (int i = 0; i < n; ++i) {
            if (idx - s.frame[cand[i]] >= cfg.outerRefresh) continue;
            ++h.cmp;
            if (InsideBall(eye, s.eye[cand[i]], st.rig, oz)) {
                h.slot = cand[i];
                h.layer = 2;
                return h;
            }
        }
    }
    return h;
}

// The store (python: _slot_for_store and _put): the first empty slot, else the ring pointer or the least recently
// used slot. Returns the slot written.
inline std::uint32_t OnionStore(OnionState& s, const OnionCfg& cfg, const Settings& st, V3 eye, std::uint32_t idx) {
    std::uint32_t slot = cfg.K;
    for (std::uint32_t k = 0; k < cfg.K; ++k)
        if (s.full[k] == 0) { slot = k; break; }
    if (slot == cfg.K) {
        if (cfg.lru) {
            slot = 0;
            for (std::uint32_t k = 1; k < cfg.K; ++k)
                if (s.used[k] < s.used[slot]) slot = k;
        } else {
            slot = s.ringNext;
            s.ringNext = (s.ringNext + 1) % cfg.K;
        }
    }
    if (s.full[slot] != 0) {
        auto& old = s.mask[s.bucket[slot]];
        old[slot / 64] &= ~(std::uint64_t{ 1 } << (slot % 64));
    }
    const std::uint32_t b = OnionBucketOf(eye, st);
    s.eye[slot] = eye;
    s.frame[slot] = idx;
    s.bucket[slot] = b;
    s.full[slot] = 1;
    s.mask[b][slot / 64] |= std::uint64_t{ 1 } << (slot % 64);
    s.used[slot] = ++s.clock;
    return slot;
}

// A hit (python: step): the LRU clock of the anchor used.
inline void OnionTouch(OnionState& s, std::uint32_t slot) { s.used[slot] = ++s.clock; }

struct Scene {
    Settings s;
    MeshCpu mesh;
    std::uint32_t partCount = 0, triCount = 0;
    GLuint vao = 0, partsBuf = 0, partOfTriBuf = 0, countsBuf = 0, flagsBuf = 0, logitBuf = 0;
    GLuint pointVao = 0;  // idea 180: no attributes (the vertex-stage network pass draws one point per part)
    GLuint fbo = 0, colourTex = 0, depthTex = 0, idFbo = 0, idTex = 0, idDepthTex = 0, pyrTex = 0;
    GLuint progDraw = 0, progId = 0, progPyr = 0, progCount = 0;
    GLint drawMvp = -1, idMvp = -1, pyrLod = -1, pyrScale = -1;
    std::map<std::string, CullProg> cullProgs;

    void Create(MeshCpu&& m, const Settings& settings) {
        s = settings;
        mesh = std::move(m);
        partCount = static_cast<std::uint32_t>(mesh.parts.size());
        triCount = static_cast<std::uint32_t>(mesh.indices.size() / 3);
        gl.GenVertexArrays(1, &vao);
        gl.BindVertexArray(vao);
        MakeBuffer(kArrayBuffer, mesh.positions.size() * 4, mesh.positions.data(), kStaticDraw);
        gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
        gl.EnableVertexAttribArray(0);
        MakeBuffer(kElementBuffer, mesh.indices.size() * 4, mesh.indices.data(), kStaticDraw);
        partsBuf = MakeBuffer(kStorageBuffer, mesh.parts.size() * sizeof(PartGpu), mesh.parts.data(), kStaticDraw);
        partOfTriBuf = MakeBuffer(kStorageBuffer, mesh.partOfTri.size() * 4, mesh.partOfTri.data(), kStaticDraw);
        gl.GenVertexArrays(1, &pointVao);
        countsBuf = MakeBuffer(kStorageBuffer, partCount * 4, nullptr);
        flagsBuf = MakeBuffer(kStorageBuffer, partCount * 4, nullptr);
        logitBuf = MakeBuffer(kStorageBuffer, partCount * 4, nullptr);

        colourTex = MakeTexture(kRGBA8, s.width, s.height, 1);
        depthTex = MakeTexture(kDepth32F, s.width, s.height, 1);
        fbo = MakeFbo(colourTex, 0, depthTex);
        idTex = MakeTexture(kR32UI, s.width, s.height, 1);
        idDepthTex = MakeTexture(kDepth32F, s.width, s.height, 1);
        idFbo = MakeFbo(idTex, 0, idDepthTex);
        pyrTex = MakeTexture(kR32F, s.hizBase, s.hizBase, s.hizLevels);

        std::string err;
        const auto prog = [&err](std::initializer_list<std::pair<GLenum, std::string>> stages) {
            const GLuint id = MakeProgram(stages, err);
            if (id == 0) Fail(err);
            return id;
        };
        progDraw = prog({ { kVertexShader, WithDefines(kMiscShaderSource, "#define DRAW_VERT\n") },
                          { kFragmentShader, WithDefines(kMiscShaderSource, "#define DRAW_FRAG\n") } });
        progId = prog({ { kVertexShader, WithDefines(kMiscShaderSource, "#define DRAW_VERT\n") },
                        { kFragmentShader, WithDefines(kMiscShaderSource, "#define DRAW_FRAG\n#define ID_OUT\n") } });
        progPyr = prog({ { kComputeShader, WithDefines(kMiscShaderSource, "#define PYR_COMP\n") } });
        progCount = prog({ { kComputeShader, WithDefines(kMiscShaderSource, "#define COUNT_COMP\n") } });
        drawMvp = gl.GetUniformLocation(progDraw, "mvp");
        idMvp = gl.GetUniformLocation(progId, "mvp");
        pyrLod = gl.GetUniformLocation(progPyr, "srcLod");
        pyrScale = gl.GetUniformLocation(progPyr, "srcScale");
        gl.UseProgram(progPyr);
        gl.Uniform1i(gl.GetUniformLocation(progPyr, "src"), 0);
        gl.UseProgram(progCount);
        gl.Uniform1i(gl.GetUniformLocation(progCount, "ids"), 1);

        gl.Disable(0x0BE2);  // blend (raylib turns it on)
        gl.Enable(kDepthTest);
        gl.DepthFunc(kLess);
        gl.DepthMask(1);
        gl.Enable(kCullFaceCap);
        gl.CullFace(kBack);
        gl.FrontFace(kCcw);
        gl.ClearColor(0, 0, 0, 1);
        gl.BindBufferBase(kStorageBuffer, 0, partsBuf);
    }

    /// A variant of cull.comp, compiled once per set of defines.
    const CullProg& Cull(const std::string& defines) {
        auto it = cullProgs.find(defines);
        if (it != cullProgs.end()) return it->second;
        std::string err;
        CullProg p;
        if (defines.find("VERT_STAGE") != std::string::npos) {
            p.id = MakeProgram({ { kVertexShader, WithDefines(kCullShaderSource, defines) },
                                 { kFragmentShader, WithDefines(kMiscShaderSource, "#define DRAW_FRAG\n") } }, err);
        } else {
            p.id = MakeProgram({ { kComputeShader, WithDefines(kCullShaderSource, defines) } }, err);
        }
        if (p.id == 0) Fail(err + " (defines: " + defines + ")");
        gl.UseProgram(p.id);
        const auto loc = [&p](const char* name) { return gl.GetUniformLocation(p.id, name); };
        gl.Uniform1ui(loc("partCount"), partCount);
        gl.Uniform3f(loc("rig"), s.rig.x, s.rig.y, s.rig.z);
        gl.Uniform1f(loc("unit"), s.unit);
        gl.Uniform1i(loc("hiz"), 0);
        gl.Uniform2f(loc("hizSize"), static_cast<float>(s.hizBase), static_cast<float>(s.hizBase));
        gl.Uniform1i(loc("hizTop"), s.hizLevels - 1);
        gl.Uniform1ui(loc("verifyMod"), std::max(s.verifyMod, 1u));
        gl.Uniform1ui(loc("fallbackLimit"), s.fallbackLimit);
        p.cmdBase = loc("cmdBase"); p.counterSlot = loc("counterSlot"); p.view = loc("view");
        p.planes = loc("planes[0]"); p.eye = loc("eye"); p.fwd = loc("fwd"); p.proj = loc("proj");
        p.zcut = loc("zcut"); p.cacheBase = loc("cacheBase"); p.keyTag = loc("keyTag");
        p.v4Flags = loc("v4Flags"); p.frameIdx = loc("frameIdx"); p.bfMargin = loc("bfMargin");
        p.partFirst = loc("partFirst"); p.partLimit = loc("partLimit");
        p.eyes = loc("eyes[0]"); p.fwds = loc("fwds[0]"); p.bases = loc("bases[0]"); p.cslots = loc("cslots[0]");
        return cullProgs.emplace(defines, p).first->second;
    }

    /// The rasterizer margin of the back-face test for this camera (see kSnapPx), from the target's focal length.
    [[nodiscard]] float Margin(const CamState& c) const {
        return BackfaceMargin(std::min(c.proj[0] * static_cast<float>(s.width), c.proj[5] * static_cast<float>(s.height)) * 0.5f);
    }

    [[nodiscard]] CamState MakeCam(Cam cam) const {
        const float dc = Len(cam.eye - mesh.centre);
        cam.nearZ = std::max(0.02f * mesh.radius, (dc - mesh.radius) * 0.95f);
        cam.farZ = (dc + mesh.radius) * 1.05f;
        CamState c;
        c.cam = cam;
        c.view = ViewMatrix(cam);
        c.proj = ProjMatrix(cam, static_cast<float>(s.width) / static_cast<float>(s.height));
        c.vp = Mul(c.proj, c.view);
        c.planes = FrustumPlanes(c.vp);
        c.fwd = Norm(cam.target - cam.eye);
        return c;
    }

    void BeginMainTarget() const {
        gl.BindFramebuffer(kFramebuffer, fbo);
        gl.Viewport(0, 0, s.width, s.height);
        gl.Clear(kColorBit | kDepthBit);
    }

    /// The whole mesh, one draw call.
    void DrawWhole(const CamState& c) const {
        gl.UseProgram(progDraw);
        gl.UniformMatrix4fv(drawMvp, 1, 0, c.vp.data());
        BeginMainTarget();
        gl.BindVertexArray(vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
    }

    /// One indirect multi-draw of a command list; the count comes from the counter buffer on the GPU.
    void DrawList(const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf, std::uint32_t slot) const {
        gl.UseProgram(progDraw);
        gl.UniformMatrix4fv(drawMvp, 1, 0, c.vp.data());
        BeginMainTarget();
        gl.BindVertexArray(vao);
        gl.BindBuffer(kIndirectBuffer, cmdBuf);
        gl.BindBuffer(kParameterBuffer, counterBuf);
        gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ 20 } * cmdBase),
                                          static_cast<GLintptr>(4) * slot, static_cast<GLsizei>(partCount), 0);
    }

    /// The depth pyramid of the main target's depth: level 0 is hizBase, each texel the farthest of the 2 x 2 below.
    /// One compute dispatch writes four levels; eight levels take a second, small dispatch.
    void BuildPyramid() const {
        gl.UseProgram(progPyr);
        gl.ActiveTexture(kTexture0);
        for (int pass = 0; pass * 4 < s.hizLevels; ++pass) {
            gl.BindTexture(kTexture2D, pass == 0 ? depthTex : pyrTex);
            gl.Uniform1i(pyrLod, pass == 0 ? 0 : 3);
            gl.Uniform1i(pyrScale, (pass == 0 && s.hizBase == s.width) ? 1 : 2);
            for (int l = 0; l < 4; ++l) gl.BindImageTexture(static_cast<GLuint>(l), pyrTex, pass * 4 + l, 0, 0, 0x88B9, kR32F);
            const GLuint groups = static_cast<GLuint>((s.hizBase >> (pass * 4)) / 8);
            gl.DispatchCompute(groups, groups, 1);
            gl.MemoryBarrier(kFetchBarrier | 0x20);
        }
    }

    /// The per-part pass: counter reset, one dispatch, the barrier before the draw reads the list.
    void RunCull(const CullProg& p, const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf,
                 std::uint32_t slot) const {
        NoMark none;
        RunCullM(p, c, cmdBuf, cmdBase, counterBuf, slot, none);
    }

    /// RunCull with a mark type (see NoMark). The GL calls are the copied ones, in the copied order.
    template <class M>
    void RunCullM(const CullProg& p, const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf,
                  std::uint32_t slot, M& mk) const {
        gl.BindBuffer(kStorageBuffer, counterBuf);
        gl.ClearBufferSubData(kStorageBuffer, kR32UI, static_cast<GLintptr>(4) * slot, 4, kRedInteger, kUnsignedInt, nullptr);
        gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
        gl.BindBufferBase(kStorageBuffer, 2, counterBuf);
        gl.UseProgram(p.id);
        gl.Uniform1ui(p.cmdBase, cmdBase);
        gl.Uniform1ui(p.counterSlot, slot);
        gl.UniformMatrix4fv(p.view, 1, 0, c.view.data());
        gl.Uniform4fv(p.planes, 6, c.planes[0].data());
        gl.Uniform3f(p.eye, c.cam.eye.x, c.cam.eye.y, c.cam.eye.z);
        gl.Uniform3f(p.fwd, c.fwd.x, c.fwd.y, c.fwd.z);
        gl.Uniform4f(p.proj, c.proj[0], c.proj[5], c.cam.nearZ, c.cam.farZ);
        gl.Uniform1f(p.bfMargin, Margin(c));
        gl.ActiveTexture(kTexture0);
        gl.BindTexture(kTexture2D, pyrTex);
        mk.At(0);
        gl.DispatchCompute((partCount + 63) / 64, 1, 1);
        mk.At(1);
        gl.MemoryBarrier(kStorageBarrier | kCommandBarrier);
        mk.At(2);
    }

    /// Idea 180: the lean network run. Runs first .. first + count - 1 of \p r in ONE pass (\p p is a NET_MULTI
    /// variant; \p vertex: its VERT_STAGE form). Only what the network reads is sent: the weights' bindings, the hide
    /// threshold, and per run the eye, the view direction and where its list goes. No camera matrix, no frustum, no
    /// pyramid texture, no read-back; one barrier before the draw reads a list.
    template <class M>
    void RunLean(const CullProg& p, bool vertex, const NetRuns& r, std::uint32_t first, std::uint32_t count, GLuint cmdBuf,
                 GLuint counterBuf, GLuint wBuf, GLuint eBuf, float zcut, M& mk, unsigned skip = 0) const {
        // skip (the cost mode's experiments only; the arms pass 0): 1 no barrier, 2 no counter reset
        gl.BindBuffer(kStorageBuffer, counterBuf);
        for (std::uint32_t i = first; i < first + count && (skip & 2u) == 0; ++i) {
            gl.ClearBufferSubData(kStorageBuffer, kR32UI, static_cast<GLintptr>(4) * r.slots[i], 4, kRedInteger, kUnsignedInt, nullptr);
        }
        gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
        gl.BindBufferBase(kStorageBuffer, 2, counterBuf);
        gl.BindBufferBase(kStorageBuffer, 3, wBuf);
        gl.BindBufferBase(kStorageBuffer, 4, eBuf);
        gl.UseProgram(p.id);
        gl.Uniform1f(p.zcut, zcut);
        const GLsizei n = static_cast<GLsizei>(count);
        glx.Uniform3fv(p.eyes, n, r.eyes[first]);
        glx.Uniform3fv(p.fwds, n, r.fwds[first]);
        glx.Uniform1uiv(p.bases, n, r.bases + first);
        glx.Uniform1uiv(p.cslots, n, r.slots + first);
        mk.At(0);
        if (vertex && (skip & 4u) != 0) {
            // experiment: no rasterizer-discard toggle and no other vertex array (the points are clipped anyway)
            glx.DrawArraysInstanced(kPoints, 0, static_cast<GLsizei>(partCount), n);
        } else if (vertex) {
            gl.Enable(kRasterizerDiscard);
            gl.BindVertexArray(pointVao);
            glx.DrawArraysInstanced(kPoints, 0, static_cast<GLsizei>(partCount), n);
            gl.Disable(kRasterizerDiscard);
        } else {
            gl.DispatchCompute((partCount + 63) / 64, count, 1);
        }
        mk.At(1);
        if ((skip & 1u) == 0) gl.MemoryBarrier(kStorageBarrier | kCommandBarrier);
        mk.At(2);
    }

    /// Idea 180: one part range [first, limit) of the per-part pass, for a prefetch spread over several frames. \p p is
    /// a PART_RANGE variant. Only the first range resets the counter, so the list grows range by range; nothing draws
    /// it until the last range is in.
    void RunCullRange(const CullProg& p, const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf,
                      std::uint32_t slot, std::uint32_t first, std::uint32_t limit, bool reset) const {
        if (reset) {
            gl.BindBuffer(kStorageBuffer, counterBuf);
            gl.ClearBufferSubData(kStorageBuffer, kR32UI, static_cast<GLintptr>(4) * slot, 4, kRedInteger, kUnsignedInt, nullptr);
        }
        gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
        gl.BindBufferBase(kStorageBuffer, 2, counterBuf);
        gl.UseProgram(p.id);
        gl.Uniform1ui(p.cmdBase, cmdBase);
        gl.Uniform1ui(p.counterSlot, slot);
        gl.Uniform1ui(p.partFirst, first);
        gl.Uniform1ui(p.partLimit, limit);
        gl.UniformMatrix4fv(p.view, 1, 0, c.view.data());
        gl.Uniform4fv(p.planes, 6, c.planes[0].data());
        gl.Uniform3f(p.eye, c.cam.eye.x, c.cam.eye.y, c.cam.eye.z);
        gl.Uniform3f(p.fwd, c.fwd.x, c.fwd.y, c.fwd.z);
        gl.Uniform4f(p.proj, c.proj[0], c.proj[5], c.cam.nearZ, c.cam.farZ);
        gl.Uniform1f(p.bfMargin, Margin(c));
        gl.ActiveTexture(kTexture0);
        gl.BindTexture(kTexture2D, pyrTex);
        if (limit > first) gl.DispatchCompute((limit - first + 63) / 64, 1, 1);
        gl.MemoryBarrier(kStorageBarrier | kCommandBarrier);
    }

    /// Exact visibility of one pose: pixels per part of the whole mesh drawn with part ids (untimed, read back).
    void ExactCounts(const CamState& c, std::uint32_t* out) const {
        gl.UseProgram(progId);
        gl.UniformMatrix4fv(idMvp, 1, 0, c.vp.data());
        gl.BindFramebuffer(kFramebuffer, idFbo);
        gl.Viewport(0, 0, s.width, s.height);
        const GLuint zero[4] = { 0, 0, 0, 0 };
        gl.ClearBufferuiv(kColor, 0, zero);
        gl.Clear(kDepthBit);
        gl.BindBufferBase(kStorageBuffer, 0, partOfTriBuf);
        gl.BindVertexArray(vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.ClearBufferData(kStorageBuffer, kR32UI, kRedInteger, kUnsignedInt, nullptr);
        gl.BindBufferBase(kStorageBuffer, 0, countsBuf);
        gl.UseProgram(progCount);
        gl.ActiveTexture(kTexture0 + 1);
        gl.BindTexture(kTexture2D, idTex);
        gl.MemoryBarrier(kFramebufferBarrier | kFetchBarrier);
        gl.DispatchCompute(static_cast<GLuint>(s.width + 15) / 16, static_cast<GLuint>(s.height + 15) / 16, 1);
        gl.MemoryBarrier(kStorageBarrier | 0x200);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(partCount) * 4, out);
        gl.BindBufferBase(kStorageBuffer, 0, partsBuf);
        gl.ActiveTexture(kTexture0);
    }
};

void UploadNet(Net& n) {
    n.wBuf = MakeBuffer(kStorageBuffer, n.w.size() * 4, n.w.data(), kStaticDraw);
    n.eBuf = MakeBuffer(kStorageBuffer, n.e.size() * 4, n.e.data(), kStaticDraw);
}

std::string NetDefines(const Net* n) {
    if (n == nullptr) return "#define EMPTY_MODEL\n#define NIN 16\n#define H1 1\n#define H2 1\n#define EMB 1\n";
    return "#define NIN " + std::to_string(n->nIn) + "\n#define H1 " + std::to_string(n->h1) + "\n#define H2 " +
           std::to_string(n->h2) + "\n#define EMB " + std::to_string(std::max(n->emb, 1u)) + "\n";
}

std::string LiveDefines(int tests) {
    std::string d;
    if (tests & 1) d += "#define DO_FRUSTUM\n";
    if (tests & 2) d += "#define DO_BACKFACE\n";
    if (tests & 4) d += "#define DO_HIZ\n";
    return d.empty() ? "#define NO_TEST\n" : d;
}

// ---- the arms -------------------------------------------------------------------------------------------

enum class Kind { Whole, Live, CullOnly, Pyr, DrawListOnly, Empty, V1, V2, V3, V4, V4Hit, Onion, Two, V2Opt };

struct PassCount {
    std::uint32_t netRuns = 0, pyrBuilds = 0;
    std::uint32_t outerHits = 0, comparisons = 0;  // onion only
    // idea 180 (two-layer arms): prefetches started, part ranges run, frames the spare served (and of those, by a
    // retired anchor), prefetches never used, switch-offs
    std::uint32_t prefetchRuns = 0, prefetchChunks = 0, spareHits = 0, retiredHits = 0, wasted = 0, sleeps = 0;
};

struct Arm {
    std::string name, kindText, weightsPath;
    Kind kind = Kind::Whole;
    int tests = 7;       // CullOnly: 1 frustum, 2 back-face, 4 pyramid
    int miss = -1;       // V4: 1 network, 0 pyramid, -1 calibrate at start-up
    int net = -1;        // index into the nets
    std::uint32_t slots = 1;
    GLuint cmdBuf = 0, counterBuf = 0, cacheBuf = 0, statsBuf = 0;
    std::vector<std::uint64_t> slotKey;
    std::vector<std::uint8_t> slotFull;
    bool haveLast = false;
    V3 lastEye;
    OnionState on;
    nosp::x180::TwoCfg twoCfg;       // idea 180: this arm's layer-2 settings (the mode is the arm's kind)
    nosp::x180::TwoState two;
    const CullProg* progNet = nullptr;    // idea 180: the network pass, looked up once
    const CullProg* progRange = nullptr;  // idea 180: its part-range variant (split > 1)
    const CullProg* progLean = nullptr;   // idea 180: the lean network pass (NET_MULTI; two-layer arms and v2_opt)
    float zcut = 0.0f;                    // idea 180: the network's hide threshold as a logit (lean pass)
    std::vector<NetRuns> plan;            // idea 180: the network runs of each decided frame (index: frame & kPlanMask)
    std::uint32_t curBase = 0, curSlot = 0;  // the list the last frame drew
    PassCount count;
    double calibModelNs = 0, calibExactNs = 0;
    [[nodiscard]] bool Draws() const { return kind != Kind::CullOnly && kind != Kind::Pyr; }
    [[nodiscard]] bool Audited() const { return Draws() && kind != Kind::Whole; }
};

/// One frame's host decisions. They are made before the frame's GL submit, so their time is measured apart.
/// prog: the cull the frame runs (nullptr: none). cell, cellMiss: V3's miss runs the cull from the cell centre.
/// slot: V3's list and V4's cache slot. pyramid: V4 builds the depth pyramid before the cull.
struct Decision {
    const CullProg* prog = nullptr;
    bool pyramid = false;
    bool cellMiss = false;
    std::uint32_t slot = 0;
    std::uint32_t keyTag = 0, v4Flags = 0, frameIdx = 0;
    CamState cell;
    // idea 180: layer 2's work of this frame (one network run, or one part range of it, into the spare list)
    bool prefetch = false, pfRange = false, pfReset = false;
    const CullProg* pfProg = nullptr;
    std::uint32_t pfSlot = 0, pfFirst = 0, pfLimit = 0;
    CamState pfCam;
};

struct Runner {
    Scene& sc;
    std::vector<Net>& nets;
    std::vector<Arm>& arms;
    GLuint dummy = 0;

    explicit Runner(Scene& scene, std::vector<Net>& n, std::vector<Arm>& a) : sc(scene), nets(n), arms(a) {
        dummy = MakeBuffer(kStorageBuffer, 64, nullptr);
        for (Arm& arm : arms) {
            if (arm.kind == Kind::V3 || arm.kind == Kind::V4) arm.slots = std::max(sc.s.slots, 1u);
            if (arm.kind == Kind::Onion) {
                arm.slots = sc.s.onion.K;
                arm.on.Reset(sc.s.onion.K);
            }
            if (arm.kind == Kind::Two) {
                // idea 180: K lists of the winners' store plus the spare; linear search, one layer, per-view reset
                if (sc.s.onion.K > 255) Fail("a two-layer arm takes at most 255 anchors");
                if (sc.s.onion.bucket || sc.s.onion.tour || sc.s.onion.outerZoneDeg > 0.0f) {
                    Fail("a two-layer arm needs --search linear, --protocol view and no outer layer");
                }
                const nosp::x180::Mode mode = arm.twoCfg.mode;
                arm.twoCfg = sc.s.two;
                arm.twoCfg.mode = mode;
                arm.twoCfg.K = sc.s.onion.K;
                arm.twoCfg.lru = sc.s.onion.lru;
                if (mode == nosp::x180::Mode::Arc2 && arm.twoCfg.split != 1) Fail("the arm kind two (the improved rule) needs --split 1");
                arm.slots = sc.s.onion.K + arm.twoCfg.Spares();
                arm.two.Reset(arm.twoCfg);
                // compiled here, outside every timed pass
                arm.progNet = &sc.Cull("#define NET_ALL\n" + NetDefines(NetOf(arm)));
                arm.progRange = arm.twoCfg.split > 1 ? &sc.Cull("#define NET_ALL\n#define PART_RANGE\n" + NetDefines(NetOf(arm)))
                                                     : arm.progNet;
            }
            if (arm.kind == Kind::Two || arm.kind == Kind::V2Opt) {
                if (NetOf(arm) == nullptr) Fail("arm " + arm.name + " needs a network");
                arm.progLean = &sc.Cull(std::string("#define NET_ALL\n#define NET_MULTI\n") + (sc.s.leanImpl == 1 ? "#define VERT_STAGE\n" : "") +
                                        NetDefines(NetOf(arm)));
                arm.zcut = Zcut(NetOf(arm)->hideThreshold);
                arm.plan.assign(kPlanMask + 1, NetRuns{});
            }
            const std::uint32_t lists = (arm.kind == Kind::V3 || arm.kind == Kind::Onion || arm.kind == Kind::Two) ? arm.slots : 1;
            arm.cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * sc.partCount * lists, nullptr);
            arm.counterBuf = MakeBuffer(kStorageBuffer, std::size_t{ 4 } * lists, nullptr);
            if (arm.kind == Kind::V4 || arm.kind == Kind::V4Hit) {
                arm.cacheBuf = MakeBuffer(kStorageBuffer, std::size_t{ 4 } * sc.partCount * arm.slots, nullptr);
                arm.statsBuf = MakeBuffer(kStorageBuffer, 32, nullptr);
            }
            arm.slotKey.assign(arm.slots, 0);
            arm.slotFull.assign(arm.slots, 0);
        }
    }

    [[nodiscard]] const Net* NetOf(const Arm& a) const { return a.net >= 0 ? &nets[static_cast<std::size_t>(a.net)] : nullptr; }

    void BindNet(const Arm& a, const CullProg& p) const {
        const Net* n = NetOf(a);
        gl.BindBufferBase(kStorageBuffer, 3, n != nullptr ? n->wBuf : dummy);
        gl.BindBufferBase(kStorageBuffer, 4, n != nullptr ? n->eBuf : dummy);
        // A network's own threshold (calibrated per network, written in its weights file) is the one used.
        const float t = n != nullptr ? n->hideThreshold : (sc.s.hideThreshold > 0.0f ? sc.s.hideThreshold : 0.98f);
        gl.UseProgram(p.id);
        gl.Uniform1f(p.zcut, Zcut(t));
    }

    /// The camera at the centre of a cell, looking at the same target (V3 fills a table entry for the cell).
    [[nodiscard]] CamState CellCamera(std::uint64_t key, const CamState& c) const {
        Cam cam = c.cam;
        cam.eye = ZoneCentreEye(key, sc.s.rig, sc.s.unit, sc.s.zone);
        return sc.MakeCam(cam);
    }

    /// Untimed: empties the arm's caches and primes last frame's depth where the arm reads it.
    void Init(Arm& a, const CamState& c0) {
        if (a.kind == Kind::Onion) {
            if (!(sc.s.onion.tour && a.on.primed)) a.on.Reset(sc.s.onion.K);
            a.on.primed = true;
            a.count = {};
            a.curBase = a.curSlot = 0;
            return;
        }
        if (a.kind == Kind::Two) {
            a.two.Reset(a.twoCfg);
            a.count = {};
            a.curBase = a.curSlot = 0;
            return;
        }
        a.haveLast = false;
        std::fill(a.slotFull.begin(), a.slotFull.end(), std::uint8_t{ 0 });
        a.count = {};
        a.curBase = a.curSlot = 0;
        if (a.cacheBuf != 0) {
            gl.BindBuffer(kStorageBuffer, a.cacheBuf);
            gl.ClearBufferData(kStorageBuffer, kR32UI, kRedInteger, kUnsignedInt, nullptr);
            gl.BindBuffer(kStorageBuffer, a.statsBuf);
            gl.ClearBufferData(kStorageBuffer, kR32UI, kRedInteger, kUnsignedInt, nullptr);
        }
        const bool depth = a.kind == Kind::Live || a.kind == Kind::Pyr || a.kind == Kind::DrawListOnly ||
                           a.kind == Kind::V4 || a.kind == Kind::V4Hit || (a.kind == Kind::CullOnly && (a.tests & 4));
        if (depth) {
            sc.DrawWhole(c0);
            sc.BuildPyramid();
        }
        if (a.kind == Kind::DrawListOnly) sc.RunCull(sc.Cull(LiveDefines(7)), c0, a.cmdBuf, 0, a.counterBuf, 0);
        if (a.kind == Kind::V4Hit) FrameV4(a, c0, 0, 0, true);
        a.count = {};
    }

    /// The host state a pass changes. The decisions write it; the timed repeats restore it.
    struct Saved {
        std::vector<std::uint8_t> slotFull;
        std::vector<std::uint64_t> slotKey;
        bool haveLast = false;
        V3 lastEye;
        OnionState on;
        nosp::x180::TwoState two;
        std::uint32_t curBase = 0, curSlot = 0;
        PassCount count;
    };

    [[nodiscard]] Saved Save(const Arm& a) const {
        Saved s;
        s.slotFull = a.slotFull;
        s.slotKey = a.slotKey;
        s.haveLast = a.haveLast;
        s.lastEye = a.lastEye;
        s.on = a.on;
        s.two = a.two;
        s.curBase = a.curBase;
        s.curSlot = a.curSlot;
        s.count = a.count;
        return s;
    }

    static void Restore(Arm& a, const Saved& s) {
        a.slotFull = s.slotFull;
        a.slotKey = s.slotKey;
        a.haveLast = s.haveLast;
        a.lastEye = s.lastEye;
        a.on = s.on;
        a.two = s.two;
        a.curBase = s.curBase;
        a.curSlot = s.curSlot;
        a.count = s.count;
    }

    /// The host side of one V4 frame: the zone key and slot, the hit or miss, the verify sample, the pyramid choice,
    /// the program lookup, the host counters and the cache update. missPath 1 network, 0 pyramid. fixedKey: one key
    /// whatever the camera (v4_hit, calibration). Writes d for SubmitV4.
    void DecideV4(Arm& a, const CamState& c, std::uint32_t frame, int missPath, bool fixedKey, bool forceMiss, Decision& d) {
        const std::uint64_t key = fixedKey ? (forceMiss ? 1000 + frame : 7) : ZoneKey(c.cam.eye, sc.s.rig, sc.s.unit, sc.s.zone);
        const std::uint32_t slot = fixedKey ? 0 : ZoneSlot(key, a.slots);
        const bool miss = a.slotFull[slot] == 0 || a.slotKey[slot] != key;
        const bool hitOnly = a.kind == Kind::V4Hit && !miss;
        const bool verify = !hitOnly && !forceMiss && sc.s.verifyEvery > 0 && (frame + 1) % sc.s.verifyEvery == 0;
        d.pyramid = verify || (miss && missPath == 0);
        if (d.pyramid) ++a.count.pyrBuilds;
        d.prog = &sc.Cull("#define V4\n" + NetDefines(NetOf(a)));
        d.slot = slot;
        d.keyTag = ZoneTag(key);
        d.v4Flags = (missPath == 1 ? 1u : 0u) | (verify ? 2u : 0u);
        d.frameIdx = frame;
        if (miss) {
            a.slotFull[slot] = 1;
            a.slotKey[slot] = key;
            if (missPath == 1) ++a.count.netRuns;
        }
    }

    /// The GL side of one V4 frame: pyramid if chosen, bindings, uniforms, one cull, one indirect draw.
    void SubmitV4(Arm& a, const CamState& c, const Decision& d) {
        if (d.pyramid) sc.BuildPyramid();
        BindNet(a, *d.prog);
        gl.BindBufferBase(kStorageBuffer, 5, a.cacheBuf);
        gl.BindBufferBase(kStorageBuffer, 6, a.statsBuf);
        gl.Uniform1ui(d.prog->cacheBase, d.slot * sc.partCount);
        gl.Uniform1ui(d.prog->keyTag, d.keyTag);
        gl.Uniform1ui(d.prog->v4Flags, d.v4Flags);
        gl.Uniform1ui(d.prog->frameIdx, d.frameIdx);
        sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
        sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
    }

    /// One V4 frame, decided and submitted at once (start-up, calibration, the V4-hit pre-check).
    void FrameV4(Arm& a, const CamState& c, std::uint32_t frame, int missPath, bool fixedKey, bool forceMiss = false) {
        Decision d;
        DecideV4(a, c, frame, missPath, fixedKey, forceMiss, d);
        SubmitV4(a, c, d);
    }

    /// The host side of one frame of an arm: every zone test, cell lookup, cost choice, program lookup and host
    /// counter. It sets the arm's host state as the frame would, and writes d for Submit. No GL call.
    void Decide(Arm& a, const CamState& c, std::uint32_t frame, Decision& d) {
        nosp::x180::NoProbe none;
        DecideT(a, c, frame, d, none);
    }

    /// One more network run of a frame's plan: the eye, the view direction (towards the view's target, as MakeCam
    /// computes it) and the list it fills.
    void AddRun(NetRuns& pl, V3 eye, V3 target, std::uint32_t list) const {
        const V3 f = Norm(target - eye);
        const std::uint32_t i = pl.n++;
        pl.eyes[i][0] = eye.x; pl.eyes[i][1] = eye.y; pl.eyes[i][2] = eye.z;
        pl.fwds[i][0] = f.x; pl.fwds[i][1] = f.y; pl.fwds[i][2] = f.z;
        pl.bases[i] = list * sc.partCount;
        pl.slots[i] = list;
    }

    /// Decide with a probe (x180_two_layer.hpp); NoProbe compiles to nothing, so the timed decision is the plain one.
    template <class PR>
    void DecideT(Arm& a, const CamState& c, std::uint32_t frame, Decision& d, PR& pr) {
        d = Decision{};
        switch (a.kind) {
        case Kind::Whole:
            break;
        case Kind::Live:
            d.prog = &sc.Cull(LiveDefines(7));
            ++a.count.pyrBuilds;  // the pyramid of this frame, built in Submit
            break;
        case Kind::CullOnly:
            d.prog = &sc.Cull(LiveDefines(a.tests));
            if (a.tests & 4) ++a.count.pyrBuilds;
            break;
        case Kind::Pyr:
            ++a.count.pyrBuilds;
            break;
        case Kind::DrawListOnly:
            break;
        case Kind::Empty:
        case Kind::V1:
            d.prog = &sc.Cull("#define NET_ALL\n" + NetDefines(NetOf(a)));
            if (a.kind == Kind::V1) ++a.count.netRuns;
            break;
        case Kind::V2:
            // The zone test: the network runs only when the camera has left the stored answer's ball.
            if (!a.haveLast || !InsideBall(c.cam.eye, a.lastEye, sc.s.rig, sc.s.zone)) {
                d.prog = &sc.Cull("#define NET_ALL\n" + NetDefines(NetOf(a)));
                a.haveLast = true;
                a.lastEye = c.cam.eye;
                ++a.count.netRuns;
            }
            break;
        case Kind::V3: {
            // The cell lookup; a miss also builds the camera of the cell centre for the network's cull.
            const std::uint64_t key = ZoneKey(c.cam.eye, sc.s.rig, sc.s.unit, sc.s.zone);
            const std::uint32_t slot = ZoneSlot(key, a.slots);
            d.slot = slot;
            if (a.slotFull[slot] == 0 || a.slotKey[slot] != key) {
                d.prog = &sc.Cull("#define NET_ALL\n" + NetDefines(NetOf(a)));
                d.cell = CellCamera(key, c);
                d.cellMiss = true;
                a.slotFull[slot] = 1;
                a.slotKey[slot] = key;
                ++a.count.netRuns;
            }
            a.curBase = slot * sc.partCount;
            a.curSlot = slot;
            break;
        }
        case Kind::Onion: {
            const std::uint32_t idx = a.on.decisions++;
            const OnionHit h = OnionLookup(a.on, sc.s.onion, sc.s, c.cam.eye, idx);
            a.count.comparisons += h.cmp;
            std::uint32_t slot = 0;
            if (h.slot < 0) {
                slot = OnionStore(a.on, sc.s.onion, sc.s, c.cam.eye, idx);
                d.prog = &sc.Cull("#define NET_ALL\n" + NetDefines(NetOf(a)));
                d.cellMiss = true;
                d.cell = c;
                ++a.count.netRuns;
            } else {
                slot = static_cast<std::uint32_t>(h.slot);
                OnionTouch(a.on, slot);
                if (h.layer == 2) ++a.count.outerHits;
            }
            d.slot = slot;
            a.curBase = slot * sc.partCount;
            a.curSlot = slot;
            break;
        }
        case Kind::Two: {
            // Idea 180. Layer 1: the winners' zone test and miss path. Layer 2: the predictor, the cover test and at
            // most one prefetch (or one part range of it), never in a frame where layer 1 runs the network.
            const std::uint32_t idx = a.two.decisions++;
            const std::uint32_t wastedBefore = a.two.wasted, sleepsBefore = a.two.sleeps;
            const nosp::x180::StepOut o = nosp::x180::TwoStepAny(a.two, a.twoCfg, c.cam.eye, sc.s.rig, sc.s.zone, idx, pr);
            a.count.comparisons += o.comparisons;
            a.count.wasted += a.two.wasted - wastedBefore;
            a.count.sleeps += a.two.sleeps - sleepsBefore;
            if (o.run) ++a.count.netRuns;
            if (o.spareHit) {
                ++a.count.spareHits;
                if (o.retiredHit) ++a.count.retiredHits;
            }
            d.cellMiss = o.run;
            d.prefetch = o.prefetchWork;
            if (a.twoCfg.split > 1) {
                // a prefetch spread over several frames (the first rule only): the copied pass, one part range a frame
                if (o.run) {
                    d.prog = a.progNet;
                    d.cell = c;
                }
                if (o.prefetchWork) {
                    const std::uint64_t parts = sc.partCount, split = static_cast<std::uint64_t>(a.twoCfg.split);
                    d.pfSlot = o.prefetchList;
                    d.pfProg = a.progRange;
                    d.pfRange = true;
                    d.pfFirst = static_cast<std::uint32_t>(parts * o.chunk / split);
                    d.pfLimit = static_cast<std::uint32_t>(parts * (o.chunk + 1) / split);
                    d.pfReset = o.chunk == 0;
                    Cam cam = c.cam;
                    cam.eye = nosp::x180::ToF(o.prefetchEye);
                    d.pfCam = sc.MakeCam(cam);
                    if (o.prefetchStarted) ++a.count.prefetchRuns;
                    ++a.count.prefetchChunks;
                }
            } else if (o.run || o.started > 0) {
                // the lean run: only each run's eye, view direction and list are kept; no camera matrices
                NetRuns& pl = a.plan[frame & kPlanMask];
                pl.n = 0;
                pl.layer1 = o.run ? 1u : 0u;
                if (o.run) AddRun(pl, nosp::x180::ToF(o.runEye), c.cam.target, o.drawList);
                for (std::uint32_t i = 0; i < o.started; ++i) AddRun(pl, nosp::x180::ToF(o.pfEye[i]), c.cam.target, o.pfList[i]);
                d.frameIdx = frame;
                a.count.prefetchRuns += o.started;
                a.count.prefetchChunks += o.started;
            }
            d.slot = o.drawList;
            a.curBase = d.slot * sc.partCount;
            a.curSlot = d.slot;
            break;
        }
        case Kind::V2Opt:
            // V2's own zone test and store; the run goes through the lean pass
            if (!a.haveLast || !InsideBall(c.cam.eye, a.lastEye, sc.s.rig, sc.s.zone)) {
                a.haveLast = true;
                a.lastEye = c.cam.eye;
                ++a.count.netRuns;
                NetRuns& pl = a.plan[frame & kPlanMask];
                pl.n = 0;
                pl.layer1 = 1;
                AddRun(pl, c.cam.eye, c.cam.target, 0);
                d.cellMiss = true;
                d.frameIdx = frame;
            }
            break;
        case Kind::V4:
            DecideV4(a, c, frame, a.miss, false, false, d);
            break;
        case Kind::V4Hit:
            DecideV4(a, c, frame, 0, true, false, d);
            break;
        }
        if (a.kind != Kind::Two) pr.Lap(nosp::x180::kLapZone);  // a single-layer arm's decision is its zone test
    }

    /// The lean network runs of a decided frame (two-layer arms with split 1, v2_opt), all in one pass.
    void SubmitLean(const Arm& a, const Decision& d) const {
        const NetRuns& pl = a.plan[d.frameIdx & kPlanMask];
        const Net& n = *NetOf(a);
        NoMark none;
        sc.RunLean(*a.progLean, sc.s.leanImpl == 1, pl, 0, pl.n, a.cmdBuf, a.counterBuf, n.wBuf, n.eBuf, a.zcut, none);
    }

    /// Submit for the breakdown mode: the same GL calls, with \p mk told where each stage starts and ends (GPU stages:
    /// 0 layer-1 set-up, 1 layer-1 pass, 2 layer-1 barrier, 3 layer-2 runs, 4 the draw, 5 anything else; host laps:
    /// 0 layer 1, 1 layer 2, 2 the draw, 3 the rest). Layer 1 and layer 2 of a lean frame are submitted as two passes
    /// here so each can be timed; the timed arms submit them as one.
    template <class M>
    void SubmitStaged(Arm& a, const CamState& c, const Decision& d, M& mk) {
        const auto draw = [&](std::uint32_t list) {
            mk.Begin(4);
            sc.DrawList(c, a.cmdBuf, list * sc.partCount, a.counterBuf, list);
            mk.End();
            mk.Host(2);
        };
        const auto copied = [&](const CamState& cam, std::uint32_t list, bool net) {
            mk.split = true;
            mk.Begin(0);
            if (net) BindNet(a, *d.prog);
            sc.RunCullM(*d.prog, cam, a.cmdBuf, list * sc.partCount, a.counterBuf, list, mk);
            mk.split = false;
            mk.End();
            mk.Host(0);
        };
        const bool leanTwo = a.kind == Kind::Two && a.twoCfg.split == 1;
        if (a.kind == Kind::Whole) {
            mk.Begin(4);
            sc.DrawWhole(c);
            mk.End();
            mk.Host(2);
        } else if (a.kind == Kind::V2) {
            if (d.prog != nullptr) copied(c, 0, true);
            draw(0);
        } else if (a.kind == Kind::V3 || a.kind == Kind::Onion) {
            if (d.cellMiss) copied(d.cell, d.slot, true);
            draw(d.slot);
        } else if (a.kind == Kind::Live) {
            copied(c, 0, false);
            draw(0);
            mk.Begin(5);
            sc.BuildPyramid();
            mk.End();
            mk.Host(3);
        } else if (leanTwo || a.kind == Kind::V2Opt) {
            if (d.cellMiss || d.prefetch) {
                const NetRuns& pl = a.plan[d.frameIdx & kPlanMask];
                const Net& n = *NetOf(a);
                if (pl.layer1 != 0) {
                    mk.split = true;
                    mk.Begin(0);
                    sc.RunLean(*a.progLean, sc.s.leanImpl == 1, pl, 0, 1, a.cmdBuf, a.counterBuf, n.wBuf, n.eBuf, a.zcut, mk);
                    mk.split = false;
                    mk.End();
                    mk.Host(0);
                }
                if (pl.n > pl.layer1) {
                    NoMark none;
                    mk.Begin(3);
                    sc.RunLean(*a.progLean, sc.s.leanImpl == 1, pl, pl.layer1, pl.n - pl.layer1, a.cmdBuf, a.counterBuf, n.wBuf,
                               n.eBuf, a.zcut, none);
                    mk.End();
                    mk.Host(1);
                }
            }
            draw(d.slot);
        } else {
            mk.Begin(5);
            Submit(a, c, d);
            mk.End();
            mk.Host(3);
        }
    }

    /// The GL side of one frame of an arm: bindings, uniforms, dispatches and draws. No decision; no read-back.
    void Submit(Arm& a, const CamState& c, const Decision& d) {
        switch (a.kind) {
        case Kind::Whole:
            sc.DrawWhole(c);
            break;
        case Kind::Live:
            sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            sc.BuildPyramid();
            break;
        case Kind::CullOnly:
            sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
            if (a.tests & 4) sc.BuildPyramid();
            break;
        case Kind::Pyr:
            sc.BuildPyramid();
            break;
        case Kind::DrawListOnly:
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            break;
        case Kind::Empty:
        case Kind::V1:
            BindNet(a, *d.prog);
            sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            break;
        case Kind::V2:
            if (d.prog != nullptr) {
                BindNet(a, *d.prog);
                sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
            }
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            break;
        case Kind::V3:
            if (d.cellMiss) {
                BindNet(a, *d.prog);
                sc.RunCull(*d.prog, d.cell, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
            }
            sc.DrawList(c, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
            break;
        case Kind::V4:
        case Kind::V4Hit:
            SubmitV4(a, c, d);
            break;
        case Kind::Onion:
            if (d.cellMiss) {
                BindNet(a, *d.prog);
                sc.RunCull(*d.prog, d.cell, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
            }
            sc.DrawList(c, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
            break;
        case Kind::Two:
            if (a.twoCfg.split > 1) {
                // the first rule with a prefetch spread over frames: the copied passes (layer 1's miss as the onion
                // arm, then one part range of the prefetch)
                if (d.cellMiss) {
                    BindNet(a, *d.prog);
                    sc.RunCull(*d.prog, d.cell, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
                }
                if (d.prefetch) {
                    BindNet(a, *d.pfProg);
                    sc.RunCullRange(*d.pfProg, d.pfCam, a.cmdBuf, d.pfSlot * sc.partCount, a.counterBuf, d.pfSlot, d.pfFirst,
                                    d.pfLimit, d.pfReset);
                }
            } else if (d.cellMiss || d.prefetch) {
                SubmitLean(a, d);  // layer 1's miss and layer 2's prefetches of this frame, one pass
            }
            sc.DrawList(c, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
            break;
        case Kind::V2Opt:
            if (d.cellMiss) SubmitLean(a, d);
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            break;
        }
    }

    /// One frame of an arm: its host decision, then its GL submit. Used by the audit, the start-up and the self-check.
    void Frame(Arm& a, const CamState& c, std::uint32_t frame) {
        Decision d;
        Decide(a, c, frame, d);
        Submit(a, c, d);
    }

    /// The parts the arm's last frame drew (untimed read-back of its list).
    void DrawnParts(const Arm& a, std::vector<std::uint8_t>& drawn, std::vector<std::uint32_t>& scratch) const {
        std::fill(drawn.begin(), drawn.end(), std::uint8_t{ 0 });
        std::uint32_t n = 0;
        gl.BindBuffer(kStorageBuffer, a.counterBuf);
        gl.GetBufferSubData(kStorageBuffer, static_cast<GLintptr>(4) * a.curSlot, 4, &n);
        n = std::min(n, sc.partCount);
        if (n == 0) return;
        scratch.resize(std::size_t{ 5 } * n);
        gl.BindBuffer(kStorageBuffer, a.cmdBuf);
        gl.GetBufferSubData(kStorageBuffer, static_cast<GLintptr>(20) * a.curBase, static_cast<GLsizeiptr>(20) * n, scratch.data());
        for (std::uint32_t k = 0; k < n; ++k) {
            const std::uint32_t part = scratch[5 * k + 4];
            if (part < sc.partCount) drawn[part] = 1;
        }
    }
};

/// The camera path of one view: \p frames cameras, the pose turned about its own up axis through the target, out
/// to \p ampDeg and back.
std::vector<CamState> MakePath(const Scene& sc, const Cam& pose, int frames, float ampDeg) {
    V3 r, u, f;
    Axes(pose, r, u, f);
    std::vector<CamState> out;
    for (int k = 0; k < frames; ++k) {
        Cam cam = pose;
        cam.eye = RotateAbout(pose.eye, pose.target, u, PathOffsetDeg(k, frames, ampDeg));
        out.push_back(sc.MakeCam(cam));
    }
    return out;
}

// ---- camera path files (idea 163's reader, copied from nosp_x163_gpu_visibility.cpp) ---------------------

/// --path-file: the eye of every frame of every view, keyed by the view's row in poses.csv. Each listed view has
/// frames 0..F-1 in order; the target and up of the view come from poses.csv, as in the 149 path.
using PathFile = std::map<std::uint32_t, std::vector<V3>>;

PathFile ReadPathFile(const std::string& path, int frames) {
    std::ifstream in(path);
    if (!in) Fail("cannot open path file " + path);
    PathFile out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'p') continue;
        const auto c = Split(line, ',');
        if (c.size() != 5) Fail("bad path line: " + line);
        const auto pose = static_cast<std::uint32_t>(std::strtoul(c[0].c_str(), nullptr, 10));
        const long k = std::strtol(c[1].c_str(), nullptr, 10);
        auto& eyes = out[pose];
        if (k != static_cast<long>(eyes.size())) Fail("path file: the frames of pose " + c[0] + " are not in order");
        eyes.push_back(V3{ std::strtof(c[2].c_str(), nullptr), std::strtof(c[3].c_str(), nullptr), std::strtof(c[4].c_str(), nullptr) });
    }
    if (out.empty()) Fail("no paths in " + path);
    for (const auto& view : out) {
        if (static_cast<int>(view.second.size()) != frames) {
            Fail("path file: pose " + std::to_string(view.first) + " has " + std::to_string(view.second.size()) +
                 " frames, --frames is " + std::to_string(frames));
        }
    }
    return out;
}

/// The camera path of one view: the file's eyes when a path file is given, else the 149 triangle path.
std::vector<CamState> PathFor(const Scene& sc, const std::vector<Cam>& poses, std::uint32_t row, int frames, float amp,
                              const PathFile* file) {
    if (file == nullptr) return MakePath(sc, poses[row], frames, amp);
    const auto it = file->find(row);
    if (it == file->end()) Fail("path file has no path for pose " + std::to_string(row));
    std::vector<CamState> out;
    for (const V3& eye : it->second) {
        Cam cam = poses[row];
        cam.eye = eye;
        out.push_back(sc.MakeCam(cam));
    }
    return out;
}

// ---- arguments ------------------------------------------------------------------------------------------

struct Args {
    std::map<std::string, std::string> kv;
    std::vector<std::string> armSpecs;
    bool allowBattery = false;
    [[nodiscard]] bool Has(const std::string& k) const { return kv.count(k) != 0; }
    [[nodiscard]] std::string Str(const std::string& k) const {
        const auto it = kv.find(k);
        if (it == kv.end()) Fail("--" + k + " is required");
        return it->second;
    }
    [[nodiscard]] double Num(const std::string& k, double fallback) const {
        const auto it = kv.find(k);
        if (it == kv.end()) return fallback;
        char* end = nullptr;
        const double v = std::strtod(it->second.c_str(), &end);
        if (end == it->second.c_str() || *end != '\0') Fail("--" + k + " needs a number");
        return v;
    }
    [[nodiscard]] double Need(const std::string& k) const {
        if (!Has(k)) Fail("--" + k + " is required");
        return Num(k, 0);
    }
};

Args ParseArgs(int argc, char** argv) {
    static const std::set<std::string> known = {
        "mode", "mesh", "max-group", "poses", "rows", "rig", "unit", "out", "weights", "frames", "path-amp", "warmup",
        "repeats", "order-seed", "zone-deg", "shells-per-octave", "slots", "verify-every", "verify-mod", "fallback-limit",
        "hide-threshold", "audit-stride", "warm-cycles", "width", "height", "hiz-base", "hiz-levels", "anchors",
        "outer-zone-deg", "outer-refresh", "search", "store", "protocol",
        // idea 180
        "path-file", "lead", "split", "share", "margin", "accel", "keep-retired", "pf-ahead", "sleep-window", "sleep-min",
        "sleep-frames", "miss-ahead", "wide-steps", "zone-max-deg", "chain", "chain-frames", "same-frame", "retire-miss",
        "lean-impl" };
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg.rfind("--", 0) != 0 || i + 1 >= argc) Fail("bad argument " + arg);
        const std::string key = arg.substr(2), value = argv[++i];
        if (key == "arm") { a.armSpecs.push_back(value); continue; }
        if (known.count(key) == 0) Fail("unknown argument " + arg);
        a.kv[key] = value;
    }
    return a;
}

Arm ParseArm(const std::string& spec) {
    const std::size_t eq = spec.find('=');
    if (eq == std::string::npos || eq == 0) Fail("--arm needs NAME=KIND[:WEIGHTS]: " + spec);
    Arm a;
    a.name = spec.substr(0, eq);
    const std::size_t colon = spec.find(':', eq);
    a.kindText = spec.substr(eq + 1, colon == std::string::npos ? std::string::npos : colon - eq - 1);
    if (colon != std::string::npos) a.weightsPath = spec.substr(colon + 1);
    const std::string& k = a.kindText;
    bool needsNet = false;
    if (k == "whole") a.kind = Kind::Whole;
    else if (k == "live") a.kind = Kind::Live;
    else if (k == "pyr") a.kind = Kind::Pyr;
    else if (k == "drawlist") a.kind = Kind::DrawListOnly;
    else if (k == "empty") a.kind = Kind::Empty;
    else if (k == "v1") { a.kind = Kind::V1; needsNet = true; }
    else if (k == "v2") { a.kind = Kind::V2; needsNet = true; }
    else if (k == "v3") { a.kind = Kind::V3; needsNet = true; }
    else if (k == "v4") { a.kind = Kind::V4; a.miss = -1; needsNet = true; }
    else if (k == "v4_model") { a.kind = Kind::V4; a.miss = 1; needsNet = true; }
    else if (k == "v4_exact") { a.kind = Kind::V4; a.miss = 0; }
    else if (k == "v4_hit") a.kind = Kind::V4Hit;
    else if (k == "onion") { a.kind = Kind::Onion; needsNet = true; }
    else if (k == "two") { a.kind = Kind::Two; a.twoCfg.mode = nosp::x180::Mode::Arc2; needsNet = true; }
    else if (k == "two_v1") { a.kind = Kind::Two; a.twoCfg.mode = nosp::x180::Mode::Arc; needsNet = true; }
    else if (k == "v2_opt") { a.kind = Kind::V2Opt; needsNet = true; }
    else if (k == "pf158") { a.kind = Kind::Two; a.twoCfg.mode = nosp::x180::Mode::Pf158; needsNet = true; }
    else if (k == "two_off") { a.kind = Kind::Two; a.twoCfg.mode = nosp::x180::Mode::Off; needsNet = true; }
    else if (k.rfind("cull_", 0) == 0 && k.size() > 5) {
        a.kind = Kind::CullOnly;
        a.tests = 0;
        for (std::size_t i = 5; i < k.size(); ++i) {
            if (k[i] == 'f') a.tests |= 1;
            else if (k[i] == 'b') a.tests |= 2;
            else if (k[i] == 'o') a.tests |= 4;
            else Fail("unknown test letter in " + k);
        }
    } else Fail("unknown arm kind " + k);
    if (needsNet && a.weightsPath.empty()) Fail("arm " + a.name + " needs NAME=" + k + ":WEIGHTS");
    return a;
}

V3 ParseV3(const std::string& s) {
    const auto p = Split(s, ',');
    if (p.size() != 3) Fail("expected X,Y,Z: " + s);
    return { std::strtof(p[0].c_str(), nullptr), std::strtof(p[1].c_str(), nullptr), std::strtof(p[2].c_str(), nullptr) };
}

Settings ReadSettings(const Args& a) {
    Settings s;
    s.width = static_cast<int>(a.Num("width", 1024));
    s.height = static_cast<int>(a.Num("height", 1024));
    s.hizBase = static_cast<int>(a.Num("hiz-base", 512));
    s.hizLevels = static_cast<int>(a.Num("hiz-levels", 4));
    s.zone.zoneDeg = static_cast<float>(a.Num("zone-deg", 2.0));
    s.zone.shellsPerOctave = static_cast<float>(a.Num("shells-per-octave", 2.0));
    s.slots = static_cast<std::uint32_t>(a.Num("slots", 64));
    s.verifyEvery = static_cast<std::uint32_t>(a.Num("verify-every", 16));
    s.verifyMod = static_cast<std::uint32_t>(a.Num("verify-mod", 8));
    s.fallbackLimit = static_cast<std::uint32_t>(a.Num("fallback-limit", 64));
    s.hideThreshold = static_cast<float>(a.Num("hide-threshold", -1.0));
    if (s.width < 16 || s.height < 16 || s.width > 8192 || s.height > 8192) Fail("bad --width or --height");
    if (s.hizBase < 128 || (s.hizBase & (s.hizBase - 1)) != 0 || s.width != s.height ||
        (s.hizBase != s.width && s.hizBase * 2 != s.width)) {
        Fail("--hiz-base must be a power of two >= 128, the side of a square target or half of it");
    }
    if (s.hizLevels != 4 && s.hizLevels != 8) Fail("--hiz-levels must be 4 or 8 (one or two compute passes)");
    if (!(s.zone.zoneDeg > 0.0f) || !(s.zone.shellsPerOctave > 0.0f)) Fail("bad zone settings");
    OnionCfg& o = s.onion;
    o.K = static_cast<std::uint32_t>(a.Num("anchors", 1));
    if (o.K < 1 || o.K > 256) Fail("--anchors must be 1 to 256");
    o.outerZoneDeg = static_cast<float>(a.Num("outer-zone-deg", 0.0));
    if (o.outerZoneDeg != 0.0f && (o.outerZoneDeg <= s.zone.zoneDeg || o.outerZoneDeg > 8.0f)) Fail("--outer-zone-deg must be above --zone-deg and at most 8");
    o.outerRefresh = static_cast<std::uint32_t>(a.Num("outer-refresh", 16));
    if (o.outerZoneDeg > 0.0f && o.outerRefresh < 1) Fail("--outer-refresh must be at least 1");
    const std::string search = a.Has("search") ? a.Str("search") : std::string("linear");
    if (search != "linear" && search != "bucket") Fail("--search is linear or bucket");
    o.bucket = search == "bucket";
    if (o.bucket && s.zone.shellsPerOctave < 0.5f) Fail("--search bucket needs --shells-per-octave >= 0.5");
    const std::string store = a.Has("store") ? a.Str("store") : std::string("ring");
    if (store != "ring" && store != "lru") Fail("--store is ring or lru");
    o.lru = store == "lru";
    const std::string protocol = a.Has("protocol") ? a.Str("protocol") : std::string("view");
    if (protocol != "view" && protocol != "tour") Fail("--protocol is view or tour");
    o.tour = protocol == "tour";
    // idea 180: layer 2 (python: TwoLayerConfig)
    nosp::x180::TwoCfg& t = s.two;
    t.K = std::min(o.K, 255u);
    t.lru = o.lru;
    t.lead = static_cast<int>(a.Num("lead", 2));
    t.split = static_cast<int>(a.Num("split", 1));
    t.share = a.Num("share", 0.25);
    t.margin = a.Num("margin", 0.10);
    t.useAccel = a.Num("accel", 1) != 0.0;
    t.keepRetired = a.Num("keep-retired", 1) != 0.0;
    t.ahead158 = static_cast<int>(a.Num("pf-ahead", 3));
    t.window = static_cast<std::uint32_t>(a.Num("sleep-window", 64));
    t.minOutcomes = static_cast<std::uint32_t>(a.Num("sleep-min", 8));
    t.sleepFrames = static_cast<std::uint32_t>(a.Num("sleep-frames", 64));
    if (t.lead < 1 || t.lead > 64 || t.split < 1 || t.split > 16) Fail("--lead must be 1 to 64 and --split 1 to 16");
    if (t.split > t.lead) Fail("--split above --lead: a prefetch could never be ready in time");
    if (!(t.share >= 0.0 && t.share <= 1.0) || !(t.margin >= 0.0 && t.margin < 1.0)) Fail("--share must be in [0, 1] and --margin in [0, 1)");
    if (t.window < 1 || t.window > 4096 || t.minOutcomes < 1 || t.minOutcomes > t.window) Fail("bad --sleep-window or --sleep-min");
    if (t.ahead158 < 1) Fail("--pf-ahead must be at least 1");
    // idea 180, the improved rule (python: TwoLayerConfig's arc2 fields)
    t.missAhead = a.Num("miss-ahead", 0) != 0.0;
    t.wideSteps = static_cast<int>(a.Num("wide-steps", 0));
    t.zoneMaxDeg = a.Num("zone-max-deg", 4.0);
    t.chain = static_cast<std::uint32_t>(a.Num("chain", 1));
    t.chainFrames = static_cast<int>(a.Num("chain-frames", 8));
    t.sameFrame = a.Num("same-frame", 0) != 0.0;
    t.retireMiss = a.Num("retire-miss", 0) != 0.0;
    if (t.chain < 1 || t.chain > nosp::x180::kMaxChain || t.chainFrames < 0 || t.chainFrames > 64) Fail("--chain must be 1 to 4 and --chain-frames 0 to 64");
    if (t.wideSteps < 0 || t.wideSteps > 8) Fail("--wide-steps must be 0 to 8");
    if (t.zoneMaxDeg > 8.0 || (t.wideSteps > 0 && t.zoneMaxDeg < double(s.zone.zoneDeg))) Fail("--zone-max-deg must be at least --zone-deg and at most 8");
    const std::string lean = a.Has("lean-impl") ? a.Str("lean-impl") : std::string("compute");
    if (lean != "compute" && lean != "vertex") Fail("--lean-impl is compute or vertex");
    s.leanImpl = lean == "vertex" ? 1 : 0;
    return s;
}

// ---- window ---------------------------------------------------------------------------------------------

struct Window {
    std::string renderer, version;
    Window(int w, int h) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(w, h, "nosp_x180_two_layer_onion");
        if (!IsWindowReady()) Fail("cannot open the hidden window");
        std::string err;
        if (!LoadGl(err)) Fail(err);
        if (!LoadGlExtra(err)) Fail(err);  // idea 180: the lean network run's entry points
        renderer = reinterpret_cast<const char*>(gl.GetString(kRenderer));
        GLint major = 0, minor = 0;
        gl.GetIntegerv(kMajor, &major);
        gl.GetIntegerv(kMinor, &minor);
        version = std::to_string(major) + "." + std::to_string(minor);
        blocked = major < 4 || (major == 4 && minor < 3) || gl.MultiDrawElementsIndirectCount == nullptr;
    }
    ~Window() {
        if (IsWindowReady()) CloseWindow();
    }
    bool blocked = false;
};

Scene LoadScene(const Args& a, const Settings& settings) {
    const std::string path = a.Str("mesh");
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + path);
    const std::vector<Triangle>& tris = loaded.mesh.triangles;
    const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
    const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, static_cast<std::uint32_t>(a.Need("max-group")));
    Scene sc;
    sc.Create(BuildMesh(tris, groups.groupOf, groups.desc.size()), settings);
    return sc;
}

// ---- labels and infer -----------------------------------------------------------------------------------

int RunLabels(const Args& a, Scene& sc, bool infer) {
    const std::vector<Cam> poses = ReadPoses(a.Str("poses"));
    const std::vector<std::uint32_t> rows = ReadRows(a.Str("rows"), poses.size());
    const std::string out = a.Str("out");
    const std::uint32_t P = sc.partCount;
    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * P, nullptr);
    const GLuint counterBuf = MakeBuffer(kStorageBuffer, 4, nullptr);
    const auto t0 = std::chrono::steady_clock::now();
    if (infer) {
        Net net = ParseNet(ReadBytes(a.Str("weights")), a.Str("weights"));
        if (net.parts != P) Fail("the weights are for " + std::to_string(net.parts) + " parts, the mesh has " + std::to_string(P));
        UploadNet(net);
        const CullProg& p = sc.Cull("#define OUT_LOGIT\n" + NetDefines(&net));
        std::vector<float> logits(static_cast<std::size_t>(rows.size()) * P);
        for (std::size_t r = 0; r < rows.size(); ++r) {
            const CamState c = sc.MakeCam(poses[rows[r]]);
            gl.BindBufferBase(kStorageBuffer, 3, net.wBuf);
            gl.BindBufferBase(kStorageBuffer, 4, net.eBuf);
            gl.BindBufferBase(kStorageBuffer, 8, sc.logitBuf);
            sc.RunCull(p, c, cmdBuf, 0, counterBuf, 0);
            gl.BindBuffer(kStorageBuffer, sc.logitBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(P) * 4, logits.data() + r * P);
        }
        WriteBytes(out + "_logits.bin", logits.data(), logits.size() * 4);
    } else {
        const CullProg& p = sc.Cull("#define OUT_FLAGS\n");
        std::vector<std::uint32_t> counts(static_cast<std::size_t>(rows.size()) * P), word(P);
        std::vector<std::uint8_t> flags(static_cast<std::size_t>(rows.size()) * P);
        for (std::size_t r = 0; r < rows.size(); ++r) {
            const CamState c = sc.MakeCam(poses[rows[r]]);
            sc.ExactCounts(c, counts.data() + r * P);
            sc.DrawWhole(c);  // the depth the pyramid test reads: the whole mesh at this pose
            sc.BuildPyramid();
            gl.BindBufferBase(kStorageBuffer, 7, sc.flagsBuf);
            sc.RunCull(p, c, cmdBuf, 0, counterBuf, 0);
            gl.BindBuffer(kStorageBuffer, sc.flagsBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(P) * 4, word.data());
            for (std::uint32_t i = 0; i < P; ++i) flags[r * P + i] = static_cast<std::uint8_t>(word[i]);
        }
        WriteBytes(out + "_counts.bin", counts.data(), counts.size() * 4);
        WriteBytes(out + "_flags.bin", flags.data(), flags.size());
        WriteBytes(out + "_parts.bin", sc.mesh.parts.data(), sc.mesh.parts.size() * sizeof(PartGpu));
    }
    gl.Finish();
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("{\"mode\": \"%s\", \"device\": \"gpu\", \"rows\": %zu, \"parts\": %u, \"triangles\": %u, \"seconds\": %.3f}\n",
                infer ? "infer" : "labels", rows.size(), P, sc.triCount, seconds);
    return 0;
}

// ---- time -----------------------------------------------------------------------------------------------

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 == 1 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

struct Audit {
    std::uint64_t holes[2] = { 0, 0 }, holePx[2] = { 0, 0 }, kept = 0, visible = 0, visiblePx = 0, falseKeeps = 0, frames = 0;
    std::uint32_t stats[4] = { 0, 0, 0, 0 };
};

/// Host time of one timed pass, nanoseconds summed over the pass: the decisions (the mean of the repeats) and the submits.
struct PassHost {
    double decideNs = 0.0, submitNs = 0.0;
};

/// Repeats of a pass's decisions that are timed. Each repeat starts from the same saved host state, so the clock's
/// tick averages out over them.
constexpr int kDecideReps = 16;

/// The clock's tick (ns): the smallest step between two distinct readings of steady_clock.
double ClockTickNs() {
    double tick = 1.0e18;
    auto prev = std::chrono::steady_clock::now();
    for (int got = 0; got < 200;) {
        const auto t = std::chrono::steady_clock::now();
        if (t == prev) continue;
        tick = std::min(tick, std::chrono::duration<double, std::nano>(t - prev).count());
        prev = t;
        ++got;
    }
    return tick;
}

/// Times one pass of an arm: \p cycles repeats of the path inside one GPU timer query (the cold pass uses 1, the warm
/// pass K). The host decisions of the pass are made first and timed on their own (kDecideReps repeats, each from the
/// same saved host state); then the real decisions are made, untimed, and only the GL submits run inside the query.
/// The GPU time is read by the caller from \p query; the returned host times are summed over the pass.
PassHost TimedPass(Runner& run, Arm& arm, const std::vector<CamState>& path, std::uint32_t frameBase, GLuint query,
                   int cycles, std::vector<Decision>& dec) {
    const std::size_t n = path.size();
    const std::size_t total = n * static_cast<std::size_t>(cycles);
    dec.resize(total);
    const auto decideAll = [&]() {
        for (std::size_t i = 0; i < total; ++i) run.Decide(arm, path[i % n], frameBase + static_cast<std::uint32_t>(i), dec[i]);
    };
    const Runner::Saved saved = run.Save(arm);
    PassHost host;
    double decideSum = 0.0;
    for (int rep = 0; rep < kDecideReps; ++rep) {
        Runner::Restore(arm, saved);
        const auto t0 = std::chrono::steady_clock::now();
        decideAll();
        decideSum += std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
    }
    host.decideNs = decideSum / kDecideReps;
    Runner::Restore(arm, saved);
    decideAll();  // untimed: the real decisions, which leave the host state the pass ends with
    const auto t0 = std::chrono::steady_clock::now();
    gl.BeginQuery(kTimeElapsed, query);
    for (std::size_t i = 0; i < total; ++i) run.Submit(arm, path[i % n], dec[i]);
    gl.EndQuery(kTimeElapsed);
    host.submitNs = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
    return host;
}

/// The arm order of one timing round. The control pair ("live" and "live_b", when both run) stays adjacent, its own
/// order drawn at random each round, so the two A/A timings see the same GPU state. The other arms are shuffled around it.
std::vector<std::size_t> RoundOrder(const std::vector<Arm>& arms, std::mt19937& rng) {
    const std::size_t none = arms.size();
    std::size_t liveA = none, liveB = none;
    for (std::size_t i = 0; i < arms.size(); ++i) {
        if (arms[i].name == "live") liveA = i;
        if (arms[i].name == "live_b") liveB = i;
    }
    std::vector<std::size_t> order;
    for (std::size_t i = 0; i < arms.size(); ++i)
        if (i != liveA && i != liveB) order.push_back(i);
    std::shuffle(order.begin(), order.end(), rng);
    if (liveA == none || liveB == none) {
        if (liveA != none) order.push_back(liveA);
        if (liveB != none) order.push_back(liveB);
        std::shuffle(order.begin(), order.end(), rng);
        return order;
    }
    const std::size_t at = std::uniform_int_distribution<std::size_t>(0, order.size())(rng);
    const bool flip = std::uniform_int_distribution<int>(0, 1)(rng) == 1;
    order.insert(order.begin() + static_cast<std::ptrdiff_t>(at), { flip ? liveB : liveA, flip ? liveA : liveB });
    return order;
}

/// V4's cost gate: the miss frame with the network against the miss frame with the pyramid, timed once at start-up.
void CalibrateV4(Runner& run, Arm& arm, const std::vector<CamState>& path, GLuint query) {
    for (int m = 1; m >= 0; --m) {
        double best = 0;
        for (int rep = 0; rep < 4; ++rep) {
            run.Init(arm, path[0]);
            gl.Finish();
            gl.BeginQuery(kTimeElapsed, query);
            for (std::size_t k = 0; k < path.size(); ++k) run.FrameV4(arm, path[k], static_cast<std::uint32_t>(k), m, true, true);
            gl.EndQuery(kTimeElapsed);
            std::uint64_t ns = 0;
            gl.GetQueryObjectui64v(query, kQueryResult, &ns);
            const double per = static_cast<double>(ns) / static_cast<double>(path.size());
            if (rep > 0 && (best == 0 || per < best)) best = per;
        }
        (m == 1 ? arm.calibModelNs : arm.calibExactNs) = best;
    }
    arm.miss = arm.calibModelNs <= arm.calibExactNs ? 1 : 0;
}

/// Idea 180: does this frame's decision run the network for layer 1 (a miss)?
bool NetFrame(const Arm& arm, const Decision& d) {
    switch (arm.kind) {
    case Kind::V1: return true;
    case Kind::V2: return d.prog != nullptr;
    case Kind::V3:
    case Kind::Onion:
    case Kind::V2Opt:
    case Kind::Two: return d.cellMiss;
    default: return false;
    }
}

/// The nearest-rank percentile of sorted values.
double Rank(const std::vector<double>& sorted, double q) {
    if (sorted.empty()) return 0.0;
    const std::size_t n = sorted.size();
    const std::size_t at = static_cast<std::size_t>(std::ceil(q * static_cast<double>(n)));
    return sorted[std::min(n - 1, at == 0 ? 0 : at - 1)];
}

/// --mode frames (idea 180): one GPU timer query per frame, a profile pass apart from the gated timing. Per view and
/// arm: the cache is reset, the cold and the warm pass are decided (untimed), then every frame's submit is timed by
/// its own query. A frame's time is the median over the timed rounds; the row gives the mean, p50, p95, p99 and max
/// over the 2 x frames frames, and the mean of the frames with a layer-1 network run, with prefetch work, and plain.
/// The per-frame queries add overhead to every frame, so these numbers are for the spikes only, never for the gate.
int RunFrames(const Args& a, Scene& sc, Runner& run, std::vector<Arm>& arms, const std::vector<Cam>& poses,
              const std::vector<std::uint32_t>& rows, int frames, float amp, const PathFile* file, const std::string& head) {
    const std::string out = a.Str("out");
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::size_t F = static_cast<std::size_t>(frames), N = 2 * F;
    std::vector<GLuint> q(N);
    gl.GenQueries(static_cast<GLsizei>(N), q.data());
    std::ostringstream csv;
    csv << head << "view,arm,frames,rounds,mean_ns,p50_ns,p95_ns,p99_ns,max_ns,run_frames,run_mean_ns,prefetch_frames,"
                   "prefetch_mean_ns,plain_frames,plain_mean_ns\n";
    std::vector<Decision> dec(N);
    std::vector<std::vector<double>> ns(N);
    std::vector<double> med(N);
    for (std::size_t v = 0; v < rows.size(); ++v) {
        const std::vector<CamState> path = PathFor(sc, poses, rows[v], frames, amp, file);
        for (Arm& arm : arms) {
            for (auto& x : ns) x.clear();
            for (int round = 0; round < warmup + repeats; ++round) {
                run.Init(arm, path[0]);
                for (std::size_t k = 0; k < N; ++k) run.Decide(arm, path[k % F], static_cast<std::uint32_t>(k), dec[k]);
                gl.Finish();
                for (std::size_t k = 0; k < N; ++k) {
                    gl.BeginQuery(kTimeElapsed, q[k]);
                    run.Submit(arm, path[k % F], dec[k]);
                    gl.EndQuery(kTimeElapsed);
                }
                for (std::size_t k = 0; k < N; ++k) {
                    std::uint64_t t = 0;
                    gl.GetQueryObjectui64v(q[k], kQueryResult, &t);
                    if (round >= warmup) ns[k].push_back(static_cast<double>(t));
                }
            }
            double sum = 0, runSum = 0, pfSum = 0, plainSum = 0;
            std::size_t runN = 0, pfN = 0, plainN = 0;
            for (std::size_t k = 0; k < N; ++k) {
                med[k] = Median(ns[k]);
                sum += med[k];
                if (NetFrame(arm, dec[k])) { runSum += med[k]; ++runN; }
                else if (dec[k].prefetch) { pfSum += med[k]; ++pfN; }
                else { plainSum += med[k]; ++plainN; }
            }
            std::vector<double> sorted = med;
            std::sort(sorted.begin(), sorted.end());
            const auto mean = [](double total, std::size_t n) { return n == 0 ? 0.0 : total / static_cast<double>(n); };
            csv << rows[v] << ',' << arm.name << ',' << N << ',' << repeats << ',' << mean(sum, N) << ',' << Rank(sorted, 0.50) << ','
                << Rank(sorted, 0.95) << ',' << Rank(sorted, 0.99) << ',' << sorted.back() << ',' << runN << ',' << mean(runSum, runN)
                << ',' << pfN << ',' << mean(pfSum, pfN) << ',' << plainN << ',' << mean(plainSum, plainN) << '\n';
        }
        std::fprintf(stderr, "%s frames: view %zu/%zu done\n", kTag, v + 1, rows.size());
    }
    const std::string text = csv.str();
    WriteBytes(out + "_frames.csv", text.data(), text.size());
    return 0;
}

/// --mode shots (idea 180): untimed. For every listed view and every drawing arm, the cold pass is walked once and
/// the frame the arm drew is saved as a PNG (the depth of the main target, near bright): at the first hit frame
/// ("hit": no network work, the same list as the frame before), at the first frame that draws another list or runs
/// the network ("change"), and, for an arm with neither, at the middle frame ("mid"). Each row also counts the parts
/// drawn against the exact visible parts of that frame (holes are reported only).
int RunShots(const Args& a, Scene& sc, Runner& run, std::vector<Arm>& arms, const std::vector<Cam>& poses,
             const std::vector<std::uint32_t>& rows, int frames, float amp, const PathFile* file) {
    const std::string out = a.Str("out");
    const std::uint32_t P = sc.partCount;
    std::ostringstream csv;
    csv << "view,arm,what,frame,file,covered_px,kept_parts,visible_parts,holes,hole_px\n";
    std::vector<std::uint8_t> drawn(P);
    std::vector<std::uint32_t> scratch, exact(P);
    int written = 0;
    for (const std::uint32_t row : rows) {
        const std::vector<CamState> path = PathFor(sc, poses, row, frames, amp, file);
        for (Arm& arm : arms) {
            if (!arm.Draws()) continue;
            run.Init(arm, path[0]);
            bool haveHit = false, haveChange = false;
            std::uint32_t prevSlot = 0;
            for (int k = 0; k < frames; ++k) {
                const CamState& c = path[static_cast<std::size_t>(k)];
                Decision d;
                run.Decide(arm, c, static_cast<std::uint32_t>(k), d);
                run.Submit(arm, c, d);
                const bool net = NetFrame(arm, d);
                const bool changed = k > 0 && arm.kind != Kind::V1 && (net || arm.curSlot != prevSlot);
                prevSlot = arm.curSlot;
                const char* what = nullptr;
                if (changed && !haveChange) { what = "change"; haveChange = true; }
                else if (k > 0 && !net && !d.prefetch && !changed && !haveHit) { what = "hit"; haveHit = true; }
                if (what == nullptr && k == frames / 2 && !haveChange) what = "mid";
                if (what == nullptr) continue;
                gl.Finish();
                gl.BindFramebuffer(kFramebuffer, sc.fbo);
                const std::string name = out + "_v" + std::to_string(row) + "_" + arm.name + "_" + what + "_f" + std::to_string(k) + ".png";
                std::uint64_t covered = 0;
                std::string err;
                if (!nosp::x180::SaveDepthPng(name, sc.s.width, sc.s.height, covered, err)) Fail(err);
                ++written;
                std::uint64_t kept = P, visible = 0, holes = 0, holePx = 0;
                sc.ExactCounts(c, exact.data());
                if (arm.Audited()) {
                    run.DrawnParts(arm, drawn, scratch);
                    kept = 0;
                    for (std::uint32_t p = 0; p < P; ++p) kept += drawn[p];
                }
                for (std::uint32_t p = 0; p < P; ++p) {
                    if (exact[p] == 0) continue;
                    ++visible;
                    if (arm.Audited() && drawn[p] == 0) { ++holes; holePx += exact[p]; }
                }
                csv << row << ',' << arm.name << ',' << what << ',' << k << ',' << name << ',' << covered << ',' << kept << ','
                    << visible << ',' << holes << ',' << holePx << '\n';
            }
        }
    }
    const std::string text = csv.str();
    WriteBytes(out + "_shots.csv", text.data(), text.size());
    std::fprintf(stderr, "%s shots: %d images\n", kTag, written);
    return 0;
}

// ---- idea 180: the cost breakdown (--mode stages) and the cost of one network run (--mode cost) -----------------

inline constexpr int kGpuStages = 6, kHostLaps = 4;

/// The breakdown mode's mark type: switches the GPU timer query at each stage and reads the time-stamp counter after
/// each host part. Only one timer query is ever active; none is read back before the pass is over.
struct StageMarks {
    GLuint* q = nullptr;           // the kGpuStages queries of this frame
    std::uint8_t* used = nullptr;  // which of them ran
    std::uint64_t host[kHostLaps] = { 0, 0, 0, 0 }, last = 0;
    int cur = -1;
    bool split = false;            // inside a layer-1 run: At() splits it into set-up, pass and barrier
    void Begin(int st) {
        End();
        gl.BeginQuery(kTimeElapsed, q[st]);
        used[st] = 1;
        cur = st;
    }
    void End() {
        if (cur >= 0) {
            gl.EndQuery(kTimeElapsed);
            cur = -1;
        }
    }
    void At(int point) {
        if (!split) return;
        if (point == 0) Begin(1);
        else if (point == 1) Begin(2);
        else End();
    }
    void Host(int i) {
        const std::uint64_t t = __rdtsc();
        host[i] += t - last;
        last = t;
    }
};

/// The host probe of the breakdown mode (x180_two_layer.hpp's probe): time-stamp counter ticks per part.
struct TscProbe {
    std::uint64_t acc[nosp::x180::kLapCount] = { 0, 0, 0 }, last = 0;
    void Lap(int i) {
        const std::uint64_t t = __rdtsc();
        acc[i] += t - last;
        last = t;
    }
};

/// Nanoseconds per time-stamp counter tick, measured against steady_clock over 50 ms.
double NsPerTick() {
    const auto t0 = std::chrono::steady_clock::now();
    const std::uint64_t c0 = __rdtsc();
    for (;;) {
        const double ns = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
        if (ns >= 5.0e7) return ns / static_cast<double>(__rdtsc() - c0);
    }
}

/// --mode stages: where a frame's time goes, per arm. Per view and arm the cache is reset and the cold and the warm
/// pass are walked; every frame's host decision is timed in parts by the time-stamp counter, and every frame's submit
/// runs with one GPU timer query per stage (layer-1 set-up, layer-1 pass, layer-1 barrier, layer-2 runs, the draw,
/// the rest). A frame's value is the median over the timed rounds. Per stage the row gives the mean over all frames,
/// p50, p95, p99, the number of frames that had the stage, and the mean over those frames. This pass adds queries to
/// every frame, so it is a diagnosis only: the gated time is the time mode's, which carries none of this.
int RunStages(const Args& a, Scene& sc, Runner& run, std::vector<Arm>& arms, const std::vector<Cam>& poses,
              const std::vector<std::uint32_t>& rows, int frames, float amp, const PathFile* file, const std::string& head) {
    static const char* const names[] = { "h_zone", "h_promote", "h_predict", "h_rest", "s_l1", "s_l2", "s_draw", "s_other",
                                         "g_l1_setup", "g_l1_pass", "g_l1_barrier", "g_l2", "g_draw", "g_other",
                                         "h_decide", "s_submit", "g_frame" };
    constexpr std::size_t S = 17;
    const std::string out = a.Str("out");
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::size_t F = static_cast<std::size_t>(frames), N = 2 * F;
    const double tick = NsPerTick();
    std::vector<GLuint> q(N * kGpuStages);
    gl.GenQueries(static_cast<GLsizei>(q.size()), q.data());
    std::vector<std::uint8_t> used(N * kGpuStages);
    std::ostringstream csv;
    csv << head << "# ns_per_tsc_tick=" << tick << "\n"
        << "view,arm,frames,rounds,misses,prefetches,spare_hits,retired_hits,wasted";
    for (std::size_t st = 0; st < S; ++st)
        for (const char* stat : { "mean", "p50", "p95", "p99", "n", "when" }) csv << ',' << names[st] << '_' << stat;
    csv << '\n';
    std::vector<Decision> dec(N);
    std::vector<std::vector<double>> vals(S * N);
    std::vector<std::uint8_t> happened(S * N);
    std::vector<double> frameVal(N), sorted;
    for (std::size_t v = 0; v < rows.size(); ++v) {
        const std::vector<CamState> path = PathFor(sc, poses, rows[v], frames, amp, file);
        for (Arm& arm : arms) {
            for (auto& x : vals) x.clear();
            std::fill(happened.begin(), happened.end(), std::uint8_t{ 0 });
            PassCount counts;
            for (int round = 0; round < warmup + repeats; ++round) {
                const bool keep = round >= warmup;
                run.Init(arm, path[0]);
                for (std::size_t k = 0; k < N; ++k) {
                    TscProbe pr;
                    const std::uint64_t t0 = __rdtsc();
                    pr.last = t0;
                    run.DecideT(arm, path[k % F], static_cast<std::uint32_t>(k), dec[k], pr);
                    const std::uint64_t all = __rdtsc() - t0;
                    if (!keep) continue;
                    const std::uint64_t parts = pr.acc[0] + pr.acc[1] + pr.acc[2];
                    for (std::size_t i = 0; i < 3; ++i) vals[i * N + k].push_back(tick * static_cast<double>(pr.acc[i]));
                    vals[3 * N + k].push_back(tick * static_cast<double>(all > parts ? all - parts : 0));
                    vals[14 * N + k].push_back(tick * static_cast<double>(all));
                }
                counts = arm.count;
                std::fill(used.begin(), used.end(), std::uint8_t{ 0 });
                std::vector<std::uint64_t> hostTicks(N * kHostLaps);
                gl.Finish();
                for (std::size_t k = 0; k < N; ++k) {
                    StageMarks mk;
                    mk.q = q.data() + k * kGpuStages;
                    mk.used = used.data() + k * kGpuStages;
                    mk.last = __rdtsc();
                    run.SubmitStaged(arm, path[k % F], dec[k], mk);
                    mk.End();
                    for (int i = 0; i < kHostLaps; ++i) hostTicks[k * kHostLaps + static_cast<std::size_t>(i)] = mk.host[i];
                }
                for (std::size_t k = 0; k < N; ++k) {
                    double gpuSum = 0, hostSum = 0;
                    for (int st = 0; st < kGpuStages; ++st) {
                        double ns = 0;
                        if (used[k * kGpuStages + static_cast<std::size_t>(st)] != 0) {
                            std::uint64_t t = 0;
                            gl.GetQueryObjectui64v(q[k * kGpuStages + static_cast<std::size_t>(st)], kQueryResult, &t);
                            ns = static_cast<double>(t);
                            happened[(8 + static_cast<std::size_t>(st)) * N + k] = 1;
                        }
                        gpuSum += ns;
                        if (keep) vals[(8 + static_cast<std::size_t>(st)) * N + k].push_back(ns);
                    }
                    for (int i = 0; i < kHostLaps; ++i) {
                        const std::uint64_t t = hostTicks[k * kHostLaps + static_cast<std::size_t>(i)];
                        if (t != 0) happened[(4 + static_cast<std::size_t>(i)) * N + k] = 1;
                        hostSum += tick * static_cast<double>(t);
                        if (keep) vals[(4 + static_cast<std::size_t>(i)) * N + k].push_back(tick * static_cast<double>(t));
                    }
                    if (keep) {
                        vals[15 * N + k].push_back(hostSum);
                        vals[16 * N + k].push_back(gpuSum);
                    }
                }
            }
            csv << rows[v] << ',' << arm.name << ',' << N << ',' << repeats << ',' << counts.netRuns << ',' << counts.prefetchRuns << ','
                << counts.spareHits << ',' << counts.retiredHits << ',' << counts.wasted;
            for (std::size_t st = 0; st < S; ++st) {
                const bool always = st < 4 || st >= 14;
                double sum = 0, whenSum = 0;
                std::size_t n = 0;
                for (std::size_t k = 0; k < N; ++k) {
                    frameVal[k] = Median(vals[st * N + k]);
                    sum += frameVal[k];
                    if (always || happened[st * N + k] != 0) {
                        whenSum += frameVal[k];
                        ++n;
                    }
                }
                sorted = frameVal;
                std::sort(sorted.begin(), sorted.end());
                csv << ',' << sum / static_cast<double>(N) << ',' << Rank(sorted, 0.50) << ',' << Rank(sorted, 0.95) << ','
                    << Rank(sorted, 0.99) << ',' << n << ',' << (n == 0 ? 0.0 : whenSum / static_cast<double>(n));
            }
            csv << '\n';
        }
        std::fprintf(stderr, "%s stages: view %zu/%zu done\n", kTag, v + 1, rows.size());
    }
    const std::string text = csv.str();
    WriteBytes(out + "_stages.csv", text.data(), text.size());
    return 0;
}

/// --mode cost: what one network run costs against one frame's draw. Per view the path is walked in pooled passes (one
/// GPU timer query per pass, as the time mode; no query inside a frame): the whole-mesh draw alone; the list draw
/// alone (a hit frame); then 1, 2 and 4 network runs before the list draw, for each way to run the network:
///   copied       the winners' pass (BindNet + RunCull), one pass per run
///   lean         the lean compute pass, one pass per run
///   lean_one     the lean compute pass, every run of the frame in one pass
///   vertex       the vertex-stage pass, one pass per run
///   vertex_one   the vertex-stage pass, every run of the frame in one pass
/// The runs write spare lists; the frame draws list 0 (the network's list for the view's first camera) every time,
/// so the draw is the same in every row. Median over the timed rounds, per frame.
int RunCost(const Args& a, Scene& sc, std::vector<Net>& nets, const std::vector<Cam>& poses, const std::vector<std::uint32_t>& rows,
            int frames, float amp, const PathFile* file, const std::string& head) {
    if (nets.empty()) Fail("--mode cost needs one arm with a network (for example --arm net=v1:WEIGHTS)");
    const Net& net = nets[0];
    const std::string out = a.Str("out");
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::string defs = NetDefines(&net);
    const CullProg& classic = sc.Cull("#define NET_ALL\n" + defs);
    const CullProg& leanC = sc.Cull("#define NET_ALL\n#define NET_MULTI\n" + defs);
    const CullProg& leanV = sc.Cull("#define NET_ALL\n#define NET_MULTI\n#define VERT_STAGE\n" + defs);
    const float zcut = Zcut(net.hideThreshold);
    const std::uint32_t P = sc.partCount;
    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * P * kMaxRuns, nullptr);
    const GLuint counterBuf = MakeBuffer(kStorageBuffer, std::size_t{ 4 } * kMaxRuns, nullptr);
    struct Combo {
        const char* impl;
        std::uint32_t k;
    };
    std::vector<Combo> combos = { { "whole", 0 }, { "draw", 0 } };
    for (const char* impl : { "copied", "lean", "lean_one", "vertex", "vertex_one" })
        for (const std::uint32_t k : { 1u, 2u, 4u }) combos.push_back({ impl, k });
    // experiments on one lean compute run (their lists are never drawn): without the barrier, without the counter
    // reset, without both, and with nothing but the draw's own state change (no_pass: the set-up calls alone)
    for (const char* impl : { "x_nobarrier", "x_noclear", "x_neither" }) combos.push_back({ impl, 1 });
    // ... and with the runs written into OTHER buffer objects than the ones the frame draws from (a prefetch is not
    // drawn in the frame that runs it): compute and vertex stage, one pass for all the runs
    for (const char* impl : { "x_sep", "x_vsep", "x_vbare" })
        for (const std::uint32_t k : { 1u, 2u, 4u }) combos.push_back({ impl, k });
    const GLuint cmdBufB = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * P * kMaxRuns, nullptr);
    const GLuint counterBufB = MakeBuffer(kStorageBuffer, std::size_t{ 4 } * kMaxRuns, nullptr);
    const std::size_t C = combos.size();
    std::vector<GLuint> q(C);
    gl.GenQueries(static_cast<GLsizei>(C), q.data());
    const auto bindNet = [&](const CullProg& p) {
        gl.BindBufferBase(kStorageBuffer, 3, net.wBuf);
        gl.BindBufferBase(kStorageBuffer, 4, net.eBuf);
        gl.UseProgram(p.id);
        gl.Uniform1f(p.zcut, zcut);
    };
    const auto frame = [&](const Combo& co, const CamState& c) {
        const std::string impl = co.impl;
        if (impl == "whole") {
            sc.DrawWhole(c);
            return;
        }
        if (impl == "copied") {
            for (std::uint32_t r = 0; r < co.k; ++r) {
                bindNet(classic);
                sc.RunCull(classic, c, cmdBuf, (1 + r) * P, counterBuf, 1 + r);
            }
        } else if (co.k > 0) {
            NetRuns pl;
            pl.n = co.k;
            pl.layer1 = 0;
            for (std::uint32_t r = 0; r < co.k; ++r) {
                pl.eyes[r][0] = c.cam.eye.x; pl.eyes[r][1] = c.cam.eye.y; pl.eyes[r][2] = c.cam.eye.z;
                pl.fwds[r][0] = c.fwd.x; pl.fwds[r][1] = c.fwd.y; pl.fwds[r][2] = c.fwd.z;
                pl.bases[r] = (1 + r) * P;
                pl.slots[r] = 1 + r;
            }
            if (impl == "x_vbare") {
                // the vertex-stage pass with no discard toggle, on the mesh's own vertex array (bound by the last draw)
                NoMark none;
                sc.RunLean(leanV, true, pl, 0, co.k, cmdBuf, counterBuf, net.wBuf, net.eBuf, zcut, none, 4u);
                sc.DrawList(c, cmdBuf, 0, counterBuf, 0);
                return;
            }
            if (impl == "x_sep" || impl == "x_vsep") {
                NoMark none;
                const bool vs = impl == "x_vsep";
                sc.RunLean(vs ? leanV : leanC, vs, pl, 0, co.k, cmdBufB, counterBufB, net.wBuf, net.eBuf, zcut, none);
                sc.DrawList(c, cmdBuf, 0, counterBuf, 0);
                return;
            }
            if (impl.rfind("x_", 0) == 0) {
                NoMark none;
                const unsigned skip = impl == "x_nobarrier" ? 1u : (impl == "x_noclear" ? 2u : 3u);
                sc.RunLean(leanC, false, pl, 0, 1, cmdBuf, counterBuf, net.wBuf, net.eBuf, zcut, none, skip);
                sc.DrawList(c, cmdBuf, 0, counterBuf, 0);
                return;
            }
            const bool vertex = impl.rfind("vertex", 0) == 0;
            const bool one = impl.size() > 4 && impl.compare(impl.size() - 4, 4, "_one") == 0;
            const CullProg& p = vertex ? leanV : leanC;
            NoMark none;
            if (one) {
                sc.RunLean(p, vertex, pl, 0, co.k, cmdBuf, counterBuf, net.wBuf, net.eBuf, zcut, none);
            } else {
                for (std::uint32_t r = 0; r < co.k; ++r) sc.RunLean(p, vertex, pl, r, 1, cmdBuf, counterBuf, net.wBuf, net.eBuf, zcut, none);
            }
        }
        sc.DrawList(c, cmdBuf, 0, counterBuf, 0);
    };
    std::ostringstream csv;
    csv << head << "view,impl,runs,gpu_ns,submit_ns\n";
    for (std::size_t v = 0; v < rows.size(); ++v) {
        const std::vector<CamState> path = PathFor(sc, poses, rows[v], frames, amp, file);
        bindNet(classic);
        sc.RunCull(classic, path[0], cmdBuf, 0, counterBuf, 0);
        for (const Combo& co : combos) frame(co, path[0]);  // every program's first pass, outside the timing
        std::vector<std::vector<double>> gpu(C), sub(C);
        std::vector<double> subNow(C);
        for (int round = 0; round < warmup + repeats; ++round) {
            for (std::size_t j = 0; j < C; ++j) {
                const std::size_t ci = (j + static_cast<std::size_t>(round)) % C;  // the order turns round by round
                gl.Finish();
                const auto t0 = std::chrono::steady_clock::now();
                gl.BeginQuery(kTimeElapsed, q[ci]);
                for (const CamState& c : path) frame(combos[ci], c);
                gl.EndQuery(kTimeElapsed);
                subNow[ci] = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - t0).count();
            }
            for (std::size_t ci = 0; ci < C; ++ci) {
                std::uint64_t t = 0;
                gl.GetQueryObjectui64v(q[ci], kQueryResult, &t);
                if (round < warmup) continue;
                gpu[ci].push_back(static_cast<double>(t) / static_cast<double>(frames));
                sub[ci].push_back(subNow[ci] / static_cast<double>(frames));
            }
        }
        for (std::size_t ci = 0; ci < C; ++ci)
            csv << rows[v] << ',' << combos[ci].impl << ',' << combos[ci].k << ',' << Median(gpu[ci]) << ',' << Median(sub[ci]) << '\n';
        std::fprintf(stderr, "%s cost: view %zu/%zu done\n", kTag, v + 1, rows.size());
    }
    const std::string text = csv.str();
    WriteBytes(out + "_cost.csv", text.data(), text.size());
    return 0;
}

int RunTime(const Args& a, Scene& sc, const Window& win, bool precheck) {
    const std::vector<Cam> poses = ReadPoses(a.Str("poses"));
    const std::vector<std::uint32_t> rows = ReadRows(a.Str("rows"), poses.size());
    const std::string out = a.Str("out");
    const std::string mode = a.Str("mode");
    const bool shots = mode == "shots";
    const int frames = static_cast<int>(a.Need("frames"));
    const bool fromFile = a.Has("path-file");
    const float amp = fromFile ? 0.0f : static_cast<float>(a.Need("path-amp"));
    const int warmup = shots ? 0 : static_cast<int>(a.Need("warmup")), repeats = shots ? 1 : static_cast<int>(a.Need("repeats"));
    const int warmCycles = static_cast<int>(a.Num("warm-cycles", 1));
    const std::uint32_t orderSeed = shots ? 0u : static_cast<std::uint32_t>(a.Need("order-seed"));
    const int stride = static_cast<int>(a.Num("audit-stride", 4));
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");
    if (warmCycles < 1) Fail("bad --warm-cycles (at least 1)");
    PathFile pathFile;
    if (fromFile) pathFile = ReadPathFile(a.Str("path-file"), frames);
    const PathFile* filePtr = fromFile ? &pathFile : nullptr;

    std::vector<std::string> specs = a.armSpecs;
    if (precheck && specs.empty()) {
        specs = { "whole=whole", "live=live", "live_b=live", "cull_f=cull_f", "cull_b=cull_b", "cull_o=cull_o",
                  "cull_fbo=cull_fbo", "pyr=pyr", "drawlist=drawlist", "empty=empty", "v4_hit=v4_hit" };
    }
    if (specs.empty()) Fail("no --arm given");
    std::vector<Arm> arms;
    std::vector<Net> nets;
    std::map<std::string, int> netIndex;
    std::set<std::string> names;
    for (const std::string& spec : specs) {
        Arm arm = ParseArm(spec);
        if (!names.insert(arm.name).second) Fail("two arms are named " + arm.name);
        if (!arm.weightsPath.empty()) {
            if (netIndex.count(arm.weightsPath) == 0) {
                Net n = ParseNet(ReadBytes(arm.weightsPath), arm.weightsPath);
                if (n.parts != sc.partCount) Fail(arm.weightsPath + ": made for another part count");
                UploadNet(n);
                netIndex[arm.weightsPath] = static_cast<int>(nets.size());
                nets.push_back(std::move(n));
            }
            arm.net = netIndex[arm.weightsPath];
        }
        arms.push_back(std::move(arm));
    }
    Runner run(sc, nets, arms);
    const std::size_t A = arms.size();
    if (static_cast<std::size_t>(frames) * static_cast<std::size_t>(1 + warmCycles) > kPlanMask + 1) {
        Fail("--frames x (1 + --warm-cycles) must be at most 1024 (an arm keeps the runs of its last 1024 frames)");
    }
    std::vector<GLuint> queries(2 * A + 1);
    gl.GenQueries(static_cast<GLsizei>(queries.size()), queries.data());

    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }

    // Start-up: compile every program outside the timed passes, and settle V4's cost gate.
    const std::vector<CamState> first = PathFor(sc, poses, rows[0], frames, amp, filePtr);
    for (Arm& arm : arms) {
        if (arm.kind == Kind::V4 && arm.miss < 0) CalibrateV4(run, arm, first, queries[2 * A]);
        run.Init(arm, first[0]);
        for (int k = 0; k < std::min(frames, 4); ++k) run.Frame(arm, first[static_cast<std::size_t>(k)], static_cast<std::uint32_t>(k));
        if (arm.kind == Kind::Onion) arm.on.Reset(sc.s.onion.K);
        if (arm.kind == Kind::Two) {
            // warm the part-range pass too (its program is compiled in the Runner; this is its first dispatch)
            if (arm.twoCfg.split > 1) {
                const std::uint32_t spare = sc.s.onion.K;
                run.BindNet(arm, *arm.progRange);
                sc.RunCullRange(*arm.progRange, first[0], arm.cmdBuf, spare * sc.partCount, arm.counterBuf, spare, 0, sc.partCount, true);
            }
            arm.two.Reset(arm.twoCfg);
        }
    }
    gl.Finish();
    if (shots) return RunShots(a, sc, run, arms, poses, rows, frames, amp, filePtr);

    std::ostringstream head;
    head << "# tool=nosp_x180_two_layer_onion\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
         << "\n# power=" << (power == 1 ? "ac" : "battery") << "\n# net_precision=fp32\n# net_device=gpu_compute_shader"
         << "\n# parts=" << sc.partCount << "\n# triangles=" << sc.triCount << "\n# width=" << sc.s.width << "\n# height="
         << sc.s.height << "\n# frames=" << frames << "\n# path_amp_deg=" << amp << "\n# warmup=" << warmup
         << "\n# repeats=" << repeats << "\n# warm_cycles=" << warmCycles << "\n# order_seed=" << orderSeed << "\n# zone_deg=" << sc.s.zone.zoneDeg
         << "\n# shells_per_octave=" << sc.s.zone.shellsPerOctave << "\n# slots=" << sc.s.slots << "\n# verify_every="
         << sc.s.verifyEvery << "\n# verify_mod=" << sc.s.verifyMod << "\n# fallback_limit=" << sc.s.fallbackLimit
         << "\n# hiz_base=" << sc.s.hizBase << "\n# hiz_levels=" << sc.s.hizLevels << "\n# audit_stride=" << stride
         << "\n# host_decide_reps=" << kDecideReps << "\n# clock_tick_ns=" << ClockTickNs()
         << "\n# views=" << rows.size() << "\n";
    // idea 180: the cache and layer-2 settings of this run
    head << "# anchors=" << sc.s.onion.K << "\n# store=" << (sc.s.onion.lru ? "lru" : "ring") << "\n# path_file="
         << (fromFile ? a.Str("path-file") : std::string("none")) << "\n# two_lead=" << sc.s.two.lead << "\n# two_split="
         << sc.s.two.split << "\n# two_share=" << sc.s.two.share << "\n# two_margin=" << sc.s.two.margin << "\n# two_accel="
         << (sc.s.two.useAccel ? 1 : 0) << "\n# two_keep_retired=" << (sc.s.two.keepRetired ? 1 : 0) << "\n# two_pf_ahead="
         << sc.s.two.ahead158 << "\n# two_sleep_window=" << sc.s.two.window << "\n# two_sleep_min=" << sc.s.two.minOutcomes
         << "\n# two_sleep_frames=" << sc.s.two.sleepFrames << "\n# two_miss_ahead=" << (sc.s.two.missAhead ? 1 : 0)
         << "\n# two_wide_steps=" << sc.s.two.wideSteps << "\n# two_zone_max_deg=" << sc.s.two.zoneMaxDeg << "\n# two_chain="
         << sc.s.two.chain << "\n# two_chain_frames=" << sc.s.two.chainFrames << "\n# two_same_frame="
         << (sc.s.two.sameFrame ? 1 : 0) << "\n# two_retire_miss=" << (sc.s.two.retireMiss ? 1 : 0) << "\n# lean_impl="
         << (sc.s.leanImpl == 1 ? "vertex" : "compute") << "\n";
    for (const Arm& arm : arms) {
        head << "# arm " << arm.name << " kind=" << arm.kindText;
        if (arm.kind == Kind::V4) {
            head << " miss_path=" << (arm.miss == 1 ? "model" : "exact") << " calib_model_ns=" << arm.calibModelNs
                 << " calib_exact_ns=" << arm.calibExactNs;
        }
        head << "\n";
    }
    if (mode == "frames") return RunFrames(a, sc, run, arms, poses, rows, frames, amp, filePtr, head.str());
    if (mode == "stages") return RunStages(a, sc, run, arms, poses, rows, frames, amp, filePtr, head.str());
    if (mode == "cost") return RunCost(a, sc, nets, poses, rows, frames, amp, filePtr, head.str());
    std::ostringstream csv, samples, onionCsv, eyesCsv, twoCsv;
    twoCsv << "view,arm,frames,cold_runs,warm_runs,cold_prefetch,warm_prefetch,cold_prefetch_chunks,warm_prefetch_chunks,"
              "cold_spare_hits,warm_spare_hits,cold_retired_hits,warm_retired_hits,cold_wasted,warm_wasted,cold_sleeps,"
              "warm_sleeps,cold_comparisons,warm_comparisons\n";
    eyesCsv << std::setprecision(9) << "# rig " << sc.s.rig.x << ' ' << sc.s.rig.y << ' ' << sc.s.rig.z << " unit " << sc.s.unit << "\n"
            << "view,frame,x,y,z\n";
    onionCsv << "view,arm,frames,cold_runs,warm_runs,cold_outer_hits,warm_outer_hits,cold_comparisons,warm_comparisons\n";
    csv << head.str()
        << "view,arm,cold_ns,warm_ns,cold_min_ns,warm_min_ns,host_submit_ns,host_decide_ns,net_runs_cold,net_runs_warm,"
           "pyr_builds_cold,pyr_builds_warm,audited_frames,kept_parts,visible_parts,visible_px,holes_cold,holes_warm,"
           "hole_px_cold,hole_px_warm,false_keeps,verify_model_false_culls,verify_checked,verify_stale_exact\n";
    samples << "view,arm,round,cold_ns,warm_ns,position,host_decide_ns,host_submit_ns\n";

    const std::uint32_t P = sc.partCount;
    std::vector<std::uint8_t> drawn(P);
    std::vector<std::uint32_t> scratch, exact;
    std::vector<Decision> dec;
    for (std::size_t v = 0; v < rows.size(); ++v) {
        const std::vector<CamState> path = PathFor(sc, poses, rows[v], frames, amp, filePtr);
        for (int k = 0; k < frames; ++k)
            eyesCsv << rows[v] << ',' << k << ',' << path[static_cast<std::size_t>(k)].cam.eye.x << ',' << path[static_cast<std::size_t>(k)].cam.eye.y << ','
                    << path[static_cast<std::size_t>(k)].cam.eye.z << '\n';
        std::vector<std::vector<double>> cold(A), warm(A), hostSubmit(A), hostDecide(A);
        std::vector<PassCount> countCold(A), countWarm(A);
        std::mt19937 rng(orderSeed + 7919u * static_cast<std::uint32_t>(v));
        std::vector<std::size_t> position(A);
        for (int round = 0; round < warmup + repeats; ++round) {
            const std::vector<std::size_t> order = RoundOrder(arms, rng);
            for (std::size_t p = 0; p < A; ++p) position[order[p]] = p;
            std::vector<PassHost> hostCold(A), hostWarm(A);
            for (const std::size_t i : order) {
                Arm& arm = arms[i];
                run.Init(arm, path[0]);
                gl.Finish();
                hostCold[i] = TimedPass(run, arm, path, 0, queries[2 * i], 1, dec);
                countCold[i] = arm.count;
                arm.count = {};
                hostWarm[i] = TimedPass(run, arm, path, static_cast<std::uint32_t>(frames), queries[2 * i + 1], warmCycles, dec);
                countWarm[i] = arm.count;
            }
            for (std::size_t i = 0; i < A; ++i) {
                std::uint64_t c = 0, w = 0;
                gl.GetQueryObjectui64v(queries[2 * i], kQueryResult, &c);
                gl.GetQueryObjectui64v(queries[2 * i + 1], kQueryResult, &w);
                if (round < warmup) continue;
                const double n = static_cast<double>(frames);
                const double nw = n * static_cast<double>(warmCycles);
                cold[i].push_back(static_cast<double>(c) / n);
                warm[i].push_back(static_cast<double>(w) / nw);
                // Host time per frame; a path's host cost is the cold and warm average, as its GPU time is.
                const double decideFrame = 0.5 * (hostCold[i].decideNs / n + hostWarm[i].decideNs / nw);
                const double submitFrame = 0.5 * (hostCold[i].submitNs / n + hostWarm[i].submitNs / nw);
                hostDecide[i].push_back(decideFrame);
                hostSubmit[i].push_back(submitFrame);
                samples << rows[v] << ',' << arms[i].name << ',' << (round - warmup) << ',' << cold[i].back() << ','
                        << warm[i].back() << ',' << position[i] << ',' << decideFrame << ',' << submitFrame << '\n';
            }
        }

        // The hole audit, untimed: every arm's drawn parts against the exact visible parts of the same frame.
        std::vector<Audit> audit(A);
        if (stride > 0) {
            std::vector<int> picked;
            for (int k = 0; k < frames; k += stride) picked.push_back(k);
            exact.resize(picked.size() * P);
            for (std::size_t j = 0; j < picked.size(); ++j) sc.ExactCounts(path[static_cast<std::size_t>(picked[j])], exact.data() + j * P);
            for (std::size_t i = 0; i < A; ++i) {
                Arm& arm = arms[i];
                if (!arm.Audited()) continue;
                Audit& au = audit[i];
                // The audit runs after the timing and must not leave its frames in the cache (the tour keeps it).
                const Runner::Saved keep = run.Save(arm);
                run.Init(arm, path[0]);
                for (int pass = 0; pass < 2; ++pass) {
                    for (int k = 0; k < frames; ++k) {
                        run.Frame(arm, path[static_cast<std::size_t>(k)], static_cast<std::uint32_t>(pass * frames + k));
                        if (k % stride != 0) continue;
                        run.DrawnParts(arm, drawn, scratch);
                        const std::uint32_t* px = exact.data() + static_cast<std::size_t>(k / stride) * P;
                        ++au.frames;
                        for (std::uint32_t p = 0; p < P; ++p) {
                            au.kept += drawn[p];
                            if (px[p] != 0) {
                                ++au.visible;
                                au.visiblePx += px[p];
                                if (drawn[p] == 0) { ++au.holes[pass]; au.holePx[pass] += px[p]; }
                            } else if (drawn[p] != 0) {
                                ++au.falseKeeps;
                            }
                        }
                    }
                }
                Runner::Restore(arm, keep);
                if (arm.statsBuf != 0) {
                    gl.BindBuffer(kStorageBuffer, arm.statsBuf);
                    gl.GetBufferSubData(kStorageBuffer, 0, 16, au.stats);
                }
            }
        }

        for (std::size_t i = 0; i < A; ++i) {
            const Audit& au = audit[i];
            if (arms[i].kind == Kind::Onion) {
                const double wc = static_cast<double>(warmCycles);
                onionCsv << rows[v] << ',' << arms[i].name << ',' << frames << ',' << countCold[i].netRuns << ','
                         << static_cast<double>(countWarm[i].netRuns) / wc << ',' << countCold[i].outerHits << ','
                         << static_cast<double>(countWarm[i].outerHits) / wc << ',' << countCold[i].comparisons << ','
                         << static_cast<double>(countWarm[i].comparisons) / wc << '\n';
            }
            if (arms[i].kind == Kind::Two) {
                const double wc = static_cast<double>(warmCycles);
                const PassCount& cc = countCold[i];
                const PassCount& cw = countWarm[i];
                twoCsv << rows[v] << ',' << arms[i].name << ',' << frames << ',' << cc.netRuns << ',' << cw.netRuns / wc << ','
                       << cc.prefetchRuns << ',' << cw.prefetchRuns / wc << ',' << cc.prefetchChunks << ',' << cw.prefetchChunks / wc
                       << ',' << cc.spareHits << ',' << cw.spareHits / wc << ',' << cc.retiredHits << ',' << cw.retiredHits / wc
                       << ',' << cc.wasted << ',' << cw.wasted / wc << ',' << cc.sleeps << ',' << cw.sleeps / wc << ','
                       << cc.comparisons << ',' << cw.comparisons / wc << '\n';
            }
            // net_runs: every network run of the arm; for a two-layer arm that is layer 1's runs plus the prefetches
            const std::uint32_t runsCold = countCold[i].netRuns + countCold[i].prefetchRuns;
            const std::uint32_t runsWarm = countWarm[i].netRuns + countWarm[i].prefetchRuns;
            csv << rows[v] << ',' << arms[i].name << ',' << Median(cold[i]) << ',' << Median(warm[i]) << ','
                << *std::min_element(cold[i].begin(), cold[i].end()) << ',' << *std::min_element(warm[i].begin(), warm[i].end())
                << ',' << Median(hostSubmit[i]) << ',' << Median(hostDecide[i]) << ',' << runsCold << ','
                << static_cast<double>(runsWarm) / warmCycles << ',' << countCold[i].pyrBuilds << ','
                << static_cast<double>(countWarm[i].pyrBuilds) / warmCycles << ',' << au.frames
                << ',' << au.kept << ',' << au.visible << ',' << au.visiblePx << ',' << au.holes[0] << ',' << au.holes[1] << ','
                << au.holePx[0] << ',' << au.holePx[1] << ',' << au.falseKeeps << ',' << au.stats[0] << ',' << au.stats[1] << ','
                << au.stats[2] << '\n';
        }
        std::fprintf(stderr, "%s view %zu/%zu done\n", kTag, v + 1, rows.size());
    }
    const std::string text = csv.str(), sampleText = samples.str();
    WriteBytes(out + "_time.csv", text.data(), text.size());
    const std::string onionText = onionCsv.str(), eyesText = eyesCsv.str();
    WriteBytes(out + "_onion.csv", onionText.data(), onionText.size());
    WriteBytes(out + "_eyes.csv", eyesText.data(), eyesText.size());
    const std::string twoText = twoCsv.str();
    WriteBytes(out + "_two.csv", twoText.data(), twoText.size());
    WriteBytes(out + "_samples.csv", sampleText.data(), sampleText.size());
    return 0;
}

// ---- self-check -----------------------------------------------------------------------------------------

void AddQuad(std::vector<Triangle>& tris, std::vector<std::uint32_t>& groupOf, std::uint32_t group, V3 c, V3 ax, V3 ay) {
    const auto v = [&](float sx, float sy) {
        const V3 p = c + ax * sx + ay * sy;
        return Vector3{ p.x, p.y, p.z };
    };
    tris.push_back(Triangle{ v(-1, -1), v(1, -1), v(1, 1) });
    tris.push_back(Triangle{ v(-1, -1), v(1, 1), v(-1, 1) });
    groupOf.insert(groupOf.end(), { group, group });
}

int RunSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
        }
    };

    // Cam math and cache keys (no GPU).
    Cam cam;
    cam.eye = { 0, 0, 5 }; cam.target = { 0, 0, 0 }; cam.up = { 0, 1, 0 }; cam.fovy = 45; cam.nearZ = 1; cam.farZ = 20;
    const auto planes = FrustumPlanes(Mul(ProjMatrix(cam), ViewMatrix(cam)));
    expect(FrustumPass(planes, { 0, 0, 0 }, 0.1f), "a point in front of the camera is inside the frustum");
    expect(!FrustumPass(planes, { 0, 0, 8 }, 0.1f), "a point behind the camera is outside");
    expect(!FrustumPass(planes, { 9, 0, 0 }, 0.5f), "a point far to the side is outside");
    expect(FrustumPass(planes, { 2.2f, 0, 0 }, 0.5f), "a sphere that crosses the side plane is kept");
    PartGpu facing{ { 0, 0, 0, 0.1f }, { 0, 0, 1, std::cos(0.2f) }, 0, 3, std::sin(0.2f), 0 };
    expect(!BackfaceCulled(facing, { 0, 0, 5 }, 0.0f), "a part facing the camera is not culled");
    expect(BackfaceCulled(facing, { 0, 0, -5 }, 0.0f), "a part facing away is culled");
    expect(!BackfaceCulled(facing, { 5, 0, -0.5f }, 0.0f), "a part seen almost edge-on is kept");
    PartGpu never = facing;
    never.cone[3] = -2.0f;
    expect(!BackfaceCulled(never, { 0, 0, -5 }, 0.0f), "a part with no usable cone is never culled");
    // The snapping margin (regression: a thin triangle 1.5 degrees past edge-on, 35 units away, flipped on the GPU
    // and hid a part with one pixel; the cone alone called it back-facing).
    const float margin = BackfaceMargin(1000.0f);
    PartGpu thin{ { 0, 0, 35.5f, 0.48f }, { 0.99966f, 0, 0.0262f, std::cos(0.002f) }, 0, 3, std::sin(0.002f), 4676.0f };
    expect(!BackfaceCulled(thin, { 0, 0, 0 }, margin), "a thin triangle seen edge-on is kept (snapping margin)");
    PartGpu fat{ { 0, 0, 35.5f, 0.48f }, { 0, 0, 1, std::cos(0.002f) }, 0, 3, std::sin(0.002f), 100.0f };
    expect(BackfaceCulled(fat, { 0, 0, 0 }, margin), "a part of normal triangles facing away is still culled");
    // A zero-area triangle has no normal and no screen facing: its part is never culled.
    std::vector<Triangle> degTris{ Triangle{ { 0, 0, 5 }, { 1, 0, 5 }, { 2, 0, 5 } } };
    const MeshCpu degMesh = BuildMesh(degTris, { 0 }, 1);
    expect(!BackfaceCulled(degMesh.parts[0], { 0, 0, -50 }, margin), "a part with a zero-area triangle is never culled");
    ZoneParams zp;
    const V3 rig{ 1, 0.5f, 0.5f };
    const V3 e1 = rig + V3{ 3, 1, 2 };
    const std::uint64_t k1 = ZoneKey(e1, rig, 1.0f, zp);
    expect(ZoneKey(ZoneCentreEye(k1, rig, 1.0f, zp), rig, 1.0f, zp) == k1, "the centre of a cell has the cell's key");
    expect(ZoneKey(RotateAbout(e1, rig, { 0, 1, 0 }, 0.01f), rig, 1.0f, zp) == k1 ||
               ZoneKey(RotateAbout(e1, rig, { 0, 1, 0 }, -0.01f), rig, 1.0f, zp) == k1, "a tiny move stays in the cell");
    expect(ZoneKey(RotateAbout(e1, rig, { 0, 1, 0 }, 5.0f), rig, 1.0f, zp) != k1, "a 5 degree move leaves a 2 degree cell");
    expect(ZoneKey(rig + (e1 - rig) * 2.0f, rig, 1.0f, zp) != k1, "twice the distance is another shell");
    expect(ZoneTag(k1) != 0 && ZoneTag(k1) < 8192, "a tag is 13 bits and never 0");
    expect(InsideBall(RotateAbout(e1, rig, { 0, 1, 0 }, 0.9f), e1, rig, zp), "0.9 degrees is inside a 2 degree ball");
    expect(!InsideBall(RotateAbout(e1, rig, { 0, 1, 0 }, 1.6f), e1, rig, zp), "1.6 degrees is outside a 2 degree ball");
    expect(PathOffsetDeg(0, 64, 4) == 0.0f && std::fabs(PathOffsetDeg(32, 64, 4) - 4.0f) < 1e-5f, "the path goes out and back");
    expect(std::fabs(Zcut(0.98f) + 3.8918f) < 1e-3f, "the hide threshold 0.98 is logit -3.89");

    // A small scene: a wall of 16 quads facing +z, 4 quads hidden behind it, one quad facing away, one off to the side.
    std::vector<Triangle> tris;
    std::vector<std::uint32_t> groupOf;
    std::uint32_t g = 0;
    for (int y = 0; y < 4; ++y)
        for (int x = 0; x < 4; ++x) AddQuad(tris, groupOf, g++, { -1.5f + x, -1.5f + y, 0 }, { 0.5f, 0, 0 }, { 0, 0.5f, 0 });
    const std::uint32_t hiddenFirst = g;
    for (int k = 0; k < 4; ++k) AddQuad(tris, groupOf, g++, { -0.6f + 0.4f * k, 0, -1.0f }, { 0.1f, 0, 0 }, { 0, 0.1f, 0 });
    const std::uint32_t awayPart = g;
    AddQuad(tris, groupOf, g++, { 0, 0, 1.0f }, { 0, 0.2f, 0 }, { 0.2f, 0, 0 });  // normal -z: faces away from +z cameras
    const std::uint32_t sidePart = g;
    AddQuad(tris, groupOf, g++, { 40, 0, 0 }, { 0.5f, 0, 0 }, { 0, 0.5f, 0 });

    Window win(256, 256);
    if (win.blocked) {
        std::fprintf(stderr, "%s BLOCKED: GL %s without the indirect count draw\n", kTag, win.version.c_str());
        return kExitBlocked;
    }
    Settings s;
    s.width = s.height = 256;
    s.hizBase = 128;
    s.hizLevels = 8;
    s.rig = { 0, 0, 0 };
    s.unit = 2.0f;
    s.verifyEvery = 4;
    s.verifyMod = 1;
    Scene sc;
    sc.Create(BuildMesh(tris, groupOf, g), s);
    const std::uint32_t P = sc.partCount;
    expect(P == 22 && sc.triCount == 44, "the test scene has 22 parts and 44 triangles");

    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * P, nullptr);
    const GLuint counterBuf = MakeBuffer(kStorageBuffer, 4, nullptr);
    std::vector<std::uint32_t> counts(P), flags(P);
    int mismatches = 0, exactHides = 0;
    bool hiddenSeen = true, hiddenCulled = true, awayCulled = true, sideCulled = true;
    for (int k = 0; k < 24; ++k) {
        Cam c;
        c.target = { 0, 0, 0 };
        c.up = { 0, 1, 0 };
        c.eye = RotateAbout({ 0, 0.5f, 6.0f + 0.2f * static_cast<float>(k % 3) }, { 0, 0, 0 }, { 0, 1, 0 }, -30.0f + 2.5f * static_cast<float>(k));
        const CamState cs = sc.MakeCam(c);
        sc.ExactCounts(cs, counts.data());
        sc.DrawWhole(cs);
        sc.BuildPyramid();
        gl.BindBufferBase(kStorageBuffer, 7, sc.flagsBuf);
        sc.RunCull(sc.Cull("#define OUT_FLAGS\n"), cs, cmdBuf, 0, counterBuf, 0);
        gl.BindBuffer(kStorageBuffer, sc.flagsBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(P) * 4, flags.data());
        for (std::uint32_t i = 0; i < P; ++i) {
            const PartGpu& p = sc.mesh.parts[i];
            const bool f = FrustumPass(cs.planes, { p.sphere[0], p.sphere[1], p.sphere[2] }, p.sphere[3]);
            const bool b = !BackfaceCulled(p, c.eye, sc.Margin(cs));
            if (((flags[i] & 1u) != 0) != f || ((flags[i] & 2u) != 0) != b) ++mismatches;
            if (counts[i] != 0 && flags[i] != 7u) ++exactHides;
        }
        for (std::uint32_t i = hiddenFirst; i < hiddenFirst + 4; ++i) {
            hiddenSeen = hiddenSeen && counts[i] == 0;
            hiddenCulled = hiddenCulled && (flags[i] & 4u) == 0;
        }
        awayCulled = awayCulled && (flags[awayPart] & 2u) == 0 && counts[awayPart] == 0;
        sideCulled = sideCulled && (flags[sidePart] & 1u) == 0;
    }
    expect(mismatches == 0, "the GPU frustum and back-face tests equal the CPU tests on every part and camera");
    expect(exactHides == 0, "no exact test hides a part that has pixels");
    expect(hiddenSeen, "the parts behind the wall have no pixels");
    expect(hiddenCulled, "the depth pyramid hides the parts behind the wall");
    expect(awayCulled, "the part facing away fails the back-face test and has no pixels");
    expect(sideCulled, "the part off to the side fails the frustum test");

    // A random network: the compute shader's logits against the CPU arithmetic.
    Net net;
    net.emb = 4; net.nIn = kGeoFeatures + net.emb; net.h1 = 12; net.h2 = 8; net.parts = P;
    std::mt19937 rng(149);
    std::uniform_real_distribution<float> uni(-0.7f, 0.7f);
    net.w.resize(net.WeightCount());
    net.e.resize(static_cast<std::size_t>(P) * net.emb);
    for (float& x : net.w) x = uni(rng);
    for (float& x : net.e) x = uni(rng);
    {   // the file format round trip
        std::vector<char> bytes(32 + 4 * (net.w.size() + net.e.size()));
        std::memcpy(bytes.data(), "X149NET1", 8);
        const std::uint32_t head[5] = { net.nIn, net.h1, net.h2, net.emb, net.parts };
        std::memcpy(bytes.data() + 8, head, 20);
        std::memcpy(bytes.data() + 28, &net.hideThreshold, 4);
        std::memcpy(bytes.data() + 32, net.w.data(), 4 * net.w.size());
        std::memcpy(bytes.data() + 32 + 4 * net.w.size(), net.e.data(), 4 * net.e.size());
        const Net back = ParseNet(bytes, "self-check");
        expect(back.w == net.w && back.e == net.e && back.h1 == 12, "a weights file parses back to the same network");
    }
    UploadNet(net);
    Cam c;
    c.eye = { 1.5f, 1.0f, 6.0f }; c.target = { 0, 0, 0 }; c.up = { 0, 1, 0 };
    const CamState cs = sc.MakeCam(c);
    std::vector<float> logits(P);
    gl.BindBufferBase(kStorageBuffer, 3, net.wBuf);
    gl.BindBufferBase(kStorageBuffer, 4, net.eBuf);
    gl.BindBufferBase(kStorageBuffer, 8, sc.logitBuf);
    sc.RunCull(sc.Cull("#define OUT_LOGIT\n" + NetDefines(&net)), cs, cmdBuf, 0, counterBuf, 0);
    gl.BindBuffer(kStorageBuffer, sc.logitBuf);
    gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(P) * 4, logits.data());
    float worst = 0;
    for (std::uint32_t i = 0; i < P; ++i) {
        worst = std::max(worst, std::fabs(logits[i] - NetLogitCpu(net, sc.mesh.parts[i], i, c.eye, cs.fwd, s.rig, s.unit)));
    }
    expect(worst < 1.0e-4f, "the compute shader's logits equal the CPU network within 1e-4");

    // The arms on a still camera and on a path.
    std::vector<Net> nets;
    nets.push_back(std::move(net));
    std::vector<Arm> arms;
    for (const char* spec : { "live=live", "v1=v1:x", "v2=v2:x", "v3=v3:x", "v4_exact=v4_exact", "v4_model=v4_model:x",
                              "empty=empty", "v4_hit=v4_hit", "drawlist=drawlist" }) {
        arms.push_back(ParseArm(spec));
        if (!arms.back().weightsPath.empty()) arms.back().net = 0;
    }
    Runner run(sc, nets, arms);
    std::vector<std::uint8_t> drawn(P);
    std::vector<std::uint32_t> scratch;
    const std::vector<CamState> still(8, cs);
    sc.ExactCounts(cs, counts.data());
    const auto holes = [&](Arm& arm) {
        run.DrawnParts(arm, drawn, scratch);
        int h = 0;
        for (std::uint32_t i = 0; i < P; ++i) h += (counts[i] != 0 && drawn[i] == 0) ? 1 : 0;
        return h;
    };
    const auto runPass = [&](Arm& arm, const std::vector<CamState>& path, std::uint32_t base) {
        arm.count = {};
        for (std::size_t k = 0; k < path.size(); ++k) run.Frame(arm, path[k], base + static_cast<std::uint32_t>(k));
    };
    Arm& live = arms[0];
    run.Init(live, cs);
    runPass(live, still, 0);
    expect(holes(live) == 0, "the live baseline hides no visible part on a still camera");
    expect(drawn[hiddenFirst] == 0 && drawn[awayPart] == 0 && drawn[sidePart] == 0,
           "the live baseline drops the hidden, the back-facing and the off-screen part");
    Arm& v4x = arms[4];
    run.Init(v4x, cs);
    runPass(v4x, still, 0);
    expect(holes(v4x) == 0 && drawn[hiddenFirst] == 0, "V4 with the exact miss path equals the baseline's answer on a still camera");
    expect(v4x.count.netRuns == 0 && v4x.count.pyrBuilds == 3, "V4 exact: one pyramid for the miss, two for verify frames 4 and 8");
    Arm& empty = arms[6];
    run.Init(empty, cs);
    runPass(empty, still, 0);
    run.DrawnParts(empty, drawn, scratch);
    expect(std::count(drawn.begin(), drawn.end(), std::uint8_t{ 1 }) == static_cast<std::ptrdiff_t>(P), "the empty model keeps every part");
    Arm& hit = arms[7];
    run.Init(hit, cs);
    runPass(hit, still, 0);
    expect(hit.count.pyrBuilds == 0 && hit.count.netRuns == 0 && holes(hit) == 0, "v4_hit runs no network and no pyramid, and has no hole");

    // The network's own keep rule, checked against its logits: v1 draws exactly the parts with logit >= zcut.
    Arm& v1 = arms[1];
    run.Init(v1, cs);
    runPass(v1, still, 0);
    run.DrawnParts(v1, drawn, scratch);
    int ruleBreaks = 0;
    for (std::uint32_t i = 0; i < P; ++i) {
        if (std::fabs(logits[i] - Zcut(0.98f)) < 1e-3f) continue;
        ruleBreaks += (drawn[i] != 0) != (logits[i] >= Zcut(0.98f)) ? 1 : 0;
    }
    expect(ruleBreaks == 0 && v1.count.netRuns == 8, "V1 runs the network every frame and draws the parts it keeps");

    // A path of 32 frames, 4 degrees out and back, cells and balls of 2 degrees.
    const std::vector<CamState> path = MakePath(sc, c, 32, 4.0f);
    Arm& v2 = arms[2];
    run.Init(v2, path[0]);
    runPass(v2, path, 0);
    const std::uint32_t v2Cold = v2.count.netRuns;
    runPass(v2, path, 32);
    expect(v2Cold >= 4 && v2Cold <= 12 && v2.count.netRuns >= 4, "V2 runs the network only when the camera leaves the ball");
    Arm& v3 = arms[3];
    run.Init(v3, path[0]);
    runPass(v3, path, 0);
    const std::uint32_t v3Cold = v3.count.netRuns;
    runPass(v3, path, 32);
    expect(v3Cold >= 2 && v3Cold <= 6 && v3.count.netRuns == 0, "V3 runs the network on a table miss only; the second pass has none");
    Arm& v4m = arms[5];
    run.Init(v4m, path[0]);
    runPass(v4m, path, 0);
    expect(v4m.count.netRuns == v3Cold && v4m.count.pyrBuilds == 8, "V4 asks the network once per new cell and verifies every 4th frame");
    std::uint32_t stats[4] = { 0, 0, 0, 0 };
    gl.BindBuffer(kStorageBuffer, v4m.statsBuf);
    gl.GetBufferSubData(kStorageBuffer, 0, 16, stats);
    expect(stats[1] > 0, "V4's verification sample checked some parts");
    // The host decisions alone (the timed path makes them before the submits) give the same counts as the frames.
    run.Init(v4m, path[0]);
    std::vector<Decision> decided(path.size());
    for (std::size_t k = 0; k < path.size(); ++k) run.Decide(v4m, path[k], static_cast<std::uint32_t>(k), decided[k]);
    expect(v4m.count.netRuns == v3Cold && v4m.count.pyrBuilds == 8,
           "V4's decisions alone give the same network runs and pyramids as its frames");

    // ---- idea 180: the two-layer cache ----
    {
        using nosp::x180::ToF;
        // A constant turn of 0.23 degrees per frame about the rig, 48 frames (no frame lands on a zone edge), and a fast
        // one of 2.3 degrees per frame, 32 frames (a step wider than the 2 degree zone).
        std::vector<CamState> turn, fast;
        for (int k = 0; k < 48; ++k) {
            Cam t = c;
            t.eye = RotateAbout(c.eye, { 0, 0, 0 }, { 0, 1, 0 }, 0.23f * static_cast<float>(k));
            turn.push_back(sc.MakeCam(t));
        }
        for (int k = 0; k < 32; ++k) {
            Cam t = c;
            t.eye = RotateAbout(c.eye, { 0, 0, 0 }, { 0, 1, 0 }, 2.3f * static_cast<float>(k));
            fast.push_back(sc.MakeCam(t));
        }
        // The parts the network keeps for a camera, by a direct run of the COPIED pass into a scratch list: what a lean
        // pass (compute or vertex stage, one run or several) must reproduce.
        std::vector<std::uint8_t> want(P);
        const auto direct = [&](const Runner& r, const Arm& arm, const CamState& cam) {
            r.BindNet(arm, *arm.progNet);
            sc.RunCull(*arm.progNet, cam, cmdBuf, 0, counterBuf, 0);
            std::uint32_t n = 0;
            gl.BindBuffer(kStorageBuffer, counterBuf);
            gl.GetBufferSubData(kStorageBuffer, 0, 4, &n);
            n = std::min(n, P);
            std::vector<std::uint32_t> cmds(std::size_t{ 5 } * n);
            gl.BindBuffer(kStorageBuffer, cmdBuf);
            if (n > 0) gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(20) * n, cmds.data());
            std::fill(want.begin(), want.end(), std::uint8_t{ 0 });
            for (std::uint32_t k = 0; k < n; ++k) want[cmds[5 * k + 4]] = 1;
        };
        struct Variant {
            const char* name;
            int split, impl;
            bool rich;
        };
        const Variant variants[] = { { "start settings", 1, 0, false }, { "split 2", 2, 0, false },
                                     { "every switch on", 1, 0, true }, { "vertex-stage pass", 1, 1, true } };
        for (const Variant& v : variants) {
            const auto say = [&](bool ok, const char* what) {
                const std::string text = std::string(v.name) + ": " + what;
                expect(ok, text.c_str());
            };
            sc.s.two = nosp::x180::TwoCfg{};
            sc.s.two.split = v.split;
            sc.s.leanImpl = v.impl;
            if (v.rich) {
                sc.s.two.missAhead = sc.s.two.sameFrame = sc.s.two.retireMiss = true;
                sc.s.two.wideSteps = 1;
                sc.s.two.chain = 2;
            }
            std::vector<const char*> specs = { "onion=onion:x", "two_off=two_off:x", "two_v1=two_v1:x", "pf=pf158:x", "v2=v2:x",
                                               "v2_opt=v2_opt:x" };
            if (v.split == 1) specs.push_back("two=two:x");  // the improved rule runs a prefetch in one frame
            std::vector<Arm> arms2;
            for (const char* spec : specs) {
                arms2.push_back(ParseArm(spec));
                arms2.back().net = 0;
            }
            Runner run2(sc, nets, arms2);
            const auto pass = [&](Arm& arm, const std::vector<CamState>& p, bool checkLists) {
                run2.Init(arm, p[0]);
                int wrongLists = 0;
                for (std::size_t k = 0; k < p.size(); ++k) {
                    run2.Frame(arm, p[k], static_cast<std::uint32_t>(k));
                    if (!checkLists) continue;
                    // the list the frame drew is the network's list for the anchor that serves it
                    run2.DrawnParts(arm, drawn, scratch);
                    Cam at = p[k].cam;
                    for (std::uint32_t slot = 0; slot < arm.twoCfg.K; ++slot) {
                        if (arm.two.phys[slot] == arm.curSlot) at.eye = ToF(arm.two.eye[slot]);
                    }
                    direct(run2, arm, sc.MakeCam(at));
                    wrongLists += drawn == want ? 0 : 1;
                }
                return wrongLists;
            };
            Arm& onion = arms2[0];
            Arm& off = arms2[1];
            Arm& pf = arms2[3];
            pass(onion, path, false);
            const PassCount onPath = onion.count;
            pass(off, path, false);
            say(off.count.netRuns == onPath.netRuns && off.count.comparisons == onPath.comparisons && off.count.prefetchRuns == 0,
                "a two-layer arm with layer 2 off gives the onion arm's network runs and comparisons");
            pass(onion, turn, false);
            const std::uint32_t onTurn = onion.count.netRuns;
            for (std::size_t at = 2; at < arms2.size(); ++at) {
                if (arms2[at].kind != Kind::Two || arms2[at].twoCfg.mode == nosp::x180::Mode::Pf158) continue;
                Arm& two = arms2[at];
                const bool improved = two.twoCfg.mode == nosp::x180::Mode::Arc2;
                const int wrong = pass(two, turn, true);
                say(wrong == 0, improved ? "improved rule: every list drawn is the network's list for the anchor that serves the frame"
                                         : "first rule: every list drawn is the network's list for the anchor that serves the frame");
                say(two.count.netRuns == 1 && two.count.prefetchRuns >= 3 && two.count.wasted == 0,
                    "on a constant turn the two-layer arm misses once and every zone change is served by a prefetch");
                say(two.count.netRuns + two.count.prefetchRuns < onTurn, "the two-layer arm runs the network less often than the onion arm on a constant turn");
                say(two.count.prefetchChunks == two.count.prefetchRuns * static_cast<std::uint32_t>(v.split),
                    "a prefetch is one part range per frame, --split frames long");
                // the host decisions alone give the same counts as the frames (the timed path decides before it submits)
                const PassCount framed = two.count;
                run2.Init(two, turn[0]);
                std::vector<Decision> decided2(turn.size());
                for (std::size_t k = 0; k < turn.size(); ++k) run2.Decide(two, turn[k], static_cast<std::uint32_t>(k), decided2[k]);
                say(two.count.netRuns == framed.netRuns && two.count.prefetchRuns == framed.prefetchRuns && two.count.spareHits == framed.spareHits,
                    "the two-layer decisions alone give the same counts as its frames");
                if (improved && v.rich) {
                    const int wrongFast = pass(two, fast, true);
                    say(wrongFast == 0, "on a fast turn every list drawn is the network's list for its anchor (several runs in one pass)");
                    say(5 * (two.count.netRuns + two.count.prefetchRuns) <= 3 * static_cast<std::uint32_t>(fast.size()),
                        "on a turn wider than the zone the widened zone serves two frames per network run");
                }
            }
            pass(pf, turn, false);
            say(pf.count.prefetchRuns >= 1, "idea 158's rule starts prefetches on a constant turn");
            // v2_opt is V2 with the lean pass: the same decisions and, frame by frame, the same list
            Arm& v2a = arms2[4];
            Arm& v2o = arms2[5];
            std::vector<std::uint8_t> drawnA(P);
            run2.Init(v2a, path[0]);
            run2.Init(v2o, path[0]);
            int differ = 0;
            for (std::size_t k = 0; k < path.size(); ++k) {
                run2.Frame(v2a, path[k], static_cast<std::uint32_t>(k));
                run2.DrawnParts(v2a, drawnA, scratch);
                run2.Frame(v2o, path[k], static_cast<std::uint32_t>(k));
                run2.DrawnParts(v2o, drawn, scratch);
                differ += drawn == drawnA ? 0 : 1;
            }
            say(differ == 0 && v2a.count.netRuns == v2o.count.netRuns && v2a.count.netRuns >= 4,
                "v2_opt makes V2's decisions and draws V2's list on every frame");
        }
        sc.s.two = nosp::x180::TwoCfg{};
        sc.s.leanImpl = 0;
    }
    gl.Finish();

    if (failures == 0) std::fprintf(stderr, "%s self-check ok (%s, GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
    return failures == 0 ? 0 : 2;
}

} // namespace

int main(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        const std::string mode = a.Str("mode");
        if (mode == "selfcheck") return RunSelfCheck();
        if (mode != "labels" && mode != "infer" && mode != "time" && mode != "precheck" && mode != "frames" && mode != "shots" &&
            mode != "stages" && mode != "cost") {
            Fail("unknown --mode " + mode);
        }
        Settings s = ReadSettings(a);
        s.rig = ParseV3(a.Str("rig"));
        s.unit = static_cast<float>(a.Need("unit"));
        if (!(s.unit > 0.0f)) Fail("--unit must be > 0");
        Window win(s.width, s.height);
        if (win.blocked) {
            std::fprintf(stderr, "%s BLOCKED: GL %s without the indirect count draw\n", kTag, win.version.c_str());
            return kExitBlocked;
        }
        std::fprintf(stderr, "%s renderer: %s (GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
        Scene sc = LoadScene(a, s);
        std::fprintf(stderr, "%s %u triangles, %u parts\n", kTag, sc.triCount, sc.partCount);
        if (mode == "labels") return RunLabels(a, sc, false);
        if (mode == "infer") return RunLabels(a, sc, true);
        return RunTime(a, sc, win, mode == "precheck");
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}
