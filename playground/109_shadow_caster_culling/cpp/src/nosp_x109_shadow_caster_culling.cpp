// nosp_x109_shadow_caster_culling - idea 109 (shadow-caster culling learned from the light view). Two modes, one exe.
// Plan: .ignore/implementation/plan_shadow_caster_culling.md, sections 3.3, 3.6 and 4.
//
//   nosp_x109_shadow_caster_culling --self-check
//   nosp_x109_shadow_caster_culling --mode groups --mesh OBJ --max-group N --rig x,y,z --out PREFIX
//   nosp_x109_shadow_caster_culling --mode labels --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                        --near F --far F --out PREFIX
//   nosp_x109_shadow_caster_culling --mode draw --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                        --near F --far F --draws D --warmup W --repeats R --order-seed S
//                        --arm NAME=full|full_b|lightfrustum|net:MASKPATH [--arm ...] --out PREFIX [--allow-battery]
//
// Labels (plan 3.3): for each light row, a depth prepass of every group (the whole mesh, depth only), then one
// GL_SAMPLES_PASSED query per group with depth writes off. A group is visible when any of its fragments passes against the
// prepass depth, i.e. it is the front-most surface at one shadow-map texel. Writes PREFIX_visible.bin (uint8, poses x G,
// row-major, 1 = visible). The rows are the --lights rows in order (pose 0, 1, 2 ...).
//
// Draw (plan 3.6): writes PREFIX_shadow.csv: '#' header lines (key=value, one per line), then the columns
// pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median. gpu_ns_* is per timed query (D draws of the arm's
// kept mesh into the shadow map), read after GlFinish(). The shadow map is cleared and the light matrices set BEFORE a
// query starts, so the timed region is the draws only. The pass is depth only: colour writes off, depth test and depth
// writes on. When an arm lightfrustum exists it also writes PREFIX_lightfrustum_keep.bin (uint8, poses x G, 1 = kept), the
// baseline's mask, read by the flow's guard. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power
// (the start, unless --allow-battery).
//
// Arms. full and full_b are the whole mesh (two separate uploads: the A/A control). lightfrustum keeps every group whose
// box meets the light's view frustum (six planes, positive-vertex test; square image, aspect 1). net:PATH keeps the groups
// whose byte is 1 in row k of the mask file for the k-th light row (uint8, poses x groups). Each pose uploads its arms once,
// then the arms are timed in rounds in idea 80's order (no arm twice in a row, including across rounds).
//
// Geometry: the mesh is read with the engine's OBJ loader (no window needed), the same triangles idea 79 grouped. Groups
// (idea 79's BuildGroups, compiled by path) come from the groups mode, which writes PREFIX_group_of.bin (int32 per triangle,
// the group of each), PREFIX_groups.csv (group, triangles) and PREFIX_radius.txt (the mesh's bounding radius R about --rig) and PREFIX_boxes.bin (float32, six per group: the min and max corner). The labels and draw modes read that map (--group-of).
// The light view and projection are set with raylib's MatrixLookAt and MatrixPerspective.

#include "x97_gl_timer.hpp" // idea 97's GPU timer and GL query loader, compiled by path (GlQueryApi, GpuDrawTimer); not copied
#include "PowerStatus.hpp"  // the repository's AC-line check (src/tools/PowerStatusWin.cpp, compiled by path)
#include "x79_contract.hpp" // idea 79's group code (AnalyseTopology, BuildGroups), compiled by path; not copied
#include "nosp/render/MeshAsset.hpp" // the engine's OBJ loader: the same triangle order idea 79 grouped

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr const char* kTag = "[x109_shadow]";
constexpr int kExitOk = 0;
constexpr int kExitWrite = 1;
constexpr int kExitUsage = 2;
constexpr int kExitPower = 3;
constexpr unsigned int kGlSamplesPassed = 0x8914; // GL_SAMPLES_PASSED

// Hybrid-graphics hints, as idea 97's tool: the NVIDIA and AMD drivers read these when the exe starts.
#if defined(NOSP_X109_DISCRETE_EXPORTS) && NOSP_X109_DISCRETE_EXPORTS && defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
constexpr int kDiscreteExportsCompiled = 1;
#else
constexpr int kDiscreteExportsCompiled = 0;
#endif

using Clock = std::chrono::steady_clock;
using Args = std::map<std::string, std::vector<std::string>>;

struct Light {
    int pose = 0;
    int direction = 0;
    float eye[3] = {0.0f, 0.0f, 0.0f};
};

struct Arm {
    std::string name;
    std::string kind; // full, full_b, lightfrustum or net
    std::vector<std::uint8_t> mask; // net only: poses x groups, 1 = drawn
};

// A light view frustum: planes a.x*v.x + a.y*v.y + a.z*v.z + b >= 0 in view space (x right, y up, z forward), with
// |x| <= t z, |y| <= t z, near <= z <= far. The view is MatrixLookAt(eye, target, worldUp) with the projection of fovy.
struct Frustum {
    float eye[3]{};
    float target[3]{};
    float worldUp[3]{};
    float right[3]{};
    float up[3]{};
    float fwd[3]{};
    float t = 1.0f; // tan(fovy / 2), aspect 1
    float nearD = 0.1f;
    float farD = 100.0f;
};

// ---- small vector helpers (plain floats; the hot loops use none of them) ------------------------------------------

inline float Dot3(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

inline void Cross3(const float* a, const float* b, float* out) {
    out[0] = a[1] * b[2] - a[2] * b[1];
    out[1] = a[2] * b[0] - a[0] * b[2];
    out[2] = a[0] * b[1] - a[1] * b[0];
}

inline bool Normalise3(float* v) {
    const float len = std::sqrt(Dot3(v, v));
    if (!(len > 0.0f)) return false;
    v[0] /= len;
    v[1] /= len;
    v[2] /= len;
    return true;
}

// The frustum of a light at `eye` aimed at `target`. The reference up is world y, unless the aim is (nearly) vertical, then
// world z, so the basis never degenerates. False for a zero-length aim.
bool MakeFrustum(const float* eye, const float* target, float fovyDeg, float nearD, float farD, Frustum& out) {
    float fwd[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    if (!Normalise3(fwd)) return false;
    float ref[3] = {0.0f, 1.0f, 0.0f};
    if (std::fabs(fwd[1]) > 0.99f) {
        ref[0] = 0.0f;
        ref[1] = 0.0f;
        ref[2] = 1.0f;
    }
    float right[3];
    Cross3(fwd, ref, right);
    if (!Normalise3(right)) return false;
    float up[3];
    Cross3(right, fwd, up);
    for (int i = 0; i < 3; ++i) {
        out.eye[i] = eye[i];
        out.target[i] = target[i];
        out.worldUp[i] = ref[i];
        out.fwd[i] = fwd[i];
        out.right[i] = right[i];
        out.up[i] = up[i];
    }
    out.t = std::tan(0.5f * fovyDeg * DEG2RAD);
    out.nearD = nearD;
    out.farD = farD;
    return true;
}

// True when the box [lo, hi] meets the frustum: for each of the six planes the box's positive vertex must be inside.
bool BoxMeetsFrustum(const Frustum& f, const float* lo, const float* hi) {
    // Each plane is a.x*v.x + a.y*v.y + a.z*v.z + b >= 0 in view space; the world normal is n = a.x*right + a.y*up + a.z*fwd
    // and the offset is d = b - n . eye.
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},      // left
        {-1.0f, 0.0f, f.t, 0.0f},     // right
        {0.0f, 1.0f, f.t, 0.0f},      // bottom
        {0.0f, -1.0f, f.t, 0.0f},     // top
        {0.0f, 0.0f, 1.0f, -f.nearD}, // near
        {0.0f, 0.0f, -1.0f, f.farD},  // far
    };
    for (const auto& p : planes) {
        float n[3];
        for (int i = 0; i < 3; ++i) n[i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
        const float d = p[3] - Dot3(n, f.eye);
        float pv[3];
        for (int i = 0; i < 3; ++i) pv[i] = n[i] >= 0.0f ? hi[i] : lo[i];
        if (Dot3(n, pv) + d < 0.0f) return false;
    }
    return true;
}

// ---- inputs ------------------------------------------------------------------------------------------------------

bool ParseVec3(const std::string& text, float* out) {
    std::istringstream in(text);
    std::string part;
    for (int i = 0; i < 3; ++i) {
        if (!std::getline(in, part, ',')) return false;
        char* end = nullptr;
        out[i] = std::strtof(part.c_str(), &end);
        if (end == part.c_str()) return false;
    }
    return true;
}

std::vector<Light> ReadLights(const std::string& path, std::string& error) {
    std::vector<Light> lights;
    std::ifstream in(path);
    if (!in) {
        error = "cannot open " + path;
        return lights;
    }
    std::string line;
    std::getline(in, line); // header: pose,split,shell,direction_id,x,y,z
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        std::vector<std::string> f;
        std::istringstream row(line);
        std::string cell;
        while (std::getline(row, cell, ',')) f.push_back(cell);
        if (f.size() != 7) {
            error = "a light row has " + std::to_string(f.size()) + " fields, expected 7";
            return {};
        }
        Light l;
        l.pose = std::atoi(f[0].c_str());
        l.direction = std::atoi(f[3].c_str());
        l.eye[0] = std::strtof(f[4].c_str(), nullptr);
        l.eye[1] = std::strtof(f[5].c_str(), nullptr);
        l.eye[2] = std::strtof(f[6].c_str(), nullptr);
        if (l.pose != static_cast<int>(lights.size())) {
            error = "light poses must be 0, 1, 2 ... in order";
            return {};
        }
        lights.push_back(l);
    }
    return lights;
}

bool ReadBytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

bool WriteBytes(const std::string& path, const std::vector<std::uint8_t>& bytes) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(reinterpret_cast<const char*>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
    return static_cast<bool>(out);
}

// Every triangle as its three corners (9 floats), with its group index.
struct Triangles {
    std::vector<float> corners;
    std::vector<int> group;
    int count() const { return static_cast<int>(group.size()); }
};

// The mesh's triangles through the engine's loader (the one idea 79 used to build groups.csv), so the order matches.
bool LoadMeshTriangles(const std::string& meshPath, std::vector<nosp::spatial::Triangle>& out, std::string& error) {
    nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(meshPath);
    if (!loaded.ok || loaded.mesh.Empty()) {
        error = "no usable triangles in " + meshPath;
        return false;
    }
    out.assign(loaded.mesh.triangles.begin(), loaded.mesh.triangles.end());
    return true;
}

// The corners of the mesh's triangles plus the group of each: the group map is the int32 per triangle written by the
// groups mode (or by the flow from it), in the same triangle order.
bool LoadTriangles(const std::string& meshPath, const std::string& groupPath, Triangles& out, std::string& error) {
    std::vector<nosp::spatial::Triangle> tris;
    if (!LoadMeshTriangles(meshPath, tris, error)) return false;
    out.corners.clear();
    out.group.clear();
    for (const nosp::spatial::Triangle& t : tris) {
        const float v[9] = {t.v0.x, t.v0.y, t.v0.z, t.v1.x, t.v1.y, t.v1.z, t.v2.x, t.v2.y, t.v2.z};
        out.corners.insert(out.corners.end(), v, v + 9);
    }
    std::vector<std::uint8_t> raw;
    if (!ReadBytes(groupPath, raw) || raw.size() % 4 != 0) {
        error = "cannot read int32 group map " + groupPath;
        return false;
    }
    std::vector<std::int32_t> groupOf(raw.size() / 4);
    std::memcpy(groupOf.data(), raw.data(), raw.size());
    if (groupOf.size() != tris.size()) {
        error = "the group map has " + std::to_string(groupOf.size()) + " entries, the mesh " + std::to_string(tris.size()) +
                " triangles";
        return false;
    }
    for (std::int32_t g : groupOf) {
        if (g < 0) {
            error = "the group map holds a negative group index";
            return false;
        }
        out.group.push_back(static_cast<int>(g));
    }
    return true;
}

// Group boxes (min and max per group) and the group count (max index + 1).
void GroupBoxes(const Triangles& tris, std::vector<float>& lo, std::vector<float>& hi, int& groups) {
    groups = 0;
    for (int g : tris.group) groups = std::max(groups, g + 1);
    lo.assign(static_cast<std::size_t>(groups) * 3, 1e30f);
    hi.assign(static_cast<std::size_t>(groups) * 3, -1e30f);
    for (int t = 0; t < tris.count(); ++t) {
        const int g = tris.group[t];
        for (int c = 0; c < 3; ++c) {
            for (int k = 0; k < 3; ++k) {
                const float v = tris.corners[9 * t + 3 * c + k];
                lo[3 * g + k] = std::min(lo[3 * g + k], v);
                hi[3 * g + k] = std::max(hi[3 * g + k], v);
            }
        }
    }
}

// ---- GL state of the shadow pass ----------------------------------------------------------------------------------

// The light's view and projection, the basis MakeFrustum used (aspect 1).
void SetLightMatrices(const Frustum& f, float fovyDeg) {
    const Vector3 eye{f.eye[0], f.eye[1], f.eye[2]};
    const Vector3 target{f.target[0], f.target[1], f.target[2]};
    const Vector3 up{f.worldUp[0], f.worldUp[1], f.worldUp[2]};
    rlSetMatrixProjection(MatrixPerspective(fovyDeg * DEG2RAD, 1.0, f.nearD, f.farD));
    rlSetMatrixModelview(MatrixLookAt(eye, target, up));
}

// Depth only: the shadow map is cleared (outside any timed region), the light matrices set, colour writes off, depth test
// and depth writes on.
void BeginShadowPass(RenderTexture2D& shadow, const Frustum& f, float fovyDeg) {
    BeginTextureMode(shadow);
    rlClearScreenBuffers();
    SetLightMatrices(f, fovyDeg);
    rlEnableDepthTest();
    rlEnableDepthMask();
    rlColorMask(false, false, false, false);
}

void EndShadowPass() {
    rlColorMask(true, true, true, true);
    EndTextureMode();
}

// The kept triangles of an arm at one light pose, uploaded (outside the timer). `keptGroup[g]` says whether group g is drawn.
Mesh BuildKeptMesh(const Triangles& tris, const std::vector<std::uint8_t>& keptGroup, int& keptTriangles) {
    keptTriangles = 0;
    for (int t = 0; t < tris.count(); ++t) keptTriangles += keptGroup[tris.group[t]] ? 1 : 0;
    Mesh mesh{};
    mesh.triangleCount = keptTriangles;
    mesh.vertexCount = 3 * keptTriangles;
    if (keptTriangles == 0) return mesh;
    mesh.vertices = static_cast<float*>(MemAlloc(sizeof(float) * 9 * static_cast<std::size_t>(keptTriangles)));
    int k = 0;
    for (int t = 0; t < tris.count(); ++t) {
        if (!keptGroup[tris.group[t]]) continue;
        std::copy(tris.corners.begin() + 9 * t, tris.corners.begin() + 9 * (t + 1), mesh.vertices + 9 * k);
        ++k;
    }
    UploadMesh(&mesh, false);
    return mesh;
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

// Idea 80's order rule: a fresh shuffle until no arm is timed twice in a row, including across rounds.
void OrderRound(std::mt19937& rng, std::vector<int>& order, int& last) {
    for (int attempt = 0; attempt < 10000; ++attempt) {
        std::shuffle(order.begin(), order.end(), rng);
        bool ok = order.front() != last;
        for (std::size_t i = 1; ok && i < order.size(); ++i) ok = order[i] != order[i - 1];
        if (ok) {
            last = order.back();
            return;
        }
    }
    std::fprintf(stderr, "%s order rule: no order without a repeat in 10000 shuffles\n", kTag);
    std::exit(kExitUsage);
}

// Named flag value (the last one given); false with a message when missing.
bool Need(const Args& args, const char* key, std::string& out) {
    auto it = args.find(key);
    if (it == args.end() || it->second.empty()) {
        std::fprintf(stderr, "%s missing %s\n", kTag, key);
        return false;
    }
    out = it->second.back();
    return true;
}

// ---- modes ------------------------------------------------------------------------------------------------------

int SelfCheck() {
    // A box on the axis in front of the eye is kept; one behind it, one off to the side, and one beyond the far plane are not.
    Frustum f;
    const float eye[3] = {0.0f, 0.0f, 5.0f}, target[3] = {0.0f, 0.0f, 0.0f};
    if (!MakeFrustum(eye, target, 60.0f, 0.1f, 100.0f, f)) {
        std::fprintf(stderr, "%s self-check: degenerate frustum\n", kTag);
        return kExitUsage;
    }
    const float inLo[3] = {-0.5f, -0.5f, -0.5f}, inHi[3] = {0.5f, 0.5f, 0.5f};
    const float behindLo[3] = {-0.5f, -0.5f, 9.5f}, behindHi[3] = {0.5f, 0.5f, 10.5f};
    const float sideLo[3] = {49.5f, -0.5f, -0.5f}, sideHi[3] = {50.5f, 0.5f, 0.5f};
    const float farLo[3] = {-0.5f, -0.5f, -199.0f}, farHi[3] = {0.5f, 0.5f, -198.0f};
    const bool ok = BoxMeetsFrustum(f, inLo, inHi) && !BoxMeetsFrustum(f, behindLo, behindHi) &&
                    !BoxMeetsFrustum(f, sideLo, sideHi) && !BoxMeetsFrustum(f, farLo, farHi);
    // A light looking straight down takes the z reference, and its basis is orthonormal.
    Frustum down;
    const float top[3] = {0.0f, 5.0f, 0.0f}, origin[3] = {0.0f, 0.0f, 0.0f};
    const bool downOk = MakeFrustum(top, origin, 30.0f, 0.1f, 50.0f, down) && down.worldUp[2] == 1.0f &&
                        std::fabs(Dot3(down.right, down.up)) < 1e-5f && std::fabs(Dot3(down.right, down.fwd)) < 1e-5f;
    float v[3];
    const bool parsed = ParseVec3("1.5,-2,3", v) && v[0] == 1.5f && v[1] == -2.0f && v[2] == 3.0f;
    if (!ok || !parsed || !downOk) {
        std::fprintf(stderr, "%s self-check failed (frustum %d, parse %d, down %d)\n", kTag, ok ? 1 : 0, parsed ? 1 : 0,
                     downOk ? 1 : 0);
        return kExitUsage;
    }
    std::printf("%s self-check ok\n", kTag);
    return kExitOk;
}

// Groups mode: idea 79's topology and groups over the mesh, the same as its prepare stage. Writes the triangle-to-group
// map (int32 per triangle) and the per-group triangle counts, which the flow checks against idea 95's groups.csv.
int RunGroups(const Args& args) {
    std::string meshPath, maxText, rigText, outPrefix;
    if (!Need(args, "--mesh", meshPath) || !Need(args, "--max-group", maxText) || !Need(args, "--rig", rigText) ||
        !Need(args, "--out", outPrefix)) {
        return kExitUsage;
    }
    float rig[3];
    if (!ParseVec3(rigText, rig)) {
        std::fprintf(stderr, "%s --rig must be x,y,z\n", kTag);
        return kExitUsage;
    }
    const long maxGroup = std::strtol(maxText.c_str(), nullptr, 10);
    if (maxGroup <= 0) {
        std::fprintf(stderr, "%s --max-group must be a positive count\n", kTag);
        return kExitUsage;
    }
    std::string error;
    std::vector<nosp::spatial::Triangle> tris;
    if (!LoadMeshTriangles(meshPath, tris, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    // The mesh's own bounding radius R: the largest vertex distance from the rig centre (plan 3.2).
    double radius = 0.0;
    for (const nosp::spatial::Triangle& t : tris) {
        const Vector3 v[3] = {t.v0, t.v1, t.v2};
        for (const Vector3& p : v) {
            const double dx = static_cast<double>(p.x) - rig[0];
            const double dy = static_cast<double>(p.y) - rig[1];
            const double dz = static_cast<double>(p.z) - rig[2];
            radius = std::max(radius, std::sqrt(dx * dx + dy * dy + dz * dz));
        }
    }
    if (!(radius > 0.0)) {
        std::fprintf(stderr, "%s the mesh has no extent from the rig centre\n", kTag);
        return kExitUsage;
    }
    char radiusText[64];
    std::snprintf(radiusText, sizeof radiusText, "%.9g\n", radius);
    if (!WriteBytes(outPrefix + "_radius.txt", std::vector<std::uint8_t>(radiusText, radiusText + std::strlen(radiusText)))) {
        std::fprintf(stderr, "%s cannot write the radius\n", kTag);
        return kExitWrite;
    }
    const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
    const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, static_cast<std::uint32_t>(maxGroup));
    std::vector<std::int32_t> groupOf(groups.groupOf.size());
    for (std::size_t t = 0; t < groups.groupOf.size(); ++t) groupOf[t] = static_cast<std::int32_t>(groups.groupOf[t]);
    std::vector<std::uint8_t> bytes(groupOf.size() * sizeof(std::int32_t));
    std::memcpy(bytes.data(), groupOf.data(), bytes.size());
    if (!WriteBytes(outPrefix + "_group_of.bin", bytes)) {
        std::fprintf(stderr, "%s cannot write the group map\n", kTag);
        return kExitWrite;
    }
    // Group boxes (min and max corner per group, six float32): the flow's frustum test for the calibrated ablations (plan 3.5).
    std::vector<float> boxes(groups.desc.size() * 6);
    for (std::size_t g = 0; g < groups.desc.size(); ++g) {
        for (int k = 0; k < 3; ++k) {
            boxes[6 * g + k] = std::numeric_limits<float>::max();
            boxes[6 * g + 3 + k] = -std::numeric_limits<float>::max();
        }
    }
    for (std::size_t t = 0; t < tris.size(); ++t) {
        const std::size_t g = groups.groupOf[t];
        const Vector3 v[3] = {tris[t].v0, tris[t].v1, tris[t].v2};
        for (const Vector3& p : v) {
            const float c[3] = {p.x, p.y, p.z};
            for (int k = 0; k < 3; ++k) {
                boxes[6 * g + k] = std::min(boxes[6 * g + k], c[k]);
                boxes[6 * g + 3 + k] = std::max(boxes[6 * g + 3 + k], c[k]);
            }
        }
    }
    std::vector<std::uint8_t> boxBytes(boxes.size() * sizeof(float));
    std::memcpy(boxBytes.data(), boxes.data(), boxBytes.size());
    if (!WriteBytes(outPrefix + "_boxes.bin", boxBytes)) {
        std::fprintf(stderr, "%s cannot write the group boxes\n", kTag);
        return kExitWrite;
    }
    std::ofstream csv(outPrefix + "_groups.csv");
    if (!csv) {
        std::fprintf(stderr, "%s cannot write the group counts\n", kTag);
        return kExitWrite;
    }
    csv << "group,triangles\n";
    for (std::size_t g = 0; g < groups.desc.size(); ++g) csv << g << ',' << groups.desc[g].triangles << '\n';
    csv.close();
    std::printf("%s groups: %zu triangles in %zu groups (max %ld), radius %.6g\n", kTag, tris.size(), groups.desc.size(),
                maxGroup, radius);
    return csv ? kExitOk : kExitWrite;
}

// Labels: visible groups per light row (plan 3.3). One window, the group meshes uploaded once, then per row a depth prepass
// and one SAMPLES_PASSED query per group.
int RunLabels(const Args& args) {
    std::string meshPath, groupPath, lightsPath, rigText, fovyText, mapText, nearText, farText, outPrefix;
    if (!Need(args, "--mesh", meshPath) || !Need(args, "--group-of", groupPath) || !Need(args, "--lights", lightsPath) ||
        !Need(args, "--rig", rigText) || !Need(args, "--fovy", fovyText) || !Need(args, "--map", mapText) ||
        !Need(args, "--near", nearText) || !Need(args, "--far", farText) || !Need(args, "--out", outPrefix)) {
        return kExitUsage;
    }
    float rig[3];
    if (!ParseVec3(rigText, rig)) {
        std::fprintf(stderr, "%s --rig must be x,y,z\n", kTag);
        return kExitUsage;
    }
    const float fovy = std::strtof(fovyText.c_str(), nullptr);
    const int map = std::atoi(mapText.c_str());
    const float nearD = std::strtof(nearText.c_str(), nullptr);
    const float farD = std::strtof(farText.c_str(), nullptr);
    if (map <= 0 || !(fovy > 0.0f) || !(nearD > 0.0f) || !(farD > nearD)) {
        std::fprintf(stderr, "%s bad --map, --fovy, --near or --far\n", kTag);
        return kExitUsage;
    }
    std::string error;
    const std::vector<Light> lights = ReadLights(lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    Triangles tris;
    if (!LoadTriangles(meshPath, groupPath, tris, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    int groups = 0;
    std::vector<float> boxLo, boxHi;
    GroupBoxes(tris, boxLo, boxHi, groups);
    std::vector<std::vector<float>> corners(static_cast<std::size_t>(groups));
    for (int t = 0; t < tris.count(); ++t) {
        corners[tris.group[t]].insert(corners[tris.group[t]].end(), tris.corners.begin() + 9 * t,
                                      tris.corners.begin() + 9 * (t + 1));
    }

    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(map, map, "nosp_x109_labels");
    nosp::x97::GlQueryApi api;
    if (!nosp::x97::LoadGlQueryApi(api, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        CloseWindow();
        return kExitUsage;
    }
    std::vector<Mesh> groupMeshes(static_cast<std::size_t>(groups));
    for (int g = 0; g < groups; ++g) {
        const std::size_t n = corners[g].size() / 9;
        if (n == 0) continue;
        Mesh& m = groupMeshes[g];
        m.triangleCount = static_cast<int>(n);
        m.vertexCount = static_cast<int>(3 * n);
        m.vertices = static_cast<float*>(MemAlloc(sizeof(float) * corners[g].size()));
        std::memcpy(m.vertices, corners[g].data(), sizeof(float) * corners[g].size());
        UploadMesh(&m, false);
    }
    std::vector<unsigned int> ids(static_cast<std::size_t>(groups), 0u);
    api.genQueries(groups, ids.data());
    RenderTexture2D shadow = LoadRenderTexture(map, map);
    Material material = LoadMaterialDefault();

    const std::string outPath = outPrefix + "_visible.bin";
    std::ofstream out(outPath, std::ios::binary);
    if (!out) std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
    int status = out ? kExitOk : kExitWrite;
    std::vector<std::uint8_t> row(static_cast<std::size_t>(groups), 0);
    for (const Light& light : lights) {
        if (status != kExitOk) break;
        Frustum f;
        if (!MakeFrustum(light.eye, rig, fovy, nearD, farD, f)) {
            std::fprintf(stderr, "%s pose %d: degenerate aim\n", kTag, light.pose);
            status = kExitUsage;
            break;
        }
        BeginShadowPass(shadow, f, fovy);
        for (int g = 0; g < groups; ++g) {
            if (groupMeshes[g].vertexCount) DrawMesh(groupMeshes[g], material, MatrixIdentity()); // depth prepass
        }
        rlDisableDepthMask();
        for (int g = 0; g < groups; ++g) {
            if (!groupMeshes[g].vertexCount) continue;
            api.beginQuery(kGlSamplesPassed, ids[g]);
            DrawMesh(groupMeshes[g], material, MatrixIdentity());
            api.endQuery(kGlSamplesPassed);
        }
        rlEnableDepthMask();
        EndShadowPass();
        nosp::x97::GlFinish();
        for (int g = 0; g < groups; ++g) {
            std::uint64_t samples = 0;
            if (groupMeshes[g].vertexCount) api.getQueryObjectui64v(ids[g], nosp::x97::kGlQueryResult, &samples);
            row[g] = samples > 0 ? 1 : 0;
        }
        out.write(reinterpret_cast<const char*>(row.data()), static_cast<std::streamsize>(row.size()));
        if (!out) status = kExitWrite;
    }
    out.close();

    api.deleteQueries(groups, ids.data());
    for (Mesh& m : groupMeshes) {
        if (m.vertices) UnloadMesh(m);
    }
    UnloadMaterial(material);
    UnloadRenderTexture(shadow);
    CloseWindow();
    if (status == kExitOk) std::printf("%s wrote %s (%zu poses, %d groups)\n", kTag, outPath.c_str(), lights.size(), groups);
    return status;
}

int RunDraw(const Args& args) {
    std::string rigText, fovyText, mapText, nearText, farText, drawsText, warmupText, repeatsText, orderText, outPrefix;
    std::string meshPath, groupPath, lightsPath;
    if (!Need(args, "--rig", rigText) || !Need(args, "--fovy", fovyText) || !Need(args, "--map", mapText) ||
        !Need(args, "--near", nearText) || !Need(args, "--far", farText) || !Need(args, "--draws", drawsText) ||
        !Need(args, "--warmup", warmupText) || !Need(args, "--repeats", repeatsText) ||
        !Need(args, "--order-seed", orderText) || !Need(args, "--out", outPrefix) || !Need(args, "--mesh", meshPath) ||
        !Need(args, "--group-of", groupPath) || !Need(args, "--lights", lightsPath)) {
        return kExitUsage;
    }
    float rig[3];
    if (!ParseVec3(rigText, rig)) {
        std::fprintf(stderr, "%s --rig must be x,y,z\n", kTag);
        return kExitUsage;
    }
    const float fovy = std::strtof(fovyText.c_str(), nullptr);
    const int map = std::atoi(mapText.c_str());
    const float nearD = std::strtof(nearText.c_str(), nullptr);
    const float farD = std::strtof(farText.c_str(), nullptr);
    const int draws = std::atoi(drawsText.c_str());
    const int warmup = std::atoi(warmupText.c_str());
    const int repeats = std::atoi(repeatsText.c_str());
    const unsigned orderSeed = static_cast<unsigned>(std::strtoul(orderText.c_str(), nullptr, 10));
    const bool allowBattery = args.count("--allow-battery") > 0;
    if (map <= 0 || draws <= 0 || repeats <= 0 || warmup < 0 || !(fovy > 0.0f) || !(nearD > 0.0f) || !(farD > nearD)) {
        std::fprintf(stderr, "%s bad --map, --draws, --repeats, --warmup, --fovy, --near or --far\n", kTag);
        return kExitUsage;
    }

    // Power first: a laptop on battery throttles, so nothing is timed (and no window opened) unless --allow-battery.
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time (about 3x throttling); plug in or pass --allow-battery\n",
                     kTag, powerStart == 0 ? "on battery" : "unknown");
        return kExitPower;
    }

    std::string error;
    const std::vector<Light> lights = ReadLights(lightsPath, error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    std::vector<Arm> arms;
    auto armSpecs = args.count("--arm") ? args.at("--arm") : std::vector<std::string>{};
    for (const std::string& spec : armSpecs) {
        const std::size_t eq = spec.find('=');
        if (eq == std::string::npos) {
            std::fprintf(stderr, "%s --arm must be NAME=KIND, got %s\n", kTag, spec.c_str());
            return kExitUsage;
        }
        Arm a;
        a.name = spec.substr(0, eq);
        a.kind = spec.substr(eq + 1);
        if (a.kind.rfind("net:", 0) == 0) {
            a.mask.clear();
            a.kind = "net";
            // The mask path is the rest of the spec (it may contain a colon on Windows).
            const std::string maskPath = spec.substr(eq + 1 + 4);
            if (!ReadBytes(maskPath, a.mask)) {
                std::fprintf(stderr, "%s cannot read mask %s\n", kTag, maskPath.c_str());
                return kExitUsage;
            }
        } else if (a.kind != "full" && a.kind != "full_b" && a.kind != "lightfrustum") {
            std::fprintf(stderr, "%s unknown arm kind %s\n", kTag, a.kind.c_str());
            return kExitUsage;
        }
        arms.push_back(std::move(a));
    }
    if (arms.empty()) {
        std::fprintf(stderr, "%s no --arm given\n", kTag);
        return kExitUsage;
    }

    Triangles tris;
    if (!LoadTriangles(meshPath, groupPath, tris, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    std::vector<float> boxLo, boxHi;
    int groups = 0;
    GroupBoxes(tris, boxLo, boxHi, groups);
    for (const Arm& a : arms) {
        if (a.kind == "net" && a.mask.size() != lights.size() * static_cast<std::size_t>(groups)) {
            std::fprintf(stderr, "%s mask %s has %zu bytes, expected %zu (poses x groups)\n", kTag, a.name.c_str(),
                         a.mask.size(), lights.size() * static_cast<std::size_t>(groups));
            return kExitUsage;
        }
    }
    const bool haveBaseline = std::any_of(arms.begin(), arms.end(), [](const Arm& a) { return a.kind == "lightfrustum"; });
    const std::string outPath = outPrefix + "_shadow.csv";
    {
        std::ofstream probe(outPath, std::ios::app);
        if (!probe) {
            std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
            return kExitWrite;
        }
    }

    // Window and GL context: the timer, the shadow map and the uploads all need it.
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(map, map, "nosp_x109_shadow_caster_culling");
    const std::string renderer = nosp::x97::GlString(nosp::x97::kGlRenderer);
    const std::string vendor = nosp::x97::GlString(nosp::x97::kGlVendor);
    const int slotsPerPose = repeats * static_cast<int>(arms.size());
    auto timer = std::make_unique<nosp::x97::GpuDrawTimer>();
    if (!timer->Init(static_cast<std::size_t>(slotsPerPose), error)) {
        std::fprintf(stderr, "%s timer: %s\n", kTag, error.c_str());
        timer.reset();
        CloseWindow();
        return kExitUsage;
    }
    RenderTexture2D shadow = LoadRenderTexture(map, map);
    Material material = LoadMaterialDefault();

    struct Row {
        int pose;
        std::string arm;
        int casters;
        int keptTriangles;
        double gpuMedian;
        double gpuMin;
        double cpuMedian;
    };
    std::vector<Row> rows;
    std::vector<std::uint8_t> baselineKeep;
    baselineKeep.reserve(lights.size() * static_cast<std::size_t>(groups));
    const int armCount = static_cast<int>(arms.size());
    std::mt19937 rng(orderSeed);
    for (const Light& light : lights) {
        // Upload this pose's arms once (outside the timer), then time them in rounds.
        std::vector<Mesh> meshes(armCount);
        std::vector<int> keptTris(armCount, 0), keptCasters(armCount, 0);
        Frustum frustum;
        if (!MakeFrustum(light.eye, rig, fovy, nearD, farD, frustum)) {
            std::fprintf(stderr, "%s pose %d: degenerate aim\n", kTag, light.pose);
            UnloadMaterial(material);
            UnloadRenderTexture(shadow);
            timer.reset();
            CloseWindow();
            return kExitUsage;
        }
        bool baselineTaken = false;
        for (int a = 0; a < armCount; ++a) {
            std::vector<std::uint8_t> keep(static_cast<std::size_t>(groups), 1);
            if (arms[a].kind == "lightfrustum") {
                for (int g = 0; g < groups; ++g) keep[g] = BoxMeetsFrustum(frustum, &boxLo[3 * g], &boxHi[3 * g]) ? 1 : 0;
                if (!baselineTaken) {
                    baselineKeep.insert(baselineKeep.end(), keep.begin(), keep.end());
                    baselineTaken = true;
                }
            } else if (arms[a].kind == "net") {
                const std::size_t row = static_cast<std::size_t>(light.pose) * groups;
                for (int g = 0; g < groups; ++g) keep[g] = arms[a].mask[row + g] ? 1 : 0;
            }
            for (int g = 0; g < groups; ++g) keptCasters[a] += keep[g] ? 1 : 0;
            meshes[a] = BuildKeptMesh(tris, keep, keptTris[a]);
        }

        std::vector<double> cpuNs(static_cast<std::size_t>(repeats) * armCount, 0.0);
        std::vector<int> order(armCount);
        for (int i = 0; i < armCount; ++i) order[i] = i;
        int last = -1;
        for (int r = 0; r < warmup + repeats; ++r) {
            OrderRound(rng, order, last);
            for (int a : order) {
                const bool timed = r >= warmup;
                const int slot = (r - warmup) * armCount + a;
                BeginShadowPass(shadow, frustum, fovy); // clear and matrices: outside the timed region
                if (timed) timer->Begin(static_cast<std::size_t>(slot));
                const auto t0 = Clock::now();
                if (keptTris[a] > 0) {
                    for (int d = 0; d < draws; ++d) DrawMesh(meshes[a], material, MatrixIdentity());
                }
                const auto t1 = Clock::now();
                if (timed) {
                    timer->End();
                    cpuNs[static_cast<std::size_t>(slot)] = std::chrono::duration<double, std::nano>(t1 - t0).count();
                }
                EndShadowPass();
            }
        }
        nosp::x97::GlFinish();

        for (int a = 0; a < armCount; ++a) {
            std::vector<double> gpu, cpu;
            for (int round = 0; round < repeats; ++round) {
                const int slot = round * armCount + a;
                gpu.push_back(static_cast<double>(timer->Elapsed(static_cast<std::size_t>(slot))));
                cpu.push_back(cpuNs[static_cast<std::size_t>(slot)]);
            }
            const double gpuMin = gpu.empty() ? 0.0 : *std::min_element(gpu.begin(), gpu.end());
            rows.push_back(Row{light.pose, arms[a].name, keptCasters[a], keptTris[a], Median(gpu), gpuMin, Median(cpu)});
        }
        for (int a = 0; a < armCount; ++a) {
            if (meshes[a].vertices) UnloadMesh(meshes[a]);
        }
    }

    const int powerEnd = nosp::tools::AcLineStatus();
    timer.reset(); // the query objects are deleted while the window (and its context) is still open
    UnloadMaterial(material);
    UnloadRenderTexture(shadow);
    CloseWindow();

    if (haveBaseline && !WriteBytes(outPrefix + "_lightfrustum_keep.bin", baselineKeep)) {
        std::fprintf(stderr, "%s cannot write the baseline mask\n", kTag);
        return kExitWrite;
    }
    std::ofstream out(outPath);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        return kExitWrite;
    }
    out << "# tool=nosp_x109_shadow_caster_culling\n";
    out << "# renderer=" << renderer << "\n";
    out << "# vendor=" << vendor << "\n";
    out << "# power_start=" << powerStart << "\n";
    out << "# power_end=" << powerEnd << "\n";
    out << "# allow_battery=" << (allowBattery ? 1 : 0) << "\n";
    out << "# adjacent_same_mesh=0\n";
    out << "# order_seed=" << orderSeed << "\n";
    out << "# warmup=" << warmup << "\n";
    out << "# repeats=" << repeats << "\n";
    out << "# draws=" << draws << "\n";
    out << "# map=" << map << "\n";
    out << "# near=" << nearD << "\n";
    out << "# far=" << farD << "\n";
    out << "# poses=" << lights.size() << "\n";
    out << "# groups=" << groups << "\n";
    out << "# discrete_exports=" << kDiscreteExportsCompiled << "\n";
    out << "pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median\n";
    for (const Row& r : rows) {
        out << r.pose << ',' << r.arm << ',' << r.casters << ',' << r.keptTriangles << ',' << r.gpuMedian << ',' << r.gpuMin
            << ',' << r.cpuMedian << '\n';
    }
    out.close();
    if (!out) return kExitWrite;
    std::printf("%s wrote %s (%zu poses, %d arms)\n", kTag, outPath.c_str(), lights.size(), armCount);
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    Args args;
    for (int i = 1; i < argc; ++i) {
        const std::string key = argv[i];
        if (key == "--self-check" || key == "--allow-battery") {
            args[key] = {"1"};
            continue;
        }
        if (key.rfind("--", 0) != 0 || i + 1 >= argc) {
            std::fprintf(stderr, "%s usage: %s\n", kTag, key.c_str());
            return kExitUsage;
        }
        args[key].push_back(argv[++i]);
    }
    if (args.count("--self-check")) return SelfCheck();
    const std::string mode = args.count("--mode") ? args["--mode"].back() : std::string("draw");
    if (mode == "groups") return RunGroups(args);
    if (mode == "labels") return RunLabels(args);
    if (mode == "draw") return RunDraw(args);
    std::fprintf(stderr, "%s unknown --mode %s\n", kTag, mode.c_str());
    return kExitUsage;
}
