// nosp_x109_shadow_caster_culling - idea 109 (shadow-caster culling learned from the light view): the GPU time of the
// shadow-map pass drawing a kept subset of a mesh's groups, per light pose. A standalone tool.
// Plan: .ignore/implementation/plan_shadow_caster_culling.md, sections 3.3, 3.6 and 4.
//
//   nosp_x109_shadow_caster_culling --self-check
//   nosp_x109_shadow_caster_culling --mode draw --mesh OBJ --group-of FILE --lights CSV --rig x,y,z --fovy F --map N
//                        --near F --far F --draws D --warmup W --repeats R --order-seed S
//                        --arm NAME=full|full_b|lightfrustum|net:MASKPATH [--arm ...] --out PREFIX [--allow-battery]
//   nosp_x109_shadow_caster_culling --mode labels ...          (not wired yet, see RunLabels)
//
// Writes PREFIX_shadow.csv: '#' header lines (key=value), then the columns pose,arm,casters,kept_triangles,gpu_ns_median,
// gpu_ns_min,cpu_ns_median. gpu_ns_* is per timed query (D draws of the arm's kept mesh into the shadow map), read after
// GlFinish(); cpu_ns_median is steady_clock around the submission of the same D draws. Exit codes: 0 ok, 1 write failure,
// 2 usage or input error, 3 not on AC power without --allow-battery (not wired yet, see the TODO in main).
//
// Arms. full and full_b are the whole mesh (two separate uploads: the A/A control). lightfrustum keeps every group whose
// box meets the light's view frustum (six planes, positive-vertex test; square image, aspect 1). net:PATH keeps the groups
// whose byte is 1 in row k of the mask file for the k-th light row (uint8, poses x groups). Each pose uploads its arms once,
// then the arms are timed in rounds in idea 80's order (no arm twice in a row, including across rounds).
//
// Geometry: the mesh is read with raylib's LoadModel (it needs the window). Groups come from --group-of (int32 per triangle,
// written by the flow from idea 79's prepare output). The shadow map is a RenderTexture; the light view and projection are
// set with raylib's MatrixLookAt and MatrixPerspective, so the near and far planes are the flags' values.

#include "x97_gl_timer.hpp" // idea 97's GPU timer, compiled by path (GpuDrawTimer, GlString, GlFinish); not copied

#include "raylib.h"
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
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

constexpr const char* kTag = "[x109_shadow]";
constexpr int kExitOk = 0;
constexpr int kExitWrite = 1;
constexpr int kExitUsage = 2;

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

struct Light {
    int pose = 0;
    int direction = 0;
    float eye[3] = {0.0f, 0.0f, 0.0f};
};

struct Arm {
    std::string name;
    std::string kind;                 // full, full_b, lightfrustum or net
    std::vector<std::uint8_t> mask;   // net only: poses x groups, 1 = drawn
};

// A light view frustum for the baseline: planes a.x*v.x + a.y*v.y + a.z*v.z + b >= 0 in view space (x right, y up, z
// forward), with |x| <= t z, |y| <= t z, near <= z <= far.
struct Frustum {
    float eye[3]{};
    float right[3]{};
    float up[3]{};
    float fwd[3]{};
    float t = 1.0f;       // tan(fovy / 2), aspect 1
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

// The frustum of a light at `eye` aimed at `target` with world up `up`. False for a degenerate aim.
bool MakeFrustum(const float* eye, const float* target, const float* worldUp, float fovyDeg, float nearD, float farD,
                 Frustum& out) {
    float fwd[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    if (!Normalise3(fwd)) return false;
    float right[3];
    Cross3(fwd, worldUp, right);
    if (!Normalise3(right)) return false;
    float up[3];
    Cross3(right, fwd, up);
    for (int i = 0; i < 3; ++i) {
        out.eye[i] = eye[i];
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
        {1.0f, 0.0f, f.t, 0.0f},     // left
        {-1.0f, 0.0f, f.t, 0.0f},    // right
        {0.0f, 1.0f, f.t, 0.0f},     // bottom
        {0.0f, -1.0f, f.t, 0.0f},    // top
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

// Every triangle as its three corners (9 floats), with its group index.
struct Triangles {
    std::vector<float> corners;
    std::vector<int> group;
    int count() const { return static_cast<int>(group.size()); }
};

bool LoadTriangles(const std::string& meshPath, const std::string& groupPath, Triangles& out, std::string& error) {
    Model model = LoadModel(meshPath.c_str());
    if (model.meshCount == 0) {
        error = "no mesh in " + meshPath;
        UnloadModel(model);
        return false;
    }
    std::vector<std::int32_t> groupOf;
    std::vector<std::uint8_t> raw;
    if (!ReadBytes(groupPath, raw) || raw.size() % 4 != 0) {
        error = "cannot read int32 group map " + groupPath;
        UnloadModel(model);
        return false;
    }
    groupOf.resize(raw.size() / 4);
    std::memcpy(groupOf.data(), raw.data(), raw.size());
    int tri = 0;
    for (int m = 0; m < model.meshCount; ++m) {
        const Mesh& mesh = model.meshes[m];
        const int count = mesh.indices ? mesh.triangleCount : mesh.vertexCount / 3;
        for (int t = 0; t < count; ++t, ++tri) {
            for (int c = 0; c < 3; ++c) {
                const int v = mesh.indices ? mesh.indices[3 * t + c] : 3 * t + c;
                for (int k = 0; k < 3; ++k) out.corners.push_back(mesh.vertices[3 * v + k]);
            }
        }
    }
    if (static_cast<std::size_t>(tri) != groupOf.size()) {
        error = "the group map has " + std::to_string(groupOf.size()) + " entries, the mesh " + std::to_string(tri) +
                " triangles";
        UnloadModel(model);
        return false;
    }
    for (std::int32_t g : groupOf) out.group.push_back(static_cast<int>(g));
    UnloadModel(model);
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

// ---- kept meshes and the timed draw -----------------------------------------------------------------------------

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

// The light's view and projection, the same basis MakeFrustum used (world up y, aspect 1).
void SetLightMatrices(const Frustum& f, const float* rig, float fovyDeg) {
    const Vector3 eye{f.eye[0], f.eye[1], f.eye[2]};
    const Vector3 target{rig[0], rig[1], rig[2]};
    const Vector3 up{0.0f, 1.0f, 0.0f};
    rlSetMatrixProjection(MatrixPerspective(fovyDeg * DEG2RAD, 1.0, f.nearD, f.farD));
    rlSetMatrixModelview(MatrixLookAt(eye, target, up));
}

// One timed unit's body: clear the shadow map and draw the kept mesh `draws` times, depth only (colour writes off).
void DrawShadowPass(RenderTexture2D& shadow, const Mesh& mesh, const Material& material, const Frustum& f, const float* rig,
                    float fovyDeg, int draws, bool haveTriangles) {
    BeginTextureMode(shadow);
    rlClearScreenBuffers();
    SetLightMatrices(f, rig, fovyDeg);
    if (haveTriangles) {
        for (int d = 0; d < draws; ++d) DrawMesh(mesh, material, MatrixIdentity());
    }
    EndTextureMode();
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

// ---- modes ------------------------------------------------------------------------------------------------------

int SelfCheck() {
    // A box on the axis in front of the eye is kept; one behind it, one off to the side, and one beyond the far plane are not.
    Frustum f;
    const float eye[3] = {0.0f, 0.0f, 5.0f}, target[3] = {0.0f, 0.0f, 0.0f}, up[3] = {0.0f, 1.0f, 0.0f};
    if (!MakeFrustum(eye, target, up, 60.0f, 0.1f, 100.0f, f)) {
        std::fprintf(stderr, "%s self-check: degenerate frustum\n", kTag);
        return kExitUsage;
    }
    const float inLo[3] = {-0.5f, -0.5f, -0.5f}, inHi[3] = {0.5f, 0.5f, 0.5f};
    const float behindLo[3] = {-0.5f, -0.5f, 9.5f}, behindHi[3] = {0.5f, 0.5f, 10.5f};
    const float sideLo[3] = {49.5f, -0.5f, -0.5f}, sideHi[3] = {50.5f, 0.5f, 0.5f};
    const float farLo[3] = {-0.5f, -0.5f, -199.0f}, farHi[3] = {0.5f, 0.5f, -198.0f};
    const bool ok = BoxMeetsFrustum(f, inLo, inHi) && !BoxMeetsFrustum(f, behindLo, behindHi) &&
                    !BoxMeetsFrustum(f, sideLo, sideHi) && !BoxMeetsFrustum(f, farLo, farHi);
    float v[3];
    const bool parsed = ParseVec3("1.5,-2,3", v) && v[0] == 1.5f && v[1] == -2.0f && v[2] == 3.0f;
    if (!ok || !parsed) {
        std::fprintf(stderr, "%s self-check failed (frustum %d, parse %d)\n", kTag, ok ? 1 : 0, parsed ? 1 : 0);
        return kExitUsage;
    }
    std::printf("%s self-check ok\n", kTag);
    return kExitOk;
}

int RunLabels() {
    // TODO(main session): the visible-group labels (plan 3.3) need idea 79's closest-hit code, compiled by path as idea 100's
    // labels mode does (x79_labels.cpp). It is not read or wired here, so the tool refuses the mode.
    std::fprintf(stderr, "%s labels mode is not wired yet: TODO(main session), idea 79's closest-hit code\n", kTag);
    return kExitUsage;
}

int RunDraw(const std::map<std::string, std::vector<std::string>>& args) {
    auto need = [&](const char* key) -> std::string {
        auto it = args.find(key);
        if (it == args.end() || it->second.empty()) {
            std::fprintf(stderr, "%s missing %s\n", kTag, key);
            std::exit(kExitUsage);
        }
        return it->second.back();
    };
    float rig[3];
    if (!ParseVec3(need("--rig"), rig)) {
        std::fprintf(stderr, "%s --rig must be x,y,z\n", kTag);
        return kExitUsage;
    }
    const float fovy = std::strtof(need("--fovy").c_str(), nullptr);
    const int map = std::atoi(need("--map").c_str());
    const float nearD = std::strtof(need("--near").c_str(), nullptr);
    const float farD = std::strtof(need("--far").c_str(), nullptr);
    const int draws = std::atoi(need("--draws").c_str());
    const int warmup = std::atoi(need("--warmup").c_str());
    const int repeats = std::atoi(need("--repeats").c_str());
    const unsigned orderSeed = static_cast<unsigned>(std::strtoul(need("--order-seed").c_str(), nullptr, 10));
    const std::string outPrefix = need("--out");
    const bool allowBattery = args.count("--allow-battery") > 0;
    if (map <= 0 || draws <= 0 || repeats <= 0 || warmup < 0 || !(fovy > 0.0f) || !(nearD > 0.0f) || !(farD > nearD)) {
        std::fprintf(stderr, "%s bad --map, --draws, --repeats, --warmup, --fovy, --near or --far\n", kTag);
        return kExitUsage;
    }

    std::string error;
    std::vector<Light> lights = ReadLights(need("--lights"), error);
    if (lights.empty()) {
        std::fprintf(stderr, "%s %s\n", kTag, error.empty() ? "no light poses" : error.c_str());
        return kExitUsage;
    }
    std::vector<Arm> arms;
    for (const std::string& spec : args.count("--arm") ? args.at("--arm") : std::vector<std::string>{}) {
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
            if (!ReadBytes(spec.substr(eq + 1 + 4), a.mask)) {
                std::fprintf(stderr, "%s cannot read mask %s\n", kTag, spec.substr(eq + 5).c_str());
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
    if (!LoadTriangles(need("--mesh"), need("--group-of"), tris, error)) {
        std::fprintf(stderr, "%s %s\n", kTag, error.c_str());
        return kExitUsage;
    }
    std::vector<float> boxLo, boxHi;
    int groups = 0;
    GroupBoxes(tris, boxLo, boxHi, groups);
    for (const Arm& a : arms) {
        if (a.kind == "net" && a.mask.size() != static_cast<std::size_t>(lights.size()) * groups) {
            std::fprintf(stderr, "%s mask %s has %zu bytes, expected %zu (poses x groups)\n", kTag, a.name.c_str(),
                         a.mask.size(), lights.size() * static_cast<std::size_t>(groups));
            return kExitUsage;
        }
    }

    // Window and GL context first: the timer, the shadow map and the uploads all need it.
    SetConfigFlags(FLAG_WINDOW_HIDDEN);
    InitWindow(map, map, "nosp_x109_shadow_caster_culling");
    const std::string renderer = GlString(nosp::x97::kGlRenderer);
    nosp::x97::GpuDrawTimer timer;
    const int slotsPerPose = repeats * static_cast<int>(arms.size());
    if (!timer.Init(static_cast<std::size_t>(slotsPerPose), error)) {
        std::fprintf(stderr, "%s timer: %s\n", kTag, error.c_str());
        CloseWindow();
        return kExitUsage;
    }
    RenderTexture2D shadow = LoadRenderTexture(map, map);
    Material material = LoadMaterialDefault();

    const std::string outPath = outPrefix + "_shadow.csv";
    std::ofstream out(outPath);
    if (!out) {
        std::fprintf(stderr, "%s cannot write %s\n", kTag, outPath.c_str());
        UnloadMaterial(material);
        UnloadRenderTexture(shadow);
        CloseWindow();
        return kExitWrite;
    }
    out << "# tool=nosp_x109_shadow_caster_culling\n";
    out << "# renderer=" << renderer << "\n";
    out << "# order_seed=" << orderSeed << "\n# warmup=" << warmup << "\n# repeats=" << repeats << "\n";
    out << "# draws=" << draws << "\n# map=" << map << "\n# near=" << nearD << "\n# far=" << farD << "\n";
    out << "# poses=" << lights.size() << "\n# groups=" << groups << "\n";
    out << "# allow_battery=" << (allowBattery ? 1 : 0) << "\n# discrete_exports=" << kDiscreteExportsCompiled << "\n";
    out << "# TODO(main session): the power check (plan 4) is not wired; exit 3 is never returned yet\n";
    out << "pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median\n";

    std::mt19937 rng(orderSeed);
    const int armCount = static_cast<int>(arms.size());
    for (const Light& light : lights) {
        // Upload this pose's arms once (outside the timer), then time them in rounds.
        std::vector<Mesh> meshes(armCount);
        std::vector<int> keptTris(armCount, 0), keptCasters(armCount, 0);
        Frustum frustum;
        const float worldUp[3] = {0.0f, 1.0f, 0.0f};
        if (!MakeFrustum(light.eye, rig, worldUp, fovy, nearD, farD, frustum)) {
            std::fprintf(stderr, "%s pose %d: degenerate aim\n", kTag, light.pose);
            return kExitUsage;
        }
        for (int a = 0; a < armCount; ++a) {
            std::vector<std::uint8_t> keep(groups, 1);
            if (arms[a].kind == "lightfrustum") {
                for (int g = 0; g < groups; ++g) {
                    keep[g] = BoxMeetsFrustum(frustum, &boxLo[3 * g], &boxHi[3 * g]) ? 1 : 0;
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
                const int round = r - warmup;
                const int slot = round * armCount + a;
                if (timed) timer.Begin(static_cast<std::size_t>(slot));
                const auto t0 = Clock::now();
                DrawShadowPass(shadow, meshes[a], material, frustum, rig, fovy, draws, keptTris[a] > 0);
                const auto t1 = Clock::now();
                if (timed) {
                    timer.End();
                    cpuNs[static_cast<std::size_t>(slot)] = std::chrono::duration<double, std::nano>(t1 - t0).count();
                }
            }
        }
        nosp::x97::GlFinish();

        for (int a = 0; a < armCount; ++a) {
            std::vector<double> gpu, cpu;
            for (int round = 0; round < repeats; ++round) {
                const int slot = round * armCount + a;
                gpu.push_back(static_cast<double>(timer.Elapsed(static_cast<std::size_t>(slot))));
                cpu.push_back(cpuNs[static_cast<std::size_t>(slot)]);
            }
            const double gpuMin = gpu.empty() ? 0.0 : *std::min_element(gpu.begin(), gpu.end());
            out << light.pose << ',' << arms[a].name << ',' << keptCasters[a] << ',' << keptTris[a] << ','
                << Median(gpu) << ',' << gpuMin << ',' << Median(cpu) << '\n';
        }
        for (int a = 0; a < armCount; ++a) {
            if (meshes[a].vertices) UnloadMesh(meshes[a]);
        }
    }
    out.close();

    UnloadMaterial(material);
    UnloadRenderTexture(shadow);
    CloseWindow();
    std::printf("%s wrote %s (%zu poses, %d arms)\n", kTag, outPath.c_str(), lights.size(), armCount);
    return kExitOk;
}

} // namespace

int main(int argc, char** argv) {
    std::map<std::string, std::vector<std::string>> args;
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
    if (mode == "labels") return RunLabels();
    if (mode == "draw") return RunDraw(args);
    std::fprintf(stderr, "%s unknown --mode %s\n", kTag, mode.c_str());
    return kExitUsage;
}
