// Idea 171's visibility cache, winning arm onion4 (see include/nosp/features/VisibilityCache171.hpp for the rule).
// Ported from winning_ideas/171_scene_visibility_caches_fixed/cpp/src/nosp_x171_scene_visibility_caches_fixed.cpp:
//   DecideOnion (the anchor search, the ring store), ConfigureArm (onion4: 4 anchors, 4 degrees), ObjectCamOf and the
//   affine helpers (the camera in the object's frame), SubmitObject (the miss dispatch, then the list's draw),
//   BuildMesh (the part table: sphere, normal cone, sin, perimeter per area), ParseNet (the network file) and
//   cull.comp (the network's cull, the shader text below). Only the winning arm is here; the winner's self-checks,
//   timing, audits and the other arms are not.
//
// Differences from the winner, and why:
//   - GL through rlgl (shaders, buffers, compute dispatch) and nosp::render::gl::api (the indirect count draw, barriers).
//     rlgl sets int and float uniforms only, so cull.comp's three uint uniforms (partCount, cmdBase, counterSlot) are
//     int here; the shader casts them back to uint. Nothing else in the shader text changed.
//   - One counter buffer and one command buffer for all objects (the winner has one pair per object): the same lists,
//     addressed by offset, so the read-back is one call.
//   - The model matrix of the draw is a uniform (the winner's mvp uniform), not an instanced attribute.
//   - Part tables are computed from the engine's grouped mesh (the same triangles in the same order, the same float
//     operations), not from the winner's Triangle list.
//   - The panel's counts are read back from a per-frame copy of the counter words, a few frames late (ReadBackLagged), not
//     per list in the frame: the per-list reads waited for the GPU about 90 times a frame. The winner's timed loop
//     reads nothing back (its drawn-list read-backs are outside the timed loop).

#include "nosp/features/VisibilityCache171.hpp"

#include "nosp/features/DataRoot.hpp"

#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <nlohmann/json.hpp>

#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iterator>
#include <span>
#include <stdexcept>

namespace nosp::features {

namespace {

constexpr const char* kManifestPath = "playground/_output/166_real_scene_harness/scene_build/scene_manifest.json";
constexpr const char* kNetworkDir = "playground/_output/149_gpu_resident_visibility/full/05_export";
constexpr std::uint32_t kCommandBytes = 20; ///< GL's DrawElementsIndirectCommand
constexpr std::uint32_t kNetHeaderBytes = 32;
constexpr std::uint32_t kGeoFeatures = 15;  ///< the network's geometry inputs (the rest are the embedding)

// The network's cull compute shader, the winner's cull.comp (the text is generated from that file; see the header note).
constexpr const char* kCullSource = R"GLSL(#version 430
// Idea 149: the one per-part pass. One thread per part; it decides keep or hide and appends a draw command.
// The tool compiles variants by #define (put after the #version line):
//   DO_FRUSTUM, DO_BACKFACE, DO_HIZ   the exact live tests (the baseline uses all three)
//   NET_ALL      a network answers all three culls (V1, and the fill of V2 and V3)
//   V4           frustum and back-face exact, occlusion from the cache; a miss asks the network or the depth pyramid
//   EMPTY_MODEL  the network returns "keep" with no arithmetic (fixed overhead of our path)
//   OUT_FLAGS    write the three test results per part (labels and self-check, never timed)
//   OUT_LOGIT    write the network logit per part (weights round trip, never timed)
//   NIN, H1, H2, EMB   network sizes (FP32 weights)
layout(local_size_x = 64) in;

struct Part {
    vec4 sphere;  // centre, radius
    vec4 cone;    // unit mean normal, cos(half angle); cos = -2: never back-face culled
    uint first;   // first index
    uint count;   // index count
    float sinA;   // sin(half angle)
    float perimPerArea;  // max perimeter / area over the triangles (1 / length); see backfaceCulled
};

layout(std430, binding = 0) readonly buffer Parts { Part parts[]; };
layout(std430, binding = 1) writeonly buffer Commands { uint cmds[]; };  // 5 uint per command
layout(std430, binding = 2) buffer Counter { uint kept[]; };
#if defined(NET_ALL) || defined(V4) || defined(OUT_LOGIT)
layout(std430, binding = 3) readonly buffer Weights { float w[]; };
layout(std430, binding = 4) readonly buffer Emb { float emb[]; };
#endif
#ifdef V4
layout(std430, binding = 5) buffer Cache { uint entry[]; };
layout(std430, binding = 6) buffer Stats { uint stats[]; };  // 0 model false culls, 1 verified, 2 stale exact, 3 net runs
#endif
#ifdef OUT_FLAGS
layout(std430, binding = 7) writeonly buffer Flags { uint flags[]; };
#endif
#ifdef OUT_LOGIT
layout(std430, binding = 8) writeonly buffer Logits { float logits[]; };
#endif

uniform int partCount;   // int in the port (rlgl sets int and float uniforms)
uniform int cmdBase;       // first command slot of this list (int in the port)
uniform int counterSlot;   // which counter word (int in the port)
uniform int triSlot;       // which triangle word: the counter buffer's second half (port: the panel's triangle sum)
uniform mat4 view;
uniform vec4 planes[6];    // inward unit planes of the frustum
uniform vec3 eye;
uniform vec3 fwd;          // unit view direction
uniform vec3 rig;          // rig centre of the mesh
uniform float unit;        // unit radius of the mesh
uniform vec4 proj;         // P00, P11, near, far
uniform sampler2D hiz;     // farthest depth per texel, level 0 = hizSize
uniform vec2 hizSize;
uniform int hizTop;        // last level
uniform float zcut;        // hide when the logit is below this
uniform float bfMargin;    // 1 / (256 f): the rasterizer's snapping margin, f the focal length in pixels
uniform uint cacheBase;    // first cache entry of the zone slot
uniform uint keyTag;       // 13-bit tag of the zone key, never 0
uniform uint v4Flags;      // 1: a miss asks the network (else the pyramid), 2: verify frame
uniform uint frameIdx;
uniform uint verifyMod;    // verify parts with hash % verifyMod == 0
uniform uint fallbackLimit;

bool frustumPass(vec3 c, float r) {
    for (int k = 0; k < 6; ++k) {
        if (dot(planes[k].xyz, c) + planes[k].w < -r) return false;
    }
    return true;
}

// True when every triangle of the part faces away by more than the rasterizer's snapping error: all normals within
// the cone, all points within the sphere, and n.(x - eye) > bfMargin * perimPerArea * |x - eye|^2 for every x.
bool backfaceCulled(Part p) {
    if (p.cone.w < -1.5) return false;
    vec3 d = p.sphere.xyz - eye;
    float len = length(d);
    if (len <= p.sphere.w) return false;
    float ct = dot(d, p.cone.xyz) / len;
    if (ct <= p.sinA) return false;
    float st = sqrt(max(1.0 - ct * ct, 0.0));
    float least = len * (ct * p.cone.w - st * p.sinA) - p.sphere.w;
    float far = len + p.sphere.w;
    return least > bfMargin * p.perimPerArea * far * far;
}

// Sphere against the depth pyramid. True = may be visible (conservative).
bool hizVisible(vec3 c, float r) {
    vec3 cv = (view * vec4(c, 1.0)).xyz;
    vec3 q = vec3(cv.x, cv.y, -cv.z);  // z forward
    float zn = q.z - r;
    if (zn <= proj.z) return true;
    vec3 cr = q * r;
    float czr2 = q.z * q.z - r * r;
    float vx = sqrt(q.x * q.x + czr2);
    float minx = (vx * q.x - cr.z) / (vx * q.z + cr.x);
    float maxx = (vx * q.x + cr.z) / (vx * q.z - cr.x);
    float vy = sqrt(q.y * q.y + czr2);
    float miny = (vy * q.y - cr.z) / (vy * q.z + cr.y);
    float maxy = (vy * q.y + cr.z) / (vy * q.z - cr.y);
    vec2 lo = clamp(vec2(minx * proj.x, miny * proj.y) * 0.5 + 0.5, 0.0, 1.0) * hizSize;
    vec2 hi = clamp(vec2(maxx * proj.x, maxy * proj.y) * 0.5 + 0.5, 0.0, 1.0) * hizSize;
    float span = max(hi.x - lo.x, hi.y - lo.y);
    int level = int(ceil(log2(max(span, 1.0))));
    if (level > hizTop) return true;
    ivec2 top = ivec2(hizSize) / (1 << level) - 1;
    ivec2 a = clamp(ivec2(lo) >> level, ivec2(0), top);
    ivec2 b = clamp(ivec2(hi) >> level, ivec2(0), top);
    float far = max(max(texelFetch(hiz, a, level).r, texelFetch(hiz, ivec2(b.x, a.y), level).r),
                    max(texelFetch(hiz, ivec2(a.x, b.y), level).r, texelFetch(hiz, b, level).r));
    float n = proj.z;
    float f = proj.w;
    float depth = 0.5 * ((f + n) / (f - n) - 2.0 * f * n / ((f - n) * zn)) + 0.5;
    return depth <= far;
}

#if defined(NET_ALL) || defined(V4) || defined(OUT_LOGIT)
// The network: NIN inputs -> H1 -> H2 -> 1 logit of "visible". Weights: W1, b1, W2, b2, W3, b3 (row major).
float netLogit(uint i, Part p) {
#ifdef EMPTY_MODEL
    return 1.0e9;
#else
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
#endif
}
#endif

uint hashPart(uint i, uint f) {
    uint h = i * 2654435761u ^ (f * 2246822519u);
    h ^= h >> 15;
    h *= 2246822519u;
    h ^= h >> 13;
    return h;
}

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= uint(partCount)) return;
    Part p = parts[i];
    bool keep = true;

#ifdef OUT_FLAGS
    uint bits = 0u;
    if (frustumPass(p.sphere.xyz, p.sphere.w)) bits |= 1u;
    if (!backfaceCulled(p)) bits |= 2u;
    if (hizVisible(p.sphere.xyz, p.sphere.w)) bits |= 4u;
    flags[i] = bits;
    keep = bits == 7u;
#elif defined(OUT_LOGIT)
    logits[i] = netLogit(i, p);
#elif defined(NET_ALL)
    keep = netLogit(i, p) >= zcut;
#elif defined(V4)
    bool geo = frustumPass(p.sphere.xyz, p.sphere.w) && !backfaceCulled(p);
    uint e = entry[cacheBase + i];
    uint verdict = e & 3u;       // 0 unknown, 1 hidden, 2 visible
    bool exact = (e & 4u) != 0u; // the verdict came from the depth pyramid
    bool write = false;
    uint conf = (e >> 3u) & 255u;
    if ((e >> 19u) != keyTag) {  // miss: another zone or never filled
        write = true;
        if (!geo) {
            verdict = 0u; exact = false; conf = 0u;
        } else if ((v4Flags & 1u) != 0u) {
            float z = netLogit(i, p);
            verdict = z < zcut ? 1u : 2u;
            exact = false;
            conf = uint(clamp(abs(z - zcut) * 32.0, 0.0, 254.0));
        } else {
            verdict = hizVisible(p.sphere.xyz, p.sphere.w) ? 2u : 1u;
            exact = true; conf = 255u;
        }
    }
    if ((v4Flags & 2u) != 0u && geo && hashPart(i, frameIdx) % verifyMod == 0u) {
        bool vis = hizVisible(p.sphere.xyz, p.sphere.w);
        if (verdict == 1u && vis) {
            if (exact) atomicAdd(stats[2], 1u); else atomicAdd(stats[0], 1u);
        }
        atomicAdd(stats[1], 1u);
        verdict = vis ? 2u : 1u;
        exact = true; conf = 255u; write = true;
    }
    if (write) entry[cacheBase + i] = verdict | (exact ? 4u : 0u) | (conf << 3u) | ((frameIdx & 255u) << 11u) | (keyTag << 19u);
    // Fallback: after too many model false culls, a hidden verdict of the model is not trusted.
    if (verdict == 1u && !exact && stats[0] > fallbackLimit) verdict = 2u;
    keep = geo && verdict != 1u;
#else
#ifdef DO_FRUSTUM
    keep = frustumPass(p.sphere.xyz, p.sphere.w);
#endif
#ifdef DO_BACKFACE
    keep = keep && !backfaceCulled(p);
#endif
#ifdef DO_HIZ
    keep = keep && hizVisible(p.sphere.xyz, p.sphere.w);
#endif
#endif

    if (keep) {
        uint o = 5u * (uint(cmdBase) + atomicAdd(kept[uint(counterSlot)], 1u));
        cmds[o] = p.count;
        cmds[o + 1u] = 1u;
        cmds[o + 2u] = p.first;
        cmds[o + 3u] = 0u;
        cmds[o + 4u] = i;  // base instance = part id (read by the hole audit only)
        atomicAdd(kept[uint(triSlot)], p.count / 3u);  // port: the list's triangles, for the panel (not in the winner)
    }
}
)GLSL";

// Port only: copies the counter buffer (group counts, then triangle sums) into one ring slot of the panel's counts.
// The copy is GPU work; the CPU reads a slot a few frames later, so no read waits for the frame it belongs to.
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

// The network's pins: sha256 of seed 1337's file per mesh (the winner's configs/scene_visibility_caches_fixed.json).
struct NetworkPin {
    const char* mesh;
    const char* sha256;
};
constexpr NetworkPin kNetworkPins[] = {
    { "T100k_1", "bff7b456987e3089dbb6f3f61e0fc7a9aca9a414a14c7074b4d3cf6ad7ba8c35" },
    { "T100k_2", "2f14b41553c7104e6a9dbdb235cbf7ebbc38bed9557888dd9dbc68ef6380b07f" },
    { "T100k_3", "ea6e5ee71e44997465fd40b83ccd36905b0358510e0ce4139640a2b3eb713d4c" },
    { "T250k_1", "08b09b5c035ed3068f2ce07652f1ecc76ac2986f2b7766f5ee6286f47362f44e" },
    { "T250k_2", "9c11e7a41bb13ba6d9042de20c368767b98caff3640a0ecd3594a175332f482c" },
    { "T250k_3", "09ddf5cab9074ef4c1ebe28278d6e16fce052d04ea33d93d699f975e4b37f14d" },
    { "T500k_1", "e382d02f6968095580505fcb2908b603d1ae62ceea45473de694d9fe68c7d31f" },
    { "T500k_2", "df20cbc1ad1108cb785c093f610feca827c5aadc5f5150c9c881cb0b82df65f1" },
    { "T500k_3", "3f9c41a380cddbef2bef6774f0c5a6d1e7dd248d50b6f2872d3d92caed928862" },
};

// The draw of a list: lambert with the plain pipeline's fixed light and flat normals (the same picture as the baseline).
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

// The debug view's shaders (DrawDebugLists): one colour per draw from uColor; no light.
constexpr const char* kDebugVertex = R"GLSL(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
uniform mat4 uModel;
void main() {
    gl_Position = uVp * uModel * vec4(aPos, 1.0);
}
)GLSL";

constexpr const char* kDebugFragment = R"GLSL(#version 430
uniform vec4 uColor;
out vec4 fragColor;
void main() {
    fragColor = uColor;
}
)GLSL";

// One tint per mesh (nine meshes; repeats past nine), as the plain pipeline.
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

// ---- vectors and affine transforms: the winner's operations, in the winner's order -------------------------------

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

/// Rotation rows and translation of an object's transform (the winner's Affine).
struct Affine {
    float r[3][3] = {};
    V3 t;
};

/// From the column-major 16 floats of the model (MatrixToFloatV, the GL order): translation in 12..14.
Affine AffineFromColumnMajor(const float* m) {
    Affine a;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) a.r[i][j] = m[j * 4 + i];
    a.t = { m[12], m[13], m[14] };
    return a;
}

/// A world point to the object's frame: R^T (p - t).
V3 ToObjectPoint(const Affine& a, V3 p) {
    const V3 d = p - a.t;
    return { a.r[0][0] * d.x + a.r[1][0] * d.y + a.r[2][0] * d.z,
             a.r[0][1] * d.x + a.r[1][1] * d.y + a.r[2][1] * d.z,
             a.r[0][2] * d.x + a.r[1][2] * d.y + a.r[2][2] * d.z };
}

/// The cache zone of onion4 (the winner's InsideBall with zoneDeg 4 and 2 shells per octave): the stored eye's answer
/// holds while the eye stays within half a zone of its direction and within half a distance shell, about \p rig.
bool InsideBall(V3 eye, V3 stored, V3 rig) {
    const V3 a = eye - rig, b = stored - rig;
    const float la = std::max(Len(a), 1.0e-12f), lb = std::max(Len(b), 1.0e-12f);
    const float cosang = std::clamp(Dot(a, b) / (la * lb), -1.0f, 1.0f);
    const float ang = std::acos(cosang) * 180.0f / 3.14159265358979f;
    return ang <= 0.5f * VisibilityCache171::kZoneDeg &&
           std::fabs(std::log2(la / lb)) <= 0.5f / VisibilityCache171::kShellsPerOctave;
}

// ---- the parts of a mesh (the winner's BuildMesh, per group) ----------------------------------------------------

struct PartGpu { // std430 layout of cull.comp's Part: 48 bytes
    float sphere[4] = {};
    float cone[4] = {};
    std::uint32_t first = 0;
    std::uint32_t count = 0;
    float sinA = 0;
    float perimPerArea = 0;
};

/// Sphere, normal cone, sin of the half angle and perimeter per area of every group (triangles in group order).
std::vector<PartGpu> ComputeParts(const scene::GroupedMesh& g) {
    std::vector<PartGpu> parts(g.groupCount.size());
    const auto vertex = [&g](std::uint32_t id) { return V3{ g.positions[3 * id], g.positions[3 * id + 1], g.positions[3 * id + 2] }; };
    for (std::size_t gi = 0; gi < parts.size(); ++gi) {
        PartGpu& p = parts[gi];
        const std::uint32_t first = g.groupFirst[gi];
        const std::uint32_t triangles = g.groupCount[gi] / 3;
        p.first = first;
        p.count = g.groupCount[gi];
        V3 blo{ 1e30f, 1e30f, 1e30f }, bhi{ -1e30f, -1e30f, -1e30f }, mean{};
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const V3 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                     v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const V3& v : { v0, v1, v2 }) {
                blo = { std::min(blo.x, v.x), std::min(blo.y, v.y), std::min(blo.z, v.z) };
                bhi = { std::max(bhi.x, v.x), std::max(bhi.y, v.y), std::max(bhi.z, v.z) };
            }
            mean = mean + Cross(v1 - v0, v2 - v0); // area weighted
        }
        const V3 c = (blo + bhi) * 0.5f;
        float r = 0;
        float minCos = 1.0f;
        float perimPerArea = 0.0f; // the largest perimeter / area: a thin triangle is seen with snapping error
        bool sliver = false;       // a zero-area triangle has no normal and no screen facing: never culled
        const bool flat = Len(mean) <= 0.0f;
        const V3 axis = Norm(mean);
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const V3 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                     v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const V3& v : { v0, v1, v2 }) r = std::max(r, Len(v - c));
            const V3 n = Cross(v1 - v0, v2 - v0);
            const float twiceArea = Len(n);
            if (twiceArea > 0.0f) {
                minCos = std::min(minCos, Dot(Norm(n), axis));
                const float perimeter = Len(v1 - v0) + Len(v2 - v1) + Len(v0 - v2);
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
    return parts;
}

// ---- the network file (idea 149's X149NET1, FP32) --------------------------------------------------------------

struct Network {
    std::uint32_t nIn = 0, h1 = 0, h2 = 0, emb = 0, parts = 0;
    float hideThreshold = 0.98f;
    std::vector<float> w, e;
};

std::vector<std::uint8_t> ReadFileBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::vector<std::uint8_t>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

/// "X149NET1", uint32 nIn, h1, h2, emb, parts, float32 hideThreshold, then float32 W1 (h1 x nIn), b1, W2 (h2 x h1), b2,
/// W3 (h2), b3, then the embedding (parts x emb). The winner's ParseNet, with the same checks.
Network ParseNetwork(const std::vector<std::uint8_t>& bytes, const std::string& what) {
    Network n;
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

std::string MeshName(const std::string& path) {
    const std::size_t slash = path.find_last_of('/');
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    const std::size_t dot = name.rfind(".obj");
    if (dot != std::string::npos) name.resize(dot);
    return name;
}

} // namespace

// ---- the private types -----------------------------------------------------------------------------------------

struct VisibilityCache171::CullProgram {
    unsigned int id = 0;
    int partCount = -1, cmdBase = -1, counterSlot = -1, triSlot = -1, eye = -1, fwd = -1, rig = -1, unit = -1, zcut = -1;
};

struct VisibilityCache171::Mesh {
    std::string name;
    std::uint32_t parts = 0;
    unsigned int vao = 0, positions = 0, indices = 0;   // the draw
    unsigned int partTable = 0, weights = 0, embeddings = 0; // the network's cull (read only)
    std::size_t partBytes = 0, weightBytes = 0, embeddingBytes = 0; // their sizes as allocated
    V3 rig;
    float unit = 1.0f;
    float zcut = 0.0f;
    const CullProgram* cull = nullptr;
};

struct VisibilityCache171::Object {
    std::uint32_t mesh = 0;
    Affine tf;
    std::array<V3, kAnchors> anchorEye{};
    std::array<std::uint8_t, kAnchors> anchorFull{};
    std::uint32_t ringNext = 0;
    std::uint32_t listBase = 0;    ///< first command of slot 0 (slots follow, each `parts` commands)
    std::uint32_t counterBase = 0; ///< first counter word (slot 0)
    V3 eye, fwd;                   ///< this frame's camera in the object's frame (kept objects only)
};

VisibilityCache171::VisibilityCache171() = default;

VisibilityCache171::~VisibilityCache171() { Unload(); }

void VisibilityCache171::Clear() {
    for (auto& m : meshes_) {
        if (m->partTable != 0) rlUnloadShaderBuffer(m->partTable);
        if (m->weights != 0) rlUnloadShaderBuffer(m->weights);
        if (m->embeddings != 0) rlUnloadShaderBuffer(m->embeddings);
        if (m->indices != 0) rlUnloadVertexBuffer(m->indices);
        if (m->positions != 0) rlUnloadVertexBuffer(m->positions);
        if (m->vao != 0) rlUnloadVertexArray(m->vao);
    }
    for (auto& p : cullPrograms_) {
        if (p.second->id != 0) rlUnloadShaderProgram(p.second->id);
    }
    if (drawProgram_ != 0) rlUnloadShaderProgram(drawProgram_);
    if (debugProgram_ != 0) rlUnloadShaderProgram(debugProgram_);
    if (copyProgram_ != 0) rlUnloadShaderProgram(copyProgram_);
    if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
    if (counterBuffer_ != 0) rlUnloadShaderBuffer(counterBuffer_);
    for (unsigned int& b : statBuffers_) {
        if (b != 0) rlUnloadShaderBuffer(b);
        b = 0;
    }
    for (auto& list : ringLists_) list.clear();
    submitted_ = 0;
    triBase_ = 0;
    copyProgram_ = 0;
    copyWords_ = -1;
    meshes_.clear();
    objects_.clear();
    placed_.clear();
    kept_.clear();
    decisions_.clear();
    cullPrograms_.clear();
    counters_.clear();
    counterBuffer_ = commandBuffer_ = drawProgram_ = 0;
    counterBytes_ = commandBytes_ = 0;
    drawVp_ = drawModel_ = drawTint_ = drawEye_ = -1;
    debugProgram_ = 0;
    debugVp_ = debugModel_ = debugColour_ = -1;
    loaded_ = false;
}

void VisibilityCache171::Unload() { Clear(); }

std::size_t VisibilityCache171::ExtraBytes() const noexcept {
    std::size_t bytes = commandBytes_ + counterBytes_ * (1 + kRing); // the counters and their ring of copies
    for (const auto& m : meshes_) bytes += m->partBytes + m->weightBytes + m->embeddingBytes;
    bytes += objects_.size() * (sizeof(Object) + sizeof(std::unique_ptr<Object>));
    bytes += counters_.capacity() * sizeof(std::uint32_t);
    bytes += decisions_.capacity() * sizeof(Decision);
    bytes += kept_.capacity() * sizeof(std::uint32_t);
    return bytes;
}

/// The cull program for one set of network sizes: cull.comp with the defines after its #version line; compiled once.
const VisibilityCache171::CullProgram* VisibilityCache171::CullFor(const std::string& defines, std::string& error) {
    const auto found = cullPrograms_.find(defines);
    if (found != cullPrograms_.end()) return found->second.get();
    std::string text = kCullSource;
    text.insert(text.find('\n') + 1, defines);
    const unsigned int shader = rlLoadShader(text.c_str(), RL_COMPUTE_SHADER);
    const unsigned int program = shader != 0 ? rlLoadShaderProgramCompute(shader) : 0;
    if (program == 0) {
        error = "the network's cull shader failed to build (see the log above; defines: " + defines + ")";
        return nullptr;
    }
    auto p = std::make_unique<CullProgram>();
    p->id = program;
    p->partCount = rlGetLocationUniform(program, "partCount");
    p->cmdBase = rlGetLocationUniform(program, "cmdBase");
    p->counterSlot = rlGetLocationUniform(program, "counterSlot");
    p->triSlot = rlGetLocationUniform(program, "triSlot");
    p->eye = rlGetLocationUniform(program, "eye");
    p->fwd = rlGetLocationUniform(program, "fwd");
    p->rig = rlGetLocationUniform(program, "rig");
    p->unit = rlGetLocationUniform(program, "unit");
    p->zcut = rlGetLocationUniform(program, "zcut");
    const CullProgram* raw = p.get();
    cullPrograms_.emplace(defines, std::move(p));
    return raw;
}

bool VisibilityCache171::Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) {
    Unload();
    try {
        if (!render::gl::api.loaded) throw std::runtime_error("the OpenGL 4.3 helpers are not loaded (gl::Load)");
        if (scene.meshes.empty() || scene.file.objects.empty()) throw std::runtime_error("the scene has no meshes or no objects");
        if (scene.file.meshSha256.size() != scene.meshes.size()) throw std::runtime_error("the scene file's mesh list is incomplete");
        const std::size_t meshCount = scene.meshes.size();

        // The rig centre and unit radius of each mesh: the scene manifest of idea 166 (read only).
        // A session (interactive mode) carries its own manifest, scene/scene_manifest.json, with the sha256 of its network per mesh.
        const bool session = dataroot::ActiveFor("171");
        const std::string manifestRel = dataroot::ResolveIdeaPath("171", "scene/scene_manifest.json", kManifestPath);
        const std::string manifestPath = render::ResolveAssetPath(manifestRel);
        if (manifestPath.empty()) throw std::runtime_error(std::string("scene manifest missing: ") + manifestRel);
        std::ifstream manifestIn(manifestPath);
        if (!manifestIn) throw std::runtime_error("cannot read " + manifestPath);
        const nlohmann::json pool = nlohmann::json::parse(manifestIn).at("pool");

        // Idea 149's networks for seed kSeed: one per mesh, pinned by sha256 and checked against the scene.
        std::vector<Network> networks(meshCount);
        for (std::size_t k = 0; k < meshCount; ++k) {
            const std::string name = MeshName(scene.meshes[k].path);
            if (progress) progress("network " + name, 0.5f * static_cast<float>(k) / static_cast<float>(meshCount));
            std::string pinSha, rel;
            if (session) {
                const auto entry = pool.find(name);
                if (entry == pool.end() || !entry->contains("network_sha256")) {
                    throw std::runtime_error("the session's scene manifest has no network sha256 for mesh " + name);
                }
                pinSha = entry->at("network_sha256").get<std::string>();
                rel = dataroot::ResolveIdeaPath("171", "05_export/" + dataroot::ActiveSession().meshName + "/seed" +
                                                           std::to_string(kSeed) + "_all.x149net");
            } else {
                const NetworkPin* pin = nullptr;
                for (const NetworkPin& candidate : kNetworkPins) {
                    if (name == candidate.mesh) pin = &candidate;
                }
                if (pin == nullptr) throw std::runtime_error("no pinned network for mesh " + name);
                pinSha = pin->sha256;
                rel = std::string(kNetworkDir) + "/" + name + "/seed" + std::to_string(kSeed) + "_all.x149net";
            }
            const std::string path = render::ResolveAssetPath(rel);
            if (path.empty()) throw std::runtime_error("network file missing: " + rel + " (idea 149's export, untracked)");
            const std::vector<std::uint8_t> bytes = ReadFileBytes(path);
            const std::string got = spatial::ComputeSha256Hex(std::span<const std::uint8_t>(bytes));
            if (got != pinSha) throw std::runtime_error("network " + rel + " sha256 " + got + " differs from the pin");
            networks[k] = ParseNetwork(bytes, rel);
            if (networks[k].parts != scene.meshes[k].groupCount) {
                throw std::runtime_error("network " + rel + " was made for another part count");
            }
        }

        // The meshes: vertex and index buffers, part table, network, rig and unit; one cull program per network size.
        for (std::size_t k = 0; k < meshCount; ++k) {
            const scene::SceneMesh& sm = scene.meshes[k];
            const std::string name = MeshName(sm.path);
            if (progress) progress("mesh " + name, 0.5f + 0.5f * static_cast<float>(k) / static_cast<float>(meshCount));
            const std::string& sha = scene.file.meshSha256[k];
            const auto entry = pool.find(name);
            if (entry == pool.end()) throw std::runtime_error("the scene manifest has no entry for mesh " + name);
            if (entry->at("sha256").get<std::string>() != sha) throw std::runtime_error("the manifest's sha256 of " + name + " differs from the scene's");
            const auto rig = entry->at("rig_centre").get<std::array<float, 3>>();

            auto m = std::make_unique<Mesh>();
            m->name = name;
            m->parts = static_cast<std::uint32_t>(sm.groupCount);
            m->rig = { rig[0], rig[1], rig[2] };
            m->unit = entry->at("unit_radius").get<float>();
            const Network& net = networks[k];
            m->zcut = Zcut(net.hideThreshold);

            const std::vector<PartGpu> table = ComputeParts(sm.grouped);
            m->partBytes = table.size() * sizeof(PartGpu);
            m->weightBytes = net.w.size() * sizeof(float);
            m->embeddingBytes = net.e.size() * sizeof(float);
            m->partTable = rlLoadShaderBuffer(static_cast<unsigned int>(m->partBytes), table.data(), RL_STATIC_DRAW);
            m->weights = rlLoadShaderBuffer(static_cast<unsigned int>(m->weightBytes), net.w.data(), RL_STATIC_DRAW);
            m->embeddings = rlLoadShaderBuffer(static_cast<unsigned int>(m->embeddingBytes), net.e.data(), RL_STATIC_DRAW);

            m->vao = rlLoadVertexArray();
            rlEnableVertexArray(m->vao);
            m->positions = rlLoadVertexBuffer(sm.grouped.positions.data(), static_cast<int>(sm.grouped.positions.size() * sizeof(float)), false);
            rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
            rlEnableVertexAttribute(0);
            m->indices = rlLoadVertexBufferElement(sm.grouped.indices.data(), static_cast<int>(sm.grouped.indices.size() * sizeof(std::uint32_t)), false);
            rlDisableVertexArray();
            render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

            if (m->partTable == 0 || m->weights == 0 || m->embeddings == 0 || m->vao == 0 || m->positions == 0 || m->indices == 0) {
                throw std::runtime_error("GPU buffer creation failed for mesh " + name);
            }
            const std::string defines = "#define NET_ALL\n#define NIN " + std::to_string(net.nIn) + "\n#define H1 " +
                                        std::to_string(net.h1) + "\n#define H2 " + std::to_string(net.h2) + "\n#define EMB " +
                                        std::to_string(std::max<std::uint32_t>(net.emb, 1u)) + "\n";
            m->cull = CullFor(defines, error);
            if (m->cull == nullptr) throw std::runtime_error(error);
            meshes_.push_back(std::move(m));
        }

        // The draw program (the plain pipeline's shading, the model as a uniform).
        drawProgram_ = rlLoadShaderProgram(kDrawVertex, kDrawFragment);
        if (drawProgram_ == 0 || drawProgram_ == rlGetShaderIdDefault()) {
            drawProgram_ = 0;
            throw std::runtime_error("the list draw shader failed to build (see the log above)");
        }
        drawVp_ = rlGetLocationUniform(drawProgram_, "uVp");
        drawModel_ = rlGetLocationUniform(drawProgram_, "uModel");
        drawTint_ = rlGetLocationUniform(drawProgram_, "uTint");
        drawEye_ = rlGetLocationUniform(drawProgram_, "uEye");

        // The objects: each with its transform and empty caches; their lists in one command buffer, counters in one.
        if (progress) progress("object caches", 1.0f);
        placed_ = scene.file.objects;
        std::uint32_t commands = 0;
        for (std::size_t k = 0; k < placed_.size(); ++k) {
            const scene::SceneObject& so = placed_[k];
            if (so.mesh >= meshes_.size()) throw std::runtime_error("object " + std::to_string(k) + " names a mesh that is not in the scene");
            auto o = std::make_unique<Object>();
            o->mesh = so.mesh;
            const float16 model = MatrixToFloatV(so.model); // column-major
            o->tf = AffineFromColumnMajor(model.v);
            o->listBase = commands;
            o->counterBase = static_cast<std::uint32_t>(k) * kAnchors;
            commands += kAnchors * meshes_[so.mesh]->parts;
            objects_.push_back(std::move(o));
        }
        decisions_.assign(objects_.size(), Decision{});
        kept_.reserve(objects_.size());
        // Counter words: the kept parts of each (object, slot) list, then its triangles (the second half, triBase_ on).
        triBase_ = static_cast<std::uint32_t>(objects_.size() * kAnchors);
        counters_.assign(std::size_t{ triBase_ } * 2, 0u);
        commandBytes_ = std::size_t{ commands } * kCommandBytes;
        counterBytes_ = counters_.size() * sizeof(std::uint32_t);
        commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(commandBytes_), nullptr, RL_DYNAMIC_DRAW);
        counterBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes_), nullptr, RL_DYNAMIC_DRAW);
        for (unsigned int& b : statBuffers_) b = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes_), nullptr, RL_DYNAMIC_DRAW);
        if (commandBuffer_ == 0 || counterBuffer_ == 0 || statBuffers_[0] == 0 || statBuffers_[kRing - 1] == 0) {
            throw std::runtime_error("GPU buffer creation failed for the object caches");
        }
        copyProgram_ = rlLoadShaderProgramCompute(rlLoadShader(kCopySource, RL_COMPUTE_SHADER));
        if (copyProgram_ == 0) throw std::runtime_error("the counter copy shader failed to build (see the log above)");
        copyWords_ = rlGetLocationUniform(copyProgram_, "words");
        for (auto& list : ringLists_) list.reserve(objects_.size());
        loaded_ = true;
        std::printf("[NOSP] 171 extra memory: %.1f MB\n", static_cast<double>(ExtraBytes()) / (1024.0 * 1024.0));
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Clear();
        return false;
    }
}

void VisibilityCache171::ResetCaches() {
    for (auto& o : objects_) {
        o->anchorFull.fill(0);
        o->ringNext = 0;
    }
}

void VisibilityCache171::Decide(const Camera3D& camera, float aspect) {
    if (!loaded_) return;
    viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
    eye_ = camera.position;
    PlainPipeline::KeepObjects(placed_, render::FrustumFromViewProjection(viewProj_), kept_);

    const V3 eyeWorld = FromRaylib(camera.position);
    const V3 targetWorld = FromRaylib(camera.target);
    for (const std::uint32_t k : kept_) {
        Object& o = *objects_[k];
        const Mesh& m = *meshes_[o.mesh];
        // The camera in the object's own frame (the winner's ObjectCamOf, and its forward direction).
        o.eye = ToObjectPoint(o.tf, eyeWorld);
        const V3 targetObject = ToObjectPoint(o.tf, targetWorld);
        o.fwd = Norm(targetObject - o.eye);

        // The onion decision (the winner's DecideOnion): the first anchor whose zone holds the eye answers; a miss stores
        // the eye in the ring's next slot and asks the network.
        int hit = -1;
        for (std::uint32_t s = 0; s < kAnchors && hit < 0; ++s) {
            if (o.anchorFull[s] != 0 && InsideBall(o.eye, o.anchorEye[s], m.rig)) hit = static_cast<int>(s);
        }
        Decision d;
        if (hit < 0) {
            const std::uint32_t slot = o.ringNext;
            o.ringNext = (o.ringNext + 1) % kAnchors;
            o.anchorEye[slot] = o.eye;
            o.anchorFull[slot] = 1;
            d.miss = true;
            d.slot = slot;
        } else {
            d.slot = static_cast<std::uint32_t>(hit);
        }
        decisions_[k] = d;
    }
}

void VisibilityCache171::DispatchNetwork(const Object& o, const Mesh& m, std::uint32_t slot) {
    const CullProgram& p = *m.cull;
    const std::uint32_t counter = o.counterBase + slot;
    const std::uint32_t zero = 0;
    rlUpdateShaderBuffer(counterBuffer_, &zero, sizeof zero, 4 * counter);
    rlUpdateShaderBuffer(counterBuffer_, &zero, sizeof zero, 4 * (triBase_ + counter));
    rlBindShaderBuffer(commandBuffer_, 1);
    rlBindShaderBuffer(counterBuffer_, 2);
    rlBindShaderBuffer(m.partTable, 0);
    rlBindShaderBuffer(m.weights, 3);
    rlBindShaderBuffer(m.embeddings, 4);
    rlEnableShader(p.id);
    const int parts = static_cast<int>(m.parts);
    const int cmdBase = static_cast<int>(o.listBase + slot * m.parts);
    const int counterSlot = static_cast<int>(counter);
    const int triSlot = static_cast<int>(triBase_ + counter);
    rlSetUniform(p.partCount, &parts, RL_SHADER_UNIFORM_INT, 1);
    rlSetUniform(p.cmdBase, &cmdBase, RL_SHADER_UNIFORM_INT, 1);
    rlSetUniform(p.counterSlot, &counterSlot, RL_SHADER_UNIFORM_INT, 1);
    rlSetUniform(p.triSlot, &triSlot, RL_SHADER_UNIFORM_INT, 1);
    const float eye[3] = { o.eye.x, o.eye.y, o.eye.z };
    const float fwd[3] = { o.fwd.x, o.fwd.y, o.fwd.z };
    const float rig[3] = { m.rig.x, m.rig.y, m.rig.z };
    rlSetUniform(p.eye, eye, RL_SHADER_UNIFORM_VEC3, 1);
    rlSetUniform(p.fwd, fwd, RL_SHADER_UNIFORM_VEC3, 1);
    rlSetUniform(p.rig, rig, RL_SHADER_UNIFORM_VEC3, 1);
    rlSetUniform(p.unit, &m.unit, RL_SHADER_UNIFORM_FLOAT, 1);
    rlSetUniform(p.zcut, &m.zcut, RL_SHADER_UNIFORM_FLOAT, 1);
    rlComputeShaderDispatch((m.parts + 63) / 64, 1, 1);
}

void VisibilityCache171::CopyCountersToRing(std::uint32_t slot) {
    const int words = static_cast<int>(counters_.size());
    rlBindShaderBuffer(counterBuffer_, 0);
    rlBindShaderBuffer(statBuffers_[slot], 1);
    rlEnableShader(copyProgram_);
    rlSetUniform(copyWords_, &words, RL_SHADER_UNIFORM_INT, 1);
    rlComputeShaderDispatch((static_cast<unsigned int>(words) + 63u) / 64u, 1, 1);
    rlDisableShader();
    // Storage writes of the copy must be visible to the buffer reads of ReadFrame (GL_BUFFER_UPDATE_BARRIER_BIT).
    render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | 0x00000200u);
}

void VisibilityCache171::Submit() {
    const DrawProgram own{ drawProgram_, drawVp_, drawModel_ };
    const float eye[3] = { eye_.x, eye_.y, eye_.z };
    SubmitWith(
        own,
        [this, eye] { rlSetUniform(drawEye_, eye, RL_SHADER_UNIFORM_VEC3, 1); },
        [this](std::uint32_t k) { rlSetUniform(drawTint_, kTints[objects_[k]->mesh % 9], RL_SHADER_UNIFORM_VEC3, 1); });
}

void VisibilityCache171::SubmitWith(const DrawProgram& program, const DrawHook& bind, const ObjectHook& perObject) {
    if (!loaded_) return;
    rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
    bool network = false;
    for (const std::uint32_t k : kept_) {
        if (!decisions_[k].miss) continue;
        const Object& o = *objects_[k];
        DispatchNetwork(o, *meshes_[o.mesh], decisions_[k].slot);
        network = true;
    }
    if (network) render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);

    // This frame's lists (counter word and part count of each kept object), kept for the counts read back later.
    const std::uint32_t slot = static_cast<std::uint32_t>(submitted_ % kRing);
    std::vector<ListRef>& lists = ringLists_[slot];
    lists.clear();
    for (const std::uint32_t k : kept_) {
        const Object& o = *objects_[k];
        lists.push_back(ListRef{ o.counterBase + decisions_[k].slot, meshes_[o.mesh]->parts });
    }

    if (!kept_.empty()) {
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program.program);
        rlSetUniformMatrix(program.viewProj, viewProj_);
        if (bind) bind();
        DrawLists(program.model, perObject);
        rlDisableVertexArray();
        rlDisableShader();
    }
    CopyCountersToRing(slot);
    ++submitted_;
}

void VisibilityCache171::DrawLists(int modelLoc, const ObjectHook& perObject) {
    using namespace render::gl;
    for (const std::uint32_t k : kept_) {
        const Object& o = *objects_[k];
        const Mesh& m = *meshes_[o.mesh];
        rlSetUniformMatrix(modelLoc, placed_[k].model);
        if (perObject) perObject(k);
        rlEnableVertexArray(m.vao);
        api.BindBuffer(kIndirectBuffer, commandBuffer_);
        api.BindBuffer(kParameterBuffer, counterBuffer_);
        const std::uint32_t listSlot = decisions_[k].slot;
        const std::size_t firstCommand = o.listBase + std::size_t{ listSlot } * m.parts;
        api.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ kCommandBytes } * firstCommand),
                                           static_cast<GLintptr>(4) * (o.counterBase + listSlot), static_cast<GLsizei>(m.parts),
                                           static_cast<GLsizei>(kCommandBytes));
    }
    api.BindBuffer(kIndirectBuffer, 0);
    api.BindBuffer(kParameterBuffer, 0);
}

bool VisibilityCache171::EnsureDebugProgram() {
    if (debugProgram_ != 0) return true;
    debugProgram_ = rlLoadShaderProgram(kDebugVertex, kDebugFragment);
    if (debugProgram_ == 0 || debugProgram_ == rlGetShaderIdDefault()) {
        debugProgram_ = 0;
        return false;
    }
    debugVp_ = rlGetLocationUniform(debugProgram_, "uVp");
    debugModel_ = rlGetLocationUniform(debugProgram_, "uModel");
    debugColour_ = rlGetLocationUniform(debugProgram_, "uColor");
    return true;
}

bool VisibilityCache171::DrawDebugLists(const ColourFn& colourOf) {
    if (!loaded_ || kept_.empty() || !EnsureDebugProgram()) return false;
    rlDrawRenderBatchActive(); // the picture's own draws first
    rlEnableColorBlend();
    rlSetBlendMode(RL_BLEND_ALPHA);
    rlEnableDepthTest();
    rlDisableDepthMask();
    rlEnableBackfaceCulling();
    for (const bool wire : { false, true }) {
        rlEnableShader(debugProgram_);
        rlSetUniformMatrix(debugVp_, viewProj_);
        if (wire) rlEnableWireMode();
        DrawLists(debugModel_, [this, &colourOf, wire](std::uint32_t k) {
            const std::array<float, 4> c = colourOf(k, wire);
            rlSetUniform(debugColour_, c.data(), RL_SHADER_UNIFORM_VEC4, 1);
        });
        rlDrawRenderBatchActive();
        if (wire) rlDisableWireMode();
        rlDisableVertexArray();
        rlDisableShader();
    }
    rlEnableDepthMask();
    return true;
}

VisibilityCache171::DebugObject171 VisibilityCache171::DebugOf(std::uint32_t k) const {
    DebugObject171 d;
    const Object& o = *objects_[k];
    const Mesh& m = *meshes_[o.mesh];
    d.model = placed_[k].model;
    d.unit = m.unit;
    d.rigWorld = Vector3Transform(Vector3{ m.rig.x, m.rig.y, m.rig.z }, d.model);
    for (std::uint32_t s = 0; s < kAnchors; ++s) {
        d.anchorFull[s] = o.anchorFull[s] != 0;
        d.anchorWorld[s] = Vector3Transform(Vector3{ o.anchorEye[s].x, o.anchorEye[s].y, o.anchorEye[s].z }, d.model);
    }
    d.decision = decisions_[k];
    return d;
}

VisibilityFrameCounts VisibilityCache171::ReadFrame(std::uint64_t frame) {
    VisibilityFrameCounts c;
    if (!loaded_ || frame >= submitted_) return c;
    const std::uint32_t slot = static_cast<std::uint32_t>(frame % kRing);
    // The slot's copy: one read of a small buffer, no per-list reads. Its lists are the ones of that frame (the ring
    // keeps kRing frames, and ReadBackLagged asks for a frame that is still in the ring).
    rlReadShaderBuffer(statBuffers_[slot], counters_.data(), static_cast<unsigned int>(counterBytes_), 0);
    for (const ListRef& l : ringLists_[slot]) {
        const std::uint32_t n = std::min(counters_[l.counter], l.parts);
        if (n == 0) continue;
        c.objectsDrawn += 1;
        c.groupsDrawn += n;
        c.trianglesDrawn += counters_[triBase_ + l.counter]; // the list's triangles, summed by the cull shader
    }
    return c;
}

VisibilityFrameCounts VisibilityCache171::ReadBack() {
    if (submitted_ == 0) return {};
    return ReadFrame(submitted_ - 1); // exact: the last submitted frame (waits for it; for checks, not the timed loop)
}

VisibilityFrameCounts VisibilityCache171::ReadBackLagged() {
    if (submitted_ <= kFrameLag) return {};
    return ReadFrame(submitted_ - 1 - kFrameLag); // kLag frames back: the GPU has finished it, so the read does not wait
}

} // namespace nosp::features
