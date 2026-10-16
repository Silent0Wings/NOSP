// nosp_splat_viewer_demo: interactive view of the Stanford Bunny as Gaussian
// splats, with a per-view depth cutoff applied on the CPU before the draw
// (plan .ignore/implementation/plan_gaussian_splat_view_culling.md, Stage 2
// Item 8; visual check, not a gate).
//
// The splats are BuildSplatsFromMesh(bunny, N). Every frame the active depth
// cutoff (by mode) culls splats whose nearest view depth lies beyond it; the
// survivors are sorted back to front into a buffer reserved at startup and
// drawn as screen-space 3-sigma quads through rlgl immediate mode, with the
// premultiplied-OVER blend and the EWA fragment shader in assets/shaders.
//
// The 3-sigma quad + exp(-4.5 |uv|^2) form follows the Maya plugin's
// gaussian.frag (MIT, (c) 2026 chordee). Since uv spans the 3-sigma
// eigen-axes, exp(-4.5 |uv|^2) == exp(-1/2 d^T Sigma'^-1 d).
//
// Modes (key C cycles them):
//   none           no cutoff
//   oracle         the scalar cutoff of the last oracle evaluation
//                  (FindOracleCutoffs: scalar, 32 stations, 96x96)
//   previous pose  the oracle's normalised t from its last evaluation,
//                  denormalised for the current view's depth interval
//   predicted      no model is loaded: "predicted: n/a (no model loaded)"
//                  (--onnx PATH is accepted for the label only; no inference)
//
// Oracle evaluation is an explicit, off-frame operation. It runs once before
// the loop, and again only when the user presses O ("re-run oracle for this
// pose"). The oracle allocates internally, so O is the one deliberate
// allocating action; the per-frame path does not allocate. The oracle's
// stations vector is never stored: only the POD OracleSnapshot is kept.
//
// Every 30 frames the HUD's PSNR compares the active cutoff against the
// unculled CPU reference render at 128x128. Its image copy goes into refImage,
// which is sized once in Init().
//
// Usage: nosp_splat_viewer_demo [--splats N] [--onnx PATH] [--smoke <frames>]
//   --splats N    splat count (default 50000; 5000 under --smoke when not given)
//   --onnx PATH   label-only switch for the predicted mode (no inference)
//   --smoke N     run N frames, then take the clean-exit path and print
//                 "SMOKE OK". A missing bunny asset still exits nonzero.
//
// Controls: drag = orbit, wheel = zoom, C = cutoff mode, G = cutoff-plane gizmo,
//           O = re-run oracle for this pose, SPACE = pause auto-rotation, ESC = quit.
//
// The bunny is read through LoadBunnyMesh (no synthetic fallback).

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/SplatCutoffOracle.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::size_t kDefaultSplats = 50000;
constexpr std::size_t kSmokeSplats = 5000;
constexpr float kFovyDeg = 45.0f;
constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr int kEvalPeriod = 30;          // frames between oracle / PSNR evaluations
constexpr int kOracleRes = 96;           // oracle view resolution
constexpr int kPsnrRes = 128;            // PSNR view resolution
constexpr std::size_t kMaxTileKeys = 4000000;
constexpr float kAutoRotateRadPerSec = 0.4f;
constexpr float kDragRadPerPixel = 0.008f;
constexpr float kNearFrac = 0.01f;       // SplatView nearDist = kNearFrac * R
constexpr float kFarFrac = 50.0f;        // SplatView farDist = kFarFrac * R

// Corners of the splat quad in the 3-sigma eigen-axis frame (uv in [-1, 1]).
constexpr std::array<std::array<float, 2>, 4> kQuadCorners{ {
    { -1.0f, -1.0f }, { 1.0f, -1.0f }, { 1.0f, 1.0f }, { -1.0f, 1.0f } } };

enum class CutMode : std::uint8_t { None, Oracle, PreviousPose, Predicted, Count };

CutMode NextMode(CutMode m) {
    return static_cast<CutMode>((static_cast<int>(m) + 1) % static_cast<int>(CutMode::Count));
}

const char* ModeLabel(CutMode m, bool onnxGiven) {
    switch (m) {
    case CutMode::None: return "none";
    case CutMode::Oracle: return "oracle";
    case CutMode::PreviousPose: return "previous pose";
    case CutMode::Predicted:
        return onnxGiven ? "predicted: model path given, inference not built into this demo"
                         : "predicted: n/a (no model loaded)";
    case CutMode::Count: break;
    }
    return "?";
}

/// RAII owner of the EWA splat shader. Non-copyable; unloads before CloseWindow
/// because it lives in a scope inside main().
class SplatShader {
public:
    SplatShader(const std::string& vsPath, const std::string& fsPath)
        : shader_(LoadShader(vsPath.c_str(), fsPath.c_str())) {}
    ~SplatShader() {
        // A failed load returns raylib's default shader, which must not be unloaded.
        if (IsShaderValid(shader_) && shader_.id != rlGetShaderIdDefault()) UnloadShader(shader_);
    }
    SplatShader(const SplatShader&) = delete;
    SplatShader& operator=(const SplatShader&) = delete;

    [[nodiscard]] bool Valid() const noexcept { return IsShaderValid(shader_) && shader_.id != rlGetShaderIdDefault(); }
    [[nodiscard]] Shader& Get() noexcept { return shader_; }

private:
    Shader shader_{};
};

/// Camera basis and pixel focal length of the raylib perspective camera, in the
/// conventions of SplatRasterizerRef.hpp (f = forward, r = f x up, u = r x f).
struct ViewBasis {
    Vector3 pos{};
    Vector3 f{};
    Vector3 r{};
    Vector3 u{};
    float fy = 1.0f; ///< (H / 2) / tan(fovy / 2); fx == fy (square pixels)
};

ViewBasis MakeBasis(const Camera3D& cam, int screenHeight) {
    ViewBasis b;
    b.pos = cam.position;
    b.f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    b.r = Vector3Normalize(Vector3CrossProduct(b.f, cam.up));
    b.u = Vector3CrossProduct(b.r, b.f);
    b.fy = (0.5f * static_cast<float>(screenHeight)) / std::tan(0.5f * kFovyDeg * DEG2RAD);
    return b;
}

/// Screen-space 3-sigma quad of one splat (pixels, y down).
struct ScreenQuad {
    float cx = 0.0f, cy = 0.0f;       ///< centre
    float ax1x = 0.0f, ax1y = 0.0f;   ///< major 3-sigma axis
    float ax2x = 0.0f, ax2y = 0.0f;   ///< minor 3-sigma axis
    float radius = 0.0f;              ///< major half-extent (bounding radius)
};

/// Project splat \p i to a screen quad. Row-major math, no GLSL conventions:
///   Sigma_view = W Sigma W^T with W rows (r, u, f);
///   J = [[fy/z, 0, -fy x/z^2], [0, -fy/z, fy y/z^2]] (screen v grows downward);
///   Sigma' = J Sigma_view J^T + 0.3 I2 (kSplatLowPass);
///   eigen-axes scaled by kSplatSigmaExtent * sqrt(lambda).
/// Returns false for splats behind the near plane or fully off screen.
bool ProjectSplat(const nosp::render::SplatCloud& cloud, std::size_t i, const ViewBasis& b,
                  float halfW, float halfH, float nearZ, ScreenQuad& q) {
    const Vector3 d = Vector3Subtract(cloud.mean[i], b.pos);
    const float x = Vector3DotProduct(d, b.r);
    const float y = Vector3DotProduct(d, b.u);
    const float z = Vector3DotProduct(d, b.f);
    if (!(z > nearZ)) return false;
    const float invZ = 1.0f / z;

    // Sigma_view = W Sigma W^T.
    const std::array<float, 9> s = nosp::render::SplatCovariance(cloud, i);
    const float w[3][3] = { { b.r.x, b.r.y, b.r.z }, { b.u.x, b.u.y, b.u.z }, { b.f.x, b.f.y, b.f.z } };
    float tmp[3][3] = {};
    for (int a = 0; a < 3; ++a) {
        for (int l = 0; l < 3; ++l) {
            tmp[a][l] = w[a][0] * s[0 * 3 + l] + w[a][1] * s[1 * 3 + l] + w[a][2] * s[2 * 3 + l];
        }
    }
    float sv[3][3] = {};
    for (int a = 0; a < 3; ++a) {
        for (int c = 0; c < 3; ++c) {
            sv[a][c] = tmp[a][0] * w[c][0] + tmp[a][1] * w[c][1] + tmp[a][2] * w[c][2];
        }
    }

    // Jacobian of (x, y, z) -> (screen u, screen v) at the mean.
    const float fy = b.fy;
    const float jac[2][3] = {
        { fy * invZ, 0.0f, -fy * x * invZ * invZ },
        { 0.0f, -fy * invZ, fy * y * invZ * invZ },
    };
    float jm[2][3] = {};
    for (int a = 0; a < 2; ++a) {
        for (int c = 0; c < 3; ++c) {
            jm[a][c] = jac[a][0] * sv[0][c] + jac[a][1] * sv[1][c] + jac[a][2] * sv[2][c];
        }
    }
    float a2 = 0.0f, b2 = 0.0f, c2 = 0.0f; // Sigma' = [[a2, b2], [b2, c2]]
    for (int c = 0; c < 3; ++c) {
        a2 += jm[0][c] * jac[0][c];
        b2 += jm[0][c] * jac[1][c];
        c2 += jm[1][c] * jac[1][c];
    }
    a2 += nosp::render::kSplatLowPass;
    c2 += nosp::render::kSplatLowPass;

    // Closed-form eigen decomposition of the symmetric 2x2.
    const float mid = 0.5f * (a2 + c2);
    const float halfDiff = 0.5f * (a2 - c2);
    const float disc = std::sqrt(halfDiff * halfDiff + b2 * b2);
    const float lambda1 = mid + disc;
    const float lambda2 = std::max(0.0f, mid - disc);
    if (!(lambda1 > 0.0f)) return false;

    float vx = b2, vy = lambda1 - a2;
    const float vlen = std::sqrt(vx * vx + vy * vy);
    if (vlen < 1e-12f) {
        if (a2 >= c2) { vx = 1.0f; vy = 0.0f; } else { vx = 0.0f; vy = 1.0f; }
    } else {
        vx /= vlen;
        vy /= vlen;
    }
    const float ext = nosp::render::kSplatSigmaExtent;
    const float r1 = ext * std::sqrt(lambda1);
    const float r2 = ext * std::sqrt(lambda2);

    q.cx = halfW + fy * x * invZ;
    q.cy = halfH - fy * y * invZ;
    q.ax1x = r1 * vx;
    q.ax1y = r1 * vy;
    q.ax2x = -r2 * vy;
    q.ax2y = r2 * vx;
    q.radius = r1;

    if (q.cx + r1 < 0.0f || q.cx - r1 > 2.0f * halfW ||
        q.cy + r1 < 0.0f || q.cy - r1 > 2.0f * halfH) {
        return false;
    }
    return true;
}

/// Translucent quad perpendicular to the view axis at view depth \p z.
void DrawCutoffGizmo(const ViewBasis& b, float z, float halfExtent) {
    const Vector3 c = Vector3Add(b.pos, Vector3Scale(b.f, z));
    const Vector3 ru = Vector3Scale(b.r, halfExtent);
    const Vector3 uu = Vector3Scale(b.u, halfExtent);
    const Vector3 p0 = Vector3Add(Vector3Subtract(c, ru), uu);
    const Vector3 p1 = Vector3Add(Vector3Add(c, ru), uu);
    const Vector3 p2 = Vector3Subtract(Vector3Add(c, ru), uu);
    const Vector3 p3 = Vector3Subtract(Vector3Subtract(c, ru), uu);
    rlBegin(RL_QUADS);
    rlColor4f(0.3f, 0.8f, 1.0f, 0.22f);
    rlVertex3f(p0.x, p0.y, p0.z);
    rlVertex3f(p3.x, p3.y, p3.z);
    rlVertex3f(p2.x, p2.y, p2.z);
    rlVertex3f(p1.x, p1.y, p1.z);
    rlEnd();
}

/// POD copy of the FindOracleCutoffs fields the modes and the HUD read. The
/// stations vector and the grid are never stored.
struct OracleSnapshot {
    bool valid = false;                ///< false until the first successful evaluation
    float scalarZ = kInf;              ///< scalar cutoff, absolute view depth
    float prevT = 1.0f;                ///< NormalizeCutoff(scalarZ, zMin, zMax) at that pose
    float zMin = 0.0f;
    float zMax = 0.0f;
    nosp::render::SplatRenderCounters full{};
    nosp::render::SplatRenderCounters atScalar{};
    double psnrScalar = 0.0;
    std::size_t stations = 0;
};

/// Everything the loop mutates. All vectors are sized once in Init().
struct DemoState {
    nosp::render::SplatCloud cloud;
    nosp::render::SplatRasterizerRef raster;
    std::vector<float> depth;          ///< per splat: view depth of the mean (sort key)
    std::vector<std::uint32_t> order;  ///< per splat slot: visible indices, sorted back to front
    std::vector<float> refImage;       ///< PSNR reference, kPsnrRes^2 * 3 floats

    float nearDist = 0.0f;
    float farDist = 0.0f;

    OracleSnapshot oracle{};           ///< last explicit oracle evaluation (O key or startup)

    // Per-frame counters and PSNR (refreshed every kEvalPeriod frames).
    std::size_t drawn = 0;             ///< splats that survived the depth cutoff
    std::size_t culled = 0;
    std::size_t quads = 0;             ///< quads emitted (on screen)
    nosp::render::SplatRenderCounters cutCounters{};
    double psnrCurrent = 0.0;
    bool psnrValid = false;
};

void Init(DemoState& s, nosp::render::SplatCloud cloud, float radius) {
    s.cloud = std::move(cloud);
    const std::size_t n = s.cloud.Size();
    s.depth.assign(n, 0.0f);
    s.order.assign(n, 0u);
    s.refImage.assign(static_cast<std::size_t>(kPsnrRes) * kPsnrRes * 3u, 0.0f);
    s.nearDist = kNearFrac * radius;
    s.farDist = kFarFrac * radius;
    s.raster.Init(n, kPsnrRes, kPsnrRes, kMaxTileKeys);
}

/// Explicit oracle evaluation at the current pose (startup and the O key only;
/// this allocates inside FindOracleCutoffs). Keeps the previous snapshot when
/// the oracle fails. Only POD fields are copied out of the result.
void EvaluateOracle(DemoState& s, const Camera3D& cam) {
    nosp::render::SplatView view;
    view.cam = cam;
    view.width = kOracleRes;
    view.height = kOracleRes;
    view.nearDist = s.nearDist;
    view.farDist = s.farDist;

    nosp::spatial::SplatOracleParams params;
    params.psnrFloorDb = 40.0f;
    params.scalarStations = 32;
    params.runGrid = false;

    const nosp::spatial::SplatOracleResult res =
        nosp::spatial::FindOracleCutoffs(s.raster, s.cloud, view, params);
    if (!res.ok) return;

    OracleSnapshot& o = s.oracle;
    o.valid = true;
    o.scalarZ = res.scalar.scalar;
    o.zMin = res.zMin;
    o.zMax = res.zMax;
    o.prevT = nosp::spatial::NormalizeCutoff(res.scalar.scalar, res.zMin, res.zMax);
    o.full = res.full;
    o.atScalar = res.atScalar;
    o.psnrScalar = res.psnrScalar;
    o.stations = res.stations.size();
}

/// Orbit camera pose from yaw/pitch/distance around \p centre.
void PoseCamera(Camera3D& cam, Vector3 centre, float yaw, float pitch, float dist) {
    cam.position = Vector3{ centre.x + dist * std::cos(pitch) * std::cos(yaw),
                            centre.y + dist * std::sin(pitch),
                            centre.z + dist * std::cos(pitch) * std::sin(yaw) };
}

/// PSNR of the active cutoff against the unculled render, at kPsnrRes^2.
void EvaluatePsnr(DemoState& s, const Camera3D& cam, float cutZ) {
    nosp::render::SplatView view;
    view.cam = cam;
    view.width = kPsnrRes;
    view.height = kPsnrRes;
    view.nearDist = s.nearDist;
    view.farDist = s.farDist;

    nosp::render::SplatRenderCounters unused{};
    s.psnrValid = false;
    if (!s.raster.Render(s.cloud, view, nosp::render::DepthCutoff::MakeNone(), unused)) return;
    const std::span<const float> ref = s.raster.Image();
    if (ref.size() != s.refImage.size()) return;
    std::copy(ref.begin(), ref.end(), s.refImage.begin());

    nosp::render::SplatRenderCounters cut{};
    if (!s.raster.Render(s.cloud, view, nosp::render::DepthCutoff::MakeScalar(cutZ), cut)) return;
    s.cutCounters = cut;
    s.psnrCurrent = nosp::render::Psnr(s.raster.Image(),
                                       std::span<const float>(s.refImage.data(), s.refImage.size()));
    s.psnrValid = true;
}

struct Options {
    long splats = -1;        ///< -1: default for the run mode
    int smokeFrames = -1;    ///< -1: interactive
    const char* onnx = nullptr;
};

void PrintUsage() {
    std::fprintf(stderr,
                 "Usage: nosp_splat_viewer_demo [--splats N] [--onnx PATH] [--smoke <frames>]\n");
}

} // namespace

int main(int argc, char** argv) {
    Options opt;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            opt.smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else if (std::strcmp(argv[i], "--splats") == 0 && i + 1 < argc) {
            opt.splats = std::strtol(argv[++i], nullptr, 10);
        } else if (std::strcmp(argv[i], "--onnx") == 0 && i + 1 < argc) {
            opt.onnx = argv[++i];
        } else {
            PrintUsage();
            return 2;
        }
    }
    if (opt.splats == 0 || opt.splats < -1) {
        std::fprintf(stderr, "nosp_splat_viewer_demo: --splats must be a positive integer\n");
        return 2;
    }
    const std::size_t splatCount = (opt.splats > 0)
        ? static_cast<std::size_t>(opt.splats)
        : (opt.smokeFrames > 0 ? kSmokeSplats : kDefaultSplats);

    // Geometry first: no GL context is needed to load the mesh or build splats.
    const nosp::render::MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) {
        std::fprintf(stderr, "nosp_splat_viewer_demo: cannot read the bunny asset (%s). "
                             "No synthetic fallback.\n", nosp::render::kBunnyAssetRelativePath);
        return 1;
    }
    const float radius = bunny.mesh.BoundingRadius();
    if (!(radius > 0.0f)) {
        std::fprintf(stderr, "nosp_splat_viewer_demo: bunny has no geometry\n");
        return 1;
    }
    nosp::render::MeshSplatParams meshParams;
    meshParams.splatsPerUnitArea = nosp::render::DensityForSplatCount(bunny.mesh, splatCount);
    nosp::render::SplatCloud cloud = nosp::render::BuildSplatsFromMesh(bunny.mesh, meshParams);
    if (cloud.Size() == 0) {
        std::fprintf(stderr, "nosp_splat_viewer_demo: no splats built from the bunny\n");
        return 1;
    }
    const Vector3 centre = bunny.mesh.Center();

    // Shaders are resolved before the window opens so a missing asset fails fast.
    const std::string vsPath = nosp::render::ResolveAssetPath("assets/shaders/splat_ewa.vs");
    const std::string fsPath = nosp::render::ResolveAssetPath("assets/shaders/splat_ewa.fs");
    if (vsPath.empty() || fsPath.empty()) {
        std::fprintf(stderr, "nosp_splat_viewer_demo: cannot find assets/shaders/splat_ewa.{vs,fs}\n");
        return 1;
    }

    InitWindow(kScreenW, kScreenH, "NOSP Splat Viewer Demo");
    SetTargetFPS(60);

    int exitCode = 0;
    {
        SplatShader shader(vsPath, fsPath);
        if (!shader.Valid()) {
            std::fprintf(stderr, "nosp_splat_viewer_demo: splat shader failed to compile/link\n");
            exitCode = 1;
        } else {
            DemoState s;
            Init(s, std::move(cloud), radius);
            const std::size_t n = s.cloud.Size();
            std::printf("nosp_splat_viewer_demo: %zu splats on the bunny (R = %.4f)\n", n,
                        static_cast<double>(radius));

            Camera3D cam{};
            cam.target = centre;
            cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
            cam.fovy = kFovyDeg;
            cam.projection = CAMERA_PERSPECTIVE;

            float yaw = 0.6f;
            float pitch = 0.25f;
            float dist = 3.0f * radius;
            bool paused = false;
            bool gizmo = false;
            CutMode mode = CutMode::None;
            const bool onnxGiven = (opt.onnx != nullptr);
            const float minDist = 1.0f * radius;
            const float maxDist = 40.0f * radius;

            // Startup oracle at the initial pose (explicit, before the loop).
            PoseCamera(cam, centre, yaw, pitch, dist);
            EvaluateOracle(s, cam);

            int frame = 0;
            while (!WindowShouldClose()) {
                if (opt.smokeFrames > 0 && frame >= opt.smokeFrames) break;

                // ---- input -------------------------------------------------
                if (IsKeyPressed(KEY_C)) mode = NextMode(mode);
                if (IsKeyPressed(KEY_G)) gizmo = !gizmo;
                if (IsKeyPressed(KEY_SPACE)) paused = !paused;
                bool dragging = false;
                if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) {
                    const Vector2 md = GetMouseDelta();
                    yaw -= md.x * kDragRadPerPixel;
                    pitch = std::clamp(pitch + md.y * kDragRadPerPixel, -1.4f, 1.4f);
                    dragging = true;
                }
                const float wheel = GetMouseWheelMove();
                if (wheel != 0.0f) dist = std::clamp(dist * (1.0f - 0.1f * wheel), minDist, maxDist);
                if (!paused && !dragging) yaw += kAutoRotateRadPerSec * GetFrameTime();

                PoseCamera(cam, centre, yaw, pitch, dist);
                if (IsKeyPressed(KEY_O)) EvaluateOracle(s, cam); // explicit, allocating

                const ViewBasis basis = MakeBasis(cam, GetScreenHeight());
                const nosp::spatial::ViewDepthInterval interval =
                    nosp::spatial::ComputeViewDepthInterval(cam, s.cloud.bounds);

                // ---- active cutoff by mode ------------------------------------
                float cutZ = kInf;
                switch (mode) {
                case CutMode::None: break;
                case CutMode::Oracle: cutZ = s.oracle.scalarZ; break;
                case CutMode::PreviousPose:
                    cutZ = nosp::spatial::DenormalizeCutoff(s.oracle.prevT, interval.zNear, interval.zFar);
                    break;
                case CutMode::Predicted: break; // no model: no cut
                case CutMode::Count: break;
                }

                // ---- CPU cull + back-to-front sort (no allocation) ----------
                std::size_t visible = 0;
                for (std::size_t i = 0; i < n; ++i) {
                    const Vector3 d = Vector3Subtract(s.cloud.mean[i], basis.pos);
                    s.depth[i] = Vector3DotProduct(d, basis.f);
                    const float zNear = nosp::render::SplatViewZNear(s.cloud, i, basis.pos, basis.f);
                    if (zNear > cutZ) continue;
                    s.order[visible++] = static_cast<std::uint32_t>(i);
                }
                s.drawn = visible;
                s.culled = n - visible;
                const std::span<std::uint32_t> active(s.order.data(), visible);
                const float* depth = s.depth.data();
                std::sort(active.begin(), active.end(),
                          [depth](std::uint32_t a, std::uint32_t b) { return depth[a] > depth[b]; });

                // ---- PSNR every kEvalPeriod frames ---------------------------
                if (frame % kEvalPeriod == 0) EvaluatePsnr(s, cam, cutZ);

                // ---- draw ----------------------------------------------------
                BeginDrawing();
                ClearBackground(Color{ 24, 26, 32, 255 });

                BeginMode3D(cam);
                if (gizmo && std::isfinite(cutZ)) DrawCutoffGizmo(basis, cutZ, 2.0f * radius);
                EndMode3D();

                // Splats: 2D quads in pixel space, premultiplied OVER, back to front.
                rlDrawRenderBatchActive();
                BeginShaderMode(shader.Get());
                rlSetBlendFactors(RL_ONE, RL_ONE_MINUS_SRC_ALPHA, RL_FUNC_ADD);
                BeginBlendMode(BLEND_CUSTOM);
                const float halfW = 0.5f * static_cast<float>(GetScreenWidth());
                const float halfH = 0.5f * static_cast<float>(GetScreenHeight());
                std::size_t emitted = 0;
                rlBegin(RL_QUADS);
                for (const std::uint32_t idx : active) {
                    ScreenQuad q;
                    if (!ProjectSplat(s.cloud, idx, basis, halfW, halfH, s.nearDist, q)) continue;
                    ++emitted;
                    const Vector3 rgb = s.cloud.rgb[idx];
                    const float opacity = s.cloud.opacity[idx];
                    for (const auto& corner : kQuadCorners) {
                        const float cu = corner[0];
                        const float cv = corner[1];
                        rlTexCoord2f(cu, cv);
                        rlColor4f(rgb.x, rgb.y, rgb.z, opacity);
                        rlVertex2f(q.cx + cu * q.ax1x + cv * q.ax2x, q.cy + cu * q.ax1y + cv * q.ax2y);
                    }
                }
                rlEnd();
                rlDrawRenderBatchActive();
                EndBlendMode();
                EndShaderMode();
                s.quads = emitted;

                // ---- HUD (fixed buffers; no per-frame heap use) -------------
                char line[320];
                const bool hasCut = std::isfinite(cutZ);
                std::snprintf(line, sizeof line,
                              "splats %d   drawn %d   culled %d   quads %d   R %.4f",
                              static_cast<int>(n), static_cast<int>(s.drawn), static_cast<int>(s.culled),
                              static_cast<int>(s.quads), static_cast<double>(radius));
                DrawText(line, 16, 14, 20, RAYWHITE);

                if (hasCut) {
                    std::snprintf(line, sizeof line, "mode: %s   cutoff z %.4f",
                                  ModeLabel(mode, onnxGiven), static_cast<double>(cutZ));
                } else {
                    std::snprintf(line, sizeof line, "mode: %s   cutoff z none",
                                  ModeLabel(mode, onnxGiven));
                }
                DrawText(line, 16, 40, 20, SKYBLUE);

                std::snprintf(line, sizeof line,
                              "oracle (O re-runs): cut z %s   full %d   after cut %d   tile keys %d   stations %d",
                              !s.oracle.valid ? "n/a" : (std::isfinite(s.oracle.scalarZ) ? "set" : "none"),
                              static_cast<int>(s.oracle.full.splatsAfterCutoff),
                              static_cast<int>(s.oracle.atScalar.splatsAfterCutoff),
                              static_cast<int>(s.oracle.atScalar.tileKeys),
                              static_cast<int>(s.oracle.stations));
                DrawText(line, 16, 66, 18, LIGHTGRAY);

                if (s.psnrValid) {
                    const double cap = nosp::render::kSplatPsnrCapDb;
                    const double shown = std::min(s.psnrCurrent, cap);
                    std::snprintf(line, sizeof line,
                                  "PSNR vs unculled (%dx%d, every %d frames): %.2f dB%s",
                                  kPsnrRes, kPsnrRes, kEvalPeriod, shown,
                                  s.psnrCurrent >= cap ? " (capped)" : "");
                } else {
                    std::snprintf(line, sizeof line, "PSNR vs unculled: pending");
                }
                DrawText(line, 16, 88, 18, LIGHTGRAY);

                std::snprintf(line, sizeof line, "gizmo: %s", gizmo ? "on" : "off");
                DrawText(line, 16, 110, 18, LIGHTGRAY);

                DrawText("drag: orbit   wheel: zoom   C: cutoff mode   G: gizmo   O: re-run oracle   SPACE: pause   ESC: quit",
                         16, kScreenH - 30, 18, GRAY);
                EndDrawing();

                ++frame;
            }
        }
        // `shader` and `s` are destroyed here, before CloseWindow.
    }
    CloseWindow();
    if (exitCode == 0 && opt.smokeFrames > 0) std::printf("SMOKE OK\n");
    return exitCode;
}
