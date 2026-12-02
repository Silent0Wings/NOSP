// Winner 149 (GPU-resident visibility, V1 to V4) with its twins 160 and 165 as modes, one mesh at a time. See
// include/nosp/features/GpuVisibility149.hpp for the rule and the inputs.
//
// Ported from winning_ideas/149_gpu_resident_visibility/cpp/src/nosp_x149_gpu_visibility.cpp (the host decisions
// Decide and DecideV4, the GL submits Submit, SubmitV4, RunCull, DrawList, BuildPyramid, MakePath, CalibrateV4, the
// zone keys) and cull.comp (the shader text below), with idea 171's VisibilityCache171.cpp as the pattern of the rlgl
// calls. Differences, and why:
//   - the picture is drawn into this feature's own framebuffers and then copied to the bound one: V4 reads the last
//     frame's depth as a texture, and the bound framebuffer's depth is not one. The copy is outside the timed query.
//   - the depth pyramid is four dispatches (one per level, the max of 2 x 2 below) instead of the winner's one: the
//     same values, read by texelFetch the same way.
//   - int uniforms (rlgl sets int and float uniforms only); the shader casts them back to uint. Nothing else changed.
//   - the panel's counts are read a few frames late from a copy of the counter words (no read waits for the frame in
//     progress); the winner's timed loop reads nothing back either.
//   - the rig centre and unit radius come from idea 166's scene manifest, as idea 171 reads them (the winner's flow
//     passes the same values to its tool).
//   - the mode switch and the mesh switch (keys M and N, in the feature) reset the caches, as a new view does.
//   - a camera jump (more than half a mesh unit between two frames) is a new view: the caches start empty there, the
//     winner's cold pass per view. The winner's warm pass (the same path again, caches kept) is not replayed.
#include "nosp/features/GpuVisibility149.hpp"
#include "nosp/features/DataRoot.hpp"
#include "nosp/features/TwoLayer180.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/MeshGroups.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <nlohmann/json.hpp>

#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <map>
#include <span>
#include <sstream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace nosp::features {

namespace {

// ---- inputs and sizes (see the header) ---------------------------------------------------------------------------

constexpr const char* kConfigPath = "winning_ideas/149_gpu_resident_visibility/configs/gpu_resident_visibility.json";
constexpr const char* kManifestPath = "winning_ideas/149_gpu_resident_visibility/MANIFEST.sha256";
constexpr const char* kNetDir = "winning_ideas/_output/149_gpu_resident_visibility/full/05_export";
constexpr const char* kMeshDir = "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge";
constexpr const char* kPosesDir = "playground/_output/95_occlusion_mesh_size_tiers/full/05_costs";
constexpr const char* kRowsDir = "playground/_output/149_gpu_resident_visibility/full/03_labels";
constexpr const char* kLogitsDir = "playground/_output/149_gpu_resident_visibility/full/06_guard";
constexpr const char* kManifest166 = "playground/_output/166_real_scene_harness/scene_build/scene_manifest.json";
constexpr const char* kMeshNames[] = { "T100k_1", "T100k_2", "T100k_3", "T250k_1", "T250k_2",
                                       "T250k_3", "T500k_1", "T500k_2", "T500k_3" };

constexpr std::uint32_t kSlots = 64;           ///< V3's table and V4's cache entries (the winner's default --slots)
constexpr std::uint32_t kWidth = 1024, kHeight = 1024; ///< the winner's frame
constexpr std::uint32_t kHizBase = 512, kHizLevels = 4;
constexpr std::uint32_t kVerifyEvery = 16, kVerifyMod = 8, kFallbackLimit = 64; ///< the winner's defaults
constexpr std::uint32_t kMaxGroup = 64;        ///< triangles per part (the winner's max group)
constexpr float kZoneWinner = 2.0f;            ///< V2, V3, V4: 2-degree zone (149 and 160)
constexpr float kZoneOnion = 4.0f;             ///< 165: 4-degree zone, 4 anchors (the defaults; a session sets its own)
constexpr float kShells = 2.0f;                ///< distance shells per doubling of the distance
constexpr int kOnionAnchors = 4;
constexpr int kMaxAnchors = 64;                ///< one list slot per anchor, and the table has kSlots = 64 of them
constexpr std::uint32_t kCmdBytes = 20;        ///< GL's DrawElementsIndirectCommand
constexpr std::uint32_t kRing = 4;             ///< frames of counts kept
constexpr std::uint64_t kLag = 3;              ///< the panel reads the frame this many submits back (< kRing)
constexpr float kPi = 3.14159265358979f;
const float kSnapPx = std::sqrt(2.0f) / 512.0f; ///< the rasterizer's snapping error in pixels (149's kSnapPx)
constexpr float kJumpUnits = 0.5f;             ///< a camera move of more than half a unit is a new view

// GL constants the raw calls need (GlApi has the rest).
constexpr unsigned int kGlFramebufferBinding = 0x8CA6, kGlViewport = 0x0BA2, kGlTexture2D = 0x0DE1, kGlTexture0 = 0x84C0;
constexpr unsigned int kGlR32F = 0x822E, kGlWriteOnly = 0x88B9, kGlTexMinFilter = 0x2801, kGlTexMagFilter = 0x2800;
constexpr unsigned int kGlNearest = 0x2600;
constexpr unsigned int kBarrierShaderImage = 0x20, kBarrierBufferUpdate = 0x200;

// ---- vectors, matrices, the winner's camera and zone math (x149_math.hpp, the same operations) ---------------------

struct Vec3 {
    float x = 0, y = 0, z = 0;
};
Vec3 operator+(Vec3 a, Vec3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
Vec3 operator-(Vec3 a, Vec3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
Vec3 operator*(Vec3 a, float s) { return { a.x * s, a.y * s, a.z * s }; }
float Dot(Vec3 a, Vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Cross(Vec3 a, Vec3 b) { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
float Len(Vec3 a) { return std::sqrt(Dot(a, a)); }
Vec3 Norm(Vec3 a) {
    const float l = Len(a);
    return l > 0.0f ? a * (1.0f / l) : Vec3{ 0, 0, 1 };
}
Vec3 FromRl(Vector3 v) { return { v.x, v.y, v.z }; }

/// Column-major 4 x 4, as OpenGL reads it.
using M4 = std::array<float, 16>;

M4 Mul(const M4& a, const M4& b) {
    M4 r{};
    for (int c = 0; c < 4; ++c)
        for (int row = 0; row < 4; ++row) {
            float s = 0;
            for (int k = 0; k < 4; ++k) s += a[k * 4 + row] * b[c * 4 + k];
            r[c * 4 + row] = s;
        }
    return r;
}

struct Cam {
    Vec3 eye, target, up;
    float fovy = 45.0f; ///< degrees
    float nearZ = 0.1f, farZ = 100.0f;
};

void Axes(const Cam& c, Vec3& right, Vec3& up, Vec3& fwd) {
    fwd = Norm(c.target - c.eye);
    Vec3 r = Cross(fwd, c.up);
    if (Len(r) < 1.0e-6f) r = Cross(fwd, Vec3{ 1, 0, 0 });
    right = Norm(r);
    up = Cross(right, fwd);
}

M4 ViewMatrix(const Cam& c) {
    Vec3 r, u, f;
    Axes(c, r, u, f);
    return { r.x, u.x, -f.x, 0, r.y, u.y, -f.y, 0, r.z, u.z, -f.z, 0, -Dot(r, c.eye), -Dot(u, c.eye), Dot(f, c.eye), 1 };
}

M4 ProjMatrix(const Cam& c, float aspect) {
    const float t = 1.0f / std::tan(c.fovy * kPi / 360.0f);
    const float n = c.nearZ, f = c.farZ;
    return { t / aspect, 0, 0, 0, 0, t, 0, 0, 0, 0, -(f + n) / (f - n), -1, 0, 0, -2.0f * f * n / (f - n), 0 };
}

std::array<std::array<float, 4>, 6> FrustumPlanes(const M4& vp) {
    std::array<std::array<float, 4>, 6> out{};
    const auto row = [&vp](int r, int k) { return vp[k * 4 + r]; };
    for (int i = 0; i < 6; ++i) {
        const int r = i / 2;
        const float sign = (i % 2 == 0) ? 1.0f : -1.0f;
        float p[4];
        for (int k = 0; k < 4; ++k) p[k] = row(3, k) + sign * row(r, k);
        const float l = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        for (int k = 0; k < 4; ++k) out[i][k] = p[k] / l;
    }
    return out;
}

Vec3 RotateAbout(Vec3 p, Vec3 pivot, Vec3 axis, float degrees) {
    const float a = degrees * kPi / 180.0f;
    const Vec3 v = p - pivot;
    const float c = std::cos(a), s = std::sin(a);
    return pivot + v * c + Cross(axis, v) * s + axis * (Dot(axis, v) * (1.0f - c));
}

/// Offset in degrees of frame k of an n-frame pass: 0 up to the amplitude and back to 0.
float PathOffsetDeg(int k, int n, float amplitude) {
    if (n <= 1) return 0.0f;
    const float t = static_cast<float>(k) / static_cast<float>(n);
    return amplitude * (1.0f - std::fabs(2.0f * t - 1.0f));
}

struct ZoneParams {
    float zoneDeg = 2.0f;
    float shellsPerOctave = 2.0f;
};

std::uint64_t ZoneKey(Vec3 eye, Vec3 rig, float unit, const ZoneParams& z) {
    const Vec3 d = eye - rig;
    const float dist = std::max(Len(d), 1.0e-12f);
    const float el = std::asin(std::clamp(d.y / dist, -1.0f, 1.0f)) * 180.0f / kPi; // -90 .. 90
    float az = std::atan2(d.z, d.x) * 180.0f / kPi;                                 // -180 .. 180
    if (az < 0.0f) az += 360.0f;
    const int bands = std::max(1, static_cast<int>(std::lround(180.0f / z.zoneDeg)));
    const int band = std::min(bands - 1, static_cast<int>((el + 90.0f) / 180.0f * static_cast<float>(bands)));
    const float mid = (static_cast<float>(band) + 0.5f) / static_cast<float>(bands) * 180.0f - 90.0f;
    const int cells = std::max(1, static_cast<int>(std::lround(360.0f * std::cos(mid * kPi / 180.0f) / z.zoneDeg)));
    const int cell = std::min(cells - 1, static_cast<int>(az / 360.0f * static_cast<float>(cells)));
    const int shell = static_cast<int>(std::floor(std::log2(dist / unit) * z.shellsPerOctave)) + 512;
    return (static_cast<std::uint64_t>(shell) << 40) | (static_cast<std::uint64_t>(band) << 20) |
           static_cast<std::uint64_t>(cell);
}

Vec3 ZoneCentreEye(std::uint64_t key, Vec3 rig, float unit, const ZoneParams& z) {
    const int shell = static_cast<int>(key >> 40) - 512;
    const int band = static_cast<int>((key >> 20) & 0xFFFFF);
    const int cell = static_cast<int>(key & 0xFFFFF);
    const int bands = std::max(1, static_cast<int>(std::lround(180.0f / z.zoneDeg)));
    const float mid = (static_cast<float>(band) + 0.5f) / static_cast<float>(bands) * 180.0f - 90.0f;
    const int cells = std::max(1, static_cast<int>(std::lround(360.0f * std::cos(mid * kPi / 180.0f) / z.zoneDeg)));
    const float az = (static_cast<float>(cell) + 0.5f) / static_cast<float>(cells) * 2.0f * kPi;
    const float el = mid * kPi / 180.0f;
    const float dist = unit * std::pow(2.0f, (static_cast<float>(shell) + 0.5f) / z.shellsPerOctave);
    return rig + Vec3{ std::cos(el) * std::cos(az), std::sin(el), std::cos(el) * std::sin(az) } * dist;
}

std::uint32_t Mix64(std::uint64_t k) {
    k ^= k >> 33;
    k *= 0xff51afd7ed558ccdULL;
    k ^= k >> 33;
    k *= 0xc4ceb9fe1a85ec53ULL;
    k ^= k >> 33;
    return static_cast<std::uint32_t>(k);
}

std::uint32_t ZoneSlot(std::uint64_t key, std::uint32_t slots) { return Mix64(key) % std::max(slots, 1u); }

/// 13-bit tag of a V4 cache entry; never 0.
std::uint32_t ZoneTag(std::uint64_t key) { return ((Mix64(key) >> 16) & 0x1FFFu) | 1u; }

/// V2's validity ball (the winner's InsideBall): inside half a zone of the stored direction and half a shell.
bool InsideBall(Vec3 eye, Vec3 stored, Vec3 rig, const ZoneParams& z) {
    const Vec3 a = eye - rig, b = stored - rig;
    const float la = std::max(Len(a), 1.0e-12f), lb = std::max(Len(b), 1.0e-12f);
    const float cosang = std::clamp(Dot(a, b) / (la * lb), -1.0f, 1.0f);
    const float ang = std::acos(cosang) * 180.0f / kPi;
    return ang <= 0.5f * z.zoneDeg && std::fabs(std::log2(la / lb)) <= 0.5f / z.shellsPerOctave;
}

// ---- the part table (the winner's Part of cull.comp; 48 bytes, std430) -----------------------------------------

struct PartGpu {
    float sphere[4] = {};
    float cone[4] = {};
    std::uint32_t first = 0;
    std::uint32_t count = 0;
    float sinA = 0;
    float perimPerArea = 0;
};

std::vector<PartGpu> ComputeParts(const scene::GroupedMesh& g) {
    std::vector<PartGpu> parts(g.groupCount.size());
    const auto vertex = [&g](std::uint32_t id) {
        return Vec3{ g.positions[3 * id], g.positions[3 * id + 1], g.positions[3 * id + 2] };
    };
    for (std::size_t gi = 0; gi < parts.size(); ++gi) {
        PartGpu& p = parts[gi];
        const std::uint32_t first = g.groupFirst[gi];
        const std::uint32_t triangles = g.groupCount[gi] / 3;
        p.first = first;
        p.count = g.groupCount[gi];
        Vec3 blo{ 1e30f, 1e30f, 1e30f }, bhi{ -1e30f, -1e30f, -1e30f }, mean{};
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const Vec3 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                       v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const Vec3& v : { v0, v1, v2 }) {
                blo = { std::min(blo.x, v.x), std::min(blo.y, v.y), std::min(blo.z, v.z) };
                bhi = { std::max(bhi.x, v.x), std::max(bhi.y, v.y), std::max(bhi.z, v.z) };
            }
            mean = mean + Cross(v1 - v0, v2 - v0);
        }
        const Vec3 c = (blo + bhi) * 0.5f;
        float r = 0;
        float minCos = 1.0f;
        float perimPerArea = 0.0f;
        bool sliver = false;
        const bool flat = Len(mean) <= 0.0f;
        const Vec3 axis = Norm(mean);
        for (std::uint32_t t = 0; t < triangles; ++t) {
            const Vec3 v0 = vertex(g.indices[first + 3 * t]), v1 = vertex(g.indices[first + 3 * t + 1]),
                       v2 = vertex(g.indices[first + 3 * t + 2]);
            for (const Vec3& v : { v0, v1, v2 }) r = std::max(r, Len(v - c));
            const Vec3 n = Cross(v1 - v0, v2 - v0);
            const float twiceArea = Len(n);
            if (twiceArea > 0.0f) {
                minCos = std::min(minCos, Dot(Norm(n), axis));
                const float perimeter = Len(v1 - v0) + Len(v2 - v1) + Len(v0 - v2);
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

// ---- the network file (idea 149's X149NET1, FP32) ----------------------------------------------------------------

constexpr std::uint32_t kNetHeaderBytes = 32;
constexpr std::uint32_t kGeoFeatures = 15; ///< the geometry inputs; the rest are the embedding

struct Network {
    std::uint32_t nIn = 0, h1 = 0, h2 = 0, emb = 0, parts = 0;
    float hideThreshold = 0.98f;
    std::vector<float> w, e;
};

Network ParseNetwork(const std::string& bytes, const std::string& what) {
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

/// logit(1 - t): the network hides a part when its "visible" logit is below this.
float Zcut(float hideThreshold) { return std::log((1.0f - hideThreshold) / hideThreshold); }

// ---- the shaders -------------------------------------------------------------------------------------------------

// cull.comp (idea 149) with the int uniforms of the port. NET_ALL: the network answers the cull (V1, V2, V3, 165).
// V4: exact frustum and back-face, occlusion from the cache (a miss asks the network or the pyramid).
// OUT_LOGIT: the network's logit per part (the same-answers check; nothing else is written).
constexpr const char* kCullSource = R"GLSL(#version 430
layout(local_size_x = 64) in;

struct Part {
    vec4 sphere;
    vec4 cone;
    uint first;
    uint count;
    float sinA;
    float perimPerArea;
};

layout(std430, binding = 0) readonly buffer Parts { Part parts[]; };
#ifndef OUT_LOGIT
layout(std430, binding = 1) writeonly buffer Commands { uint cmds[]; };
layout(std430, binding = 2) buffer Counter { uint kept[]; };
#endif
#if defined(NET_ALL) || defined(V4) || defined(OUT_LOGIT)
layout(std430, binding = 3) readonly buffer Weights { float w[]; };
layout(std430, binding = 4) readonly buffer Emb { float emb[]; };
#endif
#ifdef V4
layout(std430, binding = 5) buffer Cache { uint entry[]; };
layout(std430, binding = 6) buffer Stats { uint stats[]; };
#endif
#ifdef OUT_LOGIT
layout(std430, binding = 8) writeonly buffer Logits { float logits[]; };
#endif

uniform int partCount;
uniform int cmdBase;
uniform int counterSlot;
uniform int triSlot;
uniform mat4 view;
uniform vec4 planes[6];
uniform vec3 eye;
uniform vec3 fwd;
uniform vec3 rig;
uniform float unit;
uniform vec4 proj;
uniform sampler2D hiz;
uniform vec2 hizSize;
uniform int hizTop;
uniform float zcut;
uniform float bfMargin;
uniform int cacheBase;
uniform int keyTag;
uniform int v4Flags;
uniform int frameIdx;
uniform int verifyMod;
uniform int fallbackLimit;

bool frustumPass(vec3 c, float r) {
    for (int k = 0; k < 6; ++k) {
        if (dot(planes[k].xyz, c) + planes[k].w < -r) return false;
    }
    return true;
}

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

bool hizVisible(vec3 c, float r) {
    vec3 cv = (view * vec4(c, 1.0)).xyz;
    vec3 q = vec3(cv.x, cv.y, -cv.z);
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
float netLogit(uint i, Part p) {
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
#ifdef OUT_LOGIT
    logits[i] = netLogit(i, p);
#else
    bool keep = false;
#ifdef NET_ALL
    keep = netLogit(i, p) >= zcut;
#endif
#ifdef V4
    bool geo = frustumPass(p.sphere.xyz, p.sphere.w) && !backfaceCulled(p);
    uint base = uint(cacheBase) + i;
    uint e = entry[base];
    uint verdict = e & 3u;
    bool exact = (e & 4u) != 0u;
    bool write = false;
    uint conf = (e >> 3u) & 255u;
    uint tag = uint(keyTag);
    uint fi = uint(frameIdx);
    uint flags = uint(v4Flags);
    if ((e >> 19u) != tag) {
        write = true;
        if (!geo) {
            verdict = 0u; exact = false; conf = 0u;
        } else if ((flags & 1u) != 0u) {
            float z = netLogit(i, p);
            verdict = z < zcut ? 1u : 2u;
            exact = false;
            conf = uint(clamp(abs(z - zcut) * 32.0, 0.0, 254.0));
        } else {
            verdict = hizVisible(p.sphere.xyz, p.sphere.w) ? 2u : 1u;
            exact = true; conf = 255u;
        }
    }
    if ((flags & 2u) != 0u && geo && hashPart(i, fi) % uint(verifyMod) == 0u) {
        bool vis = hizVisible(p.sphere.xyz, p.sphere.w);
        if (verdict == 1u && vis) {
            if (exact) atomicAdd(stats[2], 1u); else atomicAdd(stats[0], 1u);
        }
        atomicAdd(stats[1], 1u);
        verdict = vis ? 2u : 1u;
        exact = true; conf = 255u; write = true;
    }
    if (write) entry[base] = verdict | (exact ? 4u : 0u) | (conf << 3u) | ((fi & 255u) << 11u) | (tag << 19u);
    if (verdict == 1u && !exact && stats[0] > uint(fallbackLimit)) verdict = 2u;
    keep = geo && verdict != 1u;
#endif
    if (keep) {
        uint o = 5u * (uint(cmdBase) + atomicAdd(kept[uint(counterSlot)], 1u));
        cmds[o] = p.count;
        cmds[o + 1u] = 1u;
        cmds[o + 2u] = p.first;
        cmds[o + 3u] = 0u;
        cmds[o + 4u] = i;
        atomicAdd(kept[uint(triSlot)], p.count / 3u);
    }
#endif
}
)GLSL";

// The depth pyramid: one level per dispatch, the farthest of 2 x 2 texels of the level below (level 0: of the depth).
constexpr const char* kPyramidSource = R"GLSL(#version 430
layout(local_size_x = 8, local_size_y = 8) in;
uniform sampler2D src;
uniform int srcLod;
layout(r32f, binding = 0) uniform writeonly image2D dst;
void main() {
    ivec2 g = ivec2(gl_GlobalInvocationID.xy);
    ivec2 size = imageSize(dst);
    if (g.x >= size.x || g.y >= size.y) return;
    ivec2 p = g * 2;
    float d = max(max(texelFetch(src, p, srcLod).r, texelFetch(src, p + ivec2(1, 0), srcLod).r),
                  max(texelFetch(src, p + ivec2(0, 1), srcLod).r, texelFetch(src, p + ivec2(1, 1), srcLod).r));
    imageStore(dst, g, vec4(d));
}
)GLSL";

// Port only: copies the counter words (group counts, then triangle sums) into one ring slot.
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

// Port only (mode TwoLayer180): the triangle words of each list, summed from the list's commands after the timed query
// (the winner keeps no triangle count; the panel shows one). One workgroup per list; kept[list] parts, each p.count / 3.
constexpr const char* kTriSource = R"GLSL(#version 430
layout(local_size_x = 256) in;
layout(std430, binding = 1) readonly buffer Commands { uint cmds[]; };
layout(std430, binding = 2) buffer Counter { uint kept[]; };
uniform int partCount;
uniform int slots;
shared uint part[256];
void main() {
    uint list = gl_WorkGroupID.x;
    uint t = gl_LocalInvocationID.x;
    uint n = min(kept[list], uint(partCount));
    uint s = 0u;
    for (uint k = t; k < n; k += 256u) s += cmds[5u * (list * uint(partCount) + k)] / 3u;
    part[t] = s;
    barrier();
    for (uint st = 128u; st > 0u; st >>= 1u) {
        if (t < st) part[t] += part[t + st];
        barrier();
    }
    if (t == 0u) kept[uint(slots) + list] = part[0];
}
)GLSL";

// Winner 180's lean network pass (its cull.comp with NET_MULTI and VERT_STAGE, the arithmetic of NET_ALL above, copied):
// one point per part, one instance per run, rasterizer discard on, so the points draw nothing. Each run fills its own
// list (the counter word and the triangle word of the list, as the cull writes them); the runs of a frame share one pass.
// Only mode TwoLayer180 uses it. The defines (NIN, H1, H2, EMB, KSLOTS, MAX_RUNS) are put after the #version line.
constexpr const char* kLeanVertex = R"GLSL(#version 430
struct Part {
    vec4 sphere;
    vec4 cone;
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

uniform int partCount;
uniform int lists[MAX_RUNS];
uniform vec3 eyes[MAX_RUNS];
uniform vec3 fwds[MAX_RUNS];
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
    uint i = uint(gl_VertexID);
    uint run = uint(gl_InstanceID);
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    if (i >= uint(partCount)) return;
    Part p = parts[i];
    if (netLogit(i, p, eyes[run], fwds[run]) >= zcut) {
        uint list = uint(lists[run]);
        uint o = 5u * (list * uint(partCount) + atomicAdd(kept[list], 1u));
        cmds[o] = p.count;
        cmds[o + 1u] = 1u;
        cmds[o + 2u] = p.first;
        cmds[o + 3u] = 0u;
        cmds[o + 4u] = i;
    }
}
)GLSL";

// The lean pass draws nothing (rasterizer discard): its fragment stage is empty.
constexpr const char* kLeanFragment = R"GLSL(#version 430
void main() {
}
)GLSL";

// The whole mesh and the lists: flat lambert with the plain pipeline's light (the same picture for every mode).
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

// The debug view's shaders (GpuVisibility149::DrawDebug): one colour per draw from uColor; no light.
constexpr const char* kDebugVertex = R"GLSL(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
void main() {
    gl_Position = uVp * vec4(aPos, 1.0);
}
)GLSL";

constexpr const char* kDebugFragment = R"GLSL(#version 430
uniform vec4 uColor;
out vec4 fragColor;
void main() {
    fragColor = uColor;
}
)GLSL";

// The picture copy: one full-screen triangle into the bound framebuffer.
constexpr const char* kBlitVertex = R"GLSL(#version 430
out vec2 vUv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    vUv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
)GLSL";

constexpr const char* kBlitFragment = R"GLSL(#version 430
in vec2 vUv;
uniform sampler2D tex;
out vec4 fragColor;
void main() {
    fragColor = vec4(texture(tex, vUv).rgb, 1.0);
}
)GLSL";

constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

// ---- raw GL for what rlgl lacks (the level and image binding of the pyramid, the bound framebuffer) ---------------

using PfnGetIntegerv = void (*)(unsigned int, int*);
using PfnFinish = void (*)();
using PfnActiveTexture = void (*)(unsigned int);
using PfnBindTexture = void (*)(unsigned int, unsigned int);
using PfnGenTextures = void (*)(int, unsigned int*);
using PfnTexStorage2D = void (*)(unsigned int, int, unsigned int, int, int);
using PfnTexParameteri = void (*)(unsigned int, unsigned int, int);
using PfnBindImageTexture = void (*)(unsigned int, unsigned int, int, unsigned char, int, unsigned int, unsigned int);

struct RawGl {
    PfnGetIntegerv getIntegerv = nullptr;
    PfnFinish finish = nullptr;
    PfnActiveTexture activeTexture = nullptr;
    PfnBindTexture bindTexture = nullptr;
    PfnGenTextures genTextures = nullptr;
    PfnTexStorage2D texStorage2D = nullptr;
    PfnTexParameteri texParameteri = nullptr;
    PfnBindImageTexture bindImageTexture = nullptr;
    [[nodiscard]] bool Ok() const noexcept {
        return getIntegerv && finish && activeTexture && bindTexture && genTextures && texStorage2D && texParameteri &&
               bindImageTexture;
    }
};

const RawGl& Raw() {
    static const RawGl raw = [] {
        RawGl r;
        r.getIntegerv = reinterpret_cast<PfnGetIntegerv>(rlGetProcAddress("glGetIntegerv"));
        r.finish = reinterpret_cast<PfnFinish>(rlGetProcAddress("glFinish"));
        r.activeTexture = reinterpret_cast<PfnActiveTexture>(rlGetProcAddress("glActiveTexture"));
        r.bindTexture = reinterpret_cast<PfnBindTexture>(rlGetProcAddress("glBindTexture"));
        r.genTextures = reinterpret_cast<PfnGenTextures>(rlGetProcAddress("glGenTextures"));
        r.texStorage2D = reinterpret_cast<PfnTexStorage2D>(rlGetProcAddress("glTexStorage2D"));
        r.texParameteri = reinterpret_cast<PfnTexParameteri>(rlGetProcAddress("glTexParameteri"));
        r.bindImageTexture = reinterpret_cast<PfnBindImageTexture>(rlGetProcAddress("glBindImageTexture"));
        return r;
    }();
    return raw;
}

// ---- files -------------------------------------------------------------------------------------------------------

// The lean pass's raw calls: the instanced point draw and the rasterizer-discard switch (rlgl exposes neither). Kept apart
// from RawGl, so the other modes' checks do not depend on them.
using PfnDrawArraysInstanced = void (*)(unsigned int, int, int, int);
using PfnEnableGl = void (*)(unsigned int);
constexpr unsigned int kGlPoints = 0x0000, kGlRasterizerDiscard = 0x8C89;

struct LeanGl {
    PfnDrawArraysInstanced drawArraysInstanced = nullptr;
    PfnEnableGl enable = nullptr;
    PfnEnableGl disable = nullptr;
    [[nodiscard]] bool Ok() const noexcept { return drawArraysInstanced && enable && disable; }
};

const LeanGl& Lean() {
    static const LeanGl lean = [] {
        LeanGl l;
        l.drawArraysInstanced = reinterpret_cast<PfnDrawArraysInstanced>(rlGetProcAddress("glDrawArraysInstanced"));
        l.enable = reinterpret_cast<PfnEnableGl>(rlGetProcAddress("glEnable"));
        l.disable = reinterpret_cast<PfnEnableGl>(rlGetProcAddress("glDisable"));
        return l;
    }();
    return lean;
}

std::string ReadAll(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return std::string((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

std::string Sha256Of(const std::string& bytes) {
    return spatial::ComputeSha256Hex(std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(bytes.data()), bytes.size()));
}

/// The path of a repository input, or a clear error when it is missing (never a stand-in).
std::string Input(const std::string& rel, const char* what) {
    const std::string path = render::ResolveAssetPath(rel);
    if (path.empty()) throw std::runtime_error(std::string(what) + " missing: " + rel);
    return path;
}

/// The sha256 of a file as the winner's MANIFEST.sha256 lists it (the line whose path ends with \p suffix).
std::string ManifestSha(const std::string& suffix) {
    const std::string text = ReadAll(Input(kManifestPath, "winner manifest"));
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ls(line);
        std::string sha, path;
        if (!(ls >> sha >> path)) continue;
        if (path.size() >= suffix.size() && path.compare(path.size() - suffix.size(), suffix.size(), suffix) == 0) return sha;
    }
    throw std::runtime_error("winner manifest has no line for " + suffix);
}

/// The pins of the winner's config: the sha256 of each OBJ and poses file (the flow's own pins).
const nlohmann::json& Config() {
    static const nlohmann::json cfg = nlohmann::json::parse(ReadAll(Input(kConfigPath, "winner config")));
    return cfg;
}

std::string PinOf(const std::string& rel) {
    const nlohmann::json& pins = Config().at("pins");
    const auto it = pins.find(rel);
    if (it == pins.end()) throw std::runtime_error("the winner's config has no pin for " + rel);
    return it->get<std::string>();
}

std::vector<Cam> ReadPoses(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open poses " + path);
    std::vector<Cam> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        std::vector<std::string> c;
        std::stringstream ss(line);
        std::string item;
        while (std::getline(ss, item, ',')) c.push_back(item);
        if (c.size() < 11) throw std::runtime_error("bad pose line in " + path);
        float v[11] = {};
        for (int k = 1; k < 11; ++k) v[k] = std::strtof(c[k].c_str(), nullptr);
        Cam cam;
        cam.eye = { v[1], v[2], v[3] };
        cam.target = { v[4], v[5], v[6] };
        cam.up = { v[7], v[8], v[9] };
        cam.fovy = v[10];
        out.push_back(cam);
    }
    if (out.empty()) throw std::runtime_error("no poses in " + path);
    return out;
}

std::vector<std::uint32_t> ReadRows(const std::string& path, std::size_t poses) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open rows " + path);
    std::vector<std::uint32_t> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
        const unsigned long v = std::strtoul(line.c_str(), nullptr, 10);
        if (v >= poses) throw std::runtime_error("row " + line + " is outside the poses of " + path);
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (out.empty()) throw std::runtime_error("no rows in " + path);
    return out;
}

// ---- one mesh on the CPU -----------------------------------------------------------------------------------------

struct MeshCpu {
    std::string name;
    scene::GroupedMesh grouped;
    std::uint32_t parts = 0, tris = 0;
    Vec3 centre, rig;
    float radius = 1.0f, unit = 1.0f;
    Network net;
    float zcut = 0.0f;
    std::vector<Cam> poses;
    std::vector<std::uint32_t> rows;
    std::vector<PartGpu> table;
};

MeshCpu LoadMeshCpu(int index, const ProgressFn& progress) {
    MeshCpu m;
    m.name = GpuVisibility149::MeshName(index);
    const float base = static_cast<float>(index) / static_cast<float>(GpuVisibility149::kMeshCount);
    const auto report = [&](const char* what, float part) {
        if (progress) progress(std::string(what) + " " + m.name, base + part / static_cast<float>(GpuVisibility149::kMeshCount));
    };

    // Interactive mode: with a session active, every input is the session's (its mesh, rig, poses, held rows and network);
    // the recorded run's pins and manifests do not apply to a mesh the user trained on.
    const bool session = dataroot::ActiveFor("149");
    report("mesh", 0.0f);
    std::string objPath;
    if (session) {
        objPath = Input(dataroot::ResolveMeshPath("149", ""), "session mesh");
    } else {
        const std::string objRel = std::string(kMeshDir) + "/" + m.name + ".obj";
        objPath = Input(objRel, "mesh");
    }
    const std::string obj = ReadAll(objPath);
    if (session) {
        const std::string want = dataroot::ExpectedMeshSha256("149", "");
        if (!want.empty() && Sha256Of(obj) != want) throw std::runtime_error("the session's mesh.obj differs from the mesh it was trained on");
    } else if (Sha256Of(obj) != PinOf(std::string(kMeshDir) + "/" + m.name + ".obj")) {
        throw std::runtime_error("mesh " + objPath + " differs from the winner's pin");
    }
    const render::MeshData mesh = render::ParseObjMesh(obj);
    if (mesh.Empty()) throw std::runtime_error("mesh has no usable triangles: " + objPath);
    const scene::Topology topo = scene::AnalyseTopology(mesh.triangles);
    const scene::Groups groups = scene::BuildGroups(mesh.triangles, topo, kMaxGroup);
    m.grouped = scene::BuildGroupedMesh(mesh.triangles, groups.groupOf, groups.desc.size());
    m.parts = static_cast<std::uint32_t>(groups.desc.size());
    m.tris = static_cast<std::uint32_t>(mesh.triangles.size());

    // Rig centre and unit radius (idea 166's manifest, or the session's rig.json) and the centre and radius of the mesh.
    if (session) {
        const nlohmann::json rigJson = nlohmann::json::parse(
            ReadAll(Input(dataroot::ResolveIdeaPath("149", "01_rig/" + m.name + "/rig.json"), "session rig")));
        const auto rig = rigJson.at("rig_centre").get<std::array<float, 3>>();
        m.rig = { rig[0], rig[1], rig[2] };
        m.unit = rigJson.at("unit_radius").get<float>();
    } else {
        const nlohmann::json pool = nlohmann::json::parse(ReadAll(Input(kManifest166, "scene manifest"))).at("pool");
        const auto entry = pool.find(m.name);
        if (entry == pool.end()) throw std::runtime_error("the scene manifest has no entry for " + m.name);
        const auto rig = entry->at("rig_centre").get<std::array<float, 3>>();
        m.rig = { rig[0], rig[1], rig[2] };
        m.unit = entry->at("unit_radius").get<float>();
    }
    Vec3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (std::size_t v = 0; v + 2 < m.grouped.positions.size(); v += 3) {
        const Vec3 p{ m.grouped.positions[v], m.grouped.positions[v + 1], m.grouped.positions[v + 2] };
        lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
        hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
    }
    m.centre = (lo + hi) * 0.5f;
    for (std::size_t v = 0; v + 2 < m.grouped.positions.size(); v += 3) {
        const Vec3 p{ m.grouped.positions[v], m.grouped.positions[v + 1], m.grouped.positions[v + 2] };
        m.radius = std::max(m.radius, Len(p - m.centre));
    }

    // The poses of the held-out views and their rows (the winner's tour of the 108 views; the session's own held views).
    report("poses", 0.2f);
    const std::string posesRel = std::string(kPosesDir) + "/" + m.name + "/poses.csv";
    const std::string posesPath = Input(dataroot::ResolveIdeaPath("149", "05_costs/" + m.name + "/poses.csv", posesRel), "poses");
    if (!session && Sha256Of(ReadAll(posesPath)) != PinOf(posesRel)) throw std::runtime_error("poses " + posesRel + " differ from the winner's pin");
    m.poses = ReadPoses(posesPath);
    const std::string rowsRel = std::string(kRowsDir) + "/" + m.name + "/held_rows.txt";
    m.rows = ReadRows(Input(dataroot::ResolveIdeaPath("149", "03_labels/" + m.name + "/held_rows.txt", rowsRel), "held rows"), m.poses.size());

    // The network of seed 1337 (the winner's pin in its manifest, or the session's own file), checked against the manifest's sha256.
    report("network", 0.4f);
    const std::string netRel = std::string(kNetDir) + "/" + m.name + "/seed1337_all.x149net";
    const std::string netPath = Input(dataroot::ResolveIdeaPath("149", "05_export/" + m.name + "/seed1337_all.x149net", netRel), "network");
    const std::string netBytes = ReadAll(netPath);
    if (!session && Sha256Of(netBytes) != ManifestSha("05_export/" + m.name + "/seed1337_all.x149net")) {
        throw std::runtime_error("network " + netRel + " differs from the winner's manifest");
    }
    m.net = ParseNetwork(netBytes, netPath);
    if (m.net.parts != m.parts) throw std::runtime_error("network " + netPath + " was made for another part count");
    m.zcut = Zcut(m.net.hideThreshold);

    report("parts", 0.6f);
    m.table = ComputeParts(m.grouped);
    return m;
}

} // namespace

// ---- the GPU and host state ---------------------------------------------------------------------------------------

/// The camera of one frame, with everything the passes need.
struct CamState {
    Cam cam;
    M4 view{}, proj{}, vp{};
    std::array<std::array<float, 4>, 6> planes{};
    Vec3 fwd;
};

struct CullProg {
    unsigned int id = 0;
    int partCount = -1, cmdBase = -1, counterSlot = -1, triSlot = -1, view = -1, planes = -1, eye = -1, fwd = -1, rig = -1,
        unit = -1, proj = -1, hizSize = -1, hizTop = -1, zcut = -1, bfMargin = -1, cacheBase = -1, keyTag = -1, v4Flags = -1,
        frameIdx = -1, verifyMod = -1, fallbackLimit = -1;
};

/// One frame's decision (the host side); its GL side is RunMethod.
struct Decision {
    bool cullNow = false;   ///< the cull runs this frame (a network answer, or V4's per-part test)
    bool v4 = false;        ///< the V4 program (exact tests, cache) rather than the network's cull
    bool netRun = false;    ///< the network runs this frame (counts for the panel)
    bool pyramid = false;   ///< V4 builds the depth pyramid before the cull
    CamState cullCam;       ///< the camera of the cull (the cell or anchor camera on a miss; else this frame's)
    std::uint32_t listSlot = 0;  ///< the list drawn (and the cull writes): 0 for V1, V2, V4; the slot for V3 and 165
    std::uint32_t cacheSlot = 0; ///< V4: the cache slot of the frame's zone
    std::uint32_t keyTag = 0, v4Flags = 0, frameIdx = 0;
    // mode TwoLayer180: the frame runs the lean pass over its network runs (leanCount of them, one pass), then draws listSlot
    bool lean = false;
    std::uint32_t leanCount = 0;
    std::uint32_t leanList[twolayer180::kMaxRuns] = {};
    Vec3 leanEye[twolayer180::kMaxRuns] = {};
    Vec3 leanFwd[twolayer180::kMaxRuns] = {};
};

struct GpuVisibility149::Impl {
    // what is loaded
    bool loaded = false;
    float aspect = 1.0f; ///< width / height of the picture drawn; the winner's own frame was square (1)
    int mesh = -1;
    GpuVisMode mode = GpuVisMode::V3;
    MeshCpu cpu;
    CamState cur;      ///< this frame's camera
    Decision d;        ///< this frame's decision
    double decideUs = 0.0;
    std::uint64_t netRunsView = 0;
    bool netRanFrame = false;

    // host state (the winner's arms)
    std::vector<std::uint8_t> slotFull = std::vector<std::uint8_t>(kSlots, 0);
    std::vector<std::uint64_t> slotKey = std::vector<std::uint64_t>(kSlots, 0);
    bool haveLast = false;                                  // V2
    Vec3 lastEye;
    std::array<std::uint8_t, kMaxAnchors> anchorFull{};     // 165
    std::array<Vec3, kMaxAnchors> anchorEye{};
    int onionAnchors = kOnionAnchors;                       // 165: stored answers K in use (1..kMaxAnchors)
    float onionZone = kZoneOnion;                           // 165: the zone in degrees
    std::uint32_t ringNext = 0;
    bool havePrev = false;
    Vec3 prevEye;
    std::uint32_t frame = 0;                                // the frame of the view (V4's verify and hash)
    bool needPrime = true;
    int v4Miss = -1;                                        // V4's miss path: 1 network, 0 pyramid; -1 not calibrated
    double calibModelNs = 0.0, calibExactNs = 0.0;

    // mode TwoLayer180 (winner 180's two-layer rule, TwoLayer180.hpp; the lean pass built per network size)
    struct LeanProg {
        unsigned int id = 0;
        int partCount = -1, lists = -1, eyes = -1, fwds = -1, rig = -1, unit = -1, zcut = -1;
    };
    std::map<std::string, LeanProg> leanPrograms;  ///< one per defines string (the network's sizes), kept until Release
    const LeanProg* lean = nullptr;                ///< the loaded mesh's lean pass; null: the mode runs as V2
    twolayer180::Rule two;                         ///< the rule's lists and history (reset with the caches)
    twolayer180::Config twoCfg = twolayer180::GatedConfig();
    bool v2ShadowHave = false;                     ///< the V2 shadow of the panel's "misses avoided"
    Vec3 v2ShadowEye;
    std::uint64_t v2Misses = 0;
    Vec3 serveEye;                                 ///< the anchor that serves this frame (the DEBUG VIEW)
    float serveZone = 0.0f;

    // GPU, per mesh
    unsigned int vao = 0, positions = 0, indices = 0, partsBuf = 0, weightsBuf = 0, embBuf = 0, cmdBuf = 0, counterBuf = 0,
                 cacheBuf = 0, statsBuf = 0, logitBuf = 0, wholeCmd = 0;
    std::array<unsigned int, kRing> ringBuf{};
    std::array<std::vector<std::pair<std::uint32_t, std::uint32_t>>, kRing> ringLists{}; ///< (list, parts) per frame
    std::uint64_t submitted = 0;
    std::size_t counterBytes = 0, cmdBytes = 0, cacheBytes = 0, partBytes = 0, weightBytes = 0, embBytes = 0;
    std::uint32_t partsCount = 0, triCount = 0;

    // GPU, shared by every mesh (created once)
    bool shared = false;
    unsigned int drawProg = 0, copyProg = 0, blitProg = 0, pyrProg = 0, blitVao = 0, pyr = 0;
    unsigned int fbo = 0, colour = 0, depth = 0, baseFbo = 0, baseColour = 0, baseDepth = 0;
    int drawVp = -1, drawEye = -1, drawTint = -1, copyWords = -1, pyrSrcLod = -1;
    unsigned int triProg = 0; // mode TwoLayer180: the lean lists' triangle sums (SumLeanTriangles)
    int triPartCount = -1, triSlots = -1;
    unsigned int debugProg = 0; // DEBUG VIEW: the overlay's shader, made on first use
    int debugVp = -1, debugColour = -1;
    std::map<std::string, CullProg> cullPrograms;
    unsigned int calibQuery = 0;
    render::gl::GpuTimer timer, baseTimer;
    double lastGpuUs = -1.0, lastBaseUs = -1.0;
    std::uint64_t groupsLagged = 0, trianglesLagged = 0;

    // ---- shared GL objects -----------------------------------------------------------------------------------

    void EnsureShared() {
        if (shared) return;
        if (!render::gl::api.loaded) throw std::runtime_error("the OpenGL 4.3 helpers are not loaded (gl::Load)");
        if (!Raw().Ok()) throw std::runtime_error("the OpenGL functions of the pyramid could not be loaded");
        drawProg = rlLoadShaderProgram(kDrawVertex, kDrawFragment);
        if (drawProg == 0 || drawProg == rlGetShaderIdDefault()) throw std::runtime_error("the list draw shader failed to build");
        drawVp = rlGetLocationUniform(drawProg, "uVp");
        drawEye = rlGetLocationUniform(drawProg, "uEye");
        drawTint = rlGetLocationUniform(drawProg, "uTint");
        blitProg = rlLoadShaderProgram(kBlitVertex, kBlitFragment);
        if (blitProg == 0 || blitProg == rlGetShaderIdDefault()) throw std::runtime_error("the picture copy shader failed to build");
        copyProg = rlLoadShaderProgramCompute(rlLoadShader(kCopySource, RL_COMPUTE_SHADER));
        if (copyProg == 0) throw std::runtime_error("the counter copy shader failed to build");
        copyWords = rlGetLocationUniform(copyProg, "words");
        triProg = rlLoadShaderProgramCompute(rlLoadShader(kTriSource, RL_COMPUTE_SHADER));
        if (triProg == 0) throw std::runtime_error("the lean triangle sum shader failed to build");
        triPartCount = rlGetLocationUniform(triProg, "partCount");
        triSlots = rlGetLocationUniform(triProg, "slots");
        pyrProg = rlLoadShaderProgramCompute(rlLoadShader(kPyramidSource, RL_COMPUTE_SHADER));
        if (pyrProg == 0) throw std::runtime_error("the depth pyramid shader failed to build");
        pyrSrcLod = rlGetLocationUniform(pyrProg, "srcLod");
        blitVao = rlLoadVertexArray();

        const auto makeTarget = [](unsigned int& fb, unsigned int& col, unsigned int& dep) {
            col = rlLoadTexture(nullptr, static_cast<int>(kWidth), static_cast<int>(kHeight), RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8, 1);
            dep = rlLoadTextureDepth(static_cast<int>(kWidth), static_cast<int>(kHeight), false);
            fb = rlLoadFramebuffer();
            rlFramebufferAttach(fb, col, RL_ATTACHMENT_COLOR_CHANNEL0, RL_ATTACHMENT_TEXTURE2D, 0);
            rlFramebufferAttach(fb, dep, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
            if (!rlFramebufferComplete(fb)) throw std::runtime_error("a framebuffer of the feature is incomplete");
        };
        makeTarget(fbo, colour, depth);
        makeTarget(baseFbo, baseColour, baseDepth);

        Raw().genTextures(1, &pyr);
        Raw().bindTexture(kGlTexture2D, pyr);
        Raw().texStorage2D(kGlTexture2D, static_cast<int>(kHizLevels), kGlR32F, static_cast<int>(kHizBase), static_cast<int>(kHizBase));
        Raw().texParameteri(kGlTexture2D, kGlTexMinFilter, static_cast<int>(kGlNearest));
        Raw().texParameteri(kGlTexture2D, kGlTexMagFilter, static_cast<int>(kGlNearest));
        Raw().bindTexture(kGlTexture2D, 0);
        render::gl::api.GenQueries(1, &calibQuery);
        shared = true;
    }

    /// A cull program for one set of defines, compiled once (the defines name the network's sizes).
    const CullProg& Cull(const std::string& defines) {
        const auto found = cullPrograms.find(defines);
        if (found != cullPrograms.end()) return found->second;
        std::string text = kCullSource;
        text.insert(text.find('\n') + 1, defines);
        const unsigned int program = rlLoadShaderProgramCompute(rlLoadShader(text.c_str(), RL_COMPUTE_SHADER));
        if (program == 0) throw std::runtime_error("the network's cull shader failed to build (defines: " + defines + ")");
        CullProg p;
        p.id = program;
        p.partCount = rlGetLocationUniform(program, "partCount");
        p.cmdBase = rlGetLocationUniform(program, "cmdBase");
        p.counterSlot = rlGetLocationUniform(program, "counterSlot");
        p.triSlot = rlGetLocationUniform(program, "triSlot");
        p.view = rlGetLocationUniform(program, "view");
        p.planes = rlGetLocationUniform(program, "planes[0]");
        p.eye = rlGetLocationUniform(program, "eye");
        p.fwd = rlGetLocationUniform(program, "fwd");
        p.rig = rlGetLocationUniform(program, "rig");
        p.unit = rlGetLocationUniform(program, "unit");
        p.proj = rlGetLocationUniform(program, "proj");
        p.hizSize = rlGetLocationUniform(program, "hizSize");
        p.hizTop = rlGetLocationUniform(program, "hizTop");
        p.zcut = rlGetLocationUniform(program, "zcut");
        p.bfMargin = rlGetLocationUniform(program, "bfMargin");
        p.cacheBase = rlGetLocationUniform(program, "cacheBase");
        p.keyTag = rlGetLocationUniform(program, "keyTag");
        p.v4Flags = rlGetLocationUniform(program, "v4Flags");
        p.frameIdx = rlGetLocationUniform(program, "frameIdx");
        p.verifyMod = rlGetLocationUniform(program, "verifyMod");
        p.fallbackLimit = rlGetLocationUniform(program, "fallbackLimit");
        return cullPrograms.emplace(defines, p).first->second;
    }

    [[nodiscard]] std::string NetDefines() const {
        return "#define NIN " + std::to_string(cpu.net.nIn) + "\n#define H1 " + std::to_string(cpu.net.h1) + "\n#define H2 " +
               std::to_string(cpu.net.h2) + "\n#define EMB " + std::to_string(std::max<std::uint32_t>(cpu.net.emb, 1u)) + "\n";
    }

    // ---- per mesh GPU objects --------------------------------------------------------------------------------

    void ReleaseMesh() {
        if (positions != 0) rlUnloadVertexBuffer(positions);
        if (indices != 0) rlUnloadVertexBuffer(indices);
        if (vao != 0) rlUnloadVertexArray(vao);
        for (unsigned int* b : { &partsBuf, &weightsBuf, &embBuf, &cmdBuf, &counterBuf, &cacheBuf, &statsBuf, &logitBuf, &wholeCmd }) {
            if (*b != 0) rlUnloadShaderBuffer(*b);
            *b = 0;
        }
        for (unsigned int& b : ringBuf) {
            if (b != 0) rlUnloadShaderBuffer(b);
            b = 0;
        }
        vao = positions = indices = 0;
        for (auto& l : ringLists) l.clear();
        submitted = 0;
        loaded = false;
        lean = nullptr;
    }

    void UploadMesh() {
        const scene::GroupedMesh& g = cpu.grouped;
        partsCount = cpu.parts;
        triCount = cpu.tris;
        partBytes = cpu.table.size() * sizeof(PartGpu);
        weightBytes = cpu.net.w.size() * sizeof(float);
        embBytes = cpu.net.e.size() * sizeof(float);
        cmdBytes = std::size_t{ kSlots } * partsCount * kCmdBytes;
        counterBytes = std::size_t{ 2 } * kSlots * sizeof(std::uint32_t);
        cacheBytes = std::size_t{ partsCount } * kSlots * sizeof(std::uint32_t);

        vao = rlLoadVertexArray();
        rlEnableVertexArray(vao);
        positions = rlLoadVertexBuffer(g.positions.data(), static_cast<int>(g.positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        indices = rlLoadVertexBufferElement(g.indices.data(), static_cast<int>(g.indices.size() * sizeof(std::uint32_t)), false);
        rlDisableVertexArray();
        render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

        const std::vector<std::uint32_t> zeros(std::max<std::size_t>(counterBytes / 4, cacheBytes / 4) + 8, 0u);
        partsBuf = rlLoadShaderBuffer(static_cast<unsigned int>(partBytes), cpu.table.data(), RL_STATIC_DRAW);
        weightsBuf = rlLoadShaderBuffer(static_cast<unsigned int>(weightBytes), cpu.net.w.data(), RL_STATIC_DRAW);
        embBuf = rlLoadShaderBuffer(static_cast<unsigned int>(std::max<std::size_t>(embBytes, 4)), cpu.net.e.data(), RL_STATIC_DRAW);
        cmdBuf = rlLoadShaderBuffer(static_cast<unsigned int>(cmdBytes), nullptr, RL_DYNAMIC_DRAW);
        counterBuf = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes), zeros.data(), RL_DYNAMIC_DRAW);
        for (unsigned int& b : ringBuf) b = rlLoadShaderBuffer(static_cast<unsigned int>(counterBytes), zeros.data(), RL_DYNAMIC_DRAW);
        cacheBuf = rlLoadShaderBuffer(static_cast<unsigned int>(std::max<std::size_t>(cacheBytes, 4)), zeros.data(), RL_DYNAMIC_DRAW);
        statsBuf = rlLoadShaderBuffer(32, zeros.data(), RL_DYNAMIC_DRAW);
        logitBuf = rlLoadShaderBuffer(static_cast<unsigned int>(std::size_t{ partsCount } * 4), nullptr, RL_DYNAMIC_DRAW);
        // The baseline: one indirect command for the whole mesh (count, 1 instance, first 0, base vertex 0, base instance 0).
        const std::uint32_t whole[5] = { 3 * triCount, 1, 0, 0, 0 };
        wholeCmd = rlLoadShaderBuffer(sizeof whole, whole, RL_STATIC_DRAW);
        const bool ok = partsBuf && weightsBuf && embBuf && cmdBuf && counterBuf && cacheBuf && statsBuf && logitBuf && wholeCmd &&
                        positions && indices && vao && ringBuf[0] && ringBuf[kRing - 1];
        if (!ok) throw std::runtime_error("GPU buffer creation failed for " + cpu.name);
    }

    // ---- camera -----------------------------------------------------------------------------------------------

    [[nodiscard]] CamState MakeCam(Cam cam) const {
        const float dc = Len(cam.eye - cpu.centre);
        cam.nearZ = std::max(0.02f * cpu.radius, (dc - cpu.radius) * 0.95f);
        cam.farZ = (dc + cpu.radius) * 1.05f;
        CamState c;
        c.cam = cam;
        c.view = ViewMatrix(cam);
        c.proj = ProjMatrix(cam, aspect); // the frame's own aspect: a square projection stretched a wide window
        c.vp = Mul(c.proj, c.view);
        c.planes = FrustumPlanes(c.vp);
        c.fwd = Norm(cam.target - cam.eye);
        return c;
    }

    /// The camera of frame k of view v of the recorded path: the held-out pose swept out and back about its up axis.
    [[nodiscard]] Cam PathPose(std::size_t v, std::uint32_t k) const {
        const Cam& pose = cpu.poses[cpu.rows[v]];
        Vec3 r, u, f;
        Axes(pose, r, u, f);
        Cam cam = pose;
        cam.eye = RotateAbout(pose.eye, pose.target, u, PathOffsetDeg(static_cast<int>(k), static_cast<int>(GpuVisibility149::kPathFrames), GpuVisibility149::kPathAmpDeg));
        return cam;
    }

    // ---- GL helpers ---------------------------------------------------------------------------------------------

    /// M4 is column-major (m[col * 4 + row]). raylib's Matrix stores its fields row by row (m0, m4, m8, m12, ...), so a
    /// raw memcpy transposed the matrix and the free camera warped the scene (owner, 2026-12-02). Assign by name:
    /// raylib's mN is element N of the column-major order that rlSetUniformMatrix uploads.
    static void ToRlMatrix(const M4& m, Matrix& out) {
        out.m0 = m[0]; out.m1 = m[1]; out.m2 = m[2]; out.m3 = m[3];
        out.m4 = m[4]; out.m5 = m[5]; out.m6 = m[6]; out.m7 = m[7];
        out.m8 = m[8]; out.m9 = m[9]; out.m10 = m[10]; out.m11 = m[11];
        out.m12 = m[12]; out.m13 = m[13]; out.m14 = m[14]; out.m15 = m[15];
    }

    [[nodiscard]] float Margin(const CamState& c) const {
        const float focal = std::min(c.proj[0] * static_cast<float>(kWidth), c.proj[5] * static_cast<float>(kHeight)) * 0.5f;
        return kSnapPx / focal;
    }

    /// The caller's bound framebuffer and viewport: saved before this feature binds its own targets, restored after.
    struct CallerTarget {
        int fb = 0;
        int vp[4] = { 0, 0, 0, 0 };
    };
    CallerTarget SaveCaller() const {
        CallerTarget c;
        Raw().getIntegerv(kGlFramebufferBinding, &c.fb);
        Raw().getIntegerv(kGlViewport, c.vp);
        return c;
    }
    static void RestoreCaller(const CallerTarget& c) {
        rlEnableFramebuffer(static_cast<unsigned int>(c.fb));
        rlViewport(c.vp[0], c.vp[1], c.vp[2], c.vp[3]);
    }

    void BindFrame(unsigned int target) const {
        rlEnableFramebuffer(target);
        rlViewport(0, 0, static_cast<int>(kWidth), static_cast<int>(kHeight));
    }

    void ClearTarget() const {
        rlClearColor(0, 0, 0, 255);
        rlClearScreenBuffers();
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
    }

    /// The depth pyramid of the method's depth (last frame's). Four dispatches, one per level.
    void BuildPyramid() {
        rlDisableFramebuffer(); // the depth texture is read, not drawn into
        for (unsigned int level = 0; level < kHizLevels; ++level) {
            const int dims = static_cast<int>(kHizBase >> level);
            const unsigned int src = level == 0 ? depth : pyr;
            const int lod = level == 0 ? 0 : static_cast<int>(level) - 1;
            Raw().activeTexture(kGlTexture0);
            Raw().bindTexture(kGlTexture2D, src);
            Raw().bindImageTexture(0, pyr, level, 0, 0, kGlWriteOnly, kGlR32F);
            rlEnableShader(pyrProg);
            rlSetUniform(pyrSrcLod, &lod, RL_SHADER_UNIFORM_INT, 1);
            rlComputeShaderDispatch(static_cast<unsigned int>(dims / 8), static_cast<unsigned int>(dims / 8), 1);
            rlDisableShader();
            render::gl::api.MemoryBarrier(render::gl::kFetchBarrier | kBarrierShaderImage);
        }
        Raw().bindTexture(kGlTexture2D, 0);
    }

    void SetCullUniforms(const CullProg& p, const CamState& cull, std::uint32_t listSlot, std::uint32_t cacheSlot,
                         const Decision& dec) const {
        const int parts = static_cast<int>(partsCount);
        const int cmdBaseV = static_cast<int>(listSlot * partsCount);
        const int counterV = static_cast<int>(listSlot);
        const int triV = static_cast<int>(kSlots + listSlot);
        const int cacheBaseV = static_cast<int>(cacheSlot * partsCount);
        const int hizTop = static_cast<int>(kHizLevels) - 1;
        const float hiz = static_cast<float>(kHizBase);
        const float hizSize[2] = { hiz, hiz };
        const float proj[4] = { cull.proj[0], cull.proj[5], cull.cam.nearZ, cull.cam.farZ };
        const float eye[3] = { cull.cam.eye.x, cull.cam.eye.y, cull.cam.eye.z };
        const float fwd[3] = { cull.fwd.x, cull.fwd.y, cull.fwd.z };
        const float rig[3] = { cpu.rig.x, cpu.rig.y, cpu.rig.z };
        float planes[24];
        for (int i = 0; i < 6; ++i)
            for (int k = 0; k < 4; ++k) planes[i * 4 + k] = cull.planes[static_cast<std::size_t>(i)][static_cast<std::size_t>(k)];
        const float zcut = cpu.zcut;
        const float margin = Margin(cull);
        const int verify = static_cast<int>(kVerifyMod);
        const int fallback = static_cast<int>(kFallbackLimit);
        const int tag = static_cast<int>(dec.keyTag), flags = static_cast<int>(dec.v4Flags), frameI = static_cast<int>(dec.frameIdx);
        rlSetUniform(p.partCount, &parts, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.cmdBase, &cmdBaseV, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.counterSlot, &counterV, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.triSlot, &triV, RL_SHADER_UNIFORM_INT, 1);
        Matrix view;
        ToRlMatrix(cull.view, view);
        rlSetUniformMatrix(p.view, view);
        rlSetUniform(p.planes, planes, RL_SHADER_UNIFORM_VEC4, 6);
        rlSetUniform(p.eye, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(p.fwd, fwd, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(p.rig, rig, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(p.unit, &cpu.unit, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(p.proj, proj, RL_SHADER_UNIFORM_VEC4, 1);
        rlSetUniform(p.hizSize, hizSize, RL_SHADER_UNIFORM_VEC2, 1);
        rlSetUniform(p.hizTop, &hizTop, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.zcut, &zcut, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(p.bfMargin, &margin, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(p.cacheBase, &cacheBaseV, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.keyTag, &tag, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.v4Flags, &flags, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.frameIdx, &frameI, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.verifyMod, &verify, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.fallbackLimit, &fallback, RL_SHADER_UNIFORM_INT, 1);
    }

    /// The cull of one frame: zero the list's counters, bind, dispatch, barrier before the draw reads the list.
    void RunCull(const Decision& dec) {
        const CullProg& p = dec.v4 ? Cull("#define V4\n" + NetDefines()) : Cull("#define NET_ALL\n" + NetDefines());
        const std::uint32_t zero = 0;
        rlUpdateShaderBuffer(counterBuf, &zero, sizeof zero, 4 * dec.listSlot);
        rlUpdateShaderBuffer(counterBuf, &zero, sizeof zero, 4 * (kSlots + dec.listSlot));
        rlBindShaderBuffer(cmdBuf, 1);
        rlBindShaderBuffer(counterBuf, 2);
        rlBindShaderBuffer(partsBuf, 0);
        rlBindShaderBuffer(weightsBuf, 3);
        rlBindShaderBuffer(embBuf, 4);
        if (dec.v4) {
            rlBindShaderBuffer(cacheBuf, 5);
            rlBindShaderBuffer(statsBuf, 6);
            Raw().activeTexture(kGlTexture0);
            Raw().bindTexture(kGlTexture2D, pyr);
        }
        rlEnableShader(p.id);
        SetCullUniforms(p, dec.cullCam, dec.listSlot, dec.cacheSlot, dec);
        rlComputeShaderDispatch((partsCount + 63) / 64, 1, 1);
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
    }

    /// One indirect multi-draw of a list (the count comes from the counter buffer, on the GPU).
    void DrawList(const CamState& c, std::uint32_t listSlot) {
        rlEnableShader(drawProg);
        Matrix vp;
        ToRlMatrix(c.vp, vp);
        rlSetUniformMatrix(drawVp, vp);
        const float eye[3] = { c.cam.eye.x, c.cam.eye.y, c.cam.eye.z };
        const float tint[3] = { kTints[mesh % 9][0], kTints[mesh % 9][1], kTints[mesh % 9][2] };
        rlSetUniform(drawEye, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(drawTint, tint, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao);
        render::gl::api.BindBuffer(render::gl::kIndirectBuffer, cmdBuf);
        render::gl::api.BindBuffer(render::gl::kParameterBuffer, counterBuf);
        const std::size_t firstCommand = std::size_t{ listSlot } * partsCount;
        render::gl::api.MultiDrawElementsIndirectCount(render::gl::kTriangles, render::gl::kUnsignedInt,
                                                       reinterpret_cast<const void*>(std::size_t{ kCmdBytes } * firstCommand),
                                                       static_cast<std::ptrdiff_t>(4) * listSlot, static_cast<int>(partsCount),
                                                       static_cast<int>(kCmdBytes));
        render::gl::api.BindBuffer(render::gl::kIndirectBuffer, 0);
        render::gl::api.BindBuffer(render::gl::kParameterBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }

    /// The whole mesh in one draw (the baseline), into the bound framebuffer.
    void DrawWhole(const CamState& c) {
        rlEnableShader(drawProg);
        Matrix vp;
        ToRlMatrix(c.vp, vp);
        rlSetUniformMatrix(drawVp, vp);
        const float eye[3] = { c.cam.eye.x, c.cam.eye.y, c.cam.eye.z };
        const float tint[3] = { kTints[mesh % 9][0], kTints[mesh % 9][1], kTints[mesh % 9][2] };
        rlSetUniform(drawEye, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(drawTint, tint, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao);
        render::gl::api.BindBuffer(render::gl::kIndirectBuffer, wholeCmd);
        render::gl::api.MultiDrawElementsIndirect(render::gl::kTriangles, render::gl::kUnsignedInt, nullptr, 1, 0);
        render::gl::api.BindBuffer(render::gl::kIndirectBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }

    // ---- mode TwoLayer180 -------------------------------------------------------------------------------------------

    /// The defines of the lean pass for the loaded mesh: the list layout and the network's sizes (as the cull's).
    [[nodiscard]] std::string LeanDefines() const {
        return "#define KSLOTS " + std::to_string(kSlots) + "\n#define MAX_RUNS " + std::to_string(twolayer180::kMaxRuns) +
               "\n" + NetDefines();
    }

    /// The lean pass of the loaded mesh's network sizes: built once per size (never per frame). A failure leaves lean
    /// null: the mode then runs as V2, and the panel says so (no stand-in network).
    void EnsureLean() {
        lean = nullptr;
        if (!loaded) return;
        try {
            const std::string key = LeanDefines();
            const auto found = leanPrograms.find(key);
            if (found != leanPrograms.end()) {
                lean = &found->second;
                return;
            }
            if (!Lean().Ok()) throw std::runtime_error("the lean pass needs glDrawArraysInstanced, glEnable and glDisable");
            std::string text = kLeanVertex;
            text.insert(text.find('\n') + 1, key);
            LeanProg p;
            p.id = rlLoadShaderProgram(text.c_str(), kLeanFragment);
            if (p.id == 0 || p.id == rlGetShaderIdDefault()) throw std::runtime_error("the lean network pass failed to build");
            p.partCount = rlGetLocationUniform(p.id, "partCount");
            p.lists = rlGetLocationUniform(p.id, "lists[0]");
            p.eyes = rlGetLocationUniform(p.id, "eyes[0]");
            p.fwds = rlGetLocationUniform(p.id, "fwds[0]");
            p.rig = rlGetLocationUniform(p.id, "rig");
            p.unit = rlGetLocationUniform(p.id, "unit");
            p.zcut = rlGetLocationUniform(p.id, "zcut");
            lean = &leanPrograms.emplace(key, p).first->second;
        } catch (const std::exception& e) {
            std::printf("[NOSP] 149 mode 180: the lean pass is not available (%s); the mode runs as V2\n", e.what());
            lean = nullptr;
        }
    }

    /// The lean pass of a decided frame: the frame's network runs (layer 1's miss, then the prefetches) in ONE pass. Each
    /// run's list counter is reset first, the pass writes the kept parts, and a barrier orders the draw after it. Nothing
    /// is read back.
    void LeanPass(const Decision& dec) {
        const LeanProg& p = *lean;
        const std::uint32_t zero = 0;
        for (std::uint32_t i = 0; i < dec.leanCount; ++i) {
            rlUpdateShaderBuffer(counterBuf, &zero, sizeof zero, 4 * dec.leanList[i]);
        }
        rlBindShaderBuffer(cmdBuf, 1);
        rlBindShaderBuffer(counterBuf, 2);
        rlBindShaderBuffer(partsBuf, 0);
        rlBindShaderBuffer(weightsBuf, 3);
        rlBindShaderBuffer(embBuf, 4);
        rlEnableShader(p.id);
        const int parts = static_cast<int>(partsCount);
        const int runs = static_cast<int>(dec.leanCount);
        int lists[twolayer180::kMaxRuns] = {};
        float eyes[3 * twolayer180::kMaxRuns] = {};
        float fwds[3 * twolayer180::kMaxRuns] = {};
        for (std::uint32_t i = 0; i < dec.leanCount; ++i) {
            lists[i] = static_cast<int>(dec.leanList[i]);
            eyes[3 * i] = dec.leanEye[i].x;
            eyes[3 * i + 1] = dec.leanEye[i].y;
            eyes[3 * i + 2] = dec.leanEye[i].z;
            fwds[3 * i] = dec.leanFwd[i].x;
            fwds[3 * i + 1] = dec.leanFwd[i].y;
            fwds[3 * i + 2] = dec.leanFwd[i].z;
        }
        const float rig[3] = { cpu.rig.x, cpu.rig.y, cpu.rig.z };
        const float zcut = cpu.zcut;
        rlSetUniform(p.partCount, &parts, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(p.lists, lists, RL_SHADER_UNIFORM_INT, runs);
        rlSetUniform(p.eyes, eyes, RL_SHADER_UNIFORM_VEC3, runs);
        rlSetUniform(p.fwds, fwds, RL_SHADER_UNIFORM_VEC3, runs);
        rlSetUniform(p.rig, rig, RL_SHADER_UNIFORM_VEC3, 1);
        rlSetUniform(p.unit, &cpu.unit, RL_SHADER_UNIFORM_FLOAT, 1);
        rlSetUniform(p.zcut, &zcut, RL_SHADER_UNIFORM_FLOAT, 1);
        rlEnableVertexArray(blitVao); // no attributes: the points read none, the shader reads the part by vertex id
        Lean().enable(kGlRasterizerDiscard);
        Lean().drawArraysInstanced(kGlPoints, 0, parts, runs);
        Lean().disable(kGlRasterizerDiscard);
        rlDisableVertexArray();
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | render::gl::kCommandBarrier);
    }

    /// Mode TwoLayer180's host decision for this frame (the rule of TwoLayer180.hpp): the list it draws and its network
    /// runs. Also the V2 shadow count of the panel (the misses winner 160's V2 would have had on this path).
    void DecideTwoLayer(const Cam& cam, Decision& nd) {
        const Vec3 eye = cam.eye;
        if (!v2ShadowHave || !InsideBall(eye, v2ShadowEye, cpu.rig, ZoneParams{ kZoneWinner, kShells })) {
            v2ShadowHave = true;
            v2ShadowEye = eye;
            ++v2Misses;
        }
        const twolayer180::Vec3f e{ eye.x, eye.y, eye.z };
        const twolayer180::Vec3f rig{ cpu.rig.x, cpu.rig.y, cpu.rig.z };
        const twolayer180::Frame f = two.Step(e, rig, frame);
        nd.lean = true;
        nd.listSlot = f.drawList;
        nd.leanCount = f.runCount;
        nd.netRun = f.runCount > 0;
        for (std::uint32_t i = 0; i < f.runCount; ++i) {
            nd.leanList[i] = f.runs[i].list;
            nd.leanEye[i] = Vec3{ f.runs[i].eye.x, f.runs[i].eye.y, f.runs[i].eye.z };
            nd.leanFwd[i] = Norm(cam.target - nd.leanEye[i]); // the view direction, as MakeCam computes it
        }
        serveEye = Vec3{ f.servingEye.x, f.servingEye.y, f.servingEye.z };
        serveZone = f.servingZoneDeg;
    }

    /// The method's GL side of a frame: pyramid if decided, the cull if it runs, the list's draw into the method's
    /// framebuffer, and the counter copy for the panel. The caller times it.
    void RunMethod(const Decision& dec, const CamState& c) {
        if (dec.lean) {
            // mode TwoLayer180: the frame's network runs in one lean pass, then the list it draws
            if (dec.leanCount > 0) LeanPass(dec); // the winner submits only when there is a run
            BindFrame(fbo);
            ClearTarget();
            DrawList(c, dec.listSlot);
            return;
        }
        if (dec.pyramid) BuildPyramid();
        BindFrame(fbo);
        if (dec.cullNow) {
            RunCull(dec);
            BindFrame(fbo);
        }
        ClearTarget();
        DrawList(c, dec.listSlot);
    }

    /// Mode TwoLayer180, untimed: the triangle word of every lean list, summed from its commands (after the lean pass,
    /// which keeps no triangle count). One workgroup per list; the barrier orders the copy after it.
    void SumLeanTriangles() {
        const int parts = static_cast<int>(partsCount);
        const int slots = static_cast<int>(kSlots);
        rlBindShaderBuffer(cmdBuf, 1);
        rlBindShaderBuffer(counterBuf, 2);
        rlEnableShader(triProg);
        rlSetUniform(triPartCount, &parts, RL_SHADER_UNIFORM_INT, 1);
        rlSetUniform(triSlots, &slots, RL_SHADER_UNIFORM_INT, 1);
        rlComputeShaderDispatch(static_cast<unsigned int>(kSlots), 1, 1);
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier);
    }

    /// The panel's counts for this frame: a copy of the counter words into the ring. It runs after the timed query,
    /// as the baseline has no such copy (instrumentation, not part of the method); the counts are read a few frames late.
    void CountFrame(const Decision& dec) {
        const std::uint32_t slot = static_cast<std::uint32_t>(submitted % kRing);
        if (dec.lean) SumLeanTriangles();
        rlBindShaderBuffer(counterBuf, 0);
        rlBindShaderBuffer(ringBuf[slot], 1);
        rlEnableShader(copyProg);
        const int words = static_cast<int>(2 * kSlots);
        rlSetUniform(copyWords, &words, RL_SHADER_UNIFORM_INT, 1);
        rlComputeShaderDispatch((2 * kSlots + 63) / 64, 1, 1);
        rlDisableShader();
        render::gl::api.MemoryBarrier(render::gl::kStorageBarrier | kBarrierBufferUpdate);
        ringLists[slot].assign(1, { dec.listSlot, partsCount });
        ++submitted;
    }

    /// Caches start empty (a new view, a new mode). V4's cache and stats are cleared when the frame is primed.
    void ResetCaches() {
        std::fill(slotFull.begin(), slotFull.end(), std::uint8_t{ 0 });
        std::fill(slotKey.begin(), slotKey.end(), std::uint64_t{ 0 });
        haveLast = false;
        anchorFull.fill(0);
        ringNext = 0;
        frame = 0;
        netRunsView = 0;
        needPrime = true;
        two.Reset(twoCfg); // mode TwoLayer180: a new view starts its lists and history empty
        v2ShadowHave = false;
        v2Misses = 0;
    }

    /// Untimed: V4's cache and stats cleared, the whole mesh drawn at this frame's camera, the pyramid built from it.
    void Prime() {
        if (!loaded) return;
        const CallerTarget caller = SaveCaller();
        const std::vector<std::uint32_t> zeros(cacheBytes / 4 + 8, 0u);
        rlUpdateShaderBuffer(cacheBuf, zeros.data(), static_cast<unsigned int>(cacheBytes), 0);
        rlUpdateShaderBuffer(statsBuf, zeros.data(), 32, 0);
        BindFrame(fbo);
        ClearTarget();
        DrawWhole(cur);
        BuildPyramid();
        RestoreCaller(caller);
        needPrime = false;
    }

    /// V4's cost gate (the winner's CalibrateV4): the miss frame with the network against the miss frame with the
    /// pyramid, each timed on the GPU over a 64-frame path of misses, 4 repeats (the first is dropped).
    void Calibrate() {
        const CallerTarget caller = SaveCaller();
        for (int m = 1; m >= 0; --m) {
            double best = 0.0;
            for (int rep = 0; rep < 4; ++rep) {
                ResetCaches();
                Prime();
                Raw().finish();
                render::gl::api.BeginQuery(render::gl::kTimeElapsed, calibQuery);
                for (std::uint32_t k = 0; k < GpuVisibility149::kPathFrames; ++k) {
                    const CamState ck = MakeCam(PathPose(0, k));
                    Decision cd;
                    cd.cullNow = true;
                    cd.v4 = true;
                    cd.pyramid = m == 0;
                    cd.v4Flags = m == 1 ? 1u : 0u;
                    cd.keyTag = ZoneTag(1000 + k);
                    cd.frameIdx = k;
                    cd.cullCam = ck;
                    RunMethod(cd, ck);
                }
                render::gl::api.EndQuery(render::gl::kTimeElapsed);
                std::uint64_t ns = 0;
                render::gl::api.GetQueryObjectui64v(calibQuery, render::gl::kQueryResult, &ns);
                const double per = static_cast<double>(ns) / static_cast<double>(GpuVisibility149::kPathFrames);
                if (rep > 0 && (best == 0.0 || per < best)) best = per;
            }
            (m == 1 ? calibModelNs : calibExactNs) = best;
        }
        v4Miss = calibModelNs <= calibExactNs ? 1 : 0;
        ResetCaches();
        RestoreCaller(caller);
    }

    /// The panel's counts of the frame a few submits back (the GPU has finished it).
    void ReadLagged() {
        if (submitted <= kLag) {
            groupsLagged = trianglesLagged = 0;
            return;
        }
        const std::uint64_t frameIdx = submitted - 1 - kLag;
        const std::uint32_t slot = static_cast<std::uint32_t>(frameIdx % kRing);
        std::vector<std::uint32_t> words(2 * kSlots, 0u);
        rlReadShaderBuffer(ringBuf[slot], words.data(), static_cast<unsigned int>(counterBytes), 0);
        std::uint64_t groups = 0, triangles = 0;
        for (const auto& [list, parts] : ringLists[slot]) {
            const std::uint32_t n = std::min(words[list], parts);
            if (n == 0) continue;
            groups += n;
            triangles += words[kSlots + list];
        }
        groupsLagged = groups;
        trianglesLagged = triangles;
    }

    /// DEBUG VIEW: the list the frame drew (the same indirect draw as DrawList), drawn again as a translucent fill, then as
    /// wire edges. Reads nothing back; the counts and the lists are the ones the frame's picture used.
    bool DebugDraw(const float fill[4], const float edge[4]) {
        if (debugProg == 0) {
            debugProg = rlLoadShaderProgram(kDebugVertex, kDebugFragment);
            if (debugProg == 0 || debugProg == rlGetShaderIdDefault()) {
                debugProg = 0;
                return false;
            }
            debugVp = rlGetLocationUniform(debugProg, "uVp");
            debugColour = rlGetLocationUniform(debugProg, "uColor");
        }
        rlDrawRenderBatchActive();
        rlEnableColorBlend();
        rlSetBlendMode(RL_BLEND_ALPHA);
        rlDisableDepthTest(); // the picture is a copy: there is no depth to test against
        rlDisableDepthMask();
        rlDisableBackfaceCulling();
        rlEnableShader(debugProg);
        Matrix vp;
        ToRlMatrix(cur.vp, vp);
        rlSetUniformMatrix(debugVp, vp);
        rlEnableVertexArray(vao);
        for (const bool wire : { false, true }) {
            rlSetUniform(debugColour, wire ? edge : fill, RL_SHADER_UNIFORM_VEC4, 1);
            if (wire) rlEnableWireMode();
            render::gl::api.BindBuffer(render::gl::kIndirectBuffer, cmdBuf);
            render::gl::api.BindBuffer(render::gl::kParameterBuffer, counterBuf);
            const std::size_t firstCommand = std::size_t{ d.listSlot } * partsCount;
            render::gl::api.MultiDrawElementsIndirectCount(render::gl::kTriangles, render::gl::kUnsignedInt,
                                                           reinterpret_cast<const void*>(std::size_t{ kCmdBytes } * firstCommand),
                                                           static_cast<std::ptrdiff_t>(4) * d.listSlot, static_cast<int>(partsCount),
                                                           static_cast<int>(kCmdBytes));
            render::gl::api.BindBuffer(render::gl::kIndirectBuffer, 0);
            render::gl::api.BindBuffer(render::gl::kParameterBuffer, 0);
            rlDrawRenderBatchActive();
            if (wire) rlDisableWireMode();
        }
        rlDisableVertexArray();
        rlDisableShader();
        rlEnableDepthMask();
        rlDisableBackfaceCulling(); // Submit leaves culling and depth test off after its copy
        return true;
    }

    void Unload() {
        ReleaseMesh();
        cpu = MeshCpu{};
        loaded = false;
        mesh = -1;
    }

    /// The shared objects (programs, framebuffers, pyramid): released with the feature.
    void ReleaseShared() {
        if (!shared) return;
        if (drawProg != 0) rlUnloadShaderProgram(drawProg);
        if (blitProg != 0) rlUnloadShaderProgram(blitProg);
        if (copyProg != 0) rlUnloadShaderProgram(copyProg);
        if (triProg != 0) rlUnloadShaderProgram(triProg);
        if (pyrProg != 0) rlUnloadShaderProgram(pyrProg);
        if (debugProg != 0) rlUnloadShaderProgram(debugProg);
        debugProg = 0;
        for (auto& kv : cullPrograms) rlUnloadShaderProgram(kv.second.id);
        for (auto& kv : leanPrograms) rlUnloadShaderProgram(kv.second.id);
        leanPrograms.clear();
        lean = nullptr;
        if (blitVao != 0) rlUnloadVertexArray(blitVao);
        for (unsigned int fb : { fbo, baseFbo }) {
            if (fb != 0) rlUnloadFramebuffer(fb);
        }
        for (unsigned int t : { colour, depth, baseColour, baseDepth, pyr }) {
            if (t != 0) rlUnloadTexture(t);
        }
        cullPrograms.clear();
        drawProg = blitProg = copyProg = triProg = pyrProg = blitVao = 0;
        fbo = colour = depth = baseFbo = baseColour = baseDepth = pyr = 0;
        shared = false;
    }
};

// ---- the public class --------------------------------------------------------------------------------------------

const char* GpuVisModeName(GpuVisMode m) noexcept {
    switch (m) {
    case GpuVisMode::V1: return "V1 network every frame";
    case GpuVisMode::V2: return "V2 onion, zone 2 deg (160)";
    case GpuVisMode::V3: return "V3 cell table (149 winner)";
    case GpuVisMode::V4: return "V4 exact tests, occlusion cache";
    case GpuVisMode::Onion165: return "165 onion, 4 anchors, 4 deg";
    case GpuVisMode::TwoLayer180: return "180 two-layer onion (lean pass)";
    }
    return "?";
}

GpuVisibility149::GpuVisibility149() : impl_(std::make_unique<Impl>()) {}

GpuVisibility149::~GpuVisibility149() {
    impl_->Unload();
    impl_->ReleaseShared();
}

const char* GpuVisibility149::MeshName(int mesh) noexcept {
    if (dataroot::ActiveFor("149")) return mesh == 0 ? dataroot::ActiveSession().meshName.c_str() : "?"; // a session: its one mesh
    if (mesh < 0 || mesh >= kMeshCount) return "?";
    return kMeshNames[mesh];
}

bool GpuVisibility149::Load(int mesh, std::string& error, const ProgressFn& progress) {
    if (mesh < 0 || mesh >= kMeshCount) {
        error = "no such mesh " + std::to_string(mesh);
        return false;
    }
    Impl& s = *impl_;
    s.Unload();
    try {
        s.EnsureShared();
        s.mesh = mesh;
        s.cpu = LoadMeshCpu(mesh, progress);
        s.UploadMesh();
        s.loaded = true;
        s.ResetCaches();
        s.v4Miss = -1;
        s.needPrime = true;
        if (s.mode == GpuVisMode::TwoLayer180) s.EnsureLean();
        if (progress) progress("ready", 1.0f);
        std::printf("[NOSP] 149 %s: %u parts, %u triangles, net %u->%u->%u, extra %.1f MB\n", s.cpu.name.c_str(), s.partsCount,
                    s.triCount, s.cpu.net.nIn, s.cpu.net.h1, s.cpu.net.h2, static_cast<double>(ExtraBytes()) / (1024.0 * 1024.0));
        if (std::getenv("NOSP_149_SAME_ANSWERS") != nullptr) {
            std::string report, err;
            const bool ok = SameAnswers(report, err);
            std::printf("[NOSP] 149 same answers %s: %s %s\n", ok ? "ok" : "FAILED", report.c_str(), err.c_str());
        }
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        s.Unload();
        return false;
    }
}

void GpuVisibility149::Unload() { impl_->Unload(); }

bool GpuVisibility149::Loaded() const noexcept { return impl_->loaded; }

int GpuVisibility149::Mesh() const noexcept { return impl_->mesh; }

std::uint32_t GpuVisibility149::Parts() const noexcept { return impl_->partsCount; }

std::uint32_t GpuVisibility149::Triangles() const noexcept { return impl_->triCount; }

void GpuVisibility149::SetMode(GpuVisMode m) noexcept {
    impl_->mode = m;
    impl_->ResetCaches();
    if (m == GpuVisMode::TwoLayer180) impl_->EnsureLean(); // built here, not in the first frame's Decide
}

void GpuVisibility149::SetOnion(int anchors, float zoneDeg) noexcept {
    impl_->onionAnchors = std::clamp(anchors, 1, kMaxAnchors);
    impl_->onionZone = zoneDeg > 0.0f ? zoneDeg : kZoneOnion;
    impl_->ResetCaches();
}

int GpuVisibility149::OnionAnchors() const noexcept { return impl_->onionAnchors; }

float GpuVisibility149::OnionZoneDeg() const noexcept { return impl_->onionZone; }

GpuVisMode GpuVisibility149::Mode() const noexcept { return impl_->mode; }

void GpuVisibility149::Decide(const Camera3D& camera, float aspect) {
    Impl& s = *impl_;
    if (!s.loaded) return;
    // The picture's own aspect (the winner's run used a square frame). With 1 here a 16:9 window was drawn stretched
    // sideways and the view warped as the free camera turned (owner, 2026-12-02). The frustum planes follow the same
    // projection, so the culling matches what is drawn.
    s.aspect = (aspect > 0.0f && std::isfinite(aspect)) ? aspect : 1.0f;
    Cam cam;
    cam.eye = FromRl(camera.position);
    cam.target = FromRl(camera.target);
    cam.up = FromRl(camera.up);
    cam.fovy = camera.fovy;
    s.cur = s.MakeCam(cam);
    if (s.mode == GpuVisMode::V4 && s.v4Miss < 0) s.Calibrate(); // untimed start-up, as the winner

    const auto t0 = std::chrono::steady_clock::now();
    const Vec3 eye = cam.eye;
    if (s.havePrev && Len(eye - s.prevEye) > kJumpUnits * s.cpu.unit) s.ResetCaches();
    s.havePrev = true;
    s.prevEye = eye;

    Decision nd;
    nd.cullCam = s.cur;
    switch (s.mode) {
    case GpuVisMode::V1:
        nd.netRun = nd.cullNow = true;
        break;
    case GpuVisMode::TwoLayer180:
        if (s.lean != nullptr) {
            s.DecideTwoLayer(cam, nd);
            break;
        }
        [[fallthrough]]; // no lean pass for this network size: the mode runs as V2
    case GpuVisMode::V2:
        // The zone test: the network runs only when the camera has left the stored answer's ball.
        if (!s.haveLast || !InsideBall(eye, s.lastEye, s.cpu.rig, ZoneParams{ kZoneWinner, kShells })) {
            nd.netRun = nd.cullNow = true;
            s.haveLast = true;
            s.lastEye = eye;
        }
        break;
    case GpuVisMode::V3: {
        // The cell lookup; a miss also builds the camera of the cell centre for the network's cull.
        const ZoneParams z{ kZoneWinner, kShells };
        const std::uint64_t key = ZoneKey(eye, s.cpu.rig, s.cpu.unit, z);
        const std::uint32_t slot = ZoneSlot(key, kSlots);
        if (s.slotFull[slot] == 0 || s.slotKey[slot] != key) {
            Cam centre = cam;
            centre.eye = ZoneCentreEye(key, s.cpu.rig, s.cpu.unit, z);
            nd.cullCam = s.MakeCam(centre);
            nd.netRun = nd.cullNow = true;
            s.slotFull[slot] = 1;
            s.slotKey[slot] = key;
        }
        nd.listSlot = slot;
        break;
    }
    case GpuVisMode::V4: {
        const ZoneParams z{ kZoneWinner, kShells };
        const std::uint64_t key = ZoneKey(eye, s.cpu.rig, s.cpu.unit, z);
        const std::uint32_t slot = ZoneSlot(key, kSlots);
        const bool miss = s.slotFull[slot] == 0 || s.slotKey[slot] != key;
        const bool verify = (s.frame + 1) % kVerifyEvery == 0;
        nd.pyramid = verify || (miss && s.v4Miss == 0);
        nd.v4 = nd.cullNow = true;
        nd.cacheSlot = slot;
        nd.keyTag = ZoneTag(key);
        nd.v4Flags = (s.v4Miss == 1 ? 1u : 0u) | (verify ? 2u : 0u);
        nd.frameIdx = s.frame;
        if (miss) {
            s.slotFull[slot] = 1;
            s.slotKey[slot] = key;
            if (s.v4Miss == 1) nd.netRun = true;
        }
        break;
    }
    case GpuVisMode::Onion165: {
        const ZoneParams z{ s.onionZone, kShells };
        const std::uint32_t anchors = static_cast<std::uint32_t>(s.onionAnchors);
        int hit = -1;
        for (std::uint32_t k = 0; k < anchors && hit < 0; ++k) {
            if (s.anchorFull[k] != 0 && InsideBall(eye, s.anchorEye[k], s.cpu.rig, z)) hit = static_cast<int>(k);
        }
        if (hit < 0) {
            const std::uint32_t slot = s.ringNext;
            s.ringNext = (s.ringNext + 1) % anchors;
            s.anchorEye[slot] = eye;
            s.anchorFull[slot] = 1;
            nd.netRun = nd.cullNow = true;
            nd.listSlot = slot;
        } else {
            nd.listSlot = static_cast<std::uint32_t>(hit);
        }
        break;
    }
    }
    if (nd.netRun) ++s.netRunsView;
    s.d = nd;
    s.netRanFrame = nd.netRun;
    ++s.frame;
    s.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

void GpuVisibility149::Submit() {
    Impl& s = *impl_;
    if (!s.loaded) return;
    // The caller's framebuffer and viewport, read before anything here changes them (Prime included) and restored
    // after the picture is copied to them.
    const Impl::CallerTarget caller = s.SaveCaller();
    if (s.needPrime) s.Prime();
    rlDrawRenderBatchActive();

    // The baseline: the whole mesh in one draw, timed in the same frame (its own framebuffer).
    s.BindFrame(s.baseFbo);
    s.ClearTarget();
    s.baseTimer.Begin();
    s.DrawWhole(s.cur);
    s.baseTimer.End();

    // The mode: decided on the CPU in Decide, timed here on the GPU.
    s.timer.Begin();
    s.RunMethod(s.d, s.cur);
    s.timer.End();
    s.CountFrame(s.d);
    s.ReadLagged();

    // The picture into the bound framebuffer (outside the timed query: every mode pays it alike).
    s.RestoreCaller(caller);
    rlDisableDepthTest();
    rlDisableBackfaceCulling();
    rlEnableShader(s.blitProg);
    Raw().activeTexture(kGlTexture0);
    Raw().bindTexture(kGlTexture2D, s.colour);
    rlEnableVertexArray(s.blitVao);
    rlDrawVertexArray(0, 3);
    rlDisableVertexArray();
    rlDisableShader();
    rlDisableBackfaceCulling();

    s.lastGpuUs = s.timer.LastMicroseconds();
    s.lastBaseUs = s.baseTimer.LastMicroseconds();
}

GpuVisibility149::DebugFrame149 GpuVisibility149::DebugFrame() const {
    const Impl& s = *impl_;
    DebugFrame149 f;
    if (!s.loaded) return f;
    const auto toRl = [](Vec3 v) { return Vector3{ v.x, v.y, v.z }; };
    Impl::ToRlMatrix(s.cur.vp, f.viewProj);
    f.netRan = s.netRanFrame;
    f.rig = toRl(s.cpu.rig);
    f.unit = s.cpu.unit;
    f.shellsPerOctave = kShells;
    const ZoneParams winnerZone{ kZoneWinner, kShells };
    switch (s.mode) {
    case GpuVisMode::V1:
        break; // no cache: the network runs every frame
    case GpuVisMode::TwoLayer180:
        if (s.lean != nullptr) {
            f.hasCache = true;
            f.count = 1;
            f.eyes[0] = toRl(s.serveEye);
            f.full[0] = true;
            f.focus = 0;
            f.zoneDeg = s.serveZone;
            break;
        }
        [[fallthrough]]; // no lean pass for this network size: Decide runs the mode as V2, so the debug view shows V2's facts
    case GpuVisMode::V2:
        f.hasCache = true;
        f.count = 1;
        f.eyes[0] = toRl(s.lastEye);
        f.full[0] = s.haveLast;
        f.focus = 0;
        f.zoneDeg = kZoneWinner;
        break;
    case GpuVisMode::V3:
    case GpuVisMode::V4: {
        // The cell of the frame: its stored answer's eye is the cell centre (the cell's own zone, not a cone).
        const std::uint32_t slot = s.mode == GpuVisMode::V3 ? s.d.listSlot : s.d.cacheSlot;
        f.hasCache = true;
        f.count = 1;
        f.full[0] = s.slotFull[slot] != 0;
        if (f.full[0]) f.eyes[0] = toRl(ZoneCentreEye(s.slotKey[slot], s.cpu.rig, s.cpu.unit, winnerZone));
        f.focus = 0;
        break;
    }
    case GpuVisMode::Onion165:
        f.hasCache = true;
        f.count = s.onionAnchors;
        for (int k = 0; k < s.onionAnchors; ++k) {
            f.eyes[k] = toRl(s.anchorEye[k]);
            f.full[k] = s.anchorFull[k] != 0;
        }
        f.focus = static_cast<int>(s.d.listSlot);
        f.zoneDeg = s.onionZone;
        break;
    }
    return f;
}

TwoLayerStats180 GpuVisibility149::TwoLayerStats() const {
    const Impl& s = *impl_;
    TwoLayerStats180 t;
    if (s.mode != GpuVisMode::TwoLayer180) return t;
    const twolayer180::Counts& c = s.two.Totals();
    t.layer1Runs = c.layer1Runs;
    t.v2Misses = s.v2Misses;
    t.prefetchRuns = c.prefetchRuns;
    t.promotions = c.promotions;
    t.prefetchUsed = c.prefetchUsed;
    t.prefetchWasted = c.prefetchWasted;
    t.sleeps = c.sleeps;
    t.asleep = s.two.Asleep(s.frame);
    return t;
}

bool GpuVisibility149::TwoLayerReady() const noexcept { return impl_->lean != nullptr; }

bool GpuVisibility149::DrawDebug(const float fill[4], const float edge[4]) {
    Impl& s = *impl_;
    if (!s.loaded) return false;
    return s.DebugDraw(fill, edge);
}

bool GpuVisibility149::NetworkRanThisFrame() const noexcept { return impl_->netRanFrame; }

std::uint64_t GpuVisibility149::NetworkRuns() const noexcept { return impl_->netRunsView; }

double GpuVisibility149::GpuUs() const noexcept { return impl_->lastGpuUs; }

double GpuVisibility149::BaselineGpuUs() const noexcept { return impl_->lastBaseUs; }

std::uint64_t GpuVisibility149::GroupsDrawn() const noexcept { return impl_->groupsLagged; }

std::uint64_t GpuVisibility149::TrianglesDrawn() const noexcept { return impl_->trianglesLagged; }

double GpuVisibility149::DecideUs() const noexcept { return impl_->decideUs; }

std::size_t GpuVisibility149::PathLength() const noexcept {
    return impl_->loaded ? impl_->cpu.rows.size() * kPathFrames : 0;
}

bool GpuVisibility149::CameraAt(std::size_t frame, Camera3D& out) const noexcept {
    const Impl& s = *impl_;
    if (!s.loaded || frame >= PathLength()) return false;
    const Cam cam = s.PathPose(frame / kPathFrames, static_cast<std::uint32_t>(frame % kPathFrames));
    out.position = { cam.eye.x, cam.eye.y, cam.eye.z };
    out.target = { cam.target.x, cam.target.y, cam.target.z };
    out.up = { cam.up.x, cam.up.y, cam.up.z };
    out.fovy = cam.fovy;
    out.projection = CAMERA_PERSPECTIVE;
    return true;
}

std::size_t GpuVisibility149::ExtraBytes() const noexcept {
    const Impl& s = *impl_;
    std::size_t bytes = 0;
    if (s.loaded) {
        bytes += s.partBytes + s.weightBytes + s.embBytes + s.cmdBytes + s.counterBytes * (1 + kRing) + s.cacheBytes;
        bytes += std::size_t{ s.partsCount } * 4 + 32; // logits, stats
        bytes += s.cpu.table.size() * sizeof(PartGpu) + s.cpu.net.w.size() * 4 + s.cpu.net.e.size() * 4; // CPU copies
    }
    if (s.shared) {
        const std::size_t target = std::size_t{ kWidth } * kHeight * 8; // RGBA8 and a 32-bit depth
        bytes += 2 * target;
        std::size_t pyramid = 0;
        for (std::uint32_t l = 0; l < kHizLevels; ++l) pyramid += std::size_t{ (kHizBase >> l) } * (kHizBase >> l) * 4;
        bytes += pyramid;
    }
    return bytes;
}

bool GpuVisibility149::SameAnswers(std::string& report, std::string& error) {
    Impl& s = *impl_;
    report.clear();
    if (!s.loaded) {
        error = "no mesh loaded";
        return false;
    }
    try {
        const std::string rel = dataroot::ResolveIdeaPath("149", "06_guard/" + s.cpu.name + "/seed1337_all_logits.bin",
                                                          std::string(kLogitsDir) + "/" + s.cpu.name + "/seed1337_all_logits.bin");
        const std::string bytes = ReadAll(Input(rel, "winner logits"));
        const std::size_t views = s.cpu.rows.size();
        const std::size_t parts = s.partsCount;
        if (bytes.size() != views * parts * 4) throw std::runtime_error(rel + " does not hold " + std::to_string(views) + " x " + std::to_string(parts) + " logits");
        std::vector<float> theirs(views * parts);
        std::memcpy(theirs.data(), bytes.data(), bytes.size());

        const CullProg& p = s.Cull("#define OUT_LOGIT\n" + s.NetDefines());
        std::vector<float> mine(parts);
        double maxAbs = 0.0;
        std::uint64_t differ = 0, keptMine = 0, keptTheirs = 0, compared = 0, bigDiff = 0;
        for (std::size_t v = 0; v < views; ++v) {
            const CamState c = s.MakeCam(s.PathPose(v, 0));
            rlBindShaderBuffer(s.partsBuf, 0);
            rlBindShaderBuffer(s.weightsBuf, 3);
            rlBindShaderBuffer(s.embBuf, 4);
            rlBindShaderBuffer(s.logitBuf, 8);
            rlEnableShader(p.id);
            const int count = static_cast<int>(parts);
            rlSetUniform(p.partCount, &count, RL_SHADER_UNIFORM_INT, 1);
            const float eye[3] = { c.cam.eye.x, c.cam.eye.y, c.cam.eye.z };
            const float fwd[3] = { c.fwd.x, c.fwd.y, c.fwd.z };
            const float rig[3] = { s.cpu.rig.x, s.cpu.rig.y, s.cpu.rig.z };
            rlSetUniform(p.eye, eye, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(p.fwd, fwd, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(p.rig, rig, RL_SHADER_UNIFORM_VEC3, 1);
            rlSetUniform(p.unit, &s.cpu.unit, RL_SHADER_UNIFORM_FLOAT, 1);
            const float zcut = s.cpu.zcut;
            rlSetUniform(p.zcut, &zcut, RL_SHADER_UNIFORM_FLOAT, 1);
            rlComputeShaderDispatch(static_cast<unsigned int>((parts + 63) / 64), 1, 1);
            rlDisableShader();
            render::gl::api.MemoryBarrier(render::gl::kStorageBarrier);
            rlReadShaderBuffer(s.logitBuf, mine.data(), static_cast<unsigned int>(parts * 4), 0);
            for (std::size_t i = 0; i < parts; ++i) {
                const float a = mine[i], b = theirs[v * parts + i];
                const double diff = std::fabs(static_cast<double>(a) - static_cast<double>(b));
                maxAbs = std::max(maxAbs, diff);
                if (diff > 1.0e-3) ++bigDiff;
                const bool keepA = a >= s.cpu.zcut, keepB = b >= s.cpu.zcut;
                keptMine += keepA ? 1 : 0;
                keptTheirs += keepB ? 1 : 0;
                if (keepA != keepB) ++differ;
                ++compared;
            }
        }
        char line[512];
        std::snprintf(line, sizeof line,
                      "views %zu, parts %zu, parts compared %llu, keep decisions differing %llu, kept mine %llu, kept winner %llu, "
                      "max logit difference %.3g, logits differing by more than 1e-3 %llu",
                      views, parts, static_cast<unsigned long long>(compared), static_cast<unsigned long long>(differ),
                      static_cast<unsigned long long>(keptMine), static_cast<unsigned long long>(keptTheirs), maxAbs,
                      static_cast<unsigned long long>(bigDiff));
        report = line;
        error.clear();
        return differ == 0;
    } catch (const std::exception& e) {
        error = e.what();
        return false;
    }
}

} // namespace nosp::features
