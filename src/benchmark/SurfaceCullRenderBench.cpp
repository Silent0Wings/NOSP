// SurfaceCullRenderBench — the U2 render bench of svm-curved-occlusion-split
// (gate G3c; plan_svm_curved_occlusion_split.md Stage 2 Item 8).
//
// Dispatched as `nosp_svm_surface bench` (src/tools/svm_surface/ModeQuery.cpp):
// this file is part of the core source glob, so it defines no main().
//
//   nosp_svm_surface bench --mesh dragon_res1 --field F.nospfield --rings 4
//                          --trials 30 --out DIR [--frames-per-ring 360]
//                          [--width 1280 --height 720] [--smoke [--smoke-synthetic-field]]
//
// ARMS (back-face culling and the depth test ON in every arm; one
// glMultiDrawArrays call per arm-frame over one cluster-ordered vertex buffer,
// so the submission method is identical across arms):
//   (a) full, original triangle order, no culling;
//   (b) BASELINE: clusters frustum-culled (flat loop, shared Frustum::Intersects)
//       and sorted front-to-back by centroid distance (early-Z), then drawn;
//   (d) U2: theta(p) + SurfacePrunedQuery::Query at the field's frozen tau, the
//       surviving clusters sorted front-to-back, then drawn. Its CPU time is
//       inside the measured frame.
//   (c) planar, (e) kNN lookup, (f) oracle need idea-19 / U1b artefacts and are
//       reported as `unavailable` (never filled in).
//
// TIMING: wall clock per arm-frame, serialised by glFinish (CPU work + GPU
// draw of that arm, nothing else in flight). Arm order rotates per frame. A
// trial = every frame of every ring; per trial and arm the median frame time.
// G3c reads saved = median_b - median_d per trial: its median over trials and a
// bootstrap 95 % CI (2000 resamples, fixed seed) of that median. AC power is
// recorded; the stage refuses a G3c decision without it.
// DECISION A2 (2026-10-16, PROPOSED): the flow gates BOTH (a)-(d) and (b)-(d).
// The stage needs the CI lower bounds of saved_a_minus_d and saved_b_minus_d to
// each be > 0 (no same-run arm selection). The saved_b_minus_d block here is the
// (b) half; saved_a_minus_d is the (a) half. This file defines no new key.
//
// Rings: 4 held-out rings at elevations {10, 25, 40, -15} degrees, 1-degree
// azimuth steps, radius = OrbitRig::AutoRadius(bounds, 45, 1.15).
//
// --smoke: 1 ring x 8 frames x 2 trials, bunny by default. --smoke-synthetic-field
// (smoke only) runs arm (d) with a deterministic synthetic field to exercise
// the code path; that arm is then reported as `smoke_synthetic`, never `measured`.
//
// RAII: the window, render target, meshes and material are released by
// destructors in reverse order of creation. Every draw is guarded by
// IsWindowReady().

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/SurfacePrunedQuery.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"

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
#include <filesystem>
#include <memory>
#include <numeric>
#include <span>
#include <string>
#include <vector>

// GLFW is linked statically inside raylib; only this entry point is needed to
// reach the two GL calls raylib does not wrap (same approach as the
// NOSPNeuralIndexDemo GPU timer).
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

using PfnFinish = void (*)();
using PfnMultiDrawArrays = void (*)(unsigned mode, const int* first, const int* count, int drawcount);

struct BenchArgs {
    std::string mesh = "dragon_res1";
    std::string field;
    std::string out;
    int rings = 4;
    int framesPerRing = 360;
    int trials = 30;
    int width = 1280;
    int height = 720;
    bool smoke = false;
    bool smokeSyntheticField = false;
};

int Usage(const char* why) {
    std::fprintf(stderr,
                 "nosp_svm_surface bench: %s\n"
                 "usage: nosp_svm_surface bench --mesh NAME --field F --out DIR [--rings 4] [--trials 30]\n"
                 "       [--frames-per-ring 360] [--width W --height H] [--smoke [--smoke-synthetic-field]]\n",
                 why);
    return kExitUsage;
}

bool Parse(int argc, char** argv, BenchArgs& a, std::string& err) {
    bool meshGiven = false;
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k == "--smoke") { a.smoke = true; continue; }
        if (k == "--smoke-synthetic-field") { a.smokeSyntheticField = true; continue; }
        if (i + 1 >= argc) { err = "missing value for " + k; return false; }
        const std::string v = argv[++i];
        if (k == "--mesh") { a.mesh = v; meshGiven = true; }
        else if (k == "--field") a.field = v;
        else if (k == "--out") a.out = v;
        else if (k == "--rings") a.rings = std::atoi(v.c_str());
        else if (k == "--frames-per-ring") a.framesPerRing = std::atoi(v.c_str());
        else if (k == "--trials") a.trials = std::atoi(v.c_str());
        else if (k == "--width") a.width = std::atoi(v.c_str());
        else if (k == "--height") a.height = std::atoi(v.c_str());
        else { err = "unknown argument " + k; return false; }
    }
    if (a.out.empty()) { err = "--out is required"; return false; }
    if (a.smokeSyntheticField && !a.smoke) { err = "--smoke-synthetic-field is only allowed with --smoke"; return false; }
    if (a.smokeSyntheticField && !a.field.empty()) { err = "give --field or --smoke-synthetic-field, not both"; return false; }
    if (a.smoke) {
        if (!meshGiven) a.mesh = "bunny";
        a.rings = 1;
        a.framesPerRing = std::min(a.framesPerRing, 8);
        a.trials = std::min(a.trials, 2);
        a.width = std::min(a.width, 640);
        a.height = std::min(a.height, 360);
    }
    if (a.rings < 1 || a.rings > 4 || a.framesPerRing < 1 || a.trials < 1 || a.width < 16 || a.height < 16) {
        err = "bad --rings (1..4) / --frames-per-ring / --trials / size";
        return false;
    }
    return true;
}

render::MeshLoadResult LoadNamedMesh(const std::string& name) {
    if (name == "bunny") return render::LoadBunnyMesh();
    if (name.rfind("dragon_res", 0) == 0) {
        const std::string path = render::ResolveAssetPath("external/3d/" + name + ".obj.txt");
        if (path.empty()) return {};
        return render::LoadObjMesh(path);
    }
    return render::LoadObjMesh(name);
}

/// Deterministic SMOKE-ONLY field (never a measurement; see file header).
FieldParams SmokeSyntheticField(const BoundingBox& bounds) {
    FieldParams p;
    p.D = 32;
    p.rffSeed = 0x5EEDull;
    p.frame.center = Vector3Scale(Vector3Add(bounds.min, bounds.max), 0.5f);
    p.frame.radius = 0.5f * Vector3Distance(bounds.min, bounds.max);
    std::uint64_t s = p.rffSeed;
    auto uniform = [&s]() {
        s = s * 6364136223846793005ull + 1442695040888963407ull;
        return (static_cast<double>(s >> 11) + 0.5) * (1.0 / 9007199254740992.0);
    };
    auto normal = [&](double sigma) {
        const double u1 = uniform(), u2 = uniform();
        return static_cast<float>(sigma * std::sqrt(-2.0 * std::log(u1)) * std::cos(6.283185307179586 * u2));
    };
    p.G.resize(3 * p.D);
    p.H.resize(3 * p.D);
    p.S.resize(p.D);
    p.Phi.resize(p.D);
    for (auto& v : p.G) v = normal(1.0 / p.sigmaX);
    for (auto& v : p.H) v = normal(1.0 / p.sigmaOmega);
    for (auto& v : p.S) v = normal(1.0 / p.sigmaRho);
    for (auto& v : p.Phi) v = static_cast<float>(6.283185307179586 * uniform());
    p.weights.assign(p.D + 2, 0.0f);
    p.weights[0] = 2.0f;
    for (std::uint32_t k = 0; k < p.D; ++k) p.weights[2 + k] = normal(0.1);
    p.tau = 0.0f;
    return p;
}

// ---- RAII wrappers (destroyed in reverse order of declaration) ---------------

struct WindowGuard {
    bool open = false;
    WindowGuard(int w, int h) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(w, h, "nosp_svm_surface bench");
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

struct MeshGuard {
    Mesh mesh{};
    explicit MeshGuard(const std::vector<Triangle>& tris, std::span<const std::uint32_t> order) {
        mesh.vertexCount = static_cast<int>(order.size() * 3);
        mesh.triangleCount = static_cast<int>(order.size());
        mesh.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(order.size() * 9 * sizeof(float))));
        for (std::size_t i = 0; i < order.size(); ++i) {
            const Triangle& t = tris[order[i]];
            const Vector3 v[3] = { t.v0, t.v1, t.v2 };
            for (int k = 0; k < 3; ++k) {
                mesh.vertices[i * 9 + k * 3 + 0] = v[k].x;
                mesh.vertices[i * 9 + k * 3 + 1] = v[k].y;
                mesh.vertices[i * 9 + k * 3 + 2] = v[k].z;
            }
        }
        UploadMesh(&mesh, false);
    }
    ~MeshGuard() {
        if (mesh.vertices != nullptr) UnloadMesh(mesh);
    }
    MeshGuard(const MeshGuard&) = delete;
    MeshGuard& operator=(const MeshGuard&) = delete;
};

struct MaterialGuard {
    Material material{};
    MaterialGuard() { material = LoadMaterialDefault(); }
    ~MaterialGuard() { UnloadMaterial(material); }
    MaterialGuard(const MaterialGuard&) = delete;
    MaterialGuard& operator=(const MaterialGuard&) = delete;
};

/// One glMultiDrawArrays over the bound VAO, with raylib's default shader.
void DrawRuns(const Mesh& mesh, const Material& mat, PfnMultiDrawArrays multiDraw,
              const int* firsts, const int* counts, int n) {
    if (!IsWindowReady() || n <= 0) return;
    rlDrawRenderBatchActive(); // flush raylib's own batch before raw GL
    const Matrix mvp = MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection());
    rlEnableShader(mat.shader.id);
    rlSetUniformMatrix(mat.shader.locs[SHADER_LOC_MATRIX_MVP], mvp);
    const float color[4] = { 0.8f, 0.8f, 0.8f, 1.0f };
    rlSetUniform(mat.shader.locs[SHADER_LOC_COLOR_DIFFUSE], color, RL_SHADER_UNIFORM_VEC4, 1);
    rlActiveTextureSlot(0);
    rlEnableTexture(rlGetTextureIdDefault());
    if (rlEnableVertexArray(mesh.vaoId)) {
        multiDraw(kGlTriangles, firsts, counts, n);
        rlDisableVertexArray();
    }
    rlDisableTexture();
    rlDisableShader();
}

double Median(std::vector<double> v) {
    if (v.empty()) return 0.0;
    std::sort(v.begin(), v.end());
    const std::size_t m = v.size() / 2;
    return (v.size() % 2) ? v[m] : 0.5 * (v[m - 1] + v[m]);
}

void BootstrapMedianCi(const std::vector<double>& x, double& lo, double& hi) {
    lo = hi = 0.0;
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
    lo = stats[static_cast<std::size_t>(0.025 * (stats.size() - 1))];
    hi = stats[static_cast<std::size_t>(0.975 * (stats.size() - 1))];
}

} // namespace

int RunSurfaceCullBench(int argc, char** argv, int acLineStatus) {
    BenchArgs a;
    std::string err;
    if (!Parse(argc, argv, a, err)) return Usage(err.c_str());

    const render::MeshLoadResult loaded = LoadNamedMesh(a.mesh);
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr, "bench: cannot load mesh '%s'\n", a.mesh.c_str());
        return kExitUsage;
    }
    const std::vector<Triangle>& tris = loaded.mesh.triangles;
    const BoundingBox bounds = loaded.mesh.bounds;

    FieldParams params;
    std::string dStatus = "unavailable: no --field (trained field from U1b required)";
    bool haveField = false;
    if (!a.field.empty()) {
        if (!LoadFieldFile(a.field, params, &err)) {
            std::fprintf(stderr, "bench: cannot load field '%s': %s\n", a.field.c_str(), err.c_str());
            return kExitUsage;
        }
        haveField = true;
        dStatus = "measured";
    } else if (a.smokeSyntheticField) {
        params = SmokeSyntheticField(bounds);
        haveField = true;
        dStatus = "smoke_synthetic";
    }

    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const std::size_t nc = cs.Clusters().size();
    const std::vector<Vector3> centroids = cs.Centroids();

    WindowGuard window(a.width, a.height);
    if (!window.open) {
        std::fprintf(stderr, "bench: no GL context (InitWindow failed); cannot render\n");
        return kExitUsage;
    }
    const auto finish = reinterpret_cast<PfnFinish>(glfwGetProcAddress("glFinish"));
    const auto multiDraw = reinterpret_cast<PfnMultiDrawArrays>(glfwGetProcAddress("glMultiDrawArrays"));
    if (finish == nullptr || multiDraw == nullptr) {
        std::fprintf(stderr, "bench: glFinish / glMultiDrawArrays unavailable\n");
        return kExitUsage;
    }
    TargetGuard target(a.width, a.height);
    std::vector<std::uint32_t> identity(tris.size());
    std::iota(identity.begin(), identity.end(), 0u);
    MeshGuard fullMesh(tris, identity);
    MeshGuard clusterMesh(tris, cs.TrianglePermutation());
    MaterialGuard material;

    std::unique_ptr<ConditionalSurfaceField> field;
    std::unique_ptr<SurfacePrunedQuery> query;
    if (haveField) {
        field = std::make_unique<ConditionalSurfaceField>(params, centroids);
        query = std::make_unique<SurfacePrunedQuery>(cs, *field);
    }

    // Per-frame scratch, sized once (no allocation inside the frame loop).
    std::vector<int> firsts(nc), counts(nc);
    std::vector<std::uint32_t> ids(nc), order(nc);
    std::vector<float> dist(nc), theta(haveField ? query->CoeffCount() : 2);
    const int fullFirst = 0;
    const int fullCount = static_cast<int>(tris.size() * 3);

    auto drawClusters = [&](std::uint32_t n, const Camera3D& cam) {
        for (std::uint32_t i = 0; i < n; ++i) dist[ids[i]] = Vector3DistanceSqr(centroids[ids[i]], cam.position);
        std::copy(ids.begin(), ids.begin() + n, order.begin());
        std::sort(order.begin(), order.begin() + n,
                  [&](std::uint32_t x, std::uint32_t y) { return dist[x] < dist[y]; });
        for (std::uint32_t i = 0; i < n; ++i) {
            const Cluster& c = cs.Clusters()[order[i]];
            firsts[i] = static_cast<int>(c.firstTri * 3);
            counts[i] = static_cast<int>(c.triCount * 3);
        }
        DrawRuns(clusterMesh.mesh, material.material, multiDraw, firsts.data(), counts.data(), static_cast<int>(n));
    };

    const float elevations[4] = { 10.0f, 25.0f, 40.0f, -15.0f };
    const float radius = camera::OrbitRig::AutoRadius(bounds, 45.0f, 1.15f);
    const Vector3 center = Vector3Scale(Vector3Add(bounds.min, bounds.max), 0.5f);
    const float aspect = static_cast<float>(a.width) / static_cast<float>(a.height);
    const float nearD = static_cast<float>(rlGetCullDistanceNear());
    const float farD = static_cast<float>(rlGetCullDistanceFar());

    enum Arm { kA = 0, kB = 1, kD = 2, kArms = 3 };
    std::vector<double> trialMedian[kArms];
    std::vector<double> saved;  ///< per trial: median_b - median_d (the G3c quantity)
    std::vector<double> savedA; ///< per trial: median_a - median_d (context: (a) can beat (b))
    double drawnClusters[kArms] = { 0, 0, 0 };
    std::uint64_t drawnFrames[kArms] = { 0, 0, 0 };
    const auto tStart = Clock::now();

    for (int trial = -1; trial < a.trials; ++trial) { // trial -1 = warm-up, discarded
        std::vector<double> frameMs[kArms];
        for (auto& v : frameMs) v.reserve(static_cast<std::size_t>(a.rings * a.framesPerRing));
        int frameIndex = 0;
        for (int r = 0; r < a.rings; ++r) {
            for (int f = 0; f < a.framesPerRing; ++f, ++frameIndex) {
                const float az = DEG2RAD * static_cast<float>(f);
                const float el = DEG2RAD * elevations[r];
                Camera3D cam{};
                cam.position = { center.x + radius * std::cos(el) * std::cos(az), center.y + radius * std::sin(el),
                                 center.z + radius * std::cos(el) * std::sin(az) };
                cam.target = center;
                cam.up = { 0.0f, 1.0f, 0.0f };
                cam.fovy = 45.0f;
                cam.projection = CAMERA_PERSPECTIVE;
                const Frustum fr = render::MakeFrustumFromCamera(cam, aspect, nearD, farD);

                for (int k = 0; k < kArms; ++k) {
                    const int arm = (k + frameIndex) % kArms; // rotate arm order per frame
                    if (arm == kD && !haveField) continue;
                    const auto t0 = Clock::now();
                    BeginTextureMode(target.rt);
                    ClearBackground(BLACK);
                    BeginMode3D(cam);
                    rlEnableDepthTest();
                    rlEnableBackfaceCulling();
                    std::uint32_t n = 0;
                    if (arm == kA) {
                        DrawRuns(fullMesh.mesh, material.material, multiDraw, &fullFirst, &fullCount, 1);
                        n = static_cast<std::uint32_t>(nc);
                    } else if (arm == kB) {
                        for (std::uint32_t j = 0; j < nc; ++j)
                            if (fr.Intersects(cs.Clusters()[j].box)) ids[n++] = j;
                        drawClusters(n, cam);
                    } else {
                        field->Coefficients(cam.position, theta);
                        CullQueryStats st;
                        query->Query(fr, cam.position, theta, params.tau, ids, n, st);
                        drawClusters(n, cam);
                    }
                    EndMode3D();
                    EndTextureMode();
                    finish();
                    const double ms = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
                    if (trial >= 0) {
                        frameMs[arm].push_back(ms);
                        drawnClusters[arm] += n;
                        ++drawnFrames[arm];
                    }
                }
            }
        }
        if (trial < 0) continue;
        for (int arm = 0; arm < kArms; ++arm)
            if (!frameMs[arm].empty()) trialMedian[arm].push_back(Median(frameMs[arm]));
        if (haveField) {
            saved.push_back(trialMedian[kB].back() - trialMedian[kD].back());
            savedA.push_back(trialMedian[kA].back() - trialMedian[kD].back());
        }
    }
    const double elapsed = std::chrono::duration<double>(Clock::now() - tStart).count();

    double lo = 0.0, hi = 0.0, loA = 0.0, hiA = 0.0;
    BootstrapMedianCi(saved, lo, hi);
    BootstrapMedianCi(savedA, loA, hiA);
    const char* armNames[kArms] = { "a", "b", "d" };
    const std::string armStatus[kArms] = { "measured", "measured", dStatus };

    std::error_code ec;
    fs::create_directories(a.out, ec);
    const fs::path reportPath = fs::path(a.out) / "bench_report.json";
    FILE* js = std::fopen(reportPath.string().c_str(), "w");
    if (!js) return kExitError;
    std::fprintf(js, "{\n  \"tool\": \"nosp_svm_surface bench\",\n  \"workload\": \"%s\",\n  \"smoke\": %s,\n"
                     "  \"triangles\": %zu,\n  \"clusters\": %zu,\n  \"rings\": %d,\n  \"frames_per_ring\": %d,\n"
                     "  \"trials\": %d,\n  \"resolution\": [%d, %d],\n  \"ac_power\": %d,\n  \"elapsed_s\": %.3f,\n"
                     "  \"timing_method\": \"wall clock per arm-frame, glFinish-serialised (CPU work + GPU draw); "
                     "per-trial median per arm; arm order rotated per frame\",\n  \"arms\": {\n",
                 a.mesh.c_str(), a.smoke ? "true" : "false", tris.size(), nc, a.rings, a.framesPerRing, a.trials,
                 a.width, a.height, acLineStatus, elapsed);
    for (int arm = 0; arm < kArms; ++arm) {
        std::fprintf(js, "    \"%s\": {\"status\": \"%s\", \"median_ms\": %.6g, \"mean_clusters_drawn\": %.6g},\n",
                     armNames[arm], armStatus[arm].c_str(), Median(trialMedian[arm]),
                     drawnFrames[arm] ? drawnClusters[arm] / double(drawnFrames[arm]) : 0.0);
    }
    std::fprintf(js, "    \"c\": {\"status\": \"unavailable: needs idea-19 planar predictor\"},\n"
                     "    \"e\": {\"status\": \"unavailable: needs U1b kNN lookup baseline\"},\n"
                     "    \"f\": {\"status\": \"unavailable: needs ID-buffer oracle labels\"}\n  },\n");
    if (haveField) {
        std::fprintf(js, "  \"saved_b_minus_d\": {\"median_ms\": %.6g, \"ci95_low_ms\": %.6g, \"ci95_high_ms\": %.6g, "
                         "\"status\": \"%s\"},\n",
                     Median(saved), lo, hi, dStatus.c_str());
        std::fprintf(js, "  \"saved_a_minus_d\": {\"median_ms\": %.6g, \"ci95_low_ms\": %.6g, \"ci95_high_ms\": %.6g, "
                         "\"status\": \"%s\", \"note\": \"context: the unsorted single draw (a) can beat the "
                         "per-cluster sorted baseline (b)\"}\n}\n",
                     Median(savedA), loA, hiA, dStatus.c_str());
    } else {
        std::fprintf(js, "  \"saved_b_minus_d\": {\"status\": \"%s\"}\n}\n", dStatus.c_str());
    }
    std::fclose(js);
    std::printf("bench %s: %zu tris, %zu clusters, %d trial(s) x %d frame(s): a %.3f ms, b %.3f ms, d %s %.3f ms; "
                "saved(b-d) median %.3f ms CI [%.3f, %.3f]; AC %d; %.1f s -> %s\n",
                a.mesh.c_str(), tris.size(), nc, a.trials, a.rings * a.framesPerRing, Median(trialMedian[kA]),
                Median(trialMedian[kB]), dStatus.c_str(), Median(trialMedian[kD]), Median(saved), lo, hi,
                acLineStatus, elapsed, reportPath.string().c_str());
    return kExitOk;
}

} // namespace nosp::benchmark
