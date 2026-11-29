// Idea 212's batched shared hide-mask cache (winner shared_batch, synchronous form), as a runnable scene feature.
// See include/nosp/features/SharedBatchCache212.hpp for the rule and its sources. plan_app_ports_180_183_205_212.md, 212.
//
// Per frame, on the CPU (Decide): the per-object frustum test (the plain pipeline's); for each kept copy its camera in the
// object's own frame and its key (SharedKeyOf212); the lookups in frame-start state: the copy's held answer, then the
// table entry of its key, each only while the eye lies in the answer's validity ball. A miss is a candidate; the distinct
// keys are ranked by the best asker's screen size and the first 16 are answered.
// On the GPU (Submit): ONE batched dispatch of the network cull for the frame's answers (gl_WorkGroupID.y is the answer,
// its list goes to the answer's store slot, its count to the slot's counter word); then one indirect multi-draw per copy
// that has a list, or one DrawElements per copy drawn whole. A copy's answer is used by it only when its eye lies in the
// answer's ball; otherwise the copy is drawn whole. Nothing is read back on the frame path: the counts are copied on the
// GPU into a ring and read a few frames later.
//
// The store holds the answers' command lists (20 bytes per group, one list per slot, sized for this mesh). When fewer than
// 16 slots are free at the start of a frame, the store is emptied (the winner's store is unbounded; the paths of the
// recorded scenes stay below the bound in the first frames). The network runs on the GPU only; no CPU inference arm.
//
// Inputs (read only; sha256-checked at Load; a missing or different file is an error, never a stand-in):
//   playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/<S160_single|S640_single>/<name>.scene.txt
//   playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/<name>/<name>.mix_1_o5090.path.txt
//   playground/_output/209_many_copies_shared_cache_timed/full/04_export/T100k_1/seed1337_all.x149net (idea 209's network)
//   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj (idea 95's mesh, via the scene file)
//   playground/_output/166_real_scene_harness/scene_build/scene_manifest.json (rig centre and unit radius of the mesh)
#include "nosp/features/SharedBatchCache212.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <nlohmann/json.hpp>

#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <numeric>
#include <span>
#include <stdexcept>
#include <utility>

namespace nosp::features {

namespace {

constexpr const char* kManifestPath = "playground/_output/166_real_scene_harness/scene_build/scene_manifest.json";
constexpr const char* kCopiesDir = "playground/_output/209_many_copies_shared_cache_timed/full/02_scenes";
constexpr const char* kNetworkPath = "playground/_output/209_many_copies_shared_cache_timed/full/04_export/T100k_1/seed1337_all.x149net";
constexpr const char* kPathName = "mix_1_o5090";
constexpr const char* kMeshName = "T100k_1";
constexpr const char* kSessionIdea = "212";           ///< the idea a session of this feature is made for
constexpr const char* kSessionPoolKey = "mesh";      ///< the pool key of a session's manifest (x212.py's write_scene)
constexpr const char* kSessionNetworkRel = "05_export/"; ///< + the session's mesh name + "/seed1337_all.x149net"
constexpr const char* kScenePin160 = "400eff10f59a4dd8b931cf694dfb32eec4e62a24d510ca008f67682ef41ab380";
constexpr const char* kScenePin640 = "0d98688da58074202a470b0d42df1bce8bf7036c5013b118f14d06a279ebc0c2";
constexpr const char* kNetworkPin = "f3c16afc80e69357c79067351ae4126b33cdd4971383a5095afc43e3e66a42dd";
constexpr std::uint32_t kCommandBytes = 20;   ///< GL's DrawElementsIndirectCommand
constexpr std::uint32_t kNetHeaderBytes = 32;
constexpr std::uint32_t kGeoFeatures = 15;    ///< the network's geometry inputs (the rest are the embedding)
constexpr std::uint64_t kEmptyKey = ~std::uint64_t{ 0 };
constexpr unsigned int kTableBits = 13;       ///< SharedBatchCache212::kTableSize == 2^13
static_assert(SharedBatchCache212::kTableSize == (std::size_t{ 1 } << kTableBits), "table size");
constexpr float kTint[3] = { 0.90f, 0.62f, 0.40f }; ///< the plain pipeline's tint of mesh 0
constexpr render::gl::GLbitfield kBufferUpdateBit = 0x00000200u; ///< GL_BUFFER_UPDATE_BARRIER_BIT

// The batched cull (winner cull.comp with NET_ALL and BATCH; the same network arithmetic, line by line). One pose per
// work-group row: gl_WorkGroupID.y is the answer. Its list goes to store slot slotOf[pose] (commands from slot * partCount)
// and its counts to counter word slot (groups) and triBase + slot (triangles, a port addition for the panel).
constexpr const char* kBatchSource = R"GLSL(#version 430
layout(local_size_x = 64) in;
struct Part {
    vec4 sphere;  // centre, radius
    vec4 cone;    // unit mean normal, cos(half angle)
    uint first;
    uint count;
    float sinA;
    float perimPerArea;
};
layout(std430, binding = 0) readonly buffer Parts { Part parts[]; };
layout(std430, binding = 1) writeonly buffer Commands { uint cmds[]; };
layout(std430, binding = 2) buffer Counter { uint kept[]; };
layout(std430, binding = 3) readonly buffer Weights { float w[]; };
layout(std430, binding = 4) readonly buffer Emb { float emb[]; };
layout(std430, binding = 9) readonly buffer Poses { vec4 poses[]; };  // per answer: eye (xyz), forward (xyz)
layout(std430, binding = 10) readonly buffer Slots { uint slotOf[]; }; // per answer: its store slot
uniform int partCount;
uniform int triBase;
uniform vec3 rig;
uniform float unit;
uniform float zcut;

float netLogit(uint i, Part p, vec3 eye, vec3 fwd) {
    float x[NIN];
    vec3 c = p.sphere.xyz;
    vec3 v = c - eye;
    float dist = max(length(v), 1.0e-12);
    vec3 dir = v / dist;
    vec3 ce = eye - rig;
    float cd = max(length(ce), 1.0e-12);
    vec3 cdir = ce / cd;
    vec3 rel = (c - rig) / unit;
    x[0] = cdir.x; x[1] = cdir.y; x[2] = cdir.z;
    x[3] = log2(cd / unit) * (1.0 / 3.0);
    x[4] = dot(dir, p.cone.xyz);
    x[5] = max(p.cone.w, -1.0);
    x[6] = min(p.sphere.w / dist * 16.0, 4.0);
    x[7] = rel.x; x[8] = rel.y; x[9] = rel.z;
    x[10] = p.cone.x; x[11] = p.cone.y; x[12] = p.cone.z;
    x[13] = dot(dir, fwd);
    x[14] = (dist - cd) / unit;
    for (int k = 0; k < EMB; ++k) x[15 + k] = emb[i * uint(EMB) + uint(k)];
    float h1[H1];
    int o = 0;
    for (int j = 0; j < H1; ++j) {
        float s = w[NIN * H1 + j];
        for (int k = 0; k < NIN; ++k) s += w[o + k] * x[k];
        h1[j] = max(s, 0.0);
        o += NIN;
    }
    int w2 = NIN * H1 + H1;
    int b2 = w2 + H1 * H2;
    float h2[H2];
    o = w2;
    for (int j = 0; j < H2; ++j) {
        float s = w[b2 + j];
        for (int k = 0; k < H1; ++k) s += w[o + k] * h1[k];
        h2[j] = max(s, 0.0);
        o += H1;
    }
    int w3 = b2 + H2;
    float z = w[w3 + H2];
    for (int k = 0; k < H2; ++k) z += w[w3 + k] * h2[k];
    return z;
}

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(partCount)) return;
    uint pose = gl_WorkGroupID.y;
    uint slot = slotOf[pose];
    vec3 eye = poses[2u * pose].xyz;
    vec3 fwd = poses[2u * pose + 1u].xyz;
    Part p = parts[i];
    if (netLogit(i, p, eye, fwd) >= zcut) {
        uint o = 5u * (slot * uint(partCount) + atomicAdd(kept[slot], 1u));
        cmds[o] = p.count;
        cmds[o + 1u] = 1u;
        cmds[o + 2u] = p.first;
        cmds[o + 3u] = 0u;
        cmds[o + 4u] = i;
        atomicAdd(kept[uint(triBase) + slot], p.count / 3u);
    }
}
)GLSL";

// Copies the counter words (groups, then triangles) into one ring slot: the CPU reads a slot a few frames later.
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

// Clears the counter words of this frame's answers (one dispatch, one thread per answer; the slots are in slotOf). A slot's
// words are written only when it is answered: the copies that hold or look up an older answer keep its words.
constexpr const char* kClearSource = R"GLSL(#version 430
layout(local_size_x = 64) in;
layout(std430, binding = 2) buffer Counter { uint kept[]; };
layout(std430, binding = 10) readonly buffer Slots { uint slotOf[]; };
uniform int answers;
uniform int triBase;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(answers)) return;
    kept[slotOf[i]] = 0u;
    kept[uint(triBase) + slotOf[i]] = 0u;
}
)GLSL";

// The draw: lambert with the plain pipeline's fixed light and flat normals (the same picture as the baseline).
constexpr const char* kDrawVertex = R"GLSL(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uModel;
out vec3 vWorld;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vWorld = w.xyz;
    gl_Position = uVp * w;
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

// ---- vectors -------------------------------------------------------------------------------------------------------

Point212 Add(Point212 a, Point212 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
Point212 Sub(Point212 a, Point212 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
float Len(Point212 a) { return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z); }
Point212 Norm(Point212 a) {
    const float l = Len(a);
    return l > 0.0f ? Point212{ a.x / l, a.y / l, a.z / l } : Point212{ 0.0f, 0.0f, 1.0f };
}

/// Rotation rows (row-major, 3 x 3 in a[0..8]) and translation (a[9..11]) of an object: the winner's Affine.
using Affine212 = std::array<float, 12>;

/// A world point to the object's frame: R^T (p - t).
Point212 ToObjectPoint(const Affine212& a, Point212 p) {
    const Point212 d = Sub(p, Point212{ a[9], a[10], a[11] });
    return { a[0] * d.x + a[3] * d.y + a[6] * d.z,
             a[1] * d.x + a[4] * d.y + a[7] * d.z,
             a[2] * d.x + a[5] * d.y + a[8] * d.z };
}

/// From the column-major model matrix (the scene file's storage, as the winner's AffineFromModel reads it).
Affine212 AffineOf(const Matrix& model) {
    const float16 f = MatrixToFloatV(model); // column-major 16 floats
    Affine212 a{};
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) a[static_cast<std::size_t>(3 * i + j)] = f.v[j * 4 + i];
    a[9] = f.v[12];
    a[10] = f.v[13];
    a[11] = f.v[14];
    return a;
}

// ---- the parts of the mesh (the winner's BuildMesh, per group) ----------------------------------------------------

struct PartGpu { // std430 layout of the cull's Part: 48 bytes
    float sphere[4] = {};
    float cone[4] = {};
    std::uint32_t first = 0;
    std::uint32_t count = 0;
    float sinA = 0;
    float perimPerArea = 0;
};

/// Sphere, normal cone, sin of the half angle and perimeter per area of every group (triangles in group order). The same
/// table as the other scene features (VisibilityCache171's ComputeParts).
std::vector<PartGpu> ComputeParts(const scene::GroupedMesh& g) {
    std::vector<PartGpu> parts(g.groupCount.size());
    const auto vertex = [&g](std::uint32_t id) { return Point212{ g.positions[3 * id], g.positions[3 * id + 1], g.positions[3 * id + 2] }; };
    const auto cross = [](Point212 a, Point212 b) { return Point212{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; };
    const auto dot = [](Point212 a, Point212 b) { return a.x * b.x + a.y * b.y + a.z * b.z; };
    for (std::size_t gi = 0; gi < parts.size(); ++gi) {
        PartGpu& p = parts[gi];
        const std::uint32_t first = g.groupFirst[gi];
        const std::uint32_t triangles = g.groupCount[gi] / 3;
        p.first = first;
        p.count = g.groupCount[gi];
        Point212 blo{ 1e30f, 1e30f, 1e30f }, bhi{ -1e30f, -1e30f, -1e30f }, mean{};
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const Point212 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                           v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const Point212& v : { v0, v1, v2 }) {
                blo = { std::min(blo.x, v.x), std::min(blo.y, v.y), std::min(blo.z, v.z) };
                bhi = { std::max(bhi.x, v.x), std::max(bhi.y, v.y), std::max(bhi.z, v.z) };
            }
            const Point212 c = cross(Sub(v1, v0), Sub(v2, v0));
            mean = Add(mean, c); // area weighted
        }
        const Point212 c{ (blo.x + bhi.x) * 0.5f, (blo.y + bhi.y) * 0.5f, (blo.z + bhi.z) * 0.5f };
        float r = 0;
        float minCos = 1.0f;
        float perimPerArea = 0.0f;
        bool sliver = false;
        const bool flat = Len(mean) <= 0.0f;
        const Point212 axis = Norm(mean);
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const Point212 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                           v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const Point212& v : { v0, v1, v2 }) r = std::max(r, Len(Sub(v, c)));
            const Point212 n = cross(Sub(v1, v0), Sub(v2, v0));
            const float twiceArea = Len(n);
            if (twiceArea > 0.0f) {
                minCos = std::min(minCos, dot(Norm(n), axis));
                const float perimeter = Len(Sub(v1, v0)) + Len(Sub(v2, v1)) + Len(Sub(v0, v2));
                perimPerArea = std::max(perimPerArea, 2.0f * perimeter / twiceArea);
            } else {
                sliver = true;
            }
        }
        const float half = std::acos(std::clamp(minCos, -1.0f, 1.0f)) + 2.0e-3f;
        p.sphere[0] = c.x; p.sphere[1] = c.y; p.sphere[2] = c.z; p.sphere[3] = r * 1.0001f + 1.0e-7f;
        p.cone[0] = axis.x; p.cone[1] = axis.y; p.cone[2] = axis.z;
        const bool usable = !flat && !sliver && half < 1.5f;
        p.cone[3] = usable ? std::cos(half) : -2.0f;
        p.sinA = usable ? std::sin(half) : 1.0f;
        p.perimPerArea = usable ? perimPerArea : 0.0f;
    }
    return parts;
}

// ---- the network file (idea 149's X149NET1, FP32; idea 209 retrained it) ------------------------------------------

struct Network212 {
    std::uint32_t nIn = 0, h1 = 0, h2 = 0, emb = 0, parts = 0;
    float hideThreshold = 0.98f;
    std::vector<float> w, e;
};

std::vector<std::uint8_t> ReadFileBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

/// sha256 (hex) of a byte buffer, through the engine's helper.
std::string Sha256Of(std::span<const std::uint8_t> bytes) {
    return spatial::ComputeSha256Hex(bytes);
}


Network212 ParseNetwork(const std::vector<std::uint8_t>& bytes, const std::string& what) {
    Network212 n;
    if (bytes.size() < kNetHeaderBytes || std::memcmp(bytes.data(), "X149NET1", 8) != 0) {
        throw std::runtime_error(what + ": not an X149NET1 file");
    }
    std::uint32_t head[5];
    std::memcpy(head, bytes.data() + 8, 20);
    std::memcpy(&n.hideThreshold, bytes.data() + 28, 4);
    n.nIn = head[0]; n.h1 = head[1]; n.h2 = head[2]; n.emb = head[3]; n.parts = head[4];
    if (n.nIn != kGeoFeatures + n.emb || n.h1 == 0 || n.h2 == 0 || n.h1 > 128 || n.h2 > 128) {
        throw std::runtime_error(what + ": bad sizes");
    }
    const std::size_t wc = std::size_t{ n.nIn } * n.h1 + n.h1 + std::size_t{ n.h1 } * n.h2 + n.h2 + n.h2 + 1;
    const std::size_t ec = static_cast<std::size_t>(n.parts) * n.emb;
    if (bytes.size() != kNetHeaderBytes + 4 * (wc + ec)) throw std::runtime_error(what + ": size does not match its header");
    if (!(n.hideThreshold > 0.0f && n.hideThreshold < 1.0f)) throw std::runtime_error(what + ": hide threshold outside (0, 1)");
    n.w.resize(wc);
    n.e.resize(std::max<std::size_t>(ec, 1), 0.0f);
    std::memcpy(n.w.data(), bytes.data() + kNetHeaderBytes, 4 * wc);
    if (ec > 0) std::memcpy(n.e.data(), bytes.data() + kNetHeaderBytes + 4 * wc, 4 * ec);
    return n;
}

/// logit(1 - t): the network hides a part when its "visible" logit is below this (the winner's Zcut).
float Zcut(float hideThreshold) { return std::log((1.0f - hideThreshold) / hideThreshold); }

/// The batch's shader with the network's sizes as defines, right after its #version line.
std::string WithNetDefines(const char* source, const Network212& n) {
    const std::string defines = "#define NIN " + std::to_string(n.nIn) + "\n#define H1 " + std::to_string(n.h1) + "\n#define H2 " +
                                std::to_string(n.h2) + "\n#define EMB " + std::to_string(n.emb) + "\n";
    std::string text = source;
    text.insert(text.find('\n') + 1, defines);
    return text;
}

unsigned int BuildCompute(const std::string& source, const char* what) {
    const unsigned int shader = rlLoadShader(source.c_str(), RL_COMPUTE_SHADER);
    const unsigned int program = shader != 0 ? rlLoadShaderProgramCompute(shader) : 0;
    if (program == 0) {
        if (shader != 0) rlUnloadShader(shader); // error path only: the compiled object is not left behind
        throw std::runtime_error(std::string(what) + " failed to build (see the log above)");
    }
    return program;
}

/// FNV-1a over the bytes of a value.
void HashInto(std::uint64_t& h, const void* data, std::size_t bytes) {
    const auto* p = static_cast<const std::uint8_t*>(data);
    for (std::size_t i = 0; i < bytes; ++i) h = (h ^ p[i]) * 1099511628211ULL;
}

} // namespace

// ---- the pure rules (no GL) ----------------------------------------------------------------------------------------

SharedKeyInfo212 SharedKeyOf212(Point212 eyeObj, Point212 rig, float unit, const SharedZone212& z) {
    const double kPi = 3.14159265358979323846;
    const float dx = eyeObj.x - rig.x, dy = eyeObj.y - rig.y, dz = eyeObj.z - rig.z;
    const float dist = std::max(std::sqrt(dx * dx + dy * dy + dz * dz), 1.0e-12f);
    const double distU = static_cast<double>(dist) / static_cast<double>(unit);
    const std::int64_t shell = static_cast<std::int64_t>(std::floor(std::log2(distU) * z.spo));
    const double dLow = std::pow(2.0, static_cast<double>(shell) / z.spo);
    const double zone = std::clamp(z.z0 * std::pow(dLow / z.d0, z.p), z.z0, z.zmax);
    const double el = std::asin(std::clamp(static_cast<double>(dy) / static_cast<double>(dist), -1.0, 1.0)) * 180.0 / kPi;
    double az = std::atan2(static_cast<double>(dz), static_cast<double>(dx)) * 180.0 / kPi;
    if (az < 0.0) az += 360.0;
    const std::int64_t bands = std::max<std::int64_t>(1, static_cast<std::int64_t>(std::nearbyint(180.0 / zone)));
    const std::int64_t band = std::clamp<std::int64_t>(static_cast<std::int64_t>(std::floor((el + 90.0) / 180.0 * static_cast<double>(bands))), 0, bands - 1);
    const double mid = (static_cast<double>(band) + 0.5) / static_cast<double>(bands) * 180.0 - 90.0;
    const std::int64_t cells = std::max<std::int64_t>(1, static_cast<std::int64_t>(std::nearbyint(360.0 * std::cos(mid * kPi / 180.0) / zone)));
    const std::int64_t cell = std::clamp<std::int64_t>(static_cast<std::int64_t>(std::floor(az / 360.0 * static_cast<double>(cells))), 0, cells - 1);
    SharedKeyInfo212 out;
    out.key = (static_cast<std::uint64_t>(shell + 512) << 40) | (static_cast<std::uint64_t>(band) << 20) | static_cast<std::uint64_t>(cell);
    out.zone = static_cast<float>(zone);
    out.distU = distU;
    return out;
}

bool SharedInside212(Point212 e, Point212 s, Point212 rig, float zone, const SharedZone212& z) {
    const double ax = e.x - rig.x, ay = e.y - rig.y, az = e.z - rig.z;
    const double bx = s.x - rig.x, by = s.y - rig.y, bz = s.z - rig.z;
    const double la = std::max(std::sqrt(ax * ax + ay * ay + az * az), 1.0e-12);
    const double lb = std::max(std::sqrt(bx * bx + by * by + bz * bz), 1.0e-12);
    const double cosv = std::clamp((ax * bx + ay * by + az * bz) / (la * lb), -1.0, 1.0);
    const double ang = std::acos(cosv) * 180.0 / 3.14159265358979323846;
    return ang <= 0.5 * static_cast<double>(zone) * z.scale && std::fabs(std::log2(la / lb)) <= 0.5 / z.spo * z.scale;
}

double SharedZoneOfShell212(std::int64_t shell, const SharedZone212& z) {
    const double dLow = std::pow(2.0, static_cast<double>(shell) / z.spo);
    return std::clamp(z.z0 * std::pow(dLow / z.d0, z.p), z.z0, z.zmax);
}

void RankAnswers212(const std::vector<double>& screen, const std::vector<std::uint32_t>& copy, std::size_t budget,
                    std::vector<std::size_t>& ranked) {
    ranked.resize(screen.size()); // reused by the caller: no allocation once it has the capacity
    std::iota(ranked.begin(), ranked.end(), std::size_t{ 0 });
    const std::size_t take = std::min(budget, ranked.size());
    std::partial_sort(ranked.begin(), ranked.begin() + static_cast<std::ptrdiff_t>(take), ranked.end(), [&](std::size_t x, std::size_t y) {
        if (screen[x] != screen[y]) return screen[x] > screen[y];
        return copy[x] < copy[y];
    });
    ranked.resize(take);
}

// ---- the cache -----------------------------------------------------------------------------------------------------

SharedBatchCache212::SharedBatchCache212() = default;

SharedBatchCache212::~SharedBatchCache212() { ReleaseGl(); }

void SharedBatchCache212::ReleaseGl() {
    if (partTable_ != 0) rlUnloadShaderBuffer(partTable_);
    if (weights_ != 0) rlUnloadShaderBuffer(weights_);
    if (embeddings_ != 0) rlUnloadShaderBuffer(embeddings_);
    if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
    if (counterBuffer_ != 0) rlUnloadShaderBuffer(counterBuffer_);
    if (poseBuffer_ != 0) rlUnloadShaderBuffer(poseBuffer_);
    if (slotBuffer_ != 0) rlUnloadShaderBuffer(slotBuffer_);
    for (unsigned int& b : statBuffers_) {
        if (b != 0) rlUnloadShaderBuffer(b);
        b = 0;
    }
    if (positions_ != 0) rlUnloadVertexBuffer(positions_);
    if (indices_ != 0) rlUnloadVertexBuffer(indices_);
    if (vao_ != 0) rlUnloadVertexArray(vao_);
    if (batchProgram_ != 0) rlUnloadShaderProgram(batchProgram_);
    if (copyProgram_ != 0) rlUnloadShaderProgram(copyProgram_);
    if (clearProgram_ != 0) rlUnloadShaderProgram(clearProgram_);
    if (drawProgram_ != 0) rlUnloadShaderProgram(drawProgram_);
    partTable_ = weights_ = embeddings_ = vao_ = positions_ = indices_ = 0;
    commandBuffer_ = counterBuffer_ = poseBuffer_ = slotBuffer_ = 0;
    batchProgram_ = copyProgram_ = clearProgram_ = drawProgram_ = 0;
    placed_.clear();
    path_.clear();
    tfs_.clear();
    kept_.clear();
    held_.clear();
    entries_.clear();
    freeSlots_.clear();
    tableKeys_.clear();
    tableVals_.clear();
    work_.clear();
    pairs_.clear();
    ranked_.clear();
    answered_.clear();
    screenOfPair_.clear();
    copyOfPair_.clear();
    for (auto& l : listsOfRing_) l.clear();
    readWords_.clear();
    slots_ = 0;
    parts_ = 0;
    tris_ = 0;
    extraBytes_ = 0;
    commandBytes_ = counterBytes_ = 0;
    counts_ = Counts{};
    submitted_ = 0;
    resets_ = 0;
    lastAnswerHash_ = 0;
    loaded_ = false;
}

void SharedBatchCache212::Unload() { ReleaseGl(); }

bool SharedBatchCache212::Load(const std::string& sceneName, std::string& error, const ProgressFn& progress) {
    Unload();
    try {
        if (!render::gl::api.loaded) throw std::runtime_error("the OpenGL 4.3 helpers are not loaded (gl::Load)");
        const bool big = sceneName.find("640") != std::string::npos;
        const std::size_t copies = big ? 640 : 160;
        // A session for 212 (interactive mode) carries its own scene files and manifest (x212.py's scene stage); the
        // recorded run is read otherwise, with its pins.
        const bool session = dataroot::ActiveFor(kSessionIdea);
        const std::string name = session ? (big ? "S640" : "S160") : (big ? "S640_single" : "S160_single");
        const std::string dir = std::string(kCopiesDir) + "/" + name;
        const std::string sceneRel = session ? dataroot::ResolveIdeaPath(kSessionIdea, "scene/" + name + ".scene.txt")
                                             : dir + "/" + name + ".scene.txt";
        const std::string pathRel = session ? dataroot::ResolveIdeaPath(kSessionIdea, "scene/" + name + ".mix_1.path.txt")
                                            : dir + "/" + name + "." + kPathName + ".path.txt";
        if (sceneRel.empty() || pathRel.empty()) throw std::runtime_error("the session's scene file name is not allowed: " + name);
        name_ = name;

        // The scene file (pinned for the recorded run; a session's scene is checked through its manifest's mesh sha256).
        if (progress) progress("scene " + name, 0.0f);
        const std::string scenePath = render::ResolveAssetPath(sceneRel);
        if (scenePath.empty()) {
            throw std::runtime_error("scene file missing: " + (session ? name + ".scene.txt (the session's scene/ folder)" : sceneRel +
                                                                                                    " (idea 209's scene, untracked)"));
        }
        if (!session && Sha256Of(ReadFileBytes(scenePath)) != (big ? kScenePin640 : kScenePin160)) {
            throw std::runtime_error("scene file " + sceneRel + " differs from its pin");
        }
        scene::SceneFile file;
        std::string why;
        if (!scene::ReadSceneFile(scenePath, file, why)) throw std::runtime_error(why);
        if (file.meshPaths.size() != 1 || file.meshSha256.size() != 1) throw std::runtime_error(name + " is not a single-mesh scene");
        if (file.objects.size() != copies) throw std::runtime_error(name + " does not hold " + std::to_string(copies) + " copies");
        for (const scene::SceneObject& o : file.objects) {
            if (o.mesh != 0) throw std::runtime_error(name + " names a mesh other than its one mesh");
        }
        const std::string pathPath = render::ResolveAssetPath(pathRel);
        if (pathPath.empty()) throw std::runtime_error("camera path file missing: " + pathRel);
        if (!scene::ReadCameraPath(pathPath, path_, why)) throw std::runtime_error(why);

        // The mesh, its manifest entry and its network: the session's files, or the recorded run's (see UploadCopies).
        Upload in;
        in.label = kMeshName;
        in.objects = std::move(file.objects);
        in.meshPath = dataroot::ResolveMeshPath(kSessionIdea, file.meshPaths[0]);
        in.meshLabel = file.meshPaths[0];
        in.meshNote = " (idea 95's generated mesh, untracked)";
        in.meshSha256 = file.meshSha256[0];
        in.poolKey = session ? kSessionPoolKey : kMeshName;
        in.manifestRel = session ? dataroot::ResolveIdeaPath(kSessionIdea, "scene/scene_manifest.json", kManifestPath)
                                 : std::string(kManifestPath);
        in.networkRel = session ? std::string() : std::string(kNetworkPath);
        in.networkSha256 = session ? std::string() : std::string(kNetworkPin);
        in.networkNote = session ? " (the session's export)" : " (idea 209's export, untracked)";
        in.session = session;
        UploadCopies(in, progress);
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void SharedBatchCache212::UploadCopies(Upload& in, const ProgressFn& progress) {
    // The mesh: its file (sha256 pinned), its triangles and their groups.
    if (progress) progress("mesh " + in.label, 0.2f);
    const std::string meshPath = render::ResolveAssetPath(in.meshPath);
    if (meshPath.empty()) throw std::runtime_error("mesh file missing: " + in.meshLabel + in.meshNote);
    const std::vector<std::uint8_t> meshBytes = ReadFileBytes(meshPath);
    const std::string meshSha = Sha256Of(std::span<const std::uint8_t>(meshBytes));
    if (meshSha != in.meshSha256) throw std::runtime_error("mesh " + in.meshLabel + " sha256 " + meshSha + " differs from the scene's");
    const std::string meshText(reinterpret_cast<const char*>(meshBytes.data()), meshBytes.size());
    const render::MeshData mesh = render::ParseObjMesh(meshText);
    if (mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + meshPath);
    const scene::Topology topo = scene::AnalyseTopology(mesh.triangles);
    const scene::Groups groups = scene::BuildGroups(mesh.triangles, topo, scene::kWinnerMaxGroup);
    const scene::GroupedMesh grouped = scene::BuildGroupedMesh(mesh.triangles, groups.groupOf, groups.desc.size());
    parts_ = static_cast<std::uint32_t>(groups.desc.size());
    tris_ = static_cast<std::uint32_t>(grouped.TriangleCount());

    // The rig centre and unit radius of the mesh: its entry in idea 166's manifest (read only), checked against the mesh's sha256.
    const std::string manifestPath = render::ResolveAssetPath(in.manifestRel);
    if (manifestPath.empty()) throw std::runtime_error("scene manifest missing: " + in.manifestRel);
    std::ifstream manifestIn(manifestPath);
    if (!manifestIn) throw std::runtime_error("cannot read " + manifestPath);
    const nlohmann::json pool = nlohmann::json::parse(manifestIn).at("pool");
    const auto entry = pool.find(in.poolKey);
    if (entry == pool.end()) throw std::runtime_error("the scene manifest has no entry for mesh " + in.poolKey);
    if (entry->at("sha256").get<std::string>() != meshSha) throw std::runtime_error("the manifest's sha256 differs from the mesh's");
    const auto rig = entry->at("rig_centre").get<std::array<float, 3>>();
    rig_ = { rig[0], rig[1], rig[2] };
    unit_ = entry->at("unit_radius").get<float>();

    // The network: its pinned file (the recorded run, or the copy set's own), or a session's export pinned by the manifest's
    // network_sha256. Checked against the mesh's part count.
    if (progress) progress("network", 0.4f);
    std::string netRel = in.networkRel;
    std::string netPin = in.networkSha256;
    if (in.session) {
        if (!entry->contains("network_sha256")) {
            throw std::runtime_error("the session's scene manifest has no network_sha256 (the export stage writes it)");
        }
        netPin = entry->at("network_sha256").get<std::string>();
        netRel = dataroot::ResolveIdeaPath(kSessionIdea, std::string(kSessionNetworkRel) + dataroot::ActiveSession().meshName +
                                                             "/seed1337_all.x149net");
        if (netRel.empty()) throw std::runtime_error("the session's network path is not allowed");
    }
    const std::string netPath = render::ResolveAssetPath(netRel);
    if (netPath.empty()) throw std::runtime_error("network file missing: " + netRel + in.networkNote);
    const std::vector<std::uint8_t> netBytes = ReadFileBytes(netPath);
    const std::string netSha = Sha256Of(std::span<const std::uint8_t>(netBytes));
    if (netSha != netPin) throw std::runtime_error("network " + netRel + " sha256 " + netSha + " differs from its pin");
    const Network212 net = ParseNetwork(netBytes, netRel);
    if (net.parts != parts_) throw std::runtime_error("network " + netRel + " was made for another part count");
    netIn_ = net.nIn;
    netH1_ = net.h1;
    netH2_ = net.h2;
    netEmb_ = net.emb;
    zcut_ = Zcut(net.hideThreshold);

    // GPU: the part table, the network, the mesh's draw buffers, the programs.
    if (progress) progress("GPU buffers", 0.6f);
    const std::vector<PartGpu> table = ComputeParts(grouped);
    const std::size_t partBytes = table.size() * sizeof(PartGpu);
    const std::size_t weightBytes = net.w.size() * sizeof(float);
    const std::size_t embBytes = net.e.size() * sizeof(float);
    partTable_ = rlLoadShaderBuffer(static_cast<unsigned int>(partBytes), table.data(), RL_STATIC_DRAW);
    weights_ = rlLoadShaderBuffer(static_cast<unsigned int>(weightBytes), net.w.data(), RL_STATIC_DRAW);
    embeddings_ = rlLoadShaderBuffer(static_cast<unsigned int>(embBytes), net.e.data(), RL_STATIC_DRAW);
    vao_ = rlLoadVertexArray();
    rlEnableVertexArray(vao_);
    positions_ = rlLoadVertexBuffer(grouped.positions.data(), static_cast<int>(grouped.positions.size() * sizeof(float)), false);
    rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
    rlEnableVertexAttribute(0);
    indices_ = rlLoadVertexBufferElement(grouped.indices.data(), static_cast<int>(grouped.indices.size() * sizeof(std::uint32_t)), false);
    rlDisableVertexArray();
    render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);
    if (partTable_ == 0 || weights_ == 0 || embeddings_ == 0 || vao_ == 0 || positions_ == 0 || indices_ == 0) {
        throw std::runtime_error("GPU buffer creation failed for the mesh");
    }
    batchProgram_ = BuildCompute(WithNetDefines(kBatchSource, net), "the batched network cull");
    batchPartCount_ = rlGetLocationUniform(batchProgram_, "partCount");
    batchTriBase_ = rlGetLocationUniform(batchProgram_, "triBase");
    batchRig_ = rlGetLocationUniform(batchProgram_, "rig");
    batchUnit_ = rlGetLocationUniform(batchProgram_, "unit");
    batchZcut_ = rlGetLocationUniform(batchProgram_, "zcut");
    copyProgram_ = BuildCompute(kCopySource, "the counter copy shader");
    copyWords_ = rlGetLocationUniform(copyProgram_, "words");
    clearProgram_ = BuildCompute(kClearSource, "the answer clear shader");
    clearAnswers_ = rlGetLocationUniform(clearProgram_, "answers");
    clearTriBase_ = rlGetLocationUniform(clearProgram_, "triBase");
    drawProgram_ = rlLoadShaderProgram(kDrawVertex, kDrawFragment);
    if (drawProgram_ == 0 || drawProgram_ == rlGetShaderIdDefault()) {
        drawProgram_ = 0;
        throw std::runtime_error("the draw shader failed to build (see the log above)");
    }
    drawVp_ = rlGetLocationUniform(drawProgram_, "uVp");
    drawModel_ = rlGetLocationUniform(drawProgram_, "uModel");
    drawTint_ = rlGetLocationUniform(drawProgram_, "uTint");
    drawEye_ = rlGetLocationUniform(drawProgram_, "uEye");

    // The store: as many answers as fit the byte budget (at least kMinSlots, at most kMaxSlots), one list each.
    if (progress) progress("answer store", 0.8f);
    if (parts_ == 0) throw std::runtime_error("the mesh has no groups");
    const std::size_t perSlot = std::size_t{ kCommandBytes } * parts_;
    slots_ = std::clamp<std::size_t>(in.storeBytes / perSlot, kMinSlots, kMaxSlots);
    commandBytes_ = perSlot * slots_;
    counterBytes_ = 2 * sizeof(std::uint32_t) * slots_; // groups, then triangles
    const std::vector<std::uint32_t> zeros(2 * slots_, 0u);
    commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(commandBytes_), nullptr, RL_DYNAMIC_DRAW);
    counterBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes_), zeros.data(), RL_DYNAMIC_DRAW);
    poseBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(8 * sizeof(float) * kBudget), nullptr, RL_DYNAMIC_DRAW);
    slotBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(sizeof(std::uint32_t) * kBudget), nullptr, RL_DYNAMIC_DRAW);
    for (unsigned int& b : statBuffers_) b = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes_), nullptr, RL_DYNAMIC_DRAW);
    if (commandBuffer_ == 0 || counterBuffer_ == 0 || poseBuffer_ == 0 || slotBuffer_ == 0 || statBuffers_[kRing - 1] == 0) {
        throw std::runtime_error("GPU buffer creation failed for the answer store");
    }

    // The objects: transforms, the held answers, the tables, the store's free list, and the per-frame buffers (reserved).
    placed_ = std::move(in.objects);
    tfs_.resize(placed_.size());
    for (std::size_t k = 0; k < placed_.size(); ++k) tfs_[k] = AffineOf(placed_[k].model);
    held_.assign(placed_.size(), -1);
    kept_.reserve(placed_.size());
    work_.reserve(placed_.size());
    pairs_.reserve(placed_.size());
    screenOfPair_.reserve(placed_.size());
    copyOfPair_.reserve(placed_.size());
    ranked_.reserve(placed_.size());
    answered_.reserve(kBudget);
    for (auto& l : listsOfRing_) l.reserve(placed_.size());
    readWords_.assign(2 * slots_, 0u);
    entries_.assign(slots_, Entry{});
    freeSlots_.reserve(slots_);
    tableKeys_.assign(kTableSize, kEmptyKey);
    tableVals_.assign(kTableSize, 0u);
    ResetCaches();

    extraBytes_ = partBytes + weightBytes + embBytes + commandBytes_ + counterBytes_ * (1 + kRing) + 8 * sizeof(float) * kBudget +
                  sizeof(std::uint32_t) * kBudget + entries_.capacity() * sizeof(Entry) + tableKeys_.size() * (sizeof(std::uint64_t) + sizeof(std::uint32_t));
    loaded_ = true;
    if (progress) progress("ready", 1.0f);
    std::printf("[NOSP] 212 extra memory: %.1f MB, store %zu answers of %u groups\n",
                static_cast<double>(extraBytes_) / (1024.0 * 1024.0), slots_, static_cast<unsigned>(parts_));
}

bool SharedBatchCache212::LoadCopySet(const CopySet212& set, std::string& error, const ProgressFn& progress) {
    Unload();
    try {
        if (!render::gl::api.loaded) throw std::runtime_error("the OpenGL 4.3 helpers are not loaded (gl::Load)");
        if (set.objects.empty()) throw std::runtime_error(set.name + " has no copies");
        name_ = set.name;
        Upload in;
        in.label = set.name;
        in.objects = set.objects;
        in.meshPath = set.meshPath;
        in.meshLabel = set.meshPath;
        in.meshSha256 = set.meshSha256;
        in.poolKey = set.poolKey;
        in.manifestRel = set.manifestPath.empty() ? std::string(kManifestPath) : set.manifestPath;
        in.networkRel = set.networkPath;
        in.networkSha256 = set.networkSha256;
        in.networkNote = " (the copy set's network)";
        in.storeBytes = set.storeBytes;
        UploadCopies(in, progress);
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void SharedBatchCache212::ResetCaches() {
    std::fill(tableKeys_.begin(), tableKeys_.end(), kEmptyKey);
    std::fill(held_.begin(), held_.end(), std::int32_t{ -1 });
    freeSlots_.clear();
    for (std::size_t s = slots_; s-- > 0;) freeSlots_.push_back(static_cast<std::uint32_t>(s)); // back() is slot 0 first
}

bool SharedBatchCache212::TableFind(std::uint64_t key, std::int32_t& value) const noexcept {
    const std::size_t mask = kTableSize - 1;
    std::size_t i = static_cast<std::size_t>((key * 0x9E3779B97F4A7C15ULL) >> (64 - kTableBits));
    for (;;) {
        if (tableKeys_[i] == kEmptyKey) return false;
        if (tableKeys_[i] == key) {
            value = static_cast<std::int32_t>(tableVals_[i]);
            return true;
        }
        i = (i + 1) & mask;
    }
}

void SharedBatchCache212::TableSet(std::uint64_t key, std::uint32_t value) noexcept {
    const std::size_t mask = kTableSize - 1;
    std::size_t i = static_cast<std::size_t>((key * 0x9E3779B97F4A7C15ULL) >> (64 - kTableBits));
    while (tableKeys_[i] != kEmptyKey && tableKeys_[i] != key) i = (i + 1) & mask;
    tableKeys_[i] = key;
    tableVals_[i] = value;
}

void SharedBatchCache212::Decide(const Camera3D& camera, float aspect) {
    if (!loaded_) return;
    viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
    eye_ = camera.position;
    const auto tKeep = std::chrono::steady_clock::now();
    PlainPipeline::KeepObjects(placed_, render::FrustumFromViewProjection(viewProj_), kept_);
    keepUs_ = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - tKeep).count();
    counts_ = Counts{};
    counts_.kept = kept_.size();
    work_.clear();
    pairs_.clear();
    answered_.clear();
    if (mode_ == Mode::Frustum) {
        for (const std::uint32_t k : kept_) {
            Work w;
            w.copy = k;
            work_.push_back(w);
        }
        counts_.whole = kept_.size();
        return;
    }

    // The store is emptied before the lookups when it cannot take this frame's answers (the lookups then see no entries).
    if (freeSlots_.size() < kBudget) {
        ResetCaches();
        counts_.reset = true;
        ++resets_;
    }

    const Point212 eyeWorld{ camera.position.x, camera.position.y, camera.position.z };
    const Point212 targetWorld{ camera.target.x, camera.target.y, camera.target.z };
    for (const std::uint32_t k : kept_) {
        const Affine212& a = tfs_[k];
        Work w;
        w.copy = k;
        w.eye = ToObjectPoint(a, eyeWorld);
        w.fwd = Norm(Sub(ToObjectPoint(a, targetWorld), w.eye));
        const SharedKeyInfo212 ki = SharedKeyOf212(w.eye, rig_, unit_, zone_);
        w.key = ki.key;
        w.distU = ki.distU;

        // (a) the copy's held answer, while its eye is inside the ball; (b) the table entry of the key, likewise.
        const std::int32_t held = held_[k];
        if (held >= 0 && SharedInside212(w.eye, entries_[static_cast<std::size_t>(held)].eye, rig_,
                                         entries_[static_cast<std::size_t>(held)].zone, zone_)) {
            w.use = held;
            counts_.hits++;
            counts_.heldHits++;
            work_.push_back(w);
            continue;
        }
        std::int32_t tv = -1;
        if (TableFind(ki.key, tv) && SharedInside212(w.eye, entries_[static_cast<std::size_t>(tv)].eye, rig_,
                                                     entries_[static_cast<std::size_t>(tv)].zone, zone_)) {
            w.use = tv;
            counts_.hits++;
            work_.push_back(w);
            continue;
        }

        // A miss: its distinct key is a candidate; the best asker (largest screen, ties the smaller copy) represents it.
        counts_.misses++;
        const double screen = 1.0 / (ki.distU * ki.distU);
        std::int32_t found = -1;
        for (std::size_t j = 0; j < pairs_.size(); ++j) {
            if (pairs_[j].key == ki.key) {
                found = static_cast<std::int32_t>(j);
                break;
            }
        }
        if (found < 0) {
            Pair p;
            p.key = ki.key;
            p.copy = k;
            p.screen = screen;
            p.zone = ki.zone;
            p.eye = w.eye;
            p.fwd = w.fwd;
            pairs_.push_back(p);
            found = static_cast<std::int32_t>(pairs_.size() - 1);
        } else {
            Pair& p = pairs_[static_cast<std::size_t>(found)];
            if (screen > p.screen || (screen == p.screen && k < p.copy)) {
                p.screen = screen;
                p.copy = k;
                p.zone = ki.zone;
                p.eye = w.eye;
                p.fwd = w.fwd;
            }
        }
        w.pair = found;
        work_.push_back(w);
    }

    // The ranking: the first kBudget distinct keys by screen size are answered, this frame, in one batch.
    screenOfPair_.clear();
    copyOfPair_.clear();
    for (const Pair& p : pairs_) {
        screenOfPair_.push_back(p.screen);
        copyOfPair_.push_back(p.copy);
    }
    RankAnswers212(screenOfPair_, copyOfPair_, kBudget, ranked_);
    for (const std::size_t pi : ranked_) answered_.push_back(pi);
    counts_.answers = answered_.size();

    // Each answer takes a free slot (reserved above). Its eye, forward, zone and key are its entry.
    std::uint64_t h = 1469598103934665603ULL;
    for (const std::size_t pi : answered_) {
        Pair& p = pairs_[pi];
        const std::uint32_t slot = freeSlots_.back();
        freeSlots_.pop_back();
        Entry& e = entries_[slot];
        e.eye = p.eye;
        e.fwd = p.fwd;
        e.zone = p.zone;
        e.key = p.key;
        p.fresh = static_cast<std::int32_t>(slot);
        HashInto(h, &p.key, sizeof p.key);
        HashInto(h, &p.eye, sizeof p.eye);
    }
    lastAnswerHash_ = h;

    // A miss is served by its key's answer when its own eye lies in that answer's ball; otherwise it is drawn whole.
    for (Work& w : work_) {
        if (w.pair < 0) continue;
        const Pair& p = pairs_[static_cast<std::size_t>(w.pair)];
        if (p.fresh >= 0 && SharedInside212(w.eye, entries_[static_cast<std::size_t>(p.fresh)].eye, rig_,
                                            entries_[static_cast<std::size_t>(p.fresh)].zone, zone_)) {
            w.use = p.fresh;
            counts_.served++;
        } else {
            counts_.whole++;
        }
    }
}

void SharedBatchCache212::Submit() {
    if (!loaded_) return;
    const std::uint32_t ring = static_cast<std::uint32_t>(submitted_ % kRing);
    listsOfRing_[ring].clear();

    // (1) The frame's answers: one batched dispatch (cache mode). Each answer's counter words are cleared first.
    const std::size_t n = answered_.size();
    if (n > 0) {
        for (std::size_t j = 0; j < n; ++j) {
            const Pair& p = pairs_[answered_[j]];
            poseWords_[8 * j + 0] = p.eye.x;
            poseWords_[8 * j + 1] = p.eye.y;
            poseWords_[8 * j + 2] = p.eye.z;
            poseWords_[8 * j + 4] = p.fwd.x;
            poseWords_[8 * j + 5] = p.fwd.y;
            poseWords_[8 * j + 6] = p.fwd.z;
            slotWords_[j] = static_cast<std::uint32_t>(p.fresh);
        }
        rlUpdateShaderBuffer(poseBuffer_, poseWords_.data(), static_cast<unsigned int>(8 * sizeof(float) * n), 0);
        rlUpdateShaderBuffer(slotBuffer_, slotWords_.data(), static_cast<unsigned int>(sizeof(std::uint32_t) * n), 0);
        const int partCount = static_cast<int>(parts_);
        const int triBase = static_cast<int>(slots_);
        const int answers = static_cast<int>(n);

        // The answers' counter words are cleared by ONE dispatch (one thread per answer, its slot read from the slot list).
        rlBindShaderBuffer(counterBuffer_, 2);
        rlBindShaderBuffer(slotBuffer_, 10);
        rlEnableShader(clearProgram_);
        rlSetUniform(clearAnswers_, &answers, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(clearTriBase_, &triBase, RL_SHADER_UNIFORM_INT, 1);
        rlComputeShaderDispatch(1, 1, 1);
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);

        // The batched network cull: one dispatch for all the answers (its time is inside the frame's GPU figure).
        const float rig[3] = { rig_.x, rig_.y, rig_.z };
        rlBindShaderBuffer(commandBuffer_, 1);
        rlBindShaderBuffer(counterBuffer_, 2);
        rlBindShaderBuffer(partTable_, 0);
        rlBindShaderBuffer(weights_, 3);
        rlBindShaderBuffer(embeddings_, 4);
        rlBindShaderBuffer(poseBuffer_, 9);
        rlBindShaderBuffer(slotBuffer_, 10);
        rlEnableShader(batchProgram_);
        rlSetUniform(batchPartCount_, &partCount, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(batchTriBase_, &triBase, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(batchRig_, rig, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(batchUnit_, &unit_, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(batchZcut_, &zcut_, RL_SHADER_UNIFORM_FLOAT, 1);
        rlComputeShaderDispatch((parts_ + 63u) / 64u, static_cast<unsigned int>(n), 1);
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
    }

    // (2) The draws: a copy with a list draws it (one indirect multi-draw, its slot's commands and count word); a copy
    // drawn whole draws its mesh once. The panel's groups and triangles of the whole draws are known here.
    rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
    std::uint64_t wholeGroups = 0, wholeTris = 0;
    if (!work_.empty()) {
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(drawProgram_);
        rlSetUniformMatrix(drawVp_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(drawEye_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(drawTint_, kTint, RL_SHADER_UNIFORM_VEC3, 1);
        for (const Work& w : work_) {
            rlSetUniformMatrix(drawModel_, placed_[w.copy].model);
            rlEnableVertexArray(vao_);
            if (w.use >= 0) {
                render::gl::api.BindBuffer(render::gl::kIndirectBuffer, commandBuffer_);
                render::gl::api.BindBuffer(render::gl::kParameterBuffer, counterBuffer_);
                render::gl::api.MultiDrawElementsIndirectCount(
                    render::gl::kTriangles, render::gl::kUnsignedInt,
                    reinterpret_cast<const void*>(std::size_t{ kCommandBytes } * parts_ * static_cast<std::size_t>(w.use)),
                    static_cast<render::gl::GLintptr>(4) * w.use, static_cast<render::gl::GLsizei>(parts_),
                    static_cast<render::gl::GLsizei>(kCommandBytes));
                listsOfRing_[ring].push_back(static_cast<std::uint32_t>(w.use));
            } else {
                rlDrawVertexArrayElements(0, static_cast<int>(3 * tris_), nullptr);
                wholeGroups += parts_;
                wholeTris += tris_;
            }
        }
        render::gl::api.BindBuffer(render::gl::kIndirectBuffer, 0);
        render::gl::api.BindBuffer(render::gl::kParameterBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }
    groupsWholeOfRing_[ring] = wholeGroups;
    trisWholeOfRing_[ring] = wholeTris;

    // (3) The counts of this frame, copied on the GPU into the ring (read a few frames later; never waited for here).
    const int words = static_cast<int>(2 * slots_);
    rlBindShaderBuffer(counterBuffer_, 0);
    rlBindShaderBuffer(statBuffers_[ring], 1);
    rlEnableShader(copyProgram_);
    rlSetUniform(copyWords_, &words, RL_SHADER_UNIFORM_INT, 1);
    rlComputeShaderDispatch((static_cast<unsigned int>(words) + 63u) / 64u, 1, 1);
    rlDisableShader();
    render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | kBufferUpdateBit);

    // (4) The cache's update, after the frame's lookups: each copy that used an entry holds it; each answer is its key's entry.
    if (mode_ == Mode::Cache) {
        for (const Work& w : work_) {
            if (w.use >= 0) held_[w.copy] = w.use;
        }
        for (const std::size_t pi : answered_) {
            const Pair& p = pairs_[pi];
            TableSet(p.key, static_cast<std::uint32_t>(p.fresh));
        }
    }
    ++submitted_;
}

SharedBatchCache212::Live SharedBatchCache212::ReadBackLagged() {
    Live out;
    if (!loaded_ || submitted_ <= kFrameLag) return out;
    const std::uint64_t frame = submitted_ - 1 - kFrameLag;
    const std::uint32_t ring = static_cast<std::uint32_t>(frame % kRing);
    // One read of the frame's copy (the GPU finished it a few frames ago): the lists it drew and the whole draws.
    rlReadShaderBuffer(statBuffers_[ring], readWords_.data(), static_cast<unsigned int>(counterBytes_), 0);
    for (const std::uint32_t s : listsOfRing_[ring]) {
        out.groups += std::min<std::uint32_t>(readWords_[s], parts_);
        out.triangles += readWords_[slots_ + s];
    }
    out.groups += groupsWholeOfRing_[ring];
    out.triangles += trisWholeOfRing_[ring];
    return out;
}

SharedBatchCache212::Live SharedBatchCache212::SubmitWhole() {
    Live out;
    if (!loaded_) return out;
    rlDrawRenderBatchActive(); // raylib's own batch first, as in Submit
    if (kept_.empty()) return out;
    rlEnableDepthTest();
    rlEnableBackfaceCulling();
    rlEnableShader(drawProgram_);
    rlSetUniformMatrix(drawVp_, viewProj_);
    const float eye[3] = { eye_.x, eye_.y, eye_.z };
    rlSetUniform(drawEye_, eye, RL_SHADER_UNIFORM_VEC3, 1);
    rlSetUniform(drawTint_, kTint, RL_SHADER_UNIFORM_VEC3, 1);
    rlEnableVertexArray(vao_);
    for (const std::uint32_t k : kept_) {
        rlSetUniformMatrix(drawModel_, placed_[k].model);
        rlDrawVertexArrayElements(0, static_cast<int>(3 * tris_), nullptr);
    }
    rlDisableVertexArray();
    rlDisableShader();
    out.groups = static_cast<std::uint64_t>(kept_.size()) * parts_;
    out.triangles = static_cast<std::uint64_t>(kept_.size()) * tris_;
    return out;
}

std::size_t SharedBatchCache212::ExtraBytes() const noexcept { return extraBytes_; }

SharedBatchCache212::AnswerView SharedBatchCache212::AnswerAt(std::uint32_t slot) const noexcept {
    AnswerView v;
    if (slot < entries_.size()) {
        v.eye = entries_[slot].eye;
        v.fwd = entries_[slot].fwd;
        v.zone = entries_[slot].zone;
        v.key = entries_[slot].key;
    }
    return v;
}

} // namespace nosp::features
