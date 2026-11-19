// TwoPassOcclusionBench — the U3 GPU timing of svm-curved-occlusion-split
// (gate G-U3, GPU part; plan_svm_curved_occlusion_split.md Stage 2 Item 10).
//
// Dispatched as `nosp_svm_surface bench_twopass` (src/tools/svm_surface/ModeOccluders.cpp):
// this file is part of the core source glob, so it defines no main().
//
//   nosp_svm_surface bench_twopass --out DIR [--mesh dragon_res1] [--field F.nospfield]
//        [--tau T] [--depth-fraction Q] [--trials 30] [--frames 360] [--cold 64]
//        [--jump-every 30] [--jump-deg 15] [--ring-elev 60] [--width 1280 --height 720] [--smoke]
//
// DEVIATION FROM THE PLAN (recorded under plan Stage 2 Item 10): pass 2 does not
// build a Hi-Z pyramid with a downsample shader. It uses hardware occlusion
// queries (one box draw per pass-2 candidate, colour and depth writes off) and
// conditional rendering (glBeginConditionalRender, GL_QUERY_WAIT) to draw each
// candidate only if its box passed the depth test against the pass-1 depth
// buffer. That is the same two-pass scheme at full depth resolution (tighter
// than any Hi-Z level and still conservative) and needs no CPU readback inside
// the frame. A box that contains the eye or crosses the near plane is drawn
// unconditionally (its front faces may be clipped, so its query could lie).
//
// ARMS (depth test and back-face culling ON everywhere; one cluster-ordered
// vertex buffer of the winding-repaired mesh; arm order rotated per frame):
//   full       original order, no culling (context);
//   single     frustum-culled clusters, front-to-back, one pass (the G3c baseline);
//   temporal   two-pass, pass-1 = previous frame's drawn set (cold: depth heuristic);
//   depth      two-pass, pass-1 = nearest `depth-fraction` of the frustum clusters;
//   curved     two-pass, pass-1 = clusters with f >= tau (needs --field: TRAINED, rule 9);
//   hybrid     two-pass, pass-1 = temporal union curved (needs --field).
// Each arm keeps its own "previous drawn set" (pass 1 + pass-2 query hits, read
// back after the timed region), exactly like a real two-phase renderer.
//
// WORKLOADS (held-out cap, as `occluders`): W_jump (primary for G-U3: a ring at
// `ring-elev` with a `jump-deg` jump every `jump-every` frames), W_ring (1 deg
// steps), W_cold (independent cap poses; temporal falls back every frame).
//
// LOSSLESS CHECK ON THE GPU. Every triangle carries its original index as an
// RGB vertex colour (raylib's default shader passes it through unchanged). On
// the first frame of each workload in every trial (every frame with --smoke),
// each arm's image is read back and diffed against the `full` arm; mismatching
// pixels are reported per arm (`gpu_image_mismatch_pixels`). Equal-depth ties
// may legitimately resolve differently under a different draw order, so the
// number is reported, not used as a pass/fail on its own.
//
// TIMING: wall clock per arm-frame, serialised by glFinish (CPU selection +
// both passes + GPU work). Per trial and arm: median frame time. G-U3 (GPU)
// reads saved = median(temporal) - median(curved or hybrid) on W_jump per trial:
// median over trials + bootstrap 95 % CI (2000 resamples, fixed seed) and, from the
// same resamples, a 97.5 % CI (`ci975_*_ms`) for the Bonferroni-corrected curved-or-hybrid
// best-of-two gate (owner decision 2026-10-16). AC power
// is recorded; the stage refuses a timing verdict without it.
//
// RAII: window, render target, meshes, material and queries are released by
// destructors in reverse order of creation. Every draw is guarded by IsWindowReady().

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/MeshWindingCheck.hpp"
#include "nosp/spatial/OccluderSelection.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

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
#include <filesystem>
#include <memory>
#include <numeric>
#include <span>
#include <string>
#include <vector>

// GLFW is linked statically inside raylib; it resolves the GL entry points raylib
// does not wrap (same approach as SurfaceCullRenderBench and NOSPNeuralIndexDemo).
extern "C" void (*glfwGetProcAddress(const char* procname))(void);

namespace nosp::benchmark {

namespace {

namespace fs = std::filesystem;
using namespace nosp::spatial;
using Clock = std::chrono::steady_clock;

constexpr int kExitOk = 0;
constexpr int kExitError = 1;
constexpr int kExitUsage = 2;
constexpr unsigned kGlTriangles = 0x0004;
constexpr unsigned kGlAnySamplesPassed = 0x8C2F;
constexpr unsigned kGlQueryWait = 0x8E13;
constexpr unsigned kGlQueryResult = 0x8866;
constexpr float kCapY = 0.7f;

using PfnFinish = void (*)();
using PfnMultiDrawArrays = void (*)(unsigned mode, const int* first, const int* count, int drawcount);
using PfnDrawArrays = void (*)(unsigned mode, int first, int count);
using PfnGenQueries = void (*)(int n, unsigned* ids);
using PfnDeleteQueries = void (*)(int n, const unsigned* ids);
using PfnBeginQuery = void (*)(unsigned target, unsigned id);
using PfnEndQuery = void (*)(unsigned target);
using PfnGetQueryObjectuiv = void (*)(unsigned id, unsigned pname, unsigned* params);
using PfnBeginConditionalRender = void (*)(unsigned id, unsigned mode);
using PfnEndConditionalRender = void (*)();

struct Gl {
    PfnFinish finish = nullptr;
    PfnMultiDrawArrays multiDraw = nullptr;
    PfnDrawArrays drawArrays = nullptr;
    PfnGenQueries genQueries = nullptr;
    PfnDeleteQueries deleteQueries = nullptr;
    PfnBeginQuery beginQuery = nullptr;
    PfnEndQuery endQuery = nullptr;
    PfnGetQueryObjectuiv getQueryObjectuiv = nullptr;
    PfnBeginConditionalRender beginConditional = nullptr;
    PfnEndConditionalRender endConditional = nullptr;

    bool Load() {
        auto get = [](const char* n) { return glfwGetProcAddress(n); };
        finish = reinterpret_cast<PfnFinish>(get("glFinish"));
        multiDraw = reinterpret_cast<PfnMultiDrawArrays>(get("glMultiDrawArrays"));
        drawArrays = reinterpret_cast<PfnDrawArrays>(get("glDrawArrays"));
        genQueries = reinterpret_cast<PfnGenQueries>(get("glGenQueries"));
        deleteQueries = reinterpret_cast<PfnDeleteQueries>(get("glDeleteQueries"));
        beginQuery = reinterpret_cast<PfnBeginQuery>(get("glBeginQuery"));
        endQuery = reinterpret_cast<PfnEndQuery>(get("glEndQuery"));
        getQueryObjectuiv = reinterpret_cast<PfnGetQueryObjectuiv>(get("glGetQueryObjectuiv"));
        beginConditional = reinterpret_cast<PfnBeginConditionalRender>(get("glBeginConditionalRender"));
        endConditional = reinterpret_cast<PfnEndConditionalRender>(get("glEndConditionalRender"));
        return finish && multiDraw && drawArrays && genQueries && deleteQueries && beginQuery && endQuery &&
               getQueryObjectuiv && beginConditional && endConditional;
    }
};

struct BenchArgs {
    std::string mesh = "dragon_res1";
    std::string field;
    std::string out;
    float tau = std::nanf("");
    float depthFraction = 0.3f;
    int trials = 30;
    int frames = 360;
    int cold = 64;
    int jumpEvery = 30;
    float jumpDeg = 15.0f;
    float ringElev = 60.0f;
    int width = 1280;
    int height = 720;
    bool smoke = false;
    std::string dumpImages; ///< smoke diagnostic: PNGs of the image-check frames
};

int Usage(const char* why) {
    std::fprintf(stderr,
                 "nosp_svm_surface bench_twopass: %s\n"
                 "usage: nosp_svm_surface bench_twopass --out DIR [--mesh NAME] [--field F] [--tau T]\n"
                 "       [--depth-fraction Q] [--trials 30] [--frames 360] [--cold 64] [--jump-every 30]\n"
                 "       [--jump-deg 15] [--ring-elev 60] [--width W --height H] [--smoke]\n",
                 why);
    return kExitUsage;
}

bool Parse(int argc, char** argv, BenchArgs& a, std::string& err) {
    bool meshGiven = false;
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--smoke") { a.smoke = true; continue; }
        if (i + 1 >= argc) { err = "missing value for " + k; return false; }
        const std::string v = argv[++i];
        if (k == "--mesh") { a.mesh = v; meshGiven = true; }
        else if (k == "--field") a.field = v;
        else if (k == "--out") a.out = v;
        else if (k == "--tau") a.tau = std::strtof(v.c_str(), nullptr);
        else if (k == "--depth-fraction") a.depthFraction = std::strtof(v.c_str(), nullptr);
        else if (k == "--trials") a.trials = std::atoi(v.c_str());
        else if (k == "--frames") a.frames = std::atoi(v.c_str());
        else if (k == "--cold") a.cold = std::atoi(v.c_str());
        else if (k == "--jump-every") a.jumpEvery = std::atoi(v.c_str());
        else if (k == "--jump-deg") a.jumpDeg = std::strtof(v.c_str(), nullptr);
        else if (k == "--ring-elev") a.ringElev = std::strtof(v.c_str(), nullptr);
        else if (k == "--width") a.width = std::atoi(v.c_str());
        else if (k == "--height") a.height = std::atoi(v.c_str());
        else if (k == "--dump-images") a.dumpImages = v;
        else { err = "unknown argument " + k; return false; }
    }
    if (a.out.empty()) { err = "--out is required"; return false; }
    if (a.smoke) {
        if (!meshGiven) a.mesh = "bunny";
        a.trials = std::min(a.trials, 2);
        a.frames = std::min(a.frames, 12);
        a.cold = std::min(a.cold, 4);
        a.jumpEvery = std::min(a.jumpEvery, 4);
        a.width = std::min(a.width, 640);
        a.height = std::min(a.height, 360);
    }
    if (a.trials < 1 || a.frames < 1 || a.cold < 0 || a.width < 16 || a.height < 16 || a.jumpEvery < 1 ||
        !(a.depthFraction >= 0.0f && a.depthFraction <= 1.0f)) {
        err = "bad --trials / --frames / --cold / --jump-every / --depth-fraction / size";
        return false;
    }
    return true;
}

render::MeshLoadResult LoadNamedMesh(const std::string& name) {
    if (name == "bunny") return render::LoadBunnyMesh();
    if (name.find('/') == std::string::npos && name.find('\\') == std::string::npos) {
        const std::string path = render::ResolveAssetPath("external/3d/" + name + ".obj.txt");
        if (path.empty()) return {};
        return render::LoadObjMesh(path);
    }
    return render::LoadObjMesh(name);
}

// ---- RAII wrappers (destroyed in reverse order of declaration) ---------------

struct WindowGuard {
    bool open = false;
    WindowGuard(int w, int h) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(w, h, "nosp_svm_surface bench_twopass");
        open = IsWindowReady();
    }
    ~WindowGuard() {
        if (open) CloseWindow();
    }
    WindowGuard(const WindowGuard&) = delete;
    WindowGuard& operator=(const WindowGuard&) = delete;
};

struct TargetGuard {
    RenderTexture2D rt{};
    TargetGuard(int w, int h) { rt = LoadRenderTexture(w, h); }
    ~TargetGuard() {
        if (rt.id != 0) UnloadRenderTexture(rt);
    }
    TargetGuard(const TargetGuard&) = delete;
    TargetGuard& operator=(const TargetGuard&) = delete;
};

/// Vertex buffer of triangles in `order`, coloured with each triangle's
/// ORIGINAL index (RGB, 24 bits) for the lossless image diff.
struct IdMeshGuard {
    Mesh mesh{};
    IdMeshGuard(const std::vector<Triangle>& tris, std::span<const std::uint32_t> order) {
        mesh.vertexCount = static_cast<int>(order.size() * 3);
        mesh.triangleCount = static_cast<int>(order.size());
        mesh.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(order.size() * 9 * sizeof(float))));
        mesh.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(order.size() * 12)));
        for (std::size_t i = 0; i < order.size(); ++i) {
            const Triangle& t = tris[order[i]];
            const Vector3 v[3] = { t.v0, t.v1, t.v2 };
            const std::uint32_t id = order[i] + 1; // 0 = background
            for (int k = 0; k < 3; ++k) {
                mesh.vertices[i * 9 + k * 3 + 0] = v[k].x;
                mesh.vertices[i * 9 + k * 3 + 1] = v[k].y;
                mesh.vertices[i * 9 + k * 3 + 2] = v[k].z;
                mesh.colors[i * 12 + k * 4 + 0] = static_cast<unsigned char>(id & 0xFF);
                mesh.colors[i * 12 + k * 4 + 1] = static_cast<unsigned char>((id >> 8) & 0xFF);
                mesh.colors[i * 12 + k * 4 + 2] = static_cast<unsigned char>((id >> 16) & 0xFF);
                mesh.colors[i * 12 + k * 4 + 3] = 255;
            }
        }
        UploadMesh(&mesh, false);
    }
    ~IdMeshGuard() {
        if (mesh.vertices != nullptr) UnloadMesh(mesh);
    }
    IdMeshGuard(const IdMeshGuard&) = delete;
    IdMeshGuard& operator=(const IdMeshGuard&) = delete;
};

/// 36 vertices per cluster box, cluster c at [36c, 36c + 36).
struct BoxMeshGuard {
    Mesh mesh{};
    explicit BoxMeshGuard(std::span<const BoundingBox> boxes) {
        static constexpr int kFaces[12][3] = { { 0, 2, 1 }, { 1, 2, 3 }, { 4, 5, 6 }, { 5, 7, 6 },
                                               { 0, 1, 4 }, { 1, 5, 4 }, { 2, 6, 3 }, { 3, 6, 7 },
                                               { 0, 4, 2 }, { 2, 4, 6 }, { 1, 3, 5 }, { 3, 7, 5 } };
        mesh.vertexCount = static_cast<int>(boxes.size() * 36);
        mesh.triangleCount = static_cast<int>(boxes.size() * 12);
        mesh.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(boxes.size() * 36 * 3 * sizeof(float))));
        for (std::size_t c = 0; c < boxes.size(); ++c) {
            const BoundingBox& b = boxes[c];
            for (int f = 0; f < 12; ++f) {
                for (int k = 0; k < 3; ++k) {
                    const int corner = kFaces[f][k];
                    float* v = mesh.vertices + (c * 36 + std::size_t(f) * 3 + std::size_t(k)) * 3;
                    v[0] = (corner & 1) ? b.max.x : b.min.x;
                    v[1] = (corner & 2) ? b.max.y : b.min.y;
                    v[2] = (corner & 4) ? b.max.z : b.min.z;
                }
            }
        }
        UploadMesh(&mesh, false);
    }
    ~BoxMeshGuard() {
        if (mesh.vertices != nullptr) UnloadMesh(mesh);
    }
    BoxMeshGuard(const BoxMeshGuard&) = delete;
    BoxMeshGuard& operator=(const BoxMeshGuard&) = delete;
};

struct MaterialGuard {
    Material material{};
    MaterialGuard() { material = LoadMaterialDefault(); }
    ~MaterialGuard() { UnloadMaterial(material); }
    MaterialGuard(const MaterialGuard&) = delete;
    MaterialGuard& operator=(const MaterialGuard&) = delete;
};

struct QueryGuard {
    const Gl& gl;
    std::vector<unsigned> ids;
    QueryGuard(const Gl& g, std::size_t n) : gl(g), ids(n, 0u) {
        if (n > 0) gl.genQueries(static_cast<int>(n), ids.data());
    }
    ~QueryGuard() {
        if (!ids.empty() && IsWindowReady()) gl.deleteQueries(static_cast<int>(ids.size()), ids.data());
    }
    QueryGuard(const QueryGuard&) = delete;
    QueryGuard& operator=(const QueryGuard&) = delete;
};

/// Binds raylib's default shader (MVP + white diffuse) and `vao` for raw GL draws.
bool BeginRaw(const Material& mat, unsigned vao) {
    if (!IsWindowReady()) return false;
    rlDrawRenderBatchActive(); // flush raylib's own batch before raw GL
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlEnableShader(mat.shader.id);
    rlSetUniformMatrix(mat.shader.locs[SHADER_LOC_MATRIX_MVP], mvp);
    const float color[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    rlSetUniform(mat.shader.locs[SHADER_LOC_COLOR_DIFFUSE], color, RL_SHADER_UNIFORM_VEC4, 1);
    rlActiveTextureSlot(0);
    rlEnableTexture(rlGetTextureIdDefault());
    if (!rlEnableVertexArray(vao)) {
        rlDisableTexture();
        rlDisableShader();
        return false;
    }
    return true;
}

void EndRaw() {
    rlDisableVertexArray();
    rlDisableTexture();
    rlDisableShader();
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return (v.size() % 2) ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

// Two-sided bootstrap CIs of the median from the same 2000 resamples (fixed seed):
// lo/hi = 95 % (quantiles 0.025 / 0.975); lo975/hi975 = 97.5 % (0.0125 / 0.9875),
// the Bonferroni-corrected level for the curved-or-hybrid best-of-two gate
// (owner decision 2026-10-16). Reported only; the gate logic is unchanged.
void BootstrapMedianCi(const std::vector<double>& x, double& lo, double& hi, double& lo975, double& hi975) {
    lo = hi = lo975 = hi975 = 0.0;
    if (x.empty()) return;
    std::uint64_t s = 0xB007ull;
    std::vector<double> stats, sample(x.size());
    stats.reserve(2000);
    for (int b = 0; b < 2000; ++b) {
        for (auto& v : sample) {
            s = s * 6364136223846793005ull + 1442695040888963407ull;
            v = x[static_cast<std::size_t>((s >> 33) % x.size())];
        }
        stats.push_back(Median(sample));
    }
    std::sort(stats.begin(), stats.end());
    lo = stats[static_cast<std::size_t>(0.025 * double(stats.size() - 1))];
    hi = stats[static_cast<std::size_t>(0.975 * double(stats.size() - 1))];
    lo975 = stats[static_cast<std::size_t>(0.0125 * double(stats.size() - 1))];
    hi975 = stats[static_cast<std::size_t>(0.9875 * double(stats.size() - 1))];
}

enum Arm : int { kFull = 0, kSingle, kTemporal, kDepth, kCurved, kHybrid, kArmCount };
constexpr std::array<const char*, kArmCount> kArmNames = { "full", "single", "temporal", "depth", "curved", "hybrid" };

struct Pose {
    Camera3D cam{};
    bool cold = false;
};

} // namespace

int RunTwoPassOcclusionBench(int argc, char** argv, int acLineStatus) {
    BenchArgs a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Usage(err.c_str());

    const render::MeshLoadResult loaded = LoadNamedMesh(a.mesh);
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr, "bench_twopass: cannot load mesh '%s'\n", a.mesh.c_str());
        return kExitUsage;
    }
    std::vector<Triangle> tris;
    (void)MeshWindingCheck::CheckAndRepair(loaded.mesh.triangles, tris); // back-face culling needs a sane winding
    const BoundingBox bounds = loaded.mesh.bounds;
    const Vector3 center = loaded.mesh.Center();

    FieldParams params;
    bool haveField = false;
    if (!a.field.empty()) {
        if (!LoadFieldFile(a.field, params, &err)) {
            std::fprintf(stderr, "bench_twopass: cannot load field '%s': %s\n", a.field.c_str(), err.c_str());
            return kExitUsage;
        }
        haveField = true;
        if (std::isnan(a.tau)) a.tau = params.tau;
    }

    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const std::size_t nc = cs.Clusters().size();
    const std::vector<Vector3> centroids = cs.Centroids();
    const std::vector<BoundingBox> boxes = ClusterBoxes(cs);

    WindowGuard window(a.width, a.height);
    if (!window.open) {
        std::fprintf(stderr, "bench_twopass: no GL context (InitWindow failed); cannot render\n");
        return kExitUsage;
    }
    Gl gl;
    if (!gl.Load()) {
        std::fprintf(stderr, "bench_twopass: GL query / conditional-render entry points unavailable\n");
        return kExitUsage;
    }
    TargetGuard target(a.width, a.height);
    std::vector<std::uint32_t> identity(tris.size());
    std::iota(identity.begin(), identity.end(), 0u);
    IdMeshGuard fullMesh(tris, identity);
    IdMeshGuard clusterMesh(tris, cs.TrianglePermutation());
    BoxMeshGuard boxMesh(boxes);
    MaterialGuard material;
    QueryGuard queries(gl, nc);

    std::unique_ptr<ConditionalSurfaceField> field;
    if (haveField) field = std::make_unique<ConditionalSurfaceField>(params, centroids);

    // Workloads in the held-out cap.
    const float radius = camera::OrbitRig::AutoRadius(bounds, 45.0f, 1.15f);
    auto camAt = [&](Vector3 eye) {
        Camera3D cam{};
        cam.position = eye;
        cam.target = center;
        const Vector3 dir = Vector3Normalize(Vector3Subtract(center, eye));
        cam.up = std::fabs(dir.y) > 0.999f ? Vector3{ 0, 0, 1 } : Vector3{ 0, 1, 0 };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;
        return cam;
    };
    auto ring = [&](int jumpEvery) {
        std::vector<Pose> out;
        const double el = a.ringElev * DEG2RAD;
        for (int i = 0; i < a.frames; ++i) {
            const double jumps = jumpEvery > 0 ? std::floor(double(i) / jumpEvery) : 0.0;
            const double az = (double(i) + jumps * a.jumpDeg) * DEG2RAD;
            const Vector3 eye{ center.x + float(radius * std::cos(el) * std::cos(az)), center.y + float(radius * std::sin(el)),
                               center.z + float(radius * std::cos(el) * std::sin(az)) };
            out.push_back({ camAt(eye), i == 0 });
        }
        return out;
    };
    std::vector<Pose> wCold;
    {
        camera::OrbitParams cp;
        cp.count = a.cold * 8 + 64;
        cp.relaxSeed = 9301;
        for (const auto& p : camera::OrbitRig::Generate(bounds, cp)) {
            if (static_cast<int>(wCold.size()) >= a.cold) break;
            const Vector3 eye = Vector3Add(center, Vector3Scale(Vector3Normalize(Vector3Subtract(p.position, center)), radius));
            if (Vector3Normalize(Vector3Subtract(eye, center)).y <= kCapY) continue;
            wCold.push_back({ camAt(eye), true });
        }
    }
    struct Workload { const char* name; std::vector<Pose> poses; };
    std::vector<Workload> workloads = { { "W_jump", ring(a.jumpEvery) }, { "W_ring", ring(0) }, { "W_cold", wCold } };

    // Per-frame scratch, sized once (no allocation inside the timed region).
    std::vector<int> firsts(nc), counts(nc);
    std::vector<std::uint32_t> occ(nc), rank(nc), order(nc), pass2(nc), uncond(nc);
    std::vector<std::uint8_t> cand(nc), state(nc);
    std::vector<float> depthKey(nc), fKey(nc), dist(nc), theta(haveField ? field->CoeffCount() : 2);
    std::array<std::vector<std::uint8_t>, kArmCount> prevDrawn;
    for (auto& p : prevDrawn) p.assign(nc, 0);
    std::array<bool, kArmCount> havePrev{};

    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    const float nearD = static_cast<float>(rlGetCullDistanceNear());
    const float farD = static_cast<float>(rlGetCullDistanceFar());

    // Draw the clusters listed in ids[0..n) front-to-back in one multi-draw.
    auto drawSorted = [&](std::span<const std::uint32_t> ids, const Camera3D& cam) {
        const std::size_t n = ids.size();
        for (std::size_t i = 0; i < n; ++i) dist[ids[i]] = Vector3DistanceSqr(centroids[ids[i]], cam.position);
        std::copy(ids.begin(), ids.end(), order.begin());
        std::sort(order.begin(), order.begin() + static_cast<std::ptrdiff_t>(n),
                  [&](std::uint32_t x, std::uint32_t y) { return dist[x] < dist[y]; });
        for (std::size_t i = 0; i < n; ++i) {
            const Cluster& c = cs.Clusters()[order[i]];
            firsts[i] = static_cast<int>(c.firstTri * 3);
            counts[i] = static_cast<int>(c.triCount * 3);
        }
        if (n > 0 && BeginRaw(material.material, clusterMesh.mesh.vaoId)) {
            gl.multiDraw(kGlTriangles, firsts.data(), counts.data(), static_cast<int>(n));
            EndRaw();
        }
    };

    std::array<std::array<std::vector<double>, kArmCount>, 3> trialMedian;
    std::array<std::uint64_t, kArmCount> imageMismatch{}, imageChecks{}, drawnSum{}, drawnFrames{};
    std::vector<double> savedCurved, savedHybrid;
    Image fullImage{};
    const auto tStart = Clock::now();

    for (int trial = -1; trial < a.trials; ++trial) { // trial -1 = warm-up, discarded
        for (std::size_t w = 0; w < workloads.size(); ++w) {
            std::array<std::vector<double>, kArmCount> frameMs;
            havePrev.fill(false);
            const auto& poses = workloads[w].poses;
            for (std::size_t f = 0; f < poses.size(); ++f) {
                const Camera3D& cam = poses[f].cam;
                const Frustum fr = render::MakeFrustumFromCamera(cam, aspect, nearD, farD);
                const bool checkImage = trial >= 0 && (a.smoke || f == 0);
                if (poses[f].cold) havePrev.fill(false);
                for (int k = 0; k < kArmCount; ++k) {
                    // With checkImage, `full` must be rendered first of the frame.
                    const int effArm = checkImage ? k : (k + static_cast<int>(f)) % kArmCount;
                    if ((effArm == kCurved || effArm == kHybrid) && !haveField) continue;
                    std::uint32_t drawn = 0;
                    std::size_t nQ = 0, nU = 0;
                    const auto t0 = Clock::now();
                    BeginTextureMode(target.rt);
                    ClearBackground(BLANK);
                    BeginMode3D(cam);
                    rlEnableDepthTest();
                    rlEnableBackfaceCulling();
                    if (effArm == kFull) {
                        const int first = 0, count = static_cast<int>(tris.size() * 3);
                        if (BeginRaw(material.material, fullMesh.mesh.vaoId)) {
                            gl.multiDraw(kGlTriangles, &first, &count, 1);
                            EndRaw();
                        }
                        drawn = static_cast<std::uint32_t>(nc);
                    } else {
                        std::uint32_t nCand = 0;
                        for (std::size_t c = 0; c < nc; ++c) {
                            cand[c] = fr.Intersects(boxes[c]) ? 1 : 0;
                            if (cand[c]) occ[nCand++] = static_cast<std::uint32_t>(c);
                        }
                        if (effArm == kSingle) {
                            drawSorted(std::span<const std::uint32_t>(occ.data(), nCand), cam);
                            drawn = nCand;
                        } else {
                            // Pass-1 occluders.
                            ViewFrame frame{};
                            frame.eye = cam.position;
                            frame.forward = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
                            frame.valid = true;
                            NormalizedClusterDepth(frame, boxes, cand, depthKey);
                            OccluderInputs in;
                            in.candidate = cand;
                            in.normalizedDepth = depthKey;
                            if (haveField) {
                                field->Coefficients(cam.position, theta);
                                field->EvaluateUnits(theta, cam.position, fKey);
                                in.curvedKey = fKey;
                            }
                            if (havePrev[effArm]) in.prevVisible = prevDrawn[effArm];
                            OccluderParams p;
                            p.depthFraction = a.depthFraction;
                            p.curvedTau = haveField ? a.tau : 0.0f;
                            const OccluderSource src = effArm == kTemporal ? OccluderSource::Temporal
                                                       : effArm == kDepth  ? OccluderSource::DepthHeuristic
                                                       : effArm == kCurved ? OccluderSource::Curved
                                                                           : OccluderSource::HybridTemporalCurved;
                            const SelectResult sel = OccluderSelection::Select(src, in, p, rank, occ);
                            std::fill(state.begin(), state.end(), std::uint8_t{ 0 });
                            for (std::uint32_t i = 0; i < sel.count; ++i) state[occ[i]] = 1;
                            drawSorted(std::span<const std::uint32_t>(occ.data(), sel.count), cam);
                            // Pass 2: occlusion queries on the remaining candidates' boxes.
                            for (std::size_t c = 0; c < nc; ++c) {
                                if (!cand[c] || state[c] == 1) continue;
                                const BoundingBox& b = boxes[c];
                                const Vector3 fwd = frame.forward;
                                double zMin = 1e30;
                                for (int q = 0; q < 8; ++q) {
                                    const Vector3 corner{ (q & 1) ? b.max.x : b.min.x, (q & 2) ? b.max.y : b.min.y,
                                                          (q & 4) ? b.max.z : b.min.z };
                                    zMin = std::min(zMin, double(Vector3DotProduct(Vector3Subtract(corner, cam.position), fwd)));
                                }
                                if (zMin <= 1.01 * nearD) uncond[nU++] = static_cast<std::uint32_t>(c);
                                else pass2[nQ++] = static_cast<std::uint32_t>(c);
                            }
                            if (nQ > 0 && BeginRaw(material.material, boxMesh.mesh.vaoId)) {
                                rlColorMask(false, false, false, false);
                                rlDisableDepthMask();
                                rlDisableBackfaceCulling();
                                for (std::size_t i = 0; i < nQ; ++i) {
                                    gl.beginQuery(kGlAnySamplesPassed, queries.ids[pass2[i]]);
                                    gl.drawArrays(kGlTriangles, static_cast<int>(pass2[i] * 36), 36);
                                    gl.endQuery(kGlAnySamplesPassed);
                                }
                                rlEnableBackfaceCulling();
                                rlEnableDepthMask();
                                rlColorMask(true, true, true, true);
                                EndRaw();
                            }
                            if (nQ > 0 && BeginRaw(material.material, clusterMesh.mesh.vaoId)) {
                                for (std::size_t i = 0; i < nQ; ++i) {
                                    const Cluster& c = cs.Clusters()[pass2[i]];
                                    gl.beginConditional(queries.ids[pass2[i]], kGlQueryWait);
                                    gl.drawArrays(kGlTriangles, static_cast<int>(c.firstTri * 3), static_cast<int>(c.triCount * 3));
                                    gl.endConditional();
                                }
                                EndRaw();
                            }
                            drawSorted(std::span<const std::uint32_t>(uncond.data(), nU), cam);
                            drawn = sel.count + static_cast<std::uint32_t>(nU); // + query hits, added below
                        }
                    }
                    EndMode3D();
                    EndTextureMode();
                    gl.finish();
                    const double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();

                    // Outside the timed region: query hits -> this arm's drawn set.
                    if (effArm >= kTemporal) {
                        std::vector<std::uint8_t>& pd = prevDrawn[effArm];
                        std::fill(pd.begin(), pd.end(), std::uint8_t{ 0 });
                        for (std::size_t c = 0; c < nc; ++c) pd[c] = state[c] == 1 ? 1 : 0;
                        for (std::size_t i = 0; i < nU; ++i) pd[uncond[i]] = 1;
                        for (std::size_t i = 0; i < nQ; ++i) {
                            unsigned any = 1;
                            gl.getQueryObjectuiv(queries.ids[pass2[i]], kGlQueryResult, &any);
                            if (any != 0) {
                                pd[pass2[i]] = 1;
                                ++drawn;
                            }
                        }
                        havePrev[effArm] = true;
                    }
                    if (checkImage) {
                        Image img = LoadImageFromTexture(target.rt.texture);
                        if (!a.dumpImages.empty() && trial == 0 && w == 0 && f < 2) {
                            std::error_code dec;
                            fs::create_directories(a.dumpImages, dec);
                            const std::string png = (fs::path(a.dumpImages) / (std::string(kArmNames[effArm]) + "_f" +
                                                                                std::to_string(f) + ".png")).string();
                            (void)ExportImage(img, png.c_str());
                        }
                        if (effArm == kFull) {
                            if (fullImage.data != nullptr) UnloadImage(fullImage);
                            fullImage = img;
                        } else {
                            std::uint64_t diff = 0;
                            const auto* x = static_cast<const unsigned char*>(img.data);
                            const auto* y = static_cast<const unsigned char*>(fullImage.data);
                            const std::size_t px = std::size_t(img.width) * std::size_t(img.height);
                            if (x != nullptr && y != nullptr && img.width == fullImage.width && img.height == fullImage.height) {
                                for (std::size_t i = 0; i < px; ++i) {
                                    diff += (x[4 * i] != y[4 * i] || x[4 * i + 1] != y[4 * i + 1] || x[4 * i + 2] != y[4 * i + 2]) ? 1u : 0u;
                                }
                            } else {
                                diff = px;
                            }
                            imageMismatch[effArm] += diff;
                            ++imageChecks[effArm];
                            UnloadImage(img);
                        }
                    }
                    if (trial >= 0) {
                        frameMs[effArm].push_back(ms);
                        drawnSum[effArm] += drawn;
                        ++drawnFrames[effArm];
                    }
                }
            }
            if (trial < 0) continue;
            for (int arm = 0; arm < kArmCount; ++arm) {
                if (!frameMs[arm].empty()) trialMedian[w][arm].push_back(Median(frameMs[arm]));
            }
            if (w == 0 && haveField) {
                savedCurved.push_back(trialMedian[0][kTemporal].back() - trialMedian[0][kCurved].back());
                savedHybrid.push_back(trialMedian[0][kTemporal].back() - trialMedian[0][kHybrid].back());
            }
        }
    }
    if (fullImage.data != nullptr) UnloadImage(fullImage);
    const double elapsed = std::chrono::duration<double>(Clock::now() - tStart).count();

    double cLo = 0, cHi = 0, hLo = 0, hHi = 0;
    double cLo975 = 0, cHi975 = 0, hLo975 = 0, hHi975 = 0;
    BootstrapMedianCi(savedCurved, cLo, cHi, cLo975, cHi975);
    BootstrapMedianCi(savedHybrid, hLo, hHi, hLo975, hHi975);
    std::string gpuGate;
    if (!haveField) gpuGate = "not_reached: no --field (curved / hybrid arms need the trained field)";
    else if (a.smoke) gpuGate = "not_reached_smoke";
    else if (acLineStatus != 1) gpuGate = "not_reached: not on AC power";
    // Bonferroni best-of-two (owner decision 2026-10-16): judge on the 97.5 % lower bounds.
    else gpuGate = (cLo975 > 0.0 || hLo975 > 0.0) ? "gpu_pass" : "gpu_fail";

    std::error_code ec;
    fs::create_directories(a.out, ec);
    const fs::path reportPath = fs::path(a.out) / "bench_twopass_report.json";
    FILE* js = std::fopen(reportPath.string().c_str(), "w");
    if (!js) return kExitError;
    std::fprintf(js,
                 "{\n  \"tool\": \"nosp_svm_surface bench_twopass\",\n  \"mesh\": \"%s\",\n  \"smoke\": %s,\n"
                 "  \"triangles\": %zu,\n  \"clusters\": %zu,\n  \"frames\": %d,\n  \"cold\": %zu,\n  \"trials\": %d,\n"
                 "  \"resolution\": [%d, %d],\n  \"ac_power\": %d,\n  \"elapsed_s\": %.3f,\n  \"tau\": %.6g,\n"
                 "  \"depth_fraction\": %.6g,\n  \"pass2_method\": \"hardware occlusion query + conditional render "
                 "(GL_ANY_SAMPLES_PASSED, GL_QUERY_WAIT); boxes crossing the near plane drawn unconditionally\",\n"
                 "  \"timing_method\": \"wall clock per arm-frame, glFinish-serialised; per-trial median per arm\",\n"
                 "  \"workloads\": {\n",
                 a.mesh.c_str(), a.smoke ? "true" : "false", tris.size(), nc, a.frames, wCold.size(), a.trials,
                 a.width, a.height, acLineStatus, elapsed, double(haveField ? a.tau : 0.0f), double(a.depthFraction));
    for (std::size_t w = 0; w < workloads.size(); ++w) {
        std::fprintf(js, "    \"%s\": {", workloads[w].name);
        for (int arm = 0; arm < kArmCount; ++arm) {
            const bool avail = !((arm == kCurved || arm == kHybrid) && !haveField);
            if (avail) {
                std::fprintf(js, "\"%s\": {\"status\": \"measured\", \"median_ms\": %.6g}%s", kArmNames[arm],
                             Median(trialMedian[w][arm]), arm + 1 < kArmCount ? ", " : "");
            } else {
                std::fprintf(js, "\"%s\": {\"status\": \"unavailable: no --field\"}%s", kArmNames[arm],
                             arm + 1 < kArmCount ? ", " : "");
            }
        }
        std::fprintf(js, "}%s\n", w + 1 < workloads.size() ? "," : "");
    }
    std::fprintf(js, "  },\n  \"arms\": {");
    for (int arm = 0; arm < kArmCount; ++arm) {
        std::fprintf(js, "\"%s\": {\"mean_clusters_drawn\": %.6g, \"gpu_image_checks\": %llu, "
                         "\"gpu_image_mismatch_pixels\": %llu}%s",
                     kArmNames[arm], drawnFrames[arm] ? double(drawnSum[arm]) / double(drawnFrames[arm]) : 0.0,
                     (unsigned long long)imageChecks[arm], (unsigned long long)imageMismatch[arm],
                     arm + 1 < kArmCount ? ", " : "");
    }
    std::fprintf(js, "},\n  \"saved_temporal_minus_curved_W_jump\": {\"median_ms\": %.6g, \"ci95_low_ms\": %.6g, "
                     "\"ci95_high_ms\": %.6g, \"ci975_low_ms\": %.6g, \"ci975_high_ms\": %.6g},\n"
                     "  \"saved_temporal_minus_hybrid_W_jump\": {\"median_ms\": %.6g, "
                     "\"ci95_low_ms\": %.6g, \"ci95_high_ms\": %.6g, \"ci975_low_ms\": %.6g, \"ci975_high_ms\": %.6g},\n"
                     "  \"gate_g_u3_gpu\": \"%s\"\n}\n",
                 Median(savedCurved), cLo, cHi, cLo975, cHi975, Median(savedHybrid), hLo, hHi, hLo975, hHi975,
                 gpuGate.c_str());
    std::fclose(js);

    std::printf("bench_twopass %s: %zu tris, %zu clusters, %d trial(s); W_jump median ms:", a.mesh.c_str(), tris.size(), nc,
                a.trials);
    for (int arm = 0; arm < kArmCount; ++arm) std::printf(" %s=%.3f", kArmNames[arm], Median(trialMedian[0][arm]));
    std::printf("\n  image mismatch px:");
    for (int arm = 1; arm < kArmCount; ++arm) {
        std::printf(" %s=%llu/%llu checks", kArmNames[arm], (unsigned long long)imageMismatch[arm],
                    (unsigned long long)imageChecks[arm]);
    }
    std::printf("\n  AC %d; %.1f s; G-U3 GPU: %s -> %s\n", acLineStatus, elapsed, gpuGate.c_str(),
                reportPath.string().c_str());
    return kExitOk;
}

} // namespace nosp::benchmark
