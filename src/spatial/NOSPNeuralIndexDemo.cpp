// NOSPNeuralIndexDemo: the neural-index demo on canonical-bunny instances
// (neural-index-demo-bunny-instances). Retires the 500 synthetic random boxes:
// the scene is now the canonical Stanford Bunny instanced through
// nosp::benchmark::GenerateScene, every visible instance draws the real bunny,
// the HUD names the partitioner honestly ("dominant-axis heuristic, no
// network"), and the parity check is set-exact (|A △ B|) against
// BruteForceIndex.
//
// Controls:
//   SPACE  : pause/resume the orbit
//   H      : toggle help
//   G      : toggle wireframe (culled instances drawn as dim AABBs)
//   TAB    : toggle view-depth slicing mode
//   D      : cycle the scene distribution
//   C      : toggle 1k <-> 10k instances
//   [ / ]  : decrease / increase view-depth split t
//   R      : reset camera
//
// CLI (every flag takes exactly one value; an unknown flag, a missing value or
// a value with trailing junk such as "12abc" exits 3 before any window opens):
//   --smoke FRAMES        render FRAMES frames, then clean-exit and print "SMOKE OK".
//   --bench-frames N      60 warm-up frames, then time N frames with vsync off and
//                         print the phase report after the window closes:
//                         set-view, index query, oracle query, compare, draw
//                         submit, [gpu draw], present, total frame.
//   --instances 1000|10000   scene size at start-up (default 1000).
//   --view-depth on|off   view-depth slicing at start-up (default off).
//   --path orbit|flythrough|pan   camera path (default orbit; flythrough is an
//                         interior spline through the densest k-means cells,
//                         pan a fixed narrow-FOV sweep; both cull, orbit is the
//                         see-everything baseline).
//   --fov DEG             camera FOV in degrees (1..179); defaults per path:
//                         orbit 45, flythrough 35 (clamped to the designed
//                         30-45 band), pan 30.
//   --draw-cap N|all      max bunny DrawMesh calls per frame (default 2000).
//   --bench-gpu on|off    bench only: flush the batch and glFinish() before and
//                         after the bunny draws so "gpu draw" is the GPU time of
//                         those draws. Adds two sync points, so total frame time
//                         is not comparable with a --bench-gpu off run.
//   --shot-frame K --shot PATH   after drawing frame K (0-based), write the frame
//                         to PATH (full path honoured). The FPS counter is not
//                         drawn on that frame so a --smoke shot and a
//                         --bench-frames shot of the same frame can be compared.
// Exit codes: 0 ok, 2 canonical bunny unavailable, 3 bad CLI.

#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "NeuralIndexDemoScene.hpp"

#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

// glFinish is OpenGL 1.1, exported by the system GL library raylib already links
// (opengl32 on Windows). Declared here rather than through <GL/gl.h> so the
// Windows headers (which collide with raylib's CloseWindow/Rectangle) stay out.
#if defined(_WIN32)
extern "C" __declspec(dllimport) void __stdcall glFinish(void);
#else
extern "C" void glFinish(void);
#endif

using namespace nosp::spatial;
using namespace nosp::camera;
using nosp::benchmark::SceneDistribution;
using nosp::benchmark::SceneSpec;

namespace {

/// Per-frame phase samples, one vector per phase, each reserved to the bench
/// frame count before the loop so recording never allocates.
enum class Phase : std::size_t {
    SetView,      ///< neuralIndex.SetView: the per-frame view-dependent re-partition
    IndexQuery,   ///< NOSPNeuralIndex::Query only
    OracleQuery,  ///< BruteForceIndex::Query only (the parity oracle, not the index)
    Compare,      ///< sort both visible sets + set-exact comparison
    DrawSubmit,   ///< CPU time of the capped bunny DrawMesh loop (GPU time excluded)
    DrawAll,      ///< bench only: CPU time of drawing min(instances, cap) bunnies (no culling)
    GpuDraw,      ///< --bench-gpu on: flush + glFinish after the draws (GPU time of the draws)
    Present,      ///< EndDrawing: swap / present / compositor wait
    Total,        ///< top of the loop body to after EndDrawing
    Count
};

constexpr const char* kPhaseNames[] = {
    "Set View", "Index Query", "Oracle Query", "Compare",
    "Draw Submit", "Draw All", "GPU Draw", "Present", "Total Frame",
};
static_assert(sizeof(kPhaseNames) / sizeof(kPhaseNames[0]) ==
              static_cast<std::size_t>(Phase::Count));

struct BenchResults {
    std::vector<double> samples[static_cast<std::size_t>(Phase::Count)];
    // Per recorded frame, summed: how many instances the index returned and how
    // many were actually drawn -- whether the draw cap binds is read from these.
    std::uint64_t visibleSum = 0;
    std::uint64_t drawnSum = 0;
    std::uint64_t cappedFrames = 0;

    // Culling metrics (plan_culling_camera_paths.md Stage 2, Item 2): the
    // visible fraction per recorded frame and the index's precision/recall
    // against the oracle. Precision/recall are 1.0 by construction while
    // parity is exact; they are reported anyway and become meaningful with
    // the learned predictor.
    double visibleFracSum = 0.0;
    double visibleFracMin = 1.0;
    double visibleFracMax = 0.0;
    std::uint64_t visibleFracCount = 0;
    double precisionSum = 0.0;
    double recallSum = 0.0;

    void Reserve(std::size_t n) {
        for (auto& v : samples) v.reserve(n);
    }
    std::vector<double>& operator[](Phase p) { return samples[static_cast<std::size_t>(p)]; }
};

struct Stats {
    double mean, p50, p95, max;
};

/// Nearest-rank percentile on a sorted sample: the value at rank ceil(q * n)
/// (1-based), so p95 of 120 samples is the 114th value and p95 of 20 samples
/// is the 19th, not the maximum.
double NearestRank(const std::vector<double>& sorted, double q) {
    const std::size_t n = sorted.size();
    std::size_t rank = static_cast<std::size_t>(std::ceil(q * static_cast<double>(n)));
    rank = std::clamp<std::size_t>(rank, 1, n);
    return sorted[rank - 1];
}

Stats CalculateStats(std::vector<double>& values) {
    if (values.empty()) return { 0, 0, 0, 0 };
    std::sort(values.begin(), values.end());
    const double sum = std::accumulate(values.begin(), values.end(), 0.0);
    Stats s;
    s.mean = sum / static_cast<double>(values.size());
    s.p50 = NearestRank(values, 0.50);
    s.p95 = NearestRank(values, 0.95);
    s.max = values.back();
    return s;
}

struct BenchConfig {
    std::uint64_t instances = 0;
    bool viewDepth = false;
    std::size_t drawCap = 0; ///< SIZE_MAX = all
    bool gpu = false;
    int frames = 0;
    const char* path = "orbit"; ///< camera path (--path)
    float fovDeg = 45.0f;       ///< effective camera FOV after per-path defaults
};

void PrintBenchReport(BenchResults& res, const BenchConfig& cfg) {
    // The configuration is echoed so a pasted report is self-describing.
    char cap[32];
    if (cfg.drawCap == SIZE_MAX) std::snprintf(cap, sizeof(cap), "all");
    else std::snprintf(cap, sizeof(cap), "%zu", cfg.drawCap);
    std::printf("\n--- BENCHMARK REPORT ---\n");
    std::printf("config: instances=%llu view-depth=%s draw-cap=%s bench-gpu=%s frames=%d path=%s fov=%.1f\n",
                static_cast<unsigned long long>(cfg.instances), cfg.viewDepth ? "on" : "off",
                cap, cfg.gpu ? "on" : "off", cfg.frames, cfg.path, (double)cfg.fovDeg);
    const double frames = static_cast<double>(res.samples[0].size());
    if (frames > 0.0) {
        std::printf("per frame: visible %.1f  drawn %.1f  (cap bound on %llu of %.0f frames)\n",
                    static_cast<double>(res.visibleSum) / frames,
                    static_cast<double>(res.drawnSum) / frames,
                    static_cast<unsigned long long>(res.cappedFrames), frames);
    }
    std::printf("Phase        | Mean (ms) | P50 (ms)  | P95 (ms)  | Max (ms)\n");
    std::printf("-------------|-----------|-----------|-----------|-----------\n");
    for (std::size_t i = 0; i < static_cast<std::size_t>(Phase::Count); ++i) {
        if (static_cast<Phase>(i) == Phase::GpuDraw && !cfg.gpu) continue;
        const Stats s = CalculateStats(res.samples[i]);
        std::printf("%-12s | %9.4f | %9.4f | %9.4f | %9.4f\n", kPhaseNames[i], s.mean, s.p50,
                    s.p95, s.max);
    }
    std::printf("------------------------\n");

    // Culling summary (plan Stage 2, Item 2): visible fraction, no-cull vs
    // with-cull submission, and index precision/recall against the oracle.
    if (res.visibleFracCount > 0) {
        const double n = static_cast<double>(res.visibleFracCount);
        const double mean = res.visibleFracSum / n;
        std::printf("culling: visible fraction mean %.3f min %.3f max %.3f over %llu frames\n",
                    mean, res.visibleFracMin, res.visibleFracMax,
                    static_cast<unsigned long long>(res.visibleFracCount));
        std::printf("index vs oracle: precision %.4f recall %.4f (mean per frame)\n",
                    res.precisionSum / n, res.recallSum / n);
    }
    if (!res.samples[static_cast<std::size_t>(Phase::DrawAll)].empty()) {
        const Stats sAll = CalculateStats(res.samples[static_cast<std::size_t>(Phase::DrawAll)]);
        const Stats sCull = CalculateStats(res.samples[static_cast<std::size_t>(Phase::DrawSubmit)]);
        const double speedup = sCull.mean > 0.0 ? sAll.mean / sCull.mean : 0.0;
        std::printf("draw no-cull vs with-cull: %.4f vs %.4f ms (speedup %.2fx, same cap)\n",
                    sAll.mean, sCull.mean, speedup);
    }
    std::printf("------------------------\n");
}

/// Whole-string unsigned parse: "12abc", "", "-3" and overflow are rejected.
bool ParseUnsigned(std::string_view text, std::uint64_t& out) {
    if (text.empty()) return false;
    const char* first = text.data();
    const char* last = first + text.size();
    const auto [ptr, ec] = std::from_chars(first, last, out);
    return ec == std::errc() && ptr == last;
}

/// Whole-string float parse (strtof, so all finite formats are accepted) with
/// the same no-trailing-junk rule as ParseUnsigned; NaN/Inf are rejected.
bool ParseFloat(std::string_view text, float& out) {
    if (text.empty()) return false;
    const std::string tmp(text);
    char* end = nullptr;
    const float value = std::strtof(tmp.c_str(), &end);
    if (end != tmp.c_str() + tmp.size()) return false;
    if (!std::isfinite(value)) return false;
    out = value;
    return true;
}

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261006u;
constexpr float kExtent = 20.0f;
constexpr std::uint64_t kSmallInstances = 1000;
constexpr std::uint64_t kLargeInstances = 10000;
constexpr std::size_t kDefaultDrawCap = 2000; // bunny DrawMesh calls per frame (--draw-cap)
constexpr int kBenchWarmupFrames = 60;

// raylib defines MAGENTA but not CYAN in this version; the plan names the NEAR
// sub-volume Cyan and the FAR sub-volume Magenta, so pin Cyan explicitly here.
constexpr Color kCyan = { 0, 255, 255, 255 };

Frustum FrustumFromCamera(const Camera3D& cam, float aspect, float nearD, float farD) {
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    Frustum fr{};
    auto setPlane = [&](int i, Vector3 n, float d) {
        fr.planes[i].normal = n;
        fr.planes[i].distance = d;
    };
    setPlane(0, f,                 -Vector3DotProduct(f, cam.position) - nearD);
    setPlane(1, Vector3Negate(f),   Vector3DotProduct(f, cam.position) + farD);
    const Vector3 nL = Vector3Normalize(Vector3Add(r, Vector3Scale(f, tanHalfH)));
    const Vector3 nR = Vector3Normalize(Vector3Add(Vector3Negate(r), Vector3Scale(f, tanHalfH)));
    setPlane(2, nL, -Vector3DotProduct(nL, cam.position));
    setPlane(3, nR, -Vector3DotProduct(nR, cam.position));
    const Vector3 nB = Vector3Normalize(Vector3Add(u, Vector3Scale(f, tanHalfV)));
    const Vector3 nT = Vector3Normalize(Vector3Add(Vector3Negate(u), Vector3Scale(f, tanHalfV)));
    setPlane(4, nB, -Vector3DotProduct(nB, cam.position));
    setPlane(5, nT, -Vector3DotProduct(nT, cam.position));
    return fr;
}

/// Build a raylib `Model` from the unit-sphere bunny triangle soup (flat-normals
/// plus a baked two-light shade, so it renders without any texture or material
/// setup). Uploaded once at startup; drawn per instance via `DrawMesh`.
nosp::render::ModelHandle BuildBunnyGpuModel(std::span<const nosp::spatial::Triangle> tris) {
    if (tris.empty() || !IsWindowReady()) return nosp::render::ModelHandle{};

    const int triCount = static_cast<int>(tris.size());
    Mesh m{};
    m.triangleCount = triCount;
    m.vertexCount = triCount * 3;
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 4u));

    const Vector3 key = Vector3Normalize({ 0.5f, 1.0f, 0.7f });
    const Vector3 fill = Vector3Normalize({ -0.6f, 0.2f, -0.5f });
    for (int t = 0; t < triCount; ++t) {
        const auto& tri = tris[static_cast<std::size_t>(t)];
        const Vector3 p[3] = { tri.v0, tri.v1, tri.v2 };
        const Vector3 n = Vector3Normalize(
            Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        const float shade = std::min(1.0f, 0.18f + 0.65f * std::fabs(Vector3DotProduct(n, key)) +
                                               0.25f * std::max(0.0f, Vector3DotProduct(n, fill)));
        for (int k = 0; k < 3; ++k) {
            const int i = 3 * t + k;
            m.vertices[3 * i + 0] = p[k].x;
            m.vertices[3 * i + 1] = p[k].y;
            m.vertices[3 * i + 2] = p[k].z;
            m.normals[3 * i + 0] = n.x;
            m.normals[3 * i + 1] = n.y;
            m.normals[3 * i + 2] = n.z;
            m.colors[4 * i + 0] = static_cast<unsigned char>(20.0f + 90.0f * shade);
            m.colors[4 * i + 1] = static_cast<unsigned char>(20.0f + 200.0f * shade);
            m.colors[4 * i + 2] = static_cast<unsigned char>(20.0f + 150.0f * shade);
            m.colors[4 * i + 3] = 255;
        }
    }
    UploadMesh(&m, false);
    Model model = LoadModelFromMesh(m);
    return nosp::render::ModelHandle(model);
}

void DrawSubVolume(const BoundingBox& box, Color color, const Frustum& frustum) {
    const bool intersects = frustum.Intersects(box);
    const Color drawColor = intersects ? color : ColorAlpha(color, 0.2f);
    DrawBoundingBox(box, drawColor);

    if (intersects) {
        const Vector3 center = Vector3Scale(Vector3Add(box.min, box.max), 0.5f);
        const Vector3 size = Vector3Subtract(box.max, box.min);
        DrawCubeV(center, size, ColorAlpha(color, 0.1f));
    }
}

void DrawHUD(const nosp::spatial::demo::DemoScene& scene, SceneDistribution distribution,
             bool showHelp, bool viewDepthMode, float viewT, float splitDist,
             const nosp::spatial::demo::ParityResult& parity, std::size_t visibleCount,
             std::size_t oracleCount, std::size_t drawnCount, std::size_t cappedCount) {
    const int panelH = 190;
    DrawRectangle(10, 10, 460, panelH, ColorAlpha(BLACK, 0.6f));
    DrawRectangleLines(10, 10, 460, panelH, GRAY);

    DrawText("NOSP Neural Index Demo", 20, 18, 20, GOLD);

    char buf[192];
    std::snprintf(buf, sizeof(buf), "instances: %zu  dist: %s  seed: %u",
                  scene.instances.size(),
                  nosp::benchmark::SceneDistributionName(distribution), kSeed);
    DrawText(buf, 20, 44, 17, RAYWHITE);

    std::snprintf(buf, sizeof(buf), "visible: index %zu  oracle %zu", visibleCount, oracleCount);
    DrawText(buf, 20, 66, 17, SKYBLUE);

    // Honest partitioner label (todo finding F8): the index is a dominant-axis
    // heuristic with no network; the view-depth mode is the same index's
    // view-aligned slicing.
    const char* partitioner = viewDepthMode
        ? "partitioner: view-aligned depth slicing (no network)"
        : "partitioner: dominant-axis heuristic (no network)";
    DrawText(partitioner, 20, 88, 16, GRAY);

    if (!viewDepthMode) {
        std::snprintf(buf, sizeof(buf), "t: %.2f  Split Dist: %.2f", (double)viewT, (double)splitDist);
        DrawText(buf, 20, 108, 16, SKYBLUE);
    }

    const std::size_t diff = parity.SymmetricDifference();
    if (diff == 0) {
        DrawRectangle(20, 130, 210, 26, DARKGREEN);
        DrawText("parity |A^B| = 0", 30, 135, 17, RAYWHITE);
    } else {
        DrawRectangle(20, 130, 250, 26, RED);
        std::snprintf(buf, sizeof(buf), "parity |A^B| = %zu", diff);
        DrawText(buf, 30, 135, 17, RAYWHITE);
    }

    std::snprintf(buf, sizeof(buf), "mesh SHA: %.8s", scene.meshSha256.c_str());
    DrawText(buf, 20, 164, 15, LIGHTGRAY);

    if (cappedCount > 0) {
        std::snprintf(buf, sizeof(buf), "drawing %zu of %zu visible", drawnCount, cappedCount);
        DrawText(buf, 250, 164, 16, YELLOW);
    }

    if (showHelp) {
        DrawRectangle(kScreenW - 400, 10, 390, 230, ColorAlpha(BLACK, 0.6f));
        DrawRectangleLines(kScreenW - 400, 10, 390, 230, GRAY);
        DrawText("CONTROLS", kScreenW - 390, 20, 18, GOLD);
        DrawText("SPACE: Pause Orbit", kScreenW - 390, 50, 16, RAYWHITE);
        DrawText("TAB: Toggle View-Depth Mode", kScreenW - 390, 75, 16, RAYWHITE);
        DrawText("D: Cycle Distribution", kScreenW - 390, 100, 16, RAYWHITE);
        DrawText("C: Toggle 1k / 10k Instances", kScreenW - 390, 125, 16, RAYWHITE);
        DrawText("G: Toggle Wireframe (culled AABBs)", kScreenW - 390, 150, 16, RAYWHITE);
        DrawText("[: Decrease View T", kScreenW - 390, 175, 16, RAYWHITE);
        DrawText("]: Increase View T", kScreenW - 390, 200, 16, RAYWHITE);
        DrawText("R: Reset Camera", kScreenW - 390, 225, 16, RAYWHITE);
    } else {
        DrawText("Press H for Help", kScreenW - 150, 20, 16, GRAY);
    }
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    int benchFrames = -1;
    std::uint64_t instanceCountArg = kSmallInstances;
    bool viewDepthArg = false;
    std::size_t drawCap = kDefaultDrawCap;
    bool benchGpu = false;
    long long shotFrame = -1;
    std::string shotPath;
    std::string pathArg = "orbit"; ///< orbit | flythrough | pan
    float fovArg = 0.0f;           ///< 0 = unset: each path keeps its designed default

    // Every flag takes one value; the whole value must parse (no "12abc").
    const auto badCli = [](const char* message, const char* value) {
        std::fprintf(stderr, "Error: %s (got '%s')\n", message, value ? value : "<missing>");
        return 3;
    };
    const auto onOff = [](const char* value, bool& out) {
        if (std::strcmp(value, "on") == 0) { out = true; return true; }
        if (std::strcmp(value, "off") == 0) { out = false; return true; }
        return false;
    };
    for (int i = 1; i < argc; ++i) {
        const char* flag = argv[i];
        const bool known = std::strcmp(flag, "--smoke") == 0 ||
                           std::strcmp(flag, "--bench-frames") == 0 ||
                           std::strcmp(flag, "--instances") == 0 ||
                           std::strcmp(flag, "--view-depth") == 0 ||
                           std::strcmp(flag, "--draw-cap") == 0 ||
                           std::strcmp(flag, "--bench-gpu") == 0 ||
                           std::strcmp(flag, "--path") == 0 ||
                           std::strcmp(flag, "--fov") == 0 ||
                           std::strcmp(flag, "--shot-frame") == 0 ||
                           std::strcmp(flag, "--shot") == 0;
        if (!known) return badCli("unknown flag", flag);
        if (i + 1 >= argc) return badCli("flag needs a value", nullptr);
        const char* val = argv[++i];
        std::uint64_t n = 0;
        float f = 0.0f;
        if (std::strcmp(flag, "--smoke") == 0) {
            if (!ParseUnsigned(val, n) || n == 0 || n > 1000000) {
                return badCli("--smoke needs a positive frame count", val);
            }
            smokeFrames = static_cast<int>(n);
        } else if (std::strcmp(flag, "--bench-frames") == 0) {
            if (!ParseUnsigned(val, n) || n == 0 || n > 1000000) {
                return badCli("--bench-frames needs a positive frame count", val);
            }
            benchFrames = static_cast<int>(n);
        } else if (std::strcmp(flag, "--instances") == 0) {
            if (!ParseUnsigned(val, n) || (n != kSmallInstances && n != kLargeInstances)) {
                return badCli("--instances must be 1000 or 10000", val);
            }
            instanceCountArg = n;
        } else if (std::strcmp(flag, "--view-depth") == 0) {
            if (!onOff(val, viewDepthArg)) return badCli("--view-depth must be on or off", val);
        } else if (std::strcmp(flag, "--draw-cap") == 0) {
            if (std::strcmp(val, "all") == 0) {
                drawCap = SIZE_MAX;
            } else if (!ParseUnsigned(val, n) || n == 0 || n > kLargeInstances) {
                return badCli("--draw-cap must be 1..10000 or 'all'", val);
            } else {
                drawCap = static_cast<std::size_t>(n);
            }
        } else if (std::strcmp(flag, "--bench-gpu") == 0) {
            if (!onOff(val, benchGpu)) return badCli("--bench-gpu must be on or off", val);
        } else if (std::strcmp(flag, "--path") == 0) {
            if (std::strcmp(val, "orbit") != 0 && std::strcmp(val, "flythrough") != 0 &&
                std::strcmp(val, "pan") != 0) {
                return badCli("--path must be orbit, flythrough or pan", val);
            }
            pathArg = val;
        } else if (std::strcmp(flag, "--fov") == 0) {
            if (!ParseFloat(val, f) || f <= 1.0f || f >= 179.0f) {
                return badCli("--fov needs a degree value in (1, 179)", val);
            }
            fovArg = f;
        } else if (std::strcmp(flag, "--shot-frame") == 0) {
            if (!ParseUnsigned(val, n) || n > 1000000) {
                return badCli("--shot-frame needs a frame index", val);
            }
            shotFrame = static_cast<long long>(n);
        } else { // --shot
            if (val[0] == '\0') return badCli("--shot needs a path", val);
            shotPath = val;
        }
    }
    if ((shotFrame >= 0) != !shotPath.empty()) {
        return badCli("--shot-frame and --shot must be given together", nullptr);
    }
    if (benchGpu && benchFrames <= 0) {
        return badCli("--bench-gpu only applies with --bench-frames", nullptr);
    }

    InitWindow(kScreenW, kScreenH, "NOSP Neural Index Demo");
    if (benchFrames > 0) {
        SetTargetFPS(0);
    } else {
        SetTargetFPS(60);
    }

    // --- Load the canonical bunny once; no synthetic fallback --------------
    std::string error;
    const nosp::spatial::demo::BunnyInstanceMesh bunnyMesh =
        nosp::spatial::demo::LoadBunnyInstanceMesh(error);
    if (!bunnyMesh.ok) {
        std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
        CloseWindow();
        return 2;
    }
    const nosp::render::ModelHandle bunnyModel = BuildBunnyGpuModel(bunnyMesh.triangles);

    // --- Scene state and the tested window-free builder ---------------------
    SceneDistribution distribution = SceneDistribution::GAUSSIAN_CLUSTER;
    std::uint64_t instanceCount = instanceCountArg;

    NOSPNeuralIndex neuralIndex;
    BruteForceIndex bruteIndex;

    // The camera path: built window-free by NeuralIndexDemoScene.hpp so the
    // unit test checks the exact same poses. Orbit is the see-everything
    // baseline; flythrough and pan actually exercise frustum culling. Near/far
    // come from the path itself: the derived 0.01R/2R planes for the culling
    // paths, the legacy 0.1/1000 for the orbit baseline (an auto-fit orbit
    // sits ~3R out, so far = 2R would clip the very scene the baseline must
    // keep fully visible).
    std::vector<Camera3D> pathCameras;
    float pathNear = 0.1f;
    float pathFar = 1000.0f;
    nosp::spatial::demo::DemoScene scene;

    // --fov overrides the path's designed default (orbit 45, flythrough 35,
    // pan 30); the flythrough clamps anything into its 30-45 deg band.
    const auto FovFor = [&]() {
        if (fovArg > 0.0f) return fovArg;
        if (pathArg == "flythrough") return nosp::spatial::demo::kFlythroughFovDeg;
        if (pathArg == "pan") return 30.0f;
        return 45.0f;
    };

    auto rebuildScene = [&]() -> bool {
        const SceneSpec spec{ distribution, instanceCount, kSeed, kExtent, bunnyMesh.localBounds };
        scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
        if (scene.instances.empty()) {
            std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
            return false;
        }
        neuralIndex.Build(scene.worldBounds);
        bruteIndex.Build(scene.worldBounds);

        pathCameras.clear();
        pathNear = 0.1f;
        pathFar = 1000.0f;
        const float fov = FovFor();
        if (pathArg == "flythrough") {
            const nosp::spatial::demo::CameraPath path =
                nosp::spatial::demo::BuildFlythroughPath(scene, kSeed, 20.0f, 30.0f, fov);
            pathCameras = path.cameras;
            pathNear = path.nearPlane;
            pathFar = path.farPlane;
        } else if (pathArg == "pan") {
            const nosp::spatial::demo::CameraPath path =
                nosp::spatial::demo::BuildNarrowPanPath(scene, fov, 60.0f);
            pathCameras = path.cameras;
            pathNear = path.nearPlane;
            pathFar = path.farPlane;
        } else {
            OrbitParams orbitParams;
            orbitParams.count = 512;
            orbitParams.radius = 0.0f; // auto-fit from the scene bounds
            orbitParams.fovyDeg = fov;
            const std::vector<OrbitPose> poses = OrbitRig::Generate(scene.sceneBounds, orbitParams);
            pathCameras.reserve(poses.size());
            for (const OrbitPose& pose : poses) pathCameras.push_back(pose.camera);
        }
        if (pathCameras.empty()) {
            std::fprintf(stderr, "NOSP Neural Index Demo: camera path '%s' produced no poses\n",
                         pathArg.c_str());
            return false;
        }
        return true;
    };

    if (!rebuildScene()) {
        CloseWindow();
        return 2;
    }

    int currentPoseIdx = 0;
    bool paused = false;
    bool showHelp = false;
    bool wireframe = false;
    bool viewDepthMode = viewDepthArg;
    neuralIndex.SetViewDepthEnabled(viewDepthMode);
    float viewDepthT = 0.5f;

    // Every per-frame buffer is reserved once to the largest scene so the query,
    // compare and draw-list fill never allocate.
    std::vector<std::size_t> visibleNeural;
    std::vector<std::size_t> visibleBrute;
    std::vector<unsigned char> visibleFlags;
    visibleNeural.reserve(kLargeInstances);
    visibleBrute.reserve(kLargeInstances);
    visibleFlags.resize(kLargeInstances, 0);

    BenchResults benchResults;
    if (benchFrames > 0) benchResults.Reserve(static_cast<std::size_t>(benchFrames));

    using Clock = std::chrono::steady_clock;
    const auto toMs = [](Clock::duration d) {
        return std::chrono::duration<double, std::milli>(d).count();
    };
    // --bench-gpu: drain everything queued so far, so the next interval holds
    // only the work issued inside it.
    const auto gpuSync = []() {
        rlDrawRenderBatchActive();
        glFinish();
    };

    int frameCount = 0;
    bool shotWritten = false;
    const bool interactive = smokeFrames <= 0 && benchFrames <= 0 && shotPath.empty();

    while (!WindowShouldClose()) {
        // Total Frame starts here, before input and the per-frame index update,
        // so it covers everything the frame does.
        const auto tFrameStart = Clock::now();

        // Smoke, bench and shot runs ignore the keyboard: each run opens a window
        // that takes focus, and a stray key (SPACE pauses, C switches the scene
        // size, D the distribution) would silently change what is measured.
        if (interactive) {
            if (IsKeyPressed(KEY_SPACE)) paused = !paused;
            if (IsKeyPressed(KEY_H)) showHelp = !showHelp;
            if (IsKeyPressed(KEY_G)) wireframe = !wireframe;
            if (IsKeyPressed(KEY_TAB)) {
                viewDepthMode = !viewDepthMode;
                neuralIndex.SetViewDepthEnabled(viewDepthMode);
            }
            if (IsKeyPressed(KEY_D)) {
                distribution = static_cast<SceneDistribution>(
                    (static_cast<int>(distribution) + 1) % 4);
                if (!rebuildScene()) { CloseWindow(); return 2; }
                currentPoseIdx = 0;
            }
            if (IsKeyPressed(KEY_C)) {
                instanceCount = (instanceCount == kSmallInstances) ? kLargeInstances : kSmallInstances;
                if (!rebuildScene()) { CloseWindow(); return 2; }
                currentPoseIdx = 0;
            }
            if (IsKeyPressed(KEY_R)) {
                currentPoseIdx = 0;
                viewDepthT = 0.5f;
                neuralIndex.SetViewDepthT(viewDepthT);
            }
            if (IsKeyDown(KEY_LEFT_BRACKET)) {
                viewDepthT = std::max(0.0f, viewDepthT - 0.01f);
                neuralIndex.SetViewDepthT(viewDepthT);
            }
            if (IsKeyDown(KEY_RIGHT_BRACKET)) {
                viewDepthT = std::min(1.0f, viewDepthT + 0.01f);
                neuralIndex.SetViewDepthT(viewDepthT);
            }
        }

        // The pose advances once per frame, never by wall-clock time, so frame k
        // shows the same pose in --smoke and --bench-frames runs.
        if (!paused && !pathCameras.empty()) {
            currentPoseIdx = (currentPoseIdx + 1) % static_cast<int>(pathCameras.size());
        }

        const Camera3D cam = pathCameras[static_cast<std::size_t>(currentPoseIdx)];
        const auto tSetViewStart = Clock::now();
        neuralIndex.SetView(cam);
        const auto tSetViewEnd = Clock::now();

        const Frustum frustum = FrustumFromCamera(cam, static_cast<float>(kScreenW) / kScreenH,
                                                  pathNear, pathFar);

        const bool recording = (benchFrames > 0 && frameCount >= kBenchWarmupFrames);

        visibleNeural.clear();
        visibleBrute.clear();

        // The index and the oracle are timed separately: the oracle is the parity
        // reference, not part of the index's cost.
        const auto tIndexStart = Clock::now();
        neuralIndex.Query(frustum, visibleNeural);
        const auto tIndexEnd = Clock::now();
        bruteIndex.Query(frustum, visibleBrute);
        const auto tOracleEnd = Clock::now();

        const auto tCompareStart = Clock::now();
        std::sort(visibleNeural.begin(), visibleNeural.end());
        std::sort(visibleBrute.begin(), visibleBrute.end());
        const nosp::spatial::demo::ParityResult parity =
            nosp::spatial::demo::CompareVisibleSets(visibleNeural, visibleBrute);
        const auto tCompareEnd = Clock::now();

        // Wireframe overlay: mark the visible ids so culled instances can be
        // drawn as dim AABBs (opt-in, so the frame cost is off by default).
        if (wireframe) {
            std::fill(visibleFlags.begin(), visibleFlags.end(), static_cast<unsigned char>(0));
            for (const std::size_t id : visibleNeural) {
                if (id < visibleFlags.size()) visibleFlags[id] = 1;
            }
        }

        BeginDrawing();
        ClearBackground(Color{ 20, 20, 25, 255 });

        BeginMode3D(cam);
        DrawGrid(20, 5.0f);

        // Draw the real bunny for every visible instance, capped for
        // interactivity. The exact stored transform maps the unit-sphere bunny
        // to world, so the drawn mesh and the culled AABB are the same object.
        if (benchGpu) gpuSync();
        const auto tDrawStart = Clock::now();
        const std::size_t drawnCount = std::min(visibleNeural.size(), drawCap);
        for (std::size_t i = 0; i < drawnCount; ++i) {
            const std::size_t id = visibleNeural[i];
            DrawMesh(bunnyModel.Get().meshes[0], bunnyModel.Get().materials[0],
                     scene.instances[id].transform);
        }
        const auto tDrawEnd = Clock::now();

        // T_no-cull: bench only, so interactive frames never pay for it. The
        // same draw cap applies; only the candidate list differs (everything
        // instead of the frustum-visible set). Runs after the visible draws so
        // the on-screen result of a bench frame still shows the culled set.
        const auto tDrawAllStart = Clock::now();
        if (benchFrames > 0) {
            const std::size_t allCount = std::min(scene.instances.size(), drawCap);
            for (std::size_t i = 0; i < allCount; ++i) {
                DrawMesh(bunnyModel.Get().meshes[0], bunnyModel.Get().materials[0],
                         scene.instances[i].transform);
            }
        }
        const auto tDrawAllEnd = Clock::now();

        if (benchGpu) gpuSync();
        const auto tGpuEnd = Clock::now();

        if (wireframe) {
            for (std::size_t id = 0; id < scene.instances.size(); ++id) {
                if (visibleFlags[id] != 0) continue;
                DrawBoundingBox(scene.instances[id].worldBounds, ColorAlpha(DARKGRAY, 0.35f));
            }
        }

        if (viewDepthMode) {
            DrawSubVolume(neuralIndex.GetNearBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetFarBounds(), MAGENTA, frustum);
        } else {
            DrawSubVolume(neuralIndex.GetLeftBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetRightBounds(), MAGENTA, frustum);
        }

        EndMode3D();

        DrawHUD(scene, distribution, showHelp, viewDepthMode, neuralIndex.GetViewDepthT(),
                neuralIndex.GetViewDepthPartition().splitDistance, parity, visibleNeural.size(),
                visibleBrute.size(), drawnCount,
                (visibleNeural.size() > drawCap) ? visibleNeural.size() : 0);

        // The live FPS counter is the one thing that depends on wall-clock time,
        // so it is left off the frame a --shot captures.
        const bool shotThisFrame = !shotPath.empty() && frameCount == shotFrame;
        if (!shotThisFrame) DrawFPS(kScreenW - 80, kScreenH - 30);
        if (shotThisFrame) {
            rlDrawRenderBatchActive();
            Image frame = LoadImageFromScreen();
            shotWritten = ExportImage(frame, shotPath.c_str());
            UnloadImage(frame);
            if (!shotWritten) std::fprintf(stderr, "Error: could not write %s\n", shotPath.c_str());
        }

        const auto tPresentStart = Clock::now();
        EndDrawing();
        const auto tFrameEnd = Clock::now();

        if (recording) {
            benchResults[Phase::SetView].push_back(toMs(tSetViewEnd - tSetViewStart));
            benchResults[Phase::IndexQuery].push_back(toMs(tIndexEnd - tIndexStart));
            benchResults[Phase::OracleQuery].push_back(toMs(tOracleEnd - tIndexEnd));
            benchResults[Phase::Compare].push_back(toMs(tCompareEnd - tCompareStart));
            benchResults[Phase::DrawSubmit].push_back(toMs(tDrawEnd - tDrawStart));
            benchResults[Phase::DrawAll].push_back(toMs(tDrawAllEnd - tDrawAllStart));
            benchResults[Phase::GpuDraw].push_back(toMs(tGpuEnd - tDrawStart));
            benchResults[Phase::Present].push_back(toMs(tFrameEnd - tPresentStart));
            benchResults[Phase::Total].push_back(toMs(tFrameEnd - tFrameStart));
            benchResults.visibleSum += visibleNeural.size();
            benchResults.drawnSum += drawnCount;
            if (drawnCount < visibleNeural.size()) ++benchResults.cappedFrames;

            // Culling metrics: visible fraction and oracle precision/recall.
            const double totalInstances = static_cast<double>(scene.instances.size());
            if (totalInstances > 0.0) {
                const double frac = static_cast<double>(visibleNeural.size()) / totalInstances;
                benchResults.visibleFracSum += frac;
                benchResults.visibleFracMin = std::min(benchResults.visibleFracMin, frac);
                benchResults.visibleFracMax = std::max(benchResults.visibleFracMax, frac);
                ++benchResults.visibleFracCount;
            }
            const std::size_t intersection =
                (visibleNeural.size() + visibleBrute.size() - parity.SymmetricDifference()) / 2;
            benchResults.precisionSum += visibleNeural.empty()
                ? 1.0 : static_cast<double>(intersection) / static_cast<double>(visibleNeural.size());
            benchResults.recallSum += visibleBrute.empty()
                ? 1.0 : static_cast<double>(intersection) / static_cast<double>(visibleBrute.size());
        }

        frameCount++;
        if (benchFrames > 0 &&
            static_cast<int>(benchResults[Phase::Total].size()) >= benchFrames) break;
        if (smokeFrames > 0 && frameCount >= smokeFrames) break;
    }

    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");
    if (benchFrames > 0) {
        PrintBenchReport(benchResults,
                         BenchConfig{ instanceCountArg, viewDepthArg, drawCap, benchGpu, benchFrames,
                                      pathArg.c_str(), FovFor() });
    }
    if (!shotPath.empty()) {
        if (!shotWritten) {
            std::fprintf(stderr, "Error: frame %lld was never drawn or not written; no shot\n",
                         shotFrame);
            return 1;
        }
        std::printf("SHOT %s (frame %lld)\n", shotPath.c_str(), shotFrame);
    }

    return 0;
}
